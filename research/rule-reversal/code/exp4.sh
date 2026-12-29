#!/bin/sh
# Every run of experiment 4, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/rule-reversal/results/exp4
run() { out=$1; shift; python3 research/rule-reversal/code/exp4.py --out "${R}_$out" "$@"; }
run back_a --part back --seeds 3800 3832
run mixed_a --part mixed --seeds 3800 3816
run changed_a --part changed --seeds 3800 3816
run back_b --part back --seeds 3900 3932
run mixed_b --part mixed --seeds 3900 3916
run changed_b --part changed --seeds 3900 3916
