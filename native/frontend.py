"""Entry point for the native CLI's shared Python commands."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dna.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
