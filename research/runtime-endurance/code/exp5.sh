#!/usr/bin/env bash
# Every life of notes/exp5_plan_20261231.md. What is there already is not run again.
# bash research/runtime-endurance/code/exp5.sh OUT [JOBS]
set -euo pipefail
run() { python "$(dirname "$0")/ever.py" --out "$OUT" --jobs "$JOBS" "$@"; }
OUT=$1 JOBS=${2:-3}
eight=(12500 12501 12502 12503 12504 12505 12506 12507)
more=(12508 12509 12510 12511 12512 12513 12514 12515)
run --wobble 0 --arms refill-stay refill --wirings "${eight[@]}" "${more[@]}"
run --wobble 1 --arms refill-ear-best refill-ear --wirings "${eight[@]}"
