"""firing-and-wiring, experiment 1: does wiring that changes while the field keeps firing
keep the "core" of the previous stimulus?

Short memory = firing that keeps going without input (research/reverberation).
Long memory = connections that change a little each time two units fire together.

Setup (on top of ``scripts/exploratory_reverberation.py``; nothing in ``src`` is edited):

1. Warm the field for 3 s with the reverberation physics (fatigue, global inhibition,
   small noise, slow self-regulation). No learning yet.
2. Give one touch stroke, forward or backward (the "history"). Learning may be on.
3. Let the field run without input for 300 ms (the stroke's echo plus the gap).
4. Freeze learning. Read out what is left of the history in three ways:
   * ``weight``  : the change in excitatory weights, compared across seeds
     (an outside observer reading the wiring),
   * ``probe_bwd``: the field's response to a backward stroke (as in reverberation C006),
   * ``probe_center``: the field's response to a poke in the middle of the receptor row.
   The two probes are what the field itself does with the trace.

Learning rule (co-firing, causal, potentiation only): when unit t spikes and an
excitatory source s spiked in the last ``window_ms`` (strictly before), the weight
s -> t grows by ``eta`` times its starting weight, up to ``cap`` times the starting weight.
Nothing decays within the 400 ms the experiment lasts.

Learning modes (when the rule is on):
  off   never
  stim  only while the stroke is being given (first 96 ms)
  loop  only after the stroke ends, while the field keeps firing without input
  both  from the start of the stroke to the probe

The history decode is the same cross-seed pair test as reverberation C006: for every pair
of different seeds, is a run's readout closer to the other seed's same-history readout
than to its other-history readout? Chance is 0.5.

    python research/firing-and-wiring/code/run.py --out research/firing-and-wiring/results/main

Needs NumPy. The full run takes a few minutes on one CPU.
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import gzip
import hashlib
import json
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / "src", ROOT / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import exploratory_reverberation as er  # noqa: E402

THEME = "firing-and-wiring"
COMMAND = "python research/firing-and-wiring/code/run.py --out {out}"

WARM_MS = 3000.0
AFTER_MS = 300.0  # no input between the end of the stroke and the probe
PROBE_RESP_MS = 60.0
CENTER = (6, 7, 8, 9)  # receptor indices poked at once by the neutral probe
MODES = ("off", "stim", "loop", "both")


@dataclass(frozen=True)
class Plasticity:
    eta: float = 0.10  # weight growth per co-firing, as a fraction of the starting weight
    window_ms: float = 20.0
    cap: float = 3.0  # maximum weight, as a multiple of the starting weight
    scaled: bool = False  # keep each unit's total incoming excitatory weight at its start value


PHYSICS = {
    # the edge band from reverberation C001/C002: keeps firing 85-210 ms, no runaway
    "g3.0_inh4": er.Physics(exc_gain=3.0, inhibition=4.0),
    "g3.5_inh4": er.Physics(exc_gain=3.5, inhibition=4.0),
    # reverberation C004: without noise the echo lasts about 790 ms
    "g3.0_inh4_no_noise": er.Physics(exc_gain=3.0, inhibition=4.0, noise_rate_hz=0.0),
}
# Picked from an exploratory run on seeds 0-5 (notes/exp1_20261217.md). The official run
# uses fresh seeds 10-25.
RULES = {
    "plain-0.01": Plasticity(eta=0.01),  # largest eta that did not run away in exploration
    "plain-0.03": Plasticity(eta=0.03),  # ran away in exploration when learning in the loop
    "scaled-0.1": Plasticity(eta=0.10, scaled=True),
    "scaled-0.3": Plasticity(eta=0.30, scaled=True),
}


class Learner:
    """Applies the co-firing rule to a Runner's field, one millisecond at a time."""

    def __init__(self, runner: er.Runner, rule: Plasticity) -> None:
        self.runner = runner
        self.rule = rule
        field = runner.field
        self.w0 = {k: e.weight for k, e in field.connections.items()}
        self.exc = {
            k
            for k, e in field.connections.items()
            if field.units[e.source_id].excitatory and e.weight > 0
        }
        self.incoming_exc = {
            u: [e for e in field.incoming[u] if (e.source_id, e.target_id) in self.exc]
            for u in field.units
        }
        self.incoming_total0 = {u: sum(e.weight for e in es) for u, es in self.incoming_exc.items()}
        # our own record of each unit's latest spike, updated in time order. The field's
        # last_spike_ms is not enough: one run() call covers the whole 1 ms step, so a
        # source spike later in the same step would hide an earlier eligible one (#227 review).
        self.last: dict[int, float | None] = {u: st.last_spike_ms for u, st in field.units.items()}

    def step(self, learn: bool) -> np.ndarray:
        """Advance 1 ms; returns spike counts per unit for that ms."""
        r = self.runner
        before = len(r.spike_log)
        r.run(er.DT_MS)
        new = r.spike_log[before:]
        counts = np.zeros(er.N_UNITS)
        for t_ms, unit in sorted(new):
            counts[unit] += 1
            if not learn:
                self.last[unit] = t_ms
                continue
            changed = False
            for edge in self.incoming_exc[unit]:
                last = self.last[edge.source_id]
                if last is None or not (t_ms - self.rule.window_ms <= last < t_ms):
                    continue
                w0 = self.w0[(edge.source_id, edge.target_id)]
                edge.weight = min(edge.weight + self.rule.eta * w0, self.rule.cap * w0)
                changed = True
            if changed and self.rule.scaled:
                # synaptic scaling: the unit's total incoming excitatory weight stays the
                # same, so co-firing moves weight between inputs instead of adding it
                total = sum(e.weight for e in self.incoming_exc[unit])
                factor = self.incoming_total0[unit] / total
                for e in self.incoming_exc[unit]:
                    e.weight *= factor
            self.last[unit] = t_ms
        return counts

    def run(self, ms: float, learn: bool) -> np.ndarray:
        steps = int(round(ms / er.DT_MS))
        out = np.zeros((steps, er.N_UNITS))
        for i in range(steps):
            out[i] = self.step(learn)
        return out

    def delta_w(self) -> np.ndarray:
        keys = sorted(self.exc)
        conns = self.runner.field.connections
        return np.array([conns[k].weight - self.w0[k] for k in keys])

    def abs_change(self) -> float:
        conns = self.runner.field.connections
        return float(sum(abs(conns[k].weight - self.w0[k]) for k in self.exc))

    def direction_index(self) -> float:
        """(change on rightward edges - change on leftward edges) / (|right| + |left|).

        Positive means rightward edges gained relative to leftward ones (expected after a
        forward stroke, which fires left receptors first)."""
        field = self.runner.field
        right = left = 0.0
        for k in self.exc:
            d = field.connections[k].weight - self.w0[k]
            dx = field.units[k[1]].x - field.units[k[0]].x
            if dx > 0:
                right += d
            elif dx < 0:
                left += d
        total = abs(right) + abs(left)
        return 0.0 if total == 0 else (right - left) / total


def center_poke(current: float = 1.2) -> list[tuple[float, int, float]]:
    return [(0.0, r, current) for r in CENTER]


def history_run(warm: er.Runner, history: str, mode: str, rule: Plasticity) -> dict[str, Any]:
    runner = copy.deepcopy(warm)
    learner = Learner(runner, rule)
    runner.stimulate(er.stroke(history))
    stim_bins = learner.run(er.STROKE_MS, learn=mode in ("stim", "both"))
    loop_bins = learner.run(AFTER_MS, learn=mode in ("loop", "both"))
    dw = learner.delta_w()
    di = learner.direction_index()
    probes = {}
    for name, sched, length in (
        ("probe_bwd", er.stroke("backward"), er.STROKE_MS + PROBE_RESP_MS),
        ("probe_center", center_poke(), PROBE_RESP_MS + 40.0),
    ):
        branch = copy.deepcopy(runner)
        branch.stimulate(sched)
        probes[name] = branch.run(length).sum(axis=0)
    # runaway: the last 50 ms before the probe average >= 0.5 spikes per unit per 10 ms
    late_rate = loop_bins[-50:].sum() / er.N_UNITS / 5.0
    return {
        "history": history,
        "mode": mode,
        "stim_spikes": float(stim_bins.sum()),
        "loop_spikes": float(loop_bins.sum()),
        "loop_spikes_last_100ms": float(loop_bins[-100:].sum()),
        "runaway": bool(late_rate >= er.RUNAWAY_RATE),
        "delta_w": dw.round(6).tolist(),
        "delta_w_total": float(dw.sum()),
        "delta_w_abs": learner.abs_change(),
        "edges_changed": int((dw > 0).sum()),
        "direction_index": di,
        "probe_bwd": probes["probe_bwd"].astype(int).tolist(),
        "probe_center": probes["probe_center"].astype(int).tolist(),
    }


def _cos_dist(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na == 0 and nb == 0:
        return 0.0
    if na == 0 or nb == 0:
        return 1.0
    return float(1.0 - a @ b / (na * nb))


def pair_accuracy(by_seed: dict[int, dict[str, np.ndarray]]) -> float:
    """Cross-seed pair test (same as reverberation C006). Ties count as half."""
    seeds = sorted(by_seed)
    score = total = 0.0
    for i in seeds:
        for j in seeds:
            if i == j:
                continue
            for mine, other in (("forward", "backward"), ("backward", "forward")):
                x = by_seed[i][mine]
                same = _cos_dist(x, by_seed[j][mine])
                diff = _cos_dist(x, by_seed[j][other])
                score += 1.0 if same < diff else 0.5 if same == diff else 0.0
                total += 1
    return score / total if total else float("nan")


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    cells: dict[str, dict[str, Any]] = {}
    keys = sorted({(r["physics"], r["rule"], r["mode"]) for r in rows})
    for phys, rule, mode in keys:
        sub = [r for r in rows if r["physics"] == phys and r["rule"] == rule and r["mode"] == mode]
        seeds = sorted({r["seed"] for r in sub})
        out: dict[str, Any] = {"physics": phys, "rule": rule, "mode": mode, "n_seeds": len(seeds)}
        # without noise every seed runs the same, so the cross-seed decode is meaningless
        out["decode_valid"] = PHYSICS[phys].noise_rate_hz > 0
        for readout in ("delta_w", "probe_bwd", "probe_center"):
            by_seed = {
                s: {r["history"]: np.asarray(r[readout], float) for r in sub if r["seed"] == s}
                for s in seeds
            }
            out[f"decode_{readout}"] = pair_accuracy(by_seed)
        fwd = [r["direction_index"] for r in sub if r["history"] == "forward"]
        bwd = [r["direction_index"] for r in sub if r["history"] == "backward"]
        learned = mode != "off"
        out["direction_index_forward_mean"] = float(np.mean(fwd))
        out["direction_index_backward_mean"] = float(np.mean(bwd))
        out["direction_sign_accuracy"] = (
            float((sum(d > 0 for d in fwd) + sum(d < 0 for d in bwd)) / (len(fwd) + len(bwd)))
            if learned
            else float("nan")
        )
        out["runaway_runs"] = int(sum(r["runaway"] for r in sub))
        out["loop_spikes_mean"] = float(np.mean([r["loop_spikes"] for r in sub]))
        out["loop_spikes_last_100ms_mean"] = float(
            np.mean([r["loop_spikes_last_100ms"] for r in sub])
        )
        out["delta_w_total_mean"] = float(np.mean([r["delta_w_total"] for r in sub]))
        out["edges_changed_mean"] = float(np.mean([r["edges_changed"] for r in sub]))
        # within-seed: does the probe answer differ by history at all?
        for probe in ("probe_bwd", "probe_center"):
            d = []
            for s in seeds:
                a = [r for r in sub if r["seed"] == s]
                f = next(np.asarray(r[probe], float) for r in a if r["history"] == "forward")
                b = next(np.asarray(r[probe], float) for r in a if r["history"] == "backward")
                d.append(_cos_dist(f, b))
            out[f"{probe}_within_seed_distance"] = float(np.mean(d))
        cells[f"{phys}|{rule}|{mode}"] = out
    return cells


MAIN_PHYS = "g3.0_inh4"
OFF = "off"  # rule label for the no-learning rows


def _slug(rule: str) -> str:
    return rule.replace("-", "").replace(".", "")


PHYS_SUFFIX = {"g3.0_inh4": "", "g3.5_inh4": "_g35", "g3.0_inh4_no_noise": "_nonoise"}


def metrics_from_summary(cells: dict[str, Any]) -> dict[str, float]:
    """Flat metric names for claims.

    decode_<readout>_<rule>_<mode><sfx>   per physics; sfx "" = g3.0_inh4, "_g35" = g3.5_inh4
    sign_<rule>_<mode><sfx>               direction-index sign accuracy, per physics
    runaway_all_<rule>_<mode>             runaway runs summed over all three physics
    runaway_<rule>_<mode><sfx>            runaway runs per physics

    The no-noise physics gets runaway metrics only: without noise every seed runs the
    same, so its cross-seed decode is 1.0 even with learning off and tells nothing.
    """
    m: dict[str, float] = {}
    for v in cells.values():
        tag = f"{_slug(v['rule'])}_{v['mode']}"
        sfx = PHYS_SUFFIX[v["physics"]]
        m[f"runaway_{tag}{sfx}"] = v["runaway_runs"]
        m[f"runaway_all_{tag}"] = m.get(f"runaway_all_{tag}", 0.0) + v["runaway_runs"]
        if not v["decode_valid"]:
            continue
        for readout in ("delta_w", "probe_bwd", "probe_center"):
            m[f"decode_{readout}_{tag}{sfx}"] = v[f"decode_{readout}"]
        if v["mode"] != "off":
            m[f"sign_{tag}{sfx}"] = v["direction_sign_accuracy"]
    return {k: round(float(v), 4) for k, v in sorted(m.items()) if np.isfinite(v)}


def _commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
        )
        return out.stdout.strip() or "unknown"
    except OSError:
        return "unknown"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_result(out: Path, command: str, manifest: dict[str, Any]) -> dict[str, Any]:
    cells = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    raw = out / "raw_rows.jsonl.gz"
    try:
        raw_ref = str(raw.resolve().relative_to(ROOT))
    except ValueError:
        raw_ref = str(raw)
    record = {
        "schema": "sparkbrain-result/1",
        "theme": THEME,
        "agent": "claude-duet",
        "command": command,
        "commit": _commit(),
        "seeds": manifest["seeds"],
        "config": {k: manifest[k] for k in ("physics", "rules", "modes", "warm_ms", "after_ms")},
        "metrics": metrics_from_summary(cells),
        "raw": [raw_ref],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    (out / "result.json").write_text(
        json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--first-seed", type=int, default=10)
    parser.add_argument("--seeds", type=int, default=16)
    parser.add_argument("--quick", action="store_true", help="2 seeds, main physics only")
    args = parser.parse_args(argv)
    started = time.time()
    args.out.mkdir(parents=True, exist_ok=True)
    n = 2 if args.quick else args.seeds
    seeds = list(range(args.first_seed, args.first_seed + n))
    physics = {MAIN_PHYS: PHYSICS[MAIN_PHYS]} if args.quick else PHYSICS

    rows: list[dict[str, Any]] = []
    for pname, phys in physics.items():
        for seed in seeds:
            warm = er.Runner(phys, noise_seed=3000 + seed)
            warm.run(WARM_MS)
            for history in ("forward", "backward"):
                row = history_run(warm, history, "off", Plasticity())
                rows.append({"physics": pname, "seed": seed, "rule": OFF, **row})
            for rname, rule in RULES.items():
                for mode in MODES[1:]:
                    for history in ("forward", "backward"):
                        row = history_run(warm, history, mode, rule)
                        rows.append({"physics": pname, "seed": seed, "rule": rname, **row})
        print(f"{pname} done ({time.time() - started:.0f}s)", flush=True)

    raw_path = args.out / "raw_rows.jsonl.gz"
    with gzip.open(raw_path, "wt", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True) + "\n")
    cells = summarize(rows)
    (args.out / "summary.json").write_text(json.dumps(cells, indent=2, sort_keys=True) + "\n")
    manifest = {
        "script": "research/firing-and-wiring/code/run.py",
        "script_sha256": _sha(Path(__file__)),
        "raw_rows_sha256": _sha(raw_path),
        "seeds": seeds,
        "noise_seed": "3000 + seed",
        "topology_seed": 41,
        "physics": {k: asdict(v) for k, v in physics.items()},
        "rules": {k: asdict(v) for k, v in RULES.items()},
        "modes": list(MODES),
        "warm_ms": WARM_MS,
        "after_ms": AFTER_MS,
        "elapsed_s": round(time.time() - started, 1),
        "quick": args.quick,
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    command = COMMAND
    if args.quick or args.seeds != 16 or args.first_seed != 10:
        command += f" --first-seed {args.first_seed} --seeds {args.seeds}"
        command += " --quick" if args.quick else ""
    record = write_result(args.out, command, manifest)
    print(json.dumps(record["metrics"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
