"""One life in the shared field: an order is taught, a rule is taught, the field is left alone,
the rule changes. What is left of the order, and which rule the cues bring, is read on copies."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

import numpy as np
import shared
from families import hush, keep, turn

order, relay = keep.order, keep.relay
OWN = turn.OWN
SPARKS = hush.Hushing(
    birth=OWN, hold="late", each=0.3, ends=(-1.0, 2.0), hush=6.0, whom="all"
)  # the kept form of rule-reversal exp11 to exp13
NONE = hush.Hushing(birth=replace(OWN, when="never"))
LOOK_MS = 20_000


@dataclass(frozen=True)
class Arm:
    """What is switched on in this life."""

    sparks: bool = True
    counted: float = shared.COUNTED
    replay: bool = True  # False: the time alone passes without any firing
    change: bool = True  # False: as much time as the changed rule takes, without it
    noise: bool = False  # born units hear the field's noise and keep their own threshold in range
    held: bool = False  # being held back does not wear off with time
    fire: bool = False  # their links are kept by firing together, as the field's own links are


@dataclass(frozen=True)
class Plan:
    cycles: int = 20  # of the order, one every 500 ms
    old: int = 16  # rounds of the three cues with their old rests
    alone_s: int = 1200
    new: tuple[int, ...] = (16, 32)  # rounds with the new rests after which it is read
    tries: int = 12
    order_first: bool = True
    again_s: int = 0  # alone once more after the changed rule


def sparks(arm: Arm) -> Any:
    if not arm.sparks:
        return NONE
    if not (arm.noise or arm.fire or arm.held):
        return SPARKS
    keep_by = "fire" if arm.fire else "hit"
    way = replace(SPARKS, ease_s=1e9) if arm.held else SPARKS
    return replace(way, birth=replace(OWN, homeo=arm.noise, keep=keep_by))


def runs_on(g: Any, seed: int, topology: int, owner: Any, who: list[int]) -> list[float]:
    """The links the field has now, in a fresh field: share of pokes on one end that run through
    the middle to the other end, from the left and from the right."""
    old, new = g.learned()
    rows, _, _ = order.respond(seed, topology, owner, old, relay.RUN_MS, 0, shared.PHYSICS, new)
    place = {j: i for i, j in enumerate(who)}
    on = np.zeros((4, order.BRANCHES, 3, relay.RUN_MS), bool)
    for p, _, k, m, j in rows:
        if j in place:
            on[p, k, place[j], m] = True
    return [
        float(relay.relayed(on[1], 0, 1, 2).mean()),
        float(relay.relayed(on[3], 2, 1, 0).mean()),
    ]


def live(
    seed: int, topology: int, arm: Arm, way: str, plan: Plan, owner: Any, who: list[int],
    skip: tuple[str, ...] = (),
) -> dict[str, dict[str, Any]]:  # fmt: skip
    """``way`` "LMR", "RML" or "none"; ``who`` the Assemblies of L, M, R in ``owner``."""
    rng = np.random.default_rng([seed, 41])
    rounds = plan.old + plan.new[-1]
    turns = [rng.permutation(3).tolist() for _ in range(rounds)]
    wait = rng.integers(900, 1500, (rounds, 3))
    lesson = plan.cycles * order.EVERY_MS + order.REST_MS
    total = order.TRAIN_SETTLE_MS + lesson + int(wait.sum()) + wait.size * turn.GAP
    life = shared.in_shared(
        hush.Hush, 1_000_000 + seed, sparks(arm),
        total + (plan.alone_s + plan.again_s) * 1000 + 1000, topology,
    )  # fmt: skip
    g, pairs = life.g, turn.stimuli(seed)
    g.counted(arm.counted)
    out: dict[str, dict[str, Any]] = {}

    def look(name: str) -> None:
        if name in skip:
            return
        t, u, _ = g.frozen(seed + 5, LOOK_MS).run(LOOK_MS)
        groups = [np.flatnonzero(owner == j) for j in who]
        m, onward = u < g.n, 1 if way == "LMR" else -1
        at = keep.onsets(t[m], u[m], LOOK_MS, groups[::onward])
        hits = life.read([p[0] for p in pairs[:3]], plan.tries, seed).sum(2)
        out[name] = {
            "t_ms": g.t,
            "runs_on": runs_on(g, seed, topology, owner, who),
            "alone_runs": float(keep.recall.runs(*at)),
            "hz": len(t) / g.n / (LOOK_MS / 1000),
            "new_first": turn.lead(hits, pairs, turn.GROUPS[1], turn.GROUPS[0]),
            "old_hits": float(np.mean([hits[k, list(pairs[k][1])].mean() for k in range(3)])),
            "new_hits": float(np.mean([hits[k, list(pairs[k + 3][1])].mean() for k in range(3)])),
            "sparks": len(life.at),
            "grown": len(g.learned()[1]),
        }

    def visits(a: int, b: int, new: bool) -> None:
        for n in range(a, b):
            for i, c in enumerate(turns[n]):
                cue, rest = pairs[c + 3 * new]
                life.touch(cue, "cue")
                life.run(turn.GAP - 2)
                life.touch(rest, "rest")
                life.run(int(wait[n, i]))

    def teach() -> None:
        for pokes in relay.cycles(way, seed, plan.cycles) if way != "none" else []:
            g.inject(pokes)
            life.run(order.EVERY_MS)
        life.run(order.REST_MS)

    def alone(s: int) -> None:
        if arm.replay:
            life.run(s * 1000)
        else:
            g.wither(s * 1000)
            life.reap()

    life.run(order.TRAIN_SETTLE_MS)
    if plan.order_first:
        teach()
    visits(0, plan.old, False)
    if not plan.order_first:
        teach()
    look("taught")
    alone(plan.alone_s)
    look("alone")
    done = plan.old
    for k in plan.new:
        if arm.change:
            visits(done, plan.old + k, True)
        else:
            more = wait[done : plan.old + k]
            life.run(int(more.sum()) + more.size * turn.GAP)
        done = plan.old + k
        look(f"new{k}")
    if plan.again_s:
        alone(plan.again_s)
        look("again")
    return out


__all__ = ["NONE", "SPARKS", "Arm", "Plan", "live", "runs_on"]
