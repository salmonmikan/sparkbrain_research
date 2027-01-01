#!/bin/sh
# Every run of experiment 7 (4 cores, about three and a half hours); with a name (a, b, c): that one.
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
C=research/scene-or-rule/code/outgrow.py
R=research/scene-or-rule/results/exp7
for b in ${1:-a b c}; do
  case $b in
    a) python3 $C --out "${R}_a" --part tenth7 --seeds 15500 15516 ;;
    b) python3 $C --out "${R}_b" --part tenth7 --seeds 15516 15532 ;;
    c) python3 $C --out "${R}_c" --part tenth7 --seeds 15532 15548 ;;
  esac
done
