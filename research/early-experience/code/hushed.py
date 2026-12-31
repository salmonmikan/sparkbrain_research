"""What the units do (roles) in experiments 3 to 6, counted again with the units that were not
born silent.

In these experiments the roles were read in a fresh field that got the links and thresholds of
the end, but not who was not born yet. Such units have no links, yet the field's noise makes them
fire, and every spike adds to the inhibition of the whole field. Here the lives of the arms that
end with such units are run again; their thresholds are put out of reach before the roles are
read. The lives themselves must not change: the links are compared with the kept ones, and only
the roles take the place of the old ones.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import notice  # noqa: E402
import regular  # noqa: E402
import reopen  # noqa: E402
import supply  # noqa: E402
from early import ROOT, THEME, Net, State, roles, shown  # noqa: E402

NEVER = 1e9
RESULTS = ROOT / "research" / THEME / "results"
MODULES: dict[str, Any] = {"exp3": reopen, "exp4": supply, "exp5": regular, "exp6": notice}
ARMS = {  # the arms in which some units are not born when life ends
    "exp3": ("young", "closed", "unused", "half", "fresh"),
    "exp4": ("one", "none", "short"),
    "exp5": ("one", "none"),
    "exp6": ("one", "none", "noticed", "shifted"),
}


def hush(w: Net, state: State) -> State:
    """The same state; units beyond the grid without any link never fire."""
    into = np.bincount(w.dst, np.abs(state.w), w.n) + np.bincount(w.src, np.abs(state.w), w.n)
    unborn = (np.arange(w.n) >= w.n_grid) & (into == 0)
    return State(state.w, np.where(unborn, NEVER, state.base), state.tau)


def quiet_roles(w: Net, state: State, *rest: Any) -> np.ndarray:
    return roles(w, hush(w, state), *rest)


def one(job: tuple[str, int, int]) -> Any:
    """Per arm the links and the roles of every life."""
    exp, topology, seed = job
    mod: Any = MODULES[exp]
    mod.roles = quiet_roles
    if exp == "exp3":
        got = mod.one_field((topology, seed, 3, ARMS[exp]))[2]
        return topology, seed, {a: (v["links"], v["roles"]) for a, v in got.items()}
    w, out = mod.wiring(topology), {}
    never = np.full(notice.BORN, -1)
    for arm in ARMS[exp]:
        how = "none" if arm == "one" else arm
        rows = supply.lives_of(arm) if exp == "exp4" else mod.ONE if arm == "one" else mod.LIVES
        if exp == "exp4":
            both = [mod.life(w, how, seed, row) for row in rows]
        elif exp == "exp5":
            both = [mod.life(w, how, mod.births(topology, how), seed, row) for row in rows]
        elif arm == "shifted":  # the births of ``noticed``, moved
            ats = [mod.shift(topology, at) for at in out["noticed"][2]]
            both = [mod.life(w, seed, r, at, topology) for r, at in zip(rows, ats, strict=True)]
        else:
            both = mod.lives(w, seed, rows, None if arm == "noticed" else never, topology)
        out[arm] = tuple(np.array(v) for v in zip(*both, strict=True))
    return topology, seed, {a: tuple(x.astype(np.float16) for x in v[:2]) for a, v in out.items()}


def kept(exp: str) -> dict[str, Any]:
    raw: dict[str, Any] = MODULES[exp].load(
        RESULTS / exp / ("raw.npz" if exp == "exp3" else "lives.npz")
    )
    return raw


def put(exp: str, raw: dict[str, Any], new: dict[tuple[int, int, str], np.ndarray]) -> None:
    """The new roles in place of the kept ones."""
    if exp != "exp3":
        for key, y in new.items():
            raw["lives"][key] = (raw["lives"][key][0], y, *raw["lives"][key][2:])
        return
    for t in raw["wirings"]:
        w = reopen.wiring(t)
        old = w.n_grid - len(w.receptors)
        for arm in ARMS[exp]:
            ys = [new[t, s, arm].astype(float) for s in raw["seeds"]]
            none = np.zeros((*ys[0].shape[1:4], len(w.in_idx)))
            fields = [{arm: reopen.differences(w, arm, none, y)} for y in ys]
            for k, v in reopen.marks(w, fields, arm).items():
                if k.startswith("roles"):
                    raw["marks"][t, arm, k] = v
            of_old = np.array([y[..., :old] for y in ys])
            raw["marks"][t, arm, "spread"] = of_old.mean((2, 3, 4)).var(-1).mean(0)
            raw["marks"][t, arm, "answer"] = of_old[:, 0].mean()


def compare(exp: str, new: dict[tuple[int, int, str], np.ndarray], wirings: list[int]) -> Any:
    """All numbers of the experiment with the new roles, and those with the old ones."""
    raw = kept(exp) | {"wirings": wirings}
    before = MODULES[exp].numbers(raw)[1]
    put(exp, raw, new)
    values, m = MODULES[exp].numbers(raw)
    return values, m, before


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--exp", choices=list(MODULES), required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--first", type=int, help="only the first wirings (a small try)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--check", action="store_true", help="recalculate from the kept roles")
    args = ap.parse_args()
    e, path = args.exp, args.out / "roles.npz"
    if args.check:
        z, old = np.load(path), json.loads((args.out / "result.json").read_text())
        keys = {(int(t), int(s), a): f"{t}|{s}|{a}" for t, s, a in (k.split("|") for k in z.files)}
        m = compare(e, {k: z[name] for k, name in keys.items()}, old["wirings"])[1]
        bad = [k for k in m if not np.isclose(m[k], old["metrics"][k], atol=1e-6, equal_nan=True)]
        print(f"{len(m)} numbers, {len(bad)} differ", bad[:5])
        raise SystemExit(bool(bad))
    start, raw, new = time.time(), kept(e), {}
    tops, seeds = raw["wirings"][: args.first], raw["seeds"]
    single = np.load(RESULTS / e / "lives.npz") if e == "exp3" else {}
    jobs = [(e, t, s) for t in tops for s in seeds]
    with Pool(args.workers) as pool:
        for n, (t, s, got) in enumerate(pool.imap_unordered(one, jobs)):
            for arm, (x, y) in got.items():
                if e == "exp3":
                    was = single[f"{t}|{arm}|links"][seeds.index(s)]
                else:
                    was = raw["lives"][t, s, arm][0]
                if not np.array_equal(x, was):
                    raise ValueError(f"other links: {e} {t} {s} {arm}")
                new[t, s, arm] = y
            print(n + 1, "of", len(jobs), flush=True)
    values, m, before = compare(e, new, tops)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                            text=True).stdout.strip()  # fmt: skip
    args.out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, **{f"{t}|{s}|{a}": y for (t, s, a), y in new.items()})
    result = {
        "schema": "sparkbrain-result/1", "theme": THEME, "agent": "claude-duet",
        "command": f"python research/{THEME}/code/hushed.py " + " ".join(sys.argv[1:]),
        "commit": commit, "date": time.strftime("%Y-%m-%d", time.gmtime()),
        "seconds": round(time.time() - start),
        "seeds": seeds, "wirings": tops, "metrics": m,
        "before": {k: before[k] for k in m if not np.isclose(m[k], before[k], equal_nan=True)},
        "per_wiring": values, "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    for k, v in result["before"].items():
        if not k.endswith(("_low", "_high")):
            print(k, round(v, 3), "->", round(m[k], 3))


if __name__ == "__main__":
    main()
