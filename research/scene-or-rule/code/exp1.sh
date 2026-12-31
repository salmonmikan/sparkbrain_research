#!/bin/sh
# Every run of experiment 1, one after another (4 cores, about two hours).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/scene-or-rule/results/exp1
python3 research/scene-or-rule/code/change.py --out "${R}_a" --seeds 9400 9420
python3 research/scene-or-rule/code/change.py --out "${R}_b" --seeds 9440 9460
