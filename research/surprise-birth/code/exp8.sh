#!/bin/sh
# Every run of experiment 8, one after another (about 2 hours on 4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/surprise-birth/results/exp8
run() { out=$1; shift; python3 research/surprise-birth/code/exp8.py --out "${R}_$out" "$@"; }
run a --seeds 4700 4764
run b --seeds 4800 4864
for w in 7 11 23; do
  run wiring$w --seeds 4900 4924 --topology $w --rows today_row today_grow faded_row faded_grow
done
