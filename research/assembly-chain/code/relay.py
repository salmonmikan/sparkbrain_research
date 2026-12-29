"""After "left, middle, right" was taught, does a poke on the left alone run through the
middle to the right?

    python research/assembly-chain/code/relay.py --out DIR [--topology 61] [--seeds 1100 1124]
    python research/assembly-chain/code/relay.py --out DIR --check        # recompute from raw
    python research/assembly-chain/code/relay.py --out DIR --across DIR...

Same field, learning rule and readout as order.py. Every arm pokes the three places once in
every 500 ms cycle; only the order and, in the skip arms, the middle's moment differ.
Arms, measures and lines: ../notes/exp3_plan_20261228.md.
"""

from __future__ import annotations

import argparse
import json
from itertools import permutations
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import assembly as asm
import numpy as np
import order

GAP_MS, LATE_MS, RUN_MS, LAST_MS, STEP_MS = 40, 290, 320, 300, 80
ENOUGH = 0.75
ORDERS = ["".join(p) for p in permutations("LMR")]
ARMS = ("before", "LMR", "RML", "shuffled", "skipLR", "skipRL")
# poked place -> (arm that taught its way onward, the reverse, the one without the middle)
WAYS = {"L": ("LMR", "RML", "skipLR"), "R": ("RML", "LMR", "skipRL")}
AGAINST = ("reverse", "shuffled", "skip", "before")


def cycles(arm: str, seed: int, pairs: int = order.PAIRS) -> list[list[tuple[float, int, float]]]:
    rng = np.random.default_rng(4_000_000 + seed)
    some = [ORDERS[i] for i in rng.permutation(len(ORDERS))]
    mixed = rng.permutation([some[k % len(some)] for k in range(pairs)])
    out = []
    for k in range(pairs):
        if arm.startswith("skip"):
            at = {arm[4]: 0, arm[5]: 2 * GAP_MS, "M": LATE_MS}
        else:
            at = {p: i * GAP_MS for i, p in enumerate(mixed[k] if arm == "shuffled" else arm)}
        out.append(
            [(float(ms), r, c) for p, ms in at.items() for _, r, c in order.poke(order.PLACES[p])]
        )
    return out


def life(
    args: tuple[int, str, int, np.ndarray, order.FieldPhysics],
) -> tuple[np.ndarray, float, np.ndarray]:
    seed, arm, topology, owner, physics = args
    learned = None if arm == "before" else order.train(seed, topology, cycles(arm, seed), physics)
    return order.respond(seed, topology, owner, learned, RUN_MS, 0, physics)


def collect(
    seeds: list[int],
    topology: int,
    jobs: int,
    physics: order.FieldPhysics = order.exp1.PHYSICS,
    arms: tuple[str, ...] = ARMS,
) -> dict[str, Any]:
    """Teaches only if the field before learning shows a clear Assembly for each place."""
    rows, rates, highs = [], [], []
    with Pool(jobs) as pool:
        raw = order.exp1.find_assemblies(pool, topology, physics)
        raw["seeds"] = np.array(seeds)
        for i, arm in enumerate(arms):
            todo = [(s, arm, topology, raw["owner"], physics) for s in seeds]
            for j, (r, rate, high) in enumerate(pool.map(life, todo, chunksize=1)):
                # arm, life, poke, branch, ms, Assembly
                rows.append(np.insert(np.insert(np.delete(r, 1, 1), 0, j, 1), 0, i, 1))
                rates.append(rate)
                highs.append(high)
            raw["events"] = np.concatenate(rows).astype(np.uint16)
            raw["rates"] = np.array(rates).reshape(i + 1, len(seeds))
            raw["highs"] = np.array(highs, np.float32).reshape(i + 1, len(seeds), -1, 2)
            if arm == "before" and not places(came_on(raw)[0])["usable"]:
                break
    return raw


# ---------------------------------------------------------------- reading the result


def came_on(raw: dict[str, Any]) -> np.ndarray:
    """(arm, life, poke, branch, Assembly, ms) onsets."""
    ev = raw["events"].astype(int)
    k = int(raw["owner"].max()) + 1
    shape = (len(raw["rates"]), len(raw["seeds"]), len(order.POKES), order.BRANCHES, k, RUN_MS)
    on = np.zeros(shape, bool)
    on[ev[:, 0], ev[:, 1], ev[:, 2], ev[:, 3], ev[:, 5], ev[:, 4]] = True
    return on


def places(before: np.ndarray) -> dict[str, Any]:
    found = order.place_assemblies(before)
    who = {p: j for p, (j, _) in found.items()}
    clear = {p: x for p, (_, x) in found.items()}
    usable = min(clear.values()) >= order.CLEAR and len(set(who.values())) == 3
    return {"place_assembly": who, "place_clear": clear, "usable": usable}


def relayed(on: np.ndarray, a: int, m: int, b: int) -> np.ndarray:
    """Per trial (trial, Assembly, ms): a comes on within 50 ms, then m 1-80 ms after it,
    then b 1-80 ms after that."""
    out = np.zeros(len(on), bool)
    for i, trial in enumerate(on):
        first = np.flatnonzero(trial[a, : order.DIRECT_MS])
        if not len(first):
            continue
        middle = [x for x in np.flatnonzero(trial[m]) if (np.abs(x - first - 40.5) < 40).any()]
        last = np.flatnonzero(trial[b])
        out[i] = any(((last - x >= 1) & (last - x <= STEP_MS)).any() for x in middle)
    return out


def analyse(raw: dict[str, Any]) -> dict[str, Any]:
    boot, on = order.exp1.boot, came_on(raw)
    n = len(raw["seeds"])
    out: dict[str, Any] = {"assemblies": on.shape[4], **places(on[0])}
    out["rate_hz"] = {
        a: round(float(r.mean()), 3) for a, r in zip(ARMS, raw["rates"], strict=False)
    }
    if not out["usable"]:
        return out
    who, poked = out["place_assembly"], order.POKES.index

    def reach(arm: str, a: str, b: str, last: int) -> np.ndarray:
        """Per life: b's Assembly comes on after a poke on a, minus without a poke."""
        x = on[ARMS.index(arm)][:, :, :, who[b], order.FIRST_MS : last].any(-1).mean(-1)
        return x[:, poked(a)] - x[:, 0]

    def trials(arm: str, poke: int) -> np.ndarray:
        return on[ARMS.index(arm)][:, poke].reshape(n * order.BRANCHES, on.shape[4], RUN_MS)

    def relay(arm: str, a: str, b: str, poke: int) -> np.ndarray:
        x = relayed(trials(arm, poke), who[a], who["M"], who[b])
        return x.reshape(n, -1).mean(1)

    measures = {
        "relay": lambda arm, a, b: relay(arm, a, b, poked(a)),
        "reach": lambda arm, a, b: reach(arm, a, b, LAST_MS),
        "step1": lambda arm, a, b: reach(arm, a, "M", order.LAST_MS),
        "step2": lambda arm, a, b: reach(arm, "M", b, order.LAST_MS),
    }
    ends = [("L", "R"), ("R", "L")]
    for name, f in measures.items():
        got: dict[str, list[np.ndarray]] = {k: [] for k in ("taught", *AGAINST)}
        for a, b in ends:
            taught, reverse, skip = WAYS[a]
            arms = zip(got, (taught, reverse, "shuffled", skip, "before"), strict=True)
            for k, arm in arms:
                got[k].append(f(arm, a, b))
        both = {k: (v[0] + v[1]) / 2 for k, v in got.items()}
        out[name] = boot(both["taught"])
        for k in AGAINST:
            out[f"{name}_{k}"] = boot(both[k])
            out[f"{name}_minus_{k}"] = boot(both["taught"] - both[k])
        for i, (a, b) in enumerate(ends):
            out[f"{name}_{a}{b}"] = boot(got["taught"][i])
    quiet = [relay(WAYS[a][0], a, b, 0) for a, b in ends]
    out["relay_none"] = boot((quiet[0] + quiet[1]) / 2)
    rng = np.random.default_rng(1)
    null = []
    for a, b in ends:
        x = trials(WAYS[a][0], poked(a))
        at = who[a], who["M"], who[b]
        null.append([relayed(order.swapped(x, rng), *at).mean() for _ in range(order.SWAPS)])
    chance = np.mean(null, 0)
    out["relay_null"] = round(float(chance.mean()), 4)
    out["relay_null_max"] = round(float(chance.max()), 4)
    out["verdict"] = {
        "relay": all(out[f"relay_minus_{k}"][1] > 0 for k in ("reverse", "shuffled"))
        and out["relay"][1] > out["relay_null_max"],
        "middle": out["relay_minus_skip"][1] > 0,
        **{
            s: all(out[f"{s}_minus_{k}"][1] > 0 for k in ("reverse", "shuffled"))
            for s in ("step1", "step2")
        },
    }
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Mean over wirings with a 95 % t interval, and the final lines of the plan."""
    out: dict[str, Any] = {"wirings": len(rows)}
    t95 = {15: 2.1314, 7: 2.3646}[len(rows) - 1]
    for name in ("relay", "reach", "step1", "step2"):
        for k in (name, f"{name}_before", *(f"{name}_minus_{k}" for k in AGAINST)):
            x = np.array([r[k][0] for r in rows])
            half = t95 * x.std(ddof=1) / len(x) ** 0.5
            out[k] = [round(float(v), 4) for v in (x.mean(), x.mean() - half, x.mean() + half)]
    for k in ("relay", "middle", "step1", "step2"):
        out[f"{k}_wirings"] = sum(r["verdict"][k] for r in rows)

    def clear(name: str, *over: str) -> bool:
        return all(out[f"{name}_minus_{k}"][1] > 0 for k in over)

    out["verdict"] = {
        "relay": clear("relay", "reverse", "shuffled")
        and out["relay_wirings"] >= ENOUGH * len(rows),
        "middle": clear("relay", "skip"),
        "step": clear("step1", "reverse", "shuffled") and clear("step2", "reverse", "shuffled"),
    }
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[1100, 1124], help="first, last + 1")
    p.add_argument("--topology", type=int, default=61)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    p.add_argument("--across", type=Path, nargs="+", help="combine these finished wirings")
    a = p.parse_args()
    if a.check:
        with np.load(a.out / "raw.npz") as z:
            again = json.loads(json.dumps(analyse(dict(z))))
        if again != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    where = order.exp1.shown(a.out)
    command = f"python research/assembly-chain/code/relay.py --out {where}"
    if a.across:
        rows = [json.loads((d / "summary.json").read_text()) for d in a.across]
        summary = over_wirings([r for r in rows if r["usable"]])
        parts = [order.exp1.shown(d) for d in a.across]
        extra = {
            "command": f"{command} --across {' '.join(parts)}",
            "seeds": json.loads((a.across[0] / "result.json").read_text())["seeds"],
            "config": {"wirings": parts},
            "raw": [f"{d}/summary.json" for d in parts],
        }
    else:
        seeds = list(range(*a.seeds))
        raw = collect(seeds, a.topology, a.jobs)
        np.savez_compressed(a.out / "raw.npz", **raw)
        summary = analyse(raw)
        config = {"topology": a.topology, "cycles": order.PAIRS, "gap_ms": GAP_MS}
        config |= {"branches": order.BRANCHES, "step_ms": STEP_MS, "link_ms": asm.LINK_MS}
        config |= {"idle": order.RULE.idle, "tau_ms": order.RULE.tau_ms}
        extra = {
            "command": f"{command} --seeds {a.seeds[0]} {a.seeds[1]} --topology {a.topology}",
            "seeds": seeds,
            "config": config | {"idle_use": order.RULE.idle_use},
            "raw": [f"{where}/raw.npz"],
        }
    order.record(a.out, summary, extra)
    print(json.dumps({"usable": summary.get("usable"), **summary.get("verdict", {})}))


if __name__ == "__main__":
    main()
