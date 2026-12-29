#!/bin/sh
# Every run of experiment 5, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/rule-reversal/results/exp5
run() { out=$1; shift; python3 research/rule-reversal/code/exp5.py --out "${R}_$out" "$@"; }
run alike_a --part alike --seeds 4000 4024
run alike_b --part alike --seeds 4100 4124
run four_a --part four --seeds 4000 4024
run four_b --part four --seeds 4100 4124
run two_a --part two --seeds 4000 4012
run two_b --part two --seeds 4100 4112
