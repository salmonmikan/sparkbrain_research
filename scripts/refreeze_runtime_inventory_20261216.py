"""Re-freeze the G0 v2/v3 and M1-path runtime source inventories after a src addition.

One-off maintenance tool (2026-12-16, for #205: src/sparkbrain/v05/revision.py).
It adds the new runtime source to the complete runtime inventories, then propagates
every changed digest (file SHA-256 and G0 execution-object digests) through the
tracked files that bind them, until a fixed point. Historical prose (*.md) and the
published-baseline snapshot are not rewritten. Writes a mapping report as JSON.

Usage: python -B scripts/refreeze_runtime_inventory_20261216.py <base-commit> <report.json>
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INVENTORIES = (
    "artifacts/research/assembly_m1_path_v1_20261002/three_observation_call_plan.json",
    "artifacts/research/assembly_m1_path_v1_20261002/source_contract.json",
    "artifacts/research/assembly_m1_g0_v2_20261002/source_contract.json",
)
SIZE_SITES = (("scripts/g0_execution_objects.py", '"src/sparkbrain", ".py", 157)'),)
EXCLUDED_SUFFIXES = (".md",)
EXCLUDED = {"scripts/g0_prelaunch/published_baseline_inventory.json"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def runtime_inventory() -> dict[str, str]:
    return {
        p.relative_to(ROOT).as_posix(): sha(p.read_bytes())
        for p in sorted((ROOT / "src/sparkbrain").rglob("*.py"))
    }


def object_digests() -> dict[str, str]:
    code = (
        "import json, scripts.g0_execution_objects as g;"
        "print(json.dumps({n: g.object_digest(getattr(g, n)) for n in ('G0_V2', 'G0_V3')}))"
    )
    out = subprocess.run(
        [sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True, check=True,
        env={**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), str(ROOT)])},
    ).stdout
    return json.loads(out)


def main() -> None:
    base, report_path = sys.argv[1], Path(sys.argv[2])
    tracked = [
        p for p in git("ls-files").decode().splitlines()
        if not p.endswith(EXCLUDED_SUFFIXES)
        and p not in EXCLUDED
        and p.startswith(("artifacts/", "scripts/", "tests/"))
    ]
    old_objects = object_digests()
    inventory = runtime_inventory()
    changed: set[str] = set()
    for rel in INVENTORIES:
        path = ROOT / rel
        data = json.loads(path.read_bytes())
        added = sorted(set(inventory) - set(data["runtime_sources_sha256"]))
        assert all(inventory[k] == v for k, v in data["runtime_sources_sha256"].items()), rel
        data["runtime_sources_sha256"] = inventory
        text = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        path.write_bytes(text.encode())
        changed.add(rel)
        print("inventory", rel, "added", added)
    for rel, needle in SIZE_SITES:
        path = ROOT / rel
        text = path.read_text(encoding="utf-8")
        assert text.count(needle) == 1, rel
        replaced = text.replace(needle, needle.replace("157", str(len(inventory))))
        path.write_text(replaced, encoding="utf-8", newline="\n")
        changed.add(rel)
    latest: dict[str, str] = {}
    stale: dict[str, str] = {}  # superseded digest -> key in latest
    history: dict[str, list[str]] = {}

    def note(key: str, base_digest: str, current: str) -> None:
        latest.setdefault(key, base_digest)
        history.setdefault(key, [base_digest])
        if current != latest[key]:
            stale[latest[key]] = key
            stale[base_digest] = key
            latest[key] = current
            history[key].append(current)

    while True:
        for rel in sorted(changed):
            note(rel, sha(git("show", f"{base}:{rel}")), sha((ROOT / rel).read_bytes()))
        current_objects = object_digests()
        for name, old in old_objects.items():
            note(f"execution object {name}", old, current_objects[name])
        grew = False
        for rel in tracked:
            path = ROOT / rel
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, FileNotFoundError):
                continue
            updated = text
            for digest, key in stale.items():
                updated = updated.replace(digest, latest[key])
            if updated != text:
                path.write_text(updated, encoding="utf-8", newline="\n")
                grew = True
                changed.add(rel)
        if not grew:
            break
    mapping = {
        key: {"old": values[0], "new": values[-1]}
        for key, values in sorted(history.items())
        if values[0] != values[-1]
    }
    report = {
        "base_commit": base,
        "reason": "#205 adds src/sparkbrain/v05/revision.py (opt-in Assembly revision)",
        "runtime_source_count": len(inventory),
        "digest_mapping_old_to_new": mapping,
        "changed_files": sorted(changed),
    }
    report_text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    report_path.write_text(report_text, encoding="utf-8", newline="\n")
    print(json.dumps({"changed": sorted(changed), "mappings": len(mapping)}, indent=1))


if __name__ == "__main__":
    main()
