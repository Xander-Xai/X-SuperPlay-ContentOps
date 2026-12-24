"""Read-only verification shared by graphic offline export and Studio (no delivery)."""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from contentops.platforms import graphic_specs
from contentops.workflow import shared_copy

ENTRY_SCHEMA = "contentops.shared-graphic-offline/v1"
BATCH_SCHEMA = "contentops.shared-graphic-batch/v1"
REVIEW_STATUS = "AWAITING_PLATFORM_REVIEW"
ZH_SPECIFIC_REVIEW = "LOCAL_AUTHOR_REVIEW"
REF_PREFIX = "project://"
SUPPORTED = {"wechat_article", "zhihu", "csdn", "juejin", "toutiao", "weibo"}


def _zhihu_context(platforms, form, question):
    """Project-local handoff intent only, not a confirmed question or approval."""
    if form is None and question is None:
        return None
    if "zhihu" not in platforms or form not in {"answer", "article"}:
        raise ValueError("explicit Zhihu form requires the zhihu target")
    canonical = None
    if form == "answer":
        # Same question-path/hostname contract as the #286 offline operator.
        try:
            if (not isinstance(question, str) or len(question) > 1000
                    or any(ord(c) < 33 or ord(c) == 127 for c in question)):
                raise ValueError
            url = urlsplit(question)
            match = re.fullmatch(r"/question/([0-9]{1,30})/?", url.path)
            if url.scheme != "https" or url.netloc.lower() not in {"www.zhihu.com", "zhihu.com"} or not match:
                raise ValueError
            canonical = "https://www.zhihu.com/question/" + match[1]
        except ValueError:
            raise ValueError("Zhihu answer requires a clean HTTPS question URL, not an article or answer URL") from None
    elif question is not None:
        raise ValueError("a Zhihu article cannot carry an answer question")
    return {"form": form, "question_url": canonical,
            "context_review": "NEEDS_OWNER_ACTION",
            "target_confirmation_required": True, "native_handoff_ready": False,
            "native_editor": "NOT_RUN",
            "next_step": "OWNER_CHECK_QUESTION_THEN_OPEN_ANSWER_EDITOR" if form == "answer"
                         else "OWNER_CHECK_ARTICLE_METADATA_THEN_OPEN_ARTICLE_EDITOR"}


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
        or entry.get("status") not in {REVIEW_STATUS, ZH_SPECIFIC_REVIEW} or entry.get("external_action") != "none"
        or entry.get("publish_authorized") is not False or entry.get("production_ready") is not False
        or not isinstance(receipt, dict)
        or receipt.get("draft_ref") != REF_PREFIX + draft_path
        or not isinstance(entry.get("draft"), dict)
    ):
        raise ValueError(f"offline draft not available for review: {platform}")
    package = shared_copy.read(shared_copy.inside(project, "receipts/graphic-package.json"))
    if shared_copy.digest(package) != entry.get("source_package_sha256"):
        raise ValueError(f"offline draft source package changed: {platform}")
    context = entry.get("zhihu_context")
    if context is not None and (platform != "zhihu"
                                or not isinstance(context, dict)
                                or entry.get("status") != ZH_SPECIFIC_REVIEW
                                or context != entry["draft"].get("zhihu_context")
                                or context != _zhihu_context([platform], context.get("form"), context.get("question_url"))):
        raise ValueError("offline Zhihu context changed")
    if context is None and ("zhihu_context" in entry["draft"] or entry["status"] == ZH_SPECIFIC_REVIEW):
        raise ValueError("offline Zhihu context missing")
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
        **({"zhihu_context": entry["zhihu_context"]} if "zhihu_context" in entry else {}),
        "platform": platform, "status": entry["status"],
        "native_format": receipt.get("native_format") or graphic_specs.spec(platform)["native_format"],
        "receipt_ref": REF_PREFIX + receipt_path,
        "draft_ref": receipt["draft_ref"], "draft_file_sha256": receipt["draft_file_sha256"],
    }


def verify(root, project, key, platforms):
    shared_copy.project_ref(root, project)
    if not platforms or len(set(platforms)) != len(platforms):
        raise ValueError("select distinct configured platforms")
    entries = [_verified_entry(project, key, p) for p in platforms]
    if any("zhihu_context" in entry for entry in entries):
        # A typed artifact is for current author review, not just a readable
        # historical file. Recheck the shared approval/evidence and image rights.
        package = shared_copy.document(shared_copy.inside(project, "receipts/graphic-package.json"))
        shared_copy.verify_package(root, project, package)
        verify_images(root, project, package)
    return {"schema": BATCH_SCHEMA, "batch": key,
            "platforms": [_platform_result(entry, key) for entry in entries],
            "external_action": "none", "publish_authorized": False}
