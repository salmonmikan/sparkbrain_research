"""The pass lines of notes/exp2_plan_20261229.md, applied to the raw rows.

python research/rule-reversal/code/judge2.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from exp2 import quantities
from run import boot

HERE = Path(__file__).resolve().parents[1]
ENDS = ("2_160", "3_160")
Table = dict[str, dict[str, np.ndarray]]


def table(folder: Path) -> Table:
    """arm -> quantity -> one value per seed, in the order of the seeds."""
    with gzip.open(folder / "raw.jsonl.gz", "rt") as f:
        rows = sorted((json.loads(x) for x in f), key=lambda r: r["seed"])
    out: Table = {}
    for arm in dict.fromkeys(r["arm"] for r in rows):
        mine = [quantities(r) for r in rows if r["arm"] == arm]
        out[arm] = {k: np.array([m[k] for m in mine], float) for k in mine[0]}
    return out


def lines(long: Table, odd: Table) -> tuple[dict[str, bool], dict[str, list[float]]]:
    me, quiet = long["late"], long["quiet"]
    hidden = (quiet["old_lifted_2_160"] + quiet["new_lifted_3_160"]) / 2
    n = {
        **{f"{k}_{e}": boot(me[f"{k}_{e}"]) for k in ("old", "new", "first") for e in ENDS},
        "first_late-own": boot(me["first_ends"] - long["own"]["first_ends"]),
        "other_late-doubt": boot(me["other_ends"] - long["doubt"]["other_ends"]),
        "first_soon": boot(me["first_soon"]),
        "odd_first": boot(odd["late"]["first_steady"]),
        "odd_first_late-own": boot(odd["late"]["first_steady"] - odd["own"]["first_steady"]),
        "odd_first_late-hasty": boot(odd["late"]["first_steady"] - odd["hasty"]["first_steady"]),
        "does_both": boot(me["does_both"]),
        "does_both_own": boot(long["own"]["does_both"]),
        "quiet_other": boot(quiet["other_ends"]),
        "quiet_other_lifted": boot(hidden),
        "quiet_other_gain": boot(hidden - quiet["other_ends"]),
    }
    got = {
        "L1_both_kept": all(n[f"{k}_{e}"][0] >= 0.75 for k in ("old", "new") for e in ENDS),
        "L2_right_one_first": all(
            n[f"first_{e}"][0] >= 0.70 and n[f"first_{e}"][1] > 0.5 for e in ENDS
        )
        and n["first_late-own"][1] > 0,
        "L3_keeps_more_than_doubt": n["other_late-doubt"][1] > 0,
        "L4_after_three_rounds": n["first_soon"][0] >= 0.70,
        "L5_with_exceptions": n["odd_first"][0] >= 0.70 and n["odd_first_late-own"][1] > 0,
        "L6_small_steps_help": n["odd_first_late-hasty"][1] > 0,
        "L7_most_wirings": n["does_both"][0] > 0.5,
        "L8_quiet_hides_only": n["quiet_other_lifted"][0] >= 0.75 and n["quiet_other_gain"][1] > 0,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    blocks, numbers = {}, {}
    for b in ("a", "b"):
        parts = (table(a.results / f"exp2_{part}_{b}") for part in ("long", "odd"))
        blocks[b], numbers[b] = lines(*parts)
    both = {k: blocks["a"][k] and blocks["b"][k] for k in blocks["a"]}
    yes = all(v for k, v in both.items() if k[:2] in ("L1", "L2", "L3"))
    got = {"keeps_and_chooses": yes, "both_blocks": both, "blocks": blocks, "numbers": numbers}
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
