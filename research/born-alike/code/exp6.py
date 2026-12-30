"""born-alike, experiment 6: with every property free at once, do kinds of Sparks arise?

    python code/exp6.py --out results/exp6        (from research/born-alike)

In ``all`` the side, the hold time, the threshold and the partners on both ends of a Spark follow
its own experience, together. ``lot``: the same sides and hold times, dealt to other Sparks, and
partners drawn by lot. ``plus``: all push, hold 18 ms and keep the partners they are born with (only
the thresholds move, as everywhere in the field). ``two``: as ``plus``, but half of the Sparks, by
lot, hold down from birth on: two kinds made by hand, to see whether they are found.

Three places are touched fast or slowly, in an order drawn by lot. Then seven works of each Spark
are measured, and it is asked whether the Sparks fall into kinds, and which property carries which
work. Plan and lines: ../notes/exp6_plan_20261231.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))

from alike import GRID, KINDS, SLOW, _labs, answers, live, wiring  # noqa: E402
from exp1 import LAB, Raw, corr  # noqa: E402
from exp2 import OWN  # noqa: E402
from exp4 import ROOM  # noqa: E402
from exp5 import PLACES  # noqa: E402
from field import Net, Rule, State  # noqa: E402

ARMS = ("all", "lot", "plus", "two")
CHOICE = replace(ROOM, drop_out=1)
REACH = (128, 112)
ROUNDS = 80  # of the six touches: 4 minutes
STIMULI = (((), 0.0), *((p, s) for p in PLACES for s in (0.0, SLOW)))
WORKS = ("fired", "select", "when", "width", "pace", "at_rest", "in_answer")
CARRIERS = ("inputs", "outputs", "side", "hold", "threshold")
EVEN, ODD = LAB[::2], LAB[1::2]
COUNTS = (2, 3, 4, 5)  # numbers of kinds that are tried
BURST = 4
GAP = 0.5  # kinds: between them at most half as many Sparks as in each


def push(w: Net, s: State, seeds: Any) -> np.ndarray:
    """2 x Sparks, in spikes of the grid within 60 ms: what a burst of 4 extra spikes of this one
    Spark (5 ms apart) adds or holds down, in a field at rest and right after a fast touch (mean
    of the places). A single spike of most Sparks does nothing that can be seen, so with one spike
    even Sparks made to push and to hold down look alike (pilot)."""
    total = np.zeros((2, KINDS))
    for f in _labs(w, s, seeds):
        for place in ((), *PLACES):
            start = f.clone()
            if place:
                start.poke(place)
            without = start.clone().run(60)[GRID].sum()
            for i, u in enumerate(w.born):
                c, spikes = start.clone(), 0.0
                for _ in range(BURST):
                    c.kick(int(u))
                    spikes += c.run(5)[GRID].sum()
                spikes += c.run(60 - 5 * BURST)[GRID].sum()
                total[int(bool(place)), i] += (spikes - without) / (len(PLACES) if place else 1)
    return total / len(seeds)


def works(w: Net, s: State, seeds: Any) -> tuple[np.ndarray, np.ndarray]:
    """7 x Sparks: how much it fires in the 240 ms after a touch (square root); which part of that
    falls to its best place; when; over how long; how much it prefers slow strokes to fast touches;
    what a burst of it does to a field at rest and to the answer to a touch (both arcsinh).
    And 3 x Sparks: which part of its firing falls to each place."""
    x = answers(w, s, seeds, stimuli=STIMULI).mean(0)[1:][..., w.born]
    at = (np.arange(12) * 20 + 10)[None, :, None]
    n = x.sum((0, 1))
    each = (x[::2] + x[1::2]).sum(1)
    place = (each + 1 / 3) / (n + 1)
    when = ((x * at).sum((0, 1)) + 120) / (n + 1)
    width = np.sqrt((x * (at - when) ** 2).sum((0, 1)) / (n + 1))
    pace = (x[1::2].sum((0, 1)) - x[::2].sum((0, 1))) / (n + 1)
    pushes = np.arcsinh(push(w, s, seeds[:4]))
    return np.stack([np.sqrt(n), place.max(0), when, width, pace, *pushes]), place


def dealt(w: Net, s: State, what: str, turn: np.ndarray) -> State:
    """The state in which Spark i has this one property of Spark ``turn[i]``."""
    if what in ("inputs", "outputs"):
        here, there = (w.dst, w.src) if what == "inputs" else (w.src, w.dst)
        table, weights = np.zeros((KINDS, w.n)), s.w.copy()
        for i, u in enumerate(w.born):
            e = np.nonzero(here == u)[0]
            table[i, there[e]] = s.w[e]
        for i, u in enumerate(w.born):
            e = np.nonzero(here == u)[0]
            weights[e] = table[turn[i], there[e]]
        return replace(s, w=weights)
    name = {"side": "side", "hold": "tau", "threshold": "base"}[what]
    v = getattr(s, name).copy()
    v[w.born] = v[w.born][turn]
    return replace(s, **{name: v})


def one_seed(job: tuple[int, int]) -> Raw:
    topology, seed = job
    order = np.random.default_rng([topology, seed, 9])
    touches = [i for _ in range(ROUNDS) for i in order.permutation(6)]
    how = {"touches": [PLACES[i // 2] for i in touches], "steps": [SLOW * (i % 2) for i in touches],
           "lot": [topology, seed, 0]}  # fmt: skip
    free, born = wiring(topology, True, REACH), wiring(topology, True)
    turn = np.random.default_rng([topology, seed]).permutation(KINDS)
    own = live(free, seed, "", OWN, 0.0, choice=CHOICE, **how)
    lives = {"all": (free, own),
             "lot": (free, live(free, seed, "", Rule(), 0.0, given=own["path"][:, turn],
                                holds=own["hold_path"][:, turn],
                                choice=replace(CHOICE, by_lot=True), **how)),
             "plus": (born, live(born, seed, "", Rule(), 1.0, **how)),
             "two": (born, live(born, seed, "", Rule(), np.where(turn < KINDS // 2, 1.0, -1.0),
                                **how))}  # fmt: skip
    got: dict[str, Any] = {}
    for arm, (w, r) in lives.items():
        s = r["state"]
        halves = [works(w, s, seeds) for seeds in (EVEN, ODD)]
        got[f"works_{arm}"] = [x for x, _ in halves]
        got[f"place_{arm}"] = [p for _, p in halves]
        got[f"props_{arm}"] = [s.side[w.born], s.tau[w.born], s.base[w.born]]
        got[f"meta_{arm}"] = [r["rate_grid"], r["rate_born"], r["peak"]]
    turn = np.roll(np.arange(KINDS), 1 + (topology + seed) % (KINDS - 1))
    s = own["state"]
    got["donor"] = turn
    got["dealt"] = [works(free, dealt(free, s, what, turn), EVEN)[0] for what in CARRIERS]
    return {k: np.array(v, dtype=np.float32) for k, v in got.items()}


def groups(x: np.ndarray, k: int, rng: np.random.Generator) -> np.ndarray:
    """The centres of k groups: k-means, the best of 4 starts."""
    best, centres = np.inf, x[:k]
    for _ in range(4):
        c = x[[rng.integers(len(x))]]
        while len(c) < k:
            d = ((x[:, None] - c) ** 2).sum(2).min(1)
            c = np.vstack([c, x[rng.choice(len(x), p=d / d.sum())]])
        for _ in range(25):
            near = ((x[:, None] - c) ** 2).sum(2).argmin(1)
            new = np.array([x[near == j].mean(0) if (near == j).any() else c[j] for j in range(k)])
            if np.allclose(new, c, atol=1e-3):
                break
            c = new
        cost = ((x[:, None] - c) ** 2).sum(2).min(1).sum()
        if cost < best:
            best, centres = cost, c
    return centres


def valley(x: np.ndarray, centres: np.ndarray) -> float:
    """How empty it is between groups. On the line from one centre to another, the Sparks in the
    middle third are counted, and those in the third around each centre: middle / the emptier
    end. Two hills with nothing between them: 0. One hill cut in two: 1 or more. The least
    separated pair of centres counts."""
    near, worst = ((x[:, None] - centres) ** 2).sum(2).argmin(1), 0.0
    for i, a in enumerate(centres):
        for j, b in enumerate(centres[:i]):
            at = (x[(near == i) | (near == j)] - a) @ (b - a) / ((b - a) ** 2).sum()
            low, mid, high = (np.sum(np.abs(at - c) < 1 / 6) for c in (0.0, 0.5, 1.0))
            worst = max(worst, mid / max(min(low, high), 1))
    return float(worst)


def kinds(x: np.ndarray, counts: tuple[int, ...] = COUNTS, times: int = 200) -> dict[str, float]:
    """x: wirings x Sparks x measures. For each number of kinds the valley between them, in one
    half of the wirings, with the centres found in the other half; median and 95% range over
    wirings drawn anew."""
    x = np.clip(x, *np.quantile(x, [0.02, 0.98], (0, 1)))  # a few far-off Sparks are no kind
    v = (x - x.mean((0, 1))) / np.maximum(x.std((0, 1)), 1e-9)
    m: dict[str, float] = {}
    for k in counts:
        rng, got = np.random.default_rng(k), []
        for _ in range(times):
            order = rng.permutation(len(v))
            a, b = np.array_split(order, 2)
            a, b = rng.choice(a, len(a)), rng.choice(b, len(b))
            y, z = (v[i].reshape(-1, v.shape[-1]) for i in (a, b))
            got.append(valley(z, groups(y, k, rng)))
        m[f"{k}"], m[f"{k}_low"], m[f"{k}_high"] = (
            float(np.median(got)), *map(float, np.quantile(got, [0.025, 0.975])))  # fmt: skip
    m["lowest_high"] = min(m[f"{k}_high"] for k in counts)
    return m


def per_wiring(r: Raw) -> dict[str, float]:
    """From arrays seeds x ... of one wiring. Spreads are covariances between two halves of the lab
    seeds, so that lab noise does not count."""
    m: dict[str, float] = {}
    for arm in ARMS:
        x = r[f"works_{arm}"]
        d = x - x.mean(-1, keepdims=True)
        for i, name in enumerate(WORKS):
            m[f"var_{name}_{arm}"] = (d[:, 0, i] * d[:, 1, i]).mean()
        side, hold, threshold = np.moveaxis(r[f"props_{arm}"], 1, 0)
        m[f"pushes_{arm}"], m[f"holds_down_{arm}"] = (side > 0.5).mean(), (side < -0.5).mean()
        m[f"hold_sd_{arm}"], m[f"threshold_sd_{arm}"] = (
            hold.std(-1).mean(),
            threshold.std(-1).mean(),
        )
        m[f"rate_grid_{arm}"], m[f"rate_born_{arm}"] = r[f"meta_{arm}"][:, :2].mean(0)
    x = r["works_all"]
    for i, name in enumerate(WORKS):
        m[f"same_{name}"] = np.mean([corr(a[0, i], a[1, i]) for a in x])
        for j, what in enumerate(CARRIERS):
            m[f"{what}_carries_{name}"] = np.mean(
                [corr(d[j, i], a[1, i][t.astype(int)])
                 for d, a, t in zip(r["dealt"], x, r["donor"], strict=True)])  # fmt: skip
    return {k: float(v) for k, v in m.items()}


def numbers(raw: Raw) -> tuple[list[dict[str, float]], dict[str, float]]:
    n = len(raw["works_all"])
    each = [per_wiring({k: v[t] for k, v in raw.items()}) for t in range(n)]
    idx = np.random.default_rng(1).integers(0, n, (4000, n))
    m: dict[str, float] = {}
    of = {k: np.array([e[k] for e in each]) for k in each[0]}

    def put(name: str, value: float, drawn: np.ndarray) -> None:
        low, high = np.quantile(drawn, [0.025, 0.975])
        m[name], m[f"{name}_low"], m[f"{name}_high"] = float(value), float(low), float(high)

    def root(x: Any) -> Any:  # a spread that is lab noise alone can come out below 0
        return np.sqrt(np.maximum(x, 0))

    for k, v in of.items():
        put(k, v.mean(), v[idx].mean(1))
    for other in ("lot", "plus"):  # how many times as widely spread as in the other field
        whole = {}
        for arm in ("all", other):
            unit = {w: of[f"var_{w}_all"].mean() + of[f"var_{w}_{other}"].mean() for w in WORKS}
            whole[arm] = sum(of[f"var_{w}_{arm}"] / unit[w] for w in WORKS)
        put(f"wider_than_{other}", root(whole["all"].mean() / whole[other].mean()),
            root(whole["all"][idx].mean(1) / whole[other][idx].mean(1)))  # fmt: skip
        for w in WORKS:
            a, b = of[f"var_{w}_all"], of[f"var_{w}_{other}"]
            put(f"wider_{w}_than_{other}", root(a.mean() / b.mean()),
                root(a[idx].mean(1) / b[idx].mean(1)))  # fmt: skip
    for w in WORKS:  # which part of what the Spark itself keeps goes along with the property
        for what in CARRIERS:
            a, b = of[f"{what}_carries_{w}"], of[f"same_{w}"]
            put(f"{what}_part_{w}", a.mean() / b.mean(), a[idx].mean(1) / b[idx].mean(1))

    def pooled(x: np.ndarray) -> np.ndarray:  # wirings x seeds x measures x Sparks
        return np.moveaxis(x, 2, 3).reshape(n, -1, x.shape[2])

    todo = {}
    for arm in ARMS:
        x = pooled(raw[f"works_{arm}"].mean(2))
        todo[f"valley_works_{arm}"] = (x, COUNTS)
        todo[f"valley_place_{arm}"] = (pooled(raw[f"place_{arm}"].mean(2)[:, :, :2]), COUNTS)
        for i, w in enumerate(WORKS):
            todo[f"valley_{w}_{arm}"] = (x[..., [i]], COUNTS[:2])
    with Pool(4) as pool:
        for name, got in zip(todo, pool.starmap(kinds, todo.values()), strict=True):
            m |= {f"{name}_{k}": v for k, v in got.items()}
    m["peak_highest"] = float(max(raw[f"meta_{arm}"][..., 2].max() for arm in ARMS))
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    return each, m


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    apart = [w for w in ("works", "place", *WORKS[:5]) if m[f"valley_{w}_all_lowest_high"] < GAP]
    return {
        "M_kinds_made_by_hand_are_found": m["valley_at_rest_two_2_high"] < GAP,
        "A_wider_than_lot": m["wider_than_lot_low"] > 1,
        "B_two_kinds_push_and_hold_down": m["valley_at_rest_all_2_high"] < GAP,
        "C_any_other_kinds": bool(apart),
        "D_inputs_carry_when_it_fires": m["inputs_part_fired_low"] > 0.5
        and m["inputs_part_at_rest_high"] < 0.25,
        "E_side_carries_what_it_does": m["side_part_at_rest_low"] > 0.25
        and m["side_part_fired_high"] < 0.25,
        "F_hold_time_carries_how_long": m["hold_part_width_low"] > 0.25,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(6401, 6449)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(86_000, 86_004)))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--check", action="store_true", help="recalculate from the raw file")
    args = ap.parse_args()
    path = args.out / "raw.npz"
    if args.check:
        _, m = numbers({k: v.astype(float) for k, v in np.load(path).items()})
        old = json.loads((args.out / "result.json").read_text())["metrics"]
        bad = [k for k in m if not np.isclose(m[k], old[k], atol=1e-6, equal_nan=True)]
        print(f"{len(m)} numbers, {len(bad)} differ", bad[:5])
        raise SystemExit(bool(bad))
    start = time.time()
    args.out.mkdir(parents=True, exist_ok=True)
    jobs, rows = [(t, s) for t in args.wirings for s in args.seeds], []
    with Pool(args.workers) as pool:
        for i, part in enumerate(pool.imap(one_seed, jobs), 1):
            rows.append(part)
            print(i, "of", len(jobs), round(time.time() - start), "s", flush=True)
    raw = {k: np.array([r[k] for r in rows]) for k in rows[0]}
    raw = {k: v.reshape(len(args.wirings), len(args.seeds), *v.shape[1:]) for k, v in raw.items()}
    np.savez_compressed(path, **raw)
    values, m = numbers({k: v.astype(float) for k, v in np.load(path).items()})
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    where = path.resolve()
    result = {
        "schema": "sparkbrain-result/1", "theme": "born-alike", "agent": "claude-duet",
        "command": "python research/born-alike/code/exp6.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)),
        "raw": [str(where.relative_to(ROOT) if where.is_relative_to(ROOT) else where)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
