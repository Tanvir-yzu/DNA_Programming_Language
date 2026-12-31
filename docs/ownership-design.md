# DNA v0.3 ownership model

## Implemented subset
- Scalars are copyable. String literals use immutable static storage.
- Stack `buffer(N)` owns fixed-size integer storage; heap `heap(n)` owns calloc-allocated zeroed storage. Heap length is an evaluated Int, 1..1,000,000; overflow/invalid size/allocation failure traps.
- Resource values are not first-class values. No return, passing as function arguments, assignment/copy or arbitrary pointer operations.
- `dst = move(src)` is a new binding in the same lexical block. The old owner becomes statically unusable. Same-block restriction prevents conditional invalidation of an outer owner.
- `r = borrow(src)` creates shared lexical access. Multiple shared borrows may coexist. Owner reads permitted, writes forbidden during shared borrow.
- `r = borrow_mut(src)` requires a mutable owner with no other borrows. Owner access is forbidden until the lexical block ends; only the exclusive reference can mutate.
- Borrow bindings cannot be moved, copied, rebound or returned; re-borrowing is deliberately not supported. At block exit, compiler static borrow state is released. Because resources cannot escape, normal scope exit frees live heap owners and returns free active owners in reverse declaration/scope order. Moved-from owners are skipped.
- Actual allocation audit in tests links instrumentation around calloc/free, covering a move, normal loops, early return, and implicit Void return. One scenario verified 17 allocations, 17 frees, zero live. This is not a formal proof or universal memory-leak guarantee.
- In case of trap/abnormal termination the OS reclaims resources. No exception cleanup semantics or tracing collector.

## Future
Typed MIR and per-place initialization/move/drop analysis across CFG joins and loops; general structs and generics; heap vectors with growth, noncopyable strings, RAII handles; first-class reference/lifetime types and last-use borrow analysis; checked FFI and concurrency. Define executable reference semantics, fuzz/differential testing, and machine-checkable safety/lowering properties. Do not equate this narrow checker with Rust-level correctness or Rattle verified backends.
