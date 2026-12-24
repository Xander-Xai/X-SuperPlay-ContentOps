"""Bind a graphic daily handoff to the reviewed copy and actual local rendition.

This reader never initiates delivery. Old or unknown receipts are reconciliation
inputs, not permission to retry a draft write or claim publication.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from contentops.workflow import shared_copy


def receipt_ref(platform, content_id=""):
    if platform == "x":
        return f"deliveries/{content_id}/x-delivery-receipt.json"
    if platform == "weibo":
        return "receipts/weibo-delivery-receipt.json"
    if platform not in {"wechat_article", "zhihu", "csdn", "juejin", "toutiao"}:
        raise KeyError(platform)
    return f"{'gzh' if platform == 'wechat_article' else platform}-delivery-receipt.json"


def _file_digest(path):
    with path.open("rb") as handle:
        digest = hashlib.sha256()
        for block in iter(lambda: handle.read(128 * 1024), b""):
            digest.update(block)
        return digest.hexdigest()


def binding(project, metadata, upstream, *files):
    """Only attest files that this adapter actually produced for this copy."""
    copy = upstream.get("copy_review") or {}
    if not upstream.get("ok") or not copy.get("copy_sha256") or not metadata.get("content_id"):
        return {}  # Legacy local previews remain possible, not signable for a daily batch.
    base = Path(project).resolve()
    from contentops.platforms.graphic_brief import referenced_graphic_images
    local = []
    for ref in referenced_graphic_images(base, metadata):
        if ref.startswith(("https://", "http://", "//", "data:", "#")):
            continue  # Remote bytes are not locally attested or fetched.
        raw = Path(ref)
        local.append(raw if raw.is_absolute() else base / raw)
    hashes = {}
    for file in (*files, *local):
        if file is None:
            continue
        path = Path(file)
        try:
            path = shared_copy.inside(base, path.resolve().relative_to(base))
        except ValueError:
            return {}
        if not path.is_file() or not path.stat().st_size:
            return {}
        hashes[path.relative_to(base).as_posix()] = _file_digest(path)
    return {"handoff_binding": {"content_id": metadata["content_id"],
            "copy_sha256": copy["copy_sha256"], "artifact_sha256": hashes}}


def inspect(project, row, copy_sha):
    platform = row["platform"]
    path = shared_copy.inside(project, receipt_ref(platform, row["content_id"]))
    if not path.is_file():
        return {"stage": "AWAITING_DELIVERY", "reasons": ["DELIVERY_RECEIPT_MISSING"]}
    raw = shared_copy.read(path)
    receipt = json.loads(raw)
    prefix = "gzh" if platform == "wechat_article" else platform
    def reject(reason):
        return {"stage": "RECONCILE_DELIVERY", "reasons": [reason]}
    if not isinstance(receipt, dict) or (
        receipt.get("schema") != f"contentops.{prefix}-deliver/v1"
        or receipt.get("platform") != platform or receipt.get("account_slug") != row["account"]
        or receipt.get("published") is not False or receipt.get("publish_authorized") is True
    ):
        return reject("DELIVERY_TARGET_OR_CONTRACT_MISMATCH")
    scope = receipt.get("handoff_binding") or {}
    if (not isinstance(scope, dict) or scope.get("content_id") != row["content_id"]
            or (receipt.get("content_id", row["content_id"]) != row["content_id"])
            or not copy_sha or scope.get("copy_sha256") != copy_sha):
        return reject("DELIVERY_BINDING_MISSING_OR_STALE")
    if platform == "x":
        if not (receipt.get("executed") is True and receipt.get("verdict") == "READY"
                and receipt.get("handoff_ready") is True and receipt.get("status") == "READY"):
            return reject("MANUAL_PACKAGE_NOT_READY")
        kind = "MANUAL_PACKAGE"
    elif receipt.get("status") == "DRY_RUN_READY":
        kind = "LOCAL_PREVIEW"
    elif receipt.get("status") == ("DRAFT_CREATED" if platform == "wechat_article" else "DRAFT_VERIFIED"):
        readback = receipt.get("readback_check" if platform == "zhihu" else "readback") or {}
        if not isinstance(readback, dict) or readback.get("ok") is not True or readback.get("skipped"):
            return reject("DRAFT_READBACK_MISSING")
        kind = "DRAFT_READBACK"
    else:
        return reject("DELIVERY_NOT_READY_OR_UNKNOWN")
    hashes = scope.get("artifact_sha256") or {}
    if not isinstance(hashes, dict) or not hashes:
        return reject("RENDITION_BINDING_MISSING")
    for ref, expected in hashes.items():
        try:
            artifact = shared_copy.inside(project, ref)
            if not artifact.is_file() or not artifact.stat().st_size or _file_digest(artifact) != expected:
                return reject("RENDITION_MISSING_OR_CHANGED")
        except (ValueError, TypeError, OSError):
            return reject("RENDITION_MISSING_OR_CHANGED")
    return {"stage": "CONFIRM_HANDOFF_VERSION", "reasons": [], "handoff_kind": kind,
            "copy_sha256": copy_sha, "receipt_sha256": shared_copy.digest(raw)}
