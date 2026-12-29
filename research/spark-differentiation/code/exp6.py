"""spark-differentiation, experiment 6: Sparks are born into a place that has been emptied.

    python code/exp6.py --out results/exp6        (from research/spark-differentiation)

The fields, lives and twins are those of experiment 5: eight elder Sparks live through the first
2 minutes, and when left and right are swapped eight young ones with the same connections are
born. New is what happens to the elder at that moment. Four fields go on from the same trunk:

  both     the elder stay (experiment 5)
  replace  the elder and their connections are gone; the young are born in the empty place
  guarded  as ``replace``, and what goes out of the young starts with the resistance to being cut
           back that the other inputs of the same target have on average (else it starts at 0)
  gone     as ``replace``, and nobody is born

Plan and lines: ../notes/exp6_plan_20261229.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from exp2 import PLACE, loss  # noqa: E402
from exp3 import BLOCK, events  # noqa: E402
from exp4 import cross  # noqa: E402
from exp5 import AFTER, born, members, wiring, without  # noqa: E402
from field import Field, Net, State  # noqa: E402
from lab import LAB_SEEDS, ROLES, SECOND_LAB, roles  # noqa: E402
from run import ARMS, EVERY_MS, ROOT, SETTLE_MS, shown  # noqa: E402

N = len(ROLES)
FIELDS = ("both", "replace", "guarded", "gone")
YOUNG = FIELDS[:3]  # the fields in which young ones are born
CASES = tuple(f"after_{m}" for m in AFTER)
LIVES = tuple(a + b for a in PLACE for b in PLACE)  # first and second experience
Raw = dict[str, np.ndarray]


def swap(f: Field, field: str, g: dict[str, np.ndarray]) -> None:
    """The moment between the two experiences."""
    w = f.net
    if field != "both":
        s = f.state()
        s.w[np.isin(w.src, g["elder"]) | np.isin(w.dst, g["elder"])] = 0.0
        f.load(s)
    if field == "gone":
        f.mute([*g["elder"], *g["young"]])
    else:
        born(f, g["young"], [] if field == "both" else g["elder"])
    if field == "guarded":
        f.use(guard(w, f.use(), g))


def guard(w: Net, use: np.ndarray, g: dict[str, np.ndarray]) -> np.ndarray:
    use, twin = use.copy(), np.isin(w.src, [*g["elder"], *g["young"]])
    for e in np.flatnonzero(np.isin(w.src, g["young"])):
        k = (w.dst == w.dst[e]) & w.excit[w.src] & (w.w > 0) & ~twin
        use[e] = use[k].mean() if k.any() else 0.0
    return use


def strength(w: Net, s: State, units: np.ndarray) -> list[float]:
    """What goes into and out of the units, over what a newborn has at birth."""
    return [float(s.w[k].sum() / w.w[k].sum())
            for k in (np.isin(w.dst, units), np.isin(w.src, units))]  # fmt: skip


def one_seed(job: tuple[int, int]) -> Raw:
    """All lives of one wiring that share one draw of noise. Every array begins with the life:
    L, R for ``start_*``, else ``LIVES``."""
    topology, seed = job
    w, blocks = wiring(topology), 1 + max(AFTER) // 2
    g = members(w)
    twins = np.concatenate([g["elder"], g["young"]])
    lives = {x: events(2, x, seed, blocks) for x in PLACE}
    got: dict[str, list[Any]] = {}

    def note(name: str, value: Any) -> None:
        got.setdefault(name, []).append(value)

    def look(tag: str, s: State, units: np.ndarray, others: Any, count: np.ndarray, ms: int,
             peak: float) -> None:  # fmt: skip
        """``others``: the twins that are not there while the roles are read."""
        alone = without(s, others)
        note(f"roles_{tag}", [roles(w, alone, units, x)[:, :N] for x in (LAB_SEEDS, SECOND_LAB)])
        note(f"wire_{tag}", [*strength(w, s, units), count[units].mean() / ms * 1000])
        note(f"meta_{tag}", [count.sum() / w.n / ms * 1000, peak])

    for a in PLACE:
        trunk = Field(w, seed, SETTLE_MS + blocks * BLOCK * EVERY_MS, ARMS["both"])
        trunk.mute(twins)
        trunk.run(SETTLE_MS)
        born(trunk, g["elder"], g["young"])
        count, peak = np.zeros(w.n), 0.0
        for place in lives[a][:BLOCK]:
            trunk.poke(place)
            count += trunk.run(EVERY_MS)
            peak = max(peak, float(trunk.trace[-50:].sum() / w.n / 5.0))
        s = without(trunk.state(), g["young"])
        look("start", s, g["elder"], g["young"], count, BLOCK * EVERY_MS, peak)
        old = [roles(w, s, g["old"], x)[:, :N] for x in (LAB_SEEDS, SECOND_LAB)]
        note("unit", np.mean(old, 0).std(0))
        note("cut_start", loss(w, s, tuple(map(int, g["elder"]))))
        for b in PLACE:
            for field in FIELDS:
                f, count, peak = trunk.clone(), np.zeros(w.n), 0.0
                swap(f, field, g)
                for k in range(1, (blocks - 1) * BLOCK + 1):
                    f.poke(lives[b][BLOCK + k - 1])
                    count += f.run(EVERY_MS)
                    peak = max(peak, float(f.trace[-50:].sum() / w.n / 5.0))
                    if k % BLOCK or (m := 2 * k // BLOCK) not in AFTER:
                        continue
                    tag, s = f"{field}_after_{m}", f.state()
                    no_elder = without(s, g["elder"])
                    if field == "gone":
                        s = without(no_elder, g["young"])
                        note(f"meta_{tag}", [count.sum() / w.n / (k * EVERY_MS) * 1000, peak])
                    else:
                        look(tag, s, g["young"], g["elder"], count, k * EVERY_MS, peak)
                        if field == "both":
                            note(f"cut_beside_{tag}", loss(w, s, tuple(map(int, g["young"]))))
                            note(f"cut_elder_{tag}", loss(w, s, tuple(map(int, g["elder"]))))
                        else:
                            s = no_elder
                        # the elder silent here in all fields, so that none stands in for its twin
                        note(f"cut_{tag}", loss(w, no_elder, tuple(map(int, g["young"]))))
                        note(f"room_{tag}", strength(w, s, g["elder"]))
                    note(f"cut_twins_{tag}", loss(w, s, tuple(map(int, twins))))
    return {k: np.array(v, dtype=np.float32) for k, v in got.items()}


# --- numbers -------------------------------------------------------------------------------


def parts(raw: Raw, t: int) -> dict[str, np.ndarray]:
    """The sums of one wiring, from which ``ratios`` makes ratios over all wirings (experiment 5).
    The mark of a young one is held against the mark its elder twin had after its own first
    2 minutes."""
    unit = np.maximum(raw["unit"][t].mean((0, 1)), 1e-6)
    start = raw["roles_start"][t].mean(2) / unit  # seeds x lives x units x roles
    mark = start[:, 0] - start[:, 1]
    p = {"start": cross(mark, mark)}
    for case in CASES:
        for g in YOUNG:
            x = raw[f"roles_{g}_{case}"][t].mean(2) / unit
            v = {life: x[:, i] for i, life in enumerate(LIVES)}
            first = (v["LL"] + v["LR"] - v["RL"] - v["RR"]) / 2
            second = (v["LL"] + v["RL"] - v["LR"] - v["RR"]) / 2
            same = v["LL"] - v["RR"]
            for name, a, b in (
                ("same", same, same), ("first_in_same", first, same), ("second", second, second),
                ("start_in_first", mark, first), ("start_in_second", mark, second),
            ):  # fmt: skip
                p[f"{name}_{g}_{case}"] = (cross(a, b) + cross(b, a)) / 2
    return p


def plain(raw: Raw, t: int) -> dict[str, float]:
    """Means of one wiring. What the others' answer to a place loses in 50 ms without a group:
    ``lost``; ``first``: more of it in lives whose first experience was on the side of that place,
    the second one balanced; ``second``: the other way round. ``answer``: of the old Sparks."""
    m: dict[str, float] = {}

    def lose(name: str, cut: np.ndarray, sign: dict[str, tuple[int, ...]]) -> None:
        c = cut.mean(0)  # lives x numbers
        lost = c[:, :2] - c[:, 2:4]
        side = lost[:, 0] - lost[:, 1]
        m[f"whole_{name}"], m[f"lost_{name}"] = float(c[:, :2].mean()), float(lost.mean())
        for k, s in sign.items():
            m[f"lost_{k}_{name}"] = float(side @ np.array(s)) / len(s)

    lose("start", raw["cut_start"][t], {"own": (1, -1)})
    m["in_start"], m["out_start"], m["rate_start"] = raw["wire_start"][t].mean((0, 1)).tolist()
    both = {"first": (1, 1, -1, -1), "second": (1, -1, 1, -1)}
    for case in CASES:
        for g in YOUNG:
            tag = f"{g}_{case}"
            lose(tag, raw[f"cut_{tag}"][t], both)
            m[f"in_{tag}"], m[f"out_{tag}"], m[f"rate_{tag}"] = (
                raw[f"wire_{tag}"][t].mean((0, 1)).tolist())  # fmt: skip
            m[f"room_{tag}"] = float(raw[f"room_{tag}"][t].mean((0, 1))[1])
        for g in ("beside", "elder"):
            lose(f"{g}_{case}", raw[f"cut_{g}_both_{case}"][t], both)
        for g in FIELDS:
            c = raw[f"cut_twins_{g}_{case}"][t].mean((0, 1))
            m[f"answer_{g}_{case}"] = float(c[:2].mean())
    return m


def ratios(p: dict[str, np.ndarray], c: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Mean over wirings / mean over wirings, as in experiments 4 and 5."""
    weight = 1 / np.maximum(p["start"][0].mean(0), 1e-3)
    m = {k: (v.mean(1) * weight).sum(-1) for k, v in p.items()}
    c = {k: v.mean(1) for k, v in c.items()}
    out = {k: v for k, v in c.items() if k.startswith(("in_", "out_", "rate_", "room_"))}
    out["lost_start"] = c["lost_start"] / c["whole_start"]
    out["leans_start"] = c["lost_own_start"] / c["whole_start"]
    for case in CASES:
        for g in YOUNG:
            tag = f"{g}_{case}"
            out[f"first_decides_{tag}"] = m[f"first_in_same_{tag}"] / m[f"same_{tag}"]
            out[f"mark_in_first_{tag}"] = m[f"start_in_first_{tag}"] / m["start"]
            out[f"mark_in_second_{tag}"] = m[f"start_in_second_{tag}"] / m["start"]
            out[f"size_second_{tag}"] = m[f"second_{tag}"] / m["start"]
        for g in (*YOUNG, "beside", "elder"):
            tag = f"{g}_{case}"
            out[f"lost_{tag}"] = c[f"lost_{tag}"] / c[f"whole_{tag}"]
            for x in ("first", "second"):
                out[f"leans_{x}_{tag}"] = c[f"lost_{x}_{tag}"] / c[f"whole_{tag}"]
        for g in FIELDS:  # the old Sparks' answer, over that of the field where the elder stay
            out[f"answer_{g}_{case}"] = c[f"answer_{g}_{case}"] / c[f"answer_both_{case}"]
        for x in ("out", "lost", "leans_second", "mark_in_second", "first_decides"):
            for a, b in (("replace", "both"), ("guarded", "replace")):
                out[f"{x}_{a}_minus_{b}_{case}"] = out[f"{x}_{a}_{case}"] - out[f"{x}_{b}_{case}"]
        for g in ("replace", "guarded"):
            out[f"answer_{g}_minus_gone_{case}"] = (
                out[f"answer_{g}_{case}"] - out[f"answer_gone_{case}"])  # fmt: skip
    for g in ("replace", "guarded"):  # both have lived 2 minutes: the young against its elder
        for x in ("lost", "out"):
            out[f"{x}_{g}_minus_start"] = out[f"{x}_{g}_after_2"] - out[f"{x}_start"]
    return out


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    out: dict[str, bool] = {}
    for c in CASES:
        out[f"R1_{c}_connections_grow_in_the_empty_place"] = (
            m[f"out_replace_minus_both_{c}_low"] > 0)  # fmt: skip
        out[f"R1n_{c}_the_empty_place_makes_little_difference"] = (
            m[f"out_replace_minus_both_{c}_high"] < 0.2)  # fmt: skip
        out[f"R2_{c}_connections_grow_when_guarded"] = (
            m[f"out_guarded_minus_replace_{c}_low"] > 0)  # fmt: skip
        for g, tag in (("replace", ""), ("guarded", "g")):
            out[f"R3{tag}_{c}_field_uses_the_young"] = m[f"lost_{g}_{c}_low"] > 0
            out[f"R4{tag}_{c}_field_leans_on_them_for_the_second"] = (
                m[f"leans_second_{g}_{c}_low"] > 0)  # fmt: skip
            out[f"R7{tag}_{c}_old_sparks_answer_more_with_the_young"] = (
                m[f"answer_{g}_minus_gone_{c}_low"] > 0)  # fmt: skip
        for x, name in (("lost", "R5"), ("mark_in_second", "R6")):
            out[f"{name}_{c}_{x}_more_than_beside_the_elder"] = (
                m[f"{x}_replace_minus_both_{c}_low"] > 0)  # fmt: skip
            out[f"{name}g_{c}_{x}_more_when_guarded"] = (
                m[f"{x}_guarded_minus_replace_{c}_low"] > 0)  # fmt: skip
    for g, tag in (("replace", ""), ("guarded", "g")):
        out[f"R8{tag}_a_field_with_a_past_takes_in_less"] = (
            m[f"mark_in_second_{g}_after_2_high"] < 1)  # fmt: skip
        out[f"R9{tag}_less_used_than_the_elder_at_that_age"] = m[f"lost_{g}_minus_start_high"] < 0
    return out


def draws(raw: Raw) -> tuple[list[Any], list[Any], dict[str, np.ndarray]]:
    """Per wiring the sums and means; then every ratio for all wirings and 4000 redraws."""
    n = len(raw["unit"])
    a, b = [parts(raw, t) for t in range(n)], [plain(raw, t) for t in range(n)]
    idx = np.random.default_rng(6).integers(0, n, (4000, n))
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
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(311, 335)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(76_000, 76_008)))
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
        "command": "python research/spark-differentiation/code/exp6.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)), "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
