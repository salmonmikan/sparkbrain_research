"""spark-differentiation, experiment 10: a rule in place of the guard set by hand.

    python code/exp10.py --out results/exp10        (from research/spark-differentiation)

Fields, lives, twins and the reading per side are those of experiments 7 to 9. The one new thing
is a small rule: for ``MINUTES`` after its birth every connection of a newborn Spark, into it and
out of it, is ``FIRM`` times as hard to cut back as its use has earned; then it is a connection
like any other. It holds for all who are born, elder and young. Five fields:

  both    no rule (experiment 5)
  kept    no rule; what goes out of the young is guarded by hand, for good (experiments 7 to 9)
  rule    the rule
  late    the rule, but only from the birth of the young on (for reference)
  nobody  the rule, but no young are born: what do the young cost the old Sparks?

Plan and lines: ../notes/exp10_plan_20261230.md.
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
from exp4 import cross  # noqa: E402
from exp5 import born, members, wiring, without  # noqa: E402
from exp6 import guard, strength  # noqa: E402
from exp7 import AFTER, SIGN  # noqa: E402
from exp8 import loss  # noqa: E402
from exp9 import COUNTS, SMALL, TWINS, sides  # noqa: E402
from field import Field  # noqa: E402
from lab import LAB_SEEDS, ROLES, SECOND_LAB, roles  # noqa: E402
from run import ARMS, EVERY_MS, ROOT, SETTLE_MS, shown  # noqa: E402

N = len(ROLES)
MINUTES, FIRM = 2.0, 100.0  # the rule
TRUNK = {"plain": ("both", "kept", "late"), "ruled": ("rule", "nobody")}  # the first 2 minutes
FIELDS = tuple(f for v in TRUNK.values() for f in v)
WITH_YOUNG = FIELDS[:-1]
MARKED = ("rule", "nobody")  # all four lives are lived, and the old Sparks' roles are read
SWAPPED = (1, 2)  # of the lives LL, LR, RL, RR those in which the sides were swapped
Raw = dict[str, np.ndarray]


def firm(f: Field, until: np.ndarray, units: np.ndarray, minutes: float, by: float) -> None:
    """The rule at a birth: ``until`` is kept by the caller, one time per connection."""
    until[np.isin(f.net.src, units) | np.isin(f.net.dst, units)] = f.t + minutes * 60_000
    f.young(until, by)


def one_seed(job: tuple[int, int, float, float]) -> Raw:
    """All lives of one wiring under one draw of noise. Arrays begin with the life: L, R for
    ``start``, LL, LR, RL, RR for ``MARKED`` fields, LR, RL for the others."""
    topology, seed, minutes, by = job
    w, blocks = wiring(topology), 1 + max(AFTER) // 2
    g = members(w)
    lives = {x: events(2, x, seed, blocks) for x in PLACE}
    got: dict[str, list[Any]] = {}

    def note(name: str, value: Any) -> None:
        got.setdefault(name, []).append(value)

    def mark(tag: str, f: Field, young: bool) -> None:
        s = f.state() if young else without(f.state(), g["young"])
        note(f"roles_{tag}", [roles(w, s, g["old"], x)[:, :N] for x in (LAB_SEEDS, SECOND_LAB)])

    for trunk_name, fields in TRUNK.items():
        for a in PLACE:
            trunk = Field(w, seed, SETTLE_MS + blocks * BLOCK * EVERY_MS, ARMS["both"])
            trunk.mute(np.concatenate([g["elder"], g["young"]]))
            trunk.run(SETTLE_MS)
            born(trunk, g["elder"], g["young"])
            until = np.zeros(trunk.m)
            if trunk_name == "ruled":
                firm(trunk, until, g["elder"], minutes, by)
            for place in lives[a][:BLOCK]:
                trunk.poke(place)
                trunk.run(EVERY_MS)
            if trunk_name == "ruled":
                mark("start", trunk, False)
            for field in fields:
                for b in PLACE:
                    if field not in MARKED and a == b:
                        continue
                    f, count, peak = trunk.clone(), np.zeros(w.n), 0.0
                    if field != "nobody":
                        born(f, g["young"], [])
                    if field == "kept":
                        f.use(guard(w, f.use(), g))
                    if field in ("rule", "late"):
                        firm(f, until.copy(), g["young"], minutes, by)
                    for place in lives[b][BLOCK : blocks * BLOCK]:
                        f.poke(place)
                        count += f.run(EVERY_MS)
                        peak = max(peak, float(f.trace[-50:].sum() / w.n / 5.0))
                    s, ms = f.state(), (blocks - 1) * BLOCK * EVERY_MS
                    young = field != "nobody"
                    if not young:
                        s = without(s, g["young"])
                    for k in TWINS if young else TWINS[:1]:
                        for c, v in zip(COUNTS, loss(w, s, g[k], g["old"]), strict=True):
                            note(f"cut_{c}{k}_{field}", v)
                        note(f"wire_{k}_{field}", [*strength(w, s, g[k]),
                                                   count[g[k]].mean() / ms * 1000])  # fmt: skip
                    if field in MARKED:
                        mark(field, f, young)
                    note(f"meta_{field}", [count.sum() / w.n / ms * 1000, peak])
    return {k: np.array(v, dtype=np.float32) for k, v in got.items()}


# --- numbers -------------------------------------------------------------------------------


def of_sides(raw: Raw, idx: np.ndarray) -> dict[str, np.ndarray]:
    """Experiment 9's shares: the part of a side's own answer that is lost without a group."""
    out: dict[str, np.ndarray] = {}
    for f in WITH_YOUNG:
        for c in COUNTS:
            tag = f"{c}{f}"
            for k in TWINS:
                x = raw[f"cut_{c}{k}_{f}"]
                x = x if x.shape[2] == 2 else x[:, :, SWAPPED]
                v = {n: y[idx].mean(1) for n, y in sides(x).items()}
                for n in ("first", "second"):
                    out[f"lost_{n}_{k}_{tag}"] = v[f"lost_{n}"] / v[f"whole_{n}"]
            out[f"elder_minus_young_first_{tag}"] = (
                out[f"lost_first_elder_{tag}"] - out[f"lost_first_young_{tag}"])  # fmt: skip
            out[f"young_minus_elder_second_{tag}"] = (
                out[f"lost_second_young_{tag}"] - out[f"lost_second_elder_{tag}"])  # fmt: skip
    for x in ("lost_second_young", "elder_minus_young_first", "young_minus_elder_second"):
        for c in COUNTS:
            for other in ("both", "kept", "late"):
                out[f"{x}_{c}rule_minus_{other}"] = out[f"{x}_{c}rule"] - out[f"{x}_{c}{other}"]
    return out


def of_marks(raw: Raw) -> dict[str, np.ndarray]:
    """Per wiring, the sums from which ``cost`` makes ratios (as in experiment 7): how much of the
    old Sparks' difference between a first experience left and right is there 10 minutes later,
    read across lives with other noise; and how far the answer leans to the first side."""
    p: dict[str, list[Any]] = {}
    for t in range(len(raw["roles_start"])):
        start = raw["roles_start"][t].mean(2)  # seeds x lives x units x roles
        unit = np.maximum(start.std(2).mean((0, 1)), 1e-6)
        m = (start[:, 0] - start[:, 1]) / unit
        p.setdefault("start", []).append(cross(m, m))
        for f in MARKED:
            x = np.moveaxis(raw[f"roles_{f}"][t].mean(2) / unit, 1, -1) @ SIGN["first"] / 2
            p.setdefault(f"mark_{f}", []).append((cross(m, x) + cross(x, m)) / 2)
    out = {k: np.array(v) for k, v in p.items()}
    for f in MARKED:
        c = raw[f"cut_elder_{f}"].mean(1)[..., :2]  # wirings x lives x (left, right)
        out[f"lean_{f}"] = (c[..., 0] - c[..., 1]) @ SIGN["first"] / 4
        out[f"whole_{f}"] = c.mean((1, 2))
    return out


def cost(p: dict[str, np.ndarray], idx: np.ndarray) -> dict[str, np.ndarray]:
    """What is left with the young born, over what is left where nobody is born, minus 1."""
    out, weight = {}, 1 / np.maximum(p["start"].mean(0), 1e-3)
    for f in MARKED:
        out[f"mark_{f}"] = p[f"mark_{f}"][idx].mean(1) @ weight / (p["start"][idx].mean(1) @ weight)
        out[f"bias_{f}"] = p[f"lean_{f}"][idx].mean(1) / p[f"whole_{f}"][idx].mean(1)
        out[f"answer_{f}"] = p[f"whole_{f}"][idx].mean(1)
    for x in ("mark", "bias", "answer"):
        out[f"{x}_change"] = out[f"{x}_rule"] / out[f"{x}_nobody"] - 1
    return out


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    out: dict[str, bool] = {}
    for f in WITH_YOUNG:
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
    out["R_young_carry_more_of_the_second_side_with_the_rule"] = (
        m["lost_second_young_rule_minus_both_low"] > 0)  # fmt: skip
    for x, name in (("mark", "K1"), ("bias", "K2")):
        out[f"{name}_{x}_of_the_first_falls"] = m[f"{x}_change_high"] < 0
        out[f"{name}n_{x}_falls_by_less_than_a_quarter"] = m[f"{x}_change_low"] > -0.25
    return out


def numbers(raw: Raw) -> tuple[list[dict[str, float]], dict[str, float]]:
    n = len(raw["cut_elder_rule"])
    idx = np.random.default_rng(10).integers(0, n, (4000, n))
    idx = np.concatenate([np.arange(n)[None], idx])
    m: dict[str, float] = {}
    for k, v in (of_sides(raw, idx) | cost(of_marks(raw), idx)).items():
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m[k], m[f"{k}_low"], m[f"{k}_high"] = float(v[0]), float(low), float(high)
    each = of_sides(raw, np.arange(n)[:, None])
    for f in FIELDS:
        for k in TWINS if f in WITH_YOUNG else TWINS[:1]:
            wire = raw[f"wire_{k}_{f}"].mean((0, 1, 2)).tolist()
            m |= {f"{x}_{k}_{f}": v for x, v in zip(("in", "out", "rate"), wire, strict=True)}
        m[f"field_rate_{f}"] = float(raw[f"meta_{f}"][..., 0].mean())
        m[f"field_peak_{f}"] = float(raw[f"meta_{f}"][..., 1].max())
    for f in WITH_YOUNG:
        a, b = (each[f"{x}_{f}"] > 0 for x in
                ("elder_minus_young_first", "young_minus_elder_second"))  # fmt: skip
        m[f"wirings_first_{f}"], m[f"wirings_second_{f}"] = float(a.sum()), float(b.sum())
        m[f"wirings_both_{f}"] = float((a & b).sum())
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    return [{k: round(float(v[t]), 6) for k, v in each.items()} for t in range(n)], m


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(2301, 2349)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(80_000, 80_004)))
    ap.add_argument("--minutes", type=float, default=MINUTES)
    ap.add_argument("--firm", type=float, default=FIRM)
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
        jobs = [(t, s, args.minutes, args.firm) for t in args.wirings for s in args.seeds]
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
        "command": "python research/spark-differentiation/code/exp10.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)), "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
