"""Counted after the fact for notes/exp3_20261229.md: which part of "does all" fails, and what
hearing the wrong scene does to the rule of the scene that is away (``back``).

python research/rule-reversal/code/look3.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any

import numpy as np
from exp3 import quantities
from judge2 import HERE, Table
from judge3 import lines, table


def look(mixed: Table, back: Table) -> dict[str, dict[str, float]]:
    out = {}
    for name, part, at in (
        ("mixed", mixed, "end"),
        ("back", back, "160"),
        ("back_end", back, "end"),
    ):
        for arm, q in part.items():
            kept = q[f"both_{at}"] > 0.5
            right = np.minimum(q[f"first0_{at}"], q[f"first1_{at}"]) > 0.5
            out[f"{name}_{arm}"] = {
                "wirings": len(kept),
                "both_kept_in_both_scenes": int(kept.sum()),
                "right_one_first_in_both_scenes": int(right.sum()),
                "does_all": int((kept & right).sum()),
                "scene_heard_least": float(q[f"right_{at}"].min()),
                "scene_stood_in_life_least": float(q["stood"].min()),
                "scene_stood_in_life": float(q["stood"].mean()),
                "sparks_alive": float(q[f"alive_{at}"].mean()),
                "hz": float(q["hz"].mean()),
                "hz_most_in_a_second": float(q["max_hz"].max()),
            }
    return out


def read(folder: Path) -> list[dict[str, Any]]:
    with gzip.open(folder / "raw.jsonl.gz", "rt") as f:
        return [json.loads(line) for line in f]


def misheard(rows: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """Per wiring: in how many of its 80 visits to the other scene did the scene that is away
    stand instead (most of the visit), and is its rest still first when it comes back? Scene 0 is
    away in visits 80-159 and tested at 160, scene 1 in 160-239 and tested at the end."""
    pairs = []
    for row in rows:
        if row["arm"] == "scene":
            stood = np.array(row["stood"]).reshape(len(row["where"]), -1).mean(1)
            q = quantities(row)
            pairs.append((int((stood[80:160] < 0.5).sum()), q["first0_160"]))
            pairs.append((int((stood[160:] < 0.5).sum()), q["first1_end"]))
    wrong, first = np.array(pairs).T
    out = {}
    for name, low, high in (("never", 0, 0), ("once_or_twice", 1, 2), ("three_or_more", 3, 80)):
        k = (wrong >= low) & (wrong <= high)
        out[name] = {"times": int(k.sum()), "first": float(first[k].mean()) if k.any() else -1.0}
    return out


def with_older(results: Path, b: str) -> dict[str, Any]:
    """The same pass lines with ``older`` in place of ``scene`` (same seeds, not in the plan)."""
    tables = []
    for part in ("mixed", "back"):
        others = table(results / f"exp3_{part}_{b}")
        tables.append(others | {"scene": table(results / f"exp3_older_{part}_{b}")["older"]})
    met, numbers = lines(*tables)
    keep = ("here_end", "other_end", "first_end", "first_end_60000", "first_16", "does_all_end",
            "back_scene", "back_scene-late")  # fmt: skip
    return {"lines": met, "numbers": {k: numbers[k] for k in keep}}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    got: dict[str, Any] = {}
    for b in ("a", "b"):
        got[b] = look(*(table(a.results / f"exp3_{part}_{b}") for part in ("mixed", "back")))
        got[b]["misheard_while_away"] = misheard(read(a.results / f"exp3_back_{b}"))
        got[b]["older_instead_of_scene"] = with_older(a.results, b)
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
