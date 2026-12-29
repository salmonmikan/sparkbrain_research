"""After the fact: at which step do the ways to cap the weight differ in experiment 7?

    python research/assembly-chain/code/apart_where.py --out DIR [--root WIRINGS]

Reads the stored raw data of results/exp7/inh2. Per way to cap and amount taught it counts
how often each step of the relay follows once the one before it happened, and where the
excitatory weight into the three Assemblies comes from. It also gives how much more the relay
shows with the group cap than with one cap, per order taught, wrong orders included. Not part
of the plan; nothing is judged here.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import amount
import apart
import numpy as np
import order
import relay
from relay_where import shares, steps

EXP7 = Path(__file__).resolve().parents[1] / "results" / "exp7" / "inh2"
SOURCES = ("self", "onward", "back", "others", "none")


def counts(raw: dict[str, np.ndarray], who: dict[str, int]) -> dict[str, np.ndarray]:
    """Per arm and condition: pokes, start came on, then the middle, then the other end."""
    out = {}
    for name, c in apart.NAMES.items():
        on = {arm: amount.came_on(raw, apart.CONDITIONS.index((arm, *c))) for arm in ("LMR", "RML")}
        for i, kind in enumerate(("taught", "reverse")):
            total = np.zeros(4, int)
            for start, end in amount.ENDS:
                x = on[relay.WAYS[start][i]][:, order.POKES.index(start)]
                total += steps(x.reshape(-1, *x.shape[2:]), who[start], who["M"], who[end])
            out[f"{kind}_{name}"] = total
    return out


def sources(raw: dict[str, np.ndarray], who: dict[str, int], topology: int) -> dict[str, float]:
    """Share of an Assembly's incoming excitatory weight, by where it comes from.

    self: itself; onward: the place taught just before it; back: the one taught just after;
    others: any other Assembly; none: units that belong to no Assembly."""
    src, dst, w0 = apart.links(topology)
    src, dst = raw["owner"][src], raw["owner"][dst]
    out = {}
    for name in ("before", *apart.NAMES):
        got: dict[str, list[float]] = {k: [] for k in SOURCES}
        for arm in ("LMR", "RML"):
            w = w0
            if name != "before":
                w = raw["weights"][apart.CONDITIONS.index((arm, *apart.NAMES[name])) - 1].mean(0)
            for i, place in enumerate(arm):
                into = dst == who[place]

                def share(come: np.ndarray, into: np.ndarray = into, w: np.ndarray = w) -> float:
                    return float(w[into & come].sum() / w[into].sum())

                got["self"].append(share(src == who[place]))
                got["others"].append(share((src >= 0) & ~np.isin(src, [who[p] for p in arm])))
                got["none"].append(share(src < 0))
                if i:
                    got["onward"].append(share(src == who[arm[i - 1]]))
                if i < 2:
                    got["back"].append(share(src == who[arm[i + 1]]))
        out |= {f"from_{k}_{name}": float(np.mean(v)) for k, v in got.items()}
    return out


def rises(rows: list[dict]) -> dict[str, list[float]]:
    """Relay with the group cap - with one cap, per order that was taught."""
    out = {}
    for n in apart.CYCLES:
        for kind in ("taught", "reverse", "shuffled"):
            x = [r[f"{kind}_group{n}"][0] - r[f"{kind}_one{n}"][0] for r in rows]
            out[f"rise_{kind}_{n}"] = amount.interval(np.array(x))
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, default=EXP7, help="directory of topology*/")
    a = p.parse_args()
    rows, came, kept, used, seeds = [], [], [], [], []
    for d in sorted(a.root.glob("topology*")):
        s = json.loads((d / "summary.json").read_text())
        if not s["usable"]:
            continue
        used.append(d.name)
        kept.append(s)
        with np.load(d / "raw.npz") as z:
            raw = dict(z)
        seeds = [int(x) for x in raw["seeds"]]
        rows.append(counts(raw, s["place_assembly"]))
        came.append(sources(raw, s["place_assembly"], s["topology"]))
    out: dict[str, object] = {"wirings": len(used)}
    for k in rows[0]:
        values = shares(np.array([r[k] for r in rows], float))
        for step, v in zip(("start", "middle", "end"), values, strict=True):
            out[f"{k}_{step}"] = v
    out |= {k: round(float(np.mean([c[k] for c in came])), 4) for k in came[0]}
    out |= rises(kept)
    a.out.mkdir(parents=True, exist_ok=True)
    shown = order.exp1.shown
    command = f"python research/assembly-chain/code/apart_where.py --out {shown(a.out)}"
    extra = {
        "command": command + ("" if a.root == EXP7 else f" --root {shown(a.root)}"),
        "seeds": seeds,
        "config": {"wirings": used, "step_ms": relay.STEP_MS},
        "raw": [f"{shown(a.root)}/{d}/raw.npz" for d in used],
    }
    order.record(a.out, out, extra)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
