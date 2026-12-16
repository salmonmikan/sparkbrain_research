"""Re-freeze the G0 v2/v3 and M1-path runtime source inventories after a src addition.

Maintenance tool, first used 2026-12-16 for #205 (src/sparkbrain/v05/revision.py).
It adds new runtime sources (additions only; existing src files must be unchanged) to
the complete runtime inventories and to the M1-path allocation-type inventory
(allocation_type_sources, import_enum_initializations, excluded_constructor_types,
computed exactly as scripts/verify_m1_path_source.py does), then propagates
every changed digest (file SHA-256 and G0 execution-object digests) through the
current frozen contracts that bind them (BINDING_DIRS/BINDING_FILES only), until a
fixed point. Historical records are never rewritten. Writes a mapping report as JSON.

Usage: python -B scripts/refreeze_runtime_inventory_20261216.py <base-commit> <report.json> [reason]
Run it from a checkout with LF line endings (git -c core.autocrlf=false), because
the frozen digests are of LF bytes. See docs/research/runtime_inventory_refreeze_20261216.md.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INVENTORIES = (
    "artifacts/research/assembly_m1_path_v1_20261002/three_observation_call_plan.json",
    "artifacts/research/assembly_m1_path_v1_20261002/source_contract.json",
    "artifacts/research/assembly_m1_g0_v2_20261002/source_contract.json",
)
SIZE_SITES = (("scripts/g0_execution_objects.py",
               re.compile(r'("runtime_sources_sha256", "src/sparkbrain", "\.py", )(\d+)\)')),)
# Only the current frozen contracts and their verifiers are rewritten. Historical
# records (older freezes, manifests, *.md, the published-baseline snapshot) are never
# touched even if they quote a superseded digest; such files are listed in the report.
BINDING_DIRS = (
    "artifacts/research/assembly_m1_g0_v2_20261002/",
    "artifacts/research/assembly_m1_g0_v3_20261003/",
    "artifacts/research/assembly_m1_path_v1_20261002/",
)
BINDING_FILES = {
    "scripts/g0_execution_objects.py",
    "scripts/verify_m1_path_source.py",
    "tests/test_g0_v3_environment.py",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def runtime_inventory() -> dict[str, str]:
    return {
        p.relative_to(ROOT).as_posix(): sha(p.read_bytes())
        for p in sorted((ROOT / "src/sparkbrain").rglob("*.py"))
    }


def allocation_inventory(runtime: dict[str, str]) -> tuple[dict, dict, list]:
    """Mirror of the allocation-type loop in scripts/verify_m1_path_source.py."""
    sys.path.insert(0, str(ROOT))
    from scripts.verify_g0_joint_source_contract import class_spec

    allocations, enums, excluded = {}, {}, []
    for name, digest in runtime.items():
        module = name.removeprefix("src/").removesuffix(".py").replace("/", ".")
        module = module.removesuffix(".__init__")
        for node in ast.parse((ROOT / name).read_bytes()).body:
            if not isinstance(node, ast.ClassDef):
                continue
            type_name = module + ":" + node.name
            allocations[type_name] = {"path": name, "sha256": digest, "witness": class_spec(node)}
            is_enum = (len(node.bases) == 1 and isinstance(node.bases[0], ast.Name)
                       and node.bases[0].id == "StrEnum")
            if is_enum:
                enums[type_name] = sum(len(m.targets) for m in node.body
                                       if isinstance(m, ast.Assign))
            if node.bases and not is_enum and not any(
                isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name == "__init__"
                for m in node.body
            ):
                excluded.append(type_name)
    return allocations, enums, sorted(excluded)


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
    reason = sys.argv[3] if len(sys.argv) > 3 else "src addition"
    all_tracked = git("ls-files").decode().splitlines()
    tracked = [
        p for p in all_tracked
        if (p in BINDING_FILES or p.startswith(BINDING_DIRS)) and not p.endswith(".md")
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
        if "allocation_type_sources" in data:
            allocations, enums, excluded = allocation_inventory(inventory)
            for key, new in (("allocation_type_sources", allocations),
                             ("import_enum_initializations", enums)):
                assert all(new.get(k) == v for k, v in data[key].items()), (rel, key)
                print("allocation", rel, key, "added", sorted(set(new) - set(data[key])))
                data[key] = new
            assert set(data["excluded_constructor_types"]) <= set(excluded), rel
            data["excluded_constructor_types"] = excluded
        text = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        path.write_bytes(text.encode())
        changed.add(rel)
        print("inventory", rel, "added", added)
    for rel, pattern in SIZE_SITES:
        path = ROOT / rel
        text = path.read_text(encoding="utf-8")
        replaced, count = pattern.subn(lambda m: f"{m.group(1)}{len(inventory)})", text)
        assert count == 1, rel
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
    untouched = []
    for rel in all_tracked:
        if rel in tracked:
            continue
        try:
            text = (ROOT / rel).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
        if any(digest in text for digest in stale):
            untouched.append(rel)
    mapping = {
        key: {"old": values[0], "new": values[-1]}
        for key, values in sorted(history.items())
        if values[0] != values[-1]
    }
    report = {
        "base_commit": base,
        "reason": reason,
        "runtime_source_count": len(inventory),
        "digest_mapping_old_to_new": mapping,
        "changed_files": sorted(changed),
        "not_rewritten_files_quoting_old_digests": untouched,
    }
    report_text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    report_path.write_text(report_text, encoding="utf-8", newline="\n")
    print(json.dumps({"changed": sorted(changed), "mappings": len(mapping)}, indent=1))


if __name__ == "__main__":
    main()
