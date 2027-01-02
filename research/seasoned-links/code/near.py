"""Experiment 2: two memories whose middles are only alike, in a field that has lived for 24 h.

    python research/seasoned-links/code/near.py --out DIR [--first 18600] [--need 64] [--jobs 4]
    python research/seasoned-links/code/near.py --out DIR --across RUN     # lay the lines on RUN

Field, day, chains and reading as in day.py. Memory 1 is A_i -> M_i, memory 2 starts at M_i',
which shares two of its three places with M_i and at most one with any other middle (clear.py).
"loose": the units born while the chains are taught answer to two of their three places; before
and after the teaching the field is that of day.py. Words and lines: ../notes/exp2_plan_20270102.md.

  alike     loose                                               (at 24 h)
  strict    the same lesson, but the units need all three places
  back      loose, memory 2 turned round
  unlike    loose, memory 2 starts at a middle that shares at most one place with any M
  same      loose, memory 2 starts at M_i itself
  same_strict  the same, but the units need all three places
  alike_18  loose, at 18 h;  late: the same copy read at 24 h
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import clear  # first: it puts the integration code on the path
import day
import links
import loose

# isort: split
import both
import noise
import numpy as np
import used
import whole

FIRST, NEED, EARLY, DAY = 18600, 64, 18, 24
LINES = ("links", "by_loose", "by_direction", "by_likeness", "lasts", "same_unharmed",
         "old_unharmed")  # fmt: skip
LEVEL = 1 - 0.05 / len(LINES)
HARM = 0.8  # so much must be left of what there is without the loose units


def taught(life: Any, seed: int, parts: list[Any], tag: int, loosely: bool) -> Any:
    """A copy that was taught; what is born in it later is as before."""
    x = loose.loosen(life) if loosely else used.twin(life)
    links.teach(x, seed, parts, tag)
    x.birth = replace(x.birth, reach=life.birth.reach)
    return x


def wiring(topology: int) -> dict[str, Any]:
    found = both.usable(topology)
    if found is None:
        return {"topology": topology, "usable": False}
    seed = 2 * topology
    u = whole.Whole(seed, topology, whole.LASTING, *found, True)
    life = used.born(seed, topology, whole.LASTING, DAY + 1)
    life.run(used.order.TRAIN_SETTLE_MS)

    def goes_on(x: Any, hours: int) -> Any:
        for _ in range(hours):
            u.lives(x, 6)
            used.trim(x)
        return x

    def look(x: Any, c: dict[str, Any]) -> dict[str, Any]:
        return day.look(x, c, seed) | {"old": u.brings(x, 0)["old"]}

    out: dict[str, Any] = {}
    goes_on(life, EARLY)
    c = clear.chains(1000 * EARLY + seed)
    x = taught(life, seed, [(c["A"], c["M"]), (c["like"], c["B"])], EARLY, True)
    out["alike_18"] = look(x, c)
    out["late"] = look(goes_on(x, DAY - EARLY), c)
    goes_on(life, DAY - EARLY)
    c = clear.chains(1000 * DAY + seed)
    out["before"] = look(life, c)
    one = (c["A"], c["M"])
    for arm, second, loosely in (
        ("alike", (c["like"], c["B"]), True), ("strict", (c["like"], c["B"]), False),
        ("back", (c["B"], c["like"]), True), ("unlike", (c["C"], c["B"]), True),
        ("same", (c["M"], c["B"]), True), ("same_strict", (c["M"], c["B"]), False),
    ):  # fmt: skip
        out[arm] = look(taught(life, seed, [one, second], DAY, loosely), c)
    return {"topology": topology, "usable": True} | out


def verdict(rows: list[dict[str, Any]]) -> dict[str, Any]:
    now = day.lead(rows, "alike")
    old = {arm: np.array([r[arm]["old"] for r in rows]) for arm in ("same", "same_strict")}
    values = {  # each above 0: met
        "links": now,
        "by_loose": now - day.lead(rows, "strict"),
        "by_direction": now - day.lead(rows, "back"),
        "by_likeness": now - day.lead(rows, "unlike"),
        "lasts": day.lead(rows, "late") - day.lead(rows, "alike_18") / 2,
        "same_unharmed": day.lead(rows, "same") - HARM * day.lead(rows, "same_strict"),
        "old_unharmed": old["same"] - HARM * old["same_strict"],
    }
    out: dict[str, Any] = {k: both.amount.interval(values[k], LEVEL) for k in LINES}
    for arm in (k for k, v in rows[0].items() if isinstance(v, dict) and "as_is" in v):
        out[f"sparks_{arm}"] = round(float(np.mean([r[arm]["sparks"] for r in rows])), 1)
        out[f"old_{arm}"] = round(float(np.mean([r[arm]["old"] for r in rows])), 4)
        for read in day.READS:
            for what in "MB":
                k = f"{what}_{arm}_{read}"
                out[f"lead_{k}"] = both.amount.interval(day.lead(rows, arm, what, read), LEVEL)
                own, other = np.mean([r[arm][read][what] for r in rows], 0)
                out[f"own_{k}"], out[f"other_{k}"] = round(float(own), 4), round(float(other), 4)
    out["short"] = {k: int((v <= 0).sum()) for k, v in values.items()}
    out["with_all"] = int(np.all([v > 0 for v in values.values()], 0).sum())
    said = {k: True if out[k][1] > 0 else False if out[k][2] < 0 else None for k in LINES}
    return {"wirings": len(rows), "verdict": said} | out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--first", type=int, default=FIRST)
    p.add_argument("--need", type=int, default=NEED)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--across", type=Path, help="lay the lines on the wirings under this one")
    a = p.parse_args()
    both.births.kicks = noise.kicks
    if not a.across:
        both.live_all(a.out, a.first, a.need, a.jobs, wiring, ())
        return
    rows = both.cut(both.read(a.across), a.first, a.need)
    good = [r for r in rows if r["usable"]]
    day.counted(good)
    summary: dict[str, Any] = {"run": len(rows), "usable": len(good)}
    if len(good) >= a.need:  # the plan: fewer, no verdict
        summary |= verdict(good)
    name = both.order.exp1.shown
    a.out.mkdir(parents=True, exist_ok=True)
    both.order.record(a.out, summary, {
        "theme": "seasoned-links",
        "command": f"python research/seasoned-links/code/near.py --out {name(a.out)} "
                   f"--first {a.first} --need {a.need} --across {name(a.across)}",
        "seeds": [2 * r["topology"] for r in good],
        "config": {"level": LEVEL, "rounds": links.ROUNDS, "tries": links.TRIES, "harm": HARM,
                   "reach": loose.LOOSE, "enough": day.ENOUGH,
                   "wirings": [r["topology"] for r in good]},
        "raw": [f"{name(a.across)}/topology{r['topology']}/life.json" for r in rows],
    })  # fmt: skip
    (a.out / "judged.json").write_text(json.dumps(summary.get("verdict", {}), indent=1) + "\n")
    print(json.dumps({k: [summary["verdict"][k], summary[k]] for k in LINES}, indent=1))
    print("short", summary["short"], "with all", summary["with_all"])


if __name__ == "__main__":
    main()
