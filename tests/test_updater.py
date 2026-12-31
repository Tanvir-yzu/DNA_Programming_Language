import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from dna import updater as u


class UpdateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "bin/updates"
        self.folder.mkdir(parents=True)
        (self.root / "bin/dna.exe").touch()
        self.enterPatch(patch.object(u, "ROOT", self.root))
        self.enterPatch(patch.object(u, "cache_path", return_value=self.root / "notice"))
        self.get = self.enterPatch(patch.object(u, "fetch", side_effect=AssertionError("network")))
        self.enterPatch(patch("sys.stdout", new=io.StringIO()))
        self.err = self.enterPatch(patch("sys.stderr", new=io.StringIO()))

    def enterPatch(self, p):
        self.addCleanup(p.stop)
        return p.start()

    def test_check_only(self):
        self.get.side_effect = [b'{"tag_name":"v1.10.0","draft":false,"prerelease":false}']
        with patch("builtins.input", side_effect=AssertionError("prompt")):
            self.assertEqual(u.update("1.9.9", check=True), 0)
        self.assertEqual(self.get.call_count, 1)
        self.assertEqual(u.cache_path().read_text(), "1.10.0")
        with patch.object(u.subprocess, "Popen") as worker:
            u.notify("1.9.9")
            worker.assert_not_called()
        self.assertIn("1.10.0 available", self.err.getvalue())

    def test_notification_refresh_is_throttled(self):
        with patch.object(u.subprocess, "Popen") as worker:
            u.notify("1.0.0")
            u.notify("1.0.0")
            self.assertEqual(worker.call_count, 1)
        self.assertFalse(self.err.getvalue())

    def test_not_newer(self):
        with patch.object(u, "latest", return_value=("1.2.0", [])), patch("builtins.input") as ask:
            self.assertEqual(u.update("1.10.0"), 0)
            ask.assert_not_called()

    def test_bad_metadata_and_network(self):
        for response in [b'{}', b'{"tag_name":"v../","draft":false,"prerelease":false}',
                         b'{"tag_name":"v1.2.0","draft":false,"prerelease":true}', OSError("offline")]:
            self.get.side_effect = [response]
            self.assertEqual(u.update("1.0.0"), 1)
        self.assertEqual(u.state(self.folder), ("base", "base"))

    def test_integrity(self):
        data = b"sample"
        digest = hashlib.sha256(data).hexdigest()
        name = "DNA-1.2.3-windows-x64.zip"
        asset = dict(name=name, digest="sha256:" + digest, size=len(data),
                     browser_download_url=f"{u.RELEASES}/download/v1.2.3/{name}")
        sums = f"{digest}  {name}\n".encode()
        self.get.side_effect = [sums, data]
        self.assertEqual(u.download("1.2.3", [asset]), data)
        for checksum, payload, record in [(sums, b"edited", asset), (b"bad", data, asset),
                                          (sums, data, dict(asset, digest="bad")),
                                          (sums, data, dict(asset, browser_download_url="https://invalid/"))]:
            self.get.side_effect = [checksum, payload]
            with self.assertRaises(ValueError):
                u.download("1.2.3", [record])

    def test_staging_and_atomic_activation(self):
        stream = io.BytesIO()
        with ZipFile(stream, "w") as z:
            for name in ["bin/dna.exe", "native/frontend.py", "dna/__init__.py",
                         "dna/__main__.py", "dna/updater.py", "../../outside", "main.dna"]:
                z.writestr(name, "fixture")
        original = u.state(self.folder)
        with patch.object(u, "probe", return_value="1.0.1"):
            u.install(self.folder, original, "1.0.1", stream.getvalue())
        active, old = u.state(self.folder)
        self.assertEqual(old, "base")
        self.assertFalse((self.folder / active / "main.dna").exists())
        self.assertFalse((self.folder / "outside").exists())
        with self.assertRaises(ValueError):
            u.activate(self.folder, original, "base", "base")
        with patch.object(u, "probe", return_value="0.0.0"), self.assertRaises(ValueError):
            u.install(self.folder, (active, old), "1.0.2", stream.getvalue())
        self.assertEqual(u.state(self.folder), (active, old))

    @unittest.skipUnless(u.os.name == "nt", "Windows CLI")
    def test_refuse_and_offline_rollback(self):
        with patch.object(u, "latest", return_value=("1.1.0", [])), patch("builtins.input", return_value=""):
            self.assertEqual(u.update("1.0.0"), 0)
            self.get.assert_not_called()
        self.assertEqual(u.update("1.0.0", rollback=True), 1)
        u.activate(self.folder, ("base", "base"), "a" * 32, "base")
        with patch.object(u, "probe", return_value="1.0.0"), patch("builtins.input", return_value="y"):
            self.assertEqual(u.update("1.1.0", rollback=True), 0)
        self.assertEqual(u.state(self.folder), ("base", "base"))
        self.get.assert_not_called()
