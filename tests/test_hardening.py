import contextlib
import io
import json
import random
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from dna import dynamic_worker as worker
from dna.backend import build
from dna.bindings import table
from dna.compiler import CompileError, compile_source


def sample(x: int, *, enabled: bool) -> int:
    return x if enabled else 0


class WorkerTests(unittest.TestCase):
    def test_discovery(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            worker.discover(__name__)
        self.assertEqual(
            json.loads(out.getvalue())["sample"]["binding"]["keywords"], ["enabled"]
        )

    def test_mismatch(self):
        for tag, x in [
            (1, True),
            (2, 42),
            (3, 1),
            (4, "a\0"),
            (7, [float("inf")]),
        ]:
            with self.assertRaises((TypeError, OverflowError)):
                worker.encode(tag, x)
        with self.assertRaises(ValueError):
            worker.convert(7, "[NaN]")

    def test_exception(self):
        calls = table(
            {
                "python.m": {
                    "package": "python:math",
                    "path": "math",
                    "calls": {
                        "root": {
                            "target": "sqrt",
                            "args": ["Int"],
                            "returns": "Float64",
                        }
                    },
                }
            }
        )
        with self.assertRaisesRegex(ValueError, "domain|nonnegative"):
            worker.dispatch(struct.pack("<BIHBI", 2, 1, 1, 1, 2) + b"-1", calls)


class DenseTests(unittest.TestCase):
    def test_examples(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, expected in [
                ("dense", "Int64\ncpu\nC\n17"),
                ("scalars", "18446744073709551615\n4.5"),
            ]:
                src = (
                    Path(__file__).resolve().parents[1] / "examples" / (name + ".dna")
                ).read_text()
                exe = build(compile_source(src), Path(tmp) / (name + ".exe"))
                self.assertEqual(
                    subprocess.check_output([exe], text=True).strip(), expected
                )

    def test_errors(self):
        for body in [
            "x=uint(18446744073709551616)",
            "x=uint(1)+2",
            "x=f32(1.0)+2.0",
            "a=heap(1)\nb=move(a)\nc=reshape(a,1)",
            "a=heap(2)\nb=borrow_mut(a)\nc=slice(a,0,1)",
            "a=heap(2)\nb=reshape(a,1,2)\nprint(at(b,0))",
        ]:
            with self.assertRaises(CompileError):
                compile_source(body)

    def test_binary_frames(self):
        for tag, data in [
            (6, b""),
            (6, b"1"),
            (7, struct.pack("<d", float("inf"))),
            (3, struct.pack("<q", 2)),
        ]:
            with self.assertRaises(ValueError):
                worker.unpack(tag, data)
        for tag, x in [(6, [-2, 0, 2]), (7, [-0.25, 3.5])]:
            self.assertEqual(worker.unpack(tag, worker.encode(tag, x, True)), x)

    def test_tensor_contracts(self):
        for shape in [[], [0], [True], [2, 500001], [1] * 9]:
            with self.assertRaises(ValueError):
                worker.layout({"shape": shape, "dtype": "float32"}, 7)
        with self.assertRaises(ValueError):
            worker.layout({"shape": [1], "dtype": "uint8"}, 7)
        src = "def slice(i:int) -> int:\n    return i\n\ndef main() -> int:\n    n=slice(2)\n    return n\n"
        self.assertIn("@tl_slice", compile_source(src))

    def test_handles(self):
        h = int(worker.encode(5, object()))
        drop = struct.pack("<BIHBIq", 3, 3, 0, 5, 8, h)
        self.assertEqual(worker.dispatch(drop, {}), bytes(2))
        with self.assertRaises(KeyError):
            worker.dispatch(drop, {})
        with self.assertRaises(KeyError):
            worker.convert(5, str(h))

    def test_fuzz(self):
        rng = random.Random(609)
        calls = {
            "1": {
                "tags": [6],
                "module": "python.test",
                "path": "math",
                "target": "fsum",
                "result": 2,
            }
        }
        for _ in range(1000):
            data = rng.randbytes(rng.randrange(65))
            frame = (
                struct.pack("<BIHBI", rng.choice([2, 3]), 42, 1, 6, len(data)) + data
            )
            try:
                worker.dispatch(frame, calls)
            except (ValueError, TypeError, OverflowError, struct.error):
                pass
            token = "".join(rng.choices("xyz012()[]{}+-/*,.\\n ", k=30))
            try:
                compile_source("print(" + token + ")")
            except CompileError:
                pass
            with self.assertRaises(ValueError):
                table(
                    {
                        "python.test": {
                            "package": "python:test",
                            "path": "test",
                            "calls": {
                                "run": {
                                    "target": token + "!",
                                    "args": [],
                                    "returns": "Int",
                                }
                            },
                        }
                    }
                )
