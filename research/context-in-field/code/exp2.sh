#!/bin/sh
# Every run of experiment 2, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/context-in-field/results/exp2
python3 research/context-in-field/code/exp2.py --out "${R}_a" --seeds 7200 7224
python3 research/context-in-field/code/exp2.py --out "${R}_b" --seeds 7300 7324
