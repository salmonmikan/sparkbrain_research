"""Numbers of experiment 8 looked at after the run (no lines were set for them).

    python code/exp8_compare.py        (from research/spark-differentiation)

Is the young used more or less than without quieting, how far does one twin stand in for the
other, how many wirings go the same way, and what decides which of a pair becomes which: being
the elder, the order of the experiences, or the chance of that one life? On which side does the
answer change when the young are silent? Does the field without quieting repeat experiment 7?
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import exp7  # noqa: E402
from exp4 import cross  # noqa: E402
from exp7 import CASES, SIGN  # noqa: E402
from exp8 import FIELDS, YOUNG, draws  # noqa: E402

MORE = ("lost_young", "lost_young_alone", "lost_twins", "split_alone", "out_young", "out_elder")
PAIRS = (("rival", "kept"), ("rival", "other"), ("other", "kept"))


def gaps(raw: dict[str, np.ndarray], t: int) -> dict[str, float]:
    """Elder minus young in one wiring. ``all``: the whole squared difference. ``again``: what
    another draw of noise gives again after the same experiences. ``always``: what is there
    whatever the experiences. ``first`` / ``second``: what turns round with that experience."""
    out = {}
    for c in CASES:
        for g in YOUNG:
            a, b = (raw[f"roles_{k}_{g}_{c}"][t] for k in ("elder", "young"))
            gap = a - b  # seeds x lives x labs x units x roles
            one, two = gap[:, :, 0], gap[:, :, 1]
            out[f"all_{g}_{c}"] = float((one * two).mean())
            x = gap.mean(2)
            out[f"again_{g}_{c}"] = float(
                np.mean([cross(x[:, i], x[:, i]) for i in range(x.shape[1])]))  # fmt: skip
            m = x.mean(1)
            out[f"always_{g}_{c}"] = float(np.mean(cross(m, m)))
            for name, sign in SIGN.items():
                v = np.moveaxis(x, 1, -1) @ sign / len(sign)
                out[f"{name}_{g}_{c}"] = float(np.mean(cross(v, v)))
    return out


def sides(raw: dict[str, np.ndarray], tag: str) -> dict[str, np.ndarray]:
    """What the answer to one place loses without a group, per wiring, in the lives LR and RL: on
    the side of the first experience only, and on the side of the second only."""
    c = raw[f"cut_{tag}"].mean(1)  # wirings x lives x (left, right, both again without)
    lost = c[..., :2] - c[..., 2:4]
    return {"first": (lost[:, 1, 0] + lost[:, 2, 1]) / 2, "whole": c[..., :2].mean((1, 2)),
            "second": (lost[:, 1, 1] + lost[:, 2, 0]) / 2}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", type=Path, default=HERE.parent / "results" / "exp8")
    args = ap.parse_args()
    raw = {k: v.astype(float) for k, v in np.load(args.dir / "raw.npz").items()}
    _, b, r = draws(raw)
    n = len(b)
    idx = np.random.default_rng(8).integers(0, n, (4000, n))
    idx = np.concatenate([np.arange(n)[None], idx])
    m: dict[str, float] = {}

    def put(name: str, x: np.ndarray) -> None:
        low, high = np.quantile(x[1:], [0.025, 0.975])
        m[name], m[f"{name}_low"], m[f"{name}_high"] = float(x[0]), float(low), float(high)
        print(f"{name:56s} {m[name]:.3f} [{low:.3f}, {high:.3f}]")

    def count(name: str, hits: list[bool]) -> None:
        m[f"wirings_{name}"] = float(sum(hits))
        print(f"{name}: {sum(hits)} of {len(hits)} wirings")

    rows = [gaps(raw, t) for t in range(n)]
    gap = {k: np.array([v[k] for v in rows])[idx].mean(1) for k in rows[0]}
    for c in CASES:
        for x in MORE:
            for p, q in PAIRS:
                put(f"{x}_{p}_minus_{q}_{c}", r[f"{x}_{p}_{c}"] - r[f"{x}_{q}_{c}"])
        for g in YOUNG:
            put(f"shared_{g}_{c}", r[f"lost_twins_{g}_{c}"] - r[f"lost_elder_{g}_{c}"]
                - r[f"lost_young_{g}_{c}"])  # fmt: skip
            for x in ("again", "always", "first", "second"):
                put(f"gap_{x}_{g}_{c}", gap[f"{x}_{g}_{c}"] / gap[f"all_{g}_{c}"])
            for t in ("", "_alone"):
                count(f"young{t}_lean_to_the_second_{g}_{c}",
                      [v[f"lost_second_young{t}_{g}_{c}"] > v[f"lost_first_young{t}_{g}_{c}"]
                       for v in b])  # fmt: skip
            count(f"field_uses_young_{g}_{c}", [v[f"lost_young_{g}_{c}"] > 0 for v in b])
        for g in FIELDS:
            count(f"elder_lean_to_the_first_{g}_{c}",
                  [v[f"lost_first_elder_{g}_{c}"] > v[f"lost_second_elder_{g}_{c}"]
                   for v in b])  # fmt: skip
        for g in ("kept", "other"):
            tag = f"{g}_minus_{'kept' if g == 'other' else 'none'}_{c}"
            for x in ("split", "turn_elder", "turn_young", "apart", "leans_first_elder"):
                if f"{x}_{tag}" in r:
                    put(f"{x}_{tag}", r[f"{x}_{tag}"])
        for g in FIELDS:
            for k in ("elder", "young") if g in YOUNG else ("elder",):
                v = {x: y[idx].mean(1) for x, y in sides(raw, f"{k}_{g}_{c}").items()}
                for x in SIGN:
                    put(f"lost_on_{x}_side_{k}_{g}_{c}", v[x] / v["whole"])
        # experiment 7's own way of counting, its 24 wirings and these 24 together
        before = np.load(HERE.parent / "results" / "exp7" / "raw.npz")
        _, old, _ = exp7.draws({k: before[k].astype(float) for k in before.files})
        for k in ("elder", "young"):
            rows = [(v[f"lost_first_{x}"] - v[f"lost_second_{x}"], v[f"whole_{x}"])
                    for part, x in ((old, f"{k}_kept_{c}"), (b, f"all_{k}_kept_{c}"))
                    for v in part]  # fmt: skip
            both = np.array(rows)
            pick = np.random.default_rng(8).integers(0, len(both), (4000, len(both)))
            v = both[np.concatenate([np.arange(len(both))[None], pick])].mean(1)
            put(f"turn_all_{k}_kept_experiments_7_and_8_{c}", v[:, 0] / v[:, 1])
    (args.dir / "compare.json").write_text(json.dumps(m, indent=1) + "\n")


if __name__ == "__main__":
    main()
