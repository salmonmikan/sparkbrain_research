"""spark-differentiation, experiment 14: what in an old field keeps a newborn's links weak?

    python code/exp14.py --out results/exp14        (from research/spark-differentiation)

In experiment 13 eight Sparks born into a field of 12 minutes ended up with weaker outgoing links,
and were used less, than the same eight born into a field of 2 minutes, with nobody born before
them. Here, right before the birth at minute 12, one thing of the field's own is put back to what
it was at minute 2 of the same life: how often each connection was used (``use``), how strong it is
(``weight``), the thresholds (``threshold``), or all three (``all``: only the time has passed).
``worn`` is the other way round: a birth at minute 2, with the use counts of minute 12.

``out`` is the strength of what goes out of the newborns 10 minutes after the birth (1 at birth),
``whole`` the part of the answer that is lost without them. Plan and lines:
../notes/exp14_plan_20261231.md.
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
from exp10 import FIRM, MINUTES, firm  # noqa: E402
from exp12 import PARTS, there, wiring  # noqa: E402
from field import Field  # noqa: E402
from run import ARMS, EVERY_MS, ROOT, SETTLE_MS, shown  # noqa: E402

#        what is put back to minute 2 right before the birth at minute 12
BACK: dict[str, tuple[str, ...]] = {
    "late": (), "use": ("use",), "weight": ("weight",), "threshold": ("threshold",),
    "all": ("use", "weight", "threshold"),
}  # fmt: skip
CELLS = ("early", "worn", *BACK)
KINDS = ("out", "whole")
NEAR = {"out": 0.10, "whole": 0.03}  # closer than this counts as no gap
OTHER = {"L": "R", "R": "L"}
Raw = dict[str, np.ndarray]


def put_back(f: Field, then: dict[str, np.ndarray], what: tuple[str, ...], old: np.ndarray) -> None:
    """``old``: the connections between units of the grid; the rest is left alone."""
    s = f.state()
    if "weight" in what:
        s.w[old] = then["weight"][old]
    if "threshold" in what:
        s.base[: f.net.n_grid] = then["threshold"][: f.net.n_grid]
    f.load(s)
    if "use" in what:
        now = f.use()
        now[old] = then["use"][old]
        f.use(now)


def one_seed(job: tuple[int, int]) -> Raw:
    """The seven cells of one wiring under one draw of noise, four lives each: the part before the
    birth mostly left or right, and the part after it."""
    topology, seed = job
    w, g = wiring(topology)
    total = sum(PARTS)
    lives = {x: events(2, x, seed, total) for x in PLACE}
    got: dict[str, list[Any]] = {}
    old = (w.src < w.n_grid) & (w.dst < w.n_grid)
    excit = old & w.excit[w.src] & (w.w > 0)
    rivals = excit & np.isin(w.dst, w.dst[np.isin(w.src, g["third"])])  # same targets
    absent = np.concatenate([g[k] for k in ("elder", "young", "never")])

    def live(f: Field, part: int, side: str) -> list[float]:
        start = sum(PARTS[:part])
        count, peak = 0.0, 0.0
        for place in lives[side][start * BLOCK : (start + PARTS[part]) * BLOCK]:
            f.poke(place)
            count += f.run(EVERY_MS).sum()
            peak = max(peak, float(f.trace[-50:].sum() / w.n / 5.0))
        return [count / w.n / (PARTS[part] * BLOCK * EVERY_MS / 1000), peak]

    def look(cell: str, f: Field, part: int) -> None:
        s = f.state()
        got.setdefault(f"birth_{cell}", []).append(
            [f.use()[rivals].mean(), s.w[rivals].sum() / w.w[rivals].sum(), s.base[g["old"]].mean()]
        )
        for side in PLACE:
            end = f.clone()
            born(end, g["third"], absent)
            firm(end, np.zeros(end.m), g["third"], MINUTES, FIRM)
            meta = live(end, part, side)
            s = there(end.state(), g, ("third",))
            got.setdefault(f"cut_{cell}", []).append(loss(w, s, g["third"], g["old"])[0])
            got.setdefault(f"wire_{cell}", []).append(strength(w, s, g["third"]))
            got.setdefault(f"meta_{cell}", []).append(meta)

    for a in PLACE:
        f = Field(w, seed, SETTLE_MS + total * BLOCK * EVERY_MS, ARMS["both"])
        f.mute(np.concatenate([absent, g["third"]]))
        f.run(SETTLE_MS)
        live(f, 0, a)
        look("early", f, 1)
        worn = f.clone()
        s = f.state()
        then = {"use": f.use(), "weight": s.w.copy(), "threshold": s.base.copy()}
        live(f, 1, OTHER[a])
        put_back(worn, {"use": f.use()}, ("use",), old)
        look("worn", worn, 1)
        for cell, what in BACK.items():
            twin = f.clone()
            put_back(twin, then, what, old)
            look(cell, twin, 2)
    return {k: np.array(v, dtype=np.float32) for k, v in got.items()}


# --- numbers -------------------------------------------------------------------------------


def measures(raw: Raw, idx: np.ndarray) -> dict[str, np.ndarray]:
    """Per cell; the answer is averaged over the lives and wirings drawn before dividing."""
    out: dict[str, np.ndarray] = {}
    for cell in CELLS:
        x = raw[f"cut_{cell}"].mean(1)[idx].mean(1)
        out[f"whole_{cell}"] = (x[..., :2] - x[..., 2:]).mean((1, 2)) / x[..., :2].mean((1, 2))
        out[f"out_{cell}"] = raw[f"wire_{cell}"][..., 1].mean((1, 2))[idx].mean(1)
        out[f"in_{cell}"] = raw[f"wire_{cell}"][..., 0].mean((1, 2))[idx].mean(1)
    for k in (*KINDS, "in"):
        for cell in CELLS:
            if cell != "late":
                out[f"{k}_{cell}_minus_late"] = out[f"{k}_{cell}"] - out[f"{k}_late"]
        for cell in ("worn", *BACK):
            if cell != "late":
                out[f"{k}_{cell}_minus_early"] = out[f"{k}_{cell}"] - out[f"{k}_early"]
    return out


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run. Without A, B and F say nothing: not met."""
    out: dict[str, bool] = {}
    for k in KINDS:
        gap = out[f"A_{k}_old_field_takes"] = m[f"{k}_early_minus_late_low"] > 0
        out[f"W_{k}_worn_takes"] = m[f"{k}_worn_minus_early_high"] < 0
        for cell in BACK:
            if cell != "late":
                out[f"B_{k}_{cell}_brings_back"] = gap and m[f"{k}_{cell}_minus_late_low"] > 0
                near = m[f"{k}_{cell}_minus_early_low"] > -NEAR[k]
                out[f"F_{k}_{cell}_all_the_way"] = gap and near
    return out


def numbers(raw: Raw) -> tuple[list[dict[str, float]], dict[str, float]]:
    n = len(raw["cut_early"])
    idx = np.random.default_rng(14).integers(0, n, (4000, n))
    idx = np.concatenate([np.arange(n)[None], idx])
    m: dict[str, float] = {}
    for k, v in measures(raw, idx).items():
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m[k], m[f"{k}_low"], m[f"{k}_high"] = float(v[0]), float(low), float(high)
    each = measures(raw, np.arange(n)[:, None])
    for cell in CELLS:
        m[f"field_rate_{cell}"] = float(raw[f"meta_{cell}"][..., 0].mean())
        m[f"field_peak_{cell}"] = float(raw[f"meta_{cell}"][..., 1].max())
        m[f"answer_{cell}"] = float(raw[f"cut_{cell}"][..., :2].mean())
        for i, k in enumerate(("use", "weight", "threshold")):
            m[f"birth_{k}_{cell}"] = float(raw[f"birth_{cell}"][..., i].mean())
        if cell != "late":
            for k in ("out", "whole"):
                m[f"wirings_{k}_{cell}"] = float((each[f"{k}_{cell}_minus_late"] > 0).sum())
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    return [{k: round(float(v[t]), 6) for k, v in each.items()} for t in range(n)], m


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(2701, 2749)))
    ap.add_argument("--seeds", type=int, nargs="+", default=[85_100, 85_101])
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
        "command": "python research/spark-differentiation/code/exp14.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)), "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
