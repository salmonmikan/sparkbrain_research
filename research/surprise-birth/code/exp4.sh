#!/bin/sh
# Every run of experiment 4, one after another (about an hour and a half on 4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/surprise-birth/results/exp4
run() { out=$1; shift; python3 research/surprise-birth/code/exp4.py --out "${R}_$out" "$@"; }
run a --seeds 3300 3396
run b --seeds 3400 3496
for w in 7 11 23; do
  run wiring$w --seeds 3500 3524 --topology $w --arms reuse own
done
