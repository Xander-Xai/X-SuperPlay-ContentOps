#!/usr/bin/env python3
"""Offline native graphic package export for existing non-X editorial targets."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.graphic.package import check_source_snapshots
from contentops.platforms import graphic_specs, multichannel as mc
from contentops.workflow import shared_copy

ENTRY_SCHEMA = "contentops.shared-graphic-offline/v1"
BATCH_SCHEMA = "contentops.shared-graphic-batch/v1"
REVIEW_STATUS = "AWAITING_PLATFORM_REVIEW"
REF_PREFIX = "project://"
SUPPORTED = {"wechat_article", "zhihu", "csdn", "juejin", "toutiao", "weibo"}


def verify_images(root, project, package):
    # Check the existing image rights receipt and bytes again before export.
    from contentops.media.rights_gate import validate_request_rights
    for item in package.get("images") or []:
        path = item["path"]
        image = shared_copy.inside(root, path[len("repo://"):]) if path.startswith("repo://") else shared_copy.inside(project, path)
        import hashlib
        if not image.is_file() or hashlib.sha256(image.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError("graphic asset drift")
        current_rights = validate_request_rights({"rights": item["rights"]}, project)
        if current_rights != item["rights"]:
            raise ValueError("graphic asset rights receipt changed")


def _references(key, platform):
    if not re.fullmatch(r"[0-9a-f]{24}", key) or platform not in SUPPORTED:
        raise ValueError("invalid offline batch or platform")
    base = f"receipts/shared-graphic/{key}/{platform}"
    return f"{base}.json", f"{base}-draft.json"


def _verified_entry(project, key, platform):
    receipt_path, draft_path = _references(key, platform)
    entry = shared_copy.document(shared_copy.inside(project, receipt_path))
    receipt = entry.get("receipt")
    if (
        entry.get("schema") != ENTRY_SCHEMA or entry.get("platform") != platform
        or entry.get("status") != REVIEW_STATUS or entry.get("external_action") != "none"
        or entry.get("publish_authorized") is not False or entry.get("production_ready") is not False
        or not isinstance(receipt, dict)
        or receipt.get("draft_ref") != REF_PREFIX + draft_path
        or not isinstance(entry.get("draft"), dict)
    ):
        raise ValueError(f"offline draft not available for review: {platform}")
    package = shared_copy.read(shared_copy.inside(project, "receipts/graphic-package.json"))
    if shared_copy.digest(package) != entry.get("source_package_sha256"):
        raise ValueError(f"offline draft source package changed: {platform}")
    payload = shared_copy.read(shared_copy.inside(project, draft_path))
    digest = shared_copy.digest(payload)
    if not payload or digest != receipt.get("draft_file_sha256") or payload != shared_copy.json_bytes(entry["draft"]):
        raise ValueError(f"offline draft file changed: {platform}")
    return entry


def _platform_result(entry, key):
    platform = entry["platform"]
    receipt = entry["receipt"]
    receipt_path, _ = _references(key, platform)
    return {
        "platform": platform, "status": entry["status"],
        "native_format": receipt.get("native_format") or graphic_specs.spec(platform)["native_format"],
        "receipt_ref": REF_PREFIX + receipt_path,
        "draft_ref": receipt["draft_ref"], "draft_file_sha256": receipt["draft_file_sha256"],
    }


def verify(root, project, key, platforms):
    shared_copy.project_ref(root, project)
    if not platforms or len(set(platforms)) != len(platforms):
        raise ValueError("select distinct configured platforms")
    return {"schema": BATCH_SCHEMA, "batch": key,
            "platforms": [_platform_result(_verified_entry(project, key, p), key) for p in platforms],
            "external_action": "none", "publish_authorized": False}


def build(root, project, platforms):
    root, project = Path(root).resolve(), Path(project).resolve()
    shared_copy.project_ref(root, project)
    if not platforms or len(set(platforms)) != len(platforms):
        raise ValueError("select distinct configured platforms")
    allowed = SUPPORTED.intersection(graphic_specs.platform_ids())
    if set(platforms) - allowed:
        raise ValueError("only existing non-X editorial targets; no Xiaohongshu image")
    package_file = shared_copy.inside(project, "receipts/graphic-package.json")
    package = shared_copy.document(package_file)
    lineage = shared_copy.verify_package(root, project, package)
    package["_package_root"] = str(project)
    check_source_snapshots(project, root)
    verify_images(root, project, package)
    outputs = []
    for pid in platforms:
        adapter = mc.MultiChannelAdapter(pid, expected_bundle_sha256=package["bundle_sha256"], repo_root=root)
        draft = adapter.pack(package, {"account_slug": package["account"]})
        validation = adapter.validate(draft)
        receipt = adapter.prepare_handoff(draft)
        # This is a local review artifact, not the common adapter's planned handoff.
        receipt.pop("draft_ref")
        receipt["publication_state"] = "NOT_PUBLISHED"
        receipt["rights_note"] = "offline review only; no platform delivery"
        # A condensed hard-limit draft is not a safe projection. Preserve the
        # blocker but do not write the lossy text as a copyable artifact.
        hard = any(str(b).startswith(("BODY_OVER_HARD", "BODY_REWRITTEN", "TITLE_OVER_HARD")) for b in draft.blockers)
        preview = None if hard or not validation.ok else draft.body
        entry = {"schema": ENTRY_SCHEMA, "platform": pid,
                 "shared_copy_id": lineage["shared_copy_id"], "copy_sha256": lineage["copy_sha256"],
                 "claim_lineage": lineage["claim_lineage"], "source_package_sha256": shared_copy.digest(package_file.read_bytes()),
                 "draft": draft.as_dict() if preview is not None else None,
                 "validation": validation.as_dict(), "receipt": receipt,
                 "status": REVIEW_STATUS if preview is not None else "BLOCKED",
                 "publish_authorized": False, "production_ready": False, "external_action": "none"}
        outputs.append(entry)
    # Use semantic projections before adding transport references so the batch
    # path does not hash itself. The version tag avoids reusing legacy folders.
    key = shared_copy.digest(shared_copy.encode({"offline_refs": 1, "outputs": outputs}))[:24]
    for entry in outputs:
        platform = entry["platform"]
        receipt_path, draft_path = _references(key, platform)
        file = shared_copy.inside(project, receipt_path)
        receipt = entry["receipt"]
        receipt.update(draft_ref=None, draft_file_sha256=None)
        if entry["status"] == REVIEW_STATUS:
            payload = shared_copy.json_bytes(entry["draft"])
            receipt.update(draft_ref=REF_PREFIX + draft_path, draft_file_sha256=shared_copy.digest(payload))
            if file.exists():
                # Reopening a known batch never silently replaces a missing or edited draft.
                _verified_entry(project, key, platform)
            else:
                shared_copy.write_once(shared_copy.inside(project, draft_path), payload)
        shared_copy.write_once(file, shared_copy.json_bytes(entry))
    return {"schema": BATCH_SCHEMA, "shared_copy_id": lineage["shared_copy_id"],
            "batch": key, "platforms": [_platform_result(e, key) for e in outputs],
            "external_action": "none", "publish_authorized": False}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project", required=True, type=Path)
    p.add_argument("--platform", action="append", required=True)
    p.add_argument("--verify-batch", help="Read only: verify existing draft files, without recreating them.")
    a = p.parse_args(argv)
    try:
        result = (verify(ROOT, a.project, a.verify_batch, a.platform) if a.verify_batch is not None
                  else build(ROOT, a.project, a.platform))
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0
    except (ValueError, OSError, RuntimeError, KeyError) as exc:
        print("BLOCKED: " + str(exc), file=sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
