"""A seat that can follow rules that change again and again. Used from experiment 2 on.

``Bent`` (experiment 1) counted a pair against a seat when it came just before two that fit. Where
one scene ends and another begins that happens all the time, and the old pair always comes back
right after. So every pair that was known from another scene had long made the seat firm against
it, and when a rule changed to such a pair the seat waited and an open seat took it. New (``Kept``):

amid    a pair strains a seat only when the two touches before it and the two after it all fit the
        seat (or are it once more). A step from one scene to another never looks like that; so
        only a scene that is alike in all but this makes the seat firm. As before, the pair says
        nothing to the open seats from the first time it comes with two that fit.
one     when two seats have taken the same three pairs, the one that took its first later is let
        go: their rings start together and stop each other, and the scene has none.
"""

from __future__ import annotations

from dataclasses import dataclass

from bend import Bending, Bent
from unsaid import Found


@dataclass(frozen=True)
class Keeping(Bending):
    amid: bool = True
    one: bool = True


class Kept(Bent):
    shape: Keeping

    def __init__(self, seed: int, shape: Keeping, total_ms: int, topology: int) -> None:
        self.twins: list[tuple[float, int, int]] = []  # when, the seat let go, the one like it
        super().__init__(seed, shape, total_ms, topology)

    def weigh(self, cue: tuple[int, ...], rest: tuple[int, ...], went: list[int]) -> None:
        if not self.shape.amid:
            super().weigh(cue, rest, went)
            return
        Found.weigh(self, cue, rest, went)
        came = next(u for u, w in self.witness.items() if w[1:] == (cue, rest))
        self.came = [*self.came[-4:], came]
        for ear in {self.ear_of[r] for r in went} - set(self.free):
            if self.says[came][ear] > 0:
                for key in [k for k in self.strain if k[1] == ear and self.rival(k[0], came)]:
                    self.firm[key] = self.firm.get(key, 0) + 1
                    del self.strain[key]
                    self.pull(*key)
                for u in [u for u, (e, _) in self.held.items() if e == ear and self.rival(u, came)]:
                    self.let(u)
        for ear in set(self.hints) - set(self.free):
            if (odd := self.but_one(ear, self.came[-3:])) not in (None, came):
                if not self.firm.get((odd, ear)):
                    self.held[odd] = ear, self.g.t
                    self.tell_all(odd, 0.0)
            if len(self.came) == 5 and self.but_one(ear, self.came) == self.came[2]:
                odd = self.came[2]
                self.strain[odd, ear] = self.strain.get((odd, ear), 0) + 1
                self.strained.append((self.g.t, ear, odd))
                self.pull(odd, ear)

    def but_one(self, ear: int, came: list[int]) -> int | None:
        """The one witness that speaks against the seat, if the others fit it for both its cues."""
        odd = {u for u in came if self.says[u][ear] <= 0}
        fit = {self.witness[u][1] for u in came if self.says[u][ear] > 0}
        if len(odd) != 1 or len(fit) != 2 or self.says[one := odd.pop()][ear] == 0:
            return None
        return None if self.witness[one][1] in fit else one

    def run(self, ms: int) -> None:
        super().run(ms)
        if not self.shape.one:
            return
        has: dict[frozenset[int], int] = {}
        first = {e: t for t, e, _ in self.taken}
        for ear in sorted(set(self.hints) - set(self.free), key=lambda e: first[e]):
            on = frozenset(u for u, w in self.says.items() if w[ear] > 0)
            if on in has:
                self.twins.append((self.g.t, ear, has[on]))
                self.leave(ear, list(self.hints).index(ear), self.g.t)
            has.setdefault(on, ear)


__all__ = ["Keeping", "Kept"]
