#!/bin/sh
# Experiment 1: wirings from 16600 on until 64 are usable. Run from anywhere; it goes on where it
# stopped.
cd "$(dirname "$0")/../../.." || exit 1
out=research/linked-fields/results/exp1
t=16600
while [ "$(grep -ls '"usable": true' $out/topology*/summary.json | wc -l)" -lt 64 ] && [ $t -lt 16800 ]; do
    [ -f $out/topology$t/summary.json ] ||
        ${PYTHON:-python} research/linked-fields/code/exp1.py --out $out/topology$t --topology $t
    t=$((t + 1))
done
${PYTHON:-python} research/linked-fields/code/exp1.py --out $out/across --across $out
