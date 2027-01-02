"""After small try 3: whose middle did the altered middle come to resemble?

    python research/seasoned-links/code/overlap.py --run DIR

The place put into M_i' is drawn from the same eight places as the other middles, so M_i' may share
two places with M_j as well as with M_i. A unit that answers to two places then rightly brings B_i
after M_j. This counts how often A_j brings B_i apart for pairs that share two places and pairs
that share fewer. Nothing is run again. Seen after the results, no lines.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import day
import links

# isort: split
import numpy as np


def split(run: Path) -> dict[str, dict[str, list[float]]]:
    """For each arm the share in which B came on, by kind of pair, one value for each wiring."""
    out: dict[str, dict[str, list[float]]] = {}
    for f in sorted(run.glob("topology*.json")):
        r = json.loads(f.read_text())
        c = links.chains(1000 * day.DAY + 2 * r["topology"])
        for arm in (k for k in r if k.endswith("alike")):
            m = np.array([w.count("1") / len(w) for w in r[arm]["tries"]["as_is"]["B"]])
            kinds: dict[str, list[float]] = {"own": [], "two shared": [], "fewer": []}
            for (i, j), v in np.ndenumerate(m.reshape(3, 3)):
                same = len(set(c["M"][i]) & set(c["like"][j]))
                kinds["own" if i == j else "two shared" if same == 2 else "fewer"].append(v)
            for kind, v in kinds.items():
                if v:
                    out.setdefault(arm, {}).setdefault(kind, []).append(float(np.mean(v)))
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    for arm, kinds in split(p.parse_args().run).items():
        for kind, v in kinds.items():
            print(f"{arm:13}{kind:11}{100 * np.mean(v):4.0f}  wirings {len(v)}",
                  [round(100 * x) for x in v])  # fmt: skip


if __name__ == "__main__":
    main()
