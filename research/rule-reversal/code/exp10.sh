#!/bin/sh
# Every run of experiment 10, one after another (4 cores, about 2.5 hours). Skips what is there.
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/rule-reversal/results/exp10
run() { out=$1; shift; [ -e "${R}_$out/raw.jsonl.gz" ] || python3 research/rule-reversal/code/exp10.py --out "${R}_$out" "$@"; }
for part in odd calm; do
  run ${part}_a --part $part --seeds 7200 7232
  run ${part}_b --part $part --seeds 7300 7332
done
