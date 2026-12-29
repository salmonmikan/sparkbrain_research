"""Experiment 4: a stimulus may have a second born unit when its own missed it. Does the recall
that one unit per stimulus cost come back, while the number still stops growing?

    python research/similar-stimuli/code/exp4.py --out OUT --part varied --seeds 4200 4296
    python research/similar-stimuli/code/exp4.py --out OUT --part same --seeds 4200 4248
    python research/similar-stimuli/code/exp4.py --out OUT --part long --seeds 4400 4432
    python research/similar-stimuli/code/exp4.py --out OUT --part hour --seeds 4400 4416
    python research/similar-stimuli/code/exp4.py --out OUT --check     # recompute from raw

The asking is exp1.py's, the counting exp2.py's and exp3.py's.
"""

from __future__ import annotations

import argparse
import gzip
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

# before near.py puts surprise-birth, which has an exp2.py and an exp3.py too, on the path
import exp3

# isort: split
import exp1
from exp1 import RULE, WIRINGS, load, write_result
from exp3 import ALIKE, CHOSEN
from gather import Gather
from narrow import Narrowing
from second import Second, Seconding

SECONDS = {"second": Second(), "wait": Second(after=2), "many": Second(most=0)}
PARTS: dict[str, tuple[tuple[str, ...], int, bool]] = {  # arms, comings of each pair, altered
    "varied": (("second", "wait", "many", "gather", "narrow", "alike", "never"), 24, True),
    "same": (("second", "gather", "narrow", "never"), 8, False),
    "long": (("second", "wait", "many", "gather", "narrow", "never"), 360, True),
    "hour": (("second", "narrow"), 720, True),
}


def build(seed: int, arm: str, total_ms: int, topology: int) -> Narrowing:
    if arm not in SECONDS:
        return exp3.build(seed, arm, total_ms, topology)
    second = SECONDS[arm]
    return Seconding(seed, *ALIKE, CHOSEN, Gather(), second, RULE, total_ms, topology)


def job(args: tuple[Any, ...]) -> dict[str, Any]:
    row, life = exp1.live(*args, build=build)
    assert isinstance(life, Narrowing)
    more = {k: getattr(life, k, 0) for k in ("missed", "seconds")}
    return row | {"verdicts": life.verdicts} | more


def measure(r: dict[str, Any], part: str) -> dict[str, float]:
    return exp3.measure(r, part) | {"seconds": float(r["seconds"])}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--part", choices=PARTS, default="varied")
    p.add_argument("--seeds", type=int, nargs=2, default=[4200, 4296], help="first, last + 1")
    p.add_argument("--wirings", type=int, default=361, help="the first of the eight")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from the raw rows")
    a = p.parse_args()

    def summed(part: str) -> dict[str, Any]:
        rows, s = load(a.out), {}
        for me in ("second", "gather"):  # each of the two against all the others
            if any(r["arm"] == me for r in rows):
                s |= exp1.count(rows, part, me, measure)
        return json.loads(json.dumps(s))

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

    def made(arm: str) -> dict[str, Any]:
        (birth, fan), narrow, gather = exp3.ARMS["gather" if arm in SECONDS else arm]
        how = {"birth": vars(birth), "fan": vars(fan), "narrow": vars(narrow)}
        second = vars(SECONDS[arm]) if arm in SECONDS else None
        return how | {"gather": gather and vars(gather), "second": second}

    config = {
        "part": a.part,
        "arms": {x: made(x) for x in arms},
        "wirings": sorted({t for _, _, t, _, _ in todo}),
        "comings": comings,
    }
    write_result("exp4.py", a, seeds, config, summary)


if __name__ == "__main__":
    main()
