"""Project-local, wheel-only resolution and offline replay."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path

from . import projects
from .adapter_sources import GO, RUST
from .adapters import MODULES, PINS


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()


def write(path, text):
    with tempfile.NamedTemporaryFile(
        dir=path.parent, delete=False, mode="w", encoding="utf8", newline="\n"
    ) as f:
        f.write(text)
    os.replace(f.name, path)


def manifest(path):
    try:
        import tomllib
    except ModuleNotFoundError as exc:
        raise ValueError("dna pkg requires Python 3.11+") from exc

    if not path.exists():
        raise ValueError("missing dna.toml, use dna pkg init")
    data = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    if set(data) != {"packages"} or not isinstance(data["packages"], dict):
        raise ValueError("expected [packages]")
    deps = data["packages"]
    seen = set()
    for name, version in deps.items():
        projects.validate(name, version)
        normalized = (
            re.sub(r"[-_.]+", "-", name.lower()) if name.startswith("python:") else name
        )
        if normalized in seen:
            raise ValueError(f"duplicate package {name}")
        seen.add(normalized)
    return deps


def paths(root):
    base = root / ".dna"
    return (
        base,
        base / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python"),
        base / ("math.exe" if os.name == "nt" else "math"),
    )


def metadata(deps):
    return {
        "version": 1,
        "packages": deps,
        "target": sysconfig.get_platform() + "-" + sys.implementation.cache_tag,
        "adapters": hashlib.sha256(
            (
                GO
                + RUST
                + repr(MODULES)
                + Path(__file__)
                .with_name("python_worker.py")
                .read_text(encoding="utf-8-sig")
            ).encode()
        ).hexdigest(),
    }


def check(root, required):
    deps = manifest(root / "dna.toml")
    missing = set(required) - deps.keys()
    if missing:
        raise ValueError("use dna pkg add " + min(missing))
    base, python, go = paths(root)
    lock = root / "dna.lock"
    stamp = base / "installed.json"
    if lock.exists() and stamp.exists() and not (base / "installing").exists():
        record = json.loads(stamp.read_text())
        info = json.loads(lock.read_text())
        if (
            all(info.get(k) == v for k, v in metadata(deps).items())
            and record["lock"] in (digest(lock), projects.normalized_digest(lock))
            and digest(base / "worker.py") == record["worker"]
            and ("go:math" not in deps or digest(go) == record["go"])
            and (not any(d.startswith("python:") for d in deps) or python.is_file())
        ):
            projects.verify(root, deps, info, record)
            return
    raise ValueError("missing or stale adapters, use dna pkg install")


def install(root, deps, offline, allow=False, bind=False):
    base, python, go = paths(root)
    cache = base / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    lock = root / "dna.lock"
    info = metadata(deps)
    old = json.loads(lock.read_text()) if lock.exists() else {}
    if lock.exists() and (
        not isinstance(old, dict) or not isinstance(old.get("packages"), dict)
    ):
        raise ValueError("invalid dna.lock")
    refresh = base / "refresh"
    locked = old.get("packages") == deps and not refresh.exists()
    if bind and not locked:
        raise ValueError("install dependencies before binding")
    if (
        locked
        and not bind
        and old.get("catalog")
        and (
            not (root / "dna.bindings.json").exists()
            or old["catalog"] != projects.normalized_digest(root / "dna.bindings.json")
        )
    ):
        raise ValueError("binding manifest changed, run dna pkg bind")

    if locked and any(old.get(k) != v for k, v in info.items()):
        raise ValueError(
            "lock target or adapter changed, archive dna.lock before resolving again"
        )
    if offline and not locked:
        raise ValueError("offline install requires matching dna.lock")
    requirements = [
        (d[7:] if v == "*" else f"{d[7:]}=={v}")
        for d, v in sorted(deps.items())
        if d.startswith("python:")
    ]

    def python_pins(packages):
        return {k: v for k, v in packages.items() if k.startswith("python:")}

    reuse_python = (
        not refresh.exists()
        and old.get("target") == info["target"]
        and python_pins(deps) == python_pins(old.get("packages", {}))
    )
    wheels = {}
    if requirements and bind:
        wheels = old["wheels"]
    elif requirements:
        pip = [
            sys.executable,
            "-I",
            "-m",
            "pip",
            "--disable-pip-version-check",
            "download",
            "--only-binary=:all:",
        ]
        if sys.platform.startswith("linux") and "python:torch" in deps:
            pip += ["--extra-index-url", "https://download.pytorch.org/whl/cpu"]
            requirements = [
                r + "+cpu" if r.startswith("torch==") else r for r in requirements
            ]
        if reuse_python:
            wheels = old["wheels"]
            if not isinstance(wheels, dict) or not wheels:
                raise ValueError("empty wheel lock")
            for name, sha in wheels.items():
                if not re.fullmatch(r"[\w.+-]+\.whl", name) or not re.fullmatch(
                    "[a-f0-9]{64}", sha
                ):
                    raise ValueError("invalid wheel lock")
                if not (cache / name).exists() and not offline:
                    if not re.fullmatch(
                        r"[a-zA-Z0-9_]+-[0-9][a-zA-Z0-9.+_]*-.+\.whl", name
                    ):
                        raise ValueError("invalid wheel name")
                    pkg, version = name.split("-")[:2]
                    subprocess.run(
                        pip + ["--no-deps", "-d", cache, f"{pkg}=={version}"],
                        check=True,
                    )
                if digest(cache / name) != sha:
                    raise ValueError(f"hash mismatch for {name}")
        else:
            with tempfile.TemporaryDirectory(dir=base) as directory:
                subprocess.run(pip + ["-d", directory, *requirements], check=True)
                for path in Path(directory).glob("*.whl"):
                    wheels[path.name] = digest(path)
                    os.replace(path, cache / path.name)
    info["wheels"] = wheels
    stamp = base / "installed.json"
    if bind and (
        not stamp.exists()
        or json.loads(stamp.read_text())["lock"]
        not in (digest(lock), projects.normalized_digest(lock))
    ):
        raise ValueError("bind requires an installed project")
    record = {
        "bindings": {
            name: MODULES[name.replace(":", ".")]
            for name in sorted(deps)
            if name in PINS
        }
    }
    if any(k.startswith("rust:") and k not in PINS for k in deps) and not allow:
        raise ValueError("review Cargo build scripts and pass --allow-build")
    (base / "installing").touch()
    projects.install_generated(root, deps, offline, locked, old, info, allow)
    record["protocol"] = 3
    record["toolchains"] = {"python": sys.version.split()[0]}
    for tool, flag in (
        ("go", "version"),
        ("rustc", "--version"),
        ("cargo", "--version"),
    ):
        if shutil.which(tool):
            probe = subprocess.run(
                [tool, flag], capture_output=True, text=True, timeout=15, check=False
            )
            if not probe.returncode:
                record["toolchains"][tool] = probe.stdout.strip()
    record["generated"] = info.pop("generated", {})
    if locked and not bind and info != old:
        raise ValueError("invalid lock")
    skip_python = (
        not locked
        and reuse_python
        and python.is_file()
        and stamp.exists()
        and json.loads(stamp.read_text())["lock"]
        in (digest(lock), projects.normalized_digest(lock))
    )
    if not bind:
        stamp.unlink(missing_ok=True)
    if requirements and not bind and not skip_python:
        subprocess.run([sys.executable, "-I", "-m", "venv", base / "venv"], check=True)
        cmd = [python, "-I", "-m", "pip", "--disable-pip-version-check"]
        subprocess.run(
            cmd
            + [
                "install",
                "--no-index",
                "--no-deps",
                "--force-reinstall",
                *[cache / n for n in sorted(wheels)],
            ],
            check=True,
        )
        subprocess.run(cmd + ["check"], check=True)
        for req in requirements:
            if "==" not in req:
                continue
            pkg, version = req.split("==")
            subprocess.run(
                [
                    python,
                    "-I",
                    "-c",
                    "import importlib.metadata as m,sys;sys.exit(m.version(sys.argv[1]).split('+')[0]!=sys.argv[2])",
                    pkg,
                    version.split("+")[0],
                ],
                check=True,
            )
    projects.verify_distributions(root, python)
    if "go:math" in deps:
        module = base / "math-module"
        module.mkdir(exist_ok=True)
        write(module / "go.mod", "module dna.local/math\n\ngo 1.21\n")
        write(module / "main.go", GO)
        env = dict(
            os.environ,
            GOWORK="off",
            GOPROXY="off",
            GOTOOLCHAIN="local",
            GOFLAGS="",
            CGO_ENABLED="0",
        )
        subprocess.run(["go", "mod", "verify"], env=env, cwd=module, check=True)
        subprocess.run(
            ["go", "build", "-mod=readonly", "-trimpath", "-o", go, "."],
            env=env,
            cwd=module,
            check=True,
        )
        record["go"] = digest(go)
    worker = base / "worker.py"
    write(
        worker,
        Path(__file__).with_name("python_worker.py").read_text(encoding="utf-8-sig"),
    )
    record["worker"] = digest(worker)
    if not locked or bind:
        write(lock, json.dumps(info, indent=2, sort_keys=True) + "\n")
    record["lock"] = projects.normalized_digest(lock)
    write(stamp, json.dumps(record))
    refresh.unlink(missing_ok=True)
    (base / "installing").unlink(missing_ok=True)


def command(args):
    root = Path.cwd()
    path = root / "dna.toml"
    op = args.operation
    name = getattr(args, "package", None)
    if op == "init":
        with path.open("x", encoding="utf8") as f:
            f.write("[packages]\n")
        return 0
    deps = manifest(path)
    if op == "inspect":
        projects.inspect_package(root, args.module)
    elif op == "bind":
        if any((args.infer, args.function, args.alias, args.module)):
            projects.infer(root, deps, args)
        install(root, deps, True, args.allow_build, True)
    elif op == "list":
        for d, v in sorted(deps.items()):
            print(f"{d} {v}")
    elif op == "doctor":
        tools = (
            ["clang", "rustc"]
            + (["go"] if any(k.startswith("go:") for k in deps) else [])
            + (
                ["cargo"]
                if any(k.startswith("rust:") and k not in PINS for k in deps)
                else []
            )
        )
        for tool in tools:
            print(tool, shutil.which(tool) or "missing")
        check(root, deps)
        receipt = json.loads((root / ".dna/installed.json").read_text())
        print("Python worker protocol", receipt.get("protocol", 2))
        for name, version in receipt.get("toolchains", {}).items():
            print("installed with", name, version)
        return int(any(not shutil.which(t) for t in tools))
    elif op == "install":
        install(root, deps, args.offline, args.allow_build)
    else:
        version = getattr(args, "version", None) or PINS.get(name, "*")
        if getattr(args, "path", None):
            version = "path:" + args.path.replace(chr(92), "/")
        if (
            op == "update"
            and name in deps
            and deps[name].startswith("path:")
            and not args.path
            and not args.version
        ):
            version = deps[name]
        projects.validate(name, version)
        if name.startswith("python:") and op == "add":
            key = re.sub(r"[-_.]+", "-", name.lower())
            if any(
                n != name and re.sub(r"[-_.]+", "-", n.lower()) == key for n in deps
            ):
                raise ValueError("duplicate package spelling")
        if op != "add" and name not in deps:
            raise ValueError("package not declared")
        if op == "remove":
            del deps[name]
        else:
            if op == "add" and name in deps and deps[name] != version:
                raise ValueError("package conflict, use pkg update")
            deps[name] = version
            if op == "update" and name not in PINS:
                (root / ".dna").mkdir(exist_ok=True)
                (root / ".dna/refresh").touch()
        write(
            path,
            "[packages]\n"
            + "".join(f'"{k}" = "{v}"\n' for k, v in sorted(deps.items())),
        )
    return 0
