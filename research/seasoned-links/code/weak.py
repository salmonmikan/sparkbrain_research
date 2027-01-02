"""Small try 2: why is a link taught at 24 h weaker, right after teaching, than one taught to a
newborn field, and stronger some hours later?

    python research/seasoned-links/code/weak.py --out DIR --wirings 0 8 [--jobs 4]

The chains and the teaching ("turns") of day.py, at 24 h, on wirings that were used before:

  now      read right after teaching
  ten      read after ten minutes in which nothing comes
  hour     read after an hour of everyday life
  cleared  the born units of everyday life are taken out before teaching
  hushed   they are taken out after teaching, before reading
  young    a newborn field taught the same chains; young_ten the same, ten minutes later

Exploration on used wirings, no lines.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import day  # first: it puts the integration code on the path
import links

# isort: split
import both
import noise
import numpy as np
import used
import whole


def without(life: Any, units: list[int]) -> Any:
    """A copy without these born units."""
    x = used.twin(life)
    for unit in units:
        if unit in x.at:
            x.g.death(unit)
            del x.at[unit]
            x.held.pop(unit, None)
    return x


def wiring(job: tuple[int, Path]) -> dict[str, Any]:
    topology, out = job
    put = out / f"topology{topology}.json"
    if put.exists():
        return json.loads(put.read_text())
    found = json.loads((links.USED / f"topology{topology}/life.json").read_text())
    assert found["usable"]
    seed = 2 * topology
    u = whole.Whole(seed, topology, whole.LASTING, *both.usable(topology), True)
    life = used.born(seed, topology, whole.LASTING, day.DAY + 2)
    life.run(used.order.TRAIN_SETTLE_MS)
    c = links.chains(1000 * day.DAY + seed)
    parts = [(c["A"], c["M"]), (c["M"], c["B"])]
    got: dict[str, Any] = {"topology": topology}

    def taught(x: Any) -> Any:
        x = used.twin(x)
        links.teach(x, seed, parts, day.DAY)
        return x

    def rested(x: Any) -> Any:
        x = used.twin(x)
        x.run(used.BLOCK_MS)
        return x

    x = taught(life)
    got["young"], got["young_ten"] = day.look(x, c, seed), day.look(rested(x), c, seed)
    for _ in range(day.DAY):
        u.lives(life, 6)
        used.trim(life)
    old = list(life.at)
    x = taught(life)
    got["now"], got["ten"] = day.look(x, c, seed), day.look(rested(x), c, seed)
    got["hushed"] = day.look(without(x, old), c, seed)
    got["cleared"] = day.look(taught(without(life, old)), c, seed)
    u.lives(x, 6)
    got["hour"] = day.look(x, c, seed)
    put.write_text(json.dumps(got, indent=1) + "\n")
    return got


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--wirings", type=int, nargs=2, default=(0, 8))
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    both.births.kicks = noise.kicks
    a.out.mkdir(parents=True, exist_ok=True)
    fit = sorted(r["topology"] for r in both.read(links.USED).values() if r["usable"])
    with Pool(a.jobs, both.keep_noise) as pool:
        rows = pool.map(wiring, [(t, a.out) for t in fit[slice(*a.wirings)]], chunksize=1)
    for arm in (k for k in rows[0] if k != "topology"):
        for w in "MB":
            x = 100 * day.lead(rows, arm, w)
            own, other = 100 * np.mean([r[arm]["as_is"][w] for r in rows], 0)
            err = 2 * x.std(ddof=1) / len(x) ** 0.5
            said = f"{x.mean():4.0f} ± {err:3.0f}  own {own:3.0f}  other {other:3.0f}"
            print(f"{arm:10}{w} lead {said}", x.round().astype(int).tolist())


if __name__ == "__main__":
    main()
