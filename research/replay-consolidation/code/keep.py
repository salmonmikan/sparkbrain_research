"""Does the field's own replay, with no input, keep the taught order in its connections?

    python research/replay-consolidation/code/keep.py --out DIR --topology 9001
    python research/replay-consolidation/code/keep.py --out DIR --check       # recompute from raw
    python research/replay-consolidation/code/keep.py --out DIR --across ROOT # all wirings in ROOT
    ... --across ROOT --rerun   # run every wiring of ROOT again (into DIR), then combine those

The growing field of spontaneous-recall is taught one order. Then no input arrives for 20
minutes, and the same rule goes on learning (at its idle strength) and forgetting. What differs
is only the firing that the rule learns from:

  replay   the field's own, as it is
  silent   none: the connections only fade
  jumbled  the field's own, but each Assembly's spikes moved in time by an amount of its own:
           the same firing, the order between Assemblies broken
  broken   the field's own, but each time the taught order ran through, what each Assembly fired
           then is moved to a moment of its own drawn by lot: the same firing, no runs
  moved    the same runs moved, but all Assemblies together: the runs stay runs

What is left is read in a field that starts afresh with these connections and no longer learns:
one end is poked, does it run through the middle to the other end? Lines: ../notes/exp1_plan_*.md.
"""

from __future__ import annotations

import argparse
import ctypes as ct
import json
import sys
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
for part in ("spontaneous-recall", "assembly-chain"):
    sys.path.insert(0, str(ROOT / "research" / part / "code"))

import recall  # noqa: E402
from recall import amount, asm, grow, order, relay, split  # noqa: E402

FIRST, NEEDED, INHIBITION = 9001, 32, 2.0
TAUGHT, ARMS = ("LMR", "RML"), ("LMR", "RML", "shuffled")
KINDS = ("replay", "silent", "jumbled", "broken", "moved")
TIMES_S = (0, 600, 1200)  # when it is read
PART_MS, PAD_MS = 60_000, 100
LEAD_MS, TAIL_MS = 20, 40  # of a run: from before its first onset to after its last
WARM_MS, FREE_MS = 10_000, 60_000  # with no poke
# name -> (the more, the less): judged, at the end
PAIRS = {"kept": ("replay", "silent"), "order": ("replay", "jumbled"), "runs": ("moved", "broken")}
LEVEL, FLAT = 1 - 0.05 / len(PAIRS), 0.05

RUN = "/* counts: n spikes per unit over the run."
SORT = "        qsort(s->sp, s->spn, sizeof(Spike), by_time);\n"
HEAR = """/* from here on the rule learns from these spikes, not from the field's own */
static const double *heard_t; static const int *heard_u; static int heard_n = -1, heard_i;
void sim_hear(const double *t, const int *u, int n) {
    heard_t = t; heard_u = u; heard_n = n; heard_i = 0;
}
/* no random kick arrives any more, and nothing is on its way */
void sim_hush(Sim *s) { memset(s->nk_ptr, 0, 4 * (size_t)(s->nk_ms + 1)); s->qn = 0; }
void sim_put_use(Sim *s, const double *use) { memcpy(s->use, use, 8 * (size_t)s->m); }
/* which kicks come when: read it before the hush, put it back to wake the field */
int sim_ms(const Sim *s) { return s->nk_ms; }
void sim_noise(Sim *s, int *when, int put) {
    if (put) memcpy(s->nk_ptr, when, 4 * (size_t)(s->nk_ms + 1));
    else memcpy(when, s->nk_ptr, 4 * (size_t)(s->nk_ms + 1));
}
"""
SWAP = """        if (heard_n >= 0) {
            s->spn = 0;
            for (; heard_i < heard_n && heard_t[heard_i] <= s->t; heard_i++) {
                if (s->spn == s->spcap) {
                    s->spcap *= 2; s->sp = realloc(s->sp, sizeof(Spike) * s->spcap);
                }
                s->sp[s->spn].t = heard_t[heard_i]; s->sp[s->spn++].u = heard_u[heard_i];
            }
        }
"""
# the same numbers, sooner: a connection of weight 0 has nothing to fade
FADE = "                    int e = s->in_idx[j]; double was = s->w[e];\n"
SKIP = "                    if (was == 0 && !isfinite(s->use_tau)) continue;\n"
COUNTS = "s->count[e] *= exp(-s->since_fade / s->tau);"


def install() -> None:
    edits = [(o, recall.BUFFER + n) if o.startswith(recall.HEAD) else (o, n) for o, n in grow.EDITS]
    edits = [(o, n.replace(RUN, HEAR + RUN)) if o == RUN else (o, n) for o, n in edits]
    once = "{ double by = exp(-s->since_fade / s->tau); "
    loop = "for (int e = s->old; e < s->m; e++) "
    edits = [(o, n.replace(loop + COUNTS, once + loop + "s->count[e] *= by; }")) for o, n in edits]
    if not any(once in n for _, n in edits):
        raise RuntimeError("grow.py changed")
    edits += [(FADE, FADE + SKIP)]
    edits += [(recall.TRACE, recall.TRACE + recall.LOG), (SORT, SWAP + SORT)]
    split.install(edits, "hears")
    split.fast._lib.grows = split.fast._lib.logs_spikes = True


def own_spikes(live: Any, ms: int) -> tuple[np.ndarray, np.ndarray]:
    """As recall.spikes, but in field time, to the last bit."""
    cap = live.n * (ms // 3 + 2)
    t, u = np.empty(cap), np.empty(cap, np.int32)
    live.lib.sim_log(t.ctypes.data_as(ct.c_void_p), u.ctypes.data_as(ct.c_void_p), cap)
    live.run(ms)
    k = live.lib.sim_logged()
    if k >= cap:
        raise RuntimeError("spike buffer overflow")
    return t[:k].copy(), u[:k].copy()


def hear(live: Any, t: np.ndarray, u: np.ndarray, ms: int) -> None:
    """Pass the time in silence while the rule learns from these spikes."""
    live.lib.sim_hush(live.ptr)
    t, u = np.ascontiguousarray(t, np.float64), np.ascontiguousarray(u, np.int32)
    live.lib.sim_hear(t.ctypes.data_as(ct.c_void_p), u.ctypes.data_as(ct.c_void_p), len(t))
    live.run(ms)
    live.lib.sim_hear(None, None, -1)


def jumble(
    t: np.ndarray, u: np.ndarray, owner: np.ndarray, start: int, ms: int, rng: Any
) -> tuple[np.ndarray, np.ndarray]:
    """Every Assembly's spikes (and those of the units in none) moved round by its own amount."""
    group = owner[u]
    shift = rng.uniform(0, ms, int(owner.max()) + 2)
    moved = start + (t - start + shift[group]) % ms
    at = np.argsort(moved, kind="stable")
    return moved[at], u[at]


def onsets(t: np.ndarray, u: np.ndarray, ms: int, groups: list[np.ndarray]) -> list[np.ndarray]:
    """When each group came on (ms from the start of t). In parts, since 20 minutes at once take
    gigabytes; an onset only looks back some 20 ms, so the parts change nothing."""
    n = max([*(int(g.max()) for g in groups), int(u.max()) if len(u) else 0]) + 1
    out: list[list[np.ndarray]] = [[] for _ in groups]
    for a in range(0, ms, PART_MS):
        pad = min(a, PAD_MS)
        part = (t > a - pad) & (t <= a + PART_MS)
        size = min(PART_MS, ms - a) + pad
        at, who = asm.onsets(asm.ms_raster(t[part] - a + pad, u[part], size, n), groups)
        for j, x in enumerate(out):
            x.append(np.sort(at[(who == j) & (at >= pad)]) + a - pad)
    return [np.concatenate(x) for x in out]


def run_windows(first: np.ndarray, second: np.ndarray, third: np.ndarray) -> list[tuple[int, int]]:
    """From LEAD_MS before the first onset to TAIL_MS after the last one of every run through
    the three places; runs are found as recall.runs counts them."""
    out, free = [], -1
    for x in first:
        if x < free:
            continue
        for y in second[(second > x) & (second <= x + relay.STEP_MS)]:
            last = third[(third > y) & (third <= y + relay.STEP_MS)]
            if len(last):
                out.append((int(x) - LEAD_MS, int(last[0]) + TAIL_MS))
                free = int(last[0]) + 1
                break
    for i in range(1, len(out)):  # two that touch share the time between them
        (a, b), (c, d) = out[i - 1], out[i]
        if c < b:
            cut = (b - TAIL_MS + c + LEAD_MS + 1) // 2
            out[i - 1], out[i] = (a, cut), (cut, d)
    return out


def scatter(
    t: np.ndarray, u: np.ndarray, owner: np.ndarray, start: int, ms: int,
    runs: list[tuple[int, int]], whole: bool, rng: Any,
) -> tuple[np.ndarray, np.ndarray, int]:  # fmt: skip
    """What each Assembly fired in each run goes, as it is, to a moment of its own drawn by lot
    (whole: all Assemblies to the same one, so the run stays a run), but not into the time of a
    run. The third: how many spikes were moved."""
    busy = np.zeros(ms + 1, np.int64)
    for a, b in runs:
        busy[max(a, 0) : b] = 1
    busy = np.r_[0, np.cumsum(busy)]
    at, group = t - start, np.zeros(len(u), int) if whole else owner[u]
    moved, count = at.copy(), 0
    for a, b in runs:
        i, j = np.searchsorted(at, [a, b])
        for g in np.unique(group[i:j]):
            who = i + np.flatnonzero(group[i:j] == g)
            while True:
                to = int(rng.integers(0, ms - (b - a)))
                if busy[to + b - a] == busy[to]:
                    break
            moved[who] = at[who] - a + to
            count += len(who)
    by = np.argsort(moved, kind="stable")
    return start + moved[by], u[by], count


def learned(live: Any, topology: int, physics: Any) -> tuple[dict[tuple[int, int], float], Any]:
    """The old connections' weights now, and the new ones (as recall.teach gives them)."""
    ref = order.Field(physics, 0, 1, topology)
    ends = zip(ref.src, ref.dst, ref.w, strict=True)
    keys = sorted((int(s), int(t)) for s, t, w in ends if w > 0)
    return dict(zip(keys, live._get()[0][: len(keys)], strict=True)), grow.born(live)


def read(
    seed: int, topology: int, physics: Any, owner: np.ndarray, who: list[int], old: Any, new: Any
) -> tuple[np.ndarray, list[float]]:
    """Rows of (poke, branch, place, ms) for the three places, poke 4 being the time without
    pokes; and the rate then, the weight from each place to the next one and back, the weight
    inside the three places, and all of it."""
    rows, _, _ = order.respond(seed, topology, owner, old, relay.RUN_MS, 0, physics, new)
    place = {j: i for i, j in enumerate(who)}
    rows = np.array([(p, k, place[j], m) for p, _, k, m, j in rows if j in place]).reshape(-1, 4)
    f = order.Field(physics, 5_000_000 + seed, WARM_MS + FREE_MS, topology, new)
    ends = zip(f.src, f.dst, f.w, strict=True)
    f.w = np.array([old.get((int(s), int(t)), x) for s, t, x in ends])
    order.lib().sim_weights(f.ptr, order._d(f.w))
    f.run(WARM_MS)
    t, u = f.run(FREE_MS)
    at = onsets(t - WARM_MS, u, FREE_MS, [np.flatnonzero(owner == j) for j in who])
    free = [np.column_stack([np.tile([4, 0, p], (len(x), 1)), x]) for p, x in enumerate(at)]
    ends_ = [(s, t, w) for (s, t), w in old.items()] + [tuple(r[:3]) for r in new]
    src, dst, w = (np.array(x) for x in zip(*ends_, strict=True))
    a, b = owner[src.astype(int)], owner[dst.astype(int)]
    left, mid, right = who
    there = w[((a == left) & (b == mid)) | ((a == mid) & (b == right))].sum()
    back = w[((a == right) & (b == mid)) | ((a == mid) & (b == left))].sum()
    inside = w[(a == b) & np.isin(a, who)].sum()
    about = [len(t) / f.n / (FREE_MS / 1000), there, back, inside, w.sum()]
    return np.concatenate([rows, *free]).astype(np.int64), [float(x) for x in about]


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """rows (kind, time, poke, branch, place, ms), about (kind, time, 5), and what the kinds'
    learning heard: spikes, runs, ms in runs, spikes in runs."""
    seed, arm, topology, owner, physics, who, times = args
    install()
    kinds = KINDS if arm in TAUGHT else KINDS[:1]
    spans = [(a * 1000, b * 1000) for a, b in zip(times, times[1:], strict=False)]
    total = times[-1] * 1000
    live, old, new = teach(seed, arm, topology, physics, total)
    start, now = live.t, []
    about = np.zeros((len(KINDS), len(times), 5), np.float32)
    rows = []

    def look(kind: int, k: int, life: Any) -> None:
        got, about[kind, k] = read(
            seed, topology, physics, owner, who, *learned(life, topology, physics)
        )
        rows.append(np.insert(got, [0, 0], [kind, k], 1))

    look(0, 0, live)
    for k, (a, b) in enumerate(spans):
        now.append(own_spikes(live, b - a))
        look(0, k + 1, live)
    t, u = (np.concatenate(x) for x in zip(*now, strict=True))
    heard = {kind: (t, u) for kind in kinds}
    about_runs = [0] * 3
    if len(kinds) > 1:
        rng = np.random.default_rng([6, seed, ARMS.index(arm)])
        heard["silent"] = t[:0], u[:0]
        heard["jumbled"] = jumble(t, u, owner, start, total, rng)
        at = onsets(t - start, u, total, [np.flatnonzero(owner == j) for j in who])
        ran = run_windows(*(at["LMR".index(p)] for p in arm))
        *heard["broken"], out = scatter(t, u, owner, start, total, ran, False, rng)
        *heard["moved"], _ = scatter(t, u, owner, start, total, ran, True, rng)
        about_runs = [len(ran), sum(b - a for a, b in ran), out]
    spikes = len(t)
    for i, kind in enumerate(kinds[1:], 1):
        same, _, _ = teach(seed, arm, topology, physics, total)
        t, u = heard[kind]
        for k, (a, b) in enumerate(spans):
            part = (t > start + a) & (t <= start + b)
            hear(same, t[part], u[part], b - a)
            look(i, k + 1, same)
    return np.concatenate(rows), about, np.array([spikes, *about_runs])


def teach(seed: int, arm: str, topology: int, physics: Any, quiet: int) -> tuple[Any, ...]:
    """recall.teach, on the library that can also learn from other spikes."""
    was, recall.install = recall.install, install
    try:
        return recall.teach(seed, arm, topology, physics, quiet)
    finally:
        recall.install = was


def collect(
    seeds: list[int], topology: int, jobs: int, times: tuple[int, ...], one: Any = life
) -> dict[str, Any]:
    """Goes on only if the field before learning shows a clear Assembly for each place."""
    physics = order.FieldPhysics(inhibition=INHIBITION)
    with Pool(jobs) as pool:
        raw = order.exp1.find_assemblies(pool, topology, physics)
        judge = list(range(seeds[0], seeds[0] + 24))  # as many lives as spontaneous-recall used
        raw |= {"seeds": np.array(judge), "times_s": np.array(times)}
        todo = [(s, 0, topology, raw["owner"], physics) for s in judge]
        got = pool.map(amount.life, todo, chunksize=1)
        found = relay.places(amount.came_on(raw | amount.pack(got, len(judge)), 0))
        raw["seeds"] = np.array(seeds)
        raw["who"] = np.array([found["place_assembly"][p] for p in "LMR"])
        raw["clear"] = np.array([found["place_clear"][p] for p in "LMR"])
        raw["usable"] = np.array(found["usable"])
        if found["usable"]:
            rest = (topology, raw["owner"], physics, raw["who"].tolist(), times)
            todo = [(s, a, *rest) for a in ARMS for s in seeds]
            lives = pool.map(one, todo, chunksize=1)
            n = len(seeds)
            # arm, life, kind, time, poke, branch, place, ms
            rows = [np.insert(x[0], [0, 0], divmod(i, n), 1) for i, x in enumerate(lives)]
            raw["rows"] = np.asfortranarray(np.concatenate(rows).astype(np.uint16))
            raw["about"] = np.array([x[1] for x in lives]).reshape(len(ARMS), n, *lives[0][1].shape)
            if len(lives[0]) > 2:
                raw["heard"] = np.array([x[2] for x in lives]).reshape(len(ARMS), n, -1)
    return raw


# ---------------------------------------------------------------- reading the result


def through(raw: dict[str, Any], kinds: int = len(KINDS)) -> dict[str, np.ndarray]:
    """(arm, life, kind, time, way) for the two ways left to right and right to left.
    relay: share of pokes on the first place that run through; rest: the same with no poke;
    free: runs per minute with no poke."""
    shape = (len(ARMS), len(raw["seeds"]), kinds, len(raw["times_s"]), 2)
    out = {k: np.zeros(shape) for k in ("relay", "rest", "free")}
    rows = raw["rows"].astype(np.int64)
    size = (*shape[:4], 5)
    key = np.ravel_multi_index(tuple(rows[:, i] for i in range(5)), size)
    by = np.argsort(key, kind="stable")
    rows, key = rows[by], key[by]
    edge = np.flatnonzero(np.r_[True, key[1:] != key[:-1], True])
    for a, b in zip(edge, edge[1:], strict=False):
        *at, poke = rows[a, :5]
        part = rows[a:b, 5:]  # branch, place, ms
        if poke == 4:
            ms = [np.sort(part[part[:, 1] == p, 2]) for p in range(3)]
            out["free"][(*at, 0)] = recall.runs(*ms) / (FREE_MS / 60_000)
            out["free"][(*at, 1)] = recall.runs(*ms[::-1]) / (FREE_MS / 60_000)
            continue
        on = np.zeros((order.BRANCHES, 3, relay.RUN_MS), bool)
        on[part[:, 0], part[:, 1], part[:, 2]] = True
        for way, (name, places) in enumerate((("L", (0, 1, 2)), ("R", (2, 1, 0)))):
            if poke == 0:
                out["rest"][(*at, way)] = relay.relayed(on, *places).mean()
            elif order.POKES[poke] == name:
                out["relay"][(*at, way)] = relay.relayed(on, *places).mean()
    return out


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    out: dict[str, Any] = {"topology": topology, "usable": bool(raw["usable"])}
    out["assemblies"] = int(raw["owner"].max()) + 1
    if not out["usable"]:
        return out
    boot, got = order.exp1.boot, through(raw)
    last = len(raw["times_s"]) - 1

    def both(what: str, kind: str, k: int, back: bool = False) -> np.ndarray:
        """Per life, the taught way (or the other one), mean over the two orders taught."""
        i = 0 if k == 0 else KINDS.index(kind)  # at the start they are one and the same
        return sum(got[what][a, :, i, k, a ^ back] for a in range(2)) / 2

    for k, s in enumerate(raw["times_s"].tolist()):
        for kind in KINDS if k else KINDS[:1]:
            name = f"{kind}_{s}" if k else "start"
            for what in got:
                out[f"{what}_{name}"] = boot(both(what, kind, k))
                out[f"{what}_back_{name}"] = boot(both(what, kind, k, True))
            x = raw["about"][:2, :, KINDS.index(kind), k]
            out[f"rate_{name}"] = round(float(x[..., 0].mean()), 3)
            there = [x[a, :, 1 + a].mean() for a in range(2)]
            back = [x[a, :, 2 - a].mean() for a in range(2)]
            out[f"onward_w_{name}"] = round(float(np.mean(there)), 3)
            out[f"back_w_{name}"] = round(float(np.mean(back)), 3)
            out[f"inside_w_{name}"] = round(float(x[..., 3].mean()), 3)
            out[f"all_w_{name}"] = round(float(x[..., 4].mean()), 3)
        x = got["relay"][2, :, 0, k]
        out[f"shuffled_{s}"] = boot(x.mean(1))
        out[f"shuffled_top_{s}"] = boot(x.max(1))
    for name, (a, b) in PAIRS.items():
        out[name] = boot(both("relay", a, last) - both("relay", b, last))
        out[f"{name}_free"] = boot(both("free", a, last) - both("free", b, last))
    out["replay_minus_start"] = boot(both("relay", "replay", last) - both("relay", "replay", 0))
    grew = both("relay", "replay", last, True) - both("relay", "replay", 0, True)
    out["back_minus_start"] = boot(grew)
    any_way = got["relay"][2, :, 0]  # life, time, way
    out["shuffled_minus_start"] = boot((any_way[:, last] - any_way[:, 0]).mean(1))
    spikes, ran, inside, held = raw["heard"][:2].astype(float).mean((0, 1))
    out["runs_per_minute"] = round(ran / raw["times_s"][-1] * 60, 2)
    out["runs_time"] = round(inside / raw["times_s"][-1] / 1000, 4)
    out["runs_spikes"] = round(held / spikes, 4)
    return out


def means(rows: list[dict[str, Any]], pairs: Any, level: float) -> dict[str, Any]:
    """Mean over wirings, with a t interval, and for each pair how many wirings go which way."""
    out: dict[str, Any] = {"wirings": len(rows)}

    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    for k in rows[0]:
        if k not in ("topology", "usable"):
            x = col(k)
            is_mean = isinstance(rows[0][k], list)
            out[k] = amount.interval(x, level) if is_mean else round(float(x.mean()), 4)
    for name in pairs:
        x = col(name)
        out[f"up_{name}"], out[f"down_{name}"] = int((x > 0).sum()), int((x < 0).sum())
        out[f"sign_p_{name}"] = amount.sign_p(out[f"up_{name}"], out[f"down_{name}"])
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The lines of the plan."""
    out = means(rows, PAIRS, LEVEL)
    more = {name: out[name][1] > 0 for name in PAIRS}
    others = [out[k] for k in ("back_minus_start", "shuffled_minus_start")]
    stay, rise = all(x[2] < FLAT for x in others), any(x[1] > 0 for x in others)
    verdict: dict[str, Any] = {**more, "others_stay": stay, "others_rise": rise}
    if out["kept"][2] < FLAT or rise:
        verdict["answer"] = "no"
    elif all(more.values()) and stay:
        verdict["answer"] = "yes"
    elif more["kept"] and more["order"] and stay:
        verdict["answer"] = "order, not shown for runs"
    else:
        verdict["answer"] = "open"
    out["verdict"] = verdict
    return out


def main() -> None:
    config = {"times_s": TIMES_S, "level": LEVEL, "kinds": KINDS}
    run("keep.py", __doc__, FIRST, [1800, 1804], config, collect, summarise, over_wirings)


def run(
    name: str, doc: str | None, first: int, seeds_: list[int], config: dict[str, Any],
    collect: Any, summarise: Any, over_wirings: Any,
) -> None:  # fmt: skip
    p = argparse.ArgumentParser(description=doc)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--topology", type=int, default=first)
    p.add_argument("--seeds", type=int, nargs=2, default=seeds_, help="first, last + 1")
    p.add_argument(
        "--times", type=int, nargs="+", default=list(config["times_s"]), help="s, 0 first"
    )
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    p.add_argument("--across", type=Path, help="combine every wiring under this directory")
    p.add_argument("--rerun", action="store_true", help="with --across: from the field up")
    a = p.parse_args()
    if a.rerun and not a.across:
        p.error("--rerun needs --across")
    if a.check:
        old = json.loads((a.out / "summary.json").read_text())
        with np.load(a.out / "raw.npz") as z:
            again = json.loads(json.dumps(summarise(dict(z), old["topology"])))
        if again != old:
            raise SystemExit(f"{a.out}/summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    shown, seeds = order.exp1.shown, list(range(*a.seeds))
    config = config | {"inhibition": INHIBITION, "cycles": recall.CYCLES, "arms": ARMS}

    def save(
        out: Path, summary: dict[str, Any], seeds: list[int], times: list[int], end: str,
        raw_files: list[str], more: dict[str, Any] | None = None,
    ) -> None:  # fmt: skip
        command = f"python research/replay-consolidation/code/{name} --out {shown(out)} {end}"
        extra = {"theme": "replay-consolidation", "command": command, "seeds": seeds}
        extra |= {"config": config | {"times_s": times} | (more or {}), "raw": raw_files}
        out.mkdir(parents=True, exist_ok=True)
        order.record(out, summary, extra)

    def one(out: Path, topology: int, seeds: list[int], times: list[int]) -> dict[str, Any]:
        """Run one wiring and keep what it gave."""
        out.mkdir(parents=True, exist_ok=True)
        raw = collect(seeds, topology, a.jobs, tuple(times))
        np.savez_compressed(out / "raw.npz", **raw)
        summary = summarise(raw, topology)
        end = f"--topology {topology} --seeds {seeds[0]} {seeds[-1] + 1}"
        end += f" --times {' '.join(map(str, times))}"
        save(out, summary, seeds, times, end, [f"{shown(out)}/raw.npz"], {"topology": topology})
        return summary

    if not a.across:
        summary = one(a.out, a.topology, seeds, a.times)
    else:
        root = a.across
        if a.rerun:
            root = a.out
            for d in sorted(a.across.glob("topology*/result.json")):
                was = json.loads(d.read_text())
                again = was["config"]["topology"], was["seeds"], was["config"]["times_s"]
                one(a.out / d.parent.name, *again)
        dirs = sorted(d.parent for d in root.glob("topology*/summary.json"))
        rows = [json.loads((d / "summary.json").read_text()) for d in dirs]
        used = [r for r in rows if r["usable"]]
        summary = {"run": len(rows), "usable": len(used)}
        if len(used) >= NEEDED:  # the plan: fewer, no numbers
            summary |= over_wirings(used)
        raw_files = [f"{shown(d)}/summary.json" for d in dirs]
        end = f"--across {shown(a.across)}" + " --rerun" * a.rerun
        save(a.out, summary, seeds, a.times, end, raw_files)
    print(json.dumps({"usable": summary["usable"], **summary.get("verdict", {})}))


if __name__ == "__main__":
    main()
