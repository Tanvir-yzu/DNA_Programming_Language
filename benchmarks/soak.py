"""Repeat 30,000 iterations of the verified stress application per process."""

import json
from pathlib import Path
import tempfile
from .transport import PROJECT, measure
from dna.backend import build
from dna.compiler import compile_source


def main():
    src = (PROJECT / "stress.dna").read_text().replace("i < 3000:", "i < 30000:")
    with tempfile.TemporaryDirectory() as tmp:
        exe = build(compile_source(src, PROJECT), Path(tmp) / "stress.exe", 2, PROJECT)
        for _ in range(3):
            print(
                json.dumps(measure(exe, "binary", 30000, 30000, 300000, 3)), flush=True
            )


if __name__ == "__main__":
    main()
