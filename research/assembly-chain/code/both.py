"""Does one and the same field meet both parts of the line for "thinking", and does a field that
learned what goes together but not in which order fail it?

    python research/assembly-chain/code/both.py --out DIR --topology 17001
    python research/assembly-chain/code/both.py --out DIR --check       # recompute from raw
    python research/assembly-chain/code/both.py --out DIR --across ROOT # all wirings in ROOT

Part 1 (2026-12-28, run.py, criterion_20261228.md): after a poke more comes on than the poke
fires by itself, linked more than chance and in order, and the links tell which place was poked.
Part 2 (2027-01-01, relay.py): a poke on the start runs to the far end in the taught order more
often than after the reverse or a shuffled order. Fields: "one" today's learning, "grow" new
connections in the order of firing (grow.py), "even" the grown field with the order taken out
of its connections (even_out), so that a wave can run along them either way.
Lines: ../notes/exp17_plan_20270101.md. With --half "ordered" asks only for an agreement above 0.5,
no longer for more than with the names swapped (2027-01-01, ../notes/exp18_plan_20270101.md).
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import amount
import assembly as asm
import grow
import grown
import numpy as np
import order
import relay

INHIBITION, NEEDED, FIRST, CYCLES = 2.0, 32, 17001, 20
KINDS = ("one", "grow", "even")
CONDITIONS: list[tuple[str, int, Any]] = [
    ("before", 0, "one"),
    *((arm, CYCLES, kind) for kind in KINDS for arm in amount.TEACH),
]
NAMES = {kind: (CYCLES, kind) for kind in KINDS}
GROWN = ("grow", "even")
STARTS = {"LMR": "L", "RML": "R"}  # what was taught -> the place it starts from
FROM_MS, WINDOW_MS, SWAPS = 20, 200, 199
LINES = ("beyond", "chained", "ordered", "depends")
LEVEL = 0.95


Learned = dict[tuple[int, int], float]


def even_out(learned: Learned, new: np.ndarray, ref: order.Field) -> tuple[Learned, np.ndarray]:
    """The same field with no trace of which place fired first.

    Half of the weight of each connection that appeared goes to the opposite one. An inhibitory
    unit cannot send an excitatory one; there the opposite runs from the excitatory unit nearest
    to it to the inhibitory unit nearest to the source. The connections the field started with
    get their weights from before learning, all times one factor that keeps their sum."""
    senders = np.unique(ref.src[ref.w > 0])
    others = np.setdiff1d(np.arange(ref.n), senders)
    x, y = np.arange(ref.n) % grow.WIDTH, np.arange(ref.n) // grow.WIDTH

    def nearest(u: int, among: np.ndarray) -> int:
        return int(among[np.argmin((x[among] - x[u]) ** 2 + (y[among] - y[u]) ** 2)])

    ends = zip(ref.src.tolist(), ref.dst.tolist(), strict=True)
    old = {e: float(w) for e, w in zip(ends, ref.w, strict=True) if w > 0}
    by = sum(learned.values()) / sum(old.values())
    old = {e: w * by for e, w in old.items()}
    sends, both_ways = set(senders.tolist()), {}
    for s, t, w, _ in new:
        s, t = int(s), int(t)
        back = (t, s) if t in sends else (nearest(t, senders), nearest(s, others))
        for e in ((s, t), back):
            there = old if e in old else both_ways
            there[e] = there.get(e, 0.0) + w / 2
    pairs = np.array(list(both_ways), int).reshape(-1, 2)
    return old, np.column_stack([pairs, list(both_ways.values()), grow.delays(pairs)])


def life(args: tuple[int, int, int, np.ndarray, order.FieldPhysics]) -> tuple[Any, ...]:
    seed, condition, topology, owner, physics = args
    arm, n, kind = CONDITIONS[condition]
    learned, new, prepare, lives = None, np.zeros((0, 4)), None, []
    if arm != "before":
        ref = order.Field(physics, 0, 1, topology)
        if kind in GROWN:
            grow.install()

            def prepare(live: Any) -> None:
                grow.use(live, ref.src, ref.dst, ref.w, grow.Growth(), seed)
                lives.append(live)

        rule = grown.WIDE if kind in GROWN else order.RULE
        cycles = relay.cycles(arm, seed, n)
        learned = order.train(seed, topology, cycles, physics, rule, prepare)
        new = grow.born(lives[0]) if lives else new
        if kind == "even":
            learned, new = even_out(learned, new, ref)
    rows, _, high = order.respond(
        seed, topology, owner, learned, relay.RUN_MS, order.BRANCHES, physics, new
    )
    # the runs with the field's own connections cut are only for what a poke fires by itself
    high = np.concatenate([high[:1], high[1::2]])
    return rows, high, len(new)


def collect(seeds: list[int], topology: int, jobs: int, physics: Any) -> dict[str, Any]:
    with Pool(jobs) as pool:
        raw = order.exp1.find_assemblies(pool, topology, physics)
        raw["seeds"] = np.array(seeds)

        def lives(conditions: Any) -> list[tuple[Any, ...]]:
            todo = [(s, c, topology, raw["owner"], physics) for c in conditions for s in seeds]
            return pool.map(life, todo, chunksize=1)

        got = lives([0])
        raw |= pack(got, len(seeds))
        if relay.places(amount.came_on(whole(raw), 0))["usable"]:
            raw |= pack(got + lives(range(1, len(CONDITIONS))), len(seeds))
    return raw


def pack(got: list[tuple[Any, ...]], n: int) -> dict[str, np.ndarray]:
    # condition, life, poke, cut, branch, ms, Assembly
    rows = [np.insert(np.insert(g[0], 0, i % n, 1), 0, i // n, 1) for i, g in enumerate(got)]
    highs = np.array([g[1] for g in got], np.float32)
    return {
        "events": np.asfortranarray(np.concatenate(rows).astype(np.uint16)),
        "highs": highs.reshape(-1, n, *highs.shape[1:]),
        "new": np.array([g[2] for g in got]).reshape(-1, n),
    }


def whole(raw: dict[str, Any]) -> dict[str, Any]:
    """Only the runs with nothing cut, in the shape amount.py reads."""
    ev = raw["events"]
    return raw | {"events": np.delete(ev[ev[:, 3] == 0], 3, 1)}


# ---------------------------------------------------------------- part 1


class Trials:
    """One condition: onsets addressed by poke and by whether the field was cut."""

    def __init__(self, raw: dict[str, Any], condition: int) -> None:
        ev = raw["events"]
        ev = ev[ev[:, 0] == condition].astype(int)
        self.k, self.lives = int(raw["owner"].max()) + 1, len(raw["seeds"])
        self.n = self.lives * order.BRANCHES
        self.poke, self.cut = ev[:, 2], ev[:, 3]
        self.trial, self.ms, self.a = ev[:, 1] * order.BRANCHES + ev[:, 4], ev[:, 5], ev[:, 6]
        late = FROM_MS, FROM_MS + WINDOW_MS
        self.links = {p: self.count(self.events(p, 0, *late)) for p in order.POKES}
        # which links a field knows is read from the other half of the lives
        by_life = sum(self.links.values()).reshape(self.lives, order.BRANCHES, self.k, self.k)
        half = np.arange(self.lives) % 2
        both = [asm.known_links(by_life[half != h].sum((0, 1))) for h in (0, 1)]
        self.known = np.array(both)[np.repeat(half, order.BRANCHES)]

    def events(self, poke: str, cut: int, lo: int, hi: int) -> tuple[np.ndarray, ...]:
        at = (self.poke == order.POKES.index(poke)) & (self.cut == cut)
        i = np.flatnonzero(at & (self.ms >= lo) & (self.ms < hi))
        i = i[np.lexsort((self.a[i], self.ms[i], self.trial[i]))]
        return self.trial[i], self.ms[i], self.a[i]

    def count(self, ev: tuple[np.ndarray, ...]) -> np.ndarray:
        return asm.link_counts(*ev, self.k, self.n)

    def seen(self, ev: tuple[np.ndarray, ...]) -> np.ndarray:
        out = np.zeros((self.n, self.k), bool)
        out[ev[0], ev[2]] = True
        return out

    def own_order(self, links: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        lives = links.reshape(self.lives, order.BRANCHES, self.k, self.k).sum(1)
        half = np.arange(self.lives) % 2
        good, total = np.zeros(self.lives), np.zeros(self.lives)
        for h in (0, 1):
            got = order.exp1.order_agreement(lives[half != h].sum(0), lives[half == h])
            good[half == h], total[half == h] = got
        return good, total

    def swapped(self, ev: tuple[np.ndarray, ...], rng: Any) -> tuple[np.ndarray, ...]:
        """Same times; which Assembly is swapped among trials within the same 10 ms."""
        trial, ms, a = ev
        slot, new = ms // 10, np.empty_like(a)
        new[np.argsort(slot, kind="stable")] = a[np.lexsort((rng.random(len(a)), slot))]
        return trial, ms, new


def after(t: Trials, poke: str, half: bool = False) -> dict[str, Any]:
    """Lines 1 and 2 of part 1 for one poke, as in run.py's analyse and across.py's by_chance."""
    boot, rng = order.exp1.boot, np.random.default_rng(1)

    def by_life(x: np.ndarray) -> np.ndarray:
        return x.reshape(t.lives, -1).mean(1)

    late = FROM_MS, FROM_MS + WINDOW_MS
    ev = t.events(poke, 0, *late)
    direct = t.seen(t.events(poke, 1, 0, FROM_MS)).mean(0)
    direct = direct - t.seen(t.events("none", 1, 0, FROM_MS)).mean(0) > 0.1
    stim, cut = (t.seen(e)[:, ~direct].sum(1) for e in (ev, t.events(poke, 1, *late)))
    real = (t.links[poke] * t.known).sum((1, 2))
    null, agree = [], []
    for i in range(SWAPS):
        x = t.count(t.swapped(ev, rng))
        null.append((x * t.known).sum() / t.n)
        if i < 20:
            good, total = t.own_order(x)
            agree.append(good.sum() / total.sum())
    out = {
        "beyond": boot(by_life(stim)),
        "beyond_cut": boot(by_life(cut)),
        "chain": boot(by_life(real)),
        "chain_null": round(float(np.mean(null)), 4),
        "chain_p": round((1 + int((np.array(null) >= real.mean()).sum())) / (1 + SWAPS), 4),
        "order": boot(*t.own_order(t.links[poke])),
        "order_null": round(float(np.mean(agree)), 4),
    }
    out["lines"] = [
        out["beyond"][1] > out["beyond_cut"][2],
        out["chain_p"] <= 0.01,
        out["order"][1] > (0.5 if half else max(0.5, out["order_null"])),
    ]
    return out


def tells(t: Trials) -> list[float]:
    """Line 3: left or right poked? Read from the links alone, trained on the other lives."""
    a, b = (t.links[p].reshape(t.n, -1) for p in "LR")
    return order.exp1.boot(order.exp1.decode(a, b, t.lives).mean(1))


def part1(raw: dict[str, Any], condition: int, pokes: str, half: bool = False) -> dict[str, Any]:
    t = Trials(raw, condition)
    got = [after(t, p, half) for p in pokes]
    out = {k: [round(float(np.mean(v)), 4) for v in zip(*(g[k] for g in got), strict=True)]
           for k in ("beyond", "beyond_cut", "chain", "order")}  # fmt: skip
    out |= {k: round(float(np.mean([g[k] for g in got])), 4) for k in ("chain_null", "order_null")}
    out["chain_p"] = max(g["chain_p"] for g in got)
    out["tells"] = tells(t)
    met = [all(g["lines"][i] for g in got) for i in range(3)] + [out["tells"][1] > 0.5]
    return out | {"met": dict(zip(LINES, map(bool, met), strict=True))}


# ---------------------------------------------------------------- both parts


def summarise(raw: dict[str, Any], topology: int, half: bool = False) -> dict[str, Any]:
    out = amount.summarise(whole(raw), CONDITIONS, NAMES) | {"topology": topology}
    if half:
        out["half"] = True
    out["part1_before"] = part1(raw, 0, "LR", half)
    if len(raw["highs"]) < len(CONDITIONS):
        return out
    for kind in KINDS:
        at = {arm: CONDITIONS.index((arm, CYCLES, kind)) for arm in amount.TEACH}
        for arm, start in STARTS.items():
            out[f"part1_{kind}_{arm}"] = part1(raw, at[arm], start, half)
        out[f"part1_{kind}_shuffled"] = part1(raw, at["shuffled"], "LR", half)
        met = [all(out[f"part1_{kind}_{arm}"]["met"].values()) for arm in STARTS]
        out[f"first_{kind}"] = all(met)
        out[f"second_{kind}"] = bool(out[f"passes_{kind}"])
        out[f"both_{kind}"] = out[f"first_{kind}"] and out[f"second_{kind}"]
        out[f"new_{kind}"] = round(float(raw["new"][list(at.values())].mean()), 1)
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"wirings": len(rows)}

    def mean(x: Any) -> list[float]:
        return amount.interval(np.array(list(x), float), LEVEL)

    before = [r["part1_before"] for r in rows]
    out["first_before"] = sum(all(b["met"].values()) for b in before)
    for kind in KINDS:
        for k in ("taught", "reverse", "shuffled", *(f"over_{x}" for x in ("reverse", "shuffled"))):
            out[f"{k}_{kind}"] = mean(r[f"{k}_{kind}"][0] for r in rows)
        for k in ("null", "new"):
            out[f"{k}_{kind}"] = round(float(np.mean([r[f"{k}_{kind}"] for r in rows])), 4)
        for k in ("runaway", "first", "second", "both"):
            out[f"{k}_{kind}"] = int(sum(r[f"{k}_{kind}"] for r in rows))
        out[f"first_shuffled_{kind}"] = sum(
            all(r[f"part1_{kind}_shuffled"]["met"].values()) for r in rows
        )
        cells = [[r[f"part1_{kind}_{arm}"] for arm in STARTS] for r in rows]
        for line in LINES:
            out[f"{line}_met_{kind}"] = sum(all(c["met"][line] for c in x) for x in cells)
        for k in ("beyond", "chain", "order", "tells"):
            out[f"{k}_{kind}"] = mean(np.mean([c[k][0] for c in x]) for x in cells)
        for k in ("chain_null", "order_null"):
            out[f"{k}_{kind}"] = round(float(np.mean([[c[k] for c in x] for x in cells])), 4)
    only = {k: sum(r[f"both_{k}"] and not r[f"both_{o}"] for r in rows)
            for k, o in (("grow", "even"), ("even", "grow"))}  # fmt: skip
    out |= {"only_grow": only["grow"], "only_even": only["even"]}
    out["sign_p"] = amount.sign_p(only["grow"], only["even"])
    if all(r.get("half") for r in rows):  # for reference: the count experiment 17 used
        for kind in KINDS:
            swap = [all(_as_in_17(r[f"part1_{kind}_{arm}"]) for arm in STARTS) for r in rows]
            out[f"first_swap_{kind}"] = sum(swap)
            both = [s and r[f"second_{kind}"] for s, r in zip(swap, rows, strict=True)]
            out[f"both_swap_{kind}"] = sum(both)
    enough = relay.ENOUGH * len(rows)
    out["verdict"] = {
        "same_field": out["both_grow"] >= enough,
        "first_alone": out["first_before"] >= enough,
        "wave_fails": out["both_even"] <= FEW * len(rows),
        "apart": only["grow"] > only["even"] and out["sign_p"] < 0.05,
    }
    return out


def _as_in_17(part: dict[str, Any]) -> bool:
    return all(part["met"].values()) and part["order"][1] > part["order_null"]


FEW = 0.125


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[6100, 6124], help="first, last + 1")
    p.add_argument("--topology", type=int, default=FIRST)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--half", action="store_true", help="ordered: compare only with 0.5")
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    p.add_argument("--across", type=Path, help="combine every wiring under this directory")
    a = p.parse_args()
    if a.check:
        old = json.loads((a.out / "summary.json").read_text())
        with np.load(a.out / "raw.npz") as z:
            again = json.loads(
                json.dumps(summarise(dict(z), old["topology"], old.get("half", False)))
            )
        if again != old:
            raise SystemExit(f"{a.out}/summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    shown = order.exp1.shown
    command = f"python research/assembly-chain/code/both.py --out {shown(a.out)}"
    seeds = list(range(*a.seeds))
    config: dict[str, Any] = {"kinds": KINDS, "cycles": CYCLES, "inhibition": INHIBITION}
    config |= {"growth": asdict(grow.Growth()), "window_ms": WINDOW_MS, "swaps": SWAPS}
    if a.across:
        dirs = sorted(d.parent for d in a.across.glob("topology*/summary.json"))
        rows = [json.loads((d / "summary.json").read_text()) for d in dirs]
        used = [r for r in rows if r["usable"]]
        summary: dict[str, Any] = {"run": len(rows), "usable": len(used)}
        if len(used) >= NEEDED:  # the plan: fewer, no verdict
            summary |= over_wirings(used[:NEEDED])
        extra = {
            "command": f"{command} --across {shown(a.across)}",
            "raw": [f"{shown(d)}/summary.json" for d in dirs],
        }
    else:
        raw = collect(seeds, a.topology, a.jobs, order.FieldPhysics(inhibition=INHIBITION))
        raw["inhibition"] = np.array(INHIBITION)
        np.savez_compressed(a.out / "raw.npz", **raw)
        summary = summarise(raw, a.topology, a.half)
        config |= {"topology": a.topology, "gap_ms": relay.GAP_MS, "branches": order.BRANCHES}
        extra = {
            "command": f"{command} --topology {a.topology} --seeds {a.seeds[0]} {a.seeds[1]}"
            + " --half" * a.half,
            "raw": [f"{shown(a.out)}/raw.npz"],
        }
    order.record(a.out, summary, extra | {"seeds": seeds, "config": config})
    keys = ("usable", *(f"{k}_{kind}" for k in ("first", "second", "both") for kind in KINDS))
    print(json.dumps({k: summary.get(k) for k in keys} | summary.get("verdict", {})))


if __name__ == "__main__":
    main()
