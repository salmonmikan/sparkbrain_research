"""Experiments 7 and 8 summed up: result.json, summary.json, judged.json. As judge6.py, but
every word is asked of what follows what (``pairs``) and of three touches in a row (``orders``).

    python research/runtime-endurance/code/judge7.py OUT [exp7|exp8|exp9]

The second word is the script whose lives are in OUT, for the command that result.json keeps.

A wiring lives twice, with all orders the other way round; what counts is the mean of the two.
Of an order: the share that runs through in the taught way minus that in the other way.
"""

from __future__ import annotations

import datetime as dt
import gzip
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
from judge6 import HOUR_AFTER, TIMES, TURNS, YES, ci, word
from life import ROOT

LATER = {12: 11, 18: 17, 24: 24}  # the hour at whose end M, T, P, U are read again
KINDS = {"pairs": ("N", "M", "T"), "orders": ("O", "P", "U")}


def value(kind: str, two: list[float]) -> float:
    """pairs: [early, whole] -> whole; orders: [taught way, other way] -> the difference"""
    return two[1] if kind == "pairs" else two[0] - two[1]


def numbers(x: dict[str, Any]) -> dict[str, float]:
    """One life, flat: ``word_kind__hour``."""
    rows, out = x["hours"], {}
    by_turn = {r["turn"]: r for r in rows if "turn" in r}
    for at in TIMES:
        for kind, (hourly, much, little) in KINDS.items():

            def of(two: list[float], kind: str = kind) -> float:
                return value(kind, two)

            if "learn" in rows[at - 1]:
                here, newborn, untaught = map(of, rows[at - 1]["learn"][kind])
                out |= {f"learn_{kind}__{at}": here - newborn / 2,
                        f"learned_{kind}__{at}": here, f"newborn_{kind}__{at}": newborn,
                        f"untaught_{kind}__{at}": untaught - newborn / 2}  # fmt: skip
            if at in HOUR_AFTER:
                now = float(np.mean([of(rows[h][hourly][0]) for h in HOUR_AFTER[at]]))
                later = float(np.mean([of(rows[h + 1][hourly][1]) for h in HOUR_AFTER[at]]))
                out |= {f"hour_{kind}__{at}": later - now / 2,
                        f"now_{kind}__{at}": now, f"later_{kind}__{at}": later}  # fmt: skip
            if at in LATER:
                its = rows[LATER[at]]["later"]
                m, t = of(its[much]), of(its[little])
                out |= {f"six_{kind}__{at}": m, f"forget_{kind}__{at}": t - m / 2,
                        f"ten_s_{kind}__{at}": t}  # fmt: skip
        if at in TURNS:
            for name, turns in zip(("new", "back"), TURNS[at], strict=True):
                for look in ("ten", "before"):
                    more = np.mean([np.subtract(*by_turn[t][look]) for t in turns], axis=0)
                    out[f"{name}_{look}__{at}"] = float(more[1])
                    out[f"{name}_{look}_first__{at}"] = float(more[0])
    for k in ("sparks", "links"):
        late, mid = (np.mean([rows[h][k] for h in range(a, a + 6)]) for a in (18, 6))
        out |= {f"{k}_grows__24": float(late / mid), f"{k}__24": float(late)}
    return out


def read(out: Path) -> dict[str, dict[int, dict[str, Any]]]:
    """arm -> wiring -> the mean of its two lives; a wiring with one life only is left out"""
    lives: dict[str, dict[int, list[dict[str, Any]]]] = {}
    for p in sorted((out / "lives").glob("*.json.gz")):
        x = json.loads(gzip.decompress(p.read_bytes()))
        lives.setdefault(x["arm"], {}).setdefault(x["wiring"], []).append(x)
    got: dict[str, dict[int, dict[str, Any]]] = {}
    for arm, per in lives.items():
        for wiring, two in per.items():
            if len(two) == 2:
                a, b = map(numbers, two)
                got.setdefault(arm, {})[wiring] = {
                    "of": {k: (a[k] + b[k]) / 2 for k in a},
                    "hz": [x["hz"] for x in two],
                    "top_hz": max(x["top_hz"] for x in two)}  # fmt: skip
    return got


LINES = {  # name -> (what is read, the line, good above it?)
    **{f"{w}_{k}": (f"{w}_{k}", 0.0, w != "forget")
       for w in ("learn", "hour", "six", "forget") for k in KINDS},
    "sparks": ("sparks_grows", 1.1, False), "links": ("links_grows", 1.1, False),
    "new": ("new_ten", 0.0, True), "back": ("back_ten", 0.0, True),
}  # fmt: skip


# At hour 11 the new sets share some touches with those of hour 5, which are read after them: not
# as the plan says. What is read then stays in ``means`` and is judged by no line.
ASIDE = {f"{w}_{k}__12" for w in ("six", "forget") for k in KINDS}


def judged_by(one: dict[str, Any], k: str, at: int) -> bool:
    return f"{k}__{at}" in one["of"] and f"{k}__{at}" not in ASIDE


def calm(one: dict[str, Any], at: int) -> bool:
    until = [h for life in one["hz"] for h in life[: 6 * at]]
    return min(until) >= 1 and max(until) <= 20 and one["top_hz"] < 100


def lines(per: dict[int, dict[str, Any]]) -> dict[str, Any]:
    """line -> hour -> what was read and whether it is met"""
    out: dict[str, Any] = {}
    for at in TIMES:
        for name, (k, line, above) in LINES.items():
            if judged_by(next(iter(per.values())), k, at):
                v = ci([w["of"][f"{k}__{at}"] for w in per.values()])
                out.setdefault(name, {})[at] = {"read": v, "is": word(v, line, above=above)}
        fine = sum(calm(w, at) for w in per.values())
        out.setdefault("active", {})[at] = {"read": [fine, len(per)],
                                            "is": "yes" if fine == len(per) else "no"}  # fmt: skip
    return out


def everything(one: dict[str, Any], at: int) -> bool:
    """Has this one wiring all that is read at this hour on the good side?"""
    good = [(one["of"][f"{k}__{at}"] > line) == above for k, line, above in LINES.values()
            if judged_by(one, k, at)]  # fmt: skip
    return all(good) and calm(one, at)


def main() -> None:
    out, script = Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "exp7"
    got = read(out)
    summary: dict[str, Any] = {}
    metrics: dict[str, float] = {}
    judged: dict[str, Any] = {}
    for arm, per in got.items():
        its = lines(per)
        held = {}
        for at in TIMES:
            words = {v[at]["is"] for v in its.values() if at in v}
            held[at] = "no" if "no" in words else "open" if "open" in words else "yes"
        share = {at: round(float(np.mean([everything(w, at) for w in per.values()])), 3)
                 for at in TIMES}  # fmt: skip
        means = {k: ci([w["of"][k] for w in per.values()])
                 for k in next(iter(per.values()))["of"]}  # fmt: skip
        for k, v in means.items():
            key = f"{k}__{arm}"
            metrics.update({key: v[0], f"{key}__lo": v[1], f"{key}__hi": v[2]})
        metrics |= {f"share_all__{at}__{arm}": share[at] for at in TIMES}
        top, hz = max(w["top_hz"] for w in per.values()), [w["hz"] for w in per.values()]
        metrics |= {f"hz_min__{arm}": float(np.min(hz)), f"hz_max__{arm}": float(np.max(hz)),
                    f"hz_top__{arm}": round(top, 2)}  # fmt: skip
        summary[arm] = {"wirings": sorted(per), "goes_on": held, "share_all": share,
                        "lines": its, "means": means}  # fmt: skip
        judged[arm.replace("-", "_")] = {
            n: {f"h{at}": YES[v["is"]] for at, v in hours.items()} for n, hours in its.items()
        } | {"goes_on": {f"h{at}": YES[v] for at, v in held.items()}}
        print(f"\n{arm} ({len(per)} wirings): {held}  all in one wiring: {share}")
        print(f"  hz {np.min(hz)} to {np.max(hz)}, top {top:.1f}")
        for name, hours in its.items():
            said = (f"{at}h {v['is']} {v['read']}" for at, v in hours.items())
            print(f"  {name:13}", "  ".join(said))
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, check=True,
                            capture_output=True, text=True).stdout.strip()  # fmt: skip
    where = out.resolve().relative_to(ROOT) if out.resolve().is_relative_to(ROOT) else out
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "runtime-endurance",
        "agent": "claude-duet",
        "command": f"bash research/runtime-endurance/code/{script}.sh {where} && "
                   f"python research/runtime-endurance/code/judge7.py {where} {script}",
        "commit": commit,
        "seeds": sorted({w for per in got.values() for w in per}),
        "config": {"arms": sorted(got)},
        "metrics": metrics,
        "raw": [f"{where}/lives"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }  # fmt: skip
    for name, what in (("result", result), ("summary", summary), ("judged", judged)):
        (out / f"{name}.json").write_text(json.dumps(what, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
