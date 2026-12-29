"""spark-differentiation, experiment 2: does it help when Sparks with alike inputs quiet each other?

    python research/spark-differentiation/code/exp2.py --out research/spark-differentiation/results/exp2

Five fields that differ only in what is added to the wiring: nothing, links by which every unit
quiets the units whose inputs are most alike (weak or strong), and the same net of links laid
over units drawn at random. Lives, roles and shares are those of experiment 1 (run.py). New is
the question whether the field leans on what its units became in this one life: the units that
took over most compared with the other lives of the same wiring and world are silenced in this
life and in the others. Plan and lines: ../notes/exp2_plan_20261229.md.
"""  # noqa: E501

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

import lab  # noqa: E402
from field import Rivals, State, net  # noqa: E402
from lab import COLUMNS, ROLES, SECOND_LAB, inner, roles  # noqa: E402
from run import ARMS, ROOT, again, causes_two_labs, live, shown, summary  # noqa: E402

FIELDS = {
    "none": None,
    "like_weak": Rivals(4, -1.0),
    "like_strong": Rivals(4, -3.0),
    "scatter_weak": Rivals(4, -1.0, scatter=True),
    "scatter_strong": Rivals(4, -3.0, scatter=True),
}
THIRD_LAB = tuple(range(900_200, 900_212))  # silencing never uses the noise that chose the units
GROUP, N = 8, len(ROLES)
PLACE = {"L": "left", "R": "right"}  # the place that is poked often, whose answer is followed
OTHER = {"left": "right", "right": "left"}


def one_life(job: tuple[str, int, int, str]) -> tuple[Any, dict[str, Any]]:
    name, topology, seed, world = job
    w = net(topology, 3.0, None, FIELDS[name])
    r = live(w, seed, world, ARMS["both"])
    return job, {"first": roles(w, r["end"]), "second": roles(w, r["end"], seeds=SECOND_LAB),
                 "meta": [r["rate"], r["rest_rate"], r["peak"]],
                 "end": r["end"], "rested": r["rested"]}  # fmt: skip


def loss(wiring: Any, state: State, group: tuple[int, ...]) -> list[float]:
    """The others' answer to the left and to the right place, whole and with the group silent:
    first over 50 ms, the window in which ``relay`` is read, then over 150 ms, as experiment 1.
    (The later spikes are pushed down by the field's inhibition, so that their sum can come out
    near zero or below, and a share of it means little.)"""
    keep, out = np.setdiff1d(inner(wiring), group), np.zeros((2, 4))
    for seed in THIRD_LAB:
        f = lab._lab(wiring, state, seed)
        for k, off in enumerate(((), group)):
            base = lab._answer(f, "none", off)
            for j, place in enumerate(("left", "right")):
                early, late = (x - b for x, b in zip(lab._answer(f, place, off), base, strict=True))
                out[0, 2 * k + j] += early[keep].sum()
                out[1, 2 * k + j] += (early + late)[keep].sum()
    return (out.ravel() / len(THIRD_LAB)).round(4).tolist()


def silence(job: tuple[str, int, list[int], dict[Any, Any]]) -> list[Any]:
    """Rows: field, wiring, kind of group, place, world and seed it was chosen for, world, seed
    and moment of the state it is silenced in, then the eight numbers of ``loss``."""
    name, topology, seeds, got = job
    w, rows = net(topology, 3.0, None, FIELDS[name]), []
    units = inner(w)
    relay = {k: (v["first"] + v["second"]) / 2 for k, v in got.items()}

    def cut(kind: str, place: str, world: str, seed: int, group: Any,
            states: list[tuple[str, int, str]]) -> None:  # fmt: skip
        g = tuple(int(u) for u in units[group])
        for x, s, when in states:
            rows.append([name, topology, kind, place, world, seed, x, s, when,
                         *loss(w, got[x, s][when], g)])  # fmt: skip

    for world, place in PLACE.items():
        col = COLUMNS.index(f"relay_{place}")
        for s in seeds:  # this life against the others
            rest = [o for o in seeds if o != s]
            gain = relay[world, s][:, col] - np.mean([relay[world, o][:, col] for o in rest], 0)
            group = np.argsort(-gain, kind="stable")[:GROUP]
            cut("life", place, world, s, group,
                [(world, o, when) for o in seeds for when in ("end", "rested")])  # fmt: skip
        there = "R" if world == "L" else "L"  # this world against the other, as experiment 1
        half = len(seeds) // 2
        for pick, test in ((seeds[:half], seeds[half:]), (seeds[half:], seeds[:half])):
            a, b = (np.mean([relay[x, s][:, col] for s in pick], 0) for x in (world, there))
            took = np.argsort(-(a - b), kind="stable")[:GROUP].tolist()
            left, match = [u for u in range(len(a)) if u not in took], []
            for u in took:
                near = sorted(left, key=lambda v: abs(a[v] - a[u]))[:5]
                match.append(min(near, key=lambda v: abs(a[v] - b[v])))
                left.remove(match[-1])
            for s in test:
                cut("took", place, world, s, took, [(world, s, "end"), (there, s, "end")])
                cut("match", place, world, s, match, [(world, s, "end")])
    return rows


# --- numbers -------------------------------------------------------------------------------


def lost(rows: list[Any], place_of: str = "own", window: int = 50) -> tuple[float, float]:
    """Mean lost and mean whole answer over rows; to the group's own place or to the other."""
    out = np.zeros(2)
    for r in rows:
        k = 0 if (r[3] if place_of == "own" else OTHER[r[3]]) == "left" else 1
        k += 0 if window == 50 else 4
        out += (r[9 + k] - r[11 + k], r[9 + k])
    return float(out[0] / len(rows)), float(out[1] / len(rows))


def per_wiring(got: dict[Any, Any], cuts: list[Any], topology: int, seeds: list[int]) -> dict[str, float]:  # noqa: E501
    m: dict[str, float] = {}
    for name in FIELDS:
        labs = [np.stack([[got[name, topology, s, x][k][:, :N] for x in "LR"] for s in seeds])
                for k in ("first", "second")]  # fmt: skip
        parts = causes_two_labs(*labs)
        for part, v in zip(("wiring", "experience", "this_life", "reading"), parts, strict=True):
            m[f"{part}_{name}"] = v
        real = sum(parts[:3])
        m[f"real_experience_{name}"] = parts[1] / real
        m[f"real_this_life_{name}"] = parts[2] / real
        m[f"experience_minus_wiring_{name}"] = parts[1] - parts[0]
        both = (labs[0] + labs[1]) / 2
        m[f"again_{name}"] = float(np.mean(again(both[:, 0] - both[:, 1])))
        for i, what in enumerate(("rate", "rest_rate", "peak")):
            v = [got[name, topology, s, x]["meta"][i] for s in seeds for x in PLACE]
            m[f"{what}_{name}"] = float(np.max(v) if what == "peak" else np.mean(v))
        mine = [r for r in cuts if r[0] == name]

        def pick(kind: str, same: bool, when: str = "end", mine: list[Any] = mine) -> list[Any]:
            """same: silenced where it was chosen for (life: that life, took: that world)."""
            k = 5 if kind == "life" else 4
            return [r for r in mine if r[2] == kind and r[8] == when and (r[k] == r[k + 2]) == same]

        for end, when in (("", "end"), ("_rested", "rested")):
            here, there = (lost(pick("life", same, when)) for same in (True, False))
            m[f"spikes_life{end}_{name}"] = here[0] - there[0]
            m[f"answer{end}_{name}"] = (here[1] + there[1]) / 2
        here, there = (lost(pick("life", same), "other")[0] for same in (True, False))
        m[f"spikes_life_other_place_{name}"] = here - there
        own, other = (lost(pick("took", same)) for same in (True, False))
        m[f"spikes_world_{name}"] = own[0] - other[0]
        m[f"spikes_match_{name}"] = own[0] - lost(pick("match", True))[0]
        for kind in ("life", "took"):  # over 150 ms, as experiment 1
            here, there = (lost(pick(kind, same), window=150)[0] for same in (True, False))
            m[f"spikes_{kind}_150ms_{name}"] = here - there
    for s in ("weak", "strong"):
        for other, tag in (("none", "none"), (f"scatter_{s}", "scatter")):
            for k in ("real_experience", "real_this_life"):
                m[f"{k}_like_{s}_minus_{tag}"] = m[f"{k}_like_{s}"] - m[f"{k}_{other}"]
    return m


def leaning(values: dict[int, dict[str, float]]) -> dict[str, float]:
    """Spikes lost as a share of the whole answer: mean over wirings / mean over wirings, because
    a few wirings hardly answer at all; the interval draws wirings as ``summary`` does."""
    tops = sorted(values)
    idx = np.random.default_rng(6).integers(0, len(tops), (4000, len(tops)))
    idx = np.concatenate([np.arange(len(tops))[None], idx])
    out: dict[str, float] = {}

    def share(what: str, name: str) -> Any:
        whole = "answer_rested" if what.endswith("rested") else "answer"
        a, b = (np.array([values[t][f"{k}_{name}"] for t in tops])[idx].mean(1)
                for k in (f"spikes_{what}", whole))  # fmt: skip
        return a / b

    def put(name: str, v: Any) -> None:
        low, high = np.quantile(v[1:], [0.025, 0.975])
        out[name], out[f"{name}_low"], out[f"{name}_high"] = map(float, (v[0], low, high))

    for what in ("life", "life_rested", "life_other_place", "world", "match"):
        for name in FIELDS:
            put(f"leans_{what}_{name}", share(what, name))
    for s in ("weak", "strong"):
        for other, tag in (("none", "none"), (f"scatter_{s}", "scatter")):
            for what in ("life", "world"):
                put(f"leans_{what}_like_{s}_minus_{tag}",
                    share(what, f"like_{s}") - share(what, other))  # fmt: skip
    return out


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    out = {}
    for s in ("weak", "strong"):
        a = f"like_{s}"
        out[f"M1_{s}_experience_beats_wiring"] = m[f"experience_minus_wiring_{a}_low"] > 0
        out[f"M2_{s}_more_from_experience"] = (m[f"real_experience_{a}_minus_none_low"] > 0
                                               and m[f"real_experience_{a}_minus_scatter_low"] > 0)
        out[f"M3_{s}_leans_on_experience"] = (m[f"leans_world_{a}_low"] > 0
                                              and m[f"leans_match_{a}_low"] > 0)
        out[f"M4_{s}_leans_on_this_life"] = (m[f"leans_life_{a}_low"] > 0
                                             and m[f"leans_life_{a}_minus_none_low"] > 0
                                             and m[f"leans_life_{a}_minus_scatter_low"] > 0)
        out[f"M5_{s}_it_stays"] = (m[f"leans_life_rested_{a}"] >= 0.5 * m[f"leans_life_{a}"]
                                   and m[f"leans_life_rested_{a}_low"] > 0)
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
            jobs = [(name, t, s, x) for name in FIELDS for s in seeds for x in PLACE]
            here = dict(pool.imap_unordered(one_life, jobs))
            todo = [(name, t, seeds, {(k[3], k[2]): v for k, v in here.items() if k[0] == name})
                    for name in FIELDS]  # fmt: skip
            cuts += [row for part in pool.imap(silence, todo) for row in part]
            for k, v in here.items():
                got[k] = {x: v[x] for x in ("first", "second", "meta")}
            print(t, "done", flush=True)
    return got, cuts


def save(path: Path, got: dict[Any, Any], cuts: list[Any]) -> None:
    flat = {"|".join(map(str, (*k, x))): np.asarray(v[x], dtype=np.float32)
            for k, v in got.items() for x in ("first", "second")}  # fmt: skip
    meta = {"|".join(map(str, k)): v["meta"] for k, v in got.items()}
    np.savez_compressed(path, meta=json.dumps(meta), cuts=json.dumps(cuts), **flat)


def load(path: Path) -> tuple[dict[Any, Any], list[Any]]:
    raw, got = np.load(path), {}
    for key, meta in json.loads(str(raw["meta"])).items():
        name, t, s, x = key.split("|")
        got[name, int(t), int(s), x] = {"meta": meta} | {
            k: raw[f"{key}|{k}"].astype(float) for k in ("first", "second")}  # fmt: skip
    return got, json.loads(str(raw["cuts"]))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(221, 237)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(72_000, 72_008)))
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
        "command": "python research/spark-differentiation/code/exp2.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": {str(t): v for t, v in values.items()}, "raw": [shown(raw)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
