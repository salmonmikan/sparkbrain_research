"""Do the fields come up more, or mix less? Looked at after the main run.

    python research/spontaneous-recall/code/unmixed_where.py --out DIR --root .../exp8/main
    python research/spontaneous-recall/code/unmixed_where.py --out DIR --root .../exp9/main \\
        --of longer   (or --root .../exp10/main --of topped)

Reads the raw.npz of unmixed.py, longer.py or topped.py; no field runs again. Over all fields of
each kind:

  both, clean        fields in which both orders come up; in which they do so unmixed
  clean_among_both   the second as a share of the first
  unmixed_among_up   of the orders that come up, the share with few mixed runs
  mixed_per_own      mixed runs for one run in a taught order
  one_unmixed        orders that come up unmixed, whatever the other order does

*_over_none (unmixed), *_rule and *_length (longer), *_over_learned and so on (topped): the
difference between two kinds per wiring, mean and t interval. clean_at_*: with another limit on
mixed runs per own run; clean_from_*: with another line for coming up. wirings_*: in how many
wirings a share is higher, lower and the same.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import late
import longer
import numpy as np
import topped
import unmixed
from late import UP, amount, order, two, two_recall

LIMITS, LINES = (0.25, 0.75, 1.0), (3, 12)


OF = {"unmixed": unmixed, "longer": longer, "topped": topped}


def fields(raw: dict[str, Any], of: Any = unmixed) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Per rule: own and mixed runs a minute, (field, order)."""
    own, mixed = late.per_minute(raw, of.ARMS)
    at = {m: [of.ARMS.index((p, m)) for p in two.PAIRS] for m in of.MODES}
    return {m: (own[x].reshape(-1, 2), mixed[x].reshape(-1, 2)) for m, x in at.items()}


def good(own: np.ndarray, mixed: np.ndarray, up: float = UP, limit: float = two_recall.CLEAN):
    """(field, order): comes up, and has few mixed runs."""
    return (own >= up) & (mixed <= limit * own)


def look(wirings: list[dict[str, Any]], of: Any = unmixed) -> dict[str, Any]:
    out: dict[str, Any] = {"wirings_read": len(wirings)}
    for m in of.MODES:
        own, mixed = (np.concatenate([w[m][i] for w in wirings]) for i in (0, 1))
        up, fine = own >= UP, good(own, mixed)
        found = {
            "both": up.all(1).mean(),
            "clean": fine.all(1).mean(),
            "clean_among_both": fine.all(1).sum() / max(up.all(1).sum(), 1),
            "unmixed_among_up": fine.sum() / max(up.sum(), 1),
            "mixed_per_own": mixed.sum() / max(own.sum(), 1),
            "one_unmixed": fine.mean(),
        }
        out |= {f"{k}_{m}": round(float(v), 4) for k, v in found.items()}

    def clean(up: float, limit: float) -> Any:
        return lambda own, mixed: good(own, mixed, up, limit).all(1).mean()

    shares = {"one_unmixed": lambda own, mixed: good(own, mixed).mean()}
    shares |= {f"clean_at_{c}": clean(UP, c) for c in LIMITS}
    shares |= {f"clean_from_{u}": clean(u, two_recall.CLEAN) for u in LINES}
    counted = {"clean": clean(UP, two_recall.CLEAN), "up": lambda own, _: (own >= UP).mean()}
    for name, (a, b) in getattr(of, "PAIRS", {"": ("two", "none")}).items():

        def gap(share: Any, a: str = a, b: str = b) -> np.ndarray:
            return np.array([share(*w[a]) - share(*w[b]) for w in wirings])

        # a pair named after a kind would overwrite that kind's own numbers
        tail = (f"_over_{name}" if name in of.MODES else f"_{name}") if name else "_over_none"
        out |= {f"{k}{tail}": amount.interval(gap(f), of.LEVEL) for k, f in shares.items()}
        for k, f in counted.items():
            d = gap(f)
            count = [int((d > 0).sum()), int((d < 0).sum()), int((d == 0).sum())]
            out[f"wirings_{k}" + (tail if name else "")] = count
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True, help="directory of the main run")
    p.add_argument("--of", choices=OF, default="unmixed", help="the experiment it is a run of")
    a = p.parse_args()
    of = OF[a.of]
    dirs = sorted(d.parent for d in a.root.glob("topology*/summary.json"))
    dirs = [d for d in dirs if json.loads((d / "summary.json").read_text())["usable"]]
    wirings = []
    for d in dirs:
        with np.load(d / "raw.npz") as z:
            wirings.append(fields(dict(z), of))
    a.out.mkdir(parents=True, exist_ok=True)
    shown = order.exp1.shown
    command = "python research/spontaneous-recall/code/unmixed_where.py"
    command += f" --out {shown(a.out)} --root {shown(a.root)}"
    command += "" if a.of == "unmixed" else f" --of {a.of}"
    config = {"up": UP, "clean": two_recall.CLEAN, "level": of.LEVEL}
    extra = {"theme": "spontaneous-recall", "command": command, "seeds": []}
    raw = [f"{shown(d)}/raw.npz" for d in dirs]
    order.record(a.out, look(wirings, of), extra | {"config": config, "raw": raw})


if __name__ == "__main__":
    main()
