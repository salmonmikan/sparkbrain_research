"""use-dependent-forgetting, experiment 11: does the field's answer tell which way it was stroked?

    python research/use-dependent-forgetting/code/direction.py --out research/use-dependent-forgetting/results/exp11

A life is stroked 20 times, always the same way, then left without input for ten minutes. After
that, copies of the moment are stroked once in each direction (and poked in the middle), and what
the input adds to every unit's spikes in the next 100 ms is the answer. The direction of the 20
strokes is guessed from the answers by the nearer of two averages, those of the other lives of the
same wiring (both lives of a seed are left out together, since they share the noise).
Beside the recommended rule: no learning, copies with only the connections put back to where they
started, and copies of the life without learning that are handed only the learned connections.
Plan and lines: ../notes/exp11_plan_20261229.md. About two minutes on four cores. ``--check``
recalculates every number from the raw file.
"""  # noqa: E501

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from fast import FastLive  # noqa: E402
from idle_scan import TRACE_LINE  # noqa: E402
from input_use import GAIN  # noqa: E402
from life import (  # noqa: E402
    CENTER,
    EVERY_MS,
    PROBE_MS,
    ROOT,
    SETTLE_MS,
    events,
    noise_seed,
    pair_accuracy,
)
from other_fields import ARMS, LINE, OWN, SHAPES, load  # noqa: E402
from poke_count import END, choose, own  # noqa: E402
from refill import R  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402
from run import _rel  # noqa: E402

from sparkbrain.runtime import poke, stroke  # noqa: E402

FIELD = "16x8"
WAYS_TO_STROKE = ("forward", "backward")
N_STROKES, PROBES, PROBE_EVERY_MS = 20, 16, 1000
RATE_MS = 60_000  # the field's own firing: the last minute before the asking
FIRING = 0.8  # line 7: firing, as a part of the field without learning
ASKS = {
    "none": None, "forward": stroke("forward"), "backward": stroke("backward"),
    "center": poke(CENTER),
}  # fmt: skip
WAYS = ("off", R, "reset", "handed")
# read-out -> the asks whose answers are laid side by side, and whether "none" is taken off
READ = {"strokes": ((1, 2), True), "center": ((3,), True), "unasked": ((0,), False)}
DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"
Key = tuple[int, int, str]  # topology, seed, history
FIELDS = ("topology", "seed", "history")


def pack(counts: np.ndarray) -> str:
    """One digit per unit; no unit fires 36 times in 100 ms (an IndexError if one does)."""
    return "".join(DIGITS[int(c)] for c in counts)


def unpack(text: str) -> list[int]:
    return [int(c, 36) for c in text]


def answers(live: FastLive, rel: np.ndarray | None) -> list[str]:
    """Spikes of every unit in the next 100 ms of a frozen copy, one string per way of asking."""
    out = []
    for schedule in ASKS.values():
        twin = live.twin()
        if rel is not None:
            twin.set_rel(rel)
        if schedule is not None:
            twin.inject(schedule)
        twin.run(PROBE_MS)
        out.append(pack(twin.counts))
    return out


def job(key: Key) -> dict[str, Any]:
    topology, seed, history = key
    shape = SHAPES[FIELD]
    total = SETTLE_MS + N_STROKES * EVERY_MS + END + PROBES * PROBE_EVERY_MS + PROBE_MS
    row: dict[str, Any] = dict(zip(FIELDS, key, strict=True))
    lives = {}
    for arm in ("off", R):
        mech = None if ARMS[arm] is None else UsePlasticity(UseRule(**ARMS[arm]))
        physics = shape.physics(exc_gain=GAIN)
        live = FastLive(physics, noise_seed(seed), mech, total, topology, shape)
        live.run(SETTLE_MS)
        before = live.rel()
        for schedule in events(seed, history, N_STROKES, shape):
            live.inject(schedule)
            live.run(EVERY_MS)
        trace = live.run(END - EVERY_MS)  # END counts from the last stroke
        row[f"rate_{arm}"] = round(float(trace[-RATE_MS:].mean() * 1000 / live.n), 5)
        if arm == R:
            row["change"] = [round(float(c), 3) for c in live.rel() - before]
        lives[arm] = live
    row["spikes"] = {w: [] for w in WAYS}
    for _ in range(PROBES):
        off, learned = lives["off"], lives[R]
        row["spikes"]["off"].append(answers(off, None))
        row["spikes"][R].append(answers(learned, None))
        row["spikes"]["reset"].append(answers(learned, np.ones(len(learned.pick))))
        row["spikes"]["handed"].append(answers(off, learned.rel()))
        for live in lives.values():
            live.run(PROBE_EVERY_MS)
    return row


def guess(a: np.ndarray, b: np.ndarray, a_test: np.ndarray, b_test: np.ndarray) -> float:
    """How often the nearer average is the right one. ``a``/``b``: seed x feature after forward
    and backward strokes; the tests: seed x trial x feature. Ties count half, chance is 0.5."""
    right = []
    for i in range(len(a)):
        others = np.arange(len(a)) != i
        ma, mb = a[others].mean(axis=0), b[others].mean(axis=0)
        for x, sign in ((a_test[i], 1), (b_test[i], -1)):
            v = sign * (x @ (ma - mb) - (ma - mb) @ (ma + mb) / 2)
            right.append(((v > 0) + 0.5 * (v == 0)).mean())
    return float(np.mean(right))


def table(rows: list[dict[str, Any]], ts: list[int]) -> dict[str, np.ndarray]:
    """measure -> one value per wiring."""
    out: dict[str, list[float]] = {}

    def add(key: str, value: float) -> None:
        out.setdefault(key, []).append(float(value))

    for t in ts:
        mine = [
            sorted((r for r in rows if (r["topology"], r["history"]) == (t, h)),
                   key=lambda r: r["seed"])
            for h in WAYS_TO_STROKE
        ]  # fmt: skip
        change = [np.array([r["change"] for r in side]) for side in mine]
        add("wiring_guess", guess(*change, *(c[:, None] for c in change)))
        for arm in ("off", R):
            add(f"{arm}_rate_hz", np.mean([r[f"rate_{arm}"] for side in mine for r in side]))
        for w in WAYS:
            # seed x probe x ask x unit
            spikes = [
                np.array([[[unpack(s) for s in p] for p in r["spikes"][w]] for r in side], float)
                for side in mine
            ]
            for name, (asks, minus) in READ.items():
                x = [s - s[:, :, :1] if minus else s for s in spikes]
                x = [np.concatenate([s[:, :, k] for k in asks], axis=-1) for s in x]
                mean = [s.mean(axis=1) for s in x]
                add(f"{w}_{name}_all", guess(*mean, *(m[:, None] for m in mean)))
                add(f"{w}_{name}_one", guess(*mean, *x))
                add(f"{w}_{name}_pair", pair_accuracy(*mean))
            total = [s.sum(axis=-1).mean(axis=1) for s in spikes]  # seed x ask
            tilt = [s[:, 1] - s[:, 2] for s in total]  # forward answer minus backward answer
            # half of it is what the learned direction gains over the other one
            add(f"{w}_same_minus_opposite", (tilt[0].mean() - tilt[1].mean()) / 2)
            strokes = [(s[:, 1] + s[:, 2]) / 2 - s[:, 0] for s in total]
            add(f"{w}_answer", np.mean(strokes))
    return {k: np.array(v) for k, v in out.items()}


def metrics_from(rows: list[dict[str, Any]], ts: list[int]) -> dict[str, float]:
    m: dict[str, float] = {}
    idx = np.random.default_rng(8).integers(0, len(ts), (4000, len(ts)))

    def put(key: str, v: np.ndarray) -> None:
        low, high = np.quantile(v[idx].mean(axis=1), [0.025, 0.975])
        m.update({key: v.mean(), f"{key}_low": low, f"{key}_high": high,
                  f"{key}_min": v.min(), f"{key}_max": v.max()})  # fmt: skip

    at = table(rows, ts)
    at["firing_part"] = at[f"{R}_rate_hz"] / at["off_rate_hz"]
    for k, v in at.items():
        put(k, v)
        if k.endswith(("_all", "_one", "_pair", "_guess")):
            m[f"wirings_{k}"] = (v >= TRACE_LINE).sum()
    m["wirings_firing_part"] = (at["firing_part"] >= FIRING).sum()
    m[f"wirings_{R}_same_minus_opposite"] = (at[f"{R}_same_minus_opposite"] > 0).sum()
    for a, b in ((R, "off"), ("reset", "off"), ("handed", "off"), (R, "reset"), (R, "handed")):
        for k in ("strokes_all", "strokes_one", "center_all", "same_minus_opposite"):
            put(f"{a}_minus_{b}_{k}", at[f"{a}_{k}"] - at[f"{b}_{k}"])
    put(f"{R}_strokes_minus_center_all", at[f"{R}_strokes_all"] - at[f"{R}_center_all"])
    return {k: round(float(v), 4) for k, v in m.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="recalculate --out from its raw file")
    parser.add_argument("--first-wiring", type=int, default=1101)
    parser.add_argument("--first-seed", type=int, default=2400)
    parser.add_argument("--seeds", type=int, default=12)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args(argv)
    if args.check:
        want = json.loads((args.out / "result.json").read_text(encoding="utf-8"))
        got = metrics_from(load(args.out), want["config"]["topologies"])
        same = sum(got.get(k) == v for k, v in want["metrics"].items())
        print(f"{same} of {len(want['metrics'])} metrics recalculated")
        return int(got != want["metrics"])
    git = ["git", "rev-parse", "--short", "HEAD"]
    head = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    seeds, started = list(range(args.first_seed, args.first_seed + args.seeds)), time.time()
    own(FIELD, 41)  # compiles fast.c once, before the workers start
    ts, skipped = choose(FIELD, args.first_wiring)
    # drawing the noise takes long: the lives of a seed go to one worker, which keeps it
    keys = [(t, s, h) for s in seeds for t in ts for h in WAYS_TO_STROKE]
    with Pool(args.jobs) as pool:
        rows = pool.map(job, keys, chunksize=len(keys) // len(seeds))
    args.out.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(args.out / "raw_rows.jsonl.gz", "wb", mtime=0) as f:
        for r in rows:
            f.write((json.dumps(r) + "\n").encode())
    metrics = metrics_from(rows, ts)
    values = table(rows, ts)
    summary = {
        f"t{t}": {k: round(float(v[i]), 4) for k, v in values.items()} for i, t in enumerate(ts)
    }
    text = json.dumps(summary, indent=1)
    (args.out / "summary.json").write_text(text + "\n", encoding="utf-8")
    record = {
        "schema": "sparkbrain-result/1",
        "theme": "use-dependent-forgetting",
        "agent": "claude-duet",
        "command": "python research/use-dependent-forgetting/code/direction.py --out {out} "
        f"--first-wiring {args.first_wiring} --first-seed {args.first_seed} --seeds {args.seeds}",
        "commit": head or "unknown",
        "seeds": seeds,
        "config": {
            "shape": vars(SHAPES[FIELD]),
            "topologies": ts,
            "skipped": skipped,
            "own_connections_at_least": OWN,
            "strokes": N_STROKES,
            "rule": ARMS[R],
            "gain": GAIN,
            "check_ms": END,
            "rate_ms": RATE_MS,
            "asks": list(ASKS),
            "probes": PROBES,
            "probe_every_ms": PROBE_EVERY_MS,
            "probe_ms": PROBE_MS,
            "lives": 2 * len(keys),
            "noise_seed": "5000 + seed",
            "lines": {"guess": TRACE_LINE, "firing": FIRING, "wirings": LINE},
        },
        "metrics": metrics,
        "raw": [_rel(args.out / "raw_rows.jsonl.gz")],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    text = json.dumps(record, indent=2, ensure_ascii=False)
    (args.out / "result.json").write_text(text + "\n", encoding="utf-8")

    def show(k: str) -> str:
        return f"{metrics[k]:.2f} [{metrics[k + '_low']:.2f}, {metrics[k + '_high']:.2f}]"

    for k in ("wiring_guess", "firing_part"):
        print(k, show(k), f"({metrics[f'wirings_{k}']:.0f})")
    for w in WAYS:
        for name in READ:
            print(w, name, *(f"{h} {show(f'{w}_{name}_{h}')} "
                             f"({metrics[f'wirings_{w}_{name}_{h}']:.0f})"
                             for h in ("all", "one", "pair")))  # fmt: skip
        print(w, "answer", show(f"{w}_answer"), "same-opposite", show(f"{w}_same_minus_opposite"))
    for k in metrics:
        if "_minus_" in k and f"{k}_low" in metrics and not k.endswith("same_minus_opposite"):
            print("  ", k, show(k))
    print(f"{2 * len(keys)} lives in {time.time() - started:.0f} s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
