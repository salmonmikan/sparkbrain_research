#!/bin/sh
# Every run of experiment 11, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/context-in-field/results/exp11
python3 research/context-in-field/code/slips.py --out "${R}_a" --seeds 9000 9024
python3 research/context-in-field/code/slips.py --out "${R}_b" --seeds 9100 9124
