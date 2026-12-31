#!/bin/sh
# Every run of experiment 13, one after another (4 cores, about 1.5 hours). Skips what is there.
set -e
cd "$(dirname "$0")/../../.."
export OMP_NUM_THREADS=1
R=research/rule-reversal/results/exp13
run() { out=$1; shift; [ -e "${R}_$out/raw.jsonl.gz" ] || python3 research/rule-reversal/code/exp13.py --out "${R}_$out" "$@"; }
run fresh_a --part fresh --seeds 7800 7832
run fresh_b --part fresh --seeds 7900 7932
