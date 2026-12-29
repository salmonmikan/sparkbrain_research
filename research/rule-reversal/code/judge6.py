"""The pass lines of notes/exp6_plan_20261229.md, applied to the raw rows.

python research/rule-reversal/code/judge6.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import judge2
import numpy as np
from exp6 import quantities
from judge2 import HERE, Table, table
from judge4 import joined
from run import boot

judge2.quantities = quantities  # type: ignore[assignment]
PARTS = ("alike", "changed")
POOLED = ("G3", "G4", "G5", "G6", "G7", "G8")  # judged on both sets of wirings together
MAIN = ("G1", "G2", "G3")
SHOWN = ("back_first", "back0_first", "back1_first", "back_heard", "back_kept", "back_turned",
         "mixed_first", "mixed_kept", "sparks_kept", "misheard", "wrong_at", "doubted", "max_hz",
         *(f"cue{k}" for k in range(2, 7)))  # fmt: skip
PAIRS = (("weigh", "plain"), ("weigh", "doubt"), ("doubt", "plain"), ("listens", "weigh"),
         ("listens", "plain"), ("told", "listens"), ("told", "weigh"))  # fmt: skip
AFTER = (("4", "84"), ("8", "88"), ("16", "96"), ("32", "112"), ("80", "end"))  # visits


def lines(alike: Table, changed: Table) -> tuple[dict[str, bool], dict[str, object]]:
    n: dict[str, list[float]] = {}
    for arm, q in alike.items():
        n.update({f"{arm}_{k}": boot(q[k]) for k in SHOWN})
    for one, other in PAIRS:
        for k in ("back_first", "back_turned", "mixed_first", "back_heard", "wrong_at"):
            n[f"{k}_{one}-{other}"] = boot(alike[one][k] - alike[other][k])
    # only wirings that begin a visit in the wrong scene in both arms
    a, b = alike["weigh"], alike["doubt"]
    often = np.minimum(a["began_wrong"], b["began_wrong"]) > 0
    n["cue3_weigh-doubt"] = boot((a["cue3"] - b["cue3"])[often])
    n["cue3_weigh_often"] = boot(a["cue3"][often])
    for arm, q in changed.items():  # the lives' own rule is the old one here
        n.update({f"new_first_{arm}_{v}": boot(1 - q[f"first_{at}"]) for v, at in AFTER})
    got = {
        "G1_all_kept": n["weigh_sparks_kept"][0] >= 0.90
        and min(n[f"weigh_{k}_kept"][0] for k in ("mixed", "back")) >= 0.75,
        "G2_right_scene_by_the_third_cue": n["cue3_weigh_often"][0] >= 0.80
        and n["cue3_weigh-doubt"][1] > 0,
        "G3_better_than_without": n["back_first_weigh-plain"][1] > 0,
        "G4_better_than_two_misses": n["back_first_weigh-doubt"][1] > 0,
        "G5_nothing_left_to_notice": n["back_first_listens-weigh"][2] < 0.10,
        "G6_hearing_is_what_is_left": n["back_first_told-listens"][1] > 0,
        "G7_no_worse_when_mixed": n["mixed_first_weigh-plain"][1] > -0.05,
        "G8_still_learns_a_real_change": n["new_first_weigh_80"][0] >= 0.70,
    }
    return got, {**n, "wirings": len(often), "began_wrong_in": int(often.sum())}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: [table(a.results / f"exp6_{part}_{b}") for part in PARTS] for b in ("a", "b")}
    for b in ("a", "b"):  # read again; what ``alike`` holds of this arm was read wrongly
        sets[b][0]["listens"] = table(a.results / f"exp6_listens_{b}")["listens"]
    sets["both"] = [joined(x, y) for x, y in zip(sets["a"], sets["b"], strict=True)]
    judged = {b: lines(*t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["both"][k] if k[:2] in POOLED else blocks["a"][k] and blocks["b"][k]
             for k in blocks["both"]}  # fmt: skip
    yes = all(v for k, v in final.items() if k[:2] in MAIN)
    got = {"adding_up_steadies_it": yes, "final": final, "blocks": blocks,
           "numbers": {b: n for b, (_, n) in judged.items()}}  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
