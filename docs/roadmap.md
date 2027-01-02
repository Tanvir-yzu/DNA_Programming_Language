# Roadmap — performance and correctness

| Milestone | Work | Evidence gate |
|---|---|---|
| 0.1 experimental core | Typed expressions, control flow, checked integers, native LLVM compiler | Native unit/integration tests |
| 0.2 modern layout (implemented) | Python-style syntax, statically typed locals, owned bounds-checked stack buffers | Native positive and negative tests |
| 0.3 ownership core (implemented) | Runtime-sized heap vectors, same-block move, lexical borrows, deterministic normal-exit cleanup | Native positive/negative tests, allocation-balance audit |
| 0.4 core general-purpose | Floats, resizable vectors, structs, enums, result types, robust diagnostics | Negative tests, differential tests, sanitizer builds |
| 0.4 compiler architecture | Typed HIR / MIR, stable backend interface, source maps, deterministic builds, incremental caching | Measured cold and incremental builds; semantic conformance |
| 0.5 memory / verification | Define value/reference semantics and ownership, lifetimes, contract syntax, formal MIR semantics, proof checking | Machine-checked theorems with explicit trusted base; fuzzing |
| 0.6 ecosystem | std collections, files, networking, package manager, C ABI, VS Code/LSP | Native Windows/Linux/macOS CI, integration tests |
| 0.7 application domains | GUI, web, async, ML interoperability | Real applications and performance profiles |
| 1.0 stable | Semantic versioning, migration, ABI and conformance | Security review, compatibility and benchmarks |

Inspiration:
- Blood language: https://blood-lang.org/
- Rattle's official research implementation: https://github.com/anthropics/rattle
- LLVM: https://llvm.org/docs/LangRef.html

Rattle's verified compiler and formal development are substantially beyond this prototype. Its stated speed goals are not measured DNA results. A future benchmark should pin versions and hardware, verify identical workloads and output, measure debug/release compile latency, incremental compilation, runtime and memory, publish repeated samples, and compare only after implementing equivalent semantics. No assertion that this project equals or outperforms either language is made.

- v0.4 bootstrap milestone: native DNA-written source-to-C compiler subset reaches a reproducible fixed point. Next port formal grammar, typed AST, ownership and LLVM code generation into DNA before advertising complete self-hosting.

- v0.5: native CLI adapter, direct run/build/check/emit-c, no Python for bootstrap mode; full self-hosting remains the next compiler milestone.

## DNA Web TODO

These features are planned for future work. The current development server does not include a database layer.

### SQLite, models and migrations

- [ ] Configure SQLite in `settings.dna` with `db.sqlite3` as the default database.
- [ ] Support `model` declarations in `models.dna` with `AutoField`, `String`, `Email`, `Int` and `DateTime` fields, length limits, unique constraints and automatic timestamps.
- [ ] Generate versioned files in `migrations/` from model changes with `dna makemigrations`.
- [ ] Apply pending migrations with `dna migrate` and track applied versions in the database.
- [ ] List applied and pending migrations with `dna showmigrations` and undo reversible changes with `dna rollback`.
- [ ] Add ORM methods for `create`, `all`, `filter`, `update` and `delete` using parameterized queries.
- [ ] Test a database-backed web app, including schema upgrades, rollback and CRUD operations.

### Project tools and additional databases

- [ ] Add `dna startproject` and `dna startapp` with models, views, routes, settings, migrations, templates and static files.
- [ ] Let `dna serve` discover the project entry point from its settings.
- [ ] Add `dna dbshell` and `dna createsuperuser`.
- [ ] Add PostgreSQL support and run the ORM and migration tests against it.
- [ ] Add MySQL support and run the same tests against it.

## DNA Cross-Platform UI TODO

### Shared core before the first backend

- [ ] Add compiler support for modules, widget objects, named arguments and event callbacks.
- [ ] Define a platform-independent `ui` API for apps, screens, windows and reusable components.
- [ ] Define the backend interface for creating, updating and releasing native widgets. Keep platform-specific handles out of application code.
- [ ] Specify ownership and cleanup rules for widgets, state subscriptions and callbacks when a screen closes.
- [ ] Build a responsive layout engine with rows, columns, alignment, spacing and resizing.
- [ ] Route mouse, keyboard and touch input through a shared event system.
- [ ] Implement reactive `ui.State` updates and test them with a counter app.
- [ ] Share theme settings, animation timing and reduced-motion preferences across backends.

### Platform integration and developer tools

- [ ] Implement the [Windows backend](#dna-native-ui-todo) first, then reuse the interface for [Android](#dna-android-todo), Linux and macOS.
- [ ] Add a UIKit backend for iOS and a WebAssembly backend with DOM controls for the web.
- [ ] Add `dna build` targets for `--windows`, `--android`, `--linux`, `--macos`, `--ios` and `--web`. Document SDK, packaging and signing requirements for each.
- [ ] Run the same counter app on every target and verify layout, input, state updates and cleanup without changing the app source.
- [ ] Add hot reload for UI development.
- [ ] Build a visual designer for reusable DNA UI components.

## DNA Native UI TODO

### First milestone — Windows

- [ ] Map the shared `ui.App`, `ui.Window` and `app.run()` API to Win32.
- [ ] Connect the DNA compiler to a native C or C++ runtime using the Win32 API.
- [ ] Implement window creation, resizing, the event loop and cleanup on close.
- [ ] Add text labels, buttons, text inputs, click handlers and alert dialogs.
- [ ] Add `dna new myapp --ui` to generate a starter project.
- [ ] Test `dna run main.dna` and `dna build main.dna -o myapp.exe` with a sample app whose button opens an alert.
- [ ] Verify that the compiled app runs without Python, Electron or a browser.

### Controls and appearance

- [ ] Add checkboxes, dropdowns, sliders and native file dialogs.
- [ ] Support resizable layouts, images, icons and light and dark themes.
- [ ] Add animations that respect the system's reduced motion preference.

### Other desktop platforms

- [ ] Implement the same UI API on Linux with GTK and test the starter app.
- [ ] Implement the same UI API on macOS with AppKit and test the starter app.

## DNA Android TODO

### First milestone — run a native Android app

- [ ] Add `dna new myapp --android` to generate a Gradle project with an Android activity and a DNA entry point.
- [ ] Cross-compile DNA code into an ARM64 shared library using LLVM and the Android NDK.
- [ ] Connect the library to Android through JNI and handle activity lifecycle events.
- [ ] Implement screens, columns, text, buttons and toast messages using the shared DNA UI API and native Android controls.
- [ ] Add `dna run --android` and test a button that displays a toast on an emulator and a physical device.

### UI and device features

- [ ] Support Material Design themes, touch gestures and animations.
- [ ] Add camera, photo picker and location APIs with permission handling.
- [ ] Integrate SQLite for local storage and an HTTP client for REST APIs.
- [ ] Support push notifications and notification permissions.

### Packaging and release

- [ ] Add `dna build --apk` and verify installation on a device.
- [ ] Add `dna build --aab` and validate a signed release bundle for Google Play.
- [ ] Document SDK and NDK setup, app versioning and signing without storing credentials in source control.

## Windows Installer and WinGet TODO

### Windows installer

- [x] Build a versioned Windows x64 installer with Inno Setup. Include the native CLI, Python frontend, examples and files required by `doctor` and `serve`.
- [x] Locate the Windows frontend relative to the extracted CLI so DNA works outside the original source tree.
- [x] Detect Python, LLVM, MSVC Build Tools and the Windows SDK. Offer automatic installation through WinGet without bundling vendor dependencies.
- [x] Offer PATH registration, optional `.dna` file association and optional VS Code extension installation.
- [ ] Support upgrades and uninstall while preserving user projects and unrelated PATH entries.
- [ ] Test installation on a clean Windows machine. Verify `dna --version`, `run`, `build`, `doctor` and `serve` from another directory.

### GitHub Releases and WinGet

- [x] Publish numbered Windows x64 releases with Setup, ZIP, checksums and build provenance for tested pushes to `main`.

- [ ] Run tests and build the compiler and installer in GitHub Actions on version tags.
- [ ] Sign the installer, verify its signature and generate a SHA-256 checksum for the signed file.
- [ ] Publish the installer and checksum to GitHub Releases and link the download from the DNA website.
- [ ] Confirm an available package ID (`Tanvir.DNA` is proposed). Generate and validate a WinGet manifest using the versioned installer URL and checksum.
- [ ] Submit the manifest to the WinGet community repository and track validation and review.
- [ ] Verify `winget install`, `winget upgrade` and `winget uninstall` and automate manifest update submissions for future releases.



## 🧬 DNA Programming Language — Updated TODO List (Polyglot v0.4)

### Phase 1 — Core & Safety ✅
- [x] Python-style syntax, LLVM native compilation
- [x] Ownership, move ও borrow checking
- [x] Integer overflow ও bounds checking
- [x] Foreign error memory cleanup
- [x] Float64 scalar support
- [x] Typed Float64 stack ও heap arrays
- [ ] Multidimensional arrays ও tensors
- [ ] Native trap cleanup, try/catch ও recoverable errors
### Phase 2 — Polyglot & Package Manager
- [x] Python, Go, Rust-এর নির্দিষ্ট adapter
- [x] Automatic project-specific Python venv
- [x] dna init, dna add, dna env, dna run
- [x] Package version pin ও SHA-256 verification
- [ ] Official native CLI integration
- [ ] Arbitrary pip, Go ও Cargo packages
- [ ] dna remove, dna update, dna install, dna list
- [ ] Universal dna.toml ও dna.lock
- [ ] Dependency conflict resolution ও offline cache
### Phase 3 — AI & ECG Integration
- [x] Native Float64 mathematical operations
- [x] Synthetic ECG processing ও NumPy numerical comparison
- [x] Bulk array input processing
- [x] RR interval ও BPM calculation from supplied peaks
- [ ] Generic NumPy array ও PyTorch tensor interoperability
- [ ] Shared-memory Python/Go communication
- [ ] Safe zero-copy data transfer
- [ ] Real ECG dataset benchmark
- [ ] Cardiac Rhythm Analysis Platform integration
- [ ] Model accuracy ও performance evaluation
### Phase 4 — Testing & Optimization
- [x] 47/47 integration tests
- [x] 146/146 scoped memory-safety checks
- [x] 56/56 synthetic ECG numerical comparisons
- [x] Bulk input latency 26.7% reduction in tested workload
- [ ] Cross-platform fuzz testing
- [ ] Multithreading ও worker recovery
- [ ] Fair benchmarks vs Python, Rust ও Go
### Phase 5 — Production Release
- [ ] Windows native integration ও DLL support
- [ ] Linux/macOS full compatibility verification
- [ ] VS Code autocomplete, LSP ও debugger
- [ ] GitHub Actions CI/CD
- [ ] Installer ও package manager release
- [ ] Official repository integration ও documentation

## 0.6.0 verification status

The [Windows development report](hardening-060.md) supersedes the earlier ecosystem forecast. The [hosted platform and installer checks](../VERIFICATION.md#final-platform-verification) passed with publication disabled. Future investigations include sustained worker RSS growth, native source-level debug information, device-specific backends and binary transport for generated Go and Rust calls.

[Native multi-file work](modules.md) is tracked separately in [MODULE_TODO](../MODULE_TODO.md) and [MODULE_VERIFICATION](../MODULE_VERIFICATION.md).
