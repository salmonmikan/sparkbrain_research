#!/bin/sh
# Every run of experiment 11, one after another (about two hours on 4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/surprise-birth/results/exp11
run() { out=$1; shift; python3 research/surprise-birth/code/exp11.py --out "${R}_$out" "$@"; }
run a --seeds 5600 5624
run b --seeds 5700 5724
for w in 7 11 23; do
  run wiring$w --seeds 5800 5812 --topology $w --rows both_5
done
