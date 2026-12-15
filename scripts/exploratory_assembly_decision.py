"""Exploratory comparison of Assembly-derived versus raw temporal evidence.

A fixed legacy ``SparkBrain`` Coalition/Ignition engine receives evidence from
interchangeable representations of the same v0.5 motif episodes.  Only the
representation changes; the readout, evidence budget, time mapping and engine
are identical across arms.  Pre-registration: docs/EXPLORATORY_ASSEMBLY_DECISION.md.

EXPLORATORY / NON_EVIDENTIARY.  Scientific credit 0.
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
from dataclasses import asdict
from pathlib import Path
from typing import Any

from sparkbrain.engine import SparkBrain
from sparkbrain.model import BrainConfig, EventKind, Spark, SparkKind
from sparkbrain.v05.assemblies import pattern_similarity
from sparkbrain.v05.brain import IntegratedV05Brain, V05BrainConfig
from sparkbrain.v05.worlds import (
    MOTIF_X,
    MOTIF_Y,
    MotifEpisode,
    MotifWorldConfig,
    make_episode,
    training_episodes,
)

ROOT = Path(__file__).resolve().parents[1]
MEMO_COMMIT = "343ac4ac09cfe67f727c959d47cfcf0a4beb97f9"
CHANNELS = ("A", "F", "C") + tuple("HIJKLMNPQ")
MOTIFS = {"motif_x": MOTIF_X, "motif_y": MOTIF_Y}
HYPOTHESES = ("motif_x", "motif_y")
BASE_ARMS = ("S_native", "S_profile", "R_raster", "R_strong")
ARMS = BASE_ARMS + ("S_profile_swap", "R_raster_swap", "none")

PROTOCOL: dict[str, Any] = {
    "seeds": [5501, 5502, 5503, 5504, 5505, 5506, 5507, 5508],
    "topology_seed": 41,
    "acquisition_count": 32,
    "teaching_count": 16,
    "teaching_seed_offset": 20_000,
    "stream_seed_offset": 30_000,
    "episode_gap_ms": 220.0,
    "block_length": 6,
    "engine": {
        "evidence_budget": 0.6,
        "confidence_tau": 0.2,
        "episode_dt": 1.0,
        "hypothesis_threshold": 0.78,
        "hypothesis_decay_tau": 4.0,
        "post_fire_residual": 0.84,
        "competition_weight": -0.16,
    },
    "readout": {
        "l2": 0.1,
        "lr": 0.1,
        "iterations": 300,
        "std_floor": 0.05,
        "target_confidence": 0.8,
        "temperature_bounds": [1e-3, 1e3],
    },
    "raster": {"channels": list(CHANNELS), "bin_ms": 1.0, "bins": 41},
    "streams": [
        "clean_switch",
        "jitter_switch",
        "distractor_switch",
        "omission_switch",
        "weak_redundant",
        "conflict",
        "noise_interleaved",
        "noise_dropped",
        "dropout50",
    ],
    "arms": list(ARMS),
    "primary_metric": "accuracy over jitter_switch + distractor_switch, S_profile vs R_raster",
    "value_criterion": "S_profile - R_raster >= 0.05 and same sign in >= 6 of 8 seeds",
}


def canonical(value: Any) -> bytes:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return (text + "\n").encode()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ----------------------------------------------------------------------------
# Episode streams
# ----------------------------------------------------------------------------
def _blocks(pattern: str, length: int) -> list[str]:
    return [name for name in pattern for _ in range(length)]


SWITCH_STREAMS = {
    "clean_switch", "jitter_switch", "distractor_switch", "omission_switch", "dropout50",
}


def stream_plan(name: str, block_length: int) -> list[dict[str, Any]]:
    """Return ordered episode specs: regime truth, motif presented, world config, flags."""
    default = MotifWorldConfig()
    jitter = MotifWorldConfig(jitter_ms=0.8, distractor_events=2)
    distractor = MotifWorldConfig(jitter_ms=0.35, distractor_events=5)
    omission = MotifWorldConfig(jitter_ms=0.35, distractor_events=2)
    weak = MotifWorldConfig(motif_magnitude=0.5)
    noise = MotifWorldConfig(noise_events=10)
    plan: list[dict[str, Any]] = []

    def add(
        regime: str,
        *,
        motif: str | None,
        condition: str,
        config: MotifWorldConfig,
        drop: bool = False,
        noise_episode: bool = False,
    ) -> None:
        plan.append(
            {
                "regime": f"motif_{regime}",
                "motif": motif,
                "condition": condition,
                "config": config,
                "drop": drop,
                "noise": noise_episode,
            }
        )

    if name in SWITCH_STREAMS:
        config = {
            "clean_switch": default,
            "jitter_switch": jitter,
            "dropout50": jitter,
            "distractor_switch": distractor,
            "omission_switch": omission,
        }[name]
        condition = "one_event_omission" if name == "omission_switch" else "motif"
        for index, regime in enumerate(_blocks("xyxy", block_length)):
            add(
                regime,
                motif=f"motif_{regime}",
                condition=condition,
                config=config,
                drop=(name == "dropout50" and index % 2 == 1),
            )
    elif name == "weak_redundant":
        for regime in _blocks("xy", block_length):
            add(regime, motif=f"motif_{regime}", condition="motif", config=weak)
    elif name == "conflict":
        for index in range(2 * block_length):
            regime = "x" if index % 2 == 0 else "y"
            add(regime, motif=f"motif_{regime}", condition="motif", config=default)
    elif name in {"noise_interleaved", "noise_dropped"}:
        for index in range(2 * block_length):
            if index % 2 == 0:
                add("x", motif="motif_x", condition="motif", config=default)
            else:
                add(
                    "x",
                    motif=None,
                    condition="pure_noise",
                    config=noise,
                    noise_episode=True,
                    drop=(name == "noise_dropped"),
                )
    else:
        raise ValueError(f"unknown stream: {name}")
    return plan


def make_stream(
    name: str, *, seed: int, start_ms: float
) -> list[tuple[MotifEpisode, float, dict[str, Any]]]:
    rows = []
    cursor = start_ms
    # Dropped variants must present byte-identical pulses to their source stream.
    source = {"dropout50": "jitter_switch", "noise_dropped": "noise_interleaved"}.get(name, name)
    stream_seed = seed + PROTOCOL["stream_seed_offset"] + PROTOCOL["streams"].index(source) * 101
    for index, spec in enumerate(stream_plan(name, PROTOCOL["block_length"])):
        motif = MOTIFS[spec["motif"]] if spec["motif"] else None
        episode = make_episode(
            seed=stream_seed,
            index=index,
            motif=motif,
            condition=spec["condition"],
            start_ms=cursor,
            config=spec["config"],
        )
        rows.append((episode, cursor, spec))
        cursor += PROTOCOL["episode_gap_ms"]
    return rows


def teaching_episodes(*, seed: int, start_ms: float) -> list[tuple[MotifEpisode, float]]:
    rows = []
    cursor = start_ms
    for index in range(PROTOCOL["teaching_count"]):
        motif = MOTIF_X if index % 2 == 0 else MOTIF_Y
        episode = make_episode(
            seed=seed + PROTOCOL["teaching_seed_offset"],
            index=index,
            motif=motif,
            start_ms=cursor,
        )
        rows.append((episode, cursor))
        cursor += PROTOCOL["episode_gap_ms"]
    return rows


# ----------------------------------------------------------------------------
# Representations
# ----------------------------------------------------------------------------
def canonical_content(pattern: Any) -> list[Any]:
    return [list(pattern.ordered_units), list(pattern.relative_bins)]


def mature_dictionary(brain: IntegratedV05Brain) -> list[dict[str, Any]]:
    bank = brain.assemblies
    rows = [
        {
            "content": canonical_content(c.prototype),
            "assembly_id": identifier,
            "prototype": c.prototype,
            "episode_count": c.episode_count,
        }
        for identifier, c in bank.candidates.items()
        if c.episode_count >= bank.config.mature_episodes
    ]
    rows.sort(key=lambda row: json.dumps(row["content"]))
    return rows


def features_for(
    brain: IntegratedV05Brain,
    result: Any,
    episode: MotifEpisode,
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
        "R_strong": strong_order(episode),
    }


def raster(episode: MotifEpisode, start_ms: float) -> list[float]:
    cfg = PROTOCOL["raster"]
    bins = int(cfg["bins"])
    out = [0.0] * (len(CHANNELS) * bins)
    for pulse in episode.pulses:
        if pulse.channel not in CHANNELS:
            raise ValueError(f"unexpected channel {pulse.channel}")
        b = int(math.floor((pulse.time_ms - start_ms) / cfg["bin_ms"]))
        b = min(max(b, 0), bins - 1)
        out[CHANNELS.index(pulse.channel) * bins + b] += float(pulse.magnitude)
    return out


def strong_order(episode: MotifEpisode) -> list[float]:
    a = [p for p in episode.pulses if p.channel == "A"]
    c = [p for p in episode.pulses if p.channel == "C"]
    if len(a) != 1 or len(c) != 1:
        return [0.0, 0.0]
    if a[0].magnitude <= 0 or c[0].magnitude <= 0 or a[0].polarity != 1 or c[0].polarity != 1:
        return [0.0, 0.0]
    if a[0].time_ms < c[0].time_ms:
        return [1.0, 0.0]
    if c[0].time_ms < a[0].time_ms:
        return [0.0, 1.0]
    return [0.0, 0.0]


# ----------------------------------------------------------------------------
# Shared readout: deterministic L2 logistic regression
# ----------------------------------------------------------------------------
def fit_logistic(rows: list[list[float]], labels: list[int]) -> dict[str, Any]:
    cfg = PROTOCOL["readout"]
    n, d = len(rows), len(rows[0])
    mu = [sum(r[j] for r in rows) / n for j in range(d)]
    sd = [
        max(cfg["std_floor"], math.sqrt(sum((r[j] - mu[j]) ** 2 for r in rows) / n))
        for j in range(d)
    ]
    z = [[(r[j] - mu[j]) / sd[j] for j in range(d)] for r in rows]
    w = [0.0] * d
    b = 0.0
    for _ in range(int(cfg["iterations"])):
        gw = [cfg["l2"] * w[j] for j in range(d)]
        gb = 0.0
        for x, y in zip(z, labels, strict=True):
            p = _sigmoid(b + sum(w[j] * x[j] for j in range(d)))
            err = (p - y) / n
            gb += err
            for j in range(d):
                gw[j] += err * x[j]
        b -= cfg["lr"] * gb
        for j in range(d):
            w[j] -= cfg["lr"] * gw[j]
    model = {"mu": mu, "sd": sd, "w": w, "b": b, "temperature": 1.0}
    model["temperature"], model["teaching_confidence"] = calibrate_temperature(model, rows)
    return model


def calibrate_temperature(model: dict[str, Any], rows: list[list[float]]) -> tuple[float, float]:
    """Scale logits so the mean teaching confidence matches the shared target.

    Dimensionality changes how saturated an L2-regularized logistic readout is.
    Matching mean teaching confidence removes that nuisance so only the test-time
    behaviour of each representation differs.  Bisection on log-temperature.
    """
    cfg = PROTOCOL["readout"]
    logits = [_logit(model, f) for f in rows]

    def mean_confidence(temperature: float) -> float:
        return sum(abs(2.0 * _sigmoid(z / temperature) - 1.0) for z in logits) / len(logits)

    low, high = cfg["temperature_bounds"]
    if mean_confidence(low) < cfg["target_confidence"]:
        return low, mean_confidence(low)
    if mean_confidence(high) > cfg["target_confidence"]:
        return high, mean_confidence(high)
    for _ in range(100):
        mid = math.sqrt(low * high)
        if mean_confidence(mid) > cfg["target_confidence"]:
            low = mid
        else:
            high = mid
    temperature = math.sqrt(low * high)
    return temperature, mean_confidence(temperature)


def _sigmoid(v: float) -> float:
    if v >= 0:
        return 1.0 / (1.0 + math.exp(-v))
    e = math.exp(v)
    return e / (1.0 + e)


def _logit(model: dict[str, Any], f: list[float]) -> float:
    return model["b"] + sum(
        model["w"][j] * (f[j] - model["mu"][j]) / model["sd"][j] for j in range(len(f))
    )


def predict(model: dict[str, Any], f: list[float]) -> float:
    return _sigmoid(_logit(model, f) / model["temperature"])


# ----------------------------------------------------------------------------
# Fixed decision engine
# ----------------------------------------------------------------------------
def build_engine() -> SparkBrain:
    cfg = PROTOCOL["engine"]
    brain = SparkBrain(BrainConfig())
    for label in HYPOTHESES:
        brain.add_spark(
            Spark(
                id=f"hypothesis:{label}",
                label=label,
                kind=SparkKind.HYPOTHESIS,
                organ="hypothesis",
                threshold=cfg["hypothesis_threshold"],
                base_threshold=cfg["hypothesis_threshold"],
                decay_tau=cfg["hypothesis_decay_tau"],
                competition_group="regime",
                metadata={"post_fire_residual": cfg["post_fire_residual"]},
            )
        )
    brain.add_soft_competition(
        [f"hypothesis:{h}" for h in HYPOTHESES], weight=cfg["competition_weight"]
    )
    return brain


def evidence_events(p: float) -> list[tuple[str, float]] | None:
    """Map readout probability of motif_x to signed evidence, or None when withheld."""
    cfg = PROTOCOL["engine"]
    c = abs(2.0 * p - 1.0)
    if c < cfg["confidence_tau"]:
        return None
    sign = 1.0 if p >= 0.5 else -1.0
    strength = cfg["evidence_budget"] * c * sign
    return [("motif_x", strength), ("motif_y", -strength)]


def run_engine(
    features: list[list[float] | None],
    model: dict[str, Any] | None,
    plan: list[dict[str, Any]],
    drops: list[bool],
) -> list[dict[str, Any]]:
    dt = PROTOCOL["engine"]["episode_dt"]
    brain = build_engine()
    rows = []
    for i, (f, spec) in enumerate(zip(features, plan, strict=True)):
        t = i * dt
        p = None
        emitted = False
        events = None
        if model is not None and f is not None and not drops[i] and any(f):
            p = predict(model, f)
            events = evidence_events(p)
        if events:
            emitted = True
            for label, strength in events:
                brain.schedule(
                    time=t,
                    kind=EventKind.STIMULUS,
                    source=f"obs:{i}",
                    target=f"hypothesis:{label}",
                    strength=strength,
                    priority=0,
                    evidence_id=f"obs:{i}:{label}",
                    evidence_label=f"obs:{i}",
                    metadata={"origin_kind": "external", "sensor": f"obs:{i}"},
                )
        before = len(brain.ignitions)
        brain.run()
        new_ignitions = [asdict(x) for x in brain.ignitions[before:]]
        belief = brain.belief_label
        truth = spec["regime"]
        if belief is None:
            decision = "withheld"
        else:
            decision = "correct" if belief == truth else "wrong"
        top = brain.last_coalitions[0] if brain.last_coalitions else None
        rows.append(
            {
                "episode": i,
                "time": t,
                "truth": truth,
                "presented": spec["motif"],
                "noise": spec["noise"],
                "dropped": drops[i],
                "p_x": p,
                "confidence": None if p is None else abs(2 * p - 1),
                "emitted": emitted,
                "belief": belief,
                "decision": decision,
                "ignitions": new_ignitions,
                "top": None
                if top is None
                else {
                    "label": top.label,
                    "score": top.score,
                    "stability": top.stability,
                    "diversity": top.diversity,
                    "contradiction": top.contradiction,
                },
                "stability_counter": dict(brain._stability),
                "events_processed": brain.stats.events_processed,
                "features_nonzero": None if f is None else sum(1 for v in f if v != 0.0),
            }
        )
    return rows


# ----------------------------------------------------------------------------
# Producer pass: one fresh v0.5 brain per (seed, stream)
# ----------------------------------------------------------------------------
def producer_pass(seed: int, stream: str) -> dict[str, Any]:
    brain = IntegratedV05Brain(
        V05BrainConfig(
            topology_seed=PROTOCOL["topology_seed"],
            enable_prediction=False,
            enable_action=False,
        )
    )
    for episode in training_episodes(seed=seed, count=PROTOCOL["acquisition_count"]):
        brain.process_episode(
            episode.pulses, learn_assembly=True, learn_field=True, episode_id=episode.episode_id
        )
    dictionary = mature_dictionary(brain)
    cursor = brain.current_time_ms + 100.0
    teach_features: dict[str, list[list[float]]] = {arm: [] for arm in BASE_ARMS}
    teach_labels: list[int] = []
    for episode, start in teaching_episodes(seed=seed, start_ms=cursor):
        result = brain.process_episode(
            episode.pulses,
            learn_assembly=False,
            learn_field=False,
            explore_action=False,
            episode_id=episode.episode_id,
        )
        feats = features_for(brain, result, episode, start, dictionary)
        for arm in BASE_ARMS:
            teach_features[arm].append(feats[arm])
        teach_labels.append(1 if episode.motif_name == "motif_x" else 0)
        cursor = start + PROTOCOL["episode_gap_ms"]
    stream_rows = make_stream(stream, seed=seed, start_ms=cursor)
    stream_features: dict[str, list[list[float]]] = {arm: [] for arm in BASE_ARMS}
    native_activations = []
    for episode, start, _spec in stream_rows:
        result = brain.process_episode(
            episode.pulses,
            learn_assembly=False,
            learn_field=False,
            explore_action=False,
            episode_id=episode.episode_id,
        )
        feats = features_for(brain, result, episode, start, dictionary)
        for arm in BASE_ARMS:
            stream_features[arm].append(feats[arm])
        native_activations.append(
            [
                {"assembly_id": a.assembly_id, "similarity": a.similarity, "mature": a.mature}
                for a in result.assembly_activations
            ]
        )
    plan = []
    for _e, _s, spec in stream_rows:
        row = {k: v for k, v in spec.items() if k != "config"}
        row["config"] = asdict(spec["config"])
        plan.append(row)
    return {
        "dictionary": [
            {
                "content": row["content"],
                "assembly_id": row["assembly_id"],
                "episode_count": row["episode_count"],
            }
            for row in dictionary
        ],
        "teach_features": teach_features,
        "teach_labels": teach_labels,
        "plan": plan,
        "pulses": [
            [asdict(p) | {"metadata": dict(p.metadata)} for p in e.pulses]
            for e, _s, _spec in stream_rows
        ],
        "stream_features": stream_features,
        "native_activations": native_activations,
        "producer_state_hash": brain.state_hash(),
    }


def run_cell(seed: int, stream: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    pass_ = producer_pass(seed, stream)
    plan = pass_["plan"]
    drops = [bool(spec["drop"]) for spec in plan]
    models: dict[str, dict[str, Any] | None] = {}
    for arm in BASE_ARMS:
        models[arm] = fit_logistic(pass_["teach_features"][arm], pass_["teach_labels"])
    swapped = [1 - y for y in pass_["teach_labels"]]
    models["S_profile_swap"] = fit_logistic(pass_["teach_features"]["S_profile"], swapped)
    models["R_raster_swap"] = fit_logistic(pass_["teach_features"]["R_raster"], swapped)
    models["none"] = None
    pass_["readout"] = {
        arm: {"temperature": m["temperature"], "teaching_confidence": m["teaching_confidence"]}
        for arm, m in models.items()
        if m is not None
    }
    rows = []
    for arm in ARMS:
        if arm == "none":
            features: list[list[float] | None] = [None] * len(plan)
        else:
            features = list(pass_["stream_features"][arm.replace("_swap", "")])
        for row in run_engine(features, models[arm], plan, drops):
            rows.append(
                {
                    "seed": seed,
                    "stream": stream,
                    "arm": arm,
                    **row,
                    "features": features[row["episode"]],
                    "native_activations": pass_["native_activations"][row["episode"]],
                }
            )
    return rows, pass_


# ----------------------------------------------------------------------------
# Summary
# ----------------------------------------------------------------------------
def _mean(values: list[float]) -> float | None:
    return None if not values else sum(values) / len(values)


def _latency_from(rows: list[dict[str, Any]], start: int, cap: int) -> int:
    """Episodes from ``start`` until belief matches the regime that begins there, capped."""
    truth = rows[start]["truth"]
    for offset in range(cap):
        idx = start + offset
        if idx >= len(rows) or rows[idx]["truth"] != truth:
            break
        if rows[idx]["belief"] == truth:
            return offset
    return cap


def switch_boundaries(rows: list[dict[str, Any]]) -> list[int]:
    """Indices where the regime truth actually changes; never the initial episode."""
    return [i for i in range(1, len(rows)) if rows[i]["truth"] != rows[i - 1]["truth"]]


def correction_latencies(rows: list[dict[str, Any]], block_length: int) -> list[int]:
    """Post-switch correction latencies at real regime changes only."""
    return [_latency_from(rows, boundary, block_length) for boundary in switch_boundaries(rows)]


def initial_latency(rows: list[dict[str, Any]], block_length: int) -> int:
    """Episodes until the first regime is believed; reported separately from corrections."""
    return _latency_from(rows, 0, block_length)


def summarize_cell(cell: list[dict[str, Any]], block_length: int) -> dict[str, Any]:
    cell = sorted(cell, key=lambda r: r["episode"])
    n = len(cell)
    flips = sum(
        1
        for a, b in zip(cell, cell[1:], strict=False)
        if a["belief"] != b["belief"] and b["belief"] is not None
    )
    first_ignition = next((r["episode"] for r in cell if r["ignitions"]), None)
    noise_rows = [r for r in cell if r["noise"]]
    latencies = correction_latencies(cell, block_length)
    return {
        "initial_latency": initial_latency(cell, block_length),
        "switch_count": len(latencies),
        "accuracy": sum(r["decision"] == "correct" for r in cell) / n,
        "wrong_rate": sum(r["decision"] == "wrong" for r in cell) / n,
        "withheld_rate": sum(r["decision"] == "withheld" for r in cell) / n,
        "evidence_rate": sum(r["emitted"] for r in cell) / n,
        "ignitions": sum(len(r["ignitions"]) for r in cell),
        "flips": flips,
        "first_ignition_episode": first_ignition,
        "first_ignition_signal_index": None
        if first_ignition is None
        else sum(1 for r in cell[: first_ignition + 1] if not r["noise"]),
        "mean_correction_latency": _mean([float(v) for v in latencies]),
        "switch_latencies": latencies,
        "evidence_on_noise": sum(r["emitted"] for r in noise_rows),
        "ignitions_on_noise": sum(len(r["ignitions"]) for r in noise_rows),
        "noise_episodes": len(noise_rows),
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    block_length = PROTOCOL["block_length"]
    by_cell: dict[tuple[int, str, str], list[dict[str, Any]]] = {}
    for row in rows:
        by_cell.setdefault((row["seed"], row["stream"], row["arm"]), []).append(row)
    per_cell = {key: summarize_cell(cell, block_length) for key, cell in by_cell.items()}
    seeds = sorted({k[0] for k in per_cell})
    aggregate: dict[str, dict[str, dict[str, Any]]] = {}
    for stream in PROTOCOL["streams"]:
        aggregate[stream] = {}
        for arm in ARMS:
            cells = [per_cell[(s, stream, arm)] for s in seeds if (s, stream, arm) in per_cell]
            if not cells:
                continue
            agg = {}
            for metric in cells[0]:
                if metric == "switch_latencies":
                    continue
                values = [c[metric] for c in cells if c[metric] is not None]
                agg[metric] = _mean([float(v) for v in values])
                agg[f"{metric}_n"] = len(values)
            aggregate[stream][arm] = agg
    primary = {}
    for arm in ARMS:
        per_seed = []
        for s in seeds:
            cells = [per_cell.get((s, st, arm)) for st in ("jitter_switch", "distractor_switch")]
            cells = [c for c in cells if c]
            if cells:
                per_seed.append(_mean([c["accuracy"] for c in cells]))
        primary[arm] = {"per_seed": per_seed, "mean": _mean(per_seed)}
    diffs = [
        a - b
        for a, b in zip(
            primary["S_profile"]["per_seed"], primary["R_raster"]["per_seed"], strict=True
        )
    ]
    mean_diff = _mean(diffs)
    primary_decision = {
        "S_profile_minus_R_raster_mean": mean_diff,
        "seeds_positive": sum(d > 0 for d in diffs),
        "seeds_negative": sum(d < 0 for d in diffs),
        "seeds_zero": sum(d == 0 for d in diffs),
        "criterion_met": bool(
            mean_diff is not None and mean_diff >= 0.05 and sum(d > 0 for d in diffs) >= 6
        ),
    }
    noise_vs_clean = {}
    for arm in ARMS:
        early = []
        for s in seeds:
            noise_cell = per_cell.get((s, "noise_interleaved", arm))
            clean_cell = per_cell.get((s, "clean_switch", arm))
            if noise_cell and clean_cell:
                a = noise_cell["first_ignition_signal_index"]
                b = clean_cell["first_ignition_episode"]
                early.append(
                    {
                        "seed": s,
                        "noise_signal_index": a,
                        "clean_signal_index": None if b is None else b + 1,
                    }
                )
        noise_vs_clean[arm] = early
    return {
        "per_cell": {f"{k[0]}|{k[1]}|{k[2]}": v for k, v in sorted(per_cell.items())},
        "aggregate": aggregate,
        "primary": primary,
        "primary_decision": primary_decision,
        "noise_first_ignition_vs_clean": noise_vs_clean,
        "seeds": seeds,
    }


# ----------------------------------------------------------------------------
# Entry point
# ----------------------------------------------------------------------------
def source_hashes() -> dict[str, str]:
    files = [
        "src/sparkbrain/engine.py",
        "src/sparkbrain/model.py",
        "src/sparkbrain/v05/brain.py",
        "src/sparkbrain/v05/assemblies.py",
        "src/sparkbrain/v05/worlds.py",
        "src/sparkbrain/v05/receptors.py",
        "src/sparkbrain/v04/brain.py",
        "src/sparkbrain/v04/field.py",
        "scripts/exploratory_assembly_decision.py",
    ]
    return {name: sha256((ROOT / name).read_bytes()) for name in files}


def produce(output: Path, *, seeds: list[int], streams: list[str]) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=True)
    started = time.time()
    rows: list[dict[str, Any]] = []
    passes: dict[str, Any] = {}
    for seed in seeds:
        for stream in streams:
            t0 = time.time()
            cell_rows, pass_ = run_cell(seed, stream)
            rows.extend(cell_rows)
            passes[f"{seed}|{stream}"] = {
                "dictionary": pass_["dictionary"],
                "producer_state_hash": pass_["producer_state_hash"],
                "readout": pass_["readout"],
                "seconds": time.time() - t0,
            }
            print(
                f"seed={seed} stream={stream:18s} rows={len(cell_rows)} "
                f"dict={len(pass_['dictionary'])} {time.time() - t0:.1f}s",
                flush=True,
            )
    raw_bytes = b"".join(canonical(row) for row in rows)
    with open(output / "raw_rows.jsonl.gz", "wb") as raw_handle:
        with gzip.GzipFile(fileobj=raw_handle, mode="wb", mtime=0) as handle:
            handle.write(raw_bytes)
    summary = summarize(rows)
    summary_bytes = canonical(summary)
    (output / "summary.json").write_bytes(summary_bytes)
    manifest = {
        "protocol": PROTOCOL,
        "protocol_sha256": sha256(canonical(PROTOCOL)),
        "memo_commit": MEMO_COMMIT,
        "seeds_run": seeds,
        "streams_run": streams,
        "rows": len(rows),
        "raw_rows_sha256": sha256(raw_bytes),
        "summary_sha256": sha256(summary_bytes),
        "source_sha256": source_hashes(),
        "producer_passes": passes,
        "python": sys.version,
        "platform": platform.platform(),
        "wall_seconds": time.time() - started,
    }
    (output / "manifest.json").write_bytes(canonical(manifest))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "artifacts/exploratory/assembly_decision"
    )
    parser.add_argument("--seeds", type=int, nargs="*", default=None)
    parser.add_argument("--streams", nargs="*", default=None)
    args = parser.parse_args()
    seeds = args.seeds or PROTOCOL["seeds"]
    streams = args.streams or PROTOCOL["streams"]
    summary = produce(args.output, seeds=seeds, streams=streams)
    print(json.dumps(summary["primary"], indent=1))
    print(json.dumps(summary["primary_decision"], indent=1))


if __name__ == "__main__":
    main()
