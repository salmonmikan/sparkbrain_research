#!/bin/sh
# Every run of experiment 1, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/context-in-field/results/exp1
python3 research/context-in-field/code/exp1.py --out "${R}_a" --seeds 7000 7024
python3 research/context-in-field/code/exp1.py --out "${R}_b" --seeds 7100 7124
