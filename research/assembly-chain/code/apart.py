"""Does the taught chain grow if links from inside a group and from outside are capped apart?

    python research/assembly-chain/code/apart.py --out DIR --topology 261
    python research/assembly-chain/code/apart.py --out DIR --check       # recompute from raw
    python research/assembly-chain/code/apart.py --out DIR --across ROOT # all wirings in ROOT

Experiment 6 (amount.py) with three ways to cap the weight into a unit (split.py): "one" cap
as before, one cap for each side of the "group" border, and as a control the same number of
links per unit on each side but drawn at "random". Lines: ../notes/exp7_plan_20261229.md.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import amount
import numpy as np
import order
import relay
import split
import weaker

INHIBITION, NEEDED, FIRST = 2.0, 32, 261
CAPS, CYCLES = ("one", "group", "random"), (20, 320)
CONDITIONS: list[tuple[str, int, Any]] = [
    ("before", 0, "one"),
    *((arm, n, cap) for cap in CAPS for n in CYCLES for arm in amount.TEACH),
]
NAMES = {f"{cap}{n}": (n, cap) for cap in CAPS for n in CYCLES}
# what is compared with what; the first three are judged, hence amount.LEVEL
AGAINST = {
    "grows": ("group320", "one20"),
    "holds": ("group320", "one320"),
    "short": ("group20", "one20"),
    "border": ("group320", "random320"),
}
OVER = ("over_reverse", "over_shuffled", "calm_over_reverse", "calm_over_shuffled")


def links(topology: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Source, target and starting weight of the learnable links, in the order of live.pick."""
    f = order.Field(order.FieldPhysics(inhibition=INHIBITION), 0, 1, topology)
    rows = sorted((int(s), int(t), w) for s, t, w in zip(f.src, f.dst, f.w, strict=True) if w > 0)
    src, dst, w = (np.array(x) for x in zip(*rows, strict=True))
    return src, dst, w


def inside(src: np.ndarray, dst: np.ndarray, owner: np.ndarray, cap: str, seed: int) -> np.ndarray:
    """Does a link stay inside one Assembly, as found from firing before anything is taught?
    "random": as many per target unit, but any of the links into it."""
    same = (owner[src] == owner[dst]) & (owner[src] >= 0)
    if cap == "random":
        rng = np.random.default_rng(seed)
        for u in np.unique(dst):
            into = np.flatnonzero(dst == u)
            same[into] = rng.permutation(same[into])
    return same


def life(args: tuple[int, int, int, np.ndarray, order.FieldPhysics]) -> tuple[Any, ...]:
    seed, condition, topology, owner, physics = args
    arm, n, cap = CONDITIONS[condition]
    learned, prepare = None, None
    if arm != "before":
        if cap != "one":
            split.install()
            src, dst, _ = links(topology)
            side = inside(src, dst, owner, cap, topology)

            def prepare(live: Any) -> None:
                split.use(live, side)

        cycles = relay.cycles(arm, seed, n)
        learned = order.train(seed, topology, cycles, physics, order.RULE, prepare)
    rows, _, high = order.respond(seed, topology, owner, learned, relay.RUN_MS, 0, physics)
    rows = np.delete(rows, 1, 1)
    if learned is None:
        return rows, high, None
    ends = np.isin(rows[:, 0], [order.POKES.index(a) for a, _ in amount.ENDS])
    return rows[ends], high, np.array(list(learned.values()))


def shares(raw: dict[str, Any], who: dict[str, int], topology: int) -> dict[str, float]:
    """Of the weight into an Assembly, the part from itself and from the place taught before."""
    src, dst, start = links(topology)
    src, dst = raw["owner"][src], raw["owner"][dst]
    out = {}
    for name in ("before", *NAMES):
        own, onward = [], []
        for arm in amount.TEACH[:2]:
            w = start
            if name != "before":
                w = raw["weights"][CONDITIONS.index((arm, *NAMES[name])) - 1].mean(0)
            total = {p: w[dst == who[p]].sum() for p in arm}
            own += [w[(src == who[p]) & (dst == who[p])].sum() / total[p] for p in arm]
            for a, b in zip(arm, arm[1:], strict=False):
                onward.append(w[(src == who[a]) & (dst == who[b])].sum() / total[b])
        out |= {f"own_{name}": float(np.mean(own)), f"onward_{name}": float(np.mean(onward))}
    return {k: round(v, 4) for k, v in out.items()}


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    out = amount.summarise(raw, CONDITIONS, NAMES) | {"topology": topology}
    if "weights" in raw:
        out |= shares(raw, out["place_assembly"], topology)
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows])

    out: dict[str, Any] = {"wirings": len(rows)}
    for name in NAMES:
        for k in ("taught", "reverse", "shuffled", *OVER):
            out[f"{k}_{name}"] = amount.interval(col(f"{k}_{name}"))
        for k in ("null", "burst", "own", "onward"):
            out[f"{k}_{name}"] = round(float(col(f"{k}_{name}").mean()), 4)
        for k in ("runaway", "passes"):
            out[f"{k}_{name}"] = int(col(f"{k}_{name}").sum())
        ways = np.array([[r[f"taught_LR_{name}"][0], r[f"taught_RL_{name}"][0]] for r in rows])
        out[f"ways_{name}"] = int((ways >= weaker.SOME).sum())
    for k in ("own", "onward"):
        out[f"{k}_before"] = round(float(col(f"{k}_before").mean()), 4)
        out[f"{k}_holds"] = amount.interval(col(f"{k}_group320") - col(f"{k}_one320"))
    verdict: dict[str, Any] = {}
    for what, (a, b) in AGAINST.items():
        x = [amount.interval(col(f"{k}_{a}") - col(f"{k}_{b}")) for k in OVER]
        out |= {f"{what}_{k}": v for k, v in zip(OVER, x, strict=True)}
        low, high = min(v[1] for v in x), max(v[2] for v in x)
        verdict[what] = {
            "more": low > 0,
            "less": high < 0,
            "level": low > -amount.FLAT and high < amount.FLAT,
        }
    gained = sum(r["passes_group320"] and not r["passes_one20"] for r in rows)
    lost = sum(r["passes_one20"] and not r["passes_group320"] for r in rows)
    p = amount.sign_p(gained, lost)
    out |= {"gained": gained, "lost": lost, "sign_p": p}
    verdict["more_wirings"] = gained > lost and p < 0.05
    clear = all(out[f"{k}_group320"][1] > 0 for k in OVER)
    verdict["general"] = clear and out["passes_group320"] >= relay.ENOUGH * len(rows)
    verdict["explained"] = verdict["holds"]["more"] and verdict["border"]["more"]
    # reference: how much the longest teaching takes away under each way to cap
    for cap in CAPS:
        out[f"drop_{cap}"] = amount.interval(
            col(f"over_reverse_{cap}320") - col(f"over_reverse_{cap}20")
        )
    out["verdict"] = verdict
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[1500, 1524], help="first, last + 1")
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
    command = f"python research/assembly-chain/code/apart.py --out {shown(a.out)}"
    config: dict[str, Any] = {"caps": CAPS, "cycles": CYCLES, "level": amount.LEVEL}
    config["inhibition"] = INHIBITION
    if a.across:
        dirs = sorted(d.parent for d in a.across.glob("topology*/summary.json"))
        rows = [json.loads((d / "summary.json").read_text()) for d in dirs]
        used = [r for r in rows if r["usable"]]
        summary: dict[str, Any] = {"run": len(rows), "usable": len(used)}
        if len(used) >= NEEDED:  # the plan: fewer, no verdict
            summary |= over_wirings(used)
        extra = {
            "metrics": weaker.flat(summary),
            "command": f"{command} --across {shown(a.across)}",
            "raw": [f"{shown(d)}/summary.json" for d in dirs],
        }
    else:
        physics = order.FieldPhysics(inhibition=INHIBITION)
        seeds = list(range(*a.seeds))
        raw = amount.collect(seeds, a.topology, a.jobs, physics, life, CONDITIONS)
        raw["inhibition"] = np.array(INHIBITION)
        np.savez_compressed(a.out / "raw.npz", **raw)
        summary = summarise(raw, a.topology)
        config |= {"topology": a.topology, "gap_ms": relay.GAP_MS, "branches": order.BRANCHES}
        config |= {k: getattr(order.RULE, k) for k in ("idle", "tau_ms", "idle_use")}
        extra = {
            "command": f"{command} --topology {a.topology} --seeds {a.seeds[0]} {a.seeds[1]}",
            "raw": [f"{shown(a.out)}/raw.npz"],
        }
    seeds = list(range(*a.seeds))
    order.record(a.out, summary, extra | {"seeds": seeds, "config": config})
    print(json.dumps({"usable": summary.get("usable"), **summary.get("verdict", {})}))


if __name__ == "__main__":
    main()
