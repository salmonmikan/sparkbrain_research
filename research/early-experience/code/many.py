"""early-experience, experiment 10: several rare experiences and few seats

    python code/many.py --out results/exp10        (from research/early-experience)

The field of experiment 9 (12 seats, six births at the start of every experience but the first)
lives eight experiences: the usual one (left and right by turns), and two that come only once each,
left and right. Six seats always go to the newest units, so six are left for all that was before.
Plan and lines: ../notes/exp10_plan_20261231.md.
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

from early import LEFT, RIGHT, ROOT, THEME, shown  # noqa: E402
from keep import SEATS, YOUNG, Life, wiring  # noqa: E402
from notice import LONG, TURN, load, pokes, save  # noqa: E402
from supply import PER_BIRTH  # noqa: E402

USUAL, L, R = -1, 0, 1  # what comes in an experience
LIVES = tuple((USUAL,) * 3 + (a, USUAL, b, USUAL, USUAL) for a, b in ((L, R), (R, L)))
TIMES = len(LIVES[0])
FULL = 3  # experiences until the first seat is given away
AT = (3, 5)
SOME = 2  # units: an experience with fewer is not counted as still there
MAIN = ("oldest", "lot", "tag", "share", "best")

LINES = (
    ("1_both_kept", ("first_kept_best_low", "second_kept_best_low"), 0.25),
    (
        "1b_better_than_by_lot",
        ("first_held_best_minus_lot_low", "second_held_best_minus_lot_low"),
        0,
    ),
    ("2_more_often_both_than_by_surprise_alone", ("both_there_best_minus_tag_low",), 0),
    ("3_second_still_taken_in", ("second_new_best_over_oldest_low",), 0.7),
    ("3b_first_still_taken_in", ("first_new_best_over_oldest_low",), 0.7),
    ("4_the_better_learned_hold_more", ("both_held_best_minus_share_low",), 0),
)


class Long(Life):
    """What comes is ``USUAL`` (left and right by turns), ``L`` or ``R`` (nine of ten there)."""

    times, most = TIMES, PER_BIRTH * (TIMES - 1)

    def places(self, k: int, what: int) -> Any:
        out = pokes(self.noise, k, max(what, 0))
        if what != USUAL:
            return out
        rights = np.random.default_rng([self.noise * 10 + k, 42]).permutation(LONG) % 2
        return [RIGHT if r else LEFT for r in rights] + out[LONG:]

    def seat(self) -> int:
        if self.rule not in ("share", "best") or len(self.births) < SEATS:
            return super().seat()
        since = self.since[:SEATS]
        young = self.now - since < YOUNG
        if young.all():
            return int(np.argmin(since))
        size = (since[:, None] == since[None]).sum(1)  # how many were born with it and are left
        worth = np.maximum(self.tag[:SEATS] - 1, 0) / size  # 1: the field was as usual
        # of the least worth: the oldest, or the one that learned least
        order = np.lexsort((since if self.rule == "share" else self.moved(), worth))
        return int(order[~young[order]][0])


def one_seed(job: tuple[int, int, tuple[str, ...]]) -> Any:
    topology, noise, rules = job
    w, ends = wiring(topology), {}
    one = Long(w, noise, "0", topology, np.full(SEATS, TURN))
    one.turn(0, USUAL)
    pairs = []
    for what in (L, R, USUAL):
        here = one.twin("0")
        here.turn(1, what)
        pairs.append(here.end()[0])
    start = Long(w, noise, "", topology, np.repeat(TURN * np.arange(1, TIMES), PER_BIRTH))
    for k in range(FULL):
        start.turn(k, USUAL)
    for rule in rules:
        for n, life in enumerate(LIVES):
            here = start.twin(rule)
            for k in range(FULL, TIMES):
                here.turn(k, life[k])
                if k in AT:  # right after
                    ends[f"{rule}_{AT.index(k)}", n] = here.twin(rule).end()
            ends[rule, n] = here.end()
    got = {"pairs": (np.array(pairs),)}
    for arm in dict.fromkeys(a for a, _ in ends):
        got[arm] = tuple(np.array([ends[arm, n][i] for n in range(len(LIVES))]) for i in range(3))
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
        if {a for _, _, a in done["lives"] if a != "pairs" and "_" not in a} != set(rules):
            raise ValueError(f"{f} was run with other rules")
        if done["wirings"][0] in tops and done["seeds"][0] in seeds:
            raw["lives"] |= done["lives"]
    jobs = [
        (t, s, tuple(rules)) for s in seeds for t in tops if (t, s, "pairs") not in raw["lives"]
    ]
    with Pool(workers) as pool:
        for n, (t, s, got) in enumerate(pool.imap_unordered(one_seed, jobs)):
            lives = {(t, s, a): v for a, v in got.items()}
            raw["lives"] |= lives
            if parts:
                save(parts / f"{t}_{s}.npz", {"wirings": [t], "seeds": [s], "lives": lives})
            print(n + 1, "of", len(jobs), flush=True)
    return raw


# --- numbers -------------------------------------------------------------------------------


def leans(unit: np.ndarray, pairs: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """``pairs``: seeds x (L, R, usual) x links into newborns. For every seed, from the lives with
    the other noises: the way from R to L and the middle between them; and what a unit holds."""
    others = (pairs.sum(0) - pairs) / (len(pairs) - 1)
    way, middle = others[:, L] - others[:, R], (others[:, L] + others[:, R]) / 2
    return way, middle, float(((pairs[:, L] - pairs[:, R]) * way)[:, unit < SEATS].sum()
                              / SEATS / len(pairs))  # fmt: skip


def held(unit: np.ndarray, pairs: np.ndarray, links: np.ndarray, births: np.ndarray) -> np.ndarray:
    """``by_life``, over all lives."""
    out = by_life(unit, pairs, links, births)
    return out.sum(0).mean(0) / len(links)


def by_life(unit: np.ndarray, pairs: np.ndarray, links: np.ndarray, births: np.ndarray) -> Any:
    """``links``: seeds x lives x links into newborns, ``births``: seeds x lives x n x 2. For the
    first and the second rare experience and the usual ones: units still in their seats, and what
    these hold (a unit of L or R: 1; one that leans the other way: -1; usual: towards L), and in
    how many lives both rare experiences have ``SOME`` units or more."""
    way, middle, _ = leans(unit, pairs)
    out = np.zeros((len(links), len(LIVES), 3, 3))
    for s in range(len(links)):
        for n, life in enumerate(LIVES):
            along = 2 * np.bincount(unit, (links[s, n] - middle[s]) * way[s], int(unit.max()) + 1)
            left = [0, 0, 0]
            for seat, b in {int(q): int(b) for b, q in births[s, n] if b >= 0}.items():
                k = 1 + (b - LONG) // TURN
                row = AT.index(k) if k in AT else 2
                left[row] += 1
                out[s, n, row, 1] += along[seat] * (-1 if life[k] == R else 1)
            out[s, n, :, 0] += left
            out[s, n, :, 2] += min(left[:2]) >= SOME
    return out


def sizes(m: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """``m``: arm -> draws x (first, second, usual) x (left, held), means over the wirings."""
    out = {}
    rules = [a for a in m if a != "one" and "_" not in a]
    for a in rules:
        for n, name in enumerate(("first", "second")):
            v, new = m[a][:, n], m[f"{a}_{n}"][:, n, 1]
            out[f"{name}_left_{a}"], out[f"{name}_held_{a}"] = v[:, 0], v[:, 1] / m["one"]
            out[f"{name}_new_{a}"] = new / m["one"]
            if "oldest" in rules:  # over what the field that keeps nothing holds right after
                most = m[f"oldest_{n}"][:, n, 1]
                out[f"{name}_kept_{a}"] = v[:, 1] / most
                out[f"{name}_new_{a}_over_oldest"] = new / most
        out[f"both_there_{a}"] = m[a][:, 0, 2]
        out[f"both_held_{a}"] = out[f"first_held_{a}"] + out[f"second_held_{a}"]
    for a in rules:
        for b in rules:
            if a != b:
                for name in ("first_held", "second_held", "both_held", "both_there"):
                    out[f"{name}_{a}_minus_{b}"] = out[f"{name}_{a}"] - out[f"{name}_{b}"]
    return out


def numbers(raw: dict[str, Any]) -> tuple[Any, Any]:
    tops, seeds = raw["wirings"], raw["seeds"]
    arms = list(dict.fromkeys(a for _, _, a in raw["lives"]))
    each = []
    for t in tops:
        w = wiring(t)
        unit = w.dst[w.in_idx] - w.n_grid
        unit = unit[unit >= 0]
        got = {a: [np.array([raw["lives"][t, s, a][i] for s in seeds])
                   for i in range(1 if a == "pairs" else 2)] for a in arms}  # fmt: skip
        pairs = got.pop("pairs")[0].astype(float)
        each.append({a: held(unit, pairs, v[0].astype(float), v[1]) for a, v in got.items()}
                    | {"one": np.array(leans(unit, pairs)[2])})  # fmt: skip
    every = {k: np.array([v[k] for v in each]) for k in each[0]}
    idx = np.random.default_rng(7).integers(0, len(tops), (4000, len(tops)))
    idx = np.concatenate([np.arange(len(tops))[None], idx])
    m: dict[str, float] = {}
    for k, v in sizes({a: v[idx].mean(1) for a, v in every.items()}).items():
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
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(12_201, 12_237)))
    ap.add_argument("--seeds", type=int, nargs="+", default=[102_001, 102_002])
    ap.add_argument("--rules", nargs="+", default=list(MAIN), choices=MAIN)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--parts", type=Path, help="folder for finished parts, to go on after a stop")
    ap.add_argument("--check", action="store_true", help="recalculate from the raw file")
    args = ap.parse_args()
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
        "command": f"python research/{THEME}/code/many.py " + " ".join(sys.argv[1:]),
        "commit": commit, "seeds": raw["seeds"], "wirings": raw["wirings"],
        "config": {"lives": LIVES, "seats": SEATS, "rules": args.rules},
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": values, "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({k: v for k, v in m.items() if k.startswith("line_")}, indent=1))


if __name__ == "__main__":
    main()
