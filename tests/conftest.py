"""Central test-tier classification; keep small runner correctness tests in the default suite."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from historical_source_fixture import materialize_historical_sources

SCIENTIFIC_MODULES = {
    "test_c15_revision.py",
    "test_c16_concepts.py",
    "test_c17_organs.py",
}

REPRODUCTION_MODULES = {
    "test_clean_room_release.py",
    "test_release.py",
    "test_release_archive_mode.py",
    "test_release_artifacts.py",
    "test_release_candidate.py",
    "test_review_bundle.py",
    "test_v03_private_review_bundle.py",
    "test_v03_release_artifacts.py",
    "test_v03_release_compatibility.py",
}

EXTERNAL_MODULES = {
    "test_c19_external_validation.py",
    "test_c19_readiness_bundle.py",
    "test_external_model_evaluation.py",
    "test_external_validation.py",
}

INTEGRATION_MODULES = {
    "test_brain_lab_api.py",
    "test_brain_lab_e2e.py",
    "test_brain_lab_service.py",
    "test_v031_brain_lab_api.py",
}

REPRODUCTION_NODEIDS = {
    (
        "test_c17_organ_runner.py",
        "test_reproduce_parent_orchestrates_two_attested_workers",
    ),
}


# Tests that compare the *current* src/sparkbrain bytes with an old frozen inventory
# (G0/M1 source contracts, pinned exploratory runtimes). They fail whenever src changes,
# even when nothing is wrong, so they are kept out of the default suite and run on demand:
#   python -m pytest -m frozen_source
# Found by adding a file to src/sparkbrain and by editing every src/sparkbrain file, then
# keeping the tests that failed only because of that change. See issue #209.
FROZEN_SOURCE_NODEIDS = {
    (
        "test_assembly_m1_g0_eligibility.py",
        "test_current_runtime_is_not_silently_accepted_as_historical_source",
    ),
    ("test_assembly_m1_interface_source_audit.py", "test_current_source_audit"),
    ("test_exploratory_event_clock.py", "test_deterministic_artifacts_and_no_clobber"),
    ("test_exploratory_event_clock.py", "test_implementation_failure_is_retained"),
    (
        "test_exploratory_event_clock.py",
        "test_partial_failure_binds_retained_rows_and_failing_cell",
    ),
    ("test_exploratory_event_clock.py", "test_runtime_source_pin_rejects_changes"),
    ("test_exploratory_workspace_contention.py", "test_artifact_reproduction_and_no_clobber"),
    ("test_exploratory_workspace_contention.py", "test_exact_frozen_grid_and_runtime"),
    (
        "test_g0_execution_objects.py",
        "test_complete_successor_class_set_has_no_caller_order_dependency",
    ),
    (
        "test_g0_execution_objects.py",
        "test_current_source_verifies_only_for_its_explicit_successor_object",
    ),
    (
        "test_g0_execution_objects.py",
        "test_successor_registry_contains_exact_inert_shapes_and_object_binding",
    ),
    ("test_g0_v3_environment.py", "test_source_contract_is_unchanged_and_verifies"),
    ("test_m1_path_source.py", "test_eligibility_call_plan_has_exact_separate_source_binding"),
    ("test_m1_path_source.py", "test_new_repaired_source_is_static_only_and_does_not_inherit_g0"),
    ("test_m1_path_source.py", "test_static_verification_import_guard"),
    ("test_v05_paired_coverage_runner.py", "test_source_check_rejects_model_imports"),
}


def _read_nodeid_list(path: Path) -> set[tuple[str, str]]:
    pairs = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            filename, test_name = line.split("::")
            pairs.add((filename, test_name))
    return pairs


# Tests pinned to the repository layout before old docs moved to archive/docs/. They read
# those docs at their old paths through hash-pinned scripts, so they are treated like the
# frozen-source contracts above. The list lives in tests/old_layout_nodeids.txt.
OLD_LAYOUT_NODEIDS = _read_nodeid_list(Path(__file__).with_name("old_layout_nodeids.txt"))

# Tests that need a process of their own, so they are left out of xdist workers and CI
# runs them afterwards on their own:
#   python -m pytest -m serial -p no:xdist
# - Two supervisor tests give a real subprocess and a real fsync only a 0.1 s wall
#   allowance (the terminal cost write). Under `pytest -n auto` other workers load the same
#   CPU and disk, so the allowance can run out and the test fails with "signal 14".
#   A slow CI disk alone can do the same, so roomy_cost_write below gives them 5 s.
# - test_no_runtime_import_or_authority_issued asserts that no G0 execution permit exists
#   in the process. Under xdist a permit issued by a test_g0_execution_support test that
#   ran earlier on the same worker can still be alive, so the assertion depends on which
#   tests the worker was given. Its file is hash-pinned, so it cannot be changed.
# - test_real_source_only_check_has_import_and_runtime_side_effect_tripwires lists every
#   path in the real repository before and after a subprocess and requires the two lists to
#   match. Other xdist workers create and remove files in the repository at the same time.
SERIAL_NODEIDS = {
    ("test_plasticity_retention_runner.py", "test_dummy_subprocess_capture_overflow_is_failure"),
    ("test_plasticity_retention_runner.py", "test_dummy_subprocess_wall_timeout_is_failure"),
    ("test_g0_v3_environment.py", "test_no_runtime_import_or_authority_issued"),
    (
        "test_g0_joint_launcher.py",
        "test_real_source_only_check_has_import_and_runtime_side_effect_tripwires",
    ),
}


def classify_filename(filename: str, test_name: str) -> tuple[str, ...]:
    """Return the marker names for one collected test without moving its module."""
    if (filename, test_name) in FROZEN_SOURCE_NODEIDS | OLD_LAYOUT_NODEIDS:
        return ("frozen_source",)
    if (filename, test_name) in REPRODUCTION_NODEIDS:
        return ("reproduction", "slow")
    if filename in SCIENTIFIC_MODULES:
        return ("scientific", "slow")
    if filename in REPRODUCTION_MODULES:
        return ("reproduction", "slow")
    if filename in EXTERNAL_MODULES:
        return ("external", "slow")
    if filename in INTEGRATION_MODULES:
        return ("integration",)
    return ()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Assign tiers from module responsibility without moving test files."""
    in_xdist_worker = bool(os.environ.get("PYTEST_XDIST_WORKER"))
    kept, deselected = [], []
    for item in items:
        filename = Path(str(item.fspath)).name
        test_name = getattr(item, "originalname", None) or item.name
        for marker in classify_filename(filename, test_name):
            item.add_marker(getattr(pytest.mark, marker))
        if (filename, test_name) in SERIAL_NODEIDS:
            item.add_marker(pytest.mark.serial)
            if in_xdist_worker:
                deselected.append(item)
                continue
        kept.append(item)
    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = kept


@pytest.fixture(autouse=True)
def roomy_cost_write(request: pytest.FixtureRequest) -> None:
    """The two supervisor tests check how a worker fails, not how fast the disk is. Their file
    is hash-pinned, so the 0.1 s for the terminal cost write is widened from here."""
    test = (request.path.name, getattr(request.node, "originalname", None) or request.node.name)
    if test in SERIAL_NODEIDS and test[0] == "test_plasticity_retention_runner.py":
        support = request.module.R.S
        real = support.deadline
        request.getfixturevalue("monkeypatch").setattr(
            support, "deadline", lambda cpu, wall: real(max(cpu, 5.0), max(wall, 5.0))
        )


@pytest.fixture
def historical_sources(tmp_path: Path) -> Path:
    """A fresh, hash-verified old runtime for historical source-guard tests only."""
    return materialize_historical_sources(tmp_path / "historical-source")
