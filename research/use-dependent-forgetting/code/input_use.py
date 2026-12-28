"""use-dependent-forgetting, experiment 3: only use *during input* makes a connection last.

    python research/use-dependent-forgetting/code/input_use.py --out research/use-dependent-forgetting/results/exp3

Does the often poked place stay stronger than the rarely poked one, with the field's own
firing still going? And is it the field's own firing that keeps the rare place up? Plan, arms
and lines: ../notes/exp3_plan_20261228.md. About twenty minutes on four cores. ``--check``
recalculates every number from the raw files.
"""  # noqa: E501

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import idle_scan as scan  # noqa: E402
from idle_scan import CHECKS, END, HISTORIES, STEP, TRACE_LINE, Key  # noqa: E402
from life import ROOT, life, place_edges, side_edges  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402
from run import _rel  # noqa: E402

GAIN = 3.0
WIRING = ("w_before", "w_0", *(f"w_{ms}" for ms in CHECKS))
LEDGER = ("grown", "faded", "handed_back")


def _old(idle: float, tau_s: float) -> dict[str, float]:
    return {"idle": idle, "tau_ms": 1000.0 * tau_s}


def _new(idle: float, tau_s: float) -> dict[str, float]:
    return _old(idle, tau_s) | {"idle_use": 0.0}


# i = learning strength while no input arrives (percent), t = forgetting time constant (s)
ARMS: dict[str, dict[str, float] | None] = {
    "off": None,
    "old_i03_t5": _old(0.03, 5),  # the runtime's --learn use
    "old_i10_t5": _old(0.1, 5),
    "old_i03_t20": _old(0.03, 20),  # --learn use --forget 0.25
    "old_i01_t15": _old(0.01, 15),
    "old_i01_t20": _old(0.01, 20),
    "new_i03_t5": _new(0.03, 5),
    "new_i03_t15": _new(0.03, 15),
    "new_i03_t20": _new(0.03, 20),
    "new_i20_t10": _new(0.2, 10),
    "new_i01_t20": _new(0.01, 20),
    "new_i01_t30": _new(0.01, 30),
    "none_t40": _old(0.0, 40),  # no learning at all while no input arrives
}
# why does the difference go? only the left/right history, name -> (arm it starts from, change)
CAUSE: dict[str, tuple[dict[str, float], str | None]] = {
    "old_i03_t20_stop_rare": (_old(0.03, 20), "rare"),
    "old_i03_t20_stop_other": (_old(0.03, 20), "other"),
    "old_i10_t5_stop_rare": (_old(0.1, 5), "rare"),
    "old_i10_t5_stop_other": (_old(0.1, 5), "other"),
    "use_only_i03_t20": (_old(0.0, 20) | {"idle_use": 0.03}, None),  # counted, never grown
    "none_t20": (_old(0.0, 20), None),
}
PAIRS = (("new_i03_t15", "old_i01_t15"), ("new_i01_t30", "old_i01_t20"))

# fixed in the plan before the run
GAP_LINE = 0.2
RATE_LINE = 0.8


def job(key: Key) -> tuple[Key, dict[str, Any]]:
    topology, arm, kind, seed, history = key
    rule, block = CAUSE[arm] if arm in CAUSE else (ARMS[arm], None)
    r = life(
        seed, history, lambda: None if rule is None else UsePlasticity(UseRule(**rule)),
        n=HISTORIES[kind][2], gain=GAIN, checks=CHECKS, topology=topology, block=block,
    )  # fmt: skip
    out: dict[str, Any] = {k: r[k] for k in ("seed", "history", "rates_hz", "peak_rate")}
    for k in WIRING:
        out[k] = np.minimum(np.floor(r[k] * STEP + 1e-9), 255).astype(np.uint8)
    for k, v in r.items():
        if k.startswith(("center", "bwd", "resp")):
            out[k] = v.astype(int)
    if kind == "freq":  # since the last input, per connection of the often and the rare place
        sides = side_edges(history, GAIN)
        for name, row in zip(LEDGER, r["ledger"], strict=True):
            out[name] = [round(float(row[s].mean()), 5) for s in sides]
    return key, out


def gaps(runs: dict[Key, Any], arm: str, seeds: list[int], name: str) -> np.ndarray:
    """Often minus rare weight per seed, the two mirrored histories averaged."""
    rows = np.zeros((2, len(seeds)))
    for i, h in enumerate(HISTORIES["freq"][:2]):
        often, rare = side_edges(h, GAIN)
        w = np.array([runs[41, arm, "freq", s, h][name] for s in seeds], float) / STEP
        rows[i] = w[:, often].mean(axis=1) - w[:, rare].mean(axis=1)
    return rows.mean(axis=0)


def _ci(x: np.ndarray, rng: np.random.Generator) -> list[float]:
    idx = rng.integers(0, len(x), (2000, len(x)))
    return np.quantile(x[idx].mean(axis=1), [0.025, 0.975]).round(4).tolist()


def summarize(runs: dict[Key, dict[str, Any]], seeds: list[int]) -> dict[str, Any]:
    cells = scan.summarize(runs, seeds)
    for c in cells.values():
        if c["kind"] != "freq":
            continue
        rng, arm = np.random.default_rng(3), c["arm"]
        for when in ("before", "0"):
            g = gaps(runs, arm, seeds, f"w_{when}")
            c[f"weight_gap_{when}"], c[f"weight_gap_{when}_ci95"] = float(g.mean()), _ci(g, rng)
        for name in LEDGER:
            v = [runs[41, arm, "freq", s, h][name] for s in seeds for h in HISTORIES["freq"][:2]]
            c[f"{name}_often"], c[f"{name}_rare"] = map(float, np.mean(v, axis=0))
    return cells


def verdict(cells: dict[str, Any], arm: str) -> dict[str, bool]:
    freq, many = cells[f"t41|{arm}|freq"], cells[f"t41|{arm}|n20"]
    trace = many[f"wiring_{END}"]
    ok = {
        "gap": freq[f"weight_gap_{END}"] >= GAP_LINE and freq[f"weight_gap_{END}_ci95"][0] > 0,
        "firing": freq["rate_part"] >= RATE_LINE,
        "trace": trace["accuracy"] >= TRACE_LINE and trace["ci95"][0] > trace["null95"],
    }
    return {**ok, "all": all(ok.values())}


def compare(runs: dict[Key, Any], seeds: list[int]) -> dict[str, Any]:
    """Seed by seed: new rule minus old rule at about the same firing; blocked minus not."""
    rng, out = np.random.default_rng(4), {}

    def rate(arm: str) -> np.ndarray:
        r = [[runs[41, a, "freq", s, h]["rates_hz"][-1] for s in seeds]
             for a in (arm, "off") for h in HISTORIES["freq"][:2]]  # fmt: skip
        return (np.array(r[:2]) / np.array(r[2:])).mean(axis=0)

    pairs = [*PAIRS, *((a, a.split("_stop_")[0]) for a in CAUSE if "_stop_" in a),
             ("use_only_i03_t20", "none_t20")]  # fmt: skip
    for a, b in pairs:
        gap = gaps(runs, a, seeds, f"w_{END}") - gaps(runs, b, seeds, f"w_{END}")
        fire = rate(a) - rate(b)
        out[f"{a}|{b}"] = {
            "gap": round(float(gap.mean()), 4), "gap_ci95": _ci(gap, rng),
            "rate_part": round(float(fire.mean()), 4), "rate_part_ci95": _ci(fire, rng),
        }  # fmt: skip
    return out


def metrics_from(cells: dict[str, Any], pairs: dict[str, Any]) -> dict[str, float]:
    m = scan.metrics_from(cells)
    for c in cells.values():
        if c["kind"] == "freq":
            for k in ("weight_gap_before", "weight_gap_0"):
                m[f"weight_gap_{c['arm']}_freq_{k.rsplit('_', 1)[1]}"] = c[k]
            for k in LEDGER:
                m[f"{k}_often_{c['arm']}"], m[f"{k}_rare_{c['arm']}"] = (
                    c[f"{k}_often"], c[f"{k}_rare"])  # fmt: skip
        if c["kind"] == "n20" and c["arm"] != "off":
            m[f"gap_stays_{c['arm']}"] = float(verdict(cells, c["arm"])["all"])
    for k, v in pairs.items():
        a, b = k.split("|")
        m[f"diff_gap_{a}_minus_{b}"], m[f"diff_rate_{a}_minus_{b}"] = v["gap"], v["rate_part"]
    return {k: round(float(v), 4) for k, v in sorted(m.items()) if math.isfinite(v)}


def check(out: Path) -> int:
    want = json.loads((out / "result.json").read_text(encoding="utf-8"))
    runs, seeds = scan.load_raw(out, WIRING), want["seeds"]
    got = metrics_from(summarize(runs, seeds), compare(runs, seeds))
    bad = {k: (v, got.get(k)) for k, v in want["metrics"].items() if got.get(k) != v}
    for k, pair in bad.items():
        print(k, *pair)
    print(f"{len(want['metrics']) - len(bad)} of {len(want['metrics'])} metrics recalculated")
    return int(bool(bad) or got.keys() != want["metrics"].keys())


def table(cells: dict[str, Any], pairs: dict[str, Any]) -> None:
    print(
        "arm | gap 0 s, 30 s, 3 min [95%] | often rare | firing freq n1 n20 | trace n1 n20 | gone"
    )  # noqa: E501
    for arm in (*ARMS, *CAUSE):
        f = cells[f"t41|{arm}|freq"]
        rest = [cells.get(f"t41|{arm}|{k}") for k in ("n1", "n20")]
        print(
            f"{arm:23s}| {f['weight_gap_0']:.2f} {f['weight_gap_30000']:.2f}",
            f"{f[f'weight_gap_{END}']:.2f}", f[f"weight_gap_{END}_ci95"],
            f"| {f[f'often_weight_{END}']:.2f} {f[f'rare_weight_{END}']:.2f} |",
            f"{f['rate_part']:.2f}", *(f"{c['rate_part']:.2f}" for c in rest if c), "|",
            *(f"{c[f'wiring_{END}']['accuracy']:.2f}" for c in rest if c),
            f"| {f[f'gone_{END}']:.2f} | often/rare",
            *(f"{k} {f[f'{k}_often']:.2f}/{f[f'{k}_rare']:.2f}" for k in LEDGER),
            "ALL" if arm in ARMS and arm != "off" and verdict(cells, arm)["all"] else "",
        )  # fmt: skip
    for k, v in pairs.items():
        print(k, v)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="recalculate --out from its raw files")
    parser.add_argument("--first-seed", type=int, default=500)
    parser.add_argument("--seeds", type=int, default=48)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args(argv)
    if args.check:
        return check(args.out)
    args.out.mkdir(parents=True, exist_ok=True)
    seeds = list(range(args.first_seed, args.first_seed + args.seeds))
    plan = [(a, k) for a in ARMS for k in HISTORIES] + [(a, "freq") for a in CAUSE]
    keys = [(41, a, k, s, h) for s in seeds for a, k in plan for h in HISTORIES[k][:2]]
    place_edges("left", GAIN)  # compiles fast.c once, before the workers start
    git = ["git", "rev-parse", "--short", "HEAD"]
    head = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    started = time.time()
    with Pool(args.jobs) as pool:
        runs = dict(pool.imap_unordered(job, keys, chunksize=len(keys) // len(seeds)))
    cells, pairs = summarize(runs, seeds), compare(runs, seeds)
    raw = scan.write_raw(args.out, runs, WIRING)
    text = json.dumps({"cells": cells, "pairs": pairs}, indent=1)
    (args.out / "summary.json").write_text(text + "\n", encoding="utf-8")
    command = "python research/use-dependent-forgetting/code/input_use.py --out {out}"
    record = {
        "schema": "sparkbrain-result/1",
        "theme": scan.THEME,
        "agent": "claude-duet",
        "command": f"{command} --first-seed {seeds[0]} --seeds {len(seeds)}",
        "commit": head or "unknown",
        "seeds": seeds,
        "config": {
            "arms": ARMS,
            "cause_arms": {a: {"rule": r, "stop_growth_of": b} for a, (r, b) in CAUSE.items()},
            "rule_defaults": {k: None if v == math.inf else v for k, v in vars(UseRule()).items()},
            "checks_ms": list(CHECKS),
            "gain": GAIN,
            "lives": len(keys),
            "noise_seed": "5000 + seed",
            "lines": {"gap": GAP_LINE, "rate_part": RATE_LINE, "trace_n20": TRACE_LINE},
            "wiring_step": f"1/{STEP} of the starting weight, rounded down",
        },
        "metrics": metrics_from(cells, pairs),
        "raw": [_rel(p) for p in raw],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    text = json.dumps(record, indent=2, ensure_ascii=False)
    (args.out / "result.json").write_text(text + "\n", encoding="utf-8")
    table(cells, pairs)
    print(f"{len(keys)} lives in {time.time() - started:.0f} s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
