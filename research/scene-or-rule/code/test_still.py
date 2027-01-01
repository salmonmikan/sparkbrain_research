"""Hand-run checks: python -m pytest research/scene-or-rule/code/test_still.py"""

from __future__ import annotations

import sys
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import outgrow  # noqa: E402
from outgrow import WAYS  # noqa: E402
from still import Still  # noqa: E402
from test_change import World  # noqa: E402

SEED = 5
TINY = outgrow.Away(8, 4, 2, 2, ("firm", "kind"), 6, 6, odd=0.1)


def grown() -> Any:
    life = Still(SEED, WAYS["kind"], 400_000, SEED)
    w = World(life)
    for s in w.rng.integers(0, 3, 40).tolist():
        w.visit(s)
        away = life.away()
        if len(away) > 1 and away < set(life.at):
            return life
    pytest.fail("no Spark is away while another one's ring goes")


def test_kind_is_firm_with_two_things_more() -> None:
    a, b = asdict(WAYS["firm"]), asdict(WAYS["kind"])
    assert all(b[k] == a[k] for k in a) and set(b) - set(a) == {"still", "all", "mercy", "seated"}


def test_without_both_it_is_firm_to_the_bit() -> None:
    outgrow.PLANS["tiny"], outgrow.WAYS["none"] = TINY, replace(WAYS["kind"], still=1.0, mercy=0.0)
    try:
        firm, none = (outgrow.job((SEED, arm, "tiny")) for arm in ("firm", "none"))
    finally:
        del outgrow.PLANS["tiny"], outgrow.WAYS["none"]
    assert {k for k in firm if firm[k] != none[k]} == {"arm"}


def test_a_spark_born_in_no_seat_is_not_away_once_it_must_have_one() -> None:
    life = grown()
    ring = next(iter(life.rings))
    unit = next(u for u in life.at if u in life.away())
    spark = life.at[unit]
    spark.source = spark.source[[int(u) not in life.rings for u in spark.source]]
    assert len(spark.source) and ring not in spark.source
    assert unit in life.away() and unit in life.bare()
    life.shape = replace(life.shape, seated=True)
    assert unit not in life.away()


def test_only_a_spark_that_is_away_fades_slowly() -> None:
    life = grown()
    away = life.away()
    gave = next(iter(away))
    life.old[gave] = [life.g.t, life.at[gave].t, 0]  # its seat gives the pair up
    assert gave not in life.away()
    life.hold_still()
    others, before = set(life.at) - away | {gave}, life.g.state()
    life.run(300_000)
    after = life.g.state()

    def left(u: int) -> float:
        on = before["src"] == u
        return float(after["w"][on].max() / before["w"][on].max()) if u in life.at else 0.0

    assert min(map(left, away - {gave})) > max(0.5, *map(left, others))


@pytest.mark.parametrize(("good", "old", "back"), [(1, False, True), (4, False, False),
                                                   (1, True, False)])  # fmt: skip
def test_a_wrong_seat_is_not_held_against_its_sparks(good: int, old: bool, back: bool) -> None:
    life = grown()
    unit, t = next(iter(life.at)), life.g.t
    life.ring, life.going = 10**6, lambda: [10**6 + 1]  # the field has just left that seat
    life.right[unit], life.wrong[unit] = 2.0, 7
    if old:
        life.old[unit] = [t, life.at[unit].t, 0]
    life.said = [(t - 60_000, 10**6, unit, False, 1, 90.0)]  # too long ago
    life.said += [(t - 9000, 10**6, unit, False, 5, 8.0), (t - 8000, 10**6, unit, False, 6, 4.0)]
    life.said += [(t - 100, 10**6, unit, True, 7, 2.0)] * good
    life.excuse()
    assert (life.right[unit], life.wrong[unit]) == ((8.0, 5) if back else (2.0, 7))


def test_a_seat_can_still_be_given_up() -> None:
    """Still must not hide a method of the field below: a seat that is left is open again."""
    below = {k for c in Still.__mro__[1:-1] for k in vars(c) if not k.startswith("__")}
    assert {k for k in vars(Still) if not k.startswith("__")} & below <= {"touch", "shape"}
    life = Still(SEED, WAYS["kind"], 400_000, SEED)
    w = World(life)
    while len(life.free) == len(life.ears):
        w.visit(int(w.rng.integers(0, 3)))
    ear = next(e for e in life.ears if e not in life.free)
    life.leave(ear, list(life.hints).index(ear), life.g.t)
    assert ear in life.free and life.gone[-1][1] == ear
    w.visit(0)
    w.visit(1)  # and it goes on


def test_the_lines_can_be_read_from_rows(tmp_path: Path) -> None:
    import gzip
    import json

    import judge10

    outgrow.PLANS["tiny"] = TINY
    try:
        rows = [outgrow.job((SEED, arm, "tiny")) for arm in ("firm", "kind")]
        assert "pardons" in rows[1] and "pardons" not in rows[0]
        for b in judge10.BLOCKS:
            (tmp_path / f"exp10_{b}").mkdir()
            with gzip.open(tmp_path / f"exp10_{b}" / "raw.jsonl.gz", "wt") as f:
                f.writelines(json.dumps(r) + "\n" for r in rows)
        sets = {b: judge10.table(tmp_path / f"exp10_{b}", judge10.ARMS) for b in judge10.BLOCKS}
        n = judge10.count(sets["a"])
    finally:
        del outgrow.PLANS["tiny"]
    assert n["kind_alive_more"][0] == rows[1]["alive"][21] - rows[1]["alive"][15]
    n |= {k: [0.0, 0.0, 0.0] for k in ("old_left_kind-firm", "then_kind-firm")}  # too short a life
    assert set(judge10.MAIN) < {k[:2] for k in judge10.lines(n)}


def test_a_run_that_stopped_goes_on(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import gzip
    import json

    calls: list[Any] = []

    def job(x: tuple[int, str, str]) -> dict[str, Any]:
        calls.append(x[:2])
        return {"seed": x[0], "arm": x[1], "part": x[2]}

    class Here:
        def __init__(self, n: int) -> None: ...
        def __enter__(self) -> Here:
            return self

        def __exit__(self, *x: object) -> None: ...

        imap = staticmethod(map)

    monkeypatch.setattr(outgrow, "job", job)
    monkeypatch.setattr(outgrow, "Pool", Here)
    monkeypatch.setattr(outgrow, "analyse", lambda rows, whole: {"firm": {"n": len(rows)}})
    with gzip.open(tmp_path / "sofar.jsonl.gz", "wt") as f:
        f.write(json.dumps({"seed": 1, "arm": "firm", "part": "long10"}) + "\n")
        f.flush()
        f.write('{"seed": 1, "arm": "ki')  # cut off here
    monkeypatch.setattr("sys.argv", ["outgrow.py", "--out", str(tmp_path), "--part", "long10",
                                     "--seeds", "1", "3"])  # fmt: skip
    outgrow.main()
    assert calls == [(1, "kind"), (2, "firm"), (2, "kind")]
    with gzip.open(tmp_path / "raw.jsonl.gz", "rt") as f:
        assert [json.loads(x)["seed"] for x in f] == [1, 1, 2, 2]
    assert not (tmp_path / "sofar.jsonl.gz").exists()


def test_the_lines_of_experiment_11(tmp_path: Path) -> None:
    import gzip
    import json

    import judge11

    outgrow.PLANS["tiny"] = TINY
    try:
        rows = [outgrow.job((SEED, arm, "tiny")) for arm in judge11.ARMS]
        end = rows[0]["end"]
        rows[0]["old"] = rows[1]["old"] = []
        for r, died in zip(rows, (600_001, 1_200_001), strict=True):  # given up at 0, then died
            r["end"], r["old"] = 1_300_000, [[0, 0, died, 0], [1, 1, 1, 0], [200_000, 2, None, 0]]
            r["taken"] = []
        (tmp_path / "exp11_a").mkdir()
        with gzip.open(tmp_path / "exp11_a" / "raw.jsonl.gz", "wt") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        n = judge11.count(judge11.table(tmp_path / "exp11_a", judge11.ARMS))
    finally:
        del outgrow.PLANS["tiny"]
    assert end < 1_300_000
    assert n["firm11_old_left"][0] == n["kin11_old_left"][0] == 0.6667
    assert n["firm11_old_left_20"][0] == 0 and n["kin11_old_left_20"][0] == 0.5
    assert n["late_seats"][0] == 1.0  # no seat ever
    n |= {"then_kin11-firm11": [0.0, 0.0, 0.0]}  # too short a life
    got = judge11.lines(n)
    assert set(judge11.MAIN) < {k[:2] for k in got}
    assert not got["L3_what_was_given_up_is_gone_after_20_min"] and not got["L9_seats_come_soon"]
