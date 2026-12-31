#!/usr/bin/env bash
# Every life of notes/exp6_plan_20270101.md. What is there already is not run again.
# bash research/runtime-endurance/code/exp6.sh OUT [JOBS]
set -euo pipefail
run() { python "$(dirname "$0")/whole.py" --out "$OUT" --jobs "$JOBS" "$@"; }
OUT=$1 JOBS=${2:-3}
twelve=($(seq 12600 12611))
others=($(seq 12612 12635))
main=refill-ear-best-firm
run --wobble 0 --arms "$main" refill-ear-best refill refill-ear-best-keeps --wirings "${twelve[@]}"
run --wobble 1 --arms "$main" refill-ear-best --wirings "${twelve[@]}"
run --wobble 0 --arms "$main" --wirings "${others[@]}"
