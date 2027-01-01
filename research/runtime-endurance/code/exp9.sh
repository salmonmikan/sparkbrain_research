#!/usr/bin/env bash
# Every life of notes/exp9_plan_20270101.md. What is there already is not run again.
# bash research/runtime-endurance/code/exp9.sh OUT [JOBS]
set -euo pipefail
OUT=$1 JOBS=${2:-4}
run() { python "$(dirname "$0")/chain.py" --out "$OUT" --jobs "$JOBS" "$@"; }
before=refill-ear-best-firm-strict
main=$before-one-hush-turn
few=$(seq 12800 12811)
for how in less other; do
    run --arms "$main" --chance 1.0 --how $how --wirings $(seq 12800 12847)
done
run --arms "$main" --wirings $few
for how in less other; do
    run --arms "$before-one-hush" "$before" --chance 1.0 --how $how --wirings $few
done
run --arms refill --chance 1.0 --how other --wirings $few
