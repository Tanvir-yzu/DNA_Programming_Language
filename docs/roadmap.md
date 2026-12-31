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
