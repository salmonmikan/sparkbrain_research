"""Every script starts by itself: surprise-birth has files of the same names."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent


@pytest.mark.parametrize("x", [p.name for p in sorted(HERE.glob("exp*.py"))] + ["try12.py"])
def test_a_script_starts(x: str, tmp_path: Path) -> None:
    got = subprocess.run([sys.executable, str(HERE / x), "--help"], cwd=tmp_path,
                         capture_output=True, text=True)  # fmt: skip
    assert got.returncode == 0, got.stderr[-500:]
