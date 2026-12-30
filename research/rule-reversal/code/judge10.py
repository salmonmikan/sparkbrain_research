"""The pass lines of notes/exp10_plan_20261231.md, applied to the raw rows.

python research/rule-reversal/code/judge10.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import judge2
from exp10 import PLANS, SEEN, quantities
from judge2 import HERE, Table, table
from judge4 import joined
from run import boot

judge2.quantities = quantities  # type: ignore[assignment]
POOLED = ("L4", "L5")  # judged on both sets of wirings together
MAIN = ("L1", "L2", "L3")
WHEN = (*map(str, SEEN), "end")
SHOWN = (*(f"{k}_{v}" for k in ("new", "old_kept", "others") for v in WHEN), "right", "stands",
         "misheard", "doubted", "alive", "max_hz")  # fmt: skip
SAME = 0.05  # a gap that surely stays below this is called none


def lines(t: dict[str, Table], arm: str) -> dict[str, bool]:
    odd, calm = t["odd"][arm], t["calm"][arm]
    n = {k: boot(odd[k]) for k in SHOWN}
    return {
        "L1_nothing_lost": n["others_16"][0] >= 0.70
        and min(n["old_kept_16"][0], n["old_kept_end"][0]) >= 0.75,
        "L2_the_old_rule_waits": n["new_0"][0] <= 0.30,
        "L3_noticed_within_16_visits": n["new_16"][0] >= 0.70,
        "L4_exceptions_cost_little": boot(odd["new_16"] - calm["new_16"])[1] > -0.10,
        "L5_the_other_scenes_stay": boot(odd["others_16"] - odd["others_0"])[1] > -0.05,
        "L6_noticed_in_the_end": n["new_end"][0] >= 0.70,
    }


def keep(gap: list[float]) -> str:
    """Which of the two forms, by ``right`` of voice minus plain."""
    if gap[1] > 0:
        return "voice"
    if gap[2] < 0:
        return "plain"
    return "plain, the simpler of two alike" if max(-gap[1], gap[2]) < SAME else "undecided"


def numbers(t: dict[str, Table]) -> dict[str, object]:
    n: dict[str, object] = {}
    for part, arms in t.items():
        for arm, q in arms.items():
            n.update({f"{part}_{arm}_{k}": boot(q[k]) for k in SHOWN})
        gap = {k: boot(arms["voice"][k] - arms["plain"][k]) for k in SHOWN}
        n.update({f"{part}_{k}_voice-plain": v for k, v in gap.items()})
    for arm in t["odd"]:
        for k in SHOWN:
            n[f"{k}_{arm}_odd-calm"] = boot(t["odd"][arm][k] - t["calm"][arm][k])
        n[f"others_{arm}_16-0"] = boot(t["odd"][arm]["others_16"] - t["odd"][arm]["others_0"])
    return {**n, "wirings": len(t["odd"]["voice"]["right"])}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: {x: table(a.results / f"exp10_{x}_{b}") for x in PLANS} for b in ("a", "b")}
    sets["both"] = {x: joined(sets["a"][x], sets["b"][x]) for x in PLANS}
    got: dict[str, object] = {}
    for arm in ("voice", "plain"):
        blocks = {b: lines(t, arm) for b, t in sets.items()}
        final = {k: blocks["both"][k] if k[:2] in POOLED else blocks["a"][k] and blocks["b"][k]
                 for k in blocks["both"]}  # fmt: skip
        got[arm] = {"noticed": all(v for k, v in final.items() if k[:2] in MAIN),
                    "final": final, "blocks": blocks}  # fmt: skip
    nums = {b: numbers(t) for b, t in sets.items()}
    got["L7_keep"] = keep(nums["both"]["odd_right_voice-plain"])  # type: ignore[arg-type]
    got["numbers"] = nums
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
