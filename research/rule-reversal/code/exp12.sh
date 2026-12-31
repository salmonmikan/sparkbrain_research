#!/bin/sh
# Every run of experiment 12, one after another (4 cores, about 2 hours). Skips what is there.
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/rule-reversal/results/exp12
run() { out=$1; shift; [ -e "${R}_$out/raw.jsonl.gz" ] || python3 research/rule-reversal/code/exp12.py --out "${R}_$out" "$@"; }
run flips_a --part flips --seeds 7600 7632
run flips_b --part flips --seeds 7700 7732
