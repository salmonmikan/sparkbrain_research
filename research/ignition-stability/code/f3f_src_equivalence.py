"""Check that src's ``stability_clock="evidence_gated"`` reproduces the development F3f.

The development F3f (``dev_ignition_f3d.F3fMixin`` on top of ``evidence_competition``) and the
src mode are run side by side on every path used for claims C001-C012:

- #212 probes (all cells, base + 4 probes), #210 probes (all cells, base + 4 probes)
- the #166 grid and SwitchWorld seeds 4000-4079
- SwitchWorld seeds 6000-6399 (R1) and the evaluator's 6 worlds, seeds 6000-6099 (R2)

Each row (beliefs/ignitions, or per-episode metrics and predictions) is compared exactly.
The headline metric is the number of rows that differ; 0 means the two are the same.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import dev_ignition_f3d as f3d  # noqa: E402
import f3f_src_readiness as rd  # noqa: E402

from sparkbrain.engine import STABILITY_CLOCK_EVIDENCE_GATED, SparkBrain  # noqa: E402

ROOT = f3d.ROOT
DEV, SRC = "F3f_dev", "F3f_src"


def _src_engine(base: type, name: str) -> type:
    """``base`` forced to the src mode, whatever clock the caller asks for."""

    def __init__(self, config=None, **kwargs: Any) -> None:  # type: ignore[no-untyped-def]
        kwargs["stability_clock"] = STABILITY_CLOCK_EVIDENCE_GATED
        base.__init__(self, config, **kwargs)

    return type(name, (base,), {"__init__": __init__})


def _patched_engine(mixin: type | None, base: type, name: str) -> type:
    if mixin is None:
        return _src_engine(base, name)
    return _ORIGINAL_ENGINE(mixin, base, name)


_ORIGINAL_ENGINE = f3d._engine


def run_dev_paths() -> list[dict[str, Any]]:
    saved = (f3d.MIXINS, f3d._engine)
    f3d.MIXINS = {DEV: f3d.F3fMixin, SRC: None}
    f3d._engine = _patched_engine
    f3d.RAW.clear()
    try:
        f3d.run_212()
        f3d.run_210()
        f3d.run_legacy()
    finally:
        f3d.MIXINS, f3d._engine = saved
    return [r for r in f3d.RAW if r["candidate"] in (DEV, SRC)]


def run_readiness_paths() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for name, cls in {
        DEV: f3d._engine(f3d.F3fMixin, SparkBrain, DEV),
        SRC: _src_engine(SparkBrain, SRC),
    }.items():
        rows += rd.run_switch(name, cls)
        rows += rd.run_worlds(name, cls)
    return rows


def compare(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def key(r: dict[str, Any]) -> str:
        return json.dumps({k: v for k, v in r.items() if k != "candidate"}, sort_keys=True)

    by_path: dict[str, dict[str, list[str]]] = {}
    for r in rows:
        by_path.setdefault(r["path"], {DEV: [], SRC: []})[r["candidate"]].append(key(r))
    out: dict[str, Any] = {}
    for path, c in sorted(by_path.items()):
        out[path] = {
            "rows": len(c[DEV]),
            "src_rows": len(c[SRC]),
            "mismatched": sum(a != b for a, b in zip(c[DEV], c[SRC], strict=True)),
        }
    out["total_rows"] = sum(v["rows"] for v in out.values())
    out["total_mismatched"] = sum(v["mismatched"] for k, v in out.items() if k != "total_rows")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    out = args.out if args.out.is_absolute() else ROOT / args.out
    out.mkdir(parents=True, exist_ok=True)
    rows = run_dev_paths() + run_readiness_paths()
    data = b"".join(
        (json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n").encode() for r in rows
    )
    with gzip.GzipFile(out / "raw_rows.jsonl.gz", "wb", mtime=0) as fh:
        fh.write(data)
    s = compare(rows)
    s["status"] = "EXPLORATORY / NON_EVIDENTIARY"
    (out / "summary.json").write_text(
        json.dumps(s, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    commit = subprocess.run(
        ["git", "rev-parse", "--short=8", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    rel = out.relative_to(ROOT).as_posix() if out.is_relative_to(ROOT) else str(out)
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "ignition-stability",
        "agent": "claude-duet",
        "command": "python research/ignition-stability/code/f3f_src_equivalence.py --out {out}",
        "commit": commit,
        "seeds": sorted({int(r["seed"]) for r in rows if isinstance(r.get("seed"), int)}),
        "config": {
            "candidates": [DEV, SRC],
            "paths": sorted(k for k in s if k not in ("total_rows", "total_mismatched", "status")),
            "raw_sha256_uncompressed": hashlib.sha256(data).hexdigest(),
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "metrics": {
            "f3f_src_vs_dev_mismatched_rows": float(s["total_mismatched"]),
            "f3f_src_vs_dev_compared_rows": float(s["total_rows"]),
        },
        "raw": [f"{rel}/raw_rows.jsonl.gz"],
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    (out / "result.json").write_text(
        json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(s, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
