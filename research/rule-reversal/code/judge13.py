"""The pass lines of notes/exp13_plan_20261231.md, applied to the raw rows.

python research/rule-reversal/code/judge13.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import judge2
from exp13 import NEW, OLD, quantities
from judge2 import HERE, Table, table
from judge4 import joined
from run import boot

judge2.quantities = quantities  # type: ignore[assignment]
SHOWN = ("before", *(f"new_{n}" for n in NEW), *(f"back_{n}" for n in OLD), "others",
         "others_end", "fails", "stuck", "misheard", "born_new", "quiet_before", "quiet_end",
         "alive", "max_hz")  # fmt: skip


def lines(t: Table) -> dict[str, bool]:
    plain = t["plain"]

    def level(k: str, arm: str) -> float:
        return boot(t[arm][k])[0]

    def gap(k: str, arm: str) -> list[float]:
        return boot(t[arm][k] - plain[k])

    got = {}
    for q, arm in (("Q", "all"), ("R", "hush")):  # the form to keep, and the one it came from
        got |= {
            f"{q}1_learns_the_new": level("new_16", arm) >= 0.70 and level("new_32", arm) >= 0.75,
            f"{q}2_as_well_as_plain": gap("new_16", arm)[1] > -0.10
            and gap("new_32", arm)[1] > -0.10,
            f"{q}3_as_soon_as_plain": gap("new_4", arm)[1] > -0.10 and gap("new_8", arm)[1] > -0.10,
            f"{q}4_goes_back": level("back_16", arm) >= 0.75 and gap("back_16", arm)[1] > -0.10,
            f"{q}5_other_scenes_unharmed": gap("others_end", arm)[1] > -0.05,
        }
    return got


def numbers(t: Table) -> dict[str, object]:
    n: dict[str, object] = {"wirings": len(t["all"]["new_16"])}
    for arm, q in t.items():
        n.update({f"{arm}_{k}": boot(q[k]) for k in SHOWN})
        if arm != "plain":
            n.update({f"{k}_{arm}-plain": boot(q[k] - t["plain"][k]) for k in SHOWN})
    n.update({f"{k}_all-hush": boot(t["all"][k] - t["hush"][k]) for k in SHOWN})
    return n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp13_fresh_{b}") for b in ("a", "b")}
    sets["both"] = joined(sets["a"], sets["b"])
    blocks = {b: lines(t) for b, t in sets.items()}
    final = blocks["both"]  # all lines are judged on both sets of wirings together
    got = {
        "holds": all(v for k, v in final.items() if k[0] == "Q"),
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
