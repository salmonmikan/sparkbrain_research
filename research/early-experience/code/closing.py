"""early-experience, experiment 2: when does the time in which experience stays well end?

    python code/closing.py --out results/exp2        (from research/early-experience)

As in experiment 1 a field first waits, then gets the same 2 minutes in world L or R, then 4
minutes of even input. Here the wait is cut fine, 5 to 160 seconds, and is spent in four ways:
``even`` (left and right, equally often), ``mid`` (one place between them, never left or right),
``mix`` (five receptors drawn anew for every poke) and ``quiet`` (no input). ``even`` against
``mid`` tells "left and right are no longer new" from "this field has already lived".
Plan and lines: ../notes/exp2_plan_20261230.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from early import (  # noqa: E402
    ARMS,
    EVERY_MS,
    LATER,
    LEFT,
    LOOKS,
    PARTS,
    RIGHT,
    ROOT,
    SETTLE_MS,
    THEME,
    Field,
    Net,
    State,
    experiment,
    level,
    lives_differ,
    load,
    mark,
    one_field,
    save,
    shown,
)

MIDDLE = (6, 7, 8, 9)
KINDS = ("even", "mid", "mix", "quiet")
TIMES = {"even": (5, 10, 20, 40, 80, 160), "mid": (5, 10, 20, 40, 80, 160),
         "mix": (10, 40, 160), "quiet": (10, 40, 160)}  # seconds # fmt: skip
STEP = 5  # seconds in one balanced piece of a wait
LATE = (20, 40, 80, 160)  # the times over which two ways to wait are compared
LEVELLED = "mid160_level"  # mid160 with each unit's input total and threshold back to young
ARM_NAMES = ("young", *(f"{k}{t}" for k in KINDS for t in TIMES[k]), LEVELLED)


def spend(f: Field, kind: str, seed: int, start: int, stop: int) -> None:
    """The seconds ``start`` to ``stop`` of a wait: one poke per 500 ms, or none. A wait of 20
    seconds is the first part of the wait of 40."""
    for piece in range(start // STEP, stop // STEP):
        rng = np.random.default_rng([seed, 41, piece])
        for left in rng.permutation(np.arange(STEP * 1000 // EVERY_MS) % 2):
            if kind == "even":
                f.poke(LEFT if left else RIGHT)
            elif kind == "mid":
                f.poke(MIDDLE)
            elif kind == "mix":
                f.poke(rng.choice(16, len(LEFT), replace=False).tolist())
            f.run(EVERY_MS)


def waited(w: Net, seed: int, arms: tuple[str, ...]) -> dict[str, tuple[State, np.ndarray]]:
    """The fields at the start of the experience: state and use of every link."""
    f = Field(w, seed, SETTLE_MS + 1000 * max(map(max, TIMES.values())), ARMS["both"])
    f.run(SETTLE_MS)
    out = {"young": (f.state(), f.use())}
    for kind in KINDS:
        g, at = f.clone(), 0
        for t in TIMES[kind]:
            spend(g, kind, seed, at, t)
            out[f"{kind}{t}"], at = (g.state(), g.use()), t
    out[LEVELLED] = level(w, out["mid160"][0], out["young"][0]), out["mid160"][1]
    return {a: out[a] for a in arms}


def field(job: tuple[int, int, int, tuple[str, ...]]) -> Any:
    return one_field(job, waited)


# --- numbers -------------------------------------------------------------------------------


def closing(times: tuple[int, ...], left: np.ndarray) -> np.ndarray:
    """Seconds of waiting after which half of the mark of a young field is left. ``left``: draws x
    times, as a share of the young field's mark, which is 1 at 0 s. Straight lines between the
    measured times; the first time that one half is reached. Not reached: the last time."""
    x = np.array([0, *times], dtype=float)
    y = np.column_stack([np.ones(len(left)), left])
    out = np.full(len(y), x[-1])
    for i, row in enumerate(y):
        below = np.nonzero(row <= 0.5)[0]
        if len(below):
            k = below[0]
            out[i] = x[k - 1] + (row[k - 1] - 0.5) / (row[k - 1] - row[k]) * (x[k] - x[k - 1])
    return out


def ratios(marks: dict[str, np.ndarray], spread: np.ndarray) -> dict[str, np.ndarray]:
    """``marks``: per arm and look draws x wirings x parts; ``spread``: draws x wirings x parts of
    the young field. Draw 0 is the sample itself. Mean over wirings / mean over wirings."""
    unit, out = spread.mean(1)[:, 2:], {}
    size = {}
    for k, v in marks.items():
        m = v.mean(1)
        size["links", k], size["roles", k] = m[:, 1], (m[:, 2:] / unit).mean(1)
    for what in ("links", "roles"):
        for look in LOOKS:
            s = {a: size[what, f"{a}_{look}"] / size[what, f"young_{look}"] for a in ARM_NAMES}
            out |= {f"{what}_{look}_{a}": v for a, v in s.items() if a != "young"}
            for k in KINDS:
                shares = np.column_stack([s[f"{k}{t}"] for t in TIMES[k]])
                out[f"{what}_{look}_closing_{k}"] = closing(TIMES[k], shares)
            late = {k: np.mean([s[f"{k}{t}"] for t in LATE], 0) for k in ("even", "mid")}
            out |= {f"{what}_{look}_late_{k}": v for k, v in late.items()}
            out[f"{what}_{look}_late_mid_minus_even"] = late["mid"] - late["even"]
            for a, b in (("mid", "even"), ("mix", "even"), ("mid", "quiet")):
                out[f"{what}_{look}_{a}160_minus_{b}160"] = s[f"{a}160"] - s[f"{b}160"]
            out[f"{what}_{look}_closing_mid_minus_even"] = (
                out[f"{what}_{look}_closing_mid"] - out[f"{what}_{look}_closing_even"])  # fmt: skip
    return out


def numbers(raw: dict[str, Any]) -> tuple[Any, Any]:
    tops, repeats = raw["wirings"], raw["repeats"]
    idx = np.random.default_rng(6).integers(0, len(tops), (4000, len(tops)))
    idx = np.concatenate([np.arange(len(tops))[None], idx])
    spread = np.array([raw["spread"][t, "young", "end"] for t in tops])
    marks = {f"{a}_{x}": np.array([mark(raw["gram"][t, a, x], repeats) for t in tops])
             for a in ARM_NAMES for x in LOOKS}  # fmt: skip
    plain = {str(t): {k: v[i].tolist() for k, v in marks.items()} for i, t in enumerate(tops)}
    m: dict[str, float] = {}
    for k, v in ratios({k: v[idx] for k, v in marks.items()}, spread[idx]).items():
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m |= {k: float(v[0]), f"{k}_low": float(low), f"{k}_high": float(high)}
    for a in ARM_NAMES:
        v = np.mean([raw["start"][t, a] for t in tops], 0)
        m |= {
            f"start_{k}_{a}": float(x) for k, x in zip(("answer", "input", "use"), v, strict=True)
        }
    return plain, m | {f"line_{k}": float(v) for k, v in lines(m).items()}


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    out: dict[str, bool] = {}
    for tag, what in (("A", "links_later"), ("B", "roles_later")):
        low, high = (m[f"{what}_closing_even_{x}"] for x in ("low", "high"))
        out[f"{tag}1_it_ends"] = m[f"{what}_even160_high"] < 0.5
        out[f"{tag}2_the_end_can_be_told"] = high < 160 and high <= 4 * low
        out[f"{tag}3_other_input_ends_it_too"] = m[f"{what}_mid160_high"] < 0.5
        out[f"{tag}4_left_and_right_end_it_more"] = m[f"{what}_late_mid_minus_even_low"] > 0
        out[f"{tag}4b_and_sooner"] = m[f"{what}_closing_mid_minus_even_low"] > 0
        out[f"{tag}5_it_falls_from_the_start"] = m[f"{what}_even5_high"] < 1
        out[f"{tag}5b_it_holds_at_first"] = m[f"{what}_even5_low"] > 0.8
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(8101, 8125)))
    ap.add_argument("--seeds", type=int, nargs="+", default=[92_000, 92_002])
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--check", action="store_true", help="recalculate from the raw file")
    args = ap.parse_args()
    path = args.out / "raw.npz"
    if args.check:
        raw = load(path)
        _, m = numbers(raw)
        print("links, from single lives: off by at most", round(lives_differ(path, raw), 5))
        old = json.loads((args.out / "result.json").read_text())["metrics"]
        bad = [k for k in m if not np.isclose(m[k], old[k], atol=1e-6, equal_nan=True)]
        print(f"{len(m)} numbers, {len(bad)} differ", bad[:5])
        raise SystemExit(bool(bad))
    start = time.time()
    args.out.mkdir(parents=True, exist_ok=True)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                            text=True).stdout.strip()  # fmt: skip
    save(path, experiment(args.wirings, args.seeds, args.repeats, ARM_NAMES, args.workers, field))
    raw = load(path)
    values, m = numbers(raw)
    result = {
        "schema": "sparkbrain-result/1", "theme": THEME, "agent": "claude-duet",
        "command": f"python research/{THEME}/code/closing.py " + " ".join(sys.argv[1:]),
        "commit": commit, "seeds": raw["seeds"], "wirings": raw["wirings"],
        "config": {"repeats": raw["repeats"], "later_minutes": LATER, "parts": PARTS,
                   "wait_seconds": TIMES},
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": values, "raw": [shown(path), shown(path.with_name("lives.npz"))],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
