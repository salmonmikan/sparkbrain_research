"""What role does each unit play? Measured in a lab, never in the life itself.

A lab is a fresh field that is given a state (weights and the units' own properties) and then
stays frozen: no learning, no homeostasis. All states of one wiring meet the same noise, so two
equal states give exactly equal roles, and weights of one life can be combined with the own
properties of another. Six numbers per unit, averaged over ``LAB_SEEDS``:

  answer   its spikes in the 150 ms after a poke, minus without a poke (both places averaged)
  which    its answer to the left place minus its answer to the right place
  last     its spikes 50-150 ms after a poke, minus without a poke
  join     its answer to both places at once, minus the sum of its two single answers
  push     what one extra spike of it changes in all other units over 50 ms (+ drives, - quiets)
  relay    how much of the other units' answer is lost when it is silent during the poke
  (relay_left, relay_right: the same for one place; kept beside the six, not counted as roles)
"""

from __future__ import annotations

import numpy as np
from field import Field, Net, Rule, State

LEFT, RIGHT = (1, 2, 3, 4, 5), (10, 11, 12, 13, 14)
PLACES = {"left": LEFT, "right": RIGHT, "both": LEFT + RIGHT, "none": ()}
ROLES = ("answer", "which", "last", "join", "push", "relay")
COLUMNS = (*ROLES, "relay_left", "relay_right")
LAB_SEEDS = tuple(range(900_000, 900_004))
SECOND_LAB = tuple(range(900_100, 900_104))  # to tell a real difference from a shaky reading
SETTLE, EARLY, LATE = 200, 50, 100
FROZEN = Rule(wire=False, threshold=False)


def _lab(wiring: Net, state: State, seed: int) -> Field:
    f = Field(wiring, seed, SETTLE + EARLY + LATE, FROZEN)
    f.load(state)
    f.run(SETTLE)
    return f


def _answer(f: Field, place: str, silent: tuple[int, ...] = ()) -> tuple[np.ndarray, np.ndarray]:
    c = f.clone()
    if silent:
        c.mute(silent)
    if PLACES[place]:
        c.poke(PLACES[place])
    return c.run(EARLY), c.run(LATE)


def inner(wiring: Net) -> np.ndarray:
    """The units that are not receptors."""
    return np.setdiff1d(np.arange(wiring.n), wiring.receptors)


def roles(wiring: Net, state: State, units: np.ndarray | None = None,
          seeds: tuple[int, ...] = LAB_SEEDS) -> np.ndarray:  # fmt: skip
    """Units x COLUMNS; without ``units`` for all that are not receptors."""
    units = inner(wiring) if units is None else units
    total = np.zeros((len(units), len(COLUMNS)))
    for seed in seeds:
        f = _lab(wiring, state, seed)
        early, late = {}, {}
        for place in PLACES:
            early[place], late[place] = _answer(f, place)
        a = {p: early[p] + late[p] - early["none"] - late["none"] for p in PLACES}
        total[:, 0] += (a["left"] + a["right"])[units] / 2
        total[:, 1] += (a["left"] - a["right"])[units]
        total[:, 2] += ((late["left"] + late["right"]) / 2 - late["none"])[units]
        total[:, 3] += (a["both"] - a["left"] - a["right"])[units]
        got = f.try_units(units, LEFT, RIGHT, EARLY)
        e = {p: early[p].sum() - early[p][units] for p in PLACES}  # all others' spikes
        total[:, 4] += got[:, 0] - e["none"]
        for k, p in ((1, "left"), (2, "right")):
            lost = (e[p] - e["none"]) - (got[:, k] - got[:, 3])
            total[:, 5] += lost / 2
            total[:, 5 + k] += lost
    return total / len(seeds)


def answers(wiring: Net, state: State, group: tuple[int, ...], silent: bool,
            seeds: tuple[int, ...] = LAB_SEEDS) -> dict[str, float]:  # fmt: skip
    """The answer of all inner units outside ``group`` to each place, with the group silent or
    not."""
    keep = np.setdiff1d(inner(wiring), group)
    off = group if silent else ()
    out = {"left": 0.0, "right": 0.0}
    for seed in seeds:
        f = _lab(wiring, state, seed)
        base = sum(_answer(f, "none", off))
        for p in out:
            out[p] += float((sum(_answer(f, p, off)) - base)[keep].sum()) / len(seeds)
    return out
