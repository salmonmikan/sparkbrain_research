"""One order over six places: does a poke at the start run through to the end?

    python research/assembly-chain/code/far.py --out DIR --topology 611
    python research/assembly-chain/code/far.py --out DIR --check       # recompute from raw
    python research/assembly-chain/code/far.py --out DIR --across ROOT # all wirings in ROOT

The wide field of two.py is taught 1 -> 2 -> ... -> 6 ("fwd"), 6 -> ... -> 1 ("rev") or the six
places in a new random order each time ("shuf"), without a growth rule ("none") or with the best one
of experiment 13 ("two"). Then only place 1 or only place 6 is poked. A chain is as long as the
number of places that came on one after the other from the poked one, each 1-40 ms after the one
before. Both directions are averaged, so where the places lie cancels out. The second question is
how long the answer tells which end was poked. Lines: ../notes/exp14_plan_20261231.md.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import amount
import felt
import grow
import numpy as np
import order
import relay
import two

FIRST, NEEDED, SEEDS = 611, 32, (1868, 1884)
NAMES = ("1", "2", "3", "4", "5", "6")
RUN_MS, STEP_MS, SOME = 300, two.STEP_MS, 0.05
LATE, WINDOW = (100, 200), 50  # ms after the poke: where the trace is judged; width for the curve
ARMS, KINDS, POKED = ("fwd", "rev", "shuf"), ("none", "two"), ("none", "1", "6")
CONDITIONS = [(arm, kind) for kind in KINDS for arm in ARMS]
AGAINST = ("reverse", "shuffled", "swapped")
# judged: does the rule make chains longer, and does the taught order keep the trace readable?
JUDGED = {
    "rule": ("length_taught_two", "length_taught_none"),
    "trace_shuffled": ("late_taught_two", "late_shuffled_two"),
    "trace_before": ("late_taught_two", "late_before"),
}
LEVEL = 1 - 0.05 / len(JUDGED)
FLAT = {"rule": 0.25, "trace_shuffled": 0.05, "trace_before": 0.05}  # this small is "no difference"


def set_up() -> None:
    two.NAMES, two.STEPS, two.RUN_MS = NAMES, tuple(zip(NAMES, NAMES[1:], strict=False)), RUN_MS


def cycles(arm: str, seed: int, places: dict[str, range]) -> list[Any]:
    rng = np.random.default_rng(4_000_000 + seed)
    turns = {
        "fwd": lambda: NAMES,
        "rev": lambda: NAMES[::-1],
        "shuf": lambda: rng.permutation(NAMES),
    }
    return [
        [
            (relay.GAP_MS * i, r, c)
            for i, p in enumerate(turns[arm]())
            for _, r, c in order.poke(places[p])
        ]
        for _ in range(two.CYCLES)
    ]


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    seed, (arm, kind), topology, owner, physics, at = args
    places = {p: range(s, s + two.SIZE) for p, s in at.items()}
    growth, cause = felt.RULES[kind]
    lives: list[Any] = []
    felt.Gate.install()
    ref = order.Field(physics, 0, 1, topology)

    def prepare(live: Any) -> None:
        grow.use(live, ref.src, ref.dst, ref.w, growth, seed, physics.width)
        felt.Gate.use(live, cause, seed)
        lives.append(live)

    rule = replace(order.RULE, window_ms=growth.reach_ms)
    learned = order.train(seed, topology, cycles(arm, seed, places), physics, rule, prepare)
    new = grow.born(lives[0])
    starts = {p: places[p] for p in POKED[1:]}
    rows, _, high = order.respond(seed, topology, owner, learned, RUN_MS, 0, physics, new, starts)
    return np.delete(rows, 1, 1), high, new


def pack(got: list[Any], n: int) -> dict[str, np.ndarray]:
    # condition, life, poke, branch, ms, Assembly; two.pack keeps ms only up to 255
    rows = [np.insert(np.insert(g[0], 0, i % n, 1), 0, i // n, 1) for i, g in enumerate(got)]
    return two.pack(got, n) | {
        "events": np.asfortranarray(np.concatenate(rows).astype(np.uint16)),
    }


def collect(seeds: list[int], topology: int, jobs: int, physics: Any) -> dict[str, Any]:
    """Teaches only if fresh seeds, before learning, confirm that the chosen places differ."""
    # the workers need the six places and the longer watch too, however Python starts them
    with Pool(jobs, initializer=set_up) as pool:
        raw = order.exp1.find_assemblies(pool, topology, physics)
        owner = raw["owner"]
        todo = [(s, topology, owner, physics) for s in two.SCREEN]
        raw["screen"] = np.mean(pool.map(two.screen, todo, chunksize=1), 0)
        at = two.choose(raw["screen"], topology)
        raw |= {"at": np.array(list(at.values()), int), "seeds": np.array(seeds)}
        if not at:
            return raw
        got = pool.map(two.life, [(s, None, topology, owner, physics, at) for s in seeds], 1)
        raw |= {f"before_{k}": v for k, v in pack(got, len(seeds)).items()}
        if two.held_out(raw)["usable"]:
            todo = [(s, c, topology, owner, physics, at) for c in CONDITIONS for s in seeds]
            raw |= pack(pool.map(life, todo, chunksize=1), len(seeds))
    return raw


def length(on: np.ndarray, path: list[int]) -> np.ndarray:
    """Per trial (trial, Assembly, ms): how many Assemblies of ``path`` came on one after the
    other. The first within 20 ms of the poke, every other 1-40 ms after the one before."""
    first = on[:, path[0], : relay.GAP_MS // 2]
    live = np.zeros((len(on), on.shape[2]), bool)
    live[np.flatnonzero(first.any(1)), first.argmax(1)[first.any(1)]] = True
    out = live.any(1).astype(int)
    for p in path[1:]:
        # how many live moments lie in the 40 ms before each ms
        total = np.pad(np.cumsum(live, 1), ((0, 0), (STEP_MS + 1, 0)))
        live = on[:, p] & (total[:, STEP_MS:-1] > total[:, : -STEP_MS - 1])
        out += live.any(1)
    return out


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    boot, decode = order.exp1.boot, order.exp1.decode
    out: dict[str, Any] = {"topology": topology, "assemblies": int(raw["owner"].max()) + 1}
    out |= two.held_out(raw)
    if not out["usable"]:
        return out
    path, n = [out["place_assembly"][p] for p in NAMES], len(raw["seeds"])
    rng = np.random.default_rng(topology)

    def told(on: np.ndarray, a: int, b: int) -> np.ndarray:
        """Per life and window, then in LATE: how often the answer tells which end was poked."""
        spans = [(t, t + WINDOW) for t in range(0, RUN_MS, WINDOW)] + [LATE]
        x = [decode(*(on[:, p, ..., s:e].sum(-1) for p in (a, b)), n).mean(1) for s, e in spans]
        return np.stack(x, 1)

    def keep_told(name: str, x: np.ndarray) -> None:
        out[f"late_{name}"] = boot(x[:, -1])
        out[f"when_{name}"] = [round(float(v), 4) for v in x[:, :-1].mean(0)]

    keep_told("before", told(two.came_on(raw["before_events"], 0, len(NAMES) + 1, raw), 1, 6))
    for kind in KINDS:
        on = {
            arm: two.came_on(raw["events"], CONDITIONS.index((arm, kind)), len(POKED), raw)
            for arm in ARMS
        }

        def run(arm: str, poke: int, way: int, swap: bool = False) -> np.ndarray:
            x = on[arm][:, poke].reshape(-1, *on[arm].shape[3:])  # noqa: B023
            return length(order.swapped(x, rng) if swap else x, path[::way]).reshape(n, -1)

        # each: from place 1 and from place 6
        got = {
            "taught": [run("fwd", 1, 1), run("rev", 2, -1)],
            "reverse": [run("rev", 1, 1), run("fwd", 2, -1)],
            "shuffled": [run("shuf", 1, 1), run("shuf", 2, -1)],
            "swapped": [run("fwd", 1, 1, True), run("rev", 2, -1, True)],
            "rest": [run("fwd", 0, 1), run("rev", 0, -1)],
        }
        for what, x in got.items():
            both = np.stack(x)  # way, life, branch
            out[f"length_{what}_{kind}"] = boot(both.mean((0, 2)))
            for j in range(1, len(NAMES) + 1):
                out[f"reach{j}_{what}_{kind}"] = boot((both >= j).mean((0, 2)))
        lead, end = [], []
        for what in AGAINST:
            a, b = np.stack(got["taught"]), np.stack(got[what])
            lead.append(boot((a - b).mean((0, 2))))
            end.append(boot(((a == 6).astype(int) - (b == 6)).mean((0, 2))))
            out[f"further_{what}_{kind}"], out[f"end_{what}_{kind}"] = lead[-1], end[-1]
        ways = [float((x == len(NAMES)).mean()) for x in got["taught"]]
        out[f"ways_{kind}"] = sum(w >= SOME for w in ways)
        out[f"passes_further_{kind}"] = all(v[1] > 0 for v in lead)
        out[f"passes_end_{kind}"] = all(v[1] > 0 for v in end) and min(ways) >= SOME
        fwd, rev = (told(on[arm], 1, 2) for arm in ("fwd", "rev"))
        keep_told(f"taught_{kind}", (fwd + rev) / 2)
        keep_told(f"shuffled_{kind}", told(on["shuf"], 1, 2))
        mine = [i for i, c in enumerate(CONDITIONS) if c[1] == kind]
        out[f"new_{kind}"] = round(float(raw["new"][mine].mean()), 1)
        out[f"runaway_{kind}"] = int((raw["highs"][mine] >= 50).sum())
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    out: dict[str, Any] = {"wirings": len(rows)}
    for k, v in rows[0].items():
        if k.startswith("when_"):
            out[k] = [round(float(x), 4) for x in np.mean([r[k] for r in rows], 0)]
        elif k.startswith(("passes_", "ways_", "runaway_")):
            out[k] = int(col(k).sum())
        elif k.startswith("new_"):
            out[k] = round(float(col(k).mean()), 1)
        elif isinstance(v, list) and len(v) == 3:
            out[k] = amount.interval(col(k), LEVEL)
    verdict: dict[str, Any] = {}
    for what, (a, b) in JUDGED.items():
        x = out[what] = amount.interval(col(a) - col(b), LEVEL)
        level = x[1] > -FLAT[what] and x[2] < FLAT[what]
        verdict[what] = {"more": x[1] > 0, "less": x[2] < 0, "level": level}
    for kind in KINDS:
        for line in ("further", "end"):
            clear = all(out[f"{line}_{k}_{kind}"][1] > 0 for k in AGAINST)
            enough = out[f"passes_{line}_{kind}"] >= relay.ENOUGH * len(rows)
            verdict[f"general_{line}_{kind}"] = bool(clear and enough)
    return out | {"verdict": verdict}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=list(SEEDS), help="first, last + 1")
    p.add_argument("--topology", type=int, default=FIRST)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    p.add_argument("--across", type=Path, help="combine every wiring under this directory")
    a = p.parse_args()
    if a.check:
        old = json.loads((a.out / "summary.json").read_text())
        with np.load(a.out / "raw.npz") as z:
            again = json.loads(json.dumps(summarise(dict(z), old["topology"])))
        if again != old:
            raise SystemExit(f"{a.out}/summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    shown = order.exp1.shown
    command = f"python research/assembly-chain/code/far.py --out {shown(a.out)}"
    config: dict[str, Any] = {"width": two.WIDTH, "inhibition": two.INHIBITION}
    config |= {"cycles": two.CYCLES, "level": LEVEL, "watch_ms": RUN_MS, "step_ms": STEP_MS}
    config |= {"late_ms": LATE, "some": SOME, "flat": FLAT}
    config["rules"] = {
        k: {"need": felt.RULES[k][0].need}
        | {x: y for x, y in asdict(felt.RULES[k][1]).items() if y is not None}
        for k in KINDS
    }
    seeds = list(range(*a.seeds))
    if a.across:
        dirs = sorted(d.parent for d in a.across.glob("topology*/summary.json"))
        rows = [json.loads((d / "summary.json").read_text()) for d in dirs]
        used = [r for r in rows if r["usable"]]
        summary: dict[str, Any] = {"run": len(rows), "usable": len(used)}
        if len(used) >= NEEDED:  # the plan: fewer, no verdict
            summary |= over_wirings(used)
        extra = {
            "command": f"{command} --across {shown(a.across)}",
            "raw": [f"{shown(d)}/summary.json" for d in dirs],
        }
    else:
        physics = order.FieldPhysics(inhibition=two.INHIBITION, width=two.WIDTH)
        raw = collect(seeds, a.topology, a.jobs, physics)
        np.savez_compressed(a.out / "raw.npz", **raw)
        summary = summarise(raw, a.topology)
        config |= {"topology": a.topology, "gap_ms": relay.GAP_MS, "branches": order.BRANCHES}
        config |= {k: getattr(order.RULE, k) for k in ("idle", "tau_ms", "idle_use")}
        extra = {
            "command": f"{command} --topology {a.topology} --seeds {a.seeds[0]} {a.seeds[1]}",
            "raw": [f"{shown(a.out)}/raw.npz"],
        }
    order.record(a.out, summary, extra | {"seeds": seeds, "config": config})
    print(json.dumps({"usable": summary.get("usable"), **summary.get("verdict", {})}))


if __name__ == "__main__":
    set_up()
    main()
