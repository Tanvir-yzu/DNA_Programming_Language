"""Resolve DNA files as data. No foreign package is loaded or installed here."""

import stat
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from .compiler import CompileError, Parser, error

MAX_FILES = 128
MAX_DEPTH = 32
MAX_BYTES = 16 * 1024 * 1024


class SourceError(CompileError):
    def __init__(self, file, message):
        self.file = file
        self.detail = str(message)
        super().__init__(f"{file}:{message}")


@contextmanager
def located(file):
    try:
        yield
    except SourceError:
        raise
    except CompileError as exc:
        raise SourceError(file, exc) from exc


@dataclass
class Unit:
    name: str
    path: Path
    source: str
    program: object


def resolve(root, name):
    """Exact spelling even on insensitive volumes. Never follow child links."""
    current = root
    for part in Path(*name.split(".")).with_suffix(".dna").parts:
        if not any(p.name == part for p in current.iterdir()):
            raise ValueError(f"missing module {name} (check exact case of {part})")
        current /= part
        info = current.lstat()
        if (
            stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0)
            & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError(f"module links and junctions are forbidden: {name}")
    path = current.resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"module outside project or not a regular file: {name}")
    return path


class Graph:
    def __init__(self, source, project=None, entry=None, parser=None, initial=None):
        self.root = Path(project).resolve(strict=True) if project is not None else None
        self.units = {}
        self.order = []
        self.stack = []
        self.identities = {}
        self.size = 0
        self.parser = parser or (lambda text: Parser(text, self.root).parse())
        path = (
            Path(entry).resolve()
            if entry
            else (self.root / "main.dna" if self.root else Path("main.dna"))
        )
        if path.is_file() and self.root:
            self.identities[self.identity(path)] = ""
        self.visit("", path, source, initial)

    @staticmethod
    def identity(path):
        info = path.stat()
        return (info.st_dev, info.st_ino) if info.st_ino else path

    def visit(self, name, path, source, initial=None):
        with located(path):
            program = initial if initial is not None else self.parser(source)
            if name and program.script:
                error(program[0][0], "a library may contain only function declarations")
            self.units[name] = Unit(name, path, source, program)
            self.stack.append(name)
            for imp in program.native.values():
                self.edge(imp)
            self.stack.pop()
            self.order.append(name)

    def edge(self, imp):
        name = imp.name
        chain = " -> ".join([self.units[""].path.name, *self.stack[1:], name])

        def fail(reason):
            error(imp.token, f"{reason} ({chain})")

        if not self.root:
            fail("native imports require a project directory")
        if name in self.stack:
            fail("import cycle")
        if len(self.stack) >= MAX_DEPTH:
            fail("module depth limit exceeded")
        if name in self.units:
            return
        if len(self.units) >= MAX_FILES:
            fail("module file limit exceeded")
        try:
            path = resolve(self.root, name)
            key = self.identity(path)
            if key in self.identities:
                fail(
                    "import cycle through entry"
                    if not self.identities[key]
                    else "ambiguous module identity"
                )
            self.identities[key] = name
            with path.open("rb") as f:
                data = f.read(MAX_BYTES - self.size + 1)
            self.size += len(data)
            if self.size > MAX_BYTES:
                fail("module byte limit exceeded")
            source = data.decode("utf-8-sig")
        except (OSError, ValueError, RuntimeError) as exc:
            fail(str(exc))
        self.visit(name, path, source)


def symbol(module, name):
    # A dot cannot appear in an identifier. Qualify the entry helpers too.
    if not module and name == "main":
        return name
    return "m." + module.encode("ascii").hex() + "." + name


def bind(graph):
    from dataclasses import replace

    from .compiler import Program, module_identifier

    result = Program({})
    result.graph = graph
    result.origins = {}
    result.aliases = {}
    tables = {}
    for key in graph.order:
        unit = graph.units[key]
        program = unit.program
        aliases = set(program.native) | set(program.imports)
        local = tables[key] = {}
        with located(unit.path):
            for name, params, _, _ in program:
                if key and name.value == "main":
                    error(name, "only the entry file may define main")
                if name.value != "main":
                    module_identifier(name, alias=True)
                if name.value in local:
                    error(name, "duplicate function")
                if name.value in aliases:
                    error(name, "function shadows module alias")
                if len({a.value for a, _ in params}) != len(params):
                    error(name, "duplicate parameter")
                local[name.value] = symbol(key, name.value)
            for module in program.imports.values():
                result.imports[module] = module

    for key in graph.order:
        unit = graph.units[key]
        program = unit.program
        local = tables[key]

        def rewrite(node, program=program, key=key, local=local):
            if isinstance(node, list):
                return [rewrite(x) for x in node]
            if not isinstance(node, tuple):
                return node
            if node[0] == "foreign":
                return ("foreign", node[1], rewrite(node[2]), node[3])
            if node[0] == "qualified":
                _, t, args, alias = node
                target = program.native[alias.value].name
                if t.value not in tables[target]:
                    error(t, f"unknown function {target}.{t.value}")
                if t.value not in graph.units[target].program.exports:
                    error(t, f"private function {target}.{t.value}")
                return (
                    "call",
                    replace(t, value=tables[target][t.value]),
                    rewrite(args),
                )
            if node[0] == "call":
                _, t, args = node
                if t.value == "main" and key:
                    error(t, "entry point is not in library scope")
                if t.value in program.native or t.value in program.imports:
                    error(t, "module alias requires a qualified call")
                return (
                    "call",
                    replace(t, value=local.get(t.value, t.value)),
                    rewrite(args),
                )
            return tuple(rewrite(x) for x in node)

        with located(unit.path):
            for name, args, ret, body in program:
                ident = local[name.value]
                result.origins[ident] = unit.path
                result.aliases[ident] = set(program.imports) | set(program.native)
                result.append((replace(name, value=ident), args, ret, rewrite(body)))
    return result
