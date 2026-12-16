"""Exploratory: does firing keep going after the input stops (spec draft v0, exp. 2 and 3).

The SparkBrain thinking spec (draft v0) asks for two things the current v0.5
runtime does not have:

* state that carries past one input window, and
* four pieces of physics that keep firing between dying out and running away:
  fatigue, global inhibition, small noise and slow self-regulation.

This script adds those four on top of the frozen v0.4 ``TemporalExcitableField``
from the outside (nothing in ``src`` is edited).  The field is run as one long
continuous timeline, so whatever is still firing at the end of a stimulus is
carried into what comes next.

Experiment 2 ("keep going"): give a touch stroke, stop the input, and measure
how long firing stays above a matched no-stimulus control, and whether it dies
out, keeps going, or runs away.  Sweep recurrent gain and global inhibition.

Experiment 3 ("degree of thinking", spec section 7, provisional): in a few of
the resulting regimes, measure
  (a) firing outside what the stimulus fires directly, and
  (b) whether the response to the next stimulus depends on what came before.

All values marked PROVISIONAL are the spec's "proposal" parts and were chosen
for this first run; see docs/research/reverberation_dev_20261217.md.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import sys
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from sparkbrain.v04.contracts import SynapticArrival  # noqa: E402
from sparkbrain.v04.field import ExcitableFieldConfig, TemporalExcitableField  # noqa: E402
from sparkbrain.v04.topology import grid_topology  # noqa: E402

WIDTH = 16
HEIGHT = 8
N_UNITS = WIDTH * HEIGHT
BIN_MS = 10  # one "step" in the report
DT_MS = 1.0


@dataclass(frozen=True)
class Physics:
    """The four mechanisms of spec section 4 plus the recurrent gain.

    exc_gain             multiplies every excitatory connection weight
    fatigue_increment    threshold raise per spike (field's adaptation)
    fatigue_tau_ms       how fast fatigue recovers
    inhibition           global inhibition: each ms, every unit gets
                         -inhibition * (spikes in the last ms) / N_UNITS
    noise_rate_hz        spontaneous kicks per unit per second
    noise_current        size of one kick
    homeo_eta            threshold change per (spikes/s above target) per update
    homeo_target_hz      firing rate each unit is pulled toward
    """

    exc_gain: float = 1.0
    fatigue_increment: float = 0.16  # field default (spec: fatigue, PROVISIONAL)
    fatigue_tau_ms: float = 90.0  # field default
    inhibition: float = 0.0  # PROVISIONAL, swept
    noise_rate_hz: float = 2.0  # PROVISIONAL
    noise_current: float = 0.45  # PROVISIONAL (below every threshold)
    homeo_eta: float = 0.0005  # PROVISIONAL (0.002 overshot in a trial run)
    homeo_target_hz: float = 5.0  # PROVISIONAL
    homeo_period_ms: float = 50.0
    homeo_min: float = 0.3
    homeo_max: float = 2.5


def build_field(physics: Physics, *, topology_seed: int = 41) -> TemporalExcitableField:
    topology = grid_topology(width=WIDTH, height=HEIGHT, receptor_rows=1, seed=topology_seed)
    config = ExcitableFieldConfig(
        adaptation_increment=physics.fatigue_increment,
        adaptation_tau_ms=physics.fatigue_tau_ms,
        max_events_per_run=5_000_000,
        max_spikes_per_run=5_000_000,
    )
    field = TemporalExcitableField(topology, config)
    for edge in field.connections.values():
        if edge.weight > 0:
            edge.weight *= physics.exc_gain
    return field


class Runner:
    """One continuous timeline of the field with the four mechanisms on top."""

    def __init__(self, physics: Physics, *, noise_seed: int, topology_seed: int = 41) -> None:
        self.physics = physics
        self.field = build_field(physics, topology_seed=topology_seed)
        self.noise_rng = np.random.default_rng(noise_seed)
        self.t = 0.0
        self.unit_ids = sorted(self.field.units)
        self.receptors = sorted(self.field.receptor_ids, key=lambda u: self.field.units[u].x)
        self.counts_since_homeo = np.zeros(N_UNITS)
        self.since_homeo_ms = 0.0
        self.spike_log: list[tuple[float, int]] = []
        self._kick = 0

    def _arrival(self, time_ms: float, unit: int, current: float, tag: str) -> None:
        self._kick += 1
        self.field.schedule_arrival(
            SynapticArrival(
                time_ms=time_ms,
                target_id=unit,
                current=current,
                source_id=None,
                pulse_id=f"{tag}{self._kick}",
            )
        )

    def stimulate(self, schedule: list[tuple[float, int, float]]) -> None:
        """schedule: (time offset from now in ms, receptor index by x, current)."""
        for offset, receptor_index, current in schedule:
            self._arrival(self.t + offset, self.receptors[receptor_index], current, "s")

    def run(self, duration_ms: float) -> np.ndarray:
        """Advance; return spike counts per BIN_MS bin x unit."""
        p = self.physics
        n_steps = int(round(duration_ms / DT_MS))
        bins = np.zeros((int(math.ceil(n_steps * DT_MS / BIN_MS)), N_UNITS))
        noise_p = p.noise_rate_hz * DT_MS / 1000.0
        for step in range(n_steps):
            # small noise: independent of the field state, so stimulus and
            # control runs with the same seed get the same kicks.
            kicks = np.nonzero(self.noise_rng.random(N_UNITS) < noise_p)[0]
            jitter = self.noise_rng.random(len(kicks))
            for unit, frac in zip(kicks, jitter, strict=True):
                self._arrival(self.t + frac * DT_MS, int(unit), p.noise_current, "n")
            end = self.t + DT_MS
            spikes = self.field.run_until(end)
            b = int(step * DT_MS // BIN_MS)
            for spike in spikes:
                bins[b, spike.unit_id] += 1
                self.counts_since_homeo[spike.unit_id] += 1
                self.spike_log.append((spike.time_ms, spike.unit_id))
            # global inhibition: proportional to population activity in the
            # last ms, delivered to every unit 1 ms later.
            if p.inhibition > 0 and spikes:
                current = -p.inhibition * len(spikes) / N_UNITS
                for unit in self.unit_ids:
                    self._arrival(end + 1.0, unit, current, "i")
            self.t = end
            # slow self-regulation of each unit's base threshold
            self.since_homeo_ms += DT_MS
            if p.homeo_eta > 0 and self.since_homeo_ms >= p.homeo_period_ms:
                rate_hz = self.counts_since_homeo / (self.since_homeo_ms / 1000.0)
                for unit in self.unit_ids:
                    state = self.field.units[unit]
                    state.base_threshold = float(
                        np.clip(
                            state.base_threshold
                            + p.homeo_eta * (rate_hz[unit] - p.homeo_target_hz),
                            p.homeo_min,
                            p.homeo_max,
                        )
                    )
                self.counts_since_homeo[:] = 0
                self.since_homeo_ms = 0.0
        return bins


def stroke(
    direction: str, *, step_ms: float = 6.0, current: float = 1.2
) -> list[tuple[float, int, float]]:
    """A touch stroke across the 16 receptors, one receptor every step_ms."""
    order = range(WIDTH) if direction == "forward" else range(WIDTH - 1, -1, -1)
    return [(i * step_ms, r, current) for i, r in enumerate(order)]


STROKE_MS = WIDTH * 6.0


# ----------------------------------------------------------------------------
# Experiment 2: keep going
# ----------------------------------------------------------------------------

RUNAWAY_RATE = 0.5  # spikes per unit per 10 ms bin (= 50 Hz on average)
EXCESS_FLOOR = 3.0  # spikes per bin above control that count as "still going"
QUIET_BINS = 5  # consecutive bins at/below floor that count as "died"


def classify(stim: np.ndarray, ctrl: np.ndarray, offset_bin: int) -> dict[str, Any]:
    pop_s = stim.sum(axis=1)
    pop_c = ctrl.sum(axis=1)
    after = slice(offset_bin, None)
    excess = pop_s[after] - pop_c[after]
    runaway_s = pop_s[after] / N_UNITS > RUNAWAY_RATE
    runaway_c = pop_c / N_UNITS > RUNAWAY_RATE
    run = 0
    died_at = None
    for i, value in enumerate(excess):
        run = run + 1 if value <= EXCESS_FLOOR else 0
        if run >= QUIET_BINS:
            died_at = i - QUIET_BINS + 1
            break

    def first_streak(mask: np.ndarray, k: int = 5) -> int | None:
        r = 0
        for i, v in enumerate(mask):
            r = r + 1 if v else 0
            if r >= k:
                return i - k + 1
        return None

    runaway_at = first_streak(runaway_s)
    ctrl_runaway = first_streak(runaway_c) is not None
    n_after = len(excess)
    if ctrl_runaway:
        outcome = "runaway_spontaneous"
    elif runaway_at is not None and (died_at is None or runaway_at < died_at):
        outcome = "runaway"
    elif died_at is None:
        outcome = "kept_going"
    elif died_at < 3:
        outcome = "died"
    else:
        outcome = "reverberated"
    # Lifetime ends at the earliest terminal event (death or runaway onset);
    # both events are also reported separately.
    events = [e for e in (died_at, runaway_at) if e is not None]
    lifetime_bins = min(events) if events else n_after
    return {
        "outcome": outcome,
        "died_at_step": died_at,
        "runaway_at_step": runaway_at,
        "lifetime_steps": int(lifetime_bins),
        "lifetime_ms": int(lifetime_bins * BIN_MS),
        "max_steps": int(n_after),
        "stim_rate_hz_after": float(pop_s[after].mean() / N_UNITS * 1000 / BIN_MS),
        "ctrl_rate_hz": float(pop_c.mean() / N_UNITS * 1000 / BIN_MS),
        "peak_rate_hz": float(pop_s.max() / N_UNITS * 1000 / BIN_MS),
    }


def exp2_cell(physics: Physics, seed: int, *, warm_ms: float, after_ms: float) -> dict[str, Any]:
    out: dict[str, np.ndarray] = {}
    for arm in ("stim", "ctrl"):
        runner = Runner(physics, noise_seed=1000 + seed)
        runner.run(warm_ms)
        if arm == "stim":
            runner.stimulate(stroke("forward"))
        out[arm] = runner.run(STROKE_MS + after_ms)
    offset_bin = int(math.ceil(STROKE_MS / BIN_MS))
    row = classify(out["stim"], out["ctrl"], offset_bin)
    row.update({"seed": seed, **asdict(physics)})
    # raw observations behind the classification: population counts per bin
    # for both arms, and per-unit totals after the stroke
    row["offset_bin"] = offset_bin
    row["pop_stim"] = out["stim"].sum(axis=1).astype(int).tolist()
    row["pop_ctrl"] = out["ctrl"].sum(axis=1).astype(int).tolist()
    row["unit_stim_after"] = out["stim"][offset_bin:].sum(axis=0).astype(int).tolist()
    row["unit_ctrl_after"] = out["ctrl"][offset_bin:].sum(axis=0).astype(int).tolist()
    return row


# ----------------------------------------------------------------------------
# Experiment 3: degree of thinking (spec section 7, provisional measures)
# ----------------------------------------------------------------------------

RESP_MS = 60.0  # after the probe stroke ends, still counted as its response
GAP_MS = 300.0  # gap between the first and the probe stimulus
EXTRA_MS = 300.0  # window for counting firing beyond the direct footprint


def direct_footprint(seed: int) -> np.ndarray:
    """Units the stroke fires directly: base field, no recurrence boost, no extras."""
    base = Physics(exc_gain=1.0, inhibition=0.0, noise_rate_hz=0.0, homeo_eta=0.0)
    runner = Runner(base, noise_seed=seed)
    runner.stimulate(stroke("forward"))
    counts = runner.run(STROKE_MS + EXTRA_MS).sum(axis=0)
    return counts > 0


def _cos_dist(a: np.ndarray, b: np.ndarray) -> float:
    na = np.linalg.norm(a)
    nb = np.linalg.norm(b)
    if na == 0 and nb == 0:
        return 0.0
    if na == 0 or nb == 0:
        return 1.0
    return float(1.0 - a @ b / (na * nb))


def exp3_cell(
    physics: Physics, seed: int, footprint: np.ndarray, *, warm_ms: float
) -> dict[str, Any]:
    stroke_bins = int(math.ceil(STROKE_MS / BIN_MS))

    def history_then_probe(first: str | None, noise_seed: int) -> tuple[np.ndarray, np.ndarray]:
        runner = Runner(physics, noise_seed=noise_seed)
        runner.run(warm_ms)
        if first is not None:
            runner.stimulate(stroke(first))
        first_bins = runner.run(STROKE_MS + EXTRA_MS)
        if GAP_MS > EXTRA_MS:
            runner.run(GAP_MS - EXTRA_MS)
        runner.stimulate(stroke("backward"))
        probe_bins = runner.run(STROKE_MS + RESP_MS)
        return first_bins, probe_bins.sum(axis=0)

    ns = 2000 + seed
    first_fwd, probe_after_fwd = history_then_probe("forward", ns)
    first_none, probe_after_none = history_then_probe(None, ns)
    _, probe_after_bwd = history_then_probe("backward", ns)
    _, probe_after_none_b = history_then_probe(None, ns + 500)

    # (a) firing outside the direct footprint, above the matched control
    extra = first_fwd.sum(axis=0) - first_none.sum(axis=0)
    outside = ~footprint
    extra_outside_spikes = float(np.clip(extra[outside], 0, None).sum())
    extra_outside_units = int((extra[outside] >= 2).sum())
    # firing that continues after the stroke has ended
    tail = (
        (first_fwd[stroke_bins:].sum(axis=1) - first_none[stroke_bins:].sum(axis=1)).clip(0).sum()
    )

    # (b) does the probe response depend on what came before?
    content_effect = _cos_dist(probe_after_fwd, probe_after_bwd)  # A vs B before probe
    history_effect = _cos_dist(probe_after_fwd, probe_after_none)  # A vs nothing
    noise_floor = _cos_dist(probe_after_none, probe_after_none_b)  # nothing vs nothing, other noise
    return {
        "seed": seed,
        "extra_outside_spikes": extra_outside_spikes,
        "extra_outside_units": extra_outside_units,
        "outside_units_total": int(outside.sum()),
        "tail_spikes_after_stroke": float(tail),
        "content_effect": content_effect,
        "history_effect": history_effect,
        "noise_floor": noise_floor,
        "probe_spikes": float(probe_after_none.sum()),
        "footprint": footprint.astype(int).tolist(),
        "first_forward_units": first_fwd.sum(axis=0).astype(int).tolist(),
        "first_nothing_units": first_none.sum(axis=0).astype(int).tolist(),
        "first_forward_pop": first_fwd.sum(axis=1).astype(int).tolist(),
        "first_nothing_pop": first_none.sum(axis=1).astype(int).tolist(),
        "probe_after_forward": probe_after_fwd.astype(int).tolist(),
        "probe_after_backward": probe_after_bwd.astype(int).tolist(),
        "probe_after_nothing": probe_after_none.astype(int).tolist(),
        **asdict(physics),
    }


# ----------------------------------------------------------------------------

GAINS = (1.0, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0)
INHIBITIONS = (0.0, 2.0, 4.0, 8.0)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, default=ROOT / "artifacts/exploratory/reverberation_dev"
    )
    parser.add_argument("--seeds", type=int, default=4)
    parser.add_argument("--warm-ms", type=float, default=3000.0)
    parser.add_argument("--after-ms", type=float, default=2000.0)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args(argv)
    gains = GAINS[:3] if args.quick else GAINS
    inhibitions = INHIBITIONS[:2] if args.quick else INHIBITIONS
    seeds = range(2 if args.quick else args.seeds)
    started = time.time()
    args.out.mkdir(parents=True, exist_ok=True)

    rows2: list[dict[str, Any]] = []
    for gain in gains:
        for inh in inhibitions:
            for seed in seeds:
                physics = Physics(exc_gain=gain, inhibition=inh)
                rows2.append(exp2_cell(physics, seed, warm_ms=args.warm_ms, after_ms=args.after_ms))
            print(f"exp2 gain={gain} inh={inh} done ({time.time() - started:.0f}s)", flush=True)

    # ablations at each gain with the middle inhibition: drop one mechanism
    ablations = {
        "no_fatigue": {"fatigue_increment": 0.0},
        "no_inhibition": {"inhibition": 0.0},
        "no_noise": {"noise_rate_hz": 0.0},
        "no_homeostasis": {"homeo_eta": 0.0},
    }
    abl_inh = inhibitions[min(1, len(inhibitions) - 1)] if args.quick else 4.0
    abl_gains = gains[:2] if args.quick else (2.5, 3.0, 3.5)
    rows_abl: list[dict[str, Any]] = []
    for gain in abl_gains:
        for name, change in ablations.items():
            for seed in seeds:
                physics = replace(Physics(exc_gain=gain, inhibition=abl_inh), **change)
                row = exp2_cell(physics, seed, warm_ms=args.warm_ms, after_ms=args.after_ms)
                row["ablation"] = name
                rows_abl.append(row)
        print(f"ablation gain={gain} done ({time.time() - started:.0f}s)", flush=True)

    rows3: list[dict[str, Any]] = []
    footprints = {seed: direct_footprint(seed) for seed in seeds}
    exp3_inh = inhibitions if args.quick else (2.0, 4.0)
    for gain in gains:
        for inh in exp3_inh:
            for seed in seeds:
                physics = Physics(exc_gain=gain, inhibition=inh)
                rows3.append(exp3_cell(physics, seed, footprints[seed], warm_ms=args.warm_ms))
        print(f"exp3 gain={gain} done ({time.time() - started:.0f}s)", flush=True)

    raw_path = args.out / "raw_rows.jsonl.gz"
    with gzip.open(raw_path, "wt", encoding="utf-8") as fh:
        for kind, rows in (("exp2", rows2), ("exp2_ablation", rows_abl), ("exp3", rows3)):
            for row in rows:
                fh.write(json.dumps({"kind": kind, **row}, sort_keys=True) + "\n")
    summary = summarize(rows2, rows_abl, rows3)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    manifest = {
        "script": "scripts/exploratory_reverberation.py",
        "script_sha256": _sha(Path(__file__)),
        "raw_rows_sha256": _sha(raw_path),
        "seeds": list(seeds),
        "warm_ms": args.warm_ms,
        "after_ms": args.after_ms,
        "gains": list(gains),
        "inhibitions": list(inhibitions),
        "physics_defaults": asdict(Physics()),
        "elapsed_s": round(time.time() - started, 1),
        "quick": args.quick,
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary["exp2"], indent=1))
    return 0


def cross_seed_content(rows: list[dict]) -> dict[str, float]:
    """Is the probe response after A closer to other seeds' after-A responses
    than to their after-B responses?  Different seeds have different noise, so
    a positive margin means the history survives noise, not just one draw."""
    within: list[float] = []
    between: list[float] = []
    correct = 0
    total = 0
    for i, a in enumerate(rows):
        for j, b in enumerate(rows):
            if i == j:
                continue
            for mine, other in (
                ("probe_after_forward", "probe_after_backward"),
                ("probe_after_backward", "probe_after_forward"),
            ):
                x = np.asarray(a[mine], float)
                same = _cos_dist(x, np.asarray(b[mine], float))
                diff = _cos_dist(x, np.asarray(b[other], float))
                within.append(same)
                between.append(diff)
                correct += int(same < diff)
                total += 1
    if not total:
        return {
            "within": float("nan"),
            "between": float("nan"),
            "margin": float("nan"),
            "pair_accuracy": float("nan"),
        }
    return {
        "within": float(np.mean(within)),
        "between": float(np.mean(between)),
        "margin": float(np.mean(between) - np.mean(within)),
        "pair_accuracy": correct / total,
    }


def summarize(rows2: list[dict], rows_abl: list[dict], rows3: list[dict]) -> dict[str, Any]:
    def cell_key(r: dict) -> str:
        return f"gain={r['exc_gain']}|inh={r['inhibition']}"

    def group(rows: list[dict], key) -> dict[str, list[dict]]:
        out: dict[str, list[dict]] = {}
        for r in rows:
            out.setdefault(key(r), []).append(r)
        return out

    exp2 = {}
    for key, rows in group(rows2, cell_key).items():
        outcomes: dict[str, int] = {}
        for r in rows:
            outcomes[r["outcome"]] = outcomes.get(r["outcome"], 0) + 1
        exp2[key] = {
            "outcomes": outcomes,
            "lifetime_ms_median": float(np.median([r["lifetime_ms"] for r in rows])),
            "ctrl_rate_hz_mean": float(np.mean([r["ctrl_rate_hz"] for r in rows])),
            "peak_rate_hz_mean": float(np.mean([r["peak_rate_hz"] for r in rows])),
        }
    abl = {}
    for key, rows in group(rows_abl, lambda r: f"{cell_key(r)}|{r['ablation']}").items():
        outcomes = {}
        for r in rows:
            outcomes[r["outcome"]] = outcomes.get(r["outcome"], 0) + 1
        abl[key] = {
            "outcomes": outcomes,
            "lifetime_ms_median": float(np.median([r["lifetime_ms"] for r in rows])),
            "ctrl_rate_hz_mean": float(np.mean([r["ctrl_rate_hz"] for r in rows])),
        }
    exp3 = {}
    for key, rows in group(rows3, cell_key).items():
        exp3[key] = {"cross_seed": cross_seed_content(rows)}
        exp3[key].update(
            {
                m: float(np.mean([r[m] for r in rows]))
                for m in (
                    "extra_outside_spikes",
                    "extra_outside_units",
                    "tail_spikes_after_stroke",
                    "content_effect",
                    "history_effect",
                    "noise_floor",
                    "probe_spikes",
                )
            }
        )
    return {"exp2": exp2, "exp2_ablation": abl, "exp3": exp3}


if __name__ == "__main__":
    raise SystemExit(main())
