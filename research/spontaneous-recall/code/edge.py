"""Does a learned chain run best right at the edge between dying out and running away?

    python research/spontaneous-recall/code/edge.py --out DIR --topology 24360
    python research/spontaneous-recall/code/edge.py --out DIR --check       # recompute from raw
    python research/spontaneous-recall/code/edge.py --out DIR --across ROOT # all wirings

Same taught fields as recall.py ("held"). The field settles as it always does; from the moment
one end is poked, every link passes on ``gain`` times as much. Too little and the firing dies at
once, too much and the field runs away. We watch for 500 ms.
Lines: ../notes/exp14_plan_20270102.md.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import recall
from fatigue import ARMS, KINDS, PATHS, POKED, through
from recall import amount, asm, order, relay

GAINS = (0.6, 0.8, 1.0, 1.2, 1.4, 2.0, 2.5, 3.0)
# the plan: cut short, as it is, best in the small try, where the first runaways come
WEAK, USUAL, BEST, NEAR = "0.6", "1", "1.2", "2"
SEE_MS, BIN_MS, REPS, EVERY_MS, SETTLE_MS = 500, 10, 16, 600, recall.SETTLE_MS
HARD = amount.weaker.HIGH_HZ * BIN_MS / 1000  # spikes per unit and bin, reverberation's line
LATE = slice(30, 50)  # bins: firing hard in all of 300-500 ms after the poke = ran away
FIRST, NEEDED, LAST, LEVEL = 24_360, 32, 24_479, 0.99
NO_RUNAWAY = 0.02


def life(args: tuple[int, str, int, np.ndarray, list[int]]) -> tuple[np.ndarray, ...]:
    """Spikes of the whole field (gain, repetition, poked, bin), onsets as rows of
    (gain, repetition, poked, place, ms), and the rate at rest before the first poke."""
    seed, arm, topology, owner, who = args
    groups = [np.flatnonzero(owner == j) for j in who]
    _, old, new = recall.teach(
        seed, arm, topology, order.FieldPhysics(inhibition=recall.INHIBITION), 0
    )
    count = np.zeros((len(GAINS), REPS, len(POKED), SEE_MS // BIN_MS), int)
    rows, rest = [], np.zeros(len(GAINS), np.float32)
    physics = order.FieldPhysics(inhibition=recall.INHIBITION)
    total = SETTLE_MS + REPS * EVERY_MS + SEE_MS
    f = order.Field(physics, 3_000_000 + seed, total, topology, new)
    ends = zip(f.src, f.dst, f.w, strict=True)
    f.w = np.array([old.get((int(s), int(t)), x) for s, t, x in ends])
    order.lib().sim_weights(f.ptr, order._d(f.w))
    t, _ = f.run(SETTLE_MS)
    rest[:] = (t >= SETTLE_MS / 2).sum() / f.n / (SETTLE_MS / 2000)
    for k in range(REPS):
        for i, gain in enumerate(GAINS):
            for p, place in enumerate(POKED):
                g = f.branch()
                order.lib().sim_weights(g.ptr, order._d(f.w * gain))
                if place:
                    g.inject(order.poke(order.PLACES[place]))
                t, u = g.run(SEE_MS)
                t = t - f.t
                bins = np.minimum(t // BIN_MS, SEE_MS // BIN_MS - 1).astype(int)
                np.add.at(count[i, k, p], bins, 1)
                ms, a = asm.onsets(asm.ms_raster(t, u, SEE_MS, f.n), groups)
                rows.append(np.stack([*(np.full_like(ms, x) for x in (i, k, p)), a, ms], 1))
        f.run(EVERY_MS)
    return count.astype(np.uint16), np.concatenate(rows).astype(np.uint16), rest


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
            count, rows, rest = zip(*pool.map(life, todo, chunksize=1), strict=True)
            n = len(seeds)
            raw["spikes"] = np.array(count).reshape(len(ARMS), n, *count[0].shape)
            # arm, life, gain, repetition, poked, place, ms
            rows = [np.insert(r, [0, 0], divmod(i, n), 1) for i, r in enumerate(rows)]
            raw["onsets"] = np.concatenate(rows)
            raw["rest"] = np.array(rest).reshape(len(ARMS), n, len(GAINS))
    return raw


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    out: dict[str, Any] = {"topology": topology, "usable": bool(raw["usable"])}
    if not out["usable"]:
        return out
    n, units = len(raw["seeds"]), len(raw["owner"])
    ev, spikes = raw["onsets"].astype(int), raw["spikes"].astype(float)
    # arm, life, gain, repetition, poked
    away = (spikes[..., LATE] >= HARD * units).all(-1)
    for i, gain in enumerate(GAINS):
        name = f"{gain:g}"
        for kind in KINDS:
            got = []
            for path in PATHS:
                a = ARMS.index({"own": path, "reverse": path[::-1]}.get(kind, kind))
                p = POKED.index(path[0])
                # a run that ends in a runaway is no run
                x = ev[(ev[:, 0] == a) & (ev[:, 2] == i) & (ev[:, 4] == p)]
                x = x[~away[a, x[:, 1], i, x[:, 3], p]]
                rows = np.column_stack([x[:, 1] * REPS + x[:, 3], x[:, 5], x[:, 6]])
                got.append(through(rows, path)[1] / n / REPS)
            out[f"through_{name}_{kind}"] = round(float(np.mean(got)), 5)
        order_kept = out[f"through_{name}_own"] - out[f"through_{name}_reverse"]
        out[f"order_{name}"] = round(order_kept, 5)
        out[f"away_{name}"] = round(float(away[:, :, i, :, 1:].mean()), 5)
        out[f"away_rest_{name}"] = round(float(away[:, :, i, :, 0].mean()), 5)
        extra = (spikes[:, :, i, :, 1:] - spikes[:, :, i, :, :1]).mean((0, 1, 2, 3)) / units
        out[f"extra_{name}"] = [round(float(v), 4) for v in extra.reshape(10, 5).sum(1)]
        out[f"rate_{name}"] = round(float(raw["rest"][:, :, i].mean()), 4)
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Mean over wirings with a t interval, and the lines of the plan."""

    def col(k: str) -> np.ndarray:
        return np.array([r[k] for r in rows], float)

    def mean(x: np.ndarray) -> list[float]:
        return amount.interval(x, LEVEL)

    out: dict[str, Any] = {"wirings": len(rows)}
    single = [k for k in rows[0] if k.startswith(("through", "order", "away", "rate"))]
    out |= {k: mean(col(k)) for k in single}
    for gain in GAINS:
        name = f"{gain:g}"
        out[f"extra_{name}"] = [round(float(v), 4) for v in col(f"extra_{name}").mean(0)]
        out[f"order_{BEST}_over_{name}"] = mean(col(f"order_{BEST}") - col(f"order_{name}"))
    out["usual_over_near"] = mean(col(f"order_{USUAL}") - col(f"order_{NEAR}"))
    more = col(f"through_{NEAR}_reverse") - col(f"through_{BEST}_reverse")
    out["reverse_near_over_best"] = mean(more)
    out["best"] = {f"{g:g}": 0 for g in GAINS}
    for best in np.argmax([col(f"order_{g:g}") for g in GAINS], 0):
        out["best"][f"{GAINS[best]:g}"] += 1
    out["lines"] = {
        "E1": all(
            out[f"away_{x}"][2] < NO_RUNAWAY and out[f"order_{x}"][1] > 0 for x in (USUAL, BEST)
        ),
        "E2": out[f"order_{BEST}_over_{WEAK}"][1] > 0,
        "E3": out[f"order_{BEST}_over_{NEAR}"][1] > 0,
        "E4": out["reverse_near_over_best"][1] > 0,
        "E5": out["usual_over_near"][1] > 0,
    }
    out["lines_met"] = sum(out["lines"].values())
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[6700, 6708], help="first, last + 1")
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
    command = f"python research/spontaneous-recall/code/edge.py --out {shown(a.out)}"
    config = {"gains": GAINS, "see_ms": SEE_MS, "repetitions": REPS, "level": LEVEL}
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
    extra |= {"config": config, "raw": raw_files}
    order.record(a.out, summary, extra)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
