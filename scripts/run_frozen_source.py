"""Run the frozen-source contract tests against another checkout (for example an old commit).

The test list comes from this checkout's tests/conftest.py, so an old target that predates the
frozen_source marker is still checked by test name.
"""

from __future__ import annotations

import argparse
import ast
import subprocess
import sys
from pathlib import Path

HARNESS_ROOT = Path(__file__).resolve().parents[1]


def frozen_source_nodeids(conftest: Path) -> set[tuple[str, str]]:
    tree = ast.parse(conftest.read_text(encoding="utf-8"), filename=str(conftest))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "FROZEN_SOURCE_NODEIDS"
            for target in node.targets
        ):
            return set(ast.literal_eval(node.value))
    raise SystemExit(f"FROZEN_SOURCE_NODEIDS not found in {conftest}")


def old_layout_nodeids(listing: Path) -> set[tuple[str, str]]:
    """Tests pinned to the layout before docs moved to archive/docs/ (absent before that list)."""
    if not listing.is_file():
        return set()
    pairs = set()
    for line in listing.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            filename, test_name = line.split("::")
            pairs.add((filename, test_name))
    return pairs


def build_command(target: Path, nodeids: set[tuple[str, str]]) -> list[str]:
    files = sorted({name for name, _ in nodeids if (target / "tests" / name).is_file()})
    if not files:
        raise SystemExit("none of the frozen-source test files exist in the target")
    names = sorted({test for name, test in nodeids if name in files})
    return [
        sys.executable,
        "-m",
        "pytest",
        "-o",
        "addopts=-q -p no:cacheprovider --assert=plain",
        *(f"tests/{name}" for name in files),
        "-k",
        " or ".join(names),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "target",
        type=Path,
        help="checkout to verify (default: this one)",
        nargs="?",
        default=HARNESS_ROOT,
    )
    args = parser.parse_args(argv)
    target = args.target.resolve()
    tests = HARNESS_ROOT / "tests"
    nodeids = frozen_source_nodeids(tests / "conftest.py") | old_layout_nodeids(
        tests / "old_layout_nodeids.txt"
    )
    command = build_command(target, nodeids)
    print(" ".join(command), flush=True)
    return subprocess.run(command, cwd=target, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
