"""The pass lines of notes/exp12_plan_20261231.md, applied to the raw rows.

python research/rule-reversal/code/judge12.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import judge2
from exp12 import FLIPS, quantities
from judge2 import HERE, Table, table
from judge4 import joined
from run import boot

judge2.quantities = quantities  # type: ignore[assignment]
SHOWN = ("before", *(f"now_{n}_{k + 1}" for k in range(FLIPS) for n in (4, 16)),
         *(f"{w}_{n}" for w in ("now", "early", "late") for n in (4, 16)), "others", "others_end",
         "fails", "stuck", "misheard", "quiet_first", "quiet_mid", "quiet_end", "piles", "alive",
         "grows", "max_hz")  # fmt: skip


def lines(t: Table) -> dict[str, bool]:
    hush, plain = t["hush"], t["plain"]

    def gap(k: str, arm: str = "hush") -> list[float]:
        return boot(t[arm][k] - plain[k])

    def later(n: int) -> list[float]:
        return boot(hush[f"late_{n}"] - hush[f"early_{n}"])

    return {
        "N1_holds_to_the_last_change": boot(hush["late_16"])[0] >= 0.80 and later(16)[1] > -0.10,
        "N2_notices_as_soon": boot(hush["late_4"])[0] >= 0.65 and later(4)[1] > -0.10,
        "N3_as_good_as_plain": gap("now_16")[1] > -0.05 and gap("late_16")[1] > -0.10,
        "N4_as_soon_as_plain": gap("now_4")[1] > -0.10,
        "N5_other_scenes_unharmed": gap("others_end")[1] > -0.05,
        "N6_still_fewer_stuck": gap("stuck")[2] < 0,
        "N7_quiet_places_level_off": boot(hush["piles"])[2] < 1.0,
        "N8_heard_as_well": gap("misheard")[2] < 0.05,
        "N9_even_with_all_quiet": gap("now_16", "all")[1] > -0.05
        and gap("now_4", "all")[1] > -0.10,
    }


def numbers(t: Table) -> dict[str, object]:
    n: dict[str, object] = {"wirings": len(t["hush"]["now_16"])}
    for arm, q in t.items():
        n.update({f"{arm}_{k}": boot(q[k]) for k in SHOWN})
        n.update({f"{arm}_late-early_{m}": boot(q[f"late_{m}"] - q[f"early_{m}"]) for m in (4, 16)})
        if arm != "plain":
            n.update({f"{k}_{arm}-plain": boot(q[k] - t["plain"][k]) for k in SHOWN})
    n.update({f"{k}_all-hush": boot(t["all"][k] - t["hush"][k]) for k in SHOWN})
    return n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp12_flips_{b}") for b in ("a", "b")}
    sets["both"] = joined(sets["a"], sets["b"])
    blocks = {b: lines(t) for b, t in sets.items()}
    final = blocks["both"]  # all lines are judged on both sets of wirings together
    got = {
        "holds": all(v for k, v in final.items() if k[:2] in ("N1", "N2", "N3", "N4", "N5")),
        "final": final,
        "blocks": blocks,
        "numbers": {b: numbers(t) for b, t in sets.items()},
    }
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
