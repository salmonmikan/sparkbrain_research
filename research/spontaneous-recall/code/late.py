"""Does a field that has run by itself for a while still take in the order it is taught?

    python research/spontaneous-recall/code/late.py --out DIR --topology 9600
    python research/spontaneous-recall/code/late.py --out DIR --check       # from raw
    python research/spontaneous-recall/code/late.py --out DIR --across ROOT # all wirings

Two orders are taught as in experiment 2, either right away ("early") or after WAIT_MS without
any input. While it waits, the field learns and forgets as always ("late") or neither ("frozen").
Two more fields wait as in "late". One gets back the weights it was born with just before the
teaching ("before"). The other is taught weakened, and only for the reading its old connections
are scaled until the sum of the weights into each unit is that of the "early" field ("after").
The teaching is the same in all five. Then the connections go into a fresh field without learning,
and 60 s without input are read.
Lines: ../notes/exp5_plan_20261231.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import cue
import mend
import numpy as np
import recall
import two_recall
from recall import grow, grown, order, split
from two_recall import PHYSICS, QUIET_MS, SETTLE_MS, STEP_MS, UP, amount, two

FIRST, NEEDED, SEEDS = 9600, 24, (1800, 1806)
WAIT_MS = 20_000
MODES = ("early", "late", "frozen", "before", "after")
ARMS = [(p, m) for p in two.PAIRS for m in MODES]


# the connections the field was born with get back the weight they were born with
RETURN = """void sim_back(Sim *s) { memcpy(s->w, s->w0, 8 * s->old); }
"""


def install() -> None:
    """The library of recall.py, which can also give a field back its first weights."""
    edits = [(old, RETURN + new) if old == grow.RUN else (old, new) for old, new in recall.edits()]
    split.install(edits, "goes_back")
    split.fast._lib.grows = split.fast._lib.logs_spikes = True


def teach(
    seed: int, arm: str, mode: str, topology: int, places: Any, wait: int
) -> tuple[Any, np.ndarray, int]:
    """Old weights and new links one second after the teaching; and how many of the new links
    came during the wait."""
    install()
    ref = order.Field(PHYSICS, 0, 1, topology)
    slots = two_recall.cycles(arm, seed, places)
    total = order.TRAIN_SETTLE_MS + wait + len(slots) * order.EVERY_MS + order.REST_MS
    mech = order.UsePlasticity(grown.WIDE)
    live = order.FastLive(PHYSICS, 1_000_000 + seed, mech, total, topology)
    grow.use(live, ref.src, ref.dst, ref.w, two.GROWTH["grow"], seed, PHYSICS.width)
    links = zip(ref.src, ref.dst, ref.w, strict=True)
    keys = sorted((int(s), int(t)) for s, t, w in links if w > 0)
    live.run(order.TRAIN_SETTLE_MS)
    if mode == "frozen":
        live.lib.sim_gate(live.ptr, 0)
    if mode != "early":
        live.run(wait)
    if mode == "frozen":
        live.lib.sim_gate(live.ptr, 1)
    if mode == "before":
        live.lib.sim_back(live.ptr)
    waited = len(grow.born(live))
    for pokes in slots:
        live.inject(pokes)
        live.run(order.EVERY_MS)
    live.run(order.REST_MS)
    old = dict(zip(keys, live._get()[0][: len(keys)].copy(), strict=True))
    return old, grow.born(live).copy(), waited


def into(old: dict[Any, float], new: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray]:
    """The sum of the excitatory weights into each unit: the old connections, the new ones."""
    ends = np.array([t for _, t in old])
    return (
        np.bincount(ends, list(old.values()), n),
        np.bincount(new[:, 1].astype(int), new[:, 2], n),
    )


def strengthen(old: dict[Any, float], new: np.ndarray, like: Any, n: int) -> dict[Any, float]:
    """The old connections, scaled until the sum into each unit is that of the field ``like``."""
    have, grew = into(old, new, n)
    want = np.sum(into(*like, n), 0) - grew
    by = np.where(have > 0, np.maximum(want, 0) / np.where(have > 0, have, 1), 1)
    return {(s, t): w * by[t] for (s, t), w in old.items()}


def life(args: tuple[Any, ...]) -> tuple[Any, ...]:
    """Onsets without input, rows of (place, ms); the rate, the highest rate held for 200 ms, the
    new links before and after the teaching; and the summed weights between the places."""
    seed, (arm, mode), topology, owner, who, at, quiet, wait = args
    places = {p: range(s, s + two.SIZE) for p, s in at.items()}
    groups = [np.flatnonzero(owner == j) for j in who]
    old, new, waited = teach(seed, arm, mode, topology, places, wait)
    if mode == "after":
        like = teach(seed, arm, "early", topology, places, wait)[:2]
        old = strengthen(old, new, like, len(owner))
    f = cue.held(topology, 7_000_000 + seed, SETTLE_MS + quiet, old, new)
    link = cue.links(f, groups)
    free, high = cue.free(f, groups, quiet)
    return free, [*high, waited, len(new)], link


def gathered(lives: list[Any], n: int, quiet: int) -> dict[str, Any]:
    """What ``life`` returned, arm by arm and ``n`` lives in each, as arrays to be saved."""
    rows = [np.insert(x[0], [0, 0], divmod(i, n), 1) for i, x in enumerate(lives)]
    return {
        "free": np.asfortranarray(np.concatenate(rows).astype(np.uint32)),
        "about": np.array([x[1] for x in lives], np.float32).reshape(-1, n, 4),
        "link": np.array([x[2] for x in lives], np.float32).reshape(-1, n, 6, 6),
        "quiet_ms": np.array(quiet),
    }


def collect(
    seeds: list[int],
    topology: int,
    jobs: int,
    quiet: int,
    wait: int,
    life: Any = life,
    arms: list[tuple[str, str]] = ARMS,
) -> dict[str, Any]:
    """The places are chosen, and the wiring kept or dropped, before anything is taught."""
    with Pool(jobs) as pool:
        raw = two_recall.places_of(pool, seeds, topology)
        found = two.held_out(raw)
        if found["usable"]:
            who = [found["place_assembly"][p] for p in two.NAMES]
            job = (topology, raw["owner"], who, found["at"], quiet, wait)
            lives = pool.map(life, [(s, a, *job) for a in arms for s in seeds], chunksize=1)
            raw |= gathered(lives, len(seeds), quiet)
    return raw


# ---------------------------------------------------------------- reading the result


def per_minute(
    raw: dict[str, Any], arms: list[tuple[str, str]] = ARMS
) -> tuple[np.ndarray, np.ndarray]:
    """(arm, life, order) runs a minute in the own order, and mixed ones."""
    ev = np.insert(raw["free"], 2, 1, 1)
    own, mixed = mend.per_minute(raw | {"free": ev}, arms)
    return own[:, 1], mixed[:, 1]


ABOUT = ("hz", "_", "waited", "links")  # what ``life`` says about a field; "_" is not averaged


def summarise(
    raw: dict[str, Any],
    topology: int,
    modes: tuple[str, ...] = MODES,
    names: tuple[str, ...] = ABOUT,
) -> dict[str, Any]:
    """Shares of the taught orders of one wiring that come up, both pairings together."""
    out: dict[str, Any] = {"topology": topology, "assemblies": int(raw["owner"].max()) + 1}
    out |= two.held_out(raw)
    if not out["usable"]:
        return out
    arms = [(p, m) for p in two.PAIRS for m in modes]
    own, mixed = per_minute(raw, arms)
    for mode in modes:
        x = [arms.index((p, mode)) for p in two.PAIRS]
        up = own[x] >= UP
        apart = (mixed[x] <= two_recall.CLEAN * own[x]).all(-1)
        got = {"up": up, "own": own[x], "clean": up.all(-1) & apart}
        about = raw["about"][x].reshape(-1, 4).T
        got |= dict(zip(names, about, strict=True))
        for half in (1, 2):
            pairs = [[two.NAMES.index(p) for p in o[half - 1 : half + 1]]
                     for pair in two.PAIRS for o in two.orders("separate", pair)]  # fmt: skip
            weight = [raw["link"][x[k // 2], :, a, b] for k, (a, b) in enumerate(pairs)]
            got[f"link_{half}"] = np.array(weight)
        out |= {f"{k}_{mode}": round(float(v.mean()), 4) for k, v in got.items() if k != "_"}
    out["runaway"] = int((raw["about"][:, :, 1] >= amount.weaker.HIGH_HZ).sum())
    return out


LEVEL, LITTLE = 1 - 0.05 / 4, 0.1
JUDGED = ("early", "frozen", "before", "after")


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The lines of the plan. Mean over wirings with a t interval."""

    def col(k: str) -> np.ndarray:
        return np.array([r[k] for r in rows], float)

    skip = ("topology", "usable", "at", "place_assembly", "runaway")
    out: dict[str, Any] = {"wirings": len(rows), "runaway": int(col("runaway").sum())}
    out |= {k: amount.interval(col(k), LEVEL) for k in rows[0] if k not in skip}
    verdict = {}
    for mode in JUDGED:  # each against "late"
        found = amount.interval(col(f"up_{mode}") - col("up_late"), LEVEL)
        out[f"{mode}_over_late"] = found
        verdict[mode] = "yes" if found[1] > 0 else "no" if found[2] < LITTLE else "open"
    for mode in JUDGED[1:]:
        gap = col("up_early") - col(f"up_{mode}")
        out[f"early_over_{mode}"] = amount.interval(gap, LEVEL)
    if verdict["early"] != "yes":
        answer = "no" if verdict["early"] == "no" else "open"
    elif verdict["frozen"] == verdict["before"] == "yes":
        answer = {"no": "faded", "yes": "unread", "open": "faded_or_unread"}[verdict["after"]]
    else:
        answer = "harder"
    return out | {"verdict": verdict, "answer": answer}


def main(here: Any = None) -> None:
    """``here``: the module whose fields, sizes and lines are used; this one unless told."""
    here = here or sys.modules[__name__]
    p = argparse.ArgumentParser(description=here.__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=list(here.SEEDS), help="first, last + 1")
    p.add_argument("--topology", type=int, default=here.FIRST)
    p.add_argument("--quiet", type=int, default=QUIET_MS, help="ms without input that are read")
    p.add_argument(
        "--wait", type=int, default=here.WAIT_MS, help="ms without input before teaching"
    )
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    p.add_argument("--across", type=Path, help="combine every wiring under this directory")
    a = p.parse_args()
    summed = getattr(here, "summarise", summarise)
    if a.check:
        old = json.loads((a.out / "summary.json").read_text())
        with np.load(a.out / "raw.npz") as z:
            again = json.loads(json.dumps(summed(dict(z), old["topology"], here.MODES, here.ABOUT)))
        if again != old:
            raise SystemExit(f"{a.out}/summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    shown, seeds = order.exp1.shown, list(range(*a.seeds))
    code = Path(here.__file__).name
    command = f"python research/spontaneous-recall/code/{code} --out {shown(a.out)}"
    config = {"inhibition": two.INHIBITION, "width": two.WIDTH, "cycles": two.CYCLES}
    config |= {"wait_ms": a.wait, "quiet_ms": a.quiet, "step_ms": STEP_MS, "up": UP}
    config |= {"level": here.LEVEL}
    if a.across:
        dirs = sorted(d.parent for d in a.across.glob("topology*/summary.json"))
        rows = [json.loads((d / "summary.json").read_text()) for d in dirs]
        used = [r for r in rows if r["usable"]]
        summary: dict[str, Any] = {"run": len(rows), "usable": len(used)}
        if len(used) >= here.NEEDED:  # the plan: fewer, no numbers
            summary |= here.over_wirings(used)
        command += f" --across {shown(a.across)}"
        raw_files = [f"{shown(d)}/summary.json" for d in dirs]
    else:
        gather = getattr(here, "collect", collect)
        raw = gather(seeds, a.topology, a.jobs, a.quiet, a.wait, here.life, here.ARMS)
        np.savez_compressed(a.out / "raw.npz", **raw)
        summary = summed(raw, a.topology, here.MODES, here.ABOUT)
        config["topology"] = a.topology
        command += f" --topology {a.topology} --seeds {a.seeds[0]} {a.seeds[1]}"
        command += f" --quiet {a.quiet} --wait {a.wait}"
        raw_files = [f"{shown(a.out)}/raw.npz"]
    extra = {"theme": "spontaneous-recall", "command": command, "seeds": seeds}
    order.record(a.out, summary, extra | {"config": config, "raw": raw_files})
    print(json.dumps({k: summary[k] for k in ("usable", "verdict", "answer") if k in summary}))


if __name__ == "__main__":
    main()
