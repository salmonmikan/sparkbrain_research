"""Small try 3: the middle of two memories differs in one of its three places, and then no link is
seen. Is it enough to let a born unit answer to two of its three places?

    python research/seasoned-links/code/loose.py --out DIR --wirings 12 20 [--jobs 4]

A born unit hears each of its places with reach / 3 of its threshold. At the 1.4 of the form that
lasts 24 h two places are not enough (0.93); at LOOSE they are (1.13), and one alone is not (0.57).

  strict   as in day.py
  taught   the units born while the chains are taught are loose, those of everyday life are not
  always   all are, the whole day through: another day, so another life

Read at 24 h after "turns" and after "alike" (one of the three places of M_i is another one in
memory 2), and in "turns" also after A_i with one place missing ("part").
Exploration on used wirings, no lines.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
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

LOOSE = 1.7
LIVES = {"day": None, "always": LOOSE}


def loosen(life: Any, reach: float = LOOSE) -> Any:
    """A copy in which whatever is born from now on answers to two of its three places."""
    x = used.twin(life)
    x.birth = replace(x.birth, reach=reach)
    return x


def wiring(job: tuple[int, str, Path]) -> dict[str, Any]:
    topology, lived, out = job
    put = out / f"topology{topology}_{lived}.json"
    if put.exists():
        return json.loads(put.read_text())
    seed = 2 * topology
    u = whole.Whole(seed, topology, whole.LASTING, *both.usable(topology), True)
    life = used.born(seed, topology, whole.LASTING, day.DAY + 1)
    if LIVES[lived]:
        life = loosen(life)
    life.run(used.order.TRAIN_SETTLE_MS)
    for _ in range(day.DAY):
        u.lives(life, 6)
        used.trim(life)
    c = links.chains(1000 * day.DAY + seed)
    parts = {"turns": [(c["A"], c["M"]), (c["M"], c["B"])],
             "alike": [(c["A"], c["M"]), (c["like"], c["B"])]}  # fmt: skip
    ways = {"always": life} if LIVES[lived] else {"strict": life, "taught": loosen(life)}
    got: dict[str, Any] = {"topology": topology}
    for way, field in ways.items():
        for arm, lesson in parts.items():
            x = used.twin(field)
            links.teach(x, seed, lesson, day.DAY)
            got[f"{way}_{arm}"] = day.look(x, c, seed)
            if arm == "turns":
                got[f"{way}_part"] = day.look(x, c | {"A": [a[:2] for a in c["A"]]}, seed)
    put.write_text(json.dumps(got, indent=1) + "\n")
    return got


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--wirings", type=int, nargs=2, default=(12, 20))
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    both.births.kicks = noise.kicks
    a.out.mkdir(parents=True, exist_ok=True)
    fit = sorted(r["topology"] for r in both.read(links.USED).values() if r["usable"])
    jobs = [(t, lived, a.out) for t in fit[slice(*a.wirings)] for lived in LIVES]
    with Pool(a.jobs, both.keep_noise) as pool:
        rows = pool.map(wiring, jobs, chunksize=1)
    for arm in dict.fromkeys(k for r in rows for k in r if k != "topology"):
        its = [r for r in rows if arm in r]
        for w in "MB":
            x = 100 * day.lead(its, arm, w)
            own, other = 100 * np.mean([r[arm]["as_is"][w] for r in its], 0)
            err = 2 * x.std(ddof=1) / len(x) ** 0.5
            said = f"{x.mean():4.0f} ± {err:3.0f}  own {own:3.0f}  other {other:3.0f}"
            born = np.mean([r[arm]["sparks"] for r in its])
            print(f"{arm:13}{w} lead {said}  born {born:3.0f}", x.round().astype(int).tolist())


if __name__ == "__main__":
    main()
