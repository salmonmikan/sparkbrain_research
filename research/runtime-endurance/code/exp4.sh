#!/usr/bin/env bash
# Every life of notes/exp4_plan_20261231.md. What is there already is not run again.
# bash research/runtime-endurance/code/exp4.sh OUT [JOBS]
set -euo pipefail
run() { python "$(dirname "$0")/wobble.py" --out "$OUT" --jobs "$JOBS" "$@"; }
OUT=$1 JOBS=${2:-3}
eight=(12400 12401 12402 12403 12404 12405 12406 12407)
more=(12408 12409 12410 12411 12412 12413 12414 12415)
run --how more --wobble 1 --arms refill-ear-best refill-ear --wirings "${eight[@]}" "${more[@]}"
run --how more --wobble 1 --arms refill refill-stay refill-ear-same --wirings "${eight[@]}"
run --how more --wobble 0 --arms refill-ear-best refill-stay --wirings "${eight[@]}"
run --how other --wobble 1 --arms refill-ear-best --wirings "${eight[@]}"
