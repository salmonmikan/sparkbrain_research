#!/bin/sh
# Every run of experiment 10, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/context-in-field/results/exp10
python3 research/context-in-field/code/unsaid.py --out "${R}_a" --seeds 8800 8824
python3 research/context-in-field/code/unsaid.py --out "${R}_b" --seeds 8900 8924
