"""Count over the eight wirings what notes/exp1_plan_20261228.md asks for.

python research/assembly-chain/code/across.py --runs research/assembly-chain/results/exp1 --out DIR

Wiring 41 counts only when both seed blocks agree. The summaries are read, not re-run.
criterion_* is the line the user chose after the run (notes/criterion_20261228.md).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
from pathlib import Path

from field import ROOT
from run import PAIRS, STIMS, shown

MAIN, OTHERS = ("seeds300", "seeds400"), [f"topology{t}" for t in range(42, 49)]


def by_chance(x: dict) -> bool:
    """Beyond direct firing, more than chance and in order; "none" is not compared."""
    beyond = x["beyond_stim"][1] > x["beyond_cut"][2]
    return beyond and x["chain_p"] <= 0.01 and x["order_own"][1] > max(0.5, x["order_null"])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runs", type=Path, default=ROOT / "research/assembly-chain/results/exp1")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    s = {d: json.loads((a.runs / d / "summary.json").read_text()) for d in (*MAIN, *OTHERS)}
    inputs = {d: json.loads((a.runs / d / "result.json").read_text()) for d in s}
    v = {d: x["verdict"] for d, x in s.items()}
    table: dict[str, list[bool]] = {}
    for n in STIMS:
        for line in ("beyond", "chained", "ordered", "all"):
            ok = {d: bool(v[d][n][line]) for d in s}
            table[f"{line}_{n}"] = [all(ok[d] for d in MAIN), *(ok[d] for d in OTHERS)]
    for g in PAIRS:
        for name, yes in (("depends", ("weak", "clear")), ("depends_clear", ("clear",))):
            ok = {d: v[d][f"depends_{g}"] in yes for d in s}
            table[f"{name}_{g}"] = [all(ok[d] for d in MAIN), *(ok[d] for d in OTHERS)]
        ok = {d: bool(v[d][f"overlap_{g}"]) for d in s}
        table[f"overlap_{g}"] = [all(ok[d] for d in MAIN), *(ok[d] for d in OTHERS)]
    for g, pairs in PAIRS.items():
        names = sorted({n for pair in pairs for n in pair})
        ok = {d: v[d][f"depends_{g}"] != "no" and all(by_chance(s[d][n]) for n in names) for d in s}
        table[f"criterion_{g}"] = [all(ok[d] for d in MAIN), *(ok[d] for d in OTHERS)]
    metrics: dict[str, float] = {f"wirings_{k}": sum(x) for k, x in table.items()}
    cells = [table[f"all_{n}"][i] for n in STIMS for i in range(8)]
    metrics["cells_all"], metrics["cells"] = sum(cells), len(cells)
    metrics["wirings_any_stimulus"] = sum(
        any(table[f"all_{n}"][i] for n in STIMS) for i in range(8)
    )
    metrics["cells_criterion"] = sum(sum(table[f"criterion_{g}"]) for g in PAIRS)
    metrics["cells_chance"] = sum(by_chance(s[d][n]) for d in s for n in STIMS)
    metrics["runs_none_chance"] = sum(by_chance(s[d]["none"]) for d in s)
    metrics["sham_depends"] = sum(s[d]["sham"]["decode_links"][1] > 0.5 for d in s)
    for g in PAIRS:
        for kind in ("links", "links_late", "units"):
            x = [s[d][f"pair_{g}"][f"decode_{kind}"][0] for d in (MAIN[0], *OTHERS)]
            metrics[f"decode_{kind}_{g}_mean"] = round(sum(x) / 8, 4)
    sham = [s[d]["sham"][k][1] > 0 for d in s for k in ("beyond_gain", "chain_gain")]
    metrics["sham_false_yes"] = sum(sham)
    a.out.mkdir(parents=True, exist_ok=True)
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "assembly-chain",
        "agent": "claude-duet",
        "command": f"python research/assembly-chain/code/across.py --runs {shown(a.runs)} "
        f"--out {shown(a.out)}",
        "commit": commit or "unknown",
        "seeds": sorted({x for d in s for x in inputs[d]["seeds"]}),
        "config": {
            "wirings": [inputs[d]["config"]["topology"] for d in (MAIN[0], *OTHERS)],
            "table_columns": "first wiring (both seed blocks), then the others",
            "inputs": {d: inputs[d]["commit"] for d in s},
        },
        "metrics": metrics,
        "table": table,
        "raw": [f"{shown(a.runs / d)}/raw.npz" for d in s],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    for k, x in table.items():
        print(f"{k:24}", "".join("o" if y else "." for y in x), sum(x))
    print(json.dumps({k: y for k, y in metrics.items() if not k.startswith("wirings")}))


if __name__ == "__main__":
    main()
