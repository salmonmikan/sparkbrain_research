"""Experiment 1: does a unit born at a surprise take in the new and keep the old?

    python research/surprise-birth/code/run.py --out OUT              # seeds 1000-1047
    python research/surprise-birth/code/run.py --out OUT --part long  # half an hour each
    python research/surprise-birth/code/run.py --out OUT --part after --seeds 1300 1348  # exp 1b
    python research/surprise-birth/code/run.py --out OUT --check      # recompute from raw

A life: 3 s alone; phase A, three old pairs, seen often / less often / rarely; phase B, the
old ones go on while three new pairs and one old cue with a new continuation come three
times each; 30 s alone. Memory is read after A, after B and after the 30 s.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from grow import UseRule
from life import GAP, SPLIT, Birth, Life, Pair, beats, draw, recall, told_apart

ROOT = Path(__file__).resolve().parents[3]
RULE = UseRule(idle=0.03, forget=0.25)
RULES = {"slow": RULE, "normal": UseRule(idle=0.03, forget=1.0), "idle1": UseRule(idle=1.0)}
OLD_A = (16, 8, 4)  # how often each old pair comes in phase A
OLD_B = (12, 8, 4)
NEW_B = 3
TRIES = 12
TESTS = ("A", "B", "rest")
RUNAWAY_HZ = 50.0  # mean of a second

B = Birth()
ARMS: dict[str, Birth] = {
    "never": replace(B, when="never"),
    "surprise": B,
    "quiet": B,  # the same life without the new pairs
    "every": replace(B, when="every"),
    "twin": replace(B, twin=True),
    "fire": replace(B, keep="fire"),
    "by_push": replace(B, when="push", line=0.0),
    "by_unfamiliar": replace(B, when="unfamiliar", line=0.5),
    "wire_active": replace(B, wire="active"),
    "wire_now": replace(B, wire="now"),
    "wire_random": replace(B, wire="random"),
    "share": replace(B, apart=False, keep="fire"),
}
MATCHED = ("picked", "moment")  # as many births as "surprise" had, at blind times
# added after the main run (notes/exp1_20261228.md): how much is the rule against twins?
ARMS |= {"every_once": replace(B, when="every", once=True)}
AFTER = {  # name -> the arm it has as many births as, and how it is born
    "picked_once": ("surprise", replace(B, when="picked", once=True)),
    "picked_many": ("twin", replace(B, when="picked")),
}


def stream(seed: int) -> tuple[list[Pair], list[int], list[int]]:
    """Pairs (0-2 old, 3-5 new, 6 = cue of pair 1 with a new continuation) and the order."""
    rng = np.random.default_rng([seed, 5])
    halves = rng.permutation(16).reshape(2, 8)
    cues, rests = draw(rng, halves[0], 6), draw(rng, halves[1], 7)
    pairs = [*zip(cues, rests, strict=False), (cues[1], rests[6])]
    a = rng.permutation(np.repeat([0, 1, 2], OLD_A)).tolist()
    b = rng.permutation(np.repeat(range(7), [*OLD_B, *[NEW_B] * 4])).tolist()
    return pairs, a, b


def give(life: Life, pair: Pair, label: str) -> None:
    life.touch(pair[0], label + ":cue")
    life.run(GAP - 2)
    life.touch(pair[1], label)


def live(seed: int, birth: Birth, rule: UseRule | None = RULE, topology: int = 41,
         rest_ms: int = 30_000, news: bool = True, make: Any = Life) -> dict[str, Any]:  # fmt: skip
    pairs, a, b = stream(seed)
    waits = np.random.default_rng([seed, 6]).integers(900, 1500, len(a) + len(b)).tolist()
    total = 3000 + sum(waits) + 60 * (len(a) + len(b)) + rest_ms
    life = make(seed, birth, rule, total, topology)

    def test() -> dict[str, Any]:
        hits = recall(life.g, [p[0] for p in pairs[:6]], TRIES, seed + 10**6)
        hits = np.vstack([hits, hits[1]])  # pair 6 has the cue of pair 1
        return {"t": life.g.t, "alive": len(life.at), "old": told_apart(hits, pairs, (0, 1, 2)),
                "new": told_apart(hits, pairs, (3, 4, 5)),
                "branch": beats(hits, pairs, 6, (0, 2, 3, 4, 5)),
                "hits": np.rint(hits[:6] * TRIES).astype(int).tolist()}  # fmt: skip

    life.run(3000)
    tests = {}
    for name, order in (("A", a), ("B", b)):
        for k in order:
            if k < 3 or news:
                give(life, pairs[k], str(k))
            else:
                life.run(GAP + 2)
            life.run(waits.pop())
        tests[name] = test()
    life.run(rest_ms)
    tests["rest"] = test()
    touch = life.touches
    return {
        "tests": tests,
        # per touch: ms, pair (+10 = its cue), born; then what each measure of surprise said
        "touches": [[e["t"], int(e["label"].split(":")[0]) + 10 * (":" in e["label"]),
                     int(e["born"])] + [round(e[k], 3) for k in MEASURES] for e in touch],
        "phase_a": len(a) * 2,
        "births": [[s.t, s.label, s.died, len(s.fired)] for s in life.sparks],
        "hz": seconds(life.rate),
    }  # fmt: skip


MEASURES = ("surprise", "push", "unfamiliar", "burst")


def seconds(per_100ms: list[int]) -> list[float]:
    """Mean firing rate of the field's own units in each second."""
    n = len(per_100ms) // 10 * 10
    return np.round(np.array(per_100ms[:n]).reshape(-1, 10).sum(1) / SPLIT, 2).tolist()


def matched(seed: int, model: dict[str, Any], how: str, draw: int = 0) -> Birth:
    """As many births as ``model`` had in each phase, at touches (or moments) drawn blindly."""
    rng = np.random.default_rng([seed, 7, draw] if draw else [seed, 7])
    touches, cut = model["touches"], model["phase_a"]
    at: list[int] = []
    for lo, hi in ((0, cut), (cut, len(touches))):
        n = sum(e[2] for e in touches[lo:hi])
        if how == "picked":  # among touches that had something just before them
            at += rng.choice(np.arange(lo + 1, hi, 2), n, replace=False).tolist()
        else:
            last = touches[hi][0] if hi < len(touches) else touches[-1][0] + 1000
            at += rng.integers(touches[lo][0], last, n).tolist()
    return replace(B, when=how, at=tuple(sorted(at)))


def born_in(row: dict[str, Any]) -> tuple[int, int]:
    """Births at touches in each phase."""
    born = [e[2] for e in row["touches"]]
    return sum(born[: row["phase_a"]]), sum(born[row["phase_a"] :])


def as_many(
    seed: int, model: dict[str, Any], birth: Birth, rule: UseRule | None, topology: int
) -> dict[str, Any]:
    """A life with births at touches drawn blindly, and as many of them in each phase as
    ``model`` had. A drawn touch can fail to give birth (too few places fired just before
    it); then the whole draw is made again."""
    for k in range(200):
        at = matched(seed, model, "picked", k).at
        row = live(seed, replace(birth, at=at), rule, topology)
        if born_in(row) == born_in(model):
            return {**row, "draws": k + 1}
    raise RuntimeError(f"no draw with as many births: seed {seed}")


def job(args: tuple[int, tuple[str, ...], str, int]) -> list[dict[str, Any]]:
    """The arms of one seed: the same stimuli, noise and wiring."""
    seed, arms, rule, topology = args
    model, rows = None, []
    past: dict[str, dict[str, Any]] = {}
    for arm in arms:
        if arm == "picked":
            assert model is not None, "surprise must come first"
            row = as_many(seed, model, replace(B, when="picked"), RULES[rule], topology)
        elif arm == "moment":
            assert model is not None, "surprise must come first"
            row = live(seed, matched(seed, model, arm), RULES[rule], topology)
        elif arm in AFTER:
            like, birth = AFTER[arm]
            row = as_many(seed, past[like], birth, RULES[rule], topology)
        elif arm == "off":
            row = live(seed, ARMS["never"], None, topology)
        else:
            row = live(seed, ARMS[arm], RULES[rule], topology, news=arm != "quiet")
        if arm == "surprise":
            model = row
        past[arm] = row
        rows.append({"seed": seed, "arm": arm, **row})
    return rows


def long_job(args: tuple[int, tuple[str, ...], str, int]) -> list[dict[str, Any]]:
    from long import live_long

    seed, arms, rule, topology = args
    return [
        {"seed": seed, "arm": a, **live_long(seed, ARMS[a], RULES[rule], topology)} for a in arms
    ]


# -- numbers -------------------------------------------------------------------------


def boot(x: np.ndarray) -> list[float]:
    """Mean over seeds and its 95% bootstrap interval."""
    rng = np.random.default_rng(0)
    means = x[rng.integers(len(x), size=(4000, len(x)))].mean(1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return [round(float(v), 4) for v in (x.mean(), lo, hi)]


def auc(high: list[float], low: list[float]) -> float:
    a, b = np.array(high)[:, None], np.array(low)[None]
    return round(float(((a > b) + 0.5 * (a == b)).mean()), 4)


def table(rows: list[dict[str, Any]]) -> dict[str, dict[str, np.ndarray]]:
    """arm -> quantity -> one number per seed."""
    out: dict[str, dict[str, Any]] = {}
    for r in sorted(rows, key=lambda r: r["seed"]):
        q = out.setdefault(r["arm"], {})
        values = {f"{k}_{t}": r["tests"][t][k] for t in TESTS for k in ("old", "new", "branch")}
        values |= {"births": len(r["births"]), "alive": r["tests"]["rest"]["alive"],
                   "hz": float(np.mean(r["hz"])), "max_hz": max(r["hz"])}  # fmt: skip
        pairs = {b[1] for b in r["births"]}
        values["pairs_born"] = len(pairs & set("0123456"))
        for k, v in values.items():
            q.setdefault(k, []).append(v)
    return {a: {k: np.array(v, float) for k, v in q.items()} for a, q in out.items()}


def notice(rows: list[dict[str, Any]], arm: str) -> dict[str, float]:
    """How well each measure tells the first coming of a pair from the third and later."""
    first: dict[str, list[float]] = {k: [] for k in MEASURES}
    later: dict[str, list[float]] = {k: [] for k in MEASURES}
    for r in rows:
        if r["arm"] != arm:
            continue
        times: dict[int, int] = {}
        for e in r["touches"][1::2]:
            times[e[1]] = n = times.get(e[1], 0) + 1
            if n != 2:
                for k, v in zip(MEASURES, e[3:], strict=True):
                    (first if n == 1 else later)[k].append(v)
    return {k: auc(first[k], later[k]) for k in MEASURES}


def analyse(rows: list[dict[str, Any]]) -> dict[str, Any]:
    t = table(rows)
    s: dict[str, Any] = {arm: {k: boot(v) for k, v in q.items()} for arm, q in t.items()}
    for arm, q in t.items():
        if arm != "surprise" and "surprise" in t:
            s[f"surprise-{arm}"] = {k: boot(t["surprise"][k] - v) for k, v in q.items()}
    if "picked_many" in t:
        s["twin-picked_many"] = {k: boot(t["twin"][k] - v) for k, v in t["picked_many"].items()}
    for arm in ("surprise", "never"):
        if arm in t:
            s[f"notice_{arm}"] = notice(rows, arm)
    s["runaway"] = {arm: float((q["max_hz"] > RUNAWAY_HZ).mean()) for arm, q in t.items()}
    return s


def analyse_long(rows: list[dict[str, Any]]) -> dict[str, Any]:
    s: dict[str, Any] = {}
    for arm in dict.fromkeys(r["arm"] for r in rows):
        mine = [r for r in rows if r["arm"] == arm]
        alive = np.array([r["alive"] for r in mine], float)
        hz = np.array([r["hz"] for r in mine])
        s[arm] = {
            "alive_10to15": boot(alive[:, 600:900].mean(1)),
            "alive_25to30": boot(alive[:, 1500:1800].mean(1)),
            "alive_most": float(alive.max()),
            "births": boot(np.array([len(r["births"]) for r in mine], float)),
            "hz": boot(hz.mean(1)),
            "hz_last5": boot(hz[:, -300:].mean(1)),
            "max_hz": float(hz.max()),
            **{k: boot(np.array([r[k] for r in mine])) for k in ("old", "last", "first")},
        }
    return s


def flat(s: dict[str, Any]) -> dict[str, float]:
    m = {}
    for group, q in s.items():
        for k, v in q.items():
            m[f"{k}__{group}"] = v[0] if isinstance(v, list) else v
    return m


MAIN = ("surprise", "off", "never", "quiet", "every", *MATCHED, *list(ARMS)[4:-1])
POST = ("surprise", "never", "twin", "every_once", *AFTER)
PARTS = {
    "after": (job, analyse, POST),
    "main": (job, analyse, MAIN),
    "long": (long_job, analyse_long, ("surprise", "never", "twin", "fire")),
}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--part", choices=PARTS, default="main")
    p.add_argument("--seeds", type=int, nargs=2, default=[1000, 1048], help="first, last + 1")
    p.add_argument("--arms", nargs="*", help="surprise first")
    p.add_argument("--rule", choices=RULES, default="slow")
    p.add_argument("--topology", type=int, default=41)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from the raw rows")
    a = p.parse_args()
    raw_file = a.out / "raw.jsonl.gz"
    if a.check:
        with gzip.open(raw_file, "rt") as f:
            rows = [json.loads(x) for x in f]
        again = PARTS["long" if "alive" in rows[0] else "main"][1](rows)
        if json.loads(json.dumps(again)) != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match the raw rows")
        print("summary.json matches the raw rows")
        return
    work, count, arms = PARTS[a.part]
    arms = tuple(a.arms or arms)
    seeds = list(range(*a.seeds))
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    with Pool(a.jobs) as pool:
        for got in pool.imap(work, [(x, arms, a.rule, a.topology) for x in seeds]):
            rows += got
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
        "command": f"python research/surprise-birth/code/run.py --out {where} --part {a.part} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --rule {a.rule} --topology {a.topology} "
        f"--arms {' '.join(arms)}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {"arms": arms, "rule": a.rule, "topology": a.topology, "birth": vars(B)},
        "metrics": flat(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
