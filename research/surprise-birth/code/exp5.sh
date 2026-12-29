#!/bin/sh
# Every run of experiment 5, one after another (about an hour on 4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/surprise-birth/results/exp5
run() { out=$1; shift; python3 research/surprise-birth/code/exp5.py --out "${R}_$out" "$@"; }
run a --seeds 3600 3664
run b --seeds 3700 3764
for w in 7 11 23; do
  run wiring$w --seeds 3800 3824 --topology $w --arms reuse own --after busy
done
