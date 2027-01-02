#!/bin/sh
# Every run of experiment 13 (4 cores, about seven hours); with a name: that block.
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
for b in ${1:-a b c d}; do
  case $b in
    a) s="15872 15896" ;; b) s="15896 15920" ;; c) s="15920 15944" ;; d) s="15944 15968" ;;
  esac
  # shellcheck disable=SC2086
  python3 research/scene-or-rule/code/outgrow.py --out "research/scene-or-rule/results/exp13_$b" \
    --part moved13 --seeds $s --arms firm11 kin11
done
