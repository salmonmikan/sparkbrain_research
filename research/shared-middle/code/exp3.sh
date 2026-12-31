#!/bin/sh
# Experiment 3: wirings from 1440 on until 32 are usable. Run from the repository's root.
cd "$(dirname "$0")/../../.." || exit 1
out=research/shared-middle/results/exp3
t=1440
while [ "$(grep -ls '"usable": true' $out/topology*/summary.json | wc -l)" -lt 32 ] && [ $t -lt 1500 ]; do
    [ -f $out/topology$t/summary.json ] ||
        ${PYTHON:-python} research/shared-middle/code/made.py --out $out/topology$t --topology $t
    t=$((t + 1))
done
${PYTHON:-python} research/shared-middle/code/made.py --out $out/across --across $out
