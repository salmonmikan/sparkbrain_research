"""Small try 4: as small try 3, but the altered middle resembles its own middle only.

    python research/seasoned-links/code/clear.py --out DIR --wirings 12 28 [--jobs 4]

In small try 3 the place put into M_i' was drawn freely, and M_i' often came to share two places
with another chain's middle too (overlap.py). Here M_i' shares two places with M_i and at most one
with any other middle, altered or not. Only the living field of day.py, at 24 h after "alike":
``strict`` and ``taught`` as in loose.py, and ``back``: taught loose, memory 2 turned round.
Exploration on used wirings, no lines.
"""

from __future__ import annotations

import argparse
import itertools
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import day  # first: it puts the integration code on the path
import links
import loose

# isort: split
import both
import noise
import numpy as np
import used
import whole


def alike(c: dict[str, links.Places], halves: list[int], seed: int) -> links.Places | None:
    """One altered middle for each chain, by lot among those that resemble no other middle."""

    def near(a: tuple[int, ...], b: tuple[int, ...]) -> bool:
        return len(set(a) & set(b)) > 1

    ways = []
    for i, m in enumerate(c["M"]):
        made = [tuple(sorted({*two, p})) for two in itertools.combinations(m, 2)
                for p in halves if p not in m]  # fmt: skip
        ways.append(
            [w for w in made if not any(near(w, o) for j, o in enumerate(c["M"]) if j != i)]
        )
    fit = [w for w in itertools.product(*ways)
           if not any(near(a, b) for a, b in itertools.combinations(w, 2))]  # fmt: skip
    if not fit:
        return None
    return list(fit[int(np.random.default_rng([seed, 0x5EC]).integers(len(fit)))])


def chains(seed: int) -> dict[str, links.Places] | None:
    c = links.chains(seed)
    halves = np.random.default_rng([seed, 0x5EA]).permutation(16).reshape(2, 8)
    like = alike(c, halves[1].tolist(), seed)
    return None if like is None else c | {"like": like}


def wiring(job: tuple[int, Path]) -> dict[str, Any]:
    topology, out = job
    put = out / f"topology{topology}.json"
    if put.exists():
        return json.loads(put.read_text())
    seed = 2 * topology
    c = chains(1000 * day.DAY + seed)
    if c is None:
        return {"topology": topology}
    u = whole.Whole(seed, topology, whole.LASTING, *both.usable(topology), True)
    life = used.born(seed, topology, whole.LASTING, day.DAY + 1)
    life.run(used.order.TRAIN_SETTLE_MS)
    for _ in range(day.DAY):
        u.lives(life, 6)
        used.trim(life)
    got: dict[str, Any] = {"topology": topology}
    one, two, back = (c["A"], c["M"]), (c["like"], c["B"]), (c["B"], c["like"])
    for name, field, lesson in (("strict", used.twin(life), [one, two]),
                                ("taught", loose.loosen(life), [one, two]),
                                ("back", loose.loosen(life), [one, back])):  # fmt: skip
        links.teach(field, seed, lesson, day.DAY)
        got[name] = day.look(field, c, seed)
    put.write_text(json.dumps(got, indent=1) + "\n")
    return got


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--wirings", type=int, nargs=2, default=(12, 28))
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    both.births.kicks = noise.kicks
    a.out.mkdir(parents=True, exist_ok=True)
    fit = sorted(r["topology"] for r in both.read(links.USED).values() if r["usable"])
    with Pool(a.jobs, both.keep_noise) as pool:
        rows = pool.map(wiring, [(t, a.out) for t in fit[slice(*a.wirings)]], chunksize=1)
    rows = [r for r in rows if len(r) > 1]
    print("wirings", len(rows))
    for arm in ("strict", "taught", "back"):
        for w in "MB":
            x = 100 * day.lead(rows, arm, w)
            own, other = 100 * np.mean([r[arm]["as_is"][w] for r in rows], 0)
            err = 2 * x.std(ddof=1) / len(x) ** 0.5
            said = f"{x.mean():4.0f} ± {err:3.0f}  own {own:3.0f}  other {other:3.0f}"
            print(f"{arm:8}{w} lead {said}", x.round().astype(int).tolist())


if __name__ == "__main__":
    main()
