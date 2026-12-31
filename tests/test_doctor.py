import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from dna.doctor import inspect_source
from dna.terminal import render


class Doctor(unittest.TestCase):
    def test_terminal_report(self):
        source = 'total = 4\nprint(totl)'
        issues = inspect_source(source)
        def report(color):
            return render("main.dna", source.splitlines(), issues, 1, 0,
                          strict=False, color=color, unicode=color, columns=48)
        plain = report(False)
        self.assertNotIn("🧬", plain)
        self.assertNotIn("\x1b", plain)
        self.assertIn("main.dna:2:7: error", plain)
        self.assertIn("1 | total = 4", plain)
        code, marker = plain.splitlines()[6:8]
        self.assertEqual(code.index("totl"), marker.index("^~~~"))
        styled = report(True)
        self.assertIn("🧬 DNA Doctor", styled)
        self.assertIn("\x1b[", styled)
        self.assertIn("ERROR", styled)
        self.assertIn("Did you mean 'total'?", styled)

    def test_safe_terminal_text(self):
        source = 'print("bad\x1b[2J)'
        report = render("main.dna", [source], inspect_source(source), 1, 0,
                        strict=False, color=False, unicode=False, columns=40)
        self.assertNotIn("\x1b", report)
        self.assertIn("unclosed string", report)

    def test_hints_and_source_locations(self):
        for code, line, col, hint in [
            ('total = 4\nprint("total"{totl})', 2, 15, "Did you mean 'total'"),
            ('a = 2\nprint(a\nb = 3', 2, 6, "matching ')'"),
            ('print(")") # (\nprint(2))', 2, 9, "extra delimiter"),
            ('fn main() {\n let x = 2\n print(x);\n}', 2, 11, "preceding statement"),
            ('fn main() {\n let x = 1;\n x = 3;\n}', 3, 2, "let mut"),
            ('a = 2\nprint("hi)', 2, 7, "Close the string"),
        ]:
            with self.subTest(code=code):
                issue, = inspect_source(code)
                self.assertEqual((issue.severity, issue.line, issue.column), ("error", line, col))
                self.assertIn(hint, issue.hint)

    def test_independent_functions(self):
        issues = inspect_source("fn f() -> Int { return xyz; }\nfn main() { print(unknown); }")
        self.assertEqual([i.line for i in issues], [1, 2])

    def test_warnings(self):
        issues = inspect_source('a = 10\nb = 10 / 0\nprint(b)')
        self.assertEqual([(i.severity, i.line) for i in issues], [('warning', 1), ('warning', 2)])
        self.assertEqual(inspect_source('a = 10\nprint("total"{a})'), [])
        self.assertEqual(inspect_source('print("0 / 0") # 10 / 0'), [])

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "my program.dna"
            def doctor(*args):
                return subprocess.run([sys.executable, "-m", "dna", "doctor", str(path), *args],
                                      capture_output=True, text=True, timeout=10)
            self.assertEqual(doctor().returncode, 1)
            path.write_text('a = 10\nprint("DO_NOT_RUN")')
            before = path.read_bytes()
            result = doctor("--json")
            self.assertEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout)["warnings"], 1)
            self.assertNotIn("DO_NOT_RUN", result.stdout)
            strict = doctor("--strict")
            self.assertEqual(strict.returncode, 1)
            self.assertNotIn("PROGRAM OUTPUT", strict.stdout)
            checked = doctor("--check-only")
            self.assertEqual(checked.returncode, 0)
            self.assertNotIn("DO_NOT_RUN", checked.stdout)
            self.assertEqual(path.read_bytes(), before)
            path.write_text("a = 1\nprint(missing)")
            result = doctor()
            self.assertEqual(result.returncode, 1)
            self.assertIn("my program.dna:2:7: error", result.stdout)
            self.assertIn("print(missing)", result.stdout)
            self.assertIn("^", result.stdout)
            self.assertNotIn("PROGRAM OUTPUT", result.stdout)

    def test_program_output_and_exit_code(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "program.dna"
            path.write_text('fn main() -> Int { print("hello"); return 7; }')
            result = subprocess.run([sys.executable, "-m", "dna", "doctor", str(path)],
                                    capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 7, result.stderr)
            self.assertIn("PROGRAM OUTPUT", result.stdout)
            self.assertNotIn("Program not run", result.stdout)
            self.assertTrue(result.stdout.rstrip().endswith("hello"))
