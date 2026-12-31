"""Experiment 4 summed up: result.json, summary.json and the lines of notes/exp4_plan_20261231.md.

python research/runtime-endurance/code/judge4.py research/runtime-endurance/results/exp4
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
from again import lasting
from day import World
from judge2 import ci
from judge3 import HOURS, lines, numbers
from life import ROOT

MAIN, EAR = "refill-ear-best", "refill-ear"


def heard(row: dict[str, Any], sets: list[Any], s: Any) -> dict[str, float]:
    """Share of the pairs with a Spark, not held back, that listens to exactly the three places
    of the cue and foretells exactly the three that follow now; ``_off``: the other continuation's
    is there too, held back."""
    ears = {(tuple(a), tuple(b), held) for a, b, held in row["ears"]}

    def share(which: Any, held: int) -> float:
        return float(np.mean([(tuple(sorted(c)), tuple(sorted(n)), held) in ears
                              for c, n in which]))  # fmt: skip

    now, other = sets[row["now"]], sets[1 - row["now"]]
    return {"ear_R": share(now, 0), "ear_R_off": share(other, 1), "ear_S": share(s, 0)}


def read(out: Path) -> dict[tuple[str, str], dict[int, dict[str, Any]]]:
    """(day, arm) -> wiring -> its mean over the hours of each part"""
    got: dict[tuple[str, str], dict[int, dict[str, Any]]] = {}
    for p in sorted((out / "lives").glob("*.json.gz")):
        x = json.loads(gzip.decompress(p.read_bytes()))
        rs, s = lasting(World(x["wiring"]), np.random.default_rng([x["wiring"], 4]))
        flat = {r["hour"]: numbers(r, 2) | heard(r, rs[:2], s) for r in x["hours"]}
        mine: dict[str, Any] = {"hz": x["hz"], "top_hz": x["top_hz"]}
        for part, hours in HOURS.items():
            mine[part] = {k: float(np.mean([flat[h][k] for h in hours])) for k in flat[1]}
        got.setdefault((x["how"] if x["wobble"] else "clean", x["arm"]), {})[x["wiring"]] = mine
    return got


def judge(got: dict[tuple[str, str], dict[int, Any]]) -> dict[str, Any]:
    # the same lines as experiment 3, measured against the ear that holds nobody back
    out = {f"H{k[1:]}": {a.replace("refill", EAR): b for a, b in v.items()}
           for k, v in lines(got["more", MAIN], got["more", EAR], turns=False).items()}  # fmt: skip
    clean, exact = got["clean", MAIN], got["clean", "refill-stay"]
    both = sorted(set(clean) & set(exact))
    d = ci([clean[w]["late"]["ten_first"] - exact[w]["late"]["ten_first"] for w in both])
    out["H10"] = {"clean, - refill-stay": d, "met": d[1] > -0.15}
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
        # no lines: the main form less this one, in the wirings both have
        both = sorted(set(per) & set(got.get((day, MAIN), {})))
        if arm != MAIN and both:
            here["main_minus"] = {
                k: ci([got[day, MAIN][w]["late"][k] - per[w]["late"][k] for w in both])
                for k in ("half_first", "ten_first", "gone_first", "gone_S_whole", "after_N_whole")
            }
            for k, v in here["main_minus"].items():
                keep(f"{k}__{day}__{MAIN}__minus__{arm}__late", v)
    judged = judge(got)
    for name, line in judged.items():
        print(f"{name:4}{'met    ' if line['met'] else 'NOT met'}",
              {k: v for k, v in line.items() if k != "met"})  # fmt: skip
        for k, v in line.items():
            if isinstance(v, list) and len(v) == 3:
                keep(f"{name}__{k}".replace("- ", "minus_").replace(", ", "_").replace(" ", "_"), v)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, check=True,
                            capture_output=True, text=True).stdout.strip()  # fmt: skip
    where = out.resolve().relative_to(ROOT) if out.resolve().is_relative_to(ROOT) else out
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "runtime-endurance",
        "agent": "claude-duet",
        "command": f"bash research/runtime-endurance/code/exp4.sh {where} && "
                   f"python research/runtime-endurance/code/judge4.py {where}",
        "commit": commit,
        "seeds": sorted({w for per in got.values() for w in per}),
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
