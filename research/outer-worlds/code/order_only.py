"""Added after the results of experiment 1 were seen; not part of its lines.

The direction pair of rear.py's test (and of experiment 0) touches different receptors for the
two directions, so a preference found there can be one for a place. Here the grown fields saved
by rear.py are given the strokes they were raised on: the same four receptors, touched left to
right or right to left. Two looks:

- order: can the order be read from the inner field's firing, per world;
- wiring: among the links between inner units, do those pointing rightward end up stronger than
  those pointing leftward, per world.

The saved links are 32-bit, so a field loaded here differs from the one rear.py measured in the
last digits.

    python research/outer-worlds/code/order_only.py --out research/outer-worlds/results/exp1_order
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import pilot  # noqa: E402
import rear  # noqa: E402
from field import Field, _d, _i, net  # noqa: E402

STARTS = tuple(range(13))
REPS = 40
LAST_MS = 3 * pilot.STEP_MS


def one(job: tuple[str, str]) -> tuple[int, str, dict[str, float]]:
    path, out = job
    seed, world = int(Path(path).stem.split("_")[1]), Path(path).stem.split("_")[2]
    raw, w = np.load(path), net(int(Path(path).stem.split("_")[1]))
    inner = raw["inner"]
    rows = np.array([(g, s) for g in (0, 1) for s in STARTS] * REPS, dtype=np.int16)
    rng = np.random.default_rng([seed, 51])
    rows = rows[rng.permutation(len(rows))]
    rests = rng.integers(pilot.REST_MS[0], pilot.REST_MS[1] + 1, len(rows))
    per = LAST_MS - 1 + pilot.WINDOW_MS
    lab = Field(w, seed + 700_000, rear.WARM_MS + len(rows) * per + int(rests.sum()), pilot.FROZEN)
    grown = lab.state()
    grown.w[:], grown.base[:] = raw["w"], raw["base"]
    lab.load(grown)
    lab.run(rear.WARM_MS)
    counts = np.zeros((len(rows), w.n), dtype=np.uint8)
    for k, (g, s) in enumerate(rows):
        four = [int(s) + i for i in range(4)]
        order = four if g == 0 else four[::-1]
        lab.lib.sim_inject(lab.ptr, 4, _d([i * float(pilot.STEP_MS) for i in range(4)]),
                           _i([w.receptors[r] for r in order]), _d([pilot.CURRENT] * 4))
        lab.run(LAST_MS - 1)
        counts[k] = np.minimum(lab.run(pilot.WINDOW_MS), 255)
        lab.run(int(rests[k]))
    keep = Path(out) / "raw" / f"seed_{seed}_{world}.npz"
    keep.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(keep, counts=counts, rows=rows)
    x, y, place = counts[:, inner].astype(float), rows[:, 0], rows[:, 1]
    diff, var = [], []
    for s in STARTS:
        a, b = x[(y == 0) & (place == s)], x[(y == 1) & (place == s)]
        diff.append(a.mean(0) - b.mean(0))
        var.append((a.var(0) + b.var(0)) / 2)
    lean = float((np.mean(diff, 0) / np.sqrt(np.mean(var, 0) + 1e-6)).mean())
    got = {
        "order_read": pilot.within(x, y, place, rng, places=STARTS),
        "order_read_far": pilot.across(x, y, place, [STARTS[:6], STARTS[6:]]),
        "order_shuffled": pilot.within(x, y, place, rng, shuffle=True, places=STARTS),
        "order_lean": lean,
    }
    xs = raw["xy"][:, 0]
    among = np.isin(w.src, inner) & np.isin(w.dst, inner) & (w.w > 0)
    step = xs[w.dst] - xs[w.src]
    gain = raw["w"].astype(float)[among] / w.w[among]
    got["rightward_links"] = float(gain[step[among] > 0].mean())
    got["leftward_links"] = float(gain[step[among] < 0].mean())
    got["rightward_minus_leftward"] = got["rightward_links"] - got["leftward_links"]
    return seed, world, got


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--raw", default=str(HERE.parent / "results" / "exp1" / "raw"))
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    paths = sorted(str(p) for p in Path(args.raw).glob("seed_*.npz"))
    with mp.get_context("spawn").Pool(args.jobs, maxtasksperchild=1) as pool:
        done = pool.map(one, [(p, str(out)) for p in paths], chunksize=1)
    per: dict[str, dict[str, dict[str, float]]] = {wd: {} for wd in rear.WORLDS}
    for seed, world, got in done:
        per[world][str(seed)] = got
    seeds = sorted(per["B"])

    def col(world: str, key: str) -> np.ndarray:
        return np.array([per[world][s][key] for s in seeds], dtype=float)

    keys = sorted(per["B"][seeds[0]])
    table = {f"{k}__{wd}": [round(v, 4) for v in pilot.interval(col(wd, k))]
             for wd in rear.WORLDS for k in keys}  # fmt: skip
    for k in keys:
        for a, b in (("R", "L"), ("B", "S"), ("B", "N")):
            low_high = pilot.interval(col(a, k) - col(b, k))
            table[f"{k}__{a}_minus_{b}"] = [round(v, 4) for v in low_high]
    looked = {"note": "added after the results of experiment 1 were seen; no line is judged",
              "seeds": [int(s) for s in seeds], "per_field": per, "mean_low_high": table}
    (out / "looked.json").write_text(json.dumps(looked, indent=1) + "\n")
    for k in keys:
        print(k.ljust(26), " ".join(f"{wd}:{table[f'{k}__{wd}'][0]:.3f}" for wd in rear.WORLDS),
              "| R-L", table[f"{k}__R_minus_L"], "| B-S", table[f"{k}__B_minus_S"])


if __name__ == "__main__":
    main()
