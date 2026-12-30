#!/bin/sh
# Every run of experiment 9, one after another (about two and a half hours on 4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/surprise-birth/results/exp9
run() { out=$1; shift; python3 research/surprise-birth/code/exp9.py --out "${R}_$out" "$@"; }
run a --seeds 5000 5064
run b --seeds 5100 5164
for w in 7 11 23; do
  run wiring$w --seeds 5200 5224 --topology $w --rows faded_even faded_once start_even start_once
done
