#!/bin/sh
# Every run of experiment 1, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/rule-reversal/results/exp1
run() { out=$1; shift; python3 research/rule-reversal/code/run.py --out "${R}_$out" "$@"; }
run brief_a --part brief --seeds 3000 3024
run brief_b --part brief --seeds 3100 3124
run long_a --part long --seeds 3000 3024
run long_b --part long --seeds 3100 3124
run flips --part flips --seeds 3200 3212
