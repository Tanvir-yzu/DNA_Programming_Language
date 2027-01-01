"""Run from the lab after installation, using the same Python as pkg install."""

import os
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
env = dict(
    os.environ,
    PYTHONPATH=str(root.parents[1]),
    DNA_AUDIT="1",
    DNA_TIMEOUT_MS="90000",
    DNA_NO_UPDATE_NOTICES="1",
    TF_CPP_MIN_LOG_LEVEL="2",
    TF_NUM_INTRAOP_THREADS="1",
    TF_NUM_INTEROP_THREADS="1",
)
cases = {
    "science": '{"total":60}',
    "training": '1\n{"accuracy":1.0,"positives":2}',
    "inference": "16",
    "vision": "3",
    "main": '1 2\n{"total":42}',
    "bulk": "42\n-42",
    "stress": "3000",
    "timeout": "async deadline exceeded",
    "panic": "panic or oversized response",
}
if "--cuda" in sys.argv:
    cases["../cuda/main"] = "60"
for name, expected in cases.items():
    for mode in ["2", "3"] if name in ("bulk", "science") else ["3"]:
        r = subprocess.run(
            [sys.executable, "-m", "dna", "run", name + ".dna"],
            cwd=root,
            env=dict(env, DNA_IPC=mode, DNA_PROFILE="1", DNA_MAP="1"),
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        print(name, mode, r.returncode, r.stdout.strip(), r.stderr.strip(), flush=True)
        assert "live=0 workers=0" in r.stderr
        if name in ("panic", "timeout"):
            assert r.returncode == 70 and expected in r.stderr
        else:
            assert r.returncode == 0 and r.stdout.strip() == expected
        if name == "bulk":
            assert ("mapped_bytes=131072" in r.stderr) == (mode == "3")
