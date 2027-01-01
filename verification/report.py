"""Check the recorded benchmark results and print Markdown tables."""

import json
from statistics import median, stdev
from pathlib import Path


def load(name):
    return [
        json.loads(line)
        for line in Path(__file__)
        .with_name(name + ".jsonl")
        .read_text(encoding="utf-8-sig")
        .splitlines()
    ]


def check(name, runs):
    assert len(runs) == 3
    for run in runs:
        assert hashes.setdefault(name, run["checksum"]) == run["checksum"]


hashes = {}
print("| Run | Backend | Compile ms | Wall ms | SD ms |")
print("|---|---|---:|---:|---:|")
for file in ["before", "after", "recheck"]:
    for d in load(file)[1:]:
        check("equivalent", d["runs"])
        times = [r["wall_ns"] / 1e6 for r in d["runs"]]
        print(
            f"| {file} | {d['case']} | {d['compile_ns'] / 1e6:.1f} | {median(times):.1f} | {stdev(times):.1f} |"
        )
print()
print(
    "| Case | Mode | Compile ms | Wall ms | SD ms | First RPC ms | Warm us | CPU s | Peak MiB |"
)
print("|---|---|---:|---:|---:|---:|---:|---:|---:|")
for file in ["transport", "final-transport"]:
    for d in load(file)[1:]:
        runs = d["runs"]
        check(d["name"], runs)
        if file == "transport":
            continue

        def med(key):
            return median(r[key] for r in runs)

        print(
            f"| {d['name']} | {d['mode']} | {d['compile_ns'] / 1e6:.1f} | {med('wall_ns') / 1e6:.1f} | {d['stdev_ns'] / 1e6:.1f} | {med('first_rpc') / 1e6:.1f} | {med('warm_mean_ns') / 1e3:.1f} | {med('cpu_sample_s'):.3f} | {med('rss_peak_bytes') / 2**20:.1f} |"
        )
assert hashes["scalar"] == hashes["batch"]
check("soak", load("soak"))
