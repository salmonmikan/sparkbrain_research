"""The pass lines of notes/exp9_plan_20261231.md, applied to the raw rows.

python research/rule-reversal/code/judge9.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import judge2
from exp9 import PLANS, SEEN, quantities
from judge2 import HERE, Table, table
from judge4 import joined
from run import boot

judge2.quantities = quantities  # type: ignore[assignment]
POOLED = ("K4", "K5", "K6", "K7")  # judged on both sets of wirings together
MAIN = ("K1", "K2", "K3", "K4")
WHEN = (*map(str, SEEN), "end")
SHOWN = (*(f"{k}_{v}" for k in ("new", "old_kept", "others") for v in WHEN), "misheard",
         "back_wrong", "doubted", "alive", "max_hz")  # fmt: skip


def lines(t: dict[str, Table]) -> tuple[dict[str, bool], dict[str, object]]:
    n: dict[str, list[float]] = {}
    for part, arms in t.items():
        for arm, q in arms.items():
            n.update({f"{part}_{arm}_{k}": boot(q[k]) for k in SHOWN})
            for v in WHEN:
                if arm != "voice":
                    gap = arms["voice"][f"new_{v}"] - q[f"new_{v}"]
                    n[f"{part}_new_{v}_voice-{arm}"] = boot(gap)
    away, here = t["away"], t["here"]
    for arm in here:
        n.update({f"new_{v}_{arm}_away-here": boot(away[arm][f"new_{v}"] - here[arm][f"new_{v}"])
                  for v in WHEN})  # fmt: skip
        cost = away[arm]["others_8"] - away[arm]["others_0"]
        n[f"others_{arm}_8-0"] = boot(cost)
    v = "away_voice_"
    got = {
        "K1_nothing_lost": n[v + "others_8"][0] >= 0.70
        and min(n[v + "old_kept_8"][0], n[v + "old_kept_end"][0]) >= 0.75,
        "K2_the_old_rule_waits": n[v + "new_0"][0] <= 0.30,
        "K3_noticed_within_8_visits": n[v + "new_8"][0] >= 0.70,
        "K4_being_away_costs_little": n["new_8_voice_away-here"][1] > -0.10,
        "K5_no_slower_than_plain": n["away_new_8_voice-plain"][1] > -0.05,
        "K6_sooner_than_adding_up": n["away_new_8_voice-weigh"][1] > 0,
        "K7_the_other_scenes_stay": n["others_voice_8-0"][1] > -0.05,
        "K8_noticed_in_the_end": n[v + "new_end"][0] >= 0.70,
    }
    return got, {**n, "wirings": len(away["voice"]["new_8"])}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: {x: table(a.results / f"exp9_{x}_{b}") for x in PLANS} for b in ("a", "b")}
    sets["both"] = {x: joined(sets["a"][x], sets["b"][x]) for x in PLANS}
    judged = {b: lines(t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["both"][k] if k[:2] in POOLED else blocks["a"][k] and blocks["b"][k]
             for k in blocks["both"]}  # fmt: skip
    yes = all(v for k, v in final.items() if k[:2] in MAIN)
    got = {"noticed_on_return": yes, "final": final, "blocks": blocks,
           "numbers": {b: n for b, (_, n) in judged.items()}}  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
