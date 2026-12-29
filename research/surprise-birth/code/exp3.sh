#!/bin/sh
# Every run of experiment 3, one after another (about an hour and a half on 4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/surprise-birth/results/exp3
run() { out=$1; shift; python3 research/surprise-birth/code/exp3.py --out "${R}_$out" "$@"; }
run short_a --part short --seeds 3000 3048
run short_b --part short --seeds 3100 3148
run strokes_a --part strokes --seeds 3000 3024
run strokes_b --part strokes --seeds 3100 3124
run pairs_a --part pairs --seeds 3000 3024
run pairs_b --part pairs --seeds 3100 3124
run pairs_parts --part pairs --seeds 3000 3012 --arms reuse only_adopt only_one
for w in 7 11 23; do
  run strokes_wiring$w --part strokes --seeds 3200 3212 --topology $w --arms reuse own never
  run pairs_wiring$w --part pairs --seeds 3200 3212 --topology $w --minutes 30 --arms reuse own never
done
