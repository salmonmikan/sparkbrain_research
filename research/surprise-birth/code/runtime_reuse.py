"""What the runtime's reuse switch does with what can be typed or pressed (not a claim).

    python research/surprise-birth/code/runtime_reuse.py

The same field, noise and inputs with births on, reuse off and on, 16 seeds, learning as in
the experiments. ``pair``: the page's pair 5 times, then its cue alone 8 times; how many of
the three places that would follow fire 16-32 ms after the cue. ``stroke``: the same stroke
40 times at the usual strength, 0.7 s apart (8 seeds), how many Sparks there are after 10,
20, 30 and 40.
"""

from __future__ import annotations

import json
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "src")]

from sparkbrain.runtime import (  # noqa: E402
    BirthRule,
    FieldPhysics,
    LiveField,
    SurpriseBirth,
    UsePlasticity,
    UseRule,
    pair,
    stroke,
)
from sparkbrain.runtime.view import PAIR  # noqa: E402

SEEDS = range(900, 916)
LEARNING = UseRule(idle=0.03, forget=0.25)
STROKES = 40
SEEDS_OF = {"pair": 16, "stroke": 8}


def one(args: tuple[int, str, str]) -> dict[str, Any]:
    seed, kind, switch = args
    birth = SurpriseBirth(birth="surprise", reuse=switch)
    learning = UsePlasticity(LEARNING)
    live = LiveField(noise_seed=seed, mechanisms=[learning, birth])
    out: dict[str, Any] = {"seed": seed, "kind": kind, "reuse": switch}

    def run(ms: int) -> list[tuple[float, int]]:
        return [s for _ in range(ms) for s in live.step()]

    def ask() -> float:
        after = {live.receptors[r] for r in PAIR[1]}
        live.inject(pair(PAIR[0], ()))
        start = live.t
        fired = {u for t, u in run(1500) if 16 <= t - start <= 32}
        return len(fired & after) / len(after)

    run(3000)
    if kind == "pair":
        out["before"] = ask()
        for _ in range(5):
            live.inject(pair(*PAIR))
            run(1500)
        out["after"] = float(np.mean([ask() for _ in range(8)]))
    else:
        out["alive_after"] = []
        for i in range(STROKES):
            live.inject(stroke("forward"))
            run(700)
            if i % 10 == 9:
                out["alive_after"].append(len(birth.sparks))
    return out | {"born": birth.born, "alive": len(birth.sparks)}


def main() -> None:
    jobs = [
        (s, k, b) for k in ("pair", "stroke") for s in SEEDS[: SEEDS_OF[k]] for b in ("off", "on")
    ]
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(one, jobs))
    summary: dict[str, Any] = {}
    for kind, names in (("pair", ("before", "after")), ("stroke", ("alive_after",))):
        for switch in ("off", "on"):
            some = [r for r in rows if r["kind"] == kind and r["reuse"] == switch]
            summary[f"{kind}/reuse {switch}"] = {
                k: np.mean([r[k] for r in some], axis=0).round(3).tolist()
                for k in (*names, "born", "alive")
            } | {"born_range": [min(r["born"] for r in some), max(r["born"] for r in some)]}
    out = HERE.parent / "results" / "runtime_reuse" / "result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    git = ["git", "rev-parse", "--short", "HEAD"]
    commit = subprocess.run(git, cwd=HERE, capture_output=True, text=True).stdout.strip()
    value = {
        "command": "python research/surprise-birth/code/runtime_reuse.py",
        "commit": commit or "unknown",
        "seeds": {k: list(SEEDS[:n]) for k, n in SEEDS_OF.items()},
        "topology_seed": 41,
        "physics": asdict(FieldPhysics()),
        "learning": asdict(LEARNING),
        "birth": asdict(BirthRule()),
        "pair": PAIR,
        "summary": summary,
        "rows": rows,
    }
    out.write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
