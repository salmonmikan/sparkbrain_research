#!/bin/sh
# Experiment 2: wirings from 1370 on until 32 are usable. Run from the repository's root.
cd "$(dirname "$0")/../../.." || exit 1
out=research/shared-middle/results/exp2
t=1370
while [ "$(grep -ls '"usable": true' $out/topology*/summary.json | wc -l)" -lt 32 ] && [ $t -lt 1440 ]; do
    [ -f $out/topology$t/summary.json ] ||
        ${PYTHON:-python} research/shared-middle/code/given.py --out $out/topology$t --topology $t
    t=$((t + 1))
done
${PYTHON:-python} research/shared-middle/code/given.py --out $out/across --across $out
