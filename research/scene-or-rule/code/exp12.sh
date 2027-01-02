#!/bin/sh
# Every run of experiment 12 (4 cores, about seven hours); with a name: that block.
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
for b in ${1:-a b c d}; do
  case $b in
    a) s="15776 15800" ;; b) s="15800 15824" ;; c) s="15824 15848" ;; d) s="15848 15872" ;;
  esac
  # shellcheck disable=SC2086
  python3 research/scene-or-rule/code/outgrow.py --out "research/scene-or-rule/results/exp12_$b" \
    --part long12 --seeds $s --arms firm11 kin11
done
