#!/bin/sh
# Experiment 5: wirings from 15100 on until 48 are usable. Run from the repository's root.
cd "$(dirname "$0")/../../.." || exit 1
out=research/shared-middle/results/exp5
t=15100
while [ "$(grep -ls '"usable": true' $out/topology*/summary.json | wc -l)" -lt 48 ] && [ $t -lt 15260 ]; do
    [ -f $out/topology$t/summary.json ] ||
        ${PYTHON:-python} research/shared-middle/code/relearn.py --out $out/topology$t --topology $t
    t=$((t + 1))
done
${PYTHON:-python} research/shared-middle/code/relearn.py --out $out/across --across $out
