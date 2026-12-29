#!/bin/sh
# Every run of experiment 7, one after another (about 100 minutes on 4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/surprise-birth/results/exp7
run() { out=$1; shift; python3 research/surprise-birth/code/exp7.py --out "${R}_$out" "$@"; }
run a --seeds 4400 4464
run b --seeds 4500 4564
for w in 7 11 23; do
  run wiring$w --seeds 4600 4624 --topology $w --plans row grow even once
done
run own --seeds 4400 4464 --arms own --plans row grow even once
