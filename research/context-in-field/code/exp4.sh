#!/bin/sh
# Every run of experiment 4, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/context-in-field/results/exp4
python3 research/context-in-field/code/uneven.py --out "${R}_a" --seeds 7600 7624
python3 research/context-in-field/code/uneven.py --out "${R}_b" --seeds 7700 7724
