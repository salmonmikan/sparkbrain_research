#!/bin/sh
# Every run of experiment 3, one after another (4 cores, about two hours).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/scene-or-rule/results/exp3
python3 research/scene-or-rule/code/outgrow.py --out "${R}_a" --seeds 15000 15016
python3 research/scene-or-rule/code/outgrow.py --out "${R}_b" --seeds 15020 15036
