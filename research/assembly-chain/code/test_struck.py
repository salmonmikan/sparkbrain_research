"""The verdict of the plan: less of the other end, and hardly less of the own."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import struck
import two


def test_verdict_needs_less_of_the_other_end_and_not_less_of_the_own():
    def row(i, own, other):
        r = {}
        for k in struck.RULES:
            o, x = (own, other) if k == "direct" else (0.4, 0.3)
            got = {m: [0.1, 0.0, 0.2] for m in two.MEASURES}
            got |= {"own": [o + i / 1000], "other": [x - i / 1000], "lead": [o - x + i / 500]}
            r |= {f"{m}_separate_{k}": v for m, v in got.items()}
            r |= {f"passes_separate_{k}": k == "direct", f"runaway_separate_{k}": 0}
            r |= {f"new_separate_{k}": 9}
            r |= {f"{a}_{b}_{k}": 1.0 for a in ("links", "weight", "spread") for b in struck.LINKS}
        return r

    def verdict(own, other):
        return struck.over_wirings([row(i, own, other) for i in range(24)])["verdict"]

    good, dull = verdict(0.39, 0.2), verdict(0.25, 0.15)
    assert good["less_mixing"] and good["rule"]["more"] and good["which"]["more"]
    assert good["general_direct"] and not good["general_none"]
    assert not dull["less_mixing"] and dull["rule"]["level"] and not dull["rule"]["more"]
