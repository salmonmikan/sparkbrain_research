"""Experiment 4: the gate again, for a field whose born units only answer while something comes in.

    python research/integration/code/regate.py --out DIR [--first 11851] [--need 48] [--jobs 4]
    python research/integration/code/regate.py --out DIR --across RUN [--rerun]

Forms, lines, and what is taught and read in another way than in gate.py:
../notes/exp4_plan_20261231.md.
"""

from __future__ import annotations

from dataclasses import replace

import gate

READY = replace(gate.ARMS["mended"], whole=True, calm_s=10, pace=1.0, early=12)
ARMS = {
    "ready": READY,
    "kept": gate.ARMS["kept"],
    "unfelt": replace(READY, early=0),
}
MEND = gate.Setup(11851, ARMS, ("ready",), (("ready", "kept"), ("ready", "unfelt")), True)

if __name__ == "__main__":
    gate.main(MEND, __doc__, "regate.py")
