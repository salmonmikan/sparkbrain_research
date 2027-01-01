"""Experiment 8, looked at after the run (no lines): the same tables without the wirings in
which the measure has nothing to divide by.

The silencing test gives the fall of the rest of the field's answer as a share of that answer
with nothing silenced. In one field of the main run the rest hardly answers at all (0.1-0.3
spikes per trial: six units in a corner ring by themselves and keep everything else quiet), so
that share is not a number one can read (-64 and -120), and it alone moves the mean over the 32
wirings. Here a wiring is left out, per rule, when in any of its six fields the rest answers
less than ANSWERS_AT_LEAST spikes per trial to either kind with nothing silenced. The threshold
was set after seeing the run; the lines of the plan are judged in results/exp8 as written.

    python research/outer-worlds/code/mixed_after.py --out research/outer-worlds/results/exp8_after
"""

from __future__ import annotations

import argparse
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import mixed
import numpy as np
import place

HERE = Path(__file__).resolve().parent
MAIN = HERE.parent / "results" / "exp8"
ANSWERS_AT_LEAST = 5.0  # spikes per trial, the rest of the field, nothing silenced


def rest_answers(path: Path) -> float:
    """The smaller of the rest's mean answers to the two kinds, nothing silenced."""
    raw = np.load(path)
    answer = raw["half_b"][0][:, raw["set_rest"]].astype(float).sum(1)
    kind = raw["rows_b"][:, 0]
    return float(min(answer[kind == 0].mean(), answer[kind == 1].mean()))


def left_out(raw_dir: Path, at_least: float = ANSWERS_AT_LEAST) -> dict[str, dict[str, float]]:
    """Per rule: the wirings left out and the smallest answer that put them out."""
    out: dict[str, dict[str, float]] = {}
    for path in sorted(raw_dir.glob("*.npz")):
        rule, seed, _ = place.tag(str(path))
        got = rest_answers(path)
        if got < at_least:
            was = out.setdefault(rule, {}).get(str(seed), got)
            out[rule][str(seed)] = round(min(was, got), 3)
    return out


def where(path: Path) -> str:
    """A place as written in the record: from the top of the repository when it is inside it."""
    top, full = HERE.parents[2], path.resolve()
    return full.relative_to(top).as_posix() if full.is_relative_to(top) else str(full)


def command_for(main_dir: Path) -> str:
    """The command that makes this table again, from the same run it was made from."""
    base = f"python research/{mixed.THEME}/code/mixed_after.py --out {{out}}"
    return base if main_dir.resolve() == MAIN.resolve() else f"{base} --main {where(main_dir)}"


def without(per: dict, out: dict[str, dict[str, float]]) -> dict:
    return {r: {wd: {s: v for s, v in by.items() if s not in out.get(r, {})}
                for wd, by in worlds.items()} for r, worlds in per.items()}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--main", default=str(MAIN))
    args = ap.parse_args()
    main_dir, out = Path(args.main), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    per = json.loads((main_dir / "summary.json").read_text())
    gone = left_out(main_dir / "raw")
    judged = {}
    for rule in per:  # judged per rule: the rules keep different wirings
        one = mixed.judge(without({rule: per[rule]}, gone))
        judged.setdefault("lines", {})[rule] = one["lines"][rule]
        judged.setdefault("mean_low_high", {}).update(one["mean_low_high"])
    judged["left_out"] = gone
    judged["kept"] = {r: len(per[r]["T"]) - len(gone.get(r, {})) for r in per}
    (out / "judged.json").write_text(json.dumps(judged, indent=1) + "\n")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True, cwd=HERE).stdout.strip()  # fmt: skip
    result = {
        "schema": "sparkbrain-result/1", "theme": mixed.THEME,
        "task": "exp8_without_the_fields_that_hardly_answer", "agent": "claude-duet",
        "command": command_for(main_dir),
        "commit": commit, "seeds": sorted(int(s) for s in per[next(iter(per))]["T"]),
        "config": {"answers_at_least": ANSWERS_AT_LEAST, "left_out": gone,
                   "kept": judged["kept"], "from": where(main_dir)},
        "metrics": {k: v[0] for k, v in judged["mean_low_high"].items()},
        "raw": json.loads((main_dir / "result.json").read_text())["raw"],
        "created": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
    }  # fmt: skip
    (out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({"left_out": gone, "kept": judged["kept"], "lines": judged["lines"]},
                     indent=1))  # fmt: skip


if __name__ == "__main__":
    main()
