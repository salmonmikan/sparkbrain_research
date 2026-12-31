"""Do the places for new links run out, and does giving them back let new orders in?

    python research/link-seats/code/full.py --out DIR --topologies 14001 14100
    python research/link-seats/code/full.py --out DIR --check    # from raw.npz

A field 48 wide in which links grow. Six places are chosen on it. Before the last order (three of
the places) is taught, ``earlier`` orders of the other three were taught, one after the other;
a life with fewer of them waits the rest of the time, so that every life is as old. The field is
looked at just before and just after the last order: which places' own units fire when a place is
poked. How far an order went in is its lead: the taught way minus the opposite way. That a field
gets easier to light up as a whole does not raise the lead. Lines: ../notes/exp1_plan_*.md.
"""

# ruff: noqa: E402, I001 -- seats comes first: it finds the folders of the others
from __future__ import annotations

import argparse
import dataclasses
import itertools
import json
import math
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import seats
from seats import grow, keep, order

import amount
from fast import FastLive
from grown import WIDE
from rule import UsePlasticity
from sparkbrain.runtime import poke

WIDTH, PLACES, FAR = 48, 6, 26  # FAR: a spike gets further than this too late to be "before"
PHYSICS = order.FieldPhysics(inhibition=2.0, width=WIDTH)
RULE = dataclasses.replace(WIDE, idle_use=0.1)  # own firing counts for fading only (exp4 f10)
CYCLES, REST_MS, SLOTS, SETTLE_MS = 20, 5000, 8, 3000
SLOT_MS = CYCLES * 500 + REST_MS
LOOKS, WITHIN_MS = 20, 120
MIN_GROUP, NEEDED, LEVEL = 4, 40, 1 - 0.05 / 3
EARLIER = (0, 1, 8)
FULL, SMALL = 0.9, 0.10  # the lines: units with no place left; too little to call it help
#        most, share, lot
ARMS = {
    "once": (8, 0.0, False),  # grow.py: a place is taken for life
    "back": (8, 0.01, False),  # a link faded to 1% of its first weight gives its place back
    "lot": (8, 0.01, True),  # as many places come back, of links drawn by lot
    "open": (100_000, 0.0, False),  # places without end
}


# ---------------------------------------------------------------- the six places


def hits(args: tuple[int, int]) -> np.ndarray:
    """(poke position or none, unit): how often it fires within 30 ms, before any learning."""
    topology, seed = args
    f = order.Field(PHYSICS, seed, 5000 + LOOKS * 200 + 300, topology)
    f.run(5000)
    out = np.zeros((46, f.n))
    for _ in range(LOOKS):
        for p in range(46):
            b = f.branch()
            if p < 45:
                b.inject(poke(range(p, p + 4)))
            out[p, np.unique(b.run(30)[1])] += 1
        f.run(200)
    return out / LOOKS


def pick(h: np.ndarray, topology: int, draws: int = 4000) -> tuple[int, list[int], list[Any]]:
    """Places at least 5 columns apart, each with units of its own (receptors left out); of
    ``draws`` sets drawn by lot the one whose smallest group is largest."""
    d = h[:45] - h[45]
    ok = np.flatnonzero((d > 0.5).sum(1) >= 6)
    rng = np.random.default_rng(topology)
    best: tuple[int, list[int], list[Any]] = (0, [], [])
    for _ in range(draws):
        left, at = ok.copy(), []
        while len(at) < PLACES and len(left):
            at.append(int(rng.choice(left)))
            left = left[abs(left - at[-1]) >= 5]
        if len(at) < PLACES:
            continue
        at = sorted(at)
        own = []
        for i, p in enumerate(at):
            u = np.flatnonzero((d[p] > 0.5) & (d[p] - np.delete(d[at], i, 0).max(0) > 0.3))
            own.append(u[u >= WIDTH])
        if min(map(len, own)) > best[0]:
            best = (min(map(len, own)), at, own)
    return best


# ---------------------------------------------------------------- one life


def look(seed: int, topology: int, at: list[int], own: list[Any], live: Any) -> np.ndarray:
    """(poked place, place): share of its units that fire 5 to 120 ms after the poke, in a copy
    of the field that learns nothing."""
    old, new = keep.learned(live, topology, PHYSICS)
    f = order.Field(PHYSICS, 3_000_000 + seed, 10_000 + LOOKS * 300 + 300, topology, new)
    pairs = zip(f.src.tolist(), f.dst.tolist(), f.w, strict=True)
    f.w = np.array([old.get((s, t), x) for s, t, x in pairs])
    order.lib().sim_weights(f.ptr, order._d(f.w))
    f.run(10_000)
    out = np.zeros((PLACES, PLACES))
    for _ in range(LOOKS):
        for p in range(PLACES):
            b = f.branch()
            b.inject(poke(range(at[p], at[p] + 4)))
            t, u = b.run(WITHIN_MS)
            fired = np.zeros(f.n, bool)
            fired[u[t - f.t > 5]] = True
            out[p] += [fired[g].mean() for g in own]
        f.run(300)
    return out / LOOKS


def orders(seed: int, topology: int, at: list[int]) -> tuple[np.ndarray, np.ndarray]:
    """The last order, and the SLOTS earlier ones among the other three places."""
    rng = np.random.default_rng([8, seed, topology])
    for _ in range(1000):
        p = rng.permutation(PLACES)
        last, others = p[:3], np.sort(p[3:])
        steps = [abs(at[a] - at[b]) for a, b in itertools.pairwise(last)]
        if max(steps) <= FAR:
            before = rng.permutation(list(itertools.permutations(others)))
            return last, np.concatenate([before, before])[:SLOTS]
    raise RuntimeError("no three places are close enough")


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    seed, topology, arm, earlier, at, own = args
    return one_life(seed, topology, earlier, at, own, ARMS[arm])


def one_life(
    seed: int,
    topology: int,
    earlier: int,
    at: list[int],
    own: list[Any],
    places: tuple[int, float, bool],
    pause_ms: int = 0,
    home: bool = False,
    use_tau_ms: float = math.inf,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Two looks, two counts of places, the last order, the one taught just before it.
    ``pause_ms`` without input come right before the last order (experiment 2)."""
    most, share, lot = places
    seats.install()
    ref = order.Field(PHYSICS, 0, 1, topology)
    ms = SETTLE_MS + (SLOTS + 1) * SLOT_MS + pause_ms
    live = FastLive(PHYSICS, 1_000_000 + seed, UsePlasticity(WIDE), ms, topology)
    grow.use(live, ref.src, ref.dst, ref.w, grow.Growth(most=most), seed, WIDTH)
    live.lib.sim_apart(live.ptr)
    seats.use(live, share, lot, seed)
    seats.reopen(live, home, use_tau_ms)
    live.switch(RULE)
    last, before = orders(seed, topology, at)
    live.run(SETTLE_MS)
    looks, counts = [], []

    def see() -> None:
        looks.append(look(seed, topology, at, own, live))
        births, back, refused = seats.seen(live)
        alive = len(keep.learned(live, topology, PHYSICS)[1])
        counts.append([(births >= 8).mean(), births.sum(), back, refused, alive])

    for slot in range(SLOTS + 1):
        if slot == SLOTS:
            live.run(pause_ms)
            see()
        taught = last if slot == SLOTS else before[slot] if slot >= SLOTS - earlier else []
        kicks = [
            (40.0 * i, r, c)
            for i, p in enumerate(taught)
            for _, r, c in poke(range(at[p], at[p] + 4))
        ]
        for _ in range(CYCLES):
            if kicks:
                live.inject(kicks)
            live.run(500)
        live.run(REST_MS)
    see()
    return np.array(looks), np.array(counts), last, before[-1]


# ---------------------------------------------------------------- all wirings


def find(pool: Any, topologies: range, jobs: int, needed: int) -> dict[int, Any]:
    """The first ``needed`` wirings on which six places can be found."""
    found: dict[int, tuple[list[int], list[Any]]] = {}
    for k in range(0, len(topologies), 2 * jobs):
        some = topologies[k : k + 2 * jobs]
        seen = pool.map(hits, [(t, s) for t in some for s in (900, 901, 902)], chunksize=1)
        for i, t in enumerate(some):
            size, at, own = pick(np.mean(seen[3 * i : 3 * i + 3], 0), t)
            if size >= MIN_GROUP:
                found[t] = at, own
        if len(found) >= needed:
            break
    if len(found) < needed:
        raise SystemExit(f"only {len(found)} of the {needed} wirings needed: no verdict")
    return {t: found[t] for t in sorted(found)[:needed]}


def collect(topologies: range, seed: int, jobs: int, needed: int) -> dict[str, np.ndarray]:
    with Pool(jobs) as pool:
        found = find(pool, topologies, jobs, needed)
        use = list(found)
        todo = [(seed, t, a, e, *found[t]) for t in use for a in ARMS for e in EARLIER]
        got = pool.map(life, todo, chunksize=1)
    shape = (len(use), len(ARMS), len(EARLIER))
    raw = {
        k: np.array([g[i] for g in got]).reshape(*shape, *got[0][i].shape)
        for i, k in enumerate(("looks", "counts", "last", "before"))
    }
    tried = max(use) - topologies[0] + 1
    return raw | {
        "wiring": np.array(use),
        "tried": np.array(tried),
        "at": np.array([found[t][0] for t in use]),
    }


def way(m: np.ndarray, o: np.ndarray) -> float:
    """How often the order o runs in m: its two steps and first place to last, averaged."""
    a, b, c = o
    return float(m[a, b] + m[b, c] + m[a, c]) / 3


def lead(m: np.ndarray, o: np.ndarray) -> float:
    return way(m, o) - way(m.T, o)


def summarise(raw: dict[str, np.ndarray]) -> dict[str, Any]:
    """Every wiring is one value; t intervals over wirings."""
    looks, last, before = raw["looks"], raw["last"], raw["before"]
    shape = looks.shape[:3]
    new, old, there, lit = (np.zeros((*shape, 2)) for _ in range(4))
    off = ~np.eye(PLACES, dtype=bool)
    for i in np.ndindex(shape):
        for k in range(2):
            m = looks[(*i, k)]
            new[(*i, k)], old[(*i, k)] = lead(m, last[i]), lead(m, before[i])
            there[(*i, k)], lit[(*i, k)] = way(m, last[i]), m[off].mean()
    gain = new[..., 1] - new[..., 0]
    out: dict[str, Any] = {"wirings": shape[0], "tried": int(raw["tried"])}
    for a, arm in enumerate(ARMS):
        for e, n in enumerate(EARLIER):
            k = f"{arm}_{n}"
            out[f"gain_{k}"] = amount.interval(gain[:, a, e], LEVEL)
            out[f"reach_{k}"] = amount.interval((there[..., 1] - there[..., 0])[:, a, e], LEVEL)
            out[f"lit_{k}"] = round(float(lit[:, a, e, 0].mean()), 4)
            if n:
                out[f"old_{k}"] = amount.interval(old[:, a, e, 0], LEVEL)
                out[f"old_after_{k}"] = amount.interval(old[:, a, e, 1], LEVEL)
            full, taken, back, refused, alive = raw["counts"][:, a, e, 0].mean(0)
            out[f"full_{k}"] = round(float(full), 4)
            some = {"taken": taken, "back": back, "refused": refused, "alive": alive}
            out |= {f"{name}_{k}": round(float(x), 1) for name, x in some.items()}
    arm, at = {k: i for i, k in enumerate(ARMS)}, {n: i for i, n in enumerate(EARLIER)}
    pairs = {f"closes_{n}": gain[:, 0, at[0]] - gain[:, 0, at[n]] for n in EARLIER[1:]}
    for name in ("back", "lot", "open"):
        for n in EARLIER[1:]:
            pairs[f"{name}_helps_{n}"] = gain[:, arm[name], at[n]] - gain[:, 0, at[n]]
        pairs[f"{name}_keeps"] = old[:, arm[name], at[1], 1] - old[:, 0, at[1], 1]
    for name, x in pairs.items():
        out[name] = amount.interval(x, LEVEL)
        out[f"up_{name}"], out[f"down_{name}"] = int((x > 0).sum()), int((x < 0).sum())
        out[f"sign_p_{name}"] = amount.sign_p(out[f"up_{name}"], out[f"down_{name}"])
    return out | {"verdict": judge(out)}


def judge(out: dict[str, Any]) -> dict[str, Any]:
    """The lines of the plan."""
    runs_out = out["full_once_8"] >= FULL
    closes = out["closes_8"][1] > 0
    said: dict[str, Any] = {"runs_out": runs_out, "closes": closes}
    for name in ("back", "open"):
        _, low, high = out[f"{name}_helps_8"]
        said[name] = "helps" if low > 0 else "does not" if high < SMALL else "undecided"
    if not (runs_out and closes):
        said["answer"] = "keeps learning" if out["closes_8"][2] < SMALL else "open"
    elif said["back"] == "helps":
        said["answer"] = "places are the limit, and giving back helps"
    elif said["back"] == said["open"] == "does not":
        said["answer"] = "places run out, but they are not the limit"
    else:
        said["answer"] = "open"
    return said


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--topologies", type=int, nargs=2, default=[14001, 14121], help="first, last+1")
    p.add_argument("--seed", type=int, default=5100)
    p.add_argument("--needed", type=int, default=NEEDED)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    a = p.parse_args()
    if a.check:
        with np.load(a.out / "raw.npz") as z:
            again = json.loads(json.dumps(summarise(dict(z))))
        if again != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    raw = collect(range(*a.topologies), a.seed, a.jobs, a.needed)
    np.savez_compressed(a.out / "raw.npz", **raw)
    summary = summarise(raw)
    where = order.exp1.shown(a.out)
    ends = f"--topologies {a.topologies[0]} {a.topologies[1]} --seed {a.seed} --needed {a.needed}"
    config = {"arms": ARMS, "earlier": EARLIER, "cycles": CYCLES, "rest_ms": REST_MS}
    config |= {"slots": SLOTS, "level": LEVEL, "inhibition": 2.0, "width": WIDTH, "looks": LOOKS}
    order.record(a.out, summary, {
        "theme": "link-seats",
        "command": f"python research/link-seats/code/full.py --out {where} {ends}",
        "seeds": [a.seed],
        "config": config,
        "raw": [f"{where}/raw.npz"],
    })  # fmt: skip
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
