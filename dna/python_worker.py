"""Private version-one pipe worker. No expression or package names on the wire."""

import struct
import sys


def compute(op, values):
    if op == 1:
        import numpy as np

        total = int(np.sum(np.array(values, dtype=np.int64), dtype=object))
        return struct.pack("<q", total)
    if op == 2:
        import torch

        tensor = torch.tensor(values, dtype=torch.int64, device="cpu")
        if (
            tensor.device.type != "cpu"
            or tensor.dtype != torch.int64
            or tensor.ndim != 1
            or tuple(tensor.shape) != (3,)
            or tensor.numel() != 3
            or not tensor.is_contiguous()
        ):
            raise ValueError("unexpected tensor layout")
        return struct.pack("<3q", *tensor.tolist())
    raise ValueError("unsupported opcode")


def serve(reader, writer):
    while header := reader.read(4):
        if len(header) != 4 or struct.unpack("<I", header)[0] != 26:
            return
        data = reader.read(26)
        if len(data) != 26 or data[0] != 1:
            return
        try:
            response = bytes([1, 0]) + compute(data[1], struct.unpack("<3q", data[2:]))
        except (OverflowError, struct.error):
            response = bytes([1, 1])
        except ValueError:
            response = bytes([1, 2])
        except Exception as exc:
            print(f"Python adapter failed: {exc}", file=sys.stderr)
            response = bytes([1, 6])
        writer.write(struct.pack("<I", len(response)) + response)
        writer.flush()


if __name__ == "__main__":
    serve(sys.stdin.buffer, sys.stdout.buffer)
