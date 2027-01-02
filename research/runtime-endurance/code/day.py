"""A day of today's runtime without a reset: what is still there, and what still works, each hour.

    python research/runtime-endurance/code/day.py --out OUT
    python research/runtime-endurance/code/day.py --out OUT --check      # recompute from raw

Lives that are done are kept in OUT/lives; started again, it goes on with the others.

A stimulus is a ``pair``: three places, 24 ms later three others. A set is three pairs. While
a set is there, one of its pairs comes every 0.9 to 1.5 s.

hours   what comes
0-1/6   E, never again            1/6-1/2  A            1/2-1    nothing
1-2     B                         2-3      A            3-6      A, B, C, 20 minutes each
6-12    nothing                   12-24    each hour: 20 minutes a new set, 20 minutes A,
                                           20 minutes nothing. From 18 on other places follow
                                           A's cues (A2)

Every full hour, on copies, so that the life itself is not touched:

hz      spikes per unit and second in the last 10 minutes
links   share of the field's learnable links that are left (at least 1 % of where they began)
weight  what they weigh together, as a share of where they began
stuck   of the links left, the share that takes more than a day to fade to 1/e
sparks  living Sparks; born: births so far
recall  for each set: how much more its second places fire after their own first places than
        after those of the set's other two pairs (spikes per place; a frozen copy)
learn   a set never seen comes for 2 minutes: its recall right after, and 10 minutes later
bare    the same as recall with every Spark taken out of the copies: what the field alone does
        (its links favour some places from the start), so recall - bare is what Sparks hold
learn, fresh and turn hold the same two numbers one after the other: recall, then bare
fresh   a set never seen comes for 10 minutes, then other places follow its cues for 10
        minutes: recall of the new and of the old ones, asked with the same cues
turn    the same change, for 10 minutes, for A, which has been there since the first hour
        (for A2 after 18)
trace   how much 2 minutes of that new set changed the field's own links: the mean change of
        weight / first weight against a copy with the same noise and no input; second number:
        between two copies with other noise and no input
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
import time
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from life import ARMS, ROOT, WINDOW, Life, Pair

MINUTE, HOUR = 60_000, 3_600_000
TRIES = 10  # frozen copies asked, with other noise
DAY_MS = 86_400_000.0


def draw(rng: np.random.Generator, halves: np.ndarray, size: int = 3) -> list[Pair]:
    """So many pairs; no two first (second) touches of a set share more than one place."""

    def three(half: np.ndarray) -> list[tuple[int, ...]]:
        while True:
            got = [tuple(sorted(rng.choice(half, 3, replace=False).tolist())) for _ in range(size)]
            if all(len(set(got[i]) & set(got[j])) <= 1 for i in range(size) for j in range(i)):
                return got

    return list(zip(three(halves[0]), three(halves[1]), strict=True))


class World:
    """Every set of one seed, in the same order whatever the arm."""

    def __init__(self, seed: int, width: int = 16, places: int = 0) -> None:
        """``places``: only so many of the ``width`` places are ever touched (0: all)"""
        self.rng = np.random.default_rng([seed, 1])
        self.halves = self.rng.permutation(width)[: places or width].reshape(2, -1)
        self.sets = {k: draw(self.rng, self.halves) for k in "EABC"}
        self.sets["A2"] = self.other(self.sets["A"], self.rng)
        for h in range(12, 24):
            self.sets[f"N{h}"] = draw(self.rng, self.halves)

    def other(self, old: list[Pair], rng: np.random.Generator) -> list[Pair]:
        """The same first places, other second ones."""
        while True:
            new = draw(rng, self.halves)
            if all(len(set(n[1]) & set(o[1])) <= 1 for n in new for o in old):
                return [(o[0], n[1]) for o, n in zip(old, new, strict=True)]

    def plan(self) -> list[tuple[str, int]]:
        """(set or "" for nothing, minutes)"""
        out = [("E", 10), ("A", 20), ("", 30), ("B", 60), ("A", 60)]
        out += [("A", 20), ("B", 20), ("C", 20)] * 3 + [("", 360)]
        for h in range(12, 24):
            out += [(f"N{h}", 20), ("A" if h < 18 else "A2", 20), ("", 20)]
        return out


def come(life: Life, which: list[Pair], label: str, ms: int, rng: np.random.Generator) -> None:
    end = life.t + ms
    while life.t < end - 1600:
        i = int(rng.integers(len(which)))
        life.pair(which[i], f"{label}_{i}")
        life.run(int(rng.integers(900, 1500)) // life.hurry)
    life.run(end - life.t)


def ask(life: Life, sets: list[list[Pair]], seed: int) -> list[list[float]]:
    """recall and bare of each set"""
    bare = life.copy(0, learns=False)
    for s in bare.sparks:
        bare.lib.sim_death(bare.ptr, s.unit)
    bare.sparks = []
    both = [_ask(life, sets, seed), _ask(bare, sets, seed) if life.arm.birth else None]
    return [list(x) for x in zip(both[0], both[1] or both[0], strict=True)]


def _ask(life: Life, sets: list[list[Pair]], seed: int) -> list[float]:
    """Recall of each set, on frozen copies: the first places only, then 16 ms around the time
    the others would have come."""
    out = []
    hits: dict[tuple[int, ...], np.ndarray] = {}
    for cue in dict.fromkeys(p[0] for s in sets for p in s):
        hits[cue] = np.zeros(16)
        for k in range(TRIES):
            twin = life.copy(int(np.random.SeedSequence([seed, k]).generate_state(1)[0]),
                             learns=False)  # fmt: skip
            twin.run(200)
            twin.inject([(0.0, r, 3.0) for r in cue])
            twin.run(18)
            twin.counts[:] = 0
            twin.run(16)
            hits[cue] += twin.counts[life.receptors] / TRIES
    for s in sets:
        came = np.array([[hits[a[0]][list(b[1])].mean() for b in s] for a in s])
        out.append(float(np.trace(came) / 3 - (came.sum() - np.trace(came)) / 6))
    return [round(x, 4) for x in out]


def field_links(life: Life) -> tuple[np.ndarray, np.ndarray]:
    w, use, *_ = life.state()
    return w[: life.m][life.exc] / life.w0[life.exc], use[: life.m][life.exc]


def look(life: Life, world: World, seed: int, hour: int, turning: str) -> dict[str, Any]:
    rule = life.arm.rule
    rel, use = field_links(life)
    left = rel >= 0.01
    slow = np.zeros(len(rel), bool)
    if rule is not None:
        slow = rule.tau_ms / rule.forget * (1 + rule.hold * use) > DAY_MS
    known = ["E", "A", "B", "C", "A2"] + [f"N{h}" for h in range(12, 24) if h < hour]
    out: dict[str, Any] = {
        "hour": hour,
        "links": float(left.mean()),
        "weight": float((rel * life.w0[life.exc]).sum() / life.w0[life.exc].sum()),
        "stuck": float(slow[left].mean()) if left.any() else 0.0,
        "sparks": len(life.sparks),
        "born": life.born,
        "of": [s.label for s in life.sparks],
        "right": [s.right for s in life.sparks],
        "recall": dict(zip(known, ask(life, [world.sets[k] for k in known], seed), strict=True)),
    }
    rng = np.random.default_rng([seed, 2, hour])
    new = draw(rng, world.halves)
    noise = int(rng.integers(2**31))
    one, two, three = (life.copy(noise + i, learns=True) for i in (0, 0, 2))
    come(one, new, "new", 2 * MINUTE, rng)
    two.run(2 * MINUTE)
    three.run(2 * MINUTE)
    after = [field_links(x)[0] for x in (one, two, three)]
    out["trace"] = [float(np.abs(after[1] - x).mean()) for x in (after[0], after[2])]
    out["learn"] = ask(one, [new], seed + 1)
    one.run(10 * MINUTE)
    out["learn"] += ask(one, [new], seed + 2)
    for name, old in (("fresh", draw(rng, world.halves)), ("turn", world.sets[turning])):
        other = world.other(old, rng)
        one = life.copy(noise + 1, learns=True)
        if name == "fresh":
            come(one, old, "old", 10 * MINUTE, rng)
        come(one, other, "other", 10 * MINUTE, rng)
        out[name] = ask(one, [other, old], seed + 3)
    return out


def lived(args: tuple[str, int, int, int]) -> dict[str, Any]:
    name, wiring, seed, hours = args
    began = time.time()
    world = World(seed)
    life = Life(ARMS[name], seed, wiring)
    rng = np.random.default_rng([seed, 3])
    life.run(10_000)  # before anything comes
    rows = [{"hz": float(life.counts.sum() / 128 / 10)} | look(life, world, seed, 0, "A")]
    life.counts[:] = 0
    start, hz = life.t, []
    for what, minutes in world.plan():
        for _ in range(minutes // 10):
            if what:
                come(life, world.sets[what], what, 10 * MINUTE, rng)
            else:
                life.run(10 * MINUTE)
            hz.append(float(life.counts.sum() / 128 / 600))
            life.counts[:] = 0
            if (life.t - start) % HOUR == 0:
                hour = (life.t - start) // HOUR
                turning = "A" if hour <= 18 else "A2"
                rows.append({"hz": hz[-1]} | look(life, world, seed, hour, turning))
                if hour == hours:
                    return {"arm": name, "wiring": wiring, "seed": seed, "hours": rows,
                            "hz": [round(x, 4) for x in hz], "took_s": time.time() - began,
                            "gone": life.deaths,
                            "top_hz": life.top / 128 * 1000 / WINDOW}  # fmt: skip
    raise ValueError("the day has 24 hours")


# -- summing up --------------------------------------------------------------

T95 = [0, 12.71, 4.30, 3.18, 2.78, 2.57, 2.45, 2.36, 2.31, 2.26, 2.23, 2.20, 2.18, 2.16, 2.14,
       2.13, 2.12, 2.11, 2.10, 2.09, 2.09, 2.08, 2.07, 2.07]  # fmt: skip
PARTS = {"early": range(1, 7), "quiet": range(7, 13), "mid": range(13, 19), "late": range(19, 25)}


def mean_ci(x: list[float]) -> list[float]:
    """Mean over wirings, and the ends of its 95 % interval."""
    v = np.array(x)
    half = T95[len(v) - 1] * v.std(ddof=1) / len(v) ** 0.5 if len(v) > 1 else 0.0
    return [round(float(q), 4) for q in (v.mean(), v.mean() - half, v.mean() + half)]


def numbers(row: dict[str, Any], birth: bool) -> dict[str, float]:
    """One look, flat. Without Sparks there is nothing to take out: recall itself."""

    def held(two: list[float]) -> float:
        return two[0] - two[1] if birth else two[0]

    out = {k: row[k] for k in ("hz", "links", "weight", "stuck", "sparks", "born")}
    out |= {f"recall_{k}": held(v) for k, v in row["recall"].items()}
    if row["hour"] > 12:
        out["recall_last"] = out[f"recall_N{row['hour'] - 1}"]
    out |= {"learn_now": held(row["learn"][0]), "learn_10min": held(row["learn"][1])}
    for k in ("fresh", "turn"):
        new, old = (held(x) for x in row[k])
        out |= {f"{k}_new": new, f"{k}_old": old, f"{k}_new-old": new - old}
    if row["hour"] > 18:
        out["recall_A2-A"] = out["recall_A2"] - out["recall_A"]
    return out | {"trace": row["trace"][0], "trace_nothing": row["trace"][1]}


def load(at: Path, hours: int) -> dict[str, Any]:
    """One saved life; a life of another length is not the one asked for."""
    life = json.loads(gzip.decompress(at.read_bytes()))
    if len(life["hours"]) != hours + 1:
        raise SystemExit(f"{at} holds {len(life['hours']) - 1} h, not {hours} h: use another --out")
    return life


def summarize(out: Path, files: list[Path], hours: int, command: str) -> None:
    lives = [load(p, hours) for p in sorted(files)]
    hourly: dict[str, Any] = {}
    metrics: dict[str, float] = {}
    for arm in ARMS:
        mine = [x for x in lives if x["arm"] == arm]
        if not mine:
            continue
        flat = [[numbers(r, ARMS[arm].birth) for r in x["hours"]] for x in mine]
        table = {
            k: [mean_ci([f[h][k] for f in flat]) if k in flat[0][h] else None
                for h in range(len(flat[0]))]
            for k in flat[0][-1]
        }  # fmt: skip
        parts = {
            k: {
                n: mean_ci([float(np.mean([f[h][k] for h in hs if h < len(f)])) for f in flat])
                for n, hs in PARTS.items()
                if all(h < len(flat[0]) and k in flat[0][h] for h in hs)
            }
            for k in table
        }

        def part(f: list[dict[str, float]], k: str, hs: Any) -> float:
            return float(np.mean([f[h][k] for h in hs]))

        if len(flat[0]) == 25:
            for k in ("learn_now", "learn_10min", "trace", "hz", "turn_new-old", "fresh_new-old"):
                parts[k]["late-early"] = mean_ci(
                    [part(f, k, PARTS["late"]) - part(f, k, PARTS["early"]) for f in flat]
                )
            parts["sparks"]["end/before"] = mean_ci(
                [part(f, "sparks", (22, 23, 24)) / part(f, "sparks", (19, 20, 21)) for f in flat]
            ) if ARMS[arm].birth else [1.0] * 3  # fmt: skip
            if ARMS[arm].rule:  # without learning nothing changes: 0 / 0
                parts["trace"]["late/early"] = mean_ci(
                    [part(f, "trace", PARTS["late"]) / part(f, "trace", PARTS["early"])
                     for f in flat]
                )  # fmt: skip
            for k in "BC":  # hours of the day up to which the interval stays above 0
                h = 6
                while h < 25 and table[f"recall_{k}"][h][1] > 0:
                    h += 1
                metrics[f"held_until_h__{k}__{arm}"] = h - 1 if h > 6 else 0
        hourly[arm] = {
            "wirings": [x["wiring"] for x in mine],
            "top_hz": max(x["top_hz"] for x in mine),
            "hz_10min": [min(min(x["hz"]) for x in mine), max(max(x["hz"]) for x in mine)],
            "hours": table,
            "parts": parts,
        }
        metrics[f"top_hz__{arm}"] = round(hourly[arm]["top_hz"], 2)
        metrics[f"hz_least__{arm}"], metrics[f"hz_most__{arm}"] = hourly[arm]["hz_10min"]
        for k, per in parts.items():
            for n, (m, lo, hi) in per.items():
                metrics |= {f"{k}__{arm}__{n}": m, f"{k}__{arm}__{n}__lo": lo,
                            f"{k}__{arm}__{n}__hi": hi}  # fmt: skip
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, check=True,
                            capture_output=True, text=True).stdout.strip()  # fmt: skip
    where = out.resolve().relative_to(ROOT) if out.resolve().is_relative_to(ROOT) else out
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "runtime-endurance",
        "agent": "claude-duet",
        "command": command.format(out=where),
        "commit": commit,
        "seeds": sorted({x["seed"] for x in lives}),
        "config": {"arms": {k: v.flags for k, v in ARMS.items()}, "tries": TRIES},
        "metrics": metrics,
        "raw": [f"{where}/lives"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    (out / "summary.json").write_text(json.dumps(hourly, ensure_ascii=False, indent=1) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--arms", nargs="+", default=list(ARMS), choices=list(ARMS))
    ap.add_argument("--wirings", type=int, nargs=2, default=[12100, 12116])
    ap.add_argument("--few", type=int, default=8, help="wirings for the arms without birth")
    ap.add_argument("--hours", type=int, default=24)
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--check", action="store_true", help="only read the lives and sum up")
    a = ap.parse_args()
    lives = a.out / "lives"
    lives.mkdir(parents=True, exist_ok=True)
    todo, files = [], []
    for w in range(*a.wirings):
        for arm in a.arms:
            few = not ARMS[arm].birth and w - a.wirings[0] >= a.few
            if few:
                continue
            files.append(lives / f"{arm}_{w}.json.gz")
            if files[-1].exists():
                load(files[-1], a.hours)
            else:
                todo.append((arm, w, w, a.hours))
    if todo and not a.check:
        with Pool(a.jobs) as pool:
            for r in pool.imap_unordered(lived, todo):
                at = lives / f"{r['arm']}_{r['wiring']}.json.gz"
                text = json.dumps(r, separators=(",", ":")).encode()
                at.with_suffix(".tmp").write_bytes(gzip.compress(text, mtime=0))
                at.with_suffix(".tmp").replace(at)
                print(at.name, round(r["took_s"]), "s", flush=True)
    first, last = a.wirings
    summarize(a.out, files, a.hours, "python research/runtime-endurance/code/day.py --out {out}"
              f" --arms {' '.join(a.arms)} --wirings {first} {last} --few {a.few}"
              f" --hours {a.hours}")  # fmt: skip


if __name__ == "__main__":
    main()
