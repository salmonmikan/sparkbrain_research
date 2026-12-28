"""idle_cost: does F3f pay off when ignitions without new evidence cost something?

Plan and decision rule: research/ignition-stability/notes/idle_cost_plan_20261228.md.
The jobs are in ``idle_task.py``. ``src/`` is not modified.

    python research/ignition-stability/code/idle_compare.py --out <dir>

About three and a half minutes on four CPUs.
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean
from typing import Any

import idle_task as t
from ws_compare import CLOCKS, ROOT, write_result

from sparkbrain import worlds
from sparkbrain.engine import SparkBrain
from sparkbrain.evaluation import runner
from sparkbrain.model import BrainConfig, EventKind, Spark, SparkKind
from sparkbrain.tasks import WORLD_FACTORIES, generate_episode
from sparkbrain.worlds import EVIDENCE_BY_STATE, EVIDENCE_WEIGHTS

MAIN_SEEDS = range(400_000, 403_000)
NOISE_SEEDS = range(500_000, 500_500)
WORLD_SEEDS = range(6000, 6100)
WORLDS = tuple(w for w in WORLD_FACTORIES if w != "multi_object_world")  # never ignites (C014)
NOISES = {"noise_low": 0.05, "noise_high": 0.30}
W_GRID = (0.0, 0.5, 1.0, 2.0, 3.0, 5.0, 10.0)  # price of a wrong final commitment
C_GRID = (0.0, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5)  # price of one action
W_REF, C_REF = 1.0, 0.1
BOOT = 2000
PAYOFFS = ("commit", "upkeep/every", "upkeep/changed")
FREE = ("arrival", "echo", "idle_input")  # no new evidence has reached any hypothesis


class Probe(SparkBrain):
    """The engine plus a note, per ignition, of what set it off. Behaviour is unchanged.

    new: an external observation delivered for the first time; competition: inhibition between
    hypotheses following one; arrival: a sensor has just fired for a new observation, but the
    evidence has not reached a hypothesis yet, so the ignition rests on older evidence only; echo:
    anything else following one (e.g. the workspace's own broadcast); idle_input: any cause during
    an input that brought no new evidence.
    """

    clock = "current"

    def __init__(self, config: BrainConfig | None = None) -> None:
        super().__init__(config, stability_clock=CLOCKS[self.clock])
        self.causes: list[str] = []
        self.delivered: set[str] = set()
        self.input_is_new = False

    def inject_stimulus(self, **kw: Any) -> None:
        eid = kw.get("evidence_id")
        self.input_is_new = bool(eid) and eid not in self.delivered and self._connected(kw)
        if eid:
            self.delivered.add(eid)
        super().inject_stimulus(**kw)

    def _connected(self, kw: dict[str, Any]) -> bool:
        return bool(self.edges_out.get(kw["target"]))

    def _maybe_ignite(self, now: float, coalitions: list) -> None:
        before = len(self.ignitions)
        super()._maybe_ignite(now, coalitions)
        if len(self.ignitions) == before:
            return
        e = self._stability_trigger
        if not self.input_is_new:
            self.causes.append("idle_input")
        elif self._stability_evidence_recorded:
            self.causes.append("new")
        elif e is not None and e.kind is EventKind.INHIBITION:
            self.causes.append("competition")
        elif e is not None and e.kind is EventKind.STIMULUS:
            self.causes.append("arrival")
        else:
            self.causes.append("echo")


def probe_for(clock: str) -> type[Probe]:
    return type(f"Probe_{clock}", (Probe,), {"clock": clock})


def build_brain(clock: str) -> Probe:
    original = runner.SparkBrain
    runner.SparkBrain = probe_for(clock)
    try:
        brain = runner._build_multi_object_brain(BrainConfig(), t.OBJECTS)
    finally:
        runner.SparkBrain = original
    brain.add_spark(
        Spark(
            id="sensory:tick",
            label="tick",
            kind=SparkKind.SENSORY,
            organ="perception:other",
            threshold=0.55,
            base_threshold=0.55,
            decay_tau=0.45,
            metadata={"post_fire_residual": 0.05},
        )
    )
    return brain


def episode(job: str, condition: str, seed: int, noise: float = 0.15) -> t.Episode:
    return t.make_episode(job, condition, seed, EVIDENCE_BY_STATE, tuple(EVIDENCE_WEIGHTS), noise)


def run_episode(ep: t.Episode, clock: str) -> tuple[list[t.Act], list[str]]:
    brain = build_brain(clock)
    for o in ep.observations:
        name = f"{o.obj}:{o.evidence}" if o.obj else o.evidence
        brain.inject_stimulus(
            target=f"sensory:{name}",
            label=o.evidence,
            time=max(brain.time, o.time),
            source=f"sensor:{name}",
            evidence_id=o.evidence_id,
            metadata={"sensor": f"sensor:{name}"},
        )
        brain.run()
    acts = [t.Act(*i.hypothesis_id.split(":")[1:], i.time) for i in brain.ignitions]
    return acts, brain.causes


def run_job(job: tuple[str, str, float, str, list[int]]) -> list[dict[str, Any]]:
    kind, condition, noise, group, seeds = job
    rows = []
    for seed in seeds:
        if kind == "world":
            for clock in ("current", "F3f"):
                made: list[Probe] = []
                base = probe_for(clock)

                class Kept(base):  # type: ignore[misc, valid-type]
                    def __init__(self, config: Any = None, _made: list = made) -> None:
                        super().__init__(config)
                        _made.append(self)

                original = runner.SparkBrain, worlds.SparkBrain
                runner.SparkBrain = worlds.SparkBrain = Kept
                try:
                    runner.run_episode(generate_episode(condition, seed=seed, steps=30))
                finally:
                    runner.SparkBrain, worlds.SparkBrain = original
                rows.append(
                    {
                        "group": group,
                        "job": kind,
                        "condition": condition,
                        "seed": seed,
                        "clock": clock,
                        "causes": dict(sorted(Counter(made[-1].causes).items())),
                    }
                )
            continue
        ep = episode(kind, condition, seed, noise)
        other = episode(kind, condition, seed + 1_000_000, noise)
        for clock in CLOCKS if group == "main" else ("current", "F3f"):
            acts, causes = run_episode(ep, clock)
            # Control: the same acts judged against the identities of another episode.
            foreign = {v.obj: v.label for v in other.visits}
            swapped = t.Episode(
                tuple(t.Visit(v.obj, foreign[v.obj], v.end) for v in ep.visits), ep.observations
            )
            rows.append(
                {
                    "group": group,
                    "job": kind,
                    "condition": condition,
                    "seed": seed,
                    "clock": clock,
                    **t.tally(kind, ep, acts),
                    "foreign_right": t.tally(kind, swapped, acts)["right"],
                    "causes": dict(sorted(Counter(causes).items())),
                }
            )
    return rows


def jobs() -> list[tuple[str, str, float, str, list[int]]]:
    def split(seeds: range, size: int = 125) -> list[list[int]]:
        return [list(seeds[i : i + size]) for i in range(0, len(seeds), size)]

    out = [(j, c, 0.15, "main", s) for j in t.JOBS for c in t.CONDITIONS for s in split(MAIN_SEEDS)]
    out += [
        (j, c, noise, name, s)
        for name, noise in NOISES.items()
        for j in t.JOBS
        for c in t.CONDITIONS
        for s in split(NOISE_SEEDS)
    ]
    return out + [("world", w, 0.0, "world", s) for w in WORLDS for s in split(WORLD_SEEDS, 25)]


# --- Counting ----------------------------------------------------------------------------------


def parts(r: dict[str, Any], payoff: str) -> tuple[float, float]:
    """(gain, amount that is priced), per unit of the episode."""
    priced = {"commit": "wrong", "upkeep/every": "every", "upkeep/changed": "changed"}[payoff]
    return r["right"] / r["units"], r[priced] / r["units"]


def compare(pairs: list[tuple[dict, dict]], payoff: str) -> dict[str, Any]:
    """F3f (or F3b) minus current. A positive ``net`` means the new clock is better."""
    counts: Counter[tuple[float, float]] = Counter()
    for new, old in pairs:
        (g1, p1), (g0, p0) = parts(new, payoff), parts(old, payoff)
        counts[(round(g1 - g0, 6), round(p1 - p0, 6))] += 1
    values = sorted(counts)
    weights = [counts[v] for v in values]
    n = len(pairs)
    rng = random.Random(0)
    boots = []
    for _ in range(BOOT):
        draw = Counter(rng.choices(range(len(values)), weights=weights, k=n))
        boots.append(
            (
                sum(values[i][0] * k for i, k in draw.items()) / n,
                sum(values[i][1] * k for i, k in draw.items()) / n,
            )
        )
    gain = sum(v[0] * k for v, k in counts.items()) / n
    priced = sum(v[1] * k for v, k in counts.items()) / n
    grid = {}
    for price in W_GRID if payoff == "commit" else C_GRID:
        nets = sorted(g - price * p for g, p in boots)
        grid[str(price)] = {
            "net": round(gain - price * priced, 6),
            "ci95": [round(nets[int(0.025 * BOOT)], 6), round(nets[int(0.975 * BOOT) - 1], 6)],
        }
    # Above this price the new clock is ahead. None: no such price (it does not save anything).
    even = None if priced >= 0 else round(max(0.0, gain / priced), 6)
    return {
        "n": n, "gain_diff": round(gain, 6), "priced_diff": round(priced, 6),
        "break_even_price": even, "by_price": grid,
    }  # fmt: skip


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    cell: dict[tuple, dict[int, dict]] = defaultdict(dict)
    for r in rows:
        cell[(r["group"], r["job"], r["condition"], r["clock"])][r["seed"]] = r

    levels: dict[str, Any] = {}
    causes: dict[str, Any] = {}
    for (group, job, condition, clock), by_seed in sorted(cell.items()):
        rs = list(by_seed.values())
        total: Counter[str] = Counter()
        for r in rs:
            total.update(r["causes"])
        n = sum(total.values())
        causes.setdefault(f"{group}/{job}/{condition}", {})[clock] = {
            "ignitions_per_episode": round(n / len(rs), 4),
            "fraction": {k: round(v / n, 6) for k, v in sorted(total.items())} if n else {},
            "evidence_free": round(sum(total[k] for k in FREE) / n, 6) if n else None,
        }
        if job == "world":
            continue
        keys = ("right", "wrong") if job == "commit" else ("right", "every", "changed")
        levels.setdefault(f"{group}/{job}/{condition}", {})[clock] = {
            k: round(mean(r[k] / r["units"] for r in rs), 6) for k in (*keys, "foreign_right")
        }

    def pairs(group: str, job: str, condition: str, clock: str) -> list[tuple[dict, dict]]:
        new, old = cell[(group, job, condition, clock)], cell[(group, job, condition, "current")]
        return [(new[s], old[s]) for s in sorted(new)]

    out: dict[str, Any] = {"levels": levels, "causes": causes, "compare": {}}
    for group in ("main", *NOISES):
        for clock in ("F3f", "F3b") if group == "main" else ("F3f",):
            out["compare"][f"{group}/{clock}"] = {
                f"{p}/{c}": compare(pairs(group, p.split("/")[0], c, clock), p)
                for p in PAYOFFS
                for c in t.CONDITIONS
            }

    main = out["compare"]["main/F3f"]

    def ref(payoff: str, condition: str) -> list[float]:
        price = W_REF if payoff == "commit" else C_REF
        return main[f"{payoff}/{condition}"]["by_price"][str(price)]["ci95"]

    def judge(ci: list[float]) -> str:
        return "win" if ci[0] > 0 else ("loss" if ci[1] < 0 else "tie")

    result = {f"{p}/{c}": judge(ref(p, c)) for p in PAYOFFS for c in t.CONDITIONS}
    free = {
        f"{j}/{c}": causes[f"main/{j}/{c}"]["current"]["fraction"].get("idle_input", 0.0)
        for j in t.JOBS
        for c in ("ambient", "resend")
    }
    foreign = [
        by[c]["foreign_right"] / (by[c]["right"] + by[c]["wrong"]) if "wrong" in by[c] else None
        for k, by in levels.items()
        if k.startswith("main/")
        for c in ("current", "F3f")
    ]
    valid = {
        "V1_added_inputs_set_off_current": all(x >= 0.05 for x in free.values()),
        "V2_foreign_commitments_at_chance": all(
            abs(x - 1 / 3) <= 0.03 for x in foreign if x is not None
        ),
    }
    everyday = [result["commit/plain"], result["upkeep/changed/plain"]]
    added = [v for k, v in result.items() if k.endswith(("ambient", "resend"))]
    if not all(valid.values()):
        verdict = "invalid_task"
    elif "win" in everyday and "loss" not in everyday:
        verdict = "supports_default"
    elif "win" in added or "win" in everyday or result["upkeep/every/plain"] == "win":
        verdict = "supports_opt_in"
    else:
        verdict = "no_support"
    out["decision"] = {**valid, "at_reference_price": result, "verdict": verdict,
                       "reference_price": {"wrong_commitment": W_REF, "action": C_REF}}  # fmt: skip
    return out


def metrics(s: dict[str, Any]) -> dict[str, float]:
    m: dict[str, float] = {}
    for key, block in s["compare"]["main/F3f"].items():
        name = "idle_f3f_" + key.replace("/", "_")
        m[f"{name}_gain_diff"] = block["gain_diff"]
        m[f"{name}_priced_diff"] = block["priced_diff"]
        price = str(W_REF if key.startswith("commit") else C_REF)
        m[f"{name}_net_at_ref"] = block["by_price"][price]["net"]
        if block["break_even_price"] is not None:
            m[f"{name}_break_even"] = block["break_even_price"]
    for key, by in s["causes"].items():
        if key.startswith(("main/", "world/")) and by["current"]["evidence_free"] is not None:
            m[f"idle_free_fraction_current_{key.replace('/', '_')}"] = by["current"][
                "evidence_free"
            ]
            m[f"idle_input_fraction_current_{key.replace('/', '_')}"] = by["current"][
                "fraction"
            ].get("idle_input", 0.0)
    return {k: round(float(v), 6) for k, v in m.items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    out = args.out if args.out.is_absolute() else ROOT / args.out
    with ProcessPoolExecutor(args.workers) as pool:
        rows = [r for part in pool.map(run_job, jobs()) for r in part]
    s = summarize(rows)
    s["status"] = "EXPLORATORY / NON_EVIDENTIARY"
    m = metrics(s)
    write_result(
        out,
        "python research/ignition-stability/code/idle_compare.py --out {out}",
        rows,
        s,
        m,
        [MAIN_SEEDS[0], MAIN_SEEDS[-1]],
        {
            "clocks": CLOCKS,
            "seed_ranges": {
                "main": [MAIN_SEEDS[0], MAIN_SEEDS[-1]],
                "noise": [NOISE_SEEDS[0], NOISE_SEEDS[-1]],
                "worlds": [WORLD_SEEDS[0], WORLD_SEEDS[-1]],
            },
            "bootstrap": {"resamples": BOOT, "rng_seed": 0},
        },
    )
    print(json.dumps(s["decision"], indent=1))
    print(json.dumps(m, indent=1))


if __name__ == "__main__":
    main()
