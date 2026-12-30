"""Experiment 8: a Spark that is right after a long while becomes harder to forget than one that
is right again at once. Are ten comings with gaps now remembered longer than ten in a row?

    python research/surprise-birth/code/exp8.py --out OUT --seeds 4700 4764
    python research/surprise-birth/code/exp8.py --out OUT --check     # recompute from raw

Lives, stimuli and plans (row, short, grow, even) are those of experiment 7. Only what a
coming does to the resistance of the Spark's links differs (``RULES8``, see spaced.py):

today   1 more, whenever it comes
faded   1 more, and up to ``MUCH`` more the further the link had faded since last time
flat    the control: 1 more and ``FLAT`` more, faded or not. ``FLAT`` is what ``faded`` gives
        on average in the plan ``grow`` (from the pilot), so that a stimulus that comes with
        gaps is about as hard to forget under both

What it costs: how well the stimuli that keep coming (``stay``) and those of the last minute
and a half (``new``) are remembered, how many Sparks live, how fast the field fires.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from exp3 import ARMS, TRIES
from exp5 import EPOCH_MS, LINE, MINUTE, SHARE_NEW, lengths, stimuli
from exp6 import area
from exp7 import ALL, PLANS, SPAN, layout, metrics, used
from life import recall, told_apart
from run import ROOT, RULES, boot, give, seconds
from spaced import Spaced, Stay

MUCH, FLAT = 4.0, 1.25
RULES8 = {"today": Stay(), "faded": Stay(much=MUCH), "flat": Stay(flat=FLAT)}
ROWS = ("today_row", "today_grow", "faded_row", "faded_short", "faded_grow", "faded_even",
        "flat_row", "flat_grow")  # fmt: skip
BOTH = ("row", "grow")  # the plans every rule lives through; costs are the mean over them
ASK = (0, 1, 2, 3, 4, 6, 8, 10, 12, 15)  # minutes after the last coming
HELD = 12.0  # minutes over which ``held`` is the mean of told apart
COST = 8  # minutes after the last coming at which the other stimuli are asked, too


def lived(args: tuple[int, tuple[str, ...], int, dict[str, Stay]]) -> list[dict[str, Any]]:
    seed, names, topology, rules = args
    rows = []
    for name in names:
        rule, plan = name.split("_")
        at, taken, last = layout(seed, plan, max(ASK))
        pairs, _, stay, new = stimuli(seed, int(at[-1] / MINUTE) + 1)
        pairs = pairs[:3]
        rng = np.random.default_rng([seed, 21])
        fresh, which = rng.random(len(at)) < SHARE_NEW, rng.integers(3, size=len(at))
        done = int(at[last + 3])
        todo = [(done + int(m * MINUTE), m) for m in ASK]
        birth, reuse = ARMS["reuse"]
        life = Spaced(seed, birth, reuse, RULES["slow"], int(at[-1]) + 1000, topology, rules[rule])
        life.run(3000)
        row: dict[str, Any] = {"seed": seed, "rule": rule, "plan": plan, "after": []}
        for i in range(len(at) - 1):
            assert life.g.t == at[i]
            while todo and todo[0][0] <= at[i]:
                minute = todo.pop(0)[1]
                hits = recall(life.g, [p[0] for p in pairs], TRIES, seed + 10**6)
                row["after"].append(told_apart(hits, pairs, ALL))
                if minute == COST:
                    k = int(at[i]) // EPOCH_MS
                    for its, others in (("stay", stay), ("new", new[k - 3 : k])):
                        hits = recall(life.g, [p[0] for p in others], TRIES, seed + 10**6)
                        row[its] = told_apart(hits, others, ALL)
            if not todo:
                break
            if i in (last, last + 3):
                row["before" if i == last else "used"] = used(life)
            if i in taken:
                give(life, pairs[taken[i]], f"p{taken[i]}")
            elif fresh[i]:
                k = int(at[i]) // EPOCH_MS
                give(life, new[k], f"new{k}")
            else:
                give(life, stay[which[i]], f"s{which[i]}")
            life.run(int(at[i + 1]) - life.g.t)
        assert not todo
        s = life.g.state()
        row["hard"] = [
            round(float(s["use"][s["src"] == u].max(initial=0)), 2) for u in sorted(life.at)
        ]
        row["alive"] = life.alive[59::60]  # once a minute
        row["max_hz"] = max(seconds(life.rate))
        rows.append(row)
    return rows


def count(rows: list[dict[str, Any]]) -> dict[str, Any]:
    asked = np.array(ASK, float)
    out: dict[str, Any] = {k: {} for k in ("held", "stay", "new", "alive", "gain", "there", "used")}
    out["max_hz"] = {}
    told: dict[str, np.ndarray] = {}
    each: dict[str, dict[str, np.ndarray]] = {k: {} for k in ("held", "stay", "new", "alive")}
    names = list(dict.fromkeys(f"{r['rule']}_{r['plan']}" for r in rows))
    for name in names:
        of = [r for r in rows if f"{r['rule']}_{r['plan']}" == name]
        of.sort(key=lambda r: r["seed"])
        told[name] = np.array([r["after"] for r in of], float)
        each["held"][name] = area(told[name], asked, HELD)
        for k in ("stay", "new"):
            each[k][name] = np.array([r[k] for r in of], float)
        # the last ten minutes, once a minute
        each["alive"][name] = np.array([np.mean(r["alive"][-10:]) for r in of])
        out["there"][name] = float(np.mean([x >= 0 for r in of for x in r["before"]]))
        out["used"][name] = float(np.mean([r["used"] for r in of]))
        out["max_hz"][name] = max(r["max_hz"] for r in of)
    for k, x in each.items():
        out[k] = {n: boot(v) for n, v in x.items()}
        for n in names:
            rule, plan = n.split("_")
            if rule != "today" and f"today_{plan}" in x:
                out[k][f"{rule}-today_{plan}"] = boot(x[n] - x[f"today_{plan}"])
        for rule in ("faded", "flat"):
            if {f"{r}_{p}" for r in (rule, "today") for p in BOTH} <= set(x):
                a, b = (np.mean([x[f"{r}_{p}"] for p in BOTH], 0) for r in (rule, "today"))
                out[k][f"{rule}-today"] = boot(a - b)
                if k == "alive":
                    out[k][f"{rule}/today"] = boot(a / b)
    held = each["held"]
    gain = {}  # by how much ten comings with gaps beat ten in a row, under each rule
    for rule in RULES8:
        for plan in ("short", "grow", "even"):
            if f"{rule}_{plan}" in held and f"{rule}_row" in held:
                gain[f"{rule}_{plan}"] = held[f"{rule}_{plan}"] - held[f"{rule}_row"]
    out["gain"] = {k: boot(v) for k, v in gain.items()}
    for base in ("today", "flat"):
        for plan in ("short", "grow", "even"):
            if f"faded_{plan}" in gain and f"{base}_{plan}" in gain:
                d = gain[f"faded_{plan}"] - gain[f"{base}_{plan}"]
                out["gain"][f"faded-{base}_{plan}"] = boot(d)
    against = [(k, f"{k.split('_')[0]}_row") for k in told if not k.endswith("_row")]
    out["minutes"] = lengths(told, asked, [x for x in against if x[1] in told])
    out["curve"] = {k: [round(float(v), 4) for v in x.mean(0)] for k, x in told.items()}
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[4700, 4764], help="first, last + 1")
    p.add_argument("--rows", nargs="+", choices=ROWS, default=list(ROWS))
    p.add_argument("--much", type=float, default=MUCH)
    p.add_argument("--flat", type=float, default=FLAT)
    p.add_argument("--topology", type=int, default=41)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from the raw rows")
    a = p.parse_args()
    raw_file = a.out / "raw.jsonl.gz"
    if a.check:
        with gzip.open(raw_file, "rt") as f:
            again = count([json.loads(x) for x in f])
        if json.loads(json.dumps(again)) != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match the raw rows")
        print("summary.json matches the raw rows")
        return
    seeds = list(range(*a.seeds))
    a.out.mkdir(parents=True, exist_ok=True)
    rules = {"today": Stay(), "faded": Stay(much=a.much), "flat": Stay(flat=a.flat)}
    rows = []
    with Pool(a.jobs) as pool:
        for got in pool.imap(lived, [(x, tuple(a.rows), a.topology, rules) for x in seeds]):
            rows += got
            print(f"seed {got[0]['seed']} done", flush=True)
    with gzip.open(raw_file, "wt") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    summary = json.loads(json.dumps(count(json.loads(json.dumps(rows)))))
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    git = ["git", "rev-parse", "--short", "HEAD"]
    commit = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    full = a.out.resolve()
    where = str(full.relative_to(ROOT)) if full.is_relative_to(ROOT) else str(full)
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "surprise-birth",
        "agent": "claude-duet",
        "command": f"python research/surprise-birth/code/exp8.py --out {where} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --topology {a.topology} "
        f"--much {a.much} --flat {a.flat} --rows {' '.join(a.rows)}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {
            "rows": a.rows, "much": a.much, "flat": a.flat, "rule": "slow", "arm": "reuse",
            "topology": a.topology, "line": LINE, "tries": TRIES, "span": SPAN, "held": HELD,
            "ask": ASK, "cost": COST, "plans": {n: PLANS[n] or "in a row" for n in PLANS},
        },
        "metrics": metrics(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }  # fmt: skip
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
