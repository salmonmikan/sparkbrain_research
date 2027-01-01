"""Does fatigue carry a learned chain on to the next place, or only quiet the places behind it?

    python research/spontaneous-recall/code/fatigue.py --out DIR --topology 24240
    python research/spontaneous-recall/code/fatigue.py --out DIR --check       # recompute from raw
    python research/spontaneous-recall/code/fatigue.py --out DIR --across ROOT # all wirings

Same taught fields as recall.py ("held"). One end is poked and we watch the three places for
200 ms. Four forms of the same field, with the same noise: "as_is", fatigue as it always is;
"none", no fatigue from the moment the taught links are put in; "double", twice the fatigue from
then on; "none_late", as_is until the poke and no new fatigue after it.
Lines: ../notes/exp13_plan_20270102.md.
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
PATHS = ("LMR", "RML")  # the poke is on the first place, the chain would run along it
KINDS = ("own", "reverse", "shuffled")
USUAL = order.FieldPhysics().fatigue_increment
FORMS = {  # fatigue per spike: from the start, from the poke on
    "as_is": (USUAL, USUAL),
    "none": (0.0, 0.0),
    "double": (2 * USUAL, 2 * USUAL),
    "none_late": (USUAL, 0.0),
}
POKED = (None, "L", "R")
SEE_MS, BIN_MS, REPS, EVERY_MS, SETTLE_MS = 200, 10, 24, 500, recall.SETTLE_MS
BEHIND = slice(5, 15)  # bins: 50-150 ms after the poke
FIRST, NEEDED, LAST, LEVEL = 24_240, 32, 24_359, 0.99
SAME, MORE = 0.1, 0.5  # the plan's lines: share of pokes, spikes per unit


def life(args: tuple[int, str, int, np.ndarray, list[int]]) -> tuple[np.ndarray, ...]:
    """Spikes (form, repetition, poked, bin, place or elsewhere), rows of (form, repetition,
    poked, place, ms) for the places' onsets, and (form, rate before | highest rate held)."""
    seed, arm, topology, owner, who = args
    groups = [np.flatnonzero(owner == j) for j in who]
    part = np.full(len(owner), 3)
    for k, g in enumerate(groups):
        part[g] = k
    _, old, new = recall.teach(
        seed, arm, topology, order.FieldPhysics(inhibition=recall.INHIBITION), 0
    )
    count = np.zeros((len(FORMS), REPS, len(POKED), SEE_MS // BIN_MS, 4), int)
    rows, about = [], np.zeros((len(FORMS), 2), np.float32)
    for i, (start, late) in enumerate(FORMS.values()):
        physics = order.FieldPhysics(inhibition=recall.INHIBITION, fatigue_increment=start)
        total = SETTLE_MS + REPS * EVERY_MS + SEE_MS
        f = order.Field(physics, 3_000_000 + seed, total, topology, new)
        ends = zip(f.src, f.dst, f.w, strict=True)
        f.w = np.array([old.get((int(s), int(t)), x) for s, t, x in ends])
        order.lib().sim_weights(f.ptr, order._d(f.w))
        t, _ = f.run(SETTLE_MS)
        about[i, 0] = (t >= SETTLE_MS / 2).sum() / f.n / (SETTLE_MS / 2000)
        for k in range(REPS):
            for p, place in enumerate(POKED):
                g = f.branch()
                g.fatigue(late)
                if place:
                    g.inject(order.poke(order.PLACES[place]))
                t, u = g.run(SEE_MS)
                t = t - f.t
                bins = np.minimum(t // BIN_MS, SEE_MS // BIN_MS - 1).astype(int)
                np.add.at(count[i, k, p], (bins, part[u]), 1)
                ms, a = asm.onsets(asm.ms_raster(t, u, SEE_MS, f.n), groups)
                rows.append(np.stack([*(np.full_like(ms, x) for x in (i, k, p)), a, ms], 1))
                about[i, 1] = max(about[i, 1], order.held(t, f.n, 15))
            f.run(EVERY_MS)
    return count.astype(np.uint16), np.concatenate(rows).astype(np.uint8), about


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
            count, rows, about = zip(*pool.map(life, todo, chunksize=1), strict=True)
            n = len(seeds)
            raw["spikes"] = np.array(count).reshape(len(ARMS), n, *count[0].shape)
            # arm, life, form, repetition, poked, place, ms
            rows = [np.insert(r, [0, 0], divmod(i, n), 1) for i, r in enumerate(rows)]
            raw["onsets"] = np.concatenate(rows)
            raw["about"] = np.array(about).reshape(len(ARMS), n, len(FORMS), 2)
    return raw


def through(rows: np.ndarray, path: str) -> tuple[float, float]:
    """Rows of (life and repetition, place, ms) after pokes on the path's first place. How many
    pokes turn it on within 50 ms, and how many then run on: the middle 1-80 ms after it, the
    end 1-80 ms after that."""
    came = ran = 0
    for trial in np.unique(rows[:, 0]):
        x = rows[rows[:, 0] == trial]
        a, m, e = (np.sort(x[x[:, 1] == "LMR".index(p), 2]) for p in path)
        a = a[a < order.DIRECT_MS]
        came += len(a) > 0
        ran += recall.runs(a, m, e) > 0
    return came, ran


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    out: dict[str, Any] = {"topology": topology, "usable": bool(raw["usable"])}
    if not out["usable"]:
        return out
    n = len(raw["seeds"])
    sizes = np.array([(raw["owner"] == j).sum() for j in raw["who"]])
    ev, spikes = raw["onsets"].astype(int), raw["spikes"].astype(float)
    for i, form in enumerate(FORMS):
        for kind in KINDS:
            got = []
            for path in PATHS:
                a = ARMS.index({"own": path, "reverse": path[::-1]}.get(kind, kind))
                p = POKED.index(path[0])
                x = ev[(ev[:, 0] == a) & (ev[:, 2] == i) & (ev[:, 4] == p)]
                trial = x[:, 1] * REPS + x[:, 3]
                came, ran = through(np.column_stack([trial, x[:, 5], x[:, 6]]), path)
                # spikes per unit that the poke adds 50-150 ms later, in each place
                extra = (spikes[a, :, i, :, p] - spikes[a, :, i, :, 0]).mean((0, 1))
                place = extra[BEHIND].sum(0)[["LMR".index(q) for q in path]]
                place = place / sizes[["LMR".index(q) for q in path]]
                got.append([came / n / REPS, ran / n / REPS, *place])
            names = ("came", "through", "stays", "middle", "end")
            for name, v in zip(names, np.mean(got, 0), strict=True):
                out[f"{name}_{form}_{kind}"] = round(float(v), 5)
        out[f"rate_{form}"] = round(float(raw["about"][:, :, i, 0].mean()), 4)
        out[f"runaway_{form}"] = int((raw["about"][:, :, i, 1] >= amount.weaker.HIGH_HZ).sum())
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Mean over wirings with a t interval, and the lines of the plan."""

    def col(k: str) -> np.ndarray:
        return np.array([r[k] for r in rows], float)

    def mean(x: np.ndarray) -> list[float]:
        return amount.interval(x, LEVEL)

    def minus(name: str, form: str) -> list[float]:
        return mean(col(f"{name}_{form}_own") - col(f"{name}_as_is_own"))

    out: dict[str, Any] = {"wirings": len(rows)}
    out |= {k: mean(col(k)) for k in rows[0] if k not in ("topology", "usable")}
    out |= {k: int(col(k).sum()) for k in rows[0] if k.startswith("runaway")}
    for form in ("none", "none_late", "double"):
        out[f"through_{form}_minus"] = minus("through", form)
        out[f"stays_{form}_minus"] = minus("stays", form)
    for kind in KINDS[1:]:
        out[f"none_over_{kind}"] = mean(col("through_none_own") - col(f"through_none_{kind}"))

    def same(form: str) -> bool:
        _, lo, hi = out[f"through_{form}_minus"]
        return -SAME < lo and hi < SAME

    out["lines"] = {
        "F1": same("none"),
        "F2": out["none_over_reverse"][1] > 0 and out["none_over_shuffled"][1] > 0,
        "F3": out["stays_none_minus"][1] > MORE,
        "F4": same("none_late") and out["stays_none_late_minus"][1] > MORE,
        "F5": same("double"),
    }
    out["lines_met"] = sum(out["lines"].values())
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[6600, 6608], help="first, last + 1")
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
    command = f"python research/spontaneous-recall/code/fatigue.py --out {shown(a.out)}"
    config = {"forms": FORMS, "see_ms": SEE_MS, "repetitions": REPS, "level": LEVEL}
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
