"""How much does C001's number move with the choice of 16 seeds?

Same code path as run.py for one cell (g3.0_inh4, scaled-0.1, stim), on the official seeds
10-25 and on three fresh blocks of 16 (100-147).

    python research/firing-and-wiring/code/seed_blocks.py --out research/firing-and-wiring/results/c001_seed_blocks
"""  # noqa: E501

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
from pathlib import Path

import numpy as np
import run as fw

BLOCKS = {"10_25": range(10, 26), "100_115": range(100, 116), "116_131": range(116, 132),
          "132_147": range(132, 148)}  # fmt: skip


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    rows: dict[int, dict[str, np.ndarray]] = {}
    for seed in sorted({s for b in BLOCKS.values() for s in b}):
        warm = fw.er.Runner(fw.PHYSICS[fw.MAIN_PHYS], noise_seed=3000 + seed)
        warm.run(fw.WARM_MS)
        rows[seed] = {
            h: np.array(fw.history_run(warm, h, "stim", fw.RULES["scaled-0.1"])["delta_w"])
            for h in ("forward", "backward")
        }
    metrics = {
        f"decode_delta_w_scaled01_stim_seeds_{name}": round(
            fw.pair_accuracy({s: rows[s] for s in seeds}), 4
        )
        for name, seeds in BLOCKS.items()
    }
    fresh = {s: r for s, r in rows.items() if s >= 100}
    metrics["decode_delta_w_scaled01_stim_seeds_100_147"] = round(fw.pair_accuracy(fresh), 4)
    with gzip.GzipFile(out / "raw_rows.jsonl.gz", "wb", mtime=0) as f:
        for seed, by in rows.items():
            for h, dw in by.items():
                line = {"seed": seed, "history": h, "delta_w": dw.round(6).tolist()}
                f.write((json.dumps(line) + "\n").encode())
    record = {
        "schema": "sparkbrain-result/1",
        "theme": fw.THEME,
        "agent": "claude-duet",
        "command": "python research/firing-and-wiring/code/seed_blocks.py --out {out}",
        "commit": fw._commit(),
        "seeds": sorted(rows),
        "config": {"physics": fw.MAIN_PHYS, "rule": "scaled-0.1", "mode": "stim"},
        "metrics": metrics,
        "raw": ["research/firing-and-wiring/results/c001_seed_blocks/raw_rows.jsonl.gz"],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    text = json.dumps(record, indent=2, ensure_ascii=False)
    (out / "result.json").write_text(text + "\n", encoding="utf-8")
    print(json.dumps(metrics, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
