"""Does a field with a long life behind it still take in a new order? A small try, no claim.

    python research/day-long-plan/code/aged.py --out DIR --topology 9704 9705
    ... --kinds new spaced30 dense30 --second 3600    # the second order for 30 min, not 40 s

The field of replay-consolidation, experiment 4 (links grow, inhibition 2, own firing counts 0.1
as use, for slower fading only), under that one rule all through. Each kind is a life before the
second order, the opposite one over the same three places, is taught:

  new       nothing
  first20   the first order, 20 rounds in 10 s
  idle30    30 min with no input
  spaced30  the first order once every 5 s for 30 min (360 rounds)
  dense30   the first order without a pause for 30 min (3600 rounds)
  fade30    as dense30, but the record of use fades too (time constant 10 min)
  zero30    as spaced30, then the record of use is set to 0 by hand
  roomy30   as spaced30, but 24 links may grow into a unit, not 8

Both orders are read before and after, as in keep.py: one end is poked, does it run through to
the other end? The wirings were used by experiment 6 there; they are not new ones.

    ... --check     # recompute every summary.json under --out from its raw.npz
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "research/replay-consolidation/code"))

import give  # noqa: E402
import keep  # noqa: E402
from grown import GROWTH, WIDE  # noqa: E402
from keep import TAUGHT, grow, order, relay  # noqa: E402

ALL = ("new", "first20", "idle30", "spaced30", "dense30", "fade30", "zero30", "roomy30")
SPAN_MS, SPACED_MS = 1_800_000, 5000
KINDS, SECOND = ALL, 80  # main() may change both, before the workers are forked
# fade30: the share of use that came without input (s->own) has to fade with the whole
FADE = "s->use[e] *= exp(-s->since_fade / s->use_tau);"
BOTH = "{ double left = exp(-s->since_fade / s->use_tau); s->use[e] *= left;"
BOTH += " if (s->own) s->own[e] *= left; }"


def install() -> None:
    """The library of give.py, with FADE made BOTH."""
    plain = give.split.install
    give.split.install = lambda edits, _: plain([*edits, (FADE, BOTH)], "fades_both")
    try:
        give.install()
    finally:
        give.split.install = plain


def before(live: Any, kind: str, arm: str, seed: int, ms: int) -> None:
    if kind == "idle30":
        live.run(ms)
    elif ms:
        every = SPACED_MS if kind in ("spaced30", "zero30", "roomy30") else order.EVERY_MS
        for pokes in relay.cycles(arm, seed, ms // every):
            live.inject(pokes)
            live.run(every)


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """rows and about as in keep.py; the third: per kind and look, how many links are alive,
    their mean record of use and its 99th percentile, how many links grew."""
    seed, arm, topology, owner, physics, who, _ = args
    about = np.zeros((len(KINDS), 2, 5), np.float32)
    links = np.zeros((len(KINDS), 2, 4))
    rows = [np.zeros((0, 6), np.int64)]
    if arm not in TAUGHT:
        return rows[0], about, links
    install()
    second = TAUGHT[1 - TAUGHT.index(arm)]
    ref = order.Field(physics, 0, 1, topology)

    def look(i: int, k: int, live: Any) -> None:
        seen = keep.learned(live, topology, physics)
        got, about[i, k] = keep.read(seed, topology, physics, owner, who, *seen)
        rows.append(np.insert(got, [0, 0], [i, k], 1))
        w, use = live._get()[:2]
        on = w > 0.01
        links[i, k] = on.sum(), use[on].mean(), np.percentile(use[on], 99), len(grow.born(live))

    for i, kind in enumerate(KINDS):
        rule = dataclasses.replace(WIDE, idle_use=give.COUNTS["f10"])
        if kind == "fade30":
            rule = dataclasses.replace(rule, use_tau_ms=600_000.0)
        ms = {"new": 0, "first20": 20 * order.EVERY_MS}.get(kind, SPAN_MS)
        total = order.TRAIN_SETTLE_MS + ms + 2 * order.REST_MS + SECOND * order.EVERY_MS
        mech = order.UsePlasticity(rule)
        live = order.FastLive(physics, 1_000_000 + seed, mech, total, topology)
        room = {"most": 24} if kind == "roomy30" else {}
        growth = dataclasses.replace(GROWTH["grow"], **room)
        grow.use(live, ref.src, ref.dst, ref.w, growth, seed)
        live.lib.sim_apart(live.ptr)
        live.run(order.TRAIN_SETTLE_MS)
        before(live, kind, arm, seed, ms)
        live.run(order.REST_MS)
        if kind == "zero30":
            live.lib.sim_put_use(live.ptr, order._d(np.zeros(live.m)))
            live.lib.sim_apart(live.ptr)  # and its share that came without input
        look(i, 0, live)
        for pokes in relay.cycles(second, seed, SECOND):
            live.inject(pokes)
            live.run(order.EVERY_MS)
        live.run(order.REST_MS)
        look(i, 1, live)
    return np.concatenate(rows), about, links


def summarise(raw: dict[str, Any], topology: int, kinds: tuple[str, ...]) -> dict[str, Any]:
    """Per kind [before, after] the second order: share of pokes that run through, and so on."""
    out: dict[str, Any] = {"topology": topology, "usable": bool(raw["usable"])}
    if not out["usable"]:
        return out
    got = keep.through(raw, len(kinds))["relay"]
    links = raw["heard"].reshape(3, len(raw["seeds"]), len(kinds), 2, 4)
    for i, kind in enumerate(kinds):
        for w, way in enumerate(("first", "second")):
            x = [np.mean([got[a, :, i, k, a ^ w].mean() for a in (0, 1)]) for k in (0, 1)]
            out[f"{way}_{kind}"] = [round(float(v), 4) for v in x]
        out[f"links_{kind}"] = links[:2, :, i].mean((0, 1)).round(1).tolist()
        rate = raw["about"][:2, :, i, :, 0].mean((0, 1))
        out[f"rate_{kind}"] = [round(float(v), 2) for v in rate]
    return out


def main() -> None:
    global KINDS, SECOND
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--topology", type=int, nargs="+", default=[])
    p.add_argument("--check", action="store_true", help="recompute from raw.npz")
    p.add_argument("--seeds", type=int, nargs=2, default=[1820, 1822], help="first, last + 1")
    p.add_argument("--kinds", nargs="+", default=ALL, choices=ALL)
    p.add_argument("--second", type=int, default=SECOND, help="rounds of the second order")
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    KINDS, SECOND = tuple(a.kinds), a.second
    if a.check:
        for path in sorted(a.out.glob("topology*/summary.json")):
            old = json.loads(path.read_text())
            ran = json.loads(path.with_name("result.json").read_text())
            with np.load(path.with_name("raw.npz")) as z:
                again = summarise(dict(z), old["topology"], tuple(ran["config"]["kinds"]))
            if json.loads(json.dumps(again)) != old:
                raise SystemExit(f"{path} does not match raw.npz")
            print(f"{path} matches raw.npz")
        return
    shown = order.exp1.shown
    for topology in a.topology:
        out, seeds = a.out / f"topology{topology}", list(range(*a.seeds))
        out.mkdir(parents=True, exist_ok=True)
        raw = keep.collect(seeds, topology, a.jobs, (0, 1), life)
        np.savez_compressed(out / "raw.npz", **raw)
        summary = summarise(raw, topology, KINDS)
        command = f"python research/day-long-plan/code/aged.py --out {shown(a.out)}"
        command += f" --topology {topology} --seeds {seeds[0]} {seeds[-1] + 1}"
        command += f" --kinds {' '.join(KINDS)} --second {SECOND}"
        config = {"kinds": KINDS, "second_rounds": SECOND, "topology": topology}
        config |= {"inhibition": keep.INHIBITION, "span_ms": SPAN_MS, "spaced_ms": SPACED_MS}
        extra = {"theme": "day-long-plan", "command": command, "seeds": seeds, "config": config}
        order.record(out, summary, extra | {"raw": [f"{shown(out)}/raw.npz"]})
        print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
