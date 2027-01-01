"""Judge the lines of notes/rules_plan_20270101.md from the rows of ``rules.py``.

    python research/reverberation/code/rules_judge.py --rows DIR --out DIR

Every number is per wiring first (over its noise seeds) and then over the wirings.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

GAIN = 3.0  # the runtime's own value; the other gains are for reference only
WARMS = (3000, 30000)
MOST = 0.75  # "most wirings"
ROWS = "research/reverberation/results/rules/main"
COMMAND = f"python research/reverberation/code/rules_judge.py --rows {ROWS} --out {{out}}"
RUNAWAY = ("runaway", "runaway_spontaneous")


def boot(x: np.ndarray, seed: int = 7) -> list[float]:
    x = x[np.isfinite(x)]
    rng = np.random.default_rng(seed)
    means = x[rng.integers(0, len(x), (4000, len(x)))].mean(1)
    return [float(x.mean()), *map(float, np.quantile(means, [0.025, 0.975]))]


def per_wiring(rows: list[dict[str, Any]]) -> dict[str, np.ndarray]:
    """One value per wiring and measure, in the order of the wiring numbers."""
    by: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by[r["wiring"]].append(r)
    groups = [by[w] for w in sorted(by)]

    def each(fn: Any) -> np.ndarray:
        return np.array([fn(g) for g in groups], dtype=float)

    def mean(key: str) -> Any:
        return lambda g: np.mean([r[key] for r in g])

    def known(key: str) -> Any:  # a life that fired too little to say is left out
        def fn(g: list[dict[str, Any]]) -> float:
            x = [r[key] for r in g if np.isfinite(r[key])]
            return float(np.mean(x)) if x else float("nan")

        return fn

    return {
        "ran_away": each(lambda g: np.mean([r["outcome"] in RUNAWAY for r in g])),
        "deaf": each(lambda g: np.mean([r["stroke_fired"] < 16 for r in g])),
        "broken": each(
            lambda g: np.mean([r["outcome"] in RUNAWAY or r["stroke_fired"] < 16 for r in g])
        ),
        "quiet": each(lambda g: np.mean([r["ctrl_rate_hz"] < 0.5 for r in g])),
        "life": each(lambda g: np.median([r["lifetime_ms"] for r in g])),
        "whole": each(lambda g: np.mean([r["outcome"] == "kept_going" for r in g])),
        "rate": each(mean("ctrl_rate_hz")),
        "same": each(known("same")),
        "near": each(known("near")),
    }


def judge(rows: list[dict[str, Any]], gain: float, warm: int) -> dict[str, Any]:
    cells: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        if r["gain"] == gain and r["warm_ms"] == warm:
            cells[r["arm"]].append(r)
    arms = {a: per_wiring(v) for a, v in cells.items()}
    full = arms["all"]

    def diff(arm: str, key: str) -> list[float]:
        return boot(arms[arm][key] - full[key])

    def share(mask: np.ndarray) -> float:
        return float(np.mean(mask))

    told = np.isfinite(arms["no_fatigue"]["same"]) & np.isfinite(full["same"])
    stays = share((arms["no_fatigue"]["same"] > full["same"])[told])
    longer = share(arms["no_noise"]["life"] > full["life"])
    louder = share(arms["no_homeostasis"]["rate"] >= 2 * full["rate"])
    past = boot(arms["no_noise"]["life"] - arms["noise_stops"]["life"])
    d = {
        "same_no_fatigue": diff("no_fatigue", "same"),
        "near_no_fatigue": diff("no_fatigue", "near"),
        "broken_weak": diff("weak_inhibition", "broken"),
        "life_strong": diff("strong_inhibition", "life"),
        "life_no_noise": diff("no_noise", "life"),
        "life_noise_stops": diff("noise_stops", "life"),
        "life_no_noise_minus_noise_stops": past,
        "rate_no_homeostasis": diff("no_homeostasis", "rate"),
        "quiet_fast": diff("fast_homeostasis", "quiet"),
        "life_no_fatigue": diff("no_fatigue", "life"),
    }
    lines = {
        "fatigue_moves": d["same_no_fatigue"][1] > 0 and stays >= MOST and share(told) >= MOST,
        "inhibition_holds": arms["no_inhibition"]["broken"].mean() >= 0.5
        and full["broken"].mean() <= 0.05,
        "weak_runs_away": d["broken_weak"][1] > 0,
        "strong_shortens": d["life_strong"][2] < 0,
        "noise_shortens": d["life_no_noise"][1] > 0 and longer >= MOST,
        "noise_by_its_past": past[1] > 0,
        "homeostasis_calms": louder >= MOST,
        "fast_goes_quiet": d["quiet_fast"][1] > 0,
        "echo_100_200": 100 <= boot(full["life"])[0] <= 200,
    }
    return {
        "wirings": len(full["life"]),
        "arms": {
            a: {k: boot(v) for k, v in m.items() if np.isfinite(v).any()} for a, m in arms.items()
        },
        "diffs": d,
        "shares": {"stays": stays, "longer": longer, "louder": louder, "told": share(told)},
        "lines": {k: bool(v) for k, v in lines.items()},
    }


def raw_file(folder: Path) -> Path:
    plain = folder / "rows.jsonl"
    return plain if plain.exists() else folder / "rows.jsonl.gz"


def read(folder: Path) -> list[dict[str, Any]]:
    path = raw_file(folder)
    with gzip.open(path, "rt") if path.suffix == ".gz" else open(path) as fh:
        return [json.loads(line) for line in fh]


def metrics(cells: dict[str, Any]) -> dict[str, float]:
    """The numbers the claims in ``claims.toml`` quote (gain 3.0; 3 s and 30 s of settling)."""
    out: dict[str, float] = {}
    for warm, tag in zip(WARMS, ("3s", "30s"), strict=True):
        c = cells[f"gain={GAIN}|warm={warm}"]
        for name, (mean, low, high) in c["diffs"].items():
            out |= {f"{name}_{tag}": mean, f"{name}_low_{tag}": low, f"{name}_high_{tag}": high}
        for arm, key in (
            ("all", "life"),
            ("no_noise", "life"),
            ("no_noise_no_homeostasis", "life"),
            ("all", "broken"),
            ("no_inhibition", "broken"),
            ("weak_inhibition", "broken"),
            ("fast_homeostasis", "quiet"),
        ):
            out[f"{key}_{arm}_mean_{tag}"] = c["arms"][arm][key][0]
        out |= {f"share_{k}_{tag}": v for k, v in c["shares"].items()}
    return {k: round(v, 4) for k, v in out.items()}


def record(rows: list[dict[str, Any]], source: Path, cells: dict[str, Any]) -> dict[str, Any]:
    git = ["git", "-C", str(Path(__file__).parent), "rev-parse", "--short", "HEAD"]
    return {
        "schema": "sparkbrain-result/1",
        "theme": "reverberation",
        "agent": "claude-duet",
        "command": COMMAND,
        "commit": subprocess.run(git, capture_output=True, text=True).stdout.strip() or "unknown",
        "seeds": sorted({r["seed"] for r in rows}),
        "config": {
            "wirings": sorted({r["wiring"] for r in rows}),
            "gains": sorted({r["gain"] for r in rows}),
            "warm_ms": sorted({r["warm_ms"] for r in rows}),
            "arms": sorted({r["arm"] for r in rows}),
        },
        "metrics": metrics(cells),
        "raw": [str(raw_file(source))],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rows", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    rows = read(a.rows)
    out: dict[str, Any] = {}
    for gain in sorted({r["gain"] for r in rows}):
        for warm in sorted({r["warm_ms"] for r in rows}):
            out[f"gain={gain}|warm={warm}"] = judge(rows, gain, warm)
    main_cells = [out[f"gain={GAIN}|warm={w}"]["lines"] for w in WARMS]
    verdict = {k: all(c[k] for c in main_cells) for k in main_cells[0]}
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "judged.json").write_text(
        json.dumps({"lines": verdict, "cells": out}, indent=1) + "\n"
    )
    result = record(rows, a.rows, out)
    (a.out / "result.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    for w in WARMS:
        c = out[f"gain={GAIN}|warm={w}"]
        print(w, json.dumps(c["lines"]), json.dumps(c["shares"]))
        for k, v in c["diffs"].items():
            print("  ", k, [round(x, 3) for x in v])
    print("both", json.dumps(verdict))


if __name__ == "__main__":
    main()
