"""use-dependent-forgetting, experiment 12: does the stroke stay readable while other inputs come?

    python research/use-dependent-forgetting/code/others.py --out research/use-dependent-forgetting/results/exp12

As experiment 11 (direction.py): 20 strokes one way, ten minutes, then frozen copies of the moment
are stroked once in each direction and the direction of the 20 strokes is guessed from the answers.
New: the ten minutes are not silent. Other inputs keep coming, every 5 s or every 0.5 s: pokes at
three places of the receptor row ("poke"), or strokes in both directions, equally often ("both").
Which one comes when depends on the seed only, so both lives of a seed get the very same ones and
they cannot tell the direction. Learning is on all the time.
Plan and lines: ../notes/exp12_plan_20261229.md. About four minutes on four cores. ``--check``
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

from direction import (  # noqa: E402
    FIELD,
    FIELDS,
    FIRING,
    N_STROKES,
    PROBE_EVERY_MS,
    PROBES,
    RATE_MS,
    WAYS_TO_STROKE,
    Key,
    guess,
    pack,
    unpack,
)
from fast import FastLive  # noqa: E402
from idle_scan import TRACE_LINE  # noqa: E402
from input_use import GAIN  # noqa: E402
from life import CENTER, EVERY_MS, PROBE_MS, ROOT, SETTLE_MS, events, noise_seed  # noqa: E402
from other_fields import ARMS, LINE, OWN, SHAPES, load  # noqa: E402
from poke_count import END, choose, own  # noqa: E402
from refill import R  # noqa: E402
from rule import UsePlasticity, UseRule  # noqa: E402
from run import _rel  # noqa: E402

from sparkbrain.runtime import poke, stroke  # noqa: E402

ASKS = (None, stroke("forward"), stroke("backward"))
KINDS = {
    "poke": [*(poke(SHAPES[FIELD].place(p)) for p in ("left", "right")), poke(CENTER)],
    "both": [stroke("forward"), stroke("backward")],
}
# life -> learning rule, kind of the other inputs, ms between them
LIVES: dict[str, tuple[str, str | None, int]] = {
    "quiet": (R, None, 0),
    "poke_5s": (R, "poke", 5000),
    "poke_05s": (R, "poke", 500),
    "both_5s": (R, "both", 5000),
    "both_05s": (R, "both", 500),
    "off_poke": ("off", "poke", 500),
    "off_both": ("off", "both", 500),
}
BESIDE = {k: f"off_{v[1]}" for k, v in LIVES.items() if v[0] == R and v[1]}


def others(kind: str, gap: int, seed: int) -> list[Any]:
    """The first comes ``gap`` after the last stroke, the asking ``gap`` after the last one."""
    n, pool = END // gap - 1, KINDS[kind]
    order = np.random.default_rng(120_000 + seed).permutation(n) % len(pool)
    return [pool[i] for i in order]


def answers(live: FastLive) -> list[str]:
    out = []
    for schedule in ASKS:
        twin = live.twin()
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
    for name, (arm, kind, gap) in LIVES.items():
        mech = None if ARMS[arm] is None else UsePlasticity(UseRule(**ARMS[arm]))
        physics = shape.physics(exc_gain=GAIN)
        live = FastLive(physics, noise_seed(seed), mech, total, topology, shape)
        live.run(SETTLE_MS)
        before = live.rel()
        for schedule in events(seed, history, N_STROKES, shape):
            live.inject(schedule)
            live.run(EVERY_MS)
        if kind is None:
            trace = live.run(END - EVERY_MS)
        else:
            parts = [live.run(gap - EVERY_MS)]
            for schedule in others(kind, gap, seed):
                live.inject(schedule)
                parts.append(live.run(gap))
            trace = np.concatenate(parts)
        if len(trace) != END - EVERY_MS:
            raise ValueError("the asking would not come at the same time in every life")
        got = {"rate_hz": round(float(trace[-RATE_MS:].mean() * 1000 / live.n), 5)}
        if arm == R:
            got["change"] = [round(float(c), 3) for c in live.rel() - before]
        got["spikes"] = []
        for _ in range(PROBES):
            got["spikes"].append(answers(live))
            live.run(PROBE_EVERY_MS)
        row[name] = got
    return row


def table(
    rows: list[dict[str, Any]], ts: list[int], lives: dict[str, Any] = LIVES
) -> dict[str, np.ndarray]:
    """measure -> one value per wiring. The first of ``lives`` got no other input."""
    out: dict[str, list[float]] = {}

    def add(key: str, value: float) -> None:
        out.setdefault(key, []).append(float(value))

    for t in ts:
        mine = [
            sorted((r for r in rows if (r["topology"], r["history"]) == (t, h)),
                   key=lambda r: r["seed"])
            for h in WAYS_TO_STROKE
        ]  # fmt: skip
        quiet: list[np.ndarray] = []
        for name, (arm, *_) in lives.items():
            # seed x probe x (nothing, forward, backward) x unit
            spikes = [
                np.array([[[unpack(s) for s in p] for p in r[name]["spikes"]] for r in side], float)
                for side in mine
            ]
            x = [s[:, :, 1:] - s[:, :, :1] for s in spikes]
            x = [s.reshape(*s.shape[:2], -1) for s in x]
            mean = [s.mean(axis=1) for s in x]
            quiet = quiet or mean
            add(f"{name}_all", guess(*mean, *(m[:, None] for m in mean)))
            add(f"{name}_one", guess(*mean, *x))
            if arm == R:
                # judged by the averages of the lives that got no other input
                add(f"{name}_by_quiet", guess(*quiet, *(m[:, None] for m in mean)))
                change = [np.array([r[name]["change"] for r in side]) for side in mine]
                add(f"{name}_wiring", guess(*change, *(c[:, None] for c in change)))
            total = [s.sum(axis=-1).mean(axis=1) for s in spikes]  # seed x ask
            tilt = [s[:, 1] - s[:, 2] for s in total]
            add(f"{name}_same_minus_opposite", (tilt[0].mean() - tilt[1].mean()) / 2)
            add(f"{name}_answer", np.mean([(s[:, 1] + s[:, 2]) / 2 - s[:, 0] for s in total]))
            # the last minute, with the other inputs still coming in
            add(f"{name}_rate_hz", np.mean([r[name]["rate_hz"] for side in mine for r in side]))
            # the copies that got nothing: spikes per 100 ms without any input
            add(f"{name}_unasked", np.mean([s[:, 0] for s in total]))
    return {k: np.array(v) for k, v in out.items()}


def metrics_from(rows: list[dict[str, Any]], ts: list[int]) -> dict[str, float]:
    m: dict[str, float] = {}
    idx = np.random.default_rng(8).integers(0, len(ts), (4000, len(ts)))

    def put(key: str, v: np.ndarray) -> None:
        low, high = np.quantile(v[idx].mean(axis=1), [0.025, 0.975])
        m.update({key: v.mean(), f"{key}_low": low, f"{key}_high": high,
                  f"{key}_min": v.min(), f"{key}_max": v.max()})  # fmt: skip

    at = table(rows, ts)
    for k, v in at.items():
        put(k, v)
        if k.endswith(("_all", "_one", "_by_quiet", "_wiring")):
            m[f"wirings_{k}"] = (v >= TRACE_LINE).sum()
        elif k.endswith("_same_minus_opposite"):
            m[f"wirings_{k}"] = (v > 0).sum()
    for name, off in BESIDE.items():
        for k in ("all", "one", "same_minus_opposite"):
            put(f"{name}_minus_off_{k}", at[f"{name}_{k}"] - at[f"{off}_{k}"])
            put(f"quiet_minus_{name}_{k}", at[f"quiet_{k}"] - at[f"{name}_{k}"])
        put(f"{name}_firing_part", at[f"{name}_rate_hz"] / at[f"{off}_rate_hz"])
        put(f"{name}_unasked_part", at[f"{name}_unasked"] / at[f"{off}_unasked"])
        m[f"wirings_{name}_firing_part"] = (
            at[f"{name}_rate_hz"] >= FIRING * at[f"{off}_rate_hz"]
        ).sum()
        tilt = "same_minus_opposite"
        m[f"{name}_tilt_left"] = at[f"{name}_{tilt}"].mean() / at[f"quiet_{tilt}"].mean()
    return {k: round(float(v), 4) for k, v in m.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="recalculate --out from its raw file")
    parser.add_argument("--first-wiring", type=int, default=1301)
    parser.add_argument("--first-seed", type=int, default=2600)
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
        "command": "python research/use-dependent-forgetting/code/others.py --out {out} "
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
            "lives_per_key": {k: list(v) for k, v in LIVES.items()},
            "others_seed": "120000 + seed",
            "probes": PROBES,
            "probe_every_ms": PROBE_EVERY_MS,
            "probe_ms": PROBE_MS,
            "lives": len(LIVES) * len(keys),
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

    for name, (arm, _, _) in LIVES.items():
        parts = ("all", "one", *(("by_quiet", "wiring") if arm == R else ()), "same_minus_opposite")
        print(name, *(f"{k} {show(f'{name}_{k}')} ({metrics[f'wirings_{name}_{k}']:.0f})"
                      for k in parts), "answer", show(f"{name}_answer"))  # fmt: skip
    for name in BESIDE:
        print(name, *(f"{k} {show(k)}" for k in metrics
                      if name in k and f"{k}_low" in metrics
                      and ("_minus_off_" in k or k.startswith("quiet_minus_")
                           or k.endswith("firing_part"))),
              f"firing ({metrics[f'wirings_{name}_firing_part']:.0f})",
              f"left {metrics[f'{name}_tilt_left']:.2f}", sep="\n   ")  # fmt: skip
    print(f"{len(LIVES) * len(keys)} lives in {time.time() - started:.0f} s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
