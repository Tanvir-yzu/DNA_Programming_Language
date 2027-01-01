# Universal Package Engine preview

[Setup](../SETUP.md#universal-package-projects) · [Example project](../examples/universal/) · [Verification](universal-verification.md)

DNA compiles calls to declared APIs. The binding manifest maps names in a DNA import to installed packages. A new compatible function needs a binding and an explicit install or rebind. It requires no change to the compiler's built-in table. Python and Go keep their own runtimes in persistent child processes. Third-party Rust runs in another child. DNA retains deterministic lexical cleanup without a garbage collector.

## First project

Run commands in the directory containing the DNA source. Use the rebuilt native launcher or substitute `python -m dna` with the checkout on PYTHONPATH. Here is a small Python-only project that distinguishes the PyPI distribution from the import name.

```sh
dna pkg init
dna pkg add python:python-slugify --version 8.0.4
dna pkg install
dna pkg inspect python.slugify
dna pkg bind --infer python:python-slugify --module slugify --function slugify --alias slug
```

Save the following as `main.dna` and run `dna run main.dna`. The output is `hello-dna`.

```python
import python.slug as s
print(s.slugify("Hello DNA"))
```

Inference uses public callables and supported primitive annotations on required positional parameters and the return. It omits optional parameters, does not evaluate annotation strings and rejects ambiguous signatures. To expose optional or keyword parameters, provide explicit entries in [dna.bindings.json](../examples/universal/dna.bindings.json). This entry calls `s.make("Hello DNA", separator="_")`.

```json
{
  "python.slug": {
    "package": "python:python-slugify",
    "path": "slugify",
    "calls": {
      "make": {
        "target": "slugify",
        "args": ["String", "String"],
        "keywords": ["separator"],
        "returns": "String"
      }
    }
  }
}
```

Run `dna pkg bind` after editing. For projects containing external Rust crates, use `--allow-build` on install and bind only after reviewing their source and build scripts.

## Package commands

| Task | Command |
| --- | --- |
| Start a manifest without overwriting one | `dna pkg init` |
| Declare a Go module | `dna pkg add go:github.com/google/uuid --version v1.6.0` |
| Declare standard Go packages | `dna pkg add go:std` |
| Declare a crates.io dependency | `dna pkg add rust:regex --version 1.13.2` |
| Declare a crate under the project root | `dna pkg add rust:dna_stats --path stats` |
| Review declared pins and installed tools | `dna pkg list`, `dna pkg doctor` |
| Inspect exported Go types and methods | `dna pkg inspect go.github.com/google/uuid` |
| Inspect package metadata | `dna pkg inspect rust.regex` |
| Change a pin | `dna pkg update python:pandas --version 3.0.1` |
| Remove a declaration after removing its bindings | `dna pkg remove python:pandas` |
| Resolve and build reviewed dependencies | `dna pkg install --allow-build` |
| Regenerate from installed dependencies without fetching | `dna pkg bind --allow-build` |
| Replay an existing target lock and complete caches | `dna pkg install --offline --allow-build` |

The project owns the entire [packages] table. Commands rewrite that table. With no version, built-in packages use registry defaults and new packages use a wildcard resolved on install. Exact resolved Python versions and hashes are in wheel filenames and values, Go selections in the embedded go.mod and go.sum, and Cargo selections in the embedded Cargo.lock. The lock also records the Python platform and implementation tag, catalog digest, Rust features and local crate digests. The Go standard library follows the installed toolchain. Compiler versions and OS libraries are outside the lock. A dependency change can trigger transitive re-resolution. Review the diff before sharing it. `dna update` remains the runtime updater.

Store the three project files, DNA sources and local crates together. Ignore `.dna/`. The normalized lock fingerprint tolerates LF and CRLF. Keep a separate lock per target. Generated executables refer to absolute project paths and check the installation receipt when starting a generated worker. Rebuild after rebinding, reinstalling or moving a project. Reusing an old venv can leave removed packages on disk. A clean replay prunes these.

## Binding format and compatibility

Keys take the form `language.module`. Declare a `package` and a table of `calls`. Python and Go require a `path` naming the import, including any nested module. A call has a public `target`, an ordered `args` list and one `returns` type. No free-form wrapper source or evaluation expressions are accepted. Use public identifiers starting with an ASCII letter. Use unique names that are valid DNA identifiers. Imports support one module segment followed by `as alias`. The project catalog may extend built-in modules without redefining their signatures.

| Ecosystem | Supported surface | Boundaries |
| --- | --- | --- |
| Python | Public dotted functions, nested imports, classes, constructors, methods, attributes, constants, declared positional and trailing keyword arguments | Wheel distributions must advertise the top-level import. Dynamic return values are checked at the worker boundary. No arbitrary expression evaluation or general Python syntax. |
| Go | Module and standard-library imports, exported functions, named struct fields, methods, slices, JSON maps and interface values, concrete generic choices, value/error and error-only returns | go/packages and go/types produce the inspection inventory. Generated direct calls use the Go compiler for signature checking. No automatic arbitrary interface implementation, cgo or multiple unrelated returns. |
| Rust | Cargo metadata, associated functions, named structs and fields, methods, enum variants, vectors, JSON collections, declared generics, Option and Result, nominal object handles | Explicit signatures are mandatory. No lifetime inference, general trait resolution by DNA, runtime-specific async executors or arbitrary type expressions. Methods may borrow handles. A binding that requires unsupported ownership fails to build. |
| Scientific packages | Eight scientific distributions and CuPy exercised on Windows x64 | See [tested calls](hardening-060.md). Compatibility depends on installed wheels and the selected API. |

- A constructor is a function returning `@Name`. Methods use `"kind":"method"` and the receiver as argument zero. Use `attribute` for receiver fields and `constant` for a module value. Objects are nominal and scoped to their module. The local name holds an ID, never a foreign address. Aliasing internal to a foreign library remains governed by that library.
- Go and Rust allow a module-level `types` map for named handles. Go pointer types can use a leading star in that map. Use `struct` with ordered `fields` for a named-field initializer. Supply a single supported `generic` type for concrete instantiation. The finite type sets are defined in [go_gen.py](../dna/go_gen.py) and [rust_gen.py](../dna/rust_gen.py).
- Use `"error":true` for a Go error or Rust Result. Rust `"optional":true` maps None to failure. `borrow` and `owned` contain zero-based parameter positions. Rust strings default to borrowed str. `mutable` selects a mutable receiver. Public enum variants can be constant handles. Put requested Cargo `features` beside `calls`.
- See [the language reference](language.md#project-declared-calls) for type rules. Ints and Floats denote nonempty, copied, rank-one vectors of Int64 and finite Float64 with at most one million elements and a stricter wire-byte limit. Python tensor exports validate exact dtype, shape, length, contiguity and CPU placement. Bytes use hex. Map, Json and List use JSON and support no native indexing. Foreign arithmetic follows package semantics before conversion. For example, an internal NumPy reduction can wrap before DNA sees the result.
- Generated `.dna/calls.json` contains names, targets, tags, signatures and operation IDs for editor tooling. `.dna/go/main.go` and `.dna/rust/src/main.rs` are generated workers. `.dna/rust/metadata.json` contains Cargo metadata. These files are local build outputs. There is no new language server.

## Trust and failure model

Run reviewed programs and dependencies as an unprivileged user in a private project directory. Install, inspect and inference can execute package code. Cargo build scripts and procedural macros execute with the user's privileges. Offline mode directs dependency tools to cached data. It cannot prevent third-party code from opening network connections. Use an external sandbox and network controls when required. Process isolation limits crashes, without providing a security sandbox. Workers inherit process permissions and environment. Avoid sensitive environment variables.

Pip installs wheels in the project venv. Go uses a private module and build cache, disables cgo and toolchain downloads, and verifies module checksums. Set DNA_GOPROXY for an approved alternate module proxy. Cargo uses a project-local home and target directory. Registry archives are checked against Cargo.lock before compilation. Local Rust sources under the declared root are hashed. Review transitive local paths separately. Initial resolution trusts the registries and local configuration. The lock is unsigned. Hashes do not authenticate a compromised project, every unpacked file, or compiler tools. No project install happens in run, build or check. Do not edit or install concurrently. An interrupted install can require reinstalling from a fresh cache-backed tree.

The [v1 protocol](polyglot.md) remains in use for the original adapters. V2 uses a little-endian u32 length capped at 8,000,016 payload bytes, version byte 2, u32 request ID and u16 operation. Each argument is a tag, u32 length and bounded bytes. Replies echo the version and ID and carry a status byte, type tag and payload. Operation zero releases an object. Numeric scalars use decimal text and arrays use compact JSON. The host checks framing, request ID, result tag, UTF-8, numeric range, finite values and array bounds. JSON collection semantics depend on the trusted worker. Calls are serialized, with at most 32 arguments. Each ecosystem has a lazy persistent worker. Mixing legacy and generated calls can start separate processes.

The default round-trip deadline is 30 seconds. Set DNA_TIMEOUT_MS from 1 to 120000. A failure cancels subsequent generated calls, propagates through DNA frames, releases owners and shuts down workers by EOF followed by bounded grace, kill and reap. Restart by running the program again. No automatic retry of calls with possible side effects, user-initiated per-call cancellation, descendant process supervision or deadline on compilation is provided. Rust unwindable panics are caught. Aborts and broken pipes are worker errors. See [the exit code table](polyglot.md#runtime-contract). Generated strings are interned until process shutdown with a 16 MiB accounting limit. Each worker caps live handles at 65,536. Large foreign allocations, native faults and malicious code remain outside the guarantees.

## Migration

Keep existing standalone files and v1 manifests unchanged. For new APIs, add precise package pins and start with one simple function. Inspect types, add the binding, run check and Doctor, then compare actual results. Commit source and lock together after a clean offline replay. To revert, restore the previous source, manifest, bindings and matching lock, then reinstall and rebuild. Runtime rollback alone does not roll back projects.

## 0.6.0 binding options

The lab catalog is a complete example. Start with pkg inspect and review the result before adding a binding. A Python function with supported primitive annotations can be inferred, including required keyword-only parameters. Explicit bindings handle opaque extension functions, constructors, attributes and known methods. A distribution name can differ from its import, as in scikit-learn and sklearn.tree. Inconsistent distribution metadata fails installation. Changes to the catalog require pkg bind and a rebuild.

- layouts maps a zero-based argument index written as a string to a shape, dtype and optional backend. result_layout describes a CPU result. Valid integer dtypes are int64 and uint8. Valid floating types are float32 and float64. Supported input backends are numpy, torch and tensorflow. Dimensions, type, length and finite values are checked. A noncontiguous CPU result is copied to C order. Flat inputs can acquire a declared shape. Already shaped input must match it.
- batch maps a public unary function over one numeric vector in a single request. mapped enables a read-only NumPy view for synchronous value functions when explicitly requested at runtime. Only select targets that accept and release a read-only array.
- Go variadic expands the last declared slice. Interface satisfaction and concrete generic constraints are checked by the Go compiler. context_ms prepends a context with a deadline and deferred cancellation. A callee must honor that context. The worker process deadline remains the outer bound.
- Rust async_ms drives a cooperative future with a thread waker and deadline. No Tokio runtime is supplied. Generic trait bounds are checked by rustc. Keep foreign handles opaque and provide a project-local crate for adapter logic.

Use dna pkg update for a dependency and dna update for the DNA runtime. On a target change, archive the lock before fresh resolution. Python wheels, Go sums, Cargo checksums and reviewed local crate hashes belong to the project lock. Installed tool versions and transport capability are recorded in .dna/installed.json. Offline replay needs compatible tools and populated caches. Never assume a lock authorizes an unreviewed build script.
