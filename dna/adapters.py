"""The complete allowlist. Operation IDs are part of wire version 1."""

from typing import NamedTuple


class Signature(NamedTuple):
    opcode: int
    inputs: tuple[str, ...]
    output: str


PINS = {
    "python:numpy": "2.4.6",
    "python:torch": "2.10.0",
    "go:math": "1",
    "rust:checked": "1",
}
TRIPLE = ("Int",) * 3
MODULES = {
    "python.numpy": {"sum3": Signature(1, TRIPLE, "Int")},
    "python.torch": {"tensor3": Signature(2, TRIPLE, "Tensor")},
    "go.math": {
        "isqrt": Signature(3, ("Int",), "Int"),
        "sum": Signature(4, ("Array",), "Int"),
    },
    "rust.checked": {
        "add": Signature(5, ("Int", "Int"), "Int"),
        "invert": Signature(6, ("Bool",), "Bool"),
        "chars": Signature(7, ("String",), "Int"),
    },
}
