"""One field is taught two orders. With no input at all, do both come up, and unmixed?

    python research/spontaneous-recall/code/two_recall.py --out DIR --topology 1000
    python research/spontaneous-recall/code/two_recall.py --out DIR --check       # from raw
    python research/spontaneous-recall/code/two_recall.py --out DIR --across ROOT # all wirings

The field and the six places are those of assembly-chain experiment 9 (two.py): A -> M -> B and
C -> N -> D, mixed ("X"), and in other fields the same with the ends B and D exchanged ("Y").
Then no input ever arrives again. A run is a start, a middle and an end coming on one after the
other. "own" runs are in a taught order; "mixed" runs begin like one and end like the other. The
same three places are own in X and mixed in Y, so where the places lie cancels out.
Lines: ../notes/exp2_plan_20261230.md.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import recall
import two  # recall puts assembly-chain on the path
from recall import amount, asm, grow, grown, order, relay

FIRST, NEEDED, SEEDS = 1000, 24, (1700, 1712)
SETTLE_MS, QUIET_MS, STEP_MS, SHIFTS = recall.SETTLE_MS, 60_000, 40, 20
ARMS = ("X", "Y", "only_A", "only_C", "shuffled_X", "shuffled_Y", "none")
# held, alive: as in recall.py. path: held, with only the new links that run along a taught order;
# lot: held, with as many new links, drawn by lot from all of them
MODES = ("held", "alive", "path", "lot")
JUDGED = ("held", "alive")
PHYSICS = order.FieldPhysics(inhibition=two.INHIBITION, width=two.WIDTH)

# ---------------------------------------------------------------- running the field


def cycles(arm: str, seed: int, places: dict[str, range]) -> list[Any]:
    """Every arm has the same 40 slots of 500 ms; those of an order not taught stay empty."""
    if arm == "none":
        return [[]] * (2 * two.CYCLES)
    pair = "Y" if arm.endswith("Y") else "X"
    turn = np.random.default_rng(4_000_000 + seed).permutation([0, 1] * two.CYCLES)  # as two.py
    rng = np.random.default_rng(5_000_000 + seed)
    out = []
    for k in turn:
        names = two.orders("separate", pair)[k]
        if arm == f"only_{'CA'[names[0] == 'A']}" or not arm.startswith("only"):
            if arm.startswith("shuffled"):
                names = [names[i] for i in rng.permutation(3)]
            at = enumerate(names)
            out.append(
                [(relay.GAP_MS * i, r, c) for i, p in at for _, r, c in order.poke(places[p])]
            )
        else:
            out.append([])
    return out


def teach(seed: int, arm: str, topology: int, places: Any, quiet: int) -> tuple[Any, ...]:
    """The field one second after the last slot, its old weights and its new links."""
    recall.install()
    ref = order.Field(PHYSICS, 0, 1, topology)
    slots = cycles(arm, seed, places)
    total = order.TRAIN_SETTLE_MS + len(slots) * order.EVERY_MS + order.REST_MS
    mech = order.UsePlasticity(grown.WIDE)
    live = order.FastLive(PHYSICS, 1_000_000 + seed, mech, total + quiet, topology)
    grow.use(live, ref.src, ref.dst, ref.w, two.GROWTH["grow"], seed, PHYSICS.width)
    live.run(order.TRAIN_SETTLE_MS)
    for pokes in slots:
        if pokes:
            live.inject(pokes)
        live.run(order.EVERY_MS)
    live.run(order.REST_MS)
    links = zip(ref.src, ref.dst, ref.w, strict=True)
    keys = sorted((int(s), int(t)) for s, t, w in links if w > 0)
    return live, dict(zip(keys, live._get()[0][: len(keys)], strict=True)), grow.born(live)


def on_path(new: np.ndarray, pair: str, places: dict[str, range]) -> np.ndarray:
    """Which new links go from a place to a later one of the same taught order."""
    x, y = (new[:, i].astype(int) % PHYSICS.width for i in (0, 1))
    out = np.zeros(len(new), bool)
    for a, m, b in two.orders("separate", pair):
        for p, q in ((a, m), (m, b), (a, b)):
            out |= np.isin(x, places[p]) & np.isin(y, places[q])
    return out


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    """Rows of (mode, place, ms); per mode the rate (Hz), the rate held for 200 ms, new links."""
    seed, arm, topology, owner, who, at, quiet = args
    places = {p: range(s, s + two.SIZE) for p, s in at.items()}
    groups = [np.flatnonzero(owner == j) for j in who]
    live, old, new = teach(seed, arm, topology, places, SETTLE_MS + quiet)
    live.run(SETTLE_MS)
    keep = {"held": np.ones(len(new), bool)}
    if arm in two.PAIRS:
        keep["path"] = on_path(new, arm, places)
        drawn = np.random.default_rng(seed).permutation(len(new))
        keep["lot"] = np.isin(np.arange(len(new)), drawn[: keep["path"].sum()])
    rows, about = [], np.zeros((len(MODES), 3))
    for m, mode in enumerate(MODES):
        if mode == "alive":
            (t, u), links = recall.spikes(live, quiet), len(new)
        elif mode in keep:
            f = order.Field(PHYSICS, 3_000_000 + seed, SETTLE_MS + quiet, topology, new[keep[mode]])
            ends = zip(f.src, f.dst, f.w, strict=True)
            f.w = np.array([old.get((int(s), int(t)), x) for s, t, x in ends])
            order.lib().sim_weights(f.ptr, order._d(f.w))
            f.run(SETTLE_MS)
            t, u = f.run(quiet)
            t, links = t - SETTLE_MS, keep[mode].sum()
        else:
            continue
        ms, a = asm.onsets(asm.ms_raster(t, u, quiet, live.n), groups)
        rows.append(np.stack([np.full_like(ms, m), a, ms], 1))
        about[m] = len(t) / live.n / (quiet / 1000), order.held(t, live.n, 20), links
    return np.concatenate(rows), about


def places_of(pool: Any, seeds: list[int], topology: int) -> dict[str, Any]:
    """Assemblies and places, both from the field before learning; two.held_out says if it is
    usable."""
    raw = order.exp1.find_assemblies(pool, topology, PHYSICS)
    todo = [(s, topology, raw["owner"], PHYSICS) for s in two.SCREEN]
    at = two.choose(np.mean(pool.map(two.screen, todo, chunksize=1), 0), topology)
    raw |= {"at": np.array(list(at.values()), int), "seeds": np.array(seeds)}
    if at:
        todo = [(s, None, topology, raw["owner"], PHYSICS, at) for s in seeds]
        raw |= {
            f"before_{k}": v for k, v in two.pack(pool.map(two.life, todo, 1), len(seeds)).items()
        }
    return raw


def collect(seeds: list[int], topology: int, jobs: int, quiet: int) -> dict[str, Any]:
    """The places are chosen, and the wiring kept or dropped, before anything is taught."""
    with Pool(jobs) as pool:
        raw = places_of(pool, seeds, topology)
        raw["quiet_ms"] = np.array(quiet)
        owner = raw["owner"]
        found = two.held_out(raw)
        if found["usable"]:
            who = [found["place_assembly"][p] for p in two.NAMES]
            todo = [(s, a, topology, owner, who, found["at"], quiet) for a in ARMS for s in seeds]
            lives = pool.map(life, todo, chunksize=1)
            n = len(seeds)
            # arm, life, mode, place, ms
            rows = [np.insert(r, [0, 0], divmod(i, n), 1) for i, (r, _) in enumerate(lives)]
            raw["onsets"] = np.asfortranarray(np.concatenate(rows).astype(np.uint32))
            about = np.array([x for _, x in lives], np.float32)
            raw["about"] = about.reshape(len(ARMS), n, len(MODES), 3)
    return raw


# ---------------------------------------------------------------- reading the result

# every start, middle and end; the first two are the orders of X, the next two those of Y
RUNS = [o for p in two.PAIRS for o in two.orders("separate", p)]
RUNS += [(a, m, e) for a in "AC" for m in "MN" for e in "BD" if (a, m, e) not in RUNS]


def per_minute(raw: dict[str, Any], step: int = STEP_MS) -> dict[str, np.ndarray]:
    """(arm, mode, life, one of RUNS) runs per minute; chance: the same for each of SHIFTS times
    that every Assembly's onsets were moved round by their own random amount (last axis);
    on: (arm, mode, life, place) onsets per minute."""
    n, quiet = len(raw["seeds"]), int(raw["quiet_ms"])
    ev = raw["onsets"].astype(np.int64)
    out = {"run": np.zeros((len(ARMS), len(MODES), n, len(RUNS)))}
    out["chance"] = np.zeros((*out["run"].shape, SHIFTS))
    out["on"] = np.zeros((len(ARMS), len(MODES), n, len(two.NAMES)))
    rng = np.random.default_rng(1)
    shape = (len(ARMS), n, len(MODES), len(two.NAMES))
    key = np.ravel_multi_index(ev[:, :4].T, shape)
    cuts = np.cumsum(np.bincount(key, minlength=np.prod(shape)))[:-1]
    by = np.split(ev[np.argsort(key, kind="stable"), 4], cuts)
    for a, i, m in np.ndindex(len(ARMS), n, len(MODES)):
        k = np.ravel_multi_index((a, i, m, 0), shape)
        at = {p: np.sort(by[k + j]) for j, p in enumerate(two.NAMES)}
        out["on"][a, m, i] = [len(x) for x in at.values()]
        out["run"][a, m, i] = [recall.runs(*(at[p] for p in r), step) for r in RUNS]
        if ARMS[a] in two.PAIRS and MODES[m] in JUDGED:
            for s in range(SHIFTS):
                moved = {p: np.sort((x + rng.integers(quiet)) % quiet) for p, x in at.items()}
                got = [recall.runs(*(moved[p] for p in r), step) for r in RUNS[:4]]
                out["chance"][a, m, i, :4, s] = got
    return {k: v / (quiet / 60_000) for k, v in out.items()}


ARM = {a: i for i, a in enumerate(ARMS)}
# per pairing and taught order: its own run, and the run that ends like the other order
OWN = {"X": ((0, 2), (1, 3)), "Y": ((2, 0), (3, 1))}
AGAINST = ("shuffled", "none", "chance")
HALF, FLAT, LEVEL = 0.5, 0.1, 1 - 0.05 / len(JUDGED)
UP, CLEAN = 6.0, 0.5  # runs per minute; mixed runs per own run at most


def fields(run: np.ndarray, pair: str) -> dict[str, np.ndarray]:
    """Per field (life). An order comes up: its own runs come at least UP times a minute. It is
    clean: it comes up, and runs that start like it but end like the other are at most half as many.
    "if_apart": how often both would come up if one said nothing about the other.
    ``run``: (life, one of RUNS)."""
    own, mixed = (run[:, [w[k] for w in OWN[pair]]] for k in (0, 1))
    up = own >= UP
    clean = up & (mixed <= CLEAN * own)
    return {
        "up": up.mean(1), "clean": clean.mean(1), "mixed_up": (mixed >= UP).mean(1),
        "any": up.any(1), "both": up.all(1), "both_clean": clean.all(1),
        "if_apart": np.full(len(up), up[:, 0].mean() * up[:, 1].mean()),
        "own": own.mean(1), "mixed": mixed.mean(1),
    }  # fmt: skip


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    """Shares of the fields of one wiring, both pairings together."""
    out: dict[str, Any] = {"topology": topology, "assemblies": int(raw["owner"].max()) + 1}
    out |= two.held_out(raw)
    if not out["usable"]:
        return out
    for step in (STEP_MS, 2 * STEP_MS):
        got, tail = per_minute(raw, step), "" if step == STEP_MS else f"_{step}ms"
        for m, mode in enumerate(MODES):
            run = got["run"][:, m]
            read = {"taught": lambda p, x=run: x[ARM[p]]}
            if mode in JUDGED:
                read["shuffled"] = lambda p, x=run: x[ARM[f"shuffled_{p}"]]
                read["none"] = lambda p, x=run: x[ARM["none"]]
                read["chance"] = lambda p, x=got["chance"][:, m]: x[ARM[p]]
            for name, f in read.items():
                if name == "chance":  # first judge every shift like a field, then take the mean
                    both = [fields(x, p) for p in two.PAIRS for x in np.moveaxis(f(p), -1, 0)]
                else:
                    both = [fields(f(p), p) for p in two.PAIRS]
                for k in both[0]:
                    x = float(np.mean([b[k] for b in both]))
                    out[f"{k}_{name}_{mode}{tail}"] = round(x, 4)
            if mode in JUDGED:
                # the orders of X: taught alone, and taught together
                alone = np.stack([run[ARM["only_A"], :, 0], run[ARM["only_C"], :, 1]])
                together = run[ARM["X"], :, :2]
                out[f"alone_{mode}{tail}"] = round(float((alone >= UP).mean()), 4)
                out[f"together_{mode}{tail}"] = round(float((together >= UP).mean()), 4)
    about, pairs = raw["about"], [ARM[p] for p in two.PAIRS]
    for m, mode in enumerate(MODES):
        out[f"hz_{mode}"] = round(float(about[pairs, :, m, 0].mean()), 3)
        out[f"links_{mode}"] = round(float(about[pairs, :, m, 2].mean()), 1)
    out["runaway"] = int((about[..., 1] >= amount.weaker.HIGH_HZ).sum())
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The lines of the plan. Mean over wirings with a t interval."""

    def col(k: str) -> np.ndarray:
        return np.array([r[k] for r in rows], float)

    skip = ("topology", "usable", "at", "place_assembly")
    out: dict[str, Any] = {"wirings": len(rows)}
    out |= {k: amount.interval(col(k), LEVEL) for k in rows[0] if k not in skip}
    out["runaway"] = int(col("runaway").sum())
    verdict = {}
    for end in [f"_{m}{tail}" for tail in ("", f"_{2 * STEP_MS}ms") for m in JUDGED]:
        up = col(f"up_taught{end}")
        minus = {f"over_{k}": up - col(f"up_{k}{end}") for k in AGAINST}
        minus["over_mixed"] = up - col(f"mixed_up_taught{end}")
        minus["cost"] = col(f"alone{end}") - col(f"together{end}")
        minus["pull"] = col(f"both_taught{end}") - col(f"if_apart_taught{end}")
        got = {k: amount.interval(x, LEVEL) for k, x in minus.items()}
        out |= {f"{k}{end}": v for k, v in got.items()}
        whole = out[f"both_clean_taught{end}"]
        out[f"most{end}"] = int((col(f"both_clean_taught{end}") > HALF).sum())
        judged = {
            "comes_up": all(got[f"over_{k}"][1] > 0 for k in AGAINST),
            "apart": got["over_mixed"][1] > 0,
            "both_clean": "yes" if whole[1] > HALF else "no" if whole[2] < HALF else "open",
        }
        for k in ("cost", "pull"):
            x = got[k]
            flat = x[1] > -FLAT and x[2] < FLAT
            judged[k] = "more" if x[1] > 0 else "less" if x[2] < 0 else "level" if flat else "open"
        verdict[end[1:]] = judged
    for mode in ("path", "lot"):
        for k in ("up", "mixed_up", "both_clean"):
            x = col(f"{k}_taught_{mode}") - col(f"{k}_taught_held")
            out[f"{k}_{mode}_minus_held"] = amount.interval(x, LEVEL)
    return out | {"verdict": verdict}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=list(SEEDS), help="first, last + 1")
    p.add_argument("--topology", type=int, default=FIRST)
    p.add_argument("--quiet", type=int, default=QUIET_MS, help="ms without input that are read")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    p.add_argument("--again", action="store_true", help="rewrite the summary from raw.npz")
    p.add_argument("--across", type=Path, help="combine every wiring under this directory")
    a = p.parse_args()
    if a.check:
        old = json.loads((a.out / "summary.json").read_text())
        with np.load(a.out / "raw.npz") as z:
            again = json.loads(json.dumps(summarise(dict(z), old["topology"])))
        if again != old:
            raise SystemExit(f"{a.out}/summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    shown, seeds = order.exp1.shown, list(range(*a.seeds))
    command = f"python research/spontaneous-recall/code/two_recall.py --out {shown(a.out)}"
    config = {"inhibition": two.INHIBITION, "width": two.WIDTH, "cycles": two.CYCLES}
    config |= {"settle_ms": SETTLE_MS, "quiet_ms": a.quiet, "step_ms": STEP_MS, "up": UP}
    config |= {"clean": CLEAN, "gap_ms": relay.GAP_MS, "level": LEVEL}
    if a.across:
        dirs = sorted(d.parent for d in a.across.glob("topology*/summary.json"))
        rows = [json.loads((d / "summary.json").read_text()) for d in dirs]
        used = [r for r in rows if r["usable"]]
        summary: dict[str, Any] = {"run": len(rows), "usable": len(used)}
        if len(used) >= NEEDED:  # the plan: fewer, no numbers
            summary |= over_wirings(used)
        command += f" --across {shown(a.across)}"
        raw_files = [f"{shown(d)}/summary.json" for d in dirs]
    else:
        if a.again:
            with np.load(a.out / "raw.npz") as z:
                raw = dict(z)
        else:
            raw = collect(seeds, a.topology, a.jobs, a.quiet)
            np.savez_compressed(a.out / "raw.npz", **raw)
        summary = summarise(raw, a.topology)
        config["topology"] = a.topology
        command += f" --topology {a.topology} --seeds {a.seeds[0]} {a.seeds[1]} --quiet {a.quiet}"
        raw_files = [f"{shown(a.out)}/raw.npz"]
    extra = {"theme": "spontaneous-recall", "command": command, "seeds": seeds}
    order.record(a.out, summary, extra | {"config": config, "raw": raw_files})
    print(json.dumps({"usable": summary["usable"], **summary.get("verdict", {})}))


if __name__ == "__main__":
    main()
