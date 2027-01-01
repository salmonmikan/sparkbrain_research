"""Is the field's small noise what starts a learned order, or also what carries it on?

    python research/spontaneous-recall/code/trigger.py --out DIR --topology 24000
    python research/spontaneous-recall/code/trigger.py --out DIR --check       # recompute from raw
    python research/spontaneous-recall/code/trigger.py --out DIR --across ROOT # all wirings

Same taught fields as recall.py ("held": the learned connections in a field that starts afresh
and no longer learns). Four ways of running each: "switch", the noise on, off and on again for
30 s each; "half", every second kick dropped by lot; "silent", no noise, but one short poke a
second, left and right in turn; "noisy", the same pokes with the noise on.
Lines: ../notes/exp11_plan_20270101.md.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import recall
from recall import amount, asm, order, relay

ARMS = ("LMR", "RML", "shuffled")
PHASE_MS, SKIP_MS, SETTLE_MS = 30_000, 1000, recall.SETTLE_MS
POKES, POKE_EVERY_MS = 40, 1000
WAYS = ("switch", "half", "silent", "noisy")
FIRST, NEEDED, LAST, LEVEL = 24_000, 32, 24_119, 0.99
LOST, BACK, STARTS, CARRIED = 0.05, 0.5, 2.0, 0.5  # the plan's lines
OWN = {"LMR": ("L", "M", "R"), "RML": ("R", "M", "L")}


def thinned(noise: tuple[np.ndarray, ...], keep: np.ndarray) -> tuple[np.ndarray, ...]:
    """Only these kicks (bool per kick); all others arrive exactly when they did."""
    ptr, units, times = noise
    before = np.concatenate([[0], np.cumsum(keep)])
    return before[ptr].astype(np.int32), units[keep], times[keep]


def kept(way: str, times: np.ndarray, seed: int) -> np.ndarray:
    if way == "switch":
        off = SETTLE_MS + PHASE_MS
        return (times < off) | (times >= off + PHASE_MS)
    if way == "half":
        lot = np.random.default_rng(6_000_000 + seed).random(len(times)) < 0.5
        return lot | (times < SETTLE_MS)
    return np.full(len(times), way == "noisy") | (times < SETTLE_MS)


def length(way: str) -> int:
    return {"switch": 3 * PHASE_MS, "half": PHASE_MS}.get(way, SKIP_MS + POKES * POKE_EVERY_MS)


def life(args: tuple[int, str, int, np.ndarray, list[int]]) -> tuple[np.ndarray, list[Any]]:
    """Rows of (way, place, ms after the settling) and per way the spikes and the rate held."""
    seed, arm, topology, owner, who = args
    physics = order.FieldPhysics(inhibition=recall.INHIBITION)
    groups = [np.flatnonzero(owner == j) for j in who]
    _, old, new = recall.teach(seed, arm, topology, physics, 0)
    f = order.Field(physics, 3_000_000 + seed, SETTLE_MS + 3 * PHASE_MS, topology, new)
    ends = zip(f.src, f.dst, f.w, strict=True)
    f.w = np.array([old.get((int(s), int(t)), x) for s, t, x in ends])
    order.lib().sim_weights(f.ptr, order._d(f.w))
    drawn = f.noise
    f.run(SETTLE_MS)
    rows, about = [], []
    for w, way in enumerate(WAYS):
        g, ms = f.branch(), length(way)
        g.use_noise(thinned(drawn, kept(way, drawn[2], seed)))
        if way in ("silent", "noisy"):
            g.inject(
                (SKIP_MS + k * POKE_EVERY_MS + off, r, c)
                for k in range(POKES)
                for off, r, c in order.poke(order.PLACES["LR"[k % 2]])
            )
        t, u = g.run(ms)
        t = t - SETTLE_MS
        at, a = asm.onsets(asm.ms_raster(t, u, ms, g.n), groups)
        rows.append(np.stack([np.full_like(at, w), a, at], 1))
        part = np.histogram(t, np.arange(4) * PHASE_MS)[0]
        about.append([*part, order.held(t, g.n, 20)])
    return np.concatenate(rows), about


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
            todo = [(s, a, topology, raw["owner"], who) for a in ARMS for s in seeds]
            lives, n = pool.map(life, todo, chunksize=1), len(seeds)
            # arm, life, way, place, ms
            rows = [np.insert(r, [0, 0], divmod(i, n), 1) for i, (r, _) in enumerate(lives)]
            raw["onsets"] = np.concatenate(rows).astype(np.uint32)
            raw["about"] = np.array([x for _, x in lives], np.float32).reshape(len(ARMS), n, 4, 4)
    return raw


def through(at: dict[str, np.ndarray], path: tuple[str, ...]) -> list[float]:
    """Of the pokes on the path's first place: how often it comes on within 50 ms, and how
    often the middle then comes on 1-80 ms later and the end 1-80 ms after that."""
    first = SKIP_MS + POKE_EVERY_MS * np.arange("LR".index(path[0]), POKES, 2)
    came, ran = 0, 0
    for p in first:
        a, m, e = (at[x][(at[x] >= p) & (at[x] < p + relay.RUN_MS)] for x in path)
        a = a[a < p + order.DIRECT_MS]
        came += len(a) > 0
        ran += recall.runs(a, m, e) > 0
    return [came / len(first), ran / len(first)]


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    out: dict[str, Any] = {"topology": topology, "usable": bool(raw["usable"])}
    if not out["usable"]:
        return out
    n, ev = len(raw["seeds"]), raw["onsets"].astype(np.int64)
    # which field's runs along which path: own, reverse, shuffled; mean over both paths and lives
    for kind in ("own", "reverse", "shuffled"):
        got: dict[str, list[float]] = {}
        for taught, path in OWN.items():
            arm = {"own": taught, "reverse": taught[::-1]}.get(kind, kind)
            mine = ev[ev[:, 0] == ARMS.index(arm)]
            for i in range(n):
                one = mine[mine[:, 1] == i]

                def places(w: int) -> dict[str, np.ndarray]:
                    x = one[one[:, 2] == w]  # noqa: B023
                    return {p: np.sort(x[x[:, 3] == j, 4]) for j, p in enumerate("LMR")}

                def rate(at: dict[str, np.ndarray], start: int) -> float:
                    lo, hi = start + SKIP_MS, start + PHASE_MS
                    part = [at[p][(at[p] >= lo) & (at[p] < hi)] for p in path]  # noqa: B023
                    return recall.runs(*part) * 60_000 / (PHASE_MS - SKIP_MS)

                at = places(0)
                for k, name in enumerate(("on", "off", "back")):
                    got.setdefault(name, []).append(rate(at, k * PHASE_MS))
                got.setdefault("half", []).append(rate(places(1), 0))
                for w in (2, 3):
                    came, ran = through(places(w), path)
                    got.setdefault(f"{WAYS[w]}_came", []).append(came)
                    got.setdefault(f"{WAYS[w]}_through", []).append(ran)
        out |= {f"{k}_{kind}": round(float(np.mean(v)), 5) for k, v in got.items()}
    about = raw["about"].mean((0, 1))
    hz = about[0, :3] / len(raw["owner"]) / (PHASE_MS / 1000)
    out |= {f"rate_{k}": round(float(x), 4) for k, x in zip(("on", "off", "back"), hz, strict=True)}
    held = raw["about"][..., 3] >= amount.weaker.HIGH_HZ
    out |= {f"runaway_{w}": int(held[:, :, i].sum()) for i, w in enumerate(WAYS)}
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Mean over wirings with a t interval, and the lines of the plan."""

    def col(k: str) -> np.ndarray:
        return np.array([r[k] for r in rows], float)

    def mean(x: np.ndarray) -> list[float]:
        return amount.interval(x, LEVEL)

    out: dict[str, Any] = {"wirings": len(rows)}
    out |= {k: mean(col(k)) for k in rows[0] if k not in ("topology", "usable")}
    out |= {k: int(col(k).sum()) for k in rows[0] if k.startswith("runaway")}
    share = {
        "off_less": mean(LOST * col("on_own") - col("off_own")),
        "back_more": mean(col("back_own") - BACK * col("on_own")),
        "back_over_reverse": mean(col("back_own") - col("back_reverse")),
        "back_over_shuffled": mean(col("back_own") - col("back_shuffled")),
        "carried": mean(col("silent_through_own") - CARRIED * col("noisy_through_own")),
        "silent_over_reverse": mean(col("silent_through_own") - col("silent_through_reverse")),
        "silent_over_shuffled": mean(col("silent_through_own") - col("silent_through_shuffled")),
    }
    out |= share
    up = {k: v[1] > 0 for k, v in share.items()}
    out["lines"] = {
        "T1": up["off_less"],
        "T2": up["back_more"],
        "T3": up["back_over_reverse"] and up["back_over_shuffled"],
        "T4": up["carried"],
        "T5": up["silent_over_reverse"] and up["silent_over_shuffled"],
    }
    out["lines_met"] = sum(out["lines"].values())
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[6300, 6308], help="first, last + 1")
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
    command = f"python research/spontaneous-recall/code/trigger.py --out {shown(a.out)}"
    config = {"phase_ms": PHASE_MS, "skip_ms": SKIP_MS, "pokes": POKES, "level": LEVEL}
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
