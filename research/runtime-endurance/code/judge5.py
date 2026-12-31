"""Experiment 5 summed up: result.json, summary.json and the lines of notes/exp5_plan_20261231.md.

python research/runtime-endurance/code/judge5.py research/runtime-endurance/results/exp5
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
from day import World
from ever import lasting
from judge2 import ci
from judge3 import HOURS, LOOKS
from life import ROOT

OLD = {"last": range(1, 2), "recent": range(1, 4), "old": range(5, 9)}  # how many hours ago


def numbers(row: dict[str, Any]) -> dict[str, float]:
    """``first``: until the rest is due, ``whole``: the whole window. ``now`` is less the last
    three continuations. What is left of one that came k hours ago is less the one that comes in
    k hours: just as far from the present one, but never seen."""
    out = {"sparks": float(row["sparks"]), "held": float(row["held"])}
    now = row["now"]
    for at in LOOKS:
        *rs, s, new = row[at]
        for part, name in enumerate(("first", "whole")):
            got = [r[part] for r in rs]
            out[f"{at}_{name}"] = got[now] - float(np.mean([got[now - k] for k in OLD["recent"]]))
            out[f"{at}_S_{name}"], out[f"{at}_N_{name}"] = s[part], new[part]
            for which, ago in OLD.items():
                if now >= max(ago) and now + max(ago) < len(got):
                    left = float(np.mean([got[now - k] - got[now + k] for k in ago]))
                    out[f"{at}_{which}_{name}"] = left
    return out


def alive(row: dict[str, Any], rs: list[Any]) -> dict[str, float]:
    """Share of the pairs of each age whose own Spark (exactly its three places, exactly the
    three that followed) still lives."""
    there = {(tuple(a), tuple(b)) for a, b, _ in row["ears"]}
    out = {}
    for which, ago in {"now": range(1), **OLD}.items():
        its = [p for k in ago if row["now"] >= k for p in rs[row["now"] - k]]
        if row["now"] >= max(ago):
            hits = [(tuple(sorted(c)), tuple(sorted(n))) in there for c, n in its]
            out[f"alive_{which}"] = float(np.mean(hits))
    return out


def read(out: Path) -> dict[tuple[str, str], dict[int, dict[str, Any]]]:
    """(day, arm) -> wiring -> its mean over the hours of each part"""
    got: dict[tuple[str, str], dict[int, dict[str, Any]]] = {}
    for p in sorted((out / "lives").glob("*.json.gz")):
        x = json.loads(gzip.decompress(p.read_bytes()))
        rs, _ = lasting(World(x["wiring"]), np.random.default_rng([x["wiring"], 4]))
        flat = {r["hour"]: numbers(r) | alive(r, rs) for r in x["hours"]
                if r["now"] >= max(OLD["recent"])}  # fmt: skip
        mine: dict[str, Any] = {"hz": x["hz"], "top_hz": x["top_hz"]}
        for part, hours in HOURS.items():
            keys = {k for h in hours if h in flat for k in flat[h]}
            mine[part] = {k: float(np.mean([flat[h][k] for h in hours if k in flat.get(h, {})]))
                          for k in sorted(keys)}  # fmt: skip
        got.setdefault(("more" if x["wobble"] else "clean", x["arm"]), {})[x["wiring"]] = mine
    return got


def lines(f: dict[int, Any], b: dict[int, Any]) -> dict[str, Any]:
    """The main form against the one that holds nobody back, in the wirings both have."""
    both = sorted(set(f) & set(b))

    def of(k: str, part: str = "late", arm: dict[int, Any] = f) -> np.ndarray:
        return np.array([arm[w][part][k] for w in both])

    out: dict[str, Any] = {}
    for name, k in (("F1", "ten_first"), ("F2", "half_first"), ("F3", "gone_first")):
        v = ci(of(k))
        out[name] = {k: v, "met": v[1] > 0}
    more = ci(of("ten_first") - of("ten_first", arm=b))
    out["F4"] = {"- without": more, "met": more[1] > 0}
    slower = ci(of("half_first") - of("half_first", "young"))
    out["F5"] = {"late - young": slower, "met": slower[1] > -0.15}
    # what is left is small and noisy, so from hour 9 on, not only late
    out["F6"] = {k: ci((of(k) + of(k, "mid")) / 2) for k in ("alive_old", "gone_old_whole")}
    out["F6"]["met"] = all(v[2] < 0.10 for v in out["F6"].values())
    for name, k, least in (("F7", "gone_S_whole", 0.10), ("F8", "after_N_whole", 0.20)):
        v, d = ci(of(k)), ci(of(k) - of(k, arm=b))
        out[name] = {k: v, "- without": d, "met": v[1] > least and d[1] > -0.10}
    out["F9"] = {f"{k} ratio": ci(of(k) / of(k, "mid")) for k in ("sparks", "held")}
    out["F9"]["met"] = all(v[2] < 1.10 for v in out["F9"].values())
    hz = [x for w in both for x in f[w]["hz"]]
    top = max(f[w]["top_hz"] for w in both)
    out["F10"] = {"hz": [min(hz), max(hz)], "top": round(top, 1),
                  "met": min(hz) >= 1 and max(hz) <= 20 and top < 100}  # fmt: skip
    return out


def main() -> None:
    out = Path(sys.argv[1])
    got = read(out)
    summary: dict[str, Any] = {}
    metrics: dict[str, float] = {}

    def keep(key: str, v: list[float]) -> None:
        metrics.update({key: v[0], f"{key}__lo": v[1], f"{key}__hi": v[2]})

    for (day, arm), per in got.items():
        here = summary.setdefault(day, {})[arm] = {"wirings": sorted(per)}
        for part in HOURS:
            here[part] = {k: ci([per[w][part][k] for w in sorted(per)])
                          for k in next(iter(per.values()))[part]}  # fmt: skip
            for k, v in here[part].items():
                keep(f"{k}__{day}__{arm}__{part}", v)
    judged = {}
    for day, main_arm, without in (("clean", "refill-stay", "refill"),
                                   ("more", "refill-ear-best", "refill-ear")):  # fmt: skip
        if (day, main_arm) not in got or (day, without) not in got:
            continue
        judged[day] = lines(got[day, main_arm], got[day, without])
        for name, line in judged[day].items():
            print(f"{day:6}{name:4}{'met    ' if line['met'] else 'NOT met'}",
                  {k: v for k, v in line.items() if k != "met"})  # fmt: skip
            for k, v in line.items():
                if isinstance(v, list) and len(v) == 3:
                    keep(f"{name}__{day}__{k}".replace("- ", "minus_").replace(" ", "_"), v)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, check=True,
                            capture_output=True, text=True).stdout.strip()  # fmt: skip
    where = out.resolve().relative_to(ROOT) if out.resolve().is_relative_to(ROOT) else out
    wirings = sorted({w for per in got.values() for w in per})
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "runtime-endurance",
        "agent": "claude-duet",
        "command": f"bash research/runtime-endurance/code/exp5.sh {where} && "
                   f"python research/runtime-endurance/code/judge5.py {where}",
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
