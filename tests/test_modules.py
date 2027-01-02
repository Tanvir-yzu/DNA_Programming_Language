import os
import random
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from dna.backend import build
from dna.compiler import CompileError, Module, Parser, compile_source, program_for
from dna.module_cache import Cache, cache_for
from dna.modules import Graph


class Grammar(unittest.TestCase):
    def test_export_and_locations(self):
        program = Parser(
            "import lib.calc as c\npub def f() -> int:\n    return c.add(1,2)"
        ).parse()
        self.assertEqual(program.exports, {"f"})
        self.assertEqual(program.native["c"].name, "lib.calc")
        call = program[0][3][0][2]
        self.assertEqual((call[0], call[1].line, call[1].col), ("qualified", 3, 14))

    def test_bad_imports(self):
        for src in (
            "import a",
            "import ../x as x",
            "import a as heap",
            "import a as x\nimport b as x",
            "import a as x\nimport a as y",
            "import con as a",
            "import python as p",
            "pub def main() -> int:\n    return 0",
        ):
            with self.subTest(src=src), self.assertRaises(CompileError):
                Parser(src).parse()


class Project(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(
            prefix="DNA modules \u09ac\u09be\u0982\u09b2\u09be "
        )
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "project"
        self.root.mkdir()

    def file(self, name, src):
        path = self.root / (name + ".dna")
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(src, encoding="utf-8")


class GraphTests(Project):
    def test_diamond(self):
        self.file("lib/util", "pub def value() -> int:\n    return 5")
        for name in ("left", "right"):
            self.file(
                name, "import lib.util as u\npub def f() -> int:\n    return u.value()"
            )
        graph = Graph("import left as a\nimport right as b\nprint(a.f())", self.root)
        self.assertEqual(graph.order, ["lib.util", "left", "right", ""])

    def test_chain(self):
        self.file("a", "import b as b")
        self.file("b", "import a as a")
        with self.assertRaisesRegex(
            CompileError, r"b.dna:1:8: import cycle .*main.dna -> a -> b -> a"
        ):
            Graph("import a as a", self.root)
        self.file("b", "import Missing as x")
        with self.assertRaisesRegex(
            CompileError, r"b.dna:1:8: missing module .*main.dna -> a -> b -> Missing"
        ):
            Graph("import a as a", self.root)
        with (
            patch("dna.modules.MAX_FILES", 2),
            self.assertRaisesRegex(CompileError, "file limit"),
        ):
            Graph("import a as a", self.root)
        with (
            patch("dna.modules.MAX_DEPTH", 2),
            self.assertRaisesRegex(CompileError, "depth limit"),
        ):
            Graph("import a as a", self.root)

    def test_paths(self):
        self.file("Case", "def helper() -> int:\n    return 1")
        with self.assertRaisesRegex(CompileError, "exact case"):
            Graph("import case as c", self.root)
        os.link(self.root / "Case.dna", self.root / "other.dna")
        with self.assertRaisesRegex(CompileError, "ambiguous"):
            Graph("import Case as c\nimport other as d", self.root)
        self.file("outside/lib", "print(42)")
        alias = self.base / "RUNNER~1"

        def link(target, path):
            if os.name == "nt":
                import _winapi

                _winapi.CreateJunction(str(target), str(path))
            else:
                path.symlink_to(target, target_is_directory=True)

        link(self.root, alias)
        self.assertEqual(Graph("import Case as c", alias).root, self.root.resolve())
        outside = self.base / "other"
        outside.mkdir()
        link(outside, self.root / "escape")
        with self.assertRaisesRegex(CompileError, "junctions"):
            Graph("import escape.lib as e", self.root)
        with self.assertRaisesRegex(CompileError, "only function"):
            Graph("import outside.lib as o", self.root)


class Names(Project):
    def test_access(self):
        self.file(
            "calc",
            "def hidden() -> int:\n    return 1\npub def add(a:int,b:int) -> int:\n    return a+b",
        )
        for body, msg in [
            ("print(c.hidden())", "private function"),
            ("print(c.none())", "unknown function"),
            ("c=1", "shadows"),
            ("print(add(1,2))", "unknown function"),
            ("print(c())", "qualified call"),
            ("def c() -> int:\n    return 1", "shadows"),
        ]:
            with self.subTest(body=body), self.assertRaisesRegex(CompileError, msg):
                compile_source("import calc as c\n" + body, self.root)
        for bad in [
            "def f() -> int:\n    return 0\ndef f() -> int:\n    return 1",
            "def main() -> int:\n    return 0",
            "def f() -> int:\n    return main()",
        ]:
            self.file("calc", bad)
            with self.assertRaises(CompileError):
                compile_source("import calc as c\nprint(1)", self.root)

    def test_scoped(self):
        for mod, value in (("a", 10), ("b", 20)):
            self.file(
                mod,
                f"def hidden() -> int:\n    return {value}\npub def f() -> int:\n    return hidden()",
            )
        ir = compile_source(
            "import a as x\nimport b as y\nprint(x.f()+y.f())", self.root
        )
        self.assertEqual(ir.count("define i64 @tl_m."), 4)
        self.assertNotIn("@dna_rpc", ir)


class Safety(Project):
    def app(self, source, opt=2):
        ir = compile_source("import lib as l\n" + source, self.root)
        exe = build(ir, self.base / "result.exe", opt, self.root)
        return subprocess.run(
            [exe],
            cwd=self.base,
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )

    def test_checked_interfaces(self):
        self.file(
            "lib",
            "pub def increment(x: UInt64) -> UInt64:\n    return x+uint(1)\npub def echo(x: Float32) -> Float32:\n    return x\npub def pass_map(x: Map) -> Map:\n    return x",
        )
        done = self.app(
            "print(int64(l.increment(uint(9))))\nprint(f64(l.echo(f32(2.5))))"
        )
        self.assertEqual((done.returncode, done.stdout), (0, "10\n2.5\n"))
        for src in [
            "l.increment(5)",
            "l.echo(1.0)",
            "l.pass_map(1)",
            "l.increment()",
            "l.echo(f32(1.0),2)",
            "a=heap(1)\nl.echo(a)",
        ]:
            with self.subTest(src=src), self.assertRaises(CompileError):
                compile_source("import lib as l\n" + src, self.root)

    def test_invalid_library(self):
        for body, reason in [
            ("a=heap(1)\nb=move(a)\nreturn get(a,0)", "after move"),
            ("a=heap(1)\nb=borrow(a)\nc=borrow_mut(a)\nreturn 0", "conflicting borrow"),
            ("a=heap(1)\nb=borrow_mut(a)\nreturn b", "cannot be copied"),
            ("a=heap(1)\nreturn a", "cannot be copied"),
            ("return 1.5", "expected Int"),
        ]:
            self.file("lib", "pub def f() -> int:\n    " + body.replace("\n", "\n    "))
            with (
                self.subTest(body=body),
                self.assertRaisesRegex(CompileError, "lib.dna:.*" + reason),
            ):
                compile_source("import lib as l\nprint(l.f())", self.root)

    def test_nested_cleanup(self):
        self.file(
            "lib",
            """pub def read(n:int) -> int:
    a=heap(1)
    b=move(a)
    if n == 0:
        m=borrow_mut(b)
        set(m,0,30)
    r=borrow(b)
    return get(r,n)+n
""",
        )
        for n in (0, 1, -1):
            done = self.app(f"owner=heap(4)\nprint(l.read({n}))")
            self.assertEqual(
                (done.returncode, done.stdout), (0, "30\n") if not n else (71, "")
            )
        self.file(
            "lib", "pub def overflow(n:int) -> int:\n    a=heap(2)\n    return n+1"
        )
        self.assertEqual(
            self.app("a=heap(1)\nprint(l.overflow(9223372036854775807))").returncode, 71
        )


class Linking(Project):
    def test_cli_and_ir(self):
        repo = Path(__file__).resolve().parents[1]
        self.file(
            "nested/util", "pub def sum_pair(a:int,b:int) -> int:\n    return a+b"
        )
        for name in ["left", "right"]:
            self.file(
                name,
                "import nested.util as u\npub def f() -> int:\n    return u.sum_pair(5,10)",
            )
        self.file("app", "import left as a\nimport right as b\nprint(a.f()+b.f())")
        entry = self.root / "app.dna"

        def invoke(*args, expected=0):
            p = subprocess.run(
                [sys.executable, "-m", "dna", *args],
                cwd=self.base,
                env=dict(
                    os.environ,
                    PYTHONPATH=str(repo),
                    DNA_NO_UPDATE_NOTICES="1",
                    PYTHONIOENCODING="cp1252",
                ),
                capture_output=True,
                text=True,
                timeout=40,
                check=False,
            )
            self.assertEqual(p.returncode, expected, p.stderr)
            return p.stdout

        invoke("check", entry)
        ir = invoke("emit-ir", entry)
        self.assertEqual(
            ir.count("define i64 @tl_m.6e65737465642e7574696c.sum_pair"), 1
        )
        self.assertEqual(ir.count("define i32 @main()"), 1)
        self.assertNotIn("@dna_call", ir)
        invoke("emit-ir", entry, "-o", self.root / "left.dna", expected=1)
        for level in ["-O0", "-O3"]:
            self.assertEqual(invoke("run", entry, level), "30\n")
            exe = self.base / ("built" + level + ".exe")
            self.assertIn(r"\u09ac", invoke("build", entry, level, "-o", exe))
            result = subprocess.run(
                [exe],
                cwd=self.base,
                env=dict(os.environ, PATH=""),
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual((result.returncode, result.stdout), (0, "30\n"))


class Mutations(Project):
    def test_fuzz_native_frontend(self):
        rng = random.Random(610)
        self.file("calc", "pub def add(a:int,b:int) -> int:\n    return a+b")
        seed = "import calc as c\nprint(c.add(10,20))"
        for _ in range(1000):
            source = seed
            for _ in range(rng.randrange(1, 5)):
                i = rng.randrange(len(source))
                source = (
                    source[:i]
                    + rng.choice(" ._a0/\\():\n,#'*+")
                    + source[i + rng.randrange(2) :]
                )
            try:
                compile_source(source, self.root)
            except CompileError:
                pass


class Incremental(Project):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(Path, "home", return_value=self.base))
        self.file("leaf", "pub def get_value() -> int:\n    return 10")
        self.file(
            "lib", "import leaf as l\npub def f() -> int:\n    return l.get_value()"
        )
        self.file("other", "def helper() -> int:\n    return 0")
        self.source = "import lib as l\nimport other as o\nprint(l.f())"

    def lower(self, opt=2):
        funcs, g = program_for(self.source, self.root)
        c = Cache(g, opt)
        ir = Module(funcs).emit(cache=c)
        c.prune()
        return ir, c

    def test_invalidation(self):
        first, cold = self.lower()
        self.assertEqual(len(cold.misses), 4)
        second, warm = self.lower()
        self.assertEqual((second, len(warm.hits)), (first, 4))
        self.file("leaf", "pub def get_value() -> int:\n    return 20")
        third, c = self.lower()
        self.assertNotEqual(first, third)
        self.assertEqual(c.hits, ["other"])
        for item in c.directory.glob("*.ir"):
            item.write_bytes(b"forged")
        repaired, c = self.lower()
        self.assertEqual((third, len(c.misses)), (repaired, 4))
        self.assertEqual(len(self.lower(3)[1].misses), 4)
        with patch("dna.module_cache.tool", return_value="changed"):
            self.assertEqual(len(self.lower()[1].misses), 4)
        (self.root / "dna.bindings.json").write_text("{}")
        self.assertEqual(len(self.lower()[1].misses), 4)
        self.file("leaf", "pub def get_value() -> float:\n    return 1.5")
        with self.assertRaises(CompileError):
            self.lower()

    def test_cache_boundary(self):
        _, g = program_for(self.source, self.root)
        with patch.object(Path, "home", return_value=self.root):
            self.assertIsNone(cache_for(g, 2))
        c = Cache(g, 2)
        (c.directory / "key").write_bytes(b"bad")
        self.assertIsNone(cache_for(g, 2))

    def test_parallel(self):
        _, g = program_for(self.source, self.root)
        Cache(g, 2)

        def run(i):
            ir, _ = self.lower()
            exe = build(ir, self.base / f"parallel{i}.exe", 2, self.root)
            return subprocess.check_output([exe], text=True)

        with ThreadPoolExecutor(3) as workers:
            self.assertEqual(list(workers.map(run, range(3))), ["10\n"] * 3)
        self.assertEqual(len(self.lower()[1].hits), 4)
