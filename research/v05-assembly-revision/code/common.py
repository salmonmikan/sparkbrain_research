# ruff: noqa: E501  (copied lines kept byte-for-byte)
"""Helpers shared by the A/B/C stream runner (copied, not imported, from #203's branch).

Source: ``scripts/run_v05_aba_shared_prefix_wd_dev.py`` at f75657f2 (PR #203, draft).
Only the pieces the A/B/C streams use are kept, unchanged, except ``load_predecessor``:
the original read the predecessor with ``git show <commit>:<path>``, which needs full
history. Here it reads the same file from the working tree and checks the same SHA-256,
so the bytes that run are identical.
"""

from __future__ import annotations

import hashlib
import json
import sys
import types
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

PRED_PATH = "scripts/temporal_reuse_loop_probe.py"
PRED_SHA256 = "28ea3207cc5b9a2cce2219df7754a22cd8f05c83915eb4962630450dc0e220ae"


def ok(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical(value) + "\n", encoding="utf-8")


def load_predecessor() -> Any:
    source = (ROOT / PRED_PATH).read_bytes()
    ok(hashlib.sha256(source).hexdigest() == PRED_SHA256, "predecessor bytes differ")
    try:
        import resource  # noqa: F401
    except ImportError:  # Windows: the predecessor imports it but our path never calls it.
        sys.modules["resource"] = types.ModuleType("resource")
    module = types.ModuleType("frozen_temporal_reuse_predecessor")
    module.__file__ = str(ROOT / PRED_PATH)
    sys.modules[module.__name__] = module
    exec(compile(source, str(ROOT / PRED_PATH), "exec"), module.__dict__)
    return module


P = load_predecessor()


def build_s_model(topology: int) -> Any:
    model = P.Model("S")
    if topology != 41:
        model.brain = P.IntegratedV05Brain(
            P.V05BrainConfig(
                topology_seed=topology,
                enable_action=False,
                enable_weight_learning=True,
                enable_delay_learning=True,
            ),
            assembly_config=P.AssemblyConfig(max_candidates=32),
        )
    ok(model.brain.config.topology_seed == topology, "topology not applied")
    return model


def associations(brain: Any) -> dict[str, list[str]]:
    sets: dict[str, list[str]] = {"A": [], "B": [], "neither": []}
    mature = brain.assemblies.config.mature_episodes
    for aid, cand in sorted(brain.assemblies.candidates.items()):
        table = brain.predictor.counts.get(aid, {})
        n0, n1 = table.get("0", 0), table.get("1", 0)
        if cand.episode_count >= mature and n0 > n1:
            sets["A"].append(aid)
        elif cand.episode_count >= mature and n1 > n0:
            sets["B"].append(aid)
        else:
            sets["neither"].append(aid)
    return sets


def firing(brain: Any, raw: dict[str, Any], start_ms: float) -> dict[str, Any]:
    receptors = set(brain.base.field.receptor_ids)
    first: dict[int, float] = {}
    count: dict[int, int] = {}
    for row in raw["v04_result"]["spikes"]:
        uid = row["unit_id"]
        if uid in receptors:
            continue
        first.setdefault(uid, row["time_ms"] - start_ms)
        count[uid] = count.get(uid, 0) + 1
    return {"first": {str(k): v for k, v in sorted(first.items())}, "count": {str(k): v for k, v in sorted(count.items())}}


def selection_class(aid: str | None, mature: bool, frozen: dict[str, list[str]]) -> str:
    if aid is None:
        return "none"
    if not mature:
        return "immature"
    for key in ("A", "B"):
        if aid in frozen[key]:
            return key
    return "other" if aid not in frozen["neither"] else "neither"


def stable_from(rows: list[dict[str, Any]]) -> int | None:
    if not rows or rows[-1]["native"] != rows[-1]["outcome"]:
        return None
    i = len(rows)
    while i > 0 and rows[i - 1]["native"] == rows[i - 1]["outcome"]:
        i -= 1
    return i


