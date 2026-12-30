#!/bin/sh
# Every run of experiment 6, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/context-in-field/results/exp6
python3 research/context-in-field/code/seats.py --out "${R}_a" --seeds 8000 8024
python3 research/context-in-field/code/seats.py --out "${R}_b" --seeds 8100 8124
