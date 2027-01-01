"""Run the field, keep what happened, and write it as a page that plays it back.

    python -m sparkbrain.runtime.record out.html --seconds 90 \\
        --input 3 f --input 6 f 20 0.5 --input 75 b \\
        --learn none --learn idle=1 --learn idle=0.03 --learn idle=0.03,forget=0.25

``--input T f|b|m [TIMES EVERY]`` strokes forward or backward, or pokes the middle, at T s,
TIMES times every EVERY s. Each ``--learn`` gives one run with the same seed, noise and
inputs; the page switches between them. ``--quiet`` adds the same runs without any input.
``--assemblies`` also finds the Assemblies (from 16 other runs of a minute without input,
about 80 s of work on 4 cores) and shows which came on and which followed which. The
page keeps every setting, the seeds and the commit of each run, so it can be made again. It
is one file and needs nothing else (a phone can open it). When ``out`` has no
``.html`` ending it is a folder, with the runs beside the page in ``runs.json``.
"""

from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .. import __version__
from .assemblies import AssemblyReader, Found, watch_alone
from .live import FieldPhysics, LiveField, Schedule, poke, stroke
from .use import UsePlasticity, UseRule
from .view import Tape, page

NO_UNIT = 255  # in the spike pairs: only time passes
WAYS = {
    "f": ("forward", "皮膚を前へなで"),
    "b": ("backward", "皮膚を後ろへなで"),
    "m": ("middle", "皮膚の真ん中を突き"),
}
Plan = list[tuple[float, str]]  # (field time in ms, name of the input)


def _schedule(name: str, width: int) -> Schedule:
    if name == "middle":  # receptors 6-9 of 16, as in research/assembly-chain
        return poke(range(width * 3 // 8, width * 5 // 8))
    return stroke(name, width=width)


def revision() -> str:
    """The commit this code is from ("+" = with changes since), or the package's version."""
    here = Path(__file__).resolve()

    def git(*args: str) -> str | None:
        try:
            done = subprocess.run(["git", *args], cwd=here.parent, capture_output=True, text=True)
        except OSError:  # no git on this computer
            return None
        return done.stdout.strip() if done.returncode == 0 else None

    # an installed copy may lie inside somebody else's repository: ask for this very file
    commit = git("rev-parse", "HEAD") if git("ls-files", "--error-unmatch", here.name) else None
    if not commit:
        return __version__
    return commit + ("+" if git("status", "--porcelain", "--", str(here.parents[1])) else "")


def record(
    plan: Plan,
    seconds: float,
    *,
    rule: UseRule | None = None,
    physics: FieldPhysics | None = None,
    seed: int = 0,
    weight_ms: int = 500,
    found: Found | None = None,
) -> dict[str, Any]:
    """One run as JSON-safe values. ``rule=None`` runs without learning. With ``found`` the
    run is also read for these Assemblies."""
    learning = None if rule is None else UsePlasticity(rule)
    mechs = [] if learning is None else [learning]
    live = LiveField(physics, noise_seed=seed, mechanisms=mechs)
    if live.physics.n_units > NO_UNIT:
        raise ValueError("a recording holds at most 255 units")
    tape = Tape(live, keep_ms=None, weight_ms=weight_ms)
    if found:
        AssemblyReader(live, tape.note, found=found, now=True)
    left = sorted(plan)
    while live.t < seconds * 1000.0:
        while left and left[0][0] <= live.t:
            _, name = left.pop(0)
            live.inject(_schedule(name, live.physics.width), name)
        live.step()

    spikes, weights, inputs, read = bytearray(), bytearray(), [], []
    before = 0
    for _, kind, t, value in tape.since(0)[2]:
        if kind == "w":
            weights += value
        elif kind == "i":
            inputs.append({"t": t, **value})
        elif kind == "s":
            gap = round(t) - before
            before = round(t)
            while gap > 255:
                spikes += bytes((255, NO_UNIT))
                gap -= 255
            for unit in value:
                spikes += bytes((gap, unit))
                gap = 0
        elif kind != "set":
            read.append([kind, t, value])
    return {
        "geometry": tape.geometry,
        "seed": seed,
        "topology_seed": live.topology_seed,
        "physics": asdict(live.physics),
        "learning": None if learning is None else learning.settings_log,
        "revision": revision(),
        "duration": live.t,
        "weight_ms": weight_ms,
        "spikes": base64.b64encode(spikes).decode(),
        "weights": base64.b64encode(weights).decode(),
        "inputs": inputs,
        "assemblies": read,
        "total_spikes": live.total_spikes,
    }


def title(rule: UseRule | None) -> str:
    if rule is None:
        return "学ばない"
    idle = "いつも同じ強さで学ぶ" if rule.idle == 1 else f"入力がない間は{rule.idle:g}倍で学ぶ"
    speed = {1.0: "", 0.0: "、忘れない"}.get(rule.forget, f"、忘れる速さ{rule.forget:g}倍")
    count = "、消えにくさは入力中の使用だけ" if rule.count == "input" else ""
    refill = f"、発火が毎秒{rule.refill:g}回より減ったら強め直す" if rule.refill else ""
    own = f"、ひとりでの発火も{rule.own:g}倍で消えにくさに数える" if rule.own else ""
    grow = f"、続けて発火すると新しくつながる（1つに{rule.grow}本まで）" if rule.grow else ""
    return idle + speed + count + refill + own + grow


def _clock(seconds: float) -> str:
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


def note(groups: list[tuple[float, str, int, float]], physics: FieldPhysics, seed: int) -> str:
    did = []
    for at, way, times, every in groups:
        word = WAYS[way][1]
        many = f"から{every:g}秒おきに{times}回" if times > 1 else "に1回"
        did.append(f"{_clock(at)}{many}、{word}")
    return (
        f"実際に動かした場の記録です。{physics.width}×{physics.height}の{physics.n_units}ユニット、"
        f"乱数の種は{seed}。"
        + (f"{'、'.join(did)}ました。" if did else "刺激は入れていません。")
        + "雑音は、どの記録でも同じです。1回ずつの記録なので、"
        "ちがいの良し悪しはここからは決められません。"
    )


def about(found: Found) -> str:
    """What the page says about where the Assemblies come from."""
    minutes = found.watched_ms / 60_000
    return (
        f"Assembly は、この記録とは別に、刺激も学びもない同じ場を合計{minutes:g}分動かし、"
        f"一緒に発火するユニットを探して見つけた{len(found.groups)}個です。"
    )


def _group(words: list[str]) -> tuple[float, str, int, float]:
    if len(words) not in (2, 4) or words[1] not in WAYS:
        raise ValueError("--input needs T f|b|m or T f|b|m TIMES EVERY")
    times, every = (int(words[2]), float(words[3])) if len(words) == 4 else (1, 0.0)
    if float(words[0]) < 0 or times < 1 or every < 0:
        raise ValueError("--input: times and seconds must not be negative")
    return float(words[0]), words[1], times, every


def _rule(text: str) -> UseRule | None:
    if text == "none":
        return None
    given = dict(part.split("=", 1) for part in text.split(","))
    if not set(given) <= {"idle", "forget", "count", "refill", "own", "grow"}:
        raise ValueError(
            "--learn needs none, or idle=X, forget=X, count=all|input, refill=X, own=X and "
            "grow=N with commas between"
        )
    count, grow = given.pop("count", "all"), int(given.pop("grow", "0"))
    return UseRule(**{k: float(v) for k, v in given.items()}, count=count, grow=grow)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m sparkbrain.runtime.record",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("out", type=Path)
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--input", nargs="+", action="append", default=[], metavar="WORD")
    ap.add_argument("--learn", action="append", metavar="none|idle=X,forget=X,count=input,refill=X")
    ap.add_argument("--quiet", action="store_true", help="also the same runs without input")
    ap.add_argument("--assemblies", action="store_true", help="also read the Assemblies")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)
    try:
        groups = [_group(words) for words in args.input]
        rules = [_rule(text) for text in args.learn or ["none"]]
    except ValueError as err:
        ap.error(str(err))
    plan = [
        ((at + i * every) * 1000.0, WAYS[way][0])
        for at, way, times, every in groups
        for i in range(times)
    ]
    physics = FieldPhysics()
    found = None
    if args.assemblies:
        found = watch_alone(physics)
        print(len(found.groups) if found else "no", "Assemblies")
    runs = []
    for rule in rules:
        for did in [[], groups] if args.quiet and groups else [groups]:
            run = record(
                plan if did else [],
                args.seconds,
                rule=rule,
                physics=physics,
                seed=args.seed,
                found=found,
            )
            names = [title(rule)] if len(rules) > 1 or not args.quiet else []
            names += ["刺激あり" if did else "刺激なし"] if args.quiet else []
            text = note(did, physics, args.seed) + (about(found) if found else "")
            run |= {"title": "、".join(names), "note": text}
            runs.append(run)
            print(run["title"], run["total_spikes"], "spikes")
    text = json.dumps(runs, ensure_ascii=False, separators=(",", ":"))
    if args.out.suffix == ".html":
        args.out.write_text(page("recording", text), encoding="utf-8")
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "index.html").write_text(page("recording"), encoding="utf-8")
        (args.out / "runs.json").write_text(text, encoding="utf-8")
    print("wrote", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
