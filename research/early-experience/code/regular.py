"""early-experience, experiment 5: does a supply that doesn't know when an experience begins do?

    python code/regular.py --out results/exp5        (from research/early-experience)

The life of experiment 4: four experiences of 2 minutes in world L or R (drawn apart), 40 seconds
of even input after each, 4 minutes of even input at the end. 18 units are born, six right before
each of the last three experiences (``steady``, as in experiment 4), or one at a time at the same
distance (``regular``), from the end of the first experience to the end of the last, whatever
goes on. When in an experience a unit was born tells which part of a supply is lost.
Plan and lines: ../notes/exp5_plan_20261231.md.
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

from closing import LEFT, RIGHT, STEP  # noqa: E402
from early import (  # noqa: E402
    ARMS,
    EVERY_MS,
    LATER,
    MINUTE,
    ROOT,
    SETTLE_MS,
    THEME,
    Field,
    N,
    Net,
    even,
    events,
    owner,
    roles,
    shown,
    totals,
)
from lab import inner  # noqa: E402
from supply import (  # noqa: E402
    LIVES,
    ONE,
    PER_BIRTH,
    REST,
    TIMES,
    born,
    left_minus_right,
    load,
    products,
    save,
    wiring,
)

ARM_NAMES = ("none", "steady", "regular")
BORN = PER_BIRTH * (TIMES - 1)  # units
LONG, PAUSE = 2 * MINUTE // EVERY_MS, REST * 1000 // EVERY_MS  # pokes
TURN = LONG + PAUSE  # from one experience to the next
MOMENTS = ("before", "first", "middle", "last")  # 40 s each: the pause, then the experience


def pokes(noise: int, worlds: Any) -> list[Any]:
    """The places of every poke up to the last four minutes, as in experiment 4."""
    out: list[Any] = []
    for k, right in enumerate(worlds):
        out += events(2, "R" if right else "L", noise * 10 + k, 1)
        for piece in range(REST // STEP):
            rng = np.random.default_rng([noise * 10 + k, 41, piece])
            lefts = rng.permutation(np.arange(STEP * 1000 // EVERY_MS) % 2)
            out += [LEFT if left else RIGHT for left in lefts]
    return out


def births(topology: int, arm: str) -> np.ndarray:
    """Before which poke each of the units is born. ``regular``: one every 960 / 18 pokes, with
    the first moment and the order of the units drawn once for each wiring."""
    if arm == "steady":
        return TURN * (1 + np.arange(BORN) // PER_BIRTH)
    rng, apart = np.random.default_rng([topology, 9]), TURN * (TIMES - 1) / BORN
    at = LONG + np.floor(apart * (rng.random() + np.arange(BORN))).astype(int)
    return at[rng.permutation(BORN)]


def life(w: Net, arm: str, at: np.ndarray, noise: int, worlds: Any) -> Any:
    """At the end: every link's share of its unit's input, and the roles of all units."""
    f = Field(w, noise, SETTLE_MS + len(worlds) * TURN * EVERY_MS + LATER * MINUTE, ARMS["both"])
    s = f.state()
    s.w[(w.src >= w.n_grid) | (w.dst >= w.n_grid)] = 0.0  # not born yet
    f.load(s)
    f.mute(np.arange(w.n_grid, w.n))
    f.run(SETTLE_MS)
    there = np.zeros(0, dtype=int)
    for k, place in enumerate(pokes(noise, worlds)):
        new = w.n_grid + np.flatnonzero(at == k)
        if arm != "none" and len(new):
            born(f, new, there, False)
            there = np.concatenate([there, new])
        f.poke(place)
        f.run(EVERY_MS)
    even(f, noise, LATER)
    end = f.state()
    into = np.maximum(totals(w, end.w), 1e-9)
    return end.w[w.in_idx] / into[owner(w)], roles(w, end, inner(w))[:, :N]


def one_seed(job: tuple[int, int]) -> Any:
    topology, noise = job
    w, got = wiring(topology), {}
    for arm in ("one", *ARM_NAMES):
        how, rows = ("none", ONE) if arm == "one" else (arm, LIVES)
        both = [life(w, how, births(topology, how), noise, row) for row in rows]
        got[arm] = tuple(np.array(v).astype(np.float16) for v in zip(*both, strict=True))
    return topology, noise, got


def experiment(tops: list[int], seeds: list[int], workers: int) -> dict[str, Any]:
    raw: dict[str, Any] = {"wirings": tops, "seeds": seeds, "lives": {}}
    with Pool(workers) as pool:
        jobs = [(t, s) for t in tops for s in seeds]
        for n, (t, s, got) in enumerate(pool.imap_unordered(one_seed, jobs)):
            for arm, (x, y) in got.items():
                raw["lives"][t, s, arm] = (x, y)
            print(n + 1, "of", len(jobs), flush=True)
    return raw


# --- numbers -------------------------------------------------------------------------------


def marks(w: Net, arm: str, links: np.ndarray, role: np.ndarray) -> dict[str, np.ndarray]:
    """Experiences x places (0: the old units, then every newborn: links into them, summed), and
    experiences x roles (mean over all units)."""
    rows, into = ONE if arm == "one" else LIVES, w.dst[w.in_idx]
    place = np.where(into < w.n_grid, 0, 1 + into - w.n_grid)
    p = products(np.array([left_minus_right(rows, x.astype(float)) for x in links]))
    q = products(np.array([left_minus_right(rows, x.astype(float)) for x in role]))
    return {
        "links": np.array([np.bincount(place, v, 1 + BORN) for v in p]),
        "roles": q.mean(1),
        "spread": role.astype(float).mean((0, 1)).var(0),
    }


def moments(topology: int, links: np.ndarray) -> np.ndarray:
    """Moment of birth x (units, what they keep of the experience they were born into or right
    before, units with a next one, what they keep of that)."""
    at = births(topology, "regular") - LONG
    turn, moment = at // TURN + 1, at % TURN // PAUSE
    out = np.zeros((len(MOMENTS), 4))
    for unit, (k, m) in enumerate(zip(turn, moment, strict=True)):
        out[m, :2] += 1, links[k, 1 + unit]
        if k + 1 < TIMES:
            out[m, 2:] += 1, links[k + 1, 1 + unit]
    return out


def sizes(m: dict[tuple[str, str], np.ndarray]) -> dict[str, np.ndarray]:
    """``m``: arm and kind -> draws x ..., means over the wirings of a draw. Links and roles are
    over what the only experience leaves in the field that got one; what a unit keeps by its
    moment of birth is over what a unit of ``steady`` keeps of the experience it was born for."""
    out: dict[str, np.ndarray] = {}
    links = {a: m[a, "links"] / m["one", "links"][:, :1, :1] for a in ("one", *ARM_NAMES)}
    role = {a: (m[a, "roles"] / m["one", "spread"][:, None]).mean(2) for a in links}
    role = {a: v / role["one"][:, :1] for a, v in role.items()}
    for a in ARM_NAMES:
        for k in range(TIMES):
            out[f"links_{a}_{k + 1}"] = links[a][:, k].sum(1)
            out[f"links_old_{a}_{k + 1}"] = links[a][:, k, 0]
            out[f"roles_{a}_{k + 1}"] = role[a][:, k]
        out[f"links_later_{a}"] = links[a][:, 1:].sum(2).mean(1)
        out[f"roles_later_{a}"] = role[a][:, 1:].mean(1)
    for a in ("steady", "regular"):
        out[f"links_first_kept_{a}"] = out[f"links_{a}_1"] / out["links_none_1"]
        out[f"roles_first_kept_{a}"] = out[f"roles_{a}_1"] / out["roles_none_1"]
        out[f"roles_later_{a}_minus_none"] = out[f"roles_later_{a}"] - out["roles_later_none"]
    out["links_regular_over_steady"] = out["links_later_regular"] / out["links_later_steady"]
    x, one = m["regular", "moments"], m["steady", "links"]
    unit = sum(one[:, k, 1 + PER_BIRTH * (k - 1) : 1 + PER_BIRTH * k].mean(1)
               for k in range(1, TIMES)) / (TIMES - 1)  # fmt: skip
    for i, name in enumerate(MOMENTS):
        out[f"own_{name}"] = x[:, i, 1] / x[:, i, 0] / unit
        out[f"next_{name}"] = x[:, i, 3] / x[:, i, 2] / unit
    during = x[:, 1:].sum(1)  # born while the experience goes on
    out["own_during"] = during[:, 1] / during[:, 0] / unit
    out["own_during_minus_before"] = out["own_during"] - out["own_before"]
    out["own_last_over_first"] = out["own_last"] / out["own_first"]
    return out


def numbers(raw: dict[str, Any]) -> tuple[Any, Any]:
    tops, every = raw["wirings"], {}
    for arm in ("one", *ARM_NAMES):
        here = [marks(wiring(t), arm, *(np.array([raw["lives"][t, s, arm][i] for s in raw["seeds"]])
                                        for i in (0, 1))) for t in tops]  # fmt: skip
        every |= {(arm, k): np.array([h[k] for h in here]) for k in here[0]}
    kept = every["regular", "links"]
    every["regular", "moments"] = np.array([moments(t, x) for t, x in zip(tops, kept, strict=True)])
    idx = np.random.default_rng(7).integers(0, len(tops), (4000, len(tops)))
    idx = np.concatenate([np.arange(len(tops))[None], idx])
    m: dict[str, float] = {}
    for k, v in sizes({k: v[idx].mean(1) for k, v in every.items()}).items():
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m |= {k: float(v[0]), f"{k}_low": float(low), f"{k}_high": float(high)}
    plain = {str(t): {f"{a}_{k}": v[i].tolist() for (a, k), v in every.items()}
             for i, t in enumerate(tops)}  # fmt: skip
    return plain, m | {f"line_{k}": float(v) for k, v in lines(m).items()}


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    return {
        "0_closed_without_births": m["links_later_none_high"] < 0.25,
        "1_every_one_stays": all(m[f"links_regular_{k}_low"] > 0.1 for k in (2, 3, 4)),
        "2_at_least_half_of_steady": m["links_regular_over_steady_low"] > 0.5,
        "2b_less_than_steady": m["links_regular_over_steady_high"] < 1,
        "3_first_kept": m["links_first_kept_regular_low"] > 0.8,
        "3b_first_lost": m["links_first_kept_regular_high"] < 1,
        "4_later_ones_show_in_roles": m["roles_later_regular_minus_none_low"] > 0,
        "5_born_in_the_pause_takes_less": m["own_during_minus_before_low"] > 0,
        "6_born_late_is_not_too_late": m["own_last_over_first_low"] > 0.5,
        "6b_born_late_takes_less": m["own_last_over_first_high"] < 1,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(8401, 8425)))
    ap.add_argument("--seeds", type=int, nargs="+", default=[95_001, 95_002, 95_003, 95_004])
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
        "command": f"python research/{THEME}/code/regular.py " + " ".join(sys.argv[1:]),
        "commit": commit, "seeds": raw["seeds"], "wirings": raw["wirings"],
        "config": {"experiences": TIMES, "rest_seconds": REST, "later_minutes": LATER,
                   "newborns": BORN, "seconds_between_births": TURN * 3 / BORN * EVERY_MS / 1000},
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": values, "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
