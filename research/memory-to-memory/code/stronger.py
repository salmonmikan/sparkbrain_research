"""Small try 8: which links, made stronger by hand after the teaching, keep the chain whole?

    python research/memory-to-memory/code/stronger.py --out DIR --from EXP3_TOPOLOGY_DIR

The wirings, places, seeds and teaching of experiment 3. Only the field that is read differs:

  plain        as taught
  new1.5 new2  the links grown during the teaching, 1.5 or 2 times as strong
  in1.25 in1.5 the links between units of one and the same taught place
  calm         global inhibition 3 in place of 2
  new2+calm    both

With --late the links are made stronger only from the poke on ("@"), so that the field's slow
self-regulation has no time to take it back.

Nothing is poked, or only the start A. Used wirings, exploration, no lines.

    python research/memory-to-memory/code/stronger.py --out DIR --across    # the table
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import chain  # first: it puts the shared code on the path

# isort: split
import base
import numpy as np
import order
import three
import where
from chain_across import told

ARMS = ("plain", "new1.5", "new2", "in1.25", "in1.5", "calm", "new2+calm")
LATE = ("plain", "new1.5@", "new2@", "in1.25@", "in1.5@")
CALM = 3.0
POKES = ("start", "none")  # where.parted reads the first one
TAUGHT = base.PHYSICS


def scaled(
    arm: str, learned: dict[tuple[int, int], float], new: np.ndarray, places: list[np.ndarray]
) -> dict[tuple[int, int], float]:
    """The learned weights with one kind of link made stronger. Inhibitory ones stay."""
    kind = arm.partition("+")[0].removesuffix("@")
    if kind in ("plain", "calm"):
        return learned
    out = dict(learned)
    if kind.startswith("new"):
        pick = {(int(s), int(t)) for s, t in new[:, :2]}
        by = float(kind[3:])
    else:
        inside = np.full(TAUGHT.n_units, -1)
        for i, units in enumerate(places):
            inside[units] = i
        pick = {(s, t) for s, t in learned if inside[s] >= 0 and inside[s] == inside[t]}
        by = float(kind[2:])
    for k in pick:
        out[k] = learned[k] * (by if learned[k] > 0 else 1.0)
    return out


def life(args: tuple[Any, ...]) -> np.ndarray:
    """(arm, way, poke, branch, what): did it come on."""
    seed, pair, topology, owner, at, who, arms = args
    both = chain.ways(pair)
    learned, new = base.teach(
        seed, topology, [base.stroke(x, at) for x in chain.lessons("turns", pair, seed)]
    )
    f = order.Field(TAUGHT, 0, 1, topology, new)
    now = {
        (int(s), int(t)): learned.get((int(s), int(t)), float(w))
        for s, t, w in zip(f.src, f.dst, f.w, strict=True)
    }
    places = [base.zone(at[p]) for p in chain.NAMES]
    groups = [np.flatnonzero(owner == j) for j in range(owner.max() + 1)]
    out = np.zeros((len(arms), 2, len(POKES), order.BRANCHES, len(where.WHAT)), bool)
    for a, arm in enumerate(arms):
        late, w = arm.endswith("@"), scaled(arm, now, new, places)
        base.PHYSICS = replace(TAUGHT, inhibition=CALM) if arm.endswith("calm") else TAUGHT
        try:
            r = base.Reader(3_000_000 + seed, topology, now if late else w, new, order.BRANCHES)
            keep = None
            if late:  # a branch that "keeps" every link takes over these weights; its parent not
                g = r.field
                g.w = np.array([w[int(x), int(y)] for x, y in zip(g.src, g.dst, strict=True)])
                keep = np.ones(len(g.w), bool)
            got = r.read(
                [
                    (base.stroke(v[0], at) if p == "start" else None, keep)
                    for v in both
                    for p in POKES
                ]
            )
        finally:
            base.PHYSICS = TAUGHT
        for b, row in enumerate(got):
            for k, (t, u) in enumerate(row):
                i, p = divmod(k, len(POKES))
                on = chain.came_on(t, u, groups).any(1)
                w, x = both[i], both[1 - i]
                out[a, i, p, b] = [on[who[q]] for q in (w[3], x[3], w[1], w[2], x[2])]
    return out


def table(out: Path) -> None:
    raws = []
    for d in sorted(out.glob("topology*")):
        with np.load(d / "raw.npz") as z:
            raws.append(z["on"])
            arms = z["arms"].tolist()
    x = 100.0 * np.array(raws).mean((1, 2, 4, 6))  # wiring, arm, poke, what
    lead = x[..., 0] - x[..., 1]
    print(len(x), "wirings")
    print("| arm | poke | own | other | M | B | D | lead ± 2 s.e., wirings above 0 | - plain |")
    for a, arm in enumerate(arms):
        for p, poke in enumerate(POKES):
            five = " | ".join(f"{v:.1f}" for v in x[:, a, p].mean(0))
            print(f"| {arm} | {poke} | {five} | {told(lead[:, a, p])} |", end="")
            print(f" {told(lead[:, a, p] - lead[:, 0, p])} |")
    print("\n| arm | case | share of times | lead (wirings where it happened) |")
    for a, arm in enumerate(arms):
        rows = [where.parted(r[:, :, a]) for r in raws]
        for k in list(rows[0])[2:]:
            y = 100 * np.array([r[k] for r in rows], float)
            share, y = y[:, 0].mean(), y[~np.isnan(y).any(1)]
            print(f"| {arm} | {k} | {share:.1f} | {told(y[:, 1] - y[:, 2])} |")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--from", type=Path, dest="source")
    p.add_argument("--across", action="store_true")
    p.add_argument("--late", action="store_true")
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    if a.across:
        return table(a.out)
    old = json.loads((a.source / "summary.json").read_text())
    if not old["usable"]:
        raise SystemExit(f"{a.source}: not usable")
    with np.load(a.source / "raw.npz") as z:
        owner = z["owner"]
    at, who, seeds = old["at"], old["place_assembly"], list(range(*three.SEEDS))
    arms = LATE if a.late else ARMS
    todo = [(s, x, old["topology"], owner, at, who, arms) for x in chain.PAIRS for s in seeds]
    with Pool(a.jobs) as pool:
        got = np.array(pool.map(life, todo, chunksize=1))
    got = got.reshape(len(chain.PAIRS), len(seeds), *got.shape[1:])
    a.out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out / "raw.npz", on=got, seeds=seeds, arms=arms, what=where.WHAT)
    summary: dict[str, Any] = {"topology": old["topology"], "at": at}
    for arm, x in zip(arms, got.mean((0, 1, 3, 5)), strict=True):
        for poke, y in zip(POKES, x, strict=True):
            summary[f"{arm}_{poke}"] = dict(zip(where.WHAT, y.round(4).tolist(), strict=True))
    shown = order.exp1.shown
    extra = {
        "theme": "memory-to-memory",
        "command": "python research/memory-to-memory/code/stronger.py"
        f" --out {shown(a.out)} --from {shown(a.source)}{' --late' * a.late}",
        "raw": [f"{shown(a.out)}/raw.npz"],
        "seeds": seeds,
        "config": {"window_ms": chain.WINDOW, "gap_ms": base.GAP, "arms": arms, "calm": CALM},
    }
    order.record(a.out, summary, extra)
    lead = {
        k[:-6]: round(100 * (v["own"] - v["other"]), 1)
        for k, v in summary.items()
        if k.endswith("_start")
    }
    print(old["topology"], lead, flush=True)


if __name__ == "__main__":
    main()
