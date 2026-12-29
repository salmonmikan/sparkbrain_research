"""Experiment 3: born units that narrow when wrong, and one unit for all the ways a stimulus
comes. Does the number stop growing, with the same recall and no more mix-ups?

    python research/similar-stimuli/code/exp3.py --out OUT --part varied --seeds 3800 3848
    python research/similar-stimuli/code/exp3.py --out OUT --part same --seeds 3800 3848
    python research/similar-stimuli/code/exp3.py --out OUT --part long --seeds 4000 4016
    python research/similar-stimuli/code/exp3.py --out OUT --part hour --seeds 4000 4016
    python research/similar-stimuli/code/exp3.py --out OUT --check     # recompute from raw

The asking is exp1.py's, the counting exp2.py's.
"""

from __future__ import annotations

import argparse
import gzip
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

# before near.py puts surprise-birth, which has an exp2.py too, on the path
import exp2

# isort: split
import exp1
import numpy as np
from exp1 import RULE, WIRINGS, load, write_result
from exp2 import ALIKE, CHOSEN, STILL
from gather import Gather, Gathering
from narrow import Narrow, Narrowing
from near import Birth, Fan

ARMS: dict[str, tuple[tuple[Birth, Fan], Narrow, Gather | None]] = {
    "gather": (ALIKE, CHOSEN, Gather()),
    "narrow": (*exp2.ARMS["narrow"], None),
    "exact": (ALIKE, CHOSEN, Gather(whose="exact", regain=False)),
    "no_regain": (ALIKE, CHOSEN, Gather(regain=False)),
    "gather_only": (ALIKE, STILL, Gather(regain=False)),
    "alike": (*exp2.ARMS["alike"], None),
    "own": (*exp2.ARMS["own"], None),
    "never": (*exp2.ARMS["never"], None),
}
PARTS: dict[str, tuple[tuple[str, ...], int, bool]] = {  # arms, comings of each pair, altered
    "varied": (tuple(ARMS), 24, True),
    "same": (("gather", "narrow", "own", "never"), 8, False),
    "long": (("gather", "narrow", "exact", "gather_only", "alike", "never"), 360, True),
    "hour": (("gather", "narrow"), 720, True),
}


def build(seed: int, arm: str, total_ms: int, topology: int) -> Narrowing:
    (birth, fan), narrow, gather = ARMS[arm]
    if gather is None:
        return Narrowing(seed, birth, fan, narrow, RULE, total_ms, topology)
    return Gathering(seed, birth, fan, narrow, gather, RULE, total_ms, topology)


def job(args: tuple[Any, ...]) -> dict[str, Any]:
    row, life = exp1.live(*args, build=build)
    assert isinstance(life, Narrowing)
    return row | {"verdicts": life.verdicts, "missed": getattr(life, "missed", 0)}


def measure(r: dict[str, Any], part: str) -> dict[str, float]:
    q = exp2.measure(r, "long" if part == "hour" else part)
    q["missed"] = float(r["missed"])
    if part == "hour":
        q["alive_25to30"] = float(np.mean(r["alive"][1500:1800]))
    return q


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--part", choices=PARTS, default="varied")
    p.add_argument("--seeds", type=int, nargs=2, default=[3800, 3848], help="first, last + 1")
    p.add_argument("--wirings", type=int, default=341, help="the first of the eight")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from the raw rows")
    a = p.parse_args()

    def summed(part: str) -> dict[str, Any]:
        return json.loads(json.dumps(exp1.count(load(a.out), part, "gather", measure)))

    if a.check:
        part = json.loads((a.out / "result.json").read_text())["config"]["part"]
        if summed(part) != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match the raw rows")
        print("summary.json matches the raw rows")
        return
    arms, comings, varied = PARTS[a.part]
    seeds = list(range(*a.seeds))
    todo = [(s, arm, a.wirings + s % WIRINGS, comings, varied) for s in seeds for arm in arms]
    a.out.mkdir(parents=True, exist_ok=True)
    with Pool(a.jobs) as pool:
        rows = pool.map(job, todo, chunksize=1)
    with gzip.open(a.out / "raw.jsonl.gz", "wt") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    summary = summed(a.part)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    config = {
        "part": a.part,
        "arms": {
            x: {"birth": vars(b), "fan": vars(f), "narrow": vars(n), "gather": g and vars(g)}
            for x, ((b, f), n, g) in ARMS.items()
            if x in arms
        },
        "wirings": sorted({t for _, _, t, _, _ in todo}),
        "comings": comings,
    }
    write_result("exp3.py", a, seeds, config, summary)


if __name__ == "__main__":
    main()
