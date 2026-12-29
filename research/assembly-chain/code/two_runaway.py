"""Does a poke set off runaway firing in the fields that were taught two orders?

    python research/assembly-chain/code/two_runaway.py --out DIR --root results/exp9

two.py watched each answer for 120 ms, too short to see 50 Hz held for 200 ms. Here the same fields
are taught again and each answer is watched for 400 ms. Looked at after the main run.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import order
import two

WATCH_MS, LIMIT_HZ = 400, 50
PHYSICS = order.FieldPhysics(inhibition=two.INHIBITION, width=two.WIDTH)


def life(args: tuple[Any, ...]) -> np.ndarray:
    """The highest rates held for 50 and 200 ms: before any poke, then per branch and poke."""
    two.RUN_MS = WATCH_MS
    return two.life(args)[1]


def summarise(high: np.ndarray) -> dict[str, Any]:
    """high: wiring, condition, seed, run (at rest first), 50 or 200 ms."""
    answers = high[:, :, :, 1:]
    out: dict[str, Any] = {"wirings": len(high), "answers": int(answers[..., 0].size)}
    names = [f"{t}_{k}" for t, _, k in two.CONDITIONS]
    for name in dict.fromkeys(names):
        mine = answers[:, [i for i, n in enumerate(names) if n == name]]
        out[f"runaway_{name}"] = int((mine[..., 1] >= LIMIT_HZ).sum())
        out[f"highest_{name}"] = round(float(mine[..., 1].max()), 2)
        out[f"highest50_{name}"] = round(float(mine[..., 0].max()), 2)
    out["runaway"] = int((answers[..., 1] >= LIMIT_HZ).sum())
    out["runaway_at_rest"] = int((high[:, :, :, 0, 1] >= LIMIT_HZ).sum())
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True, help="the wirings of the main run")
    p.add_argument("--seeds", type=int, nargs=2, default=[1700, 1702], help="first, last + 1")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute the summary from raw.npz")
    a = p.parse_args()
    if a.check:
        with np.load(a.out / "raw.npz") as z:
            again = summarise(z["high"])
        if again != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    seeds, todo, wirings = list(range(*a.seeds)), [], []
    for d in sorted(d.parent for d in a.root.glob("topology*/summary.json")):
        s = json.loads((d / "summary.json").read_text())
        if s["usable"]:
            with np.load(d / "raw.npz") as z:
                owner = z["owner"]
            wirings.append(s["topology"])
            rest = (s["topology"], owner, PHYSICS, s["at"])
            todo += [(seed, c, *rest) for c in two.CONDITIONS for seed in seeds]
    with Pool(a.jobs) as pool:
        got = pool.map(life, todo, chunksize=1)
    size = (len(wirings), len(two.CONDITIONS), len(seeds))
    high = np.array(got, np.float32).reshape(*size, *got[0].shape)
    summary = summarise(high)
    a.out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out / "raw.npz", high=high, wirings=np.array(wirings))
    shown = order.exp1.shown
    extra = {
        "command": f"python research/assembly-chain/code/two_runaway.py --out {shown(a.out)} "
        f"--root {shown(a.root)} --seeds {a.seeds[0]} {a.seeds[1]}",
        "raw": [f"{shown(a.out)}/raw.npz"],
        "seeds": seeds,
        "config": {"watch_ms": WATCH_MS, "inhibition": two.INHIBITION},
    }
    order.record(a.out, summary, extra)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
