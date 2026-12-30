"""Kept apart, the field's own firing slows the fading of a link and leaves its giving way alone."""

import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import give
import keep
import over
from keep import order

TOP, PHYSICS = 34, order.FieldPhysics(inhibition=2.0)


def test_only_the_fading(monkeypatch):
    monkeypatch.setattr(over, "WAIT_S", 3)
    give.install()
    live = {k: give.lived(3, "LMR", TOP, PHYSICS, k, 60_000) for k in give.COUNTS}
    got = {k: x._get()[:2] for k, x in live.items()}
    assert got["c0"][1].sum() < got["f03"][1].sum() < got["f10"][1].sum() < got["f100"][1].sum()
    assert not np.array_equal(got["f10"][0], got["c10"][0])  # who gave way differs
    x = live["f10"]  # but in silence it fades by all of its use
    keep.hear(x, np.zeros(0), np.zeros(0, np.int32), 60_000)
    w, use = got["f10"]
    fades = w * np.exp(-60_000 / (order.RULE.tau_ms * (1 + order.RULE.hold * use)))
    assert np.allclose(x._get()[0], fades, rtol=1e-9, atol=1e-12)


def test_the_usual_kinds_are_those_of_over(monkeypatch):
    monkeypatch.setattr(over, "WAIT_S", 3)
    give.install()
    for kind in ("c0", "c10"):
        a, b = (x.lived(3, "LMR", TOP, PHYSICS, kind, 0)._get()[:2] for x in (give, over))
        assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])


def test_the_lines(monkeypatch):
    def answer(hold, relief, cost, pushed=(-0.1, -0.2, -0.01)):
        got = dict(hold=hold, relief=relief, cost=cost, pushed=pushed)
        monkeypatch.setattr(give.keep, "means", lambda rows, pairs, level: dict(got))
        return give.over_wirings([])["verdict"]["answer"]

    up, flat, wide = [0.2, 0.1, 0.3], [0.0, -0.04, 0.04], [-0.02, -0.08, 0.04]
    assert answer(up, up, flat) == "both"
    assert answer(up, up, wide) == "eased"
    assert answer(up, flat, flat) == answer(flat, up, flat) == "open"


def test_no_verdict_from_too_few_wirings(monkeypatch, tmp_path):
    main = Path(give.__file__).parents[1] / "results" / "exp4" / "main"
    dirs = [d for d in sorted(main.glob("topology*"))]
    usable = [d for d in dirs if json.loads((d / "summary.json").read_text())["usable"]]
    for d in usable[:-1]:
        (tmp_path / d.name).mkdir()
        shutil.copy(d / "summary.json", tmp_path / d.name)
    argv = ["give.py", "--out", str(tmp_path / "across"), "--across", str(tmp_path)]
    monkeypatch.setattr(sys, "argv", argv)
    give.main()
    got = json.loads((tmp_path / "across" / "summary.json").read_text())
    assert got == {"run": 63, "usable": 63}
