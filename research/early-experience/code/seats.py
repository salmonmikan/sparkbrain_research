"""early-experience, experiment 8: a fixed number of seats. Does a field that gives the seat of its
oldest newborn to the next one go on taking in what is new, and what does it still hold?

    python code/seats.py --out results/exp8        (from research/early-experience)

Six experiences of 2 minutes with 160 seconds of even input after each, 4 minutes of even input at
the end. 12 seats for newborn units; when all are taken a birth takes the seat of the oldest. One
birth is earned every 47 seconds from the end of the first experience on. ``regular`` spends each
as it comes. ``noticed`` saves up to six and spends them while the field's own firing is unlike
usual (as in experiments 6 and 7). ``stop``: like ``regular`` until the seats are taken, then none.
The rare experience is the third of L L R L L L, the late one the last of L L L L L R (and the
mirror images). ``fresh``: lives that end after L L R, where most seats have their first unit.
Plan and lines: ../notes/exp8_plan_20261231.md.
"""

from __future__ import annotations

import argparse
import copy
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

from early import (  # noqa: E402
    ARMS,
    EVERY_MS,
    LATER,
    MINUTE,
    ROOT,
    SETTLE_MS,
    THEME,
    Field,
    Net,
    even,
    owner,
    shown,
    totals,
)
from notice import BORN, EARLY_MS, LONG, SPAN, TURN, Notice, load, pokes, save  # noqa: E402
from supply import born, wiring  # noqa: E402

SEATS = 12
SAVED = 6  # births ``noticed`` can save up
TIMES = 6
GAP = SPAN / BORN  # pokes between two births, as in experiments 6 and 7
RARE, LATE, SAME = [0, 0, 1, 0, 0, 0], [0, 0, 0, 0, 0, 1], [0] * TIMES
ROWS = np.array([RARE, LATE, SAME])
ROWS = np.concatenate([ROWS, 1 - ROWS])
FRESH = np.array([[0, 0, 1], [1, 1, 0]])
PAIRS = np.array([[0, 0], [0, 1], [1, 0], [1, 1]])  # which way every unit leans
ARM_NAMES = ("regular", "noticed", "stop")
SHORT = ("fresh_regular", "fresh_noticed")


def earned(topology: int, turns: int) -> np.ndarray:
    """From which poke on each birth is earned (one phase for each wiring), until the last
    experience is over."""
    phase = np.random.default_rng([topology, 9]).random()
    at = LONG + np.floor(GAP * (phase + np.arange(BORN * TIMES))).astype(int)
    return at[at < LONG + TURN * (turns - 1)]


class Life:
    """A field that lives turn by turn. ``at``: the pokes before which a unit is born, None: when
    the field notices. ``births``: poke and seat of every birth."""

    def __init__(
        self,
        w: Net,
        noise: int,
        turns: int,
        at: np.ndarray | None,
        topology: int,
    ):
        ms = SETTLE_MS + turns * TURN * EVERY_MS + LATER * MINUTE
        self.f, self.w, self.noise, self.at = Field(w, noise, ms, ARMS["both"]), w, noise, at
        s = self.f.state()
        s.w[(w.src >= w.n_grid) | (w.dst >= w.n_grid)] = 0.0  # not born yet
        self.f.load(s)
        self.f.mute(np.arange(w.n_grid, w.n))
        self.f.run(SETTLE_MS)
        self.order = np.random.default_rng([topology, 11]).permutation(SEATS)
        self.earned, self.saved, self.now = earned(topology, turns), 0, 0
        self.last = LONG + TURN * (turns - 1)  # no birth after the last experience
        self.births: list[tuple[int, int]] = []
        self.notice, self.unusual = Notice(w.n_grid), False

    def twin(self) -> Life:
        other = copy.copy(self)
        other.f, other.notice = self.f.clone(), copy.deepcopy(self.notice)
        other.births = list(self.births)
        return other

    def birth(self) -> None:
        """The seats are given in one order, over and over: an empty one, or that of the oldest."""
        seat = int(self.order[len(self.births) % SEATS])
        there = self.w.n_grid + np.unique([s for _, s in self.births]).astype(int)
        born(self.f, np.array([self.w.n_grid + seat]), there, False)
        self.births.append((self.now, seat))

    def turn(self, k: int, right: int) -> None:
        for place in pokes(self.noise, k, right):
            if self.at is not None:
                for _ in range(int((self.at == self.now).sum())):
                    self.birth()
            else:
                self.saved = min(SAVED, self.saved + int((self.earned == self.now).sum()))
                if self.unusual and self.saved and self.now < self.last:
                    self.birth()
                    self.saved -= 1
            self.f.poke(place)
            answer = self.f.run(EARLY_MS)[: self.w.n_grid].copy()
            self.f.run(EVERY_MS - EARLY_MS)
            _, self.unusual = self.notice(answer)
            self.now += 1

    def end(self) -> Any:
        """After the last minutes the shares of the inputs of all units; the births (-1: none)."""
        even(self.f, self.noise, LATER)
        w, s = self.w, self.f.state()
        links = (s.w[w.in_idx] / np.maximum(totals(w, s.w), 1e-9)[owner(w)]).astype(np.float16)
        out = np.full((BORN * TIMES, 2), -1)
        out[: len(self.births)] = np.array(self.births).reshape(-1, 2)
        return links, out


def lives(w: Net, noise: int, rows: np.ndarray, at: Any, topology: int) -> Any:
    """Every row; rows that begin alike share a field until they part."""
    ends: dict[tuple[int, ...], Any] = {}

    def go_on(so_far: Life, past: tuple[int, ...]) -> None:
        if len(past) == rows.shape[1]:
            ends[past] = so_far.end()
            return
        ways = sorted({int(r[len(past)]) for r in rows if tuple(r[: len(past)]) == past})
        for n, right in enumerate(ways, 1):
            here = so_far if n == len(ways) else so_far.twin()
            here.turn(len(past), right)
            go_on(here, (*past, right))

    go_on(Life(w, noise, rows.shape[1], at, topology), ())
    return tuple(np.array(v) for v in zip(*(ends[tuple(map(int, r))] for r in rows), strict=True))


def one_seed(job: tuple[int, int]) -> Any:
    topology, noise = job
    w, at = wiring(topology), earned(topology, TIMES)
    got = {
        "pairs": lives(w, noise, PAIRS, np.full(SEATS, TURN), topology),
        "regular": lives(w, noise, ROWS, at, topology),
        "noticed": lives(w, noise, ROWS, None, topology),
        "stop": lives(w, noise, ROWS, at[:SEATS], topology),
        "fresh_regular": lives(w, noise, FRESH, earned(topology, 3), topology),
        "fresh_noticed": lives(w, noise, FRESH, None, topology),
    }
    return topology, noise, got


def experiment(tops: list[int], seeds: list[int], workers: int) -> dict[str, Any]:
    raw: dict[str, Any] = {"wirings": tops, "seeds": seeds, "lives": {}}
    with Pool(workers) as pool:
        jobs = [(t, s) for t in tops for s in seeds]
        for n, (t, s, got) in enumerate(pool.imap_unordered(one_seed, jobs)):
            for arm, v in got.items():
                raw["lives"][t, s, arm] = v
            print(n + 1, "of", len(jobs), flush=True)
    return raw


# --- numbers -------------------------------------------------------------------------------


def leans(w: Net, pairs: np.ndarray) -> np.ndarray:
    """``pairs``: seeds x four lives x links into newborns. For every seed, which way the links
    turn with the experience after the birth (L minus R), from the lives with the other noises;
    and what one unit holds along it (the mean over the seats)."""
    way = np.array([(x[PAIRS[:, 1] == 0].mean(0) - x[PAIRS[:, 1] == 1].mean(0)) for x in pairs])
    return (way.sum(0) - way) / (len(way) - 1), way


def held(
    unit: np.ndarray, other: np.ndarray, rows: np.ndarray, links: np.ndarray, births: np.ndarray
) -> np.ndarray:
    """``links``: seeds x rows x links into newborns, ``births``: seeds x rows x n x 2. For every
    row and experience: all births for it (in it or in the rest before it), those of them still
    in their seats at the end, and what these hold of it."""
    out = np.zeros((*rows.shape, 3))
    for s in range(len(links)):
        for n, worlds in enumerate(rows):
            along = np.bincount(unit, links[s, n] * other[s], SEATS)
            mine = births[s, n][births[s, n, :, 0] >= 0]
            turn = 1 + (mine[:, 0] - LONG) // TURN
            np.add.at(out[n, :, 0], turn, 1)
            for seat in np.unique(mine[:, 1]):
                k = turn[np.flatnonzero(mine[:, 1] == seat)[-1]]
                out[n, k, 1:] += 1, 2 * along[seat] * (1 if worlds[k] == 0 else -1)
    return out / len(links)


def one_wiring(w: Net, got: dict[str, Any]) -> dict[str, np.ndarray]:
    """``got``: arm -> links and births, seeds x rows x ...; ``one``: what a unit of ``pairs``,
    born at the start of an experience, holds of it."""
    unit = w.dst[w.in_idx] - w.n_grid
    new = (unit >= 0) & (unit < SEATS)
    other, way = leans(w, got["pairs"][0][..., new].astype(float))
    out = {
        a: held(unit[new], other, FRESH if a in SHORT else ROWS,
                got[a][0][..., new].astype(float), got[a][1])
        for a in (*ARM_NAMES, *SHORT)
    }  # fmt: skip
    return out | {"one": np.array((way * other).sum(1).mean() / SEATS)}


def sizes(m: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """``m``: arm -> draws x rows x experiences x 3, means over the wirings of a draw."""
    out: dict[str, np.ndarray] = {}
    rare, late, same = [0, 3], [1, 4], [2, 5]
    for a in ARM_NAMES:
        v = m[a].copy()
        v[..., 2] /= m["one"][:, None, None]
        for name, rows, k in (("rare", rare, 2), ("late", late, 5), ("same_last", same, 5),
                              ("same_third", same, 2)):  # fmt: skip
            for i, what in enumerate(("born", "left", "held")):
                out[f"{name}_{what}_{a}"] = v[:, rows, k, i].mean(1)
        out[f"born_after_rare_{a}"] = v[:, rare][:, :, 3:, 0].sum(2).mean(1)
        out[f"born_{a}"] = v[..., 0].sum(2).mean(1)
        out[f"rare_kept_seats_{a}"] = out[f"rare_left_{a}"] / out[f"rare_born_{a}"]
    for a in ("regular", "noticed"):
        v = m[f"fresh_{a}"][:, :, 2].mean(1)
        out[f"fresh_born_{a}"], out[f"fresh_held_{a}"] = v[:, 0], v[:, 2] / m["one"]
        out[f"late_over_fresh_{a}"] = out[f"late_held_{a}"] / out[f"fresh_held_{a}"]
        out[f"rare_over_fresh_{a}"] = out[f"rare_held_{a}"] / out[f"fresh_held_{a}"]
    for name in ("rare", "late"):
        out[f"{name}_noticed_minus_regular"] = (
            out[f"{name}_held_noticed"] - out[f"{name}_held_regular"]
        )
    return out


def numbers(raw: dict[str, Any]) -> tuple[Any, Any]:
    tops, seeds = raw["wirings"], raw["seeds"]
    each = [one_wiring(wiring(t), {a: [np.array([raw["lives"][t, s, a][i] for s in seeds])
                                       for i in (0, 1)] for a in ("pairs", *ARM_NAMES, *SHORT)})
            for t in tops]  # fmt: skip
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
    """The lines of the plan, fixed before the run."""
    return {
        "1_still_open": m["late_held_noticed_low"] > 3,
        "2_as_open_as_with_first_seats": m["late_over_fresh_noticed_low"] > 0.7,
        "3_more_than_regular": m["late_noticed_minus_regular_low"] > 1,
        "4_rare_outlasts_regular": m["rare_noticed_minus_regular_low"] > 1,
        "4b_rare_mostly_lost": m["rare_over_fresh_noticed_high"] < 0.5,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(8701, 8725)))
    ap.add_argument("--seeds", type=int, nargs="+", default=[98_001, 98_002, 98_003])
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
        "command": f"python research/{THEME}/code/seats.py " + " ".join(sys.argv[1:]),
        "commit": commit, "seeds": raw["seeds"], "wirings": raw["wirings"],
        "config": {"rows": ROWS.tolist(), "seats": SEATS, "saved": SAVED},
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": values, "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
