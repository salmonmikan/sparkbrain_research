"""Experiment 2: rules change again and again. Does the field keep up, or do its seats run out?

    python research/scene-or-rule/code/often.py --out OUT --seeds 9460 9476
    python research/scene-or-rule/code/often.py --out OUT --check       # recompute from raw

Four scenes at any time, three cues, never a word about which scene it is. A cue has three rests:
the two that experiment 1's scenes use and one more. After ``first`` visits, and then after every
``then``, one scene drawn by lot has another of the three rests for one cue, drawn among those that
leave any two scenes with one cue alike at most. So most changes are to a rest that is known from
another scene, and rules that were gone come back.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
from dataclasses import asdict, dataclass
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from bend import Bending, Bent
from change import ROOT, SHAPES
from clue import now
from exp1 import TRIES  # research/context-in-field/code
from keep import Keeping, Kept
from run import analyse, flat, seconds  # research/rule-reversal/code
from scene import GAP, TAP, stimuli, unheard
from seats import NEAR

Three = tuple[int, int, int]  # which of its rests every cue has in a scene


@dataclass(frozen=True)
class Plan:
    first: int
    then: int
    times: int
    last: int  # how many visits at the end of every stretch are read
    arms: tuple[str, ...]


PLANS = {"often": Plan(160, 60, 8, 20, ("keep", "bend", "give", "keep_calm"))}
WAYS: dict[str, Bending] = {k: SHAPES[k] for k in ("bend", "stay", "give", "asis", "hasty")}
WAYS |= {"keep": Keeping(), "amid": Keeping(one=False), "one": Keeping(amid=False)}
ARMS = [*WAYS, *(f"{w}_calm" for w in WAYS)]  # calm: no rule ever changes


def world(
    seed: int, plan: Plan, calm: bool = False
) -> tuple[list[list[Any]], list[list[Three]], list[list[int]]]:
    """The rests of every cue, the four scenes in every stretch, and each change: scene, cue."""
    pairs, places = stimuli(seed, 4, True)
    rests = [list(dict.fromkeys(r for c, r in pairs if c == pairs[i][0])) for i in range(3)]
    for i, (_, r) in enumerate(unheard(seed, pairs, places)):
        rests[i].append(r)
    start = [tuple(rests[i].index(pairs[i + 3 * s][1]) for i in range(3)) for s in range(4)]
    lives: list[list[Any]] = [start]
    rng = np.random.default_rng([seed, 212])
    changes: list[list[int]] = []
    for _ in range(plan.times):
        old, can = lives[-1], []
        for s in range(4):
            for i in range(3):
                for r in range(3):
                    new = tuple(r if j == i else old[s][j] for j in range(3))
                    alike = [sum(a == b for a, b in zip(new, x, strict=True))
                             for k, x in enumerate(old) if k != s]  # fmt: skip
                    if r != old[s][i] and max(alike) < 2 and [s, i] != (changes or [0])[-1]:
                        can.append((s, i, new))
        s, i, new = can[int(rng.integers(len(can)))]
        lives.append([new if k == s else x for k, x in enumerate(old)])
        changes.append([s, i])
    return rests, [start] * len(lives) if calm else lives, changes


def live(seed: int, name: str, plan: Plan) -> dict[str, Any]:
    rests, lives, changes = world(seed, plan, name.endswith("_calm"))
    cues = [p[0] for p in stimuli(seed, 4, True)[0][:3]]
    rng = np.random.default_rng([seed, 213])
    n = plan.first + plan.times * plan.then
    where = rng.integers(0, 4, n).tolist()
    order = [[rng.permutation(3).tolist() for _ in range(2)] for _ in where]
    wait = rng.integers(900, 1500, (n, 7))
    total = 3000 + int(wait.sum()) + n * (3 * TAP + 6 * (NEAR + GAP + 2))
    shape = WAYS[name.split("_")[0]]
    life = (Kept if isinstance(shape, Keeping) else Bent)(seed, shape, total, seed)
    ears = list(life.ears)
    which = {(tuple(cues[i]), tuple(r)): (i, k) for i in range(3) for k, r in enumerate(rests[i])}
    seats: list[Any] = []
    stood: list[list[int]] = []
    reads: list[dict[str, Any]] = []
    life.run(3000)
    for v, s in enumerate(where):
        part = max(0, (v - plan.first) // plan.then + 1)
        life.run(3 * TAP + int(wait[v, 0]))
        stood.append([])
        for k, i in enumerate(i for cycle in order[v] for i in cycle):
            r = life.stands
            stood[-1].append(ears.index(life.ear_of[r]) if r in life.ear_of else -1)
            end = plan.first + part * plan.then
            if k == 5 and v >= end - plan.last:
                reads.append({"v": v, "hits": now(life, cues, seed + 10**6)})
            life.touch(cues[i], f"{s}{i}:cue")
            life.run(GAP - 2)
            life.touch(rests[i][lives[part][s][i]], f"{s}{i}")
            life.run(int(wait[v, k + 1]))
        if v == plan.first + part * plan.then - 1:
            seats.append([[ears.index(e), sorted(which[life.witness[u][1:]]
                                                 for u, w in life.says.items() if w[e] > 0)]
                          for e in ears if e not in life.free])  # fmt: skip
    said = {u: list(which[w[1:]]) for u, w in life.witness.items()}
    return {
        "cues": cues, "rests": rests, "lives": lives, "changes": changes, "where": where,
        "order": order, "stood": stood, "reads": reads, "seats": seats, "alive": len(life.at),
        "births": [[s.t, s.label, s.died, len(s.fired)] for s in life.sparks],
        "taken": [[round(t), ears.index(e), [said[u] for u in on]] for t, e, on in life.taken],
        "gone": [[round(t), ears.index(e)] for t, e in life.gone],
        "strained": [[t, ears.index(e), said[u]] for t, e, u in life.strained],
        "bent": [[round(t), ears.index(e), said.get(a), said[b]] for t, e, a, b in life.bent],
        "twins": [[round(t), ears.index(a), ears.index(b)]
                  for t, a, b in getattr(life, "twins", [])],
        "hz": seconds(life.rate),
    }  # fmt: skip


def job(args: tuple[int, str, str]) -> dict[str, Any]:
    seed, arm, part = args
    return {"seed": seed, "arm": arm, "part": part, **live(seed, arm, PLANS[part])}


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """For the end of every stretch (0: before any change):
    all_k: every scene of now has a seat; it_k: the scene that changed has one; same_k: the one it
    had before; many_k: seats taken; dead_k: of those, with what is no scene's now
    stands_k: in the visits read, one of the seats of the scene goes at the last cue
    first_k, odd_k: the rest of now comes most, of the three this cue ever has; odd: changed cue"""
    plan, q = PLANS[row["part"]], {}
    at = [[(e, {tuple(p) for p in on}) for e, on in x] for x in row["seats"]]
    for k, seats in enumerate(at):
        sets = [{(i, r) for i, r in enumerate(x)} for x in row["lives"][k]]
        of = [[e for e, on in seats if on == x] for x in sets]
        q[f"all_{k}"] = float(all(of))
        q[f"many_{k}"] = float(len(seats))
        q[f"dead_{k}"] = float(sum(on not in sets for _, on in seats))
        s, odd = row["changes"][k - 1] if k else (-1, -1)
        if k:
            before = [e for e, on in at[k - 1]
                      if on == {(i, r) for i, r in enumerate(row["lives"][k - 1][s])}]  # fmt: skip
            q[f"it_{k}"] = float(bool(of[s]))
            q[f"same_{k}"] = float(bool(set(of[s]) & set(before)))
        end = plan.first + k * plan.then
        firsts, odds, stands = [], [], []
        for r in row["reads"]:
            if not end - plan.last <= r["v"] < end:
                continue
            here = row["where"][r["v"]]
            stands.append(row["stood"][r["v"]][5] in of[here])
            came = np.array(r["hits"], float)[:, :, 0] / TRIES
            for i in range(3):
                gain = []
                for x in range(3):
                    rest = row["rests"][i][x]
                    others = [j for j in range(3) if rest not in row["rests"][j]]
                    c = came[:, list(rest)].mean(1)
                    gain.append(c[i] - (c[others].mean() if others else 0.0))
                best = [x for x in range(3) if gain[x] > max(gain) - 1e-9]
                hit = (row["lives"][k][here][i] in best) / len(best)
                firsts.append(hit)
                if (here, i) == (s, odd):
                    odds.append(hit)
        q[f"stands_{k}"], q[f"first_{k}"] = float(np.mean(stands)), float(np.mean(firsts))
        if odds:
            q[f"odd_{k}"] = float(np.mean(odds))
    for name in ("all", "it", "same", "stands", "first", "odd", "many", "dead"):
        half = plan.times // 2
        for part, ks in (("early", range(1, half + 1)), ("late", range(half + 1, plan.times + 1))):
            x = [q[f"{name}_{k}"] for k in ks if f"{name}_{k}" in q]
            if x:
                q[f"{name}_{part}"] = float(np.mean(x))
    q |= {"alive": float(row["alive"]), "bent": float(len(row["bent"])),
          "gone": float(len(row["gone"])), "max_hz": max(row["hz"])}  # fmt: skip
    return q


def whole(row: dict[str, Any]) -> dict[str, float]:
    """The quantities every life has. In 20 visits the changed scene may not come even once, and
    then that one stretch has no ``odd``; the means over early and late stretches stay."""
    lone = {f"odd_{k}" for k in range(1, PLANS[row["part"]].times + 1)}
    return {k: x for k, x in quantities(row).items() if k not in lone}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawTextHelpFormatter)  # fmt: skip
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--part", choices=PLANS, default="often")
    p.add_argument("--seeds", type=int, nargs=2, default=[9460, 9476], help="first, last + 1")
    p.add_argument("--arms", nargs="*", choices=ARMS)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from the raw rows")
    p.add_argument("--recount", action="store_true", help="no new lives: read the raw rows there")
    a = p.parse_args()
    raw_file = a.out / "raw.jsonl.gz"
    if a.check:
        with gzip.open(raw_file, "rt") as f:
            rows = [json.loads(x) for x in f]
        again = json.loads(json.dumps(analyse(rows, whole)))
        if again != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match the raw rows")
        print("summary.json matches the raw rows")
        return
    arms, seeds = tuple(a.arms or PLANS[a.part].arms), list(range(*a.seeds))
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    if a.recount:
        with gzip.open(raw_file, "rt") as f:
            rows = [json.loads(x) for x in f]
        if [(r["seed"], r["arm"]) for r in rows] != [(x, arm) for x in seeds for arm in arms]:
            raise SystemExit("the raw rows are of other seeds or arms")
    else:
        with Pool(a.jobs) as pool:
            for got in pool.imap(job, [(x, arm, a.part) for x in seeds for arm in arms]):
                rows.append(got)
                print(f"seed {got['seed']} {got['arm']} done", flush=True)
        with gzip.open(raw_file, "wt") as f:
            f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    summary = json.loads(json.dumps(analyse(json.loads(json.dumps(rows)), whole)))
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    git = ["git", "rev-parse", "--short", "HEAD"]
    commit = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    full = a.out.resolve()
    where = str(full.relative_to(ROOT)) if full.is_relative_to(ROOT) else str(full)
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "scene-or-rule",
        "agent": "claude-duet",
        "command": f"python research/scene-or-rule/code/often.py --out {where} --part {a.part} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --arms {' '.join(arms)}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {"part": a.part, **vars(PLANS[a.part]),
                   "ways": {n: asdict(w) for n, w in WAYS.items()}, "topology": "the seed"},
        "metrics": flat(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }  # fmt: skip
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
