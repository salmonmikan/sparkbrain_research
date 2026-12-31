"""Experiment 3, the gate: can a field that has been in use for one or two hours still take in
new things, keep them for an hour, and relearn a changed rule?

    python research/integration/code/gate.py --out DIR [--first 11701] [--need 48] [--jobs 4]
    python research/integration/code/gate.py --out DIR --across RUN [--rerun]

The words and lines are those of research/day-long-plan/notes/measures_20261231.md; the forms
and what is made of them: ../notes/exp3_plan_20261231.md. As in both.py, the first form of
the command goes on where it stopped.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass, replace
from functools import partial
from pathlib import Path
from typing import Any

import both
import numpy as np
import used
from hour import ARMS as FORMS

order = both.order
NEED, LEVEL, HOURS = 48, 0.9875, (1, 2)
ARMS = {
    "kept": used.Form(FORMS["kept"]),
    "mended": used.Form(FORMS["kept"], home=True, use_tau_s=10, back=True, whom="called"),
    # the same as kept and as experiment 1's form, but no link of the field's own appears and
    # firing without input doesn't count as use: how src/runtime is today
    "kept_off": used.Form(replace(FORMS["kept"], counted=0.0), grows=False),
    "runtime": used.Form(replace(FORMS["as_is"], counted=0.0), grows=False),
}
LINES = ("learn_order", "learn_cont", "adapt", "adapt_back")


@dataclass(frozen=True)
class Setup:
    """Which forms are put to these lines, and from which wiring on."""

    first: int
    arms: dict[str, used.Form]
    alone: tuple[str, ...]  # here, what was taught at 1 h is also left an hour without experience
    compared: tuple[tuple[str, str], ...]
    touched: bool = False  # how an order comes and is read, see used.Used
    hours: tuple[int, ...] = HOURS  # when it is read
    days: tuple[tuple[str, Any], ...] = ()  # forms whose days are other than used.Used's

    @property
    def taught(self) -> list[int]:
        """The hours at which something is taught: what is read an hour later came before."""
        return sorted({*self.hours, *(h - 1 for h in self.hours if h > 1)})


GATE = Setup(
    11701, ARMS, ("mended",), (("mended", "kept"), ("kept", "kept_off"), ("kept", "runtime"))
)


def arm_life(u: used.Used, alone: bool = False, exp: Setup = GATE) -> dict[str, Any]:
    """What was read of one form of one life."""
    life = used.born(u.seed, u.topology, u.form, exp.hours[-1] + 1)
    life.run(order.TRAIN_SETTLE_MS)
    out: dict[str, Any] = {}

    def lesson(at: str, turn: int) -> list[tuple[Any, str, int]]:
        """An order and a set of cues that never came before, taught to a copy; once for each
        way of the order, with the two sets changing places from one hour to the next."""
        taught = []
        for i, way in enumerate(used.WAYS):
            which = 1 + (i + turn) % 2
            x = used.twin(life)
            out[f"before_{at}_{way}"] = u.brings(x, which)
            u.teach(x, way, which)
            out[f"{at}_{way}"] = u.look(x, which)
            taught.append((x, way, which))
        return taught

    lesson("young", 0)
    lived = 0
    for h in exp.taught:
        u.everyday(life, 6 * (h - lived))
        lived = h
        out[f"field_{h}"] = used.field(life)
        out[f"everyday_{h}"] = u.brings(life, 0)
        taught = lesson(f"taught_{h}", h)
        if h + 1 in exp.hours:
            for x, way, which in taught:
                still = used.twin(x)
                still.g.wither(used.HOUR)
                still.reap()
                out[f"silent_{h}_{way}"] = u.look(still, which)
                if alone:
                    quiet = used.twin(x)
                    quiet.run(used.HOUR)
                    out[f"alone_{h}_{way}"] = u.look(quiet, which)
                u.everyday(x, 6)
                out[f"hour_{h}_{way}"] = u.look(x, which)
        out |= u.also(life, h)
        if h not in exp.hours:
            continue
        turned = used.twin(life)
        u.everyday(turned, 1, new=True)
        out[f"changed_{h}"] = u.brings(turned, 0)
        u.everyday(turned, 1)
        out[f"back_{h}"] = u.brings(turned, 0)
    return out


def wiring(topology: int, exp: Setup = GATE) -> dict[str, Any]:
    found = both.usable(topology)
    if found is None:
        return {"topology": topology, "usable": False}
    seed = 2 * topology
    lives = {
        a: arm_life(
            dict(exp.days).get(a, used.Used)(seed, topology, f, *found, exp.touched),
            a in exp.alone,
            exp,
        )
        for a, f in exp.arms.items()
    }
    return {"topology": topology, "usable": True, "lives": lives} | summarise(lives, exp)


def by_sparks(x: dict[str, float], rest: str) -> float:
    return x[rest] - x[f"bare_{rest}"]


def summarise(lives: dict[str, dict[str, Any]], exp: Setup = GATE) -> dict[str, float]:
    """Per wiring and form, the values that the lines are laid on: 0 is the line."""
    out: dict[str, float] = {}
    kept = [h - 1 for h in exp.hours if h > 1]  # taught then, read again an hour later
    for a, seen in lives.items():
        v: dict[str, float] = {}
        times = ["young", *(f"taught_{h}" for h in exp.taught)]
        times += [f"{x}_{h}" for h in kept for x in ("silent", "hour", "alone")]
        for at in (x for x in times if f"{x}_LMR" in seen):
            two = [seen[f"{at}_{way}"] for way in used.WAYS]
            lead = [x["runs_on"][0] - x["runs_on"][1] for x in two]
            v[f"order_{at}"] = (lead[0] - lead[1]) / 2
            for k in ("middle", "links"):  # how far it goes; and what the field's own links hold
                if k in two[0]:
                    ahead = [x[k][0] - x[k][1] for x in two]
                    v[f"{k}_{at}"] = (ahead[0] - ahead[1]) / 2
            v[f"cont_{at}"] = float(np.mean([by_sparks(x, "old") for x in two]))
        for k in ("order", "cont"):
            for h in exp.taught:
                v[f"learn_{k}_{h}"] = v[f"{k}_taught_{h}"] - v[f"{k}_young"] / 2
                # not taught: the order is the same for both ways, so 0 is left of it
                before = [by_sparks(seen[f"before_taught_{h}_{way}"], "old") for way in used.WAYS]
                v[f"untaught_{k}_{h}"] = (
                    float(np.mean(before)) * (k == "cont") - v[f"{k}_young"] / 2
                )
            for h in kept:
                v[f"memory_{k}_{h + 1}"] = v[f"{k}_hour_{h}"] - v[f"{k}_taught_{h}"] / 2
                v[f"unused_{k}_{h + 1}"] = v[f"{k}_silent_{h}"] - v[f"{k}_taught_{h}"] / 2
        for h in exp.hours:
            for k, at, sign in (("adapt", "changed", 1), ("adapt_back", "back", -1),
                                ("unchanged", "everyday", 1)):  # fmt: skip
                x = seen[f"{at}_{h}"]
                v[f"{k}_{h}"] = sign * (by_sparks(x, "new") - by_sparks(x, "old"))
            v |= {f"{k}_{h}": x for k, x in seen[f"field_{h}"].items()}
        out |= {f"{k}_{a}": round(float(x), 4) for k, x in v.items()}
    return out


def lines_at(hours: tuple[int, ...]) -> dict[int, dict[str, tuple[str, ...]]]:
    """The lines read at each hour, by word."""
    out: dict[int, dict[str, tuple[str, ...]]] = {}
    for h in hours:
        out[h] = {"learning": (f"learn_order_{h}", f"learn_cont_{h}")}
        if h > 1:
            out[h]["memory"] = (f"memory_order_{h}", f"memory_cont_{h}")
        out[h]["adaptation"] = (f"adapt_{h}", f"adapt_back_{h}")
    return out


def must_fail(hours: tuple[int, ...]) -> dict[str, str]:
    """Line: what has to clearly fail it. If that doesn't, the line is not used."""
    out = {f"learn_{k}_{h}": f"untaught_{k}_{h}" for k in ("order", "cont") for h in hours}
    out |= {f"memory_{k}_{h}": f"unused_{k}_{h}" for k in ("order", "cont") for h in hours if h > 1}
    return out | {f"adapt_{h}": f"unchanged_{h}" for h in hours}


READ, MUST_FAIL = lines_at(HOURS), must_fail(HOURS)


def word(x: list[float]) -> str:
    return "yes" if x[1] > 0 else "no" if x[2] < 0 else "undecided"


def over_wirings(rows: list[dict[str, Any]], exp: Setup = GATE) -> dict[str, Any]:
    out: dict[str, Any] = {"wirings": len(rows)}
    for k in rows[0]:
        if k not in ("topology", "usable", "lives"):
            out[k] = both.amount.interval(np.array([r[k] for r in rows]), LEVEL)
    read = lines_at(exp.hours)
    ats = ["young", *(f"taught_{h}" for h in exp.taught)]
    ats += [f"hour_{h - 1}" for h in exp.hours if h > 1]
    raw = [f"{k}_{at}" for k in ("order", "cont") for at in ats]
    lines = sum((sum(words.values(), ()) for words in read.values()), ())
    for a, b in exp.compared:
        for k in (*lines, *raw):
            x = np.array([r[f"{k}_{a}"] - r[f"{k}_{b}"] for r in rows])
            out[f"{k}_{a}_less_{b}"] = both.amount.interval(x, LEVEL)
    verdict: dict[str, Any] = {}
    for a in exp.arms:
        for h, words in read.items():
            lines = {k: word(out[f"{k}_{a}"]) for ks in words.values() for k in ks}
            for k, m in must_fail(exp.hours).items():
                if k in lines and word(out[f"{m}_{a}"]) != "no":
                    lines[k] = "no use"
            calm = all(
                1 <= r[f"hz_low_{h}_{a}"] and r[f"hz_high_{h}_{a}"] <= 20
                and r[f"fullest_{h}_{a}"] < 100 for r in rows
            )  # fmt: skip
            all_met = np.mean([all(r[f"{k}_{a}"] > 0 for k in lines) for r in rows])
            verdict[f"{a}_{h}"] = {
                "answer": "no" if "no" in lines.values() else
                "yes" if calm and set(lines.values()) == {"yes"} else "undecided",
                "lines": lines, "calm": calm, "wirings_with_all": round(float(all_met), 3),
            }  # fmt: skip
    return out | {"verdict": verdict}


def main(exp: Setup = GATE, about: str | None = __doc__, file: str = "gate.py") -> None:
    p = argparse.ArgumentParser(description=about)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--first", type=int, default=exp.first)
    p.add_argument("--need", type=int, default=NEED)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--across", type=Path, help="put the wirings under this directory together")
    p.add_argument("--rerun", action="store_true", help="with --across: live them again in --out")
    a = p.parse_args()
    if a.across and not a.rerun:
        rows = both.cut(both.read(a.across), a.first, a.need)
        again = [r | summarise(r["lives"], exp) if r["usable"] else r for r in rows]
        if again != rows:
            raise SystemExit("a life.json does not match its lives")
    else:
        shown = tuple(f"{k}_{exp.hours[-1]}_{b}" for b in list(exp.arms)[:2] for k in LINES)
        rows = both.live_all(a.out, a.first, a.need, a.jobs, partial(wiring, exp=exp), shown)
    good = [r for r in rows if r["usable"]]
    name = order.exp1.shown
    a.out.mkdir(parents=True, exist_ok=True)
    summary = {"run": len(rows), "usable": len(good)} | over_wirings(good, exp)
    command = f"python research/integration/code/{file} --out {name(a.out)}"
    command += f" --first {a.first} --need {a.need}"
    if a.across:
        command += f" --across {name(a.across)}" + " --rerun" * a.rerun
    root = a.out if a.rerun or not a.across else a.across
    order.record(a.out, summary, {
        "theme": "integration", "command": command,
        "seeds": [2 * r["topology"] for r in good],
        "config": {"level": LEVEL, "hours": exp.hours, "judge": both.JUDGE,
                   "arms": {k: asdict(v) for k, v in exp.arms.items()},
                   "wirings": [r["topology"] for r in good]},
        "raw": [f"{name(root)}/topology{r['topology']}/life.json" for r in rows],
    })  # fmt: skip
    print(json.dumps(summary["verdict"], indent=1))


if __name__ == "__main__":
    main()
