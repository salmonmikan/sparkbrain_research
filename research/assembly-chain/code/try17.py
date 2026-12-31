"""Small tries after experiment 16: what keeps the next place's cells from firing on their own
stimulus while a field is taught, and does undoing it make the chain longer?

Used wirings, one life per direction, no lines set beforehand: a look, not a test. Every try differs
from "as in experiment 16" (rule "two") in one thing; the field is always read as in experiment 16.

    python research/assembly-chain/code/try17.py --out research/assembly-chain/results/try17
"""

import argparse
import ctypes as ct
import json
from dataclasses import asdict, dataclass, field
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
_DELIVER = "            deliver(s, t, g, k);\n"
_FADE = "                    if (isfinite(s->tau)) s->w[e] *="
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
            _DELIVER,
            "            for (int i = 0; s->rested && i < s->kicks; i++) if (s->kick[i].t == t) {\n"
            "                for (int u = 0; u < s->n; u++) s->adapt[u] = 0;\n"
            "                break;\n"
            "            }\n" + _DELIVER,
        ),
        (_SHARE, _SHARE.replace("; share", f"; if (s->spared && {_LINE} share")),
        (_GIVE, f"            if (s->spared && {_LINE}\n" + _GIVE),
        (_FADE, _FADE.replace("if (", "if (!(s->spared == 2 && s->src[e] < s->ears) && ")),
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
    mine = rows[rows[:, 0] == (1 if arm == "fwd" else 2)][:, 1:].astype(np.int16)
    return {
        "life": (topology, int(arm == "rev"), seed, new),
        "onsets": mine,  # branch, ms after the poke, Assembly
        "high": high[:, 1],
        "fired": rounds,
        "into": into,
    }


def pack(got: list[dict[str, Any]]) -> dict[str, np.ndarray]:
    which = np.concatenate([np.full(len(x["onsets"]), i, np.int16) for i, x in enumerate(got)])
    onsets = np.concatenate([x["onsets"] for x in got])
    raw = {k: np.array([x[k] for x in got]) for k in ("life", "high", "fired", "into")}
    return raw | {"onsets": np.column_stack([which, onsets])}


def summarise(raw: dict[str, np.ndarray]) -> dict[str, Any]:
    """Every number of the note, from the raw onsets."""
    lives = []
    for i, (topology, back, seed, new) in enumerate(raw["life"].tolist()):
        path = json.loads((WIRINGS / f"topology{topology}" / "summary.json").read_text())
        names = [path["place_assembly"][p] for p in far.NAMES]
        mine = raw["onsets"][raw["onsets"][:, 0] == i]
        on = np.zeros((order.BRANCHES, max(names + mine[:, 3].tolist()) + 1, far.RUN_MS), bool)
        on[mine[:, 1], mine[:, 3], mine[:, 2]] = True
        n = far.length(on, names[::-1] if back else names)
        lives.append(
            {
                "topology": topology,
                "arm": "rev" if back else "fwd",
                "seed": seed,
                "length": float(np.mean(n)),
                "end": float(np.mean(n == len(far.NAMES))),
                "fired": [round(float(x), 4) for x in raw["fired"][i]],
                "into": [round(float(x), 4) for x in raw["into"][i]],
                "new": new,
                "runaway": bool(raw["high"][i].max() >= 50),
            }
        )
    means = {k: float(np.mean([x[k] for x in lives])) for k in ("length", "end", "new", "runaway")}
    return means | {"lives": tuple(lives)}  # a tuple: record() keeps lists as metrics


def usable() -> list[int]:
    found = [json.loads(p.read_text()) for p in WIRINGS.glob("topology*/summary.json")]
    return sorted(x["topology"] for x in found if x["usable"])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute the summaries from the raw data")
    a = p.parse_args()
    first = [(f"{i:02d}", x, usable()[:18], (SEED,)) for i, x in enumerate(TRIES)]
    again = [(f"again{i}", x, usable(), SEEDS_AGAIN) for i, x in enumerate(AGAIN)]
    with Pool(a.jobs, initializer=far.set_up) as pool:
        base: dict[str, Any] = {}
        for folder, name, wirings, seeds in first + again:
            out = a.out / folder
            if not (out / "summary.json").exists():
                out.mkdir(parents=True, exist_ok=True)
                todo = [(t, arm, name, s) for t in wirings for arm in ("fwd", "rev") for s in seeds]
                raw = pack(pool.map(life, todo, chunksize=1))
                np.savez_compressed(out / "raw.npz", **raw)
                order.record(out, summarise(raw), recorded(a.out, out, name, seeds))
            got = json.loads((out / "summary.json").read_text())
            if a.check:
                with np.load(out / "raw.npz") as z:
                    if json.loads(json.dumps(summarise(dict(z)))) != got:
                        raise SystemExit(f"{out}/summary.json does not match raw.npz")
            base = got if name == "as in experiment 16" else base
            show(name, got, base)


def recorded(top: Path, out: Path, name: str, seeds: tuple[int, ...]) -> dict[str, Any]:
    shown = order.exp1.shown
    return {
        "command": f"python research/assembly-chain/code/try17.py --out {shown(top)}",
        "raw": [f"{shown(out)}/raw.npz"],
        "seeds": list(seeds),
        "config": {
            "try": name,
            **asdict((TRIES | AGAIN)[name]),
            "rule": "two",
            "wirings": shown(WIRINGS),
            "width": two.WIDTH,
            "inhibition": two.INHIBITION,
            "cycles": two.CYCLES,
            "branches": order.BRANCHES,
            "watch_ms": far.RUN_MS,
        },
    }


def by_wiring(got: dict[str, Any], key: str) -> np.ndarray:
    names = sorted({x["topology"] for x in got["lives"]})
    return np.array([np.mean([x[key] for x in got["lives"] if x["topology"] == t]) for t in names])


def show(name: str, got: dict[str, Any], base: dict[str, Any]) -> None:
    """One line: the means, and the difference to the base in the same wirings (1.96 s.e.)."""
    x = got["lives"]
    more = []
    for key, unit in (("length", 1), ("end", 100)):
        d = (by_wiring(got, key) - by_wiring(base, key)) * unit
        more.append(f"{d.mean():+.2f} ± {1.96 * d.std(ddof=1) / len(d) ** 0.5:.2f}")
    f = np.mean([v["fired"] for v in x], 0)
    print(
        f"{name:40s} places {np.mean([v['length'] for v in x]):.2f}"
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
