"""After the fact, not in the plan: why did the score of predict.py miss on new wirings?

    python research/assembly-chain/code/predict_why.py --out DIR --before ROOT --after ROOT2

half_gain    rank correlation of the gain between two halves of the lives (mean of 200 splits),
             and what that gives for all lives (Spearman-Brown). A gain that does not repeat
             could not be told in advance by anything.
half_carry   the same for carry
again_carry  carry from the survey's lives against carry from the taught wirings' other lives
same_score   the score of predict.py with carry read from the same lives as the gain
kept         of the directions that chain (gain >= CHAINS), how many have a gain above 0 in both
             the even and the odd lives
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import order
import predict
import relay

SPLITS = 200


def lives(d: Path) -> dict[str, dict[str, np.ndarray]]:
    """Per life: relay taught minus reverse, and carry before learning."""
    with np.load(d / "raw.npz") as z:
        raw = dict(z)
    on = relay.came_on(raw)
    who, out = relay.places(on[0])["place_assembly"], {}
    for near, far in (("L", "R"), ("R", "L")):
        poke, rate = order.POKES.index(near), []
        for arm in relay.WAYS[near][:2]:
            x = on[relay.ARMS.index(arm), :, poke]
            flat = x.reshape(-1, *x.shape[2:])
            hit = relay.relayed(flat, who[near], who["M"], who[far])
            rate.append(np.asarray(hit, float).reshape(x.shape[:2]).mean(1))
        first = on[0][:, poke][:, :, who["M"], : predict.CARRY_MS].any(-1).mean(1)
        out[near + far] = {"gain": rate[0] - rate[1], "carry": first}
    return out


def halves(x: np.ndarray) -> list[float]:
    """x is (direction, life). Mean rank correlation between halves, and corrected to all."""
    rng, got = np.random.default_rng(0), []
    n = x.shape[1]
    for _ in range(SPLITS):
        i = rng.permutation(n)
        got.append(predict.spearman(x[:, i[: n // 2]].mean(1), x[:, i[n // 2 :]].mean(1)))
    r = float(np.mean(got))
    return [round(r, 4), round(2 * r / (1 + r), 4)]


def build(before: Path, after: Path) -> dict[str, Any]:
    rows = predict.build(before, after)["detail"]["rows"]
    by = {t: lives(after / f"topology{t}") for t in sorted({r["topology"] for r in rows})}
    got = [by[r["topology"]][r["way"]] for r in rows]
    gain, carry = (np.stack([g[k] for g in got]) for k in ("gain", "carry"))
    if not np.allclose(gain.mean(1), [r["gain"] for r in rows], atol=1e-3):
        raise SystemExit("gain per life does not add up to the gain in predict.py")
    first = [r["carry"] for r in rows]
    again = predict.scored(
        [r | {"carry": float(c)} for r, c in zip(rows, carry.mean(1), strict=True)]
    )
    chains = gain.mean(1) >= predict.CHAINS
    return {
        "directions": len(rows),
        "half_gain": halves(gain),
        "half_carry": halves(carry),
        "again_carry": round(predict.spearman(first, carry.mean(1)), 4),
        "same_carry": round(predict.spearman(carry.mean(1), gain.mean(1)), 4),
        "same_score": round(predict.spearman([r["score"] for r in again], gain.mean(1)), 4),
        "chaining": int(chains.sum()),
        "kept": int(((gain[:, ::2].mean(1) > 0) & (gain[:, 1::2].mean(1) > 0) & chains).sum()),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--before", type=Path, required=True)
    p.add_argument("--after", type=Path, required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    summary, shown = build(a.before, a.after), order.exp1.shown
    config = {"before": shown(a.before), "after": shown(a.after), "splits": SPLITS}
    command = f"python research/assembly-chain/code/predict_why.py --out {shown(a.out)}"
    command += f" --before {config['before']} --after {config['after']}"
    raw = [f"{shown(d)}/raw.npz" for d in sorted(a.after.glob("topology*"))]
    seeds = json.loads((a.after / Path(raw[0]).parent.name / "result.json").read_text())["seeds"]
    order.record(a.out, summary, {"command": command, "seeds": seeds, "config": config, "raw": raw})
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
