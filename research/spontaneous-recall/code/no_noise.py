"""Does the field go on, and does the taught order come up, once its own small noise stops too?
Looked at after the main run was planned; not judged.

    python research/spontaneous-recall/code/no_noise.py --out DIR --root results/exp1/main
    python research/spontaneous-recall/code/no_noise.py --out DIR --check

The "held" fields of recall.py are made again, spike for spike the same. After the 10 s that
recall.py lets pass, no random kick arrives any more, and 30 s are read.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import recall
from recall import ARMS, SETTLE_MS, asm, order

QUIET_MS = 30_000


def held(seed: int, arm: str, topology: int, physics: Any) -> Any:
    """As in recall.life: the taught connections in a field that starts afresh."""
    _, old, new = recall.teach(seed, arm, topology, physics, 0)
    f = order.Field(physics, 3_000_000 + seed, SETTLE_MS + QUIET_MS, topology, new)
    if arm != "none":
        ends = zip(f.src, f.dst, f.w, strict=True)
        f.w = np.array([old.get((int(s), int(t)), x) for s, t, x in ends])
        order.lib().sim_weights(f.ptr, order._d(f.w))
    return f


def life(args: tuple[int, str, int, np.ndarray, list[int]]) -> list[int]:
    """Spikes after the noise stops, ms until the last one, runs left to right and back."""
    seed, arm, topology, owner, who = args
    physics = order.FieldPhysics(inhibition=recall.INHIBITION)
    f = held(seed, arm, topology, physics)
    f.run(SETTLE_MS)
    none = np.zeros(f.total_ms + 1, np.int32), np.zeros(1, np.int32), np.zeros(1)
    f.use_noise(none)
    t, u = f.run(QUIET_MS)
    t = t - SETTLE_MS
    groups = [np.flatnonzero(owner == j) for j in who]
    ms, a = asm.onsets(asm.ms_raster(t, u, QUIET_MS, f.n), groups)
    at = [ms[a == p] for p in range(3)]
    last = int(np.ceil(t.max())) if len(t) else 0
    return [len(t), last, recall.runs(*at), recall.runs(*at[::-1])]


def summarise(raw: dict[str, Any]) -> dict[str, Any]:
    spikes, last, *found = np.moveaxis(raw["lives"], -1, 0)  # wiring, arm, life
    return {
        "wirings": len(spikes),
        "lives": int(spikes.size),
        "still_firing": int((last >= QUIET_MS - 1000).sum()),  # in the last second
        "runs": int(sum(x.sum() for x in found)),
        "last_ms_median": float(np.median(last)),
        "last_ms_max": int(last.max()),
        **{f"last_ms_{a}": float(np.median(last[:, i])) for i, a in enumerate(ARMS)},
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, help="the main run's wirings")
    p.add_argument("--seeds", type=int, nargs=2, default=[1700, 1708], help="first, last + 1")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    a = p.parse_args()
    if a.check:
        with np.load(a.out / "raw.npz") as z:
            if summarise(dict(z)) != json.loads((a.out / "summary.json").read_text()):
                raise SystemExit("summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    seeds, todo, wirings = list(range(*a.seeds)), [], []
    for d in sorted(a.root.glob("topology*")):
        with np.load(d / "raw.npz") as z:
            if not z["usable"]:
                continue
            owner, who = z["owner"], z["who"].tolist()
        wirings.append(int(d.name.removeprefix("topology")))
        todo += [(s, arm, wirings[-1], owner, who) for arm in ARMS for s in seeds]
    with Pool(a.jobs) as pool:
        lives = np.array(pool.map(life, todo, chunksize=1))
    raw = {"lives": lives.reshape(len(wirings), len(ARMS), len(seeds), 4).astype(np.int32)}
    raw |= {"wirings": np.array(wirings), "seeds": np.array(seeds)}
    np.savez_compressed(a.out / "raw.npz", **raw)
    summary, shown = summarise(raw), order.exp1.shown
    extra = {
        "theme": "spontaneous-recall",
        "command": f"python research/spontaneous-recall/code/no_noise.py --out {shown(a.out)} "
        f"--root {shown(a.root)} --seeds {a.seeds[0]} {a.seeds[1]}",
        "seeds": seeds,
        "config": {"quiet_ms": QUIET_MS, "settle_ms": SETTLE_MS, "arms": ARMS},
        "raw": [f"{shown(a.out)}/raw.npz"],
    }
    order.record(a.out, summary, extra)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
