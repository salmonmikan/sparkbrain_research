"""spark-differentiation, experiment 5: Sparks are born at the moment the experience is swapped.

    python code/exp5.py --out results/exp5        (from research/spark-differentiation)

The lives are those of experiment 4 (2 minutes in world L or R, then 10 in L or R), in a field
that also holds eight pairs of twins: same inputs, same outputs, same weights at birth, no role
given. The ``elder`` of each pair is born when the first experience starts, the ``young`` one when
the second starts. So one pair of equals differs only in which experience came first *for it*. In
half of the fields (``none``) the young ones are never born: what do the old Sparks do then?
Plan and lines: ../notes/exp5_plan_20261229.md.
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

from exp2 import PLACE, loss  # noqa: E402
from exp3 import BLOCK, events, save  # noqa: E402
from exp4 import cross  # noqa: E402
from field import Field, Net, Newborns, State, net  # noqa: E402
from lab import LAB_SEEDS, ROLES, SECOND_LAB, inner, roles  # noqa: E402
from run import ARMS, EVERY_MS, ROOT, SETTLE_MS, shown  # noqa: E402

N, PAIRS = len(ROLES), 8
AFTER = (2, 10)  # minutes of the second experience
CASES = ("start", *(f"after_{m}" for m in AFTER))
# old = the Sparks of the grid; _none = in the field where no young ones are born
GROUPS = ("old", "old_none", "elder", "elder_none", "young")
NEVER = 1e9  # a threshold that is never reached: the unit is not there


@lru_cache(maxsize=4)
def wiring(topology: int) -> Net:
    """The grid and the pairs, drawn like the newborns of experiment 1: twelve inputs from the
    half next to the receptors, six outputs, the input total of a middling unit."""
    w = net(topology)
    rng = np.random.default_rng([topology, 5])
    pool = np.array([u for u in range(16, 80) if w.excit[u]])
    src, dst = [], []
    for _ in range(PAIRS):
        s = rng.choice(pool, 12, replace=False)
        src.append(tuple(map(int, s)))
        free = np.setdiff1d(np.arange(16, w.n), s)
        dst.append(tuple(map(int, rng.choice(free, 6, replace=False))))
    total = np.median([w.w[w.in_idx[w.in_ptr[u] : w.in_ptr[u + 1]]].sum() for u in inner(w)])
    return net(topology, 3.0, Newborns(tuple(src), tuple(dst), float(total / 12), 0.66))


def members(w: Net) -> dict[str, np.ndarray]:
    return {"old": np.setdiff1d(np.arange(w.n_grid), w.receptors),
            "elder": np.arange(w.n_grid, w.n, 2), "young": np.arange(w.n_grid + 1, w.n, 2)}


def born(f: Field, units: np.ndarray, absent: Any) -> None:
    """From now on ``units`` are there, with the connections and the threshold of a newborn."""
    s, w = f.state(), f.net
    new = np.isin(w.src, units) | np.isin(w.dst, units)
    s.w[new], s.base[units], s.tau[units] = w.w[new], w.base[units], 18.0
    f.load(s)
    f.mute(absent)


def without(s: State, units: np.ndarray) -> State:
    base = s.base.copy()
    base[units] = NEVER
    return State(s.w, base, s.tau)


def read(w: Net, s: State, young: bool) -> dict[str, np.ndarray]:
    """Groups -> 2 labs x units x roles. A twin is always read with its other half away, so that
    elder and young are read in the same surroundings."""
    g = members(w)
    out: dict[str, list[np.ndarray]] = {k: [] for k in g}
    for seeds in (LAB_SEEDS, SECOND_LAB):
        alone = without(s, g["young"])
        if young:
            out["old"].append(roles(w, s, g["old"], seeds)[:, :N])
            out["elder"].append(roles(w, alone, g["elder"], seeds)[:, :N])
            out["young"].append(roles(w, without(s, g["elder"]), g["young"], seeds)[:, :N])
        else:
            v = roles(w, alone, np.concatenate([g["old"], g["elder"]]), seeds)[:, :N]
            out["old"].append(v[: len(g["old"])])
            out["elder"].append(v[len(g["old"]) :])
    return {k: np.array(v) for k, v in out.items() if v}


def one_seed(job: tuple[int, int]) -> dict[Any, dict[str, Any]]:
    """All lives of one wiring that share one draw of noise. Keys: case, wiring, seed, life, group;
    ``first`` and ``second`` are the two labs."""
    topology, seed = job
    w, got, blocks = wiring(topology), {}, 1 + max(AFTER) // 2
    g = members(w)
    lives = {x: events(2, x, seed, blocks) for x in PLACE}

    def look(case: str, life: str, f: Field, young: bool, meta: list[float]) -> None:
        s = f.state()
        tail = "" if young or case == "start" else "_none"
        for k, v in read(w, s, young).items():
            got[case, topology, seed, life, k + tail] = {
                "first": v[0], "second": v[1], "meta": meta, "late": np.zeros(0)}  # fmt: skip
        if young:
            for k in ("elder", "young"):
                got[case, topology, seed, life, k]["cut"] = loss(w, s, tuple(map(int, g[k])))

    for a in PLACE:
        trunk = Field(w, seed, SETTLE_MS + blocks * BLOCK * EVERY_MS, ARMS["both"])
        trunk.mute([*g["elder"], *g["young"]])
        trunk.run(SETTLE_MS)
        born(trunk, g["elder"], g["young"])
        count, peak = 0.0, 0.0
        for place in lives[a][:BLOCK]:
            trunk.poke(place)
            count += trunk.run(EVERY_MS).sum()
            peak = max(peak, float(trunk.trace[-50:].sum() / w.n / 5.0))
        look("start", a, trunk, False, [float(count / w.n / (BLOCK * EVERY_MS / 1000)), peak])
        for b in PLACE:
            for young in (True, False):
                f, count, peak = trunk.clone(), 0.0, 0.0
                if young:
                    born(f, g["young"], [])
                for k in range(1, (blocks - 1) * BLOCK + 1):
                    f.poke(lives[b][BLOCK + k - 1])
                    count += f.run(EVERY_MS).sum()
                    peak = max(peak, float(f.trace[-50:].sum() / w.n / 5.0))
                    if k % BLOCK == 0 and (m := 2 * k // BLOCK) in AFTER:
                        look(f"after_{m}", a + b, f, young,
                             [float(count / w.n / (k * EVERY_MS / 1000)), peak])  # fmt: skip
    return got


# --- numbers -------------------------------------------------------------------------------


def parts(got: dict[Any, Any], topology: int, seeds: list[int]) -> dict[str, np.ndarray]:
    """The sums of one wiring, from which ``ratios`` makes ratios over all wirings. The mark of a
    young one is held against the mark its elder twin had after its own first 2 minutes."""

    def of(case: str, life: str, group: str) -> np.ndarray:
        return np.array([(got[case, topology, s, life, group]["first"]
                          + got[case, topology, s, life, group]["second"]) / 2
                         for s in seeds])  # fmt: skip

    start = {(g, a): of("start", a, g) for g in ("old", "elder") for a in PLACE}
    unit = np.maximum(np.mean([start["old", a].std(axis=1).mean(0) for a in PLACE], 0), 1e-6)
    mark = {g: (start[g, "L"] - start[g, "R"]) / unit for g in ("old", "elder")}
    p = {f"start_{g}": cross(d, d) for g, d in mark.items()}
    for case in CASES[1:]:
        for g in GROUPS:
            d2 = mark["old" if g.startswith("old") else "elder"]
            v = {a + b: of(case, a + b, g) / unit for a in PLACE for b in PLACE}
            first = (v["LL"] + v["LR"] - v["RL"] - v["RR"]) / 2
            second = (v["LL"] + v["RL"] - v["LR"] - v["RR"]) / 2
            same = v["LL"] - v["RR"]
            for name, x, y in (
                ("same", same, same), ("first_in_same", first, same),
                ("first", first, first), ("second", second, second),
                ("start_in_first", d2, first), ("start_in_second", d2, second),
            ):  # fmt: skip
                p[f"{name}_{g}_{case}"] = (cross(x, y) + cross(y, x)) / 2
    return p


def cut_parts(got: dict[Any, Any], topology: int, seeds: list[int]) -> dict[str, float]:
    """What the others' answer to a place loses in 50 ms without the eight elders or the eight
    young ones. ``first``: more in lives whose first experience was on the side of that place than
    in the rest, the second one balanced; ``second``: the other way round."""
    m: dict[str, float] = {}
    for case in CASES[1:]:
        for g in ("elder", "young"):
            v = {a + b: np.mean([got[case, topology, s, a + b, g]["cut"][:4] for s in seeds], 0)
                 for a in PLACE for b in PLACE}  # fmt: skip
            lost = {k: x[:2] - x[2:] for k, x in v.items()}  # to the left, to the right place
            side = {k: x[0] - x[1] for k, x in lost.items()}
            m[f"whole_{g}_{case}"] = float(np.mean([x[:2] for x in v.values()]))
            m[f"lost_{g}_{case}"] = float(np.mean(list(lost.values())))
            same, swap = side["LL"] - side["RR"], side["LR"] - side["RL"]
            m[f"lost_first_{g}_{case}"] = float(same + swap) / 4
            m[f"lost_second_{g}_{case}"] = float(same - swap) / 4
    return m


def ratios(p: dict[str, np.ndarray], cut: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Mean over wirings / mean over wirings, as in experiment 4."""
    weight = {g: 1 / np.maximum(p[f"start_{g}"][0].mean(0), 1e-3) for g in ("old", "elder")}
    m = {k: (v.mean(1) * weight["old" if "old" in k else "elder"]).sum(-1) for k, v in p.items()}
    c = {k: v.mean(1) for k, v in cut.items()}
    out: dict[str, np.ndarray] = {}
    for case in CASES[1:]:
        for g in GROUPS:
            begin, tag = m["start_old" if g.startswith("old") else "start_elder"], f"{g}_{case}"
            # of the difference between LL and RR, the part the first 2 minutes decide
            out[f"first_decides_{tag}"] = m[f"first_in_same_{tag}"] / m[f"same_{tag}"]
            for x in ("first", "second"):
                out[f"mark_in_{x}_{tag}"] = m[f"start_in_{x}_{tag}"] / begin
                out[f"size_{x}_{tag}"] = m[f"{x}_{tag}"] / begin
        for x in ("first_decides", "mark_in_first", "mark_in_second"):
            v = {g: out[f"{x}_{g}_{case}"] for g in GROUPS}
            out[f"{x}_young_minus_elder_{case}"] = v["young"] - v["elder"]
            for g in ("old", "elder"):
                out[f"{x}_{g}_minus_none_{case}"] = v[g] - v[f"{g}_none"]
        whole = (c[f"whole_elder_{case}"] + c[f"whole_young_{case}"]) / 2
        for g in ("elder", "young"):
            out[f"lost_{g}_{case}"] = c[f"lost_{g}_{case}"] / whole
            for x in ("first", "second"):
                out[f"leans_{x}_{g}_{case}"] = c[f"lost_{x}_{g}_{case}"] / whole
        for x in ("first", "second"):
            out[f"leans_{x}_young_minus_elder_{case}"] = (
                out[f"leans_{x}_young_{case}"] - out[f"leans_{x}_elder_{case}"])  # fmt: skip
    return out


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    out: dict[str, bool] = {}
    for k in AFTER:
        c = f"after_{k}"
        out[f"Q1_{k}_young_take_on_the_second"] = m[f"mark_in_second_young_{c}_low"] > 0
        out[f"Q2_{k}_second_wins_in_young"] = m[f"first_decides_young_{c}_high"] < 0.5
        out[f"Q3_{k}_elder_keep_the_first"] = m[f"first_decides_elder_{c}_low"] > 2 / (2 + k)
        out[f"Q4_{k}_young_and_elder_differ"] = (
            m[f"first_decides_young_minus_elder_{c}_high"] < 0)  # fmt: skip
        out[f"Q5_{k}_field_leans_on_young_for_the_second"] = m[f"leans_second_young_{c}_low"] > 0
        out[f"Q5b_{k}_field_leans_on_elder_for_the_first"] = m[f"leans_first_elder_{c}_low"] > 0
        out[f"Q6_{k}_young_protect_the_old"] = m[f"first_decides_old_minus_none_{c}_low"] > 0
        out[f"Q6b_{k}_young_help_overwrite_the_old"] = (
            m[f"first_decides_old_minus_none_{c}_high"] < 0)  # fmt: skip
        out[f"Q9_{k}_young_get_a_mark_they_never_lived"] = m[f"mark_in_first_young_{c}_low"] > 0
    c = "after_2"
    out["Q7_what_comes_first_for_a_spark_goes_in_deeper"] = (
        m[f"mark_in_second_young_minus_elder_{c}_low"] > 0)  # fmt: skip
    out["Q8_a_field_with_a_past_takes_in_less"] = m[f"mark_in_second_young_{c}_high"] < 1
    return out


def numbers(got: dict[Any, Any]) -> tuple[Any, Any]:
    tops, seeds = (sorted({k[i] for k in got}) for i in (1, 2))
    values = {t: parts(got, t, seeds) for t in tops}
    cut = {t: cut_parts(got, t, seeds) for t in tops}
    idx = np.random.default_rng(6).integers(0, len(tops), (4000, len(tops)))
    idx = np.concatenate([np.arange(len(tops))[None], idx])
    a, b = ({k: np.array([v[t][k] for t in tops])[idx] for k in v[tops[0]]}
            for v in (values, cut))  # fmt: skip
    m: dict[str, float] = {}
    for k, v in ratios(a, b).items():
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m[k], m[f"{k}_low"], m[f"{k}_high"] = float(v[0]), float(low), float(high)
    for case in CASES:
        for tail in ("", "_none"):
            v = [x["meta"] for k, x in got.items() if k[0] == case and k[4] == "old" + tail]
            if v:
                m[f"rate_{case}{tail}"] = float(np.mean(v, 0)[0])
                m[f"peak_{case}{tail}"] = float(np.max(v, 0)[1])
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    plain = {t: {k: v.round(6).tolist() for k, v in values[t].items()} | cut[t] for t in tops}
    return plain, m


def store(path: Path, got: dict[Any, Any]) -> None:
    save(path, got, [["|".join(map(str, k)), v["cut"]] for k, v in got.items() if "cut" in v])


def restore(path: Path) -> dict[Any, Any]:
    raw, got = np.load(path), {}
    for key, meta in json.loads(str(raw["meta"])).items():
        case, t, s, life, group = key.split("|")
        got[case, int(t), int(s), life, group] = {"meta": meta} | {
            k: raw[f"{key}|{k}"].astype(float) for k in ("first", "second")}  # fmt: skip
    for key, cut in json.loads(str(raw["cuts"])):
        case, t, s, life, group = key.split("|")
        got[case, int(t), int(s), life, group]["cut"] = np.array(cut)
    return got


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(281, 305)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(75_000, 75_008)))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--check", action="store_true", help="recalculate from the raw file")
    args = ap.parse_args()
    raw = args.out / "raw.npz"
    if args.check:
        _, m = numbers(restore(raw))
        old = json.loads((args.out / "result.json").read_text())["metrics"]
        bad = [k for k in m if not np.isclose(m[k], old[k], atol=1e-6, equal_nan=True)]
        print(f"{len(m)} numbers, {len(bad)} differ", bad[:5])
        raise SystemExit(bool(bad))
    start = time.time()
    args.out.mkdir(parents=True, exist_ok=True)
    got: dict[Any, Any] = {}
    with Pool(args.workers) as pool:
        jobs = [(t, s) for t in args.wirings for s in args.seeds]
        for i, part in enumerate(pool.imap(one_seed, jobs), 1):
            got |= part
            print(i, "of", len(jobs), round(time.time() - start), "s", flush=True)
    store(raw, got)
    values, m = numbers(restore(raw))
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    result = {
        "schema": "sparkbrain-result/1", "theme": "spark-differentiation", "agent": "claude-duet",
        "command": "python research/spark-differentiation/code/exp5.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": {str(t): v for t, v in values.items()}, "raw": [shown(raw)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
