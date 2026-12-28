"""idle_cost: jobs in which an ignition without new evidence costs something (engine-free part).

Three objects are visited one after another; each visit gives 3-6 noisy observations of one
object. Something downstream acts on every ignition. Two jobs:

- ``commit``: identities never change. The first ignition of an object is final (a door is locked,
  a parcel is sent). Right +1, wrong -w, no ignition 0.
- ``upkeep``: identities may change between visits. The last label acted on is the standing state
  of the object. A visit whose standing state is right when the visit ends counts 1; every action
  costs c, right or wrong. ``every`` acts on each ignition, ``changed`` skips an action that would
  not change the standing state (a one-line filter downstream).

Inputs that carry no new evidence come in three amounts: ``plain`` (none added), ``ambient``
(inputs that belong to no object), ``resend`` (an observation is delivered again with the same
evidence id). This module never imports the engine.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass

LABELS = ("cat", "dog", "toy")
OBJECTS = ("a", "b", "c")
JOBS = ("commit", "upkeep")
CONDITIONS = ("plain", "ambient", "resend")
VISITS = 6
VISIT = (3, 6)
STEP = (0.6, 1.4)
CHANGE = 0.4
AMBIENT_GAP = (0.4, 1.0)
RESEND = 0.5  # chance that an observation is delivered a second time
RESEND_DELAY = (0.1, 0.5)


@dataclass(frozen=True, slots=True)
class Obs:
    time: float
    obj: str | None  # None: an input that belongs to no object
    evidence: str
    evidence_id: str


@dataclass(frozen=True, slots=True)
class Visit:
    obj: str
    label: str
    end: float  # the visit is judged here, before the next one starts


@dataclass(frozen=True, slots=True)
class Episode:
    visits: tuple[Visit, ...]
    observations: tuple[Obs, ...]


@dataclass(frozen=True, slots=True)
class Act:
    """One ignition."""

    obj: str
    label: str
    time: float


def make_episode(
    job: str,
    condition: str,
    seed: int,
    evidence_by_state: dict[str, tuple[str, ...]],
    all_evidence: Sequence[str],
    noise: float = 0.15,
) -> Episode:
    # The condition is not part of the seed: all three share the same observations.
    rng = random.Random(f"idle_cost:{job}:{seed}")
    order = list(OBJECTS) + [rng.choice(OBJECTS) for _ in range(VISITS - len(OBJECTS))]
    rng.shuffle(order)
    identity: dict[str, str] = {}
    now, visits, observations = 0.0, [], []
    for obj in order:
        old = identity.get(obj)
        if old is None:
            identity[obj] = rng.choice(LABELS)
        elif job == "upkeep" and rng.random() < CHANGE:
            identity[obj] = rng.choice([x for x in LABELS if x != old])
        for _ in range(rng.randint(*VISIT)):
            now += rng.uniform(*STEP)
            own = evidence_by_state[identity[obj]]
            evidence = rng.choice(all_evidence if rng.random() < noise else own)
            observations.append(Obs(round(now, 6), obj, evidence, f"e:{seed}:{len(observations)}"))
        visits.append(Visit(obj, identity[obj], round(now + 0.55, 6)))

    extra = random.Random(f"idle_cost:{condition}:{job}:{seed}")
    added: list[Obs] = []
    if condition == "ambient":
        t = 0.0
        while (t := t + extra.uniform(*AMBIENT_GAP)) < visits[-1].end:
            added.append(Obs(round(t, 6), None, "tick", f"t:{seed}:{len(added)}"))
    elif condition == "resend":
        for o in observations:
            if extra.random() < RESEND:
                later = round(o.time + extra.uniform(*RESEND_DELAY), 6)
                added.append(Obs(later, o.obj, o.evidence, o.evidence_id))
    elif condition != "plain":
        raise ValueError(f"unknown condition: {condition!r}")
    return Episode(tuple(visits), tuple(sorted((*observations, *added), key=lambda o: o.time)))


def tally_commit(episode: Episode, acts: Sequence[Act]) -> dict[str, int]:
    truth = {v.obj: v.label for v in episode.visits}
    first: dict[str, str] = {}
    for a in acts:
        first.setdefault(a.obj, a.label)
    right = sum(truth[obj] == label for obj, label in first.items())
    return {"units": len(truth), "right": right, "wrong": len(first) - right}


def tally_upkeep(episode: Episode, acts: Sequence[Act]) -> dict[str, int]:
    state: dict[str, str] = {}
    pending = list(acts)
    out = {"units": len(episode.visits), "right": 0, "every": 0, "changed": 0}
    for v in episode.visits:
        while pending and pending[0].time <= v.end:
            a = pending.pop(0)
            out["every"] += 1
            out["changed"] += state.get(a.obj) != a.label
            state[a.obj] = a.label
        out["right"] += state.get(v.obj) == v.label
    return out


def tally(job: str, episode: Episode, acts: Sequence[Act]) -> dict[str, int]:
    return tally_commit(episode, acts) if job == "commit" else tally_upkeep(episode, acts)
