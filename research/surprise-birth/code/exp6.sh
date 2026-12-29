#!/bin/sh
# Every run of experiment 6, one after another (about 80 minutes on 4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/surprise-birth/results/exp6
run() { out=$1; shift; python3 research/surprise-birth/code/exp6.py --out "${R}_$out" "$@"; }
run a --seeds 4000 4064
run b --seeds 4100 4164 --cases many8 few3 gone
for w in 7 11 23; do
  run wiring$w --seeds 4200 4224 --topology $w --cases many8 few3
done
# checks that the answer does not hang on when it was asked (added after the review)
run free --seeds 4000 4064 --cases many8 few3 --free
