#!/bin/sh
# Every run of experiment 6 (4 cores, about two hours); with a name (a, b, none): that one.
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
C=research/scene-or-rule/code/outgrow.py
R=research/scene-or-rule/results/exp6
for b in ${1:-a b none}; do
  case $b in
    a) python3 $C --out "${R}_a" --part tenth6 --seeds 15340 15356 ;;
    b) python3 $C --out "${R}_b" --part tenth6 --seeds 15356 15372 ;;
    none) python3 $C --out "${R}_none" --part none6 --seeds 15340 15352 ;;
  esac
done
