"""Numbers of experiment 2 looked at after the run (not in the plan, so not evidence).

    python research/spark-differentiation/code/exp2_after.py --raw .../exp2/raw.npz --out FILE

1. The question of experiment 1 (does the field lean on what experience made?) with its own 150 ms
   window, for every field, against the other world and against the units of equal work.
2. Do two units that quiet each other end up different? The correlation, over the pairs, of what
   the partners became: by experience (left life - right life) and by the luck of one life. The
   same pairs are read in the field without the links.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
from exp2 import FIELDS, N, load, lost
from field import net
from lab import ROLES, inner
from run import summary


def together(x: np.ndarray, pairs: np.ndarray) -> float:
    """x: cases x units x roles. Correlation of partners, each unit's value less the mean unit."""
    x = x - x.mean(1, keepdims=True)
    a, b = x[:, pairs[:, 0]], x[:, pairs[:, 1]]
    return float(np.mean((a * b).mean((0, 1)) / (x**2).mean((0, 1))))


def one(got: dict[Any, Any], cuts: list[Any], topology: int, seeds: list[int]) -> dict[str, float]:
    m: dict[str, float] = {}
    for name in FIELDS:
        rows = [r for r in cuts if r[0] == name and r[1] == topology]
        own, other, match = (lost([r for r in rows if r[2] == kind and (r[4] == r[6]) == same],
                                  window=150)[0]
                             for kind, same in (("took", True), ("took", False), ("match", True)))  # fmt: skip  # noqa: E501
        m[f"spikes_world_150ms_{name}"], m[f"spikes_match_150ms_{name}"] = own - other, own - match
    for name in list(FIELDS)[1:]:
        w = net(topology, 3.0, None, FIELDS[name])
        at = np.full(w.n, -1)
        at[inner(w)] = np.arange(len(inner(w)))
        pairs = at[np.stack([w.src[w.rival], w.dst[w.rival]], 1)]
        for field in ("none", name):
            r = np.stack([[(got[field, topology, s, x]["first"] + got[field, topology, s, x]["second"])[:, :N] / 2  # noqa: E501
                           for x in "LR"] for s in seeds])  # fmt: skip
            tag = f"{name}_links" + ("_absent" if field == "none" else "")
            luck = (r - r.mean(0)).reshape(-1, *r.shape[2:])
            by = (r[:, 0] - r[:, 1]).mean(0, keepdims=True)
            relay = [ROLES.index("relay")]
            m[f"partners_by_life_{tag}"] = together(luck, pairs)
            m[f"partners_by_experience_{tag}"] = together(by, pairs)
            m[f"partners_by_life_relay_{tag}"] = together(luck[..., relay], pairs)
    return m


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    got, cuts = load(args.raw)
    tops, seeds = (sorted({k[i] for k in got}) for i in (1, 2))
    m = summary({t: one(got, cuts, t, seeds) for t in tops})
    args.out.write_text(json.dumps({"metrics": m}, indent=1) + "\n")
    for k, v in m.items():
        if f"{k}_low" in m:
            print(f"{k:58s} {v:7.3f} [{m[k + '_low']:.3f}, {m[k + '_high']:.3f}]",
                  int(m[k + "_above_0"]))  # fmt: skip


if __name__ == "__main__":
    main()
