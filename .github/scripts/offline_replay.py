"""Offline replay using only lockfiles, source and registry caches."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

repo = Path(__file__).resolve().parents[2]
demo = repo / "examples/universal"
env = dict(
    os.environ,
    PYTHONPATH=str(repo),
    PIP_NO_INDEX="1",
    CARGO_NET_OFFLINE="true",
    DNA_NO_UPDATE_NOTICES="1",
)
with tempfile.TemporaryDirectory(prefix="dna-replay-") as tmp:
    root = Path(tmp) / "demo"
    shutil.copytree(demo, root, ignore=shutil.ignore_patterns(".dna"))
    for rel in (
        "cache",
        "cargo/registry/cache",
        "cargo/registry/index",
        "gomodcache/cache",
    ):
        shutil.copytree(demo / ".dna" / rel, root / ".dna" / rel)
    lock = (root / "dna.lock").read_bytes()
    for args in (
        ["pkg", "install", "--offline", "--allow-build"],
        ["pkg", "doctor"],
        ["run", "main.dna"],
        ["run", "extended.dna"],
        ["run", "collections.dna"],
    ):
        subprocess.run(
            [sys.executable, "-m", "dna", *args], cwd=root, env=env, check=True
        )
    assert lock == (root / "dna.lock").read_bytes()
    print("verified fresh cache-only replay")
