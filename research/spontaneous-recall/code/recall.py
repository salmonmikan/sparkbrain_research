"""With no input at all, does the taught order come up by itself?

    python research/spontaneous-recall/code/recall.py --out DIR --topology 600
    python research/spontaneous-recall/code/recall.py --out DIR --check       # recompute from raw
    python research/spontaneous-recall/code/recall.py --out DIR --across ROOT # all wirings in ROOT

The growing field of assembly-chain experiment 8 is taught left-middle-right, right-middle-left,
a shuffled order, or nothing. Then no input ever arrives again, and we count how often the three
places' Assemblies come on in each order. Two ways of going on: "held", the connections as they
are one second after the last poke, in a field that starts afresh and no longer learns; and
"alive", the very field that was taught, still learning at its idle strength.
Lines: ../notes/exp1_plan_20261229.md.
"""

from __future__ import annotations

import argparse
import ctypes as ct
import json
import sys
from itertools import permutations
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "research/assembly-chain/code"))

import amount  # noqa: E402
import assembly as asm  # noqa: E402
import grow  # noqa: E402
import grown  # noqa: E402
import order  # noqa: E402
import relay  # noqa: E402
import split  # noqa: E402

INHIBITION, CYCLES, FIRST = 2.0, 20, 600
NEEDED, REFERENCE = 32, 16  # usable wirings: the main run, the ones for reference
LEVEL, SAME = 1 - 0.05 / 2, 2.0  # two ways of going on are judged; runs per minute
AGAINST = ("reverse", "shuffled", "none", "chance")
ARMS = ("LMR", "RML", "shuffled", "none")
MODES = ("held", "alive")
SETTLE_MS, QUIET_MS = 10_000, 120_000
STEP_MS, SHIFTS = relay.STEP_MS, 20
ORDERS = ["".join(p) for p in permutations("LMR")]
TAUGHT = ("LMR", "RML")

# ---------------------------------------------------------------- running the field

TRACE = "        if (trace) trace[step] = s->spn;\n"
LOG = """        if (log_n >= 0) for (int i = 0; i < s->spn && log_n < log_cap; i++) {
            log_t[log_n] = s->sp[i].t; log_u[log_n++] = s->sp[i].u;
        }
"""
HEAD = "/* counts: n spikes per unit over the run."
BUFFER = """static double *log_t; static int *log_u, log_n = -1, log_cap;
void sim_log(double *t, int *u, int cap) { log_t = t; log_u = u; log_n = 0; log_cap = cap; }
int sim_logged(void) { int n = log_n; log_n = -1; return n; }
"""


def edits() -> list[tuple[str, str]]:
    x = [(old, BUFFER + new) if old.startswith(HEAD) else (old, new) for old, new in grow.EDITS]
    return [*x, (TRACE, TRACE + LOG)]


def install() -> None:
    """The library whose fields can grow, which can also write down who fired when."""
    # its own mark: with "grows", a library loaded by grow.install() would be taken for this one
    split.install(edits(), "logs_spikes")
    split.fast._lib.grows = True  # grow.use asks for this


def spikes(live: Any, ms: int) -> tuple[np.ndarray, np.ndarray]:
    """Advance a FastLive; spike times (ms from now) and units."""
    cap = live.n * (ms // 3 + 2)
    t, u = np.empty(cap), np.empty(cap, np.int32)
    live.lib.sim_log(t.ctypes.data_as(ct.c_void_p), u.ctypes.data_as(ct.c_void_p), cap)
    start = live.t
    live.run(ms)
    k = live.lib.sim_logged()
    if k >= cap:
        raise RuntimeError("spike buffer overflow")
    return t[:k] - start, u[:k].copy()


def teach(
    seed: int, arm: str, topology: int, physics: Any, quiet: int, kind: str = "grow"
) -> tuple[Any, ...]:
    """The taught field one second after the last poke, its old weights and its new links.
    ``kind``: "grow", or "one", the learning of assembly-chain experiments 2-6 (nothing grows)."""
    install()
    ref = order.Field(physics, 0, 1, topology)
    cycles = [] if arm == "none" else relay.cycles(arm, seed, CYCLES)
    total = order.TRAIN_SETTLE_MS + CYCLES * order.EVERY_MS + order.REST_MS
    mech = order.UsePlasticity(grown.WIDE if kind == "grow" else order.RULE)
    live = order.FastLive(physics, 1_000_000 + seed, mech, total + quiet, topology)
    if kind == "grow":
        grow.use(live, ref.src, ref.dst, ref.w, grown.GROWTH["grow"], seed)
    live.run(order.TRAIN_SETTLE_MS)
    for pokes in cycles:
        live.inject(pokes)
        live.run(order.EVERY_MS)
    live.run(total - live.t)
    links = zip(ref.src, ref.dst, ref.w, strict=True)
    keys = sorted((int(s), int(t)) for s, t, w in links if w > 0)
    old = dict(zip(keys, live._get()[0][: len(keys)], strict=True))
    return live, old, grow.born(live) if kind == "grow" else np.zeros((0, 4))


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, Any]:
    """Rows of (mode, place, ms) and per mode the rate (Hz) and the rate held for 200 ms."""
    seed, arm, topology, owner, physics, who, quiet, kind = args
    groups = [np.flatnonzero(owner == j) for j in who]
    live, old, new = teach(seed, arm, topology, physics, SETTLE_MS + quiet, kind)
    f = order.Field(physics, 3_000_000 + seed, SETTLE_MS + quiet, topology, new)
    if arm != "none":
        ends = zip(f.src, f.dst, f.w, strict=True)
        f.w = np.array([old.get((int(s), int(t)), x) for s, t, x in ends])
        order.lib().sim_weights(f.ptr, order._d(f.w))
    f.run(SETTLE_MS)
    live.run(SETTLE_MS)
    t, u = f.run(quiet)
    rows, about = [], []
    for mode, (t, u) in enumerate([(t - SETTLE_MS, u), spikes(live, quiet)]):  # noqa: B020
        ms, a = asm.onsets(asm.ms_raster(t, u, quiet, f.n), groups)
        rows.append(np.stack([np.full_like(ms, mode), a, ms], 1))
        about.append([len(t) / f.n / (quiet / 1000), order.held(t, f.n, 20), len(new)])
    return np.concatenate(rows), about


def collect(
    seeds: list[int], topology: int, jobs: int, physics: Any, quiet: int, kind: str
) -> dict[str, Any]:
    """Goes on only if the field before learning shows a clear Assembly for each place."""
    with Pool(jobs) as pool:
        raw = order.exp1.find_assemblies(pool, topology, physics)
        raw |= {"seeds": np.array(seeds), "quiet_ms": np.array(quiet)}
        todo = [(s, 0, topology, raw["owner"], physics) for s in seeds]
        got = pool.map(amount.life, todo, chunksize=1)
        found = relay.places(amount.came_on(raw | amount.pack(got, len(seeds)), 0))
        raw["who"] = np.array([found["place_assembly"][p] for p in "LMR"])
        raw["clear"] = np.array([found["place_clear"][p] for p in "LMR"])
        raw["usable"] = np.array(found["usable"])
        if found["usable"]:
            who = raw["who"].tolist()
            rest = (topology, raw["owner"], physics, who, quiet, kind)
            todo = [(s, a, *rest) for a in ARMS for s in seeds]
            lives = pool.map(life, todo, chunksize=1)
            n = len(seeds)
            # arm, life, mode, place, ms
            rows = [np.insert(r, [0, 0], divmod(i, n), 1) for i, (r, _) in enumerate(lives)]
            raw["onsets"] = np.asfortranarray(np.concatenate(rows).astype(np.uint32))
            raw["about"] = np.array([x for _, x in lives], np.float32).reshape(len(ARMS), n, 2, 3)
    return raw


# ---------------------------------------------------------------- reading the result


def runs(first: np.ndarray, second: np.ndarray, third: np.ndarray, step: int = STEP_MS) -> int:
    """How often second comes on 1-80 ms (``step``) after first and third 1-80 ms after that. A
    run is counted once: the next one may only start after this one has ended."""
    count, free = 0, -1
    lo, hi = (np.searchsorted(second, first + x, "right") for x in (0, step))
    for x, i, j in zip(first, lo, hi, strict=True):
        if x < free or i == j:
            continue
        for y in second[i:j]:
            k = np.searchsorted(third, y, "right")
            if k < len(third) and third[k] <= y + step:
                count, free = count + 1, third[k] + 1
                break
    return count


def per_minute(raw: dict[str, Any], mode: int) -> dict[str, np.ndarray]:
    """order: (arm, life, one of the six orders) runs per minute; chance: the same with each
    Assembly's onsets moved round by its own random amount; on: onsets per minute (L, M, R);
    quarter: (arm, life, LMR or RML, quarter of the time) runs per minute."""
    n, quiet = len(raw["seeds"]), int(raw["quiet_ms"])
    ev = raw["onsets"].astype(np.int64)
    ev = ev[ev[:, 2] == mode]
    out = {k: np.zeros((len(ARMS), n, len(ORDERS))) for k in ("order", "chance")}
    out["on"] = np.zeros((len(ARMS), n, 3))
    out["quarter"] = np.zeros((len(ARMS), n, len(TAUGHT), 4))
    rng = np.random.default_rng(1)
    for a in range(len(ARMS)):
        for i in range(n):
            mine = ev[(ev[:, 0] == a) & (ev[:, 1] == i)]
            at = [np.sort(mine[mine[:, 3] == p, 4]) for p in range(3)]
            out["on"][a, i] = [len(x) for x in at]
            for o, name in enumerate(ORDERS):
                out["order"][a, i, o] = runs(*(at["LMR".index(p)] for p in name))
            for q in range(4):
                part = [x[(x >= q * quiet // 4) & (x < (q + 1) * quiet // 4)] for x in at]
                for w, name in enumerate(TAUGHT):
                    got = runs(*(part["LMR".index(p)] for p in name))
                    out["quarter"][a, i, w, q] = got * 4
            for _ in range(SHIFTS):
                moved = [np.sort((x + rng.integers(quiet)) % quiet) for x in at]
                for name in TAUGHT:
                    got = runs(*(moved["LMR".index(p)] for p in name))
                    out["chance"][a, i, ORDERS.index(name)] += got / SHIFTS
    return {k: v / (quiet / 60_000) for k, v in out.items()}


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    boot = order.exp1.boot
    out: dict[str, Any] = {"topology": topology, "usable": bool(raw["usable"])}
    out |= {"assemblies": int(raw["owner"].max()) + 1, "inhibition": float(raw["inhibition"])}
    if not out["usable"]:
        return out
    arm = {a: i for i, a in enumerate(ARMS)}
    other = dict(zip(TAUGHT, reversed(TAUGHT), strict=True))
    for m, mode in enumerate(MODES):
        got = per_minute(raw, m)
        at = {o: ORDERS.index(o) for o in TAUGHT}

        def both(kind: str, which: Any) -> np.ndarray:  # per life, mean of the two taught ways
            return sum(got[kind][arm[which(o)], :, at[o]] for o in TAUGHT) / 2  # noqa: B023

        rate = {
            "taught": both("order", lambda o: o),
            "reverse": both("order", lambda o: other[o]),
            "shuffled": both("order", lambda o: "shuffled"),
            "none": both("order", lambda o: "none"),
        }
        for k, x in rate.items():
            out[f"{k}_{mode}"] = boot(x)
        for k in AGAINST[:3]:
            out[f"over_{k}_{mode}"] = boot(rate["taught"] - rate[k])
        out[f"over_chance_{mode}"] = boot(rate["taught"] - both("chance", lambda o: o))
        for o in TAUGHT:
            out[f"taught_{o}_{mode}"] = boot(got["order"][arm[o], :, at[o]])
            first = got["on"][arm[o], :, "LMR".index(o[0])]
            # of the times the taught order's first place comes on, how many run through?
            out[f"through_{o}_{mode}"] = boot(got["order"][arm[o], :, at[o]], first)
        for q in range(4):
            x = [got["quarter"][arm[o], :, w, q].mean() for w, o in enumerate(TAUGHT)]
            out[f"taught_q{q + 1}_{mode}"] = round(float(np.mean(x)), 3)
        # of all runs through the three places, how many are in the order that was taught?
        for a in ARMS:
            x = got["order"][arm[a]]
            for o in TAUGHT:
                out[f"share_{o}_in_{a}_{mode}"] = boot(x[:, at[o]], x.sum(1))
            out[f"on_{a}_{mode}"] = [round(float(v), 2) for v in got["on"][arm[a]].mean(0)]
        about = raw["about"][:, :, m]
        out[f"rate_hz_{mode}"] = [round(float(v), 3) for v in about[..., 0].mean(1)]
        out[f"runaway_{mode}"] = int((about[..., 1] >= amount.weaker.HIGH_HZ).sum())
        out[f"passes_{mode}"] = all(out[f"over_{k}_{mode}"][1] > 0 for k in AGAINST)
    out["new_links"] = [round(float(v), 1) for v in raw["about"][:, :, 0, 2].mean(1)]
    return out


def over_wirings(rows: list[dict[str, Any]], judged: bool) -> dict[str, Any]:
    """The lines of the plan. Mean over wirings with a t interval."""

    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    def mean(x: np.ndarray) -> list[float]:
        return amount.interval(x, LEVEL)

    out: dict[str, Any] = {"wirings": len(rows)}
    verdict = {}
    for mode in MODES:
        for k in ("taught", *AGAINST[:3], *(f"over_{k}" for k in AGAINST)):
            out[f"{k}_{mode}"] = mean(col(f"{k}_{mode}"))
        out[f"chance_{mode}"] = mean(col(f"taught_{mode}") - col(f"over_chance_{mode}"))
        ways = np.stack([col(f"taught_{o}_{mode}") for o in TAUGHT])
        out[f"median_{mode}"] = round(float(np.median(ways)), 3)
        for k in ("through", "share"):
            name = "{}_{}" if k == "through" else "share_{0}_in_{0}"
            x = sum(col(f"{name.format(o if k == 'share' else k, o)}_{mode}") for o in TAUGHT) / 2
            out[f"{k}_{mode}"] = mean(x)
        for a, arms in {
            "reverse": reversed(TAUGHT),
            "shuffled": ["shuffled"] * 2,
            "none": ["none"] * 2,
        }.items():
            x = [col(f"share_{o}_in_{b}_{mode}") for o, b in zip(TAUGHT, arms, strict=True)]
            out[f"share_{a}_{mode}"] = mean(sum(x) / 2)
        for q in range(1, 5):
            out[f"taught_q{q}_{mode}"] = round(float(col(f"taught_q{q}_{mode}").mean()), 3)
        hz = np.array([r[f"rate_hz_{mode}"] for r in rows]).mean(0)
        out |= {f"rate_{a}_{mode}": round(float(x), 3) for a, x in zip(ARMS, hz, strict=True)}
        out[f"runaway_{mode}"] = int(col(f"runaway_{mode}").sum())
        out[f"passes_{mode}"] = int(col(f"passes_{mode}").sum())
        over = [out[f"over_{k}_{mode}"] for k in AGAINST]
        more = all(x[1] > 0 for x in over)
        verdict[mode] = {
            "more": more,
            "general": more and out[f"passes_{mode}"] >= relay.ENOUGH * len(rows),
            "same": all(x[1] > -SAME and x[2] < SAME for x in over),
        }
    if judged:
        out["verdict"] = verdict
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[1700, 1724], help="first, last + 1")
    p.add_argument("--topology", type=int, default=FIRST)
    p.add_argument("--inhibition", type=float, default=INHIBITION)
    p.add_argument("--quiet", type=int, default=QUIET_MS, help="ms without input that are read")
    p.add_argument("--kind", choices=("grow", "one"), default="grow", help="one: nothing grows")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    p.add_argument("--across", type=Path, help="combine every wiring under this directory")
    a = p.parse_args()
    if a.check:
        old = json.loads((a.out / "summary.json").read_text())
        with np.load(a.out / "raw.npz") as z:
            again = json.loads(json.dumps(summarise(dict(z), old["topology"])))
        if again != old:
            raise SystemExit(f"{a.out}/summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    shown, seeds = order.exp1.shown, list(range(*a.seeds))
    command = f"python research/spontaneous-recall/code/recall.py --out {shown(a.out)}"
    command += f" --inhibition {a.inhibition:g} --kind {a.kind}"
    config = {"inhibition": a.inhibition, "kind": a.kind, "cycles": CYCLES, "quiet_ms": a.quiet}
    config |= {"settle_ms": SETTLE_MS, "step_ms": STEP_MS, "gap_ms": relay.GAP_MS, "level": LEVEL}
    if a.across:
        dirs = sorted(d.parent for d in a.across.glob("topology*/summary.json"))
        rows = [json.loads((d / "summary.json").read_text()) for d in dirs]
        used = [r for r in rows if r["usable"]]
        summary: dict[str, Any] = {"run": len(rows), "usable": len(used)}
        main_run = a.kind == "grow" and a.inhibition == INHIBITION
        if len(used) >= (NEEDED if main_run else REFERENCE):  # the plan: fewer, no numbers
            summary |= over_wirings(used, main_run)
        command += f" --across {shown(a.across)}"
        raw_files = [f"{shown(d)}/summary.json" for d in dirs]
    else:
        physics = order.FieldPhysics(inhibition=a.inhibition)
        raw = collect(seeds, a.topology, a.jobs, physics, a.quiet, a.kind)
        raw["inhibition"] = np.array(a.inhibition)
        np.savez_compressed(a.out / "raw.npz", **raw)
        summary = summarise(raw, a.topology)
        config["topology"] = a.topology
        command += f" --topology {a.topology} --seeds {a.seeds[0]} {a.seeds[1]}"
        command += f" --quiet {a.quiet}"
        raw_files = [f"{shown(a.out)}/raw.npz"]
    extra = {"theme": "spontaneous-recall", "command": command, "seeds": seeds}
    order.record(a.out, summary, extra | {"config": config, "raw": raw_files})
    print(json.dumps({"usable": summary["usable"], **summary.get("verdict", {})}))


if __name__ == "__main__":
    main()
