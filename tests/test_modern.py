import unittest
from textwrap import dedent, indent
from dna.compiler import compile_source,CompileError
from test_compiler import run,ROOT

def modern(body): return 'def main() -> int:\n'+indent(dedent(body).strip(),'    ')+'\n'
class Modern(unittest.TestCase):
    def assert_run(self,body,output):
        r=run(modern(body))
        self.assertEqual((r.returncode,r.stdout),(0,output),r.stderr)
    def test_examples(self):
        for name,value in [('modern','Hello, DNA!\n5050\ntrue\n'),('buffer','49\n')]:
            with self.subTest(name=name):
                r=run((ROOT/'examples'/f'{name}.dna').read_text())
                self.assertEqual((r.returncode,r.stdout),(0,value),r.stderr)
    def test_print_script(self):
        r = run('print("Tanvir")\nprint((20 + 22))')
        self.assertEqual((r.returncode, r.stdout), (0, 'Tanvir\n42\n'), r.stderr)
        with self.assertRaises(CompileError):
            compile_source('print("Tanvir")\ndef main() -> int:\n    return 0')
    def test_labelled_output(self):
        for code in [
            'a = 10\nb = 20\nc = a+b\nprint("total"{c})\nprint("100% "{c})',
            'fn main() { let c = 30; println!("total {}", c); println!("100% {}", c); }',
        ]:
            with self.subTest(code=code):
                r = run(code)
                self.assertEqual((r.returncode, r.stdout), (0, "total 30\n100% 30\n"), r.stderr)
    def test_short_programs(self):
        for code in [
            "a = 10\nb = 20\nc = a+b\nprint(c)",
            "a = 10;\nb = 20;\nc = a+b;\nprint(c);",
            'fn main() { let mut a = 10; a = a + 20; println!("{}", a); }',
            (ROOT / "examples/rust_style.dna").read_text(),
        ]:
            with self.subTest(code=code):
                r = run(code)
                self.assertEqual((r.returncode, r.stdout), (0, "30\n"), r.stderr)
        with self.assertRaisesRegex(CompileError, "immutable"):
            compile_source("fn main() { let a = 10; a = 20; }")
    def test_print(self):
        self.assert_run('''
            x = 20
            y: int = 30
            print(x + y)
            print('simple # string')
            return 0
        ''','50\nsimple # string\n')
    def test_short_circuit(self):
        self.assert_run('''
            print(False and (1 / 0 == 0))
            print(True or (1 / 0 == 0))
            print(not 2 == 3)
            return 0
        ''','false\ntrue\ntrue\n')
    def test_multiline(self):
        self.assert_run('''
            x = (
                2 +
                3
            )
            print(x)
            return 0
        ''','5\n')
    def test_nested_blocks(self):
        self.assert_run('''
            x = 0
            while x < 3:
                if x == 1:
                    print("one")
                else:
                    print(x)
                x = x + 1
            return 0
        ''','0\none\n2\n')
    def test_layout_errors(self):
        for source in [
            'def main() -> int:\nreturn 0\n',
            'def main() -> int:\n    x = 0\n  return 0\n',
            'def main() -> int:\n\treturn 0\n',
            'def main() -> int\n    return 0\n',
            'def main() -> int:\n    x = 1\n        return 0\n',
        ]:
            with self.subTest(source=source):
                with self.assertRaises(CompileError): compile_source(source)
    def test_type_stability(self):
        with self.assertRaisesRegex(CompileError,'expected Int'):
            compile_source(modern('x = 1\nx = True\nreturn 0'))
    def test_immutable(self):
        with self.assertRaisesRegex(CompileError,'immutable'):
            compile_source(modern('let x = 1\nx = 2\nreturn 0'))
    def test_buffer_zero_and_length(self):
        self.assert_run('''
            data = buffer(4)
            print(get(data, 3))
            set(data, 1, 123)
            print(get(data, 1))
            print(len(data))
            return 0
        ''','0\n123\n4\n')
    def test_buffer_reinitializes(self):
        self.assert_run('''
            i = 0
            while i < 2:
                data = buffer(2)
                print(get(data, 0))
                set(data, 0, 1)
                i = i + 1
            return 0
        ''','0\n0\n')
    def test_buffer_index_traps(self):
        for idx in [-1,4,9223372036854775807]:
            with self.subTest(idx=idx):
                r=run(modern(f'data = buffer(4)\nprint(get(data, {idx}))\nreturn 0'))
                self.assertNotEqual(r.returncode,0)
                r=run(modern(f'data = buffer(4)\nset(data, {idx}, 99)\nreturn 0'))
                self.assertNotEqual(r.returncode,0)
    def test_buffer_non_aliasing(self):
        for body,msg in [
            ('data = buffer(2)\ncopy = data\nreturn 0','cannot be copied'),
            ('data = buffer(2)\ndata = buffer(3)\nreturn 0','cannot be reassigned'),
            ('let data = buffer(2)\nset(data, 0, 42)\nreturn 0','immutable buffer'),
            ('data = buffer(2)\nreturn data','cannot be copied'),
            ('data = buffer(0)\nreturn 0','1..4096'),
            ('data = buffer(4097)\nreturn 0','1..4096'),
            ('n=2\ndata = buffer(n)\nreturn 0','integer literal'),
            ('data = buffer(2)\nset(data, True, 1)\nreturn 0','expected Int'),
            ('data = buffer(2)\nset(data, 0, False)\nreturn 0','expected Int'),
            ('data = buffer(2)\nprint(get(data, 0))\nreturn len(5)','requires a local buffer name'),
        ]:
            with self.subTest(body=body):
                with self.assertRaisesRegex(CompileError,msg): compile_source(modern(body))
    def test_buffer_scope(self):
        with self.assertRaisesRegex(CompileError,'unknown variable'):
            compile_source(modern('if True:\n    data = buffer(2)\nreturn len(data)'))
    def test_buffer_ir_no_heap(self):
        ir=compile_source(modern('data = buffer(4)\nreturn get(data, 0)'))
        self.assertIn('alloca [4 x i64]',ir)
        self.assertNotIn('@malloc',ir)
        self.assertNotIn('@free',ir)
        self.assertIn('icmp uge',ir)
if __name__=='__main__': unittest.main()
