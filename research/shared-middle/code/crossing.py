"""Two orders through one middle place: does what follows depend on where the firing came from?

    python research/shared-middle/code/crossing.py --out DIR --topology 1300
    python research/shared-middle/code/crossing.py --out DIR --check       # recompute from raw
    python research/shared-middle/code/crossing.py --out DIR --across ROOT # all wirings in ROOT

A -> M -> B and C -> M -> D ("shared") or C -> N -> D ("separate") are taught mixed, and again with
the ends exchanged. Then the start alone is poked, or the start and 40 ms later its middle. Each is
read three times from the same moments: as it is, with the units of the middle silenced, and with
as many units of a place silenced that this order does not pass. If the difference between the ends
goes through the middle, it goes away in the second and not in the third.
Lines: ../notes/exp1_plan_20261231.md.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import base  # first: it puts the shared code on the path

# isort: split
import amount
import numpy as np
import order
import relay
import two

FIRST, NEEDED, SEEDS = 1300, 32, (9820, 9832)
TASKS = ("separate", "shared")
CONDITIONS = [(t, p) for t in TASKS for p in two.PAIRS]
CUTS = ("whole", "middle", "elsewhere")
# what is read: (order, poke, cut). "direct": the new connections start -> ends are taken out
READS = [(i, poke, cut) for i in (0, 1) for poke in ("start", "both") for cut in CUTS]
READS += [(i, "start", "direct") for i in (0, 1)] + [(i, "mid", "whole") for i in (0, 1)]
READS += [(0, "none", "whole")]
WINDOW = {"start": (10, 80), "mid": (10, 80), "both": (50, 120)}  # when an end counts, ms
HEAR_MS = 35  # the middle's firing from its poke on
NAMES = [f"{p}_{c}" for p in ("start", "both") for c in CUTS] + ["start_direct", "mid_whole"]
JUDGED = ("shared_lead", "cost", "through_shared", "through_separate")
LEVEL = 1 - 0.05 / len(JUDGED)


def schedule(poke: str, way: tuple[str, ...], at: dict[str, int]) -> Any:
    names = {"none": "", "start": way[0], "mid": way[1], "both": way[0] + way[1]}
    return base.stroke(names[poke], at)


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Onsets (read, branch, ms, Assembly), the middle's firing after ``both``, new connections."""
    seed, condition, topology, owner, at = args
    task, pair = condition or ("shared", "X")
    ways = base.orders(task, pair)
    learned, new = None, np.zeros((0, 4))
    if condition:
        taught = [base.stroke("".join(w), at) for w in ways]
        learned, new = base.teach(seed, topology, [taught[k] for k in base.turns(seed)])
    f = base.Reader(3_000_000 + seed, topology, learned, new, order.BRANCHES)
    ends = np.concatenate([base.zone(at[w[-1]]) for w in ways])
    todo = []
    for i, poke, cut in READS:
        way, other = ways[i], "N" if task == "shared" else ways[1 - i][1]
        keep = {
            "whole": lambda: None,
            "middle": lambda way=way: f.without(base.zone(at[way[1]])),
            "elsewhere": lambda other=other: f.without(base.zone(at[other])),
            "direct": lambda way=way: f.no_new(new, base.zone(at[way[0]]), ends),
        }[cut]()
        todo.append((schedule(poke, way, at), keep))
    groups = [np.flatnonzero(owner == j) for j in range(owner.max() + 1)]
    got, rows = f.read(todo), []
    heard = np.zeros((2, order.BRANCHES, base.zone(0).size), bool)
    for b, row in enumerate(got):
        for k, (t, u) in enumerate(row):
            who, ms = np.nonzero(base.onsets(t, u, groups, base.RUN_MS))
            rows.append(np.stack([np.full_like(ms, k), np.full_like(ms, b), ms, who], 1))
        for i, way in enumerate(ways):
            t, u = row[READS.index((i, "both", "whole"))]
            x = base.fired(t, u, base.GAP, base.GAP + HEAR_MS)
            heard[i, b] = x[base.zone(at[way[1]])]
    return np.concatenate(rows), heard, new


def pack(got: list[Any], n: int) -> dict[str, np.ndarray]:
    # condition, life, read, branch, ms, Assembly
    rows = [np.insert(np.insert(g[0], 0, i % n, 1), 0, i // n, 1) for i, g in enumerate(got)]
    return {
        "events": np.asfortranarray(np.concatenate(rows).astype(np.uint8)),
        "heard": np.packbits(np.array([g[1] for g in got]).reshape(-1, n, *got[0][1].shape), -1),
        "new": np.array([len(g[2]) for g in got], np.int32).reshape(-1, n),
    }


def collect(seeds: list[int], topology: int, jobs: int) -> dict[str, Any]:
    """Teaches only if fresh seeds, before learning, confirm that the chosen places differ."""
    n = len(seeds)
    with Pool(jobs) as pool:
        raw = order.exp1.find_assemblies(pool, topology, base.PHYSICS)
        owner = raw["owner"]
        todo = [(s, topology, owner, base.PHYSICS) for s in two.SCREEN]
        raw["screen"] = np.mean(pool.map(two.screen, todo, chunksize=1), 0)
        at = two.choose(raw["screen"], topology)
        raw |= {"at": np.array(list(at.values()), int), "seeds": np.array(seeds)}
        if not at:
            return raw
        todo = [(s, None, topology, owner, base.PHYSICS, at) for s in seeds]
        got = pool.map(two.life, todo, 1)
        raw |= {f"before_{k}": v for k, v in two.pack(got, n).items()}
        if two.held_out(raw)["usable"]:
            todo = [(s, c, topology, owner, at) for c in (*CONDITIONS, None) for s in seeds]
            raw |= pack(pool.map(life, todo, chunksize=1), n)
    return raw


# ---------------------------------------------------------------- reading the result


def ends_on(raw: dict[str, Any], c: int, who: dict[str, int], ways: Any) -> np.ndarray:
    """(own / other end, life, read, branch): did it come on in the window of this poke?"""
    ev = raw["events"][raw["events"][:, 0] == c].astype(int)
    out = np.zeros((2, len(raw["seeds"]), len(READS), order.BRANCHES), bool)
    for k, (i, poke, _) in enumerate(READS):
        lo, hi = WINDOW.get(poke, WINDOW["start"])
        for e, end in enumerate((ways[i][-1], ways[1 - i][-1])):
            x = ev[(ev[:, 2] == k) & (ev[:, 5] == who[end]) & (ev[:, 4] >= lo) & (ev[:, 4] < hi)]
            out[e, x[:, 1], k, x[:, 3]] = True
    return out


def told_apart(heard: np.ndarray) -> np.ndarray:
    """Per life: is a trial's firing of the middle (way, branch, unit) nearer to the mean of the
    other trials that came the same way? 0.5: the middle does not show where it came from."""
    x = np.unpackbits(heard, axis=-1).astype(float)
    n, total = x.shape[2], x.sum(2, keepdims=True)
    same = (total - x) / (n - 1)
    other = np.flip(total, 1) / n
    a, b = ((x - same) ** 2).sum(-1), ((x - other) ** 2).sum(-1)
    return np.where(np.isclose(a, b), 0.5, a < b).mean((1, 2))


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    boot = order.exp1.boot
    out: dict[str, Any] = {"topology": topology, "assemblies": int(raw["owner"].max()) + 1}
    out |= two.held_out(raw)
    if not out["usable"]:
        return out
    who = out["place_assembly"]
    for task in TASKS:
        got: dict[str, list[np.ndarray]] = {}
        for pair in two.PAIRS:
            c, ways = CONDITIONS.index((task, pair)), base.orders(task, pair)
            share = ends_on(raw, c, who, ways).mean(-1)  # own / other, life, read
            rest = share[:, :, READS.index((0, "none", "whole"))]
            got.setdefault("rest", []).append(rest.mean(0))
            for k, (i, poke, cut) in enumerate(READS):
                if poke == "none":
                    continue
                own, other = share[..., k]
                name = f"{poke}_{cut}"
                got.setdefault(f"own_{name}", []).append(own)
                got.setdefault(f"other_{name}", []).append(other)
                got.setdefault(f"lead_{name}", []).append(own - other)
                if name == "start_whole":
                    got.setdefault(f"lead_{ways[i][0]}", []).append(own - other)
                    got.setdefault("gain", []).append(own - rest[i])
        s = {k: np.mean(v, 0) for k, v in got.items()}
        for poke in ("start", "both"):  # what is lost with the middle, beyond any place
            s[f"through_{poke}"] = s[f"lead_{poke}_elsewhere"] - s[f"lead_{poke}_middle"]
        both = [CONDITIONS.index((task, p)) for p in two.PAIRS]
        if task == "shared":  # only there do both ways pass the same units
            s["told"] = np.mean([told_apart(raw["heard"][c]) for c in both], 0)
        s = {k: boot(v) for k, v in s.items()}
        out |= {f"{k}_{task}": v for k, v in s.items()}
        out[f"new_{task}"] = round(float(raw["new"][both].mean()), 1)
        out[f"passes_{task}"] = bool(
            s["lead_start_whole"][1] > 0
            and s["gain"][1] > 0
            and min(s["lead_A"][0], s["lead_C"][0]) > 0
        )
    out["told_before"] = boot(told_apart(raw["heard"][len(CONDITIONS)]))
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    out: dict[str, Any] = {"wirings": len(rows)}
    listed = [k for k, v in rows[0].items() if isinstance(v, list)]
    out |= {k: amount.interval(col(k), LEVEL) for k in listed}
    for t in TASKS:
        out[f"passes_{t}"] = int(col(f"passes_{t}").sum())
        out[f"new_{t}"] = round(float(col(f"new_{t}").mean()), 1)
    for k in ("lead_start_whole", "own_start_whole", "other_start_whole", "through_start"):
        out[f"cost_{k}"] = amount.interval(col(f"{k}_separate") - col(f"{k}_shared"), LEVEL)
    out["told_gain"] = amount.interval(col("told_shared") - col("told_before"), LEVEL)

    def small(x: list[float]) -> bool:
        return x[1] > -amount.FLAT and x[2] < amount.FLAT

    apart = {
        t: bool(out[f"lead_start_whole_{t}"][1] > 0 and out[f"passes_{t}"] >= 0.75 * len(rows))
        for t in TASKS
    }
    cost, through = out["cost_lead_start_whole"], out["through_start_shared"]
    return out | {
        "verdict": {
            "told_apart_shared": apart["shared"],
            "told_apart_separate": apart["separate"],
            "sharing_costs": cost[1] > 0,
            "sharing_free": small(cost),
            "through_middle_separate": out["through_start_separate"][1] > 0,
            "through_middle_shared": through[1] > 0,
            "middle_carries_none_shared": through[2] < amount.FLAT,
        }
    }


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
    shown, seeds = order.exp1.shown, list(range(*a.seeds))
    command = f"python research/shared-middle/code/crossing.py --out {shown(a.out)}"
    config: dict[str, Any] = {"width": two.WIDTH, "inhibition": two.INHIBITION, "level": LEVEL}
    config |= {"cycles": two.CYCLES, "gap_ms": relay.GAP_MS, "window_ms": WINDOW}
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
        raw = collect(seeds, a.topology, a.jobs)
        np.savez_compressed(a.out / "raw.npz", **raw)
        summary = summarise(raw, a.topology)
        config |= {"topology": a.topology, "branches": order.BRANCHES}
        extra = {
            "command": f"{command} --topology {a.topology} --seeds {a.seeds[0]} {a.seeds[1]}",
            "raw": [f"{shown(a.out)}/raw.npz"],
        }
    base.record(a.out, summary, extra | {"seeds": seeds, "config": config})
    print(json.dumps({"usable": summary.get("usable"), **summary.get("verdict", {})}))


if __name__ == "__main__":
    main()
