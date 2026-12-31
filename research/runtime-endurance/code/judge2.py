"""Experiment 2 summed up: result.json, summary.json and the lines of notes/exp2_plan_20261231.md.

python research/runtime-endurance/code/judge2.py research/runtime-endurance/results/exp2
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
from day import T95
from late import FORMS
from life import ROOT

PARTS = {"early": range(1, 7), "quiet": range(7, 13), "mid": range(13, 19), "late": range(19, 25)}
ENDS = ("one", "two", "rest", "back")


def ci(x: Any) -> list[float]:
    v = np.array(x, float)
    half = T95[len(v) - 1] * v.std(ddof=1) / len(v) ** 0.5 if len(v) > 1 else float("nan")
    return [round(float(q), 4) for q in (v.mean(), v.mean() - half, v.mean() + half)]


def numbers(row: dict[str, Any]) -> dict[str, float]:
    """One look, flat. ``first``: the rule of now minus the other one, early; ``whole``: the
    same over the whole time; ``now`` and ``other``: each of them over the whole time."""
    out = {"sparks": row["sparks"], "held": row["held"], "learn": row["learn"][1]}
    out |= {f"recall_{k}": v[1] for k, v in row["recall"].items()}
    out |= {f"first_{k}": v[0] for k, v in row["recall"].items()}
    if row["hour"] > 18:
        out["life_A2-A"] = row["recall"]["A2"][0] - row["recall"]["A"][0]
    for name, ends in (("fresh", ENDS), ("turn", ("two", "back"))):
        for end, (ne, nw, oe, ow) in zip(ends, row[name], strict=True):
            sign = 1 if end in ("two", "rest") else -1  # which of the two rules is that of now
            out[f"{name}_{end}_first"] = sign * (ne - oe)
            out[f"{name}_{end}_whole"] = sign * (nw - ow)
            out[f"{name}_{end}_now"], out[f"{name}_{end}_other"] = (nw, ow)[::sign]
    return out


def read(out: Path) -> dict[str, dict[int, dict[str, Any]]]:
    """arm -> wiring -> its mean over the hours of each part, and over the day"""
    got: dict[str, dict[int, dict[str, Any]]] = {}
    for p in sorted((out / "lives").glob("*.json.gz")):
        x = json.loads(gzip.decompress(p.read_bytes()))
        flat = {r["hour"]: numbers(r) for r in x["hours"]}
        mine: dict[str, Any] = {"hz": x["hz"], "top_hz": x["top_hz"]}
        for part, hours in PARTS.items():
            rows = [flat[h] for h in hours if h in flat]
            mine[part] = {k: float(np.mean([r[k] for r in rows])) for k in rows[-1]
                          if all(k in r for r in rows)} if rows else {}  # fmt: skip
        got.setdefault(x["arm"], {})[x["wiring"]] = mine
    return got


def lines(got: dict[str, dict[int, dict[str, Any]]], base: str, form: str) -> dict[str, Any]:
    f, b = got[form], got[base]
    both = sorted(set(f) & set(b))

    def of(arm: dict[int, Any], k: str, part: str) -> np.ndarray:
        return np.array([arm[w][part][k] for w in both])

    def day(arm: dict[int, Any], k: str) -> np.ndarray:
        return (of(arm, k, "early") + of(arm, k, "late")) / 2

    out: dict[str, Any] = {}
    for name, k in (("E1", "fresh_two_first"), ("E2", "fresh_back_first"),
                    ("E3", "fresh_rest_first")):  # fmt: skip
        out[name] = {p: ci(of(f, k, p)) for p in ("early", "late")}
        out[name]["met"] = all(v[1] > 0 for v in out[name].values())
    more = ci(day(f, "fresh_two_first") - day(b, "fresh_two_first"))
    out["E4"] = {f"- {base}": more, "met": more[1] > 0}
    lot = f"{base}-lot"
    if lot in got:
        few = sorted(set(both) & set(got[lot]))
        mine, theirs = ({i: g[w] for i, w in enumerate(few)} for g in (f, got[lot]))
        out["E4"]["- lot"] = ci(
            [
                np.mean(
                    [
                        mine[i][p]["fresh_two_first"] - theirs[i][p]["fresh_two_first"]
                        for p in ("early", "late")
                    ]
                )
                for i in range(len(few))
            ]
        )
        out["E4"]["met"] &= out["E4"]["- lot"][1] > 0
    kept = ci(day(f, "fresh_two_other") - day(b, "fresh_two_other"))
    out["E5"] = {f"- {base}": kept, "met": kept[1] > -0.15}
    learn, quiet = ci(of(f, "learn", "late")), ci(of(f, "recall_B", "quiet"))
    less = ci(day(f, "learn") - day(b, "learn"))
    out["E6"] = {"learn late": learn, f"learn - {base}": less, "B quiet": quiet,
                 "met": learn[1] > 0.25 and less[1] > -0.10 and quiet[1] > 0.10}  # fmt: skip
    hz = [x for w in both for x in f[w]["hz"]]
    top = max(f[w]["top_hz"] for w in both)
    out["E7"] = {"hz": [min(hz), max(hz)], "top": round(top, 1),
                 "met": min(hz) >= 1 and max(hz) <= 20 and top < 100}  # fmt: skip
    own = ci(of(f, "life_A2-A", "late"))
    out["E8"] = {"A2 - A": own, "met": own[1] > 0}
    aside = ci([np.mean([f[w][p]["first_B"] - b[w][p]["first_B"] for p in ("mid", "late")])
                for w in both])  # fmt: skip
    out["E9"] = {f"B - {base}": aside, "met": aside[1] > -0.10}
    return out


def main() -> None:
    out = Path(sys.argv[1])
    got = read(out)
    summary: dict[str, Any] = {}
    metrics: dict[str, float] = {}
    for arm, per in got.items():
        summary[arm] = {"wirings": sorted(per)}
        for part in PARTS:
            keys = next(iter(per.values()))[part]
            summary[arm][part] = {k: ci([per[w][part][k] for w in sorted(per)]) for k in keys}
            for k, (m, lo, hi) in summary[arm][part].items():
                metrics |= {f"{k}__{arm}__{part}": m, f"{k}__{arm}__{part}__lo": lo,
                            f"{k}__{arm}__{part}__hi": hi}  # fmt: skip
    judged = {
        form: lines(got, base, form)
        for base in ("full", "refill")
        for form in got
        if form.startswith(base) and base in got and "lot" not in form
    }
    for form, its in judged.items():
        for name, line in its.items():
            print(f"{form:12}{name} {'met    ' if line['met'] else 'NOT met'}",
                  {k: v for k, v in line.items() if k != "met"})  # fmt: skip
            for k, v in line.items():
                if isinstance(v, list) and len(v) == 3:
                    key = f"{name}__{form}__{k}".replace(" - ", "_minus_").replace("- ", "minus_")
                    key = key.replace(" ", "_")
                    metrics |= {key: v[0], f"{key}__lo": v[1], f"{key}__hi": v[2]}
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, check=True,
                            capture_output=True, text=True).stdout.strip()  # fmt: skip
    where = out.resolve().relative_to(ROOT) if out.resolve().is_relative_to(ROOT) else out
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "runtime-endurance",
        "agent": "claude-duet",
        "command": f"python research/runtime-endurance/code/relearn.py --out {where} && "
                   f"python research/runtime-endurance/code/judge2.py {where}",
        "commit": commit,
        "seeds": sorted({w for per in got.values() for w in per}),
        "config": {"arms": {k: str(FORMS[k]) for k in got}},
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
