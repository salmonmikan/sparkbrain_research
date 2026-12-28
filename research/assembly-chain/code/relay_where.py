"""After the fact: at which step does the relay of experiment 3 break off?

    python research/assembly-chain/code/relay_where.py --out DIR [--root WIRINGS]

Reads the stored raw data of results/exp3 (or of WIRINGS, such as results/exp4/inh2) and
counts, over the usable wirings, how often each step follows once the one before it happened.
Not part of the plan; nothing is judged here.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import order
import relay

EXP3 = Path(__file__).resolve().parents[1] / "results" / "exp3"


def steps(on: np.ndarray, a: int, m: int, b: int) -> np.ndarray:
    """Trials, of which a came on within 50 ms, of which then m, of which then b."""
    out = np.array([len(on), 0, 0, 0])
    for trial in on:
        first = np.flatnonzero(trial[a, : order.DIRECT_MS])
        middle = [x for x in np.flatnonzero(trial[m]) if (np.abs(x - first - 40.5) < 40).any()]
        last = np.flatnonzero(trial[b])
        end = any(((last - x >= 1) & (last - x <= relay.STEP_MS)).any() for x in middle)
        out[1:] += [len(first) > 0, len(middle) > 0, end]
    return out


def shares(x: np.ndarray) -> list[float]:
    """Mean over wirings of: started, then the middle, then the far end (each given the last)."""
    with np.errstate(invalid="ignore"):
        return [round(float(v), 4) for v in np.nanmean(x[:, 1:] / x[:, :-1], 0)]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, default=EXP3, help="directory of topology*/")
    a = p.parse_args()
    got: dict[str, list[np.ndarray]] = {k: [] for k in ("taught", "reverse", "before")}
    window: list[list[float]] = []
    used = []
    for d in sorted(a.root.glob("topology*")):
        s = json.loads((d / "summary.json").read_text())
        if not s["usable"]:
            continue
        used.append(d.name)
        with np.load(d / "raw.npz") as z:
            on = relay.came_on(dict(z))
        who = s["place_assembly"]
        for name in got:
            total = np.zeros(4, int)
            for start, end in (("L", "R"), ("R", "L")):
                arm = {"taught": 0, "reverse": 1}.get(name)
                arm = "before" if arm is None else relay.WAYS[start][arm]
                x = on[relay.ARMS.index(arm)][:, order.POKES.index(start)]
                total += steps(x.reshape(-1, *x.shape[2:]), who[start], who["M"], who[end])
            got[name].append(total)
        # how often an Assembly comes on in any 80 ms when nothing is poked
        quiet = on[[relay.ARMS.index("LMR"), relay.ARMS.index("RML")], :, 0]
        blocks = quiet.reshape(*quiet.shape[:-1], -1, relay.STEP_MS).any(-1)
        window.append([float(blocks[..., who[q], :].mean()) for q in "MLR"])
    out: dict[str, object] = {"wirings": len(used)}
    for name, rows in got.items():
        started, middle, end = shares(np.array(rows, float))
        out |= {f"{name}_start": started, f"{name}_middle": middle, f"{name}_end": end}
    quiet_mean = np.array(window).mean(0)
    out["quiet_middle"] = round(float(quiet_mean[0]), 4)
    out["quiet_end"] = round(float(quiet_mean[1:].mean()), 4)
    a.out.mkdir(parents=True, exist_ok=True)
    where = relay.order.exp1.shown(a.out)
    seeds = json.loads((a.root / used[0] / "result.json").read_text())["seeds"]
    raw = [f"{relay.order.exp1.shown(a.root)}/{d}/raw.npz" for d in used]
    order.record(
        a.out,
        out,
        {
            "command": f"python research/assembly-chain/code/relay_where.py --out {where}"
            + ("" if a.root == EXP3 else f" --root {relay.order.exp1.shown(a.root)}"),
            "seeds": seeds,
            "config": {"wirings": used, "step_ms": relay.STEP_MS},
            "raw": raw,
        },
    )
    print(json.dumps(out))


if __name__ == "__main__":
    main()
