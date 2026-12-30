"""spark-differentiation, experiment 9: which side does the field lose without which twin?

    python code/exp9.py --out results/exp9        (from research/spark-differentiation)

Nothing is added to the field: these are the fields ``kept`` and ``rival`` of experiment 8, on
wirings not used before. Experiment 8 set its line on the answer averaged over both sides and
missed; looked at side by side afterwards, silencing the elder seemed to cost the side of the
first experience and silencing the young the side of the second. Here the lines are set on the
sides beforehand. Only the lives in which the sides were swapped (LR, RL) are run, and only the
two silencings are measured. Plan and lines: ../notes/exp9_plan_20261230.md.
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

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from exp3 import BLOCK, events  # noqa: E402
from exp5 import born, members  # noqa: E402
from exp7 import AFTER  # noqa: E402
from exp8 import loss, quiet, swap, wiring  # noqa: E402
from field import Field  # noqa: E402
from run import ARMS, EVERY_MS, ROOT, SETTLE_MS, shown  # noqa: E402

FIELDS = ("kept", "rival")
LIVES = (("L", "R"), ("R", "L"))  # first and second experience
TWINS = ("elder", "young")
COUNTS = ("", "all_")  # the answer of the old Sparks alone (the lines), and of all not silenced
SMALL = 0.02  # S4 below this over the whole interval: "not divided" rather than "undecided"
Raw = dict[str, np.ndarray]


def one_seed(job: tuple[int, int]) -> Raw:
    """Both lives of one wiring under one draw of noise. ``cut_*``: lives x (left, right, both
    again with the group silent), as in experiment 8."""
    topology, seed = job
    (w, links), blocks = wiring(topology), 1 + max(AFTER) // 2
    g = members(w)
    got: dict[str, list[list[float]]] = {}
    for a, b in LIVES:
        first, second = (events(2, x, seed, blocks) for x in (a, b))
        trunk = Field(w, seed, SETTLE_MS + blocks * BLOCK * EVERY_MS, ARMS["both"])
        quiet(trunk, links, "none")
        trunk.mute(np.concatenate([g["elder"], g["young"]]))
        trunk.run(SETTLE_MS)
        born(trunk, g["elder"], g["young"])
        quiet(trunk, links, "none")
        for place in first[:BLOCK]:
            trunk.poke(place)
            trunk.run(EVERY_MS)
        for field in FIELDS:
            f, count, peak = trunk.clone(), 0.0, 0.0
            swap(f, field, g, links)
            for place in second[BLOCK : blocks * BLOCK]:
                f.poke(place)
                count += f.run(EVERY_MS).sum()
                peak = max(peak, float(f.trace[-50:].sum() / w.n / 5.0))
            s = f.state()
            for k in TWINS:
                for c, v in zip(COUNTS, loss(w, s, g[k], g["old"]), strict=True):
                    got.setdefault(f"cut_{c}{k}_{field}", []).append(v)
            ms = (blocks - 1) * BLOCK * EVERY_MS
            got.setdefault(f"meta_{field}", []).append([count / w.n / ms * 1000, peak])
    return {k: np.array(v, dtype=np.float32) for k, v in got.items()}


# --- numbers -------------------------------------------------------------------------------


def sides(c: np.ndarray) -> dict[str, np.ndarray]:
    """From wirings x seeds x lives (LR, RL) x (left, right, both again without): per wiring the
    answer to the place of the first and of the second experience, and what of it is lost."""
    c = c.mean(1)
    whole, lost = c[..., :2], c[..., :2] - c[..., 2:]
    out = {}
    for name, v in (("whole", whole), ("lost", lost)):
        out[f"{name}_first"] = (v[:, 0, 0] + v[:, 1, 1]) / 2
        out[f"{name}_second"] = (v[:, 0, 1] + v[:, 1, 0]) / 2
    return out


def shares(raw: Raw, idx: np.ndarray) -> dict[str, np.ndarray]:
    """Per redraw of the wirings: the part of a side's own answer that is lost. The two twins are
    compared on the same side, so how strong a side answers does not matter for the sign."""
    out: dict[str, np.ndarray] = {}
    for f in FIELDS:
        for c in COUNTS:
            tag = f"{c}{f}"
            for k in TWINS:
                v = {x: y[idx].mean(1) for x, y in sides(raw[f"cut_{c}{k}_{f}"]).items()}
                for x in ("first", "second"):
                    out[f"lost_{x}_{k}_{tag}"] = v[f"lost_{x}"] / v[f"whole_{x}"]
            out[f"elder_minus_young_first_{tag}"] = (
                out[f"lost_first_elder_{tag}"] - out[f"lost_first_young_{tag}"])  # fmt: skip
            out[f"young_minus_elder_second_{tag}"] = (
                out[f"lost_second_young_{tag}"] - out[f"lost_second_elder_{tag}"])  # fmt: skip
            out[f"crossed_{tag}"] = (out[f"elder_minus_young_first_{tag}"]
                                     + out[f"young_minus_elder_second_{tag}"]) / 2  # fmt: skip
    for c in COUNTS:
        for x in ("elder_minus_young_first", "young_minus_elder_second", "crossed"):
            out[f"{x}_{c}rival_minus_kept"] = out[f"{x}_{c}rival"] - out[f"{x}_{c}kept"]
    return out


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    out: dict[str, bool] = {}
    for f in FIELDS:
        for c in COUNTS:
            tag = f"{c}{f}"
            out[f"S1_{tag}_elder_carries_the_first_side"] = m[f"lost_first_elder_{tag}_low"] > 0
            out[f"S2_{tag}_young_carries_the_second_side"] = m[f"lost_second_young_{tag}_low"] > 0
            out[f"S3_{tag}_elder_more_than_young_on_the_first"] = (
                m[f"elder_minus_young_first_{tag}_low"] > 0)  # fmt: skip
            out[f"S4_{tag}_young_more_than_elder_on_the_second"] = (
                m[f"young_minus_elder_second_{tag}_low"] > 0)  # fmt: skip
            out[f"S4n_{tag}_that_is_small_at_most"] = (
                m[f"young_minus_elder_second_{tag}_high"] < SMALL)  # fmt: skip
    out["W_quieting_widens_the_crossing"] = m["crossed_rival_minus_kept_low"] > 0
    return out


def numbers(raw: Raw) -> tuple[list[dict[str, float]], dict[str, float]]:
    n = len(raw["cut_elder_kept"])
    idx = np.random.default_rng(9).integers(0, n, (4000, n))
    m: dict[str, float] = {}
    for k, v in shares(raw, np.concatenate([np.arange(n)[None], idx])).items():
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m[k], m[f"{k}_low"], m[f"{k}_high"] = float(v[0]), float(low), float(high)
    each = shares(raw, np.arange(n)[:, None])
    for f in FIELDS:
        a, b = (each[f"{x}_{f}"] > 0 for x in
                ("elder_minus_young_first", "young_minus_elder_second"))  # fmt: skip
        m[f"wirings_first_{f}"], m[f"wirings_second_{f}"] = float(a.sum()), float(b.sum())
        m[f"wirings_both_{f}"] = float((a & b).sum())
        m[f"field_rate_{f}"] = float(raw[f"meta_{f}"][..., 0].mean())
        m[f"field_peak_{f}"] = float(raw[f"meta_{f}"][..., 1].max())
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    return [{k: round(float(v[t]), 6) for k, v in each.items()} for t in range(n)], m


def seen(path: Path) -> Raw:
    """The same silencings from the raw file of experiment 8."""
    old = np.load(path)
    return {f"{x}_{f}": old[f"{x}_{f}_after_10"][:, :, 1:3].astype(float)
            for f in FIELDS
            for x in ("meta", *(f"cut_{c}{k}" for c in COUNTS for k in TWINS))}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(2201, 2249)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(79_000, 79_008)))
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
        "command": "python research/spark-differentiation/code/exp9.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)), "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
