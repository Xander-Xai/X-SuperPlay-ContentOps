"""Shared graphic delivery runner and thin platform-adapter seam.

Centralizes the duplicated preflight, gate authorization, optional image-regen
review guard, ``draft_attempts`` precheck, receipt envelope, pure sanitization,
and receipt filename routing (``*-receipt.json`` vs ``*-attempt.json`` /
``*-preview.json``) across all seven graphic delivery scripts.

Each platform CLI script stays a thin entrypoint focused on platform-specific
rendering, linting, transport, and readback while exposing ``run_delivery(request)``
so ``scripts/batch_deliver.py`` can call the Python interface directly instead of
synthesizing CLI ``argv`` arrays and scraping ``stdout``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

from . import delivery_gate, draft_attempts, graphic_brief, graphic_preflight

ACCOUNT_BLOCKER_CODES = frozenset(
    {"ACCOUNT_NOT_ALLOWED", "ACCOUNT_DNA_MISSING", "ACCOUNT_REQUIRED"}
)

UNIGNORABLE_BRIEF_BLOCKER_CODES = frozenset(
    {
        *ACCOUNT_BLOCKER_CODES,
        "PLATFORM_NOT_AUTHORIZED",
        "PUBLISH_AUTHORIZED_CLAIM_REFUSED",
        "BRIEF_UNREADABLE",
        "BRIEF_SCHEMA_UNSUPPORTED",
        "PLATFORM_MISMATCH",
        "REF_ESCAPES_PROJECT",
        "INTERNAL_METADATA_LEAK",
        "IMAGE_VISUAL_REVIEW_REQUIRED",
    }
)

RECEIPT_FILENAMES: dict[str, str] = {
    "wechat_article": "gzh-delivery-receipt.json",
    "zhihu": "zhihu-delivery-receipt.json",
    "csdn": "csdn-delivery-receipt.json",
    "juejin": "juejin-delivery-receipt.json",
    "toutiao": "toutiao-delivery-receipt.json",
    "weibo": "receipts/weibo-delivery-receipt.json",
}


@dataclass
class DeliveryRequest:
    """Structured invocation request passed by ``batch_deliver`` or CLIs."""

    platform: str
    project_dir: Path
    execute: bool = False
    require_upstream_review: bool = False
    require_ready: bool = False
    content_id: str = ""
    x_article_sync: bool = False
    session: dict[str, Any] | None = None
    profile_dir: Path | None = None
    wechat_channel: str = "api"
    emit: bool = False


@dataclass
class DeliveryResult:
    """Structured outcome returned by platform ``run_delivery`` adapters."""

    platform: str
    returncode: int
    ok: bool
    receipt: dict[str, Any] | None = None
    receipt_path: Path | None = None
    failed_stage: str | None = None
    reason: str | None = None
    stdout: str = ""
    stderr: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "platform": self.platform,
            "returncode": self.returncode,
            "ok": self.ok,
            "receipt": self.receipt,
            "receipt_path": str(self.receipt_path) if self.receipt_path else None,
            "failed_stage": self.failed_stage,
            "reason": self.reason,
        }


@dataclass
class PreflightOutcome:
    """Result of the shared preflight stage before platform-specific rendering."""

    ok: bool
    report: graphic_preflight.PreflightReport | None = None
    brief: dict[str, Any] | None = None
    md_text: str = ""
    failed_stage: str = ""
    reason: str = ""
    error_code: str = ""
    extra: dict[str, Any] = field(default_factory=dict)
    account_slug: str = ""
    gate: dict[str, Any] | None = None
    upstream_gate: str = "NOT_CONFIGURED"
    warnings: list[Any] = field(default_factory=list)


def canonical_receipt_path(
    platform: str,
    project_dir: Path | str,
    *,
    content_id: str = "",
) -> Path:
    """Return the canonical verified receipt path for ``platform``."""
    base = Path(project_dir)
    if platform == "x":
        return base / "deliveries" / content_id / "x-delivery-receipt.json"
    return base / RECEIPT_FILENAMES[platform]


def authorize_delivery(
    platform: str,
    *,
    blockers: Iterable[str] = (),
    publish_authorized_claim: bool = False,
    mode: str = "draft",
) -> delivery_gate.Decision:
    """Delegate authorization to ``delivery_gate.authorize_delivery``."""
    return delivery_gate.authorize_delivery(
        platform,
        blockers=list(blockers),
        publish_authorized_claim=publish_authorized_claim,
        mode=mode,
    )


def run_preflight(
    project_dir: Path | str,
    platform: str,
    *,
    require_upstream: bool = False,
    research_project: Path | str | None = None,
    root: Path | str = graphic_brief.ROOT,
    brief: dict[str, Any] | None = None,
    require_article_md: bool = True,
    default_account_slug: str = "",
    split_account_blockers: bool = False,
    ignore_brief_blockers: Iterable[str] = (),
) -> PreflightOutcome:
    """Load the brief (if needed) and run single-pass ``evaluate_preflight()``."""
    project = Path(project_dir).expanduser().resolve()
    doc = brief
    if doc is None:
        if platform != "weibo":
            brief_path = project / "brief.json"
            md_path = project / "article.md"
            if not brief_path.is_file():
                return PreflightOutcome(
                    ok=False,
                    failed_stage="brief_check",
                    reason=f"缺少 brief.json: {brief_path}",
                    error_code="BRIEF_MISSING",
                )
            if require_article_md and not md_path.is_file():
                return PreflightOutcome(
                    ok=False,
                    failed_stage="markdown_check",
                    reason=f"缺少 article.md: {md_path}",
                    error_code="ARTICLE_MISSING",
                )
        try:
            doc = graphic_brief.load_delivery_brief(project, platform)
        except graphic_brief.BriefError as exc:
            return PreflightOutcome(
                ok=False,
                failed_stage="brief_check",
                reason=str(exc),
                error_code=exc.code,
            )

    report = graphic_preflight.evaluate_preflight(
        project,
        platform,
        doc,
        require_upstream=require_upstream,
        research_project=research_project,
        root=root,
    )
    validation = report.validation
    upstream = report.upstream
    account_slug = (
        validation.account_slug
        or str(report.brief.get("account_slug") or default_account_slug).strip()
    )
    upstream_gate = str(upstream.get("status") or "NOT_CONFIGURED")
    warnings = list(validation.warnings)
    claim = bool(report.brief.get("publish_authorized"))
    ignored = set(ignore_brief_blockers)
    effective_brief_blockers = [
        b
        for b in validation.blockers
        if b not in ignored
        or delivery_gate.blocker_code(b) in UNIGNORABLE_BRIEF_BLOCKER_CODES
    ]

    if effective_brief_blockers:
        gate = authorize_delivery(
            platform,
            blockers=list(effective_brief_blockers) + list(upstream.get("blockers") or []),
            publish_authorized_claim=claim,
            mode="draft",
        )
        stage = "brief_check"
        reason = "; ".join(effective_brief_blockers)
        if split_account_blockers:
            account_problems = [
                item
                for item in effective_brief_blockers
                if item.split(":", 1)[0] in ACCOUNT_BLOCKER_CODES
            ]
            other_problems = [
                item for item in effective_brief_blockers if item not in account_problems
            ]
            if account_problems:
                stage = "account_check"
                reason = "; ".join(account_problems)
            else:
                reason = "; ".join(other_problems or effective_brief_blockers)
        return PreflightOutcome(
            ok=False,
            report=report,
            brief=report.brief,
            md_text=report.copy_text,
            failed_stage=stage,
            reason=reason,
            error_code=effective_brief_blockers[0],
            extra={
                "blockers": list(validation.blockers if split_account_blockers else effective_brief_blockers),
                "schema_state": validation.schema_state,
            },
            account_slug=account_slug,
            gate=gate.to_dict(),
            upstream_gate=upstream_gate,
            warnings=warnings,
        )

    if not upstream.get("ok"):
        upstream_blockers = list(upstream.get("blockers") or [])
        gate = authorize_delivery(
            platform,
            blockers=upstream_blockers,
            publish_authorized_claim=claim,
            mode="draft",
        )
        return PreflightOutcome(
            ok=False,
            report=report,
            brief=report.brief,
            md_text=report.copy_text,
            failed_stage="upstream_review",
            reason="; ".join(upstream_blockers or ["UPSTREAM_REVIEW_BLOCKED"]),
            error_code="UPSTREAM_REVIEW_BLOCKED",
            extra={"blockers": upstream_blockers, "upstream": upstream},
            account_slug=account_slug,
            gate=gate.to_dict(),
            upstream_gate="BLOCKED",
            warnings=warnings,
        )

    if not report.ok:
        floor_blockers = list(validation.blockers or report.blockers or ["PREFLIGHT_BLOCKED"])
        gate = authorize_delivery(
            platform,
            blockers=floor_blockers,
            publish_authorized_claim=claim,
            mode="draft",
        )
        return PreflightOutcome(
            ok=False,
            report=report,
            brief=report.brief,
            md_text=report.copy_text,
            failed_stage="brief_check",
            reason="; ".join(floor_blockers),
            error_code=floor_blockers[0],
            extra={
                "blockers": floor_blockers,
                "schema_state": validation.schema_state,
            },
            account_slug=account_slug,
            gate=gate.to_dict(),
            upstream_gate=upstream_gate,
            warnings=warnings,
        )

    return PreflightOutcome(
        ok=True,
        report=report,
        brief=report.brief,
        md_text=report.copy_text,
        account_slug=account_slug,
        upstream_gate=upstream_gate,
        warnings=warnings,
    )


def check_regen_image_review(
    project_dir: Path | str,
    brief: dict[str, Any] | None,
    *,
    regenerated: bool,
    preflight: graphic_preflight.PreflightReport | None = None,
    root: Path | str = graphic_brief.ROOT,
    extra_refs: Iterable[str] = (),
) -> dict[str, Any]:
    """Reuse preflight image evidence unless images were just regenerated."""
    extra = tuple(extra_refs)
    if (
        not regenerated
        and not extra
        and preflight is not None
        and isinstance(preflight.image_evidence, dict)
    ):
        return preflight.image_evidence
    return graphic_brief.image_review_evidence(
        project_dir, brief, root=root, extra_refs=extra,
    )


def effective_cover_ref(
    project_dir: Path | str,
    cover_path: Path | str | None,
) -> str:
    """Return the project-relative cover ref, or ``""`` when it escapes."""
    if cover_path is None:
        return ""
    project = Path(project_dir).expanduser().resolve()
    path = Path(cover_path).expanduser().resolve()
    if path == project or project not in path.parents:
        return ""
    return path.relative_to(project).as_posix()


def revalidate_after_asset_change(
    project_dir: Path | str,
    platform: str,
    brief: dict[str, Any] | None,
    *,
    require_upstream: bool = False,
    research_project: Path | str | None = None,
    root: Path | str = graphic_brief.ROOT,
    extra_image_refs: Iterable[str] = (),
    cover_ref: str | None = None,
    cover_path: Path | str | None = None,
) -> graphic_preflight.PreflightReport:
    """Re-run full preflight after asset bytes or paths changed.

    ``cover_ref`` (or the project-relative form of ``cover_path``) binds the
    actual cover file into the effective brief so image visual-review evidence
    and the copy-review semantic fingerprint hash the same bytes.
    """
    if cover_ref is None and cover_path is not None:
        cover_ref = effective_cover_ref(project_dir, cover_path)
    return graphic_preflight.evaluate_preflight(
        project_dir,
        platform,
        brief,
        require_upstream=require_upstream,
        research_project=research_project,
        root=root,
        extra_image_refs=extra_image_refs,
        cover_ref=cover_ref or None,
    )


def check_existing_attempt(
    *,
    platform: str,
    account: str,
    title: str,
    cover: Path | None,
    assets: Sequence[Path] = (),
    article: Path | None = None,
    article_bytes: bytes | None = None,
) -> dict[str, Any] | None:
    """Check whether an identical draft attempt already exists or needs reconciliation."""
    return draft_attempts.existing_attempt_outcome(
        platform=platform,
        account=account,
        article=article,
        article_bytes=article_bytes,
        title=title,
        cover=cover,
        assets=list(assets),
    )


def build_and_write_receipt(
    platform: str,
    project_dir: Path | str,
    *,
    schema: str,
    status: str,
    account_slug: str = "",
    gate: dict[str, Any] | None = None,
    upstream_gate: str | None = None,
    failed_stage: str | None = None,
    reason: str | None = None,
    warnings: Iterable[Any] | None = None,
    extra: dict[str, Any] | None = None,
    preflight: graphic_preflight.PreflightReport | None = None,
    image_evidence: dict[str, Any] | None = None,
    writing_context: dict[str, Any] | None = None,
    content_id: str = "",
    receipt_path: Path | None = None,
    root: Path | str = graphic_brief.ROOT,
) -> tuple[dict[str, Any], Path]:
    """Build, sanitize (pure when ``preflight`` is given), and persist a receipt."""
    project = Path(project_dir)
    payload = graphic_brief.receipt_envelope(
        platform,
        schema=schema,
        status=status,
        account_slug=account_slug,
        gate=gate,
        upstream_gate=upstream_gate,
        failed_stage=failed_stage,
        reason=reason,
        warnings=warnings,
        extra=extra,
    )
    clean = graphic_brief.sanitize_receipt(
        payload,
        project,
        root=root,
        preflight=preflight,
        image_evidence=image_evidence,
        writing_context=writing_context,
        content_id=content_id or None,
    )
    base_path = receipt_path or canonical_receipt_path(platform, project, content_id=content_id)
    base_path.parent.mkdir(parents=True, exist_ok=True)
    written_path = graphic_brief.write_delivery_receipt(base_path, clean)
    return clean, written_path


def write_failure_receipt(
    platform: str,
    project_dir: Path | str,
    *,
    schema: str,
    stage: str,
    reason: str,
    extra: dict[str, Any] | None = None,
    account_slug: str = "",
    gate: dict[str, Any] | None = None,
    upstream_gate: str | None = None,
    warnings: Iterable[Any] | None = None,
    preflight: graphic_preflight.PreflightReport | None = None,
    image_evidence: dict[str, Any] | None = None,
    writing_context: dict[str, Any] | None = None,
    content_id: str = "",
    receipt_path: Path | None = None,
    root: Path | str = graphic_brief.ROOT,
    emit: bool = True,
    flush: bool = False,
    returncode: int = 2,
) -> DeliveryResult:
    """Persist a fail-closed BLOCKED receipt and return a structured result."""
    clean, written = build_and_write_receipt(
        platform,
        project_dir,
        schema=schema,
        status="BLOCKED",
        account_slug=account_slug,
        gate=gate,
        upstream_gate=upstream_gate,
        failed_stage=stage,
        reason=reason,
        warnings=warnings,
        extra=extra,
        preflight=preflight,
        image_evidence=image_evidence,
        writing_context=writing_context,
        content_id=content_id,
        receipt_path=receipt_path,
        root=root,
    )
    if emit:
        print(json.dumps(clean, ensure_ascii=False, indent=2), flush=flush)
    return DeliveryResult(
        platform=platform,
        returncode=returncode,
        ok=False,
        receipt=clean,
        receipt_path=written,
        failed_stage=stage,
        reason=reason,
    )


def write_success_receipt(
    platform: str,
    project_dir: Path | str,
    *,
    schema: str,
    status: str,
    extra: dict[str, Any] | None = None,
    account_slug: str = "",
    gate: dict[str, Any] | None = None,
    upstream_gate: str | None = None,
    warnings: Iterable[Any] | None = None,
    preflight: graphic_preflight.PreflightReport | None = None,
    image_evidence: dict[str, Any] | None = None,
    writing_context: dict[str, Any] | None = None,
    content_id: str = "",
    receipt_path: Path | None = None,
    root: Path | str = graphic_brief.ROOT,
    emit: bool = True,
    flush: bool = False,
    returncode: int = 0,
) -> DeliveryResult:
    """Persist a dry-run or verified delivery receipt and return a structured result."""
    clean, written = build_and_write_receipt(
        platform,
        project_dir,
        schema=schema,
        status=status,
        account_slug=account_slug,
        gate=gate,
        upstream_gate=upstream_gate,
        warnings=warnings,
        extra=extra,
        preflight=preflight,
        image_evidence=image_evidence,
        writing_context=writing_context,
        content_id=content_id,
        receipt_path=receipt_path,
        root=root,
    )
    if emit:
        print(json.dumps(clean, ensure_ascii=False, indent=2), flush=flush)
    return DeliveryResult(
        platform=platform,
        returncode=returncode,
        ok=returncode == 0,
        receipt=clean,
        receipt_path=written,
    )


def run_platform_delivery(
    module: Any,
    request: DeliveryRequest,
) -> DeliveryResult | None:
    """Invoke a platform module's structured ``run_delivery(request)`` interface.

    Returns ``None`` when ``module`` is a legacy or test-monkeypatched stub
    that only implements ``main(argv, ...)``.
    """
    runner = getattr(module, "run_delivery", None)
    if not callable(runner):
        return None
    return runner(request)
