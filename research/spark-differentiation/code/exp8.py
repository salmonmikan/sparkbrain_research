"""spark-differentiation, experiment 8: the elder and the young of a pair quiet each other.

    python code/exp8.py --out results/exp8        (from research/spark-differentiation)

The fields, lives, twins and the guard are those of experiment 7: eight elder Sparks live through
the first 2 minutes; when left and right are swapped eight young ones with the same connections
are born beside them, and what goes out of the young is guarded. Four fields go on from the same
trunk:

  none   nobody is born
  kept   the young are born, nobody quiets anybody (experiment 7)
  rival  as ``kept``, and the two of a pair quiet each other (the links of experiment 1)
  other  as ``rival``, but each elder and the young one of the next pair: as many links, as
         strong, not between twins

Does the field then lean on the elder for the first experience and on the young for the second?
Plan and lines: ../notes/exp8_plan_20261229.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from dataclasses import replace
from functools import lru_cache
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import lab  # noqa: E402
from exp2 import PLACE, THIRD_LAB  # noqa: E402
from exp3 import BLOCK, events  # noqa: E402
from exp4 import cross  # noqa: E402
from exp5 import born, members, without  # noqa: E402
from exp5 import wiring as plain_wiring  # noqa: E402
from exp6 import guard  # noqa: E402
from exp7 import AFTER, CASES, SIGN, groups, plain  # noqa: E402
from field import Field, Net, State  # noqa: E402
from lab import LAB_SEEDS, ROLES, SECOND_LAB, roles  # noqa: E402
from run import ARMS, EVERY_MS, ROOT, SETTLE_MS, shown  # noqa: E402

N = len(ROLES)
FIELDS = ("none", "kept", "rival", "other")
YOUNG = FIELDS[1:]  # the fields in which young ones are born
RIVAL, RIVAL_MS = -3.0, 1.0  # weight and delay of a quieting link, as in experiment 1
Raw = dict[str, np.ndarray]
SAID = ("split", "split_all", "split_alone", "apart", "alike", "turn_elder", "turn_young",
        "lost_young", "lost_elder", "leans_first_elder", "leans_first_young",
        "leans_second_elder", "leans_second_young", "out_young", "out_elder", "rate_young",
        "rate_elder", "mark_in_first_elder", "mark_in_first_old", "mark_in_second_old",
        "bias_first", "bias_second", "answer")  # compared between the fields


@lru_cache(maxsize=4)
def wiring(topology: int) -> tuple[Net, dict[str, np.ndarray]]:
    """The net of experiment 5 with the quieting links of ``rival`` and of ``other`` added at the
    end, and which links these are. ``quiet`` lets only those of one field work."""
    w = plain_wiring(topology)
    g = members(w)
    rows = {k: [p for a, b in zip(g["elder"], np.roll(g["young"], -by), strict=True)
                for p in ((a, b), (b, a))] for k, by in (("rival", 0), ("other", 1))}  # fmt: skip
    new = np.array([p for v in rows.values() for p in v], dtype=w.src.dtype)
    n = len(new)
    src, dst = np.concatenate([w.src, new[:, 0]]), np.concatenate([w.dst, new[:, 1]])
    delay = np.concatenate([w.delay, np.full(n, RIVAL_MS)])
    order = np.lexsort((dst, delay, src))  # outgoing: by source, then (delay, target)
    ptr, weight = np.searchsorted(src[order], np.arange(w.n + 1)), np.full(n, RIVAL)
    full = replace(w, src=src, dst=dst, delay=delay, w=np.concatenate([w.w, weight]),
                   out_idx=order, out_ptr=ptr)  # fmt: skip
    at = np.arange(len(w.w), len(w.w) + n)
    return full, {"rival": at[: n // 2], "other": at[n // 2 :]}


def quiet(f: Field, links: dict[str, np.ndarray], field: str) -> None:
    s = f.state()
    for k, e in links.items():
        s.w[e] = RIVAL if k == field else 0.0
    f.load(s)


def swap(f: Field, field: str, g: dict[str, np.ndarray], links: dict[str, np.ndarray]) -> None:
    """The moment between the two experiences."""
    if field == "none":
        return
    born(f, g["young"], [])
    f.use(guard(f.net, f.use(), g))
    quiet(f, links, field)


def loss(w: Net, s: State, group: np.ndarray, old: np.ndarray) -> list[list[float]]:
    """``loss`` of experiment 2 in the first 50 ms, twice: the answer of the old Sparks alone, and
    that of all who are not in the group (which counts the other half of a pair: when it is no
    longer quieted it fires more, though nothing it sends out need have changed)."""
    off = tuple(map(int, group))
    keep = (old, np.setdiff1d(lab.inner(w), group))
    out = np.zeros((2, 4))
    for seed in THIRD_LAB:
        f = lab._lab(w, s, seed)
        for k, silent in enumerate(((), off)):
            base = lab._answer(f, "none", silent)[0]
            for j, place in enumerate(("left", "right")):
                early = lab._answer(f, place, silent)[0] - base
                out[:, 2 * k + j] += [early[x].sum() for x in keep]
    return (out / len(THIRD_LAB)).tolist()


def links_of(w: Net, s: State, use: np.ndarray, units: np.ndarray) -> list[float]:
    """What goes into and out of the units over what a newborn has at birth, and how often what
    goes out was used; quieting links left out."""
    real = w.w > 0
    into, out = (real & np.isin(x, units) for x in (w.dst, w.src))
    return [float(s.w[into].sum() / w.w[into].sum()), float(s.w[out].sum() / w.w[out].sum()),
            float(use[out].mean())]  # fmt: skip


def inputs_alike(w: Net, s: State, g: dict[str, np.ndarray]) -> float:
    """Correlation of the input weights within a pair, mean over the pairs."""
    rows = [[s.w[(w.dst == u) & (w.w > 0)] for u in p]
            for p in zip(g["elder"], g["young"], strict=True)]  # fmt: skip
    return float(np.mean([np.corrcoef(a, b)[0, 1] if a.std() * b.std() > 0 else 1.0
                          for a, b in rows]))  # fmt: skip


def one_seed(job: tuple[int, int]) -> Raw:
    """All lives of one wiring that share one draw of noise. Every array begins with the life:
    L, R for ``start``, else LL, LR, RL, RR."""
    topology, seed = job
    (w, links), blocks = wiring(topology), 1 + max(AFTER) // 2
    g = members(w)
    twins = np.concatenate([g["elder"], g["young"]])
    away = {"old": [], "elder": g["young"], "young": g["elder"]}
    lives = {x: events(2, x, seed, blocks) for x in PLACE}
    got: dict[str, list[Any]] = {}

    def note(name: str, value: Any) -> None:
        got.setdefault(name, []).append(value)

    def cut(name: str, s: State, units: np.ndarray) -> None:
        for k, v in zip(("", "all_"), loss(w, s, units, g["old"]), strict=True):
            note(f"cut_{k}{name}", v)

    def look(tag: str, f: Field, there: tuple[str, ...], count: np.ndarray, ms: int,
             peak: float) -> None:  # fmt: skip
        s, use = f.state(), f.use()
        if "young" not in there:
            s = without(s, g["young"])
        for k in there:
            alone = without(s, away[k])  # a twin is read with its other half away
            note(f"roles_{k}_{tag}",
                 [roles(w, alone, g[k], x)[:, :N] for x in (LAB_SEEDS, SECOND_LAB)])  # fmt: skip
            if k != "old":
                into, out, used = links_of(w, s, use, g[k])
                note(f"wire_{k}_{tag}", [into, out, count[g[k]].mean() / ms * 1000, used])
                cut(f"{k}_{tag}", s, g[k])  # with its other half there
                if "young" in there:
                    cut(f"{k}_alone_{tag}", alone, g[k])
        if "young" in there:
            note(f"alike_{tag}", inputs_alike(w, s, g))
        cut(f"twins_{tag}", s, twins)
        note(f"meta_{tag}", [count.sum() / w.n / ms * 1000, peak])

    for a in PLACE:
        trunk = Field(w, seed, SETTLE_MS + blocks * BLOCK * EVERY_MS, ARMS["both"])
        quiet(trunk, links, "none")
        trunk.mute(twins)
        trunk.run(SETTLE_MS)
        born(trunk, g["elder"], g["young"])
        quiet(trunk, links, "none")
        count, peak = np.zeros(w.n), 0.0
        for place in lives[a][:BLOCK]:
            trunk.poke(place)
            count += trunk.run(EVERY_MS)
            peak = max(peak, float(trunk.trace[-50:].sum() / w.n / 5.0))
        look("start", trunk, groups("none"), count, BLOCK * EVERY_MS, peak)
        for b in PLACE:
            for field in FIELDS:
                f, count, peak = trunk.clone(), np.zeros(w.n), 0.0
                swap(f, field, g, links)
                for k in range(1, (blocks - 1) * BLOCK + 1):
                    f.poke(lives[b][BLOCK + k - 1])
                    count += f.run(EVERY_MS)
                    peak = max(peak, float(f.trace[-50:].sum() / w.n / 5.0))
                    if k % BLOCK == 0 and (m := 2 * k // BLOCK) in AFTER:
                        look(f"{field}_after_{m}", f, groups(field), count, k * EVERY_MS, peak)
    return {k: np.array(v, dtype=np.float32) for k, v in got.items()}


# --- numbers -------------------------------------------------------------------------------


def parts(raw: Raw, t: int) -> dict[str, np.ndarray]:
    """The sums of one wiring, from which ``ratios`` makes ratios over all wirings (experiment 5).
    Marks of old Sparks are held against the old Sparks' mark after the first 2 minutes, those of
    elder and young against that of the elder."""
    unit = np.maximum(raw["roles_old_start"][t].mean(2).std(2).mean((0, 1)), 1e-6)
    p, mark, twin = {}, {}, ("elder", "young")
    for k in ("old", "elder"):
        x = raw[f"roles_{k}_start"][t].mean(2) / unit  # seeds x lives x units x roles
        mark[k] = x[:, 0] - x[:, 1]
        p[f"start_{k}"] = cross(mark[k], mark[k])
    for case in CASES:
        for field in FIELDS:
            for k in groups(field):
                x = np.moveaxis(raw[f"roles_{k}_{field}_{case}"][t].mean(2) / unit, 1, -1)
                at = mark["old" if k == "old" else "elder"]
                for name, sign in SIGN.items():
                    v = x @ sign / 2
                    p[f"start_in_{name}_{k}_{field}_{case}"] = (cross(at, v) + cross(v, at)) / 2
        for field in YOUNG:  # the two labs multiplied, so that a shaky reading adds nothing
            a, b = (np.moveaxis(raw[f"roles_{k}_{field}_{case}"][t], 2, 0) for k in twin)
            gap, both = a - b, np.concatenate([a, b], axis=-2)
            both = both - both.mean(-2, keepdims=True)
            p[f"gap_{field}_{case}"] = (gap[0] * gap[1]).mean((0, 1, 2)) / 2
            p[f"spread_{field}_{case}"] = (
                (both[0] * both[1]).sum(-2).mean((0, 1)) / (both.shape[-2] - 1))  # fmt: skip
    return p


def ratios(p: dict[str, np.ndarray], c: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Mean over wirings / mean over wirings, as in experiments 4 to 7."""
    c = {k: v.mean(1) for k, v in c.items()}
    out = {k: v for k, v in c.items() if k.startswith(("in_", "out_", "rate_", "use_", "alike_"))}
    for k, v in p.items():
        if k.startswith("start_in_"):
            start = p["start_old" if "_old_" in k else "start_elder"]
            weight = 1 / np.maximum(start[0].mean(0), 1e-3)
            out[f"mark{k[5:]}"] = (v.mean(1) * weight).sum(-1) / (start.mean(1) * weight).sum(-1)
    for k in [k[6:] for k in c if k.startswith("whole_")]:
        out[f"lost_{k}"] = c[f"lost_{k}"] / c[f"whole_{k}"]
        for x in SIGN:
            out[f"leans_{x}_{k}"] = c[f"lost_{x}_{k}"] / c[f"whole_{k}"]
        out[f"turn_{k}"] = out[f"leans_first_{k}"] - out[f"leans_second_{k}"]
    for case in CASES:
        for g in FIELDS:
            whole = c[f"whole_twins_{g}_{case}"]
            out[f"answer_{g}_{case}"] = whole / c[f"whole_twins_none_{case}"]
            for x in SIGN:
                out[f"bias_{x}_{g}_{case}"] = c[f"bias_{x}_{g}_{case}"] / whole
        for g in YOUNG:
            tag = f"{g}_{case}"
            for x in ("", "all_"):
                out[f"split_{x}{tag}"] = out[f"turn_{x}elder_{tag}"] - out[f"turn_{x}young_{tag}"]
            out[f"split_alone_{tag}"] = (out[f"turn_elder_alone_{tag}"]
                                         - out[f"turn_young_alone_{tag}"])  # fmt: skip
            out[f"young_minus_elder_second_{tag}"] = (
                out[f"leans_second_young_{tag}"] - out[f"leans_second_elder_{tag}"])  # fmt: skip
            # half the squared difference within a pair over the spread of the sixteen twins:
            # 0 = the two of a pair are the same, 1 = no more alike than any two
            gap, spread = p[f"gap_{tag}"].mean(1), p[f"spread_{tag}"].mean(1)
            out[f"apart_{tag}"] = (gap / np.maximum(spread, 1e-9)).mean(-1)
        for x in SAID:
            v = {g: out[f"{x}_{g}_{case}"] for g in FIELDS if f"{x}_{g}_{case}" in out}
            for a, b in (("rival", "kept"), ("rival", "other"), ("other", "kept"),
                         ("rival", "none"), ("kept", "none")):  # fmt: skip
                if a in v and b in v:
                    out[f"{x}_{a}_minus_{b}_{case}"] = v[a] - v[b]
    return out


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    out: dict[str, bool] = {}
    for c in CASES:
        k = f"rival_{c}"
        out[f"T1_{c}_field_uses_the_young_beside_the_elder"] = m[f"lost_young_{k}_low"] > 0
        out[f"T2_{c}_elder_more_for_the_first"] = m[f"turn_elder_{k}_low"] > 0
        out[f"T3_{c}_young_more_for_the_second_than_for_the_first"] = m[f"turn_young_{k}_high"] < 0
        out[f"T3n_{c}_that_lean_is_less_than_half_of_the_elders"] = (
            m[f"turn_young_{k}_low"] > -m[f"turn_elder_{k}"] / 2)  # fmt: skip
        out[f"T4_{c}_field_leans_on_the_young_for_the_second"] = (
            m[f"leans_second_young_{k}_low"] > 0)  # fmt: skip
        out[f"T5_{c}_more_divided_than_without_quieting"] = (
            m[f"split_rival_minus_kept_{c}_low"] > 0)  # fmt: skip
        out[f"T6_{c}_more_divided_than_with_others_quieted"] = (
            m[f"split_rival_minus_other_{c}_low"] > 0)  # fmt: skip
        out[f"T7_{c}_twins_further_apart_than_without_quieting"] = (
            m[f"apart_rival_minus_kept_{c}_low"] > 0)  # fmt: skip
        out[f"T7o_{c}_twins_further_apart_than_with_others_quieted"] = (
            m[f"apart_rival_minus_other_{c}_low"] > 0)  # fmt: skip
        for x, name in (("mark_in_first_old", "K1"), ("bias_first", "K2"),
                        ("mark_in_first_elder", "K3"), ("leans_first_elder", "K4")):  # fmt: skip
            low, high = (m[f"{x}_rival_minus_none_{c}_{e}"] for e in ("low", "high"))
            out[f"{name}_{c}_{x}_falls"] = high < 0
            out[f"{name}n_{c}_{x}_falls_by_less_than_a_quarter"] = low > -m[f"{x}_none_{c}"] / 4
            out[f"{name}k_{c}_{x}_falls_further_than_without_quieting"] = (
                m[f"{x}_rival_minus_kept_{c}_high"] < 0)  # fmt: skip
    return out


def draws(raw: Raw) -> tuple[list[Any], list[Any], dict[str, np.ndarray]]:
    """Per wiring the sums and means; then every ratio for all wirings and 4000 redraws."""
    n = len(raw["roles_old_start"])
    a = [parts(raw, t) for t in range(n)]
    b = [plain(raw, t) | {k: float(raw[k][t].mean()) for k in raw if k.startswith("alike_")}
         for t in range(n)]  # fmt: skip
    idx = np.random.default_rng(8).integers(0, n, (4000, n))
    idx = np.concatenate([np.arange(n)[None], idx])
    return a, b, ratios(*({k: np.array([v[k] for v in x])[idx] for k in x[0]} for x in (a, b)))


def numbers(raw: Raw) -> tuple[Any, dict[str, float]]:
    a, b, r = draws(raw)
    m: dict[str, float] = {}
    for k, v in r.items():
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m[k], m[f"{k}_low"], m[f"{k}_high"] = float(v[0]), float(low), float(high)
    for k, v in raw.items():
        if k.startswith("meta_"):
            m[f"field_rate_{k[5:]}"] = float(v[..., 0].mean())
            m[f"field_peak_{k[5:]}"] = float(v[..., 1].max())
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    return [{k: v.round(6).tolist() for k, v in x.items()} | y
            for x, y in zip(a, b, strict=True)], m  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(2101, 2125)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(78_000, 78_008)))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--check", action="store_true", help="recalculate from the raw file")
    args = ap.parse_args()
    path = args.out / "raw.npz"
    if args.check:
        _, m = numbers({k: v.astype(float) for k, v in np.load(path).items()})
        old = json.loads((args.out / "result.json").read_text())["metrics"]
        bad = [k for k in m if not np.isclose(m[k], old[k], atol=1e-6, equal_nan=True)]
        print(f"{len(m)} numbers, {len(bad)} differ", bad[:5])
        raise SystemExit(bool(bad))
    start = time.time()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = []
    with Pool(args.workers) as pool:
        jobs = [(t, s) for t in args.wirings for s in args.seeds]
        for i, part in enumerate(pool.imap(one_seed, jobs), 1):
            rows.append(part)
            print(i, "of", len(jobs), round(time.time() - start), "s", flush=True)
    shape = (len(args.wirings), len(args.seeds))
    raw = {k: np.array([r[k] for r in rows]) for k in rows[0]}
    raw = {k: v.reshape(*shape, *v.shape[1:]) for k, v in raw.items()}
    np.savez_compressed(path, **raw)
    values, m = numbers({k: v.astype(float) for k, v in np.load(path).items()})
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    result = {
        "schema": "sparkbrain-result/1", "theme": "spark-differentiation", "agent": "claude-duet",
        "command": "python research/spark-differentiation/code/exp8.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)), "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
