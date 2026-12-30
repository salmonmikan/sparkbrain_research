#!/bin/sh
# Every run of experiment 11, one after another (4 cores, about 4 hours). Skips what is there.
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/rule-reversal/results/exp11
run() { out=$1; shift; [ -e "${R}_$out/raw.jsonl.gz" ] || python3 research/rule-reversal/code/exp11.py --out "${R}_$out" "$@"; }
for part in calm odd; do
  run ${part}_a --part $part --seeds 7400 7432
  run ${part}_b --part $part --seeds 7500 7532
done
