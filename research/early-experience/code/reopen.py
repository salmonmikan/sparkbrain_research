"""early-experience, experiment 3: can the time in which experience stays well be opened again?

    python code/reopen.py --out results/exp3        (from research/early-experience)

A field gets a first experience (2 minutes in world L or R) and 40 seconds of even input: the time
of experiment 2 is over. Then something is done to it (``ARM_NAMES``), and it gets a second
experience (2 minutes in L or R, drawn apart from the first) and 4 minutes of even input. What
the second one leaves tells whether the time is open again, what the first one still leaves tells
what that costs. ``young`` gets the second experience without any life before it.
Plan and lines: ../notes/exp3_plan_20261230.md.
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
    LAB_SEEDS,
    LATER,
    MINUTE,
    ROOT,
    SETTLE_MS,
    THEME,
    WORLDS,
    Field,
    N,
    Net,
    State,
    answers,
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

KINDS = 8  # of newborn units, two of each: 16 beside the 112 that are not receptors
AFTER_FIRST = 40  # seconds of even input between the first experience and the change
ARM_NAMES = (
    "young",  # no first experience: how well a field takes the second one at best
    "closed",  # nothing is done
    "unused",  # the use of every link (what protects it) is put back to 0
    "half",  # use to 0, and every weight half of the way back to where it started
    "fresh",  # use to 0, and every weight all the way back
    "born",  # 16 units are born; what goes out of them starts without protection
    "born_guarded",  # ... with the protection that the other inputs of the same unit have
    "young_born",  # young, and the 16 units are born: how much newborns take at best
)
LIVED = tuple(a for a in ARM_NAMES if not a.startswith("young"))
WITH_BORN = tuple(a for a in ARM_NAMES if "born" in a)
PARTS = ("old", "into_born", "from_born")  # links, each as a share of all input of its unit


@lru_cache(maxsize=4)
def wiring(topology: int) -> Net:
    """The grid and the newborns, drawn like those of spark-differentiation, experiment 5: twelve
    inputs from the half next to the receptors, six outputs, the input total of a middling unit."""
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


def part_of(w: Net) -> np.ndarray:
    """Which of ``PARTS`` each entry of ``w.in_idx`` belongs to."""
    s, t = w.src[w.in_idx], w.dst[w.in_idx]
    return np.where(t >= w.n_grid, 1, np.where(s >= w.n_grid, 2, 0))


def birth(w: Net, state: State, use: np.ndarray, guarded: bool) -> tuple[State, np.ndarray]:
    """The newborns are there from now on, with the links and the threshold of a newborn."""
    new = np.arange(w.n_grid, w.n)
    links = (w.src >= w.n_grid) | (w.dst >= w.n_grid)
    s = State(state.w.copy(), state.base.copy(), state.tau.copy())
    s.w[links], s.base[new], s.tau[new] = w.w[links], w.base[new], 18.0
    use = np.where(links, 0.0, use)
    if guarded:
        old = w.in_idx[part_of(w) == 0]
        n = np.bincount(w.dst[old], minlength=w.n)
        mean = np.bincount(w.dst[old], use[old], w.n) / np.maximum(n, 1)
        out = w.in_idx[part_of(w) == 2]
        use[out] = mean[w.dst[out]]
    return s, use


def changed(w: Net, arm: str, state: State, use: np.ndarray,
            start: State) -> tuple[State, np.ndarray]:  # fmt: skip
    """What is done to a field at the moment before the second experience."""
    if arm == "unused":
        return state, np.zeros_like(use)
    if arm in ("half", "fresh"):
        part = 0.5 if arm == "half" else 1.0
        return (State(state.w + part * (start.w - state.w), state.base, state.tau),
                np.zeros_like(use))  # fmt: skip
    if arm in WITH_BORN:
        return birth(w, state, use, arm == "born_guarded")
    return state, use


def trunk(w: Net, seed: int, first: str | None) -> tuple[State, np.ndarray, State]:
    """State and use before the change, and the state of the settled field."""
    f = Field(w, seed, SETTLE_MS + 2 * MINUTE + AFTER_FIRST * 1000, ARMS["both"])
    s = f.state()
    s.w[(w.src >= w.n_grid) | (w.dst >= w.n_grid)] = 0.0  # not born yet
    f.load(s)
    f.mute(np.arange(w.n_grid, w.n))
    f.run(SETTLE_MS)
    start = f.state()
    if first:
        for place in events(2, first, seed, 1):
            f.poke(place)
            f.run(EVERY_MS)
        spend(f, "even", seed, 0, AFTER_FIRST)
    return f.state(), f.use(), start


def second(w: Net, arm: str, state: State, use: np.ndarray, noise: int, world: str) -> State:
    f = Field(w, noise, (2 + LATER) * MINUTE, ARMS["both"])
    f.load(state)
    f.use(use)
    f.mute([] if arm in WITH_BORN else np.arange(w.n_grid, w.n))
    for place in events(2, world, noise, 1):
        f.poke(place)
        f.run(EVERY_MS)
    even(f, noise, LATER)
    return f.state()


def one_field(job: tuple[int, int, int, tuple[str, ...]]) -> Any:
    """One draw of the first life. Per arm: ``second``, what L and R of the second experience
    leave different (first experience x repeats x links), ``first``, the same for the first
    experience (repeats x links), and both in the roles of the old units."""
    topology, seed, repeats, arms = job
    w, got = wiring(topology), {}
    own, units, old = owner(w), inner(w), w.n_grid - len(w.receptors)
    trunks = {a: trunk(w, seed, a) for a in WORLDS} | {None: trunk(w, seed, None)}
    for arm in arms:
        firsts: tuple[str | None, ...] = WORLDS if arm in LIVED else (None,)
        links, role, start = [], [], []
        for a in firsts:
            before, use, begin = trunks[a]
            state, use = changed(w, arm, before, use, begin)
            ans = answers(w, state, tuple(range(w.n_grid, w.n)), False, LAB_SEEDS)
            start.append([(ans["left"] + ans["right"]) / 2, float(use[w.in_idx].mean())])
            for r in range(repeats):
                for b in WORLDS:
                    s = second(w, arm, state, use, seed * 100 + r, b)
                    into = np.maximum(totals(w, s.w), 1e-9)
                    links.append(s.w[w.in_idx] / into[own])
                    role.append(roles(w, s, units)[:, :N])
        shape = (len(firsts), repeats, 2)
        x = np.array(links).reshape(*shape, -1)
        y = np.moveaxis(np.array(role).reshape(*shape, len(units), N), -1, 0)
        got[arm] = {
            "start": np.mean(start, 0),
            "spread": y[..., :old].mean((1, 2, 3)).var(-1),
            "answer": y[0, ..., :old].mean(),
            "links": x.astype(np.float16),
            "roles": y.astype(np.float16),
        } | differences(w, arm, x, y)
    return topology, seed, got


def differences(w: Net, arm: str, x: np.ndarray, y: np.ndarray) -> dict[tuple[str, str], Any]:
    """``x``: links of single lives (first experience x repeats x L and R x links), ``y``: roles
    (kinds x the same x units)."""
    old, got = w.n_grid - len(w.receptors), {}
    parts = [("links", x[None]), ("roles", y[..., :old])]
    for name, v in parts + [("roles_born", y[..., old:])] * (arm in WITH_BORN):
        got[name, "second"] = v[:, :, :, 0] - v[:, :, :, 1]
        if arm in LIVED:
            got[name, "first"] = (v[:, 0] - v[:, 1]).mean(2)
    return got


# --- numbers -------------------------------------------------------------------------------


def marks(w: Net, fields: list[Any], arm: str) -> dict[str, np.ndarray]:
    """Mean products of two differences with different noise, per part (links: summed over the
    links of the part; roles: mean over units, per role). Second experience: two repeats in the
    same lived field. First experience: two different draws of the first life."""
    part, out = part_of(w), {}
    split = np.array([part == k for k in range(len(PARTS))], dtype=float)
    for name in ("links", "roles", "roles_born"):
        if (name, "second") not in fields[0][arm]:
            continue
        d = np.array([f[arm][name, "second"] for f in fields])  # seeds x kinds x first x rep x n
        d = np.moveaxis(d, 1, 0)
        d = d.reshape(d.shape[0], -1, *d.shape[-2:])
        r = d.shape[2]
        pairs = (d.sum(2) ** 2 - (d**2).sum(2)) / (r * (r - 1))  # kinds x fields x n
        each = [pairs.mean(1)]
        if (name, "first") in fields[0][arm]:
            e = np.array([f[arm][name, "first"].mean(1) for f in fields])  # seeds x kinds x n
            s = len(e)
            each.append((e.sum(0) ** 2 - (e**2).sum(0)) / (s * (s - 1)))
        for which, v in zip(("second", "first"), each, strict=False):
            out[f"{name}_{which}"] = split @ v[0] if name == "links" else v.mean(-1)
    return out


def experiment(tops: list[int], seeds: list[int], repeats: int, arms: tuple[str, ...],
               workers: int) -> dict[str, Any]:  # fmt: skip
    raw: dict[str, Any] = {"wirings": tops, "seeds": seeds, "repeats": repeats, "arms": list(arms),
                           "marks": {}, "lives": {}}  # fmt: skip
    here: dict[int, dict[int, Any]] = {t: {} for t in tops}
    with Pool(workers) as pool:
        jobs = [(t, s, repeats, arms) for t in tops for s in seeds]
        for t, s, got in pool.imap_unordered(one_field, jobs):
            here[t][s] = got
            if len(here[t]) < len(seeds):
                continue
            fields = [here[t][x] for x in seeds]
            for arm in arms:
                for k, v in marks(wiring(t), fields, arm).items():
                    raw["marks"][t, arm, k] = v
                for k in ("start", "spread", "answer"):
                    raw["marks"][t, arm, k] = np.mean([f[arm][k] for f in fields], 0)
                for k in ("links", "roles"):
                    raw["lives"][t, arm, k] = np.array([f[arm][k] for f in fields])
            here[t] = dict.fromkeys(seeds)
            print(t, "done", flush=True)
    return raw


def sizes(m: dict[tuple[str, str], np.ndarray]) -> dict[str, np.ndarray]:
    """``m``: arm and kind -> draws x parts, means over the wirings of a draw. Draw 0 is the
    sample itself. ``second``: what the old units' inputs keep of the second experience, over the
    same in the young field. ``taken``: what the newborns' own inputs keep of it, over newborns
    in a young field. ``first``: what the old units' inputs still hold of the first experience,
    over the field to which nothing was done."""
    out: dict[str, np.ndarray] = {}
    unit = m["young", "spread"]

    def old(arm: str, which: str) -> np.ndarray:
        v = m[arm, f"links_{which}"]
        return v[:, 0] + v[:, 2]

    def role(arm: str, kind: str) -> np.ndarray:
        return (m[arm, kind] / unit).mean(1)

    for a in ARM_NAMES:
        if a != "young":
            out[f"links_second_{a}"] = old(a, "second") / old("young", "second")
            out[f"roles_second_{a}"] = role(a, "roles_second") / role("young", "roles_second")
        if a in LIVED[1:]:
            out[f"links_first_{a}"] = old(a, "first") / old("closed", "first")
            out[f"roles_first_{a}"] = role(a, "roles_first") / role("closed", "roles_first")
        if a in WITH_BORN and a != "young_born":
            out[f"links_taken_{a}"] = (m[a, "links_second"][:, 1]
                                       / m["young_born", "links_second"][:, 1])  # fmt: skip
            out[f"roles_taken_{a}"] = (role(a, "roles_born_second")
                                       / role("young_born", "roles_born_second"))  # fmt: skip
    # both experiences together: opening by swapping the old for the new leaves this as it was
    both = {a: out[f"links_second_{a}"] + out.get(f"links_first_{a}", 1.0) for a in LIVED}
    for a in ("born", "born_guarded"):
        out[f"links_both_{a}_minus_half"] = both[a] - both["half"]
    out |= {f"links_both_{a}": v for a, v in both.items()}
    for what in ("links", "roles"):
        for a in LIVED[1:]:
            out[f"{what}_opened_{a}"] = (out[f"{what}_second_{a}"]
                                         - out[f"{what}_second_closed"])  # fmt: skip
    return out


def numbers(raw: dict[str, Any]) -> tuple[Any, Any]:
    tops = raw["wirings"]
    idx = np.random.default_rng(6).integers(0, len(tops), (4000, len(tops)))
    idx = np.concatenate([np.arange(len(tops))[None], idx])
    every: dict[tuple[str, str], np.ndarray] = {}
    for _, arm, kind in raw["marks"]:
        every[arm, kind] = np.array([raw["marks"][t, arm, kind] for t in tops])
    m: dict[str, float] = {}
    for k, v in sizes({k: v[idx].mean(1) for k, v in every.items()}).items():
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m |= {k: float(v[0]), f"{k}_low": float(low), f"{k}_high": float(high)}
    for a in ARM_NAMES:
        before, use = every[a, "start"].mean(0)
        m |= {f"answer_before_{a}": float(before), f"use_before_{a}": float(use),
              f"answer_after_{a}": float(every[a, "answer"].mean())}  # fmt: skip
    plain = {str(t): {f"{a}_{k}": v[i].tolist() for (a, k), v in every.items()}
             for i, t in enumerate(tops)}  # fmt: skip
    return plain, m | {f"line_{k}": float(v) for k, v in lines(m).items()}


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    out = {"0_the_time_is_over": m["links_second_closed_high"] < 0.5}
    for a in LIVED[1:]:
        out[f"1_opened_{a}"] = m[f"links_opened_{a}_low"] > 0
        out[f"2_half_open_{a}"] = m[f"links_second_{a}_low"] > 0.5
        out[f"3_first_kept_{a}"] = m[f"links_first_{a}_low"] > 0.8
        out[f"3b_first_lost_{a}"] = m[f"links_first_{a}_high"] < 1
        out[f"4_open_and_kept_{a}"] = out[f"2_half_open_{a}"] and out[f"3_first_kept_{a}"]
    for a in ("born", "born_guarded"):
        out[f"5_newborns_take_half_{a}"] = m[f"links_taken_{a}_low"] > 0.5
        out[f"5b_newborns_take_as_young_{a}"] = m[f"links_taken_{a}_low"] > 0.8
        out[f"6_more_than_a_swap_{a}"] = m[f"links_both_{a}_minus_half_low"] > 0
    return out


def save(path: Path, raw: dict[str, Any]) -> None:
    plain = {k: raw[k] for k in ("wirings", "seeds", "repeats", "arms")}
    flat = {"|".join(map(str, k)): np.asarray(v) for k, v in raw["marks"].items()}
    np.savez_compressed(path, plain=json.dumps(plain), **flat)
    lives = {"|".join(map(str, k)): v for k, v in raw.get("lives", {}).items()}
    np.savez_compressed(path.with_name("lives.npz"), **lives)


def lives_differ(path: Path, raw: dict[str, Any]) -> float:
    """How far the numbers counted again from single lives (kept in half precision) are from
    those counted from the marks, at most."""
    z, again = np.load(path.with_name("lives.npz")), raw | {"marks": dict(raw["marks"])}
    for t in raw["wirings"]:
        w = wiring(t)
        for arm in raw["arms"]:
            x, y = (z[f"{t}|{arm}|{k}"].astype(float) for k in ("links", "roles"))
            fields = [{arm: differences(w, arm, a, b)} for a, b in zip(x, y, strict=True)]
            for k, v in marks(w, fields, arm).items():
                again["marks"][t, arm, k] = v
    (_, a), (_, b) = numbers(raw), numbers(again)
    return max(abs(a[k] - b[k]) for k in a if not k.endswith(("_low", "_high")))


def load(path: Path) -> dict[str, Any]:
    z = np.load(path)
    raw: dict[str, Any] = json.loads(str(z["plain"])) | {"marks": {}}
    for name in z.files:
        if name != "plain":
            t, arm, kind = name.split("|")
            raw["marks"][int(t), arm, kind] = z[name]
    return raw


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(8201, 8225)))
    ap.add_argument("--seeds", type=int, nargs="+", default=[93_000, 93_002, 93_004])
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--check", action="store_true", help="recalculate from the raw file")
    args = ap.parse_args()
    path = args.out / "raw.npz"
    if args.check:
        _, m = numbers(load(path))
        old = json.loads((args.out / "result.json").read_text())["metrics"]
        bad = [k for k in m if not np.isclose(m[k], old[k], atol=1e-6, equal_nan=True)]
        print(f"{len(m)} numbers, {len(bad)} differ", bad[:5])
        print("from single lives: off by at most", round(lives_differ(path, load(path)), 5))
        raise SystemExit(bool(bad))
    start = time.time()
    args.out.mkdir(parents=True, exist_ok=True)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                            text=True).stdout.strip()  # fmt: skip
    save(path, experiment(args.wirings, args.seeds, args.repeats, ARM_NAMES, args.workers))
    raw = load(path)
    values, m = numbers(raw)
    result = {
        "schema": "sparkbrain-result/1", "theme": THEME, "agent": "claude-duet",
        "command": f"python research/{THEME}/code/reopen.py " + " ".join(sys.argv[1:]),
        "commit": commit, "seeds": raw["seeds"], "wirings": raw["wirings"],
        "config": {"repeats": raw["repeats"], "later_minutes": LATER, "parts": PARTS,
                   "seconds_after_first": AFTER_FIRST, "newborns": 2 * KINDS},
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": values, "raw": [shown(path), shown(path.with_name("lives.npz"))],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
