"""Experiment 3 summed up: result.json, summary.json and the lines of notes/exp3_plan_20261231.md.

python research/runtime-endurance/code/judge3.py research/runtime-endurance/results/exp3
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
from judge2 import ci
from life import ROOT

LOOKS = ("few", "half", "ten", "end", "after", "gone")
HOURS = {"young": range(3, 9), "mid": range(9, 17), "late": range(17, 25)}
TURNS = {"young": (7,), "late": (13, 19)}  # slow: the hours right after a change


def numbers(row: dict[str, Any], rules: int) -> dict[str, float]:
    out = {"sparks": float(row["sparks"]), "held": float(row["held"])}
    for at in LOOKS:
        *rs, s, new = row[at]
        others = [r for k, r in enumerate(rs[:rules]) if k != row["now"]]
        for part, name in enumerate(("first", "whole")):
            out[f"{at}_{name}"] = rs[row["now"]][part] - float(np.mean([r[part] for r in others]))
            out[f"{at}_S_{name}"], out[f"{at}_N_{name}"] = s[part], new[part]
        # not in the plan, looked at afterwards; in every hour of slow too
        out[f"{at}_every_ahead"] = float(rs[row["now"]][0] > max(r[0] for r in others))
        out[f"{at}_every_now"] = rs[row["now"]][1]
        out[f"{at}_every_other"] = float(np.mean([r[1] for r in others]))
    return out


def read(out: Path) -> dict[tuple[str, str], dict[int, dict[str, Any]]]:
    """(day, arm) -> wiring -> its mean over the hours of each part"""
    got: dict[tuple[str, str], dict[int, dict[str, Any]]] = {}
    for p in sorted((out / "lives").glob("*.json.gz")):
        x = json.loads(gzip.decompress(p.read_bytes()))
        rules = 3 if x["day"] == "three" else 2
        flat = {r["hour"]: numbers(r, rules) for r in x["hours"]}
        mine: dict[str, Any] = {"hz": x["hz"], "top_hz": x["top_hz"]}
        for part, hours in HOURS.items():
            turns = TURNS.get(part, hours) if x["day"] == "slow" else hours
            mine[part] = {}
            for k in flat[1]:
                every = k in ("sparks", "held") or any(x in k for x in ("_S_", "_N_", "_every_"))
                at = hours if every else turns
                mine[part][k] = float(np.mean([flat[h][k] for h in at]))
        got.setdefault((x["day"], x["arm"]), {})[x["wiring"]] = mine
    return got


def lines(f: dict[int, Any], b: dict[int, Any], *, turns: bool) -> dict[str, Any]:
    both = sorted(set(f) & set(b))

    def of(k: str, part: str = "late", arm: dict[int, Any] = f) -> np.ndarray:
        return np.array([arm[w][part][k] for w in both])

    def less(k: str) -> list[float]:
        return ci(of(k) - of(k, arm=b))

    out: dict[str, Any] = {}
    for name, k in (("G1", "ten_first"), ("G2", "half_first"), ("G3", "gone_first")):
        v = ci(of(k))
        out[name] = {k: v, "met": v[1] > 0}
    more = less("ten_first")
    out["G4"] = {"- refill": more, "met": more[1] > 0}
    slower = ci(of("half_first") - of("half_first", "young"))
    out["G5"] = {"late - young": slower, "met": slower[1] > -0.15}
    for name, k, least in (("G6", "gone_S_whole", 0.10), ("G7", "after_N_whole", 0.20)):
        v, d = ci(of(k)), less(k)
        out[name] = {k: v, "- refill": d, "met": v[1] > least and d[1] > -0.10}
    out["G8"] = {"met": True}
    for k in ("sparks",) if turns else ("sparks", "held"):
        # a wiring without one held back in the middle of the day has no ratio of its own
        late, mid = of(k), of(k, "mid")
        v = ci(late / np.maximum(mid, 1e-9)) if (mid > 0).all() else ci(late - mid)
        out["G8"][f"{k} {'ratio' if (mid > 0).all() else 'more'}"] = v
        out["G8"]["met"] &= v[2] < (1.10 if (mid > 0).all() else 0.0)
    hz = [x for w in both for x in f[w]["hz"]]
    top = max(f[w]["top_hz"] for w in both)
    out["G9"] = {"hz": [min(hz), max(hz)], "top": round(top, 1),
                 "met": min(hz) >= 1 and max(hz) <= 20 and top < 100}  # fmt: skip
    return out


def main() -> None:
    out = Path(sys.argv[1])
    got = read(out)
    summary: dict[str, Any] = {}
    metrics: dict[str, float] = {}
    judged: dict[str, Any] = {}
    for (day, arm), per in got.items():
        here = summary.setdefault(day, {})[arm] = {"wirings": sorted(per)}
        for part in HOURS:
            here[part] = {k: ci([per[w][part][k] for w in sorted(per)])
                          for k in next(iter(per.values()))[part]}  # fmt: skip
            for k, (m, lo, hi) in here[part].items():
                key = f"{k}__{day}__{arm}__{part}"
                metrics |= {key: m, f"{key}__lo": lo, f"{key}__hi": hi}
        if arm != "refill" and (day, "refill") in got:
            judged[f"{day} {arm}"] = lines(per, got[day, "refill"], turns=day == "slow")
    for form, its in judged.items():
        for name, line in its.items():
            print(f"{form:18}{name} {'met    ' if line['met'] else 'NOT met'}",
                  {k: v for k, v in line.items() if k != "met"})  # fmt: skip
            for k, v in line.items():
                if isinstance(v, list) and len(v) == 3:
                    key = f"{name}__{form} {k}".replace("- ", "minus_").replace(" ", "__")
                    metrics |= {key: v[0], f"{key}__lo": v[1], f"{key}__hi": v[2]}
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, check=True,
                            capture_output=True, text=True).stdout.strip()  # fmt: skip
    where = out.resolve().relative_to(ROOT) if out.resolve().is_relative_to(ROOT) else out
    wirings = sorted({w for per in got.values() for w in per})
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "runtime-endurance",
        "agent": "claude-duet",
        "command": f"python research/runtime-endurance/code/again.py --out {where} "
                   f"--wirings {' '.join(map(str, wirings))} && "
                   f"python research/runtime-endurance/code/judge3.py {where}",
        "commit": commit,
        "seeds": wirings,
        "config": {"days": sorted({d for d, _ in got}), "arms": sorted({a for _, a in got})},
        "metrics": metrics,
        "raw": [f"{where}/lives"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }  # fmt: skip
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    (out / "summary.json").write_text(
        json.dumps({"parts": summary, "lines": judged}, ensure_ascii=False, indent=1) + "\n"
    )


if __name__ == "__main__":
    main()
