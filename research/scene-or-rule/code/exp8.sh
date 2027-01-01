#!/bin/sh
# Every run of experiment 8 (4 cores, about two and a half hours); with a name: that one.
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
C=research/scene-or-rule/code/outgrow.py
R=research/scene-or-rule/results/exp8
for b in ${1:-a b none}; do
  case $b in
    a) python3 $C --out "${R}_a" --part tenth8 --seeds 15548 15564 ;;
    b) python3 $C --out "${R}_b" --part tenth8 --seeds 15564 15580 ;;
    none) python3 $C --out "${R}_none" --part none8 --seeds 15580 15592 ;;
  esac
done
