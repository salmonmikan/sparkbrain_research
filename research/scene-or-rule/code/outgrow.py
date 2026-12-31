"""Experiment 3: can a rule that was given up be forgotten, and a scene that is only away be kept?

    python research/scene-or-rule/code/outgrow.py --out OUT --seeds 15000 15016
    python research/scene-or-rule/code/outgrow.py --out OUT --check       # recompute from raw

The world is experiment 2's (``often``): four scenes, and eight times a rule of one of them
changes. After that one scene, drawn by lot, does not come for ``away`` visits; then all four do.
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
from change import ROOT
from clear import Clear, Clearing, beating
from clue import now
from exp1 import SETTLE, TRIES, count, grow, silence  # research/context-in-field/code
from often import Plan, world
from ring import LOOP
from run import analyse, flat, seconds  # research/rule-reversal/code
from scene import GAP, TAP, stimuli
from seats import NEAR
from shed import Shed, Shedding
from steady import Steady, Steadying


@dataclass(frozen=True)
class Away(Plan):
    away: int = 90  # visits without one of the scenes
    back: int = 24  # visits after that; in the first four the scene that was away comes twice
    odd: float = 0.0  # experiment 4: this share of the cues is followed by a rest that is not the
    #                   rule's, one of the two others by lot, though no rule has changed


PLANS = {
    "away": Away(160, 60, 8, 20, ("shed", "keep", "most")),
    # experiment 4: now and then a rest that is not the rule's
    "tenth": Away(160, 60, 8, 20, ("shed", "keep", "steady"), odd=0.1),
    "fifth": Away(160, 60, 8, 20, ("shed",), odd=0.2),
    # experiment 5: the same worlds for the form that does not lose the scene
    "tenth5": Away(160, 60, 8, 20, ("shed", "clear"), odd=0.1),
    "none5": Away(160, 60, 8, 20, ("shed", "clear")),
    "fifth5": Away(160, 60, 8, 20, ("shed", "clear"), odd=0.2),
}
WAYS: dict[str, Shedding] = {
    "shed": Shedding(), "keep": Shedding(row=0), "most": Shedding(row=0, most=10.0),
    "steady": Steadying(), "stay": Steadying(row=0),
    "clear": Clearing(), "plain": Clearing(alone=False),  # experiment 5
}  # fmt: skip
ARMS = [*WAYS, *(f"{w}_calm" for w in WAYS)]  # calm: no rule ever changes


def strength(life: Shed, cues: list[Any], rests: list[Any], scenes: Any) -> list[list[float]]:
    """For every scene and cue: the strongest link of a Spark that joins the cue under a seat with
    this scene to its rest of now (1: as strong as a link is at birth; 0: no such Spark)."""
    g, out = life.g.state(), []
    for scene in scenes:
        want = {(tuple(cues[i]), tuple(rests[i][r])) for i, r in enumerate(scene)}
        ears = [
            e
            for e in life.ears
            if e not in life.free
            and {life.witness[u][1:] for u, w in life.says.items() if w[e] > 0} == want
        ]
        out.append([max([float(g["w"][g["src"] == s.unit].max(initial=0.0)) / life.birth.push
                         for e in ears for s in life.of(e, cues[i], rests[i][r])], default=0.0)
                    for i, r in enumerate(scene)])  # fmt: skip
    return out


def told(life: Shed, cues: list[Any], rests: list[Any], scenes: Any, seed: int) -> list[Any]:
    """For every scene, on frozen copies: only the ring of its seat goes, then each cue comes.
    What the field still says of a scene when nothing has to be recognised or learned first."""
    out = []
    for scene in scenes:
        want = {(tuple(cues[i]), tuple(rests[i][r])) for i, r in enumerate(scene)}
        rings = [
            r
            for r, e in life.ear_of.items()
            if e not in life.free
            and {life.witness[u][1:] for u, w in life.says.items() if w[e] > 0} == want
        ][:1]
        hits = np.zeros((len(cues), 16, 2), int)
        for k in range(TRIES if rings else 0):
            noise = int(np.random.SeedSequence([seed, k]).generate_state(1)[0])
            for i, cue in enumerate(cues):
                one = life.g.frozen(noise, 40 + SETTLE + LOOP)
                silence(life, one, [r for r in life.rings if r not in rings])
                kick = grow._d([0.0]), grow._i(rings), grow._d([10.0])
                one.lib.sim_inject(one.ptr, 1, *kick)
                one.run(SETTLE)
                hits[i] += count(one, cue)
        out.append(hits.tolist())
    return out


def live(seed: int, name: str, plan: Away) -> dict[str, Any]:
    rests, lives, changes = world(seed, plan, name.endswith("_calm"))
    cues = [p[0] for p in stimuli(seed, 4, True)[0][:3]]
    rng = np.random.default_rng([seed, 214])
    turn = plan.first + plan.times * plan.then  # the scene goes away
    n = turn + plan.away + plan.back
    where = rng.integers(0, 4, n)
    gone = int(rng.integers(4))
    others = [s for s in range(4) if s != gone]
    where[turn : turn + plan.away] = np.array(others)[rng.integers(0, 3, plan.away)]
    where[turn + plan.away : turn + plan.away + 4] = [gone, others[0], gone, others[1]]
    order = [[rng.permutation(3).tolist() for _ in range(2)] for _ in range(n)]
    wait = rng.integers(900, 1500, (n, 7))
    total = 3000 + int(wait.sum()) + n * (3 * TAP + 6 * (NEAR + GAP + 2))
    lot = np.random.default_rng([seed, 215])
    odd = lot.random((n, 6)) < plan.odd
    other = lot.integers(1, 3, (n, 6))
    way = WAYS[name.split("_")[0]]
    kind = Clear if isinstance(way, Clearing) else Steady if isinstance(way, Steadying) else Shed
    life = kind(seed, way, total, seed)
    ears = list(life.ears)
    which = {(tuple(cues[i]), tuple(r)): (i, k) for i in range(3) for k, r in enumerate(rests[i])}
    seats: list[Any] = []
    stood: list[int] = []
    knew: list[int] = []  # the ring at the last touch is of a seat that has the rules of now
    alive: list[int] = []
    reads: list[dict[str, Any]] = []
    held: list[list[float]] = []
    asked: list[Any] = []  # just before the scene goes away, just before it comes back
    seen = 0  # visits of the changed scene since it changed
    life.run(3000)
    for v, s in enumerate(where.tolist()):
        part = min(max(0, (v - plan.first) // plan.then + 1), plan.times)
        end = plan.first + part * plan.then
        life.run(3 * TAP + int(wait[v, 0]))
        if v >= plan.first and (v - plan.first) % plan.then == 0 and v < turn:
            seen = 0
        changed = part and s == changes[part - 1][0]
        seen += bool(changed)
        if v in (turn, turn + plan.away):
            asked.append(told(life, cues, rests, lives[part], seed + 2 * 10**6))
        if v == turn + plan.away:
            held = strength(life, cues, rests, lives[part])
        for k, i in enumerate(i for cycle in order[v] for i in cycle):
            r = life.stands
            half = end - plan.last <= v < end and part > plan.times // 2
            if k == 2 and (half or turn + plan.away <= v < turn + plan.away + 4):
                reads.append({"v": v, "third": i, "seen": 0, "late": False,
                              "hits": now(life, cues, seed + 10**6)})  # fmt: skip
            if k == 5:
                stood.append(ears.index(life.ear_of[r]) if r in life.ear_of else -1)
                on = [life.ear_of[x] for x in beating(life) if x in life.ear_of]
                has = {which[life.witness[u][1:]] for u, w in life.says.items()
                       if len(on) == 1 and w[on[0]] > 0}  # fmt: skip
                knew.append(int(has == set(enumerate(lives[part][s]))))
                late = end - plan.last <= v < end
                if late or (changed and v < end and seen <= 8) or v >= turn + plan.away:
                    reads.append({"v": v, "seen": seen if changed and v < end else 0,
                                  "late": late, "hits": now(life, cues, seed + 10**6)})  # fmt: skip
            life.touch(cues[i], f"{s}{i}:cue")
            life.run(GAP - 2)
            rest = (lives[part][s][i] + int(odd[v, k]) * int(other[v, k])) % 3
            life.touch(rests[i][rest], f"{s}{i}")
            life.run(int(wait[v, k + 1]))
        alive.append(len(life.at))
        if v == end - 1 or v in (turn + plan.away - 1, n - 1):
            seats.append([[ears.index(e), sorted(which[life.witness[u][1:]]
                                                 for u, w in life.says.items() if w[e] > 0)]
                          for e in ears if e not in life.free])  # fmt: skip
    said = {u: list(which[w[1:]]) for u, w in life.witness.items()}
    died = {s.t: s.died for s in life.sparks}
    return {
        "cues": cues, "rests": rests, "lives": lives, "changes": changes, "where": where.tolist(),
        "gone_scene": gone, "held": held, "asked": asked,
        "order": order, "stood": stood, "knew": knew, "reads": reads,
        "seats": seats,
        "alive": alive, "births": [[s.t, s.label, s.died, len(s.fired)] for s in life.sparks],
        "taken": [[round(t), ears.index(e), [said[u] for u in on]] for t, e, on in life.taken],
        "gone": [[round(t), ears.index(e)] for t, e in life.gone],
        "bent": [[round(t), ears.index(e), said.get(a), said[b]] for t, e, a, b in life.bent],
        "old": [[t, b, died[b], n] for t, b, n in life.olds],
        "lost": [list(x) for x in life.lost],
        "end": life.g.t, "hz": seconds(life.rate),
    }  # fmt: skip


def job(args: tuple[int, str, str]) -> dict[str, Any]:
    seed, arm, part = args
    return {"seed": seed, "arm": arm, "part": part, **live(seed, arm, PLANS[part])}


def won(row: dict[str, Any], hits: Any, here: int, part: int) -> list[float]:
    """For every cue: does the rest of this scene now come most, of the three it ever has?"""
    came, out = np.array(hits, float)[:, :, 0] / TRIES, []
    for i in range(3):
        gain = []
        for x in range(3):
            rest = row["rests"][i][x]
            others = [j for j in range(3) if rest not in row["rests"][j]]
            c = came[:, list(rest)].mean(1)
            gain.append(c[i] - (c[others].mean() if others else 0.0))
        best = [x for x in range(3) if gain[x] > max(gain) - 1e-9]
        out.append((row["lives"][part][here][i] in best) / len(best))
    return out


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """alive_0, _4, _8: Sparks alive at the end of the stretch after so many changes; grew: from
    the first to the last change; many: seats taken after the last change
    stands, first: in the visits read at the end of stretches 5 to 8, a seat of this scene goes at
    the last touch, the rest of now comes most; third: comes most at the third touch, for the cue
    that this visit has not brought yet
    knows, knows_all: as stands, but a ring whose beat is late goes, too, and with what the seat has
    at that very touch (rows from experiment 5 on): in the same visits, and in every visit from the
    first change on; away_knows: in the first two visits of the scene that was away
    soon, then: the changed cue, visits 1 to 4 and 5 to 8 of its scene after the change; _new,
    _back: to a rest this scene never had, had before
    away_: the scene that was away, in its first two visits after; stay_: the others among them;
    after_first: the visits after those; _held, _lives: how strong the Sparks of the three rules
    are just before it comes back, and how many of the three there are; _told, _before: with only
    the ring of the scene going, the rest of now comes most, just before the scene comes back and
    just before it went away
    away_seat: just before it comes back, a seat has the three rules of the scene that was away
    old_left: share of the Sparks of rules given up still alive ten minutes later (those given up
    at least that long before the end)"""
    plan, q = PLANS[row["part"]], {}
    ends = [plan.first + k * plan.then for k in range(plan.times + 1)]
    turn, start = ends[-1], ends[-1] + plan.away
    for k in (0, plan.times // 2, plan.times):
        q[f"alive_{k}"] = float(row["alive"][ends[k] - 1])
    q["grew"] = q[f"alive_{plan.times}"] - q["alive_0"]
    q["alive_away"] = float(row["alive"][start - 1])
    sets = [[{(i, r) for i, r in enumerate(x)} for x in y] for y in row["lives"]]
    at = [[(e, {tuple(p) for p in on}) for e, on in x] for x in row["seats"]]
    q["many"] = float(len(at[plan.times]))
    q["all"] = float(all(any(on == x for _, on in at[plan.times]) for x in sets[-1]))
    got: dict[str, list[float]] = {}

    def put(name: str, x: float) -> None:
        got.setdefault(name, []).append(x)

    for r in row["reads"]:
        v = r["v"]
        part = min(max(0, (v - plan.first) // plan.then + 1), plan.times)
        here = row["where"][v]
        w = won(row, r["hits"], here, part)
        after = at[part] if v < turn else at[-1]
        stands = float(any(e == row["stood"][v] and on == sets[part][here] for e, on in after))
        if "third" in r:
            who = "" if v < turn else "away_" if here == row["gone_scene"] else "stay_"
            put(f"{who}third", w[r["third"]])
            continue
        if r["late"] and part > plan.times // 2:
            put("stands", stands)
            if "knew" in row:
                put("knows", float(row["knew"][v]))
            put("first", float(np.mean(w)))
        if r["seen"]:
            s, i = row["changes"][part - 1]
            had = {row["lives"][k][s][i] for k in range(part)}
            kind = "back" if row["lives"][part][s][i] in had else "new"
            when = "soon" if r["seen"] <= 4 else "then" if r["seen"] <= 8 else "late"
            put(when, w[i])
            put(f"{when}_{kind}", w[i])
        if start <= v < start + 4:
            who = "away" if here == row["gone_scene"] else "stay"
            put(f"{who}_first", float(np.mean(w)))
            put(f"{who}_stands", stands)
            if "knew" in row:
                put(f"{who}_knows", float(row["knew"][v]))
        elif v >= start + 4:
            put("after_first", float(np.mean(w)))
    for when, scenes in zip(("before", "told"), row["asked"], strict=True):
        for s, hits in enumerate(scenes):
            who = "away" if s == row["gone_scene"] else "stay"
            put(f"{who}_{when}", float(np.mean(won(row, hits, s, plan.times))))
    for s, x in enumerate(row["held"]):
        put("away_held" if s == row["gone_scene"] else "stay_held", float(np.mean(x)))
        put("away_lives" if s == row["gone_scene"] else "stay_lives", np.mean(np.array(x) > 0))
    q["away_seat"] = float(any(on == sets[-1][row["gone_scene"]] for _, on in at[-2]))
    q |= {k: float(np.mean(x)) for k, x in got.items()}
    if "knew" in row:
        q["knows_all"] = float(np.mean(row["knew"][ends[0] : turn]))
    ten = 600_000
    old = [(d is not None and d < t + ten) for t, _, d, _ in row["old"] if t + ten < row["end"]]
    if old:
        q["old_left"] = 1.0 - float(np.mean(old))
        q["old_right"] = float(np.mean([n for *_, n in row["old"]]))
    return q | {"bent": float(len(row["bent"])), "max_hz": max(row["hz"])}


SOME = {"back", "new", "old"}  # what these name need not happen in every life


def whole(row: dict[str, Any]) -> dict[str, float]:
    return {k: x for k, x in quantities(row).items() if not SOME & set(k.split("_"))}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawTextHelpFormatter)  # fmt: skip
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--part", choices=PLANS, default="away")
    p.add_argument("--seeds", type=int, nargs=2, default=[15000, 15016], help="first, last + 1")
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
        "command": f"python research/scene-or-rule/code/outgrow.py --out {where} --part {a.part} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --arms {' '.join(arms)}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {"part": a.part, **asdict(PLANS[a.part]),
                   "ways": {n: asdict(w) for n, w in WAYS.items()}, "topology": "the seed"},
        "metrics": flat(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }  # fmt: skip
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
