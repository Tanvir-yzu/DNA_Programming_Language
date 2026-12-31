# DNA 🧬 Programming Language v0.5.0

A new experimental general-purpose native language with Python-style syntax, LLVM native output, explicit static typing, scoped ownership and no language garbage collector. DNA is the chosen project name; name uniqueness and trademark clearance have not been checked.

## Native CLI (no Python, restricted bootstrap syntax)

From PowerShell at the extracted root:

```powershell
.\native\build-native.cmd
$env:Path = "$PWD\bin;$env:Path"
dna --version
dna run main.dna
```

Expected output: 50. See native/README.md.

## Run the full LLVM frontend

Extract the ZIP and open the extracted root in VS Code. Requires Python 3.10+ and Clang/LLVM 17+ with a native linker. On Windows x64, your existing Clang, Windows SDK, and MSVC installation can be used if configured.

```powershell
python --version
clang --version
python -m dna --version
python -m dna check examples/hello.dna
python -m dna run examples/ownership.dna
python -m dna build examples/ownership.dna -O 3 -o ownership.exe
.\ownership.exe
python -m dna emit-ir examples/ownership.dna -o ownership.ll
python -m unittest discover -s tests -v
```

Local launcher: `.\dna.cmd run examples/modern.dna` on Windows; `sh dna.sh run examples/modern.dna` on Linux/macOS. On Linux x86-64 LLVM shared library and a system C linker can be used if Clang is not available. The compiler implementation uses Python, but the resulting native binary does not require Python. Windows and macOS are intended targets, not verified here.

## DNA source: main.dna

```text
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

Output: `42`. The exclusive borrow ends at block exit and the owned allocation is freed before return. No GC is used.

## Implemented

- Python-style indentation, inferred locals, immutable let, mutable variables, explicit typed functions, recursion, conditionals, while, short-circuit logic.
- Int, Bool, String (immutable static literals), Void. Previous brace syntax accepted for compatibility.
- Native LLVM code generation, optimization O0–O3 and IR export.
- Checked arithmetic, bounds-checked stack and heap Int buffers, zero-initialized memory, allocation-failure check.
- Heap ownership transfers via move, shared or exclusive lexical borrow, non-escaping references, automatic free on normal block/function exit.
- Rejection of use-after-move, conflicting borrows, shared mutation, cross-scope moves, value copies and reference escapes.
- 54 automated tests, including actual Linux native executions and a test-only linker wrapper checking 17 allocations and 17 frees, zero outstanding.
- Optional syntax-highlighting extension source for VS Code in `vscode-dna/` (not published or live-tested).

## DNA-written compiler bootstrap

The `bootstrap/compiler.dna` compiler recompiles its own restricted brace-syntax subset through a C11 backend. A generated C seed and Linux/Windows rebuild scripts allow native rebuilding without Python after seeding. Stage2–stage4 emitted identical C bytes. See `bootstrap/README.md`. This is not yet a full self-hosted replacement for the main LLVM compiler or its ownership checks.

## Limitations

This is an experimental core, not a fully general Rust/Blood replacement. Heap buffers contain Int only and have runtime-selected fixed length (1–1,000,000). Moves are same-block only; borrows are lexical local aliases, not first-class reference types. No vector growth, generic types, structs/enums, floats, user-defined modules, package registry, async/concurrency, arbitrary FFI, or formal proof. Ownership checks are deliberately conservative; the compiler/backend/runtime are trusted. Trap terminates the process; cleanup guarantees concern normal control flow, not traps or process kills. Stack exhaustion and compiler bugs remain possible. No speed parity claim with Blood or Rattle.

Run trusted source only; `run` executes native code directly. See the language reference, ownership design, roadmap, measured test report and benchmark in `docs/`.
