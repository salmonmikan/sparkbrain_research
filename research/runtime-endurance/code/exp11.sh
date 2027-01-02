#!/usr/bin/env bash
# Every life of notes/exp11_plan_20270102.md. What is there already is not run again.
# bash research/runtime-endurance/code/exp11.sh OUT [JOBS]
set -euo pipefail
OUT=$1 JOBS=${2:-4}
run() {
    python "$(dirname "$0")/chain.py" --out "$OUT" --jobs "$JOBS" --width 32 --many 2 --chance 1.0 \
        --arms refill-ear-best-firm-strict-one-hush-turn "$@"
}
for how in less other; do
    run --how $how --wirings $(seq 13000 13047)
done
for how in less other; do
    run --how $how --places 24 --wirings $(seq 13000 13011)
done
