"""early-experience, experiment 1: does the same experience stay better in a young field?

    python code/early.py --out results/exp1        (from research/early-experience)

A field first waits (without input, or with even input), then gets the same 2 minutes in world L
or world R, then 4 minutes of even input. The mark is what L and R leave different. Every waited
field gets the experience several times over with fresh noise, so the mark is that of *this* field
and what noise alone does adds nothing on average. The rule, the field, the two places and the
roles are those of spark-differentiation (used, not changed).
Plan and lines: ../notes/exp1_plan_20261229.md.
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
sys.path.insert(0, str(HERE.parents[1] / "spark-differentiation" / "code"))

from exp3 import BLOCK, events  # noqa: E402
from field import Field, Net, State, net  # noqa: E402
from lab import LAB_SEEDS, LEFT, RIGHT, ROLES, answers, roles  # noqa: E402
from run import ARMS, EVERY_MS, ROOT, SETTLE_MS, shown  # noqa: E402

THEME = "early-experience"
MINUTE = 60_000
LATER = 4  # minutes of even input after the experience
N = len(ROLES)
LOOKS = ("end", "later")
WORLDS = ("L", "R")
ARM_NAMES = (
    "young",  # no wait
    "quiet2", "quiet8",  # 2 or 8 minutes without input
    "quiet8_level",  # quiet8 with each unit's input total and threshold put back to young
    "young_weak",  # young with each unit's input total and threshold of quiet8
    "even2",
    "even8",  # 2 or 8 minutes of even input, left and right equally often
    "even8_level",  # even8 with each unit's input total and threshold put back to young
    "even8_unused",  # even8 with the use of every link (what protects it) put back to 0
)  # fmt: skip


PARTS = ("links_raw", "links", *ROLES)  # links: as a share of all input the unit gets
PAIRS = (("quiet8", "quiet2"), ("quiet8_level", "quiet8"), ("even8_unused", "even8"),
         ("even8_level", "even8"), ("young_weak", "quiet8"), ("quiet8_level", "young_weak"),
         ("even8", "quiet8"), ("even8", "even2"))  # fmt: skip


def owner(w: Net) -> np.ndarray:
    """The unit that each entry of ``w.in_idx`` leads to."""
    return np.repeat(np.arange(w.n), np.diff(w.in_ptr))


def totals(w: Net, weights: np.ndarray) -> np.ndarray:
    return np.bincount(owner(w), weights=weights[w.in_idx], minlength=w.n)


def level(w: Net, pattern: State, like: State) -> State:
    """How ``pattern`` shares out each unit's input, with the input total and threshold of
    ``like``: the field answers as strongly as ``like`` does."""
    have = totals(w, pattern.w)
    scale = np.where(have > 1e-9, totals(w, like.w) / np.maximum(have, 1e-9), 1.0)
    out = pattern.w.copy()
    out[w.in_idx] *= scale[owner(w)]
    return State(out, like.base.copy(), pattern.tau.copy())


def even(f: Field, seed: int, minutes: int) -> None:
    """One poke per 500 ms, left and right equally often, in random order."""
    rng = np.random.default_rng([seed, 31])
    for _ in range(minutes // 2):
        for left in rng.permutation(np.arange(BLOCK) % 2):
            f.poke(LEFT if left else RIGHT)
            f.run(EVERY_MS)


def waited(w: Net, seed: int, arms: tuple[str, ...]) -> dict[str, tuple[State, np.ndarray]]:
    """The fields at the start of the experience: state and use of every link."""
    f = Field(w, seed, SETTLE_MS + 8 * MINUTE, ARMS["both"])
    f.run(SETTLE_MS)
    out = {"young": (f.state(), f.use())}
    young, q, e = out["young"][0], f.clone(), f.clone()
    q.run(2 * MINUTE)
    out["quiet2"] = q.state(), q.use()
    q.run(6 * MINUTE)
    out["quiet8"] = q.state(), q.use()
    even(e, seed, 2)
    out["even2"] = e.state(), e.use()
    even(e, seed + 1, 6)
    out["even8"] = e.state(), e.use()
    for a in ("quiet8", "even8"):
        out[f"{a}_level"] = level(w, out[a][0], young), out[a][1]
    out["young_weak"] = level(w, young, out["quiet8"][0]), out["young"][1]
    out["even8_unused"] = out["even8"][0], np.zeros_like(out["even8"][1])
    return {a: out[a] for a in arms}


def kept_lives(arms: Any) -> list[tuple[str, str]]:
    """The looks of which every single life is kept: all that the lines of the plan use."""
    return [(a, "later") for a in arms] + [("young", "end")] * ("young" in arms)


def one_field(job: tuple[int, int, int, tuple[str, ...]], wait: Any = waited) -> Any:
    """One field, waited (by ``wait``) in every way of ``arms``, each ``repeats`` times through
    both worlds.
    Kept: what L and R leave different, per repeat, in links and roles."""
    topology, seed, repeats, arms = job
    w, got = net(topology), {}
    own = owner(w)
    for arm, (state, use) in wait(w, seed, arms).items():
        a = answers(w, state, (), False, LAB_SEEDS)
        start = [(a["left"] + a["right"]) / 2, float(state.w[w.in_idx].sum()),
                 float(use[w.in_idx].mean())]  # fmt: skip
        seen: dict[Any, Any] = {}
        for r in range(repeats):
            noise = seed * 100 + r
            for world in WORLDS:
                f = Field(w, noise, (2 + LATER) * MINUTE, ARMS["both"])
                f.load(state)
                f.use(use)
                for place in events(2, world, noise, 1):
                    f.poke(place)
                    f.run(EVERY_MS)
                for look in LOOKS:
                    if look == "later":
                        even(f, noise, LATER)
                    s = f.state()
                    into = np.maximum(totals(w, s.w), 1e-9)
                    seen[r, world, look] = [s.w[w.in_idx], s.w[w.in_idx] / into[own],
                                            *roles(w, s)[:, :N].T]  # fmt: skip
        for look in LOOKS:
            d = [np.array([seen[r, "L", look][k] - seen[r, "R", look][k] for r in range(repeats)])
                 for k in range(len(PARTS))]  # fmt: skip
            mean = [np.mean([v[k] for (_, _, at), v in seen.items() if at == look], 0)
                    for k in range(len(PARTS))]  # fmt: skip
            got[arm, look] = {"d": d, "spread": [float(m.var()) for m in mean], "start": start}
            if (arm, look) in kept_lives((arm,)):
                got[arm, look]["lives"] = np.array(
                    [[np.concatenate([seen[r, x, look][0], *seen[r, x, look][2:]])
                      for x in WORLDS] for r in range(repeats)], dtype=np.float16)  # fmt: skip
    return topology, seed, got


# --- numbers -------------------------------------------------------------------------------


def grams(fields: list[Any], arm: str, look: str) -> np.ndarray:
    """Parts x differences x differences: mean product over links (or units) of every two
    differences L - R of one wiring. All numbers of the mark come from these."""
    out = []
    for k in range(len(PARTS)):
        d = np.concatenate([f[arm, look]["d"][k] for f in fields])
        out.append(d @ d.T / d.shape[1])
    return np.array(out)


def grams_of_lives(w: Net, lives: np.ndarray) -> np.ndarray:
    """``grams`` again from single lives (repeats x worlds x link weights and roles)."""
    links, own = len(w.in_idx), owner(w)
    v = lives.reshape(-1, len(WORLDS), lives.shape[-1]).astype(float)
    into = np.stack([[np.bincount(own, x[:links], w.n) for x in pair] for pair in v])
    share = v[..., :links] / np.maximum(into, 1e-9)[..., own]
    roles_ = np.moveaxis(v[..., links:].reshape(*v.shape[:2], N, -1), 2, 0)
    d = [x[:, 0] - x[:, 1] for x in (v[..., :links], share, *roles_)]
    return np.array([x @ x.T / x.shape[1] for x in d])


def mark(gram: np.ndarray, repeats: int, own: bool = True) -> np.ndarray:
    """Per part the mean product of two differences with different noise: of the same waited
    field (``own``) or of two different fields. What noise alone does is 0 on average."""
    n = gram.shape[-1]
    field = np.arange(n) // repeats
    same = field[:, None] == field[None]
    use = same & ~np.eye(n, dtype=bool) if own else ~same
    return gram[:, use].mean(-1)


def ratios(marks: dict[str, np.ndarray], spread: np.ndarray) -> dict[str, np.ndarray]:
    """``marks``: per arm and look draws x wirings x parts; ``spread``: draws x wirings x parts,
    of the young field. Draw 0 is the sample itself. Mean over wirings / mean over wirings."""
    m = {k: v.mean(1) for k, v in marks.items()}
    unit = spread.mean(1)[:, 2:]
    size = {}
    for k, v in m.items():
        size[f"links_{k}"] = v[:, 1]
        size[f"links_raw_{k}"] = v[:, 0]
        size[f"roles_{k}"] = (v[:, 2:] / unit).mean(1)
    out: dict[str, np.ndarray] = {}
    for what in ("links", "links_raw", "roles"):
        for look in LOOKS:

            def of(arm: str, at: str = look, what: str = what) -> np.ndarray:
                return size[f"{what}_{arm}_{at}"]

            for arm in ARM_NAMES:
                if f"{what}_{arm}_{look}" not in size:
                    continue
                out[f"{what}_{look}_{arm}"] = of(arm) / of("young")
                if look == "later":
                    out[f"{what}_kept_{arm}"] = of(arm) / of(arm, "end")
            for a, b in PAIRS:
                x, y = (out.get(f"{what}_{look}_{k}") for k in (a, b))
                if x is not None and y is not None:
                    out[f"{what}_{look}_{a}_minus_{b}"] = x - y
    for k, v in size.items():
        if k.startswith("roles_young"):
            out[f"share_{k}"] = v
    return out


def numbers(raw: dict[str, Any]) -> tuple[Any, Any]:
    tops, arms, repeats = raw["wirings"], raw["arms"], raw["repeats"]
    keys = [(a, x) for a in arms for x in LOOKS]
    idx = np.random.default_rng(6).integers(0, len(tops), (4000, len(tops)))
    idx = np.concatenate([np.arange(len(tops))[None], idx])
    m: dict[str, float] = {}
    plain: dict[str, Any] = {str(t): {} for t in tops}
    spread = np.array([raw["spread"][t, "young", "end"] for t in tops])
    for own, tag in ((True, ""), (False, "shared_")):
        marks = {f"{a}_{x}": np.array([mark(raw["gram"][t, a, x], repeats, own) for t in tops])
                 for a, x in keys}  # fmt: skip
        for i, t in enumerate(tops):
            plain[str(t)] |= {f"{tag}{k}": v[i].tolist() for k, v in marks.items()}
        for k, v in ratios({k: v[idx] for k, v in marks.items()}, spread[idx]).items():
            low, high = np.quantile(v[1:], [0.025, 0.975])
            m |= {f"{tag}{k}": float(v[0]), f"{tag}{k}_low": float(low),
                  f"{tag}{k}_high": float(high)}  # fmt: skip
    for a in arms:
        v = np.mean([raw["start"][t, a] for t in tops], 0)
        m |= {
            f"start_{k}_{a}": float(x) for k, x in zip(("answer", "input", "use"), v, strict=True)
        }
    if set(arms) == set(ARM_NAMES):
        m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    return plain, m


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    out: dict[str, bool] = {}
    for tag, what in (("A", "links_later"), ("B", "roles_later")):

        def less(k: str, what: str = what) -> bool:
            return m[f"{what}_{k}_high"] < 1

        out[f"{tag}1_quiet_wait_leaves_less"] = less("quiet8")
        out[f"{tag}1b_the_longer_the_less"] = (
            less("quiet2") and m[f"{what}_quiet8_minus_quiet2_high"] < 0)  # fmt: skip
        out[f"{tag}2_also_at_the_same_level"] = less("quiet8_level")
        out[f"{tag}2b_no_difference_at_the_same_level"] = m[f"{what}_quiet8_level_low"] > 0.8
        out[f"{tag}3_busy_wait_leaves_less"] = less("even8")
        out[f"{tag}3b_the_longer_the_less"] = (
            less("even2") and m[f"{what}_even8_minus_even2_high"] < 0
        )
        out[f"{tag}4_also_at_the_same_level"] = less("even8_level")
        out[f"{tag}5_use_shuts_new_marks_out"] = m[f"{what}_even8_unused_minus_even8_low"] > 0
        out[f"{tag}6_a_weak_young_field_too"] = less("young_weak")
    return out


def experiment(tops: list[int], seeds: list[int], repeats: int, arms: tuple[str, ...],
               workers: int, field: Any = one_field) -> dict[str, Any]:  # fmt: skip
    raw: dict[str, Any] = {"wirings": tops, "seeds": seeds, "repeats": repeats, "arms": list(arms),
                           "gram": {}, "spread": {}, "start": {}, "lives": {}}  # fmt: skip
    here: dict[int, dict[int, Any]] = {t: {} for t in tops}
    with Pool(workers) as pool:
        jobs = [(t, s, repeats, arms) for t in tops for s in seeds]
        for t, s, got in pool.imap_unordered(field, jobs):
            here[t][s] = got
            if len(here[t]) < len(seeds):
                continue
            fields = [here[t][x] for x in seeds]
            for arm in arms:
                raw["start"][t, arm] = np.mean([f[arm, "end"]["start"] for f in fields], 0)
                for look in LOOKS:
                    raw["gram"][t, arm, look] = grams(fields, arm, look)
                    raw["spread"][t, arm, look] = np.mean(
                        [f[arm, look]["spread"] for f in fields], 0)  # fmt: skip
            for arm, look in kept_lives(arms):
                raw["lives"][t, arm, look] = np.array([f[arm, look]["lives"] for f in fields])
            here[t] = dict.fromkeys(seeds)  # its fields can be dropped
            print(t, "done", flush=True)
    return raw


def save(path: Path, raw: dict[str, Any]) -> None:
    flat = {"|".join(map(str, (kind, *k))): v
            for kind in ("gram", "spread", "start") for k, v in raw[kind].items()}  # fmt: skip
    plain = {k: raw[k] for k in ("wirings", "seeds", "repeats", "arms")}
    np.savez_compressed(path, plain=json.dumps(plain), **flat)
    lives = {"|".join(map(str, k)): v for k, v in raw["lives"].items()}
    np.savez_compressed(path.with_name("lives.npz"), **lives)


def lives_differ(path: Path, raw: dict[str, Any]) -> float:
    """How far the marks counted from single lives (kept in half precision) are from those of
    the raw file, as a share of the young field's mark: the largest over wirings and arms."""
    z, worst = np.load(path.with_name("lives.npz")), 0.0
    for name in z.files:
        t, arm, look = name.split("|")
        again = mark(grams_of_lives(net(int(t)), z[name]), raw["repeats"])
        first = mark(raw["gram"][int(t), arm, look], raw["repeats"])
        unit = np.abs(mark(raw["gram"][int(t), "young", "later"], raw["repeats"]))
        worst = max(worst, float((np.abs(again - first) / unit)[1]))
    return worst


def load(path: Path) -> dict[str, Any]:
    z = np.load(path)
    raw: dict[str, Any] = json.loads(str(z["plain"])) | {"gram": {}, "spread": {}, "start": {}}
    for name in z.files:
        if name != "plain":
            kind, t, *rest = name.split("|")
            raw[kind][(int(t), *rest)] = z[name]
    return raw


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(3101, 3117)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(91_000, 91_006, 2)))
    ap.add_argument("--repeats", type=int, default=4)
    ap.add_argument("--arms", nargs="+", default=list(ARM_NAMES), choices=ARM_NAMES)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--numbers", metavar="COMMIT",
                    help="only calculate, from a raw file that this commit made")  # fmt: skip
    ap.add_argument("--check", action="store_true", help="recalculate from the raw file")
    args = ap.parse_args()
    path = args.out / "raw.npz"
    if args.check:
        raw = load(path)
        _, m = numbers(raw)
        print("links, from single lives: off by at most", round(lives_differ(path, raw), 5))
        old = json.loads((args.out / "result.json").read_text())["metrics"]
        bad = [k for k in m if not np.isclose(m[k], old[k], atol=1e-6, equal_nan=True)]
        print(f"{len(m)} numbers, {len(bad)} differ", bad[:5])
        raise SystemExit(bool(bad))
    start = time.time()
    commit = args.numbers
    if not commit:
        args.out.mkdir(parents=True, exist_ok=True)
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                text=True).stdout.strip()  # fmt: skip
        save(path, experiment(args.wirings, args.seeds, args.repeats, tuple(args.arms),
                              args.workers))  # fmt: skip
    raw = load(path)
    values, m = numbers(raw)
    result = {
        "schema": "sparkbrain-result/1", "theme": THEME, "agent": "claude-duet",
        "command": f"python research/{THEME}/code/early.py " + " ".join(sys.argv[1:]),
        "commit": commit, "seeds": raw["seeds"], "wirings": raw["wirings"],
        "config": {"repeats": raw["repeats"], "later_minutes": LATER, "parts": PARTS},
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": values, "raw": [shown(path), shown(path.with_name("lives.npz"))],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
