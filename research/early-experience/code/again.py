"""early-experience, experiment 11: do the kept units answer when the rare experience comes again?

    python code/again.py --out results/exp11        (from research/early-experience)

The lives of experiment 10 (12 seats; one experience of the left and one of the right, usual ones
around them). Learning is then stopped and the left or the right place is poked, many times from
the same state with other noise: what do the units born in the first and in the second rare
experience fire, and what do all other units fire with and without them?
Plan and lines: ../notes/exp11_plan_20261231.md.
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

sys.path.insert(0, str(Path(__file__).resolve().parent))

from early import LATER, ROOT, THEME, Net, even, shown  # noqa: E402
from field import Field  # noqa: E402
from keep import SEATS, wiring  # noqa: E402
from lab import EARLY, FROZEN, LATE, SETTLE, _answer  # noqa: E402
from many import AT, FULL, LIVES, TIMES, USUAL, L, Long  # noqa: E402
from notice import LONG, TURN, load, save  # noqa: E402
from supply import PER_BIRTH  # noqa: E402

MAIN = ("oldest", "lot", "tag", "share")
LAB = tuple(range(910_000, 910_024))  # noises of the lab; the same for all states
PLACES = ("left", "right")

LINES = (
    ("1_both_answer", ("first_kept_share_low", "second_kept_share_low"), 0.25),
    (
        "1b_more_than_by_lot",
        ("first_answer_share_minus_lot_low", "second_answer_share_minus_lot_low"),
        0,
    ),
    (
        "2_each_more_than_the_other_seats",
        ("first_one_minus_others_share_low", "second_one_minus_others_share_low"),
        0,
    ),
    ("3_those_who_hear_them", ("both_near_share_low",), 0),
    ("3b_the_rest_of_the_field", ("both_rest_share_low",), 0),
)


def poked(w: Net, state: Any, there: np.ndarray, silent: tuple[int, ...] = ()) -> np.ndarray:
    """Lab noises x units: spikes in the 150 ms after a poke of the left place minus after one of
    the right, without learning. ``there``: the newborns that are born; the others never fire,
    neither before the poke nor after it. ``silent`` is silent from the poke on."""
    out = np.zeros((len(LAB), w.n))
    unborn = np.setdiff1d(np.arange(w.n_grid, w.n), there)
    hushed = (*(int(u) for u in unborn), *silent)  # the field keeps only the last list it is given
    for i, seed in enumerate(LAB):
        f = Field(w, seed, SETTLE + EARLY + LATE, FROZEN)
        f.load(state)
        f.mute(unborn)
        f.run(SETTLE)
        left, right = (sum(_answer(f, p, hushed)) for p in PLACES)
        out[i] = left - right
    return out


def look(life: Long) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """After the last minutes. Per seat: the experience it was born for and what it fires more for
    the left than for the right (mean over the lab, and over its even noises only); and for the
    units of the first and the second rare experience: what every unit fires more for the left, with
    them minus without (0 for themselves and the receptors)."""
    even(life.f, life.noise, LATER)
    w, state = life.w, life.f.state()
    last = {seat: at for at, seat in life.births}
    born = np.array([1 + (last[s] - LONG) // TURN if s in last else -1 for s in range(SEATS)])
    there = w.n_grid + np.flatnonzero(born >= 0)
    fired = poked(w, state, there)
    seats = fired[:, w.n_grid : w.n_grid + SEATS]
    rest = np.zeros((2, w.n))
    for i, k in enumerate(AT):
        group = tuple(int(u) for u in w.n_grid + np.flatnonzero(born == k))
        if group:
            rest[i] = (fired - poked(w, state, there, group)).mean(0)
            rest[i, [*group, *w.receptors]] = 0
    return born, np.array([seats.mean(0), seats[::2].mean(0)]), rest.astype(np.float32)


def one_seed(job: tuple[int, int, tuple[str, ...]]) -> Any:
    topology, noise, rules = job
    w, got = wiring(topology), {}
    start = Long(w, noise, "", topology, np.repeat(TURN * np.arange(1, TIMES), PER_BIRTH))
    for k in range(FULL):
        start.turn(k, USUAL)
    for rule in rules:
        ends = []
        for life in LIVES:
            here = start.twin(rule)
            for k in range(FULL, TIMES):
                here.turn(k, life[k])
                if k in AT:  # right after
                    ends.append(look(here.twin(rule)))
            ends.append(look(here))
        for i, when in enumerate((f"{rule}_0", f"{rule}_1", rule)):
            got[when] = tuple(np.array(v) for v in zip(*ends[i::3], strict=True))
    return topology, noise, got


def experiment(tops: list[int], seeds: list[int], rules: list[str], workers: int,
               parts: Path | None = None) -> Any:  # fmt: skip
    """``parts``: a folder for what is done, so that a stopped run can go on. What was run with
    other rules is not taken from it."""
    raw: dict[str, Any] = {"wirings": tops, "seeds": seeds, "lives": {}}
    if parts:
        parts.mkdir(parents=True, exist_ok=True)
    for f in sorted(parts.glob("*.npz")) if parts else []:
        done = load(f)
        if {a for _, _, a in done["lives"] if "_" not in a} != set(rules):
            raise ValueError(f"{f} was run with other rules")
        if done["wirings"][0] in tops and done["seeds"][0] in seeds:
            raw["lives"] |= done["lives"]
    jobs = [(t, s, tuple(rules)) for s in seeds for t in tops
            if (t, s, rules[0]) not in raw["lives"]]  # fmt: skip
    with Pool(workers) as pool:
        for n, (t, s, got) in enumerate(pool.imap_unordered(one_seed, jobs)):
            lives = {(t, s, a): v for a, v in got.items()}
            raw["lives"] |= lives
            if parts:
                save(parts / f"{t}_{s}.npz", {"wirings": [t], "seeds": [s], "lives": lives})
            print(n + 1, "of", len(jobs), flush=True)
    return raw


# --- numbers -------------------------------------------------------------------------------


def told(w: Net, born: np.ndarray, fires: np.ndarray, rest: np.ndarray) -> np.ndarray:
    """``born``: lives x seats, ``fires``: lives x seats (left minus right), ``rest``: lives x 2 x
    units. For the first and the second rare experience, means over the lives: units in their seats;
    what these fire more for their own side than for the other, together; what all other seats
    fire more for that side, together; how many these are; what the rest of the field fires more
    for that side because of them; and the same for the units that hear one of them directly."""
    out = np.zeros((2, 6))
    for n, life in enumerate(LIVES):
        for i, k in enumerate(AT):
            sign, mine = 1 if life[k] == L else -1, born[n] == k
            near = np.unique(w.dst[np.isin(w.src, w.n_grid + np.flatnonzero(mine))])
            out[i] += (mine.sum(), sign * fires[n][mine].sum(),
                       sign * fires[n][~mine].sum(), (~mine).sum(), sign * rest[n, i].sum(),
                       sign * rest[n, i, near].sum())  # fmt: skip
    return out / len(LIVES)


def sizes(m: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """``m``: arm -> draws x (first, second) x the columns of ``told``, means over the wirings."""
    out = {}
    rules = [a for a in m if "_" not in a]
    for a in rules:
        for n, name in enumerate(("first", "second")):
            end, new, most = m[a][:, n], m[f"{a}_{n}"][:, n], m[f"oldest_{n}"][:, n]
            out[f"{name}_left_{a}"], out[f"{name}_answer_{a}"] = end[:, 0], end[:, 1]
            out[f"{name}_rest_{a}"], out[f"{name}_new_rest_{a}"] = end[:, 4], new[:, 4]
            out[f"{name}_near_{a}"], out[f"{name}_new_near_{a}"] = end[:, 5], new[:, 5]
            out[f"{name}_new_{a}"] = new[:, 1]
            out[f"{name}_kept_{a}"] = end[:, 1] / most[:, 1]
            with np.errstate(divide="ignore", invalid="ignore"):
                out[f"{name}_one_{a}"] = end[:, 1] / end[:, 0]  # one unit
                out[f"{name}_one_minus_others_{a}"] = (
                    end[:, 1] / end[:, 0] - end[:, 2] / end[:, 3])  # fmt: skip
            out[f"{name}_new_one_{a}"] = new[:, 1] / new[:, 0]
            out[f"{name}_one_over_new_{a}"] = out[f"{name}_one_{a}"] / out[f"{name}_new_one_{a}"]
        for what in ("near", "rest", "new_near", "new_rest"):
            out[f"both_{what}_{a}"] = out[f"first_{what}_{a}"] + out[f"second_{what}_{a}"]
    for a in rules:
        for b in rules:
            if a != b:
                for name in ("first", "second"):
                    out[f"{name}_answer_{a}_minus_{b}"] = (
                        out[f"{name}_answer_{a}"] - out[f"{name}_answer_{b}"])  # fmt: skip
    return out


def numbers(raw: dict[str, Any]) -> tuple[Any, Any]:
    tops, seeds = raw["wirings"], raw["seeds"]
    arms = list(dict.fromkeys(a for _, _, a in raw["lives"]))
    every = {}
    for a in arms:
        got = [[raw["lives"][t, s, a] for s in seeds] for t in tops]
        every[a] = np.array(
            [
                [told(wiring(t), v[0], v[1][:, 0], v[2]) for v in x]
                for t, x in zip(tops, got, strict=True)
            ]
        ).mean(1)
    idx = np.random.default_rng(7).integers(0, len(tops), (4000, len(tops)))
    idx = np.concatenate([np.arange(len(tops))[None], idx])
    m: dict[str, float] = {}
    for k, v in sizes({a: v[idx].mean(1) for a, v in every.items()}).items():
        if np.isnan(v).any():  # nobody is left in some draws: no number for one unit
            continue
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m |= {k: float(v[0]), f"{k}_low": float(low), f"{k}_high": float(high)}
    plain = {str(t): {a: v[i].tolist() for a, v in every.items()} for i, t in enumerate(tops)}
    return plain, m | {f"line_{k}": float(v) for k, v in lines(m).items()}


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run (those whose rules were run)."""
    return {name: min(m[k] for k in keys) > x
            for name, keys, x in LINES if all(k in m for k in keys)}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(12_301, 12_337)))
    ap.add_argument("--seeds", type=int, nargs="+", default=[103_001, 103_002])
    ap.add_argument("--rules", nargs="+", default=list(MAIN), choices=MAIN)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--parts", type=Path, help="folder for finished parts, to go on after a stop")
    ap.add_argument("--check", action="store_true", help="recalculate from the raw file")
    args = ap.parse_args()
    if "oldest" not in args.rules:
        ap.error("oldest is needed: what its units answer right after is the measure")
    path = args.out / "lives.npz"
    if args.check:
        _, m = numbers(load(path))
        old = json.loads((args.out / "result.json").read_text())["metrics"]
        bad = [k for k in m if not np.isclose(m[k], old[k], atol=1e-6, equal_nan=True)]
        print(f"{len(m)} numbers, {len(bad)} differ", bad[:5])
        raise SystemExit(bool(bad))
    start = time.time()
    args.out.mkdir(parents=True, exist_ok=True)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                            text=True).stdout.strip()  # fmt: skip
    save(path, experiment(args.wirings, args.seeds, args.rules, args.workers, args.parts))
    raw = load(path)
    values, m = numbers(raw)
    result = {
        "schema": "sparkbrain-result/1", "theme": THEME, "agent": "claude-duet",
        "command": f"python research/{THEME}/code/again.py " + " ".join(sys.argv[1:]),
        "commit": commit, "seeds": raw["seeds"], "wirings": raw["wirings"],
        "config": {"lives": LIVES, "seats": SEATS, "rules": args.rules, "lab": len(LAB)},
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": values, "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({k: v for k, v in m.items() if k.startswith("line_")}, indent=1))


if __name__ == "__main__":
    main()
