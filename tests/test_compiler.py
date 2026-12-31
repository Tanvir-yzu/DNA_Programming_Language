import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from dna.compiler import compile_source,CompileError

ROOT=Path(__file__).resolve().parents[1]
def main(body): return 'fn main() -> Int { '+body+' }'
def run(source,level=2,cmd='run'):
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'test.dna'; path.write_text(source,encoding='utf-8')
        return subprocess.run([sys.executable,'-m','dna',cmd,str(path),*(['-O',str(level)] if cmd=='run' else [])],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",timeout=20)

class Frontend(unittest.TestCase):
    def test_ir(self):
        self.assertIn('define i64 @tl_main()',compile_source(main('return 0;')))
    def test_negative(self):
        cases=[
            ('let x = true; return x;', 'expected Int'),
            ('let x = 1; x = 2; return 0;', 'immutable'),
            ('return unknown;', 'unknown variable'),
            ('let x = 1; let x = 2; return 0;', 'duplicate'),
            ('if 3 { return 1; } return 0;', 'expected Bool'),
            ('print("abc" == "def"); return 0;', 'equality'),
            ('return 9223372036854775808;', 'out of range'),
            ('return 0; print(2);','unreachable'),
            ('while true { print(1); }','missing return'),
            ('let x: String = 1; return 0;', 'expected String'),
            ('missing(); return 0;','unknown function'),
            ('return 2 + false;','expected Int'),
            ('return 0', 'expected ;'),
            ('print("unterminated); return 0;', 'unexpected character'),
            ('assert(1); return 0;', 'expected Bool'),
            ('if true { let x = 2; } return x;', 'unknown variable')]
        for body,msg in cases:
            with self.subTest(body=body):
                with self.assertRaisesRegex(CompileError,msg): compile_source(main(body))
    def test_no_main(self):
        with self.assertRaisesRegex(CompileError,'requires fn main'): compile_source('fn other() -> Int { return 0; }')
    def test_duplicate_function(self):
        with self.assertRaisesRegex(CompileError,'duplicate function'): compile_source(main('return 0;')*2)
    def test_duplicate_parameter(self):
        with self.assertRaisesRegex(CompileError,'duplicate parameter'): compile_source('fn f(a: Int, a: Int) -> Int { return a; }'+main('return 0;'))
    def test_args(self):
        with self.assertRaisesRegex(CompileError,'incorrect number'): compile_source('fn f(a: Int) -> Int { return a; }'+main('return f();'))

class Native(unittest.TestCase):
    def expect(self,body,stdout,level=2):
        r=run(main(body),level)
        self.assertEqual(r.returncode,0,r.stderr); self.assertEqual(r.stdout,stdout)
    def test_precedence(self): self.expect('print(1+2*3); print((1+2)*3); return 0;','7\n9\n')
    def test_signed_math(self): self.expect('print(-7/3); print(-7%3); print(-9223372036854775808); return 0;','-2\n-1\n-9223372036854775808\n')
    def test_strings_percent_unicode(self): self.expect('print("হ্যালো 100%"); print("line\\nnext"); return 0;','হ্যালো 100%\nline\nnext\n')
    def test_bool(self): self.expect('print(true); print(!true); print(4>=4); return 0;','true\nfalse\ntrue\n')
    def test_short_circuit(self): self.expect('print(false && (1/0 == 0)); print(true || (1/0 == 0)); return 0;','false\ntrue\n')
    def test_nested_flow(self): self.expect('var x = 0; while x<4 { if x%2==0 { print(x); } else { print(x*10); } x=x+1; } return 0;','0\n10\n2\n30\n')
    def test_shadow(self): self.expect('let x=2; if true { let x=5; print(x); } print(x); return 0;','5\n2\n')
    def test_traps(self):
        for body in ['print(9223372036854775807+1);','print(1/0);','print(-9223372036854775808/-1);','print(-(-9223372036854775808));','print(3037000500*3037000500);','print(-9223372036854775808% -1);','assert(false);']:
            with self.subTest(body=body):
                r=run(main(body+' return 0;'))
                self.assertNotEqual(r.returncode,0)
    def test_void(self):
        r=run('fn say(s: String) -> Void { print(s); }'+main('say("ok"); return 0;'))
        self.assertEqual((r.returncode,r.stdout),(0,'ok\n'),r.stderr)
    def test_optimization_levels(self):
        for level in range(4):
            with self.subTest(level=level): self.expect('print(8*7); return 0;','56\n',level)
    def test_all_examples(self):
        for name,value in [('hello','Hello, DNA!'),('loops','5050'),('fibonacci','6765'),('contracts','25')]:
            with self.subTest(name=name):
                r=run((ROOT/'examples'/f'{name}.dna').read_text())
                self.assertEqual(r.returncode,0,r.stderr); self.assertIn(value,r.stdout)
    def test_cli_error(self):
        r=run(main('return false;'),cmd='check')
        self.assertEqual(r.returncode,1); self.assertIn('expected Int',r.stderr)
    def test_exit_status(self):
        self.assertEqual(run(main('return 7;')).returncode,7)
if __name__=='__main__': unittest.main()
