"""Validation, installation receipts and discovery for generated bindings."""

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from .adapters import PINS
from .bindings import DOTTED, IDENT, entries, read, table


def validate(name, v):
    lang, _, pkg = name.partition(":")
    patterns = {
        "python": r"[A-Za-z0-9][A-Za-z0-9._-]*",
        "go": r"[A-Za-z0-9.-]+\.[A-Za-z0-9-]+(?:/[A-Za-z0-9_.-]+)+",
        "rust": r"[A-Za-z][A-Za-z0-9_-]*",
    }
    if name == "go:std" and v in ("1", "*"):
        return
    if name in ("go:math", "rust:checked") and v == "1":
        return
    if (
        lang not in patterns
        or not re.fullmatch(patterns[lang], pkg)
        or ".." in pkg
        or "/./" in pkg
    ):
        raise ValueError(f"invalid package {name}")
    if (
        lang == "rust"
        and isinstance(v, str)
        and re.fullmatch(r"path:[a-zA-Z0-9_./-]+", v)
    ):
        if ".." in v or v.startswith("path:/"):
            raise ValueError("use a project-relative crate path")
        return
    if name in ("go:math", "rust:checked"):
        if v != "1":
            raise ValueError("invalid built-in version")
    elif not isinstance(v, str) or not re.fullmatch(r"\*|v?[0-9][a-zA-Z0-9.+_-]*", v):
        raise ValueError(f"invalid version for {name}")


def normalized_digest(path):
    return hashlib.sha256(path.read_text(encoding="utf-8-sig").encode()).hexdigest()


def validate_catalog(root, deps):
    data = read(root)
    for m in data.values():
        if m["package"] not in deps:
            raise ValueError("missing dependency " + m["package"])
    for sig, name, mod, c in entries(data):
        if (
            sig.language == 0
            and sig.inputs
            and sig.inputs[0].startswith("@")
            and len(sig.keywords) == len(sig.inputs)
        ):
            raise ValueError("receiver must be positional")
    return data


def executable(base, lang):
    return base / (lang + "-worker" + (".exe" if os.name == "nt" else ""))


def install_generated(root, deps, offline, locked, old, info, allow):
    from .packages import write

    data = validate_catalog(root, deps)
    base = root / ".dna"
    if data:
        write(base / "calls.json", json.dumps(table(data), sort_keys=True, indent=2))
        write(
            base / "dynamic.py",
            Path(__file__).with_name("dynamic_worker.py").read_text(encoding="utf8"),
        )
    for lang in ("go", "rust"):
        required = {
            k.split(":", 1)[1]: v
            for k, v in deps.items()
            if k.startswith(lang + ":") and k not in PINS
        }
        selected = [e for e in entries(data) if e[0].module.startswith(lang + ".")]
        if not required and not selected:
            continue
        if lang == "rust" and not allow:
            raise ValueError(
                "Rust dependencies can execute build scripts. Review them and pass --allow-build"
            )
        if lang == "go":
            from .go_gen import generate
        else:
            from .rust_gen import generate
        info[lang] = generate(
            root, required, selected, offline, old[lang] if locked else None
        )
    if data:
        info["catalog"] = normalized_digest(root / "dna.bindings.json")
        info["generated"] = artifacts(root, data)


def artifacts(root, data):
    from .packages import digest

    base = root / ".dna"
    files = [base / "dynamic.py", base / "calls.json"]
    for lang in ("go", "rust"):
        if any(m.startswith(lang + ".") for m in data):
            files.append(executable(base, lang))
    return {f.name: digest(f) for f in files}


def verify(root, deps, info, record):
    data = validate_catalog(root, deps)
    if "rust" in info:
        from .rust_gen import local_crate, local_digest

        for name, expected in info["rust"]["local"].items():
            if local_digest(local_crate(root, deps["rust:" + name][5:])) != expected:
                raise ValueError(f"local crate {name} changed, refresh its pin")
    if data:
        if info.get("catalog") != normalized_digest(
            root / "dna.bindings.json"
        ) or artifacts(root, data) != record.get("generated"):
            raise ValueError("stale bindings, run dna pkg bind")
    elif "catalog" in info:
        raise ValueError("missing binding manifest")


def inspect_package(root, module):
    from .packages import paths

    base, py, _ = paths(root)
    lang, _, path = module.partition(".")
    if lang == "python" and re.fullmatch(DOTTED, path):
        subprocess.run(
            [py, "-I", Path(__file__).with_name("dynamic_worker.py"), path], check=True
        )
    elif lang == "go" and re.fullmatch(r"[A-Za-z0-9][a-zA-Z0-9._/-]*", path):
        from .go_gen import inspect_go

        inspect_go(root, path)
    elif lang == "rust":
        meta = json.loads((base / "rust/metadata.json").read_text())
        print(json.dumps([p for p in meta["packages"] if p["name"] == path], indent=2))
    else:
        raise ValueError("use python.module, go.import/path or rust.crate")


def verify_distributions(root, python):
    data = read(root)
    required = [
        (m["path"].split(".")[0], m["package"][7:])
        for key, m in data.items()
        if key.startswith("python.")
    ]
    if not required:
        return
    output = subprocess.check_output(
        [
            python,
            "-I",
            "-c",
            "import json,importlib.metadata as m; print(json.dumps(m.packages_distributions()))",
        ]
    )
    packages = json.loads(output)

    def normalize(name):
        return re.sub(r"[-_.]+", "-", name.lower())

    for module, dist in required:
        if normalize(dist) not in map(normalize, packages.get(module, [])):
            raise ValueError(
                f"{module} is not exported by installed distribution {dist}"
            )


def infer(root, deps, args):
    from .packages import paths, write

    if not args.infer or args.infer not in deps or not args.infer.startswith("python:"):
        raise ValueError("--infer requires an installed python:distribution")
    if (
        not re.fullmatch(DOTTED, args.module or "")
        or not re.fullmatch(IDENT, args.function or "")
        or not re.fullmatch(IDENT, args.alias or "")
    ):
        raise ValueError("specify --module, --function and --alias")
    _, python, _ = paths(root)
    result = subprocess.check_output(
        [python, "-I", Path(__file__).with_name("dynamic_worker.py"), args.module]
    )
    binding = json.loads(result).get(args.function, {}).get("binding")
    if not binding:
        raise ValueError("no supported type hints, provide an explicit binding")
    data = read(root)
    key = "python." + args.alias
    m = data.setdefault(key, {"package": args.infer, "path": args.module, "calls": {}})
    if (
        m["package"] != args.infer
        or m["path"] != args.module
        or args.function in m["calls"]
    ):
        raise ValueError("binding conflict")
    m["calls"][args.function] = binding
    table(data)
    write(root / "dna.bindings.json", json.dumps(data, indent=2) + "\n")
