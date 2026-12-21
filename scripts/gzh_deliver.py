#!/usr/bin/env python3
"""Unified end-to-end WeChat Official Account (GZH) delivery pipeline.

Runs the complete automated chain from a reviewed project directory:
  brief.json + article.md -> theme render (article.html) -> validate_gzh_html
  -> wechat_draft probe (when --execute) -> wechat_draft publish + readback

Never publishes or mass-sends; stops at a verified platform draft.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.graphic.wechat_theme import render_markdown_to_wechat_html, render_wechat_cover_html  # noqa: E402
from contentops.platforms import delivery_gate, wechat_draft as wechat_draft_mod  # noqa: E402
from process_utils import hidden_run  # noqa: E402

VALIDATOR = ROOT / ".runtime" / "easel-v030" / "skills" / "builtin" / "gzh-design" / "scripts" / "validate_gzh_html.py"
WRAP_PREVIEW = ROOT / ".runtime" / "easel-v030" / "skills" / "builtin" / "gzh-design" / "scripts" / "wrap_preview.py"
WECHAT_DRAFT_CLI = ROOT / "scripts" / "wechat_draft.py"


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass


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


def _fail(stage: str, reason: str, project_dir: Path, extra: dict[str, Any] | None = None) -> int:
    payload: dict[str, Any] = {
        "schema": "contentops.gzh-deliver/v1",
        "status": "BLOCKED",
        "failed_stage": stage,
        "reason": reason,
        **(extra or {}),
    }
    (project_dir / "gzh-delivery-receipt.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 2


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", required=True, help="Project directory containing brief.json & article.md")
    parser.add_argument("--cover", default="", help="Cover image path (defaults to assets/cover-235.png in project)")
    parser.add_argument("--regen-cover", action="store_true", help="Render 1800x766 (2.35:1 + 1:1 safe zone) cover from brief.json")
    parser.add_argument("--env", default="", help="Out-of-repo wechat.env credential path")
    parser.add_argument("--execute", action="store_true", help="Actually probe & create WeChat draft (never mass-sends)")
    args = parser.parse_args(argv)

    project_dir = Path(args.project).expanduser().resolve()
    brief_path = project_dir / "brief.json"
    md_path = project_dir / "article.md"
    if not brief_path.is_file():
        return _fail("brief_check", f"缺少 brief.json: {brief_path}", project_dir)
    if not md_path.is_file():
        return _fail("markdown_check", f"缺少 article.md: {md_path}", project_dir)

    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    title = str(brief.get("title") or "").strip()
    digest = str(brief.get("digest") or "").strip()
    account_slug = str(brief.get("account_slug") or "x-superplay-future-intelligence").strip()
    highlights = brief.get("highlights") if isinstance(brief.get("highlights"), list) else None
    if not title:
        return _fail("brief_check", "brief.json 缺少 title", project_dir)

    md_text = md_path.read_text(encoding="utf-8")
    if len(md_text.strip()) < 200:
        return _fail("markdown_check", "article.md 正文过短（<200 字符），不符合可验收交付标准", project_dir)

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
        return _fail("inline_images_check", f"正文插图缺失: {', '.join(missing_imgs)}", project_dir)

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
        return _fail("cover_check", f"缺少封面图: {cover_path}", project_dir)

    # Validate HTML against WeChat editor rules
    if not VALIDATOR.is_file():
        return _fail("html_validate", f"缺少校验脚本: {VALIDATOR}", project_dir)
    rc, val_out = _run_py(VALIDATOR, [str(html_path)], cwd=ROOT)
    if rc != 0:
        return _fail("html_validate", "article.html 未通过微信合规校验", project_dir, {"validator_output": val_out})

    preview_path = project_dir / "preview.html"
    if WRAP_PREVIEW.is_file():
        _run_py(WRAP_PREVIEW, [str(html_path), str(preview_path)], cwd=ROOT)

    # Write article.json for wechat_draft.py
    article_json_path = project_dir / "article.json"
    article_json_path.write_text(
        json.dumps({"account_slug": account_slug, "title": title, "digest": digest}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    if not args.execute:
        rc, plan_out = _run_py(
            WECHAT_DRAFT_CLI,
            ["plan", "--article", str(article_json_path), "--html", str(html_path), "--cover", str(cover_path)],
            cwd=ROOT,
        )
        if rc != 0:
            return _fail("draft_plan", "wechat_draft plan 失败", project_dir, {"plan_output": plan_out})
        result = {
            "schema": "contentops.gzh-deliver/v1",
            "status": "DRY_RUN_READY",
            "account_slug": account_slug,
            "html_path": str(html_path),
            "cover_path": str(cover_path),
            "plan": json.loads(plan_out),
        }
        (project_dir / "gzh-delivery-receipt.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    gate = delivery_gate.authorize_delivery(
        "wechat_article",
        blockers=[],
        publish_authorized_claim=False,
        mode="draft",
    )
    if not gate.allowed:
        return _fail("delivery_gate", "; ".join(gate.reasons), project_dir, {"gate": gate.to_dict()})

    if not args.env:
        return _fail("probe", "--execute 需要提供 --env <wechat.env>", project_dir)

    # Probe credentials + IP whitelist before uploading assets
    rc, probe_out = _run_py(
        WECHAT_DRAFT_CLI,
        ["probe", "--account", account_slug, "--env", str(Path(args.env).expanduser().resolve())],
        cwd=ROOT,
    )
    if rc != 0:
        return _fail("probe", "微信连通性探测失败", project_dir, {"probe_output": probe_out})

    receipt_out = project_dir / "publish-receipt.json"
    rc, pub_out = _run_py(
        WECHAT_DRAFT_CLI,
        [
            "publish",
            "--article", str(article_json_path),
            "--html", str(html_path),
            "--cover", str(cover_path),
            "--env", str(Path(args.env).expanduser().resolve()),
            "--out", str(receipt_out),
            "--execute",
        ],
        cwd=ROOT,
    )
    if rc != 0:
        return _fail("publish", "草稿推送或回读校验失败", project_dir, {"publish_output": pub_out})

    pub_data = json.loads(receipt_out.read_text(encoding="utf-8"))
    summary = {
        "schema": "contentops.gzh-deliver/v1",
        "status": pub_data.get("status"),
        "account_slug": account_slug,
        "media_id": pub_data.get("media_id"),
        "cover_media_id": (pub_data.get("cover") or {}).get("media_id"),
        "inline_images": pub_data.get("inline_images", []),
        "readback": pub_data.get("readback"),
        "html_path": str(html_path),
        "publish_receipt": str(receipt_out),
    }
    (project_dir / "gzh-delivery-receipt.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
