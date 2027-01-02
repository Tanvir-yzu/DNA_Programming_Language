import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from dna.backend import build
from dna.bindings import read, table
from dna.compiler import CompileError, compile_source
from dna.doctor import inspect_source
from dna.packages import check, install, manifest
from dna.projects import validate_catalog
from dna.rust_gen import local_crate

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples/universal"
PY = "import python.pandas as pd\nimport python.numpy as np\nimport python.slug as slug\n"


class Catalog(unittest.TestCase):
    def test_local_crate_aliased_project_and_escape(self):
        def link(alias, target):
            if os.name == "nt":
                import _winapi

                _winapi.CreateJunction(str(target), str(alias))
            else:
                alias.symlink_to(target, target_is_directory=True)

        with tempfile.TemporaryDirectory(prefix="DNA replay ") as tmp:
            base = Path(tmp)
            project = base / "runneradmin"
            alias = base / "RUNNER~1"
            crate = project / "demo" / "stats"
            crate.mkdir(parents=True)
            (crate / "Cargo.toml").touch()
            # NTFS with 8.3 generation enabled already created RUNNER~1.
            # Use that real alias when present, otherwise simulate it.
            if not alias.exists():
                link(alias, project)
            self.assertTrue(alias.samefile(project))
            root = alias / "demo"
            self.assertFalse(crate.resolve().is_relative_to(root))
            self.assertEqual(local_crate(root, "stats"), crate.resolve())
            outside = base / "other"
            outside.mkdir()
            (outside / "Cargo.toml").touch()
            link(project / "demo" / "escape", outside)
            for invalid in ("escape", "missing", "../../other"):
                with self.assertRaisesRegex(ValueError, "inside project"):
                    local_crate(root, invalid)

    def test_examples(self):
        for name in ("main.dna", "collections.dna", "extended.dna"):
            source = (DEMO / name).read_text()
            self.assertIn("call i32 @dna_rpc", compile_source(source, DEMO))
            self.assertFalse(inspect_source(source, DEMO))

    def test_type_checks(self):
        for body, message in [
            ("a=heap(2,Float64)\nprint(np.total(a))", "expected Int"),
            ("a=heap(2)\nb=borrow_mut(a)\nprint(np.total(a))", "exclusive"),
            ("a=heap(2)\nb=move(a)\nprint(np.total(a))", "after move"),
            ("a=heap(2)\nb=pd.series(a)\nc=b", "cannot be copied"),
            ("print(pd.size(2))", "expected local object"),
            ("a=heap(2)\nprint(np.copy_i64(a))", "initialize"),
            ('print(slug.make("abc",sep="-"))', "keyword"),
            ('print(slug.make("abc",separator=1))', "expected String"),
            ("print(np.unbound(1))", "unknown adapter"),
            ("a=heap(2)\nprint(pd.series(a))", "local binding"),
        ]:
            with self.subTest(body=body):
                with self.assertRaisesRegex(CompileError, message):
                    compile_source(PY + body, DEMO)
                self.assertTrue(inspect_source(PY + body, DEMO))
        with self.assertRaisesRegex(CompileError, "unknown adapter"):
            compile_source(PY + "print(0)")

    def test_distinct_encodings(self):
        for body in [
            'print(b.upper("x1"))',
            'print(m.copy("[1]"))',
            "print(b.upper(m.copy('{}')))",
        ]:
            with self.assertRaises(CompileError):
                compile_source(
                    "import go.bytes as b\nimport go.maps as m\n" + body, DEMO
                )

    def test_declarative_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = {
                "python.newlib": {
                    "package": "python:new-lib",
                    "path": "newlib.nested",
                    "calls": {
                        "answer": {
                            "target": "answer",
                            "args": ["Int"],
                            "returns": "Bool",
                        }
                    },
                }
            }
            f = root / "dna.bindings.json"
            f.write_text(json.dumps(data))
            self.assertIn(
                "call i32 @dna_rpc",
                compile_source(
                    "import python.newlib as lib\nprint(lib.answer(42))", root
                ),
            )
            with self.assertRaisesRegex(ValueError, "missing dependency"):
                validate_catalog(root, {})
            for bad in ["_private", "x.__class__", "a()", "x;bad"]:
                data["python.newlib"]["calls"]["answer"]["target"] = bad
                f.write_text(json.dumps(data))
                with self.assertRaises(ValueError):
                    table(read(root))

    @unittest.skipIf(sys.version_info < (3, 11), "requires tomllib")
    def test_install_failures_and_line_endings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            f = root / "dna.toml"
            f.write_text('[packages]\n"python:one-test"="1"\n"python:one_test"="1"\n')
            with self.assertRaisesRegex(ValueError, "duplicate"):
                manifest(f)
            f.write_text('[packages]\n"rust:checked"="1"\n')
            deps = manifest(f)
            install(root, deps, False)
            lock = root / "dna.lock"
            lock.write_bytes(lock.read_text().replace("\n", "\r\n").encode())
            check(root, deps)
            with self.assertRaisesRegex(ValueError, "offline install"):
                install(root, {"rust:regex": "1.0.0"}, True)
            with self.assertRaisesRegex(ValueError, "allow-build"):
                install(root, {"rust:regex": "1.0.0"}, False)


@unittest.skipUnless(
    os.getenv("DNA_UNIVERSAL"), "install examples/universal and set DNA_UNIVERSAL=1"
)
class RealPackages(unittest.TestCase):
    def run_app(self, source, level=2, expected=0):
        with tempfile.TemporaryDirectory() as tmp:
            exe = build(
                compile_source(source, DEMO), Path(tmp) / "test.exe", level, DEMO
            )
            r = subprocess.run(
                [exe],
                capture_output=True,
                text=True,
                timeout=60,
                env=dict(os.environ, DNA_AUDIT="1"),
                check=False,
            )
            self.assertEqual(r.returncode, expected, r.stderr)
            self.assertIn("live=0 workers=0", r.stderr)
            return r.stdout

    def test_mixed_modules(self):
        source = (DEMO / "mixed.dna").read_text()
        lock = (DEMO / "dna.lock").read_bytes()
        self.assertEqual(self.run_app(source, 3), "42\n")
        failure = "import mathlib as calc\na=heap(3)\nprint(calc.invalid())"
        self.assertEqual(self.run_app(failure, expected=70), "")
        self.assertEqual(lock, (DEMO / "dna.lock").read_bytes())

    def test_programs(self):
        for file, expected in [
            (
                "main.dna",
                "72\n550e8400-e29b-41d4-a716-446655440000\ndna_package_engine\n",
            ),
            ("extended.dna", "60,000\n72\n"),
            ("collections.dna", '11\n414243\n{"count":3}\n1.25\n'),
        ]:
            for level in (0, 2):
                with self.subTest(file=file, opt=level):
                    self.assertEqual(
                        self.run_app((DEMO / file).read_text(), level), expected
                    )

    def test_cleanup_across_frames(self):
        for body, code in [
            ('u=uuid.parse("invalid")', 70),
            ('rx=re.compile("[")', 70),
            ('print(js.decode("oops"))', 70),
            ("x=offset.offset(1)\nprint(offset.apply(x,9223372036854775807))", 70),
            ("b=np.copy_i64(a)\nprint(get(b,2))", 71),
            ("print(9223372036854775807+pd.size(s))", 71),
        ]:
            with self.subTest(body=body):
                source = (
                    PY
                    + """import go.uuid as uuid
import rust.regex as re
import rust.json as js
import rust.stats as offset
def fail() -> int:
    a=heap(2)
    s=pd.series(a)
    """
                    + body.replace("\n", "\n    ")
                    + """
    return 0
def main() -> int:
    outer=heap(8)
    print(fail())
    return 0
"""
                )
                self.assertEqual(self.run_app(source, expected=code), "")

    def test_inferred_binding(self):
        self.assertEqual(
            self.run_app(PY + 'print(slug.slugify("Hello World"))'), "hello-world\n"
        )

    def test_repeated_objects(self):
        self.assertEqual(
            self.run_app(
                PY
                + """def main() -> int:
    a=heap(3)
    i=0
    while i<1000:
        set(a,0,i)
        b=np.copy_i64(a)
        s=pd.series(b)
        assert(pd.total(s)==i)
        i=i+1
    print(i)
    return 0
"""
            ),
            "1000\n",
        )

    def test_v2_faults(self):
        # Replace a worker only in this test's private copy after binding.
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            for name in ("dna.toml", "dna.lock", "dna.bindings.json"):
                shutil.copy(DEMO / name, project / name)
            shutil.copytree(DEMO / "stats", project / "stats")
            base = project / ".dna"
            base.mkdir()
            for f in (DEMO / ".dna").iterdir():
                if f.is_file():
                    shutil.copy(f, base / f.name)
            subprocess.run(
                [sys.executable, "-m", "venv", "--without-pip", base / "venv"],
                check=True,
            )
            source = PY + "a=heap(2)\nprint(np.total(a))"
            exe = build(
                compile_source(source, project), project / "fault.exe", 0, project
            )
            worker = base / "dynamic.py"
            for body, code in [
                (
                    "import sys,struct;sys.stdout.buffer.write(struct.pack('<IBIBBq',14,3,1,0,1,0)[:-1])",
                    68,
                ),
                (
                    "import sys,struct;sys.stdout.buffer.write(struct.pack('<IBIBBd',15,3,1,0,2,float('nan')))",
                    68,
                ),
                ("import os;os._exit(7)", 67),
                ("import time;time.sleep(10)", 69),
                ("import sys;sys.stdout.buffer.write(bytes([255]*4))", 68),
                (
                    "import sys;sys.stdout.buffer.write(bytes([8,0,0,0,2,2,0,0,0,0,1,49]))",
                    68,
                ),
                (
                    "import sys;sys.stdout.buffer.write(bytes([8,0,0,0,2,1,0,0,0,0,3,49]))",
                    68,
                ),
            ]:
                worker.write_text(body)
                r = subprocess.run(
                    [exe],
                    capture_output=True,
                    text=True,
                    timeout=7,
                    env=dict(os.environ, DNA_TIMEOUT_MS="1500", DNA_AUDIT="1"),
                    check=False,
                )
                self.assertEqual((r.returncode, r.stdout), (code, ""), r.stderr)
                self.assertIn("live=0 workers=0", r.stderr)
            with self.assertRaisesRegex(ValueError, "stale"):
                check(project, {"python:numpy"})
