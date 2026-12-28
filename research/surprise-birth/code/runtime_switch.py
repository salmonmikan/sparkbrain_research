"""What the runtime's birth switch does with what can be typed or pressed (not a claim).

    python research/surprise-birth/code/runtime_switch.py

The same field, noise and inputs with births on and off, 16 seeds, learning as in the
experiments. ``pair``: the page's pair 5 times, then its cue alone 8 times; how many of the
three places that would follow fire 16-32 ms after the cue. ``stroke``: ten strokes at the
usual strength, how many Sparks they leave and how much the field fires.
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


def one(args: tuple[int, str, str]) -> dict[str, Any]:
    seed, kind, switch = args
    birth = SurpriseBirth(birth=switch)
    learning = UsePlasticity(LEARNING)
    live = LiveField(noise_seed=seed, mechanisms=[learning, birth])
    out: dict[str, Any] = {"seed": seed, "kind": kind, "birth": switch}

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
        spikes = 0
        for _ in range(10):
            live.inject(stroke("forward"))
            spikes += len(run(1500))
        out["rate_hz"] = spikes / 128 / 15
    return out | {"born": birth.born, "alive": len(birth.sparks)}


def main() -> None:
    jobs = [(s, k, b) for k in ("pair", "stroke") for s in SEEDS for b in ("off", "surprise")]
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(one, jobs))
    summary: dict[str, Any] = {}
    for kind, names in (("pair", ("before", "after")), ("stroke", ("rate_hz",))):
        for switch in ("off", "surprise"):
            some = [r for r in rows if r["kind"] == kind and r["birth"] == switch]
            summary[f"{kind}/{switch}"] = {
                k: round(float(np.mean([r[k] for r in some])), 3) for k in (*names, "born", "alive")
            } | {"born_range": [min(r["born"] for r in some), max(r["born"] for r in some)]}
    out = HERE.parent / "results" / "runtime_switch" / "result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    git = ["git", "rev-parse", "--short", "HEAD"]
    commit = subprocess.run(git, cwd=HERE, capture_output=True, text=True).stdout.strip()
    value = {
        "command": "python research/surprise-birth/code/runtime_switch.py",
        "commit": commit or "unknown",
        "seeds": list(SEEDS),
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
