#!/bin/sh
# Experiment 7: wirings from 15360 on until 64 are usable. Run from the repository's root.
cd "$(dirname "$0")/../../.." || exit 1
out=research/shared-middle/results/exp7
t=15360
while [ "$(grep -ls '"usable": true' $out/topology*/summary.json | wc -l)" -lt 64 ] && [ $t -lt 15480 ]; do
    [ -f $out/topology$t/summary.json ] ||
        ${PYTHON:-python} research/shared-middle/code/exceptions.py --out $out/topology$t --topology $t
    t=$((t + 1))
done
${PYTHON:-python} research/shared-middle/code/exceptions.py --out $out/across --across $out
