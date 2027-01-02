# Native module verification

Baseline 6aa8f90. GitHub run 53279294981 succeeded before these changes. Windows local python -m unittest discover -s tests -p test_hardening.py passed 9/9. Prior v0.6.0 verification files remain unchanged.

- Task 1 verified. docs/modules.md, dna/indent.py and dna/compiler.py define leading imports, pub def, qualified AST nodes and source locations. Grammar tests 2/2, existing polyglot Frontend 4/4 via unittest discovery.

- Task 2 verified. dna/modules.py passed graph tests for nested diamond order, cycles and missing chains, file/depth caps, UTF-8 directory, alias roots, hard links, case and escaping junctions. Corrected an initial test fixture encoding problem. 5/5 via python -m unittest discover -s tests -p test_modules.py.

- Task 3 verified. dna/modules.py bind and compiler function scopes enforce namespace separation, export visibility and entry uniqueness. 7/7 module tests passed, including two private helpers of the same name.

- Task 4 verified. examples/universal/mixed.dna and mathlib.dna ran real NumPy, Pandas, Go and Rust, yielding 42. Fixed a named-tuple signature being rewritten as a plain tuple. DNA_UNIVERSAL=1 test_universal.py -k mixed passed success, failed Go call exit 70 with balanced cleanup, unchanged lock.

- Task 5 verified. dna/compiler.py and tests/test_modules.py. 10/10 passed covering UInt64, Float32, Map, wrong signatures, moved owners, conflicting borrows, escapes, bounds and overflow. Pure projects now unwind native caller frames and return 71 on failed guards.

- Task 6 verified. examples/modules/main.dna, calculator.dna, utils.dna printed 30 via LLVM and rebuilt C launcher. Linking.test_cli_and_ir passed nested diamond -O0/-O3 run and build from another directory with empty runtime PATH, one shared definition and no adapter calls. Doctor executed same snapshot and returned 30, existing Doctor tests 7/7.

- Task 7 verified. dna/module_cache.py, doctor.py, vscode-dna and tests/test_modules.py. Windows module suite 14/14 including corrupt entries, parallel builds and transitive changes. powershell -File verification/editor-test.ps1 passed VS Code 1.151.1 after fixing drive-letter comparison. See verification/modules/editor.log. Native debugger launch only, no DNA source mapping.

- Task 8 in progress. Run 53293955187 job 165044451347 failed test_cli_and_ir after successful linking when redirected cp1252 stdout rejected a Bengali output path. Reproduced under Python 3.12. Fixed the build message fallback in dna/__main__.py and forced the regression test through this encoding. py -3.12 -m unittest discover -s tests -p test_modules.py -k Linking passed. Recheck all six jobs on the follow-up commit.

## Acceptance on 9cf7f75335279f04811fa62dba1277927243b4e8

The [feature branch run](https://github.com/Tanvir-yzu/DNA_Programming_Language/actions/runs/53294162336) uses Python 3.12. Logs under [verification/modules](verification/modules/) are extracts. Each hosted extract starts with the full job URL and Git revision. Native jobs exclude opt-in worker suites. Integration jobs set both DNA_INTEGRATION and DNA_UNIVERSAL to 1 and resolve fresh platform locks before replay. OS-specific skips remain visible in the extracts.

### Local Windows x64

Python 3.14.6 and Clang 23.1.7. Run from the repository after setting up the existing polyglot and universal examples. Use isolated test profiles for the editor. No installation on the developer machine.

~~~powershell
$env:DNA_INTEGRATION="1"
$env:DNA_UNIVERSAL="1"
python -m unittest discover -s tests -v
python benchmarks/modules.py
powershell -NoProfile -ExecutionPolicy Bypass -File verification/editor-test.ps1
$env:DNA_ASAN="1"
$env:Path="$(clang -print-resource-dir)\lib\windows;$env:Path"
python -m unittest discover -s tests -p test_modules.py -k Safety -v
python -m unittest discover -s tests -p test_universal.py -k mixed -v
~~~

- [Local discovery](verification/modules/windows.log) ran 128 tests, 127 passed, 0 failed, 1 skipped (Linux allocation wrapper). This includes 1,000 deterministic frontend mutations with seed 610. The harness accepts a compiled program or a controlled CompileError. It does not execute mutated programs.
- [Native ASan](verification/modules/asan-native.log) passed 3/3 safety tests. This includes rejection cases checked at compile time and instrumented native executions for typed calls, successful reads, bounds failures and overflow. [Mixed ASan](verification/modules/asan-mixed.log) passed 1/1 with valid and failed calls. Instrumentation covers emitted LLVM functions and applicable Clang inputs. Worker interpreters, third-party packages and Rust internals were outside this sanitizer run. No formal safety or leak-freedom claim.
- A separate stress check rebuilt an entry printing two strings and a changing integer 138 times against the same library. All cached IR matched fresh lowering byte for byte. The cache retained 128 entries. The library missed on iterations 0 and 128 because eviction uses write time. The initial assumption that an unchanged library would always remain cached was incorrect. Cached and bypassed runs produced identical output. Doctor JSON identified a deliberate return mismatch in words.dna on line 2.
- [VS Code host](verification/modules/editor.log) passed activation, member completion, hover, signature help, two definition hops, diagnostics and repair, plus a native debug launch. The host used the development extension. The packaged VSIX was separately checked for ZIP integrity and exact JavaScript, grammar and manifest contents.
- [Local artifact hashes](verification/modules/artifacts.log) come from a clean git archive of 9cf7f75, native/build-native.cmd, python .github/scripts/package_windows.py and installer/build.ps1 with Inno Setup and vsce 3.6.2. The portable archive ran the three-file sample. GetShortPathNameW returned a real NTFS alias in the checkout and the staged CLI ran it from another directory. The launcher refused to overwrite an existing executable on a repeat invocation. A fresh output directory passed. The installer is unsigned locally. CI checks its own separately built files. Authenticode reporting on the hosted workflow is restricted to main.
- [Timing data](verification/modules/timings.jsonl) cover five fresh home directories, two -O2 builds in each and checked output. See [method and limitations](docs/modules.md#incremental-builds).

### Hosted results

Each cell shows passed / failed / skipped in 128 discovered tests. Counts overlap between suites. All 15 module tests ran in every job.

| Target | Native | Universal with real workers |
|---|---|---|
| Windows x64 | [116 / 0 / 12](verification/modules/native-windows.log) | [127 / 0 / 1](verification/modules/universal-windows.log) |
| Linux x64 | [115 / 0 / 13](verification/modules/native-ubuntu.log) | [126 / 0 / 2](verification/modules/universal-ubuntu.log) |
| macOS arm64 | [114 / 0 / 14](verification/modules/native-macos.log) | [125 / 0 / 3](verification/modules/universal-macos.log) |

All three cache-only replays ran pkg install --offline --allow-build, pkg doctor, main, extended, collections and mixed. Each mixed run printed 42. Both original and copied locks were unchanged and the temporary tree was removed. Windows resolved the RUNNER~1 path and macOS resolved /var to /private/var. The Windows CPU lab and portable check passed.

The [disposable Windows job](https://github.com/Tanvir-yzu/DNA_Programming_Language/actions/runs/53294162336/job/165045233992) verified both SHA-256 digests, previous runtime upgrade and rollback to 0.5.5, repeated installer upgrades, PATH and association registration, project preservation, command and HTTP checks, uninstall and PATH restoration. The publish job was skipped. No tag, release or main branch update is part of this milestone.

- Task 8 verified. All six jobs passed at 9cf7f75 in [run 53294162336](https://github.com/Tanvir-yzu/DNA_Programming_Language/actions/runs/53294162336). See MODULE_VERIFICATION.md for platform counts, artifact checks, sanitizer scope, cache measurements and skip reasons. No pending module tasks. Ready for owner review on feature/native-modules.
