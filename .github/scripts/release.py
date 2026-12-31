"""Prepare the same patch version on every runner and write release assets."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "dist"
FILES = ["dna/__init__.py", "native/driver.c", "tests/test_native_cli.py",
         "vscode-dna/package.json", "SETUP.md", "README_BN.md", "native/README.md"]
VERSION = re.compile(r"v(\d+)\.(\d+)\.(\d+)")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, encoding="utf-8").strip()


def prepare():
    old = re.search(r"'(\d+\.\d+\.\d+)'", (ROOT / FILES[0]).read_text()).group(1)
    numbers = tuple(map(int, old.split(".")))
    tags = git("tag", "--merged", "HEAD", "--list", "v*").splitlines()
    previous = max((tuple(map(int, m.groups())) for tag in tags
                    if (m := VERSION.fullmatch(tag))), default=(0, 0, 0))
    if numbers < previous:
        raise ValueError("Source version is behind the last release")
    if numbers == previous and git("rev-parse", "v" + old + "^{commit}") != git("rev-parse", "HEAD"):
        numbers = (*numbers[:2], numbers[2] + 1)
    version = ".".join(map(str, numbers))
    for name in FILES:
        path = ROOT / name
        data = path.read_bytes()
        if old.encode() not in data:
            raise ValueError(f"Version mismatch in {name}")
        if old != version:
            path.write_bytes(data.replace(old.encode(), version.encode()))
    print(version)


def metadata(version):
    if not VERSION.fullmatch("v" + version):
        raise ValueError("Invalid release version")
    tag = "v" + version
    repo = os.environ["GITHUB_REPOSITORY"]
    base = f"https://github.com/{repo}/releases/download/{tag}/"
    setup = f"DNA-Setup-{version}-windows-x64.exe"
    archive = f"DNA-{version}-windows-x64.zip"
    report = json.loads((DIST / "SIGNATURE_REPORT.json").read_text(encoding="utf-8-sig"))
    assets = {}
    for name in [setup, archive]:
        data = (DIST / name).read_bytes()
        assets[name] = dict(url=base + name, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    manifest = dict(version=version, tag=tag, source=os.environ["GITHUB_SHA"],
                    platform="windows-x64", installer=assets[setup], portable=assets[archive],
                    authenticode=report["status"], notes=base+"RELEASE_NOTES.md")
    (DIST / "latest.json").write_text(json.dumps(manifest, indent=2)+"\n", encoding="utf-8")
    tags = git("tag", "--merged", "HEAD", "--list", "v*", "--sort=-version:refname").splitlines()
    prev = next((item for item in tags if VERSION.fullmatch(item) and item != tag), None)
    commits = git("log", "-8", "--format=- %s (%h)", f"{prev}..HEAD" if prev else "HEAD")
    commits = commits.replace("@", "@\u200b")
    changes = ("- Added Windows console output for Unicode text and emoji.\n"
               "- Added native CLI support for programs beginning with def.\n"
               "- Added numbered releases with downloadable build provenance.\n") if version == "0.5.1" else ""
    notes = f"""# DNA {version} · Windows x64

[Download installer]({base}{setup}) · [Portable ZIP]({base}{archive}) · [Setup guide](https://github.com/{repo}/blob/{tag}/SETUP.md)

DNA is experimental. Setup checks Python, LLVM, MSVC and the Windows SDK and can install missing tools via WinGet.
After installation, open a new terminal and run `dna --version`.

## Verification

Windows Authenticode status is **{report['status']}**. GitHub build provenance verifies the build origin separately.
Compare the SHA-256 values with [SHA256SUMS.txt]({base}SHA256SUMS.txt) before running Setup.

~~~powershell
Get-FileHash .\\{setup} -Algorithm SHA256
gh attestation verify .\\{setup} --repo {repo}
~~~

Installer size is {assets[setup]['bytes']:,} bytes. Installer SHA-256 is `{assets[setup]['sha256']}`.

## Recent changes

{changes}{commits}
"""
    (DIST / "RELEASE_NOTES.md").write_text(notes, encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        prepare()
    else:
        metadata(sys.argv[1])
