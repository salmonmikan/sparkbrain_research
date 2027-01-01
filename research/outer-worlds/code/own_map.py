"""After experiments 4 and 5 (no lines; a look at their saved fields): how large is each
field's own map of direction preferences beside what the world writes into it?

For every saved field under ``first30``: the spread of the preferences over its cells, how alike
the maps of two fields on the same wiring are, each cell's incoming link direction (sum over its
incoming inner excitatory links of the grown weight, rightward positive) and how well that
predicts the cell's preference, and how much the side measure of preferences swings from field
to field. Used to plan experiment 6 (notes/exp6_plan_20270101.md).

    python research/outer-worlds/code/own_map.py --out research/outer-worlds/results/exp6
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import groups  # noqa: E402
import pilot  # noqa: E402
from field import net  # noqa: E402

RESULTS = HERE.parent / "results"
SETS = {"exp4": ("exp4/raw", (17300, 17332)), "exp5_age240": ("exp5/age240/raw", (17400, 17432)),
        "exp5_age960": ("exp5/age960/raw", (17400, 17432)),
        "exp5_age3840": ("exp5/age3840/raw", (17400, 17432))}  # fmt: skip
PAIRS = (("R", "L"), ("B", "S"), ("H", "B"), ("H", "S"), ("S", "N"))


def look(path: Path, seed: int) -> dict[str, Any]:
    raw, w = np.load(path), net(seed)
    inner, cols = raw["inner"], raw["xy"][:, 0]
    counts = np.concatenate([raw["half_a"].astype(float), raw["half_b"][0].astype(float)])
    rows = np.concatenate([raw["rows_a"], raw["rows_b"]])
    seen = inner[groups.judged(cols[inner])]
    among = (w.w > 0) & np.isin(w.src, inner) & np.isin(w.dst, inner)
    links = np.zeros(w.n)
    np.add.at(links, w.dst[among],
              raw["w"].astype(float)[among] * np.sign(cols[w.dst] - cols[w.src])[among])
    col = cols[seen]
    pref = groups.preference(counts, rows, cols)[seen]
    left = (col >= groups.LEFT_COLS[0]) & (col <= groups.LEFT_COLS[1])
    right = (col >= groups.RIGHT_COLS[0]) & (col <= groups.RIGHT_COLS[1])
    return {"pref": pref, "links": links[seen], "side": pref[left].mean() - pref[right].mean()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    def cell(values: Any) -> list[float]:
        return [round(v, 4) for v in pilot.interval(np.asarray(values, dtype=float))]

    def r(a: np.ndarray, b: np.ndarray) -> float:
        return float(np.corrcoef(a, b)[0, 1])

    table: dict[str, Any] = {}
    for name, (folder, (lo, hi)) in SETS.items():
        seeds = range(lo, hi)
        f = {wd: [look(RESULTS / folder / f"first30_seed{s}_{wd}.npz", s) for s in seeds]
             for wd in groups.WORLDS}  # fmt: skip
        for wd in groups.WORLDS:
            table[f"{name}__spread_of_preferences__{wd}"] = cell([x["pref"].std() for x in f[wd]])
            table[f"{name}__spread_of_link_direction__{wd}"] = cell(
                [x["links"].std() for x in f[wd]])
            table[f"{name}__links_predict_preference_r__{wd}"] = cell(
                [r(x["links"], x["pref"]) for x in f[wd]])
            table[f"{name}__side_swing_between_fields__{wd}"] = round(
                float(np.std([x["side"] for x in f[wd]], ddof=1)), 4)
        for a, b in PAIRS:
            both = list(zip(f[a], f[b], strict=True))
            table[f"{name}__maps_alike_r__{a}_{b}"] = cell(
                [r(x["pref"], y["pref"]) for x, y in both])
            table[f"{name}__link_direction__{a}_minus_{b}"] = cell(
                [(x["links"] - y["links"]).mean() for x, y in both])
            table[f"{name}__preference__{a}_minus_{b}"] = cell(
                [(x["pref"] - y["pref"]).mean() for x, y in both])
            table[f"{name}__preference_per_link_direction__{a}_{b}"] = cell(
                [np.polyfit(x["links"] - y["links"], x["pref"] - y["pref"], 1)[0] for x, y in both])
            table[f"{name}__side__{a}_minus_{b}"] = cell([x["side"] - y["side"] for x, y in both])
            table[f"{name}__side_swing_of_the_difference__{a}_minus_{b}"] = round(
                float(np.std([x["side"] - y["side"] for x, y in both], ddof=1)), 4)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "own_map.json").write_text(json.dumps(table, indent=1) + "\n")
    for k in ("spread_of_preferences__S", "spread_of_preferences__N", "maps_alike_r__S_N",
              "maps_alike_r__R_L", "preference__R_minus_L", "side__H_minus_S",
              "side_swing_of_the_difference__H_minus_S"):  # fmt: skip
        print(k, {n: table[f"{n}__{k}"] for n in SETS})


if __name__ == "__main__":
    main()
