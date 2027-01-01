"""V2 CPython worker. Only public, predeclared targets are reachable."""

import importlib
import inspect
import json
import math
import numbers
import operator
import os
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
            if any(type(x) not in (int, float) or not math.isfinite(x) for x in value):
                raise ValueError("invalid float")
            return [float(x) for x in value]
        if tag == 6:
            return [checked(x) for x in value]
        return value
    raise ValueError("invalid value")


def encode(tag, value, binary=False):
    global serial
    if tag == 0 and value is None:
        return ""
    if tag == 1:
        return str(checked(value))
    if (
        tag == 2
        and isinstance(value, numbers.Real)
        and not isinstance(value, numbers.Integral)
        and math.isfinite(value)
    ):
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
        if binary:
            return struct.pack(
                "<" + str(len(value)) + ("q" if tag == 6 else "d"), *value
            )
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


def layout(spec, tag):
    shape = spec["shape"]
    if (
        not isinstance(shape, list)
        or not 1 <= len(shape) <= 8
        or any(type(d) is not int or d < 1 for d in shape)
        or math.prod(shape) > 1_000_000
    ):
        raise ValueError("invalid tensor shape")
    dtype = spec["dtype"]
    if dtype not in {6: ("int64", "uint8"), 7: ("float32", "float64")}.get(tag, ()):
        raise ValueError("incompatible tensor dtype")
    if spec.get("backend", "numpy") not in ("numpy", "torch", "tensorflow"):
        raise ValueError("unknown tensor backend")
    return tuple(shape), dtype


def tensor(value, spec, tag, output=False):
    import numpy as np

    shape, dtype = layout(spec, tag)
    if output:
        if hasattr(value, "detach"):
            if value.device.type != "cpu":
                raise ValueError("expected CPU result")
            value = value.detach().numpy()
        elif hasattr(value, "numpy"):
            if "CPU:" not in str(value.device):
                raise ValueError("expected CPU result")
            value = value.numpy()
        if (
            not isinstance(value, np.ndarray)
            or value.shape != shape
            or value.dtype != np.dtype(dtype)
        ):
            raise TypeError("tensor result shape or dtype mismatch")
        if not value.flags.c_contiguous or not value.flags.aligned:
            value = np.ascontiguousarray(value).copy()
    else:
        if len(value) != math.prod(shape):
            raise ValueError("tensor length mismatch")
        if dtype == "uint8" and (min(value) < 0 or max(value) > 255):
            raise OverflowError("pixel range")
        with np.errstate(over="raise"):
            value = np.asarray(value, dtype=dtype).reshape(shape)
    if (
        value.nbytes != math.prod(shape) * np.dtype(dtype).itemsize
        or not np.isfinite(value).all()
    ):
        raise ValueError("invalid tensor data")
    if output:
        return value.ravel().tolist()
    if spec.get("backend") == "torch":
        import torch

        return torch.tensor(value, device="cpu")
    if spec.get("backend") == "tensorflow":
        import tensorflow as tf

        with tf.device("/CPU:0"):
            return tf.convert_to_tensor(value)
    return value


def unpack(tag, data):
    if tag in (1, 2, 3, 5):
        v = struct.unpack("<d" if tag == 2 else "<q", data)[0]
        if tag == 2 and not math.isfinite(v):
            raise ValueError("nonfinite scalar")
        if tag == 3:
            if v not in (0, 1):
                raise ValueError("invalid Bool")
            return bool(v)
        return v
    if tag in (6, 7):
        if len(data) % 8 or not 8 <= len(data) <= 8_000_000:
            raise ValueError("invalid binary length")
        values = list(
            struct.unpack("<" + str(len(data) // 8) + ("q" if tag == 6 else "d"), data)
        )
        if tag == 7 and not all(map(math.isfinite, values)):
            raise ValueError("nonfinite buffer")
        return values
    return convert(tag, data.decode())


def mapped(data, tag):
    import numpy as np

    name = data.decode("ascii")
    if not name.isdecimal() or len(name) > 40:
        raise ValueError("invalid buffer ID")
    path = Path(os.environ["DNA_MAP_ROOT"]) / name
    size = path.stat().st_size
    if size % 8 or not 8 <= size <= 8_000_000:
        raise ValueError("invalid mapping size")
    view = np.memmap(
        path, dtype="<i8" if tag == 6 else "<f8", mode="r", shape=(size // 8,)
    )
    if not view.flags.aligned or view.flags.writeable or not np.isfinite(view).all():
        raise ValueError("invalid mapped data")
    return view


def dispatch(data, calls):
    if not 7 <= len(data) <= MAX or data[0] not in (2, 3):
        raise ValueError("invalid frame")
    binary = data[0] == 3
    op = struct.unpack_from("<H", data, 5)[0]
    c = calls[str(op)] if op else {"tags": [5]}
    pos = 7
    args = []
    for expected in c["tags"]:
        tag, n = struct.unpack_from("<BI", data, pos)
        pos += 5
        if pos + n > len(data):
            raise ValueError("bad length")
        field = data[pos : pos + n]
        if binary and expected in (6, 7) and tag == expected + 128 and c.get("mapped"):
            value = mapped(field, expected)
        elif tag != expected:
            raise ValueError("bad argument")
        elif binary:
            value = unpack(tag, field)
            if op and tag == 5:
                value = objects[value]
        else:
            value = convert(tag, field.decode()) if op else int(field)
        spec = c.get("layouts", {}).get(str(len(args)))
        args.append(tensor(value, spec, expected) if spec else value)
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
    if c.get("batch"):
        result = [target(x) for x in args[0]]
    else:
        result = (
            target
            if kind in ("attribute", "constant")
            else target(*args[:split], **dict(zip(keys, args[split:])))
        )
    tag = c["result"]
    if "result_layout" in c:
        result = tensor(result, c["result_layout"], tag, True)
    payload = encode(tag, result, binary)
    if binary and tag in (1, 2, 3, 5):
        payload = struct.pack(
            "<d" if tag == 2 else "<q",
            float(payload) if tag == 2 else int(result) if tag == 3 else int(payload),
        )
    elif isinstance(payload, str):
        payload = payload.encode()
    return bytes([0, tag]) + payload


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
                p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)
                for p in required
            ):
                entry["binding"] = {
                    "target": name,
                    "args": [hints[p.annotation] for p in required],
                    "returns": hints[sig.return_annotation],
                }
                keys = [p.name for p in required if p.kind == p.KEYWORD_ONLY]
                if keys:
                    entry["binding"]["keywords"] = keys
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
        if len(data) != n or data[0] not in (2, 3):
            return
        try:
            answer = dispatch(data, calls)
            if len(answer) + 5 > MAX:
                raise OverflowError("response too large")
        except Exception as exc:  # noqa: BLE001 - translate third-party exceptions into IPC errors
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
