"""Central test-tier classification; keep small runner correctness tests in the default suite."""

from __future__ import annotations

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


def classify_filename(filename: str, test_name: str) -> tuple[str, ...]:
    """Return the marker names for one collected test without moving its module."""
    if (filename, test_name) in FROZEN_SOURCE_NODEIDS:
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


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Assign tiers from module responsibility without moving test files."""
    for item in items:
        filename = Path(str(item.fspath)).name
        test_name = getattr(item, "originalname", None) or item.name
        for marker in classify_filename(filename, test_name):
            item.add_marker(getattr(pytest.mark, marker))


@pytest.fixture
def historical_sources(tmp_path: Path) -> Path:
    """A fresh, hash-verified old runtime for historical source-guard tests only."""
    return materialize_historical_sources(tmp_path / "historical-source")
