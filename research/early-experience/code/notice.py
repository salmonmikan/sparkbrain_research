"""early-experience, experiment 6: does a field that notices something unusual waste fewer units?

    python code/notice.py --out results/exp6        (from research/early-experience)

The life of experiment 5 with a long rest: four experiences of 2 minutes in world L or R (drawn
apart), 160 seconds of even input after each, 4 minutes of even input at the end. One unit may be
born every 47 seconds from the end of the first experience on, 18 in all. ``regular`` spends them
as they come. ``noticed`` saves them until the field's own firing in the 20 ms after a touch,
in a fading average (a new touch counts 1/20), is further than usual from its average since the
start.
``shifted`` has the births of ``noticed``, moved in time by one distance for each wiring.
Plan and lines: ../notes/exp6_plan_20261231.md.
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
from regular import BORN, LONG, marks  # noqa: E402
from supply import (  # noqa: E402
    LIVES,
    ONE,
    PER_BIRTH,
    TIMES,
    born,
    left_minus_right,
    wiring,
)

REST = 160  # seconds
PAUSE = REST * 1000 // EVERY_MS  # pokes
TURN = LONG + PAUSE
SPAN = TURN * (TIMES - 1)  # from the end of the first experience to the end of the last
ARM_NAMES = ("none", "steady", "regular", "noticed", "shifted")
EARLY_MS = 20  # what counts as the answer to a touch
LAST = 20  # touches: what the field did just now
UNUSUAL = 1.75  # times the average distance so far


def pokes(noise: int, k: int, right: int) -> list[Any]:
    """The places of every poke of the ``k``-th experience and of the rest after it."""
    out: list[Any] = list(events(2, "R" if right else "L", noise * 10 + k, 1))
    for piece in range(REST // STEP):
        rng = np.random.default_rng([noise * 10 + k, 41, piece])
        lefts = rng.permutation(np.arange(STEP * 1000 // EVERY_MS) % 2)
        out += [LEFT if left else RIGHT for left in lefts]
    return out


def allowed(topology: int) -> tuple[np.ndarray, np.ndarray]:
    """From which poke on the first, second ... birth may come (one phase for each wiring), and
    which unit that is."""
    rng = np.random.default_rng([topology, 9])
    at = LONG + np.floor(SPAN / BORN * (rng.random() + np.arange(BORN))).astype(int)
    return at, rng.permutation(BORN)


class Notice:
    """How far the recent answers are from the average answer since the start. Recent: a fading
    average, every new answer counts 1 / ``LAST`` (not the plain mean of the last ``LAST``)."""

    def __init__(self, units: int) -> None:
        self.now, self.ever = np.zeros(units), np.zeros(units)
        self.touches, self.usual = 0, 0.0

    def __call__(self, answer: np.ndarray) -> tuple[float, bool]:
        self.touches += 1
        self.now += (answer - self.now) / min(LAST, self.touches)
        self.ever += (answer - self.ever) / self.touches
        far = float(np.linalg.norm(self.now - self.ever) / max(np.linalg.norm(self.ever), 1e-9))
        self.usual += (far - self.usual) / self.touches
        return far, far > UNUSUAL * self.usual


def shift(topology: int, at: np.ndarray) -> np.ndarray:
    """The births of a life, all later by one distance; what runs over the end comes first."""
    by = int(np.random.default_rng([topology, 10]).integers(SPAN))
    return np.where(at < 0, -1, LONG + (at - LONG + by) % SPAN)


class Life:
    """A field that lives turn by turn; ``at``: before which poke each unit is born (-1: never),
    None: when the field notices."""

    def __init__(self, w: Net, noise: int, turns: int, at: np.ndarray | None, topology: int):
        ms = SETTLE_MS + turns * TURN * EVERY_MS + LATER * MINUTE
        self.f, self.w, self.noise, self.at = Field(w, noise, ms, ARMS["both"]), w, noise, at
        s = self.f.state()
        s.w[(w.src >= w.n_grid) | (w.dst >= w.n_grid)] = 0.0  # not born yet
        self.f.load(s)
        self.f.mute(np.arange(w.n_grid, w.n))
        self.f.run(SETTLE_MS)
        self.since, self.order = allowed(topology)
        self.there, self.when = np.zeros(0, dtype=int), np.full(BORN, -1)
        self.notice, self.unusual, self.far = Notice(w.n_grid), False, []

    def twin(self) -> Life:
        other = copy.copy(self)
        other.f, other.notice = self.f.clone(), copy.deepcopy(self.notice)
        other.when, other.far = self.when.copy(), list(self.far)
        return other

    def turn(self, k: int, right: int) -> None:
        for place in pokes(self.noise, k, right):
            now, n = len(self.far), len(self.there)
            if self.at is not None:
                new = np.flatnonzero(self.at == now)
            else:
                may = self.unusual and n < BORN and self.since[n] <= now < LONG + SPAN
                new = self.order[n : n + may]
            if len(new):
                born(self.f, self.w.n_grid + new, self.there, False)
                self.there, self.when[new] = np.append(self.there, self.w.n_grid + new), now
            self.f.poke(place)
            answer = self.f.run(EARLY_MS)[: self.w.n_grid].copy()
            self.f.run(EVERY_MS - EARLY_MS)
            far, self.unusual = self.notice(answer)
            self.far.append(far)

    def end(self) -> Any:
        """After the last minutes every link's share of its unit's input and the roles of all
        units; the births and the distance after every poke."""
        even(self.f, self.noise, LATER)
        w, s = self.w, self.f.state()
        into = np.maximum(totals(w, s.w), 1e-9)
        links = (s.w[w.in_idx] / into[owner(w)]).astype(np.float16)
        role = roles(w, s, inner(w))[:, :N].astype(np.float16)
        return links, role, self.when, np.float16(self.far)


def life(w: Net, noise: int, worlds: Any, at: np.ndarray | None, topology: int = 0) -> Any:
    one = Life(w, noise, len(worlds), at, topology)
    for k, right in enumerate(worlds):
        one.turn(k, right)
    return one.end()


def lives(w: Net, noise: int, rows: np.ndarray, at: Any, topology: int = 0) -> list[Any]:
    """``life`` of every row; rows that begin alike share a field until they part."""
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
    return [ends[tuple(map(int, r))] for r in rows]


def one_seed(job: tuple[int, int]) -> Any:
    topology, noise = job
    w, got = wiring(topology), {}
    since, order = allowed(topology)
    spent = np.empty(BORN, dtype=int)
    spent[order] = since
    fixed = {"none": np.full(BORN, -1), "regular": spent,
             "steady": TURN * (1 + np.arange(BORN) // PER_BIRTH)}  # fmt: skip
    for arm in ("one", *ARM_NAMES):
        rows = ONE if arm == "one" else LIVES
        if arm == "shifted":  # its births differ from life to life
            ats = [shift(topology, at) for at in got["noticed"][2]]
            both = [life(w, noise, r, at, topology) for r, at in zip(rows, ats, strict=True)]
        else:
            both = lives(w, noise, rows, fixed.get("none" if arm == "one" else arm), topology)
        got[arm] = tuple(np.array(v) for v in zip(*both, strict=True))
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


def moments(at: np.ndarray) -> np.ndarray:
    """``at``: births of many lives. Per life: births, those in a rest (each rest apart), and
    those in the first, second and third 40 seconds of an experience."""
    lives = len(at)
    into, turn = (at[at >= 0] - LONG) % TURN, (at[at >= 0] - LONG) // TURN
    part = (into - PAUSE) // (LONG // 3)
    rest = [((into < PAUSE) & (turn == k)).sum() for k in range(TIMES - 1)]
    during = [((into >= PAUSE) & (part == k)).sum() for k in range(3)]
    return np.array([len(into), *rest, *during]) / lives


def cells(w: Net, links: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """``links``: arm -> seeds x lives x links. How many units' worth of each experience the
    newborns hold, where one unit's worth is what a unit of ``steady`` holds of the experience it
    was born for. Its links in the lives with other noise say which way a unit leans, so a unit
    counts in whichever experience it was born; ``marks`` loses what differs from life to life."""
    unit = w.dst[w.in_idx] - w.n_grid
    new = unit >= 0
    own = 1 + unit[new] // PER_BIRTH  # the experience of ``steady`` it was born for
    way = {a: np.array([left_minus_right(LIVES, x[:, new].astype(float)) for x in v])
           for a, v in links.items()}  # seeds x experiences x links  # fmt: skip
    lean = way["steady"][:, own, np.arange(len(own))]  # seeds x links
    other = (lean.sum(0) - lean) / (len(lean) - 1)
    one = (lean * other).sum(1).mean() / BORN
    return {a: np.append(np.einsum("ski,si->k", v, other) / len(v), one) for a, v in way.items()}


def sizes(m: dict[tuple[str, str], np.ndarray]) -> dict[str, np.ndarray]:
    """``m``: arm and kind -> draws x ..., means over the wirings of a draw. Links and roles are
    over what the only experience leaves in the field that got one."""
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
        worth = m[a, "cells"][:, :TIMES] / m[a, "cells"][:, TIMES:]
        out |= {f"cells_{a}_{k + 1}": worth[:, k] for k in range(TIMES)}
        out[f"cells_later_{a}"] = worth[:, 1:].sum(1)
        b = m[a, "births"]
        if a != "none":
            out[f"births_{a}"] = b[:, 0]
            out[f"in_rest_{a}"] = b[:, 1:TIMES].sum(1) / b[:, 0]
            out[f"links_first_kept_{a}"] = out[f"links_{a}_1"] / out["links_none_1"]
            out[f"roles_first_kept_{a}"] = out[f"roles_{a}_1"] / out["roles_none_1"]
            out[f"roles_later_{a}_minus_none"] = out[f"roles_later_{a}"] - out["roles_later_none"]
    for k, name in enumerate(("rest_1", "rest_2", "rest_3", "first", "middle", "last")):
        out[f"noticed_births_{name}"] = m["noticed", "births"][:, 1 + k]
    for a in ("regular", "shifted"):
        out[f"links_noticed_minus_{a}"] = out["links_later_noticed"] - out[f"links_later_{a}"]
        out[f"cells_noticed_minus_{a}"] = out["cells_later_noticed"] - out[f"cells_later_{a}"]
        out[f"cells_noticed_over_{a}"] = out["cells_later_noticed"] / out[f"cells_later_{a}"]
        out[f"links_noticed_over_{a}"] = out["links_later_noticed"] / out[f"links_later_{a}"]
    out["links_noticed_over_steady"] = out["links_later_noticed"] / out["links_later_steady"]
    out["links_regular_over_steady"] = out["links_later_regular"] / out["links_later_steady"]
    return out


def numbers(raw: dict[str, Any]) -> tuple[Any, Any]:
    tops, seeds, every = raw["wirings"], raw["seeds"], {}
    for t in tops:
        w = wiring(t)
        x, y, at = ({a: np.array([raw["lives"][t, s, a][i] for s in seeds])
                     for a in ("one", *ARM_NAMES)} for i in range(3))  # fmt: skip
        worth = cells(w, {a: x[a] for a in ARM_NAMES})
        for a in x:
            here = marks(w, a, x[a], y[a]) | {"births": moments(at[a].reshape(-1, BORN))}
            here |= {"cells": worth[a]} if a in worth else {}
            for k, v in here.items():
                every.setdefault((a, k), []).append(v)
    every = {k: np.array(v) for k, v in every.items()}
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
        "1_fewer_born_in_a_rest": m["in_rest_noticed_high"] < m["in_rest_regular"] / 2,
        "2_more_than_regular": m["links_noticed_minus_regular_low"] > 0,
        "3_more_than_shifted": m["links_noticed_minus_shifted_low"] > 0,
        "4_every_one_stays": all(m[f"links_noticed_{k}_low"] > 0.1 for k in (2, 3, 4)),
        "5_at_least_half_of_steady": m["links_noticed_over_steady_low"] > 0.5,
        "5b_less_than_steady": m["links_noticed_over_steady_high"] < 1,
        "6_first_kept": m["links_first_kept_noticed_low"] > 0.8,
        "7_later_ones_show_in_roles": m["roles_later_noticed_minus_none_low"] > 0,
    }


def save(path: Path, raw: dict[str, Any]) -> None:
    flat = {f"{t}|{s}|{arm}|{i}": x for (t, s, arm), v in raw["lives"].items()
            for i, x in enumerate(v)}  # fmt: skip
    plain = {k: raw[k] for k in ("wirings", "seeds")}
    np.savez_compressed(path, plain=json.dumps(plain), **flat)


def load(path: Path) -> dict[str, Any]:
    z = np.load(path)
    raw: dict[str, Any] = json.loads(str(z["plain"])) | {"lives": {}}
    for name in sorted(z.files):
        if name != "plain":
            t, s, arm, _ = name.split("|")
            raw["lives"].setdefault((int(t), int(s), arm), []).append(z[name])
    return raw


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(8501, 8525)))
    ap.add_argument("--seeds", type=int, nargs="+", default=[96_001, 96_002, 96_003])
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
        "command": f"python research/{THEME}/code/notice.py " + " ".join(sys.argv[1:]),
        "commit": commit, "seeds": raw["seeds"], "wirings": raw["wirings"],
        "config": {"experiences": TIMES, "rest_seconds": REST, "later_minutes": LATER,
                   "newborns": BORN, "seconds_between_births": SPAN / BORN * EVERY_MS / 1000,
                   "answer_ms": EARLY_MS, "last_touches": LAST, "unusual": UNUSUAL},
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": values, "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
