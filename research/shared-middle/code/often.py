"""Experiment 6: what follows the shared middle changes again and again. Does the field follow?

    python research/shared-middle/code/often.py --out DIR --topology 15260
    python research/shared-middle/code/often.py --out DIR --check       # recompute from raw
    python research/shared-middle/code/often.py --out DIR --across ROOT # all wirings in ROOT

A -> M -> B and C -> M -> D are taught as in experiment 4, and then A -> M -> D and C -> M -> B and
the first two in turn, five changes, each time four times as long. "own" is the end of the *first*
orders throughout: a lead below zero is right after an odd change, above zero after an even one.

  move  a set whose target failed to come 3 times in a row at its own cue lets go of it and passes
        on, once, to what came instead (experiment 5's rule, let_go.py)
  keep  a set passes on once and never lets go

Each life is read after every part (move0 is before the first change), in a copy of its weights;
the field itself rests for a second and goes on. Raw data hold only the firing of the two ends in
the time that is counted. Lines: ../notes/exp6_plan_20270101.md.
"""

from __future__ import annotations

from collections.abc import Iterator
from multiprocessing import Pool
from typing import Any

import base

# isort: split
import amount
import changed
import crossing
import given
import grow
import let_go
import made
import numpy as np
import order
import pairs

CHANGES, TIMES = 5, 4  # each change is taught so many times as long as the first orders
READ = {"move": range(CHANGES + 1), "keep": (1, CHANGES - 1, CHANGES)}
KINDS = tuple(f"{how}{n}" for how, ns in READ.items() for n in ns)
JUDGED = ("follows", "swings", "by_letting_go", "no_worse")
LEVEL, MARGIN = 1 - 0.05 / len(JUDGED), 0.05
_plain = changed._teach  # pairs.teach as it was before these modules changed it


def lessons(seed: int, taught: list[Any], changes: int) -> list[Any]:
    """What is taught, in order. The first two changes are those of back.py (back4)."""
    first = [taught[int(np.argmax(base.turns(seed) == k))] for k in (0, 1)]
    out = list(taught)
    for n in range(changes):
        orders = first if n % 2 else changed._later
        start = seed + (9500 if n % 2 else 500) + 18000 * (n // 2)
        out += [orders[k] for i in range(TIMES) for k in base.turns(start + 1000 * i)]
    return out


class Parts:
    """The lessons of one life. After each part the field rests, and its weights are kept."""

    live: Any = None
    sets: Any = None

    def __init__(self, lessons: list[Any], first: int, later: int) -> None:
        self.lessons, self.ends = lessons, range(first, len(lessons) + 1, later)
        self.kept: list[tuple[Any, ...]] = []

    def __len__(self) -> int:  # what the noise is drawn for: the lessons and the rests between
        return len(self.lessons) + len(self.ends) * -(-order.REST_MS // order.EVERY_MS)

    def __iter__(self) -> Iterator[Any]:
        for n, pokes in enumerate(self.lessons):
            if n in self.ends:
                self.keep()
            yield pokes
        self.keep()

    def keep(self) -> None:
        self.live.run(order.REST_MS)
        weights = np.array(self.live._get()[0], copy=True)
        cells = np.array(self.sets.sets, int).reshape(-1, self.sets.rule.size)
        whence = np.array(self.sets.whence, int).reshape(-1, 2)
        self.kept.append((weights, grow.born(self.live), cells, whence))


class Watched(let_go.LetGo):
    parts: Any = None

    def __post_init__(self) -> None:
        super().__post_init__()
        if Watched.parts is not None:
            Watched.parts.live, Watched.parts.sets = self.live, self


def grown(seed: int, topology: int, taught: list[Any], rule: Any) -> list[tuple[Any, ...]]:
    """What pairs.teach gives, after every part of the life."""
    parts = Watched.parts = Parts(lessons(seed, taught, CHANGES), len(taught), TIMES * len(taught))
    learned = _plain(seed, topology, parts, rule)[0]
    Watched.parts = None
    keys = list(learned)
    return [(dict(zip(keys, w[: len(keys)], strict=True)), *rest) for w, *rest in parts.kept]


def life(args: tuple[Any, ...]) -> list[tuple[np.ndarray, np.ndarray]]:
    """made.life for every part that is read of one life, which is lived only once."""
    seed, (how, pair), *rest = args
    let_go.LetGo.how = how
    kept: list[tuple[Any, ...]] = []

    def teach(seed: int, topology: int, taught: list[Any], rule: Any, placed: Any = None) -> Any:
        if not kept:
            parts = grown(seed, topology, taught, rule)
            kept.extend(parts[n] for n in READ[how])
        return kept.pop(0)

    before, pairs.teach = pairs.teach, teach
    try:
        return [changed.life((seed, ("once", pair), *rest)) for _ in READ[how]]
    finally:
        pairs.teach = before


def collect(seeds: list[int], topology: int, jobs: int) -> dict[str, Any]:
    with Pool(jobs) as pool:
        raw, at = given.places(pool, seeds, topology)
        held = made.two.held_out(raw)
        if not at or not held["usable"]:
            return raw
        lives = [(how, p, s) for how in READ for p in made.two.PAIRS for s in seeds]
        todo = [(s, (how, p), topology, raw["owner"], at) for how, p, s in lives]
        got = pool.map(life, todo, chunksize=1)
    ends = [held["place_assembly"][w[-1]] for w in base.orders("shared", "X")]
    windows = [crossing.WINDOW["both" if p in ("both", "off") else "start"] for _, p in made.READS]
    lo, hi = np.array(windows).T
    events, sets = [], []
    for (how, p, s), parts in zip(lives, got, strict=True):
        for part, (ev, st) in zip(READ[how], parts, strict=True):
            j, i = made.JOBS.index((f"{how}{part}", p)), seeds.index(s)
            k, ms = ev[:, 0].astype(int), ev[:, 2]
            ev = ev[np.isin(ev[:, 3], ends) & (ms >= lo[k]) & (ms < hi[k])]
            events.append((j, i, np.insert(np.insert(ev, 0, i, 1), 0, j, 1)))
            sets.append((j, i, np.insert(np.insert(st, 0, i, 1), 0, j, 1)))
    key = lambda x: x[:2]  # noqa: E731
    rows = np.concatenate([e for *_, e in sorted(events, key=key)])
    raw["events"] = np.asfortranarray(rows.astype(np.uint8))
    raw["sets"] = np.concatenate([e for *_, e in sorted(sets, key=key)]).astype(np.float32)
    return raw


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    def mean(x: np.ndarray) -> list[float]:
        return amount.interval(x, LEVEL)

    lead = {k: col(f"lead_both_{k}") for k in KINDS}
    old, last = CHANGES - 1, CHANGES
    swing = {how: lead[f"{how}{old}"] - lead[f"{how}{last}"] for how in READ}
    out: dict[str, Any] = {"wirings": len(rows)}
    out |= {k: mean(col(k)) for k, v in rows[0].items() if isinstance(v, list)}
    out |= {f"swing_{how}": mean(x) for how, x in swing.items()}
    out["swing_move_minus_keep"] = mean(swing["move"] - swing["keep"])
    out["last_minus_first"] = mean(lead[f"move{last}"] - lead["move1"])
    for k in KINDS:
        out[f"off_minus_{k}"] = mean(col(f"lead_off_{k}") - lead[k])
        out[f"below_zero_{k}"] = int((lead[k] < 0).sum())
    return out | {
        "verdict": {
            "follows": bool(out[f"lead_both_move{last}"][2] < 0),
            "swings": bool(out[f"lead_both_move{old}"][1] > 0),
            "by_letting_go": bool(out["swing_move_minus_keep"][1] > 0),
            "no_worse": bool(out["last_minus_first"][2] < MARGIN),
        }
    }


pairs.Sets, pairs.teach = Watched, _plain
made.life, made.collect, made.over_wirings = life, collect, over_wirings
made.FIRST, made.NEEDED, made.SEEDS = 15260, 64, (9890, 9896)
made.KINDS, made.JOBS = KINDS, [(k, p) for k in KINDS for p in made.two.PAIRS]
made.JUDGED, made.LEVEL = JUDGED, LEVEL

if __name__ == "__main__":
    made.main()
