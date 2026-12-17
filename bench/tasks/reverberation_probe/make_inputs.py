"""Write the inputs of the reverberation_probe task (events.jsonl / episodes.jsonl).

    python bench/tasks/reverberation_probe/make_inputs.py

Writes ``inputs/``: for each seed, one stroke (forward or backward), 300 ms with no
input, then a probe stroke that always goes backward (割り込み).  The control episode of
each seed has the probe stroke only.

Every episode starts from a fresh engine and has 3000 ms of no input first, so the
engine can settle.  An engine with noise must give the stimulus and control episodes of
one ``seed`` the same noise.  Only the Python standard library is used.

(The proposal in #225 also had a single-stroke form and a 24-stroke stream; ゆうきさん
chose this one on 2026-12-17.)
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEEDS = list(range(16))
N_RECEPTORS = 16
STEP_MS = 6.0  # one receptor every 6 ms
STROKE_MS = N_RECEPTORS * STEP_MS  # 96 ms
WARM_MS = 3000.0
GAP_MS = 300.0
PROBE_TAIL_MS = 60.0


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


def build() -> tuple[list[dict], list[dict]]:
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
    return events, episodes


def main() -> int:
    out = HERE / "inputs"
    out.mkdir(parents=True, exist_ok=True)
    events, episodes = build()
    for name, rows in (("events.jsonl", events), ("episodes.jsonl", episodes)):
        with (out / name).open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"{len(episodes)} episodes, {len(events)} events")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
