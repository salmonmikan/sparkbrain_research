"""Experiment 3: can a rule that was given up be forgotten, and a scene that is only away be kept?

    python research/scene-or-rule/code/outgrow.py --out OUT --seeds 15000 15016
    python research/scene-or-rule/code/outgrow.py --out OUT --check       # recompute from raw

The world is experiment 2's (``often``): four scenes, and eight times a rule of one of them
changes. After that one scene, drawn by lot, does not come for ``away`` visits; then all four do.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
import zlib
from dataclasses import asdict, dataclass
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from change import ROOT
from clear import Clear, Clearing, beating
from clue import now
from exp1 import SETTLE, TRIES, count, grow, silence  # research/context-in-field/code
from often import Plan, world
from ring import LOOP
from run import analyse, flat, seconds  # research/rule-reversal/code
from scene import GAP, TAP, stimuli
from seats import NEAR
from shed import Shed, Shedding
from spare import Spare, Sparing
from steady import Steady, Steadying
from still import Still, Stilling
from twice import Doubling, Twice


@dataclass(frozen=True)
class Away(Plan):
    away: int = 90  # visits without one of the scenes
    back: int = 24  # visits after that; in the first four the scene that was away comes twice
    odd: float = 0.0  # experiment 4: this share of the cues is followed by a rest that is not the
    #                   rule's, one of the two others by lot, though no rule has changed
    rounds: int = 1  # experiment 6: so many times a scene goes away and comes back, each in turn
    unmet: bool = False  # experiment 9: the scene that "comes back" has never come before
    cut: bool = False  # experiment 12: on its return, also read with what was kept of it silenced
    moved: bool = False  # experiment 13: while it was away, one of its three rules has changed


PLANS = {
    "away": Away(160, 60, 8, 20, ("shed", "keep", "most")),
    # experiment 4: now and then a rest that is not the rule's
    "tenth": Away(160, 60, 8, 20, ("shed", "keep", "steady"), odd=0.1),
    "fifth": Away(160, 60, 8, 20, ("shed",), odd=0.2),
    # experiment 5: the same worlds for the form that does not lose the scene
    "tenth5": Away(160, 60, 8, 20, ("shed", "clear"), odd=0.1),
    "none5": Away(160, 60, 8, 20, ("shed", "clear")),
    "fifth5": Away(160, 60, 8, 20, ("shed", "clear"), odd=0.2),
    # experiment 6: each of the four scenes goes away once
    "tenth6": Away(160, 60, 8, 20, ("clear", "spare"), odd=0.1, rounds=4),
    "none6": Away(160, 60, 8, 20, ("clear", "spare"), rounds=4),
    # experiment 7: the same world, and the mend of what experiment 6 made worse
    "tenth7": Away(160, 60, 8, 20, ("clear", "spare", "twice"), odd=0.1, rounds=4),
    # experiment 8: the same worlds; a Spark that fires holds the other rests back harder
    "tenth8": Away(160, 60, 8, 20, ("twice", "firm"), odd=0.1, rounds=4),
    "none8": Away(160, 60, 8, 20, ("twice", "firm"), rounds=4),
    # experiment 9: one scene does not come for 14 minutes, for 3 hours, or had never come
    "short9": Away(160, 60, 4, 20, ("firm",), odd=0.1, back=40),
    "long9": Away(160, 60, 4, 20, ("firm",), odd=0.1, back=40, away=1200),
    "unmet9": Away(160, 60, 4, 20, ("firm",), odd=0.1, back=40, away=1200, unmet=True),
    # experiment 10: three hours again; what is only away is kept
    "long10": Away(160, 60, 4, 20, ("firm", "kind"), odd=0.1, back=40, away=1200),
    # experiment 12: the same lives to the bit; is what was kept what helps on the return?
    "long12": Away(160, 60, 4, 20, ("firm11", "kin11"), odd=0.1, back=40, away=1200, cut=True),
    # experiment 13: ... but it comes back with one rule of three changed
    "moved13": Away(160, 60, 4, 20, ("firm11", "kin11"), odd=0.1, back=40, away=1200, moved=True),
}
WAYS: dict[str, Shedding] = {
    "shed": Shedding(), "keep": Shedding(row=0), "most": Shedding(row=0, most=10.0),
    "steady": Steadying(), "stay": Steadying(row=0),
    "clear": Clearing(), "plain": Clearing(alone=False),  # experiment 5
    "spare": Sparing(),  # experiment 6
    "twice": Doubling(),  # experiment 7
    "firm": Doubling(hush=2.0),  # experiment 8
    "kind": Stilling(hush=2.0),  # experiment 10
    "still": Stilling(hush=2.0, mercy=0.0), "pardon": Stilling(hush=2.0, still=1.0),
    "slow": Stilling(hush=2.0, mercy=0.0, all=True),
    # the ears hold each other back, as they were meant to (after experiment 10)
    "clear11": Clearing(among=-6.0), "twice11": Doubling(among=-6.0),
    "firm11": Doubling(hush=2.0, among=-6.0), "kind11": Stilling(hush=2.0, among=-6.0),
    "kin11": Stilling(hush=2.0, among=-6.0, seated=True),
}  # fmt: skip
ARMS = [*WAYS, *(f"{w}_calm" for w in WAYS)]  # calm: no rule ever changes


def strength(life: Shed, cues: list[Any], rests: list[Any], scenes: Any) -> list[list[float]]:
    """For every scene and cue: the strongest link of a Spark that joins the cue under a seat with
    this scene to its rest of now (1: as strong as a link is at birth; 0: no such Spark)."""
    g, out = life.g.state(), []
    for scene in scenes:
        want = {(tuple(cues[i]), tuple(rests[i][r])) for i, r in enumerate(scene)}
        ears = [
            e
            for e in life.ears
            if e not in life.free
            and {life.witness[u][1:] for u, w in life.says.items() if w[e] > 0} == want
        ]
        out.append([max([float(g["w"][g["src"] == s.unit].max(initial=0.0)) / life.birth.push
                         for e in ears for s in life.of(e, cues[i], rests[i][r])], default=0.0)
                    for i, r in enumerate(scene)])  # fmt: skip
    return out


def told(life: Shed, cues: list[Any], rests: list[Any], scenes: Any, seed: int) -> list[Any]:
    """For every scene, on frozen copies: only the ring of its seat goes, then each cue comes.
    What the field still says of a scene when nothing has to be recognised or learned first."""
    out = []
    for scene in scenes:
        want = {(tuple(cues[i]), tuple(rests[i][r])) for i, r in enumerate(scene)}
        rings = [
            r
            for r, e in life.ear_of.items()
            if e not in life.free
            and {life.witness[u][1:] for u, w in life.says.items() if w[e] > 0} == want
        ][:1]
        hits = np.zeros((len(cues), 16, 2), int)
        for k in range(TRIES if rings else 0):
            noise = int(np.random.SeedSequence([seed, k]).generate_state(1)[0])
            for i, cue in enumerate(cues):
                one = life.g.frozen(noise, 40 + SETTLE + LOOP)
                silence(life, one, [r for r in life.rings if r not in rings])
                kick = grow._d([0.0]), grow._i(rings), grow._d([10.0])
                one.lib.sim_inject(one.ptr, 1, *kick)
                one.run(SETTLE)
                hits[i] += count(one, cue)
        out.append(hits.tolist())
    return out


def of_seat(life: Shed, cues: list[Any], rests: list[Any], scene: Any) -> list[Any]:
    """The Sparks that hear the ring of the seat with this scene's rules (no such seat: none)."""
    want = {(tuple(cues[i]), tuple(rests[i][r])) for i, r in enumerate(scene)}
    rings = {
        r
        for r, e in life.ear_of.items()
        if e not in life.free
        and {life.witness[u][1:] for u, w in life.says.items() if w[e] > 0} == want
    }
    return [s for s in life.at.values() if rings & set(s.source.tolist())]


def muted(life: Shed, cues: list[Any], seed: int, sparks: list[Any]) -> list[Any]:
    """As now(), with the same noise, but those of these Sparks that still live say nothing."""
    out = np.zeros((len(cues), 16, 2), int)
    for k in range(TRIES):
        noise = int(np.random.SeedSequence([seed, k]).generate_state(1)[0])
        for i, cue in enumerate(cues):
            one = life.g.frozen(noise, 40)
            for s in sparks:
                if life.at.get(s.unit) is s:
                    one.retune(s.unit, 1e9, life.shape.fade, 1.0)
            out[i] += count(one, cue)
    return out.tolist()


def back(plan: Away, v: int) -> int:
    """Visits since the scene that was away came back; below zero: it has not, or none was."""
    turn = plan.first + plan.times * plan.then
    return (v - turn) % (plan.away + plan.back) - plan.away if v >= turn else -1


def moved(seed: int, old: list[Any], s: int) -> list[Any]:
    """The four scenes after one rule of scene s has changed, by lot, as the changes before it:
    no two scenes share more than one rule. (No such change left: one that shares as few as can.)"""
    can = []
    for i in range(3):
        for r in {0, 1, 2} - {old[s][i]}:
            new = tuple(r if j == i else old[s][j] for j in range(3))
            alike = max(sum(a == b for a, b in zip(new, x, strict=True))
                        for k, x in enumerate(old) if k != s)  # fmt: skip
            can.append((alike, new))
    least = max(1, min(a for a, _ in can))
    can = [x for x in can if x[0] <= least]
    new = can[int(np.random.default_rng([seed, 217]).integers(len(can)))][1]
    return [new if k == s else x for k, x in enumerate(old)]


def live(seed: int, name: str, plan: Away) -> dict[str, Any]:
    rests, lives, changes = world(seed, plan, name.endswith("_calm"))
    cues = [p[0] for p in stimuli(seed, 4, True)[0][:3]]
    rng = np.random.default_rng([seed, 214])
    turn = plan.first + plan.times * plan.then  # the scene goes away
    n = turn + plan.rounds * (plan.away + plan.back)
    where = rng.integers(0, 4, n)
    first = int(rng.integers(4))
    gone = [(first + k) % 4 for k in range(plan.rounds)]
    for k, s in enumerate(gone):
        others, v = [x for x in range(4) if x != s], turn + k * (plan.away + plan.back)
        where[v : v + plan.away] = np.array(others)[rng.integers(0, 3, plan.away)]
        where[v + plan.away : v + plan.away + 4] = [s, others[0], s, others[1]]
    if plan.unmet:
        s, never = gone[0], np.flatnonzero(where[:turn] == gone[0])
        others = np.array([x for x in range(4) if x != s])
        where[never] = others[np.random.default_rng([seed, 216]).integers(0, 3, len(never))]
    if plan.moved:
        lives = [*lives, moved(seed, lives[-1], gone[0])]
    order = [[rng.permutation(3).tolist() for _ in range(2)] for _ in range(n)]
    wait = rng.integers(900, 1500, (n, 7))
    total = 3000 + int(wait.sum()) + n * (3 * TAP + 6 * (NEAR + GAP + 2))
    lot = np.random.default_rng([seed, 215])
    odd = lot.random((n, 6)) < plan.odd
    other = lot.integers(1, 3, (n, 6))
    way = WAYS[name.split("_")[0]]
    kinds = ((Stilling, Still), (Doubling, Twice), (Sparing, Spare), (Clearing, Clear),
             (Steadying, Steady), (Shedding, Shed))  # fmt: skip
    kind = next(k for shape, k in kinds if isinstance(way, shape))
    life = kind(seed, way, total, seed)
    ears = list(life.ears)
    which = {(tuple(cues[i]), tuple(r)): (i, k) for i in range(3) for k, r in enumerate(rests[i])}
    seats: list[Any] = []
    stood: list[int] = []
    knew: list[int] = []  # the ring at the last touch is of a seat that has the rules of now
    alive: list[int] = []
    bare: list[int] = []  # of them, those that hear no ring
    began: list[int] = []  # when each visit did
    reads: list[dict[str, Any]] = []
    held: list[list[float]] = []
    asked: list[Any] = []  # just before the scene goes away, just before it comes back
    seen = 0  # visits of the changed scene since it changed
    life.run(3000)
    for v, s in enumerate(where.tolist()):
        part = min(max(0, (v - plan.first) // plan.then + 1), plan.times)
        end = plan.first + part * plan.then
        since = back(plan, v)
        rules = lives[-1] if since >= 0 else lives[part]
        began.append(round(life.g.t))
        life.run(3 * TAP + int(wait[v, 0]))
        if v >= plan.first and (v - plan.first) % plan.then == 0 and v < turn:
            seen = 0
        changed = part and s == changes[part - 1][0]
        seen += bool(changed)
        if plan.rounds == 1 and v in (turn, turn + plan.away):
            asked.append(told(life, cues, rests, lives[part], seed + 2 * 10**6))
        if since == 0:
            strong = strength(life, cues, rests, lives[part])
            held = strong if plan.rounds == 1 else [*held, strong[where[v]]]
            if plan.cut:  # of the scene that comes back; of one that comes only in the fourth visit
                kept = [of_seat(life, cues, rests, lives[part][where[v + k]]) for k in (0, 3)]
        for k, i in enumerate(i for cycle in order[v] for i in cycle):
            r = life.stands
            half = end - plan.last <= v < end and part > plan.times // 2
            if k == 2 and (half or 0 <= since < 4):
                reads.append({"v": v, "third": i, "seen": 0, "late": False,
                              "hits": now(life, cues, seed + 10**6)})  # fmt: skip
                if plan.cut and since in (0, 2):
                    less = [muted(life, cues, seed + 10**6, x) for x in kept]
                    reads[-1] |= {
                        "cut": less[0],
                        "other": less[1],
                        "kept": [sum(life.at.get(x.unit) is x for x in y) for y in kept],
                        "stood": ears.index(life.ear_of[r]) if r in life.ear_of else -1,
                    }
            if k == 5:
                stood.append(ears.index(life.ear_of[r]) if r in life.ear_of else -1)
                on = [life.ear_of[x] for x in beating(life) if x in life.ear_of]
                has = {which[life.witness[u][1:]] for u, w in life.says.items()
                       if len(on) == 1 and w[on[0]] > 0}  # fmt: skip
                knew.append(int(has == set(enumerate(rules[s]))))
                late = end - plan.last <= v < end
                if late or (changed and v < end and seen <= 8) or since >= 0:
                    reads.append({"v": v, "seen": seen if changed and v < end else 0,
                                  "late": late, "hits": now(life, cues, seed + 10**6)})  # fmt: skip
            life.touch(cues[i], f"{s}{i}:cue")
            life.run(GAP - 2)
            rest = (rules[s][i] + int(odd[v, k]) * int(other[v, k])) % 3
            life.touch(rests[i][rest], f"{s}{i}")
            life.run(int(wait[v, k + 1]))
        alive.append(len(life.at))
        bare.append(sum(not set(x.source.tolist()) & set(life.rings) for x in life.at.values()))
        if v == end - 1 or since == plan.back - 1 or back(plan, v + 1) == 0:
            seats.append([[ears.index(e), sorted(which[life.witness[u][1:]]
                                                 for u, w in life.says.items() if w[e] > 0)]
                          for e in ears if e not in life.free])  # fmt: skip
    said = {u: list(which[w[1:]]) for u, w in life.witness.items()}
    died = {s.t: s.died for s in life.sparks}
    return {
        "cues": cues, "rests": rests, "lives": lives, "changes": changes, "where": where.tolist(),
        "gone_scene": gone[0], "gone_scenes": gone, "began": began, "held": held, "asked": asked,
        "order": order, "stood": stood, "knew": knew, "reads": reads,
        "seats": seats,
        "alive": alive, "bare": bare,
        "births": [[s.t, s.label, s.died, len(s.fired)] for s in life.sparks],
        "taken": [[round(t), ears.index(e), [said[u] for u in on]] for t, e, on in life.taken],
        "gone": [[round(t), ears.index(e)] for t, e in life.gone],
        "bent": [[round(t), ears.index(e), said.get(a), said[b]] for t, e, a, b in life.bent],
        "old": [[t, b, died[b], n] for t, b, n in life.olds],
        "lost": [list(x) for x in life.lost],
        **({"pardons": [list(x) for x in life.pardons]} if isinstance(life, Still) else {}),
        "end": life.g.t, "hz": seconds(life.rate),
    }  # fmt: skip


def job(args: tuple[int, str, str]) -> dict[str, Any]:
    seed, arm, part = args
    return {"seed": seed, "arm": arm, "part": part, **live(seed, arm, PLANS[part])}


def won(row: dict[str, Any], hits: Any, here: int, part: int) -> list[float]:
    """For every cue: does the rest of this scene now come most, of the three it ever has?"""
    came, out = np.array(hits, float)[:, :, 0] / TRIES, []
    for i in range(3):
        gain = []
        for x in range(3):
            rest = row["rests"][i][x]
            others = [j for j in range(3) if rest not in row["rests"][j]]
            c = came[:, list(rest)].mean(1)
            gain.append(c[i] - (c[others].mean() if others else 0.0))
        best = [x for x in range(3) if gain[x] > max(gain) - 1e-9]
        out.append((row["lives"][part][here][i] in best) / len(best))
    return out


def bends(row: dict[str, Any]) -> tuple[float, ...]:
    """How often a seat took a pair that its scene has now, took one instead of a pair that its
    scene still has, neither. A seat has the scene with which it shares most at that moment."""
    plan, count, seats = PLANS[row["part"]], [0.0, 0.0, 0.0], {}
    events = [(t, 0, e, dict(on)) for t, e, on in row["taken"]]
    events += [(t, 1, e, tuple(new)) for t, e, _, new in row["bent"]]
    events += [(t, 2, e, None) for t, e in row["gone"]]
    for t, kind, e, what in sorted(events, key=lambda x: x[:3]):
        if kind == 0:
            seats[e] = dict(what)
        elif kind == 2:
            seats.pop(e, None)
        elif e in seats:
            v = int(np.searchsorted(row["began"], t, "right")) - 1
            part = min(max(0, (v - plan.first) // plan.then + 1), plan.times)
            rules = row["lives"][part + (plan.moved and back(plan, v) >= 0)]
            (i, r), has = what, seats[e]
            s = max(range(4), key=lambda s: sum(has.get(j) == x for j, x in enumerate(rules[s])))
            count[0 if rules[s][i] == r else 1 if has.get(i) == rules[s][i] else 2] += 1
            has[i] = r
    return tuple(count)


def regained(row: dict[str, Any], visits: int = 5) -> dict[str, float]:
    """The first visits of the scene that was away: in how many it is known at the last touch, how
    many pass before the first such one (never: all), how often the rest of now comes most."""
    plan = PLANS[row["part"]]
    start, s = plan.first + plan.times * plan.then + plan.away, row["gone_scene"]
    mine = [v for v in range(start, start + plan.back) if row["where"][v] == s][:visits]
    hits = {r["v"]: r["hits"] for r in row["reads"] if "third" not in r}
    knew = [row["knew"][v] for v in mine]
    first = [float(np.mean(won(row, hits[v], s, len(row["lives"]) - 1))) for v in mine]
    return {"regain_knows": float(np.mean(knew)), "regain_first": float(np.mean(first)),
            "regain_wait": float(knew.index(1) if 1 in knew else len(mine))}  # fmt: skip


def swapped(row: dict[str, Any]) -> dict[str, float]:
    """The scene that came back with one rule changed, in its visits 1 to 4 and 5 to 8: how often
    the new rest of that cue comes most, the one it had before, and the right ones of the two
    others; at the end, does a seat have its three rules of now, and how many seats are there?"""
    plan, s = PLANS[row["part"]], row["gone_scene"]
    was, has = row["lives"][-2][s], row["lives"][-1][s]
    i = next(x for x in range(3) if was[x] != has[x])
    # fmt: off
    hits = [r["hits"] for r in row["reads"]
            if "third" not in r and back(plan, r["v"]) >= 0 and row["where"][r["v"]] == s]
    # fmt: on
    new = np.array([won(row, h, s, plan.times + 1) for h in hits])
    old = np.array([won(row, h, s, plan.times)[i] for h in hits])
    q: dict[str, float] = {}
    for when, at in (("soon", slice(0, 4)), ("then", slice(4, 8))):
        if len(new[at]):
            q[f"swap_{when}"] = float(new[at, i].mean())
            q[f"swap_{when}_was"] = float(old[at].mean())
            q[f"swap_{when}_same"] = float(np.delete(new[at], i, 1).mean())
    seats = [{tuple(p) for p in on} for _, on in row["seats"][-1]]
    q["swap_seat"] = float(set(enumerate(has)) in seats)
    q["swap_many"] = float(len(seats))
    return q


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """alive_0, _4, _8: Sparks alive at the end of the stretch after so many changes; grew: from
    the first to the last change; many: seats taken after the last change
    stands, first: in the visits read at the end of stretches 5 to 8, a seat of this scene goes at
    the last touch, the rest of now comes most; third: comes most at the third touch, for the cue
    that this visit has not brought yet
    knows, knows_all: as stands, but a ring whose beat is late goes, too, and with what the seat has
    at that very touch (rows from experiment 5 on): in the same visits, and in every visit from the
    first change on; away_knows: in the first two visits of the scene that was away
    soon, then: the changed cue, visits 1 to 4 and 5 to 8 of its scene after the change; _new,
    _back: to a rest this scene never had, had before
    away_: the scene that was away, in its first two visits after; stay_: the others among them;
    after_first: the visits after those; _held, _lives: how strong the Sparks of the three rules
    are just before it comes back, and how many of the three there are; _told, _before: with only
    the ring of the scene going, the rest of now comes most, just before the scene comes back and
    just before it went away
    away_seat: just before it comes back, a seat has the three rules of the scene that was away
    old_left: share of the Sparks of rules given up still alive ten minutes later (those given up
    at least that long before the end); old_left_20: the same, twenty minutes later
    seat_wait: minutes until the first seat was taken (never: until the end)

    From experiment 6 on: with ``rounds`` every scene goes away in turn; what is said above of the
    scene that was away is then the mean over the rounds. away_had: right before it went; away_lost:
    share of the seats it had that are gone when it comes back; knows_after: as knows, in every
    visit after the last change; kept: at the end of a stretch, share of the scenes that did not
    change in it, and had a seat with their rules at its beginning, that still have one
    bends_to, _off, _else: how often a seat took a pair that its scene has now, took another
    instead of one that its scene still has, neither
    From experiment 7 on: unseated: share of the changes after which, at the end of the stretch, no
    seat has exactly the three rules that the changed scene has now
    With one round only: regain_: see regained()
    From experiment 12 on: return, return1: as away_third, in the first two visits and in the first
    only; _cut: with the Sparks silenced that its seat had before it came back; _other: with those
    of another scene's seat silenced
    From experiment 13 on: swap_: see swapped()
    alive_more: Sparks more alive just before the scene comes back than just before it went"""
    plan, q = PLANS[row["part"]], {}
    ends = [plan.first + k * plan.then for k in range(plan.times + 1)]
    turn, start = ends[-1], ends[-1] + plan.away
    gone = row.get("gone_scenes", [row["gone_scene"]])
    for k in (0, plan.times // 2, plan.times):
        q[f"alive_{k}"] = float(row["alive"][ends[k] - 1])
    q["grew"] = q[f"alive_{plan.times}"] - q["alive_0"]
    q["alive_away"] = float(row["alive"][start - 1])
    q["alive_more"] = q["alive_away"] - float(row["alive"][turn - 1])
    sets = [[{(i, r) for i, r in enumerate(x)} for x in y] for y in row["lives"]]
    at = [[(e, {tuple(p) for p in on}) for e, on in x] for x in row["seats"]]
    q["many"] = float(len(at[plan.times]))
    q["all"] = float(all(any(on == x for _, on in at[plan.times]) for x in sets[plan.times]))
    got: dict[str, list[float]] = {}

    def put(name: str, x: float) -> None:
        got.setdefault(name, []).append(x)

    for r in row["reads"]:
        v = r["v"]
        part = min(max(0, (v - plan.first) // plan.then + 1), plan.times)
        here = row["where"][v]
        since, k = back(plan, v), (v - turn) // (plan.away + plan.back)
        part += since >= 0 and plan.moved
        w = won(row, r["hits"], here, part)
        after = at[part] if v < turn else at[plan.times + 2 + 2 * k]
        lone = v >= turn and here == gone[k]
        stands = float(any(e == row["stood"][v] and on == sets[part][here] for e, on in after))
        if "third" in r:
            who = "" if v < turn else "away_" if lone else "stay_"
            put(f"{who}third", w[r["third"]])
            if "cut" in r:
                for name in ("hits", "cut", "other"):
                    x, more = won(row, r[name], here, part)[r["third"]], name.replace("hits", "")
                    put(f"return_{more}".strip("_"), x)
                    if since == 0:
                        put(f"return1_{more}".strip("_"), x)
            continue
        if r["late"] and part > plan.times // 2:
            put("stands", stands)
            if "knew" in row:
                put("knows", float(row["knew"][v]))
            put("first", float(np.mean(w)))
        if r["seen"]:
            s, i = row["changes"][part - 1]
            had = {row["lives"][k][s][i] for k in range(part)}
            kind = "back" if row["lives"][part][s][i] in had else "new"
            when = "soon" if r["seen"] <= 4 else "then" if r["seen"] <= 8 else "late"
            put(when, w[i])
            put(f"{when}_{kind}", w[i])
        if 0 <= since < 4:
            who = "away" if lone else "stay"
            put(f"{who}_first", float(np.mean(w)))
            put(f"{who}_stands", stands)
            if "knew" in row:
                put(f"{who}_knows", float(row["knew"][v]))
        elif since >= 4:
            put("after_first", float(np.mean(w)))
    if plan.rounds == 1 and "knew" in row:
        q |= regained(row)
    if plan.moved:
        q |= swapped(row)
    for when, scenes in zip(("before", "told"), row["asked"], strict=plan.rounds == 1):
        for s, hits in enumerate(scenes):
            who = "away" if s == row["gone_scene"] else "stay"
            put(f"{who}_{when}", float(np.mean(won(row, hits, s, plan.times))))
    for s, x in enumerate(row["held"]):
        who = "away" if plan.rounds > 1 or s == row["gone_scene"] else "stay"
        put(f"{who}_held", float(np.mean(x)))
        put(f"{who}_lives", float(np.mean(np.array(x) > 0)))

    def seated(s: int, rules: list[Any], when: int) -> bool:
        return any(on == rules[s] for _, on in at[when])

    for k, s in enumerate(gone):
        had, has = (seated(s, sets[plan.times], plan.times + 2 * k + x) for x in (0, 1))
        put("away_seat", float(has))
        if "began" in row:
            put("away_had", float(had))
            if had:
                put("away_lost", float(not has))
    q |= {k: float(np.mean(x)) for k, x in got.items()}
    if "knew" in row:
        q["knows_all"] = float(np.mean(row["knew"][ends[0] : turn]))
    if "began" in row:
        q["knows_after"] = float(np.mean(row["knew"][turn:]))
        for k, (s, *_) in enumerate(row["changes"], 1):
            put("unseated", float(not seated(s, sets[k], k)))
            for x in set(range(4)) - {s}:
                if seated(x, sets[k], k - 1):
                    put("kept", float(seated(x, sets[k], k)))
        q |= {k: float(np.mean(got[k])) for k in ("kept", "unseated") if k in got}
        q |= dict(zip(("bends_to", "bends_off", "bends_else"), bends(row), strict=True))
    for name, ten in ("old_left_20", 1_200_000), ("old_left", 600_000):
        old = [(d is not None and d < t + ten) for t, _, d, _ in row["old"] if t + ten < row["end"]]
        if old:
            q[name] = 1.0 - float(np.mean(old))
    q["seat_wait"] = min((t for t, *_ in row["taken"]), default=row["end"]) / 60_000
    if old:
        q["old_right"] = float(np.mean([n for *_, n in row["old"]]))
    return q | {"bent": float(len(row["bent"])), "max_hz": max(row["hz"])}


SOME = {"back", "new", "old"}  # what these name need not happen in every life


def whole(row: dict[str, Any]) -> dict[str, float]:
    """... nor, where a scene never comes before the end, a change that the field meets: all of them
    can be in that scene. And over four changes only, a life may have no seat to keep or lose."""
    plan, some = PLANS[row["part"]], SOME
    if plan.unmet:
        some = some | {"soon", "then", "late"}
    if plan.times < 8:
        some = some | {"kept", "lost"}
    return {k: x for k, x in quantities(row).items() if not some & set(k.split("_"))}


def holds(new: Any, old: Any) -> bool:
    """Is every number of old in new, unchanged? (Later experiments added quantities.)"""
    if not isinstance(old, dict):
        return bool(new == old)
    return isinstance(new, dict) and all(k in new and holds(new[k], x) for k, x in old.items())


def begun(file: Path) -> list[dict[str, Any]]:
    """The whole lives in a file that may have been cut off while it was written."""
    text = zlib.decompressobj(31).decompress(file.read_bytes()).decode()
    return [json.loads(x) for x in text.split("\n")[:-1]]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawTextHelpFormatter)  # fmt: skip
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--part", choices=PLANS, default="away")
    p.add_argument("--seeds", type=int, nargs=2, default=[15000, 15016], help="first, last + 1")
    p.add_argument("--arms", nargs="*", choices=ARMS)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from the raw rows")
    p.add_argument("--recount", action="store_true", help="no new lives: read the raw rows there")
    a = p.parse_args()
    raw_file = a.out / "raw.jsonl.gz"
    if a.check:
        with gzip.open(raw_file, "rt") as f:
            rows = [json.loads(x) for x in f]
        again = json.loads(json.dumps(analyse(rows, whole)))
        if not holds(again, json.loads((a.out / "summary.json").read_text())):
            raise SystemExit("summary.json does not match the raw rows")
        print("summary.json matches the raw rows")
        return
    arms, seeds = tuple(a.arms or PLANS[a.part].arms), list(range(*a.seeds))
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    if a.recount:
        with gzip.open(raw_file, "rt") as f:
            rows = [json.loads(x) for x in f]
        if [(r["seed"], r["arm"]) for r in rows] != [(x, arm) for x in seeds for arm in arms]:
            raise SystemExit("the raw rows are of other seeds or arms")
    else:
        sofar, todo = a.out / "sofar.jsonl.gz", [(x, arm, a.part) for x in seeds for arm in arms]
        if sofar.exists():  # stopped halfway: the lives that had ended are not lived again
            rows = begun(sofar)
            if [(r["seed"], r["arm"], r["part"]) for r in rows] != todo[: len(rows)]:
                raise SystemExit("the lives so far are of other seeds or arms")
        with Pool(a.jobs) as pool, gzip.open(sofar, "wt") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
            f.flush()
            for got in pool.imap(job, todo[len(rows) :]):
                rows.append(got)
                f.write(json.dumps(got) + "\n")  # so that a stop does not lose the lives before it
                f.flush()
                print(f"seed {got['seed']} {got['arm']} done", flush=True)
        with gzip.open(raw_file, "wt") as f:
            f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
        sofar.unlink()
    summary = json.loads(json.dumps(analyse(json.loads(json.dumps(rows)), whole)))
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    git = ["git", "rev-parse", "--short", "HEAD"]
    commit = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    full = a.out.resolve()
    where = str(full.relative_to(ROOT)) if full.is_relative_to(ROOT) else str(full)
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "scene-or-rule",
        "agent": "claude-duet",
        "command": f"python research/scene-or-rule/code/outgrow.py --out {where} --part {a.part} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --arms {' '.join(arms)}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {"part": a.part, **asdict(PLANS[a.part]),
                   "ways": {n: asdict(w) for n, w in WAYS.items()}, "topology": "the seed"},
        "metrics": flat(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }  # fmt: skip
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
