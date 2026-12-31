"""Experiment 3: why is the world's direction not written into the field?

Worlds R and L as in slow.py (same places and times, mostly rightward or mostly leftward
strokes), touches 6 or 25 ms apart. Each field lives its life under today's wiring rule or one
variant of it, in this theme's own engine only:

    today       today's rule
    win5        the rule looks back 5 ms instead of 20
    inh8        the field's general inhibition is 8 instead of 4 (less ringing)
    first30     links grow only on their target's first firing after 30 ms of silence
    anti        a link whose target fired within the window before its source weakens
    anti_first  both of the last two

Measured during the life: what the rule sees while a stroke is on (how often a link's source
fired within 20 ms before its target, rightward against leftward links) and where its growth
goes. After freezing: the strength of rightward against leftward links, and how far to the
right the firing spreads after one touch. Plan and lines: notes/exp3_plan_20270101.md.

    python research/outer-worlds/code/cause.py --out research/outer-worlds/results/exp3 \
        --seeds 17200 17232
"""

from __future__ import annotations

import argparse
import ctypes as ct
import json
import multiprocessing as mp
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import field  # noqa: E402
import pilot  # noqa: E402
import rear  # noqa: E402
import slow  # noqa: E402
from field import Field, _d, net  # noqa: E402

THEME = "outer-worlds"
WORLDS = ("R", "L")
STEPS = (6, 25)
VARIANTS: dict[str, dict[str, float]] = {
    "today": {},
    "win5": {"window": 5.0},
    "inh8": {"inhibition": 8.0},
    "first30": {"first_quiet": 30.0},
    "anti": {"anti_eta": 0.10},
    "anti_first": {"first_quiet": 30.0, "anti_eta": 0.10},
}
INHIBITION = 4.0
AFTER_MS = 40  # a stroke counts as on from its first touch until this long after its last
TOUCH_REPS = 40
METRICS = ("seen_lean", "grown_lean", "links_right_minus_left", "spread_right")
LINES = ("S_the_rule_sees_direction", "G_growth_follows_direction",
         "K1_direction_is_left_in_the_links", "K2_direction_shows_in_the_answer")  # fmt: skip


def living(w: Any, seed: int, total_ms: int, variant: str) -> Field:
    """A field that lives under the variant of the wiring rule."""
    v, old = VARIANTS[variant], field.WIRE
    field.WIRE = (old[0], v.get("window", old[1]), *old[2:])
    try:
        life = Field(w, seed, total_ms, rear.LIFE, inhibition=v.get("inhibition", INHIBITION))
    finally:
        field.WIRE = old
    life.lib.sim_order(life.ptr, ct.c_double(v.get("first_quiet", 0.0)),
                       ct.c_double(v.get("anti_eta", 0.0)))  # fmt: skip
    return life


def seen(life: Field) -> np.ndarray:
    """Per link, so far: how often its source fired within 20 ms before its target."""
    w, use, count, base = (np.zeros(life.m), np.zeros(life.m), np.zeros(life.m),
                           np.zeros(life.n))  # fmt: skip
    life.lib.sim_get(life.ptr, _d(w), _d(use), _d(count), _d(base))
    return count


def ledger(life: Field) -> tuple[np.ndarray, np.ndarray]:
    """Per link, so far: the weight the rule added, and the weight ``anti_eta`` took."""
    grown, faded, given, cut = (np.zeros(life.m) for _ in range(4))
    life.lib.sim_ledger(life.ptr, _d(grown), _d(faded), _d(given))
    life.lib.sim_cut(life.ptr, _d(cut))
    return grown, cut


def raise_field(seed: int, world: str, step: int, variant: str, n: int) -> dict[str, Any]:
    w = net(seed)
    made, life_ms = slow.strokes(seed, world, step, n)
    life = living(w, seed, rear.SETTLE_MS + life_ms, variant)
    life.run(rear.SETTLE_MS)
    grown0, cut0 = ledger(life)
    on_stroke, spikes, at = np.zeros(life.m), 0.0, 0
    for t, order in made:
        life.run(t - at)
        before = seen(life)
        slow.touch(life, w, order, step)
        spikes += float(life.run(3 * step + AFTER_MS).sum())
        at = t + 3 * step + AFTER_MS
        on_stroke += seen(life) - before
    life.run(life_ms - at)
    grown1, cut1 = ledger(life)
    return {"state": life.state(), "seen": on_stroke, "grown": grown1 - grown0,
            "cut": cut1 - cut0, "spikes_per_stroke": spikes / max(len(made), 1)}  # fmt: skip


def one_field(job: tuple[int, str, int, str, int, str]) -> str:
    seed, world, step, variant, n, out = job
    w = net(seed)
    got = raise_field(seed, world, step, variant, n)
    touches = np.array(list(slow.TOUCHED) * TOUCH_REPS, dtype=np.int16)
    rng = np.random.default_rng([seed, 61])
    touches = touches[rng.permutation(len(touches))]
    rests = rng.integers(pilot.REST_MS[0], pilot.REST_MS[1] + 1, len(touches))
    total = rear.WARM_MS + int(rests.sum()) + len(touches) * pilot.WINDOW_MS
    lab = Field(w, seed + 800_000, total, pilot.FROZEN,
                inhibition=VARIANTS[variant].get("inhibition", INHIBITION))  # fmt: skip
    lab.load(got["state"])
    lab.run(rear.WARM_MS)
    after_touch = np.zeros((len(touches), w.n), dtype=np.uint8)
    for k, m in enumerate(touches):
        slow.touch(lab, w, [int(m)], step)
        after_touch[k] = np.minimum(lab.run(pilot.WINDOW_MS), 255)
        lab.run(int(rests[k]))
    by_place = np.stack([after_touch[touches == m].sum(0, dtype=np.uint16)
                         for m in slow.TOUCHED])  # fmt: skip
    path = Path(out) / "raw" / f"{variant}_step{step}_seed{seed}_{world}.npz"
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path, w=np.asarray(got["state"].w, dtype=np.float64), base=got["state"].base,
        seen=np.rint(got["seen"]).astype(np.uint32), grown=got["grown"].astype(np.float32),
        cut=got["cut"].astype(np.float32), after_touch=by_place, touch_reps=TOUCH_REPS,
        spikes_per_stroke=np.float32(got["spikes_per_stroke"]),
    )  # fmt: skip
    return str(path)


def lean(per_link: np.ndarray, step_x: np.ndarray, on: np.ndarray) -> float:
    """(rightward - leftward) / (rightward + leftward) of a per-link amount."""
    right = float(per_link[on & (step_x > 0)].sum())
    left = float(per_link[on & (step_x < 0)].sum())
    return (right - left) / (right + left) if right + left > 0 else 0.0


def spread(by_place: np.ndarray, x: np.ndarray, inner: np.ndarray) -> float:
    """As slow.spread, from the firing after the touches at each place, summed over the trials."""
    got = []
    for row, m in zip(by_place, slow.TOUCHED, strict=True):
        right = row[inner[(x[inner] > m) & (x[inner] <= m + slow.SIDE)]].mean()
        left = row[inner[(x[inner] < m) & (x[inner] >= m - slow.SIDE)]].mean()
        got.append((right - left) / (right + left) if right + left > 0 else 0.0)
    return float(np.mean(got))


def measure(path: str) -> dict[str, float]:
    seed = int(Path(path).stem.split("_seed")[1].split("_")[0])
    raw, w = np.load(path), net(seed)
    x = slow.columns(seed)
    inner = np.setdiff1d(np.arange(w.n), w.receptors)
    step_x = x[np.asarray(w.dst)] - x[np.asarray(w.src)]
    born = np.asarray(w.w, dtype=float)
    on = born > 0
    share = np.where(on, 1.0 / np.where(on, born, 1.0), 0.0)  # as a share of the birth strength
    out = slow.link_lean(raw["w"], born, step_x)
    out["links_level"] = (out["links_right"] + out["links_left"]) / 2
    out["seen_lean"] = lean(raw["seen"].astype(float), step_x, on)
    out["grown_lean"] = lean(raw["grown"] * share, step_x, on)
    out["turnover"] = float((raw["grown"] * share)[on].mean())
    out["cut"] = float((raw["cut"] * share)[on].mean())
    out["spread_right"] = spread(raw["after_touch"].astype(float), x, inner)
    out["spikes_per_stroke"] = float(raw["spikes_per_stroke"])
    per_touch = raw["after_touch"][:, inner].sum(1) / float(raw["touch_reps"])
    out["spikes_after_touch"] = float(per_touch.mean())
    return out


def judge(per: dict[str, dict[str, dict[str, dict[str, dict[str, float]]]]]) -> dict[str, Any]:
    """``per[variant][step][world][seed][metric]``. Lines S, G, K1, K2 and D of the plan, for each
    variant and step: the 95% interval of R - L over the wirings lies above 0."""
    lines: dict[str, Any] = {}
    table: dict[str, list[float]] = {}
    for variant, steps in per.items():
        lines[variant] = {}
        for step, worlds in steps.items():
            seeds = sorted(worlds["R"])
            keys = sorted(worlds["R"][seeds[0]])

            def col(world: str, key: str, worlds: Any = worlds, seeds: Any = seeds) -> np.ndarray:
                return np.array([worlds[world][s][key] for s in seeds], dtype=float)

            for key in keys:
                for wd in WORLDS:
                    table[f"{key}__{variant}__step{step}__{wd}"] = _round(col(wd, key))
                table[f"{key}__{variant}__step{step}__R_minus_L"] = _round(col("R", key)
                                                                           - col("L", key))
            got = {line: bool(table[f"{m}__{variant}__step{step}__R_minus_L"][1] > 0)
                   for line, m in zip(LINES, METRICS, strict=True)}  # fmt: skip
            if variant != "today" and "today" in per:
                base = per["today"][step]
                key = "links_right_minus_left"
                more = (col("R", key) - col("L", key)
                        - col("R", key, base, seeds) + col("L", key, base, seeds))  # fmt: skip
                table[f"{key}__{variant}__step{step}__R_minus_L__minus_today"] = _round(more)
                got["D_more_is_left_than_under_todays_rule"] = bool(_round(more)[1] > 0)
            lines[variant][f"step{step}"] = got
    return {"lines": lines, "mean_low_high": table}


def _round(values: np.ndarray) -> list[float]:
    return [round(v, 4) for v in pilot.interval(values)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", type=int, nargs=2, default=(17200, 17232), metavar=("FROM", "TO"))
    ap.add_argument("--steps", type=int, nargs="+", default=list(STEPS))
    ap.add_argument("--variants", nargs="+", default=list(VARIANTS))
    ap.add_argument("--strokes", type=int, default=slow.STROKES)
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    seeds = list(range(*args.seeds))
    jobs = [(s, wd, st, v, args.strokes, str(out))
            for v in args.variants for st in args.steps for s in seeds for wd in WORLDS]
    with mp.get_context("spawn").Pool(args.jobs, maxtasksperchild=8) as pool:
        paths = pool.map(one_field, jobs, chunksize=1)
        values = pool.map(measure, paths, chunksize=4)
    per: dict[str, dict[str, dict[str, dict[str, dict[str, float]]]]] = {
        v: {str(st): {wd: {} for wd in WORLDS} for st in args.steps} for v in args.variants
    }
    for (s, wd, st, v, *_), value in zip(jobs, values, strict=True):
        per[v][str(st)][wd][str(s)] = value
    judged = judge(per)
    (out / "summary.json").write_text(json.dumps(per, indent=1) + "\n")
    (out / "judged.json").write_text(json.dumps(judged, indent=1) + "\n")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True, cwd=HERE).stdout.strip()  # fmt: skip
    command = (f"python research/{THEME}/code/cause.py --out {{out}} "
               f"--seeds {args.seeds[0]} {args.seeds[1]}")  # fmt: skip
    if (list(args.steps) != list(STEPS) or args.strokes != slow.STROKES
            or list(args.variants) != list(VARIANTS)):  # fmt: skip
        command += (f" --steps {' '.join(map(str, args.steps))} --strokes {args.strokes}"
                    f" --variants {' '.join(args.variants)}")  # fmt: skip
    result = {
        "schema": "sparkbrain-result/1", "theme": THEME, "task": "exp3_cause_of_no_direction",
        "agent": "claude-duet", "command": command, "commit": commit, "seeds": seeds,
        "config": {"worlds": WORLDS, "steps_ms": list(args.steps), "strokes": args.strokes,
                   "variants": {v: VARIANTS[v] for v in args.variants},
                   "pause_ms": slow.PAUSE_MS, "touched": slow.TOUCHED, "side": slow.SIDE,
                   "window_ms": pilot.WINDOW_MS, "after_ms": AFTER_MS},
        "metrics": {k: v[0] for k, v in judged["mean_low_high"].items()},
        "raw": pilot.kept(paths),
        "created": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
    }  # fmt: skip
    (out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(judged["lines"], indent=1))


if __name__ == "__main__":
    main()
