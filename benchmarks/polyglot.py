"""Run from the checkout after installing examples/polyglot. Requires psutil."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples/polyglot"
sys.path.insert(0, str(ROOT))


def measure(level, mode):
    from dna.backend import build
    from dna.compiler import compile_source

    if mode == "tensor":
        module = "torch"
        workload = "values = pt.tensor3(10,20,30)\n        total = gm.sum(values)"
    else:
        module = "numpy"
        workload = "total = pt.sum3(10,20,30)"
    source = f"""import python.{module} as pt
import go.math as gm
import rust.checked as rs
def main() -> int:
    i = 0
    while i < 1000:
        {workload}
        assert(rs.add(total,gm.isqrt(144)) == 72)
        i = i+1
    return 0
"""
    with tempfile.TemporaryDirectory() as tmp:
        start = time.perf_counter()
        app = build(compile_source(source), Path(tmp) / "measure.exe", level, DEMO)
        ready = time.perf_counter()
        peak = 0
        with subprocess.Popen(
            [app],
            stderr=subprocess.PIPE,
            text=True,
            env=dict(os.environ, DNA_TIMINGS="1", DNA_AUDIT="1"),
        ) as child:
            proc = psutil.Process(child.pid)
            while child.poll() is None:
                try:
                    peak = max(
                        peak,
                        sum(
                            p.memory_info().rss
                            for p in [proc, *proc.children(recursive=True)]
                        ),
                    )
                except psutil.NoSuchProcess:
                    pass
                time.sleep(0.005)
            report = child.stderr.read()
            if child.returncode or "live=0 workers=0" not in report:
                raise RuntimeError(report)
        print(
            json.dumps(
                {
                    "mode": mode,
                    "O": level,
                    "compile_s": ready - start,
                    "wall_s": time.perf_counter() - ready,
                    "sampled_rss": peak,
                    "report": report.strip(),
                }
            )
        )


if __name__ == "__main__":
    for level in (0, 2):
        for mode in ("scalar", "tensor"):
            measure(level, mode)
