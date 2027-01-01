#!/bin/sh
# Experiment 3: wirings from 16320 on until 64 are usable. Run from anywhere; it goes on where it
# stopped.
cd "$(dirname "$0")/../../.." || exit 1
out=research/memory-to-memory/results/exp3
t=16320
while [ "$(grep -ls '"usable": true' $out/topology*/summary.json | wc -l)" -lt 64 ] && [ $t -lt 16520 ]; do
    [ -f $out/topology$t/summary.json ] ||
        ${PYTHON:-python} research/memory-to-memory/code/three.py --out $out/topology$t --topology $t
    t=$((t + 1))
done
${PYTHON:-python} research/memory-to-memory/code/three.py --out $out/across --across $out
