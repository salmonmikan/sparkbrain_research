"""Does the taught chain run through once the field's inhibition is weaker?

    python research/assembly-chain/code/weaker.py --out DIR --inhibition 2 --topology 80
    python research/assembly-chain/code/weaker.py --out DIR --inhibition 0 --topology 80 --survey
    python research/assembly-chain/code/weaker.py --out DIR --check       # recompute from raw
    python research/assembly-chain/code/weaker.py --out DIR --across ROOT # all wirings in ROOT

Experiment 3 (relay.py) unchanged except for one number, FieldPhysics.inhibition.
Strengths, lines and the correction for trying several: ../notes/exp4_plan_20261228.md.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import order
import relay

NOW, WEAKER = 4.0, (3.0, 2.5, 2.0)
WIRINGS, HIGH_HZ = 16, 50.0  # reverberation's line: 0.5 spikes per unit per 10 ms
SOME = 0.05  # a relay this common counts as "it happens" in the counts of directions
LEVEL = 1 - 0.05 / len(WEAKER)
MEASURES = ("relay", "reach", "step1", "step2")


def summarise(raw: dict[str, Any]) -> dict[str, Any]:
    if len(raw["rates"]) < len(relay.ARMS):  # only the field before learning was run
        on = relay.came_on(raw)
        s = {"assemblies": on.shape[4], **relay.places(on[0])}
        s["rate_hz"] = {"before": round(float(raw["rates"][0].mean()), 3)}
    else:
        s = relay.analyse(raw)
    s["inhibition"] = float(raw["inhibition"])
    s["split_half"] = round(float(raw["split_half"]), 4)
    high = raw["highs"] >= HIGH_HZ  # arm, life, run (at rest, then branch x poke), (50 ms, 200 ms)
    s["burst_rest"] = round(float(high[:, :, 0, 0].mean()), 4)
    s["burst_quiet"] = round(float(high[:, :, 1 :: len(order.POKES), 0].mean()), 4)
    s["runaway_lives"] = int(high[..., 1].any(-1).sum())
    s["held_200ms_hz"] = round(float(raw["highs"][..., 1].max()), 2)
    return s | (calm(raw, s, high[:, :, 1:, 0]) if "relay" in s else {})


def calm(raw: dict[str, Any], s: dict[str, Any], burst: np.ndarray) -> dict[str, Any]:
    """The relay over the trials without a burst (50 Hz held for 50 ms), per life."""
    on, who = relay.came_on(raw), s["place_assembly"]
    lives, pokes = on.shape[1], len(order.POKES)
    burst = burst.reshape(len(relay.ARMS), lives, order.BRANCHES, pokes)
    got: dict[str, list[np.ndarray]] = {k: [] for k in ("taught", "reverse", "shuffled")}
    share = []
    for a, b in (("L", "R"), ("R", "L")):
        taught, reverse, _ = relay.WAYS[a]
        for k, arm in zip(got, (taught, reverse, "shuffled"), strict=True):
            at = relay.ARMS.index(arm), slice(None), order.POKES.index(a)
            trials = on[at].reshape(lives * order.BRANCHES, on.shape[4], relay.RUN_MS)
            hit = relay.relayed(trials, who[a], who["M"], who[b]).reshape(lives, -1)
            keep = ~burst[at[0], :, :, at[2]]
            got[k].append((hit & keep).sum(1) / np.maximum(keep.sum(1), 1))
            if k == "taught":
                share.append(1 - keep.mean())
    both = {k: (v[0] + v[1]) / 2 for k, v in got.items()}
    boot = order.exp1.boot
    out = {f"calm_minus_{k}": boot(both["taught"] - both[k]) for k in ("reverse", "shuffled")}
    return {"burst_taught": round(float(np.mean(share)), 4), "calm": boot(both["taught"]), **out}


def t_quantile(level: float, df: int) -> float:
    """Two-sided Student t limit, by integrating the density."""
    x = np.linspace(0, 60, 600_001)
    log_c = math.lgamma((df + 1) / 2) - math.lgamma(df / 2) - 0.5 * math.log(df * math.pi)
    y = np.exp(log_c - (df + 1) / 2 * np.log1p(x * x / df))
    inside = np.concatenate([[0], np.cumsum((y[1:] + y[:-1]) * (x[1] - x[0]))])
    return float(np.interp(level, inside, x))


def interval(x: np.ndarray) -> list[float]:
    half = t_quantile(LEVEL, len(x) - 1) * x.std(ddof=1) / len(x) ** 0.5
    return [round(float(v), 4) for v in (x.mean(), x.mean() - half, x.mean() + half)]


def at_strength(rows: list[dict[str, Any]], now: dict[int, dict[str, Any]]) -> dict[str, Any]:
    """The lines of the plan for one strength; ``now`` is the same wirings at strength 4."""
    out: dict[str, Any] = {"wirings": len(rows)}
    for m in MEASURES:
        for k in (m, *(f"{m}_minus_{a}" for a in relay.AGAINST)):
            out[k] = interval(np.array([r[k][0] for r in rows]))
    for k in ("relay", "middle", "step1", "step2"):
        out[f"{k}_wirings"] = sum(r["verdict"][k] for r in rows)
    out["relay_null"] = round(float(np.mean([r["relay_null"] for r in rows])), 4)
    out["relay_max_wiring"] = max(r["relay"][0] for r in rows)
    ways = np.array([[r["relay_LR"][0], r["relay_RL"][0]] for r in rows])
    out["one_way_wirings"] = int((ways.max(1) >= SOME).sum())
    out["both_ways_wirings"] = int((ways.min(1) >= SOME).sum())
    for k in ("calm", "calm_minus_reverse", "calm_minus_shuffled"):
        out[k] = interval(np.array([r[k][0] for r in rows]))
    for k in ("burst_rest", "burst_quiet", "burst_taught"):
        out[k] = round(float(np.mean([r[k] for r in rows])), 4)
    out["runaway_lives"] = sum(r["runaway_lives"] for r in rows)
    out["held_200ms_hz"] = max(r["held_200ms_hz"] for r in rows)
    paired = [(r, now[r["topology"]]) for r in rows if r["topology"] in now]
    if rows[0]["inhibition"] != NOW:
        out["paired_wirings"] = len(paired)
        for k in ("relay", "relay_minus_reverse", "relay_minus_shuffled"):
            out[f"gain_{k}"] = interval(np.array([a[k][0] - b[k][0] for a, b in paired]))

    def clear(name: str, *over: str) -> bool:
        return all(out[f"{name}_minus_{k}"][1] > 0 for k in over)

    lean = clear("relay", "reverse", "shuffled") and clear("calm", "reverse", "shuffled")
    out["verdict"] = {
        "relay": lean
        and out["relay_wirings"] >= relay.ENOUGH * WIRINGS
        and out["runaway_lives"] == 0,
        "lean": lean,
        "middle": clear("relay", "skip"),
        "step": clear("step1", "reverse", "shuffled") and clear("step2", "reverse", "shuffled"),
    }
    if "gain_relay" in out:
        out["verdict"]["cause"] = all(
            out[f"gain_relay_minus_{k}"][1] > 0 for k in ("reverse", "shuffled")
        )
    return out


def across(root: Path) -> tuple[dict[str, Any], list[Path]]:
    dirs = sorted(d.parent for d in root.glob("inh*/topology*/summary.json"))
    rows = [json.loads((d / "summary.json").read_text()) for d in dirs]
    now = {r["topology"]: r for r in rows if r["inhibition"] == NOW and r["usable"]}
    out: dict[str, Any] = {"level": round(LEVEL, 4)}
    for x in sorted({r["inhibition"] for r in rows}, reverse=True):
        all_run = [r for r in rows if r["inhibition"] == x]
        used = [r for r in all_run if r["usable"]]
        got: dict[str, Any] = {"run": len(all_run), "usable": len(used)}
        if x in (NOW, *WEAKER) and len(used) >= WIRINGS:  # the plan: fewer, no verdict
            got |= at_strength(used, now)
        else:
            got["burst_rest"] = round(float(np.mean([r["burst_rest"] for r in all_run])), 4)
            got["held_200ms_hz"] = max(r["held_200ms_hz"] for r in all_run)
            got["runaway_lives"] = sum(r["runaway_lives"] for r in all_run)
        out[f"inh{x:g}"] = got
    return out, dirs


def flat(summary: dict[str, Any]) -> dict[str, float]:
    """inh2_relay and so on, for result.json."""
    return {
        f"{strength}_{k}": v[0] if isinstance(v, list) else v
        for strength, got in summary.items()
        if isinstance(got, dict)
        for k, v in got.items()
        if not isinstance(v, dict)
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--inhibition", type=float, default=NOW)
    p.add_argument("--seeds", type=int, nargs=2, default=[1200, 1224], help="first, last + 1")
    p.add_argument("--topology", type=int, default=80)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--survey", action="store_true", help="only the field before learning")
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
    command = f"python research/assembly-chain/code/weaker.py --out {shown(a.out)}"
    seeds = list(range(*a.seeds))
    if a.across:
        summary, dirs = across(a.across)
        extra = {
            "metrics": flat(summary),
            "command": f"{command} --across {shown(a.across)}",
            "seeds": seeds,
            "config": {"strengths": [NOW, *WEAKER], "level": LEVEL},
            "raw": [f"{shown(d)}/summary.json" for d in dirs],
        }
    else:
        physics = order.FieldPhysics(inhibition=a.inhibition)
        arms = relay.ARMS[:1] if a.survey else relay.ARMS
        raw = relay.collect(seeds, a.topology, a.jobs, physics, arms)
        raw["inhibition"] = np.array(a.inhibition)
        raw["events"] = np.asfortranarray(raw["events"])  # column by column: half the size
        np.savez_compressed(a.out / "raw.npz", **raw)
        summary = summarise(raw) | {"topology": a.topology}
        extra = {
            "command": f"{command} --inhibition {a.inhibition:g} --topology {a.topology} "
            f"--seeds {a.seeds[0]} {a.seeds[1]}" + (" --survey" if a.survey else ""),
            "seeds": seeds,
            "config": {
                "inhibition": a.inhibition,
                "topology": a.topology,
                "cycles": order.PAIRS,
                "gap_ms": relay.GAP_MS,
                "branches": order.BRANCHES,
                "step_ms": relay.STEP_MS,
                "idle": order.RULE.idle,
                "tau_ms": order.RULE.tau_ms,
                "idle_use": order.RULE.idle_use,
            },
            "raw": [f"{shown(a.out)}/raw.npz"],
        }
    order.record(a.out, summary, extra)
    print(json.dumps({"usable": summary.get("usable"), **summary.get("verdict", {})}))


if __name__ == "__main__":
    main()
