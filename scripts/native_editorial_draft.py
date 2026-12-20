#!/usr/bin/env python3
"""Create and inspect platform-native editorial drafts without changing approved copy."""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from contentops.workflow import shared_copy
from contentops.graphic.package import check_source_snapshots
from contentops.platforms import graphic_specs, platform_audit, multichannel

APPROVAL_SCHEMA = "contentops.native-copy-local-review/v1"
EXPORT_SCHEMA = "contentops.native-copy-manual-export/v1"

SCHEMA = "contentops.native-editorial-draft/v1"
# Editorial prompts, not platform-policy claims. X and XHS image remain excluded.
PROFILES = {
    "wechat_article": ("Reader problem and takeaway", "Context, evidence, implications", "Useful next step"),
    "zhihu": ("Specific question and direct answer", "Reasoning, evidence and limitations", "Practical conclusion"),
    "csdn": ("Engineering problem and outcome", "Reproduction, mechanism and caveats", "Next technical step"),
    "juejin": ("Developer problem and insight", "Implementation and trade-offs", "Actionable takeaway"),
    "toutiao": ("Concrete reader benefit", "Concise explanation and evidence", "Summary"),
    "weibo": ("One clear original observation", "Essential evidence and caveat", "Relevant closing"),
}


def current(root, project, platform):
    if platform not in PROFILES:
        raise ValueError("unsupported native editorial platform")
    project = Path(project).resolve()
    shared_copy.project_ref(root, project)
    package_path = shared_copy.inside(project, "receipts/graphic-package.json")
    package = shared_copy.document(package_path)
    lineage = shared_copy.verify_package(root, project, package)
    check_source_snapshots(project, root)
    source = shared_copy.inside(root, lineage["source_project"])
    canonical = shared_copy.verify_video(root, source)
    beats = shared_copy.document(shared_copy.inside(source, "script/lines.json"))["beats"]
    if len(beats) != len(canonical["claim_lineage"]):
        raise ValueError("canonical beat count changed")
    rows = []
    for beat, claim in zip(beats, canonical["claim_lineage"]):
        if (beat["claim_id"] != claim["claim_id"] or
                shared_copy.digest(beat["text"].encode("utf-8")) != claim["text_sha256"]):
            raise ValueError("canonical beat changed")
        rows.append({"claim_id": claim["claim_id"], "revision": claim["revision"],
                     "source_text": beat["text"], "source_sha256": claim["text_sha256"],
                     "evidence": claim["evidence"], "draft_text": beat["text"],
                     "review_note": ""})
    spec = graphic_specs.rules(platform)
    return {"schema": SCHEMA, "platform": platform, "profile": list(PROFILES[platform]),
            "limits": {"title_max_hard": spec["title_max_hard"],
                       "body_max_hard": spec["body_max_hard"]},
            "binding": {"shared_copy_id": lineage["shared_copy_id"],
                        "copy_sha256": lineage["copy_sha256"],
                        "package_sha256": shared_copy.digest(package_path.read_bytes())},
            "original_title": canonical["title"], "title": canonical["title"],
            "title_review_note": "", "claims": rows,
            "reviewer": None, "status": "DRAFT_ONLY",
            "production_ready": False, "publish_authorized": False}


def review(root, project, platform, draft):
    expected = current(root, project, platform)
    if not isinstance(draft, dict) or draft.get("schema") != SCHEMA:
        raise ValueError("invalid draft schema")
    for k in ("platform", "profile", "limits", "binding", "original_title"):
        if draft.get(k) != expected[k]:
            raise ValueError("STALE or modified source binding: " + k)
    if draft.get("production_ready") is not False or draft.get("publish_authorized") is not False:
        raise ValueError("draft cannot authorize production or publication")
    if draft.get("status") != "DRAFT_ONLY":
        raise ValueError("review only an unapproved draft")
    reviewer = draft.get("reviewer")
    if not isinstance(reviewer, str) or not reviewer.strip() or len(reviewer) > 100:
        raise ValueError("named human reviewer required")
    def text(value, maximum):
        if not isinstance(value, str) or not value.strip() or len(value) > maximum:
            raise ValueError("missing or oversized editorial text/note")
        return value.strip()
    title = text(draft.get("title"), 1000)
    text(draft.get("title_review_note"), 1000)
    source = {r["claim_id"]: r for r in expected["claims"]}
    claims = draft.get("claims")
    if not isinstance(claims, list) or len(claims) != len(source):
        raise ValueError("retain every canonical claim exactly once in this pilot")
    seen, body = set(), []
    for row in claims:
        if not isinstance(row, dict):
            raise ValueError("invalid claim row")
        ident = row.get("claim_id")
        if not isinstance(ident, str) or ident not in source or ident in seen:
            raise ValueError("unknown or duplicate claim")
        seen.add(ident)
        for k in ("revision", "source_text", "source_sha256", "evidence"):
            if row.get(k) != source[ident][k]:
                raise ValueError("claim lineage modified: " + ident)
        original = row.get("draft_text")
        text(original, 20000)
        body.append(original)
        text(row.get("review_note"), 1000)
    # Use existing platform rules; refuse a hard-limit rewrite rather than condense.
    raw_body = "\n\n".join(part.strip() for part in body)
    rules = graphic_specs.rules(platform)
    # The approved artifact is the exact shaped preview. For HTML destinations,
    # retain the author's exact claim layout and enable only the same
    # bounded inline citations used by the shared offline HTML exporter.
    citation_warnings = []
    if rules["native_format"] == "html":
        raw_body = "\n".join(graphic_specs.render_author_html_claim(part, citation_warnings,
                                                                    platform_id=platform)
                            for part in body)
    elif rules["native_format"] == "markdown":
        if re.search(r"<\s*/?\s*[A-Za-z][^>]*>", raw_body) or re.search(r"<\s*/?\s*[A-Za-z][^>]*>", title):
            raise ValueError("raw HTML is not supported in this manual Markdown export")
        if re.search(r"\]\(\s*(?:javascript|data|vbscript)\s*:", raw_body, re.I):
            raise ValueError("unsafe Markdown link")
    shaped = graphic_specs.shape(platform, title, raw_body)
    shaped["warnings"].extend(dict.fromkeys(citation_warnings))
    if shaped["blockers"]:
        raise ValueError("platform draft blocked: " + "; ".join(shaped["blockers"]))
    return {"schema": SCHEMA, "platform": platform, "binding": expected["binding"],
            "status": "REVIEWED_DRAFT_ONLY", "review_origin": "LOCAL_SELF_ATTESTED",
            "reviewer": reviewer, "draft_sha256": shared_copy.digest(shared_copy.encode(draft)),
            "native_preview": shaped, "claim_ids": [r["claim_id"] for r in claims],
            "limitation": "Human notes are not automated semantic entailment or copy approval. "
                          "Do not send this preview to the production/publish path.",
            "production_ready": False, "publish_authorized": False}


def approval(root, project, platform, draft, *, reviewer, opinion, confirmed):
    """Explicit local human attestation of the exact shaped copy, not production approval."""
    from editorial_feedback import named_reviewer
    if (not confirmed or not named_reviewer(reviewer) or not isinstance(opinion, str)
            or not opinion.strip() or len(opinion) > 1000):
        raise ValueError("named semantic/format reviewer, opinion and confirmation required")
    reviewed = review(root, project, platform, draft)
    preview = reviewed["native_preview"]
    if any(w.startswith("HTML_LINK_DEGRADED:") for w in preview["warnings"]):
        raise ValueError("HTML_LINK_DEGRADED: correct the unresolved source references before local approval")
    return {"schema": APPROVAL_SCHEMA, "platform": platform, "binding": reviewed["binding"],
            "draft_sha256": reviewed["draft_sha256"],
            "preview_sha256": shared_copy.digest(shared_copy.encode(preview)),
            "reviewer": reviewer, "opinion": opinion,
            "status": "COPY_REVIEW_ATTESTED_LOCAL",
            "semantic_equivalence_attested": True, "native_preview_reviewed": True,
            "production_ready": False, "publish_authorized": False}


def export(root, project, platform, draft, receipt, directory, *, confirmed):
    """Create copyable native body and manifest for independent manual delivery review."""
    import editorial_ops as ops
    import graphic_offline
    if not confirmed or not isinstance(receipt, dict):
        raise ValueError("explicit manual export confirmation and receipt required")
    expected = approval(root, project, platform, draft, reviewer=receipt.get("reviewer"),
                        opinion=receipt.get("opinion"), confirmed=True)
    if receipt != expected:
        raise ValueError("native copy approval stale or modified")
    reviewed = review(root, project, platform, draft)
    preview = reviewed["native_preview"]
    project = Path(project).resolve()
    package_file = shared_copy.inside(project, "receipts/graphic-package.json")
    package = shared_copy.document(package_file)
    lineage = shared_copy.verify_package(root, project, package)
    if (shared_copy.digest(package_file.read_bytes()) != expected["binding"]["package_sha256"]
            or lineage["shared_copy_id"] != expected["binding"]["shared_copy_id"]):
        raise ValueError("source package changed during export")
    check_source_snapshots(project, root)
    graphic_offline.verify_images(root, project, package)
    rules = graphic_specs.rules(platform)
    if rules["needs_cover"] and not package.get("images"):
        raise ValueError("cover required")
    content = platform_audit.audit(platform, draft["title"], preview["body"], rules=rules)
    if content["blockers"]:
        raise ValueError("platform content blocked: " + "; ".join(content["blockers"]))
    # Check the actual copyable text, not source notes which may cite local paths.
    scan = preview["title"] + "\n" + preview["body"]
    if multichannel.SECRET_SHAPED_RE.search(scan) or multichannel.ABSOLUTE_PATH_RE.search(scan):
        raise ValueError("secret-shaped or host-path value in native copy")
    raw = preview["body"].encode("utf-8")
    suffix = {"html": ".html", "markdown": ".md", "text": ".txt"}[preview["native_format"]]
    key = shared_copy.digest(shared_copy.encode(expected))[:24]
    name = "native-" + platform + "-" + key
    manifest = {"schema": EXPORT_SCHEMA, "status": "OFFLINE_COPY_EXPORTED",
                "platform": platform, "native_format": preview["native_format"],
                "title": preview["title"], "title_hint": draft["title"],
                "body_file": name + suffix, "body_sha256": shared_copy.digest(raw),
                "binding": expected["binding"], "approval": expected,
                "claim_lineage": lineage["claim_lineage"],
                "images": package["images"], "suggested_tags": content["suggested_tags"],
                "suggested_digest": content["digest"],
                "warnings": preview["warnings"] + content["warnings"],
                "remaining_delivery_blockers": package.get("blockers") or [],
                "aigc_disclosure_review": "PENDING",
                "next_action": "INDEPENDENT_PLATFORM_MEDIA_AND_DELIVERY_REVIEW",
                "production_ready": False, "publish_authorized": False,
                "external_action": "none"}
    # The existing publication adapter still accepts exact shared copy only.
    # Export a separate local artifact; never change the original package,
    # workflow state, registry, approval or publishing credentials.
    directory = ops.local_dir(directory)
    directory.mkdir(parents=True, exist_ok=True)
    outputs = [(ops.safe_file(directory, name + suffix), raw),
               (ops.safe_file(directory, name + ".json"), shared_copy.json_bytes(manifest))]
    for path, payload in outputs:
        if path.exists() and path.read_bytes() != payload:
            raise ValueError("existing native artifact differs")
    for path, payload in outputs:
        shared_copy.write_once(path, payload)
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("plan", "review", "approve", "export"))
    p.add_argument("--project", required=True, type=Path)
    p.add_argument("--platform", required=True, choices=sorted(PROFILES))
    p.add_argument("--draft", type=Path)
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--reviewer")
    p.add_argument("--opinion")
    p.add_argument("--approval", type=Path)
    p.add_argument("--output-dir", type=Path)
    a = p.parse_args()
    try:
        if a.command == "plan":
            if a.draft or a.confirm:
                raise ValueError("plan does not accept review arguments")
            result = current(ROOT, a.project, a.platform)
        else:
            if not a.confirm or a.draft is None:
                raise ValueError("human confirmation and local draft JSON required")
            import editorial_ops as ops
            if a.draft.is_symlink():
                raise ValueError("symlink draft refused")
            ops.local_dir(a.draft.resolve().parent)
            draft = shared_copy.document(a.draft)
            if a.command == "review":
                result = review(ROOT, a.project, a.platform, draft)
            elif a.command == "approve":
                result = approval(ROOT, a.project, a.platform, draft,
                                  reviewer=a.reviewer, opinion=a.opinion, confirmed=a.confirm)
            else:
                if a.approval is None or a.output_dir is None or a.approval.is_symlink():
                    raise ValueError("local approval JSON and output directory required")
                ops.local_dir(a.approval.resolve().parent)
                result = export(ROOT, a.project, a.platform, draft,
                                shared_copy.document(a.approval), a.output_dir, confirmed=a.confirm)
        print(json.dumps(result, ensure_ascii=True, indent=2))
    except (ValueError, OSError, RuntimeError, KeyError, TypeError) as exc:
        p.exit(4, "BLOCKED: " + str(exc) + "\n")


if __name__ == "__main__":
    main()
