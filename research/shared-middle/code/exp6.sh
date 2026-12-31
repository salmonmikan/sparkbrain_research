#!/bin/sh
# Experiment 6: wirings from 15260 on until 64 are usable. Run from the repository's root.
cd "$(dirname "$0")/../../.." || exit 1
out=research/shared-middle/results/exp6
t=15260
while [ "$(grep -ls '"usable": true' $out/topology*/summary.json | wc -l)" -lt 64 ] && [ $t -lt 15420 ]; do
    [ -f $out/topology$t/summary.json ] ||
        ${PYTHON:-python} research/shared-middle/code/often.py --out $out/topology$t --topology $t
    t=$((t + 1))
done
${PYTHON:-python} research/shared-middle/code/often.py --out $out/across --across $out
