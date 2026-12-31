"""The small tries after experiment 16: each differs from it only in what its name says."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import amount  # noqa: F401  (first: it puts the shared field code on the path)
import closing
import fast
import order
import relay
import try17


@pytest.fixture(autouse=True)
def _library():
    before = fast._lib
    yield
    fast._lib = before


def test_base_try_is_experiment_16():
    a = try17.life((625, "fwd", "as in experiment 16"))
    here = try17.WIRINGS / "topology625"
    path = try17.json.loads((here / "summary.json").read_text())["place_assembly"]
    with try17.np.load(here / "raw.npz") as z:
        at, owner = dict(zip(try17.far.NAMES, z["at"].tolist(), strict=True)), z["owner"]
    fast._lib.nerves = fast._lib.causes = fast._lib.lacks = False
    b = closing.life((try17.SEED, ("fwd", "two"), 625, owner, try17.READ, at, path))
    assert a["new"] == b[2] and a["into"] == [round(float(x), 4) for x in b[3]]
    assert try17.np.mean(a["fired"]) == pytest.approx(b[4], abs=1e-3)


def test_leaves_the_other_modules_as_they_were():
    before = (closing.Gate.use, closing.fired, order.respond, order.EVERY_MS, relay.GAP_MS)
    a = try17.life((625, "fwd", "places 25 ms apart"))
    assert len(a["fired"]) == 20 and 0 <= a["length"] <= 6
    assert before == (closing.Gate.use, closing.fired, order.respond, order.EVERY_MS, relay.GAP_MS)


def test_spared_receptor_links_keep_the_cells_firing():
    names = ("as in experiment 16", "receptor links never give way")
    plain, spared = (try17.life((625, "fwd", x)) for x in names)
    assert sum(spared["fired"][-5:]) > sum(plain["fired"][-5:]) + 1
