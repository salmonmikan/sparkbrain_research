#!/bin/sh
# Every run of experiment 9, one after another (4 cores, about two hours). Skips what is there.
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/rule-reversal/results/exp9
run() { out=$1; shift; [ -e "${R}_$out/raw.jsonl.gz" ] || python3 research/rule-reversal/code/exp9.py --out "${R}_$out" "$@"; }
for part in away here; do
  run ${part}_a --part $part --seeds 7000 7024
  run ${part}_b --part $part --seeds 7100 7124
done
