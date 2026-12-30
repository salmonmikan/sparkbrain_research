"""early-experience, experiment 4: does a steady supply of new units keep the time open?

    python code/supply.py --out results/exp4        (from research/early-experience)

A field gets four experiences one after the other, each 2 minutes in world L or R (drawn apart)
and 40 seconds of even input, and 4 minutes of even input at the end. 18 units are born, all of
them ``once`` (before the second experience) or six before each of the last three (``steady``).
What each experience leaves at the end tells whether the field still took it, what the first one
still leaves tells what that costs. ``short`` ends after the second experience.
Plan and lines: ../notes/exp4_plan_20261230.md.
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

from closing import spend  # noqa: E402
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
    State,
    even,
    events,
    net,
    owner,
    roles,
    shown,
    totals,
)
from field import Newborns  # noqa: E402
from lab import inner  # noqa: E402

TIMES = 4  # experiences
KINDS = 3 * (TIMES - 1)  # of newborn units, two of each
PER_BIRTH = 6
REST = 40  # seconds of even input after every experience
ARM_NAMES = (
    "none",  # no unit is born
    "once",  # all 18 before the second experience
    "steady",  # six before the second, the third and the fourth
    "steady_guarded",  # ... and what goes out of them has the protection of its neighbours
    "short",  # like steady, but life ends after the second experience: how much a last one leaves
)
FOUR = ARM_NAMES[:4]
# every experience is L in half of the lives, whatever the other ones are
LIVES = np.array([[(k >> b) & 1 for b in range(3)] for k in range(8)])
LIVES = np.column_stack([LIVES, LIVES.sum(1) % 2])
SHORT = np.array([[0, 0], [0, 1], [1, 0], [1, 1]])
ONE = np.array([[0], [1]])
PLACES = TIMES  # the old units' inputs, and the inputs of every birth


@lru_cache(maxsize=4)
def wiring(topology: int) -> Net:
    """The grid and the newborns, drawn as in experiment 3."""
    w = net(topology)
    rng = np.random.default_rng([topology, 5])
    pool = np.array([u for u in range(16, 80) if w.excit[u]])
    src, dst = [], []
    for _ in range(KINDS):
        s = rng.choice(pool, 12, replace=False)
        src.append(tuple(map(int, s)))
        free = np.setdiff1d(np.arange(16, w.n), s)
        dst.append(tuple(map(int, rng.choice(free, 6, replace=False))))
    total = np.median(totals(w, w.w)[inner(w)])
    return net(topology, 3.0, Newborns(tuple(src), tuple(dst), float(total / 12), 0.66))


def groups(w: Net) -> list[np.ndarray]:
    return [w.n_grid + np.arange(k * PER_BIRTH, (k + 1) * PER_BIRTH) for k in range(TIMES - 1)]


def born(f: Field, units: np.ndarray, there: np.ndarray, guarded: bool) -> None:
    """``units`` are there from now on, beside the newborns that already are (``there``)."""
    w, s, use = f.net, f.state(), f.use()
    links = np.isin(w.src, units) | np.isin(w.dst, units)
    s.w[links], s.base[units], s.tau[units] = w.w[links], w.base[units], 18.0
    f.load(State(s.w, s.base, s.tau))
    use[links] = 0.0
    if guarded:
        e = w.in_idx
        old, out = e[~np.isin(w.src[e], units)], e[np.isin(w.src[e], units)]
        old = old[(w.src[old] < w.n_grid) | np.isin(w.src[old], there)]
        n = np.bincount(w.dst[old], minlength=w.n)
        use[out] = (np.bincount(w.dst[old], use[old], w.n) / np.maximum(n, 1))[w.dst[out]]
    f.use(use)
    f.mute(np.setdiff1d(np.arange(w.n_grid, w.n), [*there, *units]))


def life(w: Net, arm: str, noise: int, worlds: Any) -> tuple[np.ndarray, np.ndarray]:
    """At the end: every link's share of its unit's input, and the roles of all units."""
    total = SETTLE_MS + len(worlds) * (2 * MINUTE + REST * 1000) + LATER * MINUTE
    f = Field(w, noise, total, ARMS["both"])
    s = f.state()
    s.w[(w.src >= w.n_grid) | (w.dst >= w.n_grid)] = 0.0  # not born yet
    f.load(s)
    f.mute(np.arange(w.n_grid, w.n))
    f.run(SETTLE_MS)
    g, there = groups(w), np.zeros(0, dtype=int)
    for k, right in enumerate(worlds):
        if k and arm != "none":
            new = g[k - 1] if arm != "once" else np.concatenate(g) if k == 1 else there[:0]
            if len(new):
                born(f, new, there, arm == "steady_guarded")
                there = np.concatenate([there, new])
        for place in events(2, "R" if right else "L", noise * 10 + k, 1):
            f.poke(place)
            f.run(EVERY_MS)
        spend(f, "even", noise * 10 + k, 0, REST)
    even(f, noise, LATER)
    end = f.state()
    into = np.maximum(totals(w, end.w), 1e-9)
    return end.w[w.in_idx] / into[owner(w)], roles(w, end, inner(w))[:, :N]


def left_minus_right(lives: np.ndarray, x: np.ndarray) -> np.ndarray:
    """``x``: lives x anything. Per experience, the mean of the lives in which it was L minus
    that of those in which it was R (each half of the lives)."""
    return np.tensordot(np.where(lives == 0, 2.0, -2.0).T / len(lives), x, axes=1)


def lives_of(arm: str) -> np.ndarray:
    return {"one": ONE, "short": SHORT}.get(arm, LIVES)


def one_seed(job: tuple[int, int]) -> Any:
    """Per arm the links and the roles of every life, in half precision; ``one`` is a field that
    got only the first experience."""
    topology, noise = job
    w, got = wiring(topology), {}
    for arm in ("one", *ARM_NAMES):
        how = "none" if arm == "one" else arm
        both = [life(w, how, noise, row) for row in lives_of(arm)]
        got[arm] = tuple(np.array(v).astype(np.float16) for v in zip(*both, strict=True))
    return topology, noise, got


# --- numbers -------------------------------------------------------------------------------


def place_of(w: Net) -> np.ndarray:
    """0: links into old units; k: links into the units of the k-th birth."""
    t = w.dst[w.in_idx]
    return np.where(t < w.n_grid, 0, 1 + (t - w.n_grid) // PER_BIRTH)


def products(d: np.ndarray) -> np.ndarray:
    """Mean product of two of the first axis: of differences with different noise."""
    return (d.sum(0) ** 2 - (d**2).sum(0)) / (len(d) * (len(d) - 1))


def marks(w: Net, arm: str, links: np.ndarray, role: np.ndarray) -> dict[str, np.ndarray]:
    """``links``: seeds x lives x links, ``role``: seeds x lives x units x roles. Experiences x
    places (links, summed) and experiences x roles (mean over all units)."""
    rows, place = lives_of(arm), place_of(w)
    p = products(np.array([left_minus_right(rows, x.astype(float)) for x in links]))
    q = products(np.array([left_minus_right(rows, x.astype(float)) for x in role]))
    return {
        "links": np.array([[v[place == k].sum() for k in range(PLACES)] for v in p]),
        "roles": q.mean(1),
        "spread": role.astype(float).mean((0, 1)).var(0),
    }


def experiment(tops: list[int], seeds: list[int], workers: int) -> dict[str, Any]:
    raw: dict[str, Any] = {"wirings": tops, "seeds": seeds, "lives": {}}
    with Pool(workers) as pool:
        jobs = [(t, s) for t in tops for s in seeds]
        for n, (t, s, got) in enumerate(pool.imap_unordered(one_seed, jobs)):
            for arm, (x, y) in got.items():
                raw["lives"][t, s, arm] = (x, y)
            print(n + 1, "of", len(jobs), flush=True)
    return raw


def sizes(m: dict[tuple[str, str], np.ndarray]) -> dict[str, np.ndarray]:
    """``m``: arm and kind -> draws x ..., means over the wirings of a draw. Everything is over
    what the only experience leaves in the field that got one."""
    out: dict[str, np.ndarray] = {}
    links = {a: m[a, "links"] / m["one", "links"][:, :1, :1] for a in ("one", *ARM_NAMES)}
    role = {a: (m[a, "roles"] / m["one", "spread"][:, None]).mean(2) for a in links}
    role = {a: v / role["one"][:, :1] for a, v in role.items()}
    for a in ARM_NAMES:
        for k in range(links[a].shape[1]):
            out[f"links_{a}_{k + 1}"] = links[a][:, k].sum(1)
            out[f"links_old_{a}_{k + 1}"] = links[a][:, k, 0]
            out[f"roles_{a}_{k + 1}"] = role[a][:, k]
        out[f"links_all_{a}"] = links[a].sum((1, 2))
    for a in FOUR:
        out[f"links_later_{a}"] = links[a][:, 1:].sum(2).mean(1)
        out[f"roles_later_{a}"] = role[a][:, 1:].mean(1)
    out["links_first_kept_once"] = out["links_once_1"] / out["links_none_1"]
    for a in ("steady", "steady_guarded"):
        for k in (3, 4):
            out[f"links_{a}_{k}_minus_once"] = out[f"links_{a}_{k}"] - out[f"links_once_{k}"]
        out[f"links_first_kept_{a}"] = out[f"links_{a}_1"] / out["links_none_1"]
        out[f"roles_later_{a}_minus_none"] = out[f"roles_later_{a}"] - out["roles_later_none"]
    out["links_last_over_short"] = out["links_steady_4"] / out["links_short_2"]
    # the same apart: what the units born just before took, and what the older ones did
    out["links_last_over_short_new"] = links["steady"][:, 3, 3] / links["short"][:, 1, 1]
    out["links_last_over_short_old"] = links["steady"][:, 3, 0] / links["short"][:, 1, 0]
    return out


def numbers(raw: dict[str, Any]) -> tuple[Any, Any]:
    tops, every = raw["wirings"], {}
    for arm in ("one", *ARM_NAMES):
        here = [marks(wiring(t), arm, *(np.array([raw["lives"][t, s, arm][i] for s in raw["seeds"]])
                                        for i in (0, 1))) for t in tops]  # fmt: skip
        every |= {(arm, k): np.array([h[k] for h in here]) for k in here[0]}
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
    out = {"0_closed_without_births": m["links_later_none_high"] < 0.25}
    for a in ("steady", "steady_guarded"):
        out[f"1_birth_in_time_counts_{a}"] = all(m[f"links_{a}_{k}_minus_once_low"] > 0
                                                 for k in (3, 4))  # fmt: skip
        out[f"2_every_one_stays_{a}"] = all(m[f"links_{a}_{k}_low"] > 0.1 for k in (2, 3, 4))
        out[f"4_first_kept_{a}"] = m[f"links_first_kept_{a}_low"] > 0.8
        out[f"4b_first_lost_{a}"] = m[f"links_first_kept_{a}_high"] < 1
        out[f"6_later_ones_show_in_roles_{a}"] = m[f"roles_later_{a}_minus_none_low"] > 0
    out["3_does_not_narrow"] = m["links_last_over_short_low"] > 0.5
    out["3b_narrows"] = m["links_last_over_short_high"] < 1
    out["5_goes_on_taking_and_keeps"] = all(
        out[k] for k in ("1_birth_in_time_counts_steady", "2_every_one_stays_steady",
                         "3_does_not_narrow", "4_first_kept_steady"))  # fmt: skip
    return out


def save(path: Path, raw: dict[str, Any]) -> None:
    flat = {}
    for (t, s, arm), (x, y) in raw["lives"].items():
        flat |= {f"{t}|{s}|{arm}|links": x, f"{t}|{s}|{arm}|roles": y}
    plain = {k: raw[k] for k in ("wirings", "seeds")}
    np.savez_compressed(path, plain=json.dumps(plain), **flat)


def load(path: Path) -> dict[str, Any]:
    z = np.load(path)
    raw: dict[str, Any] = json.loads(str(z["plain"])) | {"lives": {}}
    for name in z.files:
        if name.endswith("|links"):
            t, s, arm, _ = name.split("|")
            raw["lives"][int(t), int(s), arm] = (z[name], z[name[:-5] + "roles"])
    return raw


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(8301, 8325)))
    ap.add_argument("--seeds", type=int, nargs="+", default=[94_001, 94_002, 94_003, 94_004])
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
        "command": f"python research/{THEME}/code/supply.py " + " ".join(sys.argv[1:]),
        "commit": commit, "seeds": raw["seeds"], "wirings": raw["wirings"],
        "config": {"experiences": TIMES, "rest_seconds": REST, "later_minutes": LATER,
                   "newborns": 2 * KINDS, "newborns_per_birth": PER_BIRTH},
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": values, "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
