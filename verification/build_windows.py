"""Build in a clean temporary tree and exercise a real previous runtime."""

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1]
env = dict(os.environ, DNA_NO_UPDATE_NOTICES="1")
env.pop("PYTHONPATH", None)


def run(cwd, *cmd, **options):
    return subprocess.run(cmd, cwd=cwd, env=env, check=True, **options)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


with tempfile.TemporaryDirectory(prefix="dna-build-") as tmp:
    work = Path(tmp) / "stage"
    for folder in (
        "dna",
        "native",
        "bootstrap",
        ".github",
        "examples",
        "installer",
        "vscode-dna",
    ):
        shutil.copytree(
            root / folder,
            work / folder,
            ignore=shutil.ignore_patterns(
                ".dna", "__pycache__", "node_modules", "target"
            ),
        )
    for name in ("dna.cmd", "server.dna", "SETUP.md", "README_BN.md"):
        shutil.copy(root / name, work / name)
    (work / "main.dna").write_bytes(
        subprocess.check_output(["git", "show", "HEAD:main.dna"], cwd=root)
    )
    run(work, work / "native/build-native.cmd")
    run(work, sys.executable, ".github/scripts/package_windows.py")
    run(
        work,
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        "installer/build.ps1",
    )
    dist = work / "dist"
    for line in (dist / "SHA256SUMS.txt").read_text().splitlines():
        expected, name = line.split()
        assert digest(dist / name) == expected
        print("verified SHA256", name, expected, flush=True)
    previous = Path(tmp) / "previous"
    archive = Path(tmp) / "source.zip"
    run(root, "git", "archive", "--format=zip", "-o", archive, "v0.5.5")
    with ZipFile(archive) as z:
        z.extractall(previous)
    run(previous, previous / "native/build-native.cmd")
    exe = previous / "bin/dna.exe"
    project = previous / "my-project"
    project.mkdir()
    (project / "dna.toml").write_text(
        '[packages]\n"rust:checked"="1"\n"python:python-slugify"="8.0.4"\n'
    )
    (project / "dna.bindings.json").write_text(
        '{"python.slug":{"package":"python:python-slugify","path":"slugify","calls":{"slug":{"target":"slugify","args":["String"],"returns":"String"}}}}'
    )
    (project / "main.dna").write_text(
        'import rust.checked as rs\nimport python.slug as s\n\ndef main() -> int:\n    print(s.slug("Runtime Project"))\n    print(rs.add(40,2))\n    return 0\n'
    )
    run(project, exe, "pkg", "install")
    files = [
        "dna.toml",
        "dna.bindings.json",
        "dna.lock",
        "main.dna",
        ".dna/installed.json",
        ".dna/dynamic.py",
        ".dna/venv/Scripts/python.exe",
    ]
    hashes = [digest(project / f) for f in files]

    def verify(version):
        assert (
            version
            in run(
                project, exe, "--full", "--version", capture_output=True, text=True
            ).stdout
        )
        assert (
            run(
                project,
                exe,
                "--full",
                "run",
                "main.dna",
                capture_output=True,
                text=True,
            ).stdout.strip()
            == "runtime-project\n42"
        )
        assert hashes == [digest(project / f) for f in files]
        print("PASS project and dependency preservation", version, flush=True)

    verify("0.5.5")
    sys.path.insert(0, str(work))
    from dna import updater

    folder = previous / "bin/updates"
    updater.install(
        folder, updater.state(folder), "0.6.0", next(dist.glob("*.zip")).read_bytes()
    )
    verify("0.6.0")
    run(project, exe, "--full", "update", "--rollback", input="yes\n", text=True)
    verify("0.5.5")
    target = root / "dist/hardening-060"
    target.mkdir(parents=True, exist_ok=True)
    for f in [*dist.iterdir(), work / "bin/dna-language.vsix"]:
        shutil.copy2(f, target / f.name)
    print("PASS staged build and rollback", flush=True)
