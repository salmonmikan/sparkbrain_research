"""spark-differentiation, experiment 7: the elder stay, only the young's links are guarded.

    python code/exp7.py --out results/exp7        (from research/spark-differentiation)

The fields, lives and twins are those of experiments 5 and 6: eight elder Sparks live through the
first 2 minutes; when left and right are swapped eight young ones with the same connections are
born beside them. Three fields go on from the same trunk:

  none   nobody is born
  both   the young are born (experiment 5)
  kept   as ``both``, and what goes out of the young starts with the resistance to being cut back
         that the other inputs of the same target have on average (else it starts at 0)

Does the field then lean on the elder for the first experience and on the young for the second?
And what does the guard cost: is less left of the first experience? Plan and lines:
../notes/exp7_plan_20261229.md.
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

from exp2 import PLACE, loss  # noqa: E402
from exp3 import BLOCK, events  # noqa: E402
from exp4 import cross  # noqa: E402
from exp5 import born, members, wiring, without  # noqa: E402
from exp6 import guard, strength  # noqa: E402
from field import Field, State  # noqa: E402
from lab import LAB_SEEDS, ROLES, SECOND_LAB, roles  # noqa: E402
from run import ARMS, EVERY_MS, ROOT, SETTLE_MS, shown  # noqa: E402

N = len(ROLES)
AFTER = (10,)  # minutes of the second experience
FIELDS = ("none", "both", "kept")
YOUNG = FIELDS[1:]  # the fields in which young ones are born
CASES = tuple(f"after_{m}" for m in AFTER)
SIGN = {"first": np.array([1, 1, -1, -1]), "second": np.array([1, -1, 1, -1])}  # per life
Raw = dict[str, np.ndarray]


def swap(f: Field, field: str, g: dict[str, np.ndarray]) -> None:
    """The moment between the two experiences."""
    if field == "none":
        return
    born(f, g["young"], [])
    if field == "kept":
        f.use(guard(f.net, f.use(), g))


def groups(field: str) -> tuple[str, ...]:
    return ("old", "elder") if field == "none" else ("old", "elder", "young")


def one_seed(job: tuple[int, int]) -> Raw:
    """All lives of one wiring that share one draw of noise. Every array begins with the life:
    L, R for ``start``, else LL, LR, RL, RR."""
    topology, seed = job
    w, blocks = wiring(topology), 1 + max(AFTER) // 2
    g = members(w)
    twins = np.concatenate([g["elder"], g["young"]])
    away = {"old": [], "elder": g["young"], "young": g["elder"]}
    lives = {x: events(2, x, seed, blocks) for x in PLACE}
    got: dict[str, list[Any]] = {}

    def note(name: str, value: Any) -> None:
        got.setdefault(name, []).append(value)

    def cut(name: str, s: State, units: np.ndarray) -> None:
        note(f"cut_{name}", loss(w, s, tuple(map(int, units))))

    def look(tag: str, f: Field, there: tuple[str, ...], count: np.ndarray, ms: int,
             peak: float) -> None:  # fmt: skip
        s, use = f.state(), f.use()
        if "young" not in there:
            s = without(s, g["young"])
        for k in there:
            alone = without(s, away[k])  # a twin is read with its other half away
            note(f"roles_{k}_{tag}",
                 [roles(w, alone, g[k], x)[:, :N] for x in (LAB_SEEDS, SECOND_LAB)])  # fmt: skip
            if k != "old":
                out = np.isin(w.src, g[k])
                note(f"wire_{k}_{tag}", [*strength(w, s, g[k]), count[g[k]].mean() / ms * 1000,
                                         use[out].mean()])  # fmt: skip
                cut(f"{k}_{tag}", s, g[k])  # with its other half there
                if "young" in there:
                    cut(f"{k}_alone_{tag}", alone, g[k])
        cut(f"twins_{tag}", s, twins)
        note(f"meta_{tag}", [count.sum() / w.n / ms * 1000, peak])

    for a in PLACE:
        trunk = Field(w, seed, SETTLE_MS + blocks * BLOCK * EVERY_MS, ARMS["both"])
        trunk.mute(twins)
        trunk.run(SETTLE_MS)
        born(trunk, g["elder"], g["young"])
        count, peak = np.zeros(w.n), 0.0
        for place in lives[a][:BLOCK]:
            trunk.poke(place)
            count += trunk.run(EVERY_MS)
            peak = max(peak, float(trunk.trace[-50:].sum() / w.n / 5.0))
        look("start", trunk, groups("none"), count, BLOCK * EVERY_MS, peak)
        for b in PLACE:
            for field in FIELDS:
                f, count, peak = trunk.clone(), np.zeros(w.n), 0.0
                swap(f, field, g)
                for k in range(1, (blocks - 1) * BLOCK + 1):
                    f.poke(lives[b][BLOCK + k - 1])
                    count += f.run(EVERY_MS)
                    peak = max(peak, float(f.trace[-50:].sum() / w.n / 5.0))
                    if k % BLOCK == 0 and (m := 2 * k // BLOCK) in AFTER:
                        look(f"{field}_after_{m}", f, groups(field), count, k * EVERY_MS, peak)
    return {k: np.array(v, dtype=np.float32) for k, v in got.items()}


# --- numbers -------------------------------------------------------------------------------


def parts(raw: Raw, t: int) -> dict[str, np.ndarray]:
    """The sums of one wiring, from which ``ratios`` makes ratios over all wirings (experiment 5).
    Marks of old Sparks are held against the old Sparks' mark after the first 2 minutes, those of
    elder and young against that of the elder."""
    unit = np.maximum(raw["roles_old_start"][t].mean(2).std(2).mean((0, 1)), 1e-6)
    p, mark = {}, {}
    for k in ("old", "elder"):
        x = raw[f"roles_{k}_start"][t].mean(2) / unit  # seeds x lives x units x roles
        mark[k] = x[:, 0] - x[:, 1]
        p[f"start_{k}"] = cross(mark[k], mark[k])
    for case in CASES:
        for field in FIELDS:
            for k in groups(field):
                x = np.moveaxis(raw[f"roles_{k}_{field}_{case}"][t].mean(2) / unit, 1, -1)
                at = mark["old" if k == "old" else "elder"]
                for name, sign in SIGN.items():
                    v = x @ sign / 2
                    p[f"start_in_{name}_{k}_{field}_{case}"] = (cross(at, v) + cross(v, at)) / 2
    return p


def plain(raw: Raw, t: int) -> dict[str, float]:
    """Means of one wiring. What the others' answer to a place loses in 50 ms without a group:
    ``lost``; ``first``: more of it in lives whose first experience was on the side of that place,
    the second one balanced; ``second``: the other way round. ``answer``: of the old Sparks, and
    ``bias``: how much more of it goes to the side of the first (second) experience."""
    m: dict[str, float] = {}

    def sides(name: str, x: np.ndarray) -> None:
        side = x[:, 0] - x[:, 1]  # lives x (left, right)
        for k, s in SIGN.items():
            m[f"{name[0]}_{k}_{name[1]}"] = float(side @ s) / 4

    for k in raw:
        if not k.startswith("cut_") or k.endswith("_start"):
            continue
        tag, c = k[4:], raw[k][t].mean(0)  # lives x numbers
        lost = c[:, :2] - c[:, 2:4]
        m[f"whole_{tag}"], m[f"lost_{tag}"] = float(c[:, :2].mean()), float(lost.mean())
        sides(("lost", tag), lost)
        if tag.startswith("twins_"):
            sides(("bias", tag[6:]), c[:, :2])
    for k in raw:
        if k.startswith("wire_"):
            v = raw[k][t].mean((0, 1)).tolist()
            m |= {f"{x}_{k[5:]}": y for x, y in zip(("in", "out", "rate", "use"), v, strict=True)}
    return m


def ratios(p: dict[str, np.ndarray], c: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Mean over wirings / mean over wirings, as in experiments 4 to 6."""
    c = {k: v.mean(1) for k, v in c.items()}
    out = {k: v for k, v in c.items() if k.startswith(("in_", "out_", "rate_", "use_"))}
    for k, v in p.items():
        if k.startswith("start_in_"):
            start = p["start_old" if "_old_" in k else "start_elder"]
            weight = 1 / np.maximum(start[0].mean(0), 1e-3)
            out[f"mark{k[5:]}"] = (v.mean(1) * weight).sum(-1) / (start.mean(1) * weight).sum(-1)
    for k in [k[6:] for k in c if k.startswith("whole_")]:
        out[f"lost_{k}"] = c[f"lost_{k}"] / c[f"whole_{k}"]
        for x in SIGN:
            out[f"leans_{x}_{k}"] = c[f"lost_{x}_{k}"] / c[f"whole_{k}"]
        out[f"turn_{k}"] = out[f"leans_first_{k}"] - out[f"leans_second_{k}"]
    for case in CASES:
        for g in FIELDS:
            whole = c[f"whole_twins_{g}_{case}"]
            out[f"answer_{g}_{case}"] = whole / c[f"whole_twins_none_{case}"]
            for x in SIGN:
                out[f"bias_{x}_{g}_{case}"] = c[f"bias_{x}_{g}_{case}"] / whole
        for g in YOUNG:
            tag = f"{g}_{case}"
            out[f"split_{tag}"] = out[f"turn_elder_{tag}"] - out[f"turn_young_{tag}"]
            out[f"split_alone_{tag}"] = (out[f"turn_elder_alone_{tag}"]
                                         - out[f"turn_young_alone_{tag}"])  # fmt: skip
            out[f"young_minus_elder_second_{tag}"] = (
                out[f"leans_second_young_{tag}"] - out[f"leans_second_elder_{tag}"])  # fmt: skip
        for x in ("split", "lost_young", "leans_first_elder", "lost_elder", "out_young",
                  "out_elder", "mark_in_first_elder", "mark_in_first_old", "bias_first",
                  "mark_in_second_old", "bias_second", "answer"):  # fmt: skip
            a = out[f"{x}_kept_{case}"]
            out[f"{x}_kept_minus_both_{case}"] = a - out[f"{x}_both_{case}"]
            if f"{x}_none_{case}" in out:
                out[f"{x}_kept_minus_none_{case}"] = a - out[f"{x}_none_{case}"]
    return out


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    out: dict[str, bool] = {}
    for c in CASES:
        k = f"kept_{c}"
        out[f"S1_{c}_field_uses_the_young_beside_the_elder"] = m[f"lost_young_{k}_low"] > 0
        out[f"S1a_{c}_field_uses_the_young_once_the_elder_are_silent"] = (
            m[f"lost_young_alone_{k}_low"] > 0)  # fmt: skip
        out[f"S2_{c}_elder_more_for_the_first"] = m[f"turn_elder_{k}_low"] > 0
        out[f"S3_{c}_young_more_for_the_second"] = m[f"turn_young_{k}_high"] < 0
        out[f"S3n_{c}_that_lean_is_less_than_half_of_the_elders"] = (
            m[f"turn_young_{k}_low"] > -m[f"turn_elder_{k}"] / 2)  # fmt: skip
        out[f"S4_{c}_second_more_by_the_young_than_by_the_elder"] = (
            m[f"young_minus_elder_second_{k}_low"] > 0)  # fmt: skip
        out[f"S5_{c}_more_divided_than_without_the_guard"] = (
            m[f"split_kept_minus_both_{c}_low"] > 0)  # fmt: skip
        for x, name in (("mark_in_first_old", "K1"), ("bias_first", "K2"),
                        ("mark_in_first_elder", "K3"), ("leans_first_elder", "K4")):  # fmt: skip
            low, high = (m[f"{x}_kept_minus_none_{c}_{e}"] for e in ("low", "high"))
            out[f"{name}_{c}_{x}_falls"] = high < 0
            out[f"{name}n_{c}_{x}_falls_by_less_than_a_quarter"] = low > -m[f"{x}_none_{c}"] / 4
    return out


def draws(raw: Raw) -> tuple[list[Any], list[Any], dict[str, np.ndarray]]:
    """Per wiring the sums and means; then every ratio for all wirings and 4000 redraws."""
    n = len(raw["roles_old_start"])
    a, b = [parts(raw, t) for t in range(n)], [plain(raw, t) for t in range(n)]
    idx = np.random.default_rng(7).integers(0, n, (4000, n))
    idx = np.concatenate([np.arange(n)[None], idx])
    return a, b, ratios(*({k: np.array([v[k] for v in x])[idx] for k in x[0]} for x in (a, b)))


def numbers(raw: Raw) -> tuple[Any, dict[str, float]]:
    a, b, r = draws(raw)
    m: dict[str, float] = {}
    for k, v in r.items():
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m[k], m[f"{k}_low"], m[f"{k}_high"] = float(v[0]), float(low), float(high)
    for k, v in raw.items():
        if k.startswith("meta_"):
            m[f"field_rate_{k[5:]}"] = float(v[..., 0].mean())
            m[f"field_peak_{k[5:]}"] = float(v[..., 1].max())
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    return [{k: v.round(6).tolist() for k, v in x.items()} | y
            for x, y in zip(a, b, strict=True)], m  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(2001, 2025)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(77_000, 77_008)))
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
        "command": "python research/spark-differentiation/code/exp7.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)), "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
