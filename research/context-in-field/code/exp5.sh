#!/bin/sh
# Every run of experiment 5, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/context-in-field/results/exp5
python3 research/context-in-field/code/handed.py --out "${R}_a" --seeds 7800 7824
python3 research/context-in-field/code/handed.py --out "${R}_b" --seeds 7900 7924
