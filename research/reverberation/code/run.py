"""Run the reverberation experiment (#213, fixed in #217) and write a bench result record.

The experiment itself stays in ``scripts/exploratory_reverberation.py`` because other
scripts import it from there (AGENTS.md: do not move existing files in ``scripts/``).
This wrapper runs it into ``--out`` and adds ``result.json`` in the
``sparkbrain-result/1`` form (bench/FORMAT.md) with the metrics that the claims in
``research/reverberation/claims.toml`` point at.

    python research/reverberation/code/run.py --out research/reverberation/results/main

Needs NumPy (``pip install -e ".[dev,learned]"``). The full run takes about 19 minutes.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
THEME = "reverberation"
COMMAND = "python research/reverberation/code/run.py --out {out}"

# Cells named in the claims. The edge band is where a stroke keeps the field firing after
# the input ends without runaway (#213): excitatory gain 3.0-3.5 with inhibition 4.
EDGE_CELLS = ("gain=3.0|inh=4.0", "gain=3.5|inh=4.0")
RUNAWAY = ("runaway", "runaway_spontaneous")


def metrics_from_summary(summary: dict[str, Any]) -> dict[str, float]:
    exp2 = summary["exp2"]
    abl = summary["exp2_ablation"]
    exp3 = summary["exp3"]
    edge_runs = sum(sum(exp2[c]["outcomes"].values()) for c in EDGE_CELLS)
    edge_runaway = sum(exp2[c]["outcomes"].get(k, 0) for c in EDGE_CELLS for k in RUNAWAY)
    edge_reverb = sum(exp2[c]["outcomes"].get("reverberated", 0) for c in EDGE_CELLS)
    decode = [cell["cross_seed"]["pair_accuracy"] for cell in exp3.values()]
    return {
        "lifetime_ms_g30_inh4": float(exp2["gain=3.0|inh=4.0"]["lifetime_ms_median"]),
        "lifetime_ms_g35_inh4": float(exp2["gain=3.5|inh=4.0"]["lifetime_ms_median"]),
        "edge_reverberated_fraction": edge_reverb / edge_runs,
        "edge_runaway_runs": float(edge_runaway),
        "lifetime_ms_g30_inh4_no_noise": float(
            abl["gain=3.0|inh=4.0|no_noise"]["lifetime_ms_median"]
        ),
        "extra_outside_units_g35_inh4": float(exp3["gain=3.5|inh=4.0"]["extra_outside_units"]),
        "history_decode_pair_accuracy_mean": sum(decode) / len(decode),
    }


def _commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
        )
        return out.stdout.strip() or "unknown"
    except OSError:
        return "unknown"


def write_result(out: Path, command: str) -> dict[str, Any]:
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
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
        "config": {
            "gains": manifest["gains"],
            "inhibitions": manifest["inhibitions"],
            "warm_ms": manifest["warm_ms"],
            "after_ms": manifest["after_ms"],
            "physics_defaults": manifest["physics_defaults"],
        },
        "metrics": metrics_from_summary(summary),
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
    parser.add_argument("--seeds", type=int, default=4)
    args = parser.parse_args(argv)
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "scripts"))
    import exploratory_reverberation as er

    er.main(["--out", str(args.out), "--seeds", str(args.seeds)])
    command = COMMAND if args.seeds == 4 else f"{COMMAND} --seeds {args.seeds}"
    record = write_result(args.out, command)
    print(json.dumps(record["metrics"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
