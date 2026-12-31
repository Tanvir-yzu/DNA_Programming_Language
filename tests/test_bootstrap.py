"""Actual self-hosted subset generation and behavior equivalence checks."""
from pathlib import Path
import hashlib, os, shutil, subprocess, sys, tempfile, unittest
from dna.compiler import compile_source,CompileError
from dna.backend import build
ROOT=Path(__file__).resolve().parents[1]
CC=shutil.which('clang') or shutil.which('cc') or shutil.which('gcc')
SUFFIX='.exe' if os.name=='nt' else ''
def compile_c(source, exe):
    subprocess.run([CC,'-std=c11','-O2',str(source),'-o',str(exe)],check=True)
def translate(program,source,path):
    with open(source,'rb') as i,open(path,'wb') as o:
        subprocess.run([str(program)],stdin=i,stdout=o,check=True,timeout=30)
@unittest.skipUnless(CC,'C toolchain required for native bootstrap')
class BootstrapTests(unittest.TestCase):
    def test_self_rebuild_and_equivalent_programs(self):
        compiler=ROOT/'bootstrap/compiler.dna'
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            seed=build(compile_source(compiler.read_text()),base/('seed'+SUFFIX),2)
            c2=base/'stage2.c'; c3=base/'stage3.c'; c4=base/'stage4.c'
            s2=base/('stage2'+SUFFIX); s3=base/('stage3'+SUFFIX)
            translate(seed,compiler,c2); compile_c(c2,s2)
            translate(s2,compiler,c3); compile_c(c3,s3)
            translate(s3,compiler,c4)
            self.assertEqual(c2.read_bytes(),c3.read_bytes())
            self.assertEqual(c3.read_bytes(),c4.read_bytes())
            print('bootstrap C SHA256:',hashlib.sha256(c2.read_bytes()).hexdigest())
            for name,data,output in [('arithmetic',b'',b'50'),('recursive',b'',b'6765'),('echo',b'DNA portable I/O\n',b'DNA portable I/O')]:
                with self.subTest(example=name):
                    src=ROOT/'bootstrap/examples'/f'{name}.dna'
                    base_exe=build(compile_source(src.read_text()),base/('baseline'+SUFFIX),2)
                    c=base/'demo.c'; exe=base/('demo'+SUFFIX)
                    translate(s3,src,c); compile_c(c,exe)
                    ref=subprocess.run([str(base_exe)],input=data,capture_output=True,check=True).stdout
                    actual=subprocess.run([str(exe)],input=data,capture_output=True,check=True).stdout
                    self.assertEqual(ref,actual); self.assertEqual(actual.strip(),output)
    def test_io_static_checks(self):
        for body in ['read_byte(3);','write_byte(true);','write_text(1);']:
            with self.subTest(body=body):
                with self.assertRaises(CompileError):
                    compile_source('fn main() -> Int {'+body+' return 0;}')
if __name__=='__main__':unittest.main()
