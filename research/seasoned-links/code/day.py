"""Experiment 1: do two memories taught apart still link in a field that has lived for 24 h?

    python research/seasoned-links/code/day.py --out DIR [--first 18500] [--need 32] [--jobs 4]
    python research/seasoned-links/code/day.py --out DIR --across RUN     # lay the lines on RUN

The field and its day are those of research/integration, experiment 7 ("lasting"). Three chains
at once: A_i -> M_i (memory 1), M_i -> B_i (memory 2), taught to copies; A and then B is never
shown. Then only A_i is touched, on frozen copies. "lead": how much oftener B_i comes on than
B_j. Words and lines: ../notes/exp1_plan_20270102.md.

  turns     memory 1 and memory 2, a round of each in turn        (at 0, 18 and 24 h)
  back      the same, memory 2 turned round                       (at 24 h)
  one       memory 1 only                                         (at 24 h)
  three     a third memory B_i -> C_i as well; does C_i come?     (at 24 h)
  three_back  the same, memory 3 turned round                     (at 24 h)
  alike     one of the three places of M_i is another in memory 2 (at 24 h)
  late      turns at 18 h, read at 24 h
  far       memory 1 at 18 h, memory 2 at 24 h
  far_back  the same, memory 2 turned round
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import links  # first: it puts the integration code on the path

# isort: split
import both
import noise
import numpy as np
import used
import whole

FIRST, NEED, EARLY, DAY = 18500, 32, 18, 24
LINES = ("links", "by_direction", "through_middle", "far", "lasts", "three")
LEVEL = 1 - 0.05 / len(LINES)
READS = ("as_is", "bare", "cut")
ENOUGH = 2  # of a memory's three places: it has come on


def came(life: Any, c: dict[str, Any], seed: int, mute: Any = None) -> dict[str, list[str]]:
    """In which tries the places of M_j, B_j, C_j were on after A_i, each at its own time: for
    every i, and in it every j, a word with a 1 or a 0 for each try."""
    on = links.hits(life, c["A"], seed, mute, each=True) > 0  # cue, step, place, try
    return {
        what: ["".join(str(int(n >= ENOUGH)) for n in on[i, s, list(r)].sum(0))
               for i in range(3) for r in c[what]]
        for s, what in enumerate("MBC")
    }  # fmt: skip


def shares(tries: dict[str, list[str]]) -> dict[str, list[float]]:
    """The share of tries in which the own places came on, and the same for the others'."""
    out = {}
    for what, words in tries.items():
        m = np.array([w.count("1") / len(w) for w in words]).reshape(3, 3)
        out[what] = [round(float(v), 4) for v in (np.trace(m) / 3, (m.sum() - np.trace(m)) / 6)]
    return out


def look(life: Any, c: dict[str, Any], seed: int) -> dict[str, Any]:
    out: dict[str, Any] = {"sparks": len(life.at), "tries": {}}
    for read, x, mute in zip(READS, (life, used.bare(life), life), (None, None, c["M"]),
                             strict=True):  # fmt: skip
        out["tries"][read] = came(x, c, seed, mute)
        out[read] = shares(out["tries"][read])
    return out


def wiring(topology: int) -> dict[str, Any]:
    found = both.usable(topology)
    if found is None:
        return {"topology": topology, "usable": False}
    seed = 2 * topology
    u = whole.Whole(seed, topology, whole.LASTING, *found, True)
    life = used.born(seed, topology, whole.LASTING, DAY + 1)
    life.run(used.order.TRAIN_SETTLE_MS)
    out: dict[str, Any] = {}

    def lesson(at: int) -> tuple[dict[str, Any], dict[str, list[Any]]]:
        c = links.chains(1000 * at + seed)
        one, two, three = (c["A"], c["M"]), (c["M"], c["B"]), (c["B"], c["C"])
        return c, {
            "turns": [one, two], "back": [one, two[::-1]], "one": [one],
            "three": [one, two, three], "three_back": [one, two, three[::-1]],
            "alike": [one, (c["like"], c["B"])], "two": [two], "two_back": [two[::-1]],
        }  # fmt: skip

    def taught(x: Any, parts: list[Any], tag: int) -> Any:
        x = used.twin(x)
        links.teach(x, seed, parts, tag)
        return x

    def goes_on(x: Any) -> Any:
        for _ in range(DAY - EARLY):
            u.lives(x, 6)
            used.trim(x)
        return x

    c, parts = lesson(0)
    out["before_0"] = look(life, c, seed)
    out["turns_0"] = look(taught(life, parts["turns"], 0), c, seed)
    for _ in range(EARLY):
        u.lives(life, 6)
        used.trim(life)
    c, parts = lesson(EARLY)
    x = taught(life, parts["turns"], EARLY)
    out["turns_18"] = look(x, c, seed)
    out["late"] = look(goes_on(x), c, seed)
    x = goes_on(taught(life, parts["one"], EARLY))
    for arm, second in (("far", "two"), ("far_back", "two_back")):
        out[arm] = look(taught(x, parts[second], DAY), c, seed)
    goes_on(life)
    out["field"] = used.field(life)
    c, parts = lesson(DAY)
    out["before_24"] = look(life, c, seed)
    for arm in ("turns", "back", "one", "three", "three_back", "alike"):
        out[f"{arm}_24"] = look(taught(life, parts[arm], DAY), c, seed)
    return {"topology": topology, "usable": True} | out


def lead(rows: list[dict[str, Any]], arm: str, what: str = "B", read: str = "as_is") -> np.ndarray:
    return np.array([r[arm][read][what][0] - r[arm][read][what][1] for r in rows])


def counted(rows: list[dict[str, Any]]) -> None:
    """Every share of every wiring, counted again from its single tries."""
    for r in rows:
        for arm, v in r.items():
            if isinstance(v, dict) and "tries" in v:
                if any(shares(v["tries"][read]) != v[read] for read in READS):
                    raise SystemExit(f"{r['topology']} {arm}: the shares don't match the tries")


def verdict(rows: list[dict[str, Any]]) -> dict[str, Any]:
    now, young = lead(rows, "turns_24"), lead(rows, "turns_0")
    values = {  # each above 0: met
        "links": now - young / 2,
        "by_direction": now - lead(rows, "back_24"),
        "through_middle": now - lead(rows, "turns_24", read="cut"),
        "far": lead(rows, "far") - lead(rows, "far_back") - now / 2,
        "lasts": lead(rows, "late") - lead(rows, "turns_18") / 2,
        "three": lead(rows, "three_24", "C") - lead(rows, "three_back_24", "C"),
    }
    out: dict[str, Any] = {k: both.amount.interval(values[k], LEVEL) for k in LINES}
    arms = [k for k, v in rows[0].items() if isinstance(v, dict) and "as_is" in v]
    for arm in arms:
        out[f"sparks_{arm}"] = round(float(np.mean([r[arm]["sparks"] for r in rows])), 1)
        for read in READS:
            for what in "MBC":
                k = f"{what}_{arm}_{read}"
                out[f"lead_{k}"] = both.amount.interval(lead(rows, arm, what, read), LEVEL)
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
    counted(good)
    summary: dict[str, Any] = {"run": len(rows), "usable": len(good)}
    if len(good) >= a.need:  # the plan: fewer, no verdict
        summary |= verdict(good)
    name = both.order.exp1.shown
    a.out.mkdir(parents=True, exist_ok=True)
    both.order.record(a.out, summary, {
        "theme": "seasoned-links",
        "command": f"python research/seasoned-links/code/day.py --out {name(a.out)} "
                   f"--first {a.first} --need {a.need} --across {name(a.across)}",
        "seeds": [2 * r["topology"] for r in good],
        "config": {"level": LEVEL, "rounds": links.ROUNDS, "tries": links.TRIES,
                   "enough": ENOUGH, "wirings": [r["topology"] for r in good]},
        "raw": [f"{name(a.across)}/topology{r['topology']}/life.json" for r in rows],
    })  # fmt: skip
    (a.out / "judged.json").write_text(json.dumps(summary.get("verdict", {}), indent=1) + "\n")
    print(json.dumps({k: [summary["verdict"][k], summary[k]] for k in LINES}, indent=1))
    print("short", summary["short"], "with all", summary["with_all"])


if __name__ == "__main__":
    main()
