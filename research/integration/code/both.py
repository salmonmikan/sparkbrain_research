"""Experiment 1: in one field, does the field's own replay keep a taught order while a changed
rule is relearned?

    python research/integration/code/both.py --out DIR [--first 11201] [--need 96] [--jobs 4]
    python research/integration/code/both.py --out DIR --across RUN [--rerun]

The first form lives every wiring from ``--first`` on until ``--need`` of them are usable, and
goes on where it stopped. The second puts them together; with --rerun it lives them again.
Arms, measures and lines: ../notes/exp1_plan_20261231.md.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from functools import partial
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import pair
import shared
from families import births, keep

amount, order, relay = keep.amount, keep.order, keep.relay
ARMS = {
    "both": pair.Arm(),
    "silent": pair.Arm(replay=False),
    "no_sparks": pair.Arm(sparks=False),
    "same_rule": pair.Arm(change=False),
    "neither": pair.Arm(sparks=False, replay=False),
}
SKIP = {  # looks at which an arm has not parted from "both" yet, or that nobody needs
    "silent": ("taught",),
    "same_rule": ("taught", "alone"),
    "neither": ("taught", "new16"),
}
WAYS = ("LMR", "RML")
PLAN = pair.Plan()
END = f"new{PLAN.new[-1]}"
JUDGE = list(range(2400, 2424))  # lives that tell whether a wiring is usable
FIRST, NEED, LIVES, LEVEL, LITTLE = 11201, 96, 2, 0.99, 0.10
PAIRS = {  # the plan's comparisons: measure, moment, arm, arm
    "kept": ("order", "alone", "both", "silent"),
    "relearned": ("new_first", END, "both", "no_sparks"),
    "cost": ("order", END, "both", "same_rule"),
    "hindered": ("new_first", END, "both", "silent"),
    "by_sparks": ("order", END, "both", "no_sparks"),
    "lasting": ("order", END, "both", "silent"),
}


@dataclass(frozen=True)
class Setup:
    """One experiment of this form."""

    name: str  # of its program
    arms: dict[str, pair.Arm]
    skip: dict[str, tuple[str, ...]]
    plan: pair.Plan
    pairs: dict[str, tuple[str, str, str, str]]
    first: int
    need: int
    lives: int
    verdict: Callable[[dict[str, Any]], dict[str, bool]]
    more: Callable[[dict[str, Any]], dict[str, float]]  # other values per wiring


class Here:
    """The Pool that assembly-chain asks for, in this process."""

    def map(self, f: Any, todo: Any, chunksize: int = 1) -> list[Any]:
        return [f(a) for a in todo]


def seeds(topology: int, lives: int = LIVES) -> list[int]:
    """Every wiring has lives, cues and rests of its own."""
    return [2 * topology + k for k in range(lives)]


def usable(topology: int, judge: list[int] = JUDGE) -> tuple[Any, list[int]] | None:
    """As in replay-consolidation: does every place have an Assembly of its own?"""
    raw = order.exp1.find_assemblies(Here(), topology, shared.PHYSICS)
    raw |= {"seeds": np.array(judge)}
    got = [amount.life((s, 0, topology, raw["owner"], shared.PHYSICS)) for s in judge]
    found = relay.places(amount.came_on(raw | amount.pack(got, len(judge)), 0))
    if not found["usable"]:
        return None
    return raw["owner"], [int(found["place_assembly"][p]) for p in "LMR"]


def keep_noise() -> None:
    """The arms of one life hear the same noise: draw it once."""
    drawn: dict[Any, Any] = {}
    draw = births.kicks

    def kicks(noise_seed: int, n: int, prob: float, total_ms: int) -> Any:
        if total_ms < 200_000:
            return draw(noise_seed, n, prob, total_ms)
        key = noise_seed, n, prob, total_ms
        if key not in drawn:
            drawn.clear()
            drawn[key] = draw(*key)
        return drawn[key]

    births.kicks = kicks


def wiring(topology: int, exp: Setup) -> dict[str, Any]:
    """Every arm of one wiring."""
    found = usable(topology)
    if found is None:
        return {"topology": topology, "usable": False}
    lives = []
    for seed in seeds(topology, exp.lives):
        for way in WAYS:
            for name, arm in exp.arms.items():
                skip = exp.skip.get(name, ())
                looks = pair.live(seed, topology, arm, way, exp.plan, *found, skip=skip)
                lives.append({"seed": seed, "way": way, "arm": name, "looks": looks})
    return {"topology": topology, "usable": True, "lives": lives} | summarise(lives, exp)


def summarise(lives: list[dict[str, Any]], exp: Setup) -> dict[str, Any]:
    """Per arm and moment, the mean over the lives of this wiring. ``order``: how often a poke
    runs on the way that was taught, less how often it runs on the other way. A rule lesson that
    happens to favour one way favours it after both teachings, and falls out."""
    out: dict[str, Any] = {}
    for name in exp.arms:
        mine = [x for x in lives if x["arm"] == name]
        for at in mine[0]["looks"]:
            seen = [x["looks"][at] for x in mine]
            on = [
                s["runs_on"][:: 1 if x["way"] == "LMR" else -1]
                for x, s in zip(mine, seen, strict=True)
            ]
            row = {k: float(np.mean([s[k] for s in seen])) for k in seen[0] if k != "runs_on"}
            row |= {
                "own": float(np.mean([a for a, _ in on])),
                "other": float(np.mean([b for _, b in on])),
            }
            row["order"] = row["own"] - row["other"]
            out |= {f"{k}_{at}_{name}": round(v, 4) for k, v in row.items() if k != "t_ms"}
    for k, (what, at, a, b) in exp.pairs.items():
        out[k] = round(out[f"{what}_{at}_{a}"] - out[f"{what}_{at}_{b}"], 4)
    return out | {k: round(v, 4) for k, v in exp.more(out).items()}


def half(out: dict[str, Any]) -> dict[str, float]:
    return {"half": out[f"order_{END}_both"] - out[f"order_{END}_same_rule"] / 2}


def over_wirings(rows: list[dict[str, Any]], exp: Setup) -> dict[str, Any]:
    """The lines of the plan."""
    out: dict[str, Any] = {"wirings": len(rows)}
    lines = {*exp.pairs, *exp.more(rows[0])}
    for k in rows[0]:
        if k not in ("topology", "usable", "lives"):
            x = np.array([r[k] for r in rows])
            out[k] = amount.interval(x, LEVEL)
            if k in lines:
                up, down = int((x > 0).sum()), int((x < 0).sum())
                out |= {f"up_{k}": up, f"down_{k}": down}
    out["verdict"] = exp.verdict(out)
    return out


def verdict(out: dict[str, Any]) -> dict[str, bool]:
    """The lines of experiment 1's plan."""
    met = {
        "kept": out["kept"][1] > 0,
        "relearned": out["relearned"][1] > 0 and out[f"new_first_{END}_both"][1] > 0.5,
        "known": out["new_first_alone_both"][2] < 0.5,
        "still_there": out["half"][1] > 0,
        "not_hindered": out["hindered"][1] > -LITTLE,
    }
    return met | {
        "both": all(met.values()),
        "costs": out["cost"][2] < 0,
        "half_lost": out["half"][2] < 0,
        "lasting": out["lasting"][1] > 0,
        "sparks_cost": out["by_sparks"][2] < 0,
    }


EXP1 = Setup("both.py", ARMS, SKIP, PLAN, PAIRS, FIRST, NEED, LIVES, verdict, half)


def put(path: Path, x: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(x, indent=1) + "\n")
    part.replace(path)


def read(out: Path) -> dict[int, dict[str, Any]]:
    rows = [json.loads(d.read_text()) for d in out.glob("topology*/life.json")]
    return {x["topology"]: x for x in rows}


def enough(rows: dict[int, Any], first: int, need: int) -> int | None:
    """The wiring with which there are ``need`` usable ones; None while some are still to live."""
    n = 0
    for t in range(first, first + 3 * need):
        if t not in rows:
            return None
        n += rows[t]["usable"]
        if n == need:
            return t
    raise SystemExit("too few usable wirings: no verdict")


def cut(rows: dict[int, Any], first: int, need: int) -> list[dict[str, Any]]:
    last = enough(rows, first, need)
    if last is None:
        raise SystemExit("not all wirings have been lived yet")
    return [rows[t] for t in range(first, last + 1)]


def live_all(
    out: Path, first: int, need: int, jobs: int, one: Any, shown: tuple[str, ...]
) -> list[dict[str, Any]]:
    """The first ``need`` usable wirings from ``first`` on, and all before the last of them.
    ``one`` lives a wiring; ``shown``: what of it goes to the log."""
    rows = read(out)
    with Pool(jobs, keep_noise) as pool:
        todo = (t for t in range(first, first + 3 * need) if t not in rows)
        while enough(rows, first, need) is None:
            left = need - sum(r["usable"] for r in rows.values())
            batch = [t for _, t in zip(range(max(jobs, min(left, 4 * jobs))), todo, strict=False)]
            for x in pool.imap_unordered(one, batch):
                rows[x["topology"]] = x
                put(out / f"topology{x['topology']}" / "life.json", x)
                print(x["topology"], x["usable"], [x.get(k) for k in shown], flush=True)
    return cut(rows, first, need)


def main(exp: Setup = EXP1, about: str | None = __doc__) -> None:
    p = argparse.ArgumentParser(description=about)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--first", type=int, default=exp.first)
    p.add_argument("--need", type=int, default=exp.need)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--across", type=Path, help="put the wirings under this directory together")
    p.add_argument("--rerun", action="store_true", help="with --across: live them again in --out")
    a = p.parse_args()
    if a.across and not a.rerun:
        rows = cut(read(a.across), a.first, a.need)
        again = [r | summarise(r["lives"], exp) if r["usable"] else r for r in rows]
        if again != rows:
            raise SystemExit("a life.json does not match its lives")
    else:
        one = partial(wiring, exp=exp)
        rows = live_all(a.out, a.first, a.need, a.jobs, one, tuple(exp.pairs))
    good = [r for r in rows if r["usable"]]
    shown = order.exp1.shown
    a.out.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {"run": len(rows), "usable": len(good)}
    if len(good) >= a.need:  # the plan: fewer, no numbers
        summary |= over_wirings(good, exp)
    command = f"python research/integration/code/{exp.name} --out {shown(a.out)}"
    command += f" --first {a.first} --need {a.need}"
    if a.across:
        command += f" --across {shown(a.across)}" + " --rerun" * a.rerun
    root = a.out if a.rerun or not a.across else a.across
    order.record(a.out, summary, {
        "theme": "integration", "command": command,
        "seeds": [s for r in good for s in seeds(r["topology"], exp.lives)],
        "config": {"level": LEVEL, "little": LITTLE, "plan": asdict(exp.plan), "judge": JUDGE,
                   "arms": {k: asdict(v) for k, v in exp.arms.items()},
                   "wirings": [r["topology"] for r in good]},
        "raw": [f"{shown(root)}/topology{r['topology']}/life.json" for r in rows],
    })  # fmt: skip
    print(json.dumps(summary.get("verdict", {"usable": len(good)})))


if __name__ == "__main__":
    main()
