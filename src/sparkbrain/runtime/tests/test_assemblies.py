"""Reading Assemblies beside a run: the same answer as the experiment, and no trace in the run."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

np = pytest.importorskip("numpy")  # optional "learned" extra, not in .[dev]

from sparkbrain.runtime import (  # noqa: E402
    FieldPhysics,
    LiveField,
    LiveLoop,
    UsePlasticity,
    UseRule,
    poke,
    stroke,
)
from sparkbrain.runtime import record as rec  # noqa: E402
from sparkbrain.runtime.assemblies import (  # noqa: E402
    AssemblyReader,
    Found,
    Onsets,
    all_onsets,
    find,
    pairs,
)
from sparkbrain.runtime.view import ViewServer  # noqa: E402

EXPERIMENT = Path(__file__).parents[4] / "research/assembly-chain/code/assembly.py"
Raster = Any


@pytest.fixture(scope="module")
def raster() -> Raster:
    """20 s without input: too short for good Assemblies, long enough to compare readings."""
    live, out = LiveField(noise_seed=1), np.zeros((20_000, 128), bool)
    live.run(1000)
    for ms in range(len(out)):
        out[ms, [u for _, u in live.step()]] = True
    return out


@pytest.fixture(scope="module")
def found(raster: Raster) -> Found:
    got = find([raster], 16)
    assert got and len(got.groups) > 5 and got.known
    return got


@pytest.fixture(scope="module")
def experiment() -> ModuleType:
    if not EXPERIMENT.exists():
        pytest.skip("the experiment's code is not here")
    spec = importlib.util.spec_from_file_location("assembly_chain_code", EXPERIMENT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_same_reading_as_the_experiment(
    raster: Raster, found: Found, experiment: ModuleType
) -> None:
    groups = experiment.find(raster.reshape(-1, 10, 128).sum(1))
    assert sorted(g.tolist() for g in groups) == sorted(found.groups)

    ours = [np.array(g) for g in found.groups]
    ms, a = experiment.onsets(raster, ours)
    reader, came = Onsets(found.groups, 128), []
    for t in range(len(raster)):
        came += [(t, x) for x in reader.step(t, np.flatnonzero(raster[t]))]
    assert came == list(zip(ms.tolist(), a.tolist(), strict=True)) == all_onsets(ours, raster)

    k = len(ours)
    counts = experiment.link_counts(np.zeros(len(ms), int), ms, a, k, 1)[0]
    mine = np.zeros((k, k), int)
    np.add.at(mine, tuple(np.array(pairs(came)).T), 1)
    np.fill_diagonal(mine, 0)  # the experiment leaves these out while counting
    assert (mine == counts).all()
    known = experiment.known_links(counts) & ~np.eye(k, dtype=bool)
    assert found.known == set(map(tuple, np.argwhere(known).tolist()))


def _life(live: LiveField) -> list[tuple[float, int]]:
    seen: list[tuple[float, int]] = []
    live.add_observer(lambda t, spikes: seen.extend((t, unit) for _, unit in spikes))
    live.run(300)
    live.inject(stroke("forward"), "forward")
    live.run(100)  # the next one comes while the first is still being compared
    live.inject(poke(range(6, 10)), "middle")
    live.run(600)
    return seen


@pytest.mark.parametrize("now", [True, False])
@pytest.mark.parametrize("learn", [False, True])
def test_reading_does_not_change_the_run(found: Found, learn: bool, now: bool) -> None:
    def field() -> LiveField:
        return LiveField(noise_seed=4, mechanisms=[UsePlasticity()] if learn else [])

    plain, read = field(), field()
    notes: list[tuple[str, float, Any]] = []
    reader = AssemblyReader(read, lambda *note: notes.append(note), found=found, now=now)
    assert _life(plain) == _life(read)
    assert plain.state_dict() == read.state_dict()  # also the noise generator's state
    assert {"g", "a"} <= {kind for kind, *_ in notes}
    reader.close()


def test_searching_does_not_change_the_run() -> None:
    plain, read = LiveField(noise_seed=4), LiveField(noise_seed=4)
    notes: list[tuple[str, float, Any]] = []
    reader = AssemblyReader(read, lambda *note: notes.append(note), watch_ms=4000, now=True)
    assert reader.missing_ms == 9000 and not reader.can_search  # 5 s are not watched
    with pytest.raises(ValueError):
        reader.search()
    for live in (plain, read):
        live.run(7000)
        live.inject(stroke("forward"), "forward")
        live.run(3000)
    assert plain.state_dict() == read.state_dict()
    assert reader.found and reader.missing_ms is None and reader.can_search
    # the stroke and what came right after it were left out
    assert reader.found_at > 9000 + 220 and notes[0][:2] == ("g", reader.found_at)
    reader.search()
    read.run(1)
    assert len([n for n in notes if n[0] == "g"]) == 2
    assert reader.found_at == read.t


def test_nothing_to_find_is_said_and_looked_for_again() -> None:
    live = LiveField(FieldPhysics(noise_rate_hz=0.0), noise_seed=4)
    notes: list[Any] = []
    reader = AssemblyReader(live, lambda *note: notes.append(note), watch_ms=100, now=True)
    live.run(5350)
    assert reader.missed == 3 and reader.found is None and notes == []
    assert reader.missing_ms == 50


def test_an_input_is_compared_with_its_copies(found: Found) -> None:
    def after(stimulus: Any, cut: bool = False) -> list[tuple[int, int]]:
        """What the copies should have seen, from a run of its own."""
        live, came = LiveField(noise_seed=4), []
        reader = Onsets(found.groups, 128)
        for ms in range(1, 811):
            if ms == 501:
                if cut:
                    skin = set(live.receptors)
                    for edge in live.field.connections.values():
                        if edge.source_id not in skin:
                            edge.weight = 0.0
                if stimulus:
                    live.inject(stimulus)
            came += [(ms - 500, a) for a in reader.step(ms, [u for _, u in live.step()])]
        return [c for c in came if c[0] > 0]

    plan = [(500.0, "forward"), (900.0, "middle"), (1000.0, "middle")]
    run = rec.record(plan, 1.5, seed=4, found=found)
    first, second, third = [v for kind, _, v in run["assemblies"] if kind == "c"]
    assert first["t"] == 500 and first["window"] == [110, 310] and first["label"] == "forward"
    alone = after(None)
    assert [tuple(o) for o in first["without"]] == alone
    cut = {a for ms, a in after(stroke("forward"), cut=True) if ms <= 110}
    cut -= {a for ms, a in after(None, cut=True) if ms <= 110}
    assert first["direct"] == sorted(cut) != []
    for came, links in zip((after(stroke("forward")), alone), first["links"], strict=True):
        window = [c for c in came if 110 < c[0]]
        assert links == sum(p in found.known for p in pairs(window))
    assert first["alone"] and not second["alone"] and third["alone"]


def test_links_and_what_chance_gives(found: Found) -> None:
    run = rec.record([(1000.0, "middle")], 5.0, seed=6, found=found)
    known = {tuple(p) for p in run["assemblies"][0][2]["known"]}
    came = [(round(t), b, row) for kind, t, v in run["assemblies"] if kind == "a" for b, row in v]
    assert len(came) > 20
    for t, b, row in came:
        near = {(s, a) for s, a, _ in came if 0 < t - s <= 50 and (a, b) in known}
        assert {(t - ago, a) for a, ago in row} == near
    links, chance, ms = [v for kind, _, v in run["assemblies"] if kind == "n"][-1]
    assert links == sum(len(row) for t, _, row in came if not 1000 < t <= 1020)
    assert 0 < chance and ms == 5000 - 20


@pytest.mark.parametrize("count", ["all", "input"])
def test_a_learning_run_and_its_copies(found: Found, count: str) -> None:
    """The copy without the input goes on learning as the run itself would have."""
    rule = UseRule(idle=1.0, count=count)
    run = rec.record([(400.0, "forward")], 0.8, rule=rule, seed=3, found=found)
    (case,) = [v for kind, _, v in run["assemblies"] if kind == "c"]
    quiet = rec.record([], 0.8, rule=rule, seed=3, found=found)
    end = 400 + case["window"][1]
    came = [
        (round(t) - 400, a)
        for kind, t, value in quiet["assemblies"]
        if kind == "a" and 400 < t <= end
        for a, _ in value
    ]
    assert sorted(map(tuple, case["without"])) == sorted(came)


def test_the_live_page_gets_the_assemblies(found: Found) -> None:
    live = LiveField(noise_seed=4)
    loop = LiveLoop(live, speed=None)
    server = ViewServer(loop, port=0)
    try:
        assert server.status()["missing_ms"] == 65_000 and not server.status()["can_search"]
        with pytest.raises(ValueError):
            server.do({"do": "search"})
        assert not {"g", "a", "n", "c"} & {e[1] for e in server.tape.since(0)[2]}
        server.reader._use(found, live.t)
        live.run(500)
        kinds = {e[1] for e in server.tape.since(0)[2]}
        assert {"g", "a"} <= kinds and server.status()["missing_ms"] is None
    finally:
        server.http.server_close()
        server.reader.close()


def test_recording_with_and_without_input(
    found: Found, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(rec, "watch_alone", lambda physics: found)
    args = ["--seconds", "0.6", "--input", "0.2", "m", "--quiet"]
    assert rec.main([str(tmp_path / "read"), *args, "--assemblies"]) == 0
    assert rec.main([str(tmp_path / "plain"), *args]) == 0
    read, plain = (
        json.loads((tmp_path / name / "runs.json").read_text(encoding="utf-8"))
        for name in ("read", "plain")
    )
    assert [r["title"] for r in read] == ["刺激なし", "刺激あり"]
    assert [len(r["inputs"]) for r in read] == [0, 1]
    assert [r["assemblies"] for r in plain] == [[], []]
    assert [r["spikes"] for r in read] == [r["spikes"] for r in plain]
    assert read[0]["assemblies"][0][2]["groups"] == found.groups
