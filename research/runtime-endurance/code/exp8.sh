#!/usr/bin/env bash
# Every life of notes/exp8_plan_20270101.md. What is there already is not run again.
# bash research/runtime-endurance/code/exp8.sh OUT [JOBS]
set -euo pipefail
OUT=$1 JOBS=${2:-4}
run() { python "$(dirname "$0")/chain.py" --out "$OUT" --jobs "$JOBS" "$@"; }
main=refill-ear-best-firm-strict
run --arms "$main" --chance 1.0 --wirings $(seq 12740 12787)
run --arms "$main" --wirings $(seq 12740 12751)
run --arms refill-ear-best-firm refill-stay-firm-strict refill --chance 1.0 \
    --wirings $(seq 12740 12751)
