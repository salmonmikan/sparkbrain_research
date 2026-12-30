#!/bin/sh
# Every run of experiment 8, one after another (4 cores, about two hours). Skips what is there.
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/rule-reversal/results/exp8
run() { out=$1; shift; [ -e "${R}_$out/raw.jsonl.gz" ] || python3 research/rule-reversal/code/exp8.py --out "${R}_$out" "$@"; }
for n in 20 0 10; do
  run changed${n}_a --part changed$n --seeds 6400 6416
  run changed${n}_b --part changed$n --seeds 6500 6516
done
for n in 20 0; do
  run alike${n}_a --part alike$n --seeds 6400 6424
  run alike${n}_b --part alike$n --seeds 6500 6524
done
