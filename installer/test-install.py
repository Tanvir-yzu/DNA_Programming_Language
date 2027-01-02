"""Exercise the actual EXE only in a disposable GitHub-hosted Windows job."""
import hashlib
import json
from contextlib import chdir
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen
import winreg


def user_value(key, name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            return winreg.QueryValueEx(handle, name)[0]
    except FileNotFoundError:
        return ""


def setup(exe, *options):
    log = exe.parent / "test-setup.log"
    try:
        subprocess.run([str(exe), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                        f"/LOG={log}", *options], timeout=180, check=True)
    except subprocess.SubprocessError:
        if log.exists():
            print(log.read_text(encoding="utf-8", errors="replace")[-3500:])
        raise
    finally:
        # Inno's uninstaller can return while its temporary process still
        # owns the log. Wait for Windows to release it before cleanup.
        for attempt in range(61):
            try:
                log.unlink(missing_ok=True)
                break
            except PermissionError as exc:
                if exc.winerror != 32 or attempt == 60:
                    raise
                time.sleep(0.5)


def test_install():
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError("Requires a disposable GitHub-hosted runner")
    installer, = Path("dist").resolve().glob("DNA-Setup-*.exe")
    before = user_value("Environment", "Path")
    with tempfile.TemporaryDirectory() as tmp:
        app = Path(tmp) / "DNA installation"
        project = Path(tmp) / "My project"
        project.mkdir()
        source = project / "test.dna"
        source.write_text('print("Hello from another directory")')
        # Use the published setup as the actual upgrade baseline. Keep it
        # outside dist so it cannot be included in the candidate artifacts.
        previous = Path(tmp) / "DNA-Setup-0.5.5-windows-x64.exe"
        with urlopen("https://github.com/Tanvir-yzu/DNA_Programming_Language/releases/download/v0.5.5/" + previous.name, timeout=60) as response:
            previous.write_bytes(response.read(16 * 1024 * 1024))
        if hashlib.sha256(previous.read_bytes()).hexdigest() != "c63f1ed0a3cfcb8cd55050fea34a5eba0cf1700b79a8b6066ddac8f66d3e5503":
            raise ValueError("prior installer SHA-256 mismatch")
        setup(previous, f"/DIR={app}", "/TASKS=path,associate", "/CURRENTUSER")
        exe = app / "bin/dna.exe"
        def installed_version():
            return subprocess.check_output([exe, "--full", "--version"], cwd=project, text=True, timeout=30).strip()
        assert installed_version() == "DNA 0.5.5"
        assert user_value("Environment", "Path").split(";").count(str(app)) == 1
        (app / "personal.dna").write_text("my program")
        (app / "examples/main.dna").write_text("edited sample")
        sys.path.insert(0, str(Path.cwd()))
        from dna import updater
        archive, = Path("dist").glob("DNA-*-windows-x64.zip")
        version = archive.name.removeprefix("DNA-").removesuffix("-windows-x64.zip")
        sums = (archive.parent / "SHA256SUMS.txt").read_text().splitlines()
        for artifact in (archive, installer):
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
            if f"{digest}  {artifact.name}" not in sums:
                raise ValueError(f"SHA-256 mismatch for {artifact.name}")
            print("Verified SHA-256", artifact.name, digest)
        directory = app / "bin/updates"
        updater.install(directory, updater.state(directory), version, archive.read_bytes())
        assert installed_version() == "DNA " + version
        subprocess.run([exe, "--full", "update", "--rollback"], cwd=project,
                       input="yes\n", text=True, check=True, timeout=30)
        assert installed_version() == "DNA 0.5.5"
        print("Verified installed runtime upgrade and rollback to 0.5.5")
        for attempt in range(2):
            setup(installer, f"/DIR={app}", "/TASKS=path,associate", "/CURRENTUSER")
            assert installed_version() == "DNA " + version
            assert user_value("Environment", "Path").split(";").count(str(app)) == 1
            assert user_value(r"Software\Classes\TanvirYzu.DNA.Source\shell\open\command", "")
            assert (app / "personal.dna").read_text() == "my program"
            assert (app / "examples/main.dna").read_text() == "edited sample"
        assert (app / "examples/main.dna").read_text() == "edited sample"
        env = os.environ.copy()
        env["PATH"] = os.path.expandvars(user_value("Environment", "Path")) + ";" + env["PATH"]
        with chdir(project):
            launcher = shutil.which("dna", path=env["PATH"])
        assert launcher and Path(launcher) == app / "dna.cmd", launcher

        def run(*args):
            return subprocess.check_output([launcher, *args], cwd=project, env=env,
                                           timeout=40, text=True).strip()

        assert "DNA " in run("--version")
        assert run("run", "test.dna") == "Hello from another directory"
        assert "0 errors" in run("doctor", "test.dna", "--check-only")
        run("build", "test.dna", "-o", "test.exe")
        assert subprocess.check_output([project / "test.exe"]).strip() == b"Hello from another directory"
        print("Command tests passed from", project)
        with subprocess.Popen([launcher, "serve", app / "examples/server.dna", "--port", "18742"],
                              cwd=project, env=env) as process:
            try:
                for _ in range(30):
                    if process.poll() is not None:
                        raise RuntimeError("Server exited early")
                    try:
                        with urlopen("http://127.0.0.1:18742/health", timeout=2) as response:
                            assert json.load(response) == {"status": "ok"}
                        break
                    except OSError:
                        time.sleep(1)
                else:
                    raise RuntimeError("No health response")
            finally:
                if process.poll() is None:
                    subprocess.run(["taskkill", "/pid", str(process.pid), "/t", "/f"], check=True)
        setup(app / "unins000.exe")
        for _ in range(30):
            if (not (app / "bin/dna.exe").exists() and not (app / "unins000.exe").exists()
                    and user_value("Environment", "Path") == before):
                break
            time.sleep(1)
        assert not (app / "bin/dna.exe").exists()
        assert not (app / "unins000.exe").exists()
        assert user_value("Environment", "Path") == before
        assert not user_value(r"Software\Classes\TanvirYzu.DNA.Source\shell\open\command", "")
        assert (app / "personal.dna").read_text() == "my program"
        assert (app / "examples/main.dna").read_text() == "edited sample"
        assert source.read_text() == 'print("Hello from another directory")'
        print("Installation, update, HTTP and uninstall checks passed")


if __name__ == "__main__":
    test_install()
