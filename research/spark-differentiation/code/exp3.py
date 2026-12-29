"""spark-differentiation, experiment 3: does more experience leave more of a mark?

    python code/exp3.py --out results/exp3        (from research/spark-differentiation)

The rule and the field are those of experiment 1 (arm ``both``), only the experience changes. Each
life is looked at after 2 and 10 minutes (and 30, for reference); the places that are poked are
two, as before, or eight. ``old`` is a field that waits 8 minutes without input and then has the 2
minutes of experiment 1, to tell "more experience" from "an older field". Plan and lines:
../notes/exp3_plan_20261229.md.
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

from exp2 import GROUP, PLACE, loss, lost  # noqa: E402
from field import Field, net  # noqa: E402
from lab import COLUMNS, LEFT, RIGHT, ROLES, SECOND_LAB, inner, roles  # noqa: E402
from run import (  # noqa: E402
    ARMS,
    EVERY_MS,
    REST_MS,
    ROOT,
    SETTLE_MS,
    again,
    causes_two_labs,
    share,
    shown,
    summary,
)

BLOCK = 240  # events in 2 minutes
#          places, blocks of quiet before, blocks of experience, looked at after (minutes)
LIVES = {"two": (2, 0, 15, (2, 10, 30)), "many": (8, 0, 15, (2, 10, 30)), "old": (2, 4, 1, (2,))}
CASES = tuple(f"{k}_{m}" for k, v in LIVES.items() for m in v[3])
N = len(ROLES)


def events(places: int, world: str, seed: int, blocks: int) -> list[tuple[int, ...]]:
    """One poke per 500 ms, nine of ten on the world's own side, in every block of 2 minutes. The
    first block of two places is experiment 1's life. Eight places: a side has four, each five
    receptors wide and shifted by one (0-4 to 3-7, 8-12 to 11-15), drawn evenly."""
    where, out = np.random.default_rng([seed, 13]), []
    for b in range(blocks):
        rng = np.random.default_rng([seed, 7, b] if b else [seed, 7])
        rare = set(rng.permutation(BLOCK)[: BLOCK // 10].tolist())
        for k in range(BLOCK):
            left = (world == "L") != (k in rare)
            if places == 2:
                out.append(LEFT if left else RIGHT)
            else:
                first = int(where.integers(places // 2)) + (0 if left else 8)
                out.append(tuple(range(first, first + 5)))
    return out


def one_seed(job: tuple[int, int]) -> dict[Any, dict[str, Any]]:
    """All lives of one wiring that share one draw of noise."""
    topology, seed = job
    w, got = net(topology), {}
    quiet_ms = BLOCK * EVERY_MS
    for name, (places, wait, blocks, looks) in LIVES.items():
        for world in PLACE:
            f = Field(w, seed, SETTLE_MS + 15 * quiet_ms + REST_MS, ARMS["both"])
            f.run(SETTLE_MS + wait * quiet_ms)
            count, peak = 0.0, 0.0
            for k, place in enumerate(events(places, world, seed, blocks), 1):
                f.poke(place)
                count += f.run(EVERY_MS).sum()
                peak = max(peak, float(f.trace[-50:].sum() / w.n / 5.0))
                if k % BLOCK or (minute := 2 * k // BLOCK) not in looks:
                    continue
                end, later = f.state(), f.clone()
                rest = later.run(REST_MS).sum() / w.n / (REST_MS / 1000)
                rested = later.state()
                got[f"{name}_{minute}", topology, seed, world] = {
                    "first": roles(w, end), "second": roles(w, end, seeds=SECOND_LAB),
                    "late": roles(w, rested), "end": end, "rested": rested,
                    "meta": [float(count / w.n / (k * EVERY_MS / 1000)), float(rest), peak],
                }  # fmt: skip
    return got


def silence(job: tuple[str, int, list[int], dict[Any, Any]]) -> list[Any]:
    """As in experiment 2 (``took`` and ``match``), and the same group also after the rest."""
    case, topology, seeds, got = job
    w, rows = net(topology), []
    units, half = inner(w), len(seeds) // 2
    relay = {k: (v["first"] + v["second"]) / 2 for k, v in got.items()}
    for world, place in PLACE.items():
        col, there = COLUMNS.index(f"relay_{place}"), "R" if world == "L" else "L"
        for pick, test in ((seeds[:half], seeds[half:]), (seeds[half:], seeds[:half])):
            a, b = (np.mean([relay[x, s][:, col] for s in pick], 0) for x in (world, there))
            took = np.argsort(-(a - b), kind="stable")[:GROUP].tolist()
            left, match = [u for u in range(len(a)) if u not in took], []
            for u in took:
                near = sorted(left, key=lambda v: abs(a[v] - a[u]))[:5]
                match.append(min(near, key=lambda v: abs(a[v] - b[v])))
                left.remove(match[-1])
            for s in test:
                for kind, group, x, when in (
                    ("took", took, world, "end"), ("took", took, there, "end"),
                    ("match", match, world, "end"),
                    ("took", took, world, "rested"), ("took", took, there, "rested"),
                ):  # fmt: skip
                    g = tuple(int(u) for u in units[group])
                    rows.append([case, topology, kind, place, world, s, x, s, when,
                                 *loss(w, got[x, s][when], g)])  # fmt: skip
    return rows


# --- numbers -------------------------------------------------------------------------------


def lasting(early: list[np.ndarray], late: list[np.ndarray]) -> float:
    """Is what sets one life apart from the other lives of its world still the same later on? The
    correlation of that part between two moments, corrected for the shakiness of one reading
    (each moment is read in two labs). Mean over the roles; 1 = the same, 0 = drawn anew."""
    (a, b), (c, d) = ([v - v.mean(2, keepdims=True) for v in (x - x.mean(0) for x in pair)]
                      for pair in (early, late))  # fmt: skip

    def with_(x: np.ndarray, y: np.ndarray) -> np.ndarray:
        return (x * y).mean((0, 1, 2))

    across = (with_(a, d) + with_(b, c)) / 2
    inside = with_(a, b) * with_(c, d)
    ok = inside > 1e-12
    return float(np.mean(across[ok] / np.sqrt(inside[ok])))


def per_wiring(
    got: dict[Any, Any], cuts: list[Any], topology: int, seeds: list[int]
) -> dict[str, float]:
    m: dict[str, float] = {}
    for case in CASES:
        first, second, late = (
            np.stack([[got[case, topology, s, x][k][:, :N] for x in PLACE] for s in seeds])
            for k in ("first", "second", "late"))  # fmt: skip
        parts = causes_two_labs(first, second)
        real = sum(parts[:3])
        for name, v in zip(("wiring", "experience", "this_life"), parts, strict=False):
            m[f"real_{name}_{case}"] = v / real
        m[f"reading_{case}"] = parts[3]
        m[f"experience_minus_wiring_{case}"] = (parts[1] - parts[0]) / real
        both = (first + second) / 2
        d = both[:, 0] - both[:, 1]
        for role, v in zip(ROLES, again(d), strict=True):
            m[f"again_{role}_{case}"] = v
        m[f"again_{case}"] = float(np.mean(again(d)))
        unit = np.maximum(both.std(axis=2).mean(axis=(0, 1)), 1e-6)
        m[f"kept_{case}"] = share(d, late[:, 0] - late[:, 1], unit)
        for i, what in enumerate(("rate", "rest_rate", "peak")):
            v = [got[case, topology, s, x]["meta"][i] for s in seeds for x in PLACE]
            m[f"{what}_{case}"] = float(np.max(v) if what == "peak" else np.mean(v))

        def pick(kind: str, same: bool, when: str = "end", case: str = case) -> list[Any]:
            return [r for r in cuts if r[0] == case and r[2] == kind and r[8] == when
                    and (r[4] == r[6]) == same]  # fmt: skip

        for end, when in (("", "end"), ("_rested", "rested")):
            own, other = (lost(pick("took", same, when)) for same in (True, False))
            m[f"spikes_world{end}_{case}"] = own[0] - other[0]
            m[f"answer{end}_{case}"] = (own[1] + other[1]) / 2
        m[f"spikes_match_{case}"] = (lost(pick("took", True))[0] - lost(pick("match", True))[0])
    for name in ("two", "many"):
        for a, b in ((2, 10), (10, 30)):
            pairs = [[np.stack([[got[f"{name}_{t}", topology, s, x][k][:, :N] for x in PLACE]
                                for s in seeds]) for k in ("first", "second")] for t in (a, b)]
            m[f"luck_lasts_{name}_{a}_to_{b}"] = lasting(*pairs)
    for a, b in (("many_10", "two_2"), ("two_10", "two_2"), ("many_10", "many_2"),
                 ("many_10", "two_10"), ("many_2", "two_2"), ("two_10", "old_2"),
                 ("old_2", "two_2"), ("two_30", "two_2"), ("many_30", "two_2"),
                 ("many_30", "two_30")):  # fmt: skip
        for k in ("real_experience", "real_this_life", "real_wiring", "again"):
            m[f"{k}_{a}_minus_{b}"] = m[f"{k}_{a}"] - m[f"{k}_{b}"]
    return m


def leaning(values: dict[int, dict[str, float]]) -> dict[str, float]:
    """Spikes lost as a share of the whole answer, as in experiment 2: mean over wirings / mean
    over wirings, interval by drawing wirings."""
    tops = sorted(values)
    idx = np.random.default_rng(6).integers(0, len(tops), (4000, len(tops)))
    idx = np.concatenate([np.arange(len(tops))[None], idx])
    out: dict[str, float] = {}
    for case in CASES:
        for what in ("world", "world_rested", "match"):
            whole = "answer_rested" if what.endswith("rested") else "answer"
            a, b = (np.array([values[t][f"{k}_{case}"] for t in tops])[idx].mean(1)
                    for k in (f"spikes_{what}", whole))  # fmt: skip
            low, high = np.quantile((a / b)[1:], [0.025, 0.975])
            name = f"leans_{what}_{case}"
            out[name] = float(a[0] / b[0])
            out[f"{name}_low"], out[f"{name}_high"] = float(low), float(high)
    return out


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    out = {
        "L1_more_experience_more_share": m["real_experience_many_10_minus_two_2_low"] > 0,
        "L2_longer": (m["real_experience_two_10_minus_two_2_low"] > 0
                      and m["real_experience_two_10_minus_old_2_low"] > 0),
        "L3_more_places": m["real_experience_many_10_minus_two_10_low"] > 0,
    }  # fmt: skip
    for case in ("two_10", "many_10"):
        out[f"L4_{case}_experience_beats_wiring"] = m[f"experience_minus_wiring_{case}_low"] > 0
        out[f"L6_{case}_it_stays"] = m[f"kept_{case}"] >= 0.5 and m[f"kept_{case}_low"] > 0.25
    for case in ("two_2", "two_10", "many_10"):
        out[f"L5_{case}_field_leans_on_it"] = (m[f"leans_world_{case}_low"] > 0
                                               and m[f"leans_match_{case}_low"] > 0)  # fmt: skip
    return out


def numbers(got: dict[Any, Any], cuts: list[Any]) -> tuple[Any, Any]:
    tops, seeds = (sorted({k[i] for k in got}) for i in (1, 2))
    values = {t: per_wiring(got, [r for r in cuts if r[1] == t], t, seeds) for t in tops}
    m = summary(values) | leaning(values)
    return values, m | {f"line_{k}": float(v) for k, v in lines(m).items()}


def experiment(tops: list[int], seeds: list[int], workers: int) -> tuple[Any, Any]:
    got: dict[Any, Any] = {}
    cuts: list[Any] = []
    with Pool(workers) as pool:
        for t in tops:  # one wiring at a time, so that its states can be dropped
            here: dict[Any, Any] = {}
            for part in pool.imap_unordered(one_seed, [(t, s) for s in seeds]):
                here |= part
            todo = [(case, t, seeds, {(k[3], k[2]): v for k, v in here.items() if k[0] == case})
                    for case in CASES]  # fmt: skip
            cuts += [row for part in pool.imap(silence, todo) for row in part]
            for k, v in here.items():
                got[k] = {x: v[x] for x in ("first", "second", "late", "meta")}
            print(t, "done", flush=True)
    return got, cuts


def save(path: Path, got: dict[Any, Any], cuts: list[Any]) -> None:
    flat = {"|".join(map(str, (*k, x))): np.asarray(v[x], dtype=np.float32)
            for k, v in got.items() for x in ("first", "second", "late")}  # fmt: skip
    meta = {"|".join(map(str, k)): v["meta"] for k, v in got.items()}
    np.savez_compressed(path, meta=json.dumps(meta), cuts=json.dumps(cuts), **flat)


def load(path: Path) -> tuple[dict[Any, Any], list[Any]]:
    raw, got = np.load(path), {}
    for key, meta in json.loads(str(raw["meta"])).items():
        case, t, s, x = key.split("|")
        got[case, int(t), int(s), x] = {"meta": meta} | {
            k: raw[f"{key}|{k}"].astype(float) for k in ("first", "second", "late")}  # fmt: skip
    return got, json.loads(str(raw["cuts"]))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(241, 257)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(73_000, 73_008)))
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
        "command": "python research/spark-differentiation/code/exp3.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": {str(t): v for t, v in values.items()}, "raw": [shown(raw)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
