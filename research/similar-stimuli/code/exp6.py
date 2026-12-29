"""Experiment 6: a born unit that has often been right loses less when it is wrong. Are stimuli
remembered longer, without more mix-ups?

    python research/similar-stimuli/code/exp6.py --out OUT --seeds 4800 4848 --wirings 421
    python research/similar-stimuli/code/exp6.py --out OUT --check     # recompute from raw

The lives and the asking are those of exp5.py: add (up to twelve stimuli) and swap (always four).
"""

from __future__ import annotations

import argparse
import gzip
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

# before near.py puts surprise-birth, which has an exp2.py to an exp6.py, on the path
import exp5

# isort: split
from exp1 import RULE, load, write_result
from exp3 import ALIKE, CHOSEN
from exp5 import ALL, EVERY, FIRST, SLOTS, START, WIRINGS
from gather import Gather
from narrow import Narrow
from proven import Prove, Proving
from second import Second

FULL = 1e15  # so many times right halve the loss: never
ARMS = {
    "proven": (CHOSEN, Prove()),
    "second": (CHOSEN, Prove(half=FULL)),  # experiments 4 and 5
    "lot": (CHOSEN, Prove(whose="lot")),  # spared by the record of a unit drawn by lot
    "soft": (Narrow(down=CHOSEN.down / 2, up=CHOSEN.up), Prove(half=FULL)),
    "still": (Narrow(up=CHOSEN.up), Prove(half=FULL)),  # nobody ever loses anything
}
PARTS: dict[str, tuple[str, ...]] = {
    "add": ("proven", "second", "lot", "soft"),
    "swap": ("proven", "second", "lot", "soft", "still"),
}


def build(seed: int, arm: str, total_ms: int, topology: int) -> Proving:
    narrow, prove = ARMS[arm]
    return Proving(seed, *ALIKE, narrow, Gather(), Second(), prove, RULE, total_ms, topology)


def job(args: tuple[Any, ...]) -> dict[str, Any]:
    return exp5.job(args, build)


measured = exp5.measure


def measure(r: dict[str, Any]) -> dict[str, float]:
    """gone_soon: recall of stimuli that stopped 2.5 and 5 minutes ago."""
    q = measured(r) | {"taken": r["taken"]}
    if r["part"] == "swap":
        q["gone_soon"] = (q["small_gone_1"] + q["small_gone_2"]) / 2
    return q


exp5.measure = measure


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[4800, 4848], help="first, last + 1")
    p.add_argument("--wirings", type=int, default=421, help="the first of the sixteen")
    p.add_argument("--part", choices=("all",), default="all")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from the raw rows")
    a = p.parse_args()
    if a.check:
        if exp5.summed(load(a.out), PARTS) != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match the raw rows")
        print("summary.json matches the raw rows")
        return
    seeds = list(range(*a.seeds))
    cells = [(part, arm) for part, arms in PARTS.items() for arm in arms]
    todo = [(s, arm, a.wirings + s % WIRINGS, part) for s in seeds for part, arm in cells]
    a.out.mkdir(parents=True, exist_ok=True)
    with Pool(a.jobs) as pool:  # one seed to a worker: its lives share the noise drawn for it
        rows = pool.map(job, todo, chunksize=len(cells))
    with gzip.open(a.out / "raw.jsonl.gz", "wt") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    summary = exp5.summed(rows, PARTS)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    config = {
        "part": a.part,
        "parts": {k: list(v) for k, v in PARTS.items()},
        "arms": {x: {"narrow": vars(n), "prove": vars(c)} for x, (n, c) in ARMS.items()},
        "wirings": sorted({t for _, _, t, _ in todo}),
        "schedule": {"first": FIRST, "all": ALL, "start": START, "every": EVERY, "slots": SLOTS},
    }
    write_result("exp6.py", a, seeds, config, summary)


if __name__ == "__main__":
    main()
