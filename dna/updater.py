"""Stable GitHub releases, isolated CLI runtimes and an atomic activation file."""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from http.client import HTTPException
import uuid
from zipfile import ZipFile, BadZipFile

ROOT = Path(__file__).resolve().parents[1]
REPO = "Tanvir-yzu/DNA_Programming_Language"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES = f"https://github.com/{REPO}/releases"
LIMIT = 32 * 1024 * 1024
ERRORS = (OSError, ValueError, HTTPException, BadZipFile, subprocess.SubprocessError, RuntimeError)


def numbers(version):
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]{1,6}(\.[0-9]{1,6}){2}", version):
        raise ValueError("invalid DNA version")
    return tuple(map(int, version.split(".")))


def fetch(url, limit):
    request = Request(url, headers={"User-Agent": "DNA-update", "Accept": "*/*"})
    with urlopen(request, timeout=15) as response:
        final = urlsplit(response.geturl())
        if final.scheme != "https" or final.hostname not in {
            "api.github.com", "github.com", "release-assets.githubusercontent.com",
            "objects.githubusercontent.com"
        }:
            raise ValueError("unexpected release host")
        data = response.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError("invalid download size")
    return data


def latest():
    release = json.loads(fetch(API, 1024 * 1024))
    if (not isinstance(release, dict) or release.get("draft", True)
            or release.get("prerelease", True) or not isinstance(release.get("tag_name"), str)
            or not release["tag_name"].startswith("v")):
        raise ValueError("expected a published stable release")
    version = release["tag_name"][1:]
    numbers(version)
    return version, release.get("assets")


def download(version, assets):
    numbers(version)
    name = f"DNA-{version}-windows-x64.zip"
    base = f"{RELEASES}/download/v{version}/"
    if not isinstance(assets, list):
        raise ValueError("missing release assets")
    asset = next((a for a in assets if isinstance(a, dict) and a.get("name") == name), None)
    if not asset or asset.get("browser_download_url") != base + name:
        raise ValueError("missing Windows x64 ZIP")
    sums = fetch(base + "SHA256SUMS.txt", 65536).decode("ascii").splitlines()
    data = fetch(base + name, LIMIT)
    digest = hashlib.sha256(data).hexdigest()
    if (asset.get("size") != len(data) or asset.get("digest") != "sha256:" + digest
            or f"{digest}  {name}" not in sums):
        raise ValueError("SHA-256 or size mismatch; refusing to install")
    return data


def unpack(data, folder):
    # Never extract user projects, launch scripts or arbitrary archive paths.
    required = {"bin/dna.exe", "native/frontend.py", "dna/__init__.py",
                "dna/__main__.py", "dna/updater.py"}
    total = 0
    with ZipFile(io.BytesIO(data)) as archive:
        for item in archive.infolist():
            name = item.filename
            if name not in ("bin/dna.exe", "native/frontend.py") and not re.fullmatch(
                    r"dna/[a-zA-Z_][a-zA-Z_0-9]*\.py", name):
                continue
            total += item.file_size
            if total > LIMIT * 2:
                raise ValueError("oversized runtime")
            path = folder / name
            path.parent.mkdir(exist_ok=True)
            with path.open("xb") as stream:
                stream.write(archive.read(item))
            required.discard(name)
    if required:
        raise ValueError("incomplete DNA runtime")


def probe(folder, base=False):
    # The base executable redirects while an update is active. Check its
    # original frontend directly when returning to the initial installation.
    exe = folder / "bin/dna.exe"
    if not exe.is_file():
        raise ValueError("missing DNA executable")
    command = ([sys.executable, "-I", "-B", folder / "native/frontend.py"] if base
               else [exe, "--full"])
    output = subprocess.check_output([*command, "--version"], cwd=folder, timeout=20,
                                     stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    version = output.strip().removeprefix("DNA ")
    numbers(version)
    if not base:
        native = subprocess.check_output([exe, "--version"], cwd=folder, timeout=20, text=True)
        if not native.startswith("DNA " + version + " "):
            raise ValueError("runtime version mismatch")
    return version


def update_dir():
    if ROOT.parent.name == "updates" and re.fullmatch("[0-9a-f]{32}", ROOT.name):
        return ROOT.parent
    return ROOT / "bin/updates"


def state(directory):
    marker = directory / "active"
    if not marker.exists():
        return "base", "base"
    lines = marker.read_text(encoding="ascii").splitlines()
    if (len(lines) != 2 or not re.fullmatch("[0-9a-f]{32}", lines[0])
            or not re.fullmatch("base|[0-9a-f]{32}", lines[1])):
        raise ValueError("invalid local update state")
    return tuple(lines)


def activate(directory, expected, target, previous):
    # Fail safely on concurrent writers. Windows releases this lock on exit.
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        if state(directory) != expected:
            raise ValueError("another update completed; retry")
        marker = directory / "active"
        if target == "base":
            marker.unlink()
            return
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
            tmp.write(f"{target}\n{previous}\n".encode("ascii"))
            tmp.flush()
            os.fsync(tmp.fileno())
        try:
            os.replace(tmp.name, marker)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def install(directory, before, version, data):
    directory.mkdir(parents=True, exist_ok=True)
    target = uuid.uuid4().hex
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        folder = Path(tmp) / "runtime"
        folder.mkdir()
        unpack(data, folder)
        if probe(folder) != version:
            raise ValueError("downloaded version does not match release")
        (folder / "previous").write_text(before[0], encoding="ascii")
        folder.rename(directory / target)
    activate(directory, before, target, before[0])


def confirm(prompt):
    try:
        return input(prompt + " [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def cache_path():
    home = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME")
    return (Path(home) if home else Path.home() / ".cache") / "DNA" / "latest-version"


def cache(version):
    try:
        path = cache_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(version, encoding="ascii")
    except OSError:
        pass


def notify(current):
    """Never block the compiler on the network or mix notices into stdout."""
    try:
        path = cache_path()
        if path.is_file():
            version = path.read_text(encoding="ascii").strip()
            if version and numbers(version) > numbers(current):
                print(f"DNA {version} available. Run dna update to upgrade.", file=sys.stderr)
            if time.time() - path.stat().st_mtime < 86400:
                return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        subprocess.Popen([sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--refresh"],
                         cwd=path.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except ERRORS:
        pass


def update(current, check=False, rollback=False):
    try:
        directory = update_dir()
        if not rollback:
            version, assets = latest()
            cache(version)
            print(f"Installed DNA {current} | Latest DNA {version}")
            if numbers(version) <= numbers(current):
                print("DNA is up to date.")
                return 0
            print(f"New release: {RELEASES}/tag/v{version}")
            if check:
                return 0
        if os.name != "nt" or not (directory.parent / "dna.exe").is_file():
            raise ValueError("automatic installation requires the Windows x64 CLI; see " + RELEASES)
        before = state(directory)
        if rollback:
            if before[0] == "base":
                raise ValueError("no previous CLI runtime to restore")
            target = before[1]
            folder = directory.parent.parent if target == "base" else directory / target
            if not confirm("Restore the previous local DNA runtime?"):
                print("Cancelled.")
                return 0
            version = probe(folder, target == "base")
            previous = "base" if target == "base" else (folder / "previous").read_text(encoding="ascii")
            if not re.fullmatch("base|[0-9a-f]{32}", previous):
                raise ValueError("invalid rollback history")
            activate(directory, before, target, previous)
            print(f"Restored DNA {version}.")
        else:
            if not confirm(f"Download, verify and activate DNA {version} for Windows x64?"):
                print("Cancelled.")
                return 0
            data = download(version, assets)
            print("SHA-256 verified. Testing the new runtime...")
            install(directory, before, version, data)
            print(f"Installed DNA {version}. Run dna update --rollback to restore DNA {current}.")
        return 0
    except ERRORS as error:
        print(f"dna update: {error}. No version change.", file=sys.stderr)
        return 1


if __name__ == "__main__" and sys.argv[1:] == ["--refresh"]:
    try:
        cache(latest()[0])
    except ERRORS:
        pass
