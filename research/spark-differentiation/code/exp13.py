"""spark-differentiation, experiment 13: why was the third generation hardly used?

    python code/exp13.py --out results/exp13        (from research/spark-differentiation)

In experiment 12 the eight Sparks born at minute 12 were hardly used by the field. By then the
field was 12 minutes old, and two earlier generations with the same connections were there. Here
the two are taken apart: the same eight Sparks are born at minute 2 or at minute 12, with no, one
or two generations before them, and are looked at 10 minutes after their birth.

``whole`` is the part of the answer that is lost without the newborns, ``given`` the same when the
earlier generations are silent too, so that they can't stand in for them, ``out`` the strength of
what goes out of the newborns (1 at birth), ``own`` how far they follow the part of life they were
born into. Plan and lines: ../notes/exp13_plan_20261231.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from exp2 import PLACE  # noqa: E402
from exp3 import BLOCK, events  # noqa: E402
from exp5 import born  # noqa: E402
from exp6 import strength  # noqa: E402
from exp8 import loss  # noqa: E402
from exp9 import COUNTS  # noqa: E402
from exp10 import FIRM, MINUTES, firm  # noqa: E402
from exp12 import PARTS, there, wiring  # noqa: E402
from field import Field  # noqa: E402
from run import ARMS, EVERY_MS, ROOT, SETTLE_MS, shown  # noqa: E402

#        born after so many parts of life, and the generations that were there before
CELLS: dict[str, tuple[int, tuple[str, ...]]] = {
    "early_none": (1, ()), "early_one": (1, ("elder",)),
    "late_none": (2, ()), "late_one": (2, ("elder",)), "late_two": (2, ("elder", "young")),
}  # fmt: skip
GAPS = {
    "age_none": ("late_none", "early_none"), "age_one": ("late_one", "early_one"),
    "crowd_early": ("early_one", "early_none"), "crowd_late": ("late_one", "late_none"),
    "crowd_two": ("late_two", "late_none"),
}  # fmt: skip
#        what is compared: the answer of the old Sparks, of all who are not silenced, the answer
#        when the earlier generations are silent as well, and the outgoing strength
KINDS = ("whole", "whole_all", "given", "out")
OTHER = {"L": "R", "R": "L"}
Raw = dict[str, np.ndarray]


def one_seed(job: tuple[int, int]) -> Raw:
    """The five cells of one wiring under one draw of noise, four lives each: the part before the
    birth mostly left or right, and the part after it."""
    topology, seed = job
    w, g = wiring(topology)
    total = sum(PARTS)
    lives = {x: events(2, x, seed, total) for x in PLACE}
    got: dict[str, list[Any]] = {}

    def live(f: Field, part: int, side: str) -> list[float]:
        start = sum(PARTS[:part])
        count, peak = 0.0, 0.0
        for place in lives[side][start * BLOCK : (start + PARTS[part]) * BLOCK]:
            f.poke(place)
            count += f.run(EVERY_MS).sum()
            peak = max(peak, float(f.trace[-50:].sum() / w.n / 5.0))
        return [count / w.n / (PARTS[part] * BLOCK * EVERY_MS / 1000), peak]

    def give_birth(f: Field, until: np.ndarray, k: str, earlier: tuple[str, ...]) -> np.ndarray:
        until = until.copy()
        absent = [g[x] for x in ("elder", "young", "third", "never") if x not in (*earlier, k)]
        born(f, g[k], np.concatenate(absent))
        firm(f, until, g[k], MINUTES, FIRM)
        return until

    def look(cell: str, f: Field, until: np.ndarray, part: int) -> None:
        earlier = CELLS[cell][1]
        for side in PLACE:
            end = f.clone()
            give_birth(end, until, "third", earlier)
            meta = live(end, part, side)
            s = there(end.state(), g, (*earlier, "third"))
            for c, v in zip(COUNTS, loss(w, s, g["third"], g["old"]), strict=True):
                got.setdefault(f"cut_{c}{cell}", []).append(v)
            if earlier:
                before = np.concatenate([g[k] for k in earlier])
                without = loss(w, s, before, g["old"])[0]
                neither = loss(w, s, np.concatenate([before, g["third"]]), g["old"])[0]
                got.setdefault(f"given_{cell}", []).append(without[2:] + neither[2:])
            got.setdefault(f"wire_{cell}", []).append(strength(w, s, g["third"]))
            got.setdefault(f"meta_{cell}", []).append(meta)

    away = np.concatenate([g[k] for k in ("elder", "young", "third", "never")])
    for a in PLACE:
        for first in (False, True):
            f = Field(w, seed, SETTLE_MS + total * BLOCK * EVERY_MS, ARMS["both"])
            f.mute(away)
            f.run(SETTLE_MS)
            until = np.zeros(f.m)
            if first:
                until = give_birth(f, until, "elder", ())
            live(f, 0, a)
            look("early_one" if first else "early_none", f, until, 1)
            if first:
                two = f.clone()
                until_two = give_birth(two, until, "young", ("elder",))
                live(two, 1, OTHER[a])
                look("late_two", two, until_two, 2)
            live(f, 1, OTHER[a])
            look("late_one" if first else "late_none", f, until, 2)
    return {k: np.array(v, dtype=np.float32) for k, v in got.items()}


# --- numbers -------------------------------------------------------------------------------


def measures(raw: Raw, idx: np.ndarray) -> dict[str, np.ndarray]:
    """Per cell; the answer is averaged over the lives and wirings drawn before dividing."""
    out: dict[str, np.ndarray] = {}
    sign = np.array([1, -1, 1, -1])  # the part after the birth, in the order of ``look``
    for cell, (_, earlier) in CELLS.items():
        for c in COUNTS:
            x = raw[f"cut_{c}{cell}"].mean(1)[idx].mean(1)
            lost = x[..., :2] - x[..., 2:]
            all_lives = x[..., :2].mean((1, 2))
            out["whole_" + c + cell] = lost.mean((1, 2)) / all_lives
            tilt = (lost / x[..., :2].mean(1, keepdims=True)) @ np.array([1.0, -1.0])
            out["own_" + c + cell] = (tilt * sign).mean(1)
        x = raw[f"cut_{cell}"].mean(1)[idx].mean(1)
        y = raw[f"given_{cell}"].mean(1)[idx].mean(1) if earlier else x
        out[f"given_{cell}"] = (y[..., :2] - y[..., 2:]).mean((1, 2)) / x[..., :2].mean((1, 2))
        out[f"out_{cell}"] = raw[f"wire_{cell}"][..., 1].mean((1, 2))[idx].mean(1)
        out[f"in_{cell}"] = raw[f"wire_{cell}"][..., 0].mean((1, 2))[idx].mean(1)
    for gap, (a, b) in GAPS.items():
        for k in ("whole", "whole_all", "given", "out", "own"):
            out[f"{k}_{gap}"] = out[f"{k}_{a}"] - out[f"{k}_{b}"]
    return out


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    out: dict[str, bool] = {}
    for k in KINDS:
        if k != "out":
            for cell in CELLS:
                out[f"U_{k}_{cell}_is_used"] = m[f"{k}_{cell}_low"] > 0
        for gap in GAPS:
            out[f"{'A' if gap.startswith('age') else 'P'}_{k}_{gap}_takes"] = (
                m[f"{k}_{gap}_high"] < 0
            )
    return out


def numbers(raw: Raw) -> tuple[list[dict[str, float]], dict[str, float]]:
    n = len(raw["cut_early_none"])
    idx = np.random.default_rng(13).integers(0, n, (4000, n))
    idx = np.concatenate([np.arange(n)[None], idx])
    m: dict[str, float] = {}
    for k, v in measures(raw, idx).items():
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m[k], m[f"{k}_low"], m[f"{k}_high"] = float(v[0]), float(low), float(high)
    each = measures(raw, np.arange(n)[:, None])
    for cell in CELLS:
        m[f"wirings_whole_{cell}"] = float((each[f"whole_{cell}"] > 0).sum())
        m[f"field_rate_{cell}"] = float(raw[f"meta_{cell}"][..., 0].mean())
        m[f"field_peak_{cell}"] = float(raw[f"meta_{cell}"][..., 1].max())
        m[f"answer_{cell}"] = float(raw[f"cut_{cell}"][..., :2].mean())
    for gap in GAPS:
        m[f"wirings_whole_{gap}"] = float((each[f"whole_{gap}"] < 0).sum())
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    return [{k: round(float(v[t]), 6) for k, v in each.items()} for t in range(n)], m


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(2601, 2649)))
    ap.add_argument("--seeds", type=int, nargs="+", default=[84_100, 84_101])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--check", action="store_true", help="recalculate from the raw file")
    args = ap.parse_args()
    path = args.out / "raw.npz"
    if args.check:
        _, m = numbers({k: v.astype(float) for k, v in np.load(path).items()})
        old = json.loads((args.out / "result.json").read_text())["metrics"]
        bad = [k for k in m if not np.isclose(m[k], old[k], atol=1e-6, equal_nan=True)]
        print(f"{len(m)} numbers, {len(bad)} differ", bad[:5])
        raise SystemExit(bool(bad))
    start = time.time()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = []
    with Pool(args.workers) as pool:
        jobs = [(t, s) for t in args.wirings for s in args.seeds]
        for i, part in enumerate(pool.imap(one_seed, jobs), 1):
            rows.append(part)
            print(i, "of", len(jobs), round(time.time() - start), "s", flush=True)
    shape = (len(args.wirings), len(args.seeds))
    raw = {k: np.array([r[k] for r in rows]) for k in rows[0]}
    raw = {k: v.reshape(*shape, *v.shape[1:]) for k, v in raw.items()}
    np.savez_compressed(path, **raw)
    values, m = numbers({k: v.astype(float) for k, v in np.load(path).items()})
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    result = {
        "schema": "sparkbrain-result/1", "theme": "spark-differentiation", "agent": "claude-duet",
        "command": "python research/spark-differentiation/code/exp13.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)), "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
