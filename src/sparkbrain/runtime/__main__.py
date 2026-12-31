"""Run the field continuously and type inputs into it.

    python -m sparkbrain.runtime                # real time, edge band (gain 3.0, inh 4)
    python -m sparkbrain.runtime --speed 0      # as fast as the CPU allows
    python -m sparkbrain.runtime --learn input  # co-firing learning while input is given
    python -m sparkbrain.runtime --learn use    # much-used connections stay, unused fade
    python -m sparkbrain.runtime --birth surprise  # what nothing announced makes a Spark
    python -m sparkbrain.runtime --birth surprise --reuse on  # one Spark per stimulus
    python -m sparkbrain.runtime --load snap.json
    python -m sparkbrain.runtime --view         # also as a page: http://127.0.0.1:8765

Commands (type while it runs):
    f / b            stroke forward / backward
    poke 6 7 8 9     poke receptors (0-15) at once
    pair 1 2 3 - 9 10 11   poke some receptors, others 24 ms later, stronger than poke does
                     (what --birth surprise learns); pair 1 2 3 pokes only the first ones
    s                status: field time, firing rate, inputs, with births also the Sparks
    w                firing per unit over the last 200 ms, as a 16 x 8 map
    pause / go       pause / resume
    learn on|off|input   switch the learning gate (with --learn; "input" not with use)
    idle 0.01        with --learn use: how much of the learning is left while no input
                     arrives (1 = the same as during input, 0.01 = weak but not stopped)
    forget 0.5       with --learn use: speed of forgetting (1 = time constant 5 s, 0.5 =
                     half as fast, 0 = never)
    count all|input  with --learn use: which use makes a connection last: all of it, or
                     only that while input arrives
    refill 4         with --learn use: a unit firing less than 4 times a second gets the
                     inputs it has left strengthened together (0 = off)
    own 0.1          with --learn use: what the field does without input also makes used
                     connections fade more slowly, a tenth as much as input does (0 = off)
    grow 8           with --learn use: units that keep firing one after the other get a new
                     connection, up to 8 at a unit in its whole life (0 = no new ones, those
                     there stay)
    birth surprise|off   with --birth: a touch that no Spark announced makes a new Spark
                     that joins what was touched just before to it (goes with --learn use
                     --forget 0.25); off = no new ones, those there live on. Switching it
                     leaves the learning settings as they are
    reuse on|off     with --birth: a stimulus that comes again (the same places in the same
                     order) uses its own Spark, so their number does not keep growing
    save PATH        write a snapshot (JSON); --load continues from it
    log PATH         write the input log (JSON) for replay; with --learn use also
                     PATH.settings.json, the settings and when they were switched, and with
                     --birth PATH.birth.json, the same for births
    q                stop

--learn use alone starts with the four settings that were tested together:
    --idle 0.01 --forget 0.5 --count input --refill 4
Each one given replaces only itself; --own and --grow are off unless given. The settings
--learn use had until 2026-12-29 are
    --idle 0.03 --forget 1 --count all --refill 0
and they are still what it starts with together with --birth surprise, because births were
only tested that way (with --forget 0.25). With --load the settings in the snapshot stay,
except those given.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import threading
from dataclasses import replace
from pathlib import Path
from typing import Any

from .birth import SurpriseBirth, pair
from .live import FieldPhysics, LiveField, Mechanism, poke, stroke
from .loop import LiveLoop
from .plasticity import CoFiringPlasticity
from .use import RECOMMENDED, UsePlasticity, UseRule
from .view import ViewServer

SHADES = " .:-=+*#%@"


def _map(live: LiveField, window_ms: float) -> str:
    counts = live.recent_unit_counts(window_ms)
    p = live.physics
    top = max(counts.max(), 1.0)
    lines = []
    for y in range(p.height):
        row = ""
        for x in range(p.width):
            unit = _unit_at(live, x, y)
            row += SHADES[min(len(SHADES) - 1, int(counts[unit] / top * (len(SHADES) - 1)))]
        lines.append(row)
    return "\n".join(lines)


def _unit_at(live: LiveField, x: int, y: int) -> int:
    cache = getattr(live, "_xy_cache", None)
    if cache is None:
        cache = {(round(u.x), round(u.y)): uid for uid, u in live.field.units.items()}
        live._xy_cache = cache  # type: ignore[attr-defined]
    return cache[(x, y)]


def _switch(loop: LiveLoop, mech: Mechanism, name: str, value: str) -> None:
    """Change a setting between two steps; a bad value is reported and changes nothing."""
    try:
        loop.read(lambda _: setattr(mech, name, value))
    except ValueError as err:
        print("?", err)
    else:
        print(name, "=", getattr(mech, name))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m sparkbrain.runtime",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--gain", type=float, default=3.0)
    ap.add_argument("--inhibition", type=float, default=4.0)
    ap.add_argument("--noise-hz", type=float, default=2.0)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--speed", type=float, default=1.0, help="field ms per wall ms; 0 = max")
    ap.add_argument("--learn", choices=("none", "on", "off", "input", "use"), default="none")
    ap.add_argument("--idle", type=float, help="with --learn use; 0 to 1, default 0.01")
    ap.add_argument(
        "--forget",
        type=float,
        help="with --learn use; speed of forgetting, default 0.5, 1 = twice as fast",
    )
    ap.add_argument(
        "--count",
        choices=("all", "input"),
        help="with --learn use; which use makes a connection last, default input",
    )
    ap.add_argument(
        "--refill",
        type=float,
        help="with --learn use; units firing less often than this per second get their "
        "remaining inputs strengthened, default 4, 0 = off",
    )
    ap.add_argument(
        "--own",
        type=float,
        help="with --learn use; how much the field's own firing makes used connections fade "
        "more slowly, 0 to 1, default 0 = off, 0.1 = tested",
    )
    ap.add_argument(
        "--grow",
        type=int,
        help="with --learn use; how many new connections a unit can get from units that keep "
        "firing just before it, default 0 = off, 8 = tested",
    )
    ap.add_argument(
        "--birth",
        choices=("off", "surprise"),
        help="surprise = a touch nothing announced makes a new unit (a Spark); off = none, "
        "but it can be switched on while running",
    )
    ap.add_argument(
        "--reuse",
        choices=("off", "on"),
        help="with --birth; on = a stimulus that comes again uses the Spark it already has, "
        "default off",
    )
    ap.add_argument("--load", type=Path)
    ap.add_argument("--report-every", type=float, default=1.0, help="seconds; 0 = never")
    ap.add_argument("--view", action="store_true", help="show the field in a browser")
    ap.add_argument("--view-host", default="127.0.0.1", help="0.0.0.0 = open to the network")
    ap.add_argument("--view-port", type=int, default=8765)
    args = ap.parse_args(argv)

    if args.idle is not None and (args.learn != "use" or not 0.0 <= args.idle <= 1.0):
        ap.error("--idle needs --learn use and a value from 0 to 1")
    if args.forget is not None and (args.learn != "use" or not 0.0 <= args.forget < math.inf):
        ap.error("--forget needs --learn use and a value of 0 or more")
    if args.count is not None and args.learn != "use":
        ap.error("--count needs --learn use")
    if args.refill is not None and (args.learn != "use" or not 0.0 <= args.refill < math.inf):
        ap.error("--refill needs --learn use and a value of 0 or more")
    if args.own is not None and (args.learn != "use" or not 0.0 <= args.own <= 1.0):
        ap.error("--own needs --learn use and a value from 0 to 1")
    if args.grow is not None and (args.learn != "use" or args.grow < 0):
        ap.error("--grow needs --learn use and a whole number of 0 or more")
    use = None
    given: dict[str, Any] = {}
    if args.learn == "use":
        names = ("idle", "forget", "count", "refill", "own", "grow")
        given = {k: v for k in names if (v := getattr(args, k)) is not None}
        start = UseRule() if args.birth == "surprise" else RECOMMENDED
        use = UsePlasticity(replace(start, **given))
    mechs: list[Mechanism] = []
    if use is not None:
        mechs = [use]
    elif args.learn != "none":
        mechs = [CoFiringPlasticity(gate=args.learn)]
    snapshot = json.loads(args.load.read_text(encoding="utf-8")) if args.load else None
    if args.view and not mechs:  # switched off it changes nothing; the page can switch it on
        use = UsePlasticity(gate="off")
        if snapshot is None or UsePlasticity.name in snapshot.get("mechanisms", {}):
            mechs = [use]
    saved = {} if snapshot is None else snapshot.get("mechanisms", {})
    birth = None
    if args.birth or args.view or SurpriseBirth.name in saved:  # off, it changes nothing
        birth = SurpriseBirth(birth=args.birth or "off", reuse=args.reuse or "off")
    elif args.reuse:
        ap.error("--reuse needs --birth, --view or a snapshot made with --birth")
    if birth is not None and (snapshot is None or birth.name in saved):
        mechs = [*mechs, birth]
    if snapshot is not None:
        live = LiveField.from_state_dict(snapshot, mechanisms=mechs)
    else:
        physics = FieldPhysics(
            exc_gain=args.gain, inhibition=args.inhibition, noise_rate_hz=args.noise_hz
        )
        live = LiveField(physics, noise_seed=args.seed, mechanisms=mechs)
    if use is not None:  # again after --load, so they win over the snapshot's values
        use.rule = replace(use.rule, **given)
    for mech in (use, birth):  # the snapshot was made without it
        if mech is not None and mech not in mechs:
            live.add_mechanism(mech)
    if birth is not None and args.birth:
        birth.birth = args.birth
    if birth is not None and args.reuse:
        birth.reuse = args.reuse
    learning = next((m for m in live.mechanisms if hasattr(m, "gate")), None)
    loop = LiveLoop(live, speed=args.speed or None)
    view = None
    if args.view:
        try:
            view = ViewServer(loop, host=args.view_host, port=args.view_port)
        except OSError as err:
            ap.error(f"the page cannot open at {args.view_host}:{args.view_port}: {err}")
        view.start()
        print("page:", view.url)
    if args.learn == "use" and use is not None:
        r = use.rule
        print(
            f"learning: idle {r.idle:g}, forget {r.forget:g}, count {r.count}, "
            f"refill {r.refill:g}, own {r.own:g}, grow {r.grow}"
        )
    loop.start()
    done = threading.Event()

    def report() -> None:
        while not done.wait(args.report_every):
            st = loop.status()
            flag = f" [{st.reason}]" if st.reason else ""
            print(
                f"t={st.t_ms / 1000:8.2f}s  rate={st.rate_hz:6.1f}Hz  lag={st.lag_ms:5.0f}ms"
                f"  inputs={st.inputs_applied}{flag}",
                flush=True,
            )

    if args.report_every > 0:
        threading.Thread(target=report, daemon=True).start()
    print("running. f/b = stroke, poke N.., pair N.. - N, s, w, pause, go, save PATH, log PATH, q")
    width = live.physics.width
    try:
        for line in sys.stdin:
            cmd, *rest = line.split() or [""]
            if cmd in ("q", "quit", "exit"):
                break
            elif cmd in ("f", "b"):
                loop.inject(
                    stroke("forward" if cmd == "f" else "backward", width=width),
                    "forward" if cmd == "f" else "backward",
                )
            elif cmd == "poke" and rest:
                loop.inject(poke(int(r) for r in rest), "poke " + " ".join(rest))
            elif cmd == "pair" and rest:
                cut = rest.index("-") if "-" in rest else len(rest)
                first, then = ([int(r) for r in part] for part in (rest[:cut], rest[cut + 1 :]))
                loop.inject(pair(first, then), line.strip())
            elif cmd == "s":
                print(loop.status())
                if use is not None and (new := loop.read(lambda _: len(use.grown()))):
                    print(f"new connections: {new}")
                if birth is not None:
                    alive, born = loop.read(lambda _: (len(birth.sparks), birth.born))
                    print(f"Sparks: {alive} alive, {born} born")
            elif cmd == "w":
                print(loop.read(lambda lv: _map(lv, 200.0)))
            elif cmd == "pause":
                loop.pause()
            elif cmd == "go":
                loop.resume()
            elif cmd == "learn" and rest and learning is not None:
                _switch(loop, learning, "gate", rest[0])
            elif cmd == "birth" and rest and birth is not None:
                _switch(loop, birth, "birth", rest[0])
            elif cmd == "reuse" and rest and birth is not None:
                _switch(loop, birth, "reuse", rest[0])
            elif cmd == "idle" and rest and use is not None:
                _switch(loop, use, "idle", rest[0])
            elif cmd == "forget" and rest and use is not None:
                _switch(loop, use, "forget", rest[0])
            elif cmd == "count" and rest and use is not None:
                _switch(loop, use, "count", rest[0])
            elif cmd == "refill" and rest and use is not None:
                _switch(loop, use, "refill", rest[0])
            elif cmd == "own" and rest and use is not None:
                _switch(loop, use, "own", rest[0])
            elif cmd == "grow" and rest and use is not None:
                _switch(loop, use, "grow", rest[0])
            elif cmd == "save" and rest:
                Path(rest[0]).write_text(json.dumps(loop.snapshot()), encoding="utf-8")
                print("saved", rest[0])
            elif cmd == "log" and rest:
                now = loop.snapshot()
                Path(rest[0]).write_text(json.dumps(now["input_log"], indent=1), encoding="utf-8")
                print("wrote", rest[0])
                for mech, ending in ((use, ".settings.json"), (birth, ".birth.json")):
                    if mech is not None:
                        settings = now["mechanisms"][mech.name]["settings_log"]
                        beside = Path(rest[0] + ending)
                        beside.write_text(json.dumps(settings, indent=1), encoding="utf-8")
                        print("wrote", beside)
            elif cmd:
                print("?", cmd)
    except KeyboardInterrupt:
        pass
    finally:
        done.set()
        if view is not None:
            view.stop()
        loop.stop()
    if loop.error is not None:
        print("stopped by error:", repr(loop.error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
