"""Small try 1: two memories taught apart in the field that goes on for 24 h (research/integration,
experiment 7, "lasting"). Does the first call up the second, and does it still after hours of use?

    python research/seasoned-links/code/links.py --out DIR --hours 0 6 --wirings 0 8

Three chains at once: A_i -> M_i is memory 1, M_i -> B_i memory 2 (three places each, 24 ms apart).
Nobody ever shows A and then B. Then only A is touched, on frozen copies. What counts is how much
more A_i brings B_i than B_j ("lead"). Everything is taught to copies of the living field.

  turns   a round of memory 1, a round of memory 2, and so on
  back    the same, but memory 2 turned round (B_i, then M_i)
  one     memory 1 only
  apart   memory 1, an hour of everyday life, then memory 2
  both    memory 1, an hour, memory 2, an hour
  three   a third memory B_i -> C_i as well, all in turns: does A_i bring C_i?
  alike   in turns, but one of the three places of M_i is another one in memory 2

Each is read as it is, without born units (``bare``) and with the places of M_i silenced (``cut``).
Exploration on used wirings, no lines.
"""

from __future__ import annotations

import argparse
import json
import sys
from functools import partial
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "research/integration/code"))

import both  # noqa: E402

# isort: split
import noise  # noqa: E402
import numpy as np  # noqa: E402
import used  # noqa: E402
import whole  # noqa: E402
from families import turn  # noqa: E402

GAP, ROUNDS, TRIES = turn.GAP, used.ROUNDS, 12
ARMS = ("turns", "back", "one", "apart", "both", "three", "alike")
STEPS = 3  # windows of 18 ms around GAP, 2 GAP and 3 GAP after the touch
USED = ROOT / "research/integration/results/exp7/main"  # wirings that were usable there
Places = list[tuple[int, ...]]


def chains(seed: int) -> dict[str, Places]:
    """A and B from one half of the places, M from the other; no two share more than one."""
    rng = np.random.default_rng([seed, 0x5EA])
    halves = rng.permutation(16).reshape(2, 8)
    ab = turn.draw(rng, halves[0], 6)
    mc = turn.draw(rng, halves[1], 6)
    alike = []
    for m in mc[:3]:
        free = [int(p) for p in halves[1] if p not in m]
        alike.append(tuple(sorted({*rng.choice(m, 2, replace=False).tolist(),
                                   int(rng.choice(free))})))  # fmt: skip
    return {"A": ab[:3], "M": mc[:3], "B": ab[3:], "C": mc[3:], "like": alike}


def teach(life: Any, seed: int, parts: list[tuple[Places, Places]], tag: int) -> None:
    """ROUNDS rounds of each part, the parts taking turns."""
    rng = np.random.default_rng([seed, 0x5EB, tag])
    for _ in range(ROUNDS):
        for cues, rests in parts:
            for c in rng.permutation(3).tolist():
                life.touch(cues[c], "cue")
                life.run(GAP - 2)
                life.touch(rests[c], "rest")
                life.run(int(rng.integers(900, 1500)))


def hits(
    life: Any, cues: Places, seed: int, mute: Places | None = None, each: bool = False
) -> np.ndarray:
    """Spikes of each place around GAP, 2 GAP, 3 GAP after a cue: (cue, step, place), the mean
    over tries; or with ``each`` every try, as a last axis."""
    out = np.zeros((len(cues), STEPS, 16, TRIES))
    for k in range(TRIES):
        kick = int(np.random.SeedSequence([seed, k, 5]).generate_state(1)[0])
        for i, cue in enumerate(cues):
            g = life.g.frozen(kick, 320)
            for p in mute[i] if mute else ():
                g.death(int(life.row[p]))  # it hears nothing and says nothing
            g.run(200)
            g.inject([(0, int(r), turn.CURRENT) for r in cue])
            g.run(GAP - 9)
            for s in range(STEPS):
                _, u, _ = g.run(18)
                out[i, s, :, k] = [(u == x).sum() for x in life.row]
                g.run(GAP - 18)
    return out if each else out.mean(3)


def lead(h: np.ndarray, rests: Places) -> float:
    """How much more a cue brings its own places than the other cues do."""
    m = np.array([[h[i, list(r)].mean() for r in rests] for i in range(3)])
    return float(np.diag(m).mean() - (m.sum() - np.trace(m)) / 6)


def look(life: Any, seed: int, c: dict[str, Places]) -> dict[str, float]:
    out = {}
    reads = (("", life, None), ("bare_", used.bare(life), None), ("cut_", life, c["M"]))
    for name, x, mute in reads:
        h = hits(x, c["A"], seed, mute)
        out[f"{name}M"], out[f"{name}B"] = lead(h[:, 0], c["M"]), lead(h[:, 1], c["B"])
        out[f"{name}C"] = lead(h[:, 2], c["C"])
    h = hits(life, c["M"], seed)
    out["second"] = lead(h[:, 0], c["B"])
    return {k: round(v, 4) for k, v in out.items()} | {"sparks": len(life.at)}


def wiring(topology: int, hours: list[int], arms: tuple[str, ...], tag: int = 0) -> dict[str, Any]:
    seed = 2 * topology
    u = whole.Whole(seed, topology, whole.LASTING, None, [], True)
    life = used.born(seed, topology, whole.LASTING, max(hours) + 3)
    life.run(used.order.TRAIN_SETTLE_MS)
    out: dict[str, Any] = {}
    for h in range(max(hours) + 1):
        if h:
            u.lives(life, 6)
            used.trim(life)
        if h not in hours:
            continue
        c = chains(1000 * h + seed)
        one, two, back = (c["A"], c["M"]), (c["M"], c["B"]), (c["B"], c["M"])
        taught = {"turns": [one, two], "back": [one, back], "three": [one, two, (c["B"], c["C"])],
                  "alike": [one, (c["like"], c["B"])]}  # fmt: skip
        out[f"before_{h}"] = look(life, seed, c)
        for arm in arms:
            x = used.twin(life)
            if arm in taught:
                teach(x, seed, taught[arm], h)
            elif arm != "both":
                teach(x, seed, [one], h)
            if arm == "apart":
                u.lives(x, 6)
                teach(x, seed, [two], h + 100)
                kept = x
            if arm == "both":  # goes on from "apart"
                x = used.twin(kept)
                u.lives(x, 6)
            out[f"{arm}_{h}"] = look(x, seed, c)
    return {"topology": topology} | out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--wirings", type=int, nargs=2, default=[0, 8], help="first, last + 1")
    p.add_argument("--hours", type=int, nargs="+", default=[0, 6])
    p.add_argument("--arms", nargs="+", default=list(ARMS))
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    both.births.kicks, noise.LONG_MS = noise.kicks, 200_000  # the quick way for short lives too
    at = sorted(USED.glob("topology*/life.json"))
    todo = [x["topology"] for x in (json.loads(f.read_text()) for f in at) if x["usable"]]
    one = partial(wiring, hours=a.hours, arms=tuple(a.arms))
    rows = []
    with both.Pool(a.jobs, both.keep_noise) as pool:
        for x in pool.imap_unordered(one, todo[slice(*a.wirings)]):
            both.put(a.out / f"topology{x['topology']}.json", x)
            rows.append(x)
    for k in (k for k in rows[0] if isinstance(rows[0][k], dict)):
        m = {w: [r[k][w] for r in rows] for w in rows[0][k]}
        said = {w: f"{100 * np.mean(x):.0f}±{200 * np.std(x) / len(x) ** 0.5:.0f}"
                for w, x in m.items() if w != "sparks"}  # fmt: skip
        print(k, json.dumps(said, ensure_ascii=False), round(float(np.mean(m["sparks"])), 1))


if __name__ == "__main__":
    main()
