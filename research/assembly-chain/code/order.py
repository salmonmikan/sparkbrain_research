"""After "left, then right" was taught, does a poke on the left alone chain on to the right?

    python research/assembly-chain/code/order.py --out DIR [--topology 51] [--seeds 1000 1048]
    python research/assembly-chain/code/order.py --out DIR --check     # recompute from raw

A field runs and learns without stopping while pairs of pokes arrive; the arms differ only
in which place follows which. The learned connections then go into a field that no longer
learns, one place is poked, and we read which Assemblies come on, next to the same moment
without a poke. Assemblies are always the ones found in the field before learning.
Arms, measures and lines: ../notes/exp2_plan_20261228.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import assembly as asm
import numpy as np
from field import ROOT, Field, FieldPhysics, _d, lib

RULE_DIR = ROOT / "research/use-dependent-forgetting/code"
sys.path.append(str(RULE_DIR))  # last, so that its run.py never hides ours

from fast import FastLive  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402

from sparkbrain.runtime import poke  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "assembly_chain_run", Path(__file__).with_name("run.py")
)
exp1 = importlib.util.module_from_spec(_spec)  # the name "run" is taken in other themes
sys.modules["assembly_chain_run"] = exp1
_spec.loader.exec_module(exp1)

PLACES = {"L": range(4), "M": range(6, 10), "R": range(12, 16)}
OTHER = {"L": "R", "R": "L"}
# the rule of use-dependent-forgetting C026: only use while input arrives makes a link last
RULE = UseRule(idle=0.01, tau_ms=20_000.0, idle_use=0.0)
PAIRS, EVERY_MS, GAP_MS, APART_MS = 20, 500, 40, 250
TRAIN_SETTLE_MS, REST_MS = 3000, 1000
WARM_MS, BRANCHES, BETWEEN_MS, RUN_MS = 10_000, 20, 500, 220
FIRST_MS, LAST_MS, DIRECT_MS = 20, 200, 50
CUT_BRANCHES, CLEAR, SWAPS, ENOUGH = 5, 0.15, 20, 6
POKES = ("none", "L", "M", "R")
# one 500 ms cycle: (offset, place). "x"/"y" are left/right in a random half of the cycles
ARMS: dict[str, list[tuple[int, str]] | None] = {
    "before": None,
    "LR": [(0, "L"), (GAP_MS, "R")],
    "RL": [(0, "R"), (GAP_MS, "L")],
    "mixed": [(0, "x"), (GAP_MS, "y")],
    "apart": [(0, "x"), (APART_MS, "y")],
    "MR": [(0, "M"), (GAP_MS, "R"), (APART_MS, "L")],
    "ML": [(0, "M"), (GAP_MS, "L"), (APART_MS, "R")],
}


def cycle(arm: str, swap: bool) -> list[tuple[float, int, float]]:
    names = {"x": "R" if swap else "L", "y": "L" if swap else "R"}
    return [(float(at), r, c) for at, p in ARMS[arm] for _, r, c in poke(PLACES[names.get(p, p)])]


def train(
    seed: int,
    topology: int,
    cycles: list[list[tuple[float, int, float]]],
    physics: FieldPhysics = exp1.PHYSICS,
    rule: UseRule = RULE,
    prepare: Any = None,
) -> dict[tuple[int, int], float]:
    """Learned excitatory weights by (source, target), one second after the last cycle.
    ``prepare`` gets the field before it starts to run."""
    total = TRAIN_SETTLE_MS + len(cycles) * EVERY_MS + REST_MS
    live = FastLive(physics, 1_000_000 + seed, UsePlasticity(rule), total, topology)
    if prepare:
        prepare(live)
    live.run(TRAIN_SETTLE_MS)
    for pokes in cycles:
        live.inject(pokes)
        live.run(EVERY_MS)
    live.run(REST_MS)
    ref = Field(physics, 0, 1, topology)
    rows = zip(ref.src, ref.dst, ref.w, strict=True)
    keys = sorted((int(s), int(t)) for s, t, w in rows if w > 0)
    return dict(zip(keys, live._get()[0][: len(keys)], strict=True))


def teach(seed: int, arm: str, topology: int) -> dict[tuple[int, int], float]:
    swap = np.random.default_rng(2_000_000 + seed).permutation(PAIRS) % 2 == 1
    return train(seed, topology, [cycle(arm, bool(x)) for x in swap])


def held(t: np.ndarray, units: int, bins_10ms: int = 5) -> float:
    """The highest rate per unit (Hz) that lasted this long: every one of the 10 ms bins has it."""
    if not len(t):
        return 0.0
    bins = np.bincount(((t - t.min()) // 10).astype(int), minlength=bins_10ms)
    return (
        float(np.lib.stride_tricks.sliding_window_view(bins, bins_10ms).min(1).max()) / units / 0.01
    )


def respond(
    seed: int,
    topology: int,
    owner: np.ndarray,
    learned: dict[tuple[int, int], float] | None,
    run_ms: int = RUN_MS,
    cut_branches: int = CUT_BRANCHES,
    physics: FieldPhysics = exp1.PHYSICS,
    extra: Any = (),
    places: dict[str, range] = PLACES,
) -> tuple[np.ndarray, float, np.ndarray]:
    """Rows of (poke, cut, branch, ms, Assembly), the resting rate, and per run (at rest first, then
    by branch and poke) the rates (Hz) held for 50 and 200 ms. Learning is off.
    ``extra``: connections the field did not start with, see field.py. ``places``: what is poked."""
    groups = [np.flatnonzero(owner == j) for j in range(owner.max() + 1)]
    total = WARM_MS + BRANCHES * BETWEEN_MS + run_ms
    f = Field(physics, 3_000_000 + seed, total, topology, extra)
    if learned is not None:
        ends = zip(f.src, f.dst, f.w, strict=True)
        f.w = np.array([learned.get((int(s), int(t)), x) for s, t, x in ends])
        lib().sim_weights(f.ptr, _d(f.w))
    from_receptor = np.isin(f.src, f.receptors)
    f.run(WARM_MS // 2)
    t, _ = f.run(WARM_MS // 2)
    rate = len(t) / f.n / (WARM_MS / 2000)
    high = [(held(t, f.n), held(t, f.n, 20))]
    rows = []
    for k in range(BRANCHES):
        for s, name in enumerate(("none", *places)):
            for cut in (0, 1) if k < cut_branches else (0,):
                b = f.branch()
                if cut:
                    b.cut(from_receptor)
                if name != "none":
                    b.inject(poke(places[name]))
                t, u = b.run(run_ms)
                high.append((held(t, f.n), held(t, f.n, 20)))
                m, a = asm.onsets(asm.ms_raster(t - f.t, u, run_ms, f.n), groups)
                cols = [np.full_like(m, x) for x in (s, cut, k)]
                rows.append(np.stack([*cols, m, a], 1))
        f.run(BETWEEN_MS)
    return np.concatenate(rows), rate, np.array(high)


def life(args: tuple[int, str, int, np.ndarray]) -> tuple[np.ndarray, float]:
    seed, arm, topology, owner = args
    learned = None if ARMS[arm] is None else teach(seed, arm, topology)
    return respond(seed, topology, owner, learned)[:2]


def collect(seeds: list[int], topology: int, jobs: int) -> dict[str, Any]:
    with Pool(jobs) as pool:
        raw = exp1.find_assemblies(pool, topology)
        todo = [(s, arm, topology, raw["owner"]) for arm in ARMS for s in seeds]
        lives = pool.map(life, todo, chunksize=1)
    n = len(seeds)
    ev = [np.insert(np.insert(r, 0, i % n, 1), 0, i // n, 1) for i, (r, _) in enumerate(lives)]
    # arm, life, poke, cut, branch, ms, Assembly
    raw["events"] = np.concatenate(ev).astype(np.uint8)
    raw["rates"] = np.array([r for _, r in lives]).reshape(len(ARMS), n)
    raw["seeds"] = np.array(seeds)
    return raw


# ---------------------------------------------------------------- reading the result


def came_on(raw: dict[str, Any], cut: int = 0) -> np.ndarray:
    """(arm, life, poke, branch, Assembly, ms) onsets."""
    ev = raw["events"].astype(int)
    ev = ev[ev[:, 3] == cut]
    k = int(raw["owner"].max()) + 1
    branches = CUT_BRANCHES if cut else BRANCHES
    on = np.zeros((len(ARMS), len(raw["seeds"]), len(POKES), branches, k, RUN_MS), bool)
    on[ev[:, 0], ev[:, 1], ev[:, 2], ev[:, 4], ev[:, 6], ev[:, 5]] = True
    return on


def place_assemblies(before: np.ndarray) -> dict[str, tuple[int, float]]:
    """The Assembly a place turns on: over no poke, within 50 ms, and over the other places.
    ``before`` is (life, poke, branch, Assembly, ms) of the field before learning."""
    early = before[..., :DIRECT_MS].any(-1).mean((0, 2))
    extra = early[1:] - early[0]
    out = {}
    for i, p in enumerate(POKES[1:]):
        own = extra[i] - np.delete(extra, i, 0).max(0)
        out[p] = (int(own.argmax()), round(float(own.max()), 4))
    return out


def connected(on: np.ndarray, a: int, b: int) -> np.ndarray:
    """Per trial (trial, Assembly, ms): do steps of 1-50 ms lead from a's onset in the first
    50 ms to an onset of b before 200 ms? The steps in between may be any Assembly."""
    out = np.zeros(len(on), bool)
    for i, trial in enumerate(on):
        ms, who = np.nonzero(trial[:, :LAST_MS].T)
        live: list[int] = []
        for m, w in zip(ms, who, strict=True):
            linked = any(0 < m - x <= asm.LINK_MS for x in reversed(live))
            if w == b and linked and m >= FIRST_MS:
                out[i] = True
                break
            if linked or (w == a and m < DIRECT_MS):
                live.append(int(m))
    return out


def swapped(on: np.ndarray, rng: Any) -> np.ndarray:
    """Same onset times; which Assembly is swapped among the trials within the same 10 ms."""
    trial, who, ms = np.nonzero(on)
    slot = ms // 10
    new = np.empty_like(who)
    new[np.argsort(slot, kind="stable")] = who[np.lexsort((rng.random(len(who)), slot))]
    out = np.zeros_like(on)
    out[trial, new, ms] = True
    return out


def analyse(raw: dict[str, Any]) -> dict[str, Any]:
    boot = exp1.boot
    on, cut = came_on(raw), came_on(raw, 1)
    arms, n = list(ARMS), len(raw["seeds"])
    place = place_assemblies(on[0])
    out: dict[str, Any] = {
        "assemblies": on.shape[4],
        "place_assembly": {p: j for p, (j, _) in place.items()},
        "place_clear": {p: x for p, (_, x) in place.items()},
        "usable": all(place[p][1] >= CLEAR and place["L"][0] != place["R"][0] for p in "LR"),
        "rate_hz": {a: round(float(r.mean()), 3) for a, r in zip(arms, raw["rates"], strict=True)},
    }

    def share(x: np.ndarray, arm: str, a: str, b: str) -> np.ndarray:
        window = x[arms.index(arm), :, POKES.index(a), :, place[b][0], FIRST_MS:LAST_MS]
        return window.any(-1).mean(-1)

    def net(arm: str, a: str, b: str) -> np.ndarray:
        """Per life: b's Assembly comes on after a poke on a, minus without a poke."""
        return share(on, arm, a, b) - share(on, arm, "none", b)

    ways = {"L": "LR", "R": "RL"}  # poked place -> the arm in which the other one followed it
    pairs = [("L", "R"), ("R", "L")]
    taught = {a: net(ways[a], a, b) for a, b in pairs}
    against = {
        "reverse": {a: net(ways[b], a, b) for a, b in pairs},
        "mixed": {a: net("mixed", a, b) for a, b in pairs},
        "apart": {a: net("apart", a, b) for a, b in pairs},
        "before": {a: net("before", a, b) for a, b in pairs},
    }
    out["taught"] = boot((taught["L"] + taught["R"]) / 2)
    for k, v in against.items():
        out[k] = boot((v["L"] + v["R"]) / 2)
        d = {a: taught[a] - v[a] for a in "LR"}
        out[f"taught_minus_{k}"] = boot((d["L"] + d["R"]) / 2)
        for a, b in pairs:
            out[f"taught_minus_{k}_{a}{b}"] = boot(d[a])
    for a, b in pairs:
        arm = ways[a]
        for name in ("before", "LR", "RL", "mixed", "apart"):
            out[f"share_{a}{b}_{name}"] = boot(share(on, name, a, b))
            out[f"share_{a}{b}_{name}_none"] = boot(share(on, name, "none", b))
        direct = share(cut, arm, a, b) - share(cut, arm, "none", b)
        out[f"direct_{a}{b}"] = round(float(direct.mean()), 4)
        who = place[b][0]
        x = on[arms.index(arm)][:, :, :, who, :RUN_MS].mean((0, 2))
        gain = (x[POKES.index(a)] - x[0]).reshape(-1, 20).sum(1)
        out[f"when_{a}{b}"] = [round(float(g), 4) for g in gain]
    # same first poke and equally many pokes everywhere; only what followed the middle differs
    side = [net("MR", "M", "R") - net("ML", "M", "R"), net("ML", "M", "L") - net("MR", "M", "L")]
    out["side"] = boot((side[0] + side[1]) / 2)
    # linked all the way, against the same onsets with names swapped among trials
    rng = np.random.default_rng(1)
    all_way: dict[str, list[np.ndarray]] = {"taught": [], "reverse": []}
    null = []
    for a, b in pairs:
        for kind, arm in (("taught", ways[a]), ("reverse", ways[b])):
            x = on[arms.index(arm), :, POKES.index(a)].reshape(n * BRANCHES, on.shape[4], RUN_MS)
            at = place[a][0], place[b][0]
            all_way[kind].append(connected(x, *at).reshape(n, -1).mean(1))
            if kind == "taught":
                null.append([connected(swapped(x, rng), *at).mean() for _ in range(SWAPS)])
    t, r = ((v[0] + v[1]) / 2 for v in all_way.values())
    out["linked_taught"], out["linked_reverse"] = boot(t), boot(r)
    out["linked_minus_reverse"] = boot(t - r)
    chance = np.mean(null, 0)
    out["linked_null"] = round(float(chance.mean()), 4)
    out["linked_null_max"] = round(float(chance.max()), 4)
    out["verdict"] = {
        **{k: out[f"taught_minus_{k}"][1] > 0 for k in ("reverse", "mixed", "apart")},
        "linked": out["linked_taught"][1] > out["linked_null_max"],
    }
    out["verdict"]["order"] = all(out["verdict"][k] for k in ("reverse", "mixed", "apart"))
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Mean over wirings with a 95 % t interval, and the final lines of the plan."""
    keys = ["taught", "before", "taught_minus_reverse", "taught_minus_mixed"]
    keys += ["taught_minus_apart", "taught_minus_before", "side", "linked_minus_reverse"]
    out: dict[str, Any] = {"wirings": len(rows)}
    t95 = {7: 2.3646, 6: 2.4469, 5: 2.5706, 4: 2.7764, 3: 3.1824, 2: 4.3027, 1: 12.706}
    for k in keys:
        x = np.array([r[k][0] for r in rows])
        half = t95[len(x) - 1] * x.std(ddof=1) / len(x) ** 0.5
        out[k] = [round(float(v), 4) for v in (x.mean(), x.mean() - half, x.mean() + half)]
    out["order_wirings"] = sum(r["verdict"]["order"] for r in rows)
    out["linked_wirings"] = sum(r["verdict"]["linked"] for r in rows)
    three = all(out[f"taught_minus_{k}"][1] > 0 for k in ("reverse", "mixed", "apart"))
    out["verdict"] = {
        "order_learned": three and out["order_wirings"] >= ENOUGH,
        "aimed": out["side"][1] > 0,
        "linked": out["linked_wirings"] >= ENOUGH,
    }
    return out


def record(out: Path, summary: dict[str, Any], extra: dict[str, Any]) -> None:
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    metrics = {
        k: v[0] if isinstance(v, list) else v
        for k, v in summary.items()
        if isinstance(v, list | int | float)
        and not isinstance(v, bool)
        and not k.startswith("when_")
    }
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "assembly-chain",
        "agent": "claude-duet",
        "commit": commit or "unknown",
        "metrics": metrics,
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
        **extra,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    (out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[1000, 1048], help="first, last + 1")
    p.add_argument("--topology", type=int, default=51)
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
    where = exp1.shown(a.out)
    command = f"python research/assembly-chain/code/order.py --out {where}"
    if a.across:
        rows = [json.loads((d / "summary.json").read_text()) for d in a.across]
        summary = over_wirings([r for r in rows if r["usable"]])
        parts = [exp1.shown(d) for d in a.across]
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
        config = {"topology": a.topology, "pairs": PAIRS, "gap_ms": GAP_MS, "branches": BRANCHES}
        config |= {"idle": RULE.idle, "tau_ms": RULE.tau_ms, "idle_use": RULE.idle_use}
        extra = {
            "command": f"{command} --seeds {a.seeds[0]} {a.seeds[1]} --topology {a.topology}",
            "seeds": seeds,
            "config": config,
            "raw": [f"{where}/raw.npz"],
        }
    record(a.out, summary, extra)
    print(json.dumps(summary["verdict"], indent=1))


if __name__ == "__main__":
    main()
