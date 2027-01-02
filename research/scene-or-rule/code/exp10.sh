#!/bin/sh
# Every run of experiment 10 (4 cores, about three hours); with a name: that block.
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
for b in ${1:-a b}; do
  case $b in a) s="15632 15656" ;; b) s="15656 15680" ;; esac
  # shellcheck disable=SC2086
  python3 research/scene-or-rule/code/outgrow.py --out "research/scene-or-rule/results/exp10_$b" \
    --part long10 --seeds $s
done
