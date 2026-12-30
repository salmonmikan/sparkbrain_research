"""Does replay make the taught order last longer once the field falls silent?

    python research/replay-consolidation/code/harden.py --out DIR --topology 9101
    python research/replay-consolidation/code/harden.py --out DIR --check       # from raw
    python research/replay-consolidation/code/harden.py --out DIR --across ROOT # all wirings

The field is taught one order, then replays by itself for 20 minutes, then nothing fires for as
long as TIMES_S says. The weights are the same rule's in all; what differs is what the 20
minutes leave behind besides them, the "use" that makes a connection hard to forget:

  fresh    no 20 minutes: silent right after teaching
  kept     20 minutes of replay, which does not count as use (the rule so far)
  hard     the same firing, now counting as use as weakly as it teaches (IDLE_USE)
  loose    as hard, but each Assembly's spikes moved in time by an amount of its own (keep.jumble)

Read as in keep.py. Lines: ../notes/exp2_plan_*.md.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import keep
import numpy as np
from grown import WIDE
from keep import ARMS, TAUGHT, order

FIRST = 9101
KINDS = ("fresh", "kept", "hard", "loose")
REPLAY_S, TIMES_S = 1200, (0, 1200, 2400)  # silent for so long when it is read
IDLE_USE = 0.01  # as weak as learning is then
PAIRS = {"harder": ("hard", "kept"), "order": ("hard", "loose"), "alone": ("kept", "fresh")}
LEVEL, FLAT = 1 - 0.05 / len(PAIRS), 0.05


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    """rows (kind, time, poke, branch, place, ms) and about (kind, time, 5 of keep.read + 3:
    mean use, weighted by weight, of the links onward, back and inside)."""
    seed, arm, topology, owner, physics, who, times = args
    keep.install()
    kinds = KINDS if arm in TAUGHT else ("fresh", "hard")
    quiet = (REPLAY_S + times[-1]) * 1000
    about = np.zeros((len(KINDS), len(times), 8), np.float32)
    rows = []

    def after(kind: str, live: Any) -> None:
        for k, s in enumerate(times):
            if k:
                nothing = np.zeros(0), np.zeros(0, np.int32)
                keep.hear(live, *nothing, (s - times[k - 1]) * 1000)
            i = KINDS.index(kind)
            seen = keep.learned(live, topology, physics)
            got, about[i, k, :5] = keep.read(seed, topology, physics, owner, who, *seen)
            about[i, k, 5:] = use_of(live, topology, physics, owner, who)
            rows.append(np.insert(got, [0, 0], [i, k], 1))

    def field() -> Any:
        return keep.teach(seed, arm, topology, physics, quiet)[0]

    after("fresh", field())
    live = field()
    start = live.t
    t, u = keep.own_spikes(live, REPLAY_S * 1000)
    if "kept" in kinds:
        after("kept", live)
    rng = np.random.default_rng([7, seed, ARMS.index(arm)])
    heard = {"hard": (t, u)}
    if "loose" in kinds:
        heard["loose"] = keep.jumble(t, u, owner, start, REPLAY_S * 1000, rng)
    for kind, spikes in heard.items():
        live = field()
        live.switch(dataclasses.replace(WIDE, idle_use=IDLE_USE))
        keep.hear(live, *spikes, REPLAY_S * 1000)
        after(kind, live)
    return np.concatenate(rows), about


def use_of(live: Any, topology: int, physics: Any, owner: np.ndarray, who: list[int]) -> Any:
    """Mean use of the connections L to M to R, back, and inside the three, by weight."""
    w, use, *_ = live._get()
    ends = np.array([*keep.learned(live, topology, physics)[0], *live.new.tolist()])
    a, b = owner[ends[:, 0]], owner[ends[:, 1]]
    left, mid, right = who
    there = ((a == left) & (b == mid)) | ((a == mid) & (b == right))
    back = ((a == right) & (b == mid)) | ((a == mid) & (b == left))
    sets = there, back, (a == b) & np.isin(a, who)
    return [float((w * use)[x].sum() / max(w[x].sum(), 1e-9)) for x in sets]


def collect(seeds: list[int], topology: int, jobs: int, times: tuple[int, ...]) -> dict[str, Any]:
    return keep.collect(seeds, topology, jobs, times, life)


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    out: dict[str, Any] = {"topology": topology, "usable": bool(raw["usable"])}
    if not out["usable"]:
        return out
    boot, got = order.exp1.boot, keep.through(raw, len(KINDS))
    last = len(raw["times_s"]) - 1

    def both(what: str, kind: str, k: int, back: bool = False) -> np.ndarray:
        i = KINDS.index(kind)
        return sum(got[what][a, :, i, k, a ^ back] for a in range(2)) / 2

    for k, s in enumerate(raw["times_s"].tolist()):
        for kind in KINDS:
            i, name = KINDS.index(kind), f"{kind}_{s}"
            out[f"relay_{name}"] = boot(both("relay", kind, k))
            out[f"relay_back_{name}"] = boot(both("relay", kind, k, True))
            out[f"free_{name}"] = boot(both("free", kind, k))
            x = raw["about"][:2, :, i, k]
            out[f"rate_{name}"] = round(float(x[..., 0].mean()), 3)
            for j, what in enumerate(("w", "use")):
                on = [x[a, :, 1 + a + 4 * j].mean() for a in range(2)]
                back = [x[a, :, 2 - a + 4 * j].mean() for a in range(2)]
                out[f"onward_{what}_{name}"] = round(float(np.mean(on)), 3)
                out[f"back_{what}_{name}"] = round(float(np.mean(back)), 3)
                out[f"inside_{what}_{name}"] = round(float(x[..., 3 + 4 * j].mean()), 3)
        for kind in ("fresh", "hard"):
            out[f"shuffled_{kind}_{s}"] = boot(got["relay"][2, :, KINDS.index(kind), k].mean(1))
    for name, (a, b) in PAIRS.items():
        out[name] = boot(both("relay", a, last) - both("relay", b, last))
    start = both("relay", "fresh", 0, True)
    out["back_grew"] = boot(both("relay", "hard", last, True) - start)
    any_way = got["relay"][2]
    grew = any_way[:, KINDS.index("hard"), last] - any_way[:, KINDS.index("fresh"), 0]
    out["shuffled_grew"] = boot(grew.mean(1))
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return keep.means(rows, PAIRS, LEVEL)


def main() -> None:
    config = {"times_s": TIMES_S, "level": LEVEL, "kinds": KINDS}
    config |= {"replay_s": REPLAY_S, "idle_use": IDLE_USE}
    keep.run("harden.py", __doc__, FIRST, [1804, 1808], config, collect, summarise, over_wirings)


if __name__ == "__main__":
    main()
