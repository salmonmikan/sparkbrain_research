"""Looked at after experiment 11, not part of its lines: do they hold without the lives in which
a field ran away, when did it run away, and in how many wirings does each thing hold?

python research/spontaneous-recall/code/trigger_seen.py --out DIR --root EXP11_MAIN
"""

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import trigger
from recall import amount, order


def calm(raw: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """Without the seeds of which any field, taught any way, ran away."""
    held = raw["about"][..., 3] >= amount.weaker.HIGH_HZ  # arm, life, way
    good = np.flatnonzero(~held.any((0, 2)))
    ev = raw["onsets"].astype(np.int64)
    ev = ev[np.isin(ev[:, 1], good)]
    ev[:, 1] = np.searchsorted(good, ev[:, 1])
    left = {"seeds": raw["seeds"][good], "about": raw["about"][:, good], "onsets": ev}
    return raw | left, len(held[0]) - len(good)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True)
    a = p.parse_args()
    rows, dropped, files, phases = [], 0, [], np.zeros(3)
    for d in sorted(a.root.glob("topology*")):
        with np.load(d / "raw.npz") as z:
            raw = dict(z)
        if not raw["usable"] or len(rows) == trigger.NEEDED:
            continue
        switch = raw["about"][:, :, 0]
        wild = switch[switch[..., 3] >= amount.weaker.HIGH_HZ][:, :3]
        phases += np.bincount(wild.argmax(1), minlength=3)
        part, lost = calm(raw)
        dropped += lost
        rows.append(
            trigger.summarise(part, json.loads((d / "summary.json").read_text())["topology"])
        )
        files.append(f"{order.exp1.shown(d)}/raw.npz")
    got = trigger.over_wirings(rows)
    out = {"seeds_dropped": dropped, "lines_met_calm": got["lines_met"]}
    out |= {
        f"runaway_most_in_{k}": int(n) for k, n in zip(("on", "off", "back"), phases, strict=True)
    }
    for k in ("back_more", "carried", "silent_over_reverse", "silent_over_shuffled"):
        out |= {k: got[k][0], f"{k}_low": got[k][1]}
    full = [
        json.loads((a.root / f"topology{r['topology']}/summary.json").read_text()) for r in rows
    ]
    own, rev, shu = (
        [r[f"silent_through_{k}"] for r in full] for k in ("own", "reverse", "shuffled")
    )
    out["wirings_silent_order"] = sum(x > max(y, z) for x, y, z in zip(own, rev, shu, strict=True))
    out["wirings_silent_under_5"] = sum(x < 0.05 for x in own)
    out["half_over_on"] = float(
        np.mean([r["half_own"] for r in full]) / np.mean([r["on_own"] for r in full])
    )
    command = (
        f"python research/spontaneous-recall/code/trigger_seen.py --out {order.exp1.shown(a.out)}"
    )
    command += f" --root {order.exp1.shown(a.root)}"
    a.out.mkdir(parents=True, exist_ok=True)
    extra = {"theme": "spontaneous-recall", "command": command, "seeds": [], "raw": files}
    order.record(a.out, out, extra)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
