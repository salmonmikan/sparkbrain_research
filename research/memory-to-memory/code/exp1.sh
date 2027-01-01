#!/bin/sh
# Experiment 1: wirings from 16100 on until 32 are usable. Run from anywhere; it goes on where it
# stopped.
cd "$(dirname "$0")/../../.." || exit 1
out=research/memory-to-memory/results/exp1
t=16100
while [ "$(grep -ls '"usable": true' $out/topology*/summary.json | wc -l)" -lt 32 ] && [ $t -lt 16170 ]; do
    [ -f $out/topology$t/summary.json ] ||
        ${PYTHON:-python} research/memory-to-memory/code/calls.py --out $out/topology$t --topology $t
    t=$((t + 1))
done
${PYTHON:-python} research/memory-to-memory/code/calls.py --out $out/across --across $out
