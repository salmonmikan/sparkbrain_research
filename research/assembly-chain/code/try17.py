"""Small tries after experiment 16: what keeps the next place's cells from firing on their own
stimulus while a field is taught, and does undoing it make the chain longer?

Used wirings, one life per direction, no lines set beforehand: a look, not a test. Every try differs
from "as in experiment 16" (rule "two") in one thing; the field is always read as in experiment 16.

    python research/assembly-chain/code/try17.py --out research/assembly-chain/results/try17
"""

import argparse
import ctypes as ct
import json
from dataclasses import dataclass, field
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import amount  # noqa: F401  (first: it puts the shared field code on the path)
import closing
import far
import fast
import lack
import numpy as np
import order
import relay
import split
import two

SEED, SEEDS_AGAIN = 5500, (5501, 5502)
WIRINGS = Path(__file__).parents[1] / "results" / "exp14"
READ = order.FieldPhysics(inhibition=two.INHIBITION, width=two.WIDTH)


@dataclass(frozen=True)
class Try:
    physics: dict[str, float] = field(default_factory=dict)  # while taught only
    every_ms: int = 500
    gap_ms: int = 40
    ease: float = 0.0  # share of the inhibition taken away for 40 ms after each signal
    rested: bool = False  # fatigue set back to zero at each signal
    lines: int = 0  # links from receptors: 1 never give way, 2 neither give way nor grow


TRIES = {
    "as in experiment 16": Try(),
    "inhibition off for 40 ms at the signal": Try(ease=1.0),
    "fatigue gone at the signal": Try(rested=True),
    "receptor links never give way": Try(lines=1),
    "receptor links stay as they are": Try(lines=2),
    "thresholds don't adjust": Try({"homeo_eta": 0.0}),
    "thresholds adjust 5x slower": Try({"homeo_eta": 0.0001}),
    "thresholds adjust 2x faster": Try({"homeo_eta": 0.001}),
    "thresholds aim at 2.5 Hz": Try({"homeo_target_hz": 2.5}),
    "aim at 1.5 Hz, 2x faster": Try({"homeo_target_hz": 1.5, "homeo_eta": 0.001}),
    "a round every 250 ms": Try(every_ms=250),
    "a round every 1000 ms": Try(every_ms=1000),
    "a round every 2000 ms": Try(every_ms=2000),
    "a round every 4000 ms": Try(every_ms=4000),
    "places 25 ms apart": Try(gap_ms=25),
    "places 50 ms apart": Try(gap_ms=50),
}
# looked at once more, on all usable wirings with other seeds, because they came out longest
AGAIN = {
    "as in experiment 16": Try(),
    "aim at 1.5 Hz, 2x faster": TRIES["aim at 1.5 Hz, 2x faster"],
    "a round every 4000 ms": TRIES["a round every 4000 ms"],
    "places 25 ms apart": TRIES["places 25 ms apart"],
    "25 ms apart, 1.5 Hz, 2x faster": Try(TRIES["aim at 1.5 Hz, 2x faster"].physics, gap_ms=25),
    "25 ms apart, a round every 4000 ms": Try(every_ms=4000, gap_ms=25),
}

_FIELDS = "    double goal, gap, heard; int step, *can;\n"
_INHIBIT = "            double c = -s->inh * s->spn / s->n;\n"
_END = "        s->t = end;\n"
_SHARE = "{ int e = s->in_idx[j]; share += s->w[e] / (1.0 + s->hold * s->use[e]); }"
_GIVE = (
    "            double part = s->w[e] / (1.0 + s->hold * s->use[e]), give = over * part / share;\n"
)
_GROW = "        double window = s->reach > 0 && e >= s->old ? s->reach : s->window;\n"
_LINE = "s->src[e] < s->ears) continue;"


def _edits() -> list[tuple[str, str]]:
    known = lack._edits()
    out = [
        (
            a,
            b.replace(_FIELDS, _FIELDS + "    double ease; int rested, spared, ears;\n").replace(
                "void sim_tally(",
                "void sim_try(Sim *s, double ease, int rested, int spared, int ears) "
                "{ s->ease = ease; s->rested = rested; s->spared = spared; s->ears = ears; }\n"
                "void sim_tally(",
            ),
        )
        for a, b in known
    ]
    if sum("int rested, spared, ears;" in b for _, b in out) != 1:
        raise RuntimeError("lack.py no longer adds the fields this file builds on")
    return [
        *out,
        (
            _INHIBIT,
            _INHIBIT + "            if (s->ease > 0) for (int i = 0; i < s->kicks; i++) {\n"
            "                double gone = end - s->kick[i].t;\n"
            "                if (0 <= gone && gone <= 40) { c *= 1 - s->ease; break; }\n"
            "            }\n",
        ),
        (
            _END,
            _END + "        if (s->rested) for (int i = 0; i < s->kicks; i++) {\n"
            "            double gone = end - s->kick[i].t;\n"
            "            if (gone <= 0 && gone > -1) for (int u = 0; u < s->n; u++)\n"
            "                s->adapt[u] = 0;\n"
            "        }\n",
        ),
        (_SHARE, _SHARE.replace("; share", f"; if (s->spared && {_LINE} share")),
        (_GIVE, f"            if (s->spared && {_LINE}\n" + _GIVE),
        (_GROW, _GROW + f"        if (s->spared == 2 && {_LINE}\n"),
    ]


def install() -> None:
    split.install(_edits(), "tries17")
    lib: Any = fast._lib
    lib.grows = lib.causes = lib.nerves = lib.lacks = True


def life(args: tuple[int, str, str] | tuple[int, str, str, int]) -> dict[str, Any]:
    """One field taught under one try, read as in experiment 16."""
    topology, arm, name = args[:3]
    seed = args[3] if len(args) > 3 else SEED
    t = (TRIES | AGAIN)[name]
    here = WIRINGS / f"topology{topology}"
    with np.load(here / "raw.npz") as z:
        at, owner = dict(zip(far.NAMES, z["at"].tolist(), strict=True)), z["owner"]
    path = json.loads((here / "summary.json").read_text())["place_assembly"]
    physics = order.FieldPhysics(inhibition=two.INHIBITION, width=two.WIDTH, **t.physics)
    kept = (closing.Gate.install, closing.Gate.use, closing.fired, order.respond)
    rhythm = (order.EVERY_MS, relay.GAP_MS)
    rounds: list[float] = []

    def use(live: Any, c: Any, seed: int) -> None:
        kept[1](live, c, seed)
        live.lib.sim_try(live.ptr, ct.c_double(t.ease), int(t.rested), t.lines, two.WIDTH)

    def fired(seen: list[Any], groups: dict[str, np.ndarray], first: str) -> float:
        rounds.extend(kept[2]([x], groups, first) for x in seen)
        return kept[2](seen, groups, first)

    def respond(*a: Any) -> Any:
        return kept[3](*a[:6], READ, *a[7:])

    closing.Gate.install, closing.Gate.use = staticmethod(install), staticmethod(use)  # type: ignore
    closing.fired, order.respond = fired, respond
    order.EVERY_MS, relay.GAP_MS = t.every_ms, t.gap_ms
    try:
        rows, high, new, into, _ = closing.life(
            (seed, (arm, "two"), topology, owner, physics, at, path)
        )
    finally:
        closing.Gate.install, closing.Gate.use = map(staticmethod, kept[:2])  # type: ignore
        closing.fired, order.respond = kept[2:]
        order.EVERY_MS, relay.GAP_MS = rhythm
    poke, way = (1, 1) if arm == "fwd" else (2, -1)
    on = np.zeros((order.BRANCHES, owner.max() + 1, far.RUN_MS), bool)
    mine = rows[rows[:, 0] == poke].astype(int)
    on[mine[:, 1], mine[:, 3], mine[:, 2]] = True
    n = far.length(on, [path[p] for p in far.NAMES][::way])
    return {
        "topology": topology,
        "arm": arm,
        "seed": seed,
        "length": float(np.mean(n)),
        "end": float(np.mean(n == len(far.NAMES))),
        "fired": [round(x, 4) for x in rounds],
        "into": [round(float(x), 4) for x in into],
        "new": new,
        "runaway": bool(high[:, 1].max() >= 50),
    }


def usable() -> list[int]:
    found = [json.loads(p.read_text()) for p in WIRINGS.glob("topology*/summary.json")]
    return sorted(x["topology"] for x in found if x["usable"])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--wirings", type=int, default=18)
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    first = [(f"{i:02d}", x, usable()[: a.wirings], (SEED,)) for i, x in enumerate(TRIES)]
    again = [(f"again{i}", x, usable(), SEEDS_AGAIN) for i, x in enumerate(AGAIN)]
    with Pool(a.jobs, initializer=far.set_up) as pool:
        base: dict[str, Any] = {}
        for file, name, wirings, seeds in first + again:
            out = a.out / f"{file}.json"
            if not out.exists():
                todo = [(t, arm, name, s) for t in wirings for arm in ("fwd", "rev") for s in seeds]
                lives = pool.map(life, todo, chunksize=1)
                out.write_text(json.dumps({"try": name, "lives": lives}) + "\n")
            got = json.loads(out.read_text())
            base = got if name == "as in experiment 16" else base
            show(got, base)


def by_wiring(got: dict[str, Any], key: str) -> np.ndarray:
    names = sorted({x["topology"] for x in got["lives"]})
    return np.array([np.mean([x[key] for x in got["lives"] if x["topology"] == t]) for t in names])


def show(got: dict[str, Any], base: dict[str, Any]) -> None:
    """One line: the means, and the difference to the base in the same wirings (1.96 s.e.)."""
    x = got["lives"]
    more = []
    for key, unit in (("length", 1), ("end", 100)):
        d = (by_wiring(got, key) - by_wiring(base, key)) * unit
        more.append(f"{d.mean():+.2f} ± {1.96 * d.std(ddof=1) / len(d) ** 0.5:.2f}")
    f = np.mean([v["fired"] for v in x], 0)
    print(
        f"{got['try']:40s} places {np.mean([v['length'] for v in x]):.2f}"
        f"  end {np.mean([v['end'] for v in x]):.1%}"
        f"  fired {f[:4].mean():.0%} -> {f[-4:].mean():.0%}"
        f"  links on {np.mean([v['into'] for v in x]):.2f}"
        f"  new {np.mean([v['new'] for v in x]):.0f}"
        f"  runaway {sum(v['runaway'] for v in x)}/{len(x)}"
        f"  | places {more[0]}, end {more[1]} points",
        flush=True,
    )


if __name__ == "__main__":
    main()
