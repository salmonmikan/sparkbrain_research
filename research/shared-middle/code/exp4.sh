#!/bin/sh
# Experiment 4: wirings from 4900 on until 64 are usable. Run from the repository's root.
cd "$(dirname "$0")/../../.." || exit 1
out=research/shared-middle/results/exp4
t=4900
while [ "$(grep -ls '"usable": true' $out/topology*/summary.json | wc -l)" -lt 64 ] && [ $t -lt 5060 ]; do
    [ -f $out/topology$t/summary.json ] ||
        ${PYTHON:-python} research/shared-middle/code/birth.py --out $out/topology$t --topology $t
    t=$((t + 1))
done
${PYTHON:-python} research/shared-middle/code/birth.py --out $out/across --across $out
