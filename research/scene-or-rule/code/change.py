"""Experiment 1: no scene is ever announced, and midway something changes. Is it another scene, or
has the rule of a scene changed?

    python research/scene-or-rule/code/change.py --out OUT --seeds 9400 9420
    python research/scene-or-rule/code/change.py --out OUT --check      # recompute from raw

The life of research/context-in-field's experiment 12: four scenes, three cues, a cue has two
rests, any two scenes agree on one cue. After ``first`` visits one of four things happens:

same   nothing;
rule   one cue of scene 0 has a rest from now on that nothing had before;
new    a fifth scene comes too. It agrees with scene 0 on one cue, as the four do with each other;
twin   a fifth scene comes too, which is what scene 0 becomes in ``rule``; but scene 0 still comes.

In ``rule`` and ``twin`` what comes first is the very same. Only that the old rule comes again
tells them apart.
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
from clue import Clued, Clues, now
from exp1 import TRIES  # research/context-in-field/code
from run import analyse, flat, seconds  # research/rule-reversal/code
from scene import GAP, TAP, stimuli, unheard
from seats import NEAR

ROOT = Path(__file__).resolve().parents[3]
WORLDS = ("same", "rule", "new", "twin")
SHAPES: dict[str, Any] = {
    "bend": Bending(),
    "stay": Bending(later=0.0),  # the seat changes, but nothing is done to what was remembered
    "give": Bending(need=0),  # whatever differs is another scene, as in context-in-field
    "asis": Bending(need=0, speak=0.55),  # context-in-field's experiment 12 to the letter
    "hasty": Bending(need=1),  # whatever fits but for one pair is a changed rule, at once
    "blind": Clues(clue=False),  # nothing can ever start a ring
}
ARMS = {f"{s}_{w}": (s, w) for s in SHAPES for w in WORLDS}


@dataclass(frozen=True)
class Plan:
    first: int
    then: int
    arms: tuple[str, ...]


PLANS = {
    "change": Plan(160, 140, ("bend_same", "bend_rule", "bend_new", "bend_twin", "stay_rule",
                              "give_rule", "asis_rule", "hasty_twin")),
}  # fmt: skip


def world(seed: int, kind: str, plan: Plan) -> tuple[list[Any], list[int], int]:
    """The pairs (row 3s + i: cue i in scene s; scene 4 is what is new), the scene of every visit,
    and which cue changes."""
    pairs, places = stimuli(seed, 4, True)
    rng = np.random.default_rng([seed, 210])
    odd = int(rng.integers(3))
    rests = [r for _, r in unheard(seed, pairs, places)]
    fifth = [
        (pairs[i][0], rests[i] if (i == odd) != (kind == "new") else pairs[i][1]) for i in range(3)
    ]
    where = rng.integers(0, 4, plan.first).tolist()
    late = rng.integers(0, 5 if kind in ("new", "twin") else 4, plan.then).tolist()
    where += [4 if kind == "rule" and s == 0 else s for s in late]
    return pairs + fifth, where, odd


def live(seed: int, name: str, plan: Plan) -> dict[str, Any]:
    shape, kind = SHAPES[ARMS[name][0]], ARMS[name][1]
    pairs, where, odd = world(seed, kind, plan)
    rng = np.random.default_rng([seed, 211])
    order = [[rng.permutation(3).tolist() for _ in range(2)] for _ in where]
    wait = rng.integers(900, 1500, (len(where), 7))
    total = 3000 + int(wait.sum()) + len(where) * (3 * TAP + 6 * (NEAR + GAP + 2))
    life: Any = (Bent if isinstance(shape, Bending) else Clued)(seed, shape, total, seed)
    cues, ears = [p[0] for p in pairs[:3]], list(life.ears)
    kept: list[Any] = []

    def seats() -> list[Any]:
        """Which pairs every seat that is taken says are its own."""
        has = {e: [life.witness[u][1:] for u, w in life.says.items() if w[e] > 0] for e in ears}
        return [[ears.index(e), has[e]] for e in ears if e not in life.free]

    stood: list[list[int]] = []
    reads: list[dict[str, Any]] = []
    life.run(3000)
    for v, s in enumerate(where):
        if v == plan.first and isinstance(life, Bent):
            kept.append(seats())
        life.run(3 * TAP + int(wait[v, 0]))
        stood.append([])
        for k, i in enumerate(i for cycle in order[v] for i in cycle):
            r = life.stands
            stood[-1].append(ears.index(life.ear_of[r]) if r in life.ear_of else -1)
            if k in (0, 5) and v >= plan.first - 40:
                reads.append({"v": v, "k": k, "hits": now(life, cues, seed + 10**6)})
            cue, rest = pairs[i + 3 * s]
            life.touch(cue, f"{s}{i}:cue")
            life.run(GAP - 2)
            life.touch(rest, f"{s}{i}")
            life.run(int(wait[v, k + 1]))
    row = {
        "pairs": pairs, "where": where, "order": order, "odd": odd, "first": plan.first,
        "stood": stood, "reads": reads, "alive": len(life.at),
        "births": [[s.t, s.label, s.died, len(s.fired)] for s in life.sparks],
        "hz": seconds(life.rate),
    }  # fmt: skip
    if isinstance(life, Bent):
        row["seats"] = [*kept, seats()]
        said = {u: w[1:] for u, w in life.witness.items()}
        row["taken"] = [[round(t), ears.index(e), [said[u] for u in on]] for t, e, on in life.taken]
        row["gone"] = [[round(t), ears.index(e)] for t, e in life.gone]
        row["strained"] = [[t, ears.index(e), said[u]] for t, e, u in life.strained]
        row["bent"] = [[round(t), ears.index(e), said.get(a), said[b]] for t, e, a, b in life.bent]
    return row


def job(args: tuple[int, tuple[str, ...], str]) -> list[dict[str, Any]]:
    seed, arms, part = args
    return [{"seed": seed, "arm": a, **live(seed, a, PLANS[part])} for a in arms]


def firsts(hits: np.ndarray, pairs: list[Any], here: int) -> list[float]:
    """For each cue: does its rest of scene ``here`` come most by the time it is due, of all the
    rests this cue ever has? (rule-reversal's ``reading``, cue by cue.)"""
    n = len(pairs) // 3
    has = [[tuple(pairs[3 * s + i][1]) for s in range(n)] for i in range(3)]
    early, out = hits[:, :, 0], []
    for i, mine in enumerate(has):
        gain = {}
        for rest in mine:
            rows = [j for j in range(3) if rest not in has[j]]
            came = early[:, list(rest)].mean(1)
            gain[rest] = came[i] - came[rows].mean()
        best = [r for r, g in gain.items() if g > max(gain.values()) - 1e-9]
        out.append((mine[here] in best) / len(best))
    return out


def verdict(row: dict[str, Any], pairs: list[Any]) -> dict[str, float]:
    """What the seats say at the end. moved: the seat that had scene 0 has the changed or new scene
    now ("its rule has changed"); apart: another seat has that one ("it is another scene");
    keeps: scene 0 still has a seat; others: how many of scenes 1 to 3 have one; many: seats;
    grew: how many more than before the change.
    right: is it what happened? In ``rule`` that is moved and not keeps, in ``new`` and ``twin``
    apart and keeps, in ``same`` keeps; in ``rule`` and ``same`` no seat more than before; and
    always all of the others. (Until PR 380's review the seats that came on top weren't looked at.)
    lean: right, and in ``new`` and ``twin`` one seat more at most, too."""
    sets = [set(pairs[3 * s : 3 * s + 3]) for s in range(len(pairs) // 3)]
    was, end = ([(e, {(tuple(c), tuple(r)) for c, r in on}) for e, on in x] for x in row["seats"])
    of = [e for e, on in was if on == sets[0]]
    kind = ARMS[row["arm"]][1] if "arm" in row else ""
    q = {"moved": float(any(on == sets[4] and e in of for e, on in end)),
         "apart": float(any(on == sets[4] and e not in of for e, on in end)),
         "keeps": float(any(on == sets[0] for _, on in end)),
         "others": float(np.mean([any(on == x for _, on in end) for x in sets[1:4]])),
         "ready": float(all(any(on == x for _, on in was) for x in sets[:4])),
         "many": float(len(end)), "grew": float(len(end) - len(was))}  # fmt: skip
    good = {"rule": q["moved"] and not q["apart"] and not q["keeps"],
            "same": q["keeps"]}.get(kind, q["apart"] and not q["moved"] and q["keeps"])  # fmt: skip
    good = bool(good) and q["others"] == 1.0 and (kind in ("new", "twin") or q["grew"] <= 0)
    return q | {"right": float(good), "lean": float(good and q["grew"] <= 1)}


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """Before the change every scene has the ear that stood most often at the last cue of its
    last 80 visits' worth. Then: ``old`` = scenes 1 to 3 (and 0 where it still comes), ``it`` =
    the changed or new scene (in ``same``: scene 0). it_old: share of visits, of the last 80, at
    whose last cue the ear that was scene 0's stands in it; it_new: an ear that was nobody's;
    it_other: one of another scene; old_stay: its own ear stands in an old scene. first_*: the
    right rest first at the last cue; *_odd: the cue that changes, *_kept: the two others;
    early: in the first 8 visits to it, mid: 9 to 16. own: do ``it`` and scene 0 have two ears?"""
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    where, stood, start = row["where"], np.array(row["stood"]), row["first"]
    n, odd = len(where), row["odd"]

    def ear(s: int, a: int, b: int) -> int:
        e = [int(stood[v, 5]) for v in range(max(a, 0), b) if where[v] == s and stood[v, 5] >= 0]
        return int(np.bincount(e).argmax()) if e else -9

    was = {s: ear(s, start - 80, start) for s in range(4)}
    it = 4 if 4 in where else 0
    late = range(max(0, n - 80), n)
    q = {"found": float(len(set(was.values()) - {-9}) == 4), "alive": float(row["alive"]),
         "max_hz": max(row["hz"])}  # fmt: skip
    mine = [int(stood[v, 5]) for v in late if where[v] == it]
    q["it_old"] = float(np.mean([e == was[0] for e in mine]))
    q["it_other"] = float(np.mean([e != was[0] and e in was.values() for e in mine]))
    q["it_new"] = float(np.mean([e >= 0 and e not in was.values() for e in mine]))
    q["it_none"] = float(np.mean([e < 0 for e in mine]))
    for name, rows in (("before", range(max(0, start - 40), start)), ("late", late)):
        for s, who in ((0, "s0"), (1, "old"), (2, "old"), (3, "old")):
            got = [stood[v, 5] == was[s] for v in rows if where[v] == s]
            q.setdefault(f"{who}_{name}", 0.0)
            q[f"{who}_{name}"] += float(np.mean(got or [np.nan])) / (1 if who == "s0" else 3)
    end = {s: ear(s, n - 80, n) for s in range(5)}
    q["own"] = float(end[4] != end[0] and end[4] >= 0 and end[0] >= 0)
    nth = {v: k for k, v in enumerate(v for v in range(start, n) if where[v] == it)}
    got: dict[str, list[float]] = {}
    for r in row["reads"]:
        v, s = r["v"], where[r["v"]]
        f = firsts(np.array(r["hits"], float) / TRIES, pairs, s)
        when = "before" if v < start else "late" if v >= n - 80 else ""
        kept = [f[i] for i in range(3) if i != odd]
        if r["k"] == 5:
            if when:
                got.setdefault(f"first_{'it' if s == it else 'old'}_{when}", []).append(np.mean(f))
            if v in nth:
                part = "early" if nth[v] < 8 else "mid" if nth[v] < 16 else ""
                for x in (part, when):
                    if x:
                        got.setdefault(f"odd_{x}", []).append(f[odd])
                        got.setdefault(f"kept_{x}", []).append(np.mean(kept))
        elif when:
            got.setdefault(f"open_{'it' if s == it else 'old'}_{when}", []).append(np.mean(f))
    q |= {k: float(np.mean(v)) for k, v in got.items()}
    if "seats" in row:
        q |= verdict(row, pairs)
        q |= {"gone": float(len(row["gone"])), "bent": float(len(row["bent"]))}
    return {k: v for k, v in q.items() if v == v}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawTextHelpFormatter)  # fmt: skip
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--part", choices=PLANS, default="change")
    p.add_argument("--seeds", type=int, nargs=2, default=[9400, 9420], help="first, last + 1")
    p.add_argument("--arms", nargs="*", choices=ARMS)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from the raw rows")
    a = p.parse_args()
    raw_file = a.out / "raw.jsonl.gz"
    if a.check:
        with gzip.open(raw_file, "rt") as f:
            rows = [json.loads(x) for x in f]
        again = json.loads(json.dumps(analyse(rows, quantities)))
        if again != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match the raw rows")
        print("summary.json matches the raw rows")
        return
    arms, seeds = tuple(a.arms or PLANS[a.part].arms), list(range(*a.seeds))
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    with Pool(a.jobs) as pool:
        for got in pool.imap(job, [(x, arms, a.part) for x in seeds]):
            rows += got
            print(f"seed {got[0]['seed']} done", flush=True)
    with gzip.open(raw_file, "wt") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    summary = json.loads(json.dumps(analyse(json.loads(json.dumps(rows)), quantities)))
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    git = ["git", "rev-parse", "--short", "HEAD"]
    commit = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    full = a.out.resolve()
    where = str(full.relative_to(ROOT)) if full.is_relative_to(ROOT) else str(full)
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "scene-or-rule",
        "agent": "claude-duet",
        "command": f"python research/scene-or-rule/code/change.py --out {where} --part {a.part} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --arms {' '.join(arms)}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {"part": a.part, **vars(PLANS[a.part]),
                   "shapes": {n: asdict(x) for n, x in SHAPES.items()}, "topology": "the seed"},
        "metrics": flat(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }  # fmt: skip
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
