"""Small try 3 over all wirings: mean lead (own last end - other last end, points) and 2 s.e.

    python research/memory-to-memory/code/chain_across.py --out DIR

Also prints the lead in paired differences. Exploration, no lines.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

ARMS, READS = ("turns", "back", "whole"), ("start", "cut_first", "cut_second", "second", "third")


def told(x: np.ndarray) -> str:
    return f"{x.mean():5.1f} ± {2 * x.std(ddof=1) / len(x) ** 0.5:3.1f}  {(x > 0).sum()}/{len(x)}"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    rows = [json.loads(f.read_text()) for f in sorted(p.parse_args().out.glob("t*/summary.json"))]

    def share(read: str, what: str) -> np.ndarray:
        return 100 * np.array([s[read][what] for s in rows])

    def lead(read: str) -> np.ndarray:
        return share(read, "own") - share(read, "other")

    print("| form | poke | own | other | M | B | lead ± 2 s.e., wirings above 0 |")
    for arm in ARMS:
        for read in READS:
            r = f"{arm}_{read}"
            four = " | ".join(f"{share(r, k).mean():.1f}" for k in ("own", "other", "M", "B"))
            print(f"| {arm} | {read} | {four} | {told(lead(r))} |")
    print("turns - back:", told(lead("turns_start") - lead("back_start")))
    for arm in ("turns", "whole"):
        for cut in ("cut_first", "cut_second"):
            print(f"{arm}, what {cut} costs:", told(lead(f"{arm}_start") - lead(f"{arm}_{cut}")))


if __name__ == "__main__":
    main()
