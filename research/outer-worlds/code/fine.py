"""Experiment 0, looked at afterwards: is rhythm in the timing of the firing, if not in its amount?

The same trials as pilot.py (same wirings, same draws, so spike for spike the same field), but the
40 ms around the last touch are kept in 8 parts of 5 ms. The readout is the same; it now picks
among 112 units x 8 parts. This was added after the result of pilot.py was seen; it changes no
line of the plan.

    python research/outer-worlds/code/fine.py --out research/outer-worlds/results/exp0_fine \
        --seeds 17000 17016 --check research/outer-worlds/results/exp0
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
from field import Field, _d, _i, net  # noqa: E402

PART_MS = 5
PARTS = pilot.WINDOW_MS // PART_MS


def one_field(job: tuple[int, int, str, str]) -> str:
    """pilot.one_field, with the first window kept in parts. Inner units only."""
    seed, reps, out, check = job
    w = net(seed)
    life = Field(w, seed, pilot.SETTLE_MS, pilot.LIFE)
    life.run(pilot.SETTLE_MS)
    rows, rests = pilot.schedule(seed, reps)
    last = [max(t for t, _, _ in pilot.pattern(pilot.TASKS[t], g, p)) for t, g, p in rows]
    total = pilot.WARM_MS + int(sum(last) - len(rows) + len(rows) * pilot.tail_ms() + rests.sum())
    lab = Field(w, seed + 500_000, total, pilot.FROZEN)
    lab.load(life.state())
    lab.run(pilot.WARM_MS)
    inner = np.setdiff1d(np.arange(w.n), w.receptors)
    parts = np.zeros((len(rows), PARTS, len(inner)), dtype=np.uint8)
    whole = np.zeros((len(rows), w.n), dtype=np.uint8)
    for k, (t, g, p) in enumerate(rows):
        touches = pilot.pattern(pilot.TASKS[t], int(g), int(p))
        lab.lib.sim_inject(lab.ptr, len(touches), _d([float(ms) for ms, _, _ in touches]),
                           _i([w.receptors[r] for _, r, _ in touches]),
                           _d([c for _, _, c in touches]))  # fmt: skip
        lab.run(last[k] - 1)
        for i in range(PARTS):
            got = lab.run(PART_MS)
            parts[k, i] = np.minimum(got[inner], 255)
            whole[k] += got.astype(np.uint8)
        lab.run(pilot.tail_ms() - pilot.WINDOW_MS + int(rests[k]))
    if check:  # the same field as in pilot.py, spike for spike
        was = np.load(Path(check) / "raw" / f"seed_{seed}.npz")
        assert np.array_equal(was["rows"], rows)
        assert np.array_equal(was["counts"][:, 0], whole), seed
    path = Path(out) / "raw" / f"seed_{seed}.npz"
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, parts=np.packbits(parts > 0, axis=None), shape=parts.shape,
                        more=np.argwhere(parts > 1).astype(np.int32),
                        more_n=parts[parts > 1], rows=rows)  # fmt: skip
    return str(path)


def load(path: str) -> tuple[np.ndarray, np.ndarray]:
    raw = np.load(path)
    shape = tuple(raw["shape"])
    parts = np.unpackbits(raw["parts"])[: int(np.prod(shape))].reshape(shape).astype(float)
    if len(raw["more"]):
        parts[tuple(raw["more"].T)] = raw["more_n"]
    return parts, raw["rows"]


def measure(path: str) -> dict[str, float]:
    parts, rows = load(path)
    seed = int(Path(path).stem.split("_")[1])
    half = len(pilot.PLACES) // 2
    far = [pilot.PLACES[:half], pilot.PLACES[half:]]
    out: dict[str, float] = {}
    for t, task in enumerate(pilot.TASKS):
        of = rows[:, 0] == t
        y, place = rows[of, 1], rows[of, 2]
        rng = np.random.default_rng([seed, 13, t])
        x = parts[of].reshape(int(of.sum()), -1)
        out[f"trained_timing__{task}"] = pilot.within(x, y, place, rng)
        out[f"far_timing__{task}"] = pilot.across(x, y, place, far)
        out[f"shuffled_timing__{task}"] = pilot.within(x, y, place, rng, shuffle=True)
        out[f"trained_amount__{task}"] = pilot.within(parts[of].sum(1), y, place, rng)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", type=int, nargs=2, default=(17000, 17016), metavar=("FROM", "TO"))
    ap.add_argument("--reps", type=int, default=pilot.REPS)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--check", default="", help="results of pilot.py to compare the spikes with")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    seeds = list(range(*args.seeds))
    with mp.get_context("spawn").Pool(args.jobs, maxtasksperchild=1) as pool:
        jobs = [(s, args.reps, str(out), args.check) for s in seeds]
        paths = pool.map(one_field, jobs, chunksize=1)
        values = pool.map(measure, paths, chunksize=1)
    per_seed = {str(s): v for s, v in zip(seeds, values, strict=True)}
    table = {k: [round(x, 4) for x in pilot.interval(np.array([v[k] for v in values]))]
             for k in sorted(values[0])}  # fmt: skip
    looked = {"note": "added after the result of pilot.py was seen; no line rests on it",
              "same_spikes_as_pilot": bool(args.check), "part_ms": PART_MS,
              "mean_low_high": table, "per_seed": per_seed}  # fmt: skip
    (out / "looked.json").write_text(json.dumps(looked, indent=1) + "\n")
    print(json.dumps(table, indent=1))


if __name__ == "__main__":
    main()
