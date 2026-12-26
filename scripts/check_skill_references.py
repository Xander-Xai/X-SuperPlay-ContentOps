#!/usr/bin/env python3
"""Check that installed content skills reference code this branch actually has.

Three failures, and each one means the same thing in a different way:

  UNDOCUMENTED_REFERENCE  A SKILL.md names a repository path that does not
                           exist here and that is not recorded in
                           runtime/content-skill-status.json. The skill
                           describes a capability nobody can find.
  RECORD_STALE            A recorded reference now exists on this branch. The
                           layer was merged and the record was not updated, so
                           the record is lying about the present.
  STATE_MISMATCH          A skill marked MERGED or DECLARED still references
                           code that is missing. It cannot be what it claims.

One warning:

  REFERENCE_REMOVED       A recorded reference is no longer named by the skill.
                           The record should be pruned, but a stale line is not
                           a false capability.

The skill store is host-local and absent on CI. When it is missing, the scan is
skipped and only the record-versus-branch checks still run.

Usage:
  python scripts/check_skill_references.py
  python scripts/check_skill_references.py --json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS_FILE = ROOT / "runtime" / "content-skill-status.json"

# Repository-root directories a skill may legitimately point at. Anything else
# (01_research/, 04_video/, production/…) belongs to a content package layout
# or a retired workspace, not to this repository.
REPO_ROOTS = ("src", "scripts", "tests", "runtime", "config", "docs", "projects", "templates")

# The whole path must be the capture group: capturing only the root would make
# findall() return "scripts" for every reference, and `(ROOT / "scripts").exists()`
# is always true, so every reference would be silently skipped.
PATH_RE = re.compile(
    r"(?<![\w.-])"
    r"((?:" + "|".join(REPO_ROOTS) + r")[/\\][A-Za-z0-9_.-]+(?:[/\\][A-Za-z0-9_.-]+)*)"
)

MERGED_STATES = ("MERGED", "DECLARED")

#: Worktree-local store, resolved before the host-wide shared store. It is
#: read-only here: this check never copies into or writes out of any store.
LOCAL_STORE_REL = Path(".agents") / "skills"


def _shared_store_path(home: Path | None = None) -> Path:
    return (home if home is not None else Path.home()) / ".agents" / "skills"


def store_roots(home: Path | None = None) -> list[dict[str, object]]:
    """Ordered read-only skill stores: env override, worktree-local, shared host.

    An explicit CONTENTOPS_SKILL_STORE is exclusive, matching the historical
    override contract. Otherwise a project/worktree-local store takes priority
    over the operator's shared ~/.agents/skills store, which is never modified.
    """
    env = os.environ.get("CONTENTOPS_SKILL_STORE", "").strip()
    if env:
        candidate = Path(env).expanduser()
        return [{"source": "env", "path": candidate}] if candidate.is_dir() else []
    roots: list[dict[str, object]] = []
    local = ROOT / LOCAL_STORE_REL
    if local.is_dir():
        roots.append({"source": "local", "path": local})
    shared = _shared_store_path(home)
    if shared.is_dir():
        roots.append({"source": "shared", "path": shared})
    return roots


def store_root(home: Path | None = None) -> Path | None:
    """Locate the highest-priority skill store, or None when none is installed."""
    roots = store_roots(home)
    return Path(roots[0]["path"]) if roots else None


def host_scan_state(roots: list[dict[str, object]]) -> dict[str, str]:
    if roots:
        return {"status": "RUN"}
    return {"status": "SKIPPED", "reason": "store_absent"}


def _stores_for_check(roots: list[dict[str, object]]) -> tuple[Path | None, Path | None, str]:
    """Split resolved roots into (store, local_store, store_source) for check()."""
    store: Path | None = None
    local_store: Path | None = None
    store_source = "shared"
    for root in roots:
        source = str(root["source"])
        path = Path(root["path"])
        if source == "local":
            local_store = path
        elif store is None:
            store = path
            store_source = source
    return store, local_store, store_source


def _ordered_stores(
    store: Path | None,
    local_store: Path | None,
    store_source: str = "shared",
) -> list[tuple[str, Path]]:
    ordered: list[tuple[str, Path]] = []
    if local_store is not None and Path(local_store).is_dir():
        ordered.append(("local", Path(local_store)))
    if store is not None and Path(store).is_dir():
        ordered.append((store_source, Path(store)))
    return ordered


def referenced_paths(text: str) -> set[str]:
    """Repository-relative paths a skill document names.

    Trailing sentence punctuation is stripped: "…/sources.py," and
    "…/sources.py." both name the same file, and a trailing dot would otherwise
    be read as part of the filename and reported as missing.
    """
    found = set()
    for match in PATH_RE.findall(text):
        path = match.replace("\\", "/").rstrip("./")
        if path.count("/") >= 1 and path.split("/", 1)[1]:
            found.add(path)
    return found


def load_status() -> dict:
    if not STATUS_FILE.exists():
        raise SystemExit(f"missing status file: {STATUS_FILE.relative_to(ROOT)}")
    return json.loads(STATUS_FILE.read_text(encoding="utf-8"))


def check(
    status: dict,
    store: Path | None,
    *,
    local_store: Path | None = None,
    store_source: str = "shared",
) -> tuple[list[dict], list[dict]]:
    failures: list[dict] = []
    warnings: list[dict] = []
    ordered = _ordered_stores(store, local_store, store_source)

    for skill in status.get("skills", []):
        skill_id = skill.get("id", "<unknown>")
        recorded = {
            ref["path"]: ref
            for ref in skill.get("references", [])
        }
        state = skill.get("state", "UNMERGED")

        # 1. The record must still describe this checkout.
        for path, ref in sorted(recorded.items()):
            exists = (ROOT / path).exists()
            if exists:
                failures.append({
                    "code": "RECORD_STALE",
                    "skill": skill_id,
                    "path": path,
                    "detail": (
                        f"{path} now exists on this branch. The layer carried by "
                        f"{ref.get('carried_by') or 'an unknown branch'} has landed, so this "
                        f"record is stale. Update runtime/content-skill-status.json and, if the "
                        f"skill is ready, declare it in runtime/skill-registry.json."
                    ),
                })
            elif state in MERGED_STATES:
                failures.append({
                    "code": "STATE_MISMATCH",
                    "skill": skill_id,
                    "path": path,
                    "detail": (
                        f"skill is marked {state} but {path} is missing from this branch."
                    ),
                })

        if not ordered:
            continue

        skill_file: Path | None = None
        store_source = ""
        for source, root in ordered:
            candidate = root / skill.get("file", f"{skill_id}/SKILL.md")
            if candidate.is_file():
                skill_file = candidate
                store_source = source
                break
        if skill_file is None:
            warnings.append({
                "code": "SKILL_NOT_INSTALLED",
                "skill": skill_id,
                "path": skill.get("file", ""),
                "detail": (
                    f"{skill.get('file', '')} is not present in any resolved store "
                    f"({', '.join(source for source, _ in ordered)})."
                ),
            })
            continue

        text = skill_file.read_text(encoding="utf-8", errors="ignore")
        named = referenced_paths(text)

        # 2. Every absent path a skill names must be recorded.
        for path in sorted(named):
            if (ROOT / path).exists():
                continue
            if path in recorded:
                continue
            failures.append({
                "code": "UNDOCUMENTED_REFERENCE",
                "skill": skill_id,
                "path": path,
                "detail": (
                    f"{skill_file.name} ({store_source} store) names {path}, which does not "
                    f"exist on this branch and is not recorded in "
                    f"runtime/content-skill-status.json."
                ),
            })

        # 3. A recorded reference the skill no longer names should be pruned.
        for path in sorted(recorded):
            if path not in named:
                warnings.append({
                    "code": "REFERENCE_REMOVED",
                    "skill": skill_id,
                    "path": path,
                    "detail": f"{path} is recorded but the skill no longer names it.",
                })

    return failures, warnings


def build_record(status: dict, roots: list[dict[str, object]] | None = None) -> dict:
    resolved = store_roots() if roots is None else roots
    store, local_store, store_source = _stores_for_check(resolved)
    failures, warnings = check(
        status, store, local_store=local_store, store_source=store_source)
    host_scan = host_scan_state(resolved)
    primary = resolved[0] if resolved else None
    return {
        "schema": "contentops.skill-reference-check/v1",
        "store": str(primary["path"]) if primary else None,
        "store_source": str(primary["source"]) if primary else None,
        "stores": [
            {"source": str(root["source"]), "path": str(root["path"])}
            for root in resolved
        ],
        "store_present": bool(resolved),
        "local_store_present": any(root["source"] == "local" for root in resolved),
        "host_scan": host_scan,
        "skills_checked": len(status.get("skills", [])),
        "failures": failures,
        "warnings": warnings,
        "ok": not failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Skill reference integrity check")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args()

    status = load_status()
    record = build_record(status)
    failures = record["failures"]
    warnings = record["warnings"]

    if args.json:
        print(json.dumps(record, ensure_ascii=False, indent=2))
        return 0 if not failures else 1

    primary = record["store"]
    if primary:
        shown = primary
        if len(record["stores"]) > 1:
            shown = " > ".join(f"{root['source']}:{root['path']}" for root in record["stores"])
        print(f"skill store: {shown}")
    else:
        print("[SKIP] host skill store scan: store not present "
              "(repo record checks executed; host scan not counted as a pass)")
    print(f"skills checked: {record['skills_checked']}")
    for warning in warnings:
        print(f"  [WARN] {warning['code']} {warning['skill']}: {warning['detail']}")
    for failure in failures:
        print(f"  [FAIL] {failure['code']} {failure['skill']}: {failure['detail']}")
    if failures:
        print(f"\n{len(failures)} skill reference failure(s)")
        return 1
    if record["host_scan"]["status"] == "SKIPPED":
        print("\nRepository-recorded skill references match this branch "
              "(host store scan skipped).")
        return 0
    print("\nAll skill references match the recorded status.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
