#!/bin/sh
# Every run of experiment 3, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/rule-reversal/results/exp3
run() { out=$1; shift; python3 research/rule-reversal/code/exp3.py --out "${R}_$out" "$@"; }
run mixed_a --part mixed --seeds 3600 3624
run back_a --part back --seeds 3600 3624
run mixed_b --part mixed --seeds 3700 3724
run back_b --part back --seeds 3700 3724
