"""Where does recall stop, and is it the field or the moment? Looked at after the main run.

    python research/spontaneous-recall/code/two_where.py --out DIR --root .../exp2/main

Reads the raw.npz of two_recall.py; no field runs again. Per wiring, then the mean over wirings:

  on         how often a minute the place an order starts from comes on, taught and not
  middle     of those times, how often its middle comes on 1-40 ms later
  end        of the times the middle followed, how often the own (and the other) end follows
  same       held and alive are the same connections with another run of noise: if an order comes
             up in one of them, how often does it in the other
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import two_recall
from two_recall import ARM, OWN, RUNS, STEP_MS, UP, amount, order, two


def follows(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    """For each of first, the next onset of second if it is 1-40 ms later, otherwise -1."""
    i = np.searchsorted(second, first, "right")
    nxt = np.append(second, 1 << 40)[i]
    return np.where(nxt <= first + STEP_MS, nxt, -1)


def wiring(path: Path) -> dict[str, Any]:
    with np.load(path / "raw.npz") as z:
        raw = {k: z[k] for k in ("onsets", "seeds", "quiet_ms", "owner")}
    ev, n = raw["onsets"].astype(np.int64), len(raw["seeds"])
    held = ev[ev[:, 2] == 0]
    minutes = int(raw["quiet_ms"]) / 60_000
    out: dict[str, Any] = {"topology": int(path.name.removeprefix("topology"))}
    for name in ("taught", "none"):
        starts = middles = own = other = 0
        for pair in two.PAIRS:
            arm = ARM[pair] if name == "taught" else ARM["none"]
            for i in range(n):
                e = held[(held[:, 0] == arm) & (held[:, 1] == i)]
                at = {p: np.sort(e[e[:, 3] == j, 4]) for j, p in enumerate(two.NAMES)}
                for right, wrong in OWN[pair]:
                    a, m, b = RUNS[right]
                    x = follows(at[a], at[m])
                    x = x[x >= 0]
                    starts, middles = starts + len(at[a]), middles + len(x)
                    own += int((follows(x, at[b]) >= 0).sum())
                    other += int((follows(x, at[RUNS[wrong][2]]) >= 0).sum())
        out[f"on_{name}"] = starts / (4 * n * minutes)
        out[f"middle_{name}"] = middles / max(starts, 1)
        out[f"own_end_{name}"], out[f"other_end_{name}"] = (
            x / max(middles, 1) for x in (own, other)
        )
    run = two_recall.per_minute(raw)["run"]
    up = np.stack([
        [run[ARM[p], m][:, [r for r, _ in OWN[p]]] >= UP for p in two.PAIRS] for m in (0, 1)
    ])  # fmt: skip
    out["held"], out["alive"], out["again"] = (
        float(x.mean()) for x in (up[0], up[1], up[0] & up[1])
    )
    return {k: round(v, 4) if isinstance(v, float) else v for k, v in out.items()}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True, help="the wirings of the main run")
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    found = sorted(a.root.glob("topology*/summary.json"))
    dirs = [d.parent for d in found if json.loads(d.read_text())["usable"]]
    with Pool(a.jobs) as pool:
        rows = pool.map(wiring, dirs, chunksize=1)
    col = {k: np.array([r[k] for r in rows], float) for k in rows[0] if k != "topology"}
    summary: dict[str, Any] = {"wirings": len(rows)}
    summary |= {k: amount.interval(x, 0.95) for k, x in col.items()}
    summary["same"] = round(float(2 * col["again"].sum() / (col["held"] + col["alive"]).sum()), 4)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "wirings.json").write_text(json.dumps(rows, indent=1) + "\n")
    shown = order.exp1.shown
    command = f"python research/spontaneous-recall/code/two_where.py --out {shown(a.out)}"
    extra = {"theme": "spontaneous-recall", "command": f"{command} --root {shown(a.root)}"}
    extra |= {
        "raw": [f"{shown(d)}/raw.npz" for d in dirs],
        "config": {"step_ms": STEP_MS, "up": UP},
    }
    extra["seeds"] = list(range(*two_recall.SEEDS))
    order.record(a.out, summary, extra)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
