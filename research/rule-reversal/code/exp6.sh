#!/bin/sh
# Every run of experiment 6, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/rule-reversal/results/exp6
run() { out=$1; shift; python3 research/rule-reversal/code/exp6.py --out "${R}_$out" "$@"; }
run alike_a --part alike --seeds 5600 5632
run alike_b --part alike --seeds 5700 5732
run changed_a --part changed --seeds 5600 5608
run changed_b --part changed --seeds 5700 5708
# listens again: its first readings started from the scene read before, not the one the life is in
run listens_a --part alike --seeds 5600 5632 --arms listens
run listens_b --part alike --seeds 5700 5732 --arms listens
