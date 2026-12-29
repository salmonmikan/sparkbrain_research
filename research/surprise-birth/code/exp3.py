"""Experiment 3: one stimulus, one Spark. Does the number stop growing, and is what the
Sparks do as good as before?

    python research/surprise-birth/code/exp3.py --out OUT --part strokes --seeds 3000 3024
    python research/surprise-birth/code/exp3.py --out OUT --part pairs --seeds 3000 3024
    python research/surprise-birth/code/exp3.py --out OUT --check     # recompute from raw

strokes  the same two strokes over and over, touched as weakly as in the runtime
pairs    experiment 2's long life (three old pairs, a new one every 30 s), for 60 minutes
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
from collections.abc import Callable
from dataclasses import asdict, replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import life as life_module
import numpy as np
from exp2 import OWN
from life import Life, recall, told_apart
from long import through
from reuse import Reuse, Reusing
from run import ROOT, RULES, RUNAWAY_HZ, boot, flat, live, seconds

NEVER = replace(OWN, when="never")
OFF = Reuse(adopt=False, one=False)  # experiment 2's life
ARMS = {
    "reuse": (OWN, Reuse()),
    "own": (OWN, OFF),
    "never": (NEVER, OFF),
    "only_adopt": (OWN, Reuse(one=False)),
    "only_one": (OWN, Reuse(adopt=False)),
    # "culled": own, but never more alive than ``reuse`` had in that second, drawn blindly
}
WEAK = 1.2  # what the runtime's stroke gives a place
STEP, EVERY, PLACES = 6, 1300, 16
TRIES = 12
PROBE = 200  # quiet before a stroke's beginning is given to a frozen copy


def arm(name: str, first: dict[str, Any] | None) -> tuple[Any, Reuse]:
    if name != "culled":
        return ARMS[name]
    assert first is not None and first["arm"] == "reuse", "reuse must come first"
    return OWN, replace(OFF, cull=tuple(first["alive"]))


def carries_on(life: Life, seed: int) -> list[float]:
    """Give a frozen copy only the first half of a stroke: share of the places of the other
    half that fire when it would have reached them. One number for each direction."""
    out = []
    for way in (range(PLACES), range(PLACES - 1, -1, -1)):
        order = list(way)
        came = 0
        for k in range(TRIES):
            noise = int(np.random.SeedSequence([seed, k]).generate_state(1)[0])
            twin = life.g.frozen(noise, PROBE + 200)
            twin.run(PROBE)
            twin.inject([(float(STEP * i), order[i], WEAK) for i in range(PLACES // 2)])
            t, u, _ = twin.run(STEP * PLACES + 20)
            for i in range(PLACES // 2, PLACES):
                late = t[u == life.row[order[i]]] - PROBE - STEP * i
                came += bool(((late >= -STEP) & (late <= 10)).any())
        out.append(came / TRIES / (PLACES // 2))
    return out


def strokes(args: tuple[int, tuple[str, ...], str, int, int]) -> list[dict[str, Any]]:
    seed, arms, rule, topology, minutes = args
    n = minutes * 60_000 // EVERY
    rows: list[dict[str, Any]] = []
    life_module.CURRENT = WEAK  # this process touches weakly from here on
    for name in arms:
        birth, reuse = arm(name, rows[0] if rows else None)
        life = Reusing(seed, birth, reuse, RULES[rule], 3000 + n * EVERY, topology)
        life.run(3000)
        said = []
        for forward in np.random.default_rng([seed, 12]).integers(2, size=n).tolist():
            surprise = []
            for i in range(PLACES):
                at = i if forward else PLACES - 1 - i
                surprise.append(life.touch((at,), "f" if forward else "b")["surprise"])
                life.run(STEP - 2)
            said.append(1.0 - float(np.mean(surprise[2:])))
            life.run(EVERY - STEP * PLACES)
        rows.append({
            "seed": seed, "arm": name, "alive": life.alive, "said": np.round(said, 3).tolist(),
            "births": [[s.t, s.label, s.died, len(s.fired)] for s in life.sparks],
            "hz": seconds(life.rate), "carries_on": carries_on(life, seed + 10**6),
        })  # fmt: skip
    return rows


def pairs(args: tuple[int, tuple[str, ...], str, int, int]) -> list[dict[str, Any]]:
    seed, arms, rule, topology, minutes = args
    rows: list[dict[str, Any]] = []
    for name in arms:
        birth, reuse = arm(name, rows[0] if rows else None)

        def make(seed: int, birth: Any, *rest: Any, reuse: Reuse = reuse) -> Reusing:
            return Reusing(seed, birth, reuse, *rest)

        life, old, new = through(seed, birth, RULES[rule], topology, minutes, make)
        asked = old + new[-3:]
        hits = recall(life.g, [p[0] for p in asked], TRIES, seed + 10**6)
        rows.append({
            "seed": seed, "arm": name, "alive": life.alive,
            "births": [[s.t, s.label, s.died, len(s.fired)] for s in life.sparks],
            "hz": seconds(life.rate),
            "old": told_apart(hits, asked, (0, 1, 2)), "last": told_apart(hits, asked, (3, 4, 5)),
        })  # fmt: skip
    return rows


def short(args: tuple[int, tuple[str, ...], str, int, int]) -> list[dict[str, Any]]:
    """Experiment 1's life of two minutes."""
    seed, arms, rule, topology, _ = args
    rows = []
    for name in arms:
        birth, reuse = arm(name, None)

        def make(seed: int, birth: Any, *rest: Any, reuse: Reuse = reuse) -> Reusing:
            return Reusing(seed, birth, reuse, *rest)

        got = live(seed, birth, RULES[rule], topology, make=make)
        rows.append({
            "seed": seed, "arm": name, "births": got["births"], "hz": got["hz"],
            "old": got["tests"]["B"]["old"], "new": got["tests"]["B"]["new"],
        })  # fmt: skip
    return rows


def count(rows: list[dict[str, Any]]) -> dict[str, Any]:
    q: dict[str, dict[str, np.ndarray]] = {}
    s: dict[str, Any] = {}
    for name in dict.fromkeys(r["arm"] for r in rows):
        mine = sorted((r for r in rows if r["arm"] == name), key=lambda r: r["seed"])
        top = np.array([max(r["hz"]) for r in mine])  # the busiest second
        q[name] = {
            "births": np.array([len(r["births"]) for r in mine], float),
            "hz": np.array([np.mean(r["hz"]) for r in mine]),
            "max_hz": top,
        }
        for k in ("old", "last", "new"):
            if k in mine[0]:
                q[name][k] = np.array([r[k] for r in mine])
        if "alive" in mine[0]:
            alive = np.array([r["alive"] for r in mine], float)
            half = alive.shape[1] // 2
            q[name] |= {
                "alive_last5": alive[:, -300:].mean(1),
                "alive_middle5": alive[:, half - 300 : half].mean(1),
                "alive_10to15": alive[:, 600:900].mean(1),
                "alive_most": alive.max(1),
                "births_2nd_half": np.array(
                    [sum(b[0] >= 3000 + 1000 * half for b in r["births"]) for r in mine], float
                ),
            }
        if "said" in mine[0]:
            said = np.array([r["said"] for r in mine])
            q[name] |= {
                "said_first_20": said[:, :20].mean(1),
                "said_2nd_half": said[:, said.shape[1] // 2 :].mean(1),
                "carries_on": np.array([np.mean(r["carries_on"]) for r in mine]),
            }
        s[name] = {k: boot(v) for k, v in q[name].items()}
        s[name]["hz_ever_most"] = float(top.max())
        s[name]["runaway"] = float((top > RUNAWAY_HZ).mean())
        if "alive" in mine[0]:
            s[name]["alive_ever_most"] = float(alive.max())
    for a, b in (("reuse", x) for x in q if x != "reuse"):
        if a in q:
            s[f"{a}-{b}"] = {k: boot(q[a][k] - q[b][k]) for k in q[a]}
    if "own" in q and "never" in q:
        s["own-never"] = {k: boot(q["own"][k] - q["never"][k]) for k in q["own"]}
    return s


PARTS: dict[str, tuple[Callable[..., Any], tuple[str, ...], int]] = {
    "strokes": (strokes, ("reuse", "own", "never", "culled", "only_adopt", "only_one"), 15),
    "pairs": (pairs, ("reuse", "own", "never", "culled"), 60),
    "short": (short, ("reuse", "own", "never"), 0),
}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--part", choices=PARTS, default="strokes")
    p.add_argument("--seeds", type=int, nargs=2, default=[3000, 3024], help="first, last + 1")
    p.add_argument("--arms", nargs="*", help="reuse first")
    p.add_argument("--rule", choices=RULES, default="slow")
    p.add_argument("--topology", type=int, default=41)
    p.add_argument("--minutes", type=int)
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
    work, arms, minutes = PARTS[a.part]
    arms, minutes = tuple(a.arms or arms), a.minutes or minutes
    seeds = list(range(*a.seeds))
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    with Pool(a.jobs) as pool:
        for got in pool.imap(work, [(x, arms, a.rule, a.topology, minutes) for x in seeds]):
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
        "command": f"python research/surprise-birth/code/exp3.py --out {where} --part {a.part} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --rule {a.rule} --topology {a.topology} "
        f"--minutes {minutes} --arms {' '.join(arms)}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {
            "arms": arms,
            "rule": a.rule,
            "topology": a.topology,
            "minutes": minutes,
            "birth": vars(OWN),
            "reuse": asdict(Reuse()),
            "runaway_hz": RUNAWAY_HZ,
        },
        "metrics": flat(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
