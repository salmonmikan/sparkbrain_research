"""Experiment 4: are the old pairs really remembered less well after an hour when Sparks are
reused, and why?

    python research/surprise-birth/code/exp4.py --out OUT --seeds 3300 3396
    python research/surprise-birth/code/exp4.py --out OUT --check     # recompute from raw

Experiment 3's ``pairs`` (three old pairs, a new one every 30 s, 60 minutes) with other seeds
and four forms: both switches of ``reuse.py`` (reuse), none (own), or one of them. Every old
pair's cue is given to frozen copies of the life, so asking changes nothing in it:

old        told apart, as in experiment 3 (12 tries), after 60 minutes; old15, old30, old45: earlier
old_long   the same with 48 tries: less noise in the asking
answer     spikes per place that follows, after its own cue (48 tries)
alone_*    the same two with every leftover Spark silenced in the copy: each old pair keeps
           one Spark, its own, and all the others are gone
"""

from __future__ import annotations

import argparse
import datetime as dt
import functools
import gzip
import json
import subprocess
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import grow
import numpy as np
from exp3 import ARMS, TRIES
from life import Pair, recall, told_apart
from long import EPOCH_MS, through
from reuse import Reuse, Reusing
from run import ROOT, RULES, boot, flat

# the forms of one seed share their noise, which takes longer to draw than a form to run
grow.kicks = functools.lru_cache(maxsize=2 * 64)(grow.kicks.__wrapped__)

FORMS = ("reuse", "own", "only_adopt", "only_one")
MANY = 48
OLD = (0, 1, 2)
MINUTE = 60_000


def leftovers(life: Reusing, old: list[Pair]) -> list[int]:
    """Every living Spark but the oldest one of each old pair."""
    row = life.row
    own = []
    for cue, rest in old:
        key = tuple(tuple(sorted(row[list(x)].tolist())) for x in (cue, rest))
        its = [s for u, s in life.at.items() if life.cues[u].key == key]
        own += [min(its, key=lambda s: s.t).unit] if its else []
    return [u for u in life.at if u not in own]


def answers(hits: np.ndarray, old: list[Pair]) -> tuple[float, float]:
    """Spikes per place that follows, after its own cue and after another old pair's."""
    came = np.array([[hits[i, list(rest)].mean() for _, rest in old] for i in OLD])
    return float(np.trace(came) / 3), float((came.sum() - np.trace(came)) / 6)


def hour(args: tuple[int, tuple[str, ...], int, int]) -> list[dict[str, Any]]:
    seed, forms, topology, minutes = args
    rows = []
    for name in forms:
        birth, reuse = ARMS[name]
        row: dict[str, Any] = {"seed": seed, "arm": name}

        def make(seed: int, birth: Any, *rest: Any, reuse: Reuse = reuse) -> Reusing:
            return Reusing(seed, birth, reuse, *rest)

        def watch(k: int, life: Reusing, old: list[Pair], new: list[Pair], row: Any = row) -> None:
            at = k * EPOCH_MS // MINUTE
            if k * EPOCH_MS % (15 * MINUTE) == 0 and at < minutes:
                hits = recall(life.g, [p[0] for p in old], TRIES, seed + 10**6)
                row[f"old{at}"] = told_apart(hits, old, OLD)

        life, old, new = through(seed, birth, RULES["slow"], topology, minutes, make, watch)
        asked = old + new[-3:]
        cues = [p[0] for p in asked]
        hits = recall(life.g, cues, TRIES, seed + 10**6)
        row["old"], row["last"] = (told_apart(hits, asked, x) for x in (OLD, (3, 4, 5)))
        alone = life.g.frozen(0, 1)
        rest = leftovers(life, old)
        for unit in rest:
            alone.death(unit)
        for tag, g in (("", life.g), ("alone_", alone)):
            hits = recall(g, cues[:3], MANY, seed + 2 * 10**6)
            row[f"{tag}old_long"] = told_apart(hits, old, OLD)
            row[f"{tag}answer"], row[f"{tag}answer_other"] = answers(hits, old)
        row |= {
            "alive": len(life.at), "leftovers": len(rest), "births": len(life.sparks),
            "alive_last5": float(np.mean(life.alive[-300:])),
        }  # fmt: skip
        rows.append(row)
    return rows


def count(rows: list[dict[str, Any]]) -> dict[str, Any]:
    q: dict[str, dict[str, np.ndarray]] = {}
    for name in dict.fromkeys(r["arm"] for r in rows):
        mine = sorted((r for r in rows if r["arm"] == name), key=lambda r: r["seed"])
        q[name] = {
            k: np.array([r[k] for r in mine], float) for k in mine[0] if k not in ("seed", "arm")
        }
        q[name]["from_leftovers"] = q[name]["answer"] - q[name]["alone_answer"]
    s: dict[str, Any] = {name: {k: boot(v) for k, v in x.items()} for name, x in q.items()}
    for a, b in (("reuse", x) for x in q if x != "reuse"):
        if a in q:
            s[f"{a}-{b}"] = {k: boot(q[a][k] - q[b][k]) for k in q[a]}
    if set(FORMS) <= set(q):  # each switch on against off, whatever the other one is
        both, none, adopt, one = (q[x] for x in FORMS)
        s["adopt"] = {k: boot((both[k] + adopt[k] - one[k] - none[k]) / 2) for k in both}
        s["one"] = {k: boot((both[k] + one[k] - adopt[k] - none[k]) / 2) for k in both}
    return s


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[3300, 3396], help="first, last + 1")
    p.add_argument("--arms", nargs="+", choices=FORMS, default=list(FORMS))
    p.add_argument("--topology", type=int, default=41)
    p.add_argument("--minutes", type=int, default=60)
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
    rows = []
    with Pool(a.jobs) as pool:
        for got in pool.imap(hour, [(x, tuple(a.arms), a.topology, a.minutes) for x in seeds]):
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
        "command": f"python research/surprise-birth/code/exp4.py --out {where} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --topology {a.topology} --minutes {a.minutes} "
        f"--arms {' '.join(a.arms)}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {
            "arms": a.arms, "rule": "slow", "topology": a.topology, "minutes": a.minutes,
            "tries": TRIES, "tries_long": MANY,
        },
        "metrics": flat(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }  # fmt: skip
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
