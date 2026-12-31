# Self-hosting milestone: restricted native bootstrap subset

The compiler is written in DNA in `compiler.dna`. It reads source from stdin and emits C11 to stdout. The C compiler (e.g. Clang, or GCC on Linux) produces a native executable. This is actual bootstrapping of a source-to-source compiler for a deliberately narrow DNA subset, not a full self-hosting implementation of the main LLVM frontend.

## Start with no Python

`seed.c` is generated from `compiler.dna` by the initial native DNA compiler, not a separate handwritten compiler. Build it with your C toolchain once, then use the resulting native compiler to rebuild from the DNA source.

Windows (Command Prompt, from project root):
```bat
clang -std=c11 -O2 bootstrap\seed.c -o dna-seed.exe
bootstrap\rebuild.cmd dna-seed.exe
bootstrap\build\stage3.exe < bootstrap\examples\arithmetic.dna > arithmetic.c
clang -std=c11 -O2 arithmetic.c -o arithmetic.exe
arithmetic.exe
```

Expected arithmetic output: 50. Windows scripts are supplied but have not been executed on a real Windows machine here.

Linux:
```sh
cc -std=c11 -O2 bootstrap/seed.c -o dna-seed
sh bootstrap/rebuild.sh ./dna-seed
bootstrap/build/stage3 < bootstrap/examples/arithmetic.dna > arithmetic.c
cc -std=c11 -O2 arithmetic.c -o arithmetic
./arithmetic
```

Alternatively build initial stage-1 directly with the full existing compiler:
```sh
python -m dna build bootstrap/compiler.dna -O 2 -o dna-seed
sh bootstrap/rebuild.sh ./dna-seed
```

Stages 2 and 3 are native executables; the rebuild scripts use a native seed, shell, C compiler and byte comparator only. They do not invoke Python.

## Supported bootstrap subset

For a print script, write one `print("Tanvir")` call per line without semicolons. The translator supplies the entry point and returns zero. For programs with functions, use brace syntax with `fn`, explicit Int/Bool function signatures, scalar `var`/`let` initializers, parenthesized if/while conditions, else, return, integer arithmetic/comparisons, boolean expressions, recursion, `read_byte`, `write_byte`, `write_text` for string literals, and `print` for integers or string literals. End each statement with a semicolon, for example `print("Tanvir");`. Use ASCII identifiers and source (strings may contain UTF-8 bytes but use ordinary supported escapes). Declare functions before calls. Valid programs should first pass the full stage-0 checker when available. Compiler source stays within this subset.

The bootstrap translator does not implement full static type checking, ownership, borrow checking, checked arithmetic or indentation mode; it is **not a safe compiler for arbitrary source**. Its C backend has C arithmetic semantics and trusts the restricted well-formed subset. No formal compiler proof or claim that all DNA programs are correctly compiled by the bootstrap. Use trusted bounded programs; the full Python/LLVM frontend remains the default for general DNA programs. Later work must port a genuine lexer/parser, AST, semantic/ownership analysis and LLVM backend before replacing stage-0.

## Evidence

Actual Linux x86-64 native bootstrap: stage-0 compiled compiler.dna, stage-1 emitted stage2.c, stage-2 emitted stage3.c, stage-3 emitted stage4.c. The generated C for all three was byte-identical. Native seed rebuilt using only C compiler, shell and native executables. Three user programs (arithmetic, recursive Fibonacci, byte echo) matched the full compiler's output. See docs/test-results.txt and docs/bootstrap-evidence.txt.
