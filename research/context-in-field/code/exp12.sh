#!/bin/sh
# Every run of experiment 12, one after another (4 cores).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/context-in-field/results/exp12
python3 research/context-in-field/code/mended.py --out "${R}_a" --seeds 9200 9224
python3 research/context-in-field/code/mended.py --out "${R}_b" --seeds 9300 9324
