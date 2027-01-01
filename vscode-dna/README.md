# DNA language tools

Open a .dna file beside dna.bindings.json. The extension provides syntax highlighting, semantic tokens for imported calls, module and member suggestions, signatures, hovers and navigation into the catalog. Add a doc string to a binding to customize its hover text. Catalog discovery reads the direct sibling manifest only.

In trusted workspaces, saving or opening a file runs DNA Doctor with --json. Set dna.executable to the compiler executable if necessary. The DNA debug command builds a temporary unoptimized native executable and launches Microsoft C/C++ in a trusted workspace. Native debugging is limited to the executable and disassembly. DNA line breakpoints and variable mapping require future compiler debug information.
