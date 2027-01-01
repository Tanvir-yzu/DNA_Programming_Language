"""Declarative binding catalog shared by the compiler and code generators."""

from dataclasses import dataclass
import json
import re
from pathlib import Path
from .adapters import MODULES

LANGS = ("python", "go", "rust")
TAGS = {
    "Void": 0,
    "Int": 1,
    "Float64": 2,
    "Bool": 3,
    "String": 4,
    "Handle": 5,
    "Ints": 6,
    "Floats": 7,
    "Bytes": 8,
    "Map": 9,
    "Json": 10,
    "List": 11,
}
IDENT = r"[A-Za-z][A-Za-z_0-9]*"
DOTTED = rf"{IDENT}(?:\.{IDENT})*"
TYPES = {"Int64": "Int", "Float": "Float64"}


@dataclass(frozen=True)
class Bound:
    opcode: int
    inputs: tuple
    output: str
    language: int
    module: str
    keywords: tuple
    shapes: tuple = ()
    result_shape: tuple = ()


def tag(ty):
    return TAGS["Handle" if ty.startswith("@") else ty]


def read(root):
    path = Path(root) / "dna.bindings.json"
    if not path.exists():
        return {}

    def unique(pairs):
        result = {}
        for name, value in pairs:
            if name in result:
                raise ValueError(f"duplicate JSON key {name}")
            result[name] = value
        return result

    data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(data, dict):
        raise ValueError("expected module table")
    return data


def typed(ty, module):
    if re.fullmatch("@" + IDENT, ty):
        return ty + ":" + module
    ty = TYPES.get(ty, ty)
    if ty not in TAGS or ty == "Handle":
        raise ValueError(f"unknown binding type {ty}")
    return ty


def entries(data):
    op = 0
    for module, m in sorted(data.items()):
        lang, _, alias = module.partition(".")
        if lang not in LANGS or not re.fullmatch(IDENT, alias):
            raise ValueError(f"invalid import {module}")
        if not m["package"].startswith(lang + ":"):
            raise ValueError("package language mismatch")
        if module in MODULES and module.replace(".", ":") != m["package"]:
            raise ValueError("reserved module")
        if lang == "python" and not re.fullmatch(DOTTED, m["path"]):
            raise ValueError("invalid Python module")
        for name, c in sorted(m["calls"].items()):
            op += 1
            if (
                op > 65535
                or not re.fullmatch(IDENT, name)
                or name in MODULES.get(module, {})
            ):
                raise ValueError(f"invalid/duplicate binding {name}")
            if not re.fullmatch(DOTTED, c["target"]):
                raise ValueError("expected public dotted target")
            args = tuple(typed(v, module) for v in c["args"])
            ret = typed(c["returns"], module)
            if "Void" in args or len(args) > 32:
                raise ValueError("invalid binding parameters")
            if not isinstance(c.get("keywords", []), list):
                raise ValueError("expected keyword list")
            keys = tuple(c.get("keywords", []))
            if (
                len(keys) > len(args)
                or len(set(keys)) != len(keys)
                or any(not re.fullmatch(IDENT, k) for k in keys)
                or (keys and lang != "python")
            ):
                raise ValueError("invalid keyword list")
            kind = c.get("kind", "function")
            if kind not in ("function", "method", "attribute", "constant", "struct"):
                raise ValueError("unknown call kind")
            if kind in ("method", "attribute") and (
                not args or not args[0].startswith("@")
            ):
                raise ValueError("method requires receiver handle")
            if keys and kind in ("method", "attribute") and len(keys) == len(args):
                raise ValueError("receiver must be positional")
            if kind == "attribute" and len(args) != 1 or kind == "constant" and args:
                raise ValueError("invalid attribute arguments")
            if lang == "python":
                from .dynamic_worker import layout

                for i, spec in c.get("layouts", {}).items():
                    if i not in map(str, range(len(args))):
                        raise ValueError("invalid layout index")
                    layout(spec, tag(args[int(i)]))
                if "result_layout" in c:
                    layout(c["result_layout"], tag(ret))
                if c.get("batch") and (
                    args not in (("Ints",), ("Floats",))
                    or ret not in ("Ints", "Floats")
                    or keys
                    or kind != "function"
                ):
                    raise ValueError(
                        "batch requires one vector argument and vector result"
                    )
                if c.get("mapped") and (
                    kind != "function" or ret.startswith("@") or c.get("batch")
                ):
                    raise ValueError(
                        "mapped inputs require a synchronous value function"
                    )
            shapes = ()
            result_shape = ()
            if lang == "python":
                shapes = tuple(
                    tuple(c.get("layouts", {}).get(str(i), {}).get("shape", ()))
                    for i in range(len(args))
                )
                result_shape = tuple(c.get("result_layout", {}).get("shape", ()))
            yield (
                Bound(
                    op, args, ret, LANGS.index(lang), module, keys, shapes, result_shape
                ),
                name,
                m,
                c,
            )


def registry(root):
    modules = {k: v.copy() for k, v in MODULES.items()}
    if root is not None:
        for sig, name, _, _ in entries(read(root)):
            modules.setdefault(sig.module, {})[name] = sig
    return modules


def table(data):
    return {
        str(sig.opcode): dict(
            c,
            module=sig.module,
            path=m.get("path"),
            tags=list(map(tag, sig.inputs)),
            result=tag(sig.output),
            name=name,
        )
        for sig, name, m, c in entries(data)
    }
