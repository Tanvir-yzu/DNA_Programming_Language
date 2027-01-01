"""Project-local, wheel-only resolution and offline replay."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from .adapters import PINS, MODULES
from .adapter_sources import GO, RUST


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
    if sys.version_info < (3, 11):
        raise ValueError("dna pkg requires Python 3.11+")
    import tomllib

    if not path.exists():
        raise ValueError("missing dna.toml, use dna pkg init")
    data = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    if set(data) != {"packages"} or not isinstance(data["packages"], dict):
        raise ValueError("expected [packages]")
    deps = data["packages"]
    for name, version in deps.items():
        if name not in PINS or (
            version != PINS[name]
            and not (
                name.startswith("python:")
                and isinstance(version, str)
                and re.fullmatch(r"[0-9]+(?:\.[0-9]+){2}", version)
            )
        ):
            raise ValueError(f"unsupported adapter or pin {name}")
    return deps


def paths(root):
    base = root / ".dna"
    return (
        base,
        base / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python"),
        base / ("math.exe" if os.name == "nt" else "math"),
    )


def metadata(deps):
    return dict(
        version=1,
        packages=deps,
        target=sysconfig.get_platform() + "-" + sys.implementation.cache_tag,
        adapters=hashlib.sha256(
            (
                GO
                + RUST
                + repr(MODULES)
                + Path(__file__)
                .with_name("python_worker.py")
                .read_text(encoding="utf-8-sig")
            ).encode()
        ).hexdigest(),
    )


def check(root, required):
    deps = manifest(root / "dna.toml")
    missing = set(required) - deps.keys()
    if missing:
        raise ValueError("use dna pkg add " + sorted(missing)[0])
    base, python, go = paths(root)
    lock = root / "dna.lock"
    stamp = base / "installed.json"
    if lock.exists() and stamp.exists():
        record = json.loads(stamp.read_text())
        info = json.loads(lock.read_text())
        if (
            all(info.get(k) == v for k, v in metadata(deps).items())
            and record["lock"] == digest(lock)
            and digest(base / "worker.py") == record["worker"]
            and ("go:math" not in deps or digest(go) == record["go"])
            and (not any(d.startswith("python:") for d in deps) or python.is_file())
        ):
            return
    raise ValueError("missing or stale adapters, use dna pkg install")


def install(root, deps, offline):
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
    locked = old.get("packages") == deps
    if locked and any(old.get(k) != v for k, v in info.items()):
        raise ValueError(
            "lock target or adapter changed, archive dna.lock before resolving again"
        )
    if offline and not locked:
        raise ValueError("offline install requires matching dna.lock")
    requirements = [
        f"{d[7:]}=={v}" for d, v in sorted(deps.items()) if d.startswith("python:")
    ]
    wheels = {}
    if requirements:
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
        if locked:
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
    if locked and info != old:
        raise ValueError("invalid lock")
    if not locked:
        write(lock, json.dumps(info, indent=2, sort_keys=True) + "\n")
    stamp = base / "installed.json"
    stamp.unlink(missing_ok=True)
    record = {
        "lock": digest(lock),
        "bindings": {name: MODULES[name.replace(":", ".")] for name in sorted(deps)},
    }
    if requirements:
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
    write(stamp, json.dumps(record))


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
    if op == "list":
        for d, v in sorted(deps.items()):
            print(f"{d} {v}")
    elif op == "doctor":
        tools = ["clang", "rustc"] + (["go"] if "go:math" in deps else [])
        for tool in tools:
            print(tool, shutil.which(tool) or "missing")
        check(root, deps)
        return int(any(not shutil.which(t) for t in tools))
    elif op == "install":
        install(root, deps, args.offline)
    else:
        if name not in PINS:
            raise ValueError("supported adapters: " + ", ".join(PINS))
        if op != "add" and name not in deps:
            raise ValueError("package not declared")
        if op == "remove":
            del deps[name]
        else:
            deps[name] = PINS[name]
        write(
            path,
            "[packages]\n"
            + "".join(f'"{k}" = "{v}"\n' for k, v in sorted(deps.items())),
        )
    return 0
