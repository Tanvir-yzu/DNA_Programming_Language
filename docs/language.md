# Language reference 0.3

## Short scripts

The native CLI and LLVM frontend accept integer assignments and print calls at file scope. The first assignment creates a mutable variable. Use one statement per line, optionally ending it with a semicolon. The compiler supplies the entry point and returns zero on success.

```python
print("Tanvir")
print(20 + 22)
```

Use `print("total"{c})` to display a label and a variable on one line. DNA adds a space between them when the label has no trailing space. With `c = 30`, this prints `total 30`.

Use `#` for comments. Keep scripts separate from function definitions.

## Rust-style entry point

In a brace program, `fn main()` may omit the return type and final `return 0;`. End statements with semicolons. Use `let` for immutable integers and `let mut` for variables that change.

```rust
fn main() {
    let mut total = 10;
    total = total + 20;
    println!("{}", total);
}
```

Use `println!("text")` for plain text. To print one value, put `{}` at the end of the string, as in `println!("total {}", total);`. Include any desired space in the string. Other Rust formatting options and macros are outside this subset.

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

Source → tokens (line and column) → AST → typed semantic checks during lowering → textual LLVM IR → LLVM optimisation and native target code → system linker. With Clang, LLVM builds an executable directly; on Linux x86-64, a fallback uses LLVM C API to parse, verify, optimize and emit an object then uses the native linker. Standalone native executables use C runtime printf and LLVM trap without a Python runtime dependency.

Compilation safety is not a formal proof: the compiler, LLVM and native runtime are trusted. A future MIR must acquire defined semantics and proof obligations before claiming verified lowering.

## Heap ownership

See ownership-design.md for implemented `heap`, `move`, `borrow`, and `borrow_mut`. Heap operations reuse get/set/len. Resource bindings require inferred type. All lengths checked, no resource escape and no raw pointers in DNA.

## Typed foreign calls

Use leading `import language.module as alias` declarations in the indented frontend. An alias names a module. Each dotted call resolves to a built-in or project-declared signature during parsing and is type checked during LLVM lowering. DNA accepts no user-supplied ABI declarations or implicit numeric conversions. An import selects the full frontend in the rebuilt native launcher. The brace bootstrap grammar is unchanged.

| Import | Function | Result |
| --- | --- | --- |
| `python.numpy` | `sum3(Int, Int, Int)` | Int, exact NumPy object accumulation checked on conversion to Int64 |
| `python.torch` | `tensor3(Int, Int, Int)` | Immutable owned CPU Int64 tensor copy of shape [3] |
| `go.math` | `isqrt(Int)` | Int, floor square root for nonnegative input |
| `go.math` | `sum(array)` | Int, checked left-to-right sum of an Int64 heap, live borrow or tensor |
| `rust.checked` | `add(Int, Int)` | Int, checked addition |
| `rust.checked` | `invert(Bool)` | Bool |
| `rust.checked` | `chars(String)` | Int, number of Unicode scalar values in UTF-8 |

`Int64` is a spelling of Int in annotations. Indented source also accepts finite Float64 literals such as `1.25` and `2e3`, unary minus, arithmetic with +, -, *, /, comparisons and print. Both operands must have the same type. Nonfinite literals are compile errors. Operations producing infinity or NaN fail at runtime. The four built-in adapters have no Float64 calls. Project bindings support Float64 parameters and results.

```python
import go.math as gm
import python.torch as pt

def main() -> int:
    weights = heap(2, Float64)
    set(weights, 0, 1.5)
    print(get(weights, 0) * 2.0)
    data = pt.tensor3(10, 20, 30)
    print(gm.sum(data))
    return 0
```

`heap(n)` and `heap(n, Int64)` allocate the same zero-initialized owned array. Float64 arrays use the same 1 through 1,000,000 length bound, index checks, moves and lexical borrows. Tensor construction must initialize a fresh inferred local. Tensors allow len, get and synchronous Go sum. They cannot be mutated, moved, returned or copied by assignment. A worker never receives the address of an array. See [runtime details](polyglot.md).

## Project-declared calls

The frontend reads `dna.bindings.json` beside the source for programs starting with imports. See the [schema and examples](universal.md). Use `import python.slug as s` followed by `s.make("Hello DNA", separator="_")` for the supplied slug binding. Keywords appear in the declared trailing order. A module exports named operations. Constructors and methods use the same call syntax, such as `series = pd.series(data)` and `pd.total(series)`. Nested foreign namespaces live in the manifest.

A return type starting with @ denotes a nominal, worker-owned handle scoped to the declaring module. A call returning a handle or numeric array must initialize a new local. Handles cannot be rebound, copied, moved, passed to ordinary DNA functions or returned. Use named handles only as parameters of the matching binding. Numeric arrays are independent heap owners and retain the existing move and borrow rules. Integer and floating arrays have distinct element types.

The new value types Bytes, Map, List and Json use immutable hexadecimal or JSON text storage. A matching literal in a bound call is validated at compile time. For example, `binary.upper("616263")` yields Bytes printed as `414243`. A String variable has no implicit conversion to Bytes or Map. The compiler does not provide general map indexing, class syntax or pattern matching. See [collections.dna](../examples/universal/collections.dna).

## Checked scalars and dense CPU owners in 0.6.0

These features use the full LLVM frontend. Int64 is the signed Int type. uint converts a nonnegative Int or an unsigned literal up to 18446744073709551615. int64 rejects values above the signed maximum. Unsigned arithmetic checks addition, subtraction, multiplication and division by zero. Unsigned comparisons use the full positive range. f32 narrows a finite Float64 with normal floating point rounding. f64 widens a Float32. Nonfinite results fail a runtime check. Mixed arithmetic requires explicit conversion. Existing Bool, String and binding Bytes rules still apply.

~~~python
a = heap(2)
set(a,1,17)
column = reshape(a,2,1)
matrix = broadcast(column,2,3)
assert(at(matrix,1,2) == 17)
row = slice(matrix,3,6)
~~~

All three transforms allocate independent contiguous row-major owners. Rank is fixed by the argument count from one to eight. Extents may be dynamic, positive and at most one million elements in total. reshape preserves the element count. broadcast aligns trailing axes and repeats singleton or absent dimensions. slice takes a nonempty flat half-open interval. len, get and set still use flat offsets. at checks one index per dimension. dim and stride take literal zero-based axes, with strides in elements. rank, device, layout and dtype expose metadata. A move preserves dimensions and invalidates the old binding. A mutable borrow prevents direct owner access.

Native storage is Int64 or Float64. Python result layouts restore the declared shape after byte and length checks. Float32 and uint8 conversions occur at the worker boundary. Raw vector results without a declared layout have rank one. No arbitrary strided native views, broadcasting writes, cross-device aliasing or implicit GPU fallback are supported.
