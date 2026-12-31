#!/usr/bin/env python3
# ruff: noqa: E402, I001
"""Does a rest open a field again that eight orders have closed, and what has to fade in it?

    python research/link-seats/code/rest.py --out DIR
    python research/link-seats/code/rest.py --out DIR --check    # summary.json from raw.npz

The field, the places, the orders and the looks are those of full.py (arm "back": a link faded to
1% gives its place back). Every arm is one way of living before the last order is taught:

            orders before   2 min of rest   use fades   born links go home
  today           8              yes            no              no
  fade            8              yes           10 s             no
  home            8              yes            no             yes
  both            8              yes           10 s            yes
  awake           8              no            10 s            yes
  new_today       0              yes            no              no
  new_both        0              yes           10 s            yes
  one_today       1              yes            no              no
  one_both        1              yes           10 s            yes
"""

from __future__ import annotations

import argparse
import json
import math
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import full
from full import LOOKS, PLACES, WIDTH, lead, order, way

import amount

PAUSE_MS, USE_TAU_MS = 120_000, 10_000.0
NEEDED, LEVEL = 48, 0.99  # five differences are judged
SMALL = 0.10
#        orders before, rest, use fades with, born links go home
ARMS: dict[str, tuple[int, int, float, bool]] = {
    "today": (8, PAUSE_MS, math.inf, False),
    "fade": (8, PAUSE_MS, USE_TAU_MS, False),
    "home": (8, PAUSE_MS, math.inf, True),
    "both": (8, PAUSE_MS, USE_TAU_MS, True),
    "awake": (8, 0, USE_TAU_MS, True),
    "new_today": (0, PAUSE_MS, math.inf, False),
    "new_both": (0, PAUSE_MS, USE_TAU_MS, True),
    "one_today": (1, PAUSE_MS, math.inf, False),
    "one_both": (1, PAUSE_MS, USE_TAU_MS, True),
}
# intake of the last order, first minus second
JUDGED = {
    "opens": ("both", "today"),
    "needs_home": ("both", "fade"),
    "needs_fade": ("both", "home"),
    "needs_rest": ("both", "awake"),
}
SHOWN = {
    "like_new": ("both", "new_both"),
    "one_opens": ("one_both", "one_today"),
    "new_costs": ("new_both", "new_today"),
}


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    seed, topology, arm, at, own = args
    earlier, pause, use_tau, home = ARMS[arm]
    return full.one_life(seed, topology, earlier, at, own, full.ARMS["back"], pause, home, use_tau)


def collect(topologies: range, seed: int, jobs: int, needed: int) -> dict[str, np.ndarray]:
    with Pool(jobs) as pool:
        found = full.find(pool, topologies, jobs, needed)
        got = pool.map(life, [(seed, t, a, *found[t]) for t in found for a in ARMS], chunksize=1)
    raw = {
        k: np.array([g[i] for g in got]).reshape(len(found), len(ARMS), *got[0][i].shape)
        for i, k in enumerate(("looks", "counts", "last", "before"))
    }
    return raw | {
        "wiring": np.array(list(found)),
        "tried": np.array(max(found) - topologies[0] + 1),
        "at": np.array([at for at, _ in found.values()]),
    }


def summarise(raw: dict[str, np.ndarray]) -> dict[str, Any]:
    """Every wiring is one value; t intervals over wirings."""
    looks, last, before = raw["looks"], raw["last"], raw["before"]
    new, old, there, lit = (np.zeros((*looks.shape[:2], 2)) for _ in range(4))
    off = ~np.eye(PLACES, dtype=bool)
    for i in np.ndindex(looks.shape[:2]):
        for k in range(2):
            m = looks[(*i, k)]
            new[(*i, k)], old[(*i, k)] = lead(m, last[i]), lead(m, before[i])
            there[(*i, k)], lit[(*i, k)] = way(m, last[i]), m[off].mean()
    at = {a: i for i, a in enumerate(ARMS)}
    gain = new[..., 1] - new[..., 0]
    out: dict[str, Any] = {"wirings": len(looks), "tried": int(raw["tried"])}
    for a, (earlier, *_) in ARMS.items():
        i = at[a]
        out[f"gain_{a}"] = amount.interval(gain[:, i], LEVEL)
        out[f"reach_{a}"] = amount.interval(there[:, i, 1] - there[:, i, 0], LEVEL)
        out[f"lit_{a}"] = round(float(lit[:, i, 0].mean()), 4)
        if earlier:
            out[f"old_{a}"] = amount.interval(old[:, i, 0], LEVEL)
            out[f"old_after_{a}"] = amount.interval(old[:, i, 1], LEVEL)
        full_, taken, back, _, alive = raw["counts"][:, i, 0].mean(0)
        out[f"full_{a}"] = round(float(full_), 4)
        some = {"taken": taken, "back": back, "alive": alive}
        out |= {f"{name}_{a}": round(float(x), 1) for name, x in some.items()}
    pairs = {k: gain[:, at[a]] - gain[:, at[b]] for k, (a, b) in (JUDGED | SHOWN).items()}
    pairs["keeps"] = old[:, at["one_both"], 1] - old[:, at["one_today"], 1]
    for name, x in pairs.items():
        out[name] = amount.interval(x, LEVEL)
        out[f"up_{name}"], out[f"down_{name}"] = int((x > 0).sum()), int((x < 0).sum())
        out[f"sign_p_{name}"] = amount.sign_p(out[f"up_{name}"], out[f"down_{name}"])
    return out | {"verdict": judge(out)}


def judge(out: dict[str, Any]) -> dict[str, Any]:
    """The lines of the plan."""
    said: dict[str, Any] = {k: out[k][1] > 0 for k in JUDGED}
    _, low, high = out["keeps"]
    said["keeps"] = "no loss" if low > -SMALL else "loss" if high < 0 else "undecided"
    said["remembers"] = out["old_after_one_both"][1] > 0
    if not said["opens"]:
        said["answer"] = "stays closed" if out["opens"][2] < SMALL else "open"
    elif said["needs_home"] and said["needs_fade"] and said["needs_rest"]:
        said["answer"] = "opens again, and it takes all three"
    else:
        said["answer"] = "opens again, but not all three are shown to be needed"
    return said


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--topologies", type=int, nargs=2, default=[14201, 14321], help="first, last+1")
    p.add_argument("--seed", type=int, default=5300)
    p.add_argument("--needed", type=int, default=NEEDED)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    a = p.parse_args()
    if a.check:
        with np.load(a.out / "raw.npz") as z:
            again = json.loads(json.dumps(summarise(dict(z))))
        if again != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    raw = collect(range(*a.topologies), a.seed, a.jobs, a.needed)
    np.savez_compressed(a.out / "raw.npz", **raw)
    summary = summarise(raw)
    where = order.exp1.shown(a.out)
    ends = f"--topologies {a.topologies[0]} {a.topologies[1]} --seed {a.seed} --needed {a.needed}"
    config = {"arms": {k: [e, r, str(u), h] for k, (e, r, u, h) in ARMS.items()}}
    config |= {"cycles": full.CYCLES, "level": LEVEL, "width": WIDTH, "looks": LOOKS}
    order.record(a.out, summary, {
        "theme": "link-seats",
        "command": f"python research/link-seats/code/rest.py --out {where} {ends}",
        "seeds": [a.seed],
        "config": config | {"inhibition": 2.0},
        "raw": [f"{where}/raw.npz"],
    })  # fmt: skip
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
