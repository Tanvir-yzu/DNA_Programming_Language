"""Run with the lab's Python and psutil. Emit one JSON record per case."""

import hashlib
import json
import os
import platform
import re
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

import psutil

from dna.backend import build
from dna.compiler import compile_source

PROJECT = Path(__file__).resolve().parents[1] / "examples/lab"


def measure(exe, mode, expected, operations, calls, workers=1):
    env = dict(
        os.environ,
        DNA_TIMINGS="1",
        DNA_AUDIT="1",
        DNA_IPC="2" if mode == "legacy" else "3",
        DNA_MAP="1" if mode == "mapped" else "0",
    )
    start = time.perf_counter_ns()
    samples = []
    cpu = {}
    with subprocess.Popen(
        [exe], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env
    ) as child:
        try:
            p = psutil.Process(child.pid)
            while child.poll() is None:
                rss = 0
                for x in [p, *p.children(recursive=True)]:
                    try:
                        usage = x.cpu_times()
                        cpu[x.pid] = usage.user + usage.system
                        rss += x.memory_info().rss
                    except psutil.NoSuchProcess:
                        pass
                samples.append(rss)
                time.sleep(0.01)
        except psutil.NoSuchProcess:
            pass
        out, err = child.communicate()
    ns = time.perf_counter_ns() - start
    if (
        child.returncode
        or out.strip() != str(expected).encode()
        or b"live=0 workers=0" not in err
    ):
        raise RuntimeError((out, err))
    timings = {
        k: int(v)
        for k, v in re.findall(r"(pack|spawn|first_rpc|warm_rpc)=(\d+)", err.decode())
    }
    return dict(
        wall_ns=ns,
        ops_s=operations * 1e9 / ns,
        cpu_sample_s=sum(cpu.values()),
        rss_peak_bytes=max(samples, default=None),
        rss_deciles=[samples[i * len(samples) // 10] for i in range(1, 10)]
        if samples
        else [],
        checksum=hashlib.sha256(out.strip()).hexdigest(),
        warm_mean_ns=timings["warm_rpc"] / (calls - workers),
        **timings,
    )


def source(size, n, op):
    return f"""import python.arrays as np

def main() -> int:
    a=heap({size})
    j=0
    while j < {64 if size == 64 else 1}:
        set(a,j,42)
        j=j+1
    i=0
    total=0
    while i < {n}:
        {op}
        i=i+1
    print(total)
    return 0
"""


def main():
    print(
        json.dumps(
            {
                "os": platform.platform(),
                "cpu": platform.processor(),
                "python": platform.python_version(),
                "psutil": psutil.__version__,
                "tools": json.loads((PROJECT / ".dna/installed.json").read_text())[
                    "toolchains"
                ],
            }
        )
    )
    with tempfile.TemporaryDirectory() as tmp:
        for name, n, calls, expected, src, modes in [
            (
                "scalar",
                4096,
                4096,
                -42 * 4096,
                source(1, 4096, "total=total+np.neg(get(a,0))"),
                ["legacy", "binary"],
            ),
            (
                "batch",
                4096,
                64,
                -42 * 4096,
                source(
                    64,
                    64,
                    "b=np.batch(a)\n        j=0\n        while j < 64:\n            total=total+get(b,j)\n            j=j+1",
                ),
                ["legacy", "binary"],
            ),
            (
                "small",
                2000,
                2000,
                84000,
                source(3, 2000, "total=total+np.total(a)"),
                ["legacy", "binary"],
            ),
            (
                "large",
                80,
                80,
                3360,
                source(65536, 80, "total=total+np.total(a)"),
                ["legacy", "binary", "mapped"],
            ),
            (
                "stress",
                3000,
                30000,
                3000,
                (PROJECT / "stress.dna").read_text(),
                ["binary"],
            ),
        ]:
            t = time.perf_counter_ns()
            exe = build(
                compile_source(src, PROJECT), Path(tmp) / (name + ".exe"), 2, PROJECT
            )
            compile_ns = time.perf_counter_ns() - t
            for mode in modes:
                runs = [
                    measure(exe, mode, expected, n, calls, 3 if name == "stress" else 1)
                    for _ in range(3)
                ]
                times = [r["wall_ns"] for r in runs]
                print(
                    json.dumps(
                        {
                            "name": name,
                            "mode": mode,
                            "operations": n,
                            "compile_ns": compile_ns,
                            "median_ns": statistics.median(times),
                            "stdev_ns": statistics.stdev(times),
                            "runs": runs,
                        }
                    ),
                    flush=True,
                )


if __name__ == "__main__":
    main()
