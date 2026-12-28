#!/bin/sh
# Every run of experiment 2, one after another (about 50 minutes on 4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/surprise-birth/results/exp2
run() { out=$1; shift; python3 research/surprise-birth/code/exp2.py --out "${R}_$out" "$@"; }
run short_a --part short --seeds 2000 2048
run short_b --part short --seeds 2100 2148
run long_a --part long --seeds 2000 2024
run long_b --part long --seeds 2100 2124
run long_parts --part long --seeds 2000 2012 --arms own only_fire only_same once
for w in 7 11 23; do
  run short_wiring$w --part short --seeds 2200 2224 --topology $w --arms own never quiet picked moment
  run long_wiring$w --part long --seeds 2200 2212 --topology $w --arms own never
done
run long_60min --part long --seeds 2300 2308 --minutes 60 --arms own never
