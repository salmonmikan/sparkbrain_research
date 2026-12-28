"""spark-differentiation, experiment 1: do single Sparks come to differ through experience?

    python research/spark-differentiation/code/run.py --out research/spark-differentiation/results/exp1

One wiring is lived through several times: in worlds that differ only in what happens to the
receptors, and with several draws of the field's own noise. A difference counts as coming from
experience only if it shows again in other lives of the same two worlds. The wiring is the unit
of the statistics. Plan and lines: ../notes/exp1_plan_20261229.md. ``--check`` recalculates
every number from the raw file.
"""  # noqa: E501

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from itertools import combinations
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from field import Field, Net, Newborns, Rule, State, net  # noqa: E402
from lab import COLUMNS, LEFT, RIGHT, ROLES, SECOND_LAB, answers, inner, roles  # noqa: E402

ROOT = HERE.parents[2]
SETTLE_MS, LIVE_MS, REST_MS, EVERY_MS = 3000, 120_000, 120_000, 500
ARMS = {
    "links": Rule(wire=True, threshold=False),  # only connections learn
    "threshold": Rule(wire=False, threshold=True),  # only the unit's own threshold moves
    "both": Rule(),  # what the runtime does with the recommended learning settings
    "both+tau": Rule(tau=True),  # and the unit's own time constant (new, this theme only)
}
CONTRASTS = {"side": ("L", "R"), "timing": ("T", "S")}
DONE = {"links": ("side",), "threshold": ("side", "timing"), "both": ("side", "timing"),
        "both+tau": ("side",)}  # fmt: skip
SWAPPED = {"both": ("side", "timing"), "both+tau": ("side",)}
KINDS, RIVAL = 6, {"twins": 0.0, "rivals": -3.0}
RETESTED = ("both", "both+tau")
GROUP = 8  # how many units are silenced together
N = len(ROLES)


def world_events(world: str, seed: int) -> list[tuple[int, ...]]:
    """One entry per 500 ms. L/R: one place nine times as often as the other. S: both places
    in turn. T: both together every other time, so each receptor is poked as often as in S."""
    n = LIVE_MS // EVERY_MS
    if world in "LR":
        often, rare = (LEFT, RIGHT) if world == "L" else (RIGHT, LEFT)
        less = set(np.random.default_rng([seed, 7]).permutation(n)[: n // 10].tolist())
        return [rare if k in less else often for k in range(n)]
    if world == "S":
        return [LEFT if k % 2 else RIGHT for k in range(n)]
    return [LEFT + RIGHT if k % 2 else () for k in range(n)]


def live(wiring: Net, seed: int, world: str, rule: Rule, born: bool = False) -> dict[str, Any]:
    f = Field(wiring, seed, SETTLE_MS + LIVE_MS + REST_MS, rule)
    new = range(wiring.n_grid, wiring.n)
    if born:
        f.mute(new)  # not there yet
    f.run(SETTLE_MS)
    f.mute([])
    count, peak = np.zeros(wiring.n), 0.0
    for place in world_events(world, seed):
        if place:
            f.poke(place)
        count += f.run(EVERY_MS)
        peak = max(peak, float(f.trace[-50:].sum() / wiring.n / 5.0))
    end = f.state()
    rest = f.run(REST_MS)
    return {"end": end, "rested": f.state(), "peak": peak,
            "rate": float(count.sum() / wiring.n / (LIVE_MS / 1000)),
            "rest_rate": float(rest.sum() / wiring.n / (REST_MS / 1000))}  # fmt: skip


def newborns(topology: int, rival: float) -> Newborns:
    """Kinds with twelve random inputs from the half of the grid next to the receptors and six
    random outputs. The input total is that of a middling unit of the grid."""
    w = net(topology)
    rng = np.random.default_rng([topology, 3])
    pool = np.array([u for u in range(16, 80) if w.excit[u]])
    src, dst = [], []
    for _ in range(KINDS):
        s = rng.choice(pool, 12, replace=False)
        src.append(tuple(map(int, s)))
        free = np.setdiff1d(np.arange(16, 128), s)
        dst.append(tuple(map(int, rng.choice(free, 6, replace=False))))
    total = np.median([w.w[w.in_idx[w.in_ptr[u] : w.in_ptr[u + 1]]].sum() for u in inner(w)])
    return Newborns(tuple(src), tuple(dst), float(total / 12), 0.66, rival=rival)


def lives(key: tuple[int, int]) -> dict[str, Any]:
    """Everything that is lived on one wiring with one draw of noise."""
    topology, seed = key
    out: dict[str, Any] = {"topology": topology, "seed": seed, "meta": {}, "roles": {}}
    w, keep = net(topology), {}
    for arm, contrasts in DONE.items():
        for world in [x for c in contrasts for x in CONTRASTS[c]]:
            r = live(w, seed, world, ARMS[arm])
            out["meta"][f"{arm}|{world}"] = [r["rate"], r["rest_rate"], r["peak"]]
            for when in ("end", "rested"):
                out["roles"][f"{arm}|{world}|{when}"] = roles(w, r[when])
            if arm in SWAPPED:
                keep[arm, world] = r["end"]
            if arm in RETESTED and world in "LR":
                second = roles(w, r["end"], seeds=SECOND_LAB)
                out["roles"][f"{arm}|{world}|second_lab"] = second
            for name in ("base", "tau"):
                out["roles"][f"{arm}|{world}|{name}"] = getattr(r["end"], name)[inner(w), None]
    for arm, contrasts in SWAPPED.items():
        for pair in (CONTRASTS[c] for c in contrasts):
            for x, y in (pair, pair[::-1]):  # connections of x, own properties of y
                a, b = keep[arm, x], keep[arm, y]
                mixed = State(a.w, b.base, b.tau)
                out["roles"][f"{arm}|links {x}, own {y}|end"] = roles(w, mixed)
    out["states"] = {k: v for k, v in keep.items() if k[0] == "both" and k[1] in "LR"}
    for arm, rival in RIVAL.items():
        w2 = net(topology, 3.0, newborns(topology, rival))
        new = np.arange(w2.n_grid, w2.n)
        between = (w2.src >= w2.n_grid) & (w2.dst >= w2.n_grid)
        for world in "LR":
            r = live(w2, seed, world, ARMS["both"], born=True)
            out["meta"][f"{arm}|{world}"] = [r["rate"], r["rest_rate"], r["peak"]]
            for when in ("end", "rested"):
                s = r[when]
                s.w[between] = 0.0  # the lab looks at the unit alone, not at the quarrel
                out["roles"][f"{arm}|{world}|{when}"] = roles(w2, s, new)
                rows = [s.w[(w2.dst == u) & ~between] for u in new]
                out["roles"][f"{arm}|{world}|{when}_inputs"] = np.array(rows)
    return out


def chosen(rows: list[dict[str, Any]], side: str) -> tuple[list[int], list[int]]:
    """From one half of the lives: the units that gained most in passing on the answer to
    ``side`` in the world where that side is frequent, and as many that pass on about as much
    there but gained least."""
    col = COLUMNS.index("relay_left" if side == "L" else "relay_right")
    here = np.mean([r["roles"][f"both|{side}|end"][:, col] for r in rows], axis=0)
    there = np.mean([r["roles"][f"both|{'R' if side == 'L' else 'L'}|end"][:, col]
                     for r in rows], axis=0)  # fmt: skip
    took = np.argsort(-(here - there), kind="stable")[:GROUP].tolist()
    left = [u for u in range(len(here)) if u not in took]
    match = []
    for u in took:
        near = sorted(left, key=lambda v: abs(here[v] - here[u]))[:5]
        best = min(near, key=lambda v: abs(here[v] - there[v]))
        match.append(best)
        left.remove(best)
    return took, match


def silence(job: tuple[int, int, State, State, dict[str, Any]]) -> list[Any]:
    """In one life of each world: how much of the others' answer is lost without the group."""
    topology, seed, *states, groups = job
    w, rows = net(topology), []
    for side, sets in groups.items():
        place = "left" if side == "L" else "right"
        for name, group in sets.items():
            units = tuple(int(u) for u in inner(w)[group])
            for world, state in zip("LR", states, strict=True):
                full = answers(w, state, units, False)
                cut = answers(w, state, units, True)
                rows.append([topology, seed, side, name, world, full[place], cut[place]])
    return rows


# --- numbers -------------------------------------------------------------------------------


def corr(a: np.ndarray, b: np.ndarray) -> float:
    if a.std() < 1e-12 or b.std() < 1e-12:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def halves(n: int) -> list[tuple[list[int], list[int]]]:
    every = range(n)
    return [(list(h), [k for k in every if k not in h]) for h in combinations(every, n // 2)
            if 0 in h]  # fmt: skip


def again(d: np.ndarray) -> np.ndarray:
    """d: lives x units x roles, difference between two worlds. Per role: the correlation over
    units between the mean difference in one half of the lives and in the other, averaged over
    all ways to halve them. 0 = the difference is luck."""
    pairs = halves(len(d))
    return np.array([np.mean([corr(d[a, :, j].mean(0), d[b, :, j].mean(0)) for a, b in pairs])
                     for j in range(d.shape[2])])  # fmt: skip


def share(d: np.ndarray, part: np.ndarray, unit: np.ndarray) -> float:
    """How much of the repeatable difference ``d`` is found in ``part`` (1 = all): the
    projection on the other half's difference, so noise adds to neither side. All roles
    together, each in its own ``unit`` (spread over the units of the wiring)."""
    x, y = d / unit, part / unit
    top = low = 0.0
    for a, b in halves(len(d)):
        xa, xb, ya, yb = (v.mean(0) for v in (x[a], x[b], y[a], y[b]))
        top += (xa * yb).sum() + (xb * ya).sum()
        low += 2 * (xa * xb).sum()
    return float(top / low) if low > 1e-9 else float("nan")


def split(same: float, other: float, k: int) -> tuple[float, float]:
    """Covariance between two lives of the same world and of different worlds -> the part all
    worlds share, and the part of the differences between these ``k`` worlds. The differences
    add up to 0 over the worlds, so they pull ``other`` down by their part / (k - 1)."""
    world = (same - other) * (k - 1) / k
    return float(same - world), float(world)


def causes(x: np.ndarray) -> tuple[float, float, float]:
    """x: lives x worlds x units x roles. Parts of the spread of a role over the units of one
    life: the mean of the worlds (the starting wiring, and what both worlds share), how this
    world differs from that mean in every life (experience), and the rest (luck). From
    covariances between different lives, so luck is not counted twice. Mean over the roles.
    ``split`` turns the two covariances into the two parts."""
    x = x - x.mean(axis=2, keepdims=True)
    n, k = len(x), x.shape[1]
    total = (x**2).mean(axis=(0, 1, 2))
    s = x.sum(axis=0)  # worlds x units x roles
    same = ((s**2 - (x**2).sum(axis=0)) / (n * (n - 1))).mean(axis=(0, 1))
    other = np.zeros_like(same)
    for p, q in ((p, q) for p in range(k) for q in range(k) if p != q):
        other += ((s[p] * s[q] - (x[:, p] * x[:, q]).sum(0)) / (n * (n - 1))).mean(0)
    other /= k * (k - 1)
    ok = total > 1e-9
    wiring, world = split((same[ok] / total[ok]).mean(), (other[ok] / total[ok]).mean(), k)
    return wiring, world, 1 - wiring - world


def causes_two_labs(x: np.ndarray, y: np.ndarray) -> tuple[float, float, float, float]:
    """As ``causes``, with the same lives read in two labs: shared, experience, what this life
    alone brought (both labs see it), and the shakiness of one reading."""
    x, y = (v - v.mean(axis=2, keepdims=True) for v in (x, y))
    n, k = x.shape[:2]
    total = ((x**2).mean((0, 1, 2)) + (y**2).mean((0, 1, 2))) / 2
    c = np.einsum("apuj,bquj->apbqj", x, y) / x.shape[2]
    life = np.arange(n)[:, None, None, None] == np.arange(n)[None, None, :, None]
    world = np.arange(k)[None, :, None, None] == np.arange(k)[None, None, None, :]
    mean = [c[np.broadcast_to(at, c.shape[:4])].mean(0)
            for at in (~life & ~world, ~life & world, life & world)]  # fmt: skip
    ok = total > 1e-9
    a, b, e = ((v[ok] / total[ok]).mean() for v in mean)
    return (*split(b, a, k), float(e - b), float(1 - e))


def without_answer(d: np.ndarray) -> np.ndarray:
    """What is left of every role's difference once "answers more" is taken out (life by life)."""
    out = d.copy()
    for k in range(len(d)):
        x = d[k, :, 0] - d[k, :, 0].mean()
        if (x**2).sum() < 1e-12:
            continue
        for j in range(1, d.shape[2]):
            out[k, :, j] = d[k, :, j] - x * (x * d[k, :, j]).sum() / (x**2).sum()
    return out


def per_wiring(rows: list[dict[str, Any]], cuts: list[Any]) -> dict[str, float]:
    m: dict[str, float] = {}

    def grid(name: str) -> np.ndarray:
        return np.array([r["roles"][name] for r in rows])[:, :, :N]

    for arm, contrasts in DONE.items():
        for c in contrasts:
            a, b = CONTRASTS[c]
            d = grid(f"{arm}|{a}|end") - grid(f"{arm}|{b}|end")
            late = grid(f"{arm}|{a}|rested") - grid(f"{arm}|{b}|rested")
            tag = f"{arm}_{c}"
            for j, x in enumerate(again(d)):
                m[f"again_{tag}_{ROLES[j]}"] = x
            m[f"again_{tag}"] = float(np.mean(again(d)))
            m[f"again_rested_{tag}"] = float(np.mean(again(late)))
            m[f"beyond_answer_{tag}"] = float(np.mean(again(without_answer(d))[1:]))
            for j, x in enumerate(again(without_answer(d))[1:], 1):
                m[f"beyond_answer_{tag}_{ROLES[j]}"] = x
            cross = np.array([np.mean([corr(d[p, :, j].mean(0), late[q, :, j].mean(0))
                                       for h in halves(len(d)) for p, q in (h, h[::-1])])
                              for j in range(N)])  # fmt: skip
            m[f"kept_pattern_{tag}"] = float(cross.mean())
            ends = np.stack([grid(f"{arm}|{x}|end") for x in (a, b)], 1)
            rests = np.stack([grid(f"{arm}|{x}|rested") for x in (a, b)], 1)
            unit = np.maximum(ends.std(axis=2).mean(axis=(0, 1)), 1e-6)
            m[f"kept_{tag}"] = share(d, late, unit)
            for x, when in ((ends, ""), (rests, "_rested")):
                for name, v in zip(("wiring", "experience", "luck"), causes(x), strict=True):
                    m[f"part_{name}{when}_{tag}"] = v
            if c == "side" and arm in RETESTED:
                second = np.stack([grid(f"{arm}|{x}|second_lab") for x in (a, b)], 1)
                names = ("wiring", "experience", "this_life", "reading")
                for name, v in zip(names, causes_two_labs(ends, second), strict=True):
                    m[f"two_labs_{name}_{tag}"] = v
            flat = ends.reshape(-1, *ends.shape[2:]), rests.reshape(-1, *ends.shape[2:])
            m[f"same_life_{tag}"] = float(np.mean([corr(p[:, j], q[:, j]) for j in range(N)
                                                   for p, q in zip(*flat, strict=True)]))
            if c in SWAPPED.get(arm, ()):
                ab, ba = (grid(f"{arm}|links {x}, own {y}|end") for x, y in ((a, b), (b, a)))
                links = ((grid(f"{arm}|{a}|end") - ba) + (ab - grid(f"{arm}|{b}|end"))) / 2
                m[f"from_links_{tag}"] = share(d, links, unit)
                m[f"from_own_{tag}"] = share(d, d - links, unit)
    for key in rows[0]["meta"]:
        arm, world = key.split("|")
        for i, name in enumerate(("rate", "rest_rate", "peak")):
            v = [r["meta"][key][i] for r in rows]
            m[f"{name}_{arm}_{world}"] = float(np.max(v) if name == "peak" else np.mean(v))
    for arm in RETESTED:
        m[f"experience_minus_wiring_{arm}"] = (m[f"two_labs_experience_{arm}_side"]
                                               - m[f"two_labs_wiring_{arm}_side"])  # fmt: skip
    m["tau_adds_experience"] = (m["two_labs_experience_both+tau_side"]
                                - m["two_labs_experience_both_side"])  # fmt: skip
    # silencing: loss as a part of the full answer, in the own world and in the other one
    for name in ("took", "match"):
        for own in (True, False):
            use = [r for r in cuts if r[3] == name and (r[2] == r[4]) == own]
            full, cut = np.array([[r[5], r[6]] for r in use]).sum(axis=0)
            m[f"loss_{name}_{'own' if own else 'other'}_world"] = float(1 - cut / full)
    m["loss_took_own_minus_other"] = m["loss_took_own_world"] - m["loss_took_other_world"]
    m["loss_took_minus_match"] = m["loss_took_own_world"] - m["loss_match_own_world"]
    # newborns: lives x worlds x kinds x 2 copies x roles
    for arm in RIVAL:
        x = np.stack([grid(f"{arm}|{w}|end") for w in "LR"], 1).reshape(len(rows), 2, KINDS, 2, N)
        late = np.stack([grid(f"{arm}|{w}|rested") for w in "LR"], 1).reshape(x.shape)
        ins = np.stack([np.array([r["roles"][f"{arm}|{w}|end_inputs"] for r in rows])
                        for w in "LR"], 1)  # fmt: skip
        ins = ins.reshape(len(rows) * 2 * KINDS, 2, -1)
        m[f"inputs_alike_{arm}"] = float(np.mean([corr(*p) for p in ins]))
        gap, gap2 = x[..., 0, :] - x[..., 1, :], late[..., 0, :] - late[..., 1, :]
        # half the squared twin difference, against the spread of all newborns of one life
        pool = x.reshape(len(rows), 2, 2 * KINDS, N)
        spread = pool.var(axis=2, ddof=1).mean(axis=(0, 1))
        ok = spread > 1e-9
        m[f"part_twin_{arm}"] = float(((gap**2 / 2).mean(axis=(0, 1, 2))[ok] / spread[ok]).mean())
        m[f"twin_gap_kept_{arm}"] = corr(gap[..., 1].ravel(), gap2[..., 1].ravel())
        a, b = x[..., 0, 1], x[..., 1, 1]
        m[f"opposite_{arm}"] = float((np.sign(a) * np.sign(b) < 0).mean())
        for name, v in zip(("wiring", "experience", "luck"), causes(x.mean(3)), strict=True):
            m[f"part_{name}_{arm}"] = v
        m[f"newborn_to_frequent_{arm}"] = float((x[:, 0, ..., 1] - x[:, 1, ..., 1]).mean())
    return m


def summary(values: dict[int, dict[str, float]]) -> dict[str, float]:
    """Mean over wirings, its 95% interval, the lowest and highest wiring."""
    tops = sorted(values)
    idx = np.random.default_rng(6).integers(0, len(tops), (4000, len(tops)))
    out: dict[str, float] = {}
    for name in values[tops[0]]:
        v = np.array([values[t][name] for t in tops])
        low, high = np.nanquantile(np.nanmean(v[idx], axis=1), [0.025, 0.975])
        out[name], out[f"{name}_low"], out[f"{name}_high"] = map(float, (np.nanmean(v), low, high))
        out[f"{name}_above_0"] = float((v > 0).sum())
        out[f"{name}_min"], out[f"{name}_max"] = float(np.nanmin(v)), float(np.nanmax(v))
    return out


def lines(m: dict[str, float], wirings: int) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    both = ("both_side", "both_timing")
    most = 0.75 * wirings
    return {
        "K1_experience_shows": all(m[f"again_{t}_low"] > 0 and m[f"again_{t}_above_0"] >= most
                                   for t in both),
        "K2_experience_beats_wiring": m["experience_minus_wiring_both_low"] > 0,
        "K3_it_stays": all(m[f"kept_{t}"] >= 0.5 and m[f"kept_{t}_low"] > 0.25 for t in both),
        "K4_not_only_used_more": all(m[f"beyond_answer_{t}_low"] > 0 for t in both),
        "K5_field_depends_on_it": (m["loss_took_own_minus_other_low"] > 0
                                   and m["loss_took_minus_match_low"] > 0),
        "K6a_twins_part": m["part_twin_twins_low"] >= 0.5 and m["twin_gap_kept_twins"] >= 0.5,
        "K6b_rivals_part": m["part_twin_rivals_low"] >= 0.5 and m["twin_gap_kept_rivals"] >= 0.5,
        "K7_tau_adds": m["tau_adds_experience_low"] > 0,
    }  # fmt: skip


def experiment(tops: list[int], seeds: list[int], workers: int) -> tuple[Any, Any]:
    with Pool(workers) as pool:
        rows = pool.map(lives, [(t, s) for t in tops for s in seeds], chunksize=1)
        jobs = []
        for t in tops:
            mine = [r for r in rows if r["topology"] == t]
            half = len(mine) // 2
            for pick, test in ((mine[:half], mine[half:]), (mine[half:], mine[:half])):
                groups = {x: dict(zip(("took", "match"), chosen(pick, x), strict=True))
                          for x in "LR"}  # fmt: skip
                jobs += [(t, r["seed"], r["states"]["both", "L"], r["states"]["both", "R"], groups)
                         for r in test]  # fmt: skip
        cuts = [row for part in pool.map(silence, jobs) for row in part]
    for r in rows:
        del r["states"]
    return rows, cuts


def save(path: Path, rows: list[dict[str, Any]], cuts: list[Any]) -> None:
    flat = {f"{r['topology']}|{r['seed']}|{k}": np.asarray(v, dtype=np.float32)
            for r in rows for k, v in r["roles"].items()}  # fmt: skip
    meta = {f"{r['topology']}|{r['seed']}": r["meta"] for r in rows}
    np.savez_compressed(path, meta=json.dumps(meta), cuts=json.dumps(cuts), **flat)


def load(path: Path) -> tuple[list[dict[str, Any]], list[Any]]:
    raw = np.load(path)
    rows = {}
    for key, meta in json.loads(str(raw["meta"])).items():
        t, s = key.split("|")
        rows[key] = {"topology": int(t), "seed": int(s), "meta": meta, "roles": {}}
    for name in raw.files:
        if name not in ("meta", "cuts"):
            t, s, rest = name.split("|", 2)
            rows[f"{t}|{s}"]["roles"][rest] = raw[name].astype(float)
    return list(rows.values()), json.loads(str(raw["cuts"]))


def numbers(rows: list[dict[str, Any]], cuts: list[Any]) -> tuple[Any, Any]:
    tops = sorted({r["topology"] for r in rows})
    values = {t: per_wiring([r for r in rows if r["topology"] == t],
                            [c for c in cuts if c[0] == t]) for t in tops}  # fmt: skip
    m = summary(values)
    m |= {f"line_{k}": float(v) for k, v in lines(m, len(tops)).items()}
    return values, m


def shown(path: Path) -> str:
    path = path.resolve()
    return str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(201, 217)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(71_000, 71_008)))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--recount", action="store_true", help="new numbers from the old raw file")
    args = ap.parse_args()
    raw = args.out / "raw.npz"
    if args.check:
        _, m = numbers(*load(raw))
        old = json.loads((args.out / "result.json").read_text())["metrics"]
        bad = [k for k in m if not np.isclose(m[k], old[k], atol=1e-6, equal_nan=True)]
        print(f"{len(m)} numbers, {len(bad)} differ", bad[:5])
        raise SystemExit(bool(bad))
    if args.recount:
        path = args.out / "result.json"
        result = json.loads(path.read_text())
        values, m = numbers(*load(raw))
        result |= {"metrics": m, "per_wiring": {str(t): v for t, v in values.items()},
                   "recounted": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d")}  # fmt: skip
        path.write_text(json.dumps(result, indent=1) + "\n")
        return
    start = time.time()
    args.out.mkdir(parents=True, exist_ok=True)
    save(raw, *experiment(args.wirings, args.seeds, args.workers))
    values, m = numbers(*load(raw))  # from the file, so that --check sees the same digits
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    result = {
        "schema": "sparkbrain-result/1", "theme": "spark-differentiation", "agent": "claude-duet",
        "command": "python research/spark-differentiation/code/run.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": {str(t): v for t, v in values.items()}, "raw": [shown(raw)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({k: round(v, 3) for k, v in m.items()
                      if not k.endswith(("_low", "_high", "_min", "_max", "_above_0"))},
                     indent=0))  # fmt: skip


if __name__ == "__main__":
    main()
