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
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.graphic.wechat_theme import render_markdown_to_wechat_html, render_wechat_cover_html  # noqa: E402
from contentops.platforms import (  # noqa: E402
    delivery_gate,
    graphic_brief,
    graphic_specs,
    wechat_draft as wechat_draft_mod,
)
from process_utils import hidden_run  # noqa: E402

SCHEMA = "contentops.gzh-deliver/v1"
PLATFORM = "wechat_article"
WECHAT_DRAFT_CLI = ROOT / "scripts" / "wechat_draft.py"
#: Tests may patch this to a temporary directory; when left None the module
#: constant from ``contentops.platforms.wechat_draft`` is used.
ATTEMPT_ROOT: Path | None = None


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
            return resolve_skill_dir(pins.active_root(ROOT, fallback=True), "gzh-design") / "scripts"
        except Exception:  # noqa: BLE001
            return (ROOT / ".runtime" / "easel-v030" / "skills" / "builtin"
                    / "gzh-design" / "scripts")


_EASEL_GZH_SCRIPTS = _easel_gzh_scripts()
VALIDATOR = _EASEL_GZH_SCRIPTS / "validate_gzh_html.py"
WRAP_PREVIEW = _EASEL_GZH_SCRIPTS / "wrap_preview.py"


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass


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
) -> int:
    payload = graphic_brief.receipt_envelope(
        PLATFORM,
        schema=SCHEMA,
        status="BLOCKED",
        account_slug=account_slug,
        gate=gate,
        upstream_gate=upstream_gate,
        failed_stage=stage,
        reason=reason,
        warnings=warnings,
        extra=extra,
    )
    payload = graphic_brief.sanitize_receipt(payload, project_dir)
    (project_dir / "gzh-delivery-receipt.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 2


def _parse_json(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        return text


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", required=True, help="Project directory containing brief.json & article.md")
    parser.add_argument("--cover", default="", help="Cover image path (defaults to assets/cover-235.png in project)")
    parser.add_argument("--regen-cover", action="store_true", help="Render 1800x766 (2.35:1 + 1:1 safe zone) cover from brief.json")
    parser.add_argument("--env", default="", help="Out-of-repo wechat.env credential path")
    parser.add_argument("--require-upstream-review", action="store_true",
                        help="Require approved pre-copy research + delivery copy review")
    parser.add_argument("--execute", action="store_true", help="Actually probe & create WeChat draft (never mass-sends)")
    args = parser.parse_args(argv)

    project_dir = Path(args.project).expanduser().resolve()
    brief_path = project_dir / "brief.json"
    md_path = project_dir / "article.md"
    if not brief_path.is_file():
        return _fail("brief_check", f"缺少 brief.json: {brief_path}", project_dir)
    if not md_path.is_file():
        return _fail("markdown_check", f"缺少 article.md: {md_path}", project_dir)

    try:
        brief = graphic_brief.load_delivery_brief(project_dir, PLATFORM)
    except graphic_brief.BriefError as exc:
        return _fail("brief_check", str(exc), project_dir)

    brief_validation = graphic_brief.validate_delivery_brief(brief, PLATFORM, project_dir)
    account_slug = brief_validation.account_slug
    upstream = graphic_brief.upstream_review_state(
        project_dir, brief, require=args.require_upstream_review)
    upstream_gate = str(upstream.get("status") or "NOT_CONFIGURED")

    title = str(brief.get("title") or "").strip()
    digest = str(brief.get("digest") or "").strip()
    highlights = brief.get("highlights") if isinstance(brief.get("highlights"), list) else None

    rules = graphic_specs.rules(PLATFORM)
    md_text = md_path.read_text(encoding="utf-8")
    limit_blockers: list[str] = []
    if title and rules["title_max_hard"] and len(title) > rules["title_max_hard"]:
        limit_blockers.append(
            f"TITLE_OVER_HARD:{len(title)}>{rules['title_max_hard']}")
    if rules["body_max_hard"] and len(md_text) > rules["body_max_hard"]:
        limit_blockers.append(
            f"BODY_OVER_HARD:{len(md_text)}>{rules['body_max_hard']}")

    # Shared brief/account/gate validation runs before any render, cover
    # Playwright or network probe.
    early_blockers = list(brief_validation.blockers) + list(upstream.get("blockers") or []) + limit_blockers
    gate = delivery_gate.authorize_delivery(
        PLATFORM,
        blockers=early_blockers,
        publish_authorized_claim=bool(brief.get("publish_authorized")),
        mode="draft",
    )
    gate_dict = gate.to_dict()

    if brief_validation.blockers:
        return _fail(
            "brief_check",
            "; ".join(brief_validation.blockers),
            project_dir,
            {"blockers": brief_validation.blockers,
             "schema_state": brief_validation.schema_state},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=list(brief_validation.warnings),
        )
    if not upstream.get("ok"):
        return _fail(
            "upstream_review",
            "; ".join(upstream.get("blockers") or ["UPSTREAM_REVIEW_BLOCKED"]),
            project_dir,
            {"blockers": list(upstream.get("blockers") or []), "upstream": upstream},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate="BLOCKED",
            warnings=list(brief_validation.warnings),
        )
    if limit_blockers:
        return _fail(
            "content_limits",
            "; ".join(limit_blockers),
            project_dir,
            {"blockers": limit_blockers},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=list(brief_validation.warnings),
        )
    if len(md_text.strip()) < 200:
        return _fail(
            "markdown_check",
            "article.md 正文过短（<200 字符），不符合可验收交付标准",
            project_dir,
            {"blockers": ["BODY_TOO_SHORT"]},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=list(brief_validation.warnings),
        )
    if not gate.allowed:
        return _fail(
            "delivery_gate",
            "; ".join(gate.reasons),
            project_dir,
            {"gate": gate_dict},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=list(brief_validation.warnings),
        )

    # Render Markdown -> WeChat-safe inline-CSS HTML
    html_text = render_markdown_to_wechat_html(
        md_text,
        account_slug=account_slug,
        highlights=[str(h) for h in highlights] if highlights else None,
    )
    html_path = project_dir / "article.html"
    html_path.write_text(html_text, encoding="utf-8")

    # Pre-check all inline local images exist before calling validator or API
    inline_refs = wechat_draft_mod.extract_local_image_refs(html_text)
    missing_imgs: list[str] = []
    for ref in inline_refs:
        p = Path(ref) if Path(ref).is_absolute() else (project_dir / ref)
        if not p.is_file():
            missing_imgs.append(ref)
    if missing_imgs:
        return _fail(
            "inline_images_check",
            f"正文插图缺失: {', '.join(missing_imgs)}",
            project_dir,
            {"blockers": [f"INLINE_IMAGE_MISSING:{ref}" for ref in missing_imgs]},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=list(brief_validation.warnings),
        )

    cover_path = Path(args.cover).expanduser().resolve() if args.cover else (project_dir / "assets" / "cover-235.png")
    if args.regen_cover or (not args.cover and not cover_path.is_file()):
        cover_path.parent.mkdir(parents=True, exist_ok=True)
        art_uri = ""
        art_ref = str(brief.get("cover_art") or (inline_refs[0] if inline_refs else "")).strip()
        if art_ref:
            art_file = Path(art_ref) if Path(art_ref).is_absolute() else (project_dir / art_ref)
            if art_file.is_file():
                import base64
                art_uri = "data:image/png;base64," + base64.b64encode(art_file.read_bytes()).decode("ascii")
        cover_html = render_wechat_cover_html(
            title=str(brief.get("cover_title") or title),
            kicker=str(brief.get("cover_kicker") or brief.get("pillar") or "AI 工程拆解 · NO.01"),
            subtitle=str(brief.get("cover_subtitle") or ""),
            account_slug=account_slug,
            art_uri=art_uri,
        )
        import os
        from playwright.sync_api import sync_playwright
        if not os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
            default_pw = Path.home() / "AppData" / "Local" / "ms-playwright"
            if default_pw.is_dir():
                os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(default_pw)
        with sync_playwright() as p:
            b = p.chromium.launch()
            page = b.new_page(viewport={"width": 1800, "height": 766}, device_scale_factor=1)
            page.set_content(cover_html)
            page.screenshot(path=str(cover_path))
            b.close()
    if not cover_path.is_file():
        return _fail(
            "cover_check",
            f"缺少封面图: {cover_path}",
            project_dir,
            {"blockers": ["COVER_REQUIRED"]},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=list(brief_validation.warnings),
        )

    # Validate HTML against WeChat editor rules
    if not VALIDATOR.is_file():
        return _fail("html_validate", f"缺少校验脚本: {VALIDATOR}", project_dir,
                     account_slug=account_slug, gate=gate_dict, upstream_gate=upstream_gate)
    rc, val_out = _run_py(VALIDATOR, [str(html_path)], cwd=ROOT)
    if rc != 0:
        return _fail(
            "html_validate",
            "article.html 未通过微信合规校验",
            project_dir,
            {"validator_output": val_out},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=list(brief_validation.warnings),
        )

    preview_path = project_dir / "preview.html"
    if WRAP_PREVIEW.is_file():
        _run_py(WRAP_PREVIEW, [str(html_path), str(preview_path)], cwd=ROOT)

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
        return _fail(
            "content_limits",
            "; ".join(shape_blockers) or "GZH 成稿未通过硬门禁",
            project_dir,
            {"blockers": shape_blockers, "issues": shaped.get("issues", [])},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=list(brief_validation.warnings),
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

    if not args.execute:
        rc, plan_out = _run_py(
            WECHAT_DRAFT_CLI,
            ["plan", "--article", str(article_json_path), "--html", str(html_path), "--cover", str(cover_path)],
            cwd=ROOT,
        )
        if rc != 0:
            return _fail(
                "draft_plan",
                "wechat_draft plan 失败",
                project_dir,
                {"plan_output": plan_out, "issues": shaped.get("issues", [])},
                account_slug=account_slug,
                gate=gate_dict,
                upstream_gate=upstream_gate,
                warnings=list(brief_validation.warnings),
            )
        from contentops.platforms import platform_audit

        result = graphic_brief.receipt_envelope(
            PLATFORM,
            schema=SCHEMA,
            status="DRY_RUN_READY",
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
            warnings=list(brief_validation.warnings) + [issue.get("code") for issue in shaped.get("issues", []) if issue.get("severity") == "warning"],
            extra={
                "html_path": graphic_brief.relative_ref(html_path, project_dir),
                "cover_path": graphic_brief.relative_ref(cover_path, project_dir),
                "schema_state": brief_validation.schema_state,
                "issues": shaped.get("issues", []),
                "copy_style": platform_audit.audit_copy_style(md_text, account_slug=account_slug),
                "plan": _parse_json(plan_out),
            },
        )
        result = graphic_brief.sanitize_receipt(result, project_dir)
        (project_dir / "gzh-delivery-receipt.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if not args.env:
        return _fail(
            "probe",
            "--execute 需要提供 --env <wechat.env>",
            project_dir,
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
        )

    env_path = Path(args.env).expanduser().resolve()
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
        )
        if existing:
            return _fail(
                "draft_attempt",
                str(existing.get("reason") or existing.get("status")),
                project_dir,
                {"attempt": existing},
                account_slug=account_slug,
                gate=gate_dict,
                upstream_gate=upstream_gate,
            )

    # Probe credentials + IP whitelist before uploading assets
    rc, probe_out = _run_py(
        WECHAT_DRAFT_CLI,
        ["probe", "--account", account_slug, "--env", str(env_path)],
        cwd=ROOT,
    )
    if rc != 0:
        return _fail(
            "probe",
            "微信连通性探测失败",
            project_dir,
            {"probe_output": probe_out},
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
        )

    receipt_out = project_dir / "publish-receipt.json"
    rc, pub_out = _run_py(
        WECHAT_DRAFT_CLI,
        [
            "publish",
            "--article", str(article_json_path),
            "--html", str(html_path),
            "--cover", str(cover_path),
            "--env", str(env_path),
            "--out", str(receipt_out),
            "--execute",
        ],
        cwd=ROOT,
    )
    pub_data: dict[str, Any] | None = None
    if receipt_out.is_file():
        try:
            loaded = json.loads(receipt_out.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                pub_data = loaded
        except (OSError, ValueError):
            pub_data = None
    if rc != 0:
        extra: dict[str, Any] = {"publish_output": pub_out}
        stage = "publish"
        if pub_data:
            extra["publish_receipt"] = pub_data
            status = str(pub_data.get("status") or "")
            if status in ("RECONCILIATION_REQUIRED", "EXISTING_DRAFT_ID"):
                stage = "draft_attempt"
                extra["attempt"] = {
                    "attempt_id": pub_data.get("attempt_id"),
                    "status": status,
                    "reason": pub_data.get("reason"),
                }
        return _fail(
            stage,
            "草稿推送或回读校验失败",
            project_dir,
            extra,
            account_slug=account_slug,
            gate=gate_dict,
            upstream_gate=upstream_gate,
        )

    pub_data = pub_data or {}
    summary = graphic_brief.receipt_envelope(
        PLATFORM,
        schema=SCHEMA,
        status=str(pub_data.get("status") or "DRAFT_CREATED"),
        account_slug=account_slug,
        gate=gate_dict,
        upstream_gate=upstream_gate,
        warnings=list(brief_validation.warnings),
        extra={
            "media_id": pub_data.get("media_id"),
            "cover_media_id": (pub_data.get("cover") or {}).get("media_id"),
            "inline_images": pub_data.get("inline_images", []),
            "readback": pub_data.get("readback"),
            "html_path": graphic_brief.relative_ref(html_path, project_dir),
            "cover_path": graphic_brief.relative_ref(cover_path, project_dir),
            "publish_receipt": graphic_brief.relative_ref(receipt_out, project_dir),
            "schema_state": brief_validation.schema_state,
        },
    )
    summary = graphic_brief.sanitize_receipt(summary, project_dir)
    (project_dir / "gzh-delivery-receipt.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
