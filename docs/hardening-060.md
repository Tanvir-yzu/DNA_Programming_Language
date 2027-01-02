# DNA 0.6.0 development release notes

This local build extends the LLVM frontend, generated worker adapters and VS Code tools. It remains experimental. All six [platform jobs](../VERIFICATION.md#final-platform-verification) passed on 93f84fa. No release has been published.

## Compatibility

| Status | Scope | Evidence or limit |
|---|---|---|
| PASS | Windows 11 x64 native bootstrap, LLVM, existing v1 and v2 projects | [Suite](../verification/suite.log), 109 passed, one Linux-specific skip |
| PASS | NumPy 2.2.6 and Pandas 2.3.3 | Arrays, reductions, Series construction and export |
| PASS | SciPy 1.16.3 and scikit-learn 1.7.2 | Exact factorial and deterministic decision tree fit, prediction and training score |
| PASS | PyTorch 2.10.0 and TensorFlow 2.20.0 | CPU Float32 linear, matrix multiplication and activation exchange |
| PASS | OpenCV headless 4.12.0.88 and Pillow 12.0.0 | Generated uint8 image, flip, contiguous conversion and image width |
| PASS | CuPy CUDA 12.x 14.0.1 | RTX 4050 Laptop, driver 621.47, upload, device addition and download. CuPy warned about CUDA_PATH but the driver and wheel libraries worked |
| PASS | Go and Rust workers | Go lo v1.49.1, typed wrappers, Rust local lab_stats and crates.io serde_json 1.0.157. [Lab output](../verification/lab.log) |
| PASS | Rebuild with caches and no dependency network | [Fresh universal project replay](../verification/replay.log) |
| PASS | VS Code 1.151.1 | [Isolated host](../verification/editor.log), native debugging with Microsoft C/C++ |
| PASS | Windows packaging | [Portable build, installer build, prior runtime upgrade and rollback](../verification/windows.log) |
| UNSUPPORTED | Arbitrary ABI calls, inferred Rust lifetimes, full async runtimes, native source breakpoints | Use reviewed bindings and native disassembly where appropriate |
| PASS | Ubuntu x64, macOS arm64, Windows x64, installer upgrade, PATH restoration and uninstall | [Hosted verification](../VERIFICATION.md#final-platform-verification) |
| NOT TESTED | Other package versions and APIs, Torch and TensorFlow GPU execution | GPU evidence covers CuPy only |

The [lab](../examples/lab/README.md) includes expected outputs and failure cases. The GPU project has a separate [setup](../examples/cuda/README.md). Accuracy is measured on the training set. No model-quality claim follows from this test.

## Architecture and IPC

The compiler lowers typed operations to LLVM IR. Native owners free at lexical exit, including guard failure. The linked Rust bridge starts workers lazily and retains one process per active generated language. Legacy adapters can use separate workers. Native execution has no tracing collector. CPython and Go retain their own runtimes.

V1 adapters are unchanged. Generated Go and Rust workers and older Python installations use v2. Rebinding installs a Python worker accepting v2 and v3. The bridge reads the capability from the local receipt at build time and verifies receipt identity before launch. Set DNA_IPC=2 to force the legacy framing. There is no speculative retry. The v3 header retains the v2 length, request ID, opcode and status scheme. Numeric fields are little-endian 64-bit words, including checked booleans and handle IDs. Nonempty numeric vectors are contiguous words with bounded length. Text and structured values retain the existing UTF-8 encodings. Big-endian hosts use v2.

With DNA_MAP=1 and a reviewed mapped function, a numeric input of at least 65536 bytes can use a private temporary file. The host writes a snapshot and closes it before sending a decimal file identifier with tag 134 or 135. The Python worker opens a read-only NumPy mapping, validates size and alignment, and uses the view during the synchronous call. The host attempts deletion after the reply and retries retained files after shutdown. Failed creation uses binary input. The view avoids a second worker-side array copy. The host still writes a snapshot and numeric results return by copy. There is no shared mutable native heap or end-to-end zero-copy guarantee.

## Security and readiness

Use trusted projects and reviewed dependencies in private directories with a private temporary directory. Processes separate runtimes and failure domains. They are not a security sandbox. Imports, inspection, build scripts and native packages execute with account privileges. Hashes detect changes relative to a trusted lock. They cannot establish that a new dependency is benign. Offline mode controls the dependency tools only. No formal memory-safety, arbitrary native library safety or descendant-process containment claim is made.

Native transforms cap rank at eight and element count at one million. Wire frames have a stricter byte budget. Workers limit handles and the host accounts for interned text. Foreign allocations can exceed these limits. Errors stop the invocation. Already performed external effects cannot be rolled back by DNA. Re-run manually after diagnosing failures. A host crash can leave temporary mapping files. The Windows artifacts are unsigned. Check SHA256SUMS.txt and keep backups of projects and locks. Runtime rollback does not revert project files.

ASan covered instrumented LLVM adapter paths, including [failure guards](../verification/guards-asan.log) and [scientific calls](../verification/lab-asan.log). Third-party binaries were not rebuilt under ASan. Randomized tests run 1000 deterministic cases per parser, catalog and frame path. The Linux allocation wrapper remains untested locally. See the [measurement report](../verification/README.md) for observed memory growth and timing variability.
