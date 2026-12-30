#!/bin/sh
# Every run of experiment 3, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/context-in-field/results/exp3
python3 research/context-in-field/code/heard_twice.py --out "${R}_a" --seeds 7400 7424
python3 research/context-in-field/code/heard_twice.py --out "${R}_b" --seeds 7500 7524
