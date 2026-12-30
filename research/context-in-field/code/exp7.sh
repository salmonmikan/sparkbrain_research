#!/bin/sh
# Every run of experiment 7, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/context-in-field/results/exp7
python3 research/context-in-field/code/fades.py --out "${R}_a" --seeds 8200 8224
python3 research/context-in-field/code/fades.py --out "${R}_b" --seeds 8300 8324
