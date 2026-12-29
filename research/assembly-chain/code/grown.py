"""Does the taught chain run through once new connections may appear where firing goes in order?

    python research/assembly-chain/code/grown.py --out DIR --topology 320
    python research/assembly-chain/code/grown.py --out DIR --check       # recompute from raw
    python research/assembly-chain/code/grown.py --out DIR --across ROOT # all wirings in ROOT

Experiment 6 and 7 (amount.py, apart.py) with four kinds of field: "one" as before; "wide", where
"just before" means within 60 ms instead of 20 ms when learning; "grow", which is "wide" plus
new connections between units that keep firing in order (grow.py); and "lot", as many new
connections in the same units but from sources drawn by lot. Lines: ../notes/exp8_plan_20261229.md.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import amount
import apart
import grow
import numpy as np
import order
import relay
import weaker

INHIBITION, NEEDED, REFERENCE, FIRST = 2.0, 32, 16, 320
KINDS, CYCLES = ("one", "wide", "grow", "lot"), (20, 320)
CONDITIONS: list[tuple[str, int, Any]] = [
    ("before", 0, "one"),
    *((arm, n, kind) for kind in KINDS for n in CYCLES for arm in amount.TEACH),
]
NAMES = {f"{kind}{n}": (n, kind) for kind in KINDS for n in CYCLES}
GROWTH = {"grow": grow.Growth(), "lot": grow.Growth(lot=True)}
WIDE = replace(order.RULE, window_ms=grow.Growth().reach_ms)
OVER = apart.OVER
# judged: is it the new connections, and is it where they appear? The others are for reference
JUDGED = {
    f"{w}{n}": (f"grow{n}", f"{k}{n}")
    for n in CYCLES
    for w, k in (("new", "wide"), ("where", "lot"))
}
AGAINST = JUDGED | {
    **{f"window{n}": (f"wide{n}", f"one{n}") for n in CYCLES},
    **{f"all{n}": (f"grow{n}", f"one{n}") for n in CYCLES},
    **{f"longer_{k}": (f"{k}320", f"{k}20") for k in KINDS},
}
LEVEL = 1 - 0.05 / len(JUDGED)


def between(owner: np.ndarray, src: np.ndarray, dst: np.ndarray, much: Any) -> np.ndarray:
    """Sum of ``much`` from each Assembly (row, the last one: none) to each Assembly."""
    k = int(owner.max()) + 2
    out = np.zeros((k, k))
    np.add.at(out, (owner[src], owner[dst]), much)  # -1 is the last row or column
    return out


def life(args: tuple[int, int, int, np.ndarray, order.FieldPhysics]) -> tuple[Any, ...]:
    seed, condition, topology, owner, physics = args
    arm, n, kind = CONDITIONS[condition]
    if arm == "before":
        rows, _, high = order.respond(seed, topology, owner, None, relay.RUN_MS, 0, physics)
        return np.delete(rows, 1, 1), high, None
    prepare, lives = None, []
    if kind in GROWTH:
        grow.install()
        ref = order.Field(physics, 0, 1, topology)

        def prepare(live: Any) -> None:
            grow.use(live, ref.src, ref.dst, ref.w, GROWTH[kind], seed)
            lives.append(live)

    rule = order.RULE if kind == "one" else WIDE
    learned = order.train(seed, topology, relay.cycles(arm, seed, n), physics, rule, prepare)
    new = grow.born(lives[0]) if lives else np.zeros((0, 4))
    rows, _, high = order.respond(seed, topology, owner, learned, relay.RUN_MS, 0, physics, new)
    rows = np.delete(rows, 1, 1)
    ends = np.isin(rows[:, 0], [order.POKES.index(a) for a, _ in amount.ENDS])
    # what is kept of the connections: the weight of every old one, then for the new ones how
    # many appeared, how many are left, and their weight, all from Assembly to Assembly
    src, dst = new[:, 0].astype(int), new[:, 1].astype(int)
    parts = [between(owner, src, dst, m).ravel() for m in (1, new[:, 2] > 0, new[:, 2])]
    return rows[ends], high, np.concatenate([list(learned.values()), *parts])


def wiring(raw: dict[str, Any], who: dict[str, int], topology: int) -> dict[str, float]:
    """Per condition, both taught ways together. new / left: connections that appeared and that
    still have weight, onward_new / back_new of those from one taught place to the next or the
    other way round, own / onward / back: part of the weight into the places."""
    src, dst, start = apart.links(topology)
    k = int(raw["owner"].max()) + 2
    out: dict[str, float] = {}
    for name in ("before", *NAMES):
        got: dict[str, list[float]] = {}
        for arm in amount.TEACH[:2]:
            w, count, left, new = start, *np.zeros((3, k, k))
            if name != "before":
                x = raw["weights"][CONDITIONS.index((arm, *NAMES[name])) - 1].mean(0)
                w = x[: len(src)]
                count, left, new = x[len(src) :].reshape(3, k, k)
            into = between(raw["owner"], src, dst, w) + new
            a, b, c = (who[p] for p in arm)
            total = into.sum(0)
            shares = {
                "own": np.mean([into[p, p] / total[p] for p in (a, b, c)]),
                "onward": np.mean([into[a, b] / total[b], into[b, c] / total[c]]),
                "back": np.mean([into[b, a] / total[a], into[c, b] / total[b]]),
                "new": count.sum(),
                "left": left.sum(),
                "onward_new": count[a, b] + count[b, c],
                "back_new": count[b, a] + count[c, b],
            }
            for key, v in shares.items():
                got.setdefault(key, []).append(float(v))
        out |= {f"{key}_{name}": round(float(np.mean(v)), 4) for key, v in got.items()}
    return out


WIRING = ("own", "onward", "back", "new", "left", "onward_new", "back_new")


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    out = amount.summarise(raw, CONDITIONS, NAMES) | {"topology": topology}
    if "weights" in raw:
        out |= wiring(raw, out["place_assembly"], topology)
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows])

    out: dict[str, Any] = {"wirings": len(rows)}
    for name in NAMES:
        for k in ("taught", "reverse", "shuffled", *OVER):
            out[f"{k}_{name}"] = amount.interval(col(f"{k}_{name}"), LEVEL)
        for k in ("null", "burst", *WIRING):
            out[f"{k}_{name}"] = round(float(col(f"{k}_{name}").mean()), 4)
        for k in ("runaway", "passes"):
            out[f"{k}_{name}"] = int(col(f"{k}_{name}").sum())
        ways = np.array([[r[f"taught_LR_{name}"][0], r[f"taught_RL_{name}"][0]] for r in rows])
        out[f"ways_{name}"] = int((ways >= weaker.SOME).sum())
    for k in ("own", "onward", "back"):
        out[f"{k}_before"] = round(float(col(f"{k}_before").mean()), 4)
    verdict: dict[str, Any] = {}
    for what, (a, b) in AGAINST.items():
        x = [amount.interval(col(f"{k}_{a}") - col(f"{k}_{b}"), LEVEL) for k in OVER]
        out |= {f"{what}_{k}": v for k, v in zip(OVER, x, strict=True)}
        gained = sum(r[f"passes_{a}"] and not r[f"passes_{b}"] for r in rows)
        lost = sum(r[f"passes_{b}"] and not r[f"passes_{a}"] for r in rows)
        out |= {f"gained_{what}": gained, f"lost_{what}": lost}
        out[f"sign_p_{what}"] = amount.sign_p(gained, lost)
        if what in JUDGED:
            low, high = min(v[1] for v in x), max(v[2] for v in x)
            verdict[what] = {
                "more": low > 0,
                "less": high < 0,
                "level": low > -amount.FLAT and high < amount.FLAT,
                "more_wirings": gained > lost and out[f"sign_p_{what}"] < 1 - LEVEL,
            }
    for name in NAMES:
        lean = all(out[f"{k}_{name}"][1] > 0 for k in OVER)
        enough = out[f"passes_{name}"] >= relay.ENOUGH * len(rows)
        verdict[f"general_{name}"] = lean and enough
    out["verdict"] = verdict
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[1600, 1624], help="first, last + 1")
    p.add_argument("--topology", type=int, default=FIRST)
    p.add_argument("--inhibition", type=float, default=INHIBITION)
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
    command = f"python research/assembly-chain/code/grown.py --out {shown(a.out)}"
    command += f" --inhibition {a.inhibition:g}"
    g = GROWTH["grow"]
    config: dict[str, Any] = {"kinds": KINDS, "cycles": CYCLES, "level": LEVEL}
    config |= {"inhibition": a.inhibition, "window_ms": WIDE.window_ms}
    config |= {k: getattr(g, k) for k in ("reach_ms", "need", "most", "weight")}
    seeds = list(range(*a.seeds))
    if a.across:
        dirs = sorted(d.parent for d in a.across.glob("topology*/summary.json"))
        rows = [json.loads((d / "summary.json").read_text()) for d in dirs]
        used = [r for r in rows if r["usable"]]
        summary: dict[str, Any] = {"run": len(rows), "usable": len(used)}
        judged = a.inhibition == INHIBITION  # today's strength (4) is only for reference
        if len(used) >= (NEEDED if judged else REFERENCE):  # the plan: fewer, no verdict
            summary |= over_wirings(used)
        if not judged:
            summary.pop("verdict", None)
        extra = {
            "command": f"{command} --across {shown(a.across)}",
            "raw": [f"{shown(d)}/summary.json" for d in dirs],
        }
    else:
        physics = order.FieldPhysics(inhibition=a.inhibition)
        raw = amount.collect(seeds, a.topology, a.jobs, physics, life, CONDITIONS)
        raw["inhibition"] = np.array(a.inhibition)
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
    main()
