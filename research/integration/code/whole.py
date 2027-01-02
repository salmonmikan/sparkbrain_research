"""Experiment 7: a whole day. New things come every hour, except from 12 to 18 h, when nothing
comes at all.

    python research/integration/code/whole.py --out DIR [--first 13201] [--need 48] [--jobs 4]
    python research/integration/code/whole.py --out DIR --beside [--need 12]
    python research/integration/code/whole.py --out DIR --across RUN --others RUN

The first lives the form that is asked about, the second the forms it is set beside (on the
first of the same wirings), and the third lays the lines on both. A fourth, --rerun TOPOLOGY...,
lives some wirings again. Words and lines: research/day-long-plan/notes/measures_20261231.md;
forms and what is made of them: ../notes/exp7_plan_20270101.md.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterator
from dataclasses import asdict, dataclass, replace
from functools import partial
from pathlib import Path
from typing import Any

import both
import days
import meek
import noise
import numpy as np
import used

order = both.order
FIRST, NEED, FEW, LEVEL = 13201, 48, 12, 0.9875
HOUR, SETTLE = used.HOUR, order.TRAIN_SETTLE_MS
DAY, SILENT = 24, (12, 18)
SHORT_MS, SHORT_CYCLES = 10_000, 2  # what comes only once
KINDS = ("order", "cont")
MORE = 1.10  # so much more at 18-24 h than at 6-12 h, and the field is filling up


@dataclass(frozen=True)
class Look:
    """What is read of a form: ``hours`` learning and the changed rule; ``hour`` and ``six``
    when something is taught that is read one hour, or six hours, later; ``once``: and beside
    the latter something that came only once."""

    hours: tuple[int, ...] = (1, 2, 6, 12, 24)
    hour: tuple[int, ...] = (1, 5, 11, 23)
    six: tuple[int, ...] = (6, 12, 18)
    once: bool = True


LASTING = replace(meek.ARMS["meek"], lives_h=8, arm=replace(meek.ARMS["meek"].arm, fire=False))
MAIN = {"lasting": (LASTING, Look())}
BESIDE = {
    "meek": (meek.ARMS["meek"], Look(once=False)),  # the form of experiment 6
    "brief": (replace(LASTING, lives_h=0), Look(once=False)),  # right or not, it fades alike
    "stays": (replace(LASTING, lives_h=8000), Look(hours=(), hour=(), six=(18,))),  # for good
    # without the two switches of the runtime's PR #373
    "off": (
        replace(LASTING, arm=replace(LASTING.arm, counted=0.0), grows=False),
        Look(hours=(24,), hour=(23,), six=(18,), once=False),
    ),
}


class Whole(days.Days):
    """As Days, but nothing comes from 12 to 18 h."""

    def __init__(self, *a: Any, **k: Any):
        super().__init__(*a, **k)
        more = range(len(self.sets) - 3, DAY + 2)
        self.sets += [used.turn.stimuli(1_000_000 * (10 + h) + self.seed) for h in more]

    def lives(self, life: Any, blocks: int) -> None:
        for _ in range(blocks):
            if SILENT[0] <= (life.g.t - SETTLE) // HOUR < SILENT[1]:
                life.run(used.BLOCK_MS)
            else:
                self.everyday(life, 1)

    def once(self, life: Any, way: str, which: int) -> None:
        """A tenth of an order, and a set of cues for ten seconds."""
        for _ in range(SHORT_CYCLES):
            for k, p in enumerate(way):
                places = tuple(order.PLACES[p])
                life.touch(self.comes(life, places) if k == 0 else places, "order")
                life.run(used.STEP if k < 2 else used.NEXT)
        life.run(order.REST_MS)
        self.rounds(life, which, False, 10**6, SHORT_MS, 98)


def arm_life(u: Whole, look: Look) -> dict[str, Any]:
    """What was read of one form of one life."""
    life = used.born(u.seed, u.topology, u.form, DAY + 1)
    life.run(SETTLE)
    out: dict[str, Any] = {}

    def lesson(at: str, turn: int, teach: Any) -> list[tuple[Any, str, int]]:
        """As in gate.py: taught to copies, once for each way of the order."""
        taught = []
        for i, way in enumerate(used.WAYS):
            which = 1 + (i + turn) % 2
            x = used.twin(life)
            if teach == u.teach:
                out[f"before_{at}_{way}"] = u.brings(x, which)
            teach(x, way, which)
            out[f"{at}_{way}"] = u.look(x, which)
            taught.append((x, way, which))
        return taught

    def later(taught: Any, at: str, hours: int) -> None:
        for x, way, which in taught:
            x = used.twin(x)
            for _ in range(hours):
                u.lives(x, 6)
                used.trim(x)
            out[f"{at}_{way}"] = u.look(x, which)

    lesson("young", 0, u.teach)
    count = []  # links that appeared in the field, born units: after each hour
    for h in range(1, DAY + 1):
        u.lives(life, 6)
        used.trim(life)
        count.append([len(life.g.learned()[1]), len(life.at)])
        if h in (1, 2, 6, 12, 18, 24):
            out[f"field_{h}"] = used.field(life)
            out[f"everyday_{h}"] = u.brings(life, 0)
        if h in (*look.hours, *look.hour, *look.six):
            taught = lesson(f"taught_{h}", h, u.teach)
            if h in look.hour:
                later(taught, f"hour_{h}", 1)
            if h in look.six:
                later(taught, f"six_{h}", 6)
                if look.once:
                    later(lesson(f"once_{h}", h, u.once), f"oncesix_{h}", 6)
        if h in look.hours:
            turned = used.twin(life)
            u.everyday(turned, 1, new=True)
            out[f"changed_{h}"] = u.brings(turned, 0)
            u.everyday(turned, 1)
            out[f"back_{h}"] = u.brings(turned, 0)
    out["count"] = count
    return out


def wiring(
    topology: int, arms: dict[str, tuple[used.Form, Look]], days: Any = Whole
) -> dict[str, Any]:
    found = both.usable(topology)
    if found is None:
        return {"topology": topology, "usable": False}
    lives = {
        a: arm_life(days(2 * topology, topology, f, *found, True), look)
        for a, (f, look) in arms.items()
    }
    return {"topology": topology, "usable": True, "lives": lives} | summarise(lives, arms)


def by_sparks(x: dict[str, float], rest: str) -> float:
    return x[rest] - x[f"bare_{rest}"]


def values(seen: dict[str, Any], look: Look) -> dict[str, float]:
    """The values that the lines are laid on, above 0 meaning that it is met."""
    v: dict[str, float] = {}

    def two(at: str, part: bool = False) -> None:
        x, y = (seen[f"{at}_{way}"] for way in used.WAYS)
        if part:  # read with one place of the touch missing, see wobble.py
            x, y, at = x["part"], y["part"], f"part_{at}"
        lead = [s["runs_on"][0] - s["runs_on"][1] for s in (x, y)]
        v[f"order_{at}"] = (lead[0] - lead[1]) / 2
        v[f"cont_{at}"] = (by_sparks(x, "old") + by_sparks(y, "old")) / 2

    for at in (k[:-4] for k in seen if k.endswith("_LMR") and not k.startswith("before")):
        two(at)
        if "part" in seen[f"{at}_LMR"]:
            two(at, True)
    for k in KINDS:
        young = v[f"{k}_young"] / 2
        for h in look.hours:
            v[f"learn_{k}_{h}"] = v[f"{k}_taught_{h}"] - young
            # not taught: the order is the same for both ways, so 0 is left of it
            before = [by_sparks(seen[f"before_taught_{h}_{way}"], "old") for way in used.WAYS]
            v[f"untaught_{k}_{h}"] = float(np.mean(before)) * (k == "cont") - young
        for h in look.hour:
            v[f"memory1_{k}_{h + 1}"] = v[f"{k}_hour_{h}"] - v[f"{k}_taught_{h}"] / 2
        for h in look.six:
            v[f"memory6_{k}_{h + 6}"] = v[f"{k}_six_{h}"]
            if look.once:
                v[f"forget_{k}_{h + 6}"] = v[f"{k}_six_{h}"] / 2 - v[f"{k}_oncesix_{h}"]
    for h in look.hours:
        for k, at, sign in (("adapt", "changed", 1), ("adapt_back", "back", -1),
                            ("unchanged", "everyday", 1)):  # fmt: skip
            x = seen[f"{at}_{h}"]
            v[f"{k}_{h}"] = sign * (by_sparks(x, "new") - by_sparks(x, "old"))
    count = np.array(seen["count"], float)
    early, late = count[6:12].mean(0), count[18:24].mean(0)
    for i, k in enumerate(("links", "sparks")):
        v[f"ratio_{k}_24"] = float(late[i] / early[i]) if early[i] else 1.0
        v[f"steady_{k}_24"] = MORE - v[f"ratio_{k}_24"]
    for h in (1, 2, 6, 12, 18, 24):
        v |= {f"{k}_{h}": x for k, x in seen[f"field_{h}"].items()}
        x = seen[f"everyday_{h}"]
        v[f"cont_everyday_{h}"] = by_sparks(x, "old")
        if "part" in x:
            v[f"cont_part_everyday_{h}"] = by_sparks(x["part"], "old")
    return v


def summarise(lives: dict[str, Any], arms: dict[str, tuple[Any, Look]]) -> dict[str, float]:
    return {
        f"{k}_{a}": round(float(x), 4)
        for a, seen in lives.items()
        for k, x in values(seen, arms[a][1]).items()
    }


READ = {
    h: [
        *(f"learn_{k}_{h}" for k in KINDS if h != 18),
        *(f"memory1_{k}_{h}" for k in KINDS if h in (2, 6, 12, 24)),
        *(f"memory6_{k}_{h}" for k in KINDS if h >= 12),
        *(f"forget_{k}_{h}" for k in KINDS if h >= 12),
        *(f"steady_{k}_{h}" for k in ("links", "sparks") if h == 24),
        *(f"{k}_{h}" for k in ("adapt", "adapt_back") if h != 18),
    ]
    for h in (1, 2, 6, 12, 18, 24)
}


def word(x: list[float]) -> str:
    return "yes" if x[1] > 0 else "no" if x[2] < 0 else "undecided"


def unfit(line: str, main: dict[str, Any], others: dict[str, Any], name: str = "lasting") -> bool:
    """Whether what has to miss this line didn't, so that the line says nothing."""
    what, _, rest = line.partition("_")
    if what == "learn":
        return word(main[f"untaught_{rest}_{name}"]) != "no"
    if line.startswith("adapt_") and "back" not in line:
        return word(main[f"unchanged_{rest}_{name}"]) != "no"
    if what == "memory1":
        return word(others[f"{line}_brief"]) != "no"
    if what == "memory6":
        return word(others[f"{line}_brief"]) == "yes"
    if what == "forget":  # never forgetting is read at 24 h only
        x = others[f"{line.rsplit('_', 1)[0]}_24_stays"]
        return word(x) == "yes" or x[0] >= 0
    if line == "steady_sparks_24":
        return word(others[f"{line}_stays"]) != "no"
    return False


def intervals(rows: list[dict[str, Any]]) -> dict[str, Any]:
    keys = [k for k in rows[0] if k not in ("topology", "usable", "lives")]
    return {k: both.amount.interval(np.array([r[k] for r in rows]), LEVEL) for k in keys}


def verdict(
    rows: list[dict[str, Any]], beside: list[dict[str, Any]],
    name: str = "lasting", forms: Any = BESIDE,
) -> dict[str, Any]:  # fmt: skip
    """The lines on the form that is asked about, ``name``, and what it is set beside."""
    main, others = intervals(rows), intervals(beside)
    out: dict[str, Any] = {"wirings": len(rows), "beside": len(beside)} | main | others
    said: dict[str, Any] = {}
    for h, lines in READ.items():
        words = {k: "no use" if unfit(k, main, others, name) else word(main[f"{k}_{name}"])
                 for k in lines}  # fmt: skip
        calm = all(
            r[f"hz_low_{h}_{name}"] >= 1 and r[f"hz_high_{h}_{name}"] <= 20
            and r[f"fullest_{h}_{name}"] < 100 for r in rows
        )  # fmt: skip
        met = np.mean([all(r[f"{k}_{name}"] > 0 for k in lines) for r in rows])
        said[str(h)] = {
            "answer": "no" if "no" in words.values() else
            "yes" if calm and set(words.values()) == {"yes"} else "undecided",
            "lines": words, "calm": calm, "wirings_with_all": round(float(met), 3),
        }  # fmt: skip
    of = {r["topology"]: r for r in rows}
    for a in forms:
        for k in (x[: -len(a) - 1] for x in beside[0] if x.endswith(f"_{a}")):
            if f"{k}_{name}" in main:
                x = np.array([of[r["topology"]][f"{k}_{name}"] - r[f"{k}_{a}"] for r in beside])
                out[f"{k}_{name}_less_{a}"] = both.amount.interval(x, LEVEL)
    return out | {"verdict": said}


def good(rows: Any) -> Iterator[dict[str, Any]]:
    return (r for r in rows if r["usable"])


@dataclass(frozen=True)
class Setup:
    """What a day's program is about: the form asked about comes alone in ``main``."""

    file: str
    doc: str | None
    first: int
    main: dict[str, tuple[used.Form, Look]]
    beside: dict[str, tuple[used.Form, Look]]
    days: Any = Whole


def main(setup: Setup) -> None:
    (name,) = setup.main
    p = argparse.ArgumentParser(description=setup.doc)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--first", type=int, default=setup.first)
    p.add_argument("--need", type=int)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--beside", action="store_true", help="the forms it is set beside")
    p.add_argument("--across", type=Path, help="lay the lines on the wirings under this one")
    p.add_argument("--others", type=Path, help="with --across: where those of --beside are")
    p.add_argument("--rerun", type=int, nargs="+", help="live only these wirings")
    a = p.parse_args()
    arms = setup.beside if a.beside else setup.main
    need = a.need or (FEW if a.beside else NEED)
    both.births.kicks = noise.kicks
    one = partial(wiring, arms=arms, days=setup.days)
    if a.rerun:
        with both.Pool(a.jobs, both.keep_noise) as pool:
            for x in pool.imap_unordered(one, a.rerun):
                both.put(a.out / f"topology{x['topology']}" / "life.json", x)
        return
    if not a.across:
        both.live_all(a.out, a.first, need, a.jobs, one, ())
        return
    rows = both.cut(both.read(a.across), a.first, need)
    beside = both.cut(both.read(a.others), a.first, FEW)
    for some, forms in ((rows, setup.main), (beside, setup.beside)):
        if any(r | summarise(r["lives"], forms) != r for r in good(some)):
            raise SystemExit("a life.json does not match its lives")
    fit = list(good(rows))
    arms = setup.main | setup.beside
    summary = {"run": len(rows), "usable": len(fit)} | verdict(
        fit, list(good(beside)), name, setup.beside
    )
    shown = order.exp1.shown
    a.out.mkdir(parents=True, exist_ok=True)
    order.record(a.out, summary, {
        "theme": "integration",
        "command": f"python research/integration/code/{setup.file} --out {shown(a.out)} --first "
                   f"{a.first} --need {need} --across {shown(a.across)} --others {shown(a.others)}",
        "seeds": [2 * r["topology"] for r in fit],
        "config": {"level": LEVEL, "judge": both.JUDGE, "silent": SILENT,
                   "arms": {k: [asdict(f), asdict(x)] for k, (f, x) in arms.items()},
                   "wirings": [r["topology"] for r in fit]},
        "raw": [f"{shown(at)}/topology{r['topology']}/life.json"
                for at, some in ((a.across, rows), (a.others, beside)) for r in some],
    })  # fmt: skip
    print(json.dumps(summary["verdict"], indent=1))


if __name__ == "__main__":
    main(Setup("whole.py", __doc__, FIRST, MAIN, BESIDE))
