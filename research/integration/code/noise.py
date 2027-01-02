"""The field's own small kicks for a whole day, drawn quickly and in little room.

births.kicks looks at every unit in every millisecond: for a day that is minutes and many GB.
Here the gaps between kicks are drawn instead, which is the same chance. The numbers are others
than births.kicks would give from the same seed, so experiments 1 to 6 go on using that.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from families import births

LONG_MS = 8 * 3_600_000  # from here on
PIECE_MS = 600_000
ROOM = births.SPARE  # born units are kicked as well
slow = births.kicks


def kicks(noise_seed: int, n: int, prob: float, total_ms: int) -> Any:
    """First kick of each ms, and the unit and time of every kick, as births.kicks."""
    if total_ms < LONG_MS:
        return slow(noise_seed, n, prob, total_ms)
    rng = np.random.default_rng([noise_seed, n, 0x6A])
    wide = n + ROOM
    most = wide * total_ms * prob
    unit = np.empty(int(most + 10 * most**0.5), np.int32)
    time = np.empty(len(unit))
    each = np.zeros(total_ms + 1, np.int64)
    k = 0
    for start in range(0, total_ms, PIECE_MS):
        ms = min(PIECE_MS, total_ms - start)
        mean = wide * ms * prob
        at = rng.geometric(prob, int(mean + 10 * mean**0.5) + 10).cumsum() - 1
        if at[-1] < wide * ms:
            raise RuntimeError("too few gaps drawn")
        at = at[: np.searchsorted(at, wide * ms)]
        when, who = np.divmod(at, wide)
        unit[k : k + len(at)] = who
        time[k : k + len(at)] = start + when + rng.random(len(at))
        each[start + 1 : start + ms + 1] = np.bincount(when, minlength=ms)
        k += len(at)
    return each.cumsum().astype(np.int32), unit[:k], time[:k]
