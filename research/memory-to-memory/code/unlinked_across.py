"""Small try 4 over all wirings: mean lead (own last end - other last end, points) and 2 s.e.

    python research/memory-to-memory/code/unlinked_across.py --out DIR

Then the same by how far apart the two middles are (one value per way). Exploration, no lines.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from chain_across import told

FAR = ((5, 5), (6, 10), (11, 15), (16, 20))  # receptors between the two middles


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    rows = [json.loads(f.read_text()) for f in sorted(p.parse_args().out.glob("t*/summary.json"))]

    def share(read: str, what: str) -> np.ndarray:
        return 100 * np.array([s[read][what] for s in rows])  # (wiring, way)

    print("| poke | own | other | M | B | lead ± 2 s.e., wirings above 0 |")
    for read in ("none", "start", "third"):
        four = " | ".join(f"{share(read, k).mean():.1f}" for k in ("own", "other", "M", "B"))
        print(f"| {read} | {four} | {told((share(read, 'own') - share(read, 'other')).mean(1))} |")
    apart = np.array([s["apart"] for s in rows]).ravel()
    lead = (share("start", "own") - share("start", "other")).ravel()
    rise = (share("start", "B") - share("none", "B")).ravel()
    print("| apart | ways | lead ± 2 s.e., ways above 0 | B rises by |")
    for lo, hi in FAR:
        on = (apart >= lo) & (apart <= hi)
        if on.sum() > 1:
            print(f"| {lo}-{hi} | {on.sum()} | {told(lead[on])} | {told(rise[on])} |")
    print("correlation, apart and lead:", np.corrcoef(apart, lead)[0, 1].round(2))


if __name__ == "__main__":
    main()
