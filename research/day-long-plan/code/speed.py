"""How fast the runtime's own field runs, what a snapshot costs, and whether it resumes exactly.

    python research/day-long-plan/code/speed.py use 60      # none, use or birth; field seconds
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

from sparkbrain.runtime import (  # noqa: E402
    RECOMMENDED,
    LiveField,
    SurpriseBirth,
    UsePlasticity,
    UseRule,
    poke,
)


def mechanisms(kind: str) -> list:
    if kind == "use":
        return [UsePlasticity(RECOMMENDED)]
    if kind == "birth":  # what the command line starts with
        return [UsePlasticity(UseRule()), SurpriseBirth(birth="surprise", reuse="on")]
    return []


def main() -> None:
    kind, seconds = sys.argv[1], int(sys.argv[2])
    live, rng = LiveField(noise_seed=1, mechanisms=mechanisms(kind)), random.Random(0)
    start = time.perf_counter()
    for s in range(seconds):
        if s % 5 == 0:  # two places, 40 ms apart
            a = rng.randrange(13)
            b = (a + 6) % 13
            live.inject(poke(range(a, a + 3)))
            live.run(40)
            live.inject(poke(range(b, b + 3)))
            live.run(960)
        else:
            live.run(1000)
    wall = time.perf_counter() - start
    text = json.dumps(live.state_dict())
    again = LiveField.from_state_dict(json.loads(text), mechanisms=mechanisms(kind))
    fired: list[list] = [[], []]
    for field, out in zip((live, again), fired, strict=True):
        field.observers.append(lambda t, spikes, out=out: out.extend(spikes))
        field.run(500)
        field.inject(poke([3, 4, 5]))
        field.run(2500)
    out = {"kind": kind, "field_s": seconds, "wall_s": round(wall, 1)}
    out |= {"times_real_time": round(seconds / wall, 2), "snapshot_bytes": len(text)}
    out |= {"resumes_the_same": fired[0] == fired[1], "spikes_compared": len(fired[0])}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
