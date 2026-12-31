"""Loopback development server for native DNA handlers."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import subprocess
import tempfile
from threading import BoundedSemaphore
from urllib.parse import parse_qs

from .backend import build
from .compiler import CompileError, Module, Parser

ROUTE = re.compile(r"(?:#|//) GET (/[A-Za-z0-9_./-]*)(?: (text/html|text/plain|application/json))?")


def routes(source, functions):
    """Route comments must immediately precede a no-argument Int function."""
    by_line = {name.line: (name, args, result) for name, args, result, _ in functions}
    paths = {}
    for number, line in enumerate(source.splitlines(), 1):
        if not line.startswith(("# GET ", "// GET ")):
            continue
        match = ROUTE.fullmatch(line.rstrip())
        if not match or number + 1 not in by_line:
            raise CompileError(f"{number}:1: expected # GET /path [content-type] above a handler")
        path, mime = match.groups()
        name, args, result = by_line[number + 1]
        if args or result != "Int":
            raise CompileError(f"{number+1}:1: HTTP handlers take no arguments and return Int")
        if path in paths:
            raise CompileError(f"{number}:1: duplicate GET route {path}")
        paths[path] = (name.value, mime or "text/plain")
    if not paths:
        paths["/"] = ("main", "text/plain")
    return paths


class Handler(BaseHTTPRequestHandler):
    server_version = "DNA"
    sys_version = ""

    def reply(self, status, data, mime="text/plain"):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_GET(self):
        host = self.headers.get("Host", "").lower()
        if host not in self.server.hosts:
            return self.reply(403, b"Local requests only\n")
        path, _, query = self.path.partition("?")
        route = self.server.endpoints.get(path)
        if route is None:
            return self.reply(404, b"404 - Route not found\n")
        exe, mime = route
        try:
            values = parse_qs(query, max_num_fields=32, errors="strict")
            payload = values.get("input", [""])[0].encode("utf-8")
        except ValueError:
            return self.reply(400, b"Invalid query\n")
        if len(payload) > 4096:
            return self.reply(414, b"Input too long\n")
        with self.server.workers:
            try:
                result = subprocess.run([str(exe)], input=payload, stdout=subprocess.PIPE, timeout=5)
            except subprocess.TimeoutExpired:
                return self.reply(504, b"DNA handler timed out\n")
            except OSError:
                return self.reply(500, b"Could not start DNA handler\n")
        if result.returncode:
            return self.reply(500, b"DNA handler failed\n")
        self.reply(200, result.stdout, mime)

    do_HEAD = do_GET


@contextmanager
def local_server(source, port):
    functions = Parser(source).parse()
    Module(functions)  # Validate the program before building any routes.
    handlers = routes(source, functions)
    with tempfile.TemporaryDirectory(prefix="dna-web-") as directory:
        endpoints = {}
        for index, (path, (name, mime)) in enumerate(handlers.items()):
            ir = Module(functions).emit(entry=name)
            target = Path(directory) / (str(index) + (".exe" if os.name == "nt" else ""))
            endpoints[path] = (build(ir, target), mime)
        with ThreadingHTTPServer(("127.0.0.1", port), Handler) as httpd:
            httpd.endpoints = endpoints
            httpd.workers = BoundedSemaphore(4)
            httpd.hosts = {f"{name}:{httpd.server_port}" for name in ("127.0.0.1", "localhost")}
            if httpd.server_port == 80:
                httpd.hosts.update(("127.0.0.1", "localhost"))
            yield httpd


def serve(path, port):
    source = path.read_text(encoding="utf-8")
    try:
        with local_server(source, port) as httpd:
            print(f"\n  DNA Web  |  {path}  |  local development")
            print(f"  http://127.0.0.1:{httpd.server_port}/\n")
            for url, (_, mime) in httpd.endpoints.items():
                print(f"  GET  {url:<24} {mime}")
            print("\n  Press Ctrl+C to stop.\n", flush=True)
            httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n  DNA Web stopped.")
    return 0
