import os, platform, shutil, subprocess, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CC=shutil.which("clang") or shutil.which("cc") or shutil.which("gcc")
SUFFIX=".exe" if os.name=="nt" else ""
@unittest.skipUnless(CC,"C toolchain required")
class NativeCLI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix="dna cli test ")
        cls.root=Path(cls.tmp.name)
        (cls.root/"bin").mkdir()
        cls.exe=cls.root/"bin"/("dna"+SUFFIX)
        if os.name=="nt":
            (cls.root/"native").mkdir()
            shutil.copy2(ROOT/"native/frontend.py", cls.root/"native")
            shutil.copytree(ROOT/"dna", cls.root/"dna", ignore=shutil.ignore_patterns("__pycache__"))
        obj=cls.root/"seed.o"
        subprocess.run([CC,"-std=c11","-O2","-Dmain=dna_translate_main","-c",str(ROOT/"bootstrap/seed.c"),"-o",str(obj)],check=True)
        subprocess.run([CC,"-std=c11","-O2",str(ROOT/"native/driver.c"),str(obj),"-o",str(cls.exe)],check=True)
    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()
    def cmd(self,*args,data=b''):
        env=os.environ.copy();env["DNA_CC"]=CC
        return subprocess.run([str(self.exe),*map(str,args)],input=data,capture_output=True,timeout=30,env=env,cwd=self.root)
    def sample(self,name="arithmetic"):
        return ROOT/"bootstrap/examples"/(name+".dna")
    def test_version(self):
        r=self.cmd("--version");self.assertEqual(r.returncode,0);self.assertIn(b"DNA 0.5.0",r.stdout)
    def test_doctor(self):
        src = self.root / "doctor test.dna"
        src.write_text("total = 30\nprint(totl)")
        r = self.cmd("doctor", src)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn(b"doctor test.dna:2:7: error", r.stdout)
        self.assertIn(b"Did you mean 'total'?", r.stdout)
        src.write_text('print("DO_NOT_RUN")')
        r = self.cmd("doctor", src, "--strict", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(b'"errors": 0', r.stdout)
        self.assertNotIn(b"DO_NOT_RUN", r.stdout)
        src.write_text('a = 10\nb = 20\nc = a + b\nprint("total"{c})')
        r = self.cmd("doctor", src)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(b"PROGRAM OUTPUT", r.stdout)
        self.assertTrue(r.stdout.rstrip().endswith(b"total 30"))
        self.assertNotIn(b"PROGRAM OUTPUT", self.cmd("doctor", src, "--check-only").stdout)
    def test_run(self):
        r=self.cmd("run",self.sample());self.assertEqual((r.returncode,r.stdout.strip()),(0,b"50"),r.stderr)
    def test_print_strings_and_integers(self):
        src = self.root / "print.dna"
        src.write_text('fn main() -> Int { print("Tanvir"); print("100%"); print(42); return 0; }')
        r = self.cmd("run", src)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.splitlines(), [b"Tanvir", b"100%", b"42"])
    def test_print_script(self):
        src = self.root / "script.dna"
        for code, lines in [('print("Tanvir")', [b"Tanvir"]),
                            ('# demo\nprint("a) # b")\nprint((20 + 22)) # end', [b"a) # b", b"42"])]:
            src.write_text(code)
            r = self.cmd("run", src)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.splitlines(), lines)
    def test_labelled_output(self):
        src = self.root / "label.dna"
        for code in [
            'a = 10\nb = 20\nc = a+b\nprint("total"{c})\nprint("100% "{c})',
            'fn main() { let c = 30; println!("total {}", c); println!("100% {}", c); }',
        ]:
            with self.subTest(code=code):
                src.write_text(code)
                r = self.cmd("run", src)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(r.stdout.splitlines(), [b"total 30", b"100% 30"])
    def test_short_programs(self):
        src = self.root / "sum.dna"
        for code in [
            "a = 10\nb = 20\nc = a+b\nprint(c)",
            "a = 10;\nb = 20;\nc = a+b;\nprint(c);",
            "a = 10\na = a + 20\nprint(a)",
            'fn main() { let mut a = 10; a = a + 20; println!("{}", a); }',
            (ROOT / "examples/rust_style.dna").read_text(),
        ]:
            with self.subTest(code=code):
                src.write_text(code)
                r = self.cmd("run", src)
                self.assertEqual((r.returncode, r.stdout.strip()), (0, b"30"), r.stderr)
        src.write_text("fn main() { let a = 10; a = 20; }")
        self.assertNotEqual(self.cmd("check", src).returncode, 0)
    def test_recursive(self):
        r=self.cmd("run",self.sample("recursive"),"-O","3");self.assertEqual((r.returncode,r.stdout.strip()),(0,b"6765"),r.stderr)
    def test_run_stdin(self):
        r=self.cmd("run",self.sample("echo"),data=b"native stdin\n")
        self.assertEqual((r.returncode,r.stdout.strip()),(0,b"native stdin"),r.stderr)
    def test_build(self):
        dest=self.root/("my binary"+SUFFIX)
        r=self.cmd("build",self.sample(),"-o",dest,"-O3");self.assertEqual(r.returncode,0,r.stderr)
        self.assertTrue(dest.is_file())
        out=subprocess.check_output([str(dest)]);self.assertEqual(out.strip(),b"50")
        again=self.cmd("build",self.sample(),"-o",dest)
        self.assertNotEqual(again.returncode,0)
        self.assertEqual(subprocess.check_output([str(dest)]).strip(),b"50")
    def test_check(self):
        r=self.cmd("check",self.sample());self.assertEqual(r.returncode,0,r.stderr);self.assertIn(b"not full DNA",r.stdout)
    def test_emit(self):
        r=self.cmd("emit-c",self.sample());self.assertEqual(r.returncode,0,r.stderr);self.assertIn(b"int64_t",r.stdout)
        dest=self.root/"export.c"
        r=self.cmd("emit-c",self.sample(),"-o",dest);self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(dest.read_bytes(),self.cmd("emit-c",self.sample()).stdout)
    def test_space_and_metacharacter_filename(self):
        f=self.root/"safe & test.dna"
        f.write_text("fn main() -> Int { print(42); return 0; }",encoding="utf-8")
        r=self.cmd("run",f);self.assertEqual((r.returncode,r.stdout.strip()),(0,b"42"),r.stderr)
    def test_exit_status(self):
        f=self.root/"status.dna";f.write_text("fn main() -> Int { return 7; }")
        r=self.cmd("run",f);self.assertEqual(r.returncode,7)
    def test_missing_and_invalid(self):
        self.assertNotEqual(self.cmd("run",self.root/"missing.dna").returncode,0)
        bad=self.root/"invalid.dna";bad.write_text("fn main() -> Int { print(; }")
        self.assertNotEqual(self.cmd("check",bad).returncode,0)
        self.assertNotEqual(self.cmd("run",self.sample(),"-O9").returncode,0)
    def test_does_not_overwrite_source(self):
        src=self.root/"original.dna";src.write_text("fn main() -> Int { return 0; }")
        before=src.read_bytes()
        self.assertNotEqual(self.cmd("build",src,"-o",src).returncode,0)
        self.assertEqual(src.read_bytes(),before)
if __name__=="__main__":unittest.main()
