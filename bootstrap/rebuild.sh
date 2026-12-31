#!/usr/bin/env sh
# First establish a trusted seed once: python -m dna build bootstrap/compiler.dna -o build/seed
# Thereafter use a native seed and C compiler only.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SEED="${1:?Usage: rebuild.sh /path/to/native-seed [output-directory]}"
OUT=${2:-"$ROOT/build"}
CC=${CC:-cc}
mkdir -p "$OUT"
"$SEED" < "$ROOT/compiler.dna" > "$OUT/stage2.c"
"$CC" -std=c11 -O2 "$OUT/stage2.c" -o "$OUT/stage2"
"$OUT/stage2" < "$ROOT/compiler.dna" > "$OUT/stage3.c"
cmp "$OUT/stage2.c" "$OUT/stage3.c"
"$CC" -std=c11 -O2 "$OUT/stage3.c" -o "$OUT/stage3"
"$OUT/stage3" < "$ROOT/compiler.dna" > "$OUT/stage4.c"
cmp "$OUT/stage3.c" "$OUT/stage4.c"
printf '%s\n' 'DNA bootstrap fixed point: stage2, stage3, stage4 C source identical.'
