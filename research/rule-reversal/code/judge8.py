"""The pass lines of notes/exp8_plan_20261230.md, applied to the raw rows.

python research/rule-reversal/code/judge8.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import judge2
from exp8 import FOUR, PLANS, quantities
from judge2 import HERE, Table, table
from judge4 import joined
from judge7 import AFTER
from run import boot

judge2.quantities = quantities  # type: ignore[assignment]
POOLED = ("J4", "J5", "J6", "J7", "J8")  # judged on both sets of wirings together
MAIN = ("J1", "J2", "J3", "J4", "J5")
SHOWN = ("back_first", "back_heard", "back_kept", "mixed_first", "mixed_kept", "sparks_kept",
         "misheard", "wrong_at", "doubted", "max_hz")  # fmt: skip


def lines(t: dict[str, Table]) -> tuple[dict[str, bool], dict[str, object]]:
    n: dict[str, list[float]] = {}
    calm, odd = t["alike0"], t["alike20"]
    for part in ("alike0", "alike20"):
        for arm in FOUR:
            n.update({f"{part}_{arm}_{k}": boot(t[part][arm][k]) for k in SHOWN})
        for k in ("back_first", "mixed_first"):
            for other in ("plain", "doubt", "weigh"):
                gap = t[part]["voice"][k] - t[part][other][k]
                n[f"{part}_{k}_voice-{other}"] = boot(gap)
    for k in ("back_first", "mixed_first"):
        n.update({f"{k}_{arm}_20-0": boot(odd[arm][k] - calm[arm][k]) for arm in FOUR})
    for part in ("changed0", "changed10", "changed20"):
        new = {arm: {v: 1 - q[f"first_{at}"] for v, at in AFTER} for arm, q in t[part].items()}
        for arm, q in t[part].items():
            n[f"{part}_old_first_{arm}"] = boot(q["first_80"])  # just before the change
            n.update({f"{part}_new_first_{arm}_{v}": boot(new[arm][v]) for v, _ in AFTER})
            if arm != "voice":
                n.update({f"{part}_new_first_{v}_voice-{arm}": boot(new["voice"][v] - new[arm][v])
                          for v, _ in AFTER})  # fmt: skip
    got = {
        "J1_all_kept": n["alike20_voice_sparks_kept"][0] >= 0.90
        and min(n[f"alike20_voice_{k}_kept"][0] for k in ("mixed", "back")) >= 0.75,
        "J2_the_rule_comes_first": min(
            n["alike20_voice_mixed_first"][0], n["changed20_old_first_voice"][0]) >= 0.70,
        "J3_a_real_change_is_taken_in": n["changed20_new_first_voice_16"][0] >= 0.70,
        "J4_exceptions_cost_little": n["mixed_first_voice_20-0"][1] > -0.10,
        "J5_no_worse_than_plain": n["alike20_mixed_first_voice-plain"][1] > -0.05
        and n["alike20_back_first_voice-plain"][1] > -0.05,
        "J6_better_than_adding_up": n["alike20_mixed_first_voice-weigh"][1] > 0,
        "J7_sooner_than_the_doubters": min(
            n[f"changed20_new_first_16_voice-{o}"][1] for o in ("doubt", "weigh")) > 0,
        "J8_back_after_a_while": n["alike20_voice_back_first"][0] >= 0.70,
    }  # fmt: skip
    return got, {**n, "wirings_alike": len(odd["voice"]["back_first"]),
                 "wirings_changed": len(t["changed20"]["voice"]["first_80"])}  # fmt: skip


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: {x: table(a.results / f"exp8_{x}_{b}") for x in PLANS} for b in ("a", "b")}
    sets["both"] = {x: joined(sets["a"][x], sets["b"][x]) for x in PLANS}
    judged = {b: lines(t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["both"][k] if k[:2] in POOLED else blocks["a"][k] and blocks["b"][k]
             for k in blocks["both"]}  # fmt: skip
    yes = all(v for k, v in final.items() if k[:2] in MAIN)
    got = {"tells_them_apart": yes, "final": final, "blocks": blocks,
           "numbers": {b: n for b, (_, n) in judged.items()}}  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
