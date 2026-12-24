#!/usr/bin/env python3
"""Offline native graphic package export for existing non-X editorial targets."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.graphic.package import check_source_snapshots
from contentops.platforms import graphic_specs, multichannel as mc
from contentops.workflow import shared_copy

from contentops.graphic.offline_receipts import (
    BATCH_SCHEMA, ENTRY_SCHEMA, REF_PREFIX, REVIEW_STATUS, SUPPORTED, ZH_SPECIFIC_REVIEW,
    _platform_result, _references, _verified_entry, _zhihu_context, verify, verify_images,
)


def build(root, project, platforms, *, zhihu_form=None, zhihu_question=None):
    root, project = Path(root).resolve(), Path(project).resolve()
    shared_copy.project_ref(root, project)
    if not platforms or len(set(platforms)) != len(platforms):
        raise ValueError("select distinct configured platforms")
    allowed = SUPPORTED.intersection(graphic_specs.platform_ids())
    if set(platforms) - allowed:
        raise ValueError("only existing non-X editorial targets; no Xiaohongshu image")
    zhihu_context = _zhihu_context(platforms, zhihu_form, zhihu_question)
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
        if pid == "zhihu" and zhihu_context is not None:
            entry["zhihu_context"] = zhihu_context
            if entry["draft"] is not None:
                entry["draft"]["zhihu_context"] = zhihu_context
                entry["status"] = ZH_SPECIFIC_REVIEW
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
        if entry["status"] in {REVIEW_STATUS, ZH_SPECIFIC_REVIEW}:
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
    p.add_argument("--zhihu-form", choices=("answer", "article"), help="local draft review target; never approval")
    p.add_argument("--zhihu-question", help="existing question URL for an answer; not fetched")
    a = p.parse_args(argv)
    if a.verify_batch is not None and (a.zhihu_form is not None or a.zhihu_question is not None):
        p.error("verify reads the existing batch; cannot change its Zhihu context")
    try:
        result = (verify(ROOT, a.project, a.verify_batch, a.platform) if a.verify_batch is not None
                  else build(ROOT, a.project, a.platform, zhihu_form=a.zhihu_form, zhihu_question=a.zhihu_question))
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0
    except (ValueError, OSError, RuntimeError, KeyError) as exc:
        print("BLOCKED: " + str(exc), file=sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
