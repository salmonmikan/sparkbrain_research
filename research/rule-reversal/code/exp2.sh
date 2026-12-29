#!/bin/sh
# Every run of experiment 2, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/rule-reversal/results/exp2
run() { out=$1; shift; python3 research/rule-reversal/code/exp2.py --out "${R}_$out" "$@"; }
run long_a --part long --seeds 3300 3324
run long_b --part long --seeds 3400 3424
run odd_a --part odd --seeds 3300 3324
run odd_b --part odd --seeds 3400 3424
run rest --part rest --seeds 3500 3512
