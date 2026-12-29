"""Looked at after the main run of experiment 5; not in the plan.

    python research/similar-stimuli/code/extra5.py order results/exp5_a results/exp5_b
    python research/similar-stimuli/code/extra5.py left        # a few minutes

order: recall after twelve comings by order of arrival, and how many born units a stimulus that
stopped still has. left: what the units of stimuli that stopped are like at the end of swap,
on the pilot's wirings and seeds.
"""

from __future__ import annotations

import sys
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import exp5
import numpy as np
from exp1 import ALONE_MS, GAP_MS, SMALL, TRIES, load
from exp5 import ALL, EVERY, FIRST, SLOTS, START, coming

LAST_MS = 300_000


def order(folder: Path) -> None:
    rows = load(folder)
    for part in ("add", "swap"):
        mine = [r for r in rows if (r["part"], r["arm"]) == (part, "second")]
        by: list[list[float]] = [[] for _ in range(ALL)]
        for r in mine:
            for when, _, i, k, h in r["asked"]:
                if when == "young" and k in SMALL:
                    by[i].append(h[i] / TRIES)
        print(folder.name, part, "after 12 comings:", [round(float(np.mean(x)), 2) for x in by])
    for arm in exp5.PARTS["swap"]:
        left: dict[int, list[int]] = {}
        for r in rows:
            if (r["part"], r["arm"]) != ("swap", arm):
                continue
            for i in range(ALL - FIRST):
                stop = ALONE_MS + (START + i * EVERY) * (GAP_MS + 40)
                for m in range(0, 25, 5):
                    t = stop + m * 60_000
                    if t <= ALONE_MS + SLOTS * (GAP_MS + 40):
                        n = sum(b <= t and (d is None or d > t)
                                for b, x, d in r["births"] if x == str(i))  # fmt: skip
                        left.setdefault(m, []).append(n)
        print(folder.name, arm, "units left, by minutes since it stopped:",
              {m: round(float(np.mean(x)), 2) for m, x in left.items()})  # fmt: skip


def last(seed: int) -> list[tuple[bool, float, float, float]]:
    """For each living unit: has its stimulus stopped, strongest link out, what is left of its
    links in, firings a minute in the last five."""
    lives: list[Any] = []
    build = exp5.exp4.build

    def kept(*args: Any) -> Any:
        lives.append(build(*args))
        return lives[-1]

    exp5.exp4.build = kept
    exp5.came = lambda _, asked, rests, *__: np.zeros((2, len(asked), len(rests)), int)
    exp5.job((seed, "second", 900 + seed % 8, "swap"))
    exp5.exp4.build = build
    life = lives[0]
    s, here = life.g.state(), coming("swap", SLOTS - 1)
    out = []
    for unit, spark in life.at.items():
        entry = life.g.entries[unit]
        out.append((
            int(spark.label) not in here,
            float(s["w"][s["src"] == unit].max()) / life.birth.push,
            float(np.mean(entry.now / entry.born)),
            sum(t > life.g.t - LAST_MS for t in spark.fired) / (LAST_MS / 60_000),
        ))  # fmt: skip
    return out


def main() -> None:
    if sys.argv[1] == "order":
        for x in sys.argv[2:]:
            order(Path(x))
        return
    with Pool(4) as pool:
        units = [u for lives in pool.map(last, range(300, 316), chunksize=1) for u in lives]
    for gone in (False, True):
        x = np.array([u[1:] for u in units if u[0] == gone])
        print("stopped" if gone else "still coming", len(x), "units; medians: strongest link out",
              round(float(np.median(x[:, 0])), 2), "links in", round(float(np.median(x[:, 1])), 2),
              "firings a minute", round(float(np.median(x[:, 2])), 1),
              "; fewer than one a minute:", round(float(np.mean(x[:, 2] < 1)), 2))  # fmt: skip


if __name__ == "__main__":
    main()
