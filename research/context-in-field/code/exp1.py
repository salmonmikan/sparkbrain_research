"""Experiment 1: two rules hold in two scenes. Can the field pick the right one with no table?

    python research/context-in-field/code/exp1.py --out OUT --part mixed --seeds 7000 7024
    python research/context-in-field/code/exp1.py --out OUT --check      # recompute from raw

A life is that of research/rule-reversal's experiment 3 (``mixed``, same draws for the same
seed): 3 s alone, then visits, each to one of two scenes drawn anew. The scene is touched three
times, about a second goes by, then each of three cues comes twice, followed by its rest of that
scene. ``near*``: the scene is touched just before every single cue instead.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
from dataclasses import asdict, dataclass, field
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from ring import CURRENT, GAP, LOOP, Life, Ringing, Shape, grow
from run import analyse, flat, seconds  # research/rule-reversal/code
from scene import TAP, Placed, Scenes, stimuli
from turn import GROUPS, lead, told_apart

ROOT = Path(__file__).resolve().parents[3]
TRIES = 12
SETTLE = 30  # ms for what a silenced ring had sent to arrive


@dataclass(frozen=True)
class Arm:
    shape: Shape = field(default_factory=Shape)
    table: Placed | None = None  # research/rule-reversal: the scene and the levels in a table
    near: int = 0  # ms from the scene to every cue; 0 = the scene opens the visit
    blind: bool = False  # the scene that is touched has nothing to do with the rule


TABLE = Placed(hold="late", each=0.3, ends=(-1.0, 2.0), scenes=True)  # its KNOWS
ARMS = {
    "ring": Arm(),
    "table": Arm(table=TABLE),
    "none": Arm(Shape(rings=False)),
    "blind": Arm(blind=True),
    "near6": Arm(Shape(rings=False), near=6),
    "near14": Arm(Shape(rings=False), near=14),
}


@dataclass(frozen=True)
class Plan:
    visits: int
    rounds: int
    tests: tuple[int, ...]  # after how many visits memory is read (the end too)
    arms: tuple[str, ...]
    more: tuple[int, ...] = (100, 1000, 10000, 60000)  # at the end: ms from scene to cue


PLANS = {
    "mixed": Plan(160, 2, (2, 4, 8, 16, 32, 80), tuple(ARMS)),
    "short": Plan(48, 2, (8, 16), tuple(ARMS), (1000,)),
}


def count(twin: grow.Growing, cue: tuple[int, ...]) -> np.ndarray:
    """The cue alone, now: spikes of each place (by the time its rest is due, after that)."""
    twin.inject([(0, r, CURRENT) for r in cue])
    twin.run(GAP - 6)
    out = np.zeros((16, 2), int)
    for part, ms in enumerate((9, 7)):
        _, u, _ = twin.run(ms)
        out[:, part] = [(u == x).sum() for x in twin.receptors]
    return out


def silence(life: Ringing, twin: grow.Growing, rings: list[int]) -> None:
    for r in rings:
        twin.retune(r, 1e9, life.shape.fade, 1.0)


def ask(life: Life, arm: Arm, scene: tuple[int, ...], cues: list[Any], gaps: tuple[int, ...],
        seed: int, how: str = "") -> tuple[np.ndarray, list[list[list[int]]]]:  # fmt: skip
    """On frozen copies: the scene is touched as in a visit, then ``gap`` ms after the last touch
    each cue. (gap, cue, place, part) summed over tries, and the rings going at each gap.
    ``how``: cut = every ring is silenced just before the cue; swap = the ring that is going is
    silenced and the others are started, though nothing was touched."""
    out = np.zeros((len(gaps), len(cues), 16, 2), int)
    rings = list(getattr(life, "rings", ()))
    seen: list[list[list[int]]] = [[] for _ in gaps]
    taps = 1 if arm.near else 3
    for k in range(TRIES):
        noise = np.random.SeedSequence([seed, k]).generate_state(1 + len(gaps)).tolist()
        twin = life.g.frozen(noise[0], 220 + taps * TAP + max(gaps))
        twin.run(200)
        for tap in range(taps):
            if tap:
                twin.run(TAP)
            twin.inject([(0, r, CURRENT) for r in scene])
        for j, ms in enumerate(np.diff([0, *gaps]).tolist()):
            t, u, _ = twin.run(ms)
            going = [r for r in rings if (t[u == r] > t.max(initial=0) - LOOP - 2).any()]
            seen[j].append(going)
            for i, cue in enumerate(cues):
                one = twin.frozen(noise[1 + j], 40 + SETTLE + LOOP)
                if how and isinstance(life, Ringing):
                    silence(life, one, going if how == "swap" else rings)
                    if how == "swap":
                        kick = [r for r in rings if r not in going]
                        off, cur = np.zeros(len(kick)), np.full(len(kick), 10.0)
                        args = grow._d(off), grow._i(kick), grow._d(cur)
                        one.lib.sim_inject(one.ptr, len(kick), *args)
                    one.run(SETTLE)
                out[j, i] += count(one, cue)
    return out, seen


def live(seed: int, name: str, plan: Plan, topology: int) -> dict[str, Any]:
    arm, (pairs, scenes) = ARMS[name], stimuli(seed)
    rng = np.random.default_rng([seed, 32])
    where = rng.integers(0, 2, plan.visits)
    told = rng.integers(0, 2, plan.visits) if arm.blind else where
    order = [[rng.permutation(3).tolist() for _ in range(plan.rounds)] for _ in where]
    wait = rng.integers(900, 1500, (plan.visits, 1 + 3 * plan.rounds))
    each = 3 * TAP + 3 * plan.rounds * (arm.near + GAP + 2)
    total = 3000 + int(wait.sum()) + plan.visits * each
    life: Any = (Scenes(seed, arm.table, total, topology) if arm.table
                 else Ringing(seed, arm.shape, total, topology))  # fmt: skip
    cues = [p[0] for p in pairs[:3]]
    tests: list[dict[str, Any]] = []
    stood: list[int] = []  # at each cue: is it the scene that was touched, and only that one?

    def unit_of(scene: int) -> int:
        source = set(life.row[list(scenes[scene])].tolist())
        if arm.table:
            return next((u for u, s in life.marks.items() if set(s.source) == source), -2)
        return next((r for r, e in life.ear_of.items() if set(life.ears[e].source) == source), -2)

    def test(seen: int, gaps: tuple[int, ...], how: str = "") -> None:
        hits, right = [], []
        for s, places in enumerate(scenes):
            if arm.table:
                h, at = life.ask(places, cues, gaps, TRIES, seed + 10**6, 3)
                hits.append(np.rint(h * TRIES).astype(int))
                right.append((at == unit_of(s)).sum(1).tolist())
            else:
                h, going = ask(life, arm, places, cues, gaps, seed + 10**6, how)
                hits.append(h)
                right.append([sum(g == [unit_of(s)] for g in tries) for tries in going])
        for j, gap in enumerate(gaps):
            tests.append({"visits": seen, "gap": gap, "how": how, "alive": len(life.at),
                          "born": len(life.sparks), "right": [r[j] for r in right],
                          "hits": [h[j].tolist() for h in hits]})  # fmt: skip

    normal = (arm.near,) if arm.near else (1000,)
    life.run(3000)
    for v, s in enumerate(where.tolist()):
        if v in plan.tests:
            test(v, normal)
        if not arm.near:
            for tap in range(3):
                life.run((TAP - 2) * (tap > 0))
                life.touch(scenes[told[v]], f"scene{told[v]}")
        life.run(int(wait[v, 0]))
        k = 0
        for cycle in order[v]:
            for i in cycle:
                if arm.near:
                    life.touch(scenes[s], f"scene{s}")
                    life.run(arm.near - 2)
                mine = unit_of(told[v])
                stood.append(int(life.stands == mine if arm.table else life.going() == [mine]))
                cue, rest = pairs[i + 3 * s]
                life.touch(cue, f"{'XY'[s]}{i}:cue")
                life.run(GAP - 2)
                life.touch(rest, f"{'XY'[s]}{i}")
                k += 1
                life.run(int(wait[v, k]))
    held = name in ("ring", "table")
    test(plan.visits, plan.more if held else normal)
    if name == "ring":
        for how in ("cut", "swap"):
            test(plan.visits, (1000,), how)
    return {
        "topology": topology,
        "pairs": pairs,
        "scenes": scenes,
        "where": where.tolist(),
        "stood": stood,
        "tests": tests,
        "births": [[s.t, s.label, s.died, len(s.fired), len(s.source)] for s in life.sparks],
        "hz": seconds(life.rate),
    }


def job(args: tuple[int, tuple[str, ...], str]) -> list[dict[str, Any]]:
    seed, arms, part = args
    return [{"seed": seed, "arm": a, **live(seed, a, PLANS[part], seed)} for a in arms]


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """first: right after the scene, before any cue came in it, how often does this scene's rest
    of the cue come more than the other scene's, by the time it is due? (1 = always, 0.5 = no
    telling.) here: is this scene's rule remembered in it? least: the worse scene's ``here``.
    At the end also by gap (first_end_60000) and with the rings cut or swapped."""
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    end = max(t["visits"] for t in row["tests"])
    q: dict[str, float] = {}
    for t in row["tests"]:
        first, here, came, wrong = [], [], [], []
        for s, counts in enumerate(t["hits"]):
            hits = np.array(counts, float) / TRIES
            hits = np.concatenate([hits, hits])  # rows 3-5 have the cues of rows 0-2
            first.append(lead(hits[:, :, 0], pairs, GROUPS[s], GROUPS[1 - s]))
            here.append(told_apart(hits.sum(2), pairs, GROUPS[s]))
            for into, rows in ((came, GROUPS[s]), (wrong, GROUPS[1 - s])):
                into.append(np.mean([hits[k, list(pairs[k][1]), 0].mean() for k in rows]))
        got = {"first": np.mean(first), "here": np.mean(here), "least": min(here),
               "right": np.mean(t["right"]) / TRIES, "alive": t["alive"], "born": t["born"],
               "came": np.mean(came), "wrong": np.mean(wrong),
               "does_all": min(here) >= 0.75 and np.mean(first) >= 0.75}  # fmt: skip
        if t["how"]:
            names = [t["how"]]
        elif t["visits"] < end:
            names = [str(t["visits"])]
        else:
            names = [f"end_{t['gap']}"] + ["end"] * (t["gap"] <= 14 or t["gap"] == 1000)
        q |= {f"{k}_{at}": float(v) for at in names for k, v in got.items()}
    q["stood"] = float(np.mean(row["stood"][len(row["stood"]) // 2 :]))
    q["hz"], q["max_hz"] = float(np.mean(row["hz"])), max(row["hz"])
    return q


def main(doc: str | None = __doc__, arms_of: dict[str, Arm] = ARMS, plans: dict[str, Any] = PLANS,
         one: Any = job, read: Any = quantities, name: str = "exp1",
         first: tuple[int, int] = (7000, 7024)) -> None:  # fmt: skip
    p = argparse.ArgumentParser(description=doc,
                                formatter_class=argparse.RawTextHelpFormatter)  # fmt: skip
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--part", choices=plans, default=next(iter(plans)))
    p.add_argument("--seeds", type=int, nargs=2, default=[*first], help="first, last + 1")
    p.add_argument("--arms", nargs="*", choices=arms_of)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from the raw rows")
    a = p.parse_args()
    raw_file = a.out / "raw.jsonl.gz"
    if a.check:
        with gzip.open(raw_file, "rt") as f:
            rows = [json.loads(x) for x in f]
        again = json.loads(json.dumps(analyse(rows, read)))
        if again != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match the raw rows")
        print("summary.json matches the raw rows")
        return
    arms, seeds = tuple(a.arms or plans[a.part].arms), list(range(*a.seeds))
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    with Pool(a.jobs) as pool:
        for got in pool.imap(one, [(x, arms, a.part) for x in seeds]):
            rows += got
            print(f"seed {got[0]['seed']} done", flush=True)
    with gzip.open(raw_file, "wt") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    summary = json.loads(json.dumps(analyse(json.loads(json.dumps(rows)), read)))
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    git = ["git", "rev-parse", "--short", "HEAD"]
    commit = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    full = a.out.resolve()
    where = str(full.relative_to(ROOT)) if full.is_relative_to(ROOT) else str(full)
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "context-in-field",
        "agent": "claude-duet",
        "command": f"python research/context-in-field/code/{name}.py --out {where} --part {a.part} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --arms {' '.join(arms)}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {"part": a.part, **vars(plans[a.part]),
                   "arms": {n: asdict(arms_of[n]) for n in arms}, "topology": "the seed"},
        "metrics": flat(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }  # fmt: skip
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
