# Native modules

Start with [main.dna](../examples/modules/main.dna), [calculator.dna](../examples/modules/calculator.dna) and [utils.dna](../examples/modules/utils.dna). All three files live in the same directory. From the checkout, run these commands with Python and Clang installed.

~~~sh
python -m dna check examples/modules/main.dna
python -m dna doctor examples/modules/main.dna --check-only
python -m dna doctor examples/modules/main.dna --json
python -m dna emit-ir examples/modules/main.dna -o program.ll
python -m dna run examples/modules/main.dna -O0
python -m dna build examples/modules/main.dna -O3 -o sum.exe
~~~

Run `./sum.exe` on Unix or `.\sum.exe` in PowerShell. Both the run command and the binary print `30` and exit successfully. The filename extension is optional on Unix. You can pass an absolute entry path from another working directory. With the rebuilt launcher, change into `examples/modules` and use `dna run main.dna` or `dna build main.dna` with a fresh output path. The restricted C bootstrap routes imports to the shared LLVM frontend. Use `python -m dna` for cache switches and for paths outside the Windows launcher's ANSI code page. A pure native executable needs no Python at runtime.

## Split an existing program

1. Leave `def main() -> int:` or the script in the entry file. Move a typed helper and its private helpers into a sibling file. Mark just the public helper with `pub def`.
2. Write a leading `import calculator as calc` and replace calls to `add(10,20)` with `calc.add(10,20)`. Repeat imports in each file that needs them. Single-file programs need no changes.
3. To nest the calculator, move it to `lib/calculator.dna` and write `import lib.calculator as calc`. The calculator still imports `utils as u` from the entry directory. The working directory, package registry and importing file's subdirectory are never search roots.

~~~text
native-import   = "import" identifier ("." identifier)* "as" alias
public-function = "pub" "def" name "(" typed-parameters? ")" "->" result ":" indented-block
qualified-call  = alias "." name "(" arguments? ")"
~~~

In the indented syntax, imports precede statements and declarations. Use exact-case ASCII identifiers for native paths, aliases and function names. Avoid language keywords, type names, Windows device names, reserved adapter names (`python`, `go`, `rust`) and built-in functions. Aliases are mandatory, file-local and distinct from functions, parameters and local variables. A file imports a given module once. There are no wildcard imports, implicit re-exports, module values, dynamic loads, relative paths or absolute imports.

Ordinary functions are private. Only the entry file supplies `main`, which cannot be exported. Libraries hold functions only. There is no mutable module state or initialization code. Dependency traversal follows import order, depth first. A shared dependency is parsed once. Signatures are collected before checking bodies, so declaration order does not matter. Each module gets a separate LLVM symbol namespace. One LLVM translation unit supplies the runtime and entry point.

## Safety and packages

The canonical parent of the resolved entry file defines the project. The resolver checks directory spellings, rejects links and Windows reparse points below the root and rejects different module names for a single file identity. The graph allows 128 files and 32 active levels including the entry, plus at most 16 MiB of imported source. Missing edges and cycles report an import chain. Keep source directories stable during compilation. These filesystem checks do not sandbox concurrent writers or untrusted executables.

Calls use the same checked parameter and return rules as local functions. Use explicit numeric conversions. Existing value types such as Map retain their type checks. Heap owners, views, borrows and worker handles cannot be passed or returned as ordinary function values. Create them in the consuming function. For a failed bounds or checked arithmetic guard, pure module callers clean up their live resources and return process status 71. Compile and run trusted projects only.

[Mixed example](../examples/universal/mixed.dna) uses the reviewed universal project. After following its package setup, run `python -m dna run examples/universal/mixed.dna` for `42`. Native functions compile directly to LLVM. Foreign calls use the entry project's existing bindings, lock, receipts and workers, including calls in a library. Only supported adapter signatures work. Checking a native graph installs no packages.

## Doctor and VS Code

Plain Doctor runs a successful program. Use `--check-only` or `--json` to avoid execution. The JSON graph lists dependencies before importers, with the empty name for the entry, source paths, aliases, public signatures and declaration positions. A parse or binding failure can prevent graph construction. Check the file on each diagnostic.

Open the saved entry in a trusted workspace with the matching extension and set `dna.executable` to the rebuilt compiler. After Doctor completes, try member completion on `calc.`, hover, signature help and Go to Definition on `add` and `sum_pair`. Save edits to refresh diagnostics. Native suggestions use the last resolved graph. Open the entry first and keep it open for nested imports. Native debug sessions support executable/disassembly inspection only.

## Incremental builds

Run `python -m dna build examples/modules/main.dna --cache-info -o sum.exe` twice. The JSON hit and miss lists go to stderr. Use `--no-cache` to force fresh lowering. Graph parsing, binding, visibility and signature collection still run. Checked LLVM fragments can be reused. Clang still optimizes and links the entire program. Check and Doctor bypass the cache.

Keys cover the canonical root, source, resolved AST, public interfaces, transitive dependencies, compiler sources and version, host, optimization, sanitizer setting, tool paths and file metadata, adapters, bindings, manifest, lock and receipt. Even a private implementation change invalidates dependent fragments. The cache assumes a private, trusted user profile and toolchain. It authenticates each fragment with a per-profile key, rejects corrupt records, writes through temporary files and atomic replacement, and prunes to 128 records of at most 1 MiB each. Do not share the profile key or populate the cache from a project. Remove the disposable `~/.dna-module-cache-v1` directory while builds are idle to reset it.

Run `python benchmarks/modules.py` for five pairs of separate -O2 CLI builds with a fresh home per pair. Each output is executed and checked outside the timer. The [Windows samples](../verification/modules/timings.jsonl) had medians of 573.83 ms cold and 550.79 ms warm on Python 3.14.6 and Clang 23.1.7. These include process startup and linking on a busy machine. One warm build took longer than its cold partner. Five samples from a tiny project cannot establish a general speedup.
