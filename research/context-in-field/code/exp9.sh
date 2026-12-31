#!/bin/sh
# Every run of experiment 9, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/context-in-field/results/exp9
python3 research/context-in-field/code/clue.py --out "${R}_a" --seeds 8600 8624
python3 research/context-in-field/code/clue.py --out "${R}_b" --seeds 8700 8724
