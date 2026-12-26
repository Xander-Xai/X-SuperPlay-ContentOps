"""Single-pass graphic delivery preflight evaluator.

Combines delivery-brief validation, upstream research + creator-grill +
copy-review verification, copy-style/compliance auditing, shared-master
reference-link parity, generated-image visual-review evidence, and
writing-context verification into one request-scoped pass.

Why this module exists
----------------------
Running ``validate_delivery_brief()``, ``upstream_review_state()``, and
``sanitize_receipt()`` independently re-read ``article.md``, re-hashed
generated PNG images, re-walked ancestor ``daily-manifest.json`` files, and
re-verified ``00_preresearch/`` artifacts multiple times per target.
``evaluate_preflight()`` runs every gate once inside a strictly request-scoped
read cache (cleared on exit so no cross-call state can hide file edits) and
returns a :class:`PreflightReport` that callers can pass straight into
``graphic_brief.sanitize_receipt(..., preflight=report)``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from . import graphic_brief, platform_audit


@dataclass
class PreflightReport:
    """Unified output of a single-pass graphic delivery preflight check."""

    ok: bool
    platform: str
    account_slug: str
    project_dir: Path
    brief: dict[str, Any]
    validation: graphic_brief.BriefValidation
    upstream: dict[str, Any]
    copy_text: str
    image_evidence: dict[str, Any]
    writing_context: dict[str, Any]
    copy_style_audit: dict[str, Any]
    platform_compliance: dict[str, Any]
    reference_link_parity: dict[str, Any]
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "platform": self.platform,
            "account_slug": self.account_slug,
            "validation": self.validation.as_dict(),
            "upstream": self.upstream,
            "image_evidence": self.image_evidence,
            "writing_context": self.writing_context,
            "copy_style_audit": self.copy_style_audit,
            "platform_compliance": self.platform_compliance,
            "reference_link_parity": self.reference_link_parity,
            "blockers": list(self.blockers),
            "warnings": list(self.warnings),
        }


def _compute_reference_link_parity(
    project: Path,
    brief: dict[str, Any],
    platform: str,
    copy_text: str,
    *,
    root: Path | str,
) -> tuple[dict[str, Any], bool]:
    master_article = graphic_brief.resolve_shared_master_article(project, brief, root=root)
    master_configured = graphic_brief.shared_master_article_configured(project, brief, root=root)
    master_missing = bool(master_configured and master_article is None)
    if master_missing:
        return {"state": "MISSING", "ok": False, "missing_urls": []}, True
    if master_article is not None and platform != "x" and copy_text:
        parity = platform_audit.audit_reference_link_parity(
            master_article.read_text(encoding="utf-8", errors="replace"),
            copy_text,
        )
        parity["state"] = "CHECKED"
        return parity, False
    return {"state": "NOT_CONFIGURED", "ok": True, "missing_urls": []}, False


def evaluate_preflight(
    project_dir: Path | str,
    platform: str,
    brief: dict[str, Any] | None = None,
    *,
    require_upstream: bool = False,
    research_project: Path | str | None = None,
    root: Path | str = graphic_brief.ROOT,
    check_writing_context: bool = True,
    extra_image_refs: Iterable[str] = (),
    cover_ref: str | None = None,
) -> PreflightReport:
    """Run brief validation and upstream review in a single request-scoped pass.

    ``cover_ref`` binds the actual cover file being delivered into the effective
    brief before *both* image visual-review evidence and the copy-review
    semantic fingerprint are evaluated, so an explicit ``--cover`` swap or a
    regenerated cover cannot leave a stale ``APPROVED`` record behind.
    """
    project = Path(project_dir).resolve()
    with graphic_brief.scoped_read_cache():
        doc = (
            brief
            if isinstance(brief, dict)
            else graphic_brief.load_delivery_brief(project, platform)
        )
        if cover_ref:
            doc = {**doc, "cover": cover_ref}
        audit_doc = {**doc, "platform": platform}
        writing_doc = dict(doc)
        writing_doc.setdefault("platform", platform)

        copy_text = graphic_brief.delivery_copy_text(project, audit_doc)
        image_evidence = graphic_brief.image_review_evidence(
            project, audit_doc, root=root, copy_text=copy_text,
            extra_refs=extra_image_refs,
        )
        upstream_active = (
            require_upstream
            or graphic_brief.upstream_enabled(project, doc, root=root)
            or bool(research_project)
        )
        if check_writing_context or upstream_active:
            writing_context = graphic_brief.writing_context_state(
                project, writing_doc, root=root,
            )
        else:
            writing_context = {
                "ok": True,
                "status": "NOT_REQUIRED",
                "context_sha256": None,
            }

        style_audit, compliance = graphic_brief.delivery_copy_audit(
            project, audit_doc, root=root, copy_text=copy_text,
        )
        parity, master_missing = _compute_reference_link_parity(
            project, doc, platform, copy_text, root=root,
        )

        # Evaluate upstream first when active so its single preresearch.check()
        # supplies research_artifacts_sha256 to upstream_binding_blockers()
        # without re-reading the 5 research artifacts.
        precomputed_binding_blockers: list[str] | None = None
        if upstream_active:
            upstream = graphic_brief.upstream_review_state(
                project,
                doc,
                require=require_upstream,
                research_project=research_project,
                root=root,
                precomputed_copy_text=copy_text,
                precomputed_image_evidence=image_evidence,
                precomputed_writing_context=writing_context,
                precomputed_style_audit=style_audit,
                precomputed_compliance=compliance,
                precomputed_parity=parity,
                precomputed_master_missing=master_missing,
            )
            precomputed_binding_blockers = [
                b for b in (upstream.get("blockers") or [])
                if str(b).startswith("UPSTREAM_BINDING_STALE:")
            ]
        else:
            upstream = graphic_brief.upstream_review_state(
                project,
                doc,
                require=False,
                research_project=research_project,
                root=root,
            )
            if isinstance(doc.get("upstream"), dict) and doc["upstream"]:
                precomputed_binding_blockers = graphic_brief.upstream_binding_blockers(
                    project, doc, root=root,
                )

        validation = graphic_brief.validate_delivery_brief(
            doc,
            platform,
            project,
            root=root,
            check_writing_context=check_writing_context,
            precomputed_copy_text=copy_text,
            precomputed_image_evidence=image_evidence,
            precomputed_writing_context=writing_context,
            precomputed_style_audit=style_audit,
            precomputed_compliance=compliance,
            precomputed_parity=parity,
            precomputed_master_missing=master_missing,
            precomputed_upstream_blockers=precomputed_binding_blockers,
        )

        blockers = list(
            dict.fromkeys([*validation.blockers, *(upstream.get("blockers") or [])])
        )
        warnings = list(
            dict.fromkeys([*validation.warnings, *(upstream.get("warnings") or [])])
        )
        return PreflightReport(
            ok=validation.ok and bool(upstream.get("ok")),
            platform=platform,
            account_slug=validation.account_slug,
            project_dir=project,
            brief=doc,
            validation=validation,
            upstream=upstream,
            copy_text=copy_text,
            image_evidence=image_evidence,
            writing_context=writing_context,
            copy_style_audit=style_audit,
            platform_compliance=compliance,
            reference_link_parity=parity,
            blockers=blockers,
            warnings=warnings,
        )
