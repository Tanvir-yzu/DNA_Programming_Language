# Verification ledger
Windows 11 x64, Intel i7-13620H, 10 cores, 16 logical processors, 15.7 GiB RAM. NVIDIA RTX 4050 Laptop 6141 MiB, driver 621.47. CPython 3.14.6 for the legacy projects. ML uses CPython 3.12. Go 1.26.5, rustc and Cargo 1.100.1, Clang 23.1.7 from the installed LLVM bin directory, Node 24.18.0. Original dependencies in examples/polyglot/dna.lock and examples/universal/dna.lock.

## Baseline before implementation

Original commit 71570dec8d1f5e3d8ae362f6de4843baec0aa241. The existing root main.dna has separate user changes and is excluded from release staging. The indentation lexer feeds the typed tuple AST and LLVM emitter. Native C dispatch retains a separate restricted bootstrap. The generated bridge is synchronous, with JSON vectors, no tensor shape in Heap and no unsigned types. Python introspection handles only simple signatures. Go lacks contexts and Rust worker calls are synchronous. Release CI does not depend on the universal matrix. The editor extension is grammar-only. The web server compiles trusted handlers independently. The updater verifies Windows archives and the installer mutates user registration. Use a disposable runner for actual installer testing.

- 2027-01-01 21:48 1A **COMPLETED** Original discovery with DNA_INTEGRATION and DNA_UNIVERSAL enabled: 100 passed, one Linux-only skip in 101.272 s. Audit and dependency plan in VERIFICATION.md and TODO.md. See verification/baseline.log.
- 2027-01-02 01:54 4A **COMPLETED** verification/before.jsonl has one common SHA256 across twelve fresh executions, 2000 iterations per run on Windows.
- 2027-01-02 02:01 2A **COMPLETED** Extended discovery for required keyword-only annotations, checked result and argument conversions and receiver validation. Three targeted tests passed including actual Python exception and incompatible results. Explicit signatures remain necessary for opaque functions.
- 2027-01-02 02:03 2B,2C,6C **COMPLETED** Online lab installation resolved github.com/samber/lo and crates.io serde_json with default TLS, Cargo metadata and checksum checks. main.dna executed generic sum, fmt variadic interface, context, enum, struct, trait-bound async output 42. timeout and panic each exited 70 with live=0 workers=0. Cooperative Rust futures only.
- 2027-01-02 02:07 2D,3B,3D,3E,4B,4C,4D,7A,7B,7C,7D,7E **COMPLETED** Lab verification matched actual outputs across all eight packages, Go and Rust, including uint8 images, rank-two float32 activation inference, structured outputs, variadic List, enum, Result and Option. CuPy on RTX 4050 returned 60 after validated roundtrip. V2/V3 science and bulk matched, two 131072 byte read-only worker mappings. V3 is receipt-selected for Python, Go/Rust retain v2. See verification/lab.log.
- 2027-01-02 02:10 3A,3C,5A,5B,7F,9B **COMPLETED** Dense and scalar executables passed. verification/guards.log records nine failing runtime checks with balanced cleanup. verification/asan.log covers worker failures and nested lifetimes. stress executed 3000 iterations per run, including 30000 RPCs counting drops, with three process-tree RSS traces in verification/transport.jsonl. Sampled RSS is not a leak proof.
- 2027-01-02 02:10 6B,9A **COMPLETED** Clean fresh offline reconstruction of universal project succeeded using only caches, sources and original lock. Receipts record toolchains. Three repetitions per benchmark in verification/after.jsonl and transport.jsonl. Mapped 512 KiB slower than binary in this run, so mapping now requires explicit DNA_MAP=1.
- 2027-01-02 02:10 8B,8D **NOT TESTED** Linux and macOS hardware and a disposable Windows installation runner are unavailable here. CI jobs require execution on those systems.
- 2027-01-02 02:13 10A,10B,10C **COMPLETED** VS Code 1.151.1 isolated extension host passed activation, completion, hover, definition, signature, semantic tokens, saved-file diagnostics and actual C++ native debug launch (verification/editor.log). LLVM has no DNA line mapping. Added package help, doctor hints and failure opcodes.
- 2027-01-02 02:17 5C,6A,8A,8C **COMPLETED** Final Windows suite includes package operations, conflict checks, worker corruption and bounded randomized tests. ASan lab and nine native failure paths passed. Workflow dependencies and YAML verified locally, see verification/checks.log. Real v0.5.5 runtime built from tag upgraded to 0.6.0 and rolled back with project hashes preserved. See verification/windows.log.
- 2027-01-02 02:20 11A **COMPLETED** Updated README, setup, examples, editor, language, package and roadmap documentation. docs/hardening-060.md records architecture, IPC, security, readiness, compatibility, unsupported capabilities and release notes. Local report links and calculated tables checked.
- 2027-01-02 02:20 11B **COMPLETED** Windows final discovery passed 109 of 110 with one Linux-only skip. Verified artifact SHA256, ZIP and VSIX source matches, real upgrade and rollback, editor, ASan, offline replay and measurement equivalence. Extended one-million-request run completed in 35.20 s. See verification/README.md and dist/hardening-060. Installer unsigned. No external publication. Outstanding platform gates are 8B and 8D.

## Historical checkpoint before Windows replay repair

35/37 verified (94.6%). Development took place on feature/hardening-060. The original main.dna working copy is excluded from the v0.6.0 main update. The commit marker [skip release] keeps the test jobs enabled and skips automatic tagging and publication for this push. Windows artifacts are local under dist/hardening-060. The setup executable is unsigned.

- 8B needs actual Linux x64 and macOS results from the native and universal matrices. WSL has no installed subsystem on this machine. Record the Linux allocation-wrapper result too.
- 8D needs a disposable Windows runner for installer/test-install.py including user PATH changes and uninstall. The successful portable upgrade used a private temporary directory. The Windows build and installer checks can also run on a non-main workflow dispatch. Local YAML checks confirmed that the release job remains gated to main and unchanged by this dispatch option. No remote run was started.

Implementation locations include dna/compiler.py and ownership.py for native values, bindings.py and dynamic_worker.py for API contracts, go_gen.py and rust_gen.py for wrappers, backend.py and rpc_source.py for transport, packages.py for receipts and conflicts, and vscode-dna/extension.js for the editor. See verification/README.md for the individual checks and docs/hardening-060.md for limitations.
- 2027-01-02 17:17 8B **COMPLETED** Run 53180890987, commit f51fed8. Native Ubuntu 164684138887 and macOS 164684139298 passed. Universal jobs 164684139248 and 164684139261 passed fresh resolution, offline replay and 110 tests with 2 and 3 skips respectively. Linux allocation wrapper passed.

## Windows replay repair

[Job 164684139440](https://github.com/Tanvir-yzu/DNA_Programming_Language/actions/runs/53180890987/job/164684139440) failed after Go verification. The complete 962-line log shows both RUNNER~1 and runneradmin. CPython 3.12.10 raised CalledProcessError at offline_replay.py line 37 when python -m dna pkg install --offline --allow-build exited 1. The underlying ValueError was "expected local crate inside project" for rust:dna_stats = path:stats, before offline Cargo execution. No TLS, cache or checksum error preceded it.

On Windows, a junction named RUNNER~1 targeting runneradmin under a temporary path containing spaces reproduced the same failure and exit code. The volume did not emit short names, so the junction supplied an equivalent path alias. The old check compared a resolved crate to a lexical project path. The generator now canonicalizes its work root and shares the containment check with installed-project verification. A regression test accepts the alias and rejects both external junctions and missing manifests. Offline replay checks both lockfiles byte for byte. Hosted installer verification now includes the digest-pinned v0.5.5 installer, runtime rollback, setup upgrade and reinstall. Publication requires an explicit owner dispatch after the test matrices pass.

Local aliased replay passed with the same universal lock SHA-256 before and after (170db2773a35314c90c78407ccdb55d36651dc075220a7708421d98635d4344a). The first hosted regression setup hit WinError 183 at junction creation in job 164992292031 because NTFS provided the short name automatically. The test now uses that actual alias, checks samefile, and creates a junction only when the alias is absent. All containment assertions remain enabled.
- 2027-01-02 17:26 6B **COMPLETED** Windows job 164992292475 separately passed fresh dependency resolution at 09:22:55 UTC and clean offline replay at 09:25:06 UTC. Windows alias logs verification/windows-replay-before.log and windows-replay-after.log show the original exception and repaired install, doctor, all three examples, unchanged locks and cleanup.
- 2027-01-02 17:31 8D **COMPLETED** Hosted Windows job 164994978399 passed digest-pinned 0.5.5 setup, 0.6.0 runtime activation and rollback, setup upgrade, reinstall, one PATH entry, HTTP, uninstall, PATH restoration and project preservation. Downloaded windows-x64 and rechecked both SHA-256 values and ZIP integrity independently. Installer Authenticode status NotSigned.
- 2027-01-02 17:36 11B **COMPLETED** Run 53277733891 at 93f84fa passed all six native and universal jobs. Fresh resolution, clean cache-only rebuild, scientific CPU tests, hosted installer lifecycle and both artifact digests verified. Publication skipped. See VERIFICATION.md for job links and exact counts.

## Final platform verification

**37/37 roadmap items verified.** [GitHub Actions run 53277733891](https://github.com/Tanvir-yzu/DNA_Programming_Language/actions/runs/53277733891) tested commit 93f84fa on Ubuntu 26.04 x64, macOS 26 arm64 and Windows Server 2025 x64. All six test jobs passed and the release job was skipped. This percentage measures the defined backlog. It does not certify every package or deployment.

| Job | Passed | Skipped | Suite seconds |
|---|---:|---:|---:|
| [test (macos-latest)](https://github.com/Tanvir-yzu/DNA_Programming_Language/actions/runs/53277733891/job/164994978261) | 98 | 13 | 51.470 |
| [test (ubuntu-latest)](https://github.com/Tanvir-yzu/DNA_Programming_Language/actions/runs/53277733891/job/164994978055) | 99 | 12 | 18.566 |
| [test (windows-latest)](https://github.com/Tanvir-yzu/DNA_Programming_Language/actions/runs/53277733891/job/164994978399) | 100 | 11 | 46.956 |
| [universal / integration (macos-latest)](https://github.com/Tanvir-yzu/DNA_Programming_Language/actions/runs/53277733891/job/164994978499) | 108 | 3 | 102.087 |
| [universal / integration (ubuntu-latest)](https://github.com/Tanvir-yzu/DNA_Programming_Language/actions/runs/53277733891/job/164994978338) | 109 | 2 | 47.903 |
| [universal / integration (windows-latest)](https://github.com/Tanvir-yzu/DNA_Programming_Language/actions/runs/53277733891/job/164994978327) | 110 | 1 | 62.591 |

Each job discovered 111 tests. Native runs omit integration cases. Platform-specific skips remain visible in the job logs. Linux passed the allocation wrapper. Windows passed the real short-name regression, scientific CPU lab, package and installer checks. The separate local Windows suite passed 110 of 111 tests with the Linux-only allocation test skipped.

All three universal jobs resolved fresh dependencies before copying source, lock and registry caches to a new directory with spaces. The Windows job logged RUNNER~1 resolving to runneradmin. Offline install, package doctor and main.dna, extended.dna and collections.dna passed. Both lockfiles matched byte for byte and the temporary tree was removed. [Local failure](verification/windows-replay-before.log) and [local repair](verification/windows-replay-after.log) document the junction reproduction.

The disposable Windows job verified the pinned v0.5.5 installer, runtime upgrade and rollback, v0.6.0 installer upgrade, reinstall, PATH and association changes, HTTP checks, user file preservation and uninstall. The windows-x64 artifact was downloaded and rehashed independently. Authenticode reported NotSigned. SHA-256 values below apply to this run only.

~~~text
f73bb82b9a1c257700eaa5fa8f771255c32ac731df1ba4742ba01fb12bed5036  DNA-0.6.0-windows-x64.zip
a2847f259fbe6e0f0da14b9799498b28405440d5e034eb245cdabb17148b2a55  DNA-Setup-0.6.0-windows-x64.exe
~~~

No tag or public release was created. Pushes run the tests without publishing. Release requires an explicit owner dispatch on main with publish enabled and all test dependencies passing.
