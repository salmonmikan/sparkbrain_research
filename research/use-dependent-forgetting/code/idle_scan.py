"""use-dependent-forgetting, experiment 2: how weak should learning be while nothing comes in?

    python research/use-dependent-forgetting/code/idle_scan.py --out research/use-dependent-forgetting/results/exp2

The trace of the stimulus and the field's own firing are measured in the very same lives,
three minutes after the last input. Plan, arms and the line for "both stay":
../notes/exp2_plan_20261227.md. About fifteen minutes on four cores. ``--check`` recalculates
every number from the raw files. ``--topologies 42 43 44`` repeats a few arms on other wirings.
"""  # noqa: E501

from __future__ import annotations

import argparse
import datetime as dt
import gzip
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

from life import OTHER, PLACES, ROOT, life, pair_scores, place_edges  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402
from run import FADED, HISTORIES, _rel, boot_ci, null95  # noqa: E402

THEME = "use-dependent-forgetting"
CHECKS = (30_000, 60_000, 180_000)
END = CHECKS[-1]
STEP = 50  # weights are written down in steps of 1/50 of the start, rounded down

# name -> rule; idle = strength of learning while no input arrives, tau = speed of forgetting
ARMS: dict[str, dict[str, float] | None] = {
    "off": None,
    **{f"idle{round(100 * i):03d}": {"idle": i} for i in (0.03, 0.06, 0.1, 0.15, 0.2, 0.4, 1.0)},
    "slow2_idle003": {"idle": 0.03, "tau_ms": 10_000.0},
    "slow4_idle003": {"idle": 0.03, "tau_ms": 20_000.0},
    "slow4_idle010": {"idle": 0.1, "tau_ms": 20_000.0},
    "slow4_idle100": {"idle": 1.0, "tau_ms": 20_000.0},
}  # fmt: skip
ARMS_TOPOLOGY = ("off", "idle003", "idle010", "slow4_idle003")

# "both stay" (fixed in the plan before the run)
TRACE_LINE = 0.75
RATE_LINE = 0.8

WIRING = ("w_before", *(f"w_{ms}" for ms in CHECKS))
Key = tuple[int, str, str, int, str]  # topology, arm, kind, seed, history


def make(arm: str) -> Any:
    rule = ARMS[arm]
    return None if rule is None else UsePlasticity(UseRule(**rule))


def job(key: Key) -> tuple[Key, dict[str, Any]]:
    topology, arm, kind, seed, history = key
    n = HISTORIES[kind][2]
    r = life(seed, history, lambda: make(arm), n=n, checks=CHECKS, topology=topology)
    out: dict[str, Any] = {k: r[k] for k in ("seed", "history", "rates_hz", "peak_rate")}
    for k in WIRING:  # every number is computed from these steps
        out[k] = np.minimum(np.floor(r[k] * STEP + 1e-9), 255).astype(np.uint8)
    for k, v in r.items():
        if k.startswith(("center", "bwd", "resp")):
            out[k] = v.astype(int)
    return key, out


def summarize(runs: dict[Key, dict[str, Any]], seeds: list[int]) -> dict[str, Any]:
    cells: dict[str, Any] = {}
    for topology, arm, kind in sorted({k[:3] for k in runs}):
        rng = np.random.default_rng(1)
        ha, hb, _ = HISTORIES[kind]

        def grid(name: str, h: str, arm: str = arm) -> np.ndarray:
            return np.array([runs[topology, arm, kind, s, h][name] for s in seeds], float)  # noqa: B023

        c: dict[str, Any] = {"topology": topology, "arm": arm, "kind": kind, "n_seeds": len(seeds)}
        for ms in CHECKS:
            views = {"wiring": [grid(f"w_{ms}", h) - grid("w_before", h) for h in (ha, hb)]}
            if kind != "freq":
                views |= {v: [grid(f"{v}_{ms}", h) for h in (ha, hb)] for v in ("center", "bwd")}
            for view, (a, b) in views.items():
                s = pair_scores(a, b)
                got = {
                    "accuracy": round(float(np.nanmean(s)), 4),
                    "ci95": boot_ci(s, rng),
                    "null95": null95(a, b, rng),
                }
                if view == "wiring":  # each seed against all the others
                    got["seed_quartiles"] = np.quantile(np.nanmean(s, axis=1), (0.25, 0.5, 0.75))
                    got["seed_quartiles"] = got["seed_quartiles"].round(3).tolist()
                c[f"{view}_{ms}"] = got
            c[f"gone_{ms}"] = float(np.mean([grid(f"w_{ms}", h) < FADED * STEP for h in (ha, hb)]))
        # firing over the last two minutes, and as a part of the field that does not learn
        rate = np.vstack([grid("rates_hz", h)[:, -1] for h in (ha, hb)])
        off = np.vstack([grid("rates_hz", h, "off")[:, -1] for h in (ha, hb)])
        part = (rate / off).mean(axis=0)
        idx = rng.integers(0, len(seeds), (2000, len(seeds)))
        c["rate_hz"], c["rate_part"] = float(rate.mean()), float(rate.mean() / off.mean())
        ci = np.quantile(part[idx].mean(axis=1), [0.025, 0.975])
        c["rate_part_ci95"] = ci.round(4).tolist()
        c["rate_part_min"], c["rate_part_max"] = (
            float((rate / off).min()),
            float((rate / off).max()),
        )
        c["lives_below_line"] = float((rate / off < RATE_LINE).mean())
        c["peak_rate"] = float(max(grid("peak_rate", h).max() for h in (ha, hb)))
        if kind == "freq":
            edges = {p: place_edges(p, 3.0) for p in PLACES}
            both = edges["left"] & edges["right"]
            for ms in CHECKS:
                t = np.zeros((2, len(seeds)))
                for h in (ha, hb):
                    w = grid(f"w_{ms}", h) / STEP
                    for i, p in enumerate((h, OTHER[h])):
                        t[i] += w[:, edges[p] & ~both].mean(axis=1) / 2
                gap = t[0] - t[1]
                ci = np.quantile(gap[idx].mean(axis=1), [0.025, 0.975])
                c[f"often_weight_{ms}"], c[f"rare_weight_{ms}"] = map(float, t.mean(axis=1))
                c[f"weight_gap_{ms}"] = float(gap.mean())
                c[f"weight_gap_{ms}_ci95"] = ci.round(4).tolist()
        cells[f"t{topology}|{arm}|{kind}"] = c
    return cells


def both_stay(cells: dict[str, Any], topology: int, arm: str) -> dict[str, bool]:
    got = [cells[f"t{topology}|{arm}|{kind}"] for kind in ("n1", "n20")]
    trace = [c[f"wiring_{END}"] for c in got]
    ok = {
        "trace": all(t["accuracy"] >= TRACE_LINE and t["ci95"][0] > t["null95"] for t in trace),
        "firing": all(c["rate_part"] >= RATE_LINE for c in got),
    }
    return {**ok, "both": ok["trace"] and ok["firing"]}


def metrics_from(cells: dict[str, Any]) -> dict[str, float]:
    """<what>_<arm>_<kind>[_<check>]; "_t42" and so on for another topology."""
    m: dict[str, float] = {}
    for c in cells.values():
        tag, sfx = f"{c['arm']}_{c['kind']}", "" if c["topology"] == 41 else f"_t{c['topology']}"
        for ms in CHECKS:
            for view in ("wiring", "center", "bwd"):
                if f"{view}_{ms}" in c:
                    m[f"decode_{view}_{tag}_{ms}{sfx}"] = c[f"{view}_{ms}"]["accuracy"]
            for k in ("gone", "often_weight", "rare_weight", "weight_gap"):
                if f"{k}_{ms}" in c:
                    m[f"{k}_{tag}_{ms}{sfx}"] = c[f"{k}_{ms}"]
        for k in ("rate_hz", "rate_part", "rate_part_min", "lives_below_line", "peak_rate"):
            m[f"{k}_{tag}{sfx}"] = c[k]
        if f"t{c['topology']}|{c['arm']}|n1" in cells:
            m[f"both_{c['arm']}{sfx}"] = float(both_stay(cells, c["topology"], c["arm"])["both"])
    return {k: round(float(v), 4) for k, v in sorted(m.items()) if math.isfinite(v)}


def write_raw(
    out: Path, runs: dict[Key, dict[str, Any]], names: tuple[str, ...] = WIRING
) -> list[Path]:
    """One line per life, and the wiring in an npz (each check as the change in steps since
    the one before, uint8, wrapping; ``load_raw`` undoes it)."""
    order = sorted(runs)
    with gzip.GzipFile(out / "raw_rows.jsonl.gz", "wb", mtime=0) as f:
        for key in order:
            row: dict[str, Any] = dict(zip(("topology", "arm", "kind"), key, strict=False))
            for k, v in runs[key].items():
                if k not in names:
                    row[k] = v.tolist() if isinstance(v, np.ndarray) else v
            f.write((json.dumps(row) + "\n").encode())
    packed, last = {}, np.uint8(0)
    for k in names:
        # topologies differ in the number of connections: laid end to end
        steps = np.concatenate([runs[key][k] for key in order])
        packed[k], last = steps - last, steps
    packed["length"] = np.array([len(runs[key]["w_before"]) for key in order])
    np.savez_compressed(out / "raw_wiring.npz", **packed)
    return [out / "raw_rows.jsonl.gz", out / "raw_wiring.npz"]


def load_raw(out: Path, names: tuple[str, ...] = WIRING) -> dict[Key, dict[str, Any]]:
    z = np.load(out / "raw_wiring.npz")
    cuts = np.cumsum(z["length"])[:-1]
    wiring, steps = {}, np.uint8(0)
    for k in names:
        steps = steps + z[k]
        wiring[k] = np.split(steps, cuts)
    runs = {}
    with gzip.open(out / "raw_rows.jsonl.gz", "rt") as f:
        for i, line in enumerate(f):
            r = json.loads(line)
            key = (r["topology"], r["arm"], r["kind"], r["seed"], r["history"])
            runs[key] = r | {k: v[i] for k, v in wiring.items()}
    return runs


def check(out: Path) -> int:
    want = json.loads((out / "result.json").read_text(encoding="utf-8"))
    got = metrics_from(summarize(load_raw(out), want["seeds"]))
    off = {k: (v, got.get(k)) for k, v in want["metrics"].items() if got.get(k) != v}
    for k, pair in off.items():
        print(k, *pair)
    print(f"{len(want['metrics']) - len(off)} of {len(want['metrics'])} metrics recalculated")
    return int(bool(off) or got.keys() != want["metrics"].keys())


def table(cells: dict[str, Any]) -> None:
    print("topology arm kind | trace wiring 30 60 180 s [95%] null | bwd center 180 s |"
          " Hz part [min] below | gone | often rare")  # fmt: skip
    for c in cells.values():
        w = [c[f"wiring_{ms}"] for ms in CHECKS]
        seen = [c[f"{v}_{END}"]["accuracy"] if f"{v}_{END}" in c else math.nan
                for v in ("bwd", "center")]  # fmt: skip
        ends = [c.get(f"{k}_{END}", math.nan) for k in ("often_weight", "rare_weight")]
        verdict = both_stay(cells, c["topology"], c["arm"])
        print(
            f"{c['topology']} {c['arm']:14s}{c['kind']:5s}|", *(f"{x['accuracy']:.2f}" for x in w),
            w[-1]["ci95"], w[-1]["null95"], "|", *(f"{x:.2f}" for x in seen),
            f"| {c['rate_hz']:.2f} {c['rate_part']:.2f} [{c['rate_part_min']:.2f}]",
            f"{c['lives_below_line']:.2f} | {c[f'gone_{END}']:.2f} |",
            *(f"{x:.2f}" for x in ends), "BOTH" if verdict["both"] else "",
        )  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="recalculate --out from its raw files")
    parser.add_argument("--first-seed", type=int, default=300)
    parser.add_argument("--seeds", type=int, default=48)
    parser.add_argument("--topologies", type=int, nargs="+", help="a few arms on other wirings")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args(argv)
    if args.check:
        return check(args.out)
    args.out.mkdir(parents=True, exist_ok=True)
    seeds = list(range(args.first_seed, args.first_seed + args.seeds))
    arms = ARMS_TOPOLOGY if args.topologies else tuple(ARMS)
    kinds = ("n1", "n20") if args.topologies else tuple(HISTORIES)
    # lives of one seed stay together: they share the drawn noise
    keys = [(t, a, k, s, h) for s in seeds for t in args.topologies or (41,) for a in arms
            for k in kinds for h in HISTORIES[k][:2]]  # fmt: skip
    place_edges("left", 3.0)  # compiles fast.c once, before the workers start
    started = time.time()
    with Pool(args.jobs) as pool:
        runs = dict(pool.imap_unordered(job, keys, chunksize=len(keys) // len(seeds)))
    cells = summarize(runs, seeds)
    raw = write_raw(args.out, runs)
    (args.out / "summary.json").write_text(json.dumps(cells, indent=1) + "\n", encoding="utf-8")
    git = ["git", "rev-parse", "--short", "HEAD"]
    head = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    command = "python research/use-dependent-forgetting/code/idle_scan.py --out {out}"
    if args.topologies:
        command += " --topologies " + " ".join(map(str, args.topologies))
    command += f" --first-seed {seeds[0]} --seeds {len(seeds)}"
    record = {
        "schema": "sparkbrain-result/1",
        "theme": THEME,
        "agent": "claude-duet",
        "command": command,
        "commit": head or "unknown",
        "seeds": seeds,
        "config": {
            "arms": {a: ARMS[a] for a in arms},
            "rule_defaults": {k: None if v == math.inf else v for k, v in vars(UseRule()).items()},
            "checks_ms": list(CHECKS),
            "topologies": args.topologies or [41],
            "lives": len(keys),
            "noise_seed": "5000 + seed",
            "both_stay": {"trace": TRACE_LINE, "rate_part": RATE_LINE},
            "wiring_step": f"1/{STEP} of the starting weight, rounded down",
        },
        "metrics": metrics_from(cells),
        "raw": [_rel(p) for p in raw],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    text = json.dumps(record, indent=2, ensure_ascii=False)
    (args.out / "result.json").write_text(text + "\n", encoding="utf-8")
    table(cells)
    print(f"{len(keys)} lives in {time.time() - started:.0f} s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
