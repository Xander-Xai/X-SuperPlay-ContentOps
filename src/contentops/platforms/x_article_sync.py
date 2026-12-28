"""X Articles draft-only browser-bridge sync via WeChatSync (``wechatsync:x``).

WeChatSync v2.0.11 exposes an ``x`` adapter (``capabilities: ["article", "draft",
"image_upload"]``) that creates a draft at ``https://x.com/compose/articles/edit/<id>``
and never publishes. Short 280-character posts and threads are NOT handled by this
bridge and keep their existing manual handoff cards.

This module enforces every safety boundary:
- ``delivery_gate.authorize_delivery("x", mode="draft")`` must return ``DRAFT_ONLY``.
- ``wcs_bridge.ensure_supported_extension()`` enforces WeChatSync ``>= 2.0.11``.
- ``draft_attempts.submit_platform_draft_once()`` prevents duplicate draft pushes
  and freezes unknown outcomes until audited reconciliation.
- Every receipt keeps ``published: False``, ``publish_authorized: False``,
  ``production_ready: False`` and ``draft_only: True``.
"""

from __future__ import annotations

import contextlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from contentops.platforms import delivery_gate, draft_attempts, wcs_bridge

SCHEMA = "contentops.x-article-draft/v1"
PLATFORM = "x"
SYNC_MARKDOWN_NAME = "x-article-sync.md"
DELIVERY_RECEIPT_NAME = "x-delivery-receipt.json"
DRAFT_URL_RE = re.compile(r"^https://(?:x|twitter)\.com/compose/articles/edit/([A-Za-z0-9_-]+)")
_LEADING_H1_RE = re.compile(r"^\s*#\s+(.+?)\s*(?:\r?\n|$)")
_MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def check_manual_handoff_history(project_dir: Path, content_id: str) -> dict[str, Any]:
    """Fail closed on an interrupted historical draft source without a receipt.

    A previous run may have written ``deliveries/<id>/x-article-sync.md`` and
    stopped before recording ``x-delivery-receipt.json``. The X account can
    already hold a draft from that run, so execution must be refused until a
    human reconciles the account instead of overwriting the source or pushing
    a duplicate draft.
    """
    project = Path(project_dir).resolve()
    content = str(content_id or "").strip()
    if not content:
        raise ValueError("content_id is required")
    out_dir = project / "deliveries" / content
    sync_markdown = out_dir / SYNC_MARKDOWN_NAME
    delivery_receipt = out_dir / DELIVERY_RECEIPT_NAME
    sync_ref = f"project://deliveries/{content}/{SYNC_MARKDOWN_NAME}"
    receipt_ref = f"project://deliveries/{content}/{DELIVERY_RECEIPT_NAME}"
    if not sync_markdown.is_file():
        return {
            "ok": True,
            "status": "NO_PRIOR_DRAFT_SOURCE",
            "sync_markdown": None,
            "delivery_receipt": receipt_ref if delivery_receipt.is_file() else None,
        }
    if delivery_receipt.is_file():
        return {
            "ok": True,
            "status": "RECEIPT_PRESENT",
            "sync_markdown": sync_ref,
            "delivery_receipt": receipt_ref,
        }
    return {
        "ok": False,
        "status": "PRIOR_DRAFT_RECONCILIATION_REQUIRED",
        "reason": "X_PRIOR_DRAFT_RECONCILIATION_REQUIRED",
        "sync_markdown": sync_ref,
        "delivery_receipt": None,
        "blockers": [
            "X_PRIOR_DRAFT_RECONCILIATION_REQUIRED: "
            f"deliveries/{content}/{SYNC_MARKDOWN_NAME} exists without "
            f"{DELIVERY_RECEIPT_NAME}; reconcile the X account for an existing "
            "draft before executing again",
        ],
    }


def _linearize_tables(md_text: str) -> str:
    """Convert GFM pipe tables to stacked bullet lists for X Articles Draft.js."""
    output: list[str] = []
    table_lines: list[str] = []
    in_fence = False

    def _flush_table() -> None:
        if not table_lines:
            return
        rows: list[list[str]] = []
        for index, row in enumerate(table_lines):
            cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
            if index == 1 and cells and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
                continue
            rows.append(cells)
        if rows:
            headers = rows[0]
            for row_index, row in enumerate(rows[1:], start=1):
                first = row[0] if row else f"Item {row_index}"
                lead_label = headers[0] if headers else "Item"
                output.append(f"**{lead_label}: {first}**")
                for col, value in enumerate(row[1:], start=1):
                    col_label = headers[col] if col < len(headers) else f"Field {col + 1}"
                    output.append(f"- {col_label}: {value}")
                output.append("")
        table_lines.clear()

    for line in md_text.splitlines():
        stripped = line.strip()
        if re.match(r"^```[A-Za-z0-9_+-]*\s*$", stripped):
            _flush_table()
            in_fence = not in_fence
            output.append(line)
            continue
        if in_fence:
            output.append(line)
            continue
        if stripped.startswith("|") and "|" in stripped[1:]:
            table_lines.append(stripped)
            continue
        _flush_table()
        output.append(line)
    _flush_table()
    return "\n".join(output).strip() + "\n"


def prepare_x_article_markdown(
    *,
    title: str,
    markdown_text: str,
    project_dir: Path,
    out_path: Path,
    subtitle: str = "",
) -> tuple[Path, list[Path]]:
    """Write X-Articles-safe Markdown and return ``(out_path, local_assets)``."""
    project = Path(project_dir).resolve()
    cleaned = str(markdown_text or "").lstrip("\ufeff")
    title_clean = str(title or "").strip()
    m = _LEADING_H1_RE.match(cleaned)
    if m and m.group(1).strip().casefold() == title_clean.casefold():
        cleaned = cleaned[m.end():].lstrip("\r\n")

    cleaned = _linearize_tables(cleaned)
    subtitle_clean = str(subtitle or "").strip()
    if subtitle_clean and not cleaned.lstrip().startswith(f"> {subtitle_clean}"):
        cleaned = f"> {subtitle_clean}\n\n{cleaned}"

    local_assets: list[Path] = []
    seen_assets: set[Path] = set()

    def _resolve_img(match: re.Match[str]) -> str:
        alt = match.group(1).strip()
        src = match.group(2).strip()
        if re.match(r"^(?:https?://|data:)", src, re.IGNORECASE):
            return match.group(0)
        candidate = (Path(src) if Path(src).is_absolute() else (project / src)).resolve()
        if project != candidate and project not in candidate.parents:
            raise ValueError(f"IMAGE_OUTSIDE_PROJECT: {src}")
        if not candidate.is_file():
            raise ValueError(f"IMAGE_MISSING: {src}")
        if candidate not in seen_assets:
            seen_assets.add(candidate)
            local_assets.append(candidate)
        return f"![{alt}]({candidate.as_posix()})"

    out_lines: list[str] = []
    in_fence = False
    for line in cleaned.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            out_lines.append(line)
            continue
        out_lines.append(line if in_fence else _MD_IMAGE_RE.sub(_resolve_img, line))

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(out_lines).strip() + "\n", encoding="utf-8")
    return out_path, local_assets


def render_longform_article_markdown(
    record: dict[str, Any],
    *,
    project_dir: Path,
    out_path: Path,
) -> tuple[Path, list[Path], Path | None]:
    """Export a validated ``contentops.x-longform/v1`` article record to Markdown."""
    if str(record.get("format") or "").strip().lower() != "article":
        raise ValueError("X_ARTICLE_FORMAT_REQUIRED: wechatsync:x only supports X Articles (format='article')")
    project = Path(project_dir).resolve()
    title = str(record.get("title") or "").strip()
    subtitle = str(record.get("subtitle") or "").strip()
    media_entries = [m for m in (record.get("media") or []) if isinstance(m, dict)]
    cover_path: Path | None = None
    by_section: dict[str, list[dict[str, Any]]] = {}
    for item in media_entries:
        role = str(item.get("role") or "").strip().lower()
        rel = str(item.get("path") or "").strip()
        if not rel:
            continue
        resolved = (project / rel).resolve()
        if project not in resolved.parents or not resolved.is_file():
            raise ValueError(f"MEDIA_INVALID: {rel}")
        if role == "cover" and cover_path is None:
            cover_path = resolved
        else:
            sec = str(item.get("section") or "").strip()
            by_section.setdefault(sec, []).append(item)

    blocks: list[str] = []
    for sec in (record.get("body") or {}).get("sections") or []:
        if not isinstance(sec, dict):
            continue
        heading = str(sec.get("heading") or sec.get("title") or "").strip()
        text = str(sec.get("body") or sec.get("text") or "").strip()
        if heading:
            blocks.append(f"## {heading}")
        if text:
            blocks.append(text)
        sec_key = str(sec.get("id") or heading).strip()
        for pic in by_section.pop(sec_key, []):
            alt = str(pic.get("alt") or "").strip()
            blocks.append(f"![{alt}]({pic['path']})")
        blocks.append("")

    for leftover in by_section.values():
        for pic in leftover:
            alt = str(pic.get("alt") or "").strip()
            blocks.append(f"![{alt}]({pic['path']})")
    sources_note = str(record.get("sources_note") or "").strip()
    if sources_note:
        blocks.extend(["## Sources", sources_note])

    md_path, local_assets = prepare_x_article_markdown(
        title=title,
        subtitle=subtitle,
        markdown_text="\n\n".join(b for b in blocks if b is not None),
        project_dir=project,
        out_path=out_path,
    )
    return md_path, local_assets, cover_path


def readback_x_article_draft(
    context: Any,
    *,
    draft_url: str,
    expected_title: str,
    screenshot_path: Path,
    expected_images: int = 0,
) -> dict[str, Any]:
    """Open ``https://x.com/compose/articles/edit/<id>`` and verify draft state."""
    page = context.new_page()
    try:
        page.goto(draft_url, wait_until="domcontentloaded", timeout=45_000)
        page.wait_for_timeout(4500)
        current_url = str(page.url or "")
        if "/i/flow/login" in current_url or "/login" in current_url:
            return {
                "ok": False,
                "reason": "REDIRECTED_TO_LOGIN",
                "url": current_url,
            }
        probe = page.evaluate(
            """() => {
              const titleEl = document.querySelector(
                'textarea[placeholder*="Title" i], textarea[placeholder*="标题"], [data-testid="twitter-article-title"]'
              );
              const titleText = titleEl ? (titleEl.value || titleEl.innerText || '').trim() : '';
              const editor = document.querySelector(
                '.public-DraftEditor-content, [data-testid="twitterArticleRichTextView"], [role="textbox"][contenteditable="true"]'
              );
              const bodyText = editor ? (editor.innerText || '').trim() : '';
              const imgs = [...(editor?.querySelectorAll('img') || [])].filter(i => {
                const s = i.getAttribute('src') || '';
                return s && !i.closest('[data-testid*="Avatar" i], [class*="avatar" i]');
              });
              const broken = imgs.filter(i => !i.complete || i.naturalWidth === 0).map(i => i.src);
              return {
                titleText,
                bodyChars: bodyText.length,
                imgCount: imgs.length,
                brokenImgs: broken,
              };
            }"""
        )
        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(screenshot_path), full_page=False)
        observed_title = str(probe.get("titleText") or "").strip()
        expected = expected_title.strip()
        title_ok = bool(observed_title) and observed_title == expected
        body_ok = int(probe.get("bodyChars") or 0) >= 40
        images_ok = int(probe.get("imgCount") or 0) >= expected_images and not probe.get("brokenImgs")
        expected_draft = DRAFT_URL_RE.match(draft_url)
        current_draft = DRAFT_URL_RE.match(current_url)
        url_ok = bool(expected_draft and current_draft and expected_draft[1] == current_draft[1])
        return {
            "ok": bool(url_ok and title_ok and body_ok and images_ok),
            "url": current_url,
            "draft_title": observed_title,
            "title_ok": title_ok,
            "body_chars": int(probe.get("bodyChars") or 0),
            "img_count": int(probe.get("imgCount") or 0),
            "broken_imgs": list(probe.get("brokenImgs") or []),
            "screenshot": str(screenshot_path),
        }
    finally:
        page.close()


def sync_x_article_draft(
    *,
    project_dir: Path,
    account_slug: str,
    title: str,
    markdown_path: Path,
    cover_path: Path | None = None,
    assets: list[Path] | None = None,
    session: dict[str, Any] | None = None,
    readback_screenshot: Path | None = None,
    blockers: list[str] | None = None,
    publish_authorized_claim: bool = False,
) -> dict[str, Any]:
    """Push one X Article draft via ``wechatsync:x`` with anti-replay & readback."""
    project = Path(project_dir).resolve()
    md_path = Path(markdown_path).resolve()
    gate = delivery_gate.authorize_delivery(
        PLATFORM,
        blockers=list(blockers or []),
        publish_authorized_claim=publish_authorized_claim,
        mode="draft",
    )
    gate_dict = gate.to_dict()
    if not gate.allowed:
        return {
            "schema": SCHEMA,
            "ok": False,
            "status": "BLOCKED",
            "failed_stage": "delivery_gate",
            "reason": "; ".join(gate.reasons) or "DELIVERY_GATE_REFUSED",
            "platform": PLATFORM,
            "channel": "wechatsync:x",
            "account_slug": account_slug,
            "gate": gate_dict,
            "draft_only": True,
            "published": False,
            "publish_authorized": False,
            "production_ready": False,
            "synced_at": _now(),
        }

    def blocked(stage: str, reason: str, **extra: Any) -> dict[str, Any]:
        return {
            "schema": SCHEMA, "ok": False, "status": "BLOCKED",
            "failed_stage": stage, "reason": reason, "platform": PLATFORM,
            "channel": "wechatsync:x", "account_slug": account_slug, "gate": gate_dict,
            "draft_only": True, "published": False, "publish_authorized": False,
            "production_ready": False, "synced_at": _now(), **extra,
        }

    prior = draft_attempts.existing_attempt_outcome(
        platform=PLATFORM, account=account_slug, article=md_path, title=title,
        cover=cover_path, assets=list(assets or []),
    )
    if prior:
        return blocked("draft_attempt", str(prior.get("reason") or prior.get("status")), attempt=prior)

    @_context_session(session, account_slug)
    def _exec(active_session: dict[str, Any]) -> dict[str, Any]:
        try:
            wcs_bridge.require_delivery_account(active_session, PLATFORM, account_slug)
        except wcs_bridge.BridgeError as exc:
            return blocked("account_identity", str(exc))
        cli_args = ["sync", str(md_path), "-p", "x", "--title", title]
        if cover_path is not None and Path(cover_path).is_file():
            cli_args.extend(["--cover", str(Path(cover_path).resolve())])

        def _send_x() -> dict[str, Any]:
            return wcs_bridge.run_cli(
                cli_args,
                timeout_ms=90_000,
                token=active_session["token"],
            )

        submitted = draft_attempts.submit_platform_draft_once(
            platform=PLATFORM,
            account=account_slug,
            article=md_path,
            title=title,
            cover=cover_path,
            assets=list(assets or []),
            send=_send_x,
        )
        if isinstance(submitted, dict) and "attempt_id" in submitted:
            return {
                "schema": SCHEMA,
                "ok": False,
                "status": "BLOCKED",
                "failed_stage": "draft_attempt",
                "reason": str(submitted.get("reason") or submitted.get("status") or "DRAFT_ATTEMPT_BLOCKED"),
                "attempt": submitted,
                "platform": PLATFORM,
                "channel": "wechatsync:x",
                "account_slug": account_slug,
                "gate": gate_dict,
                "draft_only": True,
                "published": False,
                "publish_authorized": False,
                "production_ready": False,
                "synced_at": _now(),
            }

        parsed = wcs_bridge.parse_sync_result(str(submitted.get("stdout") or ""))
        draft_url = str(parsed.get("url") or "").strip()
        if not submitted.get("bridge_connected"):
            return {
                "schema": SCHEMA,
                "ok": False,
                "status": "BLOCKED",
                "failed_stage": "bridge_connect",
                "reason": "WeChatSync 扩展未连接",
                "platform": PLATFORM,
                "channel": "wechatsync:x",
                "account_slug": account_slug,
                "gate": gate_dict,
                "draft_only": True,
                "published": False,
                "publish_authorized": False,
                "production_ready": False,
                "synced_at": _now(),
            }
        if submitted.get("returncode") != 0 or not parsed.get("ok") or not DRAFT_URL_RE.match(draft_url):
            return {
                "schema": SCHEMA,
                "ok": False,
                "status": "BLOCKED",
                "failed_stage": "sync_push",
                "reason": parsed.get("reason") or "WECHATSYNC_X_DRAFT_FAILED",
                "draft_url": draft_url,
                "parsed": parsed,
                "platform": PLATFORM,
                "channel": "wechatsync:x",
                "account_slug": account_slug,
                "gate": gate_dict,
                "draft_only": True,
                "published": False,
                "publish_authorized": False,
                "production_ready": False,
                "synced_at": _now(),
            }

        readback: dict[str, Any] | None = None
        if readback_screenshot is None:
            readback_screenshot_path = project / "receipts" / "x-article-draft-readback.png"
        else:
            readback_screenshot_path = readback_screenshot
        if active_session.get("context") is not None:
            readback = readback_x_article_draft(
                active_session["context"],
                draft_url=draft_url,
                expected_title=title,
                screenshot_path=readback_screenshot_path,
                expected_images=len(set(assets or [])),
            )
            if not readback.get("ok"):
                return {
                    "schema": SCHEMA,
                    "ok": False,
                    "status": "BLOCKED",
                    "failed_stage": "readback_verify",
                    "reason": str(readback.get("reason") or "X_DRAFT_READBACK_FAILED"),
                    "draft_url": draft_url,
                    "readback": readback,
                    "platform": PLATFORM,
                    "channel": "wechatsync:x",
                    "account_slug": account_slug,
                    "gate": gate_dict,
                    "draft_only": True,
                    "published": False,
                    "publish_authorized": False,
                    "production_ready": False,
                    "synced_at": _now(),
                }

        match = DRAFT_URL_RE.match(draft_url)
        draft_id = match.group(1) if match else ""
        return {
            "schema": SCHEMA,
            "ok": True,
            "status": "DRAFT_VERIFIED" if (readback and readback.get("ok")) else "DRAFT_CREATED",
            "platform": PLATFORM,
            "channel": "wechatsync:x",
            "account_slug": account_slug,
            "title": title,
            "draft_id": draft_id,
            "draft_url": draft_url,
            "readback": readback,
            "gate": gate_dict,
            "draft_only": True,
            "published": False,
            "publish_authorized": False,
            "production_ready": False,
            "synced_at": _now(),
        }

    try:
        return _exec()
    except wcs_bridge.BridgeError as exc:
        return {
            "schema": SCHEMA,
            "ok": False,
            "status": "BLOCKED",
            "failed_stage": "bridge_boot",
            "reason": str(exc),
            "platform": PLATFORM,
            "channel": "wechatsync:x",
            "account_slug": account_slug,
            "gate": gate_dict,
            "draft_only": True,
            "published": False,
            "publish_authorized": False,
            "production_ready": False,
            "synced_at": _now(),
        }


def _context_session(session: dict[str, Any] | None, account_slug: str = ""):
    from contentops.platforms import account_profiles

    def _decorator(fn):
        def _wrapped():
            if session is not None:
                with contextlib.nullcontext(session) as active:
                    return fn(active)
            wcs_bridge.ensure_supported_extension()
            from playwright.sync_api import sync_playwright

            wcs_bridge.ensure_playwright_browsers_path()
            profile_dir = account_profiles.wechatsync_profile_dir(account_slug) if account_slug else None
            with sync_playwright() as pw:
                with wcs_bridge.bridge_session(
                    pw, open_url="https://x.com/compose/articles", profile_dir=profile_dir
                ) as active:
                    return fn(active)

        return _wrapped

    return _decorator
