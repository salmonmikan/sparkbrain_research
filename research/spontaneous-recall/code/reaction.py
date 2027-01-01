"""Does a learned chain change how the next stimulus is answered, and for how long?

    python research/spontaneous-recall/code/reaction.py --out DIR --topology 24120
    python research/spontaneous-recall/code/reaction.py --out DIR --check       # recompute from raw
    python research/spontaneous-recall/code/reaction.py --out DIR --across ROOT # all wirings

Same taught fields as recall.py ("held"). One end is poked, and 100 to 1000 ms later a place is
poked again. Four copies of the same moment, with the same noise: "chain", the first poke as it
is; "stopped", the same poke, but for 40 ms the poked units reach nobody, so that only what the
poke fires itself fires; "rest" and "rest_cut", the same two without the first poke.
Answer = spikes per unit with the second poke minus without it. What the chain changed =
(chain - stopped) - (rest - rest_cut). Lines: ../notes/exp12_plan_20270101.md.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import recall
from recall import amount, order, relay

ARMS = ("LMR", "RML", "shuffled")
PATHS = ("LMR", "RML")  # the first poke is on the first place, the chain would run along it
BEFORE = ("chain", "stopped", "rest", "rest_cut")
DELAYS = (100, 200, 300, 500, 1000)
WINDOWS = ((0, 50), (50, 150))
CUT_MS, SEE_MS, REPS, EVERY_MS, SETTLE_MS = 40, 150, 24, 500, recall.SETTLE_MS
KINDS = ("own", "reverse", "shuffled")
FIRST, NEEDED, LAST, LEVEL = 24_120, 32, 24_239, 0.99
CHANGED, LASTING, LESS = 0.1, 0.05, 0.1  # the plan's lines, as parts of the answer at rest


def answers(f: Any, path: str, places: dict[str, range]) -> tuple[np.ndarray, np.ndarray]:
    """From this moment: spikes the second poke adds (before, delay, place, window, unit), and
    all spikes of the first 150 ms (before, unit) when no second poke comes."""
    first = order.poke(places[path[0]])
    away = ~np.isin(f.src, [f.receptors[r] for _, r, _ in first])
    out = np.zeros((len(BEFORE), len(DELAYS), 3, len(WINDOWS), f.n), int)
    ran = np.zeros((len(BEFORE), f.n), int)
    for b, before in enumerate(BEFORE):
        g = f.branch()
        if before in ("stopped", "rest_cut"):
            g.cut(away)
        if before in ("chain", "stopped"):
            g.inject(first)
        t, u = g.run(CUT_MS)
        g.cut(np.ones(len(f.w), bool))
        ran[b] += np.bincount(u, minlength=f.n)
        for d, ms in enumerate(DELAYS):
            t, u = g.run(ms - (g.t - f.t))
            ran[b] += np.bincount(u[t - f.t < SEE_MS], minlength=f.n)
            seen = []
            for place in (None, *path):
                h = g.branch()
                if place:
                    h.inject(order.poke(places[place]))
                t, u = h.run(SEE_MS)
                t = t - g.t
                seen.append(
                    [np.bincount(u[(t >= lo) & (t < hi)], minlength=f.n) for lo, hi in WINDOWS]
                )
            out[b, d] = np.array(seen[1:]) - np.array(seen[0])
    return out, ran


def life(args: tuple[int, str, int]) -> tuple[np.ndarray, np.ndarray]:
    """Every poke: answers (path, repetition, before, delay, place, window, unit) and the spikes
    without a second poke (path, repetition, before, unit)."""
    seed, arm, topology = args
    physics = order.FieldPhysics(inhibition=recall.INHIBITION)
    _, old, new = recall.teach(seed, arm, topology, physics, 0)
    total = SETTLE_MS + REPS * EVERY_MS + DELAYS[-1] + SEE_MS
    f = order.Field(physics, 3_000_000 + seed, total, topology, new)
    ends = zip(f.src, f.dst, f.w, strict=True)
    f.w = np.array([old.get((int(s), int(t)), x) for s, t, x in ends])
    order.lib().sim_weights(f.ptr, order._d(f.w))
    f.run(SETTLE_MS)
    got = []
    for _ in range(REPS):
        got.append([answers(f, path, order.PLACES) for path in PATHS])
        f.run(EVERY_MS)
    out, ran = (np.array([[x[i] for x in rep] for rep in got]).swapaxes(0, 1) for i in (0, 1))
    if max(np.abs(out).max(), ran.max()) > 127:
        raise OverflowError("more spikes than int8 holds")
    return out.astype(np.int8), ran.astype(np.int8)


def halves(x: np.ndarray) -> np.ndarray:
    """Spikes per repetition in the first and the second half of the repetitions.
    (arm, life, path, repetition, before, delay, place, window, unit) ->
    (changed by the chain | answer at rest, arm, life, path, half, delay, place, window, unit)"""
    x = x.reshape(*x.shape[:3], 2, REPS // 2, *x.shape[4:]).sum(4, dtype=int)
    chain, stopped, rest, rest_cut = np.moveaxis(x, 4, 0)
    return np.array([(chain - stopped) - (rest - rest_cut), rest]) / (REPS / 2)


def collect(seeds: list[int], topology: int, jobs: int) -> dict[str, Any]:
    """Teaches only if the field before learning shows a clear Assembly for each place."""
    physics = order.FieldPhysics(inhibition=recall.INHIBITION)
    with Pool(jobs) as pool:
        raw = order.exp1.find_assemblies(pool, topology, physics) | {"seeds": np.array(seeds)}
        todo = [(s, 0, topology, raw["owner"], physics) for s in seeds]
        got = pool.map(amount.life, todo, chunksize=1)
        found = relay.places(amount.came_on(raw | amount.pack(got, len(seeds)), 0))
        who = [found["place_assembly"][p] for p in "LMR"]
        raw |= {"who": np.array(who), "usable": np.array(found["usable"])}
        if found["usable"]:
            lives = pool.map(life, [(s, a, topology) for a in ARMS for s in seeds], chunksize=1)
            for name, x in zip(("answers", "ran"), zip(*lives, strict=True), strict=True):
                raw[name] = np.array(x).reshape(len(ARMS), len(seeds), *x[0].shape)
    return raw


def size(x: np.ndarray) -> np.ndarray:
    """Mean squared change or answer per delay, free of chance: the product of two halves that
    saw different moments. x: (..., half, delay, place, window, unit), spikes per repetition."""
    return (x[..., 0, :, :, :, :] * x[..., 1, :, :, :, :]).sum((-3, -2, -1))


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    out: dict[str, Any] = {"topology": topology, "usable": bool(raw["usable"])}
    if not out["usable"]:
        return out
    x = halves(raw["answers"])
    ran = raw["ran"].sum(3, dtype=int) / REPS
    groups = [np.flatnonzero(raw["owner"] == j) for j in raw["who"]]
    for kind in KINDS:
        changed, rest, mid, far, here = [], [], [], [], []
        for p, path in enumerate(PATHS):
            a = ARMS.index({"own": path, "reverse": path[::-1]}.get(kind, kind))
            changed.append(size(x[0, a, :, p]).mean(0))
            rest.append(size(x[1, a, :, p]).mean(0))
            extra = (ran[a, :, p, 0] - ran[a, :, p, 1]).mean(0)
            middle, end = (groups["LMR".index(q)] for q in path[1:])
            mid.append(extra[middle].sum())
            far.append(extra[end].sum())
            # the middle poked again: spikes of the whole field in the next 50 ms, changed | rest
            here.append(x[:, a, :, p, :, :, 1, 0].sum(-1).mean((1, 2)))
        change, answer = np.mean(changed, 0), np.mean(rest, 0)
        share, place = change / answer, np.mean(here, 0)
        for d, ms in enumerate(DELAYS):
            out[f"share_{ms}_{kind}"] = round(float(share[d]), 5)
            out[f"middle_{ms}_{kind}"] = round(float(place[0, d] / place[1, d]), 5)
        out[f"ran_middle_{kind}"] = round(float(np.mean(mid)), 4)
        out[f"ran_end_{kind}"] = round(float(np.mean(far)), 4)
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Mean over wirings with a t interval, and the lines of the plan."""

    def col(k: str) -> np.ndarray:
        return np.array([r[k] for r in rows], float)

    def mean(x: np.ndarray) -> list[float]:
        return amount.interval(x, LEVEL)

    out: dict[str, Any] = {"wirings": len(rows)}
    out |= {k: mean(col(k)) for k in rows[0] if k not in ("topology", "usable")}
    own = col("middle_100_own")
    share = {
        "changes": mean(col("share_100_own") - CHANGED**2),
        "lasts_300": mean(col("share_300_own") - LASTING**2),
        "gone_1000": mean(LASTING**2 - col("share_1000_own")),
        "middle_less": mean(-own - LESS),
        "middle_under_reverse": mean(col("middle_100_reverse") - own),
        "middle_under_shuffled": mean(col("middle_100_shuffled") - own),
    }
    out |= share
    up = {k: v[1] > 0 for k, v in share.items()}
    out["lines"] = {
        "A1": up["changes"],
        "A2": up["middle_less"],
        "A3": up["middle_under_reverse"] and up["middle_under_shuffled"],
        "A4": up["lasts_300"],
        "A5": up["gone_1000"],
    }
    out["lines_met"] = sum(out["lines"].values())
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[6400, 6408], help="first, last + 1")
    p.add_argument("--topology", type=int, default=FIRST)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    p.add_argument("--across", type=Path, help="combine every wiring under this directory")
    a = p.parse_args()
    if a.check:
        old = json.loads((a.out / "summary.json").read_text())
        with np.load(a.out / "raw.npz") as z:
            if json.loads(json.dumps(summarise(dict(z), old["topology"]))) != old:
                raise SystemExit(f"{a.out}/summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    shown, seeds = order.exp1.shown, list(range(*a.seeds))
    command = f"python research/spontaneous-recall/code/reaction.py --out {shown(a.out)}"
    config = {"delays_ms": DELAYS, "cut_ms": CUT_MS, "repetitions": REPS, "level": LEVEL}
    if a.across:
        dirs = sorted(d.parent for d in a.across.glob("topology*/summary.json"))
        rows = [json.loads((d / "summary.json").read_text()) for d in dirs]
        used = [r for r in rows if r["usable"]]
        summary: dict[str, Any] = {"run": len(rows), "usable": len(used)}
        if len(used) >= NEEDED:  # the plan: fewer, no numbers; more, the first ones
            summary |= over_wirings(used[:NEEDED])
        command += f" --across {shown(a.across)}"
        raw_files = [f"{shown(d)}/summary.json" for d in dirs]
    else:
        raw = collect(seeds, a.topology, a.jobs)
        np.savez_compressed(a.out / "raw.npz", **raw)
        summary = summarise(raw, a.topology)
        command += f" --topology {a.topology} --seeds {a.seeds[0]} {a.seeds[1]}"
        raw_files = [f"{shown(a.out)}/raw.npz"]
    extra = {"theme": "spontaneous-recall", "command": command, "seeds": seeds}
    order.record(a.out, summary, extra | {"config": config, "raw": raw_files})
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
