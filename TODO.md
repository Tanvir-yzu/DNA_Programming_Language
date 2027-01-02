# DNA 0.6.0 hardening backlog

Verified 37/37 (100.0%). Each work item has equal weight.

[Final CI run](https://github.com/Tanvir-yzu/DNA_Programming_Language/actions/runs/53277733891) passed all six test jobs on 93f84fa. [Verification evidence](VERIFICATION.md#final-platform-verification) includes the job links, test counts, installer checks and SHA-256 digests. Release remains unpublished.


The complete work order below is indexed by phase and dependency. Partial work never counts as completed. Resume the first available incomplete row and consult PROGRESS.md.

| ID | State | Depends on | Acceptance area |
|---|---|---|---|
| 1A | COMPLETED | - | Audit compiler, bootstrap, CLI, services, tools, projects, packages, CI and releases. Inventory host and baseline suite. Record gaps and implementation plan |
| 2A | COMPLETED | 1A | Generic Python APIs, discovery, explicit bindings, error and result checks |
| 2B | COMPLETED | 1A | Go module discovery and generated wrappers including variadics, interfaces, generics, cancellation and errors |
| 2C | COMPLETED | 1A | Rust Cargo, explicit trait and async adapters, unsafe boundary checks and panic isolation |
| 2D | COMPLETED | 2A | Eight real Python distributions and compatibility classification |
| 3A | COMPLETED | 1A | Checked native signed and unsigned integers, Float32 and Float64, Bool, String and Bytes |
| 3B | COMPLETED | 2A,2B,2C | Collections, structs, enums, options and results across binding boundaries |
| 3C | COMPLETED | 3A | Dynamic multidimensional owners, metadata, reshape, slicing, broadcasting and bounds |
| 3D | COMPLETED | 2D,3C | CPU exchange across NumPy, Torch, TensorFlow and OpenCV |
| 3E | COMPLETED | 3C | Device discovery, GPU handles and explicit validated transfers on hardware |
| 4A | COMPLETED | 1A | Baseline IPC profile and identical checksums |
| 4B | COMPLETED | 4A | Versioned binary numeric buffers and scalars, capability selection, validation, lazy persistent workers and legacy compatibility |
| 4C | COMPLETED | 4B | Bulk and batch execution |
| 4D | COMPLETED | 4B | Shared mapped CPU buffers with verified views, copy fallback and lifetime guards |
| 5A | COMPLETED | 3A,3C | Ownership, move, mutable and shared borrowing, bounds, overflow and nested cleanup |
| 5B | COMPLETED | 2A,2B,2C,4B | Handle release, cancellation, failure, panic, crash, timeout, object limits and process lifecycle |
| 5C | COMPLETED | 4B | Parser, binding and IPC fuzzing, ASan, static checks and allocation balance |
| 6A | COMPLETED | 1A | All pkg commands, dependency and import mapping, conflict checks, tool diagnostics, approval and update separation |
| 6B | COMPLETED | 6A | Hashes, cache validation, target and toolchain records, dependency locks and offline replay |
| 6C | COMPLETED | 6A | Live verified Cargo TLS resolution and clean online install |
| 7A | COMPLETED | 2A,2B,2C | Scientific computing with structured Rust output |
| 7B | COMPLETED | 2D,2B,2C | Deterministic sklearn training, predictions and metrics |
| 7C | COMPLETED | 3D | CPU deep learning inference and separate GPU test |
| 7D | COMPLETED | 3D | Generated image processing and validated array transfer |
| 7E | COMPLETED | 2A,2B,2C | New packages across three ecosystems without compiler changes |
| 7F | COMPLETED | 5A,5B | Thousands of calls and repeated owner release, failures and cleanup |
| 8A | COMPLETED | 1A | Cross-platform native and universal CI, fresh and offline dependency gates, release dependency |
| 8B | COMPLETED | 8A | Linux x64 and macOS results on actual hosts |
| 8C | COMPLETED | 6B | Windows portable extraction, native and LLVM execution, project dependencies, upgrade, integrity, preservation and rollback |
| 8D | COMPLETED | 8A | Disposable Windows install, upgrade, PATH and uninstall verification |
| 9A | COMPLETED | 4A,4B,4C,4D | Compile and execute identical scalar, small and large cases, cold/warm, batching, mapped versus copying, CPU and RSS statistics |
| 9B | COMPLETED | 7F | Long-run process-tree memory observations |
| 10A | COMPLETED | 1A | VS Code grammar, semantic tokens, completion, signatures, documentation, navigation and diagnostics |
| 10B | COMPLETED | 10A | Debugging integration and live editor verification |
| 10C | COMPLETED | 1A | CLI and Doctor help, ownership messages and runtime diagnostics |
| 11A | COMPLETED | 7A,7B,7C,7D,7E,7F | Setup, README, language, security, architecture, interop, roadmap, release notes and compatibility |
| 11B | COMPLETED | 8C,9A,9B,10A | Final suite, build and verify artifacts, publish nothing and record limitations |

## Detailed requirements and acceptance criteria

PHASE 1 — BASELINE AUDIT
==================================================

Inspect actual repository source:
- Lexer, parser, AST, type checker, ownership checker and LLVM backend.
- Native CLI driver and bootstrap compiler.
- Existing universal bindings, package resolver, Python/Go/Rust workers and IPC.
- dna.toml, dna.lock, dna.bindings.json.
- Doctor, Serve, updater, rollback and installers.
- VS Code extension, examples, documentation and CI.

Run and record the original test suite before changing code.
Record commit SHA, compiler/toolchain versions, OS, hardware and dependencies.
Identify regressions and architectural gaps.
Create an implementation dependency plan.

==================================================
PHASE 2 — UNIVERSAL PACKAGE COMPATIBILITY
==================================================

Do not hardcode a fixed list of libraries. A new compatible package must be addable without changing DNA compiler core source.

PYTHON
- Extend dynamic imports and signature inspection.
- Support PyPI distributions, public functions, classes, constructors, methods, attributes, keyword arguments and nested module APIs.
- Support explicit bindings when inference is unavailable.
- Test actual NumPy, Pandas, PyTorch, TensorFlow, scikit-learn, OpenCV, SciPy and Pillow.
- Validate Python exceptions and incompatible return types.
- Keep CPython and its garbage collector in an isolated persistent worker.

GO
- Use go.mod, go.sum, go/packages and go/types.
- Generate typed wrappers for compatible imported modules.
- Support exported functions, structs, methods, slices, maps, variadic arguments, declared interfaces and concrete generic instantiations.
- Handle Go errors, context cancellation and timeouts.
- Keep the Go runtime and garbage collector in its persistent worker.
- Test real third-party modules and a new module not hardcoded into the compiler.

RUST
- Use Cargo manifests, Cargo.lock, Cargo metadata and explicit binding definitions.
- Generate wrappers for compatible crates, functions, structs, enums, methods, vectors, Option, Result and concrete generic types.
- Support declared trait-bound types and bounded async execution through explicit adapters.
- Support local crates and crates.io dependencies.
- Default to isolated workers and opaque handles.
- Allow reviewed, typed, ABI-safe native FFI when warranted.
- Never infer arbitrary Rust lifetimes or expose raw foreign pointers.
- Test existing and newly added crates without compiler-core modification.

Document automatic vs. explicitly bound vs. unsupported APIs.
Never claim that all packages and APIs are compatible.

==================================================
PHASE 3 — UNIVERSAL TYPE AND TENSOR SYSTEM
==================================================

Implement or extend:
- Checked signed and unsigned integer types.
- Float32, Float64, Bool, String and Bytes.
- List, Map, Struct, Enum, Option and Result.
- Dynamic owned arrays and multidimensional tensors.
- Shape, dtype, strides, layout and device metadata.
- Bounds checking, slicing, reshape and broadcasting.
- Safe conversions across the three language ecosystems.

CPU TENSORS
Verify interoperability between NumPy, PyTorch, TensorFlow and OpenCV.
Check shape, dtype, rank, byte length, contiguous layout, numeric range and lifetime.

GPU TENSORS
- Detect actual compatible GPU/runtime availability.
- Keep GPU data in its owning worker.
- Use validated handles and explicit CPU/GPU transfers.
- Never expose raw GPU memory pointers.
- Test CUDA only on actual compatible hardware.
- Clearly report unavailable GPU tests.

==================================================
PHASE 4 — HIGH-PERFORMANCE UNIVERSAL RUNTIME
==================================================

Profile the existing IPC before optimization.

Implement:
- Versioned binary IPC for numeric buffers and scalars.
- Batch calls and bulk array processing.
- Lazy persistent workers.
- Shared-memory transport for large CPU buffers.
- Safe zero-copy views only with verified ownership, alignment, lifetime and synchronization.
- Copy fallback for incompatible layouts.
- Protocol negotiation preserving legacy v1/v2 compatibility.

Validate message framing, request IDs, length, types, numeric range, UTF-8, buffer metadata and response sizes.

Benchmark cold and warm calls before and after optimization.
Preserve deterministic behavior and identical numerical output.

==================================================
PHASE 5 — OWNERSHIP AND RUNTIME SAFETY
==================================================

Preserve the native DNA ownership model and deterministic cleanup.

Implement and test:
- Move, borrow and mutable borrow validation.
- Use-after-move, stale handle and double-release protection.
- Bounds and checked arithmetic.
- Explicit foreign object lifetime management.
- Worker shutdown and process reaping.
- Exception, Go error and Rust panic handling.
- Timeout, cancellation and worker crash recovery.
- Bounded memory, object and data limits where supported.
- Cleanup during failed nested calls.
- Parser, binding and IPC fuzz testing.
- ASan, static analysis and allocation-balance tests where supported.

Do not automatically retry side-effectful operations.
Do not describe worker process isolation as a security sandbox.
Do not claim formal memory safety for unverified native or third-party code.

DNA native execution must remain free of garbage collection. Python and Go retain their own runtimes outside the DNA execution process.

==================================================
PHASE 6 — PACKAGE MANAGER AND SUPPLY-CHAIN SECURITY
==================================================

Implement and improve:
dna pkg init
dna pkg add
dna pkg install
dna pkg install --offline
dna pkg list
dna pkg inspect
dna pkg bind
dna pkg doctor
dna pkg update
dna pkg remove

Support PyPI, Go Modules, crates.io and reviewed project-local packages.

Requirements:
- Project-local Python venv, Go cache and Cargo cache.
- Exact dependency and transitive dependency locking.
- Distribution/module/import name mapping.
- Package version, target, feature, checksum and toolchain metadata.
- Conflict detection and deterministic resolution.
- Verified offline replay.
- Artifact integrity validation and cache corruption detection.
- Explicit approval for risky third-party build scripts or native binding compilation.
- Actionable diagnostics for missing tools or incompatible packages.

Resolve Cargo TLS/certificate/proxy issues safely. Never disable certificate verification.
Never install or download dependencies implicitly from dna run/build/check.
Keep dna update reserved exclusively for compiler runtime updates.

==================================================
PHASE 7 — REAL MULTILINGUAL APPLICATIONS
==================================================

Create complete runnable examples with main.dna, project manifests, bindings, expected output and reproduction instructions.

DEMO A — Scientific computing
Python NumPy/Pandas data preparation → Go calculations → Rust structured output.

DEMO B — Machine learning
Train a deterministic scikit-learn model using an actual small public or synthetic dataset.
Pass predictions and metrics through Go and Rust.

DEMO C — Deep learning
Run real reproducible PyTorch and TensorFlow CPU inference.
Add optional verified GPU testing.

DEMO D — Computer vision
OpenCV processes a generated image, with validated array exchange and reproducible output.

DEMO E — Extensibility
Install a new compatible Python distribution, Go module and Rust crate without changing core compiler source.
Generate or declare bindings and invoke real package APIs.

DEMO F — Reliability
Run thousands of foreign calls, allocations and object releases.
Test errors, malformed replies, worker failures and cleanup.

No mock computations, fabricated metrics or hardcoded results presented as real package execution.

==================================================
PHASE 8 — CROSS-PLATFORM TESTING AND RELEASE GATES
==================================================

Create or improve CI for:
- Windows x64
- Linux x64
- macOS supported architecture

Run actual native and universal worker integration tests.
Exercise fresh dependency resolution and clean offline replay.
Keep existing test regression gates.
Connect the separate universal/polyglot integration matrix to release validation.

Verify Windows:
- Clean installer install.
- Native CLI and LLVM frontend.
- Project package installation.
- Upgrade from previous DNA runtime.
- SHA-256 validation and rollback.
- Existing project and dependency preservation.
- Portable ZIP extraction and execution.

If a target cannot run in the current environment, implement CI tests and report that target as NOT TESTED until verified.

Do not automatically publish a release, tag or push external changes.

==================================================
PHASE 9 — BENCHMARKING AND OPTIMIZATION
==================================================

Use identical workloads and exact output checksums.

Benchmark:
- Native DNA compilation and runtime.
- Python package execution.
- Go module execution.
- Rust crate execution.
- Cold startup, warm-call latency and throughput.
- Small and large arrays.
- Binary IPC versus legacy IPC.
- Batch processing versus individual calls.
- Shared-memory transport versus copying.
- CPU utilization and full process-tree RSS.
- Long-running memory stability.

Record hardware, software versions, test parameters, repetitions, median, variability and raw results.
Distinguish compiler time from execution time.
Do not make unsupported claims about speed relative to Blood, Rattle, Python, Go or Rust.

Use measured bottlenecks to prioritize optimization, then rerun benchmarks.

==================================================
PHASE 10 — DEVELOPER EXPERIENCE
==================================================

Improve VS Code support where feasible:
- DNA syntax highlighting and semantic tokens.
- Imported package discovery.
- Binding-aware autocomplete.
- Function signatures and documentation.
- Navigation and diagnostics.
- Ownership error explanations.
- Debugging integration where supported.

Improve CLI help, package diagnostics, Doctor and readable runtime errors.
Keep existing commands and compatibility.

==================================================
PHASE 11 — DOCUMENTATION AND FINAL DELIVERY
==================================================

Update README, SETUP.md, language reference, package guide, architecture documentation, interoperability guide, security model, roadmap and release notes.

Deliver:
- Working compiler/runtime source.
- Generic package manager and bindings.
- Existing and new runnable examples.
- Complete tests and actual logs.
- Benchmark scripts and raw data.
- Compatibility matrix: PASS / FAIL / UNSUPPORTED / NOT TESTED.
- Security and production-readiness report.
- Installable artifacts where build and verification succeed.
- TODO.md, PROGRESS.md and VERIFICATION.md.

FINAL ACCEPTANCE CRITERIA
1. Existing v0.5.5 programs remain compatible.
2. New compatible packages work without compiler-core modifications.
3. Python, Go and Rust execute together inside one DNA program.
4. Real TensorFlow, PyTorch, OpenCV and scikit-learn tests pass.
5. Multidimensional CPU tensor exchange is validated.
6. GPU capability is tested on hardware or marked NOT TESTED.
7. Cross-platform integration results are independently documented.
8. Clean online installation, offline replay and runtime updates are verified separately.
9. Ownership, runtime failure and cleanup regressions pass.
10. Performance claims match actual benchmark evidence.

Run the complete final test suite, fix remaining reproducible defects and verify build artifacts.

Never falsely declare 100% completion or production readiness.
If something is blocked, report the exact limitation, supporting evidence and next action.
