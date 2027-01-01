"""Run with python -m benchmarks.universal from the checkout. Requires psutil."""

import hashlib
import json
import os
import platform
import re
import subprocess
import tempfile
import time
from pathlib import Path

import psutil

from dna.backend import build
from dna.compiler import compile_source

PROJECT = Path(__file__).resolve().parents[1] / "examples/universal"
N = 2000
CASES = {
    "native": ("", "get(a,0)+get(a,1)+get(a,2)"),
    "numpy": ("import python.numpy as lib\n", "lib.total(a)"),
    "go": ("import go.math as lib\n", "lib.sum(a)"),
    "rust": ("import rust.stats as lib\n", "lib.sum(a)"),
}


def measure(program):
    start = time.perf_counter_ns()
    env = dict(os.environ, DNA_TIMINGS="1", DNA_AUDIT="1")
    peak = 0
    with subprocess.Popen(
        [program], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env
    ) as child:
        try:
            proc = psutil.Process(child.pid)
            peak = proc.memory_info().rss
        except psutil.NoSuchProcess:
            proc = None
        while proc and child.poll() is None:
            try:
                peak = max(
                    peak,
                    sum(
                        x.memory_info().rss
                        for x in [proc, *proc.children(recursive=True)]
                    ),
                )
            except psutil.NoSuchProcess:
                pass
            time.sleep(0.002)
        out, diagnostics = child.communicate()
    wall = time.perf_counter_ns() - start
    expected = N * (N - 1) // 2 + 50 * N
    if child.returncode or out.strip() != str(expected).encode():
        raise RuntimeError(diagnostics)
    report = {
        "wall_ns": wall,
        "iterations_per_second": N * 1e9 / wall,
        "peak_sample_bytes": peak or None,
        "checksum": hashlib.sha256(out.strip()).hexdigest(),
    }
    report.update(
        {
            name + "_ns": int(value)
            for name, value in re.findall(
                r"(pack|spawn|first_rpc|warm_rpc|rust)=(\d+)", diagnostics.decode()
            )
        }
    )
    return report


def main():
    print(
        json.dumps(
            {
                "system": platform.platform(),
                "cpu": platform.processor(),
                "iters": N,
                "python": platform.python_version(),
            }
        )
    )
    with tempfile.TemporaryDirectory() as tmp:
        for name, (imports, expr) in CASES.items():
            src = (
                imports
                + f"""def main() -> int:
    a = heap(3)
    set(a,1,20)
    set(a,2,30)
    total = 0
    i = 0
    while i < {N}:
        set(a,0,i)
        total = total + ({expr})
        i = i+1
    print(total)
    return 0
"""
            )
            t = time.perf_counter_ns()
            program = build(
                compile_source(src, PROJECT), Path(tmp) / (name + ".exe"), 2, PROJECT
            )
            compile_ns = time.perf_counter_ns() - t
            print(
                json.dumps(
                    {
                        "case": name,
                        "compile_ns": compile_ns,
                        "runs": [measure(program) for _ in range(3)],
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()
