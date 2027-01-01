"""V2 CPython worker. Only public, predeclared targets are reachable."""

import importlib
import inspect
import json
import math
import operator
import struct
import sys
from pathlib import Path

MAX = 8_000_016
objects = {}
serial = 0


def resolve(value, path):
    for name in path.split("."):
        if not name.isidentifier() or name.startswith("_"):
            raise ValueError("private target")
        value = getattr(value, name)
    return value


def checked(v):
    n = operator.index(v)
    if type(v) is bool or not -(2**63) <= n < 2**63:
        raise OverflowError("expected Int64")
    return n


def convert(tag, s):
    if tag == 1:
        return checked(int(s))
    if tag == 2 and math.isfinite(float(s)):
        return float(s)
    if tag == 3 and s in ("true", "false"):
        return s == "true"
    if tag == 4:
        return s
    if tag == 5:
        return objects[int(s)]
    if tag == 8:
        return bytes.fromhex(s)
    if tag in (6, 7, 9, 10, 11):
        value = json.loads(s)
        if (
            tag == 9
            and type(value) is not dict
            or tag in (6, 7, 11)
            and type(value) is not list
        ):
            raise ValueError("invalid collection")
        if tag == 7:
            return [float(x) for x in value]
        if tag == 6:
            return [checked(x) for x in value]
        return value
    raise ValueError("invalid value")


def encode(tag, value):
    global serial
    if tag == 0 and value is None:
        return ""
    if tag == 1:
        return str(checked(value))
    if tag == 2 and isinstance(value, float) and math.isfinite(value):
        return repr(float(value))
    if tag == 3 and type(value) is bool:
        return str(value).lower()
    if tag == 4 and isinstance(value, str) and "\0" not in value:
        return value
    if tag == 5 and value is not None:
        if len(objects) >= 65536:
            raise OverflowError("handle limit")
        serial += 1
        objects[serial] = value
        return str(serial)
    if tag in (6, 7):
        if not isinstance(value, (list, tuple)):
            shape = tuple(value.shape)
            expected = "int64" if tag == 6 else "float64"
            if (
                len(shape) != 1
                or not 1 <= shape[0] <= 1_000_000
                or str(value.dtype) not in (expected, "torch." + expected)
            ):
                raise TypeError("expected rank-one contiguous " + expected)
            if hasattr(value, "is_contiguous"):
                if (
                    value.device.type != "cpu"
                    or not value.is_contiguous()
                    or value.numel() != shape[0]
                ):
                    raise TypeError("expected contiguous CPU tensor")
            elif not value.flags.c_contiguous or value.size != shape[0]:
                raise TypeError("unexpected array layout")
            value = value.tolist()
            if len(value) != shape[0]:
                raise TypeError("shape mismatch")
        if not 1 <= len(value) <= 1_000_000:
            raise ValueError("invalid array length")
        if tag == 6:
            value = [checked(x) for x in value]
        elif any(type(x) is not float or not math.isfinite(x) for x in value):
            raise TypeError("expected finite floats")
        return json.dumps(value, allow_nan=False, separators=(",", ":"))
    if tag == 8 and isinstance(value, bytes):
        return value.hex()
    if (
        tag == 10
        or tag == 9
        and isinstance(value, dict)
        or tag == 11
        and isinstance(value, list)
    ):
        return json.dumps(value, allow_nan=False, separators=(",", ":"))
    raise TypeError("binding result type mismatch")


def dispatch(data, calls):
    op = struct.unpack_from("<H", data, 5)[0]
    c = calls[str(op)] if op else {"tags": [5]}
    pos = 7
    args = []
    for expected in c["tags"]:
        tag, n = struct.unpack_from("<BI", data, pos)
        pos += 5
        if tag != expected or pos + n > len(data):
            raise ValueError("bad argument")
        s = data[pos : pos + n].decode()
        args.append(convert(tag, s) if op else int(s))
        pos += n
    if pos != len(data):
        raise ValueError("trailing bytes")
    if not op:
        del objects[args[0]]
        return b"\0\0"
    if not c["module"].startswith("python."):
        raise ValueError("wrong worker")
    kind = c.get("kind", "function")
    base = (
        args.pop(0)
        if kind in ("method", "attribute")
        else importlib.import_module(c["path"])
    )
    target = resolve(base, c["target"])
    keys = c.get("keywords", [])
    split = len(args) - len(keys)
    result = (
        target
        if kind in ("attribute", "constant")
        else target(*args[:split], **dict(zip(keys, args[split:])))
    )
    return bytes([0, c["result"]]) + encode(c["result"], result).encode()


def discover(module):
    result = {}
    for name, obj in vars(importlib.import_module(module)).items():
        if name.startswith("_") or not callable(obj):
            continue
        try:
            sig = inspect.signature(obj, eval_str=False)
        except (ValueError, TypeError):
            continue
        hints = {
            int: "Int",
            float: "Float64",
            bool: "Bool",
            str: "String",
            bytes: "Bytes",
            None: "Void",
        }
        hints.update({t.__name__: name for t, name in hints.items() if t})
        hints["None"] = "Void"
        entry = {"signature": str(sig)}
        try:
            required = [p for p in sig.parameters.values() if p.default is p.empty]
            if all(
                p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) for p in required
            ):
                entry["binding"] = {
                    "target": name,
                    "args": [hints[p.annotation] for p in required],
                    "returns": hints[sig.return_annotation],
                }
        except (KeyError, TypeError):
            pass
        result[name] = entry
    print(json.dumps(result, indent=2))


def serve():
    calls = json.loads(Path(__file__).with_name("calls.json").read_text())
    reader = sys.stdin.buffer
    writer = sys.stdout.buffer
    sys.stdout = sys.stderr
    while h := reader.read(4):
        if len(h) != 4:
            return
        n = int.from_bytes(h, "little")
        if not 7 <= n <= MAX:
            return
        data = reader.read(n)
        if len(data) != n or data[0] != 2:
            return
        try:
            answer = dispatch(data, calls)
            if len(answer) + 5 > MAX:
                raise OverflowError("response too large")
        except Exception as exc:
            code = 1 if isinstance(exc, OverflowError) else 6
            answer = (
                bytes([code, 0])
                + f"{type(exc).__name__}: {exc}".encode("ascii", "backslashreplace")[
                    :4096
                ]
            )
        writer.write(struct.pack("<I", len(answer) + 5) + data[:5] + answer)
        writer.flush()


if __name__ == "__main__":
    if len(sys.argv) == 2:
        discover(sys.argv[1])
    else:
        serve()
