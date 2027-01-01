"""Verify checked native operations unwind active owners and workers."""

import os
import subprocess
import tempfile
from pathlib import Path

from dna.backend import build
from dna.compiler import compile_source

root = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
    for operation in [
        "print(uint(18446744073709551615)+uint(1))",
        "print(uint(0)-uint(1))",
        "print(uint(1)/uint(0))",
        "print(int64(uint(18446744073709551615)))",
        "print(f32(1.0e38)*f32(10.0))",
        "print(at(m,0,2))",
        "c=reshape(a,1,3)",
        "c=broadcast(m,1,3)",
        "c=slice(a,0,3)",
    ]:
        src = f"""import python.arrays as np

def main() -> int:
    a=heap(2)
    b=np.copy(a)
    m=reshape(b,1,2)
    {operation}
    return 0
"""
        exe = build(compile_source(src, root), Path(tmp) / "guards.exe", 2, root)
        done = subprocess.run(
            [exe],
            env=dict(os.environ, DNA_AUDIT="1"),
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        print(operation, done.returncode, done.stderr.strip(), flush=True)
        assert done.returncode == 71 and "live=0 workers=0" in done.stderr
