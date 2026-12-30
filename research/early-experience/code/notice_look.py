"""Experiment 6, looked at after the run (no line was set for these): when the field notices, what
a unit keeps by the time of its birth, whether births depend on what the experience is, in how many
wirings, and without the largest wirings.

    python research/early-experience/code/notice_look.py research/early-experience/results/exp6
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from notice import (  # noqa: E402
    ARM_NAMES,
    BORN,
    LIVES,
    LONG,
    PAUSE,
    PER_BIRTH,
    TURN,
    UNUSUAL,
    left_minus_right,
    load,
    sizes,
    wiring,
)

WHEN = ("rest", "first 40 s", "middle 40 s", "last 40 s")


def kept(w: Any, steady: np.ndarray, links: np.ndarray, at: np.ndarray) -> np.ndarray:
    """What one unit keeps of the experience it was born in (or of the next one, when born in a
    rest), by experience and time of birth: units and the sum over them. ``links``: seeds x lives x
    links, ``at``: seeds x lives x units. How a unit leans is read from ``steady`` with other
    noise, as in ``cells``; a unit of ``steady`` = 1 after division by ``one``."""
    unit = w.dst[w.in_idx] - w.n_grid
    new = unit >= 0
    unit = unit[new]
    way = np.array([left_minus_right(LIVES, x[:, new].astype(float)) for x in steady])
    lean = way[:, 1 + unit // PER_BIRTH, np.arange(len(unit))]
    other = (lean.sum(0) - lean) / (len(lean) - 1)
    out = np.zeros((len(LIVES[0]), len(WHEN), 2))
    for s in range(len(links)):
        for n in range(len(LIVES)):
            along = np.bincount(unit, links[s, n][new] * other[s], BORN)
            for u in np.flatnonzero(at[s, n] >= 0):
                turn, into = divmod(int(at[s, n, u]) - LONG, TURN)
                part = 0 if into < PAUSE else 1 + (into - PAUSE) // (LONG // 3)
                out[turn + 1, part] += 1, 2 * along[u] * (1 if LIVES[n, turn + 1] == 0 else -1)
    return out


def by_likeness(at: np.ndarray) -> np.ndarray:
    """``at``: seeds x lives x units. Births inside experiences 2 to 4 for each life, when the
    experience differs from the first one and when it is the same."""
    out = np.zeros((3, 2))
    turn, into = (at - LONG) // TURN, (at - LONG) % TURN
    for k in range(3):
        n = ((at >= 0) & (turn == k) & (into >= PAUSE)).sum(2).mean(0)  # lives
        same = LIVES[:, k + 1] == LIVES[:, 0]
        out[k] = n[~same].mean(), n[same].mean()
    return out


def main() -> None:
    folder = Path(sys.argv[1])
    per = json.loads((folder / "result.json").read_text())["per_wiring"]
    raw = load(folder / "lives.npz")
    n, keys = len(per), list(next(iter(per.values())))
    got = {tuple(k.split("_")): np.array([v[k] for v in per.values()]) for k in keys}
    idx = np.random.default_rng(7).integers(0, n, (4000, n))
    idx = np.concatenate([np.arange(n)[None], idx])

    def shown(x: np.ndarray) -> str:
        low, high = np.quantile(x[1:], [0.025, 0.975])
        return f"{x[0]:.2f} [{low:.2f}, {high:.2f}]"

    total = {a: got[a, "links"].sum(2)[:, 1:] for a in ARM_NAMES}
    for b in ("none", "regular", "shifted", "steady"):
        more = total["noticed"] > total[b]
        mean = total["noticed"].mean(1) > total[b].mean(1)
        print(f"noticed: wirings of {n} with more than {b}, experiences 2 to 4:", more.sum(0),
              "mean of the three:", mean.sum())  # fmt: skip

    keep: dict[str, list[np.ndarray]] = {a: [] for a in ARM_NAMES[1:]}
    marks_on: list[np.ndarray] = []
    like: list[np.ndarray] = []
    for t in raw["wirings"]:
        w = wiring(t)
        x = {a: np.array([raw["lives"][t, s, a][0] for s in raw["seeds"]]) for a in keep}
        for a, v in keep.items():
            at = np.array([raw["lives"][t, s, a][2] for s in raw["seeds"]])
            v.append(kept(w, x["steady"], x[a], at))
            if a == "noticed":
                like.append(by_likeness(at))
        far = np.array([raw["lives"][t, s, "noticed"][3] for s in raw["seeds"]]).astype(float)
        usual = np.cumsum(far, -1) / np.arange(1, far.shape[-1] + 1)
        marks_on.append((far > UNUSUAL * usual).mean((0, 1)))
    print("what a unit keeps (a unit of steady = 1), by the time of its birth:")
    one = np.array(keep["steady"]).sum((1, 2))[idx].sum(1)
    held = {}
    for a, v in keep.items():
        x = np.array(v).sum(1)[idx].sum(1)
        every = np.array(v)[..., 1].sum(2)[idx].mean(1) / (len(raw["seeds"]) * len(LIVES))
        held[a] = every / (one[:, 1] / one[:, 0])[:, None]
        for k, name in enumerate(WHEN):
            if x[0, k, 0]:
                share = x[:, k, 1] / x[:, k, 0] / (one[:, 1] / one[:, 0])
                print(f"  {a:8s} {name:12s} {int(x[0, k, 0]):5d} units ", shown(share))

    print("units' worth held in one life, each unit counted in the experience it was born for:")
    for a, x in held.items():
        print(f"  {a:8s}", *(shown(x[:, k]) for k in (1, 2, 3)), " all:", shown(x.sum(1)))
    for b in ("regular", "shifted", "steady"):
        print(f"  noticed over {b}:", shown(held["noticed"].sum(1) / held[b].sum(1)))
    x = np.array(like)[idx].mean(1)
    print("births inside experiences 2 to 4, unlike the first one / like the first one:")
    for k in range(3):
        print(f"  experience {k + 2}:", shown(x[:, k, 0]), "/", shown(x[:, k, 1]))

    on = np.array(marks_on)
    print("share of touches at which the field finds things unusual:")
    for k in range(4):
        here = on[:, k * TURN : (k + 1) * TURN]
        print(f"  experience {k + 1}:", shown(here[:, :LONG].mean(1)[idx].mean(1)),
              " rest after it:", shown(here[:, LONG:].mean(1)[idx].mean(1)))  # fmt: skip

    boot = sizes({k: v[idx].mean(1) for k, v in got.items()})
    print("ratio to steady of roles, and what is left of the first experience in them:")
    for k in ("noticed", "regular", "shifted", "steady"):
        print("  ", k, shown(boot[f"roles_first_kept_{k}"]))
    few = np.sort(np.argsort(total["noticed"].mean(1))[:-3])[None]
    small = sizes({k: v[few].mean(1) for k, v in got.items()})
    print("without the three wirings with the largest marks:")
    for k in (*(f"links_noticed_{k}" for k in (2, 3, 4)), "links_noticed_minus_regular",
              "links_noticed_minus_shifted", "links_noticed_over_steady",
              "in_rest_noticed"):  # fmt: skip
        print("  ", k, round(float(small[k][0]), 3))


if __name__ == "__main__":
    main()
