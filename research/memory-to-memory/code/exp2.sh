#!/bin/sh
# Experiment 2: wirings from 16200 on until 48 are usable. Run from anywhere; it goes on where it
# stopped.
cd "$(dirname "$0")/../../.." || exit 1
out=research/memory-to-memory/results/exp2
t=16200
while [ "$(grep -ls '"usable": true' $out/topology*/summary.json | wc -l)" -lt 48 ] && [ $t -lt 16320 ]; do
    [ -f $out/topology$t/summary.json ] ||
        ${PYTHON:-python} research/memory-to-memory/code/like.py --out $out/topology$t --topology $t
    t=$((t + 1))
done
${PYTHON:-python} research/memory-to-memory/code/like.py --out $out/across --across $out
