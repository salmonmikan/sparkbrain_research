"""小さい試し（証拠ではない）: 向きのないつながりを強めて、端まで届く波を作れるか。

both.py の「向きなし」の場だけを育て、足したつながりの重みを gain 倍にする。
mix を付けると、足したつながりの両端を、同じあたりの同じ種類の細胞のあいだで引き直す。
使い方: python strong_wave.py --out DIR --topology 17006 --gain 1.5 [--mix]（1 分ほど）
"""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

import amount
import both
import grow
import numpy as np
import order

SEEDS, INHIBITION = list(range(6100, 6108)), 2.0


def strengthen(even_out, topology: int, gain: float, mix: bool):
    def strong(learned, new, raster):
        old, born = even_out(learned, new, raster)
        born = born.copy()
        born[:, 2] *= gain
        if not mix:
            return old, born
        rng = np.random.default_rng(len(born) + topology)
        excitatory = np.isin(np.arange(raster.n), np.unique(raster.src[raster.w > 0]))
        for end in (0, 1):
            unit = born[:, end].astype(int)
            band = np.minimum(unit % grow.WIDTH // 5.34, 2).astype(int) * 2 + excitatory[unit]
            for group in np.unique(band):
                rows = np.flatnonzero(band == group)
                born[rows, end] = rng.permutation(born[rows, end])
        weights: dict[tuple[int, int], float] = {}
        for source, target, weight, _ in born[born[:, 0] != born[:, 1]]:
            pair = (int(source), int(target))
            if pair in old:
                old[pair] += weight
            else:
                weights[pair] = weights.get(pair, 0) + weight
        pairs = np.array(list(weights), int).reshape(-1, 2)
        return old, np.column_stack([pairs, list(weights.values()), grow.delays(pairs)])

    return strong


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--topology", type=int, required=True)
    p.add_argument("--gain", type=float, required=True)
    p.add_argument("--mix", action="store_true")
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    a = p.parse_args()
    both.KINDS = both.GROWN = ("even",)
    both.CONDITIONS = [
        ("before", 0, "one"),
        *((arm, both.CYCLES, "even") for arm in amount.TEACH),
    ]
    both.NAMES = {"even": (both.CYCLES, "even")}
    if a.check:
        with np.load(a.out / "raw.npz") as z:
            again = json.loads(json.dumps(both.summarise(dict(z), a.topology, True)))
        if again != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit(f"{a.out}/summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    both.even_out = strengthen(both.even_out, a.topology, a.gain, a.mix)
    raw = both.collect(SEEDS, a.topology, 1, order.FieldPhysics(inhibition=INHIBITION))
    raw["inhibition"] = np.array(INHIBITION)
    np.savez_compressed(a.out / "raw.npz", **raw)
    summary = both.summarise(raw, a.topology, True)
    shown = order.exp1.shown(a.out)
    config = {"topology": a.topology, "gain": a.gain, "mix": a.mix, "kinds": both.KINDS}
    config |= {"cycles": both.CYCLES, "inhibition": INHIBITION, "growth": asdict(grow.Growth())}
    command = f"python research/assembly-chain/code/strong_wave.py --out {shown}"
    command += f" --topology {a.topology} --gain {a.gain}" + " --mix" * a.mix
    extra = {"command": command, "raw": [f"{shown}/raw.npz"], "seeds": SEEDS, "config": config}
    order.record(a.out, summary, extra)
    keys = ("taught", "reverse", "shuffled", "runaway", "first", "second", "both")
    print(json.dumps({f"{k}_even": summary.get(f"{k}_even") for k in keys}))


if __name__ == "__main__":
    main()
