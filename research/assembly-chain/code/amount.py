"""Does the taught chain run through more often after more teaching?

    python research/assembly-chain/code/amount.py --out DIR --inhibition 2 --topology 206
    python research/assembly-chain/code/amount.py --out DIR --check       # recompute from raw
    python research/assembly-chain/code/amount.py --out DIR --across ROOT # all wirings in ROOT

Experiment 3 and 4 (relay.py, weaker.py) unchanged except for how many times the order is
taught. Amounts, lines and the arm that forgets nothing: ../notes/exp6_plan_20261229.md.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import order
import relay
import weaker

BASE, AMOUNTS = 20, (5, 20, 80, 320)  # cycles of 500 ms; 20 is what experiments 2-5 taught
JUDGED = (5, 80, 320)  # each against BASE
WIRINGS = {2.0: 32, 4.0: 16}
MAIN, FLAT, LEVEL = 2.0, 0.05, 1 - 0.05 / len(JUDGED)
TEACH = ("LMR", "RML", "shuffled")
MOST = str(AMOUNTS[-1])
# (order, cycles taught, does the rule forget?). "keep": the most teaching, nothing fades
CONDITIONS: list[tuple[str, int, bool]] = [
    ("before", 0, True),
    *((arm, n, True) for n in AMOUNTS for arm in TEACH),
    *((arm, AMOUNTS[-1], False) for arm in TEACH[:2]),
]
NAMES = {**{str(n): (n, True) for n in AMOUNTS}, "keep": (AMOUNTS[-1], False)}
ENDS = (("L", "R"), ("R", "L"))


def life(args: tuple[int, int, int, np.ndarray, order.FieldPhysics]) -> tuple[Any, ...]:
    seed, condition, topology, owner, physics = args
    arm, n, fades = CONDITIONS[condition]
    learned = None
    if arm != "before":
        rule = order.RULE if fades else replace(order.RULE, tau_ms=math.inf)
        learned = order.train(seed, topology, relay.cycles(arm, seed, n), physics, rule)
    rows, _, high = order.respond(seed, topology, owner, learned, relay.RUN_MS, 0, physics)
    rows = np.delete(rows, 1, 1)  # nothing is cut here
    if learned is None:
        return rows, high, None
    ends = np.isin(rows[:, 0], [order.POKES.index(a) for a, _ in ENDS])
    return rows[ends], high, np.array(list(learned.values()))


def collect(
    seeds: list[int],
    topology: int,
    jobs: int,
    physics: Any,
    run: Any = life,
    conditions: list[tuple[str, int, Any]] = CONDITIONS,
) -> dict[str, Any]:
    """Teaches only if the field before learning shows a clear Assembly for each place."""
    with Pool(jobs) as pool:
        raw = order.exp1.find_assemblies(pool, topology, physics)
        raw["seeds"] = np.array(seeds)

        def lives(conditions: list[int]) -> list[tuple[Any, ...]]:
            todo = [(s, c, topology, raw["owner"], physics) for c in conditions for s in seeds]
            return pool.map(run, todo, chunksize=1)

        got = lives([0])
        raw |= pack(got, len(seeds))
        if relay.places(came_on(raw, 0))["usable"]:
            got += lives(list(range(1, len(conditions))))
            raw |= pack(got, len(seeds))
            learned = np.array([w for *_, w in got[len(seeds) :]])
            learned = learned.reshape(len(conditions) - 1, len(seeds), -1)
            halves = [learned[:, i::2].mean(1) for i in (0, 1)]
            raw["weights"] = np.stack(halves, 1).astype(np.float32)  # condition, half, link
    return raw


def pack(got: list[tuple[Any, ...]], n: int) -> dict[str, np.ndarray]:
    # condition, life, poke, branch, ms, Assembly
    rows = [np.insert(np.insert(g[0], 0, i % n, 1), 0, i // n, 1) for i, g in enumerate(got)]
    highs = np.array([g[1] for g in got], np.float32)
    return {
        "events": np.asfortranarray(np.concatenate(rows).astype(np.uint16)),
        "highs": highs.reshape(-1, n, *highs.shape[1:]),
    }


# ---------------------------------------------------------------- reading the result


def came_on(raw: dict[str, Any], condition: int) -> np.ndarray:
    """(life, poke, branch, Assembly, ms) onsets."""
    ev = raw["events"].astype(int)
    ev = ev[ev[:, 0] == condition]
    k = int(raw["owner"].max()) + 1
    shape = (len(raw["seeds"]), len(order.POKES), order.BRANCHES, k, relay.RUN_MS)
    on = np.zeros(shape, bool)
    on[ev[:, 1], ev[:, 2], ev[:, 3], ev[:, 5], ev[:, 4]] = True
    return on


def summarise(
    raw: dict[str, Any],
    conditions: list[tuple[str, int, Any]] = CONDITIONS,
    names: dict[str, tuple[int, Any]] = NAMES,
) -> dict[str, Any]:
    boot = order.exp1.boot
    n = len(raw["seeds"])
    before = came_on(raw, 0)
    out: dict[str, Any] = {"assemblies": before.shape[3], **relay.places(before)}
    out["inhibition"] = float(raw["inhibition"])
    out["runaway_before"] = int((raw["highs"][0, ..., 1] >= weaker.HIGH_HZ).any(-1).sum())
    if len(raw["highs"]) < len(conditions):
        return out
    who = out["place_assembly"]
    on = {c: came_on(raw, i) for i, c in enumerate(conditions)}
    burst = raw["highs"][:, :, 1:, 0] >= weaker.HIGH_HZ
    burst = burst.reshape(len(conditions), n, order.BRANCHES, len(order.POKES))

    def trials(c: tuple[str, int, Any], a: str) -> np.ndarray:
        x = on[c][:, order.POKES.index(a)]
        return x.reshape(n * order.BRANCHES, *x.shape[2:])

    def rates(c: tuple[str, int, Any], a: str, b: str) -> tuple[np.ndarray, np.ndarray]:
        """Per life: how often a poke on a runs through to b; the same without bursts."""
        hit = relay.relayed(trials(c, a), who[a], who["M"], who[b]).reshape(n, -1)
        keep = ~burst[conditions.index(c), :, :, order.POKES.index(a)]
        return hit.mean(1), (hit & keep).sum(1) / np.maximum(keep.sum(1), 1)

    rng = np.random.default_rng(1)
    for name, c in names.items():
        arms = {arm: (arm, *c) for arm in TEACH}
        kinds = {"taught": lambda a: relay.WAYS[a][0], "reverse": lambda a: relay.WAYS[a][1]}
        if arms["shuffled"] in conditions:
            kinds["shuffled"] = lambda a: "shuffled"
        both, calm = {}, {}
        for kind, arm in kinds.items():
            got = [rates(arms[arm(a)], a, b) for a, b in ENDS]
            both[kind], calm[kind] = ((x + y) / 2 for x, y in zip(*got, strict=True))
            out[f"{kind}_{name}"] = boot(both[kind])
            if kind == "taught":
                for (a, b), (x, _) in zip(ENDS, got, strict=True):
                    out[f"taught_{a}{b}_{name}"] = boot(x)
        for k in list(kinds)[1:]:
            out[f"over_{k}_{name}"] = boot(both["taught"] - both[k])
            out[f"calm_over_{k}_{name}"] = boot(calm["taught"] - calm[k])
        null = []
        for a, b in ENDS:
            x, at = trials(arms[relay.WAYS[a][0]], a), (who[a], who["M"], who[b])
            again = (relay.relayed(order.swapped(x, rng), *at) for _ in range(order.SWAPS))
            null.append([y.mean() for y in again])
        chance = np.mean(null, 0)
        out[f"null_{name}"] = round(float(chance.mean()), 4)
        out[f"null_max_{name}"] = round(float(chance.max()), 4)
        used = [conditions.index(arms[arm]) for arm in TEACH if arms[arm] in conditions]
        high = raw["highs"][used]
        out[f"runaway_{name}"] = int((high[..., 1] >= weaker.HIGH_HZ).any(-1).sum())
        out[f"burst_{name}"] = round(float((high[:, :, 1:, 0] >= weaker.HIGH_HZ).mean()), 4)
        if "shuffled" in kinds:
            out[f"passes_{name}"] = (
                all(out[f"over_{k}_{name}"][1] > 0 for k in ("reverse", "shuffled"))
                and out[f"taught_{name}"][1] > out[f"null_max_{name}"]
                and out[f"runaway_{name}"] == 0
            )
    if names is NAMES:
        out |= wiring_change(raw["weights"])
    return out


def wiring_change(weights: np.ndarray) -> dict[str, float]:
    """How far the order is written into the links, and whether it still changes.

    order_NAME: size of the difference between the two taught orders (LMR minus RML), over
    320's; like_320_NAME: correlation of that difference with 320's, between halves of the
    lives, divided by what the halves themselves share."""
    diff = {}
    for name, c in NAMES.items():
        i, j = (CONDITIONS.index((arm, *c)) - 1 for arm in TEACH[:2])
        diff[name] = weights[i].astype(float) - weights[j]

    def across(x: np.ndarray, y: np.ndarray) -> float:
        return float(np.corrcoef(x[0], y[1])[0, 1] + np.corrcoef(x[1], y[0])[0, 1]) / 2

    def size(x: np.ndarray) -> float:  # noise in one half does not add up with the other's
        return math.sqrt(max(float((x[0] * x[1]).sum()), 0.0))

    own = {k: across(d, d) for k, d in diff.items()}
    out = {f"order_{k}": round(size(d) / size(diff[MOST]), 4) for k, d in diff.items()}
    for k, d in diff.items():
        shared = math.sqrt(max(own[k], 1e-9) * max(own[MOST], 1e-9))
        out[f"like_{MOST}_{k}"] = round(across(d, diff[MOST]) / shared, 4)
    return out


def interval(x: np.ndarray, level: float = LEVEL) -> list[float]:
    half = weaker.t_quantile(level, len(x) - 1) * x.std(ddof=1) / len(x) ** 0.5
    return [round(float(v), 4) for v in (x.mean(), x.mean() - half, x.mean() + half)]


def sign_p(up: int, down: int) -> float:
    """Two-sided exact sign test."""
    n = up + down
    tail = sum(math.comb(n, k) for k in range(min(up, down) + 1)) / 2**n if n else 1.0
    return round(min(1.0, 2 * tail), 4)


def at_strength(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The lines of the plan for one strength."""

    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] for r in rows])

    out: dict[str, Any] = {"wirings": len(rows)}
    for name in NAMES:
        over = ("reverse",) if name == "keep" else ("reverse", "shuffled")
        for k in ("taught", *over, *(f"over_{x}" for x in over), *(f"calm_over_{x}" for x in over)):
            out[f"{k}_{name}"] = interval(col(f"{k}_{name}"))
        out[f"null_{name}"] = round(float(np.mean([r[f"null_{name}"] for r in rows])), 4)
        for k in ("runaway", "burst"):
            x = [r[f"{k}_{name}"] for r in rows]
            out[f"{k}_{name}"] = sum(x) if k == "runaway" else round(float(np.mean(x)), 4)
        for k in ("order", f"like_{MOST}"):
            out[f"{k}_{name}"] = round(float(np.median([r[f"{k}_{name}"] for r in rows])), 4)
        ways = np.array([[r[f"taught_LR_{name}"][0], r[f"taught_RL_{name}"][0]] for r in rows])
        out[f"ways_{name}"] = int((ways >= weaker.SOME).sum())
        if name != "keep":
            out[f"passes_{name}"] = sum(r[f"passes_{name}"] for r in rows)
    verdict: dict[str, Any] = {}
    for n in AMOUNTS:
        if n == BASE:
            continue
        changes = {}
        for k in ("over_reverse", "over_shuffled", "calm_over_reverse", "calm_over_shuffled"):
            changes[k] = interval(col(f"{k}_{n}") - col(f"{k}_{BASE}"))
            out[f"change_{k}_{n}"] = changes[k]
        gained = sum(r[f"passes_{n}"] and not r[f"passes_{BASE}"] for r in rows)
        lost = sum(r[f"passes_{BASE}"] and not r[f"passes_{n}"] for r in rows)
        p = sign_p(gained, lost)
        out |= {f"gained_{n}": gained, f"lost_{n}": lost, f"sign_p_{n}": p}
        if n not in JUDGED:
            continue
        low = min(x[1] for x in changes.values())
        high = max(x[2] for x in changes.values())
        clear = all(
            out[f"{c}over_{k}_{n}"][1] > 0 for c in ("", "calm_") for k in ("reverse", "shuffled")
        )
        verdict[str(n)] = {
            "more": low > 0,
            "less": high < 0,
            "level": low > -FLAT and high < FLAT,
            "more_wirings": gained > lost and p < 1 - LEVEL,
            "lean": clear,
            "general": clear and out[f"passes_{n}"] >= relay.ENOUGH * len(rows),
        }
    # reference: does the forgetting of unused links hold the longest teaching back?
    kept = col("over_reverse_keep")
    out["keep_minus_most"] = interval(kept - col(f"over_reverse_{MOST}"))
    out["keep_minus_base"] = interval(kept - col(f"over_reverse_{BASE}"))
    out["verdict"] = verdict
    return out


def across(root: Path) -> tuple[dict[str, Any], list[Path]]:
    dirs = sorted(d.parent for d in root.glob("inh*/topology*/summary.json"))
    rows = [json.loads((d / "summary.json").read_text()) for d in dirs]
    out: dict[str, Any] = {"level": LEVEL}
    for x, needed in WIRINGS.items():
        here = [r for r in rows if r["inhibition"] == x]
        used = [r for r in here if r["usable"]]
        got: dict[str, Any] = {"run": len(here), "usable": len(used)}
        if len(used) >= needed:  # the plan: fewer, no verdict
            got |= at_strength(used)
        out[f"inh{x:g}"] = got
    return out, dirs


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--inhibition", type=float, default=MAIN)
    p.add_argument("--seeds", type=int, nargs=2, default=[1400, 1424], help="first, last + 1")
    p.add_argument("--topology", type=int, default=206)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    p.add_argument("--across", type=Path, help="combine every wiring under this directory")
    a = p.parse_args()
    if a.check:
        old = json.loads((a.out / "summary.json").read_text())
        with np.load(a.out / "raw.npz") as z:
            again = json.loads(json.dumps(summarise(dict(z)) | {"topology": old["topology"]}))
        if again != old:
            raise SystemExit(f"{a.out}/summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    shown = order.exp1.shown
    command = f"python research/assembly-chain/code/amount.py --out {shown(a.out)}"
    seeds = list(range(*a.seeds))
    config: dict[str, Any] = {"amounts": AMOUNTS, "level": LEVEL}
    if a.across:
        summary, dirs = across(a.across)
        extra = {
            "metrics": weaker.flat(summary),
            "command": f"{command} --across {shown(a.across)}",
            "raw": [f"{shown(d)}/summary.json" for d in dirs],
        }
    else:
        physics = order.FieldPhysics(inhibition=a.inhibition)
        raw = collect(seeds, a.topology, a.jobs, physics)
        raw["inhibition"] = np.array(a.inhibition)
        np.savez_compressed(a.out / "raw.npz", **raw)
        summary = summarise(raw) | {"topology": a.topology}
        config |= {"inhibition": a.inhibition, "topology": a.topology}
        config |= {"gap_ms": relay.GAP_MS, "branches": order.BRANCHES, "step_ms": relay.STEP_MS}
        config |= {k: getattr(order.RULE, k) for k in ("idle", "tau_ms", "idle_use")}
        extra = {
            "command": f"{command} --inhibition {a.inhibition:g} --topology {a.topology} "
            f"--seeds {a.seeds[0]} {a.seeds[1]}",
            "raw": [f"{shown(a.out)}/raw.npz"],
        }
    order.record(a.out, summary, extra | {"seeds": seeds, "config": config})
    print(json.dumps({"usable": summary.get("usable"), **summary.get("verdict", {})}))


if __name__ == "__main__":
    main()
