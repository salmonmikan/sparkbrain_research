"""From touch to ignition: feed touch Assemblies to the fixed Spark engine.

Chains the somatosensory exploration (#211) to the decision-engine adapter of
#207: synthetic strokes on the 16-receptor "skin" strip run through the
unchanged v0.5 substrate; the resulting features are read out into signed
evidence for two hypothesis Sparks (``forward`` / ``backward`` stroke
direction) in the unchanged legacy ``SparkBrain`` Coalition/Ignition engine.
Only the representation handed to the engine changes between arms.

Arms (same readout, temperature calibration, tau, budget and engine):
  S_native   strongest mature Assembly activation (as #182 / #207)
  S_profile  similarity of the episode's patterns to every mature prototype
  R_raster   raw pulse raster: 16 skin positions x 1 ms bins over the window
  R_order    engineered direction code: sign of the time/position slope of
             the touch pulses (the stroke analogue of #207's R_strong)
  S_profile_swap  teaching labels swapped (decisions must follow the features)
  none       no evidence (must never ignite)

EXPLORATORY / NON_EVIDENTIARY.  Scientific credit 0.  Synthetic input only.
Nothing under src/ is added or changed; engine.py is untouched.
Write-up: docs/research/sense_to_ignition_dev_20261217.md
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
from dataclasses import replace
from pathlib import Path
from typing import Any

import exploratory_assembly_decision as ead
from exploratory_somatosensory import install_fast_timing
from somatosensory_worlds import (
    SKIN_LENGTH,
    SomatoEpisode,
    SomatoWorldConfig,
    make_somato_episode,
    somato_schedule,
)

from sparkbrain.v05.assemblies import pattern_similarity
from sparkbrain.v05.brain import IntegratedV05Brain, V05BrainConfig

ROOT = Path(__file__).resolve().parents[1]

# The #207 engine names its two hypothesis Sparks motif_x / motif_y.  Here
# motif_x stands for "forward" and motif_y for "backward"; reports translate.
TRUTH_OF = {"stroke_forward": "motif_x", "stroke_backward": "motif_y"}
LABEL_OF = {"motif_x": "forward", "motif_y": "backward", None: None}

BASE_ARMS = ("S_native", "S_profile", "R_raster", "R_order")
ARMS = BASE_ARMS + ("S_profile_swap", "none")

PROTOCOL: dict[str, Any] = {
    "seeds": list(range(8)),
    "topology_seed": 41,
    "acquire_rounds": 8,
    "teaching_pairs": 8,
    "episode_gap_ms": 220.0,
    "raster": {"positions": SKIN_LENGTH, "bin_ms": 1.0, "bins": 28},
    "touch_min_magnitude": 0.5,
    "streams": {
        "clean_switch": {"blocks": "FBFB", "block": 6, "interleave": None, "jitter": False},
        "jitter_switch": {"blocks": "FBFB", "block": 6, "interleave": None, "jitter": True},
        "wind_interleaved": {"blocks": "FB", "block": 6, "interleave": "wind", "jitter": False},
        "wind_dropped": {"blocks": "FB", "block": 6, "interleave": "wind", "jitter": False},
        "clean_long": {"blocks": "FBFB", "block": 12, "interleave": None, "jitter": False},
    },
    "engine": dict(ead.PROTOCOL["engine"]),
    "readout": dict(ead.PROTOCOL["readout"]),
    "jitter": {"jitter_ms": 0.5, "position_jitter": 0.3, "noise_events": 7},
}


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ----------------------------------------------------------------------------
# Representations
# ----------------------------------------------------------------------------
def raster(episode: SomatoEpisode, start_ms: float) -> list[float]:
    cfg = PROTOCOL["raster"]
    bins = int(cfg["bins"])
    out = [0.0] * (int(cfg["positions"]) * bins)
    for pulse in episode.pulses:
        x = int(pulse.channel.split("-")[1])
        b = int(math.floor((pulse.time_ms - start_ms) / cfg["bin_ms"]))
        b = min(max(b, 0), bins - 1)
        out[x * bins + b] += float(pulse.magnitude)
    return out


def order_code(episode: SomatoEpisode) -> list[float]:
    touches = [
        p
        for p in episode.pulses
        if p.magnitude >= PROTOCOL["touch_min_magnitude"] and p.location is not None
    ]
    if len(touches) < 2:
        return [0.0, 0.0]
    n = len(touches)
    mt = sum(p.time_ms for p in touches) / n
    mx = sum(p.location[0] for p in touches) / n
    cov = sum((p.time_ms - mt) * (p.location[0] - mx) for p in touches)
    if cov > 0:
        return [1.0, 0.0]
    if cov < 0:
        return [0.0, 1.0]
    return [0.0, 0.0]


def features_for(
    brain: IntegratedV05Brain,
    result: Any,
    episode: SomatoEpisode,
    start_ms: float,
    dictionary: list[dict[str, Any]],
) -> dict[str, list[float]]:
    index_of = {row["assembly_id"]: i for i, row in enumerate(dictionary)}
    native = [0.0] * len(dictionary)
    usable = [a for a in result.assembly_activations if a.mature and not a.suppressed]
    strongest = max(
        usable, key=lambda a: (a.similarity, a.episode_count, a.assembly_id), default=None
    )
    if strongest is not None and strongest.assembly_id in index_of:
        native[index_of[strongest.assembly_id]] = float(strongest.similarity)
    accepted = [p for p in result.patterns if p.spike_count >= brain.config.min_pattern_spikes]
    profile = [
        max((pattern_similarity(row["prototype"], p) for p in accepted), default=0.0)
        for row in dictionary
    ]
    return {
        "S_native": native,
        "S_profile": profile,
        "R_raster": raster(episode, start_ms),
        "R_order": order_code(episode),
    }


# ----------------------------------------------------------------------------
# Streams
# ----------------------------------------------------------------------------
def stream_plan(name: str) -> list[dict[str, Any]]:
    spec = PROTOCOL["streams"][name]
    plan: list[dict[str, Any]] = []
    for block in spec["blocks"]:
        stroke = "stroke_forward" if block == "F" else "stroke_backward"
        for _ in range(spec["block"]):
            plan.append({"regime": TRUTH_OF[stroke], "motif": stroke, "noise": False})
            if spec["interleave"]:
                plan.append(
                    {"regime": TRUTH_OF[stroke], "motif": spec["interleave"], "noise": True}
                )
    for row in plan:
        row["drop"] = name == "wind_dropped" and row["noise"]
    return plan


def world(jitter: bool) -> SomatoWorldConfig:
    cfg = SomatoWorldConfig(use_location=True)
    if jitter:
        cfg = replace(cfg, **PROTOCOL["jitter"])
    return cfg


# ----------------------------------------------------------------------------
# Producer: one fresh v0.5 brain per seed, acquired then frozen
# ----------------------------------------------------------------------------
def producer(seed: int) -> dict[str, Any]:
    brain = IntegratedV05Brain(
        V05BrainConfig(
            topology_seed=PROTOCOL["topology_seed"],
            enable_prediction=False,
            enable_action=False,
        )
    )
    # Acquisition is the #211 schedule: every stimulus (tap, press, both
    # strokes, wind, none) once per round, shuffled, with learning on.
    episodes = somato_schedule(
        seed=seed * 10, rounds=PROTOCOL["acquire_rounds"], config=world(False)
    )
    for episode in episodes:
        brain.process_episode(
            episode.pulses, learn_assembly=True, learn_field=True, episode_id=episode.episode_id
        )
    dictionary = ead.mature_dictionary(brain)
    cursor = brain.current_time_ms + PROTOCOL["episode_gap_ms"]
    index = 10_000

    def present(stimulus: str, jitter: bool, salt: int) -> tuple[dict[str, list[float]], Any]:
        nonlocal cursor, index
        start = cursor
        episode = make_somato_episode(
            seed=seed * 1_000 + salt,
            index=index,
            stimulus=stimulus,
            start_ms=start,
            config=world(jitter),
        )
        result = brain.process_episode(
            episode.pulses,
            learn_assembly=False,
            learn_field=False,
            explore_action=False,
            episode_id=episode.episode_id,
        )
        index += 1
        cursor = max(start, brain.current_time_ms) + PROTOCOL["episode_gap_ms"]
        activation = [
            {"assembly_id": a.assembly_id, "similarity": round(a.similarity, 6), "mature": a.mature}
            for a in result.assembly_activations
        ]
        return features_for(brain, result, episode, start, dictionary), activation

    teach: dict[str, list[list[float]]] = {arm: [] for arm in BASE_ARMS}
    labels: list[int] = []
    for _ in range(PROTOCOL["teaching_pairs"]):
        for stimulus in ("stroke_forward", "stroke_backward"):
            feats, _ = present(stimulus, False, 1)
            for arm in BASE_ARMS:
                teach[arm].append(feats[arm])
            labels.append(1 if stimulus == "stroke_forward" else 0)

    streams: dict[str, Any] = {}
    for s_index, name in enumerate(PROTOCOL["streams"]):
        plan = stream_plan(name)
        if name == "wind_dropped":
            # Same episodes as wind_interleaved; only the adapter's drop mask
            # differs, so the comparison isolates dropping the wind evidence.
            source = streams["wind_interleaved"]
            streams[name] = {
                "plan": plan,
                "features": source["features"],
                "activations": source["activations"],
            }
            continue
        jitter = PROTOCOL["streams"][name]["jitter"]
        feats_by_arm: dict[str, list[list[float]]] = {arm: [] for arm in BASE_ARMS}
        activations = []
        for spec in plan:
            feats, activation = present(spec["motif"], jitter, 10 + s_index)
            for arm in BASE_ARMS:
                feats_by_arm[arm].append(feats[arm])
            activations.append(activation)
        streams[name] = {"plan": plan, "features": feats_by_arm, "activations": activations}
    return {
        "dictionary": [
            {
                "content": r["content"],
                "assembly_id": r["assembly_id"],
                "episode_count": r["episode_count"],
            }
            for r in dictionary
        ],
        "teach": teach,
        "labels": labels,
        "streams": streams,
        "producer_state_hash": brain.state_hash(),
    }


def run_seed(seed: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    prod = producer(seed)
    models: dict[str, dict[str, Any] | None] = {
        arm: ead.fit_logistic(prod["teach"][arm], prod["labels"]) for arm in BASE_ARMS
    }
    models["S_profile_swap"] = ead.fit_logistic(
        prod["teach"]["S_profile"], [1 - y for y in prod["labels"]]
    )
    models["none"] = None
    rows: list[dict[str, Any]] = []
    for name, stream in prod["streams"].items():
        plan = stream["plan"]
        drops = [bool(spec["drop"]) for spec in plan]
        for arm in ARMS:
            if arm == "none":
                feats: list[list[float] | None] = [None] * len(plan)
            else:
                feats = list(stream["features"][arm.replace("_swap", "")])
            for row in ead.run_engine(feats, models[arm], plan, drops):
                row = dict(row)
                row["belief"] = LABEL_OF[row["belief"]]
                row["truth"] = LABEL_OF[row["truth"]]
                for ign in row["ignitions"]:
                    ign["label"] = LABEL_OF.get(ign.get("label"), ign.get("label"))
                rows.append(
                    {
                        "seed": seed,
                        "stream": name,
                        "arm": arm,
                        **row,
                        "activations": stream["activations"][row["episode"]],
                        "features_nonzero": row["features_nonzero"],
                    }
                )
    meta = {
        "seed": seed,
        "dictionary": prod["dictionary"],
        "producer_state_hash": prod["producer_state_hash"],
        "readout": {
            arm: {"temperature": m["temperature"], "teaching_confidence": m["teaching_confidence"]}
            for arm, m in models.items()
            if m is not None
        },
    }
    return rows, meta


# ----------------------------------------------------------------------------
# Summary
# ----------------------------------------------------------------------------
def _mean(values: list[float]) -> float | None:
    return None if not values else round(sum(values) / len(values), 4)


def summarize_cell(cell: list[dict[str, Any]], block: int) -> dict[str, Any]:
    cell = sorted(cell, key=lambda r: r["episode"])
    n = len(cell)
    strokes = [r for r in cell if not r["noise"]]
    winds = [r for r in cell if r["noise"]]
    emitted = [r for r in strokes if r["emitted"]]
    sign_ok = [r for r in emitted if (r["p_x"] >= 0.5) == (r["truth"] == "forward")]
    ign = [i for r in cell for i in r["ignitions"]]
    # Latency in stimulus episodes (interleaved wind does not count as a step).
    seq = strokes if winds else cell
    return {
        "accuracy": sum(r["decision"] == "correct" for r in cell) / n,
        "wrong": sum(r["decision"] == "wrong" for r in cell) / n,
        "withheld": sum(r["decision"] == "withheld" for r in cell) / n,
        "stroke_emit_rate": len(emitted) / len(strokes) if strokes else None,
        "stroke_sign_correct": len(sign_ok) / len(emitted) if emitted else None,
        "wind_emits": sum(r["emitted"] for r in winds),
        "wind_max_confidence": max((r["confidence"] or 0.0 for r in winds), default=None),
        "ignitions": len(ign),
        "ignitions_correct": sum(
            1 for r in cell for i in r["ignitions"] if i.get("label") == r["truth"]
        ),
        "initial_latency": ead.initial_latency(seq, block),
        "correction_latency": _mean([float(v) for v in ead.correction_latencies(seq, block)]),
    }


def summarize(rows: list[dict[str, Any]], seeds: list[int]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, spec in PROTOCOL["streams"].items():
        out[name] = {}
        for arm in ARMS:
            cells = []
            for seed in seeds:
                cell = [
                    r for r in rows if r["stream"] == name and r["arm"] == arm and r["seed"] == seed
                ]
                if cell:
                    cells.append(summarize_cell(cell, spec["block"]))
            if not cells:
                continue
            keys = cells[0].keys()
            agg = {}
            for k in keys:
                vals = [c[k] for c in cells if c[k] is not None]
                agg[k] = _mean([float(v) for v in vals]) if vals else None
            agg["accuracy_by_seed"] = [round(c["accuracy"], 4) for c in cells]
            out[name][arm] = agg
    return out


def source_hashes() -> dict[str, str]:
    paths = [
        "scripts/exploratory_sense_to_ignition.py",
        "scripts/exploratory_assembly_decision.py",
        "scripts/exploratory_somatosensory.py",
        "scripts/somatosensory_worlds.py",
        "src/sparkbrain/engine.py",
        "src/sparkbrain/v05/brain.py",
        "src/sparkbrain/v05/assemblies.py",
    ]
    return {p: sha256((ROOT / p).read_bytes()) for p in paths}


def produce(output: Path, seeds: list[int]) -> dict[str, Any]:
    install_fast_timing()
    output.mkdir(parents=True, exist_ok=True)
    started = time.time()
    rows: list[dict[str, Any]] = []
    metas = []
    for seed in seeds:
        seed_rows, meta = run_seed(seed)
        rows.extend(seed_rows)
        metas.append(meta)
    raw = b"".join(canonical(r) + b"\n" for r in rows)
    with gzip.GzipFile(output / "raw_rows.jsonl.gz", "wb", mtime=0) as fh:
        fh.write(raw)
    summary = {
        "status": "EXPLORATORY / NON_EVIDENTIARY",
        "protocol": PROTOCOL,
        "seeds": seeds,
        "per_seed": metas,
        "streams": summarize(rows, seeds),
    }
    summary_bytes = json.dumps(summary, indent=1, sort_keys=True, default=str).encode()
    (output / "summary.json").write_bytes(summary_bytes)
    manifest = {
        "raw_rows_sha256": sha256(raw),
        "summary_sha256": sha256(summary_bytes),
        "protocol_sha256": sha256(canonical(PROTOCOL)),
        "rows": len(rows),
        "wall_seconds": round(time.time() - started, 1),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "sources": source_hashes(),
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "artifacts/exploratory/sense_to_ignition_dev"
    )
    parser.add_argument("--seeds", type=int, nargs="*", default=None)
    args = parser.parse_args()
    seeds = args.seeds if args.seeds else PROTOCOL["seeds"]
    summary = produce(args.output, seeds)
    for name, arms in summary["streams"].items():
        print(f"== {name}")
        for arm, agg in arms.items():
            print(
                f"  {arm:15s} acc={agg['accuracy']} wrong={agg['wrong']} held={agg['withheld']}"
                f" emit={agg['stroke_emit_rate']} sign={agg['stroke_sign_correct']}"
                f" wind_emits={agg['wind_emits']} init={agg['initial_latency']}"
                f" corr={agg['correction_latency']}"
            )


if __name__ == "__main__":
    main()
