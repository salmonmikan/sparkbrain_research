#!/bin/sh
# Every run of experiment 2, one after another (4 cores, about an hour and a half).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/scene-or-rule/results/exp2
python3 research/scene-or-rule/code/often.py --out "${R}_a" --seeds 9460 9476
python3 research/scene-or-rule/code/often.py --out "${R}_b" --seeds 9480 9496
