"""After the fact: what changes in the chain and in the links as experiment 6 teaches longer?

    python research/assembly-chain/code/amount_where.py --out DIR [--root WIRINGS]

Reads the stored raw data of results/exp6/inh2. Per amount taught it counts how often each
step of the relay follows once the one before it happened, and where the excitatory weight
into the three Assemblies comes from. Not part of the plan; nothing is judged here.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import amount
import numpy as np
import order
import relay
from relay_where import shares, steps

EXP6 = Path(__file__).resolve().parents[1] / "results" / "exp6" / "inh2"


def links(raw: dict[str, np.ndarray], who: dict[str, int], topology: int) -> dict[str, float]:
    """Per arm the share of an Assembly's incoming excitatory weight that comes from ...

    self: itself; onward: the place taught just before it; back: the one taught just after."""
    f = order.Field(order.FieldPhysics(inhibition=float(raw["inhibition"])), 0, 1, topology)
    start = {(int(s), int(t)): w for s, t, w in zip(f.src, f.dst, f.w, strict=True) if w > 0}
    keys = sorted(start)
    src, dst = (raw["owner"][np.array([k[i] for k in keys])] for i in (0, 1))
    weights = {("before", 0): np.array([start[k] for k in keys])}
    for name, c in amount.NAMES.items():
        for arm in amount.TEACH[:2]:
            weights[arm, name] = raw["weights"][amount.CONDITIONS.index((arm, *c)) - 1].mean(0)

    def share(w: np.ndarray, a: str, b: str) -> float:
        into = dst == who[b]
        return float(w[into & (src == who[a])].sum() / w[into].sum())

    out = {}
    for name in ("before", *amount.NAMES):
        got: dict[str, list[float]] = {"self": [], "onward": [], "back": []}
        for arm in amount.TEACH[:2]:
            w = weights[("before", 0) if name == "before" else (arm, name)]
            got["self"] += [share(w, p, p) for p in arm]
            for a, b in zip(arm, arm[1:], strict=False):
                got["onward"].append(share(w, a, b))
                got["back"].append(share(w, b, a))
        out |= {f"{k}_{name}": float(np.mean(v)) for k, v in got.items()}
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, default=EXP6, help="directory of topology*/")
    a = p.parse_args()
    counts: dict[str, list[np.ndarray]] = {}
    shared: list[dict[str, float]] = []
    used, seeds = [], []
    for d in sorted(a.root.glob("topology*")):
        s = json.loads((d / "summary.json").read_text())
        if not s["usable"]:
            continue
        used.append(d.name)
        with np.load(d / "raw.npz") as z:
            raw = dict(z)
        seeds = [int(x) for x in raw["seeds"]]
        who = s["place_assembly"]
        on = {
            (arm, name): amount.came_on(raw, amount.CONDITIONS.index((arm, *c)))
            for name, c in amount.NAMES.items()
            for arm in amount.TEACH[:2]
        }
        for name in amount.NAMES:
            for i, kind in enumerate(("taught", "reverse")):
                total = np.zeros(4, int)
                for start, end in amount.ENDS:
                    x = on[relay.WAYS[start][i], name][:, order.POKES.index(start)]
                    total += steps(x.reshape(-1, *x.shape[2:]), who[start], who["M"], who[end])
                counts.setdefault(f"{kind}_{name}", []).append(total)
        shared.append(links(raw, who, s["topology"]))
    out: dict[str, object] = {"wirings": len(used)}
    for name, rows in counts.items():
        for step, v in zip(("start", "middle", "end"), shares(np.array(rows, float)), strict=True):
            out[f"{name}_{step}"] = v
    for k in shared[0]:
        out[f"share_{k}"] = round(float(np.mean([r[k] for r in shared])), 4)
    a.out.mkdir(parents=True, exist_ok=True)
    shown = order.exp1.shown
    order.record(
        a.out,
        out,
        {
            "command": f"python research/assembly-chain/code/amount_where.py --out {shown(a.out)}"
            + ("" if a.root == EXP6 else f" --root {shown(a.root)}"),
            "seeds": seeds,
            "config": {"wirings": used, "step_ms": relay.STEP_MS},
            "raw": [f"{shown(a.root)}/{d}/raw.npz" for d in used],
        },
    )
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
