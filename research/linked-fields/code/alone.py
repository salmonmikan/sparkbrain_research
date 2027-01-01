"""Small try 1: does the next place come on alone when small fields have inhibition of their own?

    python research/linked-fields/code/alone.py --out DIR --from EXP3_TOPOLOGY_DIR

The wirings, places, seeds and teaching of memory-to-memory, experiment 3: A -> M, M -> B, B -> E
(and C -> N -> D -> F) taught apart, in turns. Every column belongs to the nearest of the eight
places: eight small fields, linked by the connections that were there and those that grow. Only who
quiets whom differs (pools.py), while teaching and while reading:

  one      every spike quiets every unit alike, as so far
  own      a spike quiets only its own small field, the same amount in all
  own1     the same, but each unit no more strongly than in ``one``: only the rest falls away
  lot      as ``own``, with the columns dealt to the eight fields by lot
  lot1     as ``own1``, with the columns dealt by lot
  weak     every spike quiets every unit alike, but 8 times less: as little in all as in ``own1``
  pair     four fields: the two places that are each other's alternative share one (A with C, M with
           N, B with D, E with F), the same amount in all
  rival2   as ``one``, and the other seven small fields are quieted 2 times as strongly
  rival4   4 times
  strong2  everything is quieted 2 times as strongly

Small try 2: small fields that quiet one another. All as in ``weak``, and on top of that

  foe4     a spike quiets the small field of the place that is its own place's alternative, 4 times
           as strongly as in ``one`` (foe1, foe16: 1 and 16 times). Told from outside who that is
  odd4     the same, with the eight fields paired by lot, never a place with its alternative
  all1     a spike quiets all seven other small fields, as strongly as in ``one``

Small try 3: the same, lasting longer. late4, late16: as foe4 (foe16), but the quieting of the
alternative is spread over 30 ms instead of coming at once. oddlate4, oddlate16: with the pairs of
odd4.

Small try 4: who is a rival is not told. All as in ``weak``, and on top of that

  link1    once the teaching is over (taught as ``weak``), two small fields quiet each other, as
           strongly as in ``one``, unless connections grew between them: read from the field itself
  linkodd1 the same number of pairs, with the eight fields dealt anew by lot
  apart1   two small fields never touched in the same lesson quiet each other, while teaching too.
           Told from outside

Small try 5: foe4>weak is taught as ``foe4`` and read as ``weak``; weak>foe4 the other way round
(any two of the above).

Small try 6: self1, self4: the rule of ``link1``, but looked at anew before every stimulus of the
teaching, and kept for the reading. A field where nothing has grown yet has no rivals. selfodd1,
selfodd4: with the eight fields dealt anew by lot.

Small try 7: first taught, then looked at, then taught again. two/X: the whole teaching as ``weak``,
then the same teaching once more with the quieting of X (weak, foe4, link4, linkodd4; the links are
looked at once, in between), kept for the reading. new/X: X is read from the links of a first life
taught as ``weak``, and a second, untaught field of the same wiring is taught with it from the
start.

Small try 8: weaker, since each field finds about three rivals: two/link1, two/linkodd1, new/link1,
new/linkodd1 (each as strongly as in ``one``), and told from outside

  side1    a spike quiets the four small fields of the other way, as strongly as in ``one``

Used wirings, exploration, no lines.

    python research/linked-fields/code/alone.py --out DIR --across    # the table
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import pools  # first: it puts the shared code on the path

# isort: split
import base
import chain
import numpy as np
import order
import three
import two
import where
from chain_across import told

ARMS = ("one", "own1", "lot1", "weak", "own")
MORE = ("lot", "pair", "rival2", "rival4", "strong2")
FOES = ("weak", "foe4", "odd4", "all1")
PAIRED = "AMBECNDF"  # the alternative of a place stands four further on
POKES = ("-", *chain.NAMES)
NEVER = 255
LATE_MS = 30.0
FEW = 0.1  # of the most that grew between a small field and another: less is none


def columns(at: dict[str, int], width: int = two.WIDTH) -> np.ndarray:
    """The place each column is nearest to, as its number in chain.NAMES."""
    middle = np.array([at[p] for p in chain.NAMES]) + (two.SIZE - 1) / 2
    return abs(np.arange(width)[:, None] - middle).argmin(1)


def odd(seed: int) -> list[int]:
    """A partner for each of the eight places by lot, never its alternative."""
    rng = np.random.default_rng(7_000_000 + seed)
    while True:
        pairs = rng.permutation(8).reshape(4, 2).tolist()
        if all(abs(a - b) != 4 for a, b in pairs):
            to = {a: b for a, b in pairs} | {b: a for a, b in pairs}
            return [to[c] for c in range(8)]


def strangers(new: np.ndarray, col: np.ndarray) -> np.ndarray:
    """(8, 8) True: hardly any connection grew between the two small fields, either way."""
    place = np.tile(col, base.PHYSICS.n_units // len(col))
    grew = np.zeros((8, 8))
    np.add.at(grew, (place[new[:, 0].astype(int)], place[new[:, 1].astype(int)]), new[:, 2])
    grew += grew.T
    np.fill_diagonal(grew, 0)
    most = grew.max(1)
    return (grew < FEW * np.minimum.outer(most, most)) & ~np.eye(8, dtype=bool)


def dealt_anew(pairs: np.ndarray, seed: int) -> np.ndarray:
    to = np.random.default_rng(8_000_000 + seed).permutation(len(pairs))
    return pairs[np.ix_(to, to)]


def quiet(pairs: np.ndarray, strength: float, col: np.ndarray) -> pools.Pools:
    """As ``weak``, and these pairs of small fields quiet each other."""
    pool = np.tile(col, base.PHYSICS.n_units // len(col))
    return pools.Pools(pool, np.where(pairs, strength, 1 / 8))


def rivals(arm: str, mine: pools.Pools | None, col: np.ndarray, seed: int) -> Any:
    """``self``: what to do with the connections grown so far, before every stimulus."""
    if not arm.startswith("self"):
        return None
    lot, strength = arm.startswith("selfodd"), float(arm.lstrip("selfod"))

    def watch(new: np.ndarray) -> None:
        pairs = strangers(new, col)
        mine.mix[:] = np.where(dealt_anew(pairs, seed) if lot else pairs, strength, 1 / 8)

    return watch


def found(arm: str, new: np.ndarray, col: np.ndarray, seed: int) -> pools.Pools:
    """link1, link4, linkodd4: who quiets whom, read from the connections that grew."""
    pairs = strangers(new, col)
    if arm.startswith("linkodd"):
        pairs = dealt_anew(pairs, seed)
    return quiet(pairs, float(arm.removeprefix("linkodd").removeprefix("link")), col)


def taught_twice(arm: str, at: dict[str, int], seed: int, pair: str, topology: int) -> Any:
    """Small try 7. Returns what was learned, the grown connections and who quiets whom."""
    how, _, second = arm.partition("/")
    col, mine = columns(at), share_out("weak", at, seed, pair)
    once = [base.stroke(x, at) for x in chain.lessons("turns", pair, seed)]

    def then(new: np.ndarray) -> pools.Pools:
        if second.startswith("link"):
            return found(second, new, col, seed)
        return share_out(second, at, seed, pair)

    if how == "new":
        mine = then(pools.teach(seed, topology, once, mine)[1])
        return *pools.teach(seed, topology, once, mine), mine
    twice, seen = [base.stroke(x, at) for x in chain.lessons("turns*2", pair, seed)], []
    if twice[: len(once)] != once or len(twice) != 2 * len(once):
        raise RuntimeError("the second teaching must follow the whole first one")

    def watch(new: np.ndarray) -> None:
        if len(seen) == len(once):
            mine.mix[:] = then(new).mix
        seen.append(len(new))

    return *pools.teach(seed, topology, twice, mine, watch), mine


def share_out(arm: str, at: dict[str, int], seed: int, pair: str = "X") -> pools.Pools | None:
    """Who quiets whom. ``seed`` draws the lot."""
    if arm == "one":
        return None
    col, n = columns(at), base.PHYSICS.n_units
    if arm.startswith("apart"):
        met = np.eye(8, dtype=bool)
        for a, b in (w[i : i + 2] for w in chain.ways(pair) for i in range(3)):
            x, y = chain.NAMES.index(a), chain.NAMES.index(b)
            met[x, y] = met[y, x] = True
        return quiet(~met, float(arm[5:]), col)
    if arm.startswith("side"):
        one = np.isin(np.arange(8), [chain.NAMES.index(x) for x in chain.ways(pair)[0]])
        return quiet(one[:, None] != one, float(arm[4:]), col)
    if arm in ("lot", "lot1"):
        col = np.random.default_rng(6_000_000 + seed).permutation(col)
    if arm == "pair":
        col = np.array([PAIRED.index(chain.NAMES[c]) % 4 for c in col])
    pool = np.tile(col, n // two.WIDTH)
    k = int(pool.max()) + 1
    size = np.bincount(pool, minlength=k)
    if arm in ("own", "lot", "pair"):
        mix = np.diag(n / size)
    elif arm in ("own1", "lot1"):
        mix = np.eye(k)
    elif arm.startswith(("late", "oddlate")):
        foe = odd(seed) if arm.startswith("odd") else [(c + 4) % 8 for c in range(8)]
        late = np.zeros((k, k))
        late[np.arange(k), foe] = float(arm.split("late")[1])
        return pools.Pools(pool, np.full((k, k), 1 / 8), late, LATE_MS)
    elif arm.startswith(("foe", "odd", "all")):
        mix = np.full((k, k), 1 / 8)
        if arm.startswith("all"):
            mix[~np.eye(k, dtype=bool)] = float(arm[3:])
        else:
            foe = [(c + 4) % 8 for c in range(8)] if arm.startswith("foe") else odd(seed)
            mix[np.arange(k), foe] = float(arm[3:])
    elif arm.startswith("rival"):
        mix = np.full((k, k), float(arm[5:])) - np.eye(k) * (float(arm[5:]) - 1)
    else:
        mix = np.full((k, k), 1 / 8 if arm == "weak" else float(arm.removeprefix("strong")))
    return pools.Pools(pool, mix)


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, float, int]:
    """(poke, branch, place, 2): ms at which the place's Assembly first came on, from the poke and
    from the start of the window, NEVER if not before its end. And the resting rate, and how many
    connections grew."""
    seed, arm, pair, topology, owner, at, who = args
    if "/" in arm:
        learned, new, mine = taught_twice(arm, at, seed, pair, topology)
    else:
        plain = arm.startswith(("link", "self"))
        mine = share_out("weak" if plain else arm.split(">")[0], at, seed, pair)
        taught = [base.stroke(x, at) for x in chain.lessons("turns", pair, seed)]
        watch = rivals(arm, mine, columns(at), seed)
        learned, new = pools.teach(seed, topology, taught, mine, watch)
        if arm.startswith("link"):
            mine = found(arm, new, columns(at), seed)
        if ">" in arm:
            mine = share_out(arm.split(">")[1], at, seed, pair)
    f = pools.Reader(3_000_000 + seed, topology, learned, new, order.BRANCHES, mine)
    groups = [np.flatnonzero(owner == j) for j in range(owner.max() + 1)]
    seen = [who[p] for p in chain.NAMES]
    out = np.full((len(POKES), order.BRANCHES, len(seen), 2), NEVER, np.uint8)
    for b, row in enumerate(f.read([(base.stroke(p, at), None) for p in POKES])):
        for k, (t, u) in enumerate(row):
            on = base.onsets(t, u, groups, base.RUN_MS)[seen, : chain.WINDOW[1]]
            for i, start in enumerate((0, chain.WINDOW[0])):
                x = on[:, start:]
                out[k, b, :, i] = np.where(x.any(1), start + x.argmax(1), NEVER)
    return out, f.rate_hz, len(new)


def after(first: np.ndarray, pair: str, read: str = "start") -> np.ndarray:
    """(way, branch, where.WHAT) from (poke, branch, place, 2): came on in the window."""
    on = first[..., 1] != NEVER
    both, out = chain.ways(pair), []
    for w, x in zip(both, both[::-1], strict=True):
        poke = "-" if read == "none" else w[where.POKES.index(read)]
        what = [chain.NAMES.index(p) for p in (w[3], x[3], w[1], w[2], x[2])]
        out.append(on[POKES.index(poke)][:, what])
    return np.array(out)


def direct(first: np.ndarray) -> float:
    """How much more often a poke brings its own Assembly within 50 ms than another place's poke."""
    on = (first[..., 0] < order.DIRECT_MS).mean(1)[1:]
    return float(np.diag(on).mean() - on[~np.eye(len(on), dtype=bool)].mean())


def table(out: Path) -> None:
    raws = []
    for d in sorted(out.glob("topology*")):
        with np.load(d / "raw.npz") as z:
            raws.append(dict(z))
    arms = raws[0]["arms"].tolist()
    print(len(raws), "wirings\n")
    got = {
        (a, read): np.array(
            [
                [
                    [after(r["first"][i, p, s], pair, read) for s in range(r["first"].shape[2])]
                    for p, pair in enumerate(chain.PAIRS)
                ]
                for r in raws
            ]
        )
        for i, a in enumerate(arms)
        for read in ("start", "none")
    }
    rest = {a: 100 * got[a, "none"][..., :2].mean() for a in arms}
    print("| arm | Hz | grown | poked place clear | E unpoked | M | own | other | lead | - one |")
    print("|---" * 10 + "|")
    leads = {}
    for i, a in enumerate(arms):
        x = 100 * got[a, "start"].mean((1, 2, 3, 4))
        leads[a] = x[:, 0] - x[:, 1]
        hz, new = (np.mean([r[k][i].mean() for r in raws]) for k in ("rate", "new"))
        sharp = 100 * np.mean([[direct(f) for f in r["first"][i].reshape(-1, *r["first"].shape[3:])]
                               for r in raws])  # fmt: skip
        print(f"| {a} | {hz:.2f} | {new:.0f} | {sharp:.1f} | {rest[a]:.1f}", end="")
        m, own, other = x[:, [2, 0, 1]].mean(0)
        print(f" | {m:.1f} | {own:.1f} | {other:.1f} | {told(leads[a])} |", end="")
        print(f" {told(leads[a] - leads['one'])} |" if "one" in leads else " |")
    print("\n| arm | no M | M, then nothing | M, right only | M, wrong only | M, both |")
    print("|---" * 6 + "|")
    for a in arms:
        c = where.cases(got[a, "start"])
        x = [100 * c[k].mean() for k in ("no_M", "M_neither", "M_right", "M_wrong", "M_both")]
        print(f"| {a} | " + " | ".join(f"{v:.1f}" for v in x) + " |")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--from", type=Path, dest="source")
    p.add_argument("--across", action="store_true")
    p.add_argument("--arms", nargs="+", default=list(ARMS))
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    if a.across:
        return table(a.out)
    old = json.loads((a.source / "summary.json").read_text())
    if not old["usable"]:
        raise SystemExit(f"{a.source}: not usable")
    with np.load(a.source / "raw.npz") as z:
        owner = z["owner"]
    at, who, seeds = old["at"], old["place_assembly"], list(range(*three.SEEDS))
    todo = [
        (s, arm, x, old["topology"], owner, at, who)
        for arm in a.arms
        for x in chain.PAIRS
        for s in seeds
    ]
    with Pool(a.jobs) as pool:
        got = pool.map(life, todo, chunksize=1)
    shape = (len(a.arms), len(chain.PAIRS), len(seeds))
    first = np.array([g[0] for g in got]).reshape(*shape, *got[0][0].shape)
    rate, new = (np.array([g[k] for g in got]).reshape(shape) for k in (1, 2))
    a.out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        a.out / "raw.npz", first=first, rate=rate, new=new, seeds=seeds, arms=a.arms
    )
    summary: dict[str, Any] = {"topology": old["topology"], "at": at}
    for i, arm in enumerate(a.arms):
        x = np.array(
            [[after(y, pair) for y in first[i, k]] for k, pair in enumerate(chain.PAIRS)]
        ).mean((0, 1, 2, 3))
        summary[arm] = dict(zip(where.WHAT, x.round(4).tolist(), strict=True))
        summary[arm] |= {"rate_hz": round(float(rate[i].mean()), 3)}
    shown = order.exp1.shown
    extra = {
        "theme": "linked-fields",
        "command": "python research/linked-fields/code/alone.py"
        f" --out {shown(a.out)} --from {shown(a.source)} --arms {' '.join(a.arms)}",
        "raw": [f"{shown(a.out)}/raw.npz"],
        "seeds": seeds,
        "config": {"window_ms": chain.WINDOW, "gap_ms": base.GAP, "arms": a.arms},
    }
    order.record(a.out, summary, extra)
    told_ = {k: round(100 * (v["own"] - v["other"]), 1) for k, v in summary.items() if k in a.arms}
    print(old["topology"], told_, flush=True)


if __name__ == "__main__":
    main()
