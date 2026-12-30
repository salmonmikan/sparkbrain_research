"""An order that does not come up by itself: is it gone, or does it only lack a beginning?

    python research/spontaneous-recall/code/cue.py --out DIR --topology 6000
    python research/spontaneous-recall/code/cue.py --out DIR --check       # from raw
    python research/spontaneous-recall/code/cue.py --out DIR --across ROOT # all wirings

The fields, the teaching and the 60 s without input are those of experiment 2 (two_recall.py),
"held" only. The same connections are then read once more, with other noise and with cues: the
start of an order is poked once, or its middle (or, for reference, the start and 40 ms later the
middle). An order that came up less than 6 times a minute by itself is "silent".
Lines: ../notes/exp3_plan_20261230.md.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import two_recall
from recall import amount, asm, order, relay, runs
from two_recall import PHYSICS, SETTLE_MS, STEP_MS, UP, two

FIRST, NEEDED, SEEDS = 6000, 24, (1700, 1712)
QUIET_MS = two_recall.QUIET_MS
ARMS = ("X", "Y", "shuffled_X", "shuffled_Y", "none")
CUES = ((), ("A",), ("C",), ("A", "M"), ("C", "N"), ("M",), ("N",))
RUN_MS, TRIALS = 120, order.BRANCHES
LONG_MS, EVERY = 400, 4  # every 4th trial is followed this long, to see a poke set off a runaway
KINDS = ("taught", "shuffled", "none")


def held(topology: int, noise: int, ms: int, old: dict[Any, float], new: np.ndarray) -> Any:
    """A fresh field with these connections: "held" in two_recall.py."""
    f = order.Field(PHYSICS, noise, ms, topology, new)
    ends = zip(f.src, f.dst, f.w, strict=True)
    f.w = np.array([old.get((int(s), int(t)), x) for s, t, x in ends])
    order.lib().sim_weights(f.ptr, order._d(f.w))
    return f


def free(f: Any, groups: list[np.ndarray], quiet: int) -> tuple[np.ndarray, list[float]]:
    """Rows of (place, ms) without input; the rate and the highest rate held for 200 ms."""
    f.run(SETTLE_MS)
    t, u = f.run(quiet)
    t = t - SETTLE_MS
    ms, a = asm.onsets(asm.ms_raster(t, u, quiet, f.n), groups)
    return np.stack([a, ms], 1), [len(t) / f.n / (quiet / 1000), order.held(t, f.n, 20)]


def cued(f: Any, groups: list[np.ndarray], places: Any) -> tuple[np.ndarray, list[float]]:
    """Rows of (cue, trial, place, ms); the highest rates held for 200 and for 50 ms."""
    f.run(order.WARM_MS)
    rows, burst, high = [], 0.0, 0.0
    for k in range(TRIALS):
        for c, names in enumerate(CUES):
            b = f.branch()
            pokes = [
                (relay.GAP_MS * i, r, x)
                for i, p in enumerate(names)
                for _, r, x in order.poke(places[p])
            ]
            if pokes:
                b.inject(pokes)
            t, u = b.run(RUN_MS)
            burst = max(burst, order.held(t, f.n))
            ms, a = asm.onsets(asm.ms_raster(t - f.t, u, RUN_MS, f.n), groups)
            rows.append(np.stack([np.full_like(ms, c), np.full_like(ms, k), a, ms], 1))
            if k % EVERY == 0:
                later, _ = b.run(LONG_MS - RUN_MS)
                high = max(high, order.held(np.concatenate([t, later]), f.n, 20))
        f.run(order.BETWEEN_MS)
    return np.concatenate(rows), [high, burst]


def links(f: Any, groups: list[np.ndarray]) -> np.ndarray:
    return np.array(
        [[f.w[np.isin(f.src, g) & np.isin(f.dst, h)].sum() for h in groups] for g in groups]
    )


def read(
    seed: int, topology: int, old: Any, new: Any, groups: Any, places: Any, quiet: int
) -> tuple[np.ndarray, ...]:
    """The same connections without input, then with cues; the rates, and the summed weight from
    each place's Assembly to each other one's."""
    rows, about = free(held(topology, 3_000_000 + seed, SETTLE_MS + quiet, old, new), groups, quiet)
    ms = order.WARM_MS + TRIALS * order.BETWEEN_MS + LONG_MS
    f = held(topology, 6_000_000 + seed, ms, old, new)
    link = links(f, groups)
    pokes, high = cued(f, groups, places)
    return rows, pokes, np.array(about + high), link


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, ...]:
    seed, arm, topology, owner, who, at, quiet = args
    places = {p: range(s, s + two.SIZE) for p, s in at.items()}
    groups = [np.flatnonzero(owner == j) for j in who]
    _, old, new = two_recall.teach(seed, arm, topology, places, 0)
    return read(seed, topology, old, new, groups, places, quiet)


def collect(seeds: list[int], topology: int, jobs: int, quiet: int) -> dict[str, Any]:
    """The places are chosen, and the wiring kept or dropped, before anything is taught."""
    with Pool(jobs) as pool:
        raw = two_recall.places_of(pool, seeds, topology)
        found = two.held_out(raw)
        if found["usable"]:
            who = [found["place_assembly"][p] for p in two.NAMES]
            at = found["at"]
            todo = [(s, a, topology, raw["owner"], who, at, quiet) for a in ARMS for s in seeds]
            lives = pool.map(life, todo, chunksize=1)
            n = len(seeds)
            for k, name in enumerate(("free", "cued")):  # arm, life, then the columns of life()
                rows = [np.insert(x[k], [0, 0], divmod(i, n), 1) for i, x in enumerate(lives)]
                raw[name] = np.asfortranarray(np.concatenate(rows).astype(np.uint32))
            raw["about"] = np.array([x[2] for x in lives], np.float32).reshape(len(ARMS), n, 4)
            raw["link"] = np.array([x[3] for x in lives], np.float32).reshape(len(ARMS), n, 6, 6)
            raw["quiet_ms"] = np.array(quiet)
    return raw


# ---------------------------------------------------------------- reading the result


def share(of: np.ndarray, among: np.ndarray) -> float:
    """Share of the trials in which the cue worked; nan if it worked in too few of them."""
    return float((of & among).sum() / among.sum()) if among.sum() >= WORKED else np.nan


def answers(raw: dict[str, Any]) -> dict[str, np.ndarray]:
    """Each (pairing, taught / shuffled / none, life, order).
    own, mixed: runs per minute without input.
    start_on: share of the trials in which the poked start comes on (within 20 ms). Of these: the
    middle follows (to_middle), and then the own or the other end (to_own, to_other).
    With the middle poked alone it comes on in alone_on; of these, the own or the other end follows
    within 60 ms of the poke (mid_own, mid_other). With start and middle poked: middle_on, end_*.
    idle: mid_own with no poke at all, in the same window, of all trials.
    link_1, link_2, link_other: weight from start to middle, from middle to own and other end."""
    n, minutes = len(raw["seeds"]), int(raw["quiet_ms"]) / 60_000
    ev = raw["free"].astype(np.int64)
    free = {(a, i, p): np.empty(0, int) for a, i, p in np.ndindex(len(ARMS), n, len(two.NAMES))}
    for key in np.unique(ev[:, :3], axis=0):
        free[tuple(key.tolist())] = np.sort(ev[(ev[:, :3] == key).all(1), 3])
    on = np.zeros((len(ARMS), n, len(CUES), TRIALS, len(two.NAMES), RUN_MS), bool)
    on[tuple(raw["cued"].astype(np.int64).T)] = True
    soon, gap = relay.GAP_MS // 2, relay.GAP_MS
    out: dict[str, np.ndarray] = {}
    for x, y, i, j in np.ndindex(len(two.PAIRS), len(KINDS), n, 2):
        pair, kind = two.PAIRS[x], KINDS[y]
        arm = ARMS.index({"taught": pair, "shuffled": f"shuffled_{pair}", "none": "none"}[kind])
        names = two.orders("separate", pair)[j]
        a, m, b = (two.NAMES.index(p) for p in names)
        d = two.NAMES.index("D" if names[2] == "B" else "B")
        e, f = [free[arm, i, p] for p in range(len(two.NAMES))], on[arm, i]
        start, both, middle = (f[CUES.index(c)] for c in (names[:1], names[:2], names[1:2]))
        came = start[:, a, :soon].any(1)
        after = both[:, m, gap : gap + soon].any(1)
        alone = middle[:, m, :soon].any(1)
        got = {
            "own": runs(e[a], e[m], e[b], STEP_MS) / minutes,
            "mixed": runs(e[a], e[m], e[d], STEP_MS) / minutes,
            "start_on": came.mean(),
            "to_middle": share(follows(start, a, m), came),
            "to_own": share(two.relayed(start, a, (m,), b), came),
            "to_other": share(two.relayed(start, a, (m,), d), came),
            "middle_on": after.mean(),
            "end_own": share(both[:, b, gap + 1 : gap + 1 + soon + STEP_MS].any(1), after),
            "end_other": share(both[:, d, gap + 1 : gap + 1 + soon + STEP_MS].any(1), after),
            "alone_on": alone.mean(),
            "mid_own": share(middle[:, b, 1 : 1 + soon + STEP_MS].any(1), alone),
            "mid_other": share(middle[:, d, 1 : 1 + soon + STEP_MS].any(1), alone),
            "idle": f[0][:, b, 1 : 1 + soon + STEP_MS].any(1).mean(),
            "link_1": raw["link"][arm, i, a, m],
            "link_2": raw["link"][arm, i, m, b],
            "link_other": raw["link"][arm, i, m, d],
        }
        for k, v in got.items():
            out.setdefault(k, np.zeros((len(two.PAIRS), len(KINDS), n, 2)))[x, y, i, j] = v
    return out


def follows(on: np.ndarray, a: int, m: int) -> np.ndarray:
    """Per trial: a within 20 ms of the poke and m within 40 ms after it."""
    first = on[:, a, : relay.GAP_MS // 2]
    t = first.argmax(1)
    after = np.array([x[m, k + 1 : k + 1 + STEP_MS].any() for x, k in zip(on, t, strict=True)])
    return first.any(1) & after


WORKED = 5  # an order is read only if the cue itself came on in at least this many of the trials
ANSWERS = 0.5  # an order answers a cue if the run follows in at least half of the trials
MOST, NOTHING = 0.5, 0.1  # of the silent orders; of the trials
# whole: poke the start, see the end; first: only as far as the middle; second: poke the middle
CUED = {
    "whole": ("to_own", "to_other"),
    "first": ("to_middle", None),
    "second": ("mid_own", "mid_other"),
}
LEVEL = 1 - 0.05 / len(CUED)


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    """Means over the orders of one wiring that stayed silent without input, and those that did
    not; both pairings together."""
    out: dict[str, Any] = {"topology": topology, "assemblies": int(raw["owner"].max()) + 1}
    out |= two.held_out(raw)
    if not out["usable"]:
        return out
    got = answers(raw)
    quiet = got["own"] < UP
    for y, kind in enumerate(KINDS):
        out[f"silent_{kind}"] = round(float(quiet[:, y].mean()), 4)
        for name, which in (("silent", quiet[:, y]), ("up", ~quiet[:, y])):
            if name == "up" and kind != "taught":
                continue
            seen = {k: v[:, y][which] for k, v in got.items()}
            seen |= {
                f"answers_{cue}": np.where(np.isnan(seen[own]), np.nan, seen[own] >= ANSWERS)
                for cue, (own, _) in CUED.items()
            }
            seen |= {f"read_{cue}": ~np.isnan(seen[own]) for cue, (own, _) in CUED.items()}
            for k, v in seen.items():
                x = v[~np.isnan(v.astype(float))]
                out[f"{k}_{name}_{kind}"] = round(float(x.mean()), 4) if len(x) else None
    out["hz"] = round(float(raw["about"][:2, :, 0].mean()), 3)
    out["runaway"] = int((raw["about"][..., 1:3].max(-1) >= amount.weaker.HIGH_HZ).sum())
    out["burst"] = int((raw["about"][..., 3] >= amount.weaker.HIGH_HZ).sum())
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The lines of the plan. Mean over wirings with a t interval; a wiring without a silent (or
    without an up) order of a kind says nothing about it."""

    def interval(x: np.ndarray) -> list[float]:
        return amount.interval(x[~np.isnan(x)], LEVEL)

    def col(k: str) -> np.ndarray:
        return np.array([np.nan if r[k] is None else r[k] for r in rows], float)

    skip = ("topology", "usable", "at", "place_assembly", "runaway", "burst")
    out: dict[str, Any] = {"wirings": len(rows), "runaway": int(col("runaway").sum())}
    out["burst"] = int(col("burst").sum())
    out |= {k: interval(col(k)) for k in rows[0] if k not in skip}
    out["with_silent"] = int((~np.isnan(col("own_silent_taught"))).sum())
    verdict: dict[str, Any] = {}
    for cue, (own, other) in CUED.items():
        x = col(f"{own}_silent_taught")
        minus = {k: x - col(f"{own}_silent_{k}") for k in ("shuffled", "none")}
        if other:  # X and Y share their first halves, so there is no other one to compare with
            minus["other"] = x - col(f"{other}_silent_taught")
        got = {k: interval(v) for k, v in minus.items()}
        out |= {f"{cue}_over_{k}": v for k, v in got.items()}
        most = out[f"answers_{cue}_silent_taught"]
        verdict[cue] = {
            "left": "yes" if all(v[1] > 0 for v in got.values())
            else "no" if got["shuffled"][2] < NOTHING else "open",
            "most": "yes" if most[1] > MOST else "no" if most[2] < MOST else "open",
        }  # fmt: skip
    whole, halves = verdict["whole"], [verdict[k]["left"] for k in ("first", "second")]
    if whole["most"] == "yes" and whole["left"] == "yes":
        answer = "asleep"
    elif whole["most"] == "no" and "yes" in halves:
        answer = "part"
    elif whole["most"] == "no" and [whole["left"], *halves] == ["no"] * 3:
        answer = "gone"
    else:
        answer = "open"
    return out | {"verdict": verdict, "answer": answer}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=list(SEEDS), help="first, last + 1")
    p.add_argument("--topology", type=int, default=FIRST)
    p.add_argument("--quiet", type=int, default=QUIET_MS, help="ms without input that are read")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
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
    command = f"python research/spontaneous-recall/code/cue.py --out {shown(a.out)}"
    config = {"inhibition": two.INHIBITION, "width": two.WIDTH, "cycles": two.CYCLES}
    config |= {"quiet_ms": a.quiet, "step_ms": STEP_MS, "up": UP, "trials": TRIALS}
    config |= {"cues": ["-".join(c) for c in CUES], "gap_ms": relay.GAP_MS, "level": LEVEL}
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
        raw = collect(seeds, a.topology, a.jobs, a.quiet)
        np.savez_compressed(a.out / "raw.npz", **raw)
        summary = summarise(raw, a.topology)
        config["topology"] = a.topology
        command += f" --topology {a.topology} --seeds {a.seeds[0]} {a.seeds[1]} --quiet {a.quiet}"
        raw_files = [f"{shown(a.out)}/raw.npz"]
    extra = {"theme": "spontaneous-recall", "command": command, "seeds": seeds}
    order.record(a.out, summary, extra | {"config": config, "raw": raw_files})
    print(json.dumps({k: summary[k] for k in ("usable", "verdict", "answer") if k in summary}))


if __name__ == "__main__":
    main()
