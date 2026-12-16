"""History-dependent decision tasks: Assembly-derived versus raw evidence with equal memory.

Second stage of research line C.  The fixed legacy Coalition/Ignition engine receives
evidence only at decision windows; the correct answer depends on windows outside the
current one.  Arms differ only in the per-window feature basis (Assembly similarity
profile, native export, raw order code, raw raster) and in an explicit, equal-capacity
history buffer.  Pre-registration: docs/EXPLORATORY_ASSEMBLY_MEMORY.md.

EXPLORATORY / NON_EVIDENTIARY.  Scientific credit 0.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
import math
import platform
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from sparkbrain.engine import SparkBrain
from sparkbrain.model import EventKind
from sparkbrain.v05.assemblies import pattern_similarity
from sparkbrain.v05.brain import IntegratedV05Brain, V05BrainConfig
from sparkbrain.v05.worlds import (
    MOTIF_X,
    MOTIF_Y,
    MotifDefinition,
    MotifEpisode,
    MotifWorldConfig,
    make_episode,
)

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))


def _load(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # slotted dataclasses resolve their module at class creation
    spec.loader.exec_module(module)
    return module


prev = _load("exploratory_assembly_decision")  # shared readout, calibration, engine builder
revision = _load("v05_revision_dev")  # PR #205 development copy
f3 = _load("dev_ignition_stability_f3")  # line B dev engines

MEMO_COMMIT = "353df7e31a9e461bf22dd4c36c78e5176327d54e"
CHANNELS = ("A", "F", "C", "B", "D") + tuple("HIJKLMNPQ")
P1 = MotifDefinition("probe_1", ("B", "D"), (0.0, 6.0), "outcome-p", "action-p")
P2 = MotifDefinition("probe_2", ("D", "B"), (0.0, 6.0), "outcome-p", "action-p")
MOTIFS = {"motif_x": MOTIF_X, "motif_y": MOTIF_Y, "probe_1": P1, "probe_2": P2}
ACQUISITION_ORDER = ("motif_x", "motif_y", "probe_1", "probe_2")
LABELS = {
    "delayed_cue": ("motif_x", "motif_y"),
    "context_probe": ("action_a", "action_b"),
    "rule_reversal": ("action_a", "action_b"),
}
HISTORY_ARMS = (
    "S_native_now",
    "S_profile_now",
    "S_profile_hist_lin",
    "S_profile_hist_conj",
    "R_now",
    "R_hist_lin",
    "R_hist_conj",
    "R_raster_hist_lin",
    "R_hist_conj_swap",
    "none",
)
REVERSAL_ARMS = (
    "S_native_now",
    "R_strong",
    "R_strong_online",
    "S_revision",
    "R_strong_online_swap",
    "none",
)
ENGINES = ("legacy", "f3b")

PROTOCOL: dict[str, Any] = {
    "seeds": [5501, 5502, 5503, 5504, 5505, 5506, 5507, 5508],
    "topology_seed": 41,
    "acquisition_count": 48,
    "acquisition_order": list(ACQUISITION_ORDER),
    "teaching_seed_offset": 20_000,
    "stream_seed_offset": 30_000,
    "episode_gap_ms": 220.0,
    "streams": {
        "delayed_cue": {"task": "delayed_cue", "gap_ms": 220.0, "blocks": 4, "trials": 6, "W": 3},
        "context_probe": {
            "task": "context_probe",
            "gap_ms": 220.0,
            "blocks": 4,
            "trials": 6,
            "W": 2,
        },
        "context_probe_gap60": {
            "task": "context_probe",
            "gap_ms": 60.0,
            "blocks": 4,
            "trials": 6,
            "W": 2,
        },
        "rule_reversal": {
            "task": "rule_reversal",
            "gap_ms": 220.0,
            "windows": 48,
            "flip_every": 12,
            "motif_run": 6,
        },
    },
    "teaching": {"delayed_cue": 24, "context_probe": 32, "rule_reversal": 16},
    "online_readout": {"decay": 0.8, "laplace": 0.5},
    "revision": {
        "enable_contradiction_split": True,
        "split_after_misses": 2,
        "readout_recency_decay": 0.8,
        "split_moves_contradictions": True,
    },
    "engine": prev.PROTOCOL["engine"],
    "readout": {
        **prev.PROTOCOL["readout"],
        "target_confidence_rule": "min(0.8, max(0, 2*acc-1)); below tau -> no evidence",
    },
    "raster": {"channels": list(CHANNELS), "bin_ms": 1.0, "bins": 41},
    "engines": list(ENGINES),
    "primary": {
        "Q1": ["delayed_cue", "S_profile_hist_lin", "R_hist_lin"],
        "Q2": ["context_probe", "S_profile_hist_conj", "R_hist_conj"],
        "Q3": ["rule_reversal", "S_revision", "R_strong_online"],
    },
    "value_criterion": "difference >= 0.05 and same sign in >= 6 of 8 seeds",
}


def canonical(value: Any) -> bytes:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return (text + "\n").encode()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ----------------------------------------------------------------------------
# Plans: ordered window specs for teaching and evaluation
# ----------------------------------------------------------------------------
def _row(
    *,
    motif: str | None,
    truth: str | None,
    decision: bool,
    block: int,
    trial: int,
    pos: int,
    condition: str = "motif",
    config: MotifWorldConfig | None = None,
    rule: int | None = None,
) -> dict[str, Any]:
    return {
        "motif": motif,
        "truth": truth,
        "decision": decision,
        "block": block,
        "trial": trial,
        "pos": pos,
        "condition": condition,
        "config": config or MotifWorldConfig(),
        "rule": rule,
    }


def delayed_cue_plan(blocks: int, trials: int, *, teaching: bool = False) -> list[dict[str, Any]]:
    plan = []
    noise = MotifWorldConfig(noise_events=10)
    for block in range(blocks):
        for trial in range(trials):
            if teaching:
                cue = "motif_x" if (block * trials + trial) % 2 == 0 else "motif_y"
            else:
                cue = "motif_x" if block % 2 == 0 else "motif_y"
            plan.append(
                _row(motif=cue, truth=None, decision=False, block=block, trial=trial, pos=0)
            )
            plan.append(
                _row(
                    motif=None,
                    truth=None,
                    decision=False,
                    block=block,
                    trial=trial,
                    pos=1,
                    condition="pure_noise",
                    config=noise,
                )
            )
            plan.append(
                _row(motif="probe_1", truth=cue, decision=True, block=block, trial=trial, pos=2)
            )
    return plan


def xor_truth(context: str, probe: str) -> str:
    return "action_a" if (context == "motif_x") == (probe == "probe_1") else "action_b"


def context_probe_plan(blocks: int, trials: int, *, teaching: bool = False) -> list[dict[str, Any]]:
    plan = []
    for block in range(blocks):
        for trial in range(trials):
            if teaching:
                index = block * trials + trial
                context = "motif_x" if (index // 2) % 2 == 0 else "motif_y"
                probe = "probe_1" if index % 2 == 0 else "probe_2"
            else:
                block_truth = "action_a" if block % 2 == 0 else "action_b"
                context = "motif_x" if trial % 2 == 0 else "motif_y"
                probe = "probe_1" if xor_truth(context, "probe_1") == block_truth else "probe_2"
            truth = xor_truth(context, probe)
            plan.append(
                _row(motif=context, truth=None, decision=False, block=block, trial=trial, pos=0)
            )
            plan.append(
                _row(motif=probe, truth=truth, decision=True, block=block, trial=trial, pos=1)
            )
    return plan


def rule_truth(motif: str, rule: int) -> str:
    return "action_a" if (motif == "motif_x") == (rule == 1) else "action_b"


def rule_reversal_plan(
    windows: int, flip_every: int, *, teaching: bool = False, motif_run: int = 1
) -> list[dict[str, Any]]:
    plan = []
    for index in range(windows):
        motif = "motif_x" if (index // motif_run) % 2 == 0 else "motif_y"
        rule = 1 if teaching or (index // flip_every) % 2 == 0 else 2
        plan.append(
            _row(
                motif=motif,
                truth=rule_truth(motif, rule),
                decision=True,
                block=index // flip_every,
                trial=index % flip_every,
                pos=0,
                rule=rule,
            )
        )
    return plan


def build_plan(stream: str, *, teaching: bool) -> list[dict[str, Any]]:
    cfg = PROTOCOL["streams"][stream]
    task = cfg["task"]
    if task == "delayed_cue":
        count = PROTOCOL["teaching"][task] if teaching else cfg["blocks"] * cfg["trials"]
        return delayed_cue_plan(
            1 if teaching else cfg["blocks"],
            count if teaching else cfg["trials"],
            teaching=teaching,
        )
    if task == "context_probe":
        count = PROTOCOL["teaching"][task] if teaching else cfg["blocks"] * cfg["trials"]
        return context_probe_plan(
            1 if teaching else cfg["blocks"],
            count if teaching else cfg["trials"],
            teaching=teaching,
        )
    if task == "rule_reversal":
        windows = PROTOCOL["teaching"][task] if teaching else cfg["windows"]
        return rule_reversal_plan(
            windows,
            cfg["flip_every"],
            teaching=teaching,
            motif_run=1 if teaching else int(cfg.get("motif_run", 1)),
        )
    raise ValueError(task)


def materialize(
    plan: list[dict[str, Any]], *, seed: int, start_ms: float, gap_ms: float
) -> list[tuple[MotifEpisode, float, dict[str, Any]]]:
    rows = []
    cursor = start_ms
    for index, spec in enumerate(plan):
        motif = MOTIFS[spec["motif"]] if spec["motif"] else None
        episode = make_episode(
            seed=seed,
            index=index,
            motif=motif,
            condition=spec["condition"],
            start_ms=cursor,
            config=spec["config"],
        )
        rows.append((episode, cursor, spec))
        cursor += gap_ms
    return rows


# ----------------------------------------------------------------------------
# Per-window features
# ----------------------------------------------------------------------------
def order_code(episode: MotifEpisode) -> list[float]:
    """Four-slot order code: (A before C, C before A, B before D, D before B)."""
    out = [0.0, 0.0, 0.0, 0.0]
    for offset, (first, second) in enumerate((("A", "C"), ("B", "D"))):
        a = [p for p in episode.pulses if p.channel == first]
        b = [p for p in episode.pulses if p.channel == second]
        if len(a) != 1 or len(b) != 1:
            continue
        if a[0].magnitude <= 0 or b[0].magnitude <= 0 or a[0].polarity != 1 or b[0].polarity != 1:
            continue
        if a[0].time_ms < b[0].time_ms:
            out[2 * offset] = 1.0
        elif b[0].time_ms < a[0].time_ms:
            out[2 * offset + 1] = 1.0
    return out


def raster(episode: MotifEpisode, start_ms: float) -> list[float]:
    cfg = PROTOCOL["raster"]
    bins = int(cfg["bins"])
    out = [0.0] * (len(CHANNELS) * bins)
    for pulse in episode.pulses:
        if pulse.channel not in CHANNELS:
            raise ValueError(f"unexpected channel {pulse.channel}")
        b = min(max(int(math.floor((pulse.time_ms - start_ms) / cfg["bin_ms"])), 0), bins - 1)
        out[CHANNELS.index(pulse.channel) * bins + b] += float(pulse.magnitude)
    return out


def window_features(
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
        "R_code": order_code(episode),
        "R_raster": raster(episode, start_ms),
    }


def outer(a: list[float], b: list[float]) -> list[float]:
    return [x * y for x in a for y in b]


def arm_vector(
    arm: str, windows: list[dict[str, list[float]]], index: int, width: int
) -> list[float]:
    """Feature vector of ``arm`` at window ``index`` given the per-window feature history."""
    base = arm.replace("_swap", "")
    current = windows[index]
    oldest = windows[max(0, index - width + 1)]
    history = [windows[j] for j in range(max(0, index - width + 1), index + 1)]
    if base in {"S_native_now"}:
        return list(current["S_native"])
    if base == "S_profile_now":
        return list(current["S_profile"])
    if base == "S_profile_hist_lin":
        return [v for w in history for v in w["S_profile"]]
    if base == "S_profile_hist_conj":
        return outer(oldest["S_profile"], current["S_profile"])
    if base in {"R_now", "R_strong", "R_strong_online"}:
        return list(current["R_code"])
    if base == "R_hist_lin":
        return [v for w in history for v in w["R_code"]]
    if base == "R_hist_conj":
        return outer(oldest["R_code"], current["R_code"])
    if base == "R_raster_hist_lin":
        return [v for w in history for v in w["R_raster"]]
    raise ValueError(arm)


# ----------------------------------------------------------------------------
# Readouts: fixed logistic (shared), online recency table, native revision predictor
# ----------------------------------------------------------------------------
class OnlineTable:
    def __init__(self, labels: tuple[str, str]) -> None:
        self.labels = labels
        self.table: dict[tuple[float, ...], dict[str, float]] = {}
        cfg = PROTOCOL["online_readout"]
        self.decay = float(cfg["decay"])
        self.laplace = float(cfg["laplace"])

    def probability(self, vector: list[float]) -> float | None:
        row = self.table.get(tuple(vector))
        if not row:
            return None
        a = row.get(self.labels[0], 0.0)
        b = row.get(self.labels[1], 0.0)
        return (a + self.laplace) / (a + b + 2 * self.laplace)

    def update(self, vector: list[float], truth: str) -> None:
        row = self.table.setdefault(tuple(vector), {})
        for key in list(row):
            row[key] *= self.decay
        row[truth] = row.get(truth, 0.0) + 1.0

    def state(self) -> dict[str, Any]:
        return {json.dumps(list(k)): v for k, v in sorted(self.table.items())}


def fit_readout(rows: list[list[float]], targets: list[int]) -> dict[str, Any]:
    """Shared logistic readout whose confidence target follows its own teaching accuracy.

    An uninformative readout (teaching accuracy near chance) must not be amplified into
    confident evidence by temperature calibration; its target confidence is
    ``min(0.8, max(0, 2*acc - 1))`` and below tau it emits nothing.
    """
    model = prev.fit_logistic(rows, targets)
    logits = [prev._logit(model, f) for f in rows]
    accuracy = sum((z > 0) == bool(y) for z, y in zip(logits, targets, strict=True)) / len(rows)
    target = min(0.8, max(0.0, 2.0 * accuracy - 1.0))
    model["teaching_accuracy"] = accuracy
    model["target_confidence"] = target
    if target < PROTOCOL["engine"]["confidence_tau"]:
        model["temperature"] = 1e9
        model["teaching_confidence"] = 0.0
        return model

    def mean_confidence(temperature: float) -> float:
        return sum(abs(2.0 * prev._sigmoid(z / temperature) - 1.0) for z in logits) / len(logits)

    low, high = PROTOCOL["readout"]["temperature_bounds"]
    if mean_confidence(low) < target:
        model["temperature"], model["teaching_confidence"] = low, mean_confidence(low)
        return model
    if mean_confidence(high) > target:
        model["temperature"], model["teaching_confidence"] = high, mean_confidence(high)
        return model
    for _ in range(100):
        mid = math.sqrt(low * high)
        if mean_confidence(mid) > target:
            low = mid
        else:
            high = mid
    model["temperature"] = math.sqrt(low * high)
    model["teaching_confidence"] = mean_confidence(model["temperature"])
    return model


def swap_label(labels: tuple[str, str], truth: str) -> str:
    return labels[1] if truth == labels[0] else labels[0]


# ----------------------------------------------------------------------------
# Fixed engines
# ----------------------------------------------------------------------------
def engine_class(name: str) -> type[SparkBrain]:
    if name == "legacy":
        return SparkBrain
    if name == "f3b":
        return f3.f3(competitor=True)
    raise ValueError(name)


def build_engine(name: str, labels: tuple[str, str]) -> SparkBrain:
    cls = engine_class(name)
    original = prev.SparkBrain
    try:
        prev.SparkBrain = cls
        prev.HYPOTHESES = labels
        return prev.build_engine()
    finally:
        prev.SparkBrain = original
        prev.HYPOTHESES = ("motif_x", "motif_y")


def run_engine(
    probabilities: list[float | None],
    plan: list[dict[str, Any]],
    *,
    engine: str,
    labels: tuple[str, str],
) -> list[dict[str, Any]]:
    dt = PROTOCOL["engine"]["episode_dt"]
    brain = build_engine(engine, labels)
    rows = []
    for i, (p, spec) in enumerate(zip(probabilities, plan, strict=True)):
        t = i * dt
        events = None
        if spec["decision"] and p is not None:
            events = prev.evidence_events(p)
        emitted = bool(events)
        if events:
            for (_motif_label, strength), label in zip(events, labels, strict=True):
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
        belief = brain.belief_label
        truth = spec["truth"]
        if not spec["decision"]:
            decision = "not_asked"
        elif belief is None:
            decision = "withheld"
        else:
            decision = "correct" if belief == truth else "wrong"
        top = brain.last_coalitions[0] if brain.last_coalitions else None
        rows.append(
            {
                "episode": i,
                "time": t,
                "block": spec["block"],
                "trial": spec["trial"],
                "pos": spec["pos"],
                "rule": spec["rule"],
                "motif": spec["motif"],
                "truth": truth,
                "decision_point": spec["decision"],
                "p_a": p,
                "confidence": None if p is None else abs(2 * p - 1),
                "emitted": emitted,
                "belief": belief,
                "decision": decision,
                "ignitions": [asdict(x) for x in brain.ignitions[before:]],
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
            }
        )
    return rows


# ----------------------------------------------------------------------------
# Producer passes
# ----------------------------------------------------------------------------
def new_brain(*, revising: bool) -> IntegratedV05Brain:
    config = V05BrainConfig(
        topology_seed=PROTOCOL["topology_seed"],
        enable_prediction=revising,
        enable_action=False,
    )
    if revising:
        return revision.RevisingV05Brain(
            config, revision_config=revision.AssemblyRevisionConfig(**PROTOCOL["revision"])
        )
    return IntegratedV05Brain(config)


def acquire(brain: IntegratedV05Brain, *, seed: int, gap_ms: float) -> float:
    cursor = 0.0
    for index in range(PROTOCOL["acquisition_count"]):
        motif = MOTIFS[ACQUISITION_ORDER[index % len(ACQUISITION_ORDER)]]
        episode = make_episode(seed=seed, index=index, motif=motif, start_ms=cursor)
        brain.process_episode(
            episode.pulses, learn_assembly=True, learn_field=True, episode_id=episode.episode_id
        )
        cursor += gap_ms
    return cursor + 100.0


def frozen_step(
    brain: IntegratedV05Brain, episode: MotifEpisode, *, learn_assembly: bool = False
) -> Any:
    return brain.process_episode(
        episode.pulses,
        learn_assembly=learn_assembly,
        learn_field=False,
        explore_action=False,
        episode_id=episode.episode_id,
    )


def producer_pass(seed: int, stream: str) -> dict[str, Any]:
    cfg = PROTOCOL["streams"][stream]
    gap = float(cfg["gap_ms"])
    brain = new_brain(revising=False)
    cursor = acquire(brain, seed=seed, gap_ms=gap)
    dictionary = prev.mature_dictionary(brain)
    phases: dict[str, Any] = {}
    stream_index = list(PROTOCOL["streams"]).index(stream)
    for phase, teaching in (("teaching", True), ("evaluation", False)):
        plan = build_plan(stream, teaching=teaching)
        offset = PROTOCOL["teaching_seed_offset"] if teaching else PROTOCOL["stream_seed_offset"]
        rows = materialize(
            plan, seed=seed + offset + stream_index * 101, start_ms=cursor, gap_ms=gap
        )
        windows = []
        activations = []
        for episode, start, _spec in rows:
            result = frozen_step(brain, episode)
            windows.append(window_features(brain, result, episode, start, dictionary))
            activations.append(
                [
                    {"assembly_id": a.assembly_id, "similarity": a.similarity, "mature": a.mature}
                    for a in result.assembly_activations
                ]
            )
            cursor = start + gap
        plain = []
        for _e, _s, spec in rows:
            row = {k: v for k, v in spec.items() if k != "config"}
            row["config"] = asdict(spec["config"])
            plain.append(row)
        phases[phase] = {"plan": plain, "windows": windows, "activations": activations}
        cursor += 100.0
    return {
        "dictionary": [
            {
                "content": r["content"],
                "assembly_id": r["assembly_id"],
                "episode_count": r["episode_count"],
            }
            for r in dictionary
        ],
        "phases": phases,
        "producer_state_hash": brain.state_hash(),
    }


def revision_pass(seed: int, stream: str) -> dict[str, Any]:
    """Separate RevisingV05Brain pass: teaching and evaluation outcomes feed its readout."""
    cfg = PROTOCOL["streams"][stream]
    gap = float(cfg["gap_ms"])
    brain = new_brain(revising=True)
    cursor = acquire(brain, seed=seed, gap_ms=gap)
    stream_index = list(PROTOCOL["streams"]).index(stream)
    out: dict[str, Any] = {}
    for phase, teaching in (("teaching", True), ("evaluation", False)):
        plan = build_plan(stream, teaching=teaching)
        offset = PROTOCOL["teaching_seed_offset"] if teaching else PROTOCOL["stream_seed_offset"]
        rows = materialize(
            plan, seed=seed + offset + stream_index * 101, start_ms=cursor, gap_ms=gap
        )
        probabilities: list[float | None] = []
        predictions = []
        for episode, start, spec in rows:
            # Pre-registered run: False (split children never mature; see results note).
            # Post-hoc option: True lets split children mature; field learning stays frozen.
            result = frozen_step(
                brain, episode, learn_assembly=bool(PROTOCOL.get("revision_learn_assembly"))
            )
            labels = LABELS[cfg["task"]]
            value = result.prediction.value
            confidence = result.prediction.confidence
            if value is None:
                p = None
            else:
                p = confidence if value == labels[0] else 1.0 - confidence
            probabilities.append(p)
            predictions.append(
                {
                    "assembly_id": result.prediction.assembly_id,
                    "value": value,
                    "confidence": confidence,
                    "candidates": len(brain.assemblies.candidates),
                }
            )
            if spec["decision"]:
                brain.learn_outcome(next_event=spec["truth"], reward=None)
            cursor = start + gap
        out[phase] = {"probabilities": probabilities, "predictions": predictions}
        cursor += 100.0
    out["splits"] = list(brain.splitter.splits)
    out["predictor"] = brain.predictor.state_dict()
    out["producer_state_hash"] = brain.state_hash()
    return out


# ----------------------------------------------------------------------------
# Cell: one (seed, stream) -> probabilities per arm -> engine rows
# ----------------------------------------------------------------------------
def arm_probabilities(
    arm: str,
    pass_: dict[str, Any],
    labels: tuple[str, str],
    width: int,
) -> tuple[list[float | None], dict[str, Any]]:
    teach = pass_["phases"]["teaching"]
    evalp = pass_["phases"]["evaluation"]
    swap = arm.endswith("_swap")
    base = arm.replace("_swap", "")
    info: dict[str, Any] = {}
    if base == "none":
        return [None] * len(evalp["plan"]), info
    if base in {"R_strong_online"}:
        table = OnlineTable(labels)
        for phase in (teach, evalp):
            probabilities: list[float | None] = []
            for i, spec in enumerate(phase["plan"]):
                vector = arm_vector(base, phase["windows"], i, width)
                if not spec["decision"]:
                    probabilities.append(None)
                    continue
                probabilities.append(table.probability(vector) if any(vector) else None)
                truth = swap_label(labels, spec["truth"]) if swap else spec["truth"]
                table.update(vector, truth)
        info["table"] = table.state()
        return probabilities, info
    rows = []
    targets = []
    for i, spec in enumerate(teach["plan"]):
        if not spec["decision"]:
            continue
        rows.append(arm_vector(base, teach["windows"], i, width))
        truth = swap_label(labels, spec["truth"]) if swap else spec["truth"]
        targets.append(1 if truth == labels[0] else 0)
    model = fit_readout(rows, targets)
    info["temperature"] = model["temperature"]
    info["teaching_confidence"] = model["teaching_confidence"]
    info["teaching_accuracy"] = model["teaching_accuracy"]
    info["target_confidence"] = model["target_confidence"]
    probabilities = []
    for i, spec in enumerate(evalp["plan"]):
        if not spec["decision"]:
            probabilities.append(None)
            continue
        vector = arm_vector(base, evalp["windows"], i, width)
        probabilities.append(prev.predict(model, vector) if any(vector) else None)
    return probabilities, info


def run_cell(seed: int, stream: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    cfg = PROTOCOL["streams"][stream]
    task = cfg["task"]
    labels = LABELS[task]
    width = int(cfg.get("W", 1))
    pass_ = producer_pass(seed, stream)
    arms = REVERSAL_ARMS if task == "rule_reversal" else HISTORY_ARMS
    probabilities: dict[str, list[float | None]] = {}
    readout_info: dict[str, Any] = {}
    for arm in arms:
        if arm == "S_revision":
            continue
        probabilities[arm], readout_info[arm] = arm_probabilities(arm, pass_, labels, width)
    rev = None
    if "S_revision" in arms:
        rev = revision_pass(seed, stream)
        probabilities["S_revision"] = rev["evaluation"]["probabilities"]
        readout_info["S_revision"] = {
            "splits": rev["splits"],
            "predictor": rev["predictor"],
            "teaching_predictions": rev["teaching"]["predictions"],
        }
    plan = pass_["phases"]["evaluation"]["plan"]
    rows = []
    for engine in ENGINES:
        for arm in arms:
            for row in run_engine(probabilities[arm], plan, engine=engine, labels=labels):
                i = row["episode"]
                rows.append(
                    {
                        "seed": seed,
                        "stream": stream,
                        "task": task,
                        "engine": engine,
                        "arm": arm,
                        **row,
                        "features": None
                        if arm in {"none", "S_revision"}
                        else arm_vector(arm, pass_["phases"]["evaluation"]["windows"], i, width),
                        "native_activations": pass_["phases"]["evaluation"]["activations"][i],
                        "revision_prediction": rev["evaluation"]["predictions"][i]
                        if arm == "S_revision" and rev is not None
                        else None,
                    }
                )
    meta = {
        "dictionary": pass_["dictionary"],
        "producer_state_hash": pass_["producer_state_hash"],
        "readout": readout_info,
        "revision_state_hash": rev["producer_state_hash"] if rev else None,
    }
    return rows, meta


# ----------------------------------------------------------------------------
# Summary
# ----------------------------------------------------------------------------
def _mean(values: list[float]) -> float | None:
    return None if not values else sum(values) / len(values)


def summarize_cell(cell: list[dict[str, Any]], *, flip_every: int | None) -> dict[str, Any]:
    cell = sorted(cell, key=lambda r: r["episode"])
    points = [r for r in cell if r["decision_point"]]
    n = max(1, len(points))
    switches = [k for k in range(1, len(points)) if points[k]["truth"] != points[k - 1]["truth"]]

    def latency(start: int) -> int:
        truth = points[start]["truth"]
        cap = 0
        for k in range(start, len(points)):
            if points[k]["truth"] != truth:
                break
            cap += 1
            if points[k]["belief"] == truth:
                return k - start
        return cap

    flips = sum(
        1
        for a, b in zip(cell, cell[1:], strict=False)
        if a["belief"] != b["belief"] and b["belief"] is not None
    )
    first = next((r["episode"] for r in cell if r["ignitions"]), None)
    post = [r for r in points if flip_every is not None and r["episode"] >= flip_every]
    return {
        "decision_points": len(points),
        "accuracy": sum(r["decision"] == "correct" for r in points) / n,
        "wrong_rate": sum(r["decision"] == "wrong" for r in points) / n,
        "withheld_rate": sum(r["decision"] == "withheld" for r in points) / n,
        "evidence_rate": sum(r["emitted"] for r in points) / n,
        "post_reversal_accuracy": None
        if not post
        else sum(r["decision"] == "correct" for r in post) / len(post),
        "flips": flips,
        "ignitions": sum(len(r["ignitions"]) for r in cell),
        "first_ignition_episode": first,
        "initial_latency": latency(0) if points else None,
        "switch_count": len(switches),
        "mean_correction_latency": _mean([float(latency(k)) for k in switches]),
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    cells: dict[tuple[int, str, str, str], list[dict[str, Any]]] = {}
    for row in rows:
        cells.setdefault((row["seed"], row["stream"], row["engine"], row["arm"]), []).append(row)
    per_cell = {}
    for key, cell in cells.items():
        cfg = PROTOCOL["streams"][key[1]]
        per_cell[key] = summarize_cell(cell, flip_every=cfg.get("flip_every"))
    seeds = sorted({k[0] for k in per_cell})
    aggregate: dict[str, Any] = {}
    for stream in PROTOCOL["streams"]:
        for engine in ENGINES:
            arms = (
                REVERSAL_ARMS
                if PROTOCOL["streams"][stream]["task"] == "rule_reversal"
                else HISTORY_ARMS
            )
            for arm in arms:
                values = [
                    per_cell[(s, stream, engine, arm)]
                    for s in seeds
                    if (s, stream, engine, arm) in per_cell
                ]
                if not values:
                    continue
                agg = {}
                for metric in values[0]:
                    numbers = [v[metric] for v in values if v[metric] is not None]
                    agg[metric] = _mean([float(x) for x in numbers])
                    agg[f"{metric}_n"] = len(numbers)
                aggregate.setdefault(stream, {}).setdefault(engine, {})[arm] = agg
    primary = {}
    for question, (stream, left, right) in PROTOCOL["primary"].items():
        metric = "post_reversal_accuracy" if stream == "rule_reversal" else "accuracy"
        for engine in ENGINES:
            diffs = []
            left_values = []
            right_values = []
            for s in seeds:
                a = per_cell.get((s, stream, engine, left))
                b = per_cell.get((s, stream, engine, right))
                if a and b and a[metric] is not None and b[metric] is not None:
                    diffs.append(a[metric] - b[metric])
                    left_values.append(a[metric])
                    right_values.append(b[metric])
            mean_diff = _mean(diffs)
            primary[f"{question}|{engine}"] = {
                "stream": stream,
                "metric": metric,
                "left": left,
                "right": right,
                "left_mean": _mean(left_values),
                "right_mean": _mean(right_values),
                "left_per_seed": left_values,
                "right_per_seed": right_values,
                "diff_mean": mean_diff,
                "seeds_positive": sum(d > 0 for d in diffs),
                "seeds_negative": sum(d < 0 for d in diffs),
                "assembly_better": bool(
                    mean_diff is not None and mean_diff >= 0.05 and sum(d > 0 for d in diffs) >= 6
                ),
                "assembly_worse": bool(
                    mean_diff is not None and mean_diff <= -0.05 and sum(d < 0 for d in diffs) >= 6
                ),
            }
    return {
        "per_cell": {"|".join(str(x) for x in k): v for k, v in sorted(per_cell.items())},
        "aggregate": aggregate,
        "primary": primary,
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
        "src/sparkbrain/v05/prediction.py",
        "scripts/exploratory_assembly_decision.py",
        "scripts/exploratory_assembly_memory.py",
        "scripts/v05_revision_dev.py",
        "scripts/dev_ignition_stability_f3.py",
        "scripts/dev_ignition_clock_fix.py",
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
            cell_rows, meta = run_cell(seed, stream)
            rows.extend(cell_rows)
            meta["seconds"] = time.time() - t0
            passes[f"{seed}|{stream}"] = meta
            print(
                f"seed={seed} stream={stream:20s} rows={len(cell_rows)} "
                f"dict={len(meta['dictionary'])} {meta['seconds']:.1f}s",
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
        "--output", type=Path, default=ROOT / "artifacts/exploratory/assembly_memory"
    )
    parser.add_argument("--seeds", type=int, nargs="*", default=None)
    parser.add_argument("--streams", nargs="*", default=None)
    parser.add_argument(
        "--revision-learn-assembly",
        action="store_true",
        help="post-hoc: let S_revision's split Assemblies mature (field stays frozen)",
    )
    args = parser.parse_args()
    if args.revision_learn_assembly:
        PROTOCOL["revision_learn_assembly"] = True
    summary = produce(
        args.output,
        seeds=args.seeds or PROTOCOL["seeds"],
        streams=args.streams or list(PROTOCOL["streams"]),
    )
    print(json.dumps(summary["primary"], indent=1))


if __name__ == "__main__":
    main()
