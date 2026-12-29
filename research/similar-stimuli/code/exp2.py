"""Experiment 2: born units that were wrong narrow their entries. Fewer mix-ups, same recall?

    python research/similar-stimuli/code/exp2.py --out OUT --part varied --seeds 3400 3448
    python research/similar-stimuli/code/exp2.py --out OUT --part same --seeds 3400 3448
    python research/similar-stimuli/code/exp2.py --out OUT --part long --seeds 3600 3616
    python research/similar-stimuli/code/exp2.py --out OUT --check     # recompute from raw

The parts, the asking and the counting are those of exp1.py.
"""

from __future__ import annotations

import argparse
import gzip
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import exp1
import numpy as np
from exp1 import RULE, SMALL, TRIES, WIRINGS, load, write_result
from narrow import Narrow, Narrowing
from near import Birth, Fan

STILL = Narrow()
CHOSEN = Narrow(down=0.25, up=0.5)
ALIKE = exp1.ARMS["alike"]
ARMS: dict[str, tuple[tuple[Birth, Fan], Narrow]] = {
    "narrow": (ALIKE, CHOSEN),
    "alike": (ALIKE, STILL),
    "any": (ALIKE, Narrow(down=0.25, up=0.5, whom="any")),
    "only_down": (ALIKE, Narrow(down=0.25)),
    "no_side": (exp1.ARMS["no_side"], STILL),
    "own": (exp1.ARMS["own"], STILL),
    "never": (exp1.ARMS["never"], STILL),
}
PARTS: dict[str, tuple[tuple[str, ...], int, bool]] = {  # arms, comings of each pair, altered
    "varied": (tuple(ARMS), 24, True),
    "same": (("narrow", "alike", "own", "never"), 8, False),
    "long": (("narrow", "alike", "never"), 360, True),
}


def build(seed: int, arm: str, total_ms: int, topology: int) -> Narrowing:
    (birth, fan), narrow = ARMS[arm]
    return Narrowing(seed, birth, fan, narrow, RULE, total_ms, topology)


def job(args: tuple[Any, ...]) -> dict[str, Any]:
    row, life = exp1.live(*args, build=build)
    assert isinstance(life, Narrowing)
    entries = [life.g.entries[u] for u in life.at]
    left = [[float(e.now[x].sum() / e.born.sum()) for x in (~e.side, e.side)] for e in entries]
    row |= {"verdicts": [life.right, life.wrong], "left": np.round(left, 4).tolist()}
    return row


def measure(r: dict[str, Any], part: str) -> dict[str, float]:
    q = exp1.measure(r, part)
    twins = [(h[i], h[5 - i]) for k, i, h in r["hits"] if k in SMALL and i in (2, 3)]
    q["twin_right_small"] = float(np.mean([a for a, _ in twins])) / TRIES
    q["twin_wrong_small"] = float(np.mean([b for _, b in twins])) / TRIES
    q["was_right"], q["was_wrong"] = (float(x) for x in r["verdicts"])
    return q


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--part", choices=PARTS, default="varied")
    p.add_argument("--seeds", type=int, nargs=2, default=[3400, 3448], help="first, last + 1")
    p.add_argument("--wirings", type=int, default=321, help="the first of the eight")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from the raw rows")
    a = p.parse_args()

    def summed(part: str) -> dict[str, Any]:
        return json.loads(json.dumps(exp1.count(load(a.out), part, "narrow", measure)))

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
            x: {"birth": vars(b), "fan": vars(f), "narrow": vars(n)}
            for x, ((b, f), n) in ARMS.items()
            if x in arms
        },
        "wirings": sorted({t for _, _, t, _, _ in todo}),
        "comings": comings,
    }
    write_result("exp2.py", a, seeds, config, summary)


if __name__ == "__main__":
    main()
