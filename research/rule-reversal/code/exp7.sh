#!/bin/sh
# Every run of experiment 7, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/rule-reversal/results/exp7
run() { out=$1; shift; python3 research/rule-reversal/code/exp7.py --out "${R}_$out" "$@"; }
run changed_a --part changed --seeds 6000 6016
run changed_b --part changed --seeds 6100 6116
run alike_a --part alike --seeds 6000 6032
run alike_b --part alike --seeds 6100 6132
