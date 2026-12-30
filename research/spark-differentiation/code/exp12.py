"""spark-differentiation, experiment 12: a third generation.

    python code/exp12.py --out results/exp12        (from research/spark-differentiation)

Experiments 9 to 11 had two generations, each beside its own experience. Here life has three
parts, 2, 10 and 10 minutes, each mostly left or mostly right (all eight orders), and eight Sparks
with the same connections are born at the start of each part, under the rule of experiment 10.
Does each generation stay with the part it was born into, and what is left of the first two when
a third has come? ``two`` is the same life without the third generation: it tells what the third
costs from what ten more minutes cost.

``share`` is the part of the answer to a place that is lost without a group, ``tilt`` the share of
the left place minus that of the right; the effect of a part on a group is half of what turning
that part round, the others held, does to the group's tilt.
Plan and lines: ../notes/exp12_plan_20261231.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from functools import lru_cache
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import exp5  # noqa: E402
from exp2 import PLACE  # noqa: E402
from exp3 import BLOCK, events  # noqa: E402
from exp5 import born, without  # noqa: E402
from exp6 import strength  # noqa: E402
from exp8 import loss  # noqa: E402
from exp9 import COUNTS  # noqa: E402
from exp10 import FIRM, MINUTES, firm  # noqa: E402
from field import Field, Net, Newborns, State, net  # noqa: E402
from run import ARMS, EVERY_MS, ROOT, SETTLE_MS, shown  # noqa: E402

PARTS = (1, 5, 5)  # blocks of 2 minutes
GENERATIONS = ("elder", "young", "third")
BEFORE = tuple(a + b for a in PLACE for b in PLACE)
LIVES = tuple(ab + c for ab in BEFORE for c in PLACE)
#         looked at after the second part, after the third, after the third without a third birth
LOOKS = {"mid": (BEFORE, 2), "three": (LIVES, 3), "two": (LIVES, 2)}
Raw = dict[str, np.ndarray]


@lru_cache(maxsize=4)
def wiring(topology: int) -> tuple[Net, dict[str, np.ndarray]]:
    """The grid and pairs of experiment 5 with every kind laid twice, so that there are four
    Sparks with the same connections: one of each generation and one that is never born."""
    w = exp5.wiring(topology)
    kinds = [w.n_grid + 2 * k for k in range(exp5.PAIRS)]
    src = tuple(tuple(map(int, w.src[w.dst == u])) for u in kinds)
    dst = tuple(tuple(map(int, w.dst[w.src == u])) for u in kinds)
    into, out = float(w.w[w.dst == kinds[0]][0]), float(w.w[w.src == kinds[0]][0])
    w = net(topology, 3.0, Newborns(src + src, dst + dst, into, out))
    of = np.arange(w.n_grid, w.n).reshape(2, exp5.PAIRS, 2)
    return w, {"old": np.setdiff1d(np.arange(w.n_grid), w.receptors), "elder": of[0, :, 0],
               "young": of[0, :, 1], "third": of[1, :, 0], "never": of[1, :, 1]}  # fmt: skip


def there(s: State, g: dict[str, np.ndarray], generations: tuple[str, ...]) -> State:
    """The state to look at: a state holds no word of who is not born yet, so in the lab those
    who are not among ``generations`` have to be kept silent again."""
    absent = [g[k] for k in (*GENERATIONS, "never") if k not in generations]
    return without(s, np.concatenate(absent))


def one_seed(job: tuple[int, int]) -> Raw:
    """All lives of one wiring under one draw of noise."""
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

    def look(name: str, f: Field, meta: list[float]) -> None:
        s = there(f.state(), g, GENERATIONS[: LOOKS[name][1]])
        for k in GENERATIONS[: LOOKS[name][1]]:
            for c, v in zip(COUNTS, loss(w, s, g[k], g["old"]), strict=True):
                got.setdefault(f"cut_{c}{k}_{name}", []).append(v)
            got.setdefault(f"wire_{k}_{name}", []).append(strength(w, s, g[k]))
        got.setdefault(f"meta_{name}", []).append(meta)

    for a in PLACE:
        trunk = Field(w, seed, SETTLE_MS + total * BLOCK * EVERY_MS, ARMS["both"])
        away = [g[k] for k in ("elder", "young", "third", "never")]
        trunk.mute(np.concatenate(away))
        trunk.run(SETTLE_MS)
        born(trunk, g["elder"], np.concatenate(away[1:]))
        until = np.zeros(trunk.m)
        firm(trunk, until, g["elder"], MINUTES, FIRM)
        live(trunk, 0, a)
        for b in PLACE:
            f, until_b = trunk.clone(), until.copy()
            born(f, g["young"], np.concatenate(away[2:]))
            firm(f, until_b, g["young"], MINUTES, FIRM)
            look("mid", f, live(f, 1, b))
            for c in PLACE:
                for name in ("three", "two"):
                    end, until_c = f.clone(), until_b.copy()
                    if name == "three":
                        born(end, g["third"], away[3])
                        firm(end, until_c, g["third"], MINUTES, FIRM)
                    look(name, end, live(end, 2, c))
    return {k: np.array(v, dtype=np.float32) for k, v in got.items()}


# --- numbers -------------------------------------------------------------------------------


def measures(raw: Raw, idx: np.ndarray, common: bool = False) -> dict[str, np.ndarray]:
    """``part{p}_{count}{group}_{look}``: the effect of a part of life on a group. ``common``
    divides by the mean answer of all lives, which is never near 0 in one wiring."""
    out: dict[str, np.ndarray] = {}
    for look, (lives, groups) in LOOKS.items():
        for c in COUNTS:
            for k in GENERATIONS[:groups]:
                x = raw[f"cut_{c}{k}_{look}"].mean(1)[idx].mean(1)
                whole = x[..., :2].mean((1, 2), keepdims=True) if common else x[..., :2]
                share = (x[..., :2] - x[..., 2:]) / whole
                tilt = share[..., 0] - share[..., 1]
                for p in range(len(lives[0])):
                    sign = np.array([1 if life[p] == "L" else -1 for life in lives])
                    out[f"part{p + 1}_{c}{k}_{look}"] = (tilt * sign).mean(1)
                out[f"whole_{c}{k}_{look}"] = share.mean((1, 2))
    for c in COUNTS:
        for p, own in enumerate(GENERATIONS, 1):
            for other in GENERATIONS:
                if other != own:
                    mine, theirs = out[f"part{p}_{c}{own}_three"], out[f"part{p}_{c}{other}_three"]
                    out[f"part{p}_{c}{own}_minus_{other}"] = mine - theirs
        used = f"whole_{c}"
        out[f"{used}third_minus_young"] = out[f"{used}third_three"] - out[f"{used}young_three"]
        for p, k in ((1, "elder"), (2, "young")):
            name = f"part{p}_{c}{k}"
            out[f"{name}_three_minus_mid"] = out[f"{name}_three"] - out[f"{name}_mid"]
            out[f"{name}_three_minus_two"] = out[f"{name}_three"] - out[f"{name}_two"]
            out[f"{name}_two_minus_mid"] = out[f"{name}_two"] - out[f"{name}_mid"]
    return out


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    out: dict[str, bool] = {}
    for c in COUNTS:
        for p, own in enumerate(GENERATIONS, 1):
            out[f"G{p}_{c}{own}_stay_with_their_part"] = m[f"part{p}_{c}{own}_three_low"] > 0
            for other in GENERATIONS:
                if other != own:
                    k = f"part{p}_{c}{own}_minus_{other}"
                    out[f"D{p}_{c}{own}_more_than_{other}"] = m[f"{k}_low"] > 0
        out[f"U_{c}the_third_is_used"] = m[f"whole_{c}third_three_low"] > 0
        out[f"N_{c}but_less_than_the_young"] = m[f"whole_{c}third_minus_young_high"] < 0
        for p, k in ((1, "elder"), (2, "young")):
            name = f"part{p}_{c}{k}_three_minus_two"
            out[f"C{p}_{c}the_third_takes_from_the_{k}"] = m[f"{name}_high"] < 0
    return out


def numbers(raw: Raw) -> tuple[list[dict[str, float]], dict[str, float]]:
    n = len(raw["cut_elder_mid"])
    idx = np.random.default_rng(12).integers(0, n, (4000, n))
    idx = np.concatenate([np.arange(n)[None], idx])
    m: dict[str, float] = {}
    found = measures(raw, idx)
    found |= {f"common_{k}": v for k, v in measures(raw, idx, True).items()}
    for k, v in found.items():
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m[k], m[f"{k}_low"], m[f"{k}_high"] = float(v[0]), float(low), float(high)
    each = measures(raw, np.arange(n)[:, None], True)
    for look, (_, groups) in LOOKS.items():
        for k in GENERATIONS[:groups]:
            wire = raw[f"wire_{k}_{look}"].mean((0, 1, 2)).tolist()
            m |= {f"{x}_{k}_{look}": v for x, v in zip(("in", "out"), wire, strict=True)}
        m[f"field_rate_{look}"] = float(raw[f"meta_{look}"][..., 0].mean())
        m[f"field_peak_{look}"] = float(raw[f"meta_{look}"][..., 1].max())
        m[f"answer_{look}"] = float(raw[f"cut_elder_{look}"][..., :2].mean())
    for p, k in enumerate(GENERATIONS, 1):
        m[f"wirings_part{p}_{k}"] = float((each[f"part{p}_{k}_three"] > 0).sum())
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    return [{k: round(float(v[t]), 6) for k, v in each.items()} for t in range(n)], m


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(2501, 2549)))
    ap.add_argument("--seeds", type=int, nargs="+", default=[82_000, 82_001])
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
        "command": "python research/spark-differentiation/code/exp12.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)), "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
