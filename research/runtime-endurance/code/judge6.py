"""Experiment 6 summed up: result.json, summary.json and the lines of measures_20261231.md.

    python research/runtime-endurance/code/judge6.py research/runtime-endurance/results/exp6

The lines are those of research/day-long-plan/notes for the memory of what follows what, with
98.75 % intervals over wirings; notes/exp6_plan_20270101.md says which hour each one is read in.
"""

from __future__ import annotations

import datetime as dt
import gzip
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
from life import ROOT

TIMES = (1, 2, 6, 12, 18, 24)
HOUR_AFTER = {2: (0,), 6: (3, 4), 12: (9, 10), 24: (22, 23)}  # the N of these hours, 1 h later
# visits of R: to a continuation never seen, and back to the first one
TURNS = {2: ((1,), (2,)), 6: ((1, 3), (2, 4)), 12: ((7, 9), (6, 8)), 24: ((13, 15), (12, 14))}
LONG = {12: 1, 18: 2, 24: 3}  # M1, M2, M3


def t_at(df: int, inside: float = 0.9875) -> float:
    """Student's t that has the share ``inside`` between -t and t"""
    x = np.linspace(0, 60, 600_001)
    log_c = math.lgamma((df + 1) / 2) - math.lgamma(df / 2) - 0.5 * math.log(df * math.pi)
    y = np.exp(log_c - (df + 1) / 2 * np.log1p(x**2 / df))
    area = np.concatenate([[0], np.cumsum((y[1:] + y[:-1]) / 2) * (x[1] - x[0])])
    return float(x[np.searchsorted(area, inside / 2)])


def ci(x: Any) -> list[float]:
    v = np.array(x, float)
    half = t_at(len(v) - 1) * v.std(ddof=1) / len(v) ** 0.5 if len(v) > 1 else float("nan")
    return [round(float(q), 4) for q in (v.mean(), v.mean() - half, v.mean() + half)]


def numbers(x: dict[str, Any]) -> dict[str, float]:
    """One life, flat: ``word__hour``. Above 0 is good, but for ``forget`` and ``grows``."""
    rows, out = x["hours"], {}
    whole = 1
    for at in TIMES:
        if "learn" in rows[at - 1]:
            here, newborn, untaught = (v[whole] for v in rows[at - 1]["learn"])
            out |= {
                f"learn__{at}": here - newborn / 2,
                f"learned__{at}": here,
                f"newborn__{at}": newborn,
                f"untaught__{at}": untaught - newborn / 2,
            }
        if at in HOUR_AFTER:
            now = float(np.mean([rows[h]["after"][1][whole] for h in HOUR_AFTER[at]]))
            later = float(np.mean([rows[h + 1]["after"][2][whole] for h in HOUR_AFTER[at]]))
            out |= {f"hour__{at}": later - now / 2, f"N_now__{at}": now, f"N_1h__{at}": later}
        if at in TURNS:
            by_turn = {r["turn"]: r for r in rows if "turn" in r}
            for name, turns in zip(("new", "back"), TURNS[at], strict=True):
                for look in ("ten", "before"):
                    more = np.mean([np.subtract(*by_turn[t][look]) for t in turns], axis=0)
                    out[f"{name}_{look}__{at}"] = float(more[whole])
                    out[f"{name}_{look}_first__{at}"] = float(more[0])
        if at in LONG:
            r = next(r for r in rows if "M_6h" in r and r["hour"] == {12: 11, 18: 17, 24: 24}[at])
            m, t = r["M_6h"][whole], r["T_6h"][whole]
            out |= {f"six__{at}": m, f"forget__{at}": t - m / 2, f"T_6h__{at}": t}
    for k in ("sparks", "links"):
        late, mid = (np.mean([rows[h][k] for h in range(a, a + 6)]) for a in (18, 6))
        out |= {f"{k}_grows__24": float(late / mid), f"{k}__24": float(late)}
    return out


def read(out: Path) -> dict[tuple[str, str], dict[int, dict[str, Any]]]:
    got: dict[tuple[str, str], dict[int, dict[str, Any]]] = {}
    for p in sorted((out / "lives").glob("*.json.gz")):
        x = json.loads(gzip.decompress(p.read_bytes()))
        day = "more" if x["wobble"] else "clean"
        mine = {"hz": x["hz"], "top_hz": x["top_hz"], "of": numbers(x)}
        got.setdefault((day, x["arm"]), {})[x["wiring"]] = mine
    return got


def word(v: list[float], line: float = 0.0, *, above: bool = True) -> str:
    """yes (the whole interval on the good side), no (all on the other side) or open"""
    good, bad = v[1] > line, v[2] < line
    if not above:
        good, bad = bad, good
    return "yes" if good else "no" if bad else "open"


def lines(per: dict[int, dict[str, Any]]) -> dict[str, Any]:
    """line -> hour -> what was read and whether it is met"""
    of = {k: ci([w["of"][k] for w in per.values()]) for k in next(iter(per.values()))["of"]}
    out: dict[str, Any] = {}
    for at in TIMES:
        its = {"learn": ("learn", 0.0, True), "hour": ("hour", 0.0, True),
               "six": ("six", 0.0, True), "forget": ("forget", 0.0, False),
               "sparks": ("sparks_grows", 1.1, False), "links": ("links_grows", 1.1, False),
               "new": ("new_ten", 0.0, True), "back": ("back_ten", 0.0, True)}  # fmt: skip
        for name, (k, line, above) in its.items():
            if (v := of.get(f"{k}__{at}")) is not None:
                out.setdefault(name, {})[at] = {"read": v, "is": word(v, line, above=above)}
    hz = [h for w in per.values() for h in w["hz"]]
    top = max(w["top_hz"] for w in per.values())
    fine = min(hz) >= 1 and max(hz) <= 20 and top < 100
    out["active"] = {24: {"read": [min(hz), max(hz), round(top, 1)], "is": "yes" if fine else "no"}}
    return out


YES = {"yes": True, "no": False, "open": None}  # as tools/claims.py reads a line


def verdicts(summary: dict[str, Any]) -> dict[str, Any]:
    """day -> arm -> line -> hour -> met (true), on the other side (false) or open (null)"""
    out: dict[str, Any] = {}
    for day, arms in summary.items():
        for arm, one in arms.items():
            its = {n: {f"h{at}": YES[v["is"]] for at, v in hours.items()}
                   for n, hours in one["lines"].items()}  # fmt: skip
            its["goes_on"] = {f"h{at}": YES[v] for at, v in one["goes_on"].items()}
            out.setdefault(day, {})[arm.replace("-", "_")] = its
    return out


def everything(one: dict[str, Any], at: int) -> bool:
    """Does this one life have all that is read at this hour on the good side?"""
    of = one["of"]
    good = [of[f"{k}__{at}"] > 0 for k in ("learn", "hour", "six", "new_ten", "back_ten")
            if f"{k}__{at}" in of]  # fmt: skip
    good += [of[f"forget__{at}"] < 0] if f"forget__{at}" in of else []
    good += [of[f"{k}_grows__{at}"] < 1.1 for k in ("sparks", "links") if f"{k}_grows__{at}" in of]
    until = one["hz"][: 6 * at]  # every 10 minutes
    return all(good) and min(until) >= 1 and max(until) <= 20 and one["top_hz"] < 100


def main() -> None:
    out = Path(sys.argv[1])
    got = read(out)
    summary: dict[str, Any] = {}
    metrics: dict[str, float] = {}

    def keep(key: str, v: list[float]) -> None:
        metrics.update({key: v[0], f"{key}__lo": v[1], f"{key}__hi": v[2]})

    for (day, arm), per in got.items():
        judged = lines(per)
        held = {}
        for at in TIMES:
            its = {n: v[at]["is"] for n, v in judged.items() if at in v}
            held[at] = "no" if "no" in its.values() else "open" if "open" in its.values() else "yes"
        share = {at: round(float(np.mean([everything(w, at) for w in per.values()])), 3)
                 for at in TIMES}  # fmt: skip
        keys = next(iter(per.values()))["of"]
        means = {k: ci([w["of"][k] for w in per.values()]) for k in keys}
        for k, v in means.items():
            keep(f"{k}__{day}__{arm}", v)
        for at in TIMES:
            metrics[f"share_all__{at}__{day}__{arm}"] = share[at]
        summary.setdefault(day, {})[arm] = {
            "wirings": sorted(per), "goes_on": held, "share_all": share, "lines": judged,
            "means": means}  # fmt: skip
        print(f"\n{day} {arm} ({len(per)} wirings): {held}  all in one life: {share}")
        for name, its in judged.items():
            print(f"  {name:7}", "  ".join(f"{at}h {v['is']} {v['read']}" for at, v in its.items()))
        print("  frozen ", {k: v for k, v in means.items()
                            if k.startswith(("new_before__", "back_before__"))})  # fmt: skip
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, check=True,
                            capture_output=True, text=True).stdout.strip()  # fmt: skip
    where = out.resolve().relative_to(ROOT) if out.resolve().is_relative_to(ROOT) else out
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "runtime-endurance",
        "agent": "claude-duet",
        "command": f"bash research/runtime-endurance/code/exp6.sh {where} && "
                   f"python research/runtime-endurance/code/judge6.py {where}",
        "commit": commit,
        "seeds": sorted({w for per in got.values() for w in per}),
        "config": {"days": sorted({d for d, _ in got}), "arms": sorted({a for _, a in got})},
        "metrics": metrics,
        "raw": [f"{where}/lives"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }  # fmt: skip
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
    (out / "judged.json").write_text(json.dumps(verdicts(summary), indent=1) + "\n")


if __name__ == "__main__":
    main()
