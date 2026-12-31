"""小さい試し（証拠ではない）: 向きのないつながりを強めて、端まで届く波を作れるか。

both.py の「向きなし」の場だけを育て、足したつながりの重みを gain 倍にする。
mix を付けると、足したつながりの両端を、同じあたりの同じ種類の細胞のあいだで引き直す。
使い方: python strong_wave.py <配線の番号> <gain> [mix]
"""

import json
import sys

import amount
import both
import grow
import numpy as np
import order

SEEDS = list(range(6100, 6108))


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
    topology, gain, mix = int(sys.argv[1]), float(sys.argv[2]), len(sys.argv) > 3
    both.KINDS = both.GROWN = ("even",)
    both.CONDITIONS = [
        ("before", 0, "one"),
        *((arm, both.CYCLES, "even") for arm in amount.TEACH),
    ]
    both.NAMES = {"even": (both.CYCLES, "even")}
    both.even_out = strengthen(both.even_out, topology, gain, mix)
    raw = both.collect(SEEDS, topology, 1, order.FieldPhysics(inhibition=2.0))
    raw["inhibition"] = np.array(2.0)
    out = both.summarise(raw, topology, True)
    keys = ("taught", "reverse", "shuffled", "runaway", "first", "second", "both")
    row = {"topology": topology, "gain": gain, "mix": mix}
    row |= {f"{key}_even": out.get(f"{key}_even") for key in keys}
    row["met"] = out.get("part1_even_LMR", {}).get("met")
    print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
