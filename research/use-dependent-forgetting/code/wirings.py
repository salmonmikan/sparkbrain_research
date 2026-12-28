"""use-dependent-forgetting, experiment 4: the same questions on wirings not used before.

    python research/use-dependent-forgetting/code/wirings.py --out research/use-dependent-forgetting/results/exp4

Every earlier number about the input-use rule comes from one wiring (topology seed 41). Here
eight others: does the often/rare difference stay for ten minutes, does the field keep firing,
and does the wiring still tell the stroke direction after three? A wiring is the unit: its
lives are averaged first and the intervals are over wirings. Plan and lines:
../notes/exp4_plan_20261228.md. About fifteen minutes on four cores. ``--check`` recalculates
every number from the raw files.
"""  # noqa: E501

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
import sys
import time
from dataclasses import dataclass
from functools import partial
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from idle_scan import STEP, TRACE_LINE  # noqa: E402
from input_use import ARMS, GAIN, GAP_LINE, RATE_LINE  # noqa: E402
from life import ROOT, life, pair_accuracy, place_edges, side_edges  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402
from run import FADED, _rel  # noqa: E402

NEW, OLD, SAME = "new_i01_t20", "old_i01_t15", "old_i01_t20"  # SAME: only the count differs
CHECKS = (60_000, 180_000, 300_000, 600_000)
END, TRACE_AT = CHECKS[-1], 180_000
# kind -> (histories, strokes, arms, checks); "freq" is 18 pokes against 2
Kinds = dict[str, tuple[tuple[str, str], int, tuple[str, ...], tuple[int, ...]]]
KINDS: Kinds = {
    "freq": (("left", "right"), 20, ("off", OLD, SAME, NEW), CHECKS),
    "n1": (("forward", "backward"), 1, ("off", OLD, NEW), (60_000, TRACE_AT)),
    "n20": (("forward", "backward"), 20, ("off", OLD, NEW), (60_000, TRACE_AT)),
}
Key = tuple[int, str, str, int, str]  # topology, kind, arm, seed, history


@dataclass(frozen=True)
class Plan:
    """What one experiment on many wirings runs and compares (experiment 5 has its own)."""

    script: str
    arms: dict[str, dict[str, float] | None]
    kinds: Kinds
    pairs: tuple[tuple[str, str], ...]  # differences to take, first minus second
    unfading: tuple[str, ...] = ()  # arms where connections neither place uses stop fading

    def learners(self, kind: str) -> tuple[str, ...]:
        return tuple(a for a in self.kinds[kind][2] if a != "off")


PLAN = Plan("wirings.py", {a: ARMS[a] for a in ("off", OLD, SAME, NEW)}, KINDS,
            ((NEW, OLD), (NEW, SAME)))  # fmt: skip


def job(plan: Plan, key: Key) -> tuple[dict[str, Any], np.ndarray | None]:
    topology, kind, arm, seed, history = key
    rule, (_, n, _, checks) = plan.arms[arm], plan.kinds[kind]
    r = life(seed, history, lambda: None if rule is None else UsePlasticity(UseRule(**rule)),
             n=n, gain=GAIN, checks=checks, topology=topology,
             unfading="unused" if arm in plan.unfading else None)  # fmt: skip
    row = dict(zip(("topology", "kind", "arm", "seed", "history"), key, strict=True))
    row["rates_hz"] = [round(x, 5) for x in r["rates_hz"]]
    row["peak_rate"] = round(r["peak_rate"], 4)
    if kind == "freq":
        for name, side in zip(("often", "rare"), side_edges(history, GAIN, topology), strict=True):
            row[name] = [round(float(r[f"w_{ms}"][side].mean()), 5) for ms in checks]
        row["gone"] = [round(float((r[f"w_{ms}"] < FADED).mean()), 4) for ms in checks]
    if kind == "freq" or arm == "off":
        return row, None
    w = np.minimum(np.floor(r[f"w_{TRACE_AT}"] * STEP + 1e-9), 255).astype(np.uint8)
    return row, w


def per_wiring(
    rows: list[dict[str, Any]], wiring: dict[str, np.ndarray], topologies: list[int], plan: Plan
) -> dict[str, np.ndarray]:
    """name -> one value per wiring, in the order of ``topologies``."""
    seeds = sorted({r["seed"] for r in rows})
    at = {(r["topology"], r["kind"], r["arm"], r["seed"], r["history"]): r for r in rows}
    out: dict[str, np.ndarray] = {}

    def grid(kind: str, arm: str, name: str) -> np.ndarray:  # wiring x life x check
        return np.array([[at[t, kind, arm, s, h][name] for s in seeds for h in plan.kinds[kind][0]]
                         for t in topologies])  # fmt: skip

    for kind, (histories, _, arms, checks) in plan.kinds.items():
        off = grid(kind, "off", "rates_hz")
        for arm in arms:
            part = (grid(kind, arm, "rates_hz") / off).mean(axis=1)
            for i, ms in enumerate(checks):
                out[f"rate_part_{arm}_{kind}_{ms}"] = part[:, i]
            out[f"peak_rate_{arm}_{kind}"] = grid(kind, arm, "peak_rate")[:, :].max(axis=1)
            if arm == "off":
                continue
            if kind == "freq":
                often, rare, gone = (grid(kind, arm, k) for k in ("often", "rare", "gone"))
                for i, ms in enumerate(checks):
                    out[f"often_weight_{arm}_{ms}"] = often[..., i].mean(axis=1)
                    out[f"rare_weight_{arm}_{ms}"] = rare[..., i].mean(axis=1)
                    out[f"weight_gap_{arm}_{ms}"] = (often - rare)[..., i].mean(axis=1)
                    out[f"gone_{arm}_{ms}"] = gone[..., i].mean(axis=1)
            else:
                a, b = histories
                out[f"trace_{arm}_{kind}"] = np.array([
                    pair_accuracy(*(wiring[f"t{t}_{kind}_{arm}_{h}"].astype(float) for h in (a, b)))
                    for t in topologies])  # fmt: skip
    for ms in CHECKS:
        for new, other in plan.pairs:
            for k in ("weight_gap_{}_{}", "rate_part_{}_freq_{}"):
                name = f"diff_{k.split('_')[0]}_{new}_minus_{other}_{ms}"
                out[name] = out[k.format(new, ms)] - out[k.format(other, ms)]
    return out


def metrics_from(
    values: dict[str, np.ndarray], topologies: list[int], plan: Plan
) -> dict[str, float]:
    """Mean over wirings with its 95% interval, the worst and best wiring, and the lines."""
    idx = np.random.default_rng(6).integers(0, len(topologies), (4000, len(topologies)))
    m: dict[str, float] = {}
    for name, v in values.items():
        low, high = np.quantile(v[idx].mean(axis=1), [0.025, 0.975])
        m[name], m[f"{name}_low"], m[f"{name}_high"] = map(float, (v.mean(), low, high))
        m[f"{name}_min"], m[f"{name}_max"] = float(v.min()), float(v.max())
        if name.startswith("diff_"):
            m[f"{name}_wirings_above_0"] = float((v > 0).sum())
    for arm in plan.learners("freq"):
        gap, rate = values[f"weight_gap_{arm}_{END}"], values[f"rate_part_{arm}_freq_{END}"]
        m[f"wirings_gap_{arm}"] = float((gap >= GAP_LINE).sum())
        m[f"wirings_rate_{arm}"] = float((rate >= RATE_LINE).sum())
        m[f"wirings_both_{arm}"] = float(((gap >= GAP_LINE) & (rate >= RATE_LINE)).sum())
        m[f"wirings_widening_{arm}"] = float((gap > values[f"weight_gap_{arm}_180000"]).sum())
    for arm in plan.learners("n20"):
        m[f"wirings_trace_{arm}"] = float((values[f"trace_{arm}_n20"] >= TRACE_LINE).sum())
    return {k: round(v, 4) for k, v in sorted(m.items())}


def load(out: Path) -> tuple[list[dict[str, Any]], dict[str, np.ndarray]]:
    with gzip.open(out / "raw_rows.jsonl.gz", "rt") as f:
        rows = [json.loads(line) for line in f]
    with np.load(out / "raw_wiring.npz") as z:
        return rows, dict(z)


def table(values: dict[str, np.ndarray], topologies: list[int]) -> dict[str, Any]:
    """Per wiring, with how many connections each side has to itself."""
    out: dict[str, Any] = {}
    for i, t in enumerate(topologies):
        row = {k: round(float(v[i]), 4) for k, v in values.items()}
        row |= {f"edges_only_{p}": int(side_edges(p, GAIN, t)[0].sum()) for p in ("left", "right")}
        out[f"t{t}"] = row
    return out


def main(argv: list[str] | None = None, plan: Plan = PLAN, about: str | None = __doc__) -> int:
    parser = argparse.ArgumentParser(description=about)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="recalculate --out from its raw files")
    parser.add_argument("--topologies", type=int, nargs="+", default=list(range(51, 59)))
    parser.add_argument("--first-seed", type=int, default=1000)
    parser.add_argument("--seeds", type=int, default=12)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--redo", help="run one arm again and keep the other rows of --out")
    args = parser.parse_args(argv)
    if args.check:
        want = json.loads((args.out / "result.json").read_text(encoding="utf-8"))
        ts = want["config"]["topologies"]
        got = metrics_from(per_wiring(*load(args.out), ts, plan), ts, plan)
        same = sum(got.get(k) == v for k, v in want["metrics"].items())
        print(f"{same} of {len(want['metrics'])} metrics recalculated")
        return int(got != want["metrics"])
    ts, seeds = args.topologies, list(range(args.first_seed, args.first_seed + args.seeds))
    keys = [(t, k, a, s, h) for t in ts for s in seeds for k, (hs, _, arms, _) in plan.kinds.items()
            for a in arms for h in hs]  # fmt: skip
    place_edges("left", GAIN)  # compiles fast.c once, before the workers start
    git = ["git", "rev-parse", "--short", "HEAD"]
    head = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    started, lives, redone = time.time(), len(keys), None
    kept: dict[Key, tuple[dict[str, Any], np.ndarray | None]] = {}
    if args.redo:
        old = json.loads((args.out / "result.json").read_text(encoding="utf-8"))
        if (old["config"]["topologies"], old["seeds"]) != (ts, seeds):
            parser.error("--redo needs the wirings and seeds of --out")
        redone, head = {"arm": args.redo, "commit": head}, old["commit"]
        old_rows, old_wiring = load(args.out)
        for r in old_rows:
            t, k, a, s, h = key = tuple(
                r[n] for n in ("topology", "kind", "arm", "seed", "history")
            )
            w = old_wiring.get(f"t{t}_{k}_{a}_{h}")
            kept[key] = (r, None if w is None else w[seeds.index(s)])
    todo = [k for k in keys if not args.redo or k[2] == args.redo]
    with Pool(args.jobs) as pool:
        new = pool.map(partial(job, plan), todo, chunksize=max(1, lives // len(ts) // len(seeds)))
    kept.update(zip(todo, new, strict=True))
    done = [kept[k] for k in keys]
    rows, stacks = [r for r, _ in done], {}
    for (t, k, a, _, h), (_, w) in zip(keys, done, strict=True):
        if w is not None:
            stacks.setdefault(f"t{t}_{k}_{a}_{h}", []).append(w)  # seeds in order
    wiring = {k: np.array(v) for k, v in stacks.items()}
    args.out.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(args.out / "raw_rows.jsonl.gz", "wb", mtime=0) as f:
        for r in rows:
            f.write((json.dumps(r) + "\n").encode())
    np.savez_compressed(args.out / "raw_wiring.npz", **wiring)
    values = per_wiring(rows, wiring, ts, plan)
    metrics, by_wiring = metrics_from(values, ts, plan), table(values, ts)
    text = json.dumps(by_wiring, indent=1)
    (args.out / "summary.json").write_text(text + "\n", encoding="utf-8")
    command = f"python research/use-dependent-forgetting/code/{plan.script} --out {{out}}"
    record = {
        "schema": "sparkbrain-result/1",
        "theme": "use-dependent-forgetting",
        "agent": "claude-duet",
        "command": f"{command} --topologies {' '.join(map(str, ts))} "
        f"--first-seed {args.first_seed} --seeds {args.seeds}",
        "commit": head or "unknown",
        "seeds": seeds,
        "config": {
            "topologies": ts,
            "arms": plan.arms,
            "unfading": list(plan.unfading),
            "gain": GAIN,
            "checks_ms": list(CHECKS),
            "trace_at_ms": TRACE_AT,
            "lives": lives,
            **({"redone": redone} if redone else {}),
            "noise_seed": "5000 + seed",
            "lines": {"gap": GAP_LINE, "rate_part": RATE_LINE, "trace_n20": TRACE_LINE},
        },
        "metrics": metrics,
        "raw": [_rel(args.out / n) for n in ("raw_rows.jsonl.gz", "raw_wiring.npz")],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    text = json.dumps(record, indent=2, ensure_ascii=False)
    (args.out / "result.json").write_text(text + "\n", encoding="utf-8")
    for t, row in by_wiring.items():
        print(t, row["edges_only_left"], row["edges_only_right"], *(
            f"| {a}: gap {row[f'weight_gap_{a}_180000']:.2f} {row[f'weight_gap_{a}_{END}']:.2f}"
            f" rate {row[f'rate_part_{a}_freq_{END}']:.2f}" for a in plan.learners("freq")),
            *(f"| {a}: n1 rate {row[f'rate_part_{a}_n1_{TRACE_AT}']:.2f}"
              f" n20 trace {row[f'trace_{a}_n20']:.2f}" for a in plan.learners("n20")))  # fmt: skip
    for k, v in metrics.items():
        if k.startswith("wirings_"):
            print(k, v)
    print(f"{len(todo)} of {lives} lives in {time.time() - started:.0f} s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
