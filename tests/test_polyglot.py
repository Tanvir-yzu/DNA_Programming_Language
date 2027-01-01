import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from dna.adapters import PINS
from dna.backend import BackendError, build
from dna.compiler import CompileError, compile_source
from dna.doctor import inspect_source
from dna.packages import install, metadata

DEMO = Path(__file__).resolve().parents[1] / "examples/polyglot"
IMPORTS = """import python.numpy as np
import go.math as gm
import rust.checked as rs
import python.torch as pt
"""


class Frontend(unittest.TestCase):
    @unittest.skipIf(sys.version_info < (3, 11), "pkg needs tomllib")
    def test_package_cli(self):
        with tempfile.TemporaryDirectory() as tmp:

            def cli(*args, code=0):
                result = subprocess.run(
                    [sys.executable, "-m", "dna", "pkg", *args],
                    cwd=tmp,
                    env=dict(os.environ, PYTHONPATH=str(DEMO.parents[1])),
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                self.assertEqual(result.returncode, code, result.stderr)
                return result.stdout

            cli("init")
            cli("add", "rust:checked")
            cli("add", "python:numpy")
            cli("add", "python:NumPy", code=1)
            cli("add", "python:numpy", "--version", "1.0", code=1)
            cli("add", "go:math")
            cli("add", "python:torch")
            cli("add", "go:unknown", code=1)
            cli("update", "python:numpy")
            self.assertIn("python:numpy 2.4.6", cli("list"))
            for name in ("python:numpy", "go:math", "python:torch"):
                cli("remove", name)
            cli("install")
            cli("install", "--offline")
            self.assertEqual(cli("list"), "rust:checked 1\n")

    def test_examples(self):
        for path in DEMO.glob("?*.dna"):
            self.assertEqual(inspect_source(path.read_text()), [])
            self.assertIn("call i32 @dna_call", compile_source(path.read_text()))

    def test_rejections(self):
        for body, reason in [
            ("a=heap(2,Float64)\nb=borrow(a)\nprint(gm.sum(b))", "Int64 array"),
            ("a=heap(2,Float64)\nset(a,0,1)", "expected Float64"),
            ("import go.math as gm\nprint(0)", "duplicate module alias"),
            ("print(np.sin(1))", "unknown adapter function"),
            ("print(bad.add(1,2))", "unknown module"),
            ("print(np.sum3(1,2))", "number"),
            ("print(rs.add(True,1))", "expected Int"),
            ("print(gm.isqrt(2.0))", "expected Int"),
            ("print(1.0+1)", "expected Float64"),
            ("print(1.0e999)", "nonfinite"),
            ("a=heap(2)\nb=borrow_mut(a)\nprint(gm.sum(a))", "conflicts"),
            ("a=heap(1)\nb=move(a)\nprint(gm.sum(a))", "after move"),
            ("a=pt.tensor3(1,2,3)\nset(a,0,9)", "immutable"),
            ("a=pt.tensor3(1,2,3)\nb=a", "cannot be copied"),
            ("a=pt.tensor3(missing,2,3)", "unknown variable"),
        ]:
            with self.subTest(body=body):
                with self.assertRaisesRegex(CompileError, reason):
                    compile_source(IMPORTS + body)
                self.assertTrue(inspect_source(IMPORTS + body))

    @unittest.skipIf(sys.version_info < (3, 11), "pkg needs tomllib")
    def test_hash_and_no_implicit_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            deps = {"python:numpy": PINS["python:numpy"]}
            cache = root / ".dna/cache"
            cache.mkdir(parents=True)
            wheel = "numpy-2.4.6-py3-none-any.whl"
            (cache / wheel).write_bytes(b"corrupt")
            (root / "dna.lock").write_text(
                json.dumps(dict(metadata(deps), wheels={wheel: "0" * 64}))
            )
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                install(root, deps, True)
            with self.assertRaises(BackendError):
                build(
                    compile_source(IMPORTS + "print(0)"),
                    root / "missing.exe",
                    project=root,
                )
            self.assertFalse((root / ".dna/venv").exists())


@unittest.skipUnless(
    os.getenv("DNA_INTEGRATION"), "set DNA_INTEGRATION=1 after demo install"
)
class Integration(unittest.TestCase):
    def execute(self, source, level=2, status=0):
        with tempfile.TemporaryDirectory() as temp:
            path = build(compile_source(source), Path(temp) / "app.exe", level, DEMO)
            result = subprocess.run(
                [path],
                capture_output=True,
                text=True,
                timeout=60,
                env=dict(os.environ, DNA_AUDIT="1"),
                check=False,
            )
            self.assertEqual(result.returncode, status, result.stderr)
            self.assertIn("live=0 workers=0", result.stderr)
            return result.stdout

    def test_real_workers(self):
        for level in (0, 2):
            for file, expected in [
                ("main.dna", "60\n12\n72\n"),
                ("tensor.dna", "72\n"),
            ]:
                self.assertEqual(
                    self.execute((DEMO / file).read_text(), level), expected
                )

    def test_repeated_and_float(self):
        self.assertEqual(
            self.execute(
                IMPORTS
                + """def main() -> int:
    i = 0
    while i < 1000:
        a = heap(2)
        set(a,0,np.sum3(10,20,30))
        set(a,1,gm.isqrt(144))
        b = borrow(a)
        assert(gm.sum(b) == rs.add(60,12))
        i = i+1
    assert(rs.invert(False))
    assert(rs.chars("hé😊") == 3)
    x: Float64 = 3.5
    floats = heap(2,Float64)
    moved = move(floats)
    ref = borrow_mut(moved)
    set(ref,1,(x-1.0)*2.0/4.0)
    print(get(ref,1))
    return 0
"""
            ),
            "1.25\n",
        )

    def test_nonfinite_and_tensor_cleanup(self):
        self.assertEqual(
            self.execute(IMPORTS + "a=heap(2)\nprint(1.0/0.0)", status=71), ""
        )
        self.assertEqual(
            self.execute(
                IMPORTS + "a=heap(2)\nt=pt.tensor3(1,gm.isqrt(-1),3)", status=66
            ),
            "",
        )

    def test_nested_cleanup(self):
        for expr, code in [
            ("rs.add(9223372036854775807,1)", 65),
            ("np.sum3(9223372036854775807,0,1)", 65),
            ("gm.isqrt(-1)", 66),
            ("get(inner,2)", 71),
            ("gm.sum(inner)", 65),
        ]:
            with self.subTest(expr=expr):
                source = (
                    IMPORTS
                    + f"""def fail() -> int:
    inner = heap(2)
    set(inner,0,9223372036854775807)
    set(inner,1,1)
    return {expr}

def main() -> int:
    outer = heap(2)
    print(fail())
    return 0
"""
                )
                self.assertEqual(self.execute(source, status=code), "")

    def test_protocol_errors(self):
        # Isolated fixture. Only the test executable sees this replacement worker.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            deps = {"python:numpy": PINS["python:numpy"]}
            (root / "dna.toml").write_text('[packages]\n"python:numpy"="2.4.6"\n')
            base = root / ".dna"
            base.mkdir()
            subprocess.run(
                [sys.executable, "-m", "venv", "--without-pip", base / "venv"],
                check=True,
            )
            from dna.packages import digest

            lock = root / "dna.lock"
            lock.write_text(json.dumps(dict(metadata(deps), wheels={})))
            worker = base / "worker.py"
            shutil.copyfile(DEMO / ".dna/worker.py", worker)
            (base / "installed.json").write_text(
                json.dumps({"lock": digest(lock), "worker": digest(worker)})
            )
            app = build(
                compile_source(
                    "import python.numpy as np\na=heap(2)\nprint(np.sum3(1,2,3))"
                ),
                root / "protocol.exe",
                0,
                root,
            )
            for body, code in [
                ("import os;os._exit(9)", 67),
                ("import sys;sys.stdout.buffer.write(bytes([255]*4))", 68),
                ("import sys;sys.stdout.buffer.write(bytes([2,0,0,0,9,0]))", 68),
                ("import time;time.sleep(10)", 69),
            ]:
                worker.write_text(body)
                r = subprocess.run(
                    [app],
                    capture_output=True,
                    text=True,
                    timeout=6,
                    env=dict(os.environ, DNA_AUDIT="1", DNA_TIMEOUT_MS="1500"),
                    check=False,
                )
                self.assertEqual((r.returncode, r.stdout), (code, ""), r.stderr)
                self.assertIn("live=0 workers=0", r.stderr)
