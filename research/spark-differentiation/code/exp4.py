"""spark-differentiation, experiment 4: the experience is swapped midway. Does the first mark stay?

    python code/exp4.py --out results/exp4        (from research/spark-differentiation)

The rule, the field and the two places are those of experiments 1 and 3. Every life starts with 2
minutes in world L or R. From that very moment it goes on in world L, in world R, or without
input (Q), and is looked at after 2 and 10 more minutes. ``LR`` = first L, then R. With all four
of LL, LR, RL and RR, the mark of the first and of the second experience can be told apart.
Plan and lines: ../notes/exp4_plan_20261229.md.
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

from exp2 import GROUP, PLACE, loss  # noqa: E402
from exp3 import BLOCK, events, load, save  # noqa: E402
from field import Field, net  # noqa: E402
from lab import COLUMNS, ROLES, SECOND_LAB, inner, roles  # noqa: E402
from run import ARMS, EVERY_MS, ROOT, SETTLE_MS, shown  # noqa: E402

N = len(ROLES)
AFTER = (2, 10)  # minutes of the second experience
SECOND = ("L", "R", "Q")
CASES = ("start", *(f"after_{m}" for m in AFTER))
OTHER = {"L": "R", "R": "L"}


def one_seed(job: tuple[int, int]) -> dict[Any, dict[str, Any]]:
    """All lives of one wiring that share one draw of noise."""
    topology, seed = job
    w, got, blocks = net(topology), {}, 1 + max(AFTER) // 2
    lives = {x: events(2, x, seed, blocks) for x in PLACE}

    def look(case: str, life: str, f: Field, meta: list[float]) -> None:
        s = f.state()
        got[case, topology, seed, life] = {
            "first": roles(w, s), "second": roles(w, s, seeds=SECOND_LAB), "end": s,
            "meta": meta}  # fmt: skip

    for a in PLACE:
        trunk = Field(w, seed, SETTLE_MS + blocks * BLOCK * EVERY_MS, ARMS["both"])
        trunk.run(SETTLE_MS)
        count, peak = 0.0, 0.0
        for place in lives[a][:BLOCK]:
            trunk.poke(place)
            count += trunk.run(EVERY_MS).sum()
            peak = max(peak, float(trunk.trace[-50:].sum() / w.n / 5.0))
        look("start", a, trunk, [float(count / w.n / (BLOCK * EVERY_MS / 1000)), peak])
        for b in SECOND:
            f, count, peak = trunk.clone(), 0.0, 0.0
            for k in range(1, (blocks - 1) * BLOCK + 1):
                if b in PLACE:
                    f.poke(lives[b][BLOCK + k - 1])
                count += f.run(EVERY_MS).sum()
                peak = max(peak, float(f.trace[-50:].sum() / w.n / 5.0))
                if k % BLOCK == 0 and (m := 2 * k // BLOCK) in AFTER:
                    look(f"after_{m}", a + b, f,
                         [float(count / w.n / (k * EVERY_MS / 1000)), peak])  # fmt: skip
    return got


def silence(job: tuple[str, int, list[int], dict[Any, Any]]) -> list[Any]:
    """For the first and for the second experience: the 8 units whose passing on of the answer to
    ``place`` that experience raised most (the other one balanced), and 8 that pass on as much
    but were not changed by it (``match``). Chosen in half of the lives, silenced in the rest."""
    case, topology, seeds, got = job
    w, rows = net(topology), []
    units, half = inner(w), len(seeds) // 2
    relay = {k: (v["first"] + v["second"]) / 2 for k, v in got.items() if k[0][1] != "Q"}
    for which in (0, 1):
        for x, place in PLACE.items():
            col = COLUMNS.index(f"relay_{place}")
            sets = {o: [z + v if which else v + z for z in PLACE] for o, v in
                    (("own", x), ("other", OTHER[x]))}  # fmt: skip
            for pick, test in ((seeds[:half], seeds[half:]), (seeds[half:], seeds[:half])):
                a, b = (np.mean([relay[life, s][:, col] for life in sets[o] for s in pick], 0)
                        for o in ("own", "other"))  # fmt: skip
                took = np.argsort(-(a - b), kind="stable")[:GROUP].tolist()
                left, match = [u for u in range(len(a)) if u not in took], []
                for u in took:
                    near = sorted(left, key=lambda v: abs(a[v] - a[u]))[:5]
                    match.append(min(near, key=lambda v: abs(a[v] - b[v])))
                    left.remove(match[-1])
                for kind, group, o in (("took", took, "own"), ("took", took, "other"),
                                       ("match", match, "own")):  # fmt: skip
                    g = tuple(int(u) for u in units[group])
                    j = 0 if place == "left" else 1
                    for life in sets[o]:
                        for s in test:
                            v = loss(w, got[life, s]["end"], g)
                            rows.append([case, topology, "second" if which else "first",
                                         kind, o, life, s, v[j], v[2 + j]])  # fmt: skip
    return rows


# --- numbers -------------------------------------------------------------------------------


def cross(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Lives x units x roles: per role the mean product of ``x`` in one life and ``y`` in
    *another*, so that what a life has by luck adds nothing on average."""
    n = len(x)
    return ((x.sum(0) * y.sum(0)).mean(0) - (x * y).sum(0).mean(0)) / (n * (n - 1))


def parts(got: dict[Any, Any], topology: int, seeds: list[int]) -> dict[str, np.ndarray]:
    """The sums of one wiring, from which ``numbers`` makes ratios over all wirings."""

    def read(case: str, life: str) -> np.ndarray:
        return np.array([(got[case, topology, s, life]["first"]
                          + got[case, topology, s, life]["second"])[:, :N] / 2
                         for s in seeds])  # fmt: skip

    start = {a: read("start", a) for a in PLACE}
    unit = np.maximum(np.mean([v.std(axis=1).mean(0) for v in start.values()], 0), 1e-6)
    d2 = (start["L"] - start["R"]) / unit
    p = {"start": cross(d2, d2)}
    for case in CASES[1:]:
        v = {a + b: read(case, a + b) / unit for a in PLACE for b in SECOND}
        first = (v["LL"] + v["LR"] - v["RL"] - v["RR"]) / 2
        second = (v["LL"] + v["RL"] - v["LR"] - v["RR"]) / 2
        same, swap, quiet = v["LL"] - v["RR"], v["LR"] - v["RL"], v["LQ"] - v["RQ"]
        mix = (v["LL"] - v["LR"] - v["RL"] + v["RR"]) / 2
        for name, x, y in (
            ("same", same, same), ("first_in_same", first, same), ("swap_in_same", swap, same),
            ("first", first, first), ("second", second, second), ("swap", swap, swap),
            ("mix", mix, mix), ("quiet", quiet, quiet),
            ("start_in_first", d2, first), ("start_in_second", d2, second),
            ("start_in_same", d2, same), ("start_in_swap", d2, swap),
            ("start_in_quiet", d2, quiet),
        ):  # fmt: skip
            p[f"{name}_{case}"] = (cross(x, y) + cross(y, x)) / 2
    return p


def ratios(p: dict[str, np.ndarray], cut: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Mean over wirings / mean over wirings. ``p``: draws x wirings x roles, ``cut``: draws x
    wirings; draw 0 is the sample itself. Every role is weighed by one over its mark after the
    first 2 minutes, so that no role with large numbers decides alone."""
    weight = 1 / np.maximum(p["start"][0].mean(0), 1e-3)
    m = {k: (v.mean(1) * weight).sum(-1) for k, v in p.items()}
    c = {k: v.mean(1) for k, v in cut.items()}
    out: dict[str, np.ndarray] = {}

    def over(a: str, b: str) -> np.ndarray:
        return m[a] / m[b]

    for case in CASES[1:]:
        # of today's difference between LL and RR, the part the first 2 minutes decide:
        # 1 = only the first experience counts, 0 = only the second
        out[f"first_decides_{case}"] = over(f"first_in_same_{case}", f"same_{case}")
        for x in ("first", "second", "same", "swap", "quiet"):
            # how much of the mark of the first 2 minutes is there (1 = all of it)
            out[f"start_mark_in_{x}_{case}"] = over(f"start_in_{x}_{case}", "start")
        out[f"erased_{case}"] = (out[f"start_mark_in_quiet_{case}"]
                                 - out[f"start_mark_in_first_{case}"])  # fmt: skip
        for x in ("first", "second", "same", "swap", "mix", "quiet"):
            out[f"size_{x}_{case}"] = over(f"{x}_{case}", "start")
        for which in ("first", "second"):
            tag = f"{which}_{case}"
            whole = (c[f"answer_own_{tag}"] + c[f"answer_other_{tag}"]) / 2
            took = c[f"took_own_{tag}"]
            out[f"leans_world_{tag}"] = (took - c[f"took_other_{tag}"]) / whole
            out[f"leans_match_{tag}"] = (took - c[f"match_own_{tag}"]) / whole
    out["first_decides_10_minus_2"] = out["first_decides_after_10"] - out["first_decides_after_2"]
    return out


def cut_parts(cuts: list[Any], topology: int) -> dict[str, float]:
    m: dict[str, float] = {}
    for case in CASES[1:]:
        for which in ("first", "second"):
            for kind, o in (("took", "own"), ("took", "other"), ("match", "own")):
                v = np.array([r[7:] for r in cuts if r[:5] == [case, topology, which, kind, o]])
                m[f"{kind}_{o}_{which}_{case}"] = float((v[:, 0] - v[:, 1]).mean())
                if kind == "took":
                    m[f"answer_{o}_{which}_{case}"] = float(v[:, 0].mean())
    return m


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    out: dict[str, bool] = {}
    for k in AFTER:
        c = f"after_{k}"
        low, high = m[f"first_decides_{c}_low"], m[f"first_decides_{c}_high"]
        out[f"P1_{k}_first_wins"] = low > 0.5
        out[f"P2_{k}_first_stays"] = low > 0
        out[f"P3_{k}_second_wins"] = high < 0.5
        out[f"P3b_{k}_first_counts_less_than_its_pokes"] = high < 2 / (2 + k)
        out[f"P3c_{k}_first_counts_more_than_its_pokes"] = low > 2 / (2 + k)
        out[f"P4_{k}_new_experience_erases"] = m[f"erased_{c}_low"] > 0
        for name, which in (("P5", "first"), ("P6", "second")):
            out[f"{name}_{k}_field_leans_on_{which}"] = (
                m[f"leans_world_{which}_{c}_low"] > 0 and m[f"leans_match_{which}_{c}_low"] > 0)  # fmt: skip
    out["P7_second_mark_is_smaller_than_a_first"] = (
        m["start_mark_in_second_after_2_high"] < 1)  # fmt: skip
    return out


def numbers(got: dict[Any, Any], cuts: list[Any]) -> tuple[Any, Any]:
    tops, seeds = (sorted({k[i] for k in got}) for i in (1, 2))
    values = {t: parts(got, t, seeds) for t in tops}
    cut = {t: cut_parts(cuts, t) for t in tops}
    idx = np.random.default_rng(6).integers(0, len(tops), (4000, len(tops)))
    idx = np.concatenate([np.arange(len(tops))[None], idx])
    a, b = ({k: np.array([v[t][k] for t in tops])[idx] for k in v[tops[0]]}
            for v in (values, cut))  # fmt: skip
    m: dict[str, float] = {}
    for k, v in ratios(a, b).items():
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m[k], m[f"{k}_low"], m[f"{k}_high"] = float(v[0]), float(low), float(high)
    for case in CASES:
        for i, what in enumerate(("rate", "peak")):
            v = [x["meta"][i] for k, x in got.items() if k[0] == case]
            m[f"{what}_{case}"] = float(np.max(v) if what == "peak" else np.mean(v))
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    plain = {t: {k: v.round(6).tolist() for k, v in values[t].items()} | cut[t] for t in tops}
    return plain, m


def experiment(tops: list[int], seeds: list[int], workers: int) -> tuple[Any, Any]:
    got: dict[Any, Any] = {}
    cuts: list[Any] = []
    with Pool(workers) as pool:
        for t in tops:  # one wiring at a time, so that its states can be dropped
            here: dict[Any, Any] = {}
            for part in pool.imap_unordered(one_seed, [(t, s) for s in seeds]):
                here |= part
            todo = [(c, t, seeds, {(k[3], k[2]): v for k, v in here.items() if k[0] == c})
                    for c in CASES[1:]]  # fmt: skip
            cuts += [row for part in pool.imap(silence, todo) for row in part]
            for k, v in here.items():
                got[k] = {x: v[x] for x in ("first", "second", "meta")}
                got[k]["late"] = np.zeros(0)  # not used here; the file format is experiment 3's
            print(t, "done", flush=True)
    return got, cuts


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(261, 277)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(74_000, 74_016)))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--check", action="store_true", help="recalculate from the raw file")
    args = ap.parse_args()
    raw = args.out / "raw.npz"
    if args.check:
        _, m = numbers(*load(raw))
        old = json.loads((args.out / "result.json").read_text())["metrics"]
        bad = [k for k in m if not np.isclose(m[k], old[k], atol=1e-6, equal_nan=True)]
        print(f"{len(m)} numbers, {len(bad)} differ", bad[:5])
        raise SystemExit(bool(bad))
    start = time.time()
    args.out.mkdir(parents=True, exist_ok=True)
    save(raw, *experiment(args.wirings, args.seeds, args.workers))
    values, m = numbers(*load(raw))
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    result = {
        "schema": "sparkbrain-result/1", "theme": "spark-differentiation", "agent": "claude-duet",
        "command": "python research/spark-differentiation/code/exp4.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": {str(t): v for t, v in values.items()}, "raw": [shown(raw)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
