"""Experiment 3, the gate: can a field that has been in use for one or two hours still take in
new things, keep them for an hour, and relearn a changed rule?

    python research/integration/code/gate.py --out DIR [--first 11701] [--need 48] [--jobs 4]
    python research/integration/code/gate.py --out DIR --across RUN [--rerun]

The words and lines are those of research/day-long-plan/notes/measures_20261231.md; the forms
and what is made of them: ../notes/exp3_plan_20261231.md. As in both.py, the first form goes on
where it stopped.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

import both
import numpy as np
import used
from hour import ARMS as FORMS

order = both.order
FIRST, NEED, LEVEL, HOURS = 11701, 48, 0.9875, (1, 2)
ARMS = {
    "kept": used.Form(FORMS["kept"]),
    "mended": used.Form(FORMS["kept"], home=True, use_tau_s=10, back=True, whom="called"),
    "as_is": used.Form(FORMS["as_is"]),
}
LINES = ("learn_order", "learn_cont", "adapt", "adapt_back")
SHOWN = tuple(f"{k}_2_{a}" for a in ("kept", "mended") for k in LINES)


def arm_life(u: used.Used) -> dict[str, Any]:
    """What was read of one form of one life."""
    life = used.born(u.seed, u.topology, u.form, HOURS[-1] + 1)
    life.run(order.TRAIN_SETTLE_MS)
    out: dict[str, Any] = {}

    def lesson(at: str, turn: int) -> list[tuple[Any, str, int]]:
        """An order and a set of cues that never came before, taught to a copy; once for each
        way of the order, with the two sets changing places from one hour to the next."""
        taught = []
        for i, way in enumerate(used.WAYS):
            which = 1 + (i + turn) % 2
            x = used.twin(life)
            u.teach(x, way, which)
            out[f"{at}_{way}"] = u.look(x, which)
            taught.append((x, way, which))
        return taught

    lesson("young", 0)
    for h in HOURS:
        u.everyday(life, 6)
        out[f"field_{h}"] = used.field(life)
        out[f"everyday_{h}"] = u.brings(life, 0)
        taught = lesson(f"taught_{h}", h)
        if h + 1 in HOURS:
            for x, way, which in taught:
                still = used.twin(x)
                still.g.wither(used.HOUR)
                still.reap()
                out[f"silent_{h}_{way}"] = u.look(still, which)
                u.everyday(x, 6)
                out[f"hour_{h}_{way}"] = u.look(x, which)
        u_turned = used.twin(life)
        u.everyday(u_turned, 1, new=True)
        out[f"changed_{h}"] = u.brings(u_turned, 0)
        u.everyday(u_turned, 1)
        out[f"back_{h}"] = u.brings(u_turned, 0)
    return out


def wiring(topology: int) -> dict[str, Any]:
    found = both.usable(topology)
    if found is None:
        return {"topology": topology, "usable": False}
    seed = 2 * topology
    lives = {a: arm_life(used.Used(seed, topology, f, *found)) for a, f in ARMS.items()}
    return {"topology": topology, "usable": True, "lives": lives} | summarise(lives)


def by_sparks(x: dict[str, float], rest: str) -> float:
    return x[rest] - x[f"bare_{rest}"]


def summarise(lives: dict[str, dict[str, Any]]) -> dict[str, float]:
    """Per wiring and form, the values that the lines are laid on: 0 is the line."""
    out: dict[str, float] = {}
    for a, seen in lives.items():
        v: dict[str, float] = {}
        for at in ("young", *(f"taught_{h}" for h in HOURS), "silent_1", "hour_1"):
            two = [seen[f"{at}_{way}"] for way in used.WAYS]
            lead = [x["runs_on"][0] - x["runs_on"][1] for x in two]
            v[f"order_{at}"] = (lead[0] - lead[1]) / 2
            v[f"cont_{at}"] = float(np.mean([by_sparks(x, "old") for x in two]))
        for k in ("order", "cont"):
            for h in HOURS:
                v[f"learn_{k}_{h}"] = v[f"{k}_taught_{h}"] - v[f"{k}_young"] / 2
            v[f"memory_{k}_2"] = v[f"{k}_hour_1"] - v[f"{k}_taught_1"] / 2
            v[f"unused_{k}_2"] = v[f"{k}_silent_1"] - v[f"{k}_taught_1"] / 2
        for h in HOURS:
            for k, at, sign in (("adapt", "changed", 1), ("adapt_back", "back", -1),
                                ("unchanged", "everyday", 1)):  # fmt: skip
                x = seen[f"{at}_{h}"]
                v[f"{k}_{h}"] = sign * (by_sparks(x, "new") - by_sparks(x, "old"))
            v |= {f"{k}_{h}": x for k, x in seen[f"field_{h}"].items()}
        out |= {f"{k}_{a}": round(float(x), 4) for k, x in v.items()}
    return out


READ = {  # the lines read at each hour, by word
    1: {"learning": ("learn_order_1", "learn_cont_1"), "adaptation": ("adapt_1", "adapt_back_1")},
    2: {
        "learning": ("learn_order_2", "learn_cont_2"),
        "memory": ("memory_order_2", "memory_cont_2"),
        "adaptation": ("adapt_2", "adapt_back_2"),
    },
}
MUST_FAIL = {  # a line that this passes, or that this doesn't clearly fail, says nothing
    "memory_order_2": "unused_order_2",
    "memory_cont_2": "unused_cont_2",
    "adapt_1": "unchanged_1",
    "adapt_2": "unchanged_2",
}


def word(x: list[float]) -> str:
    return "yes" if x[1] > 0 else "no" if x[2] < 0 else "undecided"


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"wirings": len(rows)}
    for k in rows[0]:
        if k not in ("topology", "usable", "lives"):
            out[k] = both.amount.interval(np.array([r[k] for r in rows]), LEVEL)
    for b in ("mended", "as_is"):
        for words in READ.values():
            for k in sum(words.values(), ()):
                x = np.array([r[f"{k}_{b}"] - r[f"{k}_kept"] for r in rows])
                out[f"{k}_{b}_less_kept"] = both.amount.interval(x, LEVEL)
    verdict: dict[str, Any] = {}
    for a in ARMS:
        for h, words in READ.items():
            lines = {k: word(out[f"{k}_{a}"]) for ks in words.values() for k in ks}
            calm = all(
                1 <= r[f"hz_low_{h}_{a}"] and r[f"hz_high_{h}_{a}"] <= 20
                and r[f"fullest_{h}_{a}"] < 100 for r in rows
            )  # fmt: skip
            all_met = np.mean([all(r[f"{k}_{a}"] > 0 for k in lines) for r in rows])
            verdict[f"{a}_{h}"] = {
                "answer": "no" if "no" in lines.values() else
                "yes" if calm and set(lines.values()) == {"yes"} else "undecided",
                "lines": lines, "calm": calm, "wirings_with_all": round(float(all_met), 3),
                "no_use": [k for k, m in MUST_FAIL.items()
                           if k in lines and word(out[f"{m}_{a}"]) != "no"],
            }  # fmt: skip
    return out | {"verdict": verdict}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--first", type=int, default=FIRST)
    p.add_argument("--need", type=int, default=NEED)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--across", type=Path, help="put the wirings under this directory together")
    p.add_argument("--rerun", action="store_true", help="with --across: live them again in --out")
    a = p.parse_args()
    if a.across and not a.rerun:
        rows = both.cut(both.read(a.across), a.first, a.need)
        again = [r | summarise(r["lives"]) if r["usable"] else r for r in rows]
        if again != rows:
            raise SystemExit("a life.json does not match its lives")
    else:
        rows = both.live_all(a.out, a.first, a.need, a.jobs, wiring, SHOWN)
    good = [r for r in rows if r["usable"]]
    shown = order.exp1.shown
    a.out.mkdir(parents=True, exist_ok=True)
    summary = {"run": len(rows), "usable": len(good)} | over_wirings(good)
    command = f"python research/integration/code/gate.py --out {shown(a.out)}"
    command += f" --first {a.first} --need {a.need}"
    if a.across:
        command += f" --across {shown(a.across)}" + " --rerun" * a.rerun
    root = a.out if a.rerun or not a.across else a.across
    order.record(a.out, summary, {
        "theme": "integration", "command": command,
        "seeds": [2 * r["topology"] for r in good],
        "config": {"level": LEVEL, "hours": HOURS, "judge": both.JUDGE,
                   "arms": {k: asdict(v) for k, v in ARMS.items()},
                   "wirings": [r["topology"] for r in good]},
        "raw": [f"{shown(root)}/topology{r['topology']}/life.json" for r in rows],
    })  # fmt: skip
    print(json.dumps(summary["verdict"], indent=1))


if __name__ == "__main__":
    main()
