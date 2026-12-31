"""After the fact: is B late only where another set of the day came with B's own cue?

    python research/runtime-endurance/code/shared.py research/runtime-endurance/results/exp2

The sets of the day are drawn by lot, so a later one can bring one of B's cues with other places
after it: for that cue the continuation did change. For every wiring and hour 14 to 24: how many
of B's three cues had come with another set by then, and early recall of B with the rule minus
without.
"""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import numpy as np
from day import World


def main() -> None:
    lives = Path(sys.argv[1]) / "lives"
    out: dict[str, dict[str, list[float]]] = {}
    for base in ("refill", "full"):
        by: dict[int, dict[int, list[float]]] = {}
        for p in sorted(lives.glob(f"{base}-stay_*.json.gz")):
            wiring = int(p.name.split("_")[1].split(".")[0])
            other = lives / f"{base}_{wiring}.json.gz"
            if not other.exists():
                continue
            sets = World(wiring).sets
            a, b = (json.loads(gzip.decompress(x.read_bytes()))["hours"] for x in (p, other))
            for ra, rb in zip(a, b, strict=True):
                if ra["hour"] <= 13:
                    continue
                came = ["E", "A", "C"] + [f"N{h}" for h in range(12, ra["hour"])]
                cues = {c for k in came for c, _ in sets[k]}
                n = sum(c in cues for c, _ in sets["B"])
                diff = ra["recall"]["B"][0] - rb["recall"]["B"][0]
                by.setdefault(n, {}).setdefault(wiring, []).append(diff)
        out[base] = {}
        for n, per in sorted(by.items()):
            means = [float(np.mean(v)) for v in per.values()]
            out[base][str(n)] = [round(float(np.mean(means)), 3), len(means)]
            print(f"{base}-stay - {base}, B, {n} cues shared: {np.mean(means):+.3f}"
                  f" ({len(means)} wirings)")  # fmt: skip
    (Path(sys.argv[1]) / "shared.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
