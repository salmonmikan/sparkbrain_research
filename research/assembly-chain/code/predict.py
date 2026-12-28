"""Can one tell from the field before learning which wirings will chain after it?

    python research/assembly-chain/code/predict.py --out DIR --before ROOT
    python research/assembly-chain/code/predict.py --out DIR --before ROOT --after ROOT2
    python research/assembly-chain/code/predict.py --out DIR --check      # recompute

ROOT holds one topologyN per wiring from ``weaker.py --survey`` (the field before learning),
ROOT2 the same wirings taught, from other seeds. Without ``--after`` it only writes the
scores, so they can be fixed before anything is taught. The unit is a direction of a wiring
(L to R, R to L). Rules and lines: ../notes/exp5_plan_20261229.md.

carry  how often the middle Assembly comes on within 100 ms of poking the near end
back   connections from the far end's Assembly into the middle one: sum of weight as a share
       of the target's threshold, inhibitory ones negative, per unit of the middle Assembly
score  the two ranked over the directions, each centred and scaled, added
gain   the relay after the taught order minus after the reverse order
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import order
import relay
from field import LiveField

CARRY_MS, CHAINS, WIRINGS, LINE = 100, 0.1, 40, 0.4
BOOTS, SHUFFLES = 4000, 4000
FEATURES = ("score", "carry", "back")


def ranks(x: Any) -> np.ndarray:
    """0 for the smallest; ties share their mean rank."""
    x = np.asarray(x, float)
    _, first, count = np.unique(x, return_inverse=True, return_counts=True)
    below = np.concatenate([[0], np.cumsum(count)[:-1]])
    return (below + (count - 1) / 2)[first]


def standard(x: Any) -> np.ndarray:
    r = ranks(x)
    return (r - r.mean()) / (r.std() or 1.0)


def spearman(x: Any, y: Any) -> float:
    return float(np.mean(standard(x) * standard(y)))


def share_weights(topology: int) -> np.ndarray:
    """(source, target) weight before learning as a share of the target's threshold."""
    fld = LiveField(order.FieldPhysics(), noise_seed=0, topology_seed=topology).field
    n = len(fld.units)
    out = np.zeros((n, n))
    for edges in fld.outgoing.values():
        for e in edges:
            out[e.source_id, e.target_id] = e.weight / fld.units[e.target_id].base_threshold
    return out


def carry(raw: dict[str, Any], near: str, middle: int) -> float:
    on = relay.came_on(raw)[0][:, order.POKES.index(near)]
    return float(on[:, :, middle, :CARRY_MS].any(-1).mean())


def back(weights: np.ndarray, owner: np.ndarray, middle: int, far: int) -> float:
    into = weights[np.ix_(owner == far, owner == middle)]
    return float(into.sum() / into.shape[1])


def before(d: Path, topology: int) -> list[dict[str, Any]]:
    """carry and back for both directions, only from the field before learning."""
    with np.load(d / "raw.npz") as z:
        raw = dict(z)
    found = relay.places(relay.came_on(raw)[0])
    if not found["usable"]:
        return []
    who, weights = found["place_assembly"], share_weights(topology)
    return [
        {
            "topology": topology,
            "way": near + far,
            "carry": round(carry(raw, near, who["M"]), 4),
            "back": round(back(weights, raw["owner"], who["M"], who[far]), 4),
        }
        for near, far in (("L", "R"), ("R", "L"))
    ]


def gained(d: Path) -> dict[str, float] | None:
    """Relay in the taught order minus the reverse order, for each direction."""
    with np.load(d / "raw.npz") as z:
        raw = dict(z)
    on = relay.came_on(raw)
    found = relay.places(on[0])
    if not found["usable"]:
        return None
    who, out = found["place_assembly"], {}
    for near, far in (("L", "R"), ("R", "L")):
        rate = []
        for arm in relay.WAYS[near][:2]:
            x = on[relay.ARMS.index(arm), :, order.POKES.index(near)]
            x = x.reshape(-1, *x.shape[2:])
            rate.append(relay.relayed(x, who[near], who["M"], who[far]).mean())
        out[near + far] = round(float(rate[0] - rate[1]), 4)
    return out


def scored(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    s = standard([r["carry"] for r in rows]) + standard([r["back"] for r in rows])
    return [r | {"score": round(float(x), 4)} for r, x in zip(rows, s, strict=True)]


def judge(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Rank correlation with the gain. Wirings, not directions, are resampled and shuffled."""
    ids = sorted({r["topology"] for r in rows})
    by = {t: [r for r in rows if r["topology"] == t] for t in ids}
    gain = np.array([[r["gain"] for r in by[t]] for t in ids])
    rng = np.random.default_rng(0)
    draws = rng.integers(0, len(ids), (BOOTS, len(ids)))
    mixed = [rng.permutation(len(ids)) for _ in range(SHUFFLES)]
    out: dict[str, Any] = {"wirings": len(ids), "directions": len(rows)}
    chains = gain.ravel() >= CHAINS
    out["chaining"] = int(chains.sum())
    for k in FEATURES:
        x = np.array([[r[k] for r in by[t]] for t in ids])
        tail = 2.5 if k == "score" else 1.25  # two single features, so 97.5 % each
        boot = [spearman(x[i].ravel(), gain[i].ravel()) for i in draws]
        ends = np.percentile(boot, [tail, 100 - tail])
        rho = [spearman(x.ravel(), gain.ravel()), *ends]
        out[f"rho_{k}"] = [round(float(v), 4) for v in rho]
        null = [spearman(x.ravel(), gain[i].ravel()) for i in mixed]
        out[f"chance_{k}"] = round(float(np.percentile(null, 95)), 4)
        a, b = x.ravel()[chains], x.ravel()[~chains]
        if len(a) and len(b):
            wins = (a[:, None] > b).mean() + (a[:, None] == b).mean() / 2
            out[f"auc_{k}"] = round(float(wins), 4)
    third = np.array_split(np.argsort([r["score"] for r in rows], kind="stable"), 3)
    flat = np.array([r["gain"] for r in rows])
    for name, i in zip(("low", "mid", "high"), third, strict=True):
        out[f"gain_{name}"] = round(float(flat[i].mean()), 4)
        out[f"chaining_{name}"] = round(float((flat[i] >= CHAINS).mean()), 4)
    return out


def verdict(s: dict[str, Any]) -> dict[str, str]:
    mid, lo, hi = s["rho_score"]
    if s["wirings"] < WIRINGS:
        return {"predict": "not enough wirings"}
    told = "yes" if mid >= LINE and lo > 0 else "no" if hi < LINE or mid <= 0 else "undecided"
    return {"predict": told} | {k: "yes" if s[f"rho_{k}"][1] > 0 else "no" for k in FEATURES[1:]}


def build(root: Path, after: Path | None) -> dict[str, Any]:
    rows, unusable = [], []
    for d in sorted(root.glob("topology*"), key=lambda d: int(d.name[8:])):
        t = int(d.name[8:])
        got = before(d, t)
        rows += got
        unusable += [] if got else [t]
    rows = scored(rows)
    detail: dict[str, Any] = {"rows": rows, "unusable_before": unusable}
    if after is None:
        return {"wirings": len(rows) // 2, "detail": detail}
    gains = {t: gained(after / f"topology{t}") for t in sorted({r["topology"] for r in rows})}
    rows = [r | {"gain": gains[r["topology"]][r["way"]]} for r in rows if gains[r["topology"]]]
    detail |= {"rows": rows, "unusable_after": [t for t, g in gains.items() if g is None]}
    out = judge(rows)
    return out | {"verdict": verdict(out), "detail": detail}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--before", type=Path, help="survey of the wirings before learning")
    p.add_argument("--after", type=Path, help="the same wirings taught")
    p.add_argument("--check", action="store_true", help="recompute summary.json")
    a = p.parse_args()
    if a.check:
        root = order.ROOT
        inputs = json.loads((a.out / "result.json").read_text())["config"]
        after = root / inputs["after"] if inputs["after"] else None
        again = json.loads(json.dumps(build(root / inputs["before"], after)))
        if again != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit(f"{a.out}/summary.json does not match its raw files")
        print("summary.json matches its raw files")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    shown = order.exp1.shown
    summary = build(a.before, a.after)
    command = f"python research/assembly-chain/code/predict.py --out {shown(a.out)}"
    command += f" --before {shown(a.before)}" + (f" --after {shown(a.after)}" if a.after else "")
    roots = [a.before] + ([a.after] if a.after else [])
    raw = [f"{shown(d)}/raw.npz" for r in roots for d in sorted(r.glob("topology*"))]
    first = json.loads((a.before / Path(raw[0]).parent.name / "result.json").read_text())
    config = {
        "before": shown(a.before),
        "after": shown(a.after) if a.after else None,
        "inhibition": first["config"]["inhibition"],
        "carry_ms": CARRY_MS,
        "chains": CHAINS,
        "line": LINE,
    }
    extra = {"command": command, "seeds": first["seeds"], "config": config, "raw": raw}
    order.record(a.out, summary, extra)
    print(json.dumps({k: v for k, v in summary.items() if k != "detail"}))


if __name__ == "__main__":
    main()
