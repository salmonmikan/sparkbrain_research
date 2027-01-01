#!/usr/bin/env bash
# Every life of notes/exp10_plan_20270102.md. What is there already is not run again.
# bash research/runtime-endurance/code/exp10.sh OUT [JOBS]
set -euo pipefail
OUT=$1 JOBS=${2:-4}
run() { python "$(dirname "$0")/chain.py" --out "$OUT" --jobs "$JOBS" --width 32 --chance 1.0 "$@"; }
before=refill-ear-best-firm-strict
main=$before-one-hush-turn
few=$(seq 12900 12911)
for how in less other; do
    run --arms "$main" --how $how --wirings $(seq 12900 12947)
done
for how in less other; do
    run --arms "$main" --how $how --places 16 --wirings $few
    run --arms "$before" --how $how --wirings $few
done
