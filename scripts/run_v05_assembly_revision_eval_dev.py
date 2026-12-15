"""Evaluate opt-in Assembly revision (contradiction split, recency readout) on A/B/C streams.

Plan: docs/research/v05_assembly_revision_eval_plan_20261216.md.
Usage:
  python -B scripts/run_v05_assembly_revision_eval_dev.py series <out_dir> <series_index> <arm>
  python -B scripts/run_v05_assembly_revision_eval_dev.py summarize <out_root> <gate_root>
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_v05_aba_weight_gate_dev as G  # noqa: E402

W, P = G.W, G.P
from sparkbrain.v05.revision import AssemblyRevisionConfig, RevisingV05Brain  # noqa: E402

_BOTH = AssemblyRevisionConfig(
    enable_contradiction_split=True, split_after_misses=2, readout_recency_decay=0.8
)
ARMS = {
    "split": (AssemblyRevisionConfig(enable_contradiction_split=True, split_after_misses=2), "base"),
    "recency": (AssemblyRevisionConfig(readout_recency_decay=0.8), "base"),
    "split+recency": (_BOTH, "base"),
    "split+recency+cap": (_BOTH, "cap"),
    # Post-hoc (added after the pre-registered results): contradictions move to the child.
    "posthoc:split-move+recency+cap": (
        AssemblyRevisionConfig(
            enable_contradiction_split=True,
            split_after_misses=2,
            readout_recency_decay=0.8,
            split_moves_contradictions=True,
        ),
        "cap",
    ),
}
BUILT: list = []


def install(revision: AssemblyRevisionConfig) -> None:
    def build_s_model(topology: int):
        model = P.Model("S")
        model.brain = RevisingV05Brain(
            P.V05BrainConfig(
                topology_seed=topology,
                enable_action=False,
                enable_weight_learning=True,
                enable_delay_learning=True,
            ),
            assembly_config=P.AssemblyConfig(max_candidates=32),
            revision_config=revision,
        )
        BUILT.append(model)
        return model

    W.build_s_model = build_s_model


def run_series(out: Path, index: int, arm: str) -> None:
    W.ok(not out.exists(), "output exists; no clobber")
    out.mkdir(parents=True)
    cpu0 = time.process_time()
    revision, mode = ARMS[arm]
    install(revision)
    geom = G.geometry(index)
    result = G.run_arm(index, geom, mode)
    main = BUILT[-1].brain
    result["splits_main_line"] = list(main.splitter.splits)
    W.write(out / "arm.json", result)
    summary = {
        "index": index,
        "arm": arm,
        "geometry": geom,
        "metrics": result["metrics"],
        "splits": len(main.splitter.splits),
        "controller_stats": result.get("controller_stats"),
        "AA_late_not_A_set": result.get("AA_late_not_A_set"),
        "cpu_s": time.process_time() - cpu0,
    }
    W.write(out / "summary.json", summary)
    print(W.canonical({k: summary[k] for k in ("index", "arm", "splits", "cpu_s")}))


def summarize(root: Path, gate_root: Path) -> None:
    table: dict[str, dict[int, dict]] = {}
    for i in range(10):
        old = json.loads((gate_root / f"series-0{i}/summary.json").read_text(encoding="utf-8"))
        for arm in ("base", "cap", "H"):
            table.setdefault(arm, {})[i] = old["metrics"][arm]
        for arm in ARMS:
            path = root / arm / f"series-0{i}/summary.json"
            if path.exists():
                table.setdefault(arm, {})[i] = json.loads(path.read_text(encoding="utf-8"))["metrics"]
    informative = [0, 1, 2, 3, 5, 7]

    def mean(arm: str, phase: str, key: str, ids=range(10)) -> float:
        rows = [table[arm][i][phase][key] for i in ids if i in table[arm]]
        return sum(rows) / len(rows)

    base_first = sum(table["base"][i]["A_return"]["first_correct_pre_receipt"] for i in range(10))
    out = {}
    for arm, rows in table.items():
        if len(rows) < 10:
            out[arm] = {"incomplete": len(rows)}
            continue
        first = sum(rows[i]["A_return"]["first_correct_pre_receipt"] for i in range(10))
        late = [rows[i]["A_return"]["late_correct"] for i in range(10)]
        row = {
            "first_row_correct_series": first,
            "late_A_mean": sum(late) / 10,
            "late_A_min": min(late),
            "late_A_by_series": late,
            "late_A_mean_informative": mean(arm, "A_return", "late_correct", informative),
            "B_mean": mean(arm, "B", "correct"),
            "C_mean": mean(arm, "ABAC_C", "correct"),
            "B_return_mean": mean(arm, "ABAB_B_return", "correct"),
            "A1_mean": mean(arm, "A1", "correct"),
            "AA_mean": mean(arm, "AA_A64", "correct"),
            "abstain_A_return_mean": mean(arm, "A_return", "abstain"),
        }
        c1 = first >= base_first
        c2 = row["late_A_mean"] >= 15 and row["late_A_min"] >= 12
        c3 = all(
            row[k] >= mean("base", ph, "correct") - 2
            for k, ph in (("B_mean", "B"), ("C_mean", "ABAC_C"), ("B_return_mean", "ABAB_B_return"))
        )
        partial = row["late_A_mean"] >= mean("base", "A_return", "late_correct") + 4
        row["criteria"] = {"first_row": c1, "late": c2, "learning": c3}
        row["verdict"] = (
            "solved" if c1 and c2 and c3 else "partial" if partial and c1 and c3 else "not_improved"
        )
        out[arm] = row
    total_cpu = sum(
        json.loads(p.read_text(encoding="utf-8"))["cpu_s"]
        for p in root.glob("*/series-*/summary.json")
    )
    W.write(root / "aggregate.json", {"arms": out, "base_first_row": base_first, "cpu_s": total_cpu})
    print(json.dumps({"arms": out, "cpu_s": total_cpu}, ensure_ascii=False, indent=1))


def main() -> None:
    mode = sys.argv[1]
    if mode == "series":
        run_series(Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
    elif mode == "summarize":
        summarize(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
