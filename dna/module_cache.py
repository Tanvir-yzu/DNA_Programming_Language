"""Authenticated, disposable LLVM fragments. No cached executables or Python objects."""

import hashlib
import hmac
import json
import os
import platform
import shutil
import stat
import sys
import tempfile
from pathlib import Path

from . import __version__

LIMIT = 1024 * 1024
SLOTS = 128


def fingerprint(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def regular(path, directory=False):
    info = path.lstat()
    if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return False
    if os.name != "nt" and (info.st_uid != os.getuid() or info.st_mode & 0o077):
        return False
    return (
        stat.S_ISDIR(info.st_mode)
        if directory
        else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    )


def tool(name):
    path = shutil.which(name)
    if not path:
        return None
    p = Path(path).resolve(strict=True)
    s = p.stat()
    return [str(p), s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino]


def contents(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def cache_for(graph, optimization):
    try:
        return Cache(graph, optimization)
    except (OSError, RuntimeError):
        return None


class Cache:
    def __init__(self, graph, optimization):
        self.hits = []
        self.misses = []
        self.directory = Path.home().resolve(strict=True) / ".dna-module-cache-v1"
        if self.directory.is_relative_to(graph.root) or graph.root.is_relative_to(
            self.directory
        ):
            raise OSError("cache overlaps source tree")
        self.directory.mkdir(mode=0o700, exist_ok=True)
        if not regular(self.directory, True):
            raise OSError("unsafe cache")
        key = self.directory / "key"
        try:
            with os.fdopen(
                os.open(key, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"
            ) as stream:
                stream.write(os.urandom(32))
        except FileExistsError:
            pass
        if not regular(key):
            raise OSError("unsafe key")
        with key.open("rb") as stream:
            self.secret = stream.read(33)
        if len(self.secret) != 32:
            raise OSError("key unavailable")
        compiler = {p.name: contents(p) for p in Path(__file__).parent.glob("*.py")}
        config = {
            name: contents(graph.root / name)
            for name in (
                "dna.bindings.json",
                "dna.toml",
                "dna.lock",
                ".dna/installed.json",
            )
        }
        target = [
            sys.platform,
            platform.machine(),
            sys.version,
            optimization,
            os.getenv("DNA_ASAN"),
            tool("clang"),
            tool("rustc"),
            tool("cc"),
        ]
        self.base = fingerprint(
            [__version__, compiler, target, config, str(graph.root)]
        )
        self.keys = {}
        for name in graph.order:
            u = graph.units[name]
            dependencies = [self.keys[i.name] for i in u.program.native.values()]
            interface = [
                (t.value, [ty for _, ty in args], ret)
                for t, args, ret, _ in u.program
                if t.value in u.program.exports
            ]
            self.keys[name] = fingerprint([name, u.source, interface, dependencies])

    def get(self, name, funcs, adapters, generate):
        # Include the resolved AST to bind the actual foreign signatures used
        # during parsing, even if the catalog changes concurrently.
        digest = fingerprint(
            [self.base, self.keys[name], repr(funcs), sorted(adapters)]
        )
        path = self.directory / (digest + ".ir")
        label = name or "<entry>"

        def sign(payload):
            return hmac.digest(self.secret, digest.encode() + payload, "sha256")

        try:
            if regular(path):
                with path.open("rb") as stream:
                    mac = stream.read(32)
                    payload = stream.read(LIMIT + 1)
                if len(payload) <= LIMIT and hmac.compare_digest(mac, sign(payload)):
                    fragment = json.loads(payload)
                    self.hits.append(label)
                    return fragment
        except (ValueError, OSError):
            pass
        self.misses.append(label)
        fragment = generate()
        payload = json.dumps(fragment).encode()
        if len(payload) <= LIMIT:
            try:
                with tempfile.NamedTemporaryFile(
                    dir=self.directory, delete=False
                ) as stream:
                    tmp = Path(stream.name)
                    try:
                        stream.write(sign(payload) + payload)
                    except OSError:
                        stream.close()
                        tmp.unlink(missing_ok=True)
                        raise
                try:
                    os.replace(tmp, path)
                finally:
                    tmp.unlink(missing_ok=True)
            except OSError:
                pass
        return fragment

    def prune(self):
        try:
            items = sorted(
                (p for p in self.directory.glob("*.ir") if regular(p)),
                key=lambda p: p.stat().st_mtime_ns,
            )
            for old in items[:-SLOTS]:
                old.unlink(missing_ok=True)
        except OSError:
            pass
