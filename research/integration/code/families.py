"""Two families of experiment code in one process, though both have a grow.py and a run.py.

``keep`` and what it builds on (replay-consolidation, spontaneous-recall, assembly-chain) are
imported the usual way. Then rule-reversal and surprise-birth, with the search path and the
names they share with the first family set aside for as long as the import takes. After this
module is imported ``import grow`` still means assembly-chain's; the other one is ``births``.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any

THEMES = Path(__file__).resolve().parents[2]


def _dirs(*themes: str) -> list[str]:
    return [str(THEMES / t / "code") for t in themes]


def _second(names: tuple[str, ...], dirs: list[str]) -> list[Any]:
    """Import ``names`` from ``dirs``; every name the first family holds goes back after."""
    own = {p.stem for d in dirs for p in Path(d).glob("*.py")}
    aside = {k: sys.modules.pop(k) for k in own if k in sys.modules}
    path, sys.path[:] = sys.path[:], [*dirs, *sys.path]
    try:
        return [importlib.import_module(n) for n in names]
    finally:
        sys.path[:] = path
        sys.modules.update(aside)


for _d in reversed(_dirs("replay-consolidation", "spontaneous-recall", "assembly-chain")):
    if _d not in sys.path:
        sys.path.insert(0, _d)

import keep  # noqa: E402

births, life, turn, hush = _second(
    ("grow", "life", "turn", "hush"), _dirs("rule-reversal", "surprise-birth")
)

__all__ = ["births", "hush", "keep", "life", "turn"]
