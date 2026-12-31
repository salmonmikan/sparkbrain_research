#!/bin/sh
# Every run of experiment 5 (4 cores, about five hours); with a name (a, b, none, fifth): that one.
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
C=research/scene-or-rule/code/outgrow.py
R=research/scene-or-rule/results/exp5
for b in ${1:-a b none fifth}; do
  case $b in
    a) python3 $C --out "${R}_a" --part tenth5 --seeds 15300 15316 ;;
    b) python3 $C --out "${R}_b" --part tenth5 --seeds 15320 15336 ;;
    none) python3 $C --out "${R}_none" --part none5 --seeds 15300 15312 ;;
    fifth) python3 $C --out "${R}_fifth" --part fifth5 --seeds 15300 15312 ;;
  esac
done
