"""Run the reverberation engine (#213/#217) on the proposed bench task reverberation_probe.

    python research/reverberation/code/bench_run.py \
        --out research/reverberation/results/bench_candidates

For each variant (afterglow / cut_in / stream) and each edge-band setting (gain 3.0 and
3.5, inhibition 4, C001-C003), feeds ``bench/tasks/reverberation_probe/inputs/<variant>``
into the engine in ``scripts/exploratory_reverberation.py``, writes the spikes, scores
them with the shared ``bench/tasks/reverberation_probe/score.py`` and writes a
``result.json`` (bench/FORMAT.md).  A touch event of magnitude m becomes a current of
1.2 * m on the receptor at ``location`` (the stroke of the original experiment).
Needs NumPy.  Takes a few minutes.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TASK = ROOT / "bench/tasks/reverberation_probe"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(TASK))

import exploratory_reverberation as er  # noqa: E402
import score as task_score  # noqa: E402

COMMAND = "python research/reverberation/code/bench_run.py --out {out}"
CELLS = ((3.0, 4.0), (3.5, 4.0))
VARIANTS = ("afterglow", "cut_in", "stream")
CURRENT_PER_MAGNITUDE = 1.2
BURST_GAP_MS = 50.0


def bursts(events: list[dict]) -> list[list[dict]]:
    out: list[list[dict]] = []
    for ev in sorted(events, key=lambda e: e["time_ms"]):
        if out and ev["time_ms"] - out[-1][-1]["time_ms"] <= BURST_GAP_MS:
            out[-1].append(ev)
        else:
            out.append([ev])
    return out


def run_episode(physics: er.Physics, episode: dict, events: list[dict]) -> dict:
    runner = er.Runner(physics, noise_seed=1000 + episode["seed"])
    index = {u: i for i, u in enumerate(runner.unit_ids)}
    for burst in bursts(events):
        start = float(int(burst[0]["time_ms"]))
        if start > runner.t:
            runner.run(start - runner.t)
        runner.stimulate(
            [
                (
                    e["time_ms"] - runner.t,
                    int(round(e["location"])),
                    CURRENT_PER_MAGNITUDE * e["magnitude"],
                )
                for e in burst
            ]
        )
    if episode["duration_ms"] > runner.t:
        runner.run(episode["duration_ms"] - runner.t)
    spikes = [[round(t, 3), index[u]] for t, u in runner.spike_log]
    return {"episode": episode["episode"], "n_units": er.N_UNITS, "spikes": spikes}


def _commit() -> str:
    out = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    )
    return out.stdout.strip() or "unknown"


def _rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--variants", nargs="*", default=list(VARIANTS))
    args = parser.parse_args(argv)
    started = time.time()
    table = {}
    for variant in args.variants:
        inputs = TASK / "inputs" / variant
        episodes = task_score.load_jsonl(inputs / "episodes.jsonl")
        events = task_score.load_jsonl(inputs / "events.jsonl")
        for gain, inh in CELLS:
            physics = er.Physics(exc_gain=gain, inhibition=inh)
            out = args.out / variant / f"gain{gain}_inh{inh}"
            out.mkdir(parents=True, exist_ok=True)
            spikes_path = out / "spikes.jsonl.gz"
            with gzip.open(spikes_path, "wt", encoding="utf-8") as fh:
                for ep in episodes:
                    ev = (
                        events[ep["start_line"] : ep["end_line"] + 1]
                        if ep["start_line"] is not None
                        else []
                    )
                    fh.write(json.dumps(run_episode(physics, ep, ev)) + "\n")
            metrics = task_score.score(inputs, spikes_path)
            record = {
                "schema": "sparkbrain-result/1",
                "theme": "reverberation",
                "task": "reverberation_probe",
                "agent": "claude-duet",
                "command": COMMAND,
                "commit": _commit(),
                "seeds": sorted({ep["seed"] for ep in episodes}),
                "config": {
                    "variant": variant,
                    "physics": asdict(physics),
                    "noise_seed": "1000 + seed (same as exp2 in #213)",
                    "current_per_magnitude": CURRENT_PER_MAGNITUDE,
                },
                "metrics": metrics,
                "raw": [_rel(spikes_path)],
                "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            }
            (out / "result.json").write_text(
                json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            table[f"{variant}|gain={gain}|inh={inh}"] = metrics
            print(f"{variant} gain={gain} inh={inh} ({time.time() - started:.0f}s)", flush=True)
            print(json.dumps(metrics, indent=1), flush=True)
    (args.out / "summary.json").write_text(json.dumps(table, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
