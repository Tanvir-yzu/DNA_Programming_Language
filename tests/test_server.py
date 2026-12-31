from contextlib import contextmanager
from http.client import HTTPConnection
import json
from pathlib import Path
from threading import Thread
import unittest

from dna.compiler import CompileError
from dna.server import local_server

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def running(source):
    with local_server(source, 0) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def request(port, path, method="GET", **headers):
    conn = HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request(method, path, headers=headers)
        response = conn.getresponse()
        return response.status, response.headers, response.read()
    finally:
        conn.close()


class WebServer(unittest.TestCase):
    def test_example(self):
        with running((ROOT / "server.dna").read_text(encoding="utf-8")) as port:
            status, headers, body = request(port, "/")
            self.assertEqual(status, 200)
            self.assertEqual(headers.get_content_type(), "text/html")
            self.assertIn(b"<form>", body)
            status, headers, body = request(port, "/health")
            self.assertEqual(headers.get_content_type(), "application/json")
            self.assertEqual(json.loads(body), {"status": "ok"})
            for n in (1, 42, 100, 10000):
                body = request(port, f"/api/sum?input={n}")[2]
                self.assertEqual(json.loads(body), {"total": n*(n+1)//2})
            for bad in ("0", "10001", "%3Cscript%3E", ""):
                self.assertIn("error", json.loads(request(port, "/api/sum?input="+bad)[2]))
            self.assertEqual(request(port, "/main.dna")[0], 404)
            self.assertEqual(request(port, "/", Host="other.example")[0], 403)
            self.assertEqual(request(port, "/", "HEAD")[2], b"")

    def test_plain_script(self):
        with running('print("Hello, DNA!")') as port:
            status, headers, body = request(port, "/")
            self.assertEqual(status, 200)
            self.assertEqual(headers.get_content_type(), "text/plain")
            self.assertEqual(body.strip(), b"Hello, DNA!")

    def test_bad_routes(self):
        for source in [
            "# GET /\ndef main() -> int:\n    return 0\n# GET /\ndef b() -> int:\n    return 0",
            "def main() -> int:\n    return 0\n# GET /x\ndef b(n: int) -> int:\n    return n",
            "# GET / unsupported\ndef main() -> int:\n    return 0",
        ]:
            with self.assertRaises(CompileError):
                with local_server(source, 0):
                    self.fail("invalid routes should not start listening")
