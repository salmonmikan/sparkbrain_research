#!/bin/sh
# Every run of experiment 8, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/context-in-field/results/exp8
python3 research/context-in-field/code/savings.py --out "${R}_a" --seeds 8400 8424
python3 research/context-in-field/code/savings.py --out "${R}_b" --seeds 8500 8524
