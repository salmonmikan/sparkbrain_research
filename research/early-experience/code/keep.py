"""early-experience, experiment 9: which unit should give its seat, so that a rare experience stays?

    python code/keep.py --out results/exp9        (from research/early-experience)

The field of experiment 8 with 12 seats for newborn units and eight experiences of 2 minutes with
160 seconds of even input after each. Six units are born at the start of every experience but the
first, so every rule is under the same pressure; from the fourth experience on each birth takes a
seat, and only the rule that picks it differs. The rare experience is the fourth of
L L L R L L L L, the late one the last of L L L L L L L R (and the mirror images). ``fresh``: lives
that end after L L L R. Plan and lines: ../notes/exp9_plan_20261231.md.
"""

from __future__ import annotations

import argparse
import copy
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
    net,
    owner,
    shown,
    totals,
)
from field import Newborns  # noqa: E402
from lab import inner  # noqa: E402
from notice import EARLY_MS, LONG, TURN, Notice, load, pokes, save  # noqa: E402
from supply import PER_BIRTH, born  # noqa: E402

SEATS = 12
TIMES = 8
MOST = 48  # places for newborns; a life has 42 births
SAME = 3  # experiences before the rare one
RARE, LATE = [0, 0, 0, 1, 0, 0, 0, 0], [0, 0, 0, 0, 0, 0, 0, 1]
ROWS = np.array([RARE, LATE, [1 - x for x in RARE], [1 - x for x in LATE]])
FRESH = ROWS[[0, 2], : SAME + 1]
PAIRS = np.array([[0, 0], [0, 1], [1, 0], [1, 1]])  # which way every unit leans
BATCHES = (0, 12, 36)  # places whose leaning is measured; ``roomy`` has the rare and late here
YOUNG = LONG  # pokes: a unit younger than one experience is not judged
RULES = (
    "oldest",  # as in experiment 8
    "lot",
    "count",  # the field's own count of uses on the links into it is lowest
    "idle",  # it fired least, in a fading average over one turn (280 s)
    "least",  # its links moved least since its birth
    "alike",  # what it fires goes most with what the other seats fire
    "tag",  # the field was least unusual while it was young
    "told",  # the oldest that was not born for the rare side (told from outside)
    "roomy",  # no limit: every unit keeps its seat
)
MAIN = ("oldest", "lot", "count", "idle", "least", "tag", "roomy")


@lru_cache(maxsize=4)
def wiring(topology: int) -> Net:
    """The grid and newborns of ``supply``, with a seat for every birth a life can earn."""
    w = net(topology)
    rng = np.random.default_rng([topology, 5])
    pool = np.array([u for u in range(16, 80) if w.excit[u]])
    src, dst = [], []
    for _ in range(MOST // 2):
        s = rng.choice(pool, 12, replace=False)
        src.append(tuple(map(int, s)))
        free = np.setdiff1d(np.arange(16, w.n), s)
        dst.append(tuple(map(int, rng.choice(free, 6, replace=False))))
    total = np.median(totals(w, w.w)[inner(w)])
    return net(topology, 3.0, Newborns(tuple(src), tuple(dst), float(total / 12), 0.66))


class Life:
    """A field that lives turn by turn. ``at``: the pokes before which a unit is born; ``rule``
    picks its seat."""

    times, most = TIMES, MOST  # experiences; the length of the list of births

    def __init__(self, w: Net, noise: int, rule: str, topology: int, at: np.ndarray):
        ms = SETTLE_MS + self.times * TURN * EVERY_MS + LATER * MINUTE  # all lives draw one noise
        self.f, self.w, self.noise, self.at, self.rule = (
            Field(w, noise, ms, ARMS["both"]), w, noise, at, rule)  # fmt: skip
        s = self.f.state()
        s.w[(w.src >= w.n_grid) | (w.dst >= w.n_grid)] = 0.0  # not born yet
        self.f.load(s)
        self.f.mute(np.arange(w.n_grid, w.n))
        self.f.run(SETTLE_MS)
        self.order = np.random.default_rng([topology, 11]).permutation(SEATS)
        self.dice = np.random.default_rng([topology, noise, 12])
        self.now = 0
        self.births: list[tuple[int, int]] = []
        self.notice = Notice(w.n_grid)
        n = w.n - w.n_grid
        self.since, self.rate, self.tag = np.full(n, -1), np.zeros(n), np.zeros(n)
        self.fired = np.zeros((TURN * self.times, n), dtype=np.int16)
        self.odd = np.zeros(n, dtype=bool)  # born for the side the life did not begin with
        self.first, self.right = -1, -1

    def twin(self, rule: str) -> Life:
        other = copy.copy(self)
        other.rule = rule
        other.f, other.notice = self.f.clone(), copy.deepcopy(self.notice)
        other.dice = copy.deepcopy(self.dice)
        other.births = list(self.births)
        for k in ("since", "rate", "tag", "fired", "odd"):
            setattr(other, k, getattr(self, k).copy())
        return other

    def into(self, seat: int) -> np.ndarray:
        w = self.w
        return w.in_idx[w.in_ptr[w.n_grid + seat] : w.in_ptr[w.n_grid + seat + 1]]

    def uses(self) -> np.ndarray:
        use = self.f.use()
        return np.array([use[self.into(s)].sum() for s in range(SEATS)], dtype=float)

    def moved(self) -> np.ndarray:
        """How far each seat's inputs, as shares, are from those at its birth."""
        now, out = self.f.state().w, np.zeros(SEATS)
        for s in range(SEATS):
            a, b = now[self.into(s)], self.w.w[self.into(s)]
            out[s] = np.abs(a / max(a.sum(), 1e-9) - b / b.sum()).sum()
        return out

    def alikeness(self) -> np.ndarray:
        """Mean correlation of what a seat fired with the other seats, over the last turn or
        the time both were there."""
        out = np.zeros((SEATS, SEATS))
        for a in range(SEATS):
            for b in range(a):
                x = self.fired[max(self.since[a], self.since[b], self.now - TURN) : self.now]
                x = x[:, [a, b]].astype(float)
                x = x - x.mean(0) if len(x) else np.zeros((1, 2))
                size = np.sqrt((x**2).sum(0)).prod()
                out[a, b] = out[b, a] = (x[:, 0] * x[:, 1]).sum() / size if size > 0 else 0.0
        return out.sum(0) / (SEATS - 1)

    def seat(self) -> int:
        n = len(self.births)
        if self.rule.isdigit():  # a batch of ``PAIRS``
            return int(self.rule) + n
        if n < SEATS:
            return int(self.order[n])
        if self.rule == "roomy":
            return n
        since = self.since[:SEATS]
        if self.rule == "told":
            return int(np.argmin(since + 10**6 * self.odd[:SEATS]))
        score = {"oldest": lambda: since.astype(float), "lot": lambda: self.dice.random(SEATS),
                 "count": self.uses, "idle": lambda: self.rate[:SEATS].copy(),
                 "least": self.moved, "alike": lambda: -self.alikeness(),
                 "tag": lambda: self.tag[:SEATS].copy()}[self.rule]()  # fmt: skip
        young = self.now - since < YOUNG
        return int(np.argmin(since if young.all() else np.where(young, np.inf, score)))

    def birth(self, seat: int) -> None:
        w = self.w
        there = w.n_grid + np.unique([s for _, s in self.births]).astype(int)
        born(self.f, np.array([w.n_grid + seat]), there, False)
        self.births.append((self.now, seat))
        self.since[seat], self.rate[seat] = self.now, 0.0
        self.tag[seat] = 0.0
        self.odd[seat] = self.right != self.first

    def places(self, k: int, right: int) -> Any:
        return pokes(self.noise, k, right)

    def turn(self, k: int, right: int) -> None:
        self.first = right if self.first < 0 else self.first
        for i, place in enumerate(self.places(k, right)):
            self.right = right if i < LONG else self.first
            for _ in range(int((self.at == self.now).sum())):
                self.birth(self.seat())
            self.f.poke(place)
            early = self.f.run(EARLY_MS)
            full = early + self.f.run(EVERY_MS - EARLY_MS)
            self.fired[self.now] = full[self.w.n_grid :]
            age = np.minimum(self.now - self.since + 1, TURN)
            self.rate += (self.fired[self.now] - self.rate) / age
            far, _ = self.notice(early[: self.w.n_grid].copy())
            fresh = (self.since >= 0) & (self.now - self.since < YOUNG)
            self.tag[fresh] += far / max(self.notice.usual, 1e-9) / YOUNG
            self.now += 1

    def end(self) -> Any:
        """After the last minutes the shares of the inputs of the newborns; the births (-1:
        none); per seat what the rules look at."""
        looks = np.array([self.rate[:SEATS], self.moved(), self.alikeness(), self.tag[:SEATS]])
        even(self.f, self.noise, LATER)
        w, s = self.w, self.f.state()
        links = s.w[w.in_idx] / np.maximum(totals(w, s.w), 1e-9)[owner(w)]
        out = np.full((self.most, 2), -1)
        out[: len(self.births)] = np.array(self.births).reshape(-1, 2)
        return links[owner(w) >= w.n_grid].astype(np.float16), out, looks


def one_seed(job: tuple[int, int, tuple[str, ...]]) -> Any:
    """Lives that begin alike share a field until they part: here all rules until the 13th birth,
    which is the first of the fourth experience."""
    topology, noise, rules = job
    w, pairs, ends = wiring(topology), {}, {}
    at = np.repeat(TURN * np.arange(1, TIMES), PER_BIRTH)
    for first in (0, 1):
        one = Life(w, noise, "", topology, np.full(SEATS, TURN))
        one.turn(0, first)
        for k in BATCHES:
            for right in (0, 1):
                here = one.twin(str(k))
                here.turn(1, right)
                pairs[k, first, right] = here.end()[0]
        start = Life(w, noise, "", topology, at)
        for k in range(SAME):
            start.turn(k, first)
        for rule in rules:
            usual, rare = start.twin(rule), start.twin(rule)
            rare.turn(SAME, 1 - first)
            if rule == rules[0]:
                ends["fresh", first] = rare.twin(rule).end()
            for k in range(SAME + 1, TIMES):
                rare.turn(k, first)
            ends[rule, 0, first] = rare.end()
            for k in range(SAME, TIMES - 1):
                usual.turn(k, first)
            usual.turn(TIMES - 1, 1 - first)
            ends[rule, 1, first] = usual.end()
    got = {"pairs": (np.array([[pairs[k, a, b] for a, b in PAIRS] for k in BATCHES]),)}
    order = {"fresh": [("fresh", 0), ("fresh", 1)]} | {
        rule: [(rule, late, first) for first in (0, 1) for late in (0, 1)] for rule in rules
    }
    for arm, keys in order.items():
        got[arm] = tuple(np.array(v) for v in zip(*(ends[k] for k in keys), strict=True))
    return topology, noise, got


def experiment(
    tops: list[int], seeds: list[int], rules: list[str], workers: int, parts: Path | None = None
) -> Any:
    """``parts``: a folder for what is done, so that a stopped run can go on."""
    raw: dict[str, Any] = {"wirings": tops, "seeds": seeds, "lives": {}}
    if parts:
        parts.mkdir(parents=True, exist_ok=True)
    for f in sorted(parts.glob("*.npz")) if parts else []:
        raw["lives"] |= load(f)["lives"]
    with Pool(workers) as pool:
        jobs = [
            (t, s, tuple(rules)) for t in tops for s in seeds if (t, s, "fresh") not in raw["lives"]
        ]
        for n, (t, s, got) in enumerate(pool.imap_unordered(one_seed, jobs)):
            done = {(t, s, arm): v for arm, v in got.items()}
            raw["lives"] |= done
            if parts:
                save(parts / f"{t}_{s}.npz", {"wirings": [t], "seeds": [s], "lives": done})
            print(n + 1, "of", len(jobs), flush=True)
    return raw


# --- numbers -------------------------------------------------------------------------------


def leans(unit: np.ndarray, pairs: np.ndarray) -> tuple[np.ndarray, float]:
    """``pairs``: seeds x batches x four lives x links into newborns, a batch being the 12 units
    born in it. For every seed which way the links turn with the experience after the birth (L
    minus R), from the lives with the other noises; and what a unit of the first batch holds."""
    turn = PAIRS[:, 1]
    way = pairs[:, :, turn == 0].mean(2) - pairs[:, :, turn == 1].mean(2)
    batch = np.array([BATCHES.index(k) if k in BATCHES else 0 for k in unit // SEATS * SEATS])
    way = way[:, batch, np.arange(len(unit))] * np.isin(unit // SEATS * SEATS, BATCHES)
    other = (way.sum(0) - way) / (len(way) - 1)
    return other, float((way * other)[:, unit < SEATS].sum(1).mean() / SEATS)


def held(unit: np.ndarray, other: np.ndarray, rows: np.ndarray, links: np.ndarray,
         births: np.ndarray) -> np.ndarray:  # fmt: skip
    """``links``: seeds x rows x links into newborns, ``births``: seeds x rows x n x 2. For every
    row and experience: the births for it, those of them still in their seats at the end, and
    what these hold of it."""
    out = np.zeros((*rows.shape, 3))
    for s in range(len(links)):
        for n, worlds in enumerate(rows):
            along = np.bincount(unit, links[s, n] * other[s], MOST)
            mine = births[s, n][births[s, n, :, 0] >= 0]
            turn = 1 + (mine[:, 0] - LONG) // TURN
            np.add.at(out[n, :, 0], turn, 1)
            for seat in np.unique(mine[:, 1]):
                k = turn[np.flatnonzero(mine[:, 1] == seat)[-1]]
                out[n, k, 1:] += 1, 2 * along[seat] * (1 if worlds[k] == 0 else -1)
    return out / len(links)


def one_wiring(w: Net, got: dict[str, Any]) -> dict[str, np.ndarray]:
    """``got``: arm -> links and births, seeds x rows x ..."""
    unit = w.dst[w.in_idx] - w.n_grid
    unit = unit[unit >= 0]
    other, one = leans(unit, got["pairs"][0].astype(float))
    return {a: held(unit, other, FRESH if a == "fresh" else ROWS, v[0].astype(float), v[1])
            for a, v in got.items() if a != "pairs"} | {"one": np.array(one)}  # fmt: skip


def sizes(m: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """``m``: arm -> draws x rows x experiences x 3, means over the wirings of a draw."""
    out = {"fresh_held": m["fresh"][:, :, SAME, 2].mean(1) / m["one"]}
    rules = [a for a in m if a not in ("fresh", "one")]
    for a in rules:
        for name, rows, k in (("rare", [0, 2], SAME), ("late", [1, 3], TIMES - 1)):
            v = m[a][:, rows, k].mean(1)
            out[f"{name}_left_{a}"], out[f"{name}_held_{a}"] = v[:, 1], v[:, 2] / m["one"]
        out[f"rare_over_fresh_{a}"] = out[f"rare_held_{a}"] / out["fresh_held"]
    for a in rules:
        for b in ("oldest", "lot"):
            if a != b and b in rules:
                for x in ("rare", "late"):
                    out[f"{x}_{a}_minus_{b}"] = out[f"{x}_held_{a}"] - out[f"{x}_held_{b}"]
        if "oldest" in rules:
            out[f"late_{a}_over_oldest"] = out[f"late_held_{a}"] / out["late_held_oldest"]
    return out


def numbers(raw: dict[str, Any]) -> tuple[Any, Any]:
    tops, seeds = raw["wirings"], raw["seeds"]
    arms = list(dict.fromkeys(a for _, _, a in raw["lives"]))
    each = [one_wiring(wiring(t), {a: [np.array([raw["lives"][t, s, a][i] for s in seeds])
                                       for i in range(1 if a == "pairs" else 2)] for a in arms})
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
    """The lines of the plan, fixed before the run (those whose rules were run)."""
    plan = (
        ("1_kept_better_than_by_lot", "rare_tag_minus_lot_low", 1),
        ("2_mostly_kept", "rare_over_fresh_tag_low", 0.5),
        ("3_least_used_throws_it_away", "rare_left_count_high", 1),
        ("3b_least_firing_throws_it_away", "rare_left_idle_high", 1.5),
        ("4_new_still_taken_in", "late_held_tag_low", 3),
        ("4b_as_well_as_oldest", "late_tag_over_oldest_low", 0.7),
    )
    return {
        name: m[key] > x if key.endswith("_low") else m[key] < x
        for name, key, x in plan
        if key in m
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(12_101, 12_137)))
    ap.add_argument("--seeds", type=int, nargs="+", default=[101_001, 101_002])
    ap.add_argument("--rules", nargs="+", default=list(MAIN), choices=RULES)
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
        "command": f"python research/{THEME}/code/keep.py " + " ".join(sys.argv[1:]),
        "commit": commit, "seeds": raw["seeds"], "wirings": raw["wirings"],
        "config": {"rows": ROWS.tolist(), "seats": SEATS, "rules": args.rules},
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": values, "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
