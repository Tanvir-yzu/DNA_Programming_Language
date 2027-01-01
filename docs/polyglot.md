# Built-in adapter preview and migration

This page records the v0.5.4 implementation and verification. For project-defined bindings see [Universal Package Engine](universal.md).

This feature branch adds a closed set of adapters to the v0.5.3 frontend. See [setup](../SETUP.md#optional-typed-adapters), [signatures](language.md#typed-foreign-calls), [scalar demo](../examples/polyglot/main.dna) and [tensor demo](../examples/polyglot/tensor.dna).

## Migration

1. Keep standalone projects unchanged. Save current test output and build a separate copy of the new CLI. The original CLI and previous runtime remain usable for legacy sources.
2. In a new project directory, declare only the adapters needed by the program. Start with the scalar demo. Review the resolved wheel names and hashes, save a lock per target, and test a clean offline replay before adopting it in CI.
3. Add owned arrays and test move, borrow, bounds and overflow paths. Add PyTorch only for the tensor path. Keep its CPU data small and profile startup and copying before expanding the data model.
4. To roll back a project, restore its source, manifest, matching lock and cached wheels together. Reinstall into a clean project environment and rebuild. Runtime rollback alone cannot restore project dependencies. No changes to release version, PATH registration, installer prerequisites or update archive rules are needed.

## Runtime contract

The parser binds an import to the registry in `dna/adapters.py`. Each foreign AST node carries its opcode and signature. LLVM lowering type checks each argument and emits a status-returning C ABI call. Clang emits objects and rustc links the trusted bridge and entry point. The embedded Rust and Go sources live in `dna/adapter_sources.py` so existing Python-module distribution rules include them. The generated Go module imports the standard library only, runs with proxy and workspace discovery off and uses readonly mode. There are no external modules requiring go.sum. The Rust functions use std only. No Cargo registry or user-supplied native plugin is loaded.

A DNA process owns at most one CPython worker and one Go worker, started lazily with pipe handles. Workers retain their own runtimes and garbage collectors. A dedicated thread handles blocking reads and writes per worker. The caller serializes calls, with one outstanding request. The default response deadline is 30 seconds. Set `DNA_TIMEOUT_MS` between 1 and 120000 to override. Shutdown closes stdin and waits up to 500 ms per worker before killing and reaping the child and joining its thread. Spawn, serialization, native operations and OS shutdown are outside the response deadline. This is process separation for trusted code, without an OS sandbox or a process-tree watchdog.

All wire integers are little endian. Each message starts with a u32 payload length. Payload byte zero is version 1. The next byte is the request opcode or reply status. Requests are bounded to 8,000,016 bytes and replies to 26. The fixed tensor opcode defines the reply layout. All cross-process payloads are copied.

| Opcode | Request after version and opcode | Successful result |
| --- | --- | --- |
| 1 | Three signed 64-bit words | One signed 64-bit word |
| 2 | Three signed 64-bit words | Exactly three signed 64-bit words after CPU, dtype, rank, shape, count and contiguity checks |
| 3 | One signed 64-bit word | One signed 64-bit word |
| 4 | Three bytes 1,1,1 for Int64, rank one and contiguous storage, followed by u32 length and that many words | One signed 64-bit word |

Opcodes 5 through 7 stay inside the trusted Rust ABI. Its pointer arguments are compiler-created, synchronous input or output buffers with no retention. Rust catches unwinding panics at the ABI. Arbitrary or panic-prone third-party libraries are unsupported. Any future such binding needs an isolated worker.

Errors return no payload. Exit status is 64 plus the error code. Codes 1 through 7 respectively denote overflow, invalid input, worker I/O failure, malformed reply, timeout, adapter failure and a DNA guard failure. Every guarded failure in an importing module frees live owners in reverse lexical order, sets an error status and returns through callers. Callers test the status before using results. The entry wrapper shuts down workers on either outcome. `DNA_AUDIT=1` reports the emitted live-owner balance and remaining worker slots. These counters do not measure allocations inside library runtimes. Abort, OS termination, stack exhaustion, native memory faults and allocator aborts are outside the cleanup guarantee.

## Trust and current limits

- Trust the compiler, installed toolchains, project directory, lock, package sources and local binaries. Initial resolution trusts the configured indexes. Locked replay checks SHA-256 for each wheel before install. The lock records the adapter source digest and Python platform. Compilers, system libraries and linked binary output are not bit-for-bit pinned.
- The install stamp checks the lock and worker hashes at build time. It does not authenticate every unpacked venv file or protect an already built program against local changes. Keep the environment private. Reinstall after interruption. Package installation is not transactional, and concurrent changes to the same project are unsupported.
- The manifest covers four known adapters. Go module paths, arbitrary crates, user-defined signatures, dynamic tensor ranks, GPU data, shared memory, zero-copy transfers and foreign Float64 functions remain outside this preview. The web server retains its existing standalone workflow.
- Static check and Doctor analysis need no installed packages. Use pkg doctor for local setup. Standalone DNA keeps its existing toolchain path.

## Windows x64 verification

Host tools were CPython 3.14.6, Clang 23.1.7, Go 1.26.5 and rustc 1.100.1. The demo used NumPy 2.4.6 and torch 2.10.0. Clang was absent from the initial shell PATH. The first baseline attempt reported 42 failures, 2 errors and 21 skips. With the installed LLVM bin directory prepended for the test process, v0.5.3 passed 80 of 81 with the Linux linker-wrapper test skipped.

With DNA_INTEGRATION=1 the final discovery run passed 90 of 91 tests in 121.566 seconds, with the same Linux-only skip. Ruff lint and formatting passed on the six new Python files. The embedded worker sources passed gofmt and rustfmt checks.

The scalar run printed 60, 12 and 72 on separate lines. The tensor run printed 72. Both programs ran at O0 and O2. All nine focused tests passed with AddressSanitizer enabled on generated DNA code. Rust std, Go, CPython and wheel binaries were outside sanitizer coverage. The tests include failed calls in nested frames, protocol fault injection, a timeout, hash rejection, invalid types, ownership errors and 1,000 loop iterations. The Windows portable packaging script checked extraction, active runtime selection and rollback in a temporary tree. A separate clean project with the checked-in lock and copied wheel cache passed native pkg install --offline and pkg doctor. The rebuilt launcher ran both demos, including the scalar program through Doctor with zero errors and warnings. Windows installer execution, Linux and macOS results remain unverified locally. The separate CI workflow has no publishing step.

Run from the checkout after installing the demo with [the setup commands](../SETUP.md#optional-typed-adapters).

```powershell
$env:DNA_INTEGRATION = "1"
python -m unittest discover -s tests -v
$env:DNA_ASAN = "1"
$env:Path = "$(clang -print-resource-dir)\lib\windows;$env:Path"
python -m unittest discover -s tests -p test_polyglot.py -v
Remove-Item Env:DNA_ASAN
python benchmarks/polyglot.py
```

## Benchmark observations

One local run of each case with psutil 7.2.2, while other verification work was running. Each level repeats the same workload 1,000 times and checks 72 on every iteration. Both variants compute 10 + 20 + 30 and add the integer square root of 144. The tensor path has an extra Go request per iteration. No speedup is inferred.

| Path | Opt | Compile s | Wall s | Pack ms | Spawn ms | First RPCs ms | Warm RPCs ms | Rust ms | Peak sampled RSS MB |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Scalar | O0 | 1.679 | 1.150 | 3.36 | 14.31 | 364.78 | 573.06 | 0.38 | 44.7 |
| Scalar | O2 | 1.940 | 0.522 | 1.18 | 11.12 | 234.50 | 163.98 | 0.24 | 44.7 |
| Tensor | O0 | 0.807 | 6.937 | 7.14 | 21.99 | 5331.41 | 907.24 | 0.38 | 226.6 |
| Tensor | O2 | 1.323 | 3.830 | 2.66 | 11.59 | 2984.27 | 353.04 | 0.24 | 226.9 |

The timing counters sum host request packing including copies, worker creation, the first exchange per worker including imports, subsequent round trips including worker compute, and local Rust adapter work including dispatch. They do not isolate kernel transport, worker-side copying or pure arithmetic. Wall time includes shutdown. RSS samples sum the process tree about every 5 ms, may count shared pages twice and may miss peaks. Compile time includes parsing and linking. No zero-copy path was added.
