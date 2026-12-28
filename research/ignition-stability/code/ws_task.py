"""workspace_report: questions that can only be answered from the workspace (engine-free part).

Three objects (a, b, c) each have an identity (cat / dog / toy). One object is observed at a
time. After the asked object has gone out of view, one question is asked, and the reader may look
only at the workspace items (which hypothesis ignited, when). Three kinds of question:

- ``what``: which identity does object x have now?              chance 1/3
- ``same``: do objects x and y have the same identity?          chance 1/2
- ``live``: was object x observed within the live window?   chance 1/2

If the workspace lacks what the question needs, the reader does not answer and is scored with the
chance value (the expected score of a blind guess). This module never imports the engine.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass, replace

LABELS = ("cat", "dog", "toy")
OBJECTS = ("a", "b", "c")
KINDS = ("what", "same", "live")
LAYOUTS = ("visits", "mixed")
CHANCE = {"what": 1 / 3, "same": 1 / 2, "live": 1 / 2}

VISIT = (3, 6)  # observations per visit
TAIL = (2, 4)  # what / same: observations of other objects after the asked ones
LIVE_TAIL = (1, 2)
GONE_TAIL = (6, 9)


@dataclass(frozen=True, slots=True)
class World:
    noise: float = 0.15  # an observation is drawn from all evidence instead of the object's own
    change: float = 0.4  # an object's identity differs between two of its appearances
    pace: float = 1.0  # scales every time below

    @property
    def step(self) -> tuple[float, float]:  # time between observations
        return 0.6 * self.pace, 1.4 * self.pace

    @property
    def query_gap(self) -> float:  # silence between the last observation and the question
        return 0.5 * self.pace

    @property
    def live_window(self) -> float:  # between the largest live age (3.3) and smallest gone (4.1)
        return 3.7 * self.pace


BASE = World()


@dataclass(frozen=True, slots=True)
class Obs:
    time: float
    obj: str | None  # None: an input that belongs to no object
    evidence: str
    evidence_id: str


@dataclass(frozen=True, slots=True)
class Item:
    """One workspace item, newest first in a list."""

    obj: str
    label: str
    time: float


@dataclass(frozen=True, slots=True)
class Question:
    kind: str
    layout: str
    seed: int
    asked: tuple[str, ...]
    query_time: float
    answer: str | bool
    live_window: float
    observations: tuple[Obs, ...]


def _identities(rng: random.Random, last: str, n: int, change: float) -> list[str]:
    """Identity per appearance, drawn backwards from the last one (which stays uniform)."""
    out = [last]
    for _ in range(n - 1):
        out.append(
            rng.choice([x for x in LABELS if x != out[-1]]) if rng.random() < change else out[-1]
        )
    return out[::-1]


def _body(rng: random.Random, layout: str, last: Sequence[str]) -> list[list[str]]:
    """Blocks of observed objects. ``last`` are the objects of the final block(s), in order."""
    first = [o for o in OBJECTS if o not in last]
    rng.shuffle(first)
    if layout == "visits":
        order = [rng.choice(OBJECTS) for _ in range(2)] + first + list(last)
        return [[o] * rng.randint(*VISIT) for o in order]
    mixed = [o for o in OBJECTS for _ in range(rng.randint(*VISIT))]
    rng.shuffle(mixed)
    tail = [o for o in last for _ in range(rng.randint(*VISIT))]
    rng.shuffle(tail)
    return [mixed, tail]


def make_question(
    kind: str,
    layout: str,
    seed: int,
    evidence_by_state: dict[str, tuple[str, ...]],
    all_evidence: Sequence[str],
    *,
    world: World = BASE,
    resend: bool = False,
) -> Question:
    rng = random.Random(f"workspace_report:{kind}:{layout}:{seed}")
    final = {o: rng.choice(LABELS) for o in OBJECTS}
    objects = list(OBJECTS)
    rng.shuffle(objects)
    x, y, z = objects
    live = bool(seed % 2)
    if kind == "same":
        want_same = bool(seed % 2)
        final[y] = final[x] if want_same else rng.choice([v for v in LABELS if v != final[x]])
        asked, others, answer = (x, y), [z], want_same
        blocks = _body(rng, layout, (x, y))
        tail_n = rng.randint(*TAIL)
    elif kind == "what":
        asked, others, answer = (x,), [y, z], final[x]
        blocks = _body(rng, layout, (x,))
        tail_n = rng.randint(*TAIL)
    elif kind == "live":
        asked, others, answer = (x,), [y, z], live
        blocks = _body(rng, layout, (x,))
        tail_n = rng.randint(*(LIVE_TAIL if live and not resend else GONE_TAIL))
    else:
        raise ValueError(f"unknown kind: {kind!r}")

    if layout == "visits":
        split = min(tail_n, rng.randint(*VISIT))
        blocks += [[others[0]] * split, [others[-1]] * (tail_n - split)]
    else:
        blocks.append([rng.choice(others) for _ in range(tail_n)])
    blocks = [b for b in blocks if b]

    # Identity is constant within a block and may differ between two blocks with the same object.
    appearances = {o: [i for i, b in enumerate(blocks) if o in b] for o in OBJECTS}
    identity = {
        (o, i): label
        for o, idx in appearances.items()
        for i, label in zip(idx, _identities(rng, final[o], len(idx), world.change), strict=True)
    }

    now, observations = 0.0, []
    for i, block in enumerate(blocks):
        for obj in block:
            now += rng.uniform(*world.step)
            pool = (
                all_evidence
                if rng.random() < world.noise
                else evidence_by_state[identity[(obj, i)]]
            )
            evidence = rng.choice(pool)
            n = len(observations)
            observations.append(Obs(round(now, 6), obj, evidence, f"e:{seed}:{n}"))
    query_time = round(now + world.query_gap, 6)

    if resend and kind == "live" and live:
        # The object stays in view: its last observation is delivered again (same evidence id)
        # shortly after every later observation of the other objects.
        last_x = max(i for i, o in enumerate(observations) if o.obj == x)
        kept = observations[last_x]
        again = [
            Obs(round(o.time + 0.3 * world.pace, 6), x, kept.evidence, kept.evidence_id)
            for o in observations[last_x + 1 :]
        ]
        observations = sorted(observations + again, key=lambda o: o.time)
    question = Question(
        kind, layout, seed, asked, query_time, answer, world.live_window, tuple(observations)
    )
    if kind == "live":
        age = query_time - max(o.time for o in observations if o.obj == x)
        assert (age <= world.live_window) is answer
    return question


def add_unrelated(question: Question) -> Question:
    """The same episode plus inputs that belong to no object (about one per 0.7 time units)."""
    rng = random.Random(f"unrelated:{question.kind}:{question.layout}:{question.seed}")
    now, ticks = 0.0, []
    while True:
        now += rng.uniform(0.4, 1.0)
        if now >= question.query_time:
            break
        ticks.append(Obs(round(now, 6), None, "tick", f"t:{question.seed}:{len(ticks)}"))
    merged = tuple(sorted((*question.observations, *ticks), key=lambda o: o.time))
    return replace(question, observations=merged)


# --- Readers ---------------------------------------------------------------------------------


def read_workspace(question: Question, items: Sequence[Item]) -> str | bool | None:
    """Answer from workspace items only (newest first). None: the content is not there."""
    newest = [next((i for i in items if i.obj == o), None) for o in question.asked]
    if any(i is None for i in newest):
        return None
    if question.kind == "what":
        return newest[0].label
    if question.kind == "same":
        return newest[0].label == newest[1].label
    return question.query_time - newest[0].time <= question.live_window


def read_others(question: Question, items: Sequence[Item]) -> str | bool | None:
    """Control: the last asked object's items are hidden and the newest other item stands in."""
    hidden = question.asked[-1]
    visible = [i for i in items if i.obj != hidden]
    if question.kind == "same":
        visible = [i for i in visible if i.obj != question.asked[0]][:1] + [
            i for i in visible if i.obj == question.asked[0]
        ][:1]
        return visible[0].label == visible[1].label if len(visible) == 2 else None
    if not visible:
        return None
    if question.kind == "what":
        return visible[0].label
    return question.query_time - visible[0].time <= question.live_window


def read_last_observation(
    question: Question, weights: dict[str, dict[str, float]]
) -> str | bool | None:
    """Sees only the last observation (no memory)."""
    if question.kind != "what":
        return None
    w = weights[[o for o in question.observations if o.obj][-1].evidence]
    return max(LABELS, key=lambda label: w.get(label, 0.0))


def read_log(
    question: Question, evidence_by_state: dict[str, tuple[str, ...]], n_evidence: int
) -> str | bool | None:
    """Reference with full memory: Bayes over the asked object's observations, recency tau 5."""

    def identity(obj: str) -> str:
        def score(label: str) -> float:
            own = evidence_by_state[label]
            return sum(
                math.exp((o.time - question.query_time) / 5.0)
                * math.log(
                    BASE.noise / n_evidence + (1 - BASE.noise) * (o.evidence in own) / len(own)
                )
                for o in question.observations
                if o.obj == obj
            )

        return max(LABELS, key=score)

    if question.kind == "what":
        return identity(question.asked[0])
    if question.kind == "same":
        return identity(question.asked[0]) == identity(question.asked[1])
    last = max(o.time for o in question.observations if o.obj == question.asked[0])
    return question.query_time - last <= question.live_window


def score(question: Question, answer: str | bool | None) -> float:
    return CHANCE[question.kind] if answer is None else float(answer == question.answer)
