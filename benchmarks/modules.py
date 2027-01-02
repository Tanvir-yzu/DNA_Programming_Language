"""Time separate CLI builds of the three-file example. Run from the repository root."""

import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def measure():
    root = Path(__file__).resolve().parents[1]
    source = root / "examples/modules/main.dna"
    for trial in range(1, 6):
        with tempfile.TemporaryDirectory(prefix="DNA module benchmark ") as tmp:
            env = dict(os.environ, USERPROFILE=tmp, HOME=tmp, DNA_NO_UPDATE_NOTICES="1")
            for mode in ("cold", "warm"):
                exe = Path(tmp) / (mode + ".exe")
                cmd = [
                    sys.executable,
                    "-m",
                    "dna",
                    "build",
                    str(source),
                    "-O2",
                    "--cache-info",
                    "-o",
                    str(exe),
                ]
                start = time.perf_counter()
                done = subprocess.run(
                    cmd, cwd=root, env=env, capture_output=True, text=True, check=True
                )
                ms = round((time.perf_counter() - start) * 1000, 2)
                stats = json.loads(done.stderr.strip().splitlines()[-1])
                if (
                    len(stats["hits"]) != (3 if mode == "warm" else 0)
                    or len(stats["misses"]) + len(stats["hits"]) != 3
                ):
                    raise RuntimeError(stats)
                if subprocess.check_output([exe], text=True) != "30\n":
                    raise RuntimeError("unexpected executable output")
                print(
                    json.dumps(
                        dict(
                            trial=trial,
                            mode=mode,
                            build_ms=ms,
                            python=platform.python_version(),
                            target=platform.system() + "-" + platform.machine(),
                            **stats,
                        )
                    )
                )


if __name__ == "__main__":
    measure()
