#!/bin/sh
# Every run of experiment 11 (4 cores, about six hours); with a name: that block.
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
for b in ${1:-a b c d}; do
  case $b in
    a) s="15680 15704" ;; b) s="15704 15728" ;; c) s="15728 15752" ;; d) s="15752 15776" ;;
  esac
  # shellcheck disable=SC2086
  python3 research/scene-or-rule/code/outgrow.py --out "research/scene-or-rule/results/exp11_$b" \
    --part long10 --seeds $s --arms firm11 kin11
done
