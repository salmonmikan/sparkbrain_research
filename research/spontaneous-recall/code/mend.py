"""Does an order that does not come up by itself do so after a little more teaching, and of what?

    python research/spontaneous-recall/code/mend.py --out DIR --topology 6700
    python research/spontaneous-recall/code/mend.py --out DIR --check       # from raw
    python research/spontaneous-recall/code/mend.py --out DIR --across ROOT # all wirings

A field is taught two orders as in experiments 2 and 3 and read for 60 s without input ("before",
in a fresh field with the same connections). The field itself then goes on, still learning, and
gets EXTRA more slots per order: only the second half of each order, only the first half, the
whole order, or nothing. Then its connections are read again ("after"). For reference the same
is done to fields that were taught nothing before ("new").
Lines: ../notes/exp4_plan_20261231.md.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import cue
import numpy as np
import recall
import two_recall
from recall import amount, grow, grown, order, relay, runs
from two_recall import PHYSICS, SETTLE_MS, STEP_MS, UP, two

FIRST, NEEDED, SEEDS = 6700, 24, (1700, 1708)
QUIET_MS, EXTRA = two_recall.QUIET_MS, 10
PART = {"rest": (), "second": (1, 2), "first": (0, 1), "whole": (0, 1, 2)}
# what was taught first, and what was added; "new" had empty slots at first, and gets the orders
# of X or of Y in turn
ARMS = [(p, e) for p in two.PAIRS for e in PART]
ARMS += [("new", e) for e in ("second", "whole")]


def pair_of(arm: str, seed: int) -> str:
    return two.PAIRS[seed % 2] if arm == "new" else arm


def slots(arm: str, extra: str, seed: int, places: Any, count: int) -> tuple[list[Any], list[Any]]:
    """The pokes of every slot of 500 ms: those of experiment 2, and the added ones."""
    pair = pair_of(arm, seed)
    base = two_recall.cycles("none" if arm == "new" else pair, seed, places)
    turn = np.random.default_rng(8_000_000 + seed).permutation([0, 1] * count)
    more = []
    for k in turn:
        names = [two.orders("separate", pair)[k][i] for i in PART[extra]]
        more.append([
            (relay.GAP_MS * i, r, c)
            for i, p in enumerate(names)
            for _, r, c in order.poke(places[p])
        ])  # fmt: skip
    return base, more


def teach(
    seed: int, arm: str, extra: str, topology: int, places: Any, count: int
) -> list[tuple[Any, Any]]:
    """Old weights and new links one second after the slots of experiment 2 and after the rest."""
    recall.install()
    ref = order.Field(PHYSICS, 0, 1, topology)
    both = slots(arm, extra, seed, places, count)
    total = order.TRAIN_SETTLE_MS + sum(len(x) * order.EVERY_MS + order.REST_MS for x in both)
    mech = order.UsePlasticity(grown.WIDE)
    live = order.FastLive(PHYSICS, 1_000_000 + seed, mech, total, topology)
    grow.use(live, ref.src, ref.dst, ref.w, two.GROWTH["grow"], seed, PHYSICS.width)
    links = zip(ref.src, ref.dst, ref.w, strict=True)
    keys = sorted((int(s), int(t)) for s, t, w in links if w > 0)
    live.run(order.TRAIN_SETTLE_MS)
    out = []
    for part in both:
        for pokes in part:
            if pokes:
                live.inject(pokes)
            live.run(order.EVERY_MS)
        live.run(order.REST_MS)
        old = dict(zip(keys, live._get()[0][: len(keys)].copy(), strict=True))
        out.append((old, grow.born(live).copy()))
    return out


def life(args: tuple[Any, ...]) -> tuple[Any, ...]:
    """Onsets without input before (only where nothing is added) and after, rows of (when, place,
    ms); the rates; the summed weights between the places after; and before, the reading with cues
    of cue.py."""
    seed, (arm, extra), topology, owner, who, at, quiet, count = args
    places = {p: range(s, s + two.SIZE) for p, s in at.items()}
    groups = [np.flatnonzero(owner == j) for j in who]
    before, after = teach(seed, arm, extra, topology, places, count)
    rows, about, poked = [], np.zeros((2, 3)), None
    if extra == "rest":
        free, pokes, high, was = cue.read(seed, topology, *before, groups, places, quiet)
        rows.append(np.insert(free, 0, 0, 1))
        about[0] = *high[:2], len(before[1])
        poked = pokes, high, was
    f = cue.held(topology, 7_000_000 + seed, SETTLE_MS + quiet, *after)
    link = cue.links(f, groups)
    free, high = cue.free(f, groups, quiet)
    rows.append(np.insert(free, 0, 1, 1))
    about[1] = *high, len(after[1])
    return np.concatenate(rows), about, link, poked


def collect(seeds: list[int], topology: int, jobs: int, quiet: int, count: int) -> dict[str, Any]:
    """The places are chosen, and the wiring kept or dropped, before anything is taught."""
    with Pool(jobs) as pool:
        raw = two_recall.places_of(pool, seeds, topology)
        found = two.held_out(raw)
        if found["usable"]:
            who = [found["place_assembly"][p] for p in two.NAMES]
            job = (topology, raw["owner"], who, found["at"], quiet, count)
            todo = [(s, a, *job) for a in ARMS for s in seeds]
            lives = pool.map(life, todo, chunksize=1)
            n = len(seeds)
            rows = [np.insert(x[0], [0, 0], divmod(i, n), 1) for i, x in enumerate(lives)]
            raw["free"] = np.asfortranarray(np.concatenate(rows).astype(np.uint32))
            about = np.array([x[1] for x in lives], np.float32)
            raw["about"] = about.reshape(len(ARMS), n, 2, 3)
            raw["link_after"] = np.array([x[2] for x in lives], np.float32).reshape(-1, n, 6, 6)
            poked = [(divmod(i, n), x[3]) for i, x in enumerate(lives) if x[3] is not None]
            rows = [
                np.insert(x[0], [0, 0], (two.PAIRS.index(ARMS[a][0]), i), 1) for (a, i), x in poked
            ]
            raw["cued"] = np.asfortranarray(np.concatenate(rows).astype(np.uint32))
            raw["poked"] = np.array([x[1] for _, x in poked], np.float32).reshape(2, n, 4)
            raw["link"] = np.array([x[2] for _, x in poked], np.float32).reshape(2, n, 6, 6)
            raw["quiet_ms"] = np.array(quiet)
    return raw


# ---------------------------------------------------------------- reading the result


def per_minute(
    raw: dict[str, Any], arms: list[tuple[str, str]] = ARMS
) -> tuple[np.ndarray, np.ndarray]:
    """(arm, before / after, life, order) runs a minute in the own order, and mixed ones."""
    n, minutes = len(raw["seeds"]), int(raw["quiet_ms"]) / 60_000
    ev = raw["free"].astype(np.int64)
    at = {
        tuple(k.tolist()): np.sort(ev[(ev[:, :4] == k).all(1), 4])
        for k in np.unique(ev[:, :4], axis=0)
    }
    own, mixed = np.zeros((2, len(arms), 2, n, 2))
    for x, w, i, j in np.ndindex(own.shape):
        names = two.orders("separate", pair_of(arms[x][0], int(raw["seeds"][i])))[j]
        other = "D" if names[2] == "B" else "B"
        a, m, b, d = (at.get((x, i, w, two.NAMES.index(p)), np.empty(0)) for p in (*names, other))
        own[x, w, i, j] = runs(a, m, b, STEP_MS) / minutes
        mixed[x, w, i, j] = runs(a, m, d, STEP_MS) / minutes
    return own, mixed


def left(raw: dict[str, Any]) -> dict[str, np.ndarray]:
    """(pair, life, order): what cue.py reads from the taught fields before anything is added."""
    n = len(raw["seeds"])
    rest = [ARMS.index((p, "rest")) for p in two.PAIRS]
    ev = raw["free"][(raw["free"][:, 2] == 0) & np.isin(raw["free"][:, 0], rest)]
    ev = np.delete(ev, 2, 1)
    ev[:, 0] = np.searchsorted(rest, ev[:, 0])
    link = np.zeros((len(cue.ARMS), n, 6, 6))
    link[:2] = raw["link"]
    keep = {k: raw[k] for k in ("seeds", "quiet_ms", "cued")}
    return {k: v[:, 0] for k, v in cue.answers(keep | {"free": ev, "link": link}).items()}


def half_link(raw: dict[str, Any], arms: list[int], half: int) -> np.ndarray:
    """(pair, life, order): the weight after, from start to middle (1) or middle to end (2)."""
    out = np.zeros((len(arms), len(raw["seeds"]), 2))
    for x, j in np.ndindex(len(arms), 2):
        names = two.orders("separate", ARMS[arms[x]][0])[j]
        p, q = (two.NAMES.index(names[i]) for i in (half - 1, half))
        out[x, :, j] = raw["link_after"][arms[x], :, p, q]
    return out


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    """Means over the orders of one wiring, both pairings together. silent_*: the taught orders
    that did not come up before; of them, the share that comes up after. up_*: the same of those
    that did. new_*: of the orders added to fields that had been taught nothing."""
    out: dict[str, Any] = {"topology": topology, "assemblies": int(raw["owner"].max()) + 1}
    out |= two.held_out(raw)
    if not out["usable"]:
        return out

    def mean(x: np.ndarray) -> float | None:
        x = x[~np.isnan(x.astype(float))]
        return round(float(x.mean()), 4) if len(x) else None

    own, mixed = per_minute(raw)
    was = np.stack([own[ARMS.index((p, "rest")), 0] for p in two.PAIRS]) >= UP
    cues = left(raw)
    first = cues["to_middle"] >= cue.ANSWERS
    out["silent"], out["first_left"] = mean(~was), mean(first[~was])
    for extra in PART:
        x = [ARMS.index((p, extra)) for p in two.PAIRS]
        now, wrong = own[x, 1] >= UP, mixed[x, 1] >= UP
        for name, which in (("silent", ~was), ("up", was)):
            out[f"{name}_{extra}"] = mean(now[which])
            out[f"{name}_mixed_{extra}"] = mean(wrong[which])
        out[f"silent_left_{extra}"] = mean(now[~was & first])
        out[f"silent_gone_{extra}"] = mean(now[~was & ~first])
        out[f"silent_own_{extra}"] = mean(own[x, 1][~was])
        for half in (1, 2):
            link = half_link(raw, x, half)
            out[f"silent_link_{half}_{extra}"] = mean(link[~was])
            out[f"up_link_{half}_{extra}"] = mean(link[was])
        out[f"all_{extra}"] = mean(now)
        both = now.all(-1)
        apart = (mixed[x, 1] <= two_recall.CLEAN * own[x, 1]).all(-1)  # as in experiment 2
        out[f"both_{extra}"], out[f"clean_{extra}"] = mean(both), mean(both & apart)
        out[f"links_{extra}"] = mean(raw["about"][x, :, 1, 2])
        out[f"hz_{extra}"] = mean(raw["about"][x, :, 1, 0])
        if extra in ("second", "whole"):
            out[f"new_{extra}"] = mean(own[ARMS.index(("new", extra)), 1] >= UP)
    high = max(raw["about"][..., 1].max(), raw["poked"][..., 1:3].max())
    out["highest"] = round(float(high), 1)
    out["runaway"] = int((raw["about"][:, :, 1, 1] >= amount.weaker.HIGH_HZ).sum())
    return out


LEVEL, MOST, NOTHING = 1 - 0.05 / 3, 0.5, 0.1


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The lines of the plan. Mean over wirings with a t interval; a wiring without a silent (or
    without an up) order says nothing about it."""

    def interval(x: np.ndarray) -> list[float]:
        return amount.interval(x[~np.isnan(x)], LEVEL)

    def col(k: str) -> np.ndarray:
        return np.array([np.nan if r[k] is None else r[k] for r in rows], float)

    skip = ("topology", "usable", "at", "place_assembly", "runaway", "highest")
    out: dict[str, Any] = {"wirings": len(rows), "runaway": int(col("runaway").sum())}
    out["highest"] = float(col("highest").max())
    out |= {k: interval(col(k)) for k in rows[0] if k not in skip}
    for group in ("silent", "silent_left", "silent_gone", "up", "all", "both", "clean"):
        x = {e: col(f"{group}_{e}") for e in PART}
        for e, other in (("second", "rest"), ("first", "rest"), ("whole", "rest"),
                         ("second", "first"), ("second", "whole")):  # fmt: skip
            out[f"{group}_{e}_over_{other}"] = interval(x[e] - x[other])
    for e in ("second", "whole"):
        out[f"silent_{e}_over_new"] = interval(col(f"silent_{e}") - col(f"new_{e}"))

    def more(k: str) -> str:
        low, high = out[k][1:]
        return "yes" if low > 0 else "no" if high < NOTHING else "open"

    low, high = out["silent_second"][1:]
    verdict = {
        "helps": more("silent_second_over_rest"),
        "place": more("silent_second_over_first"),
        "most": "yes" if low > MOST else "no" if high < MOST else "open",
    }
    if verdict["helps"] == "yes":
        answer = "any" if verdict["place"] != "yes" else "some"
        answer = "most" if answer == "some" and verdict["most"] == "yes" else answer
    else:
        answer = verdict["helps"]
    return out | {"verdict": verdict, "answer": answer}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=list(SEEDS), help="first, last + 1")
    p.add_argument("--topology", type=int, default=FIRST)
    p.add_argument("--quiet", type=int, default=QUIET_MS, help="ms without input that are read")
    p.add_argument("--extra", type=int, default=EXTRA, help="added slots per order")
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
    command = f"python research/spontaneous-recall/code/mend.py --out {shown(a.out)}"
    config = {"inhibition": two.INHIBITION, "width": two.WIDTH, "cycles": two.CYCLES}
    config |= {"extra": a.extra, "quiet_ms": a.quiet, "step_ms": STEP_MS, "up": UP}
    config |= {"answers": cue.ANSWERS, "level": LEVEL}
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
        raw = collect(seeds, a.topology, a.jobs, a.quiet, a.extra)
        np.savez_compressed(a.out / "raw.npz", **raw)
        summary = summarise(raw, a.topology)
        config["topology"] = a.topology
        command += f" --topology {a.topology} --seeds {a.seeds[0]} {a.seeds[1]}"
        command += f" --quiet {a.quiet} --extra {a.extra}"
        raw_files = [f"{shown(a.out)}/raw.npz"]
    extra = {"theme": "spontaneous-recall", "command": command, "seeds": seeds}
    order.record(a.out, summary, extra | {"config": config, "raw": raw_files})
    print(json.dumps({k: summary[k] for k in ("usable", "verdict", "answer") if k in summary}))


if __name__ == "__main__":
    main()
