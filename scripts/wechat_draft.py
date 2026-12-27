#!/usr/bin/env python3
"""Create a WeChat Official Account draft from a reviewed article.

This is the in-repository transport for the ``wechatpy:draft`` channel that
``config/platforms/graphic-platforms.yaml`` already declares. It stops at a
**draft**; it never mass-sends, never reads a metric and never records a URL it
did not receive.

    preflight   Check credential shape. Offline. Never echoes a value.
    plan        Show the exact calls and the shaped payload. Offline.
    publish     Retired standalone CLI; only the governed gzh project can create a draft.
    probe       Token/whitelist diagnostic; requires explicit --execute.
    verify      Re-read an existing draft by media_id and compare it.

What this script will not do
----------------------------
* It will not guess whether the caller's IP is whitelisted. WeChat answers
  ``40164`` for that, and only a real token request can prove it either way.
  When such a real request fails, the 40164 body is parsed for the egress IP
  WeChat actually saw (a hint for whitelisting, never a local probe or a guess).
* It will not write a receipt before ``draft/get`` comes back. A receipt written
  earlier would be a claim about a draft nobody has seen.
* It will not print AppID, AppSecret or access_token. The receipt records lengths
  and digests, not secrets.

``wechatpy`` is imported lazily from the vendored tree so this file's offline
commands work on a machine where the client library's own dependencies are not
installed yet.
"""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts", ROOT / "vendor" / "wechatpy"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import console_io  # noqa: E402
from contentops.accounts import load_account  # noqa: E402
from contentops.platforms import delivery_gate, wechat_draft  # noqa: E402

ATTEMPT_ROOT = ROOT / ".runtime" / "wechat-official-draft-attempts"

#: WeChat answers this for an IP that is not on the account's whitelist.
IP_NOT_WHITELISTED = "40164"
#: Wrong or missing credential.
BAD_CREDENTIALS = "40001"
DEFAULT_WECHAT_ENV = ROOT / ".private" / "wechat.env"

_configure_stdio = console_io.configure_stdio


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _parse_env(path: Path) -> dict[str, str]:
    if not path.is_file():
        raise SystemExit(f"BLOCKED: 凭证文件不存在 {path}")
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _load_account(data: dict[str, Any]) -> dict[str, Any]:
    slug = str(data.get("account_slug") or data.get("account") or "").strip()
    path = ROOT / "config" / "accounts" / f"{slug}.json"
    if not path.is_file():
        raise SystemExit(f"BLOCKED: 账号 DNA 不存在 {path}")
    return load_account(path)


def _import_client() -> Any:
    try:
        from wechatpy import WeChatClient  # noqa: PLC0415
    except ModuleNotFoundError as exc:
        raise SystemExit(
            "BLOCKED: wechatpy 依赖缺失（缺少 %s）。"
            "在有该依赖的 venv 里运行，或先安装 optionaldict / xmltodict。" % exc.name
        ) from exc
    return WeChatClient


#: A 40164 body looks like ``invalid ip, not in whitelist: 38.107.237.82``.
#: WeChat reports the IP *it* actually saw, which is the only reliable value to
#: whitelist — a local curl can report a different NAT egress (see 2026-11-25).
#: Require the whitelist context so we never lift an unrelated address out of a
#: stack trace or a quoting URL.
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_IPV6_RE = re.compile(r"\b(?:[0-9A-Fa-f]{1,4}:){2,7}[0-9A-Fa-f]{0,4}\b")
_WHITELIST_HINT_RE = re.compile(r"invalid\s+ip|not\s+in\s+whitelist|不在.*白名单", re.IGNORECASE)


def extract_wechat_ip_hint(text: str) -> str | None:
    """Return the egress IP WeChat reported in a 40164 error, or ``None``.

    The value is a *hint read from the server's own message*, never a guess and
    never a local network probe. It is only returned when the text both mentions
    a 40164-style whitelist failure and contains a syntactically valid IP. On any
    ambiguity the answer is ``None`` and the operator must read the raw error.
    """
    if IP_NOT_WHITELISTED not in text or not _WHITELIST_HINT_RE.search(text):
        return None
    for pattern in (_IPV4_RE, _IPV6_RE):
        for match in pattern.findall(text):
            try:
                return str(ipaddress.ip_address(match))
            except ValueError:
                continue  # e.g. 999.999.999.999 — not a real address
    return None


def _wechat_error(exc: Exception) -> str:
    text = repr(exc)
    if IP_NOT_WHITELISTED in text:
        base = ("IP_NOT_WHITELISTED: 微信返回 40164——当前出口 IP 不在公众号后台白名单，"
                "这不是代码问题，只能加白后重试")
        hint = extract_wechat_ip_hint(text)
        if hint:
            return f"{base}；微信看到的出口 IP：{hint}（请加白这个 IP，不要用本地 curl 的结果）"
        return base
    if BAD_CREDENTIALS in text:
        return "BAD_CREDENTIALS: 微信返回 40001——AppSecret 不正确或与 AppID 不匹配"
    return f"WECHAT_CALL_FAILED: {text[:300]}"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


#: Hosts WeChat itself serves uploaded inline image bytes from. A CDN URL is
#: only bound to the reviewed visual when it came back from one of these hosts.
WECHAT_CDN_HOSTS = ("mmbiz.qpic.cn",)


def _approved_wechat_cdn_url(url: str) -> str:
    """Return the canonical HTTPS WeChat CDN URL or fail closed."""
    text = str(url or "").strip()
    parsed = urlsplit(text)
    host = (parsed.hostname or "").casefold()
    if (parsed.scheme == "http" and text.startswith("http://")
            and any(host == h or host.endswith("." + h) for h in WECHAT_CDN_HOSTS)):
        # media/uploadimg answers with an http://mmbiz.qpic.cn URL; the same
        # resource is canonical over https (see wechat_draft.normalise_html).
        text = "https://" + text[len("http://"):]
        parsed = urlsplit(text)
        host = (parsed.hostname or "").casefold()
    if (parsed.scheme != "https" or not host or parsed.username or parsed.password
            or any(char.isspace() for char in text)
            or not any(host == h or host.endswith("." + h) for h in WECHAT_CDN_HOSTS)):
        raise delivery_gate.DraftAuthorityError(f"INLINE_IMAGE_CDN_URL_NOT_APPROVED: {text[:120]}")
    return text


def main(argv: list[str] | None = None) -> int:
    return _run_transport(argv)


def _validate_project_inputs(args: argparse.Namespace, project: Path) -> None:
    from contentops.platforms import graphic_brief
    from contentops.graphic.wechat_theme import render_markdown_to_wechat_html

    # Verify the parent's in-process, current named manifest/source/rendition
    # scope again before reading credentials or preparing any upload.
    delivery_gate.require_formal_draft("wechat_article", project)
    for value, name in ((args.article, "article.json"), (args.html, "article.html"),
                        (args.out, "publish-receipt.json")):
        expected = project / name
        if not value or Path(value).absolute() != expected or expected.resolve() != expected:
            raise ValueError("draft transport requires the exact current project artifacts")
    if args.open_comment or args.fans_only_comment:
        raise ValueError("comment settings cannot override the reviewed project")
    brief = graphic_brief.load_delivery_brief(project, "wechat_article")
    slug = str(brief.get("account_slug") or "").strip()
    if args.account and args.account != slug:
        raise ValueError("draft transport account differs from reviewed project")
    article_file, html_file, md = (project / name for name in ("article.json", "article.html", "article.md"))
    if md.resolve() != md or not md.is_file():
        raise ValueError("source article must be current and project-local")
    # The same scope must authorize the *exact* bytes actually consumed by
    # this transport, not another article or a decorative preview.
    delivery_gate.require_transport_file("wechat_article", md, source=True)
    delivery_gate.require_transport_file("wechat_article", article_file)
    delivery_gate.require_transport_file("wechat_article", html_file)
    expected_article = {"account_slug": slug, "title": str(brief.get("title") or "").strip(),
                        "digest": str(brief.get("digest") or "").strip(),
                        "publish_authorized": bool(brief.get("publish_authorized"))}
    if json.loads(article_file.read_text(encoding="utf-8")) != expected_article:
        raise ValueError("article metadata differs from reviewed source")
    highlights = brief.get("highlights")
    html = render_markdown_to_wechat_html(
        md.read_text(encoding="utf-8"), account_slug=slug,
        highlights=[str(h) for h in highlights] if isinstance(highlights, list) and highlights else None)
    if html_file.read_text(encoding="utf-8") != html:
        raise ValueError("rendered HTML differs from reviewed source")
    cover = Path(args.cover).absolute()
    if not args.cover or cover != cover.resolve() or project not in cover.parents or not cover.is_file():
        raise ValueError("cover must be the actual reviewed project-local file")
    delivery_gate.require_cover_file("wechat_article", cover)
    review = graphic_brief.image_review_evidence(project, brief, actual_cover=cover)
    if not review.get("ok"):
        raise ValueError("actual cover or image review is stale")
    for ref in wechat_draft.extract_local_image_refs(html):
        path = project / ref
        if Path(ref).is_absolute() or project not in path.resolve().parents or path.resolve() != path or not path.is_file():
            raise ValueError("inline media must be project-local and current")
        delivery_gate.require_transport_file("wechat_article", path, visual=True)


def _run_transport(argv: list[str] | None, *, delivery: bool = False) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("preflight", "probe", "plan", "publish", "verify"))
    parser.add_argument("--article", default="", help="JSON: title/content/digest/source_url")
    parser.add_argument("--html", default="", help="optional HTML body file (overrides/supplies content)")
    parser.add_argument("--account", default="", help="account DNA slug (default from article)")
    parser.add_argument("--cover", default="", help="cover image path (permanent material)")
    parser.add_argument(
        "--env",
        default="",
        help="credential file (KEY=VALUE); defaults to .private/wechat.env when present",
    )
    parser.add_argument("--media-id", default="", help="existing draft media_id (verify)")
    parser.add_argument("--out", default="", help="receipt path (publish)")
    parser.add_argument("--open-comment", action="store_true")
    parser.add_argument("--fans-only-comment", action="store_true")
    parser.add_argument("--execute", action="store_true", help="actually call WeChat")
    args = parser.parse_args(argv)

    if args.command == "publish" and not delivery:
        _emit({"status": "BLOCKED", "reason": "DEPRECATED_ENTRY_POINT: use scripts/gzh_deliver.py --execute"})
        return 2

    project: Path | None = None
    if args.command == "probe" and not args.execute:
        _emit({"status": "BLOCKED", "reason": "PROBE_REQUIRES_EXECUTE"})
        return 2
    if args.command == "publish":
        if not args.execute:
            _emit({"status": "BLOCKED", "reason": "DRAFT_EXECUTION_REQUIRED"})
            return 1
        try:
            project = Path(args.article).resolve().parent
            _validate_project_inputs(args, project)
        except Exception:  # typed authority refusals and malformed source both fail closed
            _emit({"status": "BLOCKED", "reason": "CURRENT_PROJECT_AUTHORITY_REQUIRED"})
            return 2

    env_path = Path(args.env) if args.env else (DEFAULT_WECHAT_ENV if DEFAULT_WECHAT_ENV.is_file() else None)

    if args.command == "preflight":
        env = _parse_env(env_path) if env_path else {}
        result = wechat_draft.preflight(env, account_slug=args.account)
        _emit({"schema": "contentops.wechat-preflight/v1", **result,
               "endpoints": wechat_draft.DRAFT_ENDPOINTS})
        return 0 if result["ok"] else 2

    if args.command == "probe":
        env = _parse_env(env_path) if env_path else {}
        preflight = wechat_draft.preflight(env, account_slug=args.account)
        if not preflight["ok"]:
            _emit({"schema": "contentops.wechat-probe/v1", "status": "BLOCKED",
                   "reason": "PREFLIGHT_FAILED", "preflight": preflight})
            return 2
        appid_key, secret_key = wechat_draft.credential_keys_for(args.account)
        WeChatClient = _import_client()
        try:
            client = WeChatClient(env[appid_key].strip(), env[secret_key].strip(), timeout=30, auto_retry=False)
            token_data = client.fetch_access_token()
            expires_in = int((token_data or {}).get("expires_in") or 0)
            _emit({"schema": "contentops.wechat-probe/v1", "status": "OK",
                   "ip_whitelist": "ALLOWED", "expires_in": expires_in,
                   "secrets_echoed": False, "checked_at": _stamp()})
            return 0
        except Exception as exc:  # noqa: BLE001
            _emit({"schema": "contentops.wechat-probe/v1", "status": "BLOCKED",
                   "reason": _wechat_error(exc), "secrets_echoed": False,
                   "checked_at": _stamp()})
            return 2

    if not args.article:
        _emit({"status": "BLOCKED", "reason": "--article 必填：本脚本只消费已审定的文章 JSON"})
        return 1

    article_file = Path(args.article)
    if not article_file.is_file():
        _emit({"status": "BLOCKED", "reason": f"文章不存在 {article_file}"})
        return 1
    article = json.loads(article_file.read_text(encoding="utf-8"))
    html_base_dir = article_file.parent
    if args.html:
        html_file = Path(args.html)
        if not html_file.is_file():
            _emit({"status": "BLOCKED", "reason": f"HTML 文件不存在 {html_file}"})
            return 1
        article["content"] = html_file.read_text(encoding="utf-8")
        html_base_dir = html_file.parent
    account_slug = str(args.account or article.get("account_slug") or article.get("account") or "").strip()
    dna = _load_account({**article, **({"account_slug": account_slug} if account_slug else {})})
    appid_key, secret_key = wechat_draft.credential_keys_for(account_slug)

    cover = Path(args.cover) if args.cover else None
    if cover and not cover.is_file():
        _emit({"status": "BLOCKED", "reason": f"封面不存在 {cover}"})
        return 1

    if args.command == "plan":
        shaped = wechat_draft.build_articles(
            article, dna,
            thumb_media_id="<cover-upload-id>" if cover else "",
            open_comment=args.open_comment,
            fans_only_comment=args.fans_only_comment,
        )
        _emit({
            "schema": "contentops.wechat-draft-plan/v1",
            "state": shaped["state"],
            "steps": wechat_draft.plan(cover_to_upload=bool(cover)),
            "author": shaped["article"]["author"],
            "title": shaped["article"]["title"],
            "title_original": shaped["article"]["title_original"],
            "digest_len": len(shaped["article"]["digest"]),
            "content_digest": shaped["content_digest"],
            "issues": shaped["issues"],
            "cover_sha256": _sha256_file(cover) if cover else "",
            "note": "plan 不联网、不写草稿；实际投递只允许受管 gzh 项目入口",
        })
        return 0 if shaped["state"] == "READY_FOR_DRAFT" else 2

    env = _parse_env(env_path) if env_path else {}
    preflight = wechat_draft.preflight(env, account_slug=account_slug)
    if not preflight["ok"]:
        _emit({"status": "BLOCKED", "reason": "PREFLIGHT_FAILED", "preflight": preflight})
        return 2

    if args.command == "verify":
        if not args.media_id:
            _emit({"status": "BLOCKED", "reason": "--media-id 必填"})
            return 1
        if not args.execute:
            _emit({"status": "BLOCKED", "reason": "verify 会真实请求微信，需显式 --execute"})
            return 1
        WeChatClient = _import_client()
        try:
            client = WeChatClient(env[appid_key].strip(), env[secret_key].strip(), timeout=30, auto_retry=False)
            fetched = client.draft.get(args.media_id)
        except Exception as exc:  # noqa: BLE001
            _emit({"status": "BLOCKED", "reason": _wechat_error(exc)})
            return 2
        items = fetched.get("news_item") or []
        _emit({
            "schema": "contentops.wechat-draft-verify/v1",
            "media_id": args.media_id,
            "item_count": len(items),
            "title": (items[0].get("title") if items else ""),
            "readback": "PRESENT" if items else "EMPTY",
            "checked_at": _stamp(),
        })
        return 0 if items else 2

    if not args.execute:
        _emit({"status": "BLOCKED",
               "reason": "publish 会真实创建草稿，需显式 --execute（并确认封面与内容已审定）"})
        return 1

    shaped = wechat_draft.build_articles(
        article, dna, thumb_media_id="<cover-upload-id>" if cover else "",
        open_comment=args.open_comment, fans_only_comment=args.fans_only_comment,
    )
    if shaped["state"] != "READY_FOR_DRAFT":
        _emit({"status": "BLOCKED", "issues": shaped["issues"]})
        return 2

    receipt: dict[str, Any] = {
        "schema": "contentops.wechat-draft/v1",
        "command": "publish",
        "account": dna.get("account"),
        "started_at": _stamp(),
        "publish_authorized": False,
        "metrics": "NONE",
        "secrets_echoed": False,
    }

    # Defence in depth: the unified entry (gzh_deliver.py) already ran the
    # shared brief gate, but the transport itself must never accept a
    # publish_authorized claim or a platform refusal.
    gate = delivery_gate.authorize_delivery(
        "wechat_article",
        blockers=[],
        publish_authorized_claim=bool(article.get("publish_authorized")),
        mode="draft",
    )
    receipt["gate"] = gate.to_dict()
    if not gate.allowed:
        receipt["status"] = "BLOCKED"
        receipt["reason"] = "; ".join(gate.reasons)
        _write_receipt(receipt, args)
        _emit(receipt)
        return 2

    def report_prior_attempt(marker: Path) -> int:
        receipt["attempt_sha256"] = marker.name
        active_marker = marker
        try:
            authorization = json.loads(
                (marker / wechat_draft.RETRY_AUTH_FILE).read_text(encoding="utf-8"))
            retry_marker = marker / "retries" / str(authorization.get("retry_id") or "")
            if retry_marker.is_dir() and not retry_marker.is_symlink():
                active_marker = retry_marker
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        prior = wechat_draft.load_attempt(active_marker)
        if prior is None:
            receipt.update(status="RECONCILIATION_REQUIRED",
                           reason="已有草稿尝试但无可核回执；请人工对账，不重新上传或创建")
        else:
            _, media_id = prior
            receipt.update(status="EXISTING_DRAFT_ID", media_id=media_id,
                           reason="已保存草稿 ID；请另行授权后用 verify 读取，不重新创建")
        _write_receipt(receipt, args)
        _emit(receipt)
        return 2
    claimed = False
    try:
        raw_html = str(article.get("content") or article.get("body") or "")
        local_refs = wechat_draft.extract_local_image_refs(raw_html)
        resolved_inline: list[tuple[str, Path]] = []
        for ref in local_refs:
            # Formal writes never fall back to a checkout-level file if a
            # selected image is missing, even momentarily.
            candidate = (project / ref)
            if Path(ref).is_absolute() or candidate.resolve() != candidate or project not in candidate.parents or not candidate.is_file():
                receipt["status"] = "BLOCKED"
                receipt["reason"] = f"INLINE_IMAGE_MISSING: 正文插图不存在 {ref}"
                _write_receipt(receipt, args)
                _emit(receipt)
                return 2
            candidate = delivery_gate.require_transport_file("wechat_article", candidate, visual=True)
            resolved_inline.append((ref, candidate))

        appid = env[appid_key].strip()
        with tempfile.TemporaryDirectory() as staging:
            def snapshot(source: Path, index: int) -> Path:
                target = Path(staging) / (str(index) + source.suffix)
                target.write_bytes(source.read_bytes())
                return target

            current_cover = cover
            original_inline = list(resolved_inline)
            cover = snapshot(cover, 0)
            resolved_inline = [(ref, snapshot(path, i)) for i, (ref, path)
                               in enumerate(resolved_inline, 1)]
            _validate_project_inputs(args, project)
            delivery_gate.require_cover_file("wechat_article", current_cover)
            for _, original in original_inline:
                delivery_gate.require_transport_file("wechat_article", original, visual=True)
            if (_sha256_file(cover) != _sha256_file(current_cover)
                    or any(_sha256_file(snap) != _sha256_file(orig)
                           for (_, snap), (_, orig) in zip(resolved_inline, original_inline))
                    or str(article.get("content") or "") != Path(args.html).read_text(encoding="utf-8")):
                raise ValueError("reviewed project bytes changed during transport staging")
            identity = dict(shaped["article"])
            if resolved_inline:
                identity["inline_sha256"] = [_sha256_file(path) for _, path in resolved_inline]
            marker = wechat_draft.attempt_path(ATTEMPT_ROOT, appid, identity, _sha256_file(cover))
            receipt["attempt_id"] = marker.name[:16]
            receipt["attempt_sha256"] = marker.name
            marker.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            attempt_marker = wechat_draft.claim_attempt(marker)
            if attempt_marker is None:
                return report_prior_attempt(marker)
            pending = wechat_draft.pending_reconciliation(
                state_root=ATTEMPT_ROOT, appid=appid, account=account_slug)
            if pending is not None:
                if attempt_marker == marker:
                    try:
                        attempt_marker.rmdir()
                    except OSError:
                        pass
                receipt["attempt_sha256"] = marker.name
                receipt.update(status="RECONCILIATION_REQUIRED",
                               reason=str(pending.get("reason") or ""))
                _write_receipt(receipt, args)
                _emit(receipt)
                return 2
            wechat_draft.write_attempt_meta(attempt_marker, appid=appid, attempt=marker.name,
                                            account=account_slug)
            marker = attempt_marker
            claimed = True
            WeChatClient = _import_client()
            client = WeChatClient(appid, env[secret_key].strip(), timeout=30, auto_retry=False)
            if resolved_inline:
                url_map: dict[str, str] = {}
                uploaded_inline: list[dict[str, str]] = []
                substitutions: list[tuple[str, str]] = []
                for (ref, img_path), (_, original_path) in zip(resolved_inline, original_inline):
                    # Every byte about to leave through the SDK is re-bound to
                    # the exact reviewed visual inside the live formal scope.
                    reviewed = delivery_gate.require_transport_file(
                        "wechat_article", original_path, visual=True)
                    reviewed_sha = _sha256_file(reviewed)
                    if _sha256_file(img_path) != reviewed_sha:
                        raise ValueError("INLINE_IMAGE_CHANGED_DURING_TRANSPORT")
                    with img_path.open("rb") as handle:
                        raw_url = str(client.media.upload_image(handle) or "").strip()
                    if not raw_url:
                        raise RuntimeError(f"INLINE_IMAGE_UPLOAD_EMPTY: {ref}")
                    cdn_url = _approved_wechat_cdn_url(raw_url)
                    # The uploaded URL is only authorized for this reviewed image.
                    delivery_gate.register_uploaded_url("wechat_article", original_path, cdn_url)
                    delivery_gate.require_uploaded_url("wechat_article", cdn_url, source=original_path)
                    url_map[ref] = cdn_url
                    uploaded_inline.append(
                        {"ref": ref, "sha256": reviewed_sha, "url": cdn_url})
                    substitutions.append((f'src="{ref}"', f'src="{cdn_url}"'))
                    substitutions.append((f"src='{ref}'", f"src='{cdn_url}'"))
                # The draft payload derivative must differ from the reviewed
                # HTML only by the registered CDN rewrites above.
                article["content"] = delivery_gate.require_transport_derivative(
                    "wechat_article", Path(args.html),
                    wechat_draft.rewrite_image_urls(raw_html, url_map), substitutions)
                receipt["inline_images"] = uploaded_inline

            thumb_id = ""
            if cover:
                with cover.open("rb") as handle:
                    material = client.material.add(media_type="image", media_file=handle)
                thumb_id = material.get("media_id")
                if not wechat_draft.valid_media_id(thumb_id):
                    raise ValueError("invalid cover media ID")
                receipt["cover"] = {"sha256": _sha256_file(cover), "media_id": thumb_id}

            shaped = wechat_draft.build_articles(
                article, dna, thumb_media_id=thumb_id,
                open_comment=args.open_comment, fans_only_comment=args.fans_only_comment,
            )
            receipt["state_before_draft"] = shaped["state"]
            receipt["issues"] = shaped["issues"]
            if shaped["state"] != "READY_FOR_DRAFT":
                receipt["status"] = "BLOCKED"
                receipt["reason"] = "本地成稿未通过（缺封面或正文为空），未调用 draft/add"
                _write_receipt(receipt, args)
                _emit(receipt)
                return 2

            created = client.draft.add(articles=[shaped["article"]])
            media_id = created.get("media_id")
            if not wechat_draft.valid_media_id(media_id):
                raise ValueError("invalid draft media ID")
            wechat_draft.save_attempt(marker, thumb_id, media_id)
            receipt["media_id"] = media_id
            receipt["content_digest"] = shaped["content_digest"]

        fetched = client.draft.get(media_id)
        items = fetched.get("news_item") or []
        check = wechat_draft.readback_check(shaped["article"], items[0] if items else {})
        receipt["readback"] = check
        receipt["status"] = "DRAFT_CREATED" if check["ok"] else "READBACK_MISMATCH"
        receipt["note"] = "只创建草稿，未群发；真实发布需在公众号后台人工确认"
    except Exception as exc:  # noqa: BLE001
        receipt["status"] = "BLOCKED"
        if claimed:
            receipt["status"] = "RECONCILIATION_REQUIRED"
            receipt["reason"] = "公众号草稿尝试结果未确认；请人工对账，不重新上传或创建"
        else:
            receipt["reason"] = _wechat_error(exc)

    receipt["finished_at"] = _stamp()
    _write_receipt(receipt, args)
    _emit(receipt)
    return 0 if receipt["status"] == "DRAFT_CREATED" else 2


def _write_receipt(receipt: dict[str, Any], args: argparse.Namespace) -> None:
    if not args.out:
        return
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    receipt["receipt_path"] = str(path)


if __name__ == "__main__":
    raise SystemExit(main())
