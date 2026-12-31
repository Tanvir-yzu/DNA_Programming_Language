# Language reference 0.3

## Modern layout

A file beginning with `def` (after blank lines/comments) uses indentation mode. Functions and control-flow headers end in a colon; indentation establishes the block. Newline ends a statement; multiline parentheses are allowed. Use `#` comments, `int/bool/str/None` type aliases, `True/False`, and `and/or/not`. Ordinary single and double quotes work. Explicit function argument and return types remain mandatory, including `def main() -> int:`. Existing brace files beginning with `fn` remain supported.

The first bare assignment to an unbound local creates mutable storage with inferred static type; subsequent assignments must match that type. `x: int = 0` declares a mutable local explicitly; `let x = 0` declares an immutable local. Blocks introduce scopes; locals do not escape. `/` is integer truncating division, unlike Python.

## Owned stack buffers

`data = buffer(4)` creates a stack-owned, zero-initialized buffer of 4 Int elements. `len(data)` returns capacity; `get(data, index)` loads an Int; `set(data, index, value)` writes into a mutable buffer. Size must be literal 1..4096. Negative and too-large indices trap before pointer calculation/dereference. Buffers cannot be copied, reassigned, passed, returned, or converted to pointers; `let` buffers cannot be mutated. This is a narrow static ownership rule, not Rust-equivalent borrow checking.

## Legacy syntax

## Syntax

Each file contains function declarations. Entry point is exactly `fn main() -> Int`. A function can return Int, Bool, String or Void; Void functions can omit the final return. Parameters are immutable. Semicolons terminate declarations, assignments, calls and return statements. Blocks use braces. Comments start with `//`. Identifiers are case-sensitive ASCII letters, digits and underscore, beginning with a letter/underscore.

```ebnf
program   = function* ;
function  = "fn" id "(" [param ("," param)*] ")" "->" return_type block ;
param     = id ":" type ;
type      = "Int" | "Bool" | "String" ;
return_type = type | "Void" ;
block     = "{" statement* "}" ;
statement = ("let"|"var") id [":" type] "=" expression ";"
          | id "=" expression ";"
          | "return" [expression] ";"
          | "if" expression block ["else" block]
          | "while" expression block
          | ("print"|"assert") "(" expression ")" ";"
          | expression ";" ;
```

Types are exact; no implicit value conversion. Operator precedence, low to high: `||`, `&&`, equality, comparisons, addition/subtraction, multiplication/division/remainder, unary negation/not. Binary operators are left associative; logical operators short-circuit. Integer division truncates toward zero. Arithmetic overflow and invalid division/remainder trap. Literal range is [-2^63, 2^63-1]. Boolean equality is permitted; String equality isn't implemented yet. String literals support UTF-8, escaped quote, slash, newline, carriage return and tab. Strings refer to immutable static storage; no pointer arithmetic or dynamic string operations. All conventional local control-flow return paths in non-Void functions must return a value; loops are conservatively considered able to exit.

## Architecture

Source → tokens (line and column) → AST → typed semantic checks during lowering → textual LLVM IR → LLVM optimisation and native target code → system linker. With Clang, LLVM builds an executable directly; on Linux x86-64, a fallback uses LLVM C API to parse, verify, optimize and emit an object then uses the native linker. The native executable uses C runtime printf and LLVM trap, with no Python runtime dependency.

Compilation safety is not a formal proof: the compiler, LLVM and native runtime are trusted. A future MIR must acquire defined semantics and proof obligations before claiming verified lowering.

## Heap ownership

See ownership-design.md for implemented `heap`, `move`, `borrow`, and `borrow_mut`. Heap operations reuse get/set/len. Resource bindings require inferred type. All lengths checked, no resource escape and no raw pointers in DNA.
