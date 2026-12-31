#!/bin/sh
# Every run of experiment 4, one after another (4 cores, about three hours).
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
C=research/scene-or-rule/code/outgrow.py
R=research/scene-or-rule/results/exp4
python3 $C --out "${R}_a" --part tenth --seeds 15200 15216
python3 $C --out "${R}_b" --part tenth --seeds 15220 15236
python3 $C --out "${R}_none" --part away --seeds 15200 15216 --arms shed
python3 $C --out "${R}_fifth" --part fifth --seeds 15200 15216
