from __future__ import annotations

import sys

import pytest

from scripts.run_tests import TIER_SELECTORS, build_command, parse_args


@pytest.mark.parametrize(
    ("tier", "expected_selector"),
    [
        (
            "fast",
            "not (slow or integration or scientific or reproduction or external or frozen_source)",
        ),
        ("engineering", "not (scientific or reproduction or external or frozen_source)"),
        ("scientific", "scientific and not reproduction"),
        ("frozen", "frozen_source"),
    ],
)
def test_non_release_tiers_have_the_documented_marker_selector(
    tier: str, expected_selector: str
) -> None:
    assert TIER_SELECTORS[tier] == expected_selector
    assert build_command(tier) == [sys.executable, "-m", "pytest", "-m", expected_selector]


def test_release_overrides_default_exclusions() -> None:
    assert build_command("release") == [
        sys.executable,
        "-m",
        "pytest",
        "-o",
        "addopts=-q -p no:cacheprovider --assert=plain",
    ]


def test_parser_accepts_a_tier_and_forwards_pytest_arguments() -> None:
    parsed = parse_args(["fast", "--maxfail=1"])
    assert parsed.tier == "fast"
    assert parsed.pytest_args == ["--maxfail=1"]


def test_frozen_source_runner_selects_listed_tests_by_name() -> None:
    from scripts.run_frozen_source import HARNESS_ROOT, build_command, frozen_source_nodeids

    nodeids = frozen_source_nodeids(HARNESS_ROOT / "tests" / "conftest.py")
    command = build_command(HARNESS_ROOT, nodeids)
    assert "tests/test_g0_v3_environment.py" in command
    assert "test_source_contract_is_unchanged_and_verifies" in command[-1]
    assert "addopts=-q -p no:cacheprovider --assert=plain" in command
