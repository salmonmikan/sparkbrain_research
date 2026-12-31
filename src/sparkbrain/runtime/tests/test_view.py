"""The page beside the running field: it shows the run and does not change it."""

from __future__ import annotations

import base64
import http.client
import io
import json
import socket
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

np = pytest.importorskip("numpy")  # optional "learned" extra, not in .[dev]

from sparkbrain.runtime import (  # noqa: E402
    AppliedInput,
    CoFiringPlasticity,
    FieldPhysics,
    LiveField,
    LiveLoop,
    Stimulus,
    SurpriseBirth,
    UsePlasticity,
    UseRule,
    replay,
    stroke,
)
from sparkbrain.runtime import record as rec  # noqa: E402
from sparkbrain.runtime.__main__ import main  # noqa: E402
from sparkbrain.runtime.view import Tape, ViewServer, page  # noqa: E402

Spiked = list[tuple[float, int]]


def _life(live: LiveField) -> Spiked:
    seen: Spiked = []
    live.add_observer(lambda t, spikes: seen.extend((t, unit) for _, unit in spikes))
    live.run(200)
    live.inject(stroke("forward"), "forward")
    live.run(500)
    return seen


@pytest.mark.parametrize("learn", [False, True])
def test_watching_does_not_change_the_run(learn: bool) -> None:
    def field() -> LiveField:
        return LiveField(noise_seed=4, mechanisms=[UsePlasticity()] if learn else [])

    plain, watched = field(), field()
    tape = Tape(watched)
    assert _life(plain) == _life(watched)
    assert plain.state_dict() == watched.state_dict()  # also the noise generator's state
    events = tape.since(0)[2]
    assert {e[1] for e in events} == ({"s", "w", "i", "set"} if learn else {"s", "w", "i"})


def test_learning_switched_off_fires_as_without_learning() -> None:
    """What ``--view`` attaches so that the page can switch learning on."""
    plain, off = LiveField(noise_seed=4), LiveField(noise_seed=4)
    off.add_mechanism(UsePlasticity(gate="off"))
    assert _life(plain) == _life(off)
    assert plain.field.state_hash() == off.field.state_hash()


def test_tape_holds_the_spikes_weights_and_inputs() -> None:
    mech = UsePlasticity(UseRule(idle=1.0))
    live = LiveField(noise_seed=2, mechanisms=[mech])
    tape = Tape(live, weight_ms=100)
    spikes = _life(live)
    number, t, events = tape.since(0)
    assert t == 700
    assert [(t, u) for _, kind, t, units in events if kind == "s" for u in units] == spikes
    assert [(t, v["label"]) for _, kind, t, v in events if kind == "i"] == [(200, "forward")]
    rows = [value for _, kind, _, value in events if kind == "w"]
    assert len(rows) == 8 and set(rows[0]) == {80}  # at the start every weight is 1x
    step, edges = tape.geometry["weight_step"], tape.geometry["edges"]
    ratio = {k: e.weight / w0 for k, e, w0 in zip(mech.keys, mech.edges, mech.w0, strict=True)}
    assert len(rows[-1]) == tape.geometry["weights"] == len(ratio)
    for (source, target, _), byte in zip(edges, rows[-1], strict=False):
        assert byte * step == pytest.approx(ratio[source, target], abs=step)
    assert tape.since(number)[2] == []
    live.run(300)
    assert [e for e in tape.since(0)[2] if e[0] >= number] == tape.since(number)[2] != []


def test_tape_forgets_the_old_and_measures_from_the_first_weights() -> None:
    live = LiveField(noise_seed=2, mechanisms=[UsePlasticity(UseRule(idle=1.0))])
    live.run(1000)
    again = UsePlasticity()
    live = LiveField.from_state_dict(live.state_dict(), mechanisms=[again])
    tape = Tape(live, keep_ms=300)
    assert set(tape.since(0)[2][0][3]) != {80}  # it had learned before the page was opened
    live.run(900)
    assert min(t for _, _, t, _ in tape.since(0)[2]) >= live.t - 300


# ---- the server --------------------------------------------------------------------------


def _wait(cond: Callable[[], bool], timeout: float = 20.0) -> None:
    end = time.monotonic() + timeout
    while not cond():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.005)


@pytest.fixture
def view() -> Iterator[ViewServer]:
    mech = UsePlasticity(gate="off")
    loop = LiveLoop(LiveField(noise_seed=9, mechanisms=[mech]), speed=None)
    server = ViewServer(loop, port=0)
    server.start()
    loop.start()
    yield server
    server.stop()
    loop.stop()
    assert loop.error is None


def _ask(view: ViewServer, body: Any = None, path: str = "/do", **headers: str) -> tuple[int, str]:
    con = http.client.HTTPConnection("127.0.0.1", view.port, timeout=20)
    sent = {"Content-Type": "application/json"} | {
        k.replace("_", "-"): v for k, v in headers.items()
    }
    if body is None:
        con.request("GET", path, headers=sent)
    else:
        con.request("POST", path, body if isinstance(body, str) else json.dumps(body), sent)
    answer = con.getresponse()
    text = answer.read().decode()
    con.close()
    return answer.status, text


def test_a_run_steered_from_the_page_can_be_replayed_exactly(view: ViewServer) -> None:
    live = view.loop.live
    orders: list[dict[str, Any]] = [
        {"do": "stroke", "direction": "forward"},
        {"do": "set", "name": "gate", "value": "on"},
        {"do": "set", "name": "idle", "value": 1},
        {"do": "poke", "receptors": [3, 4, 5]},
        {"do": "set", "name": "forget", "value": 0.25},
        {"do": "set", "name": "count", "value": "input"},
        {"do": "set", "name": "refill", "value": 4},
        {"do": "set", "name": "own", "value": 0.1},
        {"do": "set", "name": "grow", "value": 8},
        {"do": "stroke", "direction": "backward"},
        {"do": "set", "name": "gate", "value": "off"},
    ]
    for order in orders:
        before = live.t
        status, text = _ask(view, order)
        assert status == 200, text
        _wait(lambda t=before: live.t > t + 150)
    assert json.loads(text)["settings"] == {
        "gate": "off",
        "idle": 1.0,
        "forget": 0.25,
        "count": "input",
        "refill": 4.0,
        "own": 0.1,
        "grow": 8,
    }
    assert _ask(view, {"do": "pause"})[0] == 200
    now = view.loop.snapshot()
    log = now["mechanisms"]["use_dependent"]["settings_log"]
    assert len(live.input_log) == 3 and len(log) == 9
    again = replay(
        live.physics,
        live.input_log,
        now["t_ms"],
        noise_seed=9,
        mechanisms=[UsePlasticity.from_settings(log)],
    )
    assert again.field.state_hash() == live.field.state_hash()
    assert again.total_spikes == live.total_spikes


def test_stream_carries_the_field_and_what_happens(view: ViewServer) -> None:
    con = http.client.HTTPConnection("127.0.0.1", view.port, timeout=20)
    con.request("GET", "/stream")
    answer = con.getresponse()

    def event() -> tuple[str, Any]:
        name = answer.readline().decode().removeprefix("event: ").strip()
        data = json.loads(answer.readline().decode().removeprefix("data: "))
        answer.readline()
        return name, data

    name, field = event()
    assert name == "field" and len(field["units"]) == 128 and field["gates"] == ["off", "on"]
    _ask(view, {"do": "stroke", "direction": "forward"})
    kinds, last = set(), -1.0
    for _ in range(100):
        name, frame = event()
        assert name == "frame" and frame["t"] >= last
        last = frame["t"]
        kinds |= {kind for kind, *_ in frame["events"]}
        if {"s", "w", "i", "set"} <= kinds:
            break
    assert {"s", "w", "i", "set"} <= kinds
    con.close()


def test_pause_go_and_speed(view: ViewServer) -> None:
    live = view.loop.live
    _wait(lambda: live.t > 1000)
    _ask(view, {"do": "speed", "value": 0.1})  # counts from now: the field must not stand still
    before, wall = live.t, time.monotonic()
    _wait(lambda: live.t >= before + 30)
    assert time.monotonic() - wall > 0.15
    assert json.loads(_ask(view, {"do": "pause"})[1])["paused"]
    before = live.t
    time.sleep(0.05)
    assert live.t == before
    assert not json.loads(_ask(view, {"do": "go"})[1])["paused"]
    _wait(lambda: live.t > before)


@pytest.mark.parametrize(
    "order",
    [
        {},
        [],
        "not json",
        {"do": "stroke", "direction": "up"},
        {"do": "poke", "receptors": []},
        {"do": "poke", "receptors": [16]},
        {"do": "poke", "receptors": [True]},
        {"do": "poke", "receptors": "3"},
        {"do": "set", "name": "gate", "value": "input"},
        {"do": "set", "name": "rule", "value": 1},
        {"do": "set", "name": "idle", "value": 2},
        {"do": "set", "name": "forget", "value": -1},
        {"do": "set", "name": "count", "value": "some"},
        {"do": "set", "name": "refill", "value": -1},
        {"do": "set", "name": "own", "value": 2},
        {"do": "set", "name": "grow", "value": 1.5},
        {"do": "speed", "value": 0},
        {"do": "speed", "value": None},
        {"do": "poke", "receptors": [1] * 5000},
    ],
)
def test_orders_without_sense_are_refused(view: ViewServer, order: Any) -> None:
    status, text = _ask(view, order)
    assert status == 422 and json.loads(text)["error"]
    assert not view.loop.live.input_log and view.status()["settings"]["gate"] == "off"


def test_sparks_can_be_switched_taught_and_counted() -> None:
    still = FieldPhysics(noise_rate_hz=0.0)  # in a busy field a touch may fail to fire
    live = LiveField(still, mechanisms=[UsePlasticity(gate="off"), SurpriseBirth()])
    loop = LiveLoop(live, speed=None)
    server = ViewServer(loop, port=0)
    try:
        loop.start()
        assert server.status()["settings"]["birth"] == "off"
        assert server.status()["sparks"] == {"alive": 0, "born": 0}
        server.do({"do": "set", "name": "birth", "value": "surprise"})
        server.do({"do": "pair", "whole": True})
        _wait(lambda: server.status()["sparks"] == {"alive": 1, "born": 1})
        server.do({"do": "pair", "whole": False})
        _wait(lambda: len(loop.live.input_log) == 2)
        labels = [a.stimulus.label for a in loop.live.input_log]
        assert [len(a.stimulus.schedule) for a in loop.live.input_log] == [6, 3]
        assert labels == ["pair", "cue"]
        assert server.status()["settings"]["birth"] == "surprise"
        server.do({"do": "set", "name": "reuse", "value": "on"})
        assert server.status()["settings"]["reuse"] == "on"
        for bad in (
            {"do": "pair"},
            {"do": "set", "name": "birth", "value": "on"},
            {"do": "set", "name": "reuse", "value": 1},
        ):
            with pytest.raises(ValueError):
                server.do(bad)
    finally:
        loop.stop()
        server.http.server_close()


def test_other_web_sites_are_kept_out(view: ViewServer) -> None:
    order = {"do": "stroke", "direction": "forward"}
    assert _ask(view, order, Content_Type="text/plain")[0] == 403
    assert _ask(view, order, Host="elsewhere.example")[0] == 403
    assert _ask(view, path="/", Host="elsewhere.example")[0] == 403
    assert (
        _ask(view, path="/stream", Host="192.168.0.9:8765")[0] == 403
    )  # open to this computer only
    assert _ask(view, path="/field.js")[0] == 404
    assert _ask(view, order, path="/")[0] == 404
    status, text = _ask(view, path="/", Host=f"localhost:{view.port}")
    assert status == 200 and text == page("live")
    assert 'data-kind="live"' in text and "__" not in text.split("<script")[0]
    assert not view.loop.live.input_log


def test_the_other_learning_rule_has_its_own_gates() -> None:
    loop = LiveLoop(LiveField(mechanisms=[CoFiringPlasticity(gate="input")]))
    server = ViewServer(loop, port=0)
    try:
        assert server.tape.geometry["gates"] == ["off", "on", "input"]
        assert server.status()["settings"] == {"gate": "input"}
        server.do({"do": "set", "name": "gate", "value": "off"})
        assert loop.live.mechanisms[0].gate == "off"
        with pytest.raises(ValueError):
            server.do({"do": "set", "name": "idle", "value": 0.1})
    finally:
        server.http.server_close()


def test_command_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    def run(typed: str, *args: str) -> str:
        monkeypatch.setattr(sys, "stdin", io.StringIO(typed + "\nq\n"))
        assert main(["--speed", "0", "--report-every", "0", *args]) == 0
        return capsys.readouterr().out

    plain, viewed = tmp_path / "plain.json", tmp_path / "viewed.json"
    assert "page:" not in run(f"save {plain}")
    assert json.loads(plain.read_text(encoding="utf-8"))["mechanisms"] == {}
    page_at = ["--view", "--view-port", "0"]
    assert "page: http://127.0.0.1:" in run(f"save {viewed}", *page_at)
    kept = json.loads(viewed.read_text(encoding="utf-8"))["mechanisms"]
    assert kept["use_dependent"]["gate"] == kept["surprise_birth"]["birth"] == "off"
    for snap in (plain, viewed):  # both can be opened again with the page
        assert "learn" not in run("pause", "--load", str(snap), *page_at)
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        with pytest.raises(SystemExit):
            main(["--view", "--view-port", str(taken.getsockname()[1])])


# ---- recordings --------------------------------------------------------------------------


def test_a_recording_is_the_run() -> None:
    rule = UseRule(idle=1.0)
    run = json.loads(json.dumps(rec.record([(200.0, "forward")], 0.7, rule=rule, seed=3)))
    live = LiveField(noise_seed=3, mechanisms=[UsePlasticity(rule)])
    spikes = _life(live)
    pairs, t, seen = base64.b64decode(run["spikes"]), 0, []
    for gap, unit in zip(pairs[::2], pairs[1::2], strict=True):
        t += gap
        if unit != rec.NO_UNIT:
            seen.append((t, unit))
    assert seen == spikes and run["total_spikes"] == len(spikes)
    assert run["duration"] == live.t and [i["t"] for i in run["inputs"]] == [200]
    rows = 1 + int(run["duration"] // run["weight_ms"])
    assert len(base64.b64decode(run["weights"])) == rows * run["geometry"]["weights"]


def test_a_recording_holds_what_is_needed_to_make_it_again() -> None:
    physics, rule = FieldPhysics(exc_gain=2.5), UseRule(idle=0.5, eta=0.2)
    made = rec.record([(100.0, "backward")], 0.4, rule=rule, physics=physics, seed=5)
    run = json.loads(json.dumps(made, allow_nan=False))
    assert run["revision"]
    again = replay(
        FieldPhysics(**run["physics"]),
        [AppliedInput(i["t"], Stimulus.of(i["schedule"], i["label"])) for i in run["inputs"]],
        run["duration"],
        noise_seed=run["seed"],
        topology_seed=run["topology_seed"],
        mechanisms=[UsePlasticity.from_settings(run["learning"])],
    )
    assert again.physics == physics and again.total_spikes == run["total_spikes"] > 0
    assert rec.record([], 0.01)["learning"] is None


def test_a_recording_can_use_every_setting() -> None:
    rule = rec._rule("count=input,idle=0.01,forget=0.5,refill=4")
    assert rule == UseRule(count="input", idle=0.01, forget=0.5, refill=4.0)
    assert rec._rule("own=0.1,grow=8") == UseRule(own=0.1, grow=8)
    assert "4回より減ったら強め直す" in rec.title(rule)
    assert "強め直す" not in rec.title(UseRule())
    with pytest.raises(ValueError):
        rec._rule("refill_ms=5")


def test_recording_command(tmp_path: Path) -> None:
    one, folder = tmp_path / "one.html", tmp_path / "folder"
    args = ["--seconds", "0.4", "--input", "0.1", "f", "--learn", "none", "--learn", "idle=0.1"]
    assert rec.main([str(one), *args]) == 0
    assert rec.main([str(folder), *args]) == 0
    runs = json.loads((folder / "runs.json").read_text(encoding="utf-8"))
    assert [r["title"] for r in runs] == ["学ばない", "入力がない間は0.1倍で学ぶ"]
    text = one.read_text(encoding="utf-8")
    inside = text.split('id="runs">', 1)[1].split("</script>", 1)[0]
    assert json.loads(inside) == runs and 'data-kind="recording"' in text
    for bad in (["--learn", "idle=3"], ["--learn", "speed=1"], ["--input", "1", "x"]):
        with pytest.raises(SystemExit):
            rec.main([str(one), *bad])
