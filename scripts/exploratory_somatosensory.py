"""Observe how skin-like touch / wind pulses fire the v0.5 substrate.

Feeds the synthetic stimuli of ``sparkbrain.v05.somatosensory_worlds`` through
the unchanged ``IntegratedV05Brain`` (receptor bank -> v0.4 excitable field ->
anonymous temporal Assemblies) and records, per episode, what fired and which
Assembly (if any) answered.  Two routing arms: ``location`` (pulses land on the
nearest receptors of the 16-unit strip) and ``hash`` (same pulses, routed by
channel-name hash, no spatial layout).

No prediction, action, reward or legacy Spark engine is involved.
EXPLORATORY / NON_EVIDENTIARY.  Scientific credit 0.
Write-up: docs/research/somatosensory_input_dev_20261216.md
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import platform
import sys
import time
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path
from typing import Any

from sparkbrain.v05 import assemblies as _assemblies
from sparkbrain.v05.brain import IntegratedV05Brain, V05BrainConfig
from sparkbrain.v05.somatosensory_worlds import (
    SKIN_LENGTH,
    STIMULI,
    SomatoWorldConfig,
    somato_schedule,
)

ARMS = ("location", "hash")


def fast_timing_similarity(left: Any, right: Any) -> float:
    """Exact replacement for ``assemblies._timing_similarity`` (unequal lengths).

    The original enumerates every ``combinations(len(long), len(short))``;
    a broad "wind" pattern of ~20 units makes that intractable (one episode
    took >20 s).  This dynamic program returns the same value: for each
    anchor it finds the minimum summed timing error over all ordered
    embeddings, and ``max(exp(-e))`` equals ``exp(-min e)``.  Relative bins
    are integers, so the sums are exact.  Equality with the original is
    checked in tests/test_exploratory_somatosensory.py.
    """
    if not left.relative_bins and not right.relative_bins:
        return 1.0
    if not left.relative_bins or not right.relative_bins:
        return 0.0
    if len(left.relative_bins) == len(right.relative_bins):
        return _ORIGINAL_TIMING_SIMILARITY(left, right)
    short, long = (
        (left, right) if len(left.ordered_units) < len(right.ordered_units) else (right, left)
    )
    k = len(short.ordered_units)
    if k < 2:
        return 0.0
    lu, lb = long.ordered_units, long.relative_bins
    su, sb = short.ordered_units, short.relative_bins
    n = len(lu)
    deltas = [value - sb[0] for value in sb]
    best_error: float | None = None
    for anchor in range(n - k + 1):
        if lu[anchor] != su[0]:
            continue
        inf = float("inf")
        # prev[i]: minimum cost with element j-1 placed at index i.
        prev = [inf] * n
        prev[anchor] = 0
        for j in range(1, k):
            cur = [inf] * n
            running = inf
            for i in range(anchor + 1, n):
                running = min(running, prev[i - 1])
                if running < inf and lu[i] == su[j]:
                    cur[i] = abs((lb[i] - lb[anchor]) - deltas[j]) + running
            prev = cur
        total = min(prev)
        if total < inf and (best_error is None or total < best_error):
            best_error = total
    if best_error is None:
        return 0.0
    return math.exp(-(best_error / k) / 4.0)


_ORIGINAL_TIMING_SIMILARITY = _assemblies._timing_similarity


def install_fast_timing() -> None:
    _assemblies._timing_similarity = fast_timing_similarity
PHASES = ("acquire", "eval_clean", "eval_jitter")
DEFAULT_SEEDS = tuple(range(8))
ACQUIRE_ROUNDS = 8
EVAL_ROUNDS = 4


def _world(arm: str, phase: str) -> SomatoWorldConfig:
    cfg = SomatoWorldConfig(use_location=(arm == "location"))
    if phase == "eval_jitter":
        cfg = replace(cfg, jitter_ms=0.5, position_jitter=0.3, noise_events=7)
    return cfg


def episode_row(
    *, arm: str, seed: int, phase: str, episode: Any, result: Any
) -> dict[str, Any]:
    base = result.v04_result
    spikes = base.spikes
    units = sorted({spike.unit_id for spike in spikes})
    receptor_units = [unit for unit in units if unit < SKIN_LENGTH]
    usable = [row for row in result.assembly_activations if row.mature and not row.suppressed]
    strongest = max(
        usable,
        key=lambda row: (row.similarity, row.episode_count, row.assembly_id),
        default=None,
    )
    return {
        "arm": arm,
        "seed": seed,
        "phase": phase,
        "episode_id": episode.episode_id,
        "stimulus": episode.stimulus,
        "raw_pulses": len(result.raw_pulses),
        "emitted_pulses": len(result.emitted_pulses),
        "spikes": len(spikes),
        "reservoir_spikes": sum(1 for spike in spikes if spike.unit_id >= SKIN_LENGTH),
        "units": units,
        "receptor_units": receptor_units,
        "first_spike_time_ms": min(s.time_ms for s in spikes) if spikes else None,
        "cascades": len(base.cascades),
        "ignitions": len(base.ignitions),
        "patterns": len(result.patterns),
        "activations": [
            {
                "assembly_id": row.assembly_id,
                "mature": row.mature,
                "similarity": round(row.similarity, 6),
                "episode_count": row.episode_count,
            }
            for row in result.assembly_activations
        ],
        "answer": strongest.assembly_id if strongest is not None else None,
        "answer_similarity": round(strongest.similarity, 6) if strongest is not None else None,
    }


def run_arm(arm: str, seed: int) -> list[dict[str, Any]]:
    brain = IntegratedV05Brain(V05BrainConfig(enable_prediction=False, enable_action=False))
    rows: list[dict[str, Any]] = []
    cursor = 0.0
    index = 0
    plan = (
        ("acquire", ACQUIRE_ROUNDS, True),
        ("eval_clean", EVAL_ROUNDS, False),
        ("eval_jitter", EVAL_ROUNDS, False),
    )
    for phase, rounds, learn in plan:
        episodes = somato_schedule(
            seed=seed * 10 + PHASES.index(phase),
            rounds=rounds,
            start_ms=cursor,
            start_index=index,
            config=_world(arm, phase),
        )
        for episode in episodes:
            result = brain.process_episode(
                episode.pulses,
                learn_assembly=learn,
                learn_field=learn,
                episode_id=episode.episode_id,
            )
            rows.append(
                episode_row(arm=arm, seed=seed, phase=phase, episode=episode, result=result)
            )
        cursor = episodes[-1].pulses[-1].time_ms + 220.0 if episodes[-1].pulses else cursor
        cursor = max(cursor, brain.current_time_ms + 220.0)
        index += len(episodes)
    rows.append(
        {
            "arm": arm,
            "seed": seed,
            "phase": "final_dictionary",
            "assemblies": brain.assemblies.state_dict(),
        }
    )
    return rows


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    episodes = [row for row in rows if row["phase"] in PHASES]
    summary: dict[str, Any] = {}
    for arm in ARMS:
        arm_rows = [row for row in episodes if row["arm"] == arm]
        arm_out: dict[str, Any] = {}
        # Candidates created / matured during acquisition, per stimulus.
        acq = [row for row in arm_rows if row["phase"] == "acquire"]
        created: dict[str, list[int]] = defaultdict(list)
        for seed in sorted({row["seed"] for row in acq}):
            per_stim: dict[str, set[str]] = defaultdict(set)
            for row in acq:
                if row["seed"] != seed:
                    continue
                for act in row["activations"]:
                    per_stim[row["stimulus"]].add(act["assembly_id"])
            for stimulus in STIMULI:
                created[stimulus].append(len(per_stim.get(stimulus, set())))
        arm_out["acquire_distinct_assemblies_touched"] = {
            stimulus: _mean([float(v) for v in created[stimulus]]) for stimulus in STIMULI
        }
        for phase in ("acquire", "eval_clean", "eval_jitter"):
            phase_rows = [row for row in arm_rows if row["phase"] == phase]
            per: dict[str, Any] = {}
            for stimulus in STIMULI:
                srows = [row for row in phase_rows if row["stimulus"] == stimulus]
                answers = [row["answer"] for row in srows]
                answered = [a for a in answers if a is not None]
                # Modal answer per seed, then share of episodes giving it.
                purity: list[float] = []
                modal_by_seed: dict[int, str | None] = {}
                for seed in sorted({row["seed"] for row in srows}):
                    seed_answers = [r["answer"] for r in srows if r["seed"] == seed]
                    counts = Counter(a for a in seed_answers if a is not None)
                    modal = counts.most_common(1)[0][0] if counts else None
                    modal_by_seed[seed] = modal
                    if modal is not None:
                        purity.append(counts[modal] / len(seed_answers))
                per[stimulus] = {
                    "episodes": len(srows),
                    "mean_spikes": _mean([float(r["spikes"]) for r in srows]),
                    "mean_reservoir_spikes": _mean([float(r["reservoir_spikes"]) for r in srows]),
                    "mean_units": _mean([float(len(r["units"])) for r in srows]),
                    "ignition_rate": _mean([1.0 if r["ignitions"] else 0.0 for r in srows]),
                    "pattern_rate": _mean([1.0 if r["patterns"] else 0.0 for r in srows]),
                    "mature_answer_rate": _mean([1.0 if a is not None else 0.0 for a in answers]),
                    "modal_answer_share": _mean(purity),
                    "answered": len(answered),
                    "_modal_by_seed": modal_by_seed,
                }
            # Which stimuli share a modal Assembly within the same seed.
            shared: Counter[str] = Counter()
            seeds = sorted({row["seed"] for row in phase_rows})
            for seed in seeds:
                owners: dict[str, list[str]] = defaultdict(list)
                for stimulus in STIMULI:
                    modal = per[stimulus]["_modal_by_seed"].get(seed)
                    if modal is not None:
                        owners[modal].append(stimulus)
                for stims in owners.values():
                    if len(stims) > 1:
                        shared["+".join(sorted(stims))] += 1
            for stimulus in STIMULI:
                per[stimulus].pop("_modal_by_seed")
            fwd_back_same = 0
            fwd_back_both = 0
            for seed in seeds:
                f = [r["answer"] for r in phase_rows
                     if r["seed"] == seed and r["stimulus"] == "stroke_forward"]
                b = [r["answer"] for r in phase_rows
                     if r["seed"] == seed and r["stimulus"] == "stroke_backward"]
                fm = Counter(a for a in f if a).most_common(1)
                bm = Counter(a for a in b if a).most_common(1)
                if fm and bm:
                    fwd_back_both += 1
                    fwd_back_same += int(fm[0][0] == bm[0][0])
            arm_out[phase] = {
                "per_stimulus": per,
                "seeds_where_stimuli_share_modal_assembly": dict(shared),
                "stroke_direction_same_modal_assembly": f"{fwd_back_same}/{fwd_back_both}",
            }
        summary[arm] = arm_out
    return summary


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seeds", type=int, nargs="*", default=list(DEFAULT_SEEDS))
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=True)
    install_fast_timing()
    started = time.time()
    rows: list[dict[str, Any]] = []
    for arm in ARMS:
        for seed in args.seeds:
            rows.extend(run_arm(arm, seed))
    raw_path = args.output / "raw_rows.jsonl.gz"
    with gzip.GzipFile(raw_path, "wb", mtime=0) as handle:
        for row in rows:
            handle.write((json.dumps(row, sort_keys=True) + "\n").encode("utf-8"))
    summary = summarize(rows)
    summary_path = args.output / "summary.json"
    summary_path.write_text(json.dumps(summary, sort_keys=True, indent=1) + "\n", "utf-8")
    manifest = {
        "status": "EXPLORATORY / NON_EVIDENTIARY",
        "command": "PYTHONPATH=src python -B scripts/exploratory_somatosensory.py --output <dir>",
        "seeds": list(args.seeds),
        "arms": list(ARMS),
        "acquire_rounds": ACQUIRE_ROUNDS,
        "eval_rounds": EVAL_ROUNDS,
        "stimuli": list(STIMULI),
        "timing_similarity": "exact DP replacement installed (see fast_timing_similarity)",
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "wall_seconds": round(time.time() - started, 1),
        "raw_rows_sha256": _sha(raw_path),
        "summary_sha256": _sha(summary_path),
    }
    (args.output / "manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, indent=1) + "\n", "utf-8"
    )
    print(json.dumps(manifest, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
