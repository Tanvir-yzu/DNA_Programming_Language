#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
CC=${DNA_CC:-cc}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT HUP INT TERM
mkdir -p "$ROOT/bin"
"$CC" -std=c11 -O2 -Dmain=dna_translate_main -c "$ROOT/bootstrap/seed.c" -o "$TMP/seed.o"
"$CC" -std=c11 -O2 "$ROOT/native/driver.c" "$TMP/seed.o" -o "$ROOT/bin/dna"
"$ROOT/bin/dna" --version
