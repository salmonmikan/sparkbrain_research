#!/bin/sh
# Every run of experiment 9 (4 cores, about two hours); with a name: that one.
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
for c in ${1:-unmet long short}; do
  python3 research/scene-or-rule/code/outgrow.py --out "research/scene-or-rule/results/exp9_$c" \
    --part "${c}9" --seeds 15600 15632
done
