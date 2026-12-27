#!/usr/bin/env python3
"""Unified end-to-end WeChat Official Account (GZH) delivery pipeline.

Runs the complete automated chain from a reviewed project directory:
  brief.json + article.md -> shared brief/DNA/account gate -> theme render
  (article.html) -> validate_gzh_html -> wechat_draft attempt precheck
  -> wechat_draft probe (when --execute) -> wechat_draft publish + readback

Never publishes or mass-sends; stops at a verified platform draft.
"""

from __future__ import annotations

import argparse
import contextlib
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import console_io  # noqa: E402
from contentops.graphic import image_router  # noqa: E402
from contentops.graphic.wechat_theme import render_markdown_to_wechat_html  # noqa: E402
from contentops.platforms import (  # noqa: E402
    delivery_gate,
    delivery_runner,
    graphic_brief,
    graphic_preflight,
    graphic_specs,
    wechat_draft as wechat_draft_mod,
)
from process_utils import hidden_run  # noqa: E402

SCHEMA = "contentops.gzh-deliver/v1"
PLATFORM = "wechat_article"
WECHAT_DRAFT_CLI = ROOT / "scripts" / "wechat_draft.py"
DEFAULT_WECHAT_ENV = ROOT / ".private" / "wechat.env"
#: Tests may patch this to a temporary directory; when left None the module
#: constant from ``contentops.platforms.wechat_draft`` is used.
ATTEMPT_ROOT: Path | None = None
#: Default cover assets copy_review hashes when a brief declares no cover.
_DEFAULT_COVER_REFS = ("assets/cover-235.png", "assets/cover-16x9.png", "assets/cover-169.png")


def _brief_binds_cover(project_dir: Path, brief: dict[str, Any]) -> bool:
    """Whether the brief's copy-review fingerprint resolves to any cover asset."""
    for field in ("cover_art", "cover", "cover_path"):
        value = brief.get(field)
        ref = value.get("path") if isinstance(value, dict) else value
        if str(ref or "").strip():
            return True
    return any((project_dir / ref).is_file() for ref in _DEFAULT_COVER_REFS)


def _easel_gzh_scripts() -> Path:
    """Resolve the active Easel engine's gzh-design scripts directory."""
    from contentops.easel import pins
    from contentops.easel.skill_paths import resolve_skill_dir

    try:
        engine = pins.active(ROOT)
        base = pins.active_root(ROOT)
        return resolve_skill_dir(base, "gzh-design", layout=engine.layout) / "scripts"
    except Exception:  # noqa: BLE001 - registry/tree may be absent on a host
        try:
            candidate = resolve_skill_dir(pins.active_root(ROOT, fallback=True), "gzh-design") / "scripts"
            if (candidate / "validate_gzh_html.py").is_file():
                return candidate
        except Exception:  # noqa: BLE001
            pass
    local_skill_scripts = (
        ROOT / ".runtime" / "workflows" / "gzh_未来智能" / "skills" / "gzh-design-skill" / "scripts"
    )
    if (local_skill_scripts / "validate_gzh_html.py").is_file():
        return local_skill_scripts
    return ROOT / ".runtime" / "easel-v030" / "skills" / "builtin" / "gzh-design" / "scripts"


_EASEL_GZH_SCRIPTS = _easel_gzh_scripts()
VALIDATOR = _EASEL_GZH_SCRIPTS / "validate_gzh_html.py"
WRAP_PREVIEW = _EASEL_GZH_SCRIPTS / "wrap_preview.py"


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _read_env_value(path: Path, key: str) -> str:
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        name, _, value = stripped.partition("=")
        if name.strip() == key:
            return value.strip().strip('"').strip("'")
    return ""


def _attempt_root() -> Path:
    return Path(ATTEMPT_ROOT) if ATTEMPT_ROOT is not None else Path(wechat_draft_mod.ATTEMPT_ROOT)


def _prior_wechat_attempt_refusal(account_slug, *, appid="", article=None, title="",
                                  cover=None, assets=()):
    """A prior UNKNOWN draft attempt blocks both WeChat channels for this account.

    The WeChatSync bridge and the official-API transport keep separate attempt
    stores keyed on different identities (account slug vs AppID digest). An
    unreconciled UNKNOWN attempt in either store must stop the other channel
    from creating another draft for the same account; only a named human
    decision clears it.
    """
    from contentops.platforms import draft_attempts

    if article is not None:
        bridge = draft_attempts.existing_attempt_outcome(
            platform=PLATFORM, account=account_slug, article=article, title=title,
            cover=cover, assets=list(assets))
    else:
        bridge = draft_attempts.pending_reconciliation(platform=PLATFORM, account=account_slug)
    if bridge:
        return bridge
    return wechat_draft_mod.pending_reconciliation(
        state_root=_attempt_root(), appid=str(appid or ""), account=account_slug)


def _run_py(script: Path, args: list[str], *, cwd: Path) -> tuple[int, str]:
    proc = hidden_run(
        [sys.executable, str(script), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    combined = "\n".join(part for part in (out, err) if part)
    return proc.returncode, combined


def _fail(
    stage: str,
    reason: str,
    project_dir: Path,
    extra: dict[str, Any] | None = None,
    *,
    account_slug: str = "",
    gate: dict[str, Any] | None = None,
    upstream_gate: str | None = None,
    warnings: list[Any] | None = None,
    preflight: graphic_preflight.PreflightReport | None = None,
    image_evidence: dict[str, Any] | None = None,
    emit: bool = True,
) -> int:
    return delivery_runner.write_failure_receipt(
        PLATFORM,
        project_dir,
        schema=SCHEMA,
        stage=stage,
        reason=reason,
        extra=extra,
        account_slug=account_slug,
        gate=gate,
        upstream_gate=upstream_gate,
        warnings=warnings,
        preflight=preflight,
        image_evidence=image_evidence,
        emit=emit,
    ).returncode


def _parse_json(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        return text


WECHATSYNC_CDN_HOSTS = ("mmbiz.qpic.cn",)


def _rewrite_wechat_image_srcs(html_text: str, uploads_by_ref: dict[str, str]) -> str:
    """Replace local ``<img src>`` references with uploaded WeChat CDN URLs."""
    rewritten = html_text
    for ref, url in uploads_by_ref.items():
        if not ref or not url:
            continue
        rewritten = rewritten.replace(f'src="{ref}"', f'src="{url}"')
        rewritten = rewritten.replace(f"src='{ref}'", f"src='{url}'")
    return rewritten


def _appmsg_id_from_url(url: str) -> str:
    match = re.search(r"(?:appmsgid|appMsgId)=([0-9]+)", str(url or ""))
    return match.group(1) if match else ""


def _wechat_bridge_readback(context: Any, url: str, title: str, project_dir: Path) -> dict[str, Any]:
    """Open the WeChat draft edit URL in the logged-in session and check title/body."""
    page = context.new_page()
    screenshot_name = ""
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        page.wait_for_timeout(4000)
        texts: list[str] = []
        try:
            texts.append(page.evaluate("document.body ? document.body.innerText : ''") or "")
        except Exception:  # noqa: BLE001
            pass
        for frame in list(page.frames)[1:]:
            try:
                texts.append(frame.evaluate("document.body ? document.body.innerText : ''") or "")
            except Exception:  # noqa: BLE001
                pass
        input_values = ""
        try:
            input_values = str(page.evaluate(
                "Array.from(document.querySelectorAll('input, textarea')).map(e => e.value || '').join(' ')"
            ) or "")
        except Exception:  # noqa: BLE001
            pass
        combined = "\n".join(texts) + "\n" + input_values
        normalized = " ".join(combined.split())
        screenshot = project_dir / "wechat-draft-readback.png"
        try:
            page.screenshot(path=str(screenshot), full_page=False)
            screenshot_name = screenshot.name
        except Exception:  # noqa: BLE001
            screenshot_name = ""
    finally:
        page.close()
    title_ok = bool(title) and " ".join(str(title).split()) in normalized
    body_chars = max((len(t) for t in texts), default=0)
    return {
        "ok": title_ok and body_chars > 200,
        "title_ok": title_ok,
        "body_chars": body_chars,
        "screenshot": screenshot_name,
    }


def _execute_wechatsync_draft(
    *,
    project_dir: Path,
    brief: dict[str, Any],
    account_slug: str,
    title: str,
    html_text: str,
    inline_refs: list[str],
    cover_path: Path,
    upstream: dict[str, Any],
    gate_dict: dict[str, Any],
    upstream_gate: str,
    brief_validation: Any,
    preflight: graphic_preflight.PreflightReport | None = None,
    image_evidence: dict[str, Any] | None = None,
    emit: bool = True,
    session: dict[str, Any] | None = None,
) -> delivery_runner.DeliveryResult:
    """Create the WeChat Official Account draft via the WeChatSync browser bridge.

    Same gates as the API path (brief, upstream review, HTML validation, image
    review, attempt precheck); images are uploaded through the extension and
    the draft is created by ``wechatsync sync -p weixin`` in the account's
    isolated profile. No official AppID/AppSecret is used.
    """
    from contentops.platforms import account_profiles, draft_attempts, wcs_bridge

    warnings = list(brief_validation.warnings)
    ref_to_path: dict[str, Path] = {}
    image_paths: list[Path] = []
    for ref in inline_refs:
        p = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
        p = p.resolve()
        ref_to_path[ref] = p
        if p not in image_paths:
            image_paths.append(p)
    cover_resolved = cover_path.resolve()

    def _fail_res(
        stage: str,
        reason: str,
        extra: dict[str, Any] | None = None,
        *,
        account_slug: str = account_slug,
        gate: dict[str, Any] | None = gate_dict,
        upstream_gate: str | None = upstream_gate,
        warnings: list[Any] | None = warnings,
        preflight: graphic_preflight.PreflightReport | None = preflight,
        image_evidence: dict[str, Any] | None = image_evidence,
    ) -> delivery_runner.DeliveryResult:
        return delivery_runner.write_failure_receipt(
            PLATFORM,
            project_dir,
            schema=SCHEMA,
            stage=stage,
            reason=reason,
            extra=extra,
            account_slug=account_slug,
            gate=gate,
            upstream_gate=upstream_gate,
            warnings=warnings,
            preflight=preflight,
            image_evidence=image_evidence,
            emit=emit,
        )

    # A prior UNKNOWN draft attempt (either WeChat channel) is checked before
    # any account probe, image pre-upload or upload-HTML write.
    prior = _prior_wechat_attempt_refusal(
        account_slug, article=project_dir / "article.html", title=title,
        cover=cover_path, assets=image_paths)
    if prior:
        return _fail_res("draft_attempt", str(prior.get("reason") or prior.get("status")),
                         {"attempt": prior})

    def _run(active_session: dict[str, Any]) -> delivery_runner.DeliveryResult:
        rows = wcs_bridge.session_accounts(active_session)
        entry = rows.get("微信公众号") or {}
        if not entry.get("logged_in"):
            return _fail_res(
                "auth_probe",
                "WeChatSync 公众号未登录：请在账号独立 profile 中登录 mp.weixin.qq.com",
                {"wechat_logged_in": False},
            )
        upload_paths = list(image_paths)
        if cover_resolved not in upload_paths:
            upload_paths.append(cover_resolved)
        up = wcs_bridge.preupload_images(
            upload_paths, platform="weixin", token=str(active_session.get("token") or ""),
            retries=3, timeout_ms=45_000, expected_host_substrings=WECHATSYNC_CDN_HOSTS,
        )
        if not up.get("ok"):
            return _fail_res(
                "image_preupload", "公众号正文图片预上传失败；已阻止推送避免裂图",
                {"upload": up},
            )
        uploads = up.get("uploads") or {}
        ref_map = {ref: str(uploads.get(str(p)) or "") for ref, p in ref_to_path.items()}
        missing = [ref for ref, url in ref_map.items() if not url]
        cover_url = str(uploads.get(str(cover_resolved)) or "")
        if missing or not cover_url:
            return _fail_res(
                "image_preupload", "公众号图片上传结果缺失",
                {"missing": missing, "cover_uploaded": bool(cover_url)},
            )
        upload_html = _rewrite_wechat_image_srcs(
            html_text, {ref: url for ref, url in ref_map.items() if url})
        upload_html_path = project_dir / "article.wechat.upload.html"
        upload_html_path.write_text(upload_html, encoding="utf-8")
        substitutions = []
        for ref, url in ref_map.items():
            if not url:
                continue
            substitutions.append((f'src="{ref}"', f'src="{url}"'))
            substitutions.append((f"src='{ref}'", f"src='{url}'"))
        delivery_gate.register_transport_file(PLATFORM, project_dir / "article.html", upload_html_path, substitutions)

        def _send() -> dict[str, Any]:
            return wcs_bridge.run_cli(
                ["sync", str(upload_html_path.resolve()), "-p", "weixin", "--title", title, "--cover", cover_url],
                timeout_ms=120_000, token=str(active_session.get("token") or ""),
            )

        # The attempt identity binds the reviewed rendition, not the transient
        # CDN-rewritten upload HTML: a fresh pre-upload returns new image URLs
        # on every run, and keying on them would let a separate run resend a
        # draft whose previous outcome is still UNKNOWN.
        submitted = draft_attempts.submit_platform_draft_once(
            platform=PLATFORM, account=account_slug, article=project_dir / "article.html",
            title=title, cover=cover_path, assets=image_paths, send=_send,
        )
        if isinstance(submitted, dict) and "attempt_id" in submitted:
            return _fail_res(
                "draft_attempt", str(submitted.get("reason") or submitted.get("status")),
                {"attempt": submitted},
            )
        parsed = wcs_bridge.parse_sync_result(str(submitted.get("stdout") or ""))
        if not submitted.get("bridge_connected") or not parsed.get("ok") or not parsed.get("url"):
            return _fail_res(
                "sync_push", parsed.get("reason") or "WECHATSYNC_WEIXIN_FAILED",
                {"sync": parsed,
                 "stdout": str(submitted.get("stdout") or "")[-1200:],
                 "stderr": str(submitted.get("stderr") or "")[-400:]},
            )
        draft_url = str(parsed["url"])
        readback = _wechat_bridge_readback(active_session.get("context"), draft_url, title, project_dir)
        appmsg_id = _appmsg_id_from_url(draft_url)
        if not readback.get("ok"):
            return _fail_res(
                "draft_readback", "DRAFT_READBACK_FAILED",
                {"readback": readback, "draft_appmsgid": appmsg_id},
            )
        return delivery_runner.write_success_receipt(
            PLATFORM,
            project_dir,
            schema=SCHEMA,
            status="DRAFT_VERIFIED",
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=warnings,
            preflight=preflight,
            image_evidence=image_evidence,
            emit=emit,
            extra={
                "reviewed_semantic_sha256": graphic_brief.reviewed_semantic_sha256(upstream),
                "content_id": brief.get("content_id"),
                "channel": "wechatsync:weixin",
                "draft_appmsgid": appmsg_id,
                "readback": readback,
                "html_path": graphic_brief.relative_ref(project_dir / "article.html", project_dir),
                "cover_path": graphic_brief.relative_ref(cover_path, project_dir),
                "schema_state": brief_validation.schema_state,
            },
        )

    try:
        if session is not None:
            with contextlib.nullcontext(session) as active:
                return _run(active)
        from playwright.sync_api import sync_playwright
        from contentops.graphic.browser_runtime import ensure_playwright_browsers_path

        ensure_playwright_browsers_path()
        profile_dir = account_profiles.wechatsync_profile_dir(account_slug)
        with sync_playwright() as pw:
            with wcs_bridge.bridge_session(
                pw, open_url="https://mp.weixin.qq.com/", profile_dir=profile_dir
            ) as active:
                return _run(active)
    except wcs_bridge.BridgeError as exc:
        return _fail_res(
            "bridge_boot",
            str(exc),
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=warnings,
            preflight=preflight,
            image_evidence=image_evidence,
        )


def _deliver(
    *,
    project_dir: Path,
    cover: str = "",
    regen_cover: bool = False,
    regen_images: bool = False,
    image_mode: str = "auto",
    channel: str = "api",
    env: str = "",
    require_upstream_review: bool = False,
    execute: bool = False,
    session: dict[str, Any] | None = None,
    emit: bool = True,
) -> delivery_runner.DeliveryResult:
    project_dir = Path(project_dir).expanduser().resolve()
    brief_path = project_dir / "brief.json"
    md_path = project_dir / "article.md"

    def _fail_res(
        stage: str,
        reason: str,
        extra: dict[str, Any] | None = None,
        *,
        account_slug: str = "",
        gate: dict[str, Any] | None = None,
        upstream_gate: str | None = None,
        warnings: list[Any] | None = None,
        preflight: graphic_preflight.PreflightReport | None = None,
        image_evidence: dict[str, Any] | None = None,
    ) -> delivery_runner.DeliveryResult:
        return delivery_runner.write_failure_receipt(
            PLATFORM,
            project_dir,
            schema=SCHEMA,
            stage=stage,
            reason=reason,
            extra=extra,
            account_slug=account_slug,
            gate=gate,
            upstream_gate=upstream_gate,
            warnings=warnings,
            preflight=preflight,
            image_evidence=image_evidence,
            emit=emit,
        )

    if not brief_path.is_file():
        return _fail_res("brief_check", f"缺少 brief.json: {brief_path}")
    if not md_path.is_file():
        return _fail_res("markdown_check", f"缺少 article.md: {md_path}")

    try:
        brief = graphic_brief.load_delivery_brief(project_dir, PLATFORM)
    except graphic_brief.BriefError as exc:
        return _fail_res("brief_check", str(exc))

    cover_path = Path(cover).expanduser().resolve() if cover else (project_dir / "assets" / "cover-235.png")
    cover_blockers: list[str] = []
    if cover and (cover_path == project_dir or project_dir not in cover_path.parents):
        cover_blockers.append(f"REF_ESCAPES_PROJECT:cover:{cover_path}")
    actual_cover_ref = "" if cover_blockers else cover_path.relative_to(project_dir).as_posix()
    # Bind an explicit --cover into the brief only when copy_review already
    # resolves a cover for this brief. Without --cover the brief must keep its
    # exact approved fingerprint, and a bare brief with no cover must not gain
    # one; the actual cover is still checked via image_review_evidence.
    binds_cover = bool(actual_cover_ref and cover and _brief_binds_cover(project_dir, brief))
    effective_brief = (
        {**brief, "cover": actual_cover_ref} if binds_cover else brief
    )
    extra_cover_refs = (
        [actual_cover_ref] if (actual_cover_ref and cover and not binds_cover) else []
    )

    preflight = graphic_preflight.evaluate_preflight(
        project_dir,
        PLATFORM,
        effective_brief,
        require_upstream=require_upstream_review,
        extra_image_refs=extra_cover_refs,
    )
    brief_validation = preflight.validation
    account_slug = preflight.account_slug
    upstream = preflight.upstream
    upstream_gate = str(upstream.get("status") or "NOT_CONFIGURED")
    warnings = list(brief_validation.warnings)
    image_evidence = preflight.image_evidence

    title = str(brief.get("title") or "").strip()
    digest = str(brief.get("digest") or "").strip()
    highlights = brief.get("highlights") if isinstance(brief.get("highlights"), list) else None

    md_text = preflight.copy_text
    shared_shape = graphic_specs.shape(PLATFORM, title, md_text)
    limit_blockers = list(shared_shape.get("blockers") or [])

    # Shared brief/account/gate validation runs before any render, cover
    # Playwright or network probe.
    limit_set = set(limit_blockers)
    image_blockers = list(image_evidence.get("blockers") or [])
    image_blocker_set = set(image_blockers)
    non_limit_brief_blockers = [
        b for b in brief_validation.blockers
        if b not in limit_set and b not in image_blocker_set
    ]
    early_blockers = list(dict.fromkeys([
        *non_limit_brief_blockers,
        *image_blockers,
        *list(upstream.get("blockers") or []),
        *limit_blockers,
        *cover_blockers,
    ]))
    gate = delivery_runner.authorize_delivery(
        PLATFORM,
        blockers=early_blockers,
        publish_authorized_claim=bool(brief.get("publish_authorized")),
        mode="draft",
    )
    gate_dict = gate.to_dict()

    if cover_blockers:
        return _fail_res(
            "brief_check",
            "; ".join(cover_blockers),
            {"blockers": cover_blockers},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=warnings,
            preflight=preflight,
            image_evidence=image_evidence,
        )

    if image_blockers:
        image_gate = delivery_runner.authorize_delivery(
            PLATFORM,
            blockers=image_blockers,
            publish_authorized_claim=bool(brief.get("publish_authorized")),
            mode="draft",
        )
        return _fail_res(
            "image_review",
            "; ".join(image_blockers),
            {"image_evidence": image_evidence, "blockers": image_blockers},
            account_slug=account_slug,
            gate=image_gate.to_dict(),
            upstream_gate=upstream_gate,
            warnings=warnings,
            preflight=preflight,
            image_evidence=image_evidence,
        )

    if non_limit_brief_blockers:
        return _fail_res(
            "brief_check",
            "; ".join(non_limit_brief_blockers),
            {"blockers": non_limit_brief_blockers, "schema_state": brief_validation.schema_state},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=warnings,
            preflight=preflight,
        )
    if not upstream.get("ok"):
        return _fail_res(
            "upstream_review",
            "; ".join(upstream.get("blockers") or ["UPSTREAM_REVIEW_BLOCKED"]),
            {"blockers": list(upstream.get("blockers") or []), "upstream": upstream},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate="BLOCKED",
            warnings=warnings,
            preflight=preflight,
        )
    if limit_blockers:
        return _fail_res(
            "content_limits",
            "; ".join(limit_blockers),
            {"blockers": limit_blockers},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=warnings,
            preflight=preflight,
        )
    if len(md_text.strip()) < 200:
        return _fail_res(
            "markdown_check",
            "article.md 正文过短（<200 字符），不符合可验收交付标准",
            {"blockers": ["BODY_TOO_SHORT"]},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=warnings,
            preflight=preflight,
        )
    if not gate.allowed:
        return _fail_res(
            "delivery_gate",
            "; ".join(gate.reasons),
            {"gate": gate_dict},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=warnings,
            preflight=preflight,
        )

    # Render Markdown -> WeChat-safe inline-CSS HTML
    html_text = render_markdown_to_wechat_html(
        md_text,
        account_slug=account_slug,
        highlights=[str(h) for h in highlights] if highlights else None,
    )
    html_path = project_dir / "article.html"
    html_path.write_text(html_text, encoding="utf-8")

    if regen_images:
        image_router.ensure_inline_images(
            PLATFORM,
            project_dir=project_dir,
            brief=brief,
            md_text=md_text,
            regen=True,
            mode=image_mode,
        )

    # Pre-check all inline local images exist before calling validator or API
    inline_refs = wechat_draft_mod.extract_local_image_refs(html_text)
    missing_imgs: list[str] = []
    for ref in inline_refs:
        p = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
        if not p.is_file():
            missing_imgs.append(ref)
    if missing_imgs:
        return _fail_res(
            "inline_images_check",
            f"正文插图缺失: {', '.join(missing_imgs)}",
            {"blockers": [f"INLINE_IMAGE_MISSING:{ref}" for ref in missing_imgs]},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=warnings,
            preflight=preflight,
        )

    if regen_cover:
        image_router.ensure_cover(
            PLATFORM,
            project_dir=project_dir,
            brief=brief,
            cover_path=cover_path,
            regen=bool(regen_cover),
            mode=image_mode,
        )
    if not cover_path.is_file():
        return _fail_res(
            "cover_check",
            f"缺少封面图: {cover_path}",
            {"blockers": ["COVER_REQUIRED"]},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=warnings,
            preflight=preflight,
        )

    assets_changed = bool(regen_cover or regen_images)
    if assets_changed:
        # After --regen-cover the bytes on disk may no longer match the brief's
        # declared cover, so bind the actual cover ref before revalidating
        # image evidence and the copy-review fingerprint.
        revalidate_binds_cover = bool(actual_cover_ref) and (
            regen_cover or (bool(cover) and _brief_binds_cover(project_dir, brief))
        )
        revalidate_brief = (
            {**brief, "cover": actual_cover_ref} if revalidate_binds_cover else brief
        )
        revalidate_extra = (
            [actual_cover_ref]
            if (actual_cover_ref and cover and not revalidate_binds_cover)
            else []
        )
        preflight = delivery_runner.revalidate_after_asset_change(
            project_dir,
            PLATFORM,
            revalidate_brief,
            require_upstream=require_upstream_review,
            extra_image_refs=revalidate_extra,
        )
        brief_validation = preflight.validation
        account_slug = preflight.account_slug
        upstream = preflight.upstream
        upstream_gate = str(upstream.get("status") or "NOT_CONFIGURED")
        warnings = list(brief_validation.warnings)
        image_evidence = preflight.image_evidence
        limit_blockers = list(shared_shape.get("blockers") or [])
        limit_set = set(limit_blockers)
        image_blockers = list(image_evidence.get("blockers") or [])
        image_blocker_set = set(image_blockers)
        non_limit_brief_blockers = [
            b for b in brief_validation.blockers
            if b not in limit_set and b not in image_blocker_set
        ]
        early_blockers = list(dict.fromkeys([
            *non_limit_brief_blockers,
            *image_blockers,
            *list(upstream.get("blockers") or []),
            *limit_blockers,
        ]))
        gate = delivery_runner.authorize_delivery(
            PLATFORM,
            blockers=early_blockers,
            publish_authorized_claim=bool(brief.get("publish_authorized")),
            mode="draft",
        )
        gate_dict = gate.to_dict()
        if not image_evidence.get("ok"):
            image_blockers = list(image_evidence.get("blockers") or ["IMAGE_VISUAL_REVIEW_REQUIRED"])
            image_gate = delivery_runner.authorize_delivery(
                PLATFORM,
                blockers=image_blockers,
                publish_authorized_claim=bool(brief.get("publish_authorized")),
                mode="draft",
            )
            return _fail_res(
                "image_review",
                "; ".join(image_blockers),
                {"image_evidence": image_evidence, "blockers": image_blockers},
                account_slug=account_slug,
                gate=image_gate.to_dict(),
                upstream_gate=upstream_gate,
                warnings=warnings,
                preflight=preflight,
                image_evidence=image_evidence,
            )
        if non_limit_brief_blockers:
            return _fail_res(
                "brief_check",
                "; ".join(non_limit_brief_blockers),
                {"blockers": non_limit_brief_blockers, "schema_state": brief_validation.schema_state},
                account_slug=account_slug,
                gate=gate_dict,
                upstream_gate=upstream_gate,
                warnings=warnings,
                preflight=preflight,
                image_evidence=image_evidence,
            )
        if not upstream.get("ok"):
            return _fail_res(
                "upstream_review",
                "; ".join(upstream.get("blockers") or ["UPSTREAM_REVIEW_BLOCKED"]),
                {"blockers": list(upstream.get("blockers") or []), "upstream": upstream},
                account_slug=account_slug,
                gate=gate_dict,
                upstream_gate="BLOCKED",
                warnings=warnings,
                preflight=preflight,
                image_evidence=image_evidence,
            )
        if limit_blockers:
            return _fail_res(
                "content_limits",
                "; ".join(limit_blockers),
                {"blockers": limit_blockers},
                account_slug=account_slug,
                gate=gate_dict,
                upstream_gate=upstream_gate,
                warnings=warnings,
                preflight=preflight,
                image_evidence=image_evidence,
            )
        if not gate.allowed:
            return _fail_res(
                "delivery_gate",
                "; ".join(gate.reasons),
                {"gate": gate_dict},
                account_slug=account_slug,
                gate=gate_dict,
                upstream_gate=upstream_gate,
                warnings=warnings,
                preflight=preflight,
                image_evidence=image_evidence,
            )

    # Validate HTML against WeChat editor rules.
    # Missing validator MUST still block --execute external draft creation,
    # while dry-run emits a self-contained warning preview so a human can review
    # content without being blocked by an optional local runtime tree.
    validator_missing = not VALIDATOR.is_file()
    if validator_missing and execute:
        return _fail_res(
            "html_validate",
            f"缺少校验脚本: {VALIDATOR}",
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            preflight=preflight,
            image_evidence=image_evidence,
        )
    if not validator_missing:
        rc, val_out = _run_py(VALIDATOR, [str(html_path)], cwd=ROOT)
        if rc != 0:
            return _fail_res(
                "html_validate",
                "article.html 未通过微信合规校验",
                {"validator_output": val_out},
                account_slug=account_slug,
                gate=gate_dict,
                upstream_gate=upstream_gate,
                warnings=warnings,
                preflight=preflight,
                image_evidence=image_evidence,
            )

    preview_path = project_dir / "preview.html"
    if WRAP_PREVIEW.is_file():
        _run_py(WRAP_PREVIEW, [str(html_path), str(preview_path)], cwd=ROOT)
    elif validator_missing:
        from html import escape as _esc
        banner = (
            "<div style='background:#FEF2F2;border:1px solid #DC2626;color:#991B1B;"
            "padding:12px 16px;margin:16px auto;max-width:677px;font-family:sans-serif;"
            "font-size:13px;border-radius:6px;'>"
            "<strong>PREVIEW_ONLY · HTML_VALIDATOR_MISSING:</strong> "
            f"未找到校验脚本 ({_esc(VALIDATOR.name)})，仅用于人工内容预览，--execute 外推已阻断。"
            "</div>"
        )
        preview_path.write_text(
            "<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'/>"
            f"<title>{_esc(title)} · 公众号预览</title></head>"
            "<body style='margin:0;padding:16px;background:#F5F5F5;'>"
            f"{banner}<div style='max-width:677px;margin:0 auto;background:#FFF;"
            f"padding:24px;border-radius:8px;'>{html_text}</div></body></html>\n",
            encoding="utf-8",
        )

    # Shape once with the same placeholder media id the transport uses, so
    # hard title/body limits are blockers and the attempt key is identical.
    dna = graphic_brief.load_dna(account_slug) or {}
    shaped = wechat_draft_mod.build_articles(
        {"title": title, "digest": digest, "content": html_text},
        dna,
        thumb_media_id="<cover-upload-id>",
    )
    shape_blockers = [
        f"{issue.get('code')}:{issue.get('detail')}"
        for issue in shaped.get("issues", [])
        if issue.get("severity") == "blocker"
    ]
    if shaped.get("state") != "READY_FOR_DRAFT" or shape_blockers:
        return _fail_res(
            "content_limits",
            "; ".join(shape_blockers) or "GZH 成稿未通过硬门禁",
            {"blockers": shape_blockers, "issues": shaped.get("issues", [])},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=warnings,
            preflight=preflight,
            image_evidence=image_evidence,
        )

    # Write article.json for wechat_draft.py
    article_json_path = project_dir / "article.json"
    article_json_path.write_text(
        json.dumps({
            "account_slug": account_slug,
            "title": title,
            "digest": digest,
            "publish_authorized": bool(brief.get("publish_authorized")),
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    if not execute:
        rc, plan_out = _run_py(
            WECHAT_DRAFT_CLI,
            ["plan", "--article", str(article_json_path), "--html", str(html_path), "--cover", str(cover_path)],
            cwd=ROOT,
        )
        if rc != 0:
            return _fail_res(
                "draft_plan",
                "wechat_draft plan 失败",
                {"plan_output": plan_out, "issues": shaped.get("issues", [])},
                account_slug=account_slug,
                gate=gate_dict,
                upstream_gate=upstream_gate,
                warnings=warnings,
                preflight=preflight,
                image_evidence=image_evidence,
            )
        warnings_out = list(warnings) + [
            issue.get("code") for issue in shaped.get("issues", []) if issue.get("severity") == "warning"
        ]
        if validator_missing:
            warnings_out.append("HTML_VALIDATOR_MISSING")
        return delivery_runner.write_success_receipt(
            PLATFORM,
            project_dir,
            schema=SCHEMA,
            status="PREVIEW_ONLY" if validator_missing else "DRY_RUN_READY",
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=warnings_out,
            preflight=preflight,
            image_evidence=image_evidence,
            emit=emit,
            extra={
                "article_json_path": graphic_brief.relative_ref(article_json_path, project_dir),
                "html_path": graphic_brief.relative_ref(html_path, project_dir),
                "cover_path": graphic_brief.relative_ref(cover_path, project_dir),
                "preview_html": graphic_brief.relative_ref(preview_path, project_dir) if preview_path.is_file() else None,
                "validator_status": "MISSING" if validator_missing else "PASSED",
                "execute_allowed": not validator_missing,
                "schema_state": brief_validation.schema_state,
                "issues": shaped.get("issues", []),
                "copy_style": preflight.copy_style_audit,
                "plan": _parse_json(plan_out),
            },
        )

    if channel == "wechatsync":
        return _execute_wechatsync_draft(
            project_dir=project_dir, brief=brief, account_slug=account_slug, title=title,
            html_text=html_text, inline_refs=inline_refs, cover_path=cover_path,
            upstream=upstream, gate_dict=gate_dict, upstream_gate=upstream_gate,
            brief_validation=brief_validation, preflight=preflight,
            image_evidence=image_evidence, emit=emit, session=session,
        )

    env_raw = env or (str(DEFAULT_WECHAT_ENV) if DEFAULT_WECHAT_ENV.is_file() else "")
    if not env_raw:
        return _fail_res(
            "probe",
            f"--execute 需要提供 --env <wechat.env>（或将凭证放到默认路径 {DEFAULT_WECHAT_ENV.relative_to(ROOT)}）",
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            preflight=preflight,
            image_evidence=image_evidence,
        )

    env_path = Path(env_raw).expanduser().resolve()
    appid_key, _ = wechat_draft_mod.credential_keys_for(account_slug)
    appid = _read_env_value(env_path, appid_key)
    if appid:
        identity = dict(shaped["article"])
        if inline_refs:
            inline_hashes: list[str] = []
            for ref in inline_refs:
                p = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
                inline_hashes.append(_sha256_file(p))
            identity["inline_sha256"] = inline_hashes
        existing = wechat_draft_mod.existing_attempt_outcome(
            state_root=_attempt_root(),
            appid=appid,
            shaped_article=identity,
            cover_digest=_sha256_file(cover_path),
            account=account_slug,
        )
        if not existing:
            # The bridge channel keeps its own attempt store for the same
            # account; an unreconciled UNKNOWN there also blocks this channel.
            existing = _prior_wechat_attempt_refusal(account_slug, appid=appid)
        if existing:
            return _fail_res(
                "draft_attempt",
                str(existing.get("reason") or existing.get("status")),
                {"attempt": existing},
                account_slug=account_slug,
                gate=gate_dict,
                upstream_gate=upstream_gate,
                preflight=preflight,
                image_evidence=image_evidence,
            )

    # Probe credentials + IP whitelist before uploading assets
    rc, probe_out = _run_py(
        WECHAT_DRAFT_CLI,
        ["probe", "--account", account_slug, "--env", str(env_path), "--execute"],
        cwd=ROOT,
    )
    if rc != 0:
        return _fail_res(
            "probe",
            "微信连通性探测失败",
            {"probe_output": probe_out},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            preflight=preflight,
            image_evidence=image_evidence,
        )

    receipt_out = project_dir / "publish-receipt.json"
    from wechat_draft import _run_transport

    output = StringIO()
    with redirect_stdout(output):
        rc = _run_transport([
            "publish",
            "--article", str(article_json_path),
            "--html", str(html_path),
            "--cover", str(cover_path),
            "--env", str(env_path),
            "--out", str(receipt_out),
            "--execute",
        ], delivery=True)
    pub_out = output.getvalue().strip()
    pub_data = _parse_json(pub_out)
    if not isinstance(pub_data, dict):
        pub_data = None
    if rc != 0:
        extra: dict[str, Any] = {"publish_output": pub_out}
        stage = "publish"
        if pub_data:
            extra["publish_receipt"] = pub_data
            status = str(pub_data.get("status") or "")
            attempt_status = {
                "RECONCILIATION_REQUIRED": "reconciliation_required",
                "EXISTING_DRAFT_ID": "existing_draft_id",
                "MANUALLY_RECONCILED": "manually_reconciled",
            }.get(status)
            if attempt_status:
                stage = "draft_attempt"
                extra["attempt"] = {
                    "attempt_id": pub_data.get("attempt_id"),
                    "status": attempt_status,
                    "reason": pub_data.get("reason"),
                }
        return _fail_res(
            stage,
            "草稿推送或回读校验失败",
            extra,
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            preflight=preflight,
            image_evidence=image_evidence,
        )

    pub_data = pub_data or {}
    return delivery_runner.write_success_receipt(
        PLATFORM,
        project_dir,
        schema=SCHEMA,
        status=str(pub_data.get("status") or "DRAFT_CREATED"),
        account_slug=account_slug,
        gate=gate_dict,
        upstream_gate=upstream_gate,
        warnings=warnings,
        preflight=preflight,
        image_evidence=image_evidence,
        emit=emit,
        extra={
            "reviewed_semantic_sha256": graphic_brief.reviewed_semantic_sha256(upstream),
            "content_id": brief.get("content_id"),
            "media_id": pub_data.get("media_id"),
            "cover_media_id": (pub_data.get("cover") or {}).get("media_id"),
            "inline_images": pub_data.get("inline_images", []),
            "readback": pub_data.get("readback"),
            "article_json_path": graphic_brief.relative_ref(article_json_path, project_dir),
            "html_path": graphic_brief.relative_ref(html_path, project_dir),
            "cover_path": graphic_brief.relative_ref(cover_path, project_dir),
            "preview_html": graphic_brief.relative_ref(preview_path, project_dir) if preview_path.is_file() else None,
            "publish_receipt": graphic_brief.relative_ref(receipt_out, project_dir),
            "schema_state": brief_validation.schema_state,
        },
    )


def run_delivery(request: delivery_runner.DeliveryRequest) -> delivery_runner.DeliveryResult:
    return _deliver(
        project_dir=request.project_dir,
        channel=request.wechat_channel,
        require_upstream_review=request.require_upstream_review,
        execute=request.execute,
        session=request.session,
        emit=request.emit,
    )


def main(argv: list[str] | None = None, *, session: dict[str, Any] | None = None) -> int:
    console_io.configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", required=True, help="Project directory containing brief.json & article.md")
    parser.add_argument("--cover", default="", help="Cover image path (defaults to assets/cover-235.png in project)")
    parser.add_argument("--regen-cover", action="store_true", help="Regenerate 1800x766 cover via unified image_router (codex -> minimax -> html)")
    parser.add_argument("--regen-images", action="store_true", help="Regenerate inline Markdown images via unified image_router")
    parser.add_argument("--image-mode", choices=("auto", "pure-ai", "html"), default="auto",
                        help="Image generation mode for image_router")
    parser.add_argument("--channel", choices=("api", "wechatsync"), default="api",
                        help="Draft channel: official API (wechatpy:draft, default) or WeChatSync browser bridge (weixin)")
    parser.add_argument(
        "--env",
        default="",
        help="WeChat credential env path (defaults to .private/wechat.env when present)",
    )
    parser.add_argument("--require-upstream-review", action="store_true",
                        help="Require approved pre-copy research + delivery copy review")
    parser.add_argument("--execute", action="store_true", help="Actually probe & create WeChat draft (never mass-sends)")
    args = parser.parse_args(argv)

    if args.execute:
        if delivery_gate.refuse_unreviewed_execute(
                PLATFORM, args.project, regenerate=args.regen_cover or args.regen_images):
            return 2

    if (args.regen_cover or args.regen_images) and not args.execute:
        parser.error("image generation is not allowed in preview mode; use scripts/graphic_image.py generate")

    return _deliver(
        project_dir=Path(args.project),
        cover=args.cover,
        regen_cover=args.regen_cover,
        regen_images=args.regen_images,
        image_mode=args.image_mode,
        channel=args.channel,
        env=args.env,
        require_upstream_review=args.require_upstream_review,
        execute=args.execute,
        session=session,
        emit=True,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
