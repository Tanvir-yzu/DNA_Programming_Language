import os
import platform
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from dna.compiler import compile_source,CompileError
from dna.backend import linux_object
from test_compiler import ROOT,run
from test_modern import modern

class OwnerTests(unittest.TestCase):
    def assert_run(self,body,output):
        for level in (0,3):
            with self.subTest(level=level):
                r=run(modern(body),level)
                self.assertEqual((r.returncode,r.stdout),(0,output),r.stderr)
    def test_move(self):
        self.assert_run('''
            n=5
            v=heap(n)
            set(v, 2, 43)
            w=move(v)
            print(len(w))
            print(get(w, 2))
            return 0
        ''','5\n43\n')
    def test_multiple_shared(self):
        self.assert_run('''
            v=heap(2)
            set(v,0,9)
            if True:
                a=borrow(v)
                b=borrow(v)
                print(get(a,0)+get(b,0))
                print(get(v,0))
            set(v,0,10)
            print(get(v,0))
            return 0
        ''','18\n9\n10\n')
    def test_mutable_lexical(self):
        self.assert_run('''
            v=heap(2)
            if True:
                a=borrow_mut(v)
                set(a,1,7)
                print(get(a,1))
            print(get(v,1))
            return 0
        ''','7\n7\n')
    def test_clone_forbidden(self):
        self.assert_run('''
            v=heap(2)
            w=move(v)
            z=move(w)
            print(len(z))
            return 0
        ''','2\n')
    def test_dynamic_length_and_invalid_bounds(self):
        for n in ('0','-1','1000001'):
            with self.subTest(n=n):
                r=run(modern(f'n={n}\nv=heap(n)\nreturn 0'))
                self.assertNotEqual(r.returncode,0)
        for idx in ('-1','2'):
            for op in (f'print(get(v,{idx}))',f'set(v,{idx},8)'):
                with self.subTest(op=op):
                    r=run(modern(f'v=heap(2)\n{op}\nreturn 0'))
                    self.assertNotEqual(r.returncode,0)
    def test_negative_ownership(self):
        for body,msg in [
            ('v=heap(1)\nw=move(v)\nprint(get(v,0))\nreturn 0','use after move'),
            ('v=heap(1)\nw=move(v)\nx=move(v)\nreturn 0','use after move'),
            ('v=heap(1)\na=borrow(v)\nb=borrow_mut(v)\nreturn 0','conflicting borrow'),
            ('v=heap(1)\na=borrow_mut(v)\nb=borrow(v)\nreturn 0','conflicting borrow'),
            ('v=heap(1)\na=borrow_mut(v)\nb=borrow_mut(v)\nreturn 0','conflicting borrow'),
            ('v=heap(1)\na=borrow(v)\nset(v,0,2)\nreturn 0','conflicts'),
            ('v=heap(1)\na=borrow_mut(v)\nprint(len(v))\nreturn 0','conflicts'),
            ('v=heap(1)\na=borrow(v)\nw=move(v)\nreturn 0','borrowed owner'),
            ('v=heap(1)\na=borrow(v)\nset(a,0,2)\nreturn 0','shared borrow'),
            ('let v=heap(1)\na=borrow_mut(v)\nreturn 0','mutable owner'),
            ('v=heap(1)\na=borrow(v)\nw=a\nreturn 0','cannot be copied'),
            ('v=heap(1)\nreturn v','cannot be copied'),
            ('v=heap(1)\na=borrow(v)\nreturn a','cannot be copied'),
            ('v=heap(1)\nif True:\n    w=move(v)\nreturn 0','same lexical block'),
            ('v=heap(True)\nreturn 0','expected Int'),
            ('v=heap(1)\na=borrow(v)\na=borrow(v)\nreturn 0','cannot be reassigned'),
            ('v=heap(1)\na=borrow(v)\nb=borrow(a)\nreturn 0','heap owner'),
            ('v=heap(1)\nif True:\n    a=borrow(v)\nreturn len(a)','unknown variable'),
        ]:
            with self.subTest(body=body):
                with self.assertRaisesRegex(CompileError,msg): compile_source(modern(body))
    def test_branch_return_borrow_state(self):
        src='''
def f(flag: bool) -> int:
    v=heap(2)
    if flag:
        a=borrow_mut(v)
        set(a,0,8)
        return get(a,0)
    else:
        a=borrow(v)
        return get(a,0)
def main() -> int:
    print(f(True))
    print(f(False))
    return 0
'''
        r=run(src)
        self.assertEqual((r.returncode,r.stdout),(0,'8\n0\n'),r.stderr)

    @unittest.skipUnless(platform.system()=='Linux' and shutil.which('cc'),'Linux linker-wrapper audit')
    def test_native_allocation_balance(self):
        source='''
def compute(flag: bool) -> int:
    v=heap(3)
    w=move(v)
    i=0
    while i<10:
        tmp=heap(i+1)
        if i==3 and flag:
            return len(tmp)
        i=i+1
    return len(w)

def noop() -> None:
    v=heap(10)

def main() -> int:
    noop()
    print(compute(True))
    print(compute(False))
    return 0
'''
        fixture=ROOT/'tests'/'alloc_audit.c'
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); obj=root/'audit.o'; exe=root/'audit'
            linux_object(compile_source(source),obj,0)
            subprocess.run(['cc',str(obj),str(fixture),'-Wl,--wrap=calloc','-Wl,--wrap=free','-o',str(exe)],check=True)
            result=subprocess.run([str(exe)],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(result.stdout,'4\n3\n')
        self.assertIn('allocations=17 frees=17 live=0',result.stderr)
if __name__=='__main__':unittest.main()
