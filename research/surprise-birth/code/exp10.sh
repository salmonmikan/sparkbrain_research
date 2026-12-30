#!/bin/sh
# Every run of experiment 10, one after another (about two and a half hours on 4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/surprise-birth/results/exp10
run() { out=$1; shift; python3 research/surprise-birth/code/exp10.py --out "${R}_$out" "$@"; }
run a --seeds 5300 5324
run b --seeds 5400 5424
for w in 7 11 23; do
  run wiring$w --seeds 5500 5512 --topology $w --rows both_same both_turn
done
