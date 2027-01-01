# Windows verification and measurement notes

The [ledger](../VERIFICATION.md) identifies the host. Run from a checkout with Clang, rustc, Cargo and Go on PATH. Use CPython 3.14 for the original Windows examples and 3.12 for the scientific projects. Keep wheels and compiler caches outside source control. The full lab additionally needs the CUDA project for --cuda. The binary worker must be regenerated with pkg bind on an existing project.

~~~powershell
$env:DNA_NO_UPDATE_NOTICES="1"
$env:DNA_INTEGRATION="1"
$env:DNA_UNIVERSAL="1"
$env:PYTHONPATH="$PWD"
python -m unittest discover -s tests -v
python .github/scripts/offline_replay.py
py -3.12 examples/lab/verify.py --cuda
py -3.12 -m examples.lab.guards
python -m benchmarks.universal
py -3.12 -m benchmarks.transport
py -3.12 -m benchmarks.soak
python verification/report.py
~~~

For benchmarks install psutil in the matching development interpreter. The last command verifies checksums and regenerates the tables from the saved JSONL. Use DNA_ASAN=1 and add the LLVM resource lib/windows folder to PATH for instrumented adapter tests. The Windows packaging and editor scripts are separate from suite discovery. The packaging script consumes the v0.5.5 tag, Inno Setup, Node, a Windows compiler and dependency network access. The editor test launches a temporary profile with a copy of the installed C++ extension. PowerShell logs may label native stderr as NativeCommandError even for successful commands. Check actual test summaries and process exit codes.

## Results

The first table compares the same 2000 iterations on native, NumPy, Go and Rust. Each row has one compile and three fresh process runs. All 36 checksums match. The original projects keep their existing worker protocols. The first after run overlapped other work. The later recheck also shows startup variability. No overall compiler or runtime speedup is established.

The second table compares the final lab executable for each workload using legacy v2, inline binary v3 or opt-in file-backed v3. All cases have three repetitions per mode. Scalar and batch both negate 4096 values of 42. Batch issues 64 requests of 64 values each. Small sums three integers 2000 times. Large sums 65536 integers 80 times. Stress repeats 3000 cycles of object creation, calls and drops. The same executable is reused across modes. Compile time is reported once per workload. Wall times include startup and shutdown. SD is the sample standard deviation of wall time. Other execution columns are medians. First RPC sums initial calls across workers and warm latency excludes those calls. Raw timing counters are nanoseconds. Process-tree CPU seconds and RSS are sampled every 10 ms and can miss short-lived processes or double-count shared pages.

| Run | Backend | Compile ms | Wall ms | SD ms |
|---|---|---:|---:|---:|
| before | native | 530.1 | 43.7 | 44.1 |
| before | numpy | 1130.6 | 258.4 | 56.7 |
| before | go | 587.4 | 64.6 | 33.5 |
| before | rust | 820.3 | 73.8 | 28.2 |
| after | native | 162.6 | 48.6 | 42.2 |
| after | numpy | 1068.0 | 410.3 | 102.9 |
| after | go | 796.7 | 134.1 | 29.4 |
| after | rust | 1054.9 | 133.7 | 36.3 |
| recheck | native | 124.2 | 40.2 | 34.6 |
| recheck | numpy | 879.9 | 331.1 | 29.4 |
| recheck | go | 636.8 | 75.5 | 31.3 |
| recheck | rust | 831.6 | 66.5 | 27.6 |

| Case | Mode | Compile ms | Wall ms | SD ms | First RPC ms | Warm us | CPU s | Peak MiB |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| scalar | legacy | 919.5 | 292.4 | 28.3 | 115.9 | 30.7 | 0.266 | 36.1 |
| scalar | binary | 919.5 | 350.7 | 79.4 | 163.1 | 43.0 | 0.375 | 36.1 |
| batch | legacy | 944.1 | 149.7 | 32.9 | 110.0 | 88.6 | 0.094 | 36.1 |
| batch | binary | 944.1 | 145.7 | 2.9 | 109.4 | 62.7 | 0.109 | 35.9 |
| small | legacy | 924.9 | 236.9 | 23.7 | 119.6 | 41.8 | 0.188 | 36.4 |
| small | binary | 924.9 | 221.5 | 10.5 | 112.9 | 35.6 | 0.188 | 36.2 |
| large | legacy | 1065.3 | 1134.9 | 43.3 | 120.5 | 9255.7 | 1.062 | 39.3 |
| large | binary | 1065.3 | 356.8 | 12.9 | 113.9 | 2694.8 | 0.328 | 39.2 |
| large | mapped | 1065.3 | 971.0 | 23.6 | 110.3 | 9700.6 | 0.266 | 37.0 |
| stress | binary | 898.6 | 1400.8 | 78.3 | 316.1 | 32.5 | 1.734 | 82.8 |

The final large-buffer binary median was 357 ms versus 1135 ms for legacy and 971 ms for mapped. The initial comparison in transport.jsonl also favored inline binary. Mapping remains opt-in. Scalar binary was slower on the recheck, and batch was faster than issuing each unary call separately on this workload. Neither result predicts independent workloads.

## Memory

The three soak.jsonl runs used 30000 iterations, ten generated calls per iteration including drops, with matching checksums and zero final audit counters. Process-tree RSS increased by about 5 MiB between the first and ninth deciles. Peak sampled RSS was about 88 MiB. This warrants longer monitoring. Final counters track DNA ownership and worker shutdown. They do not measure allocator retention inside libraries. Derived warm means use three cold calls for the three-worker stress cases. Raw timings are unchanged.

A further single 100000-iteration run in extended.jsonl lasted 35.20 seconds and completed one million requests including drops. Its third through ninth RSS deciles stayed between 92.36 and 92.58 million bytes, with a 92.76 million byte sampled peak. This suggests a plateau for this workload within the observed interval. To reproduce, use the soak workload with 100000 loop iterations and 1000000 calls.

## Evidence index

- baseline.log and suite.log contain the original and final test runs. checks.log records static checks and artifact comparisons.
- resolution.log records the online dependency resolution excerpt. replay.log records clean cached reconstruction. lab.log includes actual scientific, GPU, mapping and failure runs. guards.log covers invalid tensor and scalar operations.
- asan.log, guards-asan.log and lab-asan.log record instrumented runs. editor.log comes from the real extension host. windows.log includes compiler warnings, ZIP verification, installer packaging and the real version rollback.
- The [compatibility report](../docs/hardening-060.md) records unavailable platforms and security limitations.
