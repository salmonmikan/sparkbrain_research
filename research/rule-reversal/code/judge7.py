"""The pass lines of notes/exp7_plan_20261230.md, applied to the raw rows.

python research/rule-reversal/code/judge7.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import judge2
from exp7 import quantities
from judge2 import HERE, Table, table
from judge4 import joined
from run import boot

judge2.quantities = quantities  # type: ignore[assignment]
PARTS = ("alike", "changed")
POOLED = ("H3", "H4", "H5", "H6", "H7", "H8")  # judged on both sets of wirings together
MAIN = ("H1", "H2", "H3", "H4", "H5")
SHOWN = ("back_first", "back0_first", "back1_first", "back_heard", "back_kept", "back_turned",
         "mixed_first", "mixed_kept", "sparks_kept", "misheard", "wrong_at", "doubted", "max_hz",
         "cue3", "cue6")  # fmt: skip
PAIRS = (("voice", "plain"), ("voice", "doubt"), ("voice", "weigh"), ("voice", "soon"),
         ("soon", "weigh"), ("soon", "plain"), ("weigh", "plain"), ("doubt", "plain"))  # fmt: skip
AFTER = (("4", "84"), ("8", "88"), ("16", "96"), ("32", "112"), ("80", "end"))  # visits


def lines(alike: Table, changed: Table) -> tuple[dict[str, bool], dict[str, object]]:
    n: dict[str, list[float]] = {}
    for arm, q in alike.items():
        n.update({f"{arm}_{k}": boot(q[k]) for k in SHOWN})
    for one, other in PAIRS:
        for k in ("back_first", "back_turned", "mixed_first", "back_heard", "wrong_at"):
            n[f"{k}_{one}-{other}"] = boot(alike[one][k] - alike[other][k])
    new = {arm: {v: 1 - q[f"first_{at}"] for v, at in AFTER} for arm, q in changed.items()}
    for v, _ in AFTER:  # the lives' own rule is the old one here
        n.update({f"new_first_{arm}_{v}": boot(new[arm][v]) for arm in new})
        for other in ("plain", "doubt", "weigh", "soon", "twice"):
            n[f"new_first_{v}_voice-{other}"] = boot(new["voice"][v] - new[other][v])
    got = {
        "H1_all_kept": n["voice_sparks_kept"][0] >= 0.90
        and min(n[f"voice_{k}_kept"][0] for k in ("mixed", "back")) >= 0.75,
        "H2_a_real_change_is_taken_in": n["new_first_voice_16"][0] >= 0.70,
        "H3_sooner_than_before": n["new_first_16_voice-weigh"][1] > 0
        and n["new_first_16_voice-doubt"][1] > 0,
        "H4_still_better_than_without": n["back_first_voice-plain"][1] > 0,
        "H5_no_worse_than_weigh": n["back_first_voice-weigh"][1] > -0.05,
        "H6_no_worse_than_two_misses": n["back_first_voice-doubt"][1] > -0.05,
        "H7_no_worse_when_mixed": n["mixed_first_voice-plain"][1] > -0.05,
        "H8_hearing_pays_after_8_visits": n["new_first_8_voice-soon"][1] > 0,
    }
    return got, {**n, "wirings": len(alike["voice"]["back_first"])}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: [table(a.results / f"exp7_{part}_{b}") for part in PARTS] for b in ("a", "b")}
    sets["both"] = [joined(x, y) for x, y in zip(sets["a"], sets["b"], strict=True)]
    judged = {b: lines(*t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["both"][k] if k[:2] in POOLED else blocks["a"][k] and blocks["b"][k]
             for k in blocks["both"]}  # fmt: skip
    yes = all(v for k, v in final.items() if k[:2] in MAIN)
    got = {"sooner_and_as_steady": yes, "final": final, "blocks": blocks,
           "numbers": {b: n for b, (_, n) in judged.items()}}  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
