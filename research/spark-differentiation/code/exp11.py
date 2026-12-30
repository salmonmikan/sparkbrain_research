"""spark-differentiation, experiment 11: is it the age of a Spark or what it lived through?

    python code/exp11.py --out results/exp11        (from research/spark-differentiation)

Experiments 9 and 10: the elder are needed for the side of the first experience, the young for that
of the second. But the elder are also older. Here the field with the rule of experiment 10 goes
through six lives: the first 2 minutes mostly left, mostly right or without any poke (``0``), the
next 10 mostly left or mostly right. The young are born between the two, as before.

``share`` is the part of the answer to a place that is lost without a group; ``tilt`` is the share
of the left place minus that of the right. Turning round one experience while the other is held
shows what that experience does to the tilt at equal age. The quiet start shows what age does alone.
Plan and lines: ../notes/exp11_plan_20261230.md.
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
from exp5 import born, members, wiring  # noqa: E402
from exp6 import strength  # noqa: E402
from exp7 import AFTER  # noqa: E402
from exp8 import loss  # noqa: E402
from exp9 import COUNTS, TWINS  # noqa: E402
from exp10 import FIRM, MINUTES, firm  # noqa: E402
from field import Field  # noqa: E402
from run import ARMS, EVERY_MS, ROOT, SETTLE_MS, shown  # noqa: E402

FIRST = (*PLACE, "0")
SMALL = 0.05  # a third of the lead of the elder on their side in experiment 10
LIVES = tuple(a + b for a in FIRST for b in PLACE)  # LL, LR, RL, RR, 0L, 0R
Raw = dict[str, np.ndarray]


def one_seed(job: tuple[int, int]) -> Raw:
    """The six lives of one wiring under one draw of noise."""
    topology, seed = job
    w, blocks = wiring(topology), 1 + max(AFTER) // 2
    g = members(w)
    lives = {x: events(2, x, seed, blocks) for x in PLACE}
    got: dict[str, list[Any]] = {}
    for a in FIRST:
        trunk = Field(w, seed, SETTLE_MS + blocks * BLOCK * EVERY_MS, ARMS["both"])
        trunk.mute(np.concatenate([g["elder"], g["young"]]))
        trunk.run(SETTLE_MS)
        born(trunk, g["elder"], g["young"])
        until = np.zeros(trunk.m)
        firm(trunk, until, g["elder"], MINUTES, FIRM)
        for k in range(BLOCK):
            if a in lives:
                trunk.poke(lives[a][k])
            trunk.run(EVERY_MS)
        for b in PLACE:
            f, count, peak = trunk.clone(), np.zeros(w.n), 0.0
            born(f, g["young"], [])
            firm(f, until.copy(), g["young"], MINUTES, FIRM)
            for place in lives[b][BLOCK : blocks * BLOCK]:
                f.poke(place)
                count += f.run(EVERY_MS)
                peak = max(peak, float(f.trace[-50:].sum() / w.n / 5.0))
            s, ms = f.state(), (blocks - 1) * BLOCK * EVERY_MS
            for k in TWINS:
                for c, v in zip(COUNTS, loss(w, s, g[k], g["old"]), strict=True):
                    got.setdefault(f"cut_{c}{k}", []).append(v)
                got.setdefault(f"wire_{k}", []).append(
                    [*strength(w, s, g[k]), count[g[k]].mean() / ms * 1000])  # fmt: skip
            got.setdefault("meta", []).append([count.sum() / w.n / ms * 1000, peak])
    return {k: np.array(v, dtype=np.float32) for k, v in got.items()}


# --- numbers -------------------------------------------------------------------------------


def shares(raw: Raw, idx: np.ndarray, name: str, common: bool) -> np.ndarray:
    """draws x lives x (left, right): the part of the answer lost without the group. ``common``
    takes it from the mean answer of all lives and places, which is never near 0 in one wiring."""
    c = raw[f"cut_{name}"].mean(1)[idx].mean(1)
    whole = c[..., :2].mean((1, 2), keepdims=True) if common else c[..., :2]
    return (c[..., :2] - c[..., 2:]) / whole


def measures(raw: Raw, idx: np.ndarray, common: bool = False) -> dict[str, np.ndarray]:
    out: dict[str, np.ndarray] = {}
    for c in COUNTS:
        for k in TWINS:
            x, tag = shares(raw, idx, c + k, common), f"{c}{k}"
            tilt = {life: x[:, i, 0] - x[:, i, 1] for i, life in enumerate(LIVES)}
            out[f"first_{tag}"] = (tilt["LL"] + tilt["LR"] - tilt["RL"] - tilt["RR"]) / 4
            out[f"later_{tag}"] = (tilt["LL"] + tilt["RL"] - tilt["LR"] - tilt["RR"]) / 4
            for start, a, b in (("lived", "RL", "LR"), ("quiet", "0L", "0R")):
                a, b = x[:, LIVES.index(a)], x[:, LIVES.index(b)]
                out[f"later_side_{start}_{tag}"] = (a[:, 0] + b[:, 1]) / 2
                out[f"other_side_{start}_{tag}"] = (a[:, 1] + b[:, 0]) / 2
        out[f"first_{c}elder_minus_young"] = out[f"first_{c}elder"] - out[f"first_{c}young"]
        out[f"later_{c}young_minus_elder"] = out[f"later_{c}young"] - out[f"later_{c}elder"]
        for start in ("lived", "quiet"):
            for side, one, two in (("other", "elder", "young"), ("later", "young", "elder")):
                a, b = (out[f"{side}_side_{start}_{c}{k}"] for k in (one, two))
                out[f"{side}_side_{start}_{c}{one}_minus_{two}"] = a - b
        out[f"other_side_{c}elder_minus_young_lived_minus_quiet"] = (
            out[f"other_side_lived_{c}elder_minus_young"]
            - out[f"other_side_quiet_{c}elder_minus_young"])  # fmt: skip
    return out


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    out: dict[str, bool] = {}
    for c in COUNTS:
        out[f"E1_{c}elder_follow_the_first"] = m[f"first_{c}elder_low"] > 0
        out[f"E2_{c}young_follow_the_later"] = m[f"later_{c}young_low"] > 0
        out[f"E3_{c}elder_more_than_young_by_the_first"] = m[f"first_{c}elder_minus_young_low"] > 0
        out[f"E4_{c}young_more_than_elder_by_the_later"] = m[f"later_{c}young_minus_elder_low"] > 0
        out[f"Q1_{c}a_quiet_start_takes_from_the_elders_lead"] = (
            m[f"other_side_{c}elder_minus_young_lived_minus_quiet_low"] > 0)  # fmt: skip
        out[f"Q2_{c}after_a_quiet_start_elder_still_lead_there"] = (
            m[f"other_side_quiet_{c}elder_minus_young_low"] > 0)  # fmt: skip
        out[f"Q2n_{c}or_hardly"] = m[f"other_side_quiet_{c}elder_minus_young_high"] < SMALL
        out[f"Q3_{c}after_a_quiet_start_young_lead_on_the_later"] = (
            m[f"later_side_quiet_{c}young_minus_elder_low"] > 0)  # fmt: skip
    return out


def numbers(raw: Raw) -> tuple[list[dict[str, float]], dict[str, float]]:
    n = len(raw["cut_elder"])
    idx = np.random.default_rng(11).integers(0, n, (4000, n))
    idx = np.concatenate([np.arange(n)[None], idx])
    m: dict[str, float] = {}
    found = measures(raw, idx)
    found |= {f"common_{k}": v for k, v in measures(raw, idx, True).items()}
    for k, v in found.items():
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m[k], m[f"{k}_low"], m[f"{k}_high"] = float(v[0]), float(low), float(high)
    each = measures(raw, np.arange(n)[:, None], True)
    for start, lives in (("lived", slice(0, 4)), ("quiet", slice(4, 6))):
        for k in TWINS:
            wire = raw[f"wire_{k}"][:, :, lives].mean((0, 1, 2)).tolist()
            m |= {f"{x}_{k}_{start}": v for x, v in zip(("in", "out", "rate"), wire, strict=True)}
        m[f"field_rate_{start}"] = float(raw["meta"][:, :, lives, 0].mean())
        m[f"field_peak_{start}"] = float(raw["meta"][:, :, lives, 1].max())
        m[f"answer_{start}"] = float(raw["cut_elder"][:, :, lives, :2].mean())
    for k in ("first_elder", "later_young", "first_elder_minus_young", "later_young_minus_elder"):
        m[f"wirings_{k}"] = float((each[k] > 0).sum())
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    return [{k: round(float(v[t]), 6) for k, v in each.items()} for t in range(n)], m


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(2401, 2449)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(81_000, 81_004)))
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
        "command": "python research/spark-differentiation/code/exp11.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)), "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
