"""Package the tested Windows CLI and exercise it outside the source tree."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]


def main():
    binary = ROOT / "bin/dna.exe"
    version = subprocess.check_output([binary, "--version"], text=True).split()[1]
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    archive = output / f"DNA-{version}-windows-x64.zip"
    files = [binary, ROOT / "dna.cmd", ROOT / "native/frontend.py", ROOT / "server.dna",
             ROOT / "main.dna", ROOT / "SETUP.md", ROOT / "README_BN.md",
             *sorted((ROOT / "dna").glob("*.py")), *sorted((ROOT / "examples").glob("*.dna"))]
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as package:
        for file in files:
            package.write(file, file.relative_to(ROOT))
        package.write(ROOT / ".github/scripts/START-HERE.txt", "START-HERE.txt")

    with tempfile.TemporaryDirectory(prefix="DNA release test ") as tmp:
        extracted = Path(tmp) / "DNA"
        with ZipFile(archive) as package:
            package.extractall(extracted)
        exe = extracted / "bin/dna.exe"

        def verify(expected, *args):
            result = subprocess.check_output([exe, *args], cwd=tmp, timeout=30, text=True)
            if expected not in result:
                raise RuntimeError(f"Unexpected output for {args}: {result}")

        verify(f"DNA {version}", "--version")
        verify("Hello, DNA!", "run", extracted / "examples/hello.dna")
        verify("5050", "run", extracted / "examples/modern.dna")
        verify("0 errors", "doctor", extracted / "examples/modern.dna", "--check-only")
        verify("--port", "serve", "--help")

    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (output / "SHA256SUMS.txt").write_text(f"{digest}  {archive.name}\n", encoding="ascii", newline="\n")
    print(f"Verified {archive.name} ({digest})")


if __name__ == "__main__":
    main()
