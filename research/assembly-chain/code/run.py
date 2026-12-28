"""Do Assemblies chain in the running field, beyond what the stimulus fires by itself?

    python research/assembly-chain/code/run.py --out DIR [--seeds 300 348] [--topology 41]
    python research/assembly-chain/code/run.py --out DIR --check     # recompute from raw

One field runs without stopping. Every second its state is copied and continued with the
same coming noise as: nothing, a stimulus, or a stimulus with every connection inside the
field cut (= what the stimulus fires directly). A second noise draw repeats the first two.
The trunk itself never gets a stimulus. See notes/exp1_plan_20261228.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
from itertools import combinations
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import assembly as asm
import numpy as np
from field import ROOT, Field, FieldPhysics, draw_kicks

from sparkbrain.runtime import poke, stroke

LEFT, MID, RIGHT = poke(range(4)), poke(range(6, 10)), poke(range(12, 16))
_THEN_MID = [(60.0, r, c) for _, r, c in MID]
STIMULI: dict[str, list[tuple[float, int, float]]] = {
    "none": [],
    "fwd": stroke("forward"),
    "bwd": stroke("backward"),
    "left": LEFT,
    "mid": MID,
    "right": RIGHT,
    "left_mid": LEFT + _THEN_MID,
    "right_mid": RIGHT + _THEN_MID,
}
NAMES = list(STIMULI)
PHYSICS = FieldPhysics()
STIMS = NAMES[1:]
NOISE_A, NOISE_B, CUT = 0, 1, 2
WARM_MS, GAP_MS, BRANCHES = 5000, 1000, 20
SETTLE_MS, WINDOW_MS, EARLY_MS = 20, 200, 100
FIND_SEEDS, FIND_MS = range(500, 516), 60_000
PERMUTATIONS, BOOTS = 199, 2000
PAIRS = {
    "stroke": [("fwd", "bwd")],
    "poke": list(combinations(("left", "mid", "right"), 2)),
    "history": [("left_mid", "right_mid")],
}


def start(name: str) -> int:
    """The chain window opens 20 ms after the last tap."""
    return int(max((r[0] for r in STIMULI[name]), default=90.0)) + SETTLE_MS


RUN_MS = max(start(s) for s in NAMES) + WINDOW_MS


# ---------------------------------------------------------------- running the field


def _spontaneous(args: tuple[int, int, FieldPhysics]) -> tuple[np.ndarray, np.ndarray]:
    seed, topology, physics = args
    f = Field(physics, seed, WARM_MS + FIND_MS, topology)
    f.run(WARM_MS)
    t, u = f.run(FIND_MS)
    return t - WARM_MS, u


def find_assemblies(pool: Any, topology: int, physics: FieldPhysics = PHYSICS) -> dict[str, Any]:
    lives = pool.map(_spontaneous, [(s, topology, physics) for s in FIND_SEEDS])
    n = physics.n_units
    bins = []
    for t, u in lives:
        b = np.zeros((FIND_MS // asm.BIN_MS, n), np.int16)
        np.add.at(b, (np.minimum((t // asm.BIN_MS).astype(int), len(b) - 1), u), 1)
        bins.append(b)
    half = len(bins) // 2
    groups = asm.find(np.concatenate(bins))
    k = len(groups)
    counts = np.zeros((k, k), np.int64)
    for t, u in lives:
        m, a = asm.onsets(asm.ms_raster(t, u, FIND_MS, n), groups)
        counts += asm.link_counts(np.zeros(len(m), int), m, a, k, 1)[0]
    split = asm.pair_agreement(
        asm.find(np.concatenate(bins[:half])), asm.find(np.concatenate(bins[half:])), n
    )
    owner = np.full(n, -1, np.int16)
    for j, g in enumerate(groups):
        owner[g] = j
    rate = sum(len(t) for t, _ in lives) / n / len(lives) / FIND_MS * 1000
    return {"owner": owner, "spont_links": counts, "split_half": split, "rate_hz": rate}


def life(args: tuple[int, int, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """One field. Rows of (stimulus, mode, branch, ms, Assembly) and unit counts."""
    seed, topology, owner = args
    groups = [np.flatnonzero(owner == j) for j in range(owner.max() + 1)]
    f = Field(FieldPhysics(), seed, WARM_MS + BRANCHES * GAP_MS + RUN_MS, topology)
    other = draw_kicks(seed + 10_000_000, f.n, FieldPhysics().noise_rate_hz / 1000, f.total_ms)
    from_receptor = np.isin(f.src, f.receptors)
    f.run(WARM_MS)
    rows, units = [], np.zeros((len(NAMES), 2, BRANCHES, f.n), np.uint8)
    for k in range(BRANCHES):
        t0 = f.t
        for s, name in enumerate(NAMES):
            for mode in (NOISE_A, NOISE_B, CUT):
                b = f.branch()
                if mode == NOISE_B:
                    b.use_noise(other)
                if mode == CUT:
                    b.cut(from_receptor)
                if STIMULI[name]:
                    b.inject(STIMULI[name])
                t, u = b.run(RUN_MS)
                raster = asm.ms_raster(t - t0, u, RUN_MS, f.n)
                m, a = asm.onsets(raster, groups)
                rows.append(np.stack([np.full_like(m, s), np.full_like(m, mode),
                                      np.full_like(m, k), m, a], 1))  # fmt: skip
                if mode != CUT:
                    w = raster[start(name) : start(name) + EARLY_MS]
                    units[s, mode, k] = w.sum(0)
        f.run(GAP_MS)
    return np.concatenate(rows), units


def collect(seeds: list[int], topology: int, jobs: int) -> dict[str, Any]:
    with Pool(jobs) as pool:
        raw = find_assemblies(pool, topology)
        lives = pool.map(life, [(s, topology, raw["owner"]) for s in seeds], chunksize=1)
    ev = np.concatenate([np.insert(r, 0, i, axis=1) for i, (r, _) in enumerate(lives)])
    raw["events"] = ev.astype(np.uint16)  # life, stimulus, mode, branch, ms, Assembly
    raw["units"] = np.stack([u for _, u in lives])
    raw["seeds"] = np.array(seeds)
    return raw


# ---------------------------------------------------------------- reading the result


def boot(per_life: np.ndarray, per_life_n: np.ndarray | None = None) -> list[float]:
    """Mean (or ratio of sums) over lives with a 95 % interval from resampling lives."""
    a = np.asarray(per_life, float)
    b = np.ones(len(a)) if per_life_n is None else np.asarray(per_life_n, float)
    i = np.random.default_rng(0).integers(0, len(a), (BOOTS, len(a)))
    r = a[i].sum(1) / np.maximum(b[i].sum(1), 1e-12)
    lo, hi = np.percentile(r, [2.5, 97.5])
    return [round(float(x), 4) for x in (a.sum() / max(b.sum(), 1e-12), lo, hi)]


def cosine(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    d = np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1)
    return np.where(d == 0, 0.0, (a * b).sum(1) / np.where(d == 0, 1, d))


def forced_choice(x: np.ndarray, same: np.ndarray, other: np.ndarray) -> np.ndarray:
    """1 when x is more like ``same`` than like ``other``; ties count one half."""
    p, q = cosine(x, same), cosine(x, other)
    return np.where(np.isclose(p, q), 0.5, (p > q).astype(float))


def decode(a: np.ndarray, b: np.ndarray, n_life: int) -> np.ndarray:
    """Which of two stimuli? Poisson naive Bayes, trained on the other lives. Per trial."""
    a, b = (x.reshape(n_life, -1, x.shape[-1]).astype(float) for x in (a, b))
    per = a.shape[1]
    out = []
    ra = (a.sum((0, 1)) - a.sum(1) + 0.5) / ((n_life - 1) * per + 1)
    rb = (b.sum((0, 1)) - b.sum(1) + 0.5) / ((n_life - 1) * per + 1)
    w, off = np.log(ra / rb), (ra - rb).sum(1)
    for x, right in ((a, 1), (b, -1)):
        z = np.einsum("lkf,lf->lk", x, w) - off[:, None]
        out.append(np.where(z == 0, 0.5, (np.sign(z) == right).astype(float)))
    return np.concatenate(out, 1)


def chain_length(ms: np.ndarray, a: np.ndarray, known: np.ndarray) -> int:
    best: list[int] = []
    for x in range(len(ms)):
        b = 1
        for y in range(x):
            if 0 < ms[x] - ms[y] <= asm.LINK_MS and known[a[y], a[x]]:
                b = max(b, best[y] + 1)
        best.append(b)
    return max(best, default=0)


class Reading:
    """All events of one block, addressed by stimulus and mode."""

    def __init__(self, raw: dict[str, Any]) -> None:
        self.raw, self.n_life = raw, len(raw["seeds"])
        self.k = int(raw["owner"].max()) + 1
        self.n = self.n_life * BRANCHES
        ev = raw["events"].astype(int)
        self.trial = ev[:, 0] * BRANCHES + ev[:, 3]
        self.arm, self.ms, self.a = ev[:, 1] * 3 + ev[:, 2], ev[:, 4], ev[:, 5]
        self.spont = raw["spont_links"]
        self.known = asm.known_links(self.spont)

    def events(self, name: str, mode: int, lo: int, hi: int) -> tuple[np.ndarray, ...]:
        i = np.flatnonzero(
            (self.arm == NAMES.index(name) * 3 + mode) & (self.ms >= lo) & (self.ms < hi)
        )
        i = i[np.lexsort((self.a[i], self.ms[i], self.trial[i]))]
        return self.trial[i], self.ms[i], self.a[i]

    def links(self, ev: tuple[np.ndarray, ...]) -> np.ndarray:
        return asm.link_counts(*ev, self.k, self.n)

    def seen(self, ev: tuple[np.ndarray, ...]) -> np.ndarray:
        out = np.zeros((self.n, self.k), np.int32)
        np.add.at(out, (ev[0], ev[2]), 1)
        return out

    def by_life(self, per_trial: np.ndarray) -> np.ndarray:
        return per_trial.reshape(self.n_life, -1).mean(1)

    def own_order(self, links: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        lives = links.reshape(self.n_life, BRANCHES, self.k, self.k).sum(1)
        half = np.arange(self.n_life) % 2
        good, total = np.zeros(self.n_life), np.zeros(self.n_life)
        for h in (0, 1):
            g, t = order_agreement(lives[half != h].sum(0), lives[half == h])
            good[half == h], total[half == h] = g, t
        return good, total

    def swapped(self, ev: tuple[np.ndarray, ...], rng: Any) -> tuple[np.ndarray, ...]:
        """Same times; which Assembly is swapped among trials within the same 10 ms."""
        trial, ms, a = ev
        b = ms // 10
        new = np.empty_like(a)
        new[np.argsort(b, kind="stable")] = a[np.lexsort((rng.random(len(a)), b))]
        return trial, ms, new


def order_agreement(train: np.ndarray, test: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per life: links that run in the learned direction, and all links with a direction."""
    sign = np.sign(train - train.T)
    return np.where(sign > 0, test, 0).sum((1, 2)), np.where(sign != 0, test, 0).sum((1, 2))


def analyse(raw: dict[str, Any]) -> dict[str, Any]:
    r = Reading(raw)
    rng = np.random.default_rng(1)
    out: dict[str, Any] = {
        "assemblies": r.k,
        "units_in_assemblies": int((raw["owner"] >= 0).sum()),
        "split_half": round(float(raw["split_half"]), 4),
        "rate_hz": round(float(raw["rate_hz"]), 3),
        "known_links": int(r.known.sum()),
    }
    links: dict[tuple[str, int], np.ndarray] = {}
    seen: dict[tuple[str, int], np.ndarray] = {}
    for name in NAMES:
        lo = start(name)
        for mode in (NOISE_A, NOISE_B):
            ev = r.events(name, mode, lo, lo + WINDOW_MS)
            links[name, mode] = r.links(ev)
            seen[name, mode] = r.seen(ev)

    for name in NAMES:
        lo = start(name)
        here: dict[str, Any] = {}
        ev = r.events(name, NOISE_A, lo, lo + WINDOW_MS)
        base = r.events("none", NOISE_A, lo, lo + WINDOW_MS)
        # what the stimulus fires by itself
        cut = r.seen(r.events(name, CUT, 0, lo)) > 0
        idle = r.seen(r.events("none", CUT, 0, lo)) > 0
        direct = cut.mean(0) - idle.mean(0) > 0.1
        here["direct"] = [int(j) for j in np.flatnonzero(direct)]
        late_cut = r.events(name, CUT, lo, lo + WINDOW_MS)
        distinct = {
            k: (r.seen(e) > 0)[:, ~direct].sum(1)
            for k, e in (("stim", ev), ("none", base), ("cut", late_cut))
        }
        for k, v in distinct.items():
            here[f"beyond_{k}"] = boot(r.by_life(v))
        here["beyond_gain"] = boot(r.by_life(distinct["stim"] - distinct["none"]))
        # links the field knows, against swapped identities
        lk, lk0 = r.links(ev), r.links(base)
        per = lk[:, r.known].sum(1)
        null = np.array(
            [r.links(r.swapped(ev, rng))[:, r.known].sum() / r.n for _ in range(PERMUTATIONS)]
        )
        here["chain"] = boot(r.by_life(per))
        here["chain_null"] = round(float(null.mean()), 4)
        here["chain_p"] = round(float((1 + (null >= per.mean()).sum()) / (1 + len(null))), 4)
        here["chain_gain"] = boot(r.by_life(per - lk0[:, r.known].sum(1)))
        # the same count while the stimulus is still coming in
        early = {
            k: r.links(r.events(n, m, 0, lo))[:, r.known].sum(1)
            for k, n, m in (("stim", name, 0), ("none", "none", 0), ("cut", name, CUT))
        }
        here["during_gain"] = boot(r.by_life(early["stim"] - early["none"]))
        here["during_cut"] = boot(r.by_life(early["cut"]))
        # order, learned on the other half of the lives; the null keeps the stimulus timing
        life_links = lk.reshape(r.n_life, BRANCHES, r.k, r.k).sum(1)
        here["order_own"] = boot(*r.own_order(lk))
        swaps = [r.own_order(r.links(r.swapped(ev, rng))) for _ in range(20)]
        here["order_null"] = round(float(np.mean([g.sum() / t.sum() for g, t in swaps])), 4)
        here["order_spont"] = boot(*order_agreement(r.spont, life_links))
        # longest chain of known links
        cuts = np.searchsorted(ev[0], np.arange(r.n + 1))

        def longest(e: tuple[np.ndarray, ...], cuts: np.ndarray = cuts) -> np.ndarray:
            return np.array(
                [
                    chain_length(e[1][i:j], e[2][i:j], r.known)
                    for i, j in zip(cuts, cuts[1:], strict=False)
                ]
            )

        n_len = longest(ev)
        here["length"] = boot(r.by_life(n_len))
        here["length_null"] = round(
            float(np.mean([longest(r.swapped(ev, rng)).mean() for _ in range(5)])), 4
        )
        here["length_3plus"] = round(float((n_len >= 3).mean()), 4)
        # inner state: same moment under other noise, against another moment of the same life
        roll = (np.arange(r.n).reshape(-1, BRANCHES)[:, np.roll(range(BRANCHES), 10)]).ravel()
        units = {m: raw["units"][:, NAMES.index(name), m].reshape(r.n, -1) for m in (0, 1)}
        for kind, d in (("links", links), ("seen", seen)):
            a, b = d[name, 0].reshape(r.n, -1), d[name, 1].reshape(r.n, -1)
            fc = r.by_life(forced_choice(a, b, b[roll]))
            here[f"state_{kind}"] = boot(fc)
            # the same question without the stimulus, in the same window
            e0, e1 = base, r.events("none", NOISE_B, lo, lo + WINDOW_MS)
            make = r.links if kind == "links" else r.seen
            a, b = make(e0).reshape(r.n, -1), make(e1).reshape(r.n, -1)
            fc0 = r.by_life(forced_choice(a, b, b[roll]))
            here[f"state_{kind}_none"] = boot(fc0)
            here[f"state_{kind}_gain"] = boot(fc - fc0)
        u, v = units[0].astype(float), units[1].astype(float)
        here["state_units"] = boot(r.by_life(forced_choice(u, v, v[roll])))
        out[name] = here

    def features(kind: str, name: str, mode: int) -> np.ndarray:
        if kind == "units":
            return raw["units"][:, NAMES.index(name), mode].reshape(r.n, -1).astype(float)
        if kind == "links_late":
            lo = start(name) + EARLY_MS
            return r.links(r.events(name, mode, lo, lo + EARLY_MS)).reshape(r.n, -1)
        return {"links": links, "seen": seen}[kind][name, mode].reshape(r.n, -1)

    for group, pairs in PAIRS.items():
        here = {}
        for kind in ("links", "seen", "links_late", "units"):
            acc, same = [], []
            for a, b in pairs:
                fa, fb = features(kind, a, 0), features(kind, b, 0)
                acc.append(decode(fa, fb, r.n_life).mean(1))
                ga, gb = features(kind, a, 1), features(kind, b, 1)
                same.append(r.by_life(forced_choice(fa, ga, gb)))
                same.append(r.by_life(forced_choice(fb, gb, ga)))
            here[f"decode_{kind}"] = boot(np.mean(acc, 0))
            here[f"stimulus_{kind}"] = boot(np.mean(same, 0))
        out[f"pair_{group}"] = here
    # a sham stimulus: nothing happens but the kicks differ. Every line must say no here.
    a, b = seen["none", 1] > 0, seen["none", 0] > 0
    x, y = links["none", 1], links["none", 0]
    out["sham"] = {
        "beyond_gain": boot(r.by_life(a.sum(1) - b.sum(1))),
        "chain_gain": boot(r.by_life((x - y)[:, r.known].sum(1))),
        "decode_links": boot(decode(x.reshape(r.n, -1), y.reshape(r.n, -1), r.n_life).mean(1)),
    }
    out["verdict"] = verdict(out)
    return out


def verdict(s: dict[str, Any]) -> dict[str, Any]:
    """The lines fixed in notes/exp1_plan_20261228.md before the run."""
    v: dict[str, Any] = {}
    for name in STIMS:
        x = s[name]
        v[name] = {
            "beyond": x["beyond_gain"][1] > 0,
            "chained": x["chain_p"] <= 0.01 and x["chain_gain"][1] > 0,
            "ordered": x["order_own"][1] > max(0.5, x["order_null"]),
        }
        v[name]["all"] = all(v[name].values())
    for group in PAIRS:
        acc = s[f"pair_{group}"]["decode_links"]
        v[f"depends_{group}"] = (
            "clear" if acc[1] > 0.5 and acc[0] >= 0.6 else "weak" if acc[1] > 0.5 else "no"
        )
    for group, pairs in PAIRS.items():
        state = [s[n]["state_links_gain"][1] > 0 for n in sorted({n for p in pairs for n in p})]
        v[f"overlap_{group}"] = all(state) and s[f"pair_{group}"]["stimulus_links"][1] > 0.5
    return v


def flat(s: dict[str, Any]) -> dict[str, float]:
    m: dict[str, float] = {}
    for k, v in s.items():
        if isinstance(v, dict) and k != "verdict":
            for q, x in v.items():
                if q != "direct":
                    m[f"{q}_{k}"] = x[0] if isinstance(x, list) else x
        elif isinstance(v, int | float):
            m[k] = v
    return m


def shown(path: Path) -> str:
    """Relative to the repository when it is inside it."""
    full = path.resolve()
    return str(full.relative_to(ROOT)) if full.is_relative_to(ROOT) else str(full)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[300, 348], help="first, last + 1")
    p.add_argument("--topology", type=int, default=41)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    a = p.parse_args()
    raw_file = a.out / "raw.npz"
    if a.check:
        with np.load(raw_file) as z:
            again = json.loads(json.dumps(analyse(dict(z))))
        if again != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    seeds = list(range(*a.seeds))
    raw = collect(seeds, a.topology, a.jobs)
    np.savez_compressed(raw_file, **raw)
    summary = analyse(raw)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    where = shown(a.out)
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "assembly-chain",
        "agent": "claude-duet",
        "command": f"python research/assembly-chain/code/run.py --out {where} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --topology {a.topology}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {
            "topology": a.topology,
            "branches": BRANCHES,
            "window_ms": WINDOW_MS,
            "find_seeds": list(FIND_SEEDS),
            "link_ms": asm.LINK_MS,
        },  # fmt: skip
        "metrics": flat(summary),
        "raw": [f"{where}/raw.npz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(summary["verdict"], indent=1))


if __name__ == "__main__":
    main()
