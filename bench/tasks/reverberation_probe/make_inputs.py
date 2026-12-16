"""Write the inputs of the reverberation_probe task (events.jsonl / episodes.jsonl).

    python bench/tasks/reverberation_probe/make_inputs.py

Writes ``inputs/<variant>/`` for the three proposed variants (README の案1〜3):

* ``afterglow``  案1 余韻だけ: one stroke, then 1000 ms with no input.
* ``cut_in``     案2 割り込み: one stroke, 300 ms with no input, then a probe stroke.
* ``stream``     案3 流れ: 24 strokes in a row, 300 ms apart, in a fixed random order.

Every episode starts from a fresh engine and has 3000 ms of no input first, so the
engine can settle.  Each stimulus episode has a control episode with the same
``seed`` and no first stroke; an engine with noise must give both the same noise.
Only the Python standard library is used.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEEDS = list(range(16))
N_RECEPTORS = 16
STEP_MS = 6.0  # one receptor every 6 ms
STROKE_MS = N_RECEPTORS * STEP_MS  # 96 ms
WARM_MS = 3000.0
AFTERGLOW_MS = 1000.0
GAP_MS = 300.0
PROBE_TAIL_MS = 60.0
STREAM_LENGTH = 24
STREAM_ORDER_SEED = 7


def stroke(direction: str, start_ms: float) -> list[dict]:
    order = range(N_RECEPTORS) if direction == "forward" else range(N_RECEPTORS - 1, -1, -1)
    return [
        {
            "time_ms": start_ms + i * STEP_MS,
            "channel": "touch",
            "magnitude": 1.0,
            "polarity": 1,
            "location": float(r),
        }
        for i, r in enumerate(order)
    ]


def stream_order() -> list[str]:
    """A fixed order in which every (stroke k, stroke k-1) and (stroke k, stroke k-2)
    pair of directions appears at least 3 times."""
    rng = random.Random(STREAM_ORDER_SEED)
    while True:
        order = [rng.choice(("forward", "backward")) for _ in range(STREAM_LENGTH)]
        ok = True
        for lag in (1, 2):
            counts: dict[tuple[str, str], int] = {}
            for k in range(lag, STREAM_LENGTH):
                key = (order[k], order[k - lag])
                counts[key] = counts.get(key, 0) + 1
            if len(counts) < 4 or min(counts.values()) < 3:
                ok = False
        if ok:
            return order


def build(variant: str) -> tuple[list[dict], list[dict]]:
    events: list[dict] = []
    episodes: list[dict] = []

    def add(label: str, kind: str, seed: int, ev: list[dict], **extra) -> None:
        start = len(events)
        events.extend(ev)
        episodes.append(
            {
                "episode": len(episodes),
                "start_line": start if ev else None,
                "end_line": len(events) - 1 if ev else None,
                "label": label,
                "kind": kind,
                "seed": seed,
                "settle_ms": WARM_MS,
                **extra,
            }
        )

    first_end = WARM_MS + STROKE_MS
    if variant == "afterglow":
        duration = first_end + AFTERGLOW_MS
        windows = {"input": [WARM_MS, first_end], "after": [first_end, duration]}
        for seed in SEEDS:
            for label in ("forward", "backward"):
                add(
                    label,
                    "stimulus",
                    seed,
                    stroke(label, WARM_MS),
                    duration_ms=duration,
                    windows=windows,
                )
            add("none", "control", seed, [], duration_ms=duration, windows=windows)
    elif variant == "cut_in":
        probe_start = first_end + GAP_MS
        duration = probe_start + STROKE_MS + PROBE_TAIL_MS
        windows = {
            "input": [WARM_MS, first_end],
            "after": [first_end, probe_start],
            "probe": [probe_start, duration],
        }
        for seed in SEEDS:
            for label in ("forward", "backward", "none"):
                first = stroke(label, WARM_MS) if label != "none" else []
                add(
                    label,
                    "stimulus" if label != "none" else "control",
                    seed,
                    first + stroke("backward", probe_start),
                    duration_ms=duration,
                    windows=windows,
                    probe="backward",
                )
    elif variant == "stream":
        order = stream_order()
        period = STROKE_MS + GAP_MS
        starts = [WARM_MS + k * period for k in range(STREAM_LENGTH)]
        duration = starts[-1] + period
        strokes = [[s, s + STROKE_MS] for s in starts]
        for seed in SEEDS:
            ev = [e for k, s in enumerate(starts) for e in stroke(order[k], s)]
            add(
                "sequence",
                "stimulus",
                seed,
                ev,
                duration_ms=duration,
                sequence=order,
                strokes=strokes,
            )
            add("none", "control", seed, [], duration_ms=duration, sequence=[], strokes=strokes)
    else:
        raise ValueError(variant)
    return events, episodes


VARIANTS = ("afterglow", "cut_in", "stream")


def main() -> int:
    for variant in VARIANTS:
        out = HERE / "inputs" / variant
        out.mkdir(parents=True, exist_ok=True)
        events, episodes = build(variant)
        for name, rows in (("events.jsonl", events), ("episodes.jsonl", episodes)):
            with (out / name).open("w", encoding="utf-8") as fh:
                for row in rows:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"{variant}: {len(episodes)} episodes, {len(events)} events")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
