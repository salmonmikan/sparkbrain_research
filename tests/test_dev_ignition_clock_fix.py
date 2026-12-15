from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from sparkbrain import benchmark
from sparkbrain.worlds import SwitchWorld

ROOT = Path(__file__).resolve().parents[1]


def _load():
    path = ROOT / "scripts" / "dev_ignition_clock_fix.py"
    spec = importlib.util.spec_from_file_location("dev_ignition_clock_fix", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _primary(rows):
    return {
        (r["cell"]["padding_kind"], r["cell"]["padding_count"]): r["metrics"]
        for r in rows
        if (r["cell"]["strength"], r["cell"]["sources"], r["cell"]["stability"])
        == (0.6, 2, 4)
        and r["cell"]["bonus"] == 0
        and r["cell"]["gap"] == 0
    }


def test_current_clock_subclass_matches_runtime_on_switchworld() -> None:
    dev = _load()
    events = SwitchWorld.random_episode(seed=100, steps=30)
    expected = benchmark.run_sfa_episode(events)
    with dev._patched_brain_class(dev.clocked("evaluation")):
        assert benchmark.run_sfa_episode(events) == expected


def test_primary_166_cell_under_each_clock() -> None:
    dev = _load()
    protocol = dev.load_frozen_protocol()
    current = _primary(dev.defect_grid("evaluation", protocol))
    assert current[("hypothesis", 2)]["first_ignition_time"] == 0.01
    assert current[("hypothesis", 2)]["target_stability_at_end"] == 4

    evidence = _primary(dev.defect_grid("evidence", protocol))
    assert all(m["first_ignition_time"] is None for m in evidence.values())
    assert all(m["target_stability_at_end"] == 2 for m in evidence.values())

    timed = _primary(dev.defect_grid("time", protocol))
    assert all(m["first_ignition_time"] is None for m in timed.values())


def _load_f3():
    _load()
    path = ROOT / "scripts" / "dev_ignition_stability_f3.py"
    spec = importlib.util.spec_from_file_location("dev_ignition_stability_f3", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_f3b_blocks_propagation_and_inhibition_padding_in_primary_cell() -> None:
    f3 = _load_f3()
    protocol = f3.base.load_frozen_protocol()
    for name in ("F3b", "F3b+E"):
        for inhibition in (False, True):
            rows = _primary(f3.grid(f3.ARMS_F3B[name], protocol, inhibition=inhibition))
            assert all(m["first_ignition_time"] is None for m in rows.values())
    vulnerable = _primary(f3.grid(f3.ARMS["F3+I"], protocol, inhibition=True))
    assert vulnerable[("hypothesis", 2)]["first_ignition_time"] == 0.01
