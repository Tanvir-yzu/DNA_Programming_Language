# Verification report for the Universal Package Engine preview

## Scope and baseline

The local checkout started at main commit b85b4c6, v0.5.4. The prior release workflow had completed successfully. The audit covered the LLVM frontend, ownership and Doctor paths, native dispatch, Go and Python workers, Rust linker, package manager, updater and existing test suite. No release version or installer prerequisites were changed.

The initial Windows baseline ran 91 tests with eight errors and one skip. All errors were v1 integration cases. A checkout had changed the lock from LF to CRLF while the v1 installation receipt stored a byte hash of the LF file. The normalized bytes matched the original hash. Restoring LF locally made all nine v1 interop tests pass before code changes. The implementation now accepts the original receipt or normalized line endings, with a regression test. The complete post-change run includes those tests with the original checkout line endings.

## Results on Windows x64

| Check | Observation |
| --- | --- |
| Full suite with both integration flags | 101 discovered, 100 passed, one Linux-only linker-wrapper allocation test skipped, 109.536 s |
| Focused suite with DNA_ASAN=1 | All 10 tests passed in 24.445 s. Five static or package tests do not execute instrumented applications. The other five methods run generated applications. |
| Original v1 programs | Scalar 60, 12, 72 and CPU tensor 72 at O0 and O2 |
| [Universal demo](../examples/universal/main.dna) | 72, UUID 550e8400-e29b-41d4-a716-446655440000 and dna_package_engine |
| [Additional packages](../examples/universal/extended.dna) | 60,000 and 72 using CPU PyTorch, Go humanize and Rust itoa |
| [Collections](../examples/universal/collections.dna) | 11, 414243, {"count":3} and 1.25 |
| Clean cache replay | Fresh temporary project and venv, only registry caches and project sources copied. Both main and extended ran successfully. The checked-in lock was unchanged. The CI replay script also runs collections. |
| Packaging | Rebuilt native launcher dispatched both demo checks to the LLVM frontend. Portable ZIP extraction, update activation and rollback passed in a temporary tree. No publication. |

The three new examples were exercised at O0 and O2. Python supplied 10, 20 and 30 to a Pandas Series. Go decimal added its sum to the integer square root of 144. Rust encoded the result with serde_json, checked its format with regex and tested the GCD of 72 and 30 against 6. The test compares stdout against independent constants. Go UUID parsing and Python slug generation exercise separate APIs. Subsequent bindings included go-humanize, itoa, a local Rust crate, standard Go collections and generic torch.tensor.

The tests cover malformed length, ID and type, worker death, timeout, overflow, nested errors, missing dependencies, invalid signatures, conflicting pins or normalized names, wrong wheel hash, stale artifacts, bounds and borrow errors. Fault injection uses disposable worker copies. The real demonstrations use the actual packages. The repeated test constructs and releases Python objects and DNA arrays 1,000 times and checks owner balance. These counters do not establish worker heap balance. AddressSanitizer instruments the generated LLVM application code through Clang. It does not instrument the Rust bridge, Rust crates, CPython, Go or external wheels. This is not a proof of memory safety.

The Windows host used Python 3.14.6, Clang 23.1.7, Go 1.26.5, rustc and Cargo 1.100.1, a Core i7-13620H with 10 cores and 16 logical processors and about 15.7 GiB of RAM. See the [exact target lock](../examples/universal/dna.lock) and [manifest](../examples/universal/dna.toml). Pip and Go registry downloads worked. Cargo's initial live crates.io index request failed at the Windows TLS handshake. The Rust demonstration used the local crates.io sparse index and archives copied into the project cache, with Cargo offline resolution and archive checksum checks. A successful live Cargo fetch is unverified. No TLS checking was disabled.

The non-publishing workflow covers Windows, Linux and macOS. Remote CI, Linux and macOS execution, a fresh Windows Setup installation, GPU workloads and other ecosystem packages were not verified in this checkout. See [compatibility and safety notes](universal.md).

## Benchmark

[Harness](../benchmarks/universal.py) · [Raw JSON](../benchmarks/universal-windows.json)

One O2 compilation per case and three fresh process runs per executable. Each run sums the same three Int64 values [i,20,30] for i from 0 through 1999. Each total must equal 2,099,000. The SHA-256 of the trimmed decimal output was `e27a082bb366608ca48543261d269ad68f4d903b1b8cd99cf0e7692348f38033` in all twelve runs.

| Path | Compile ms | Wall ms | Iterations/s | Spawn ms | First call ms | Remaining 1,999 calls ms | Pack ms | Sampled peak MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Native DNA | 120.62 | 29.87 | 66,949 | — | — | — | — | 2.08 |
| NumPy sum, v2 | 723.74 | 266.64 | 7,501 | 5.56 | 138.59 | 82.75 | 1.68 | 39.40 |
| Go sum, v1 | 542.02 | 67.07 | 29,818 | 3.81 | 4.59 | 37.15 | 1.10 | 10.61 |
| Local Rust sum, v2 | 707.87 | 68.57 | 29,167 | 3.95 | 2.38 | 40.35 | 1.58 | 8.95 |

Each reported runtime column is its own median. Wall and throughput include process launch, checks, shutdown and sampling. The first call includes imports. Subsequent calls combine transport, scheduling, conversion and worker compute. Packing measures host-side serialization and copying. The numbers do not isolate kernel IPC or indicate performance on large arrays. The built-in Go path uses binary transfer, whereas v2 copies numeric arrays through compact JSON. The native optimizer can simplify the loop. psutil 7.2.2 sampled summed process-tree RSS at approximately 2 ms intervals. It can miss peaks and count shared pages more than once. No speedup claim is made.

## Reproduction

Install both example projects separately following [setup](../SETUP.md#universal-package-projects), then start at the checkout root with Clang on PATH. The benchmark additionally needs psutil in the host environment.

```powershell
$env:DNA_INTEGRATION = "1"
$env:DNA_UNIVERSAL = "1"
python -m unittest discover -s tests -v
python .github/scripts/offline_replay.py
python -m benchmarks.universal
$env:DNA_ASAN = "1"
$env:Path = "$(clang -print-resource-dir)\lib\windows;$env:Path"
python -m unittest discover -s tests -p test_universal.py -v
Remove-Item Env:DNA_ASAN
```
