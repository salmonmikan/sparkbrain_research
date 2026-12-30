"""early-experience, experiment 7: does a field that notices keep its new units for what is new?

    python code/familiar.py --out results/exp7        (from research/early-experience)

The life of experiment 6, with the units counted one by one: what each newborn holds of the
experience it was born for, whatever made it come when it did. Next to the eight lives of
experiments 4 to 6 (worlds drawn apart) there are lives whose fourth experience is the first new
one: L L L R and R R R L. ``steady``: six units at the start of experiments 2 to 4, told from
outside. ``regular``: one every 47 seconds. ``noticed``: the same units, saved until the field's
own firing is unlike usual. ``borrowed`` (last two lives only): the births of ``noticed`` in the
life of the same field that stays alike to the end, so the new experience is met as if familiar.
Plan and lines: ../notes/exp7_plan_20261231.md.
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

from early import ROOT, THEME, Net, shown  # noqa: E402
from notice import (  # noqa: E402
    BORN,
    LONG,
    PAUSE,
    PER_BIRTH,
    TURN,
    allowed,
    left_minus_right,
    life,
    lives,
    load,
    save,
    wiring,
)
from supply import LIVES, TIMES  # noqa: E402

LATE = np.array([[0, 0, 0, 1], [1, 1, 1, 0]])  # new only at the end
ROWS = np.concatenate([LIVES, LATE])
ALIKE = np.array([len(set(r)) == 1 for r in LIVES.tolist()] + [False] * len(LATE))
NEW_LAST = np.arange(len(ROWS)) >= len(LIVES)
ARM_NAMES = ("steady", "regular", "noticed")


def one_seed(job: tuple[int, int]) -> Any:
    topology, noise = job
    w = wiring(topology)
    since, order = allowed(topology)
    spent = np.empty(BORN, dtype=int)
    spent[order] = since
    at = {"steady": TURN * (1 + np.arange(BORN) // PER_BIRTH), "regular": spent}
    got = {}
    for arm in ARM_NAMES:
        every = lives(w, noise, ROWS, at.get(arm), topology)
        got[arm] = tuple(np.array(v) for v in zip(*every, strict=True))
    same = [ROWS.tolist().index([r[0]] * TIMES) for r in LATE]
    ats = got["noticed"][2][same]
    every = [life(w, noise, r, at, topology) for r, at in zip(LATE, ats, strict=True)]
    got["borrowed"] = tuple(np.array(v) for v in zip(*every, strict=True))
    return topology, noise, got


def experiment(tops: list[int], seeds: list[int], workers: int) -> dict[str, Any]:
    raw: dict[str, Any] = {"wirings": tops, "seeds": seeds, "lives": {}}
    with Pool(workers) as pool:
        jobs = [(t, s) for t in tops for s in seeds]
        for n, (t, s, got) in enumerate(pool.imap_unordered(one_seed, jobs)):
            for arm, v in got.items():
                raw["lives"][t, s, arm] = v if arm == "noticed" else v[:3]
            print(n + 1, "of", len(jobs), flush=True)
    return raw


# --- numbers -------------------------------------------------------------------------------


def held(
    w: Net, steady: np.ndarray, rows: np.ndarray, links: np.ndarray, at: np.ndarray
) -> np.ndarray:
    """``links``: seeds x rows x links, ``at``: seeds x rows x units. For every row and experience
    the units born for it (in it or in the rest before it), those born in it, and what all of them
    hold of it. Which way a unit leans is read from its links in ``steady`` with the other noises
    (left minus right over ``LIVES``)."""
    unit = w.dst[w.in_idx] - w.n_grid
    new = unit >= 0
    unit = unit[new]
    way = np.array([left_minus_right(LIVES, x[: len(LIVES), new].astype(float)) for x in steady])
    lean = way[:, 1 + unit // PER_BIRTH, np.arange(len(unit))]
    other = (lean.sum(0) - lean) / (len(lean) - 1)
    out = np.zeros((len(rows), TIMES, 3))
    for s in range(len(links)):
        for n, worlds in enumerate(rows):
            along = np.bincount(unit, links[s, n][new] * other[s], BORN)
            for u in np.flatnonzero(at[s, n] >= 0):
                turn, into = divmod(int(at[s, n, u]) - LONG, TURN)
                side = 1 if worlds[turn + 1] == 0 else -1
                out[n, turn + 1] += 1, into >= PAUSE, 2 * along[u] * side
    return out / len(links)


def sizes(m: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """``m``: arm -> draws x rows x experiences x 3, means over the wirings of a draw. What units
    hold is counted in units of ``steady``: 1 is what one of its 18 holds on average."""
    out: dict[str, np.ndarray] = {}
    apart = ~NEW_LAST
    one = m["steady"][..., 2][:, apart, 1:].mean((1, 2)) / PER_BIRTH
    for a in ARM_NAMES:
        v = m[a]
        born, inside, held_all = v[..., 0], v[..., 1], v[..., 2]
        for k in range(1, TIMES):
            out[f"held_{a}_{k + 1}"] = held_all[:, apart, k].mean(1) / one
        out[f"held_{a}"] = held_all[:, apart, 1:].sum(2).mean(1) / one
        out[f"in_rest_{a}"] = 1 - inside[:, apart].sum((1, 2)) / born[:, apart].sum((1, 2))
        for name, rows in (("alike", ALIKE), ("new", NEW_LAST)):
            out[f"last_born_{name}_{a}"] = inside[:, rows, 3].mean(1)
            out[f"last_held_{name}_{a}"] = held_all[:, rows, 3].mean(1) / one
        out[f"born_alike_{a}"] = born[:, ALIKE].sum(2).mean(1)
        out[f"born_before_last_{a}"] = born[:, ALIKE | NEW_LAST, 1:3].sum(2).mean(1)
    out["held_noticed_over_regular"] = out["held_noticed"] / out["held_regular"]
    out["held_noticed_over_steady"] = out["held_noticed"] / out["held_steady"]
    out["last_born_new_over_alike"] = out["last_born_new_noticed"] / out["last_born_alike_noticed"]
    new = out["last_held_new_noticed"]
    out["last_held_new_borrowed"] = m["borrowed"][:, :, 3, 2].mean(1) / one
    out["last_born_new_borrowed"] = m["borrowed"][:, :, 3, 1].mean(1)
    for a in ("regular", "borrowed"):
        out[f"last_held_new_noticed_minus_{a}"] = new - out[f"last_held_new_{a}"]
    out["last_held_new_noticed_over_steady"] = new / out["last_held_new_steady"]
    return out


def numbers(raw: dict[str, Any]) -> tuple[Any, Any]:
    tops, seeds = raw["wirings"], raw["seeds"]
    every: dict[str, Any] = {a: [] for a in (*ARM_NAMES, "borrowed")}
    for t in tops:
        w = wiring(t)
        x, at = ({a: np.array([raw["lives"][t, s, a][i] for s in seeds]) for a in ARM_NAMES}
                 for i in (0, 2))  # fmt: skip
        for a in ARM_NAMES:
            every[a].append(held(w, x["steady"], ROWS, x[a], at[a]))
        x, at = (np.array([raw["lives"][t, s, "borrowed"][i] for s in seeds]) for i in (0, 2))
        steady = np.array([raw["lives"][t, s, "steady"][0] for s in seeds])
        every["borrowed"].append(held(w, steady, LATE, x, at))
    every = {a: np.array(v) for a, v in every.items()}
    idx = np.random.default_rng(7).integers(0, len(tops), (4000, len(tops)))
    idx = np.concatenate([np.arange(len(tops))[None], idx])
    m: dict[str, float] = {}
    for k, v in sizes({a: v[idx].mean(1) for a, v in every.items()}).items():
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m |= {k: float(v[0]), f"{k}_low": float(low), f"{k}_high": float(high)}
    plain = {str(t): {a: v[i].tolist() for a, v in every.items()} for i, t in enumerate(tops)}
    return plain, m | {f"line_{k}": float(v) for k, v in lines(m).items()}


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    return {
        "1_more_than_regular": m["held_noticed_over_regular_low"] > 1.2,
        "2_more_units_for_the_new": m["last_born_new_over_alike_low"] > 1.25,
        "3_new_holds_more_than_regular": m["last_held_new_noticed_minus_regular_low"] > 2,
        "4_because_more_were_spent": m["last_held_new_noticed_minus_borrowed_low"] > 0,
        "5_half_of_told": m["last_held_new_noticed_over_steady_low"] > 0.5,
        "5b_less_than_told": m["last_held_new_noticed_over_steady_high"] < 1,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(8601, 8625)))
    ap.add_argument("--seeds", type=int, nargs="+", default=[97_001, 97_002, 97_003])
    ap.add_argument("--workers", type=int, default=4)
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
    save(path, experiment(args.wirings, args.seeds, args.workers))
    raw = load(path)
    values, m = numbers(raw)
    result = {
        "schema": "sparkbrain-result/1", "theme": THEME, "agent": "claude-duet",
        "command": f"python research/{THEME}/code/familiar.py " + " ".join(sys.argv[1:]),
        "commit": commit, "seeds": raw["seeds"], "wirings": raw["wirings"],
        "config": {"rows": ROWS.tolist(), "newborns": BORN},
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": values, "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
