<h1 align="center">
  <img src="docs/banner.svg" width="100%" alt="DNA Programming Language">
</h1>

<p align="center">
  <strong>Python-style syntax · Static types · Native code via LLVM</strong>
</p>

## 0.6.0 development build

Try [native modules](docs/modules.md) with `python -m dna run examples/modules/main.dna`. The three source files compile into one program that prints `30`.

Try the checked [scalars](examples/scalars.dna) and [dense arrays](examples/dense.dna) with the LLVM frontend. The [CPU lab](examples/lab/README.md) runs scientific computing, classification, inference, image processing and repeated worker cleanup. [CUDA](examples/cuda/README.md) has a separate environment. Read the [release notes and compatibility report](docs/hardening-060.md) before installing dependencies.

~~~powershell
python -m dna run examples/scalars.dna
python -m dna run examples/dense.dna
~~~


<p align="center">
  <img src="https://img.shields.io/github/v/release/Tanvir-yzu/DNA_Programming_Language?style=flat-square&amp;color=53e5c2" alt="Latest release">
  <img src="https://img.shields.io/badge/status-experimental-b6a6ff?style=flat-square" alt="Experimental">
  <a href="https://github.com/Tanvir-yzu/DNA_Programming_Language/actions/workflows/test.yml"><img src="https://github.com/Tanvir-yzu/DNA_Programming_Language/actions/workflows/test.yml/badge.svg" alt="Native compiler tests"></a>
</p>

<p align="center">
  <a href="https://tanvir-yzu.github.io/DNA_Programming_Language/">DNA website</a> ·
  <a href="https://github.com/Tanvir-yzu/DNA_Programming_Language/releases">Downloads</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#local-web-server">Web server</a> ·
  <a href="#ownership-in-action">Ownership</a> ·
  <a href="docs/language.md">Language reference</a> ·
  <a href="docs/roadmap.md">Roadmap</a> ·
  <a href="README_BN.md">বাংলা নির্দেশিকা</a>
</p>

DNA is an experimental programming language that compiles to native executables. You declare function signatures, and the compiler infers local types. Each heap buffer has one owner, so DNA can free it when its scope ends without a garbage collector.

## [Releases](https://github.com/Tanvir-yzu/DNA_Programming_Language/releases)

[Latest Windows x64 release](https://github.com/Tanvir-yzu/DNA_Programming_Language/releases/latest) | [Release notes](https://github.com/Tanvir-yzu/DNA_Programming_Language/releases/latest/download/RELEASE_NOTES.md) | [Checksums](https://github.com/Tanvir-yzu/DNA_Programming_Language/releases/latest/download/SHA256SUMS.txt)

Download the **Windows x64 Setup EXE** and `SHA256SUMS.txt` from the same [latest GitHub release](https://github.com/Tanvir-yzu/DNA_Programming_Language/releases/latest). The installer is unsigned. Compare its SHA-256 value with the matching filename in the checksum file before opening it.

Setup checks for Python, LLVM, MSVC and the Windows SDK. Review the third-party terms before allowing automatic installation via WinGet. Open a new terminal and run `dna --version`. See [Windows installation](SETUP.md#windows-installer) for details.

The portable ZIP remains available for manual setup. Extract the whole ZIP and read `START-HERE.txt`.

Each push to `main` publishes a numbered patch release after the Windows, Linux and macOS tests and the Windows ZIP and installer checks pass. Pull requests and pushes to other branches do not publish releases.

## Update DNA

Run `dna update --check` to compare your version with the latest release. On Windows x64, run `dna update` and confirm with `y` to download and verify the CLI. Use `dna update --rollback` to restore the previous runtime offline.

If your CLI predates the updater, install the latest release once. See [update and recovery](SETUP.md#update-and-recovery) for scope and notification settings.

## Quick start

Choose a compiler and run the commands from the repository root.

| Compiler | Use it for | Requirements |
| --- | --- | --- |
| [LLVM frontend](#llvm-frontend) | Indented syntax, ownership checks and optimized native builds | Python 3.10+, Clang/LLVM 17+ and a native linker |
| [Native CLI](#native-cli) | Short scripts and brace syntax without Python | A C compiler |

> [!WARNING]
> Use `run` and `doctor` only on trusted files. Both commands execute native code. Use `doctor --check-only` to inspect a file without executing it.

### LLVM frontend

The [Universal Package Engine preview](docs/universal.md) reads project-specific bindings for Python distributions, Go modules and Rust crates. The [three-language demo](examples/universal/main.dna) builds a Pandas series, computes 72 with Go decimal arithmetic and serializes and checks the result with Rust. [Another example](examples/universal/extended.dna) copies a PyTorch tensor to DNA and formats numbers with Go and Rust. DNA keeps lexical ownership. The workers retain their own runtimes. See [setup](SETUP.md#universal-package-projects), [compatibility and safety](docs/universal.md) and [verification](docs/universal-verification.md).

The original [scalar](examples/polyglot/main.dna) and [tensor](examples/polyglot/tensor.dna) examples still use the [v1 adapters](docs/polyglot.md).

Start with [ownership.dna](examples/ownership.dna). The program fills a four-element buffer with `[1, 2, 3, 4]`, replaces the first value with `10` and prints **`19`**.

```sh
python -m dna --version
python -m dna check examples/ownership.dna
python -m dna run examples/ownership.dna
```

Python runs the compiler. The resulting executable runs independently.

<details>
<summary><strong>Build an executable, export LLVM IR or run the tests</strong></summary>

In Windows PowerShell with Clang, the Windows SDK and MSVC configured, run the following commands.

```powershell
python -m dna build examples/ownership.dna -O 3 -o ownership.exe
.\ownership.exe
python -m dna emit-ir examples/ownership.dna -o ownership.ll
python -m unittest discover -s tests -v
```

The local launchers also support the LLVM frontend. Try `.\dna.cmd run examples/modern.dna` on Windows or `sh dna.sh run examples/modern.dna` on Linux and macOS.

On Linux x86-64, the LLVM shared library and a system C linker can be used when Clang is unavailable. See the [setup guide](SETUP.md) for more details.

</details>

### Native CLI

The [main.dna](main.dna) script prints **`total 30`**. Semicolons are optional at the end of each script line.

```python
a = 10
b = 20
c = a + b
print("total"{c})
```

The [Rust-style example](examples/rust_style.dna) computes the same sum with immutable bindings. Both launchers supply the exit code for `fn main()`.

```rust
fn main() {
    let a = 10;
    let b = 20;
    let c = a + b;
    println!("{}", c);
}
```

**Windows PowerShell**

```powershell
.\native\build-native.cmd
.\bin\dna.exe --version
.\bin\dna.exe run main.dna
```

**Linux and macOS**

```sh
sh native/build-native.sh
./bin/dna --version
./bin/dna run main.dna
```

The native CLI supports short scripts and a restricted brace syntax. Its `check` command checks translation and C syntax only. Use the LLVM frontend for ownership and full type checks. See the [native CLI guide](native/README.md) for compiler settings and platform notes.

## Local web server

Run `dna serve server.dna` and open [127.0.0.1:8000](http://127.0.0.1:8000/). The [example](server.dna) serves an HTML calculator, [health check](http://127.0.0.1:8000/health) and [JSON sum endpoint](http://127.0.0.1:8000/api/sum?input=100). Choose another port with `--port 8080`. Press Ctrl+C to stop and restart after editing.

For a minimal page, save this as `hello.dna` and run `dna serve hello.dna`.

```python
# GET / text/html
def main() -> int:
    print("<h1>Hello from DNA!</h1>")
    return 0
```

Place a route comment immediately above each handler. Use `# GET` in indentation mode or `// GET` in brace mode. Each handler takes no arguments and returns an integer exit status. An unannotated program serves its normal output as plain text at `/`. With annotations, only the listed paths are served.

- Choose `text/html`, `text/plain` (default) or `application/json`. Write the response to standard output. Read the decoded `?input=` parameter with `read_byte()` until it returns `-1` (maximum 4096 input bytes).
- Both launchers use Python 3.10+ for HTTP and the LLVM toolchain to build each handler at startup. Each request runs a fresh native process with a five-second timeout. Use trusted DNA code only. This loopback server is for local development.

## DNA Doctor

Run `dna doctor main.dna` to check syntax, types and ownership. If the checks pass, DNA builds and runs the program, shows its output below the report and returns its exit code. Both launchers use the Python 3.10+ frontend and the LLVM toolchain for this command.

Use `dna doctor main.dna --check-only` or `--json` for analysis without compilation to a native binary or execution. Warnings allow execution unless you pass `--strict`.

For example, if you declared `total` but typed `totl`, the report points to the spelling mistake.

```text
main.dna:2:7: error: unknown variable totl
  2 | print(totl)
            ^
  help: Did you mean 'total'?
```

The report also flags unread scalar locals and literal zero divisors. Use `--strict` to fail on warnings or `--json` for editor and CI integration. Errors return exit code 1. After a syntax error, fix it and rerun to uncover further issues. A clean report cannot rule out runtime errors or guarantee native bootstrap compatibility.

## Ownership in action

This standalone LLVM example prints **`42`**. The indentation shows exactly where the mutable borrow ends.

```python
def main() -> int:
    data = heap(4)
    set(data, 0, 40)
    owned = move(data)

    if True:
        ref = borrow_mut(owned)
        set(ref, 1, 2)

    view = borrow(owned)
    print(get(view, 0) + get(view, 1))
    return 0
```

| Operation | What changes |
| --- | --- |
| `move(data)` | Ownership passes to `owned`. Using `data` again is a compile error. |
| `borrow_mut(owned)` | Only `ref` can access the buffer inside the block. |
| `borrow(owned)` | After the block, `view` can read the buffer. Writes through it are rejected. |
| `return 0` | DNA frees the owned buffer before returning. |

## Explore the language

| Example | What to look for |
| --- | --- |
| [Hello, DNA!](examples/hello.dna) | A minimal program using the original brace syntax |
| [Modern syntax](examples/modern.dna) | Typed functions, inferred locals, immutable `let` bindings and short-circuit logic |
| [Fibonacci](examples/fibonacci.dna) | Recursive function calls |
| [Buffers](examples/buffer.dna) | Indexed reads and writes |
| [Ownership](examples/ownership.dna) | Heap allocation, moves and scoped borrows |

The LLVM frontend supports `Int`, `Bool`, static `String` literals and `Void`. It checks arithmetic, buffer bounds and allocation failures. Stack and heap buffers start zeroed. Builds support optimization levels `-O0` through `-O3` and LLVM IR export.

### Current limits

- Heap buffers hold integers only. Their length is fixed at allocation time between 1 and 1,000,000 elements.
- Moves stay within a block. Borrows are local aliases that cannot escape their scope.
- Automatic cleanup applies to normal control flow. Traps terminate the process, and stack exhaustion remains possible. The compiler, backend and runtime are trusted and have no formal safety proof.
- The LLVM frontend supports checked floating point and dense owned arrays. Generic instantiations, structs and enums are available through selected foreign bindings. Native user-defined generic types, arbitrary FFI and a DNA package registry remain outside this release.

## Inside the compiler

[The bootstrap compiler](bootstrap/compiler.dna) can compile its own restricted DNA subset through a C11 backend. A generated C seed supports rebuilds without Python on Linux and Windows. Stages 2 through 4 produced identical C output. The full LLVM frontend and ownership checks still use Python.

The [recorded test run](docs/test-results.txt) passed 54 tests. A test-only linker wrapper counted 17 allocations and 17 frees, leaving no outstanding allocations.

| Resource | Contents |
| --- | --- |
| [Language reference](docs/language.md) · [Ownership design](docs/ownership-design.md) | Syntax, type rules and memory management |
| [Bootstrap guide](bootstrap/README.md) · [Build evidence](docs/bootstrap-evidence.txt) | Rebuild instructions and compiler stage comparisons |
| [Benchmark data](docs/benchmark.json) · [Roadmap](docs/roadmap.md) | Recorded measurements and planned features |
| [VS Code extension](vscode-dna/) | Optional syntax highlighting source, unpublished and untested in a live editor |

---

<sub>DNA is the project name. Name uniqueness and trademark clearance have not been checked.</sub>
