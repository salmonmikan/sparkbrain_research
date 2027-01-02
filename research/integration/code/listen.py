"""Born units for cues that never come quite the same: one for each rest, and it listens to what
its cues have in common.

Otherwise every new mixture of places has a unit of its own born, which hears nothing when the
next mixture comes. Here a rest that follows again is another coming for the unit that says it
already. From its last 50 comings the unit knows which places came often; to these it listens, and
it fires when as many of them come as usually did.

With Form.wait_ms such a unit waits when a part of its places is missing, the longer the more is,
and is silent if another one spoke meanwhile (shared.py, race).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import used

OFTEN = 0.4  # of its comings, and a place is one of the cue's
USUAL = 0.5  # of its comings had no more of these places than the unit asks for
YOUNG = 10  # comings; until then one place in common is enough to be another coming
LAST = 50


class Ears(np.ndarray):
    """The units a born unit listens to; ``need`` of them have to come."""

    need: int | None = None

    def __array_finalize__(self, of: Any) -> None:
        self.need = getattr(of, "need", None)

    def __deepcopy__(self, memo: Any) -> Ears:
        return ears(np.array(self), self.need)


def ears(units: Any, need: int | None) -> Ears:
    x = np.array(units, int).view(Ears)
    x.need = need
    return x


class Listen(used.Early):
    def __init__(self, *a: Any, **k: Any) -> None:
        super().__init__(*a, **k)
        self.came: dict[int, list[dict[int, int]]] = {}  # per unit and coming: ms before the rest
        self.own: Any = None  # whose coming this touch is

    def shares(self, its: Any, now: Any) -> bool:
        need = getattr(its, "need", None)
        return super().shares(its, now) if need is None else int(np.isin(its, now).sum()) >= need

    def touch(self, places: tuple[int, ...], label: str) -> dict[str, Any]:
        now = self.g.t
        early = {u: now - a for a, u in self.felt if now - 40 <= a <= now - 8}
        units = self.row[list(places)].tolist()
        self.own = self.whose(early, units) if len(early) >= 2 else None
        ev = super().touch(places, label)
        if ev["born"]:
            self.own = self.at[self.sparks[-1].unit]
            self.came[self.own.unit] = []
        if self.own is not None and self.own.unit in self.at and len(early) >= 2:
            self.listen(self.own, early)
        return ev

    def whose(self, early: dict[int, int], units: list[int]) -> Any:
        """The unit that says this rest and knows most of what came before it; with Form.alone
        the one that came most often of those that know any of it."""
        best, most = None, (0, 0)
        for s in self.at.values():
            if set(s.target.tolist()) != set(units):
                continue
            came = self.came.get(s.unit) or [dict.fromkeys(s.source.tolist(), 0)]
            known = sum(sum(u in c for c in came) >= len(came) / 3 for u in early)
            least = 1 if self.alone or len(came) <= YOUNG else 2
            rank = (len(came) if self.alone else 0, known)
            if known >= least and rank > most:
                best, most = s, rank
        return best

    def bear(self, label: str, units: np.ndarray) -> bool:
        if self.own is not None and self.own.unit in self.at:
            self.g.hit(self.own.unit, self.own.target)
            return False
        return super().bear(label, units)

    def listen(self, s: Any, early: dict[int, int]) -> None:
        came = self.came.setdefault(s.unit, [])
        came.append(early)
        del came[:-LAST]
        leads: dict[int, list[int]] = {}
        for c in came:
            for u, ms in c.items():
                leads.setdefault(u, []).append(ms)
        least = min(OFTEN * len(came), max(len(x) for x in leads.values()))
        to = sorted(u for u, x in leads.items() if len(x) >= least)
        had = sorted(len(c.keys() & set(to)) for c in came)
        need = max(had[int(USUAL * len(had))], min(2, len(to)))
        reach, n = self.birth.reach, len(to)
        full = reach * n / need if n > need else 0.0
        if to == sorted(s.source.tolist()) and getattr(s.source, "need", None) == need:
            return self.g.full(s.unit, full)  # no wait goes on beyond the rest
        lead = np.array([np.mean(leads[u]) for u in to])
        lag = float(np.clip(lead.min() - 4, 2.5, 22.0))
        loud = np.full(n, reach * self.birth.threshold / need)
        self.g.rewire(s.unit, (np.array(to), loud, 3.0 + lead - lead.min()), lag)
        self.g.full(s.unit, full)
        s.source, s.delay = ears(to, need), np.full(len(s.target), lag)
        self.hinder(s, self.held.get(s.unit, 0.0) >= 0.5)  # rewire has set the delays anew

    def judge(self, early: list[int], units: np.ndarray) -> None:
        """Another unit that was right and knows the cue better: then this one wasn't meant, and
        isn't held back for it. With Form.lets_off it isn't either when the other knows the cue
        as well and each listens to a place the other doesn't: two cues that look alike. The old
        and the new rest of one cue listen to the same places, so a changed rule is still seen."""
        heard = {s.unit: s for s in self.at.values() if self.shares(s.source, early)}
        knows = {u: np.isin(s.source, early).mean() for u, s in heard.items()}
        ears_of = {u: set(s.source.tolist()) for u, s in heard.items()}
        right = [u for u, s in heard.items() if self.shares(s.target, units)]

        def spares(r: int, u: int) -> bool:
            if knows[r] != knows[u] or not self.lets_off:
                return bool(knows[r] > knows[u])
            return bool(ears_of[r] - ears_of[u] and ears_of[u] - ears_of[r])

        spared = {
            u: self.held.get(u, 0.0)
            for u in heard
            if u not in right and any(spares(r, u) for r in right)
        }
        super().judge(early, units)
        for u, held in spared.items():
            if u in self.at:
                self.keep_back(self.at[u], held)

    def reap(self) -> None:
        super().reap()
        self.came = {u: x for u, x in self.came.items() if u in self.at}
