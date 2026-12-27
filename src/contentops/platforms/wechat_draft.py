"""WeChat Official Account drafts, built here instead of only outside the repo.

Why this module exists
----------------------
``config/platforms/graphic-platforms.yaml`` declares two channels for
``wechat_article``: a draft-only API channel (``wechatpy:draft``) and a browser
bridge. Only the bridge had code in this repository. The API path lived entirely
in an operator script outside the tree, which meant "the workflow can reach
WeChat" depended on a file no test, no CI and no reviewer could see.

This module is the part that belongs in the repository: shaping an article into
a draft payload, checking the credentials before anything is sent, naming the
exact steps, and deciding whether a read-back proves the draft exists. It is
deliberately **transport-free** — it never imports ``wechatpy``, never opens a
socket and never reads a credential value. ``scripts/wechat_draft.py`` owns those
three things and imports them lazily, only when ``--execute`` is passed.

Account DNA is the input
------------------------
The author name comes from the account DNA (``account``), not from a constant, so
a draft is attributed to the account it belongs to. Title and digest limits come
from ``graphic_specs`` (the same numbers the packer already uses), and a title
that has to be shortened keeps its original.

What this module refuses to pretend
-----------------------------------
* A draft needs a cover. WeChat rejects ``thumb_media_id``-less drafts, so a
  missing cover is a blocker, not a warning.
* IP whitelisting cannot be checked offline. ``preflight`` returns
  ``ip_whitelist: "UNKNOWN"`` and only a real token fetch can settle it.
* No function here claims a draft was created. Only ``readback_check`` on a real
  ``draft/get`` response may do that, and only for the fields it compares.
"""

from __future__ import annotations

import hashlib
import html as _html
import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

#: Official WeChat Draft API rejects HTML payloads over 1 MB (1,048,576 bytes).
HTML_MAX_BYTES_HARD = 1_000_000


def _visible_char_count(content: str) -> int:
    """Count visible prose characters instead of inline CSS/HTML markup bytes."""
    return graphic_specs.visible_text_len(content)

from . import graphic_specs

__all__ = [
    "ATTEMPT_ROOT",
    "CREDENTIAL_KEYS",
    "DRAFT_ENDPOINTS",
    "attempt_outcome",
    "author_for",
    "build_articles",
    "content_digest",
    "existing_attempt_outcome",
    "extract_local_image_refs",
    "normalise_html",
    "pending_reconciliation",
    "plan",
    "preflight",
    "readback_check",
    "record_existing_draft",
    "rewrite_image_urls",
    "write_attempt_meta",
]

PLATFORM = "wechat_article"
ATTEMPT_ROOT = Path(__file__).resolve().parents[3] / ".runtime" / "wechat-official-draft-attempts"
RETRY_AUTH_SCHEMA = "contentops.wechat-draft-retry/v1"
RETRY_AUTH_FILE = "retry-authorization.json"
#: Human-recorded "draft already exists" reconciliation for this store.
MANUAL_FILE = "manual.json"
#: Target scope of one claimed attempt (a digest of the AppID, never the AppID
#: itself). Lets a later run find an unreconciled UNKNOWN attempt for the same
#: official account even when the reviewed content digest changed.
ATTEMPT_META_SCHEMA = "contentops.wechat-draft-attempt-scope/v1"
ATTEMPT_META_FILE = "attempt.json"

#: The slot naming this repository already uses for the first account.
CREDENTIAL_KEYS = ("WECHAT_1_APPID", "WECHAT_1_APPSECRET")

#: Documented endpoints, recorded so a reviewer can see what the script will
#: call without reading the script.
DRAFT_ENDPOINTS = {
    "token": "GET  /cgi-bin/token?grant_type=client_credential",
    "material_add_image": "POST /cgi-bin/material/add_material?type=image",
    "draft_add": "POST /cgi-bin/draft/add",
    "draft_get": "POST /cgi-bin/draft/get",
}

_PLACEHOLDER = re.compile(r"(your|xxx|changeme|placeholder|todo|<.*>)", re.IGNORECASE)


def author_for(dna: dict[str, Any]) -> str:
    """The byline WeChat will show, taken from the account's own DNA."""
    account = str(dna.get("account") or "").strip()
    if account:
        return account
    brand = dna.get("brand") or {}
    return str(brand.get("name") or brand.get("slogan") or "").strip()


_IMG_SRC_RE = re.compile(r'(<img\b[^>]*?\bsrc=["\'])([^"\']+)(["\'][^>]*>)', re.IGNORECASE)


def extract_local_image_refs(html: str) -> list[str]:
    """Return unique local ``<img src>`` references in order of appearance.

    Remote URLs (``http://``, ``https://``) and inline ``data:`` URIs are left
    untouched because WeChat only needs local assets uploaded to ``media/uploadimg``.
    """
    seen: list[str] = []
    for _, src, _ in _IMG_SRC_RE.findall(str(html or "")):
        cleaned = src.strip()
        if not cleaned or cleaned.startswith(("http://", "https://", "data:", "//")):
            continue
        if cleaned not in seen:
            seen.append(cleaned)
    return seen


def rewrite_image_urls(html: str, url_map: dict[str, str]) -> str:
    """Replace local ``<img src>`` values using ``url_map``."""
    def _replace(match: re.Match[str]) -> str:
        prefix, src, suffix = match.groups()
        mapped = url_map.get(src.strip())
        return f"{prefix}{mapped}{suffix}" if mapped else match.group(0)

    return _IMG_SRC_RE.sub(_replace, str(html or ""))


def normalise_html(html: str) -> str:
    """Collapse whitespace and WeChat server HTML/CDN normalizations for read-back."""
    text = str(html or "").replace("&#39;", "'")
    text = re.sub(r">\s+<", "><", text)
    text = re.sub(r"<br\s*/?>", "<br>", text, flags=re.IGNORECASE)
    text = re.sub(r"position\s*:\s*relative\s*;?", "", text, flags=re.IGNORECASE)
    text = re.sub(r'style="\s+', 'style="', text)
    text = re.sub(r'\s+"', '"', text)
    # WeChat draft/get rewrites <img src="http://mmbiz.qpic.cn/.../0?from=appmsg">
    # to <img data-src="https://mmbiz.qpic.cn/.../640?from=appmsg">.
    text = re.sub(r"\bdata-src=", "src=", text, flags=re.IGNORECASE)
    text = re.sub(r"http://mmbiz\.qpic\.cn/", "https://mmbiz.qpic.cn/", text, flags=re.IGNORECASE)
    text = re.sub(r"(https://mmbiz\.qpic\.cn/[^\"'\s>]+?)/(?:0|640)(\?[^\"'\s>]*)", r"\1\2", text, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", text).strip()


def content_digest(html: str) -> str:
    return hashlib.sha256(normalise_html(html).encode("utf-8")).hexdigest()


def _first_sentence(text: str, budget: int) -> str:
    plain = re.sub(r"<[^>]+>", "", str(text or "")).strip()
    if len(plain) <= budget:
        return plain
    head = plain[:budget]
    for mark in ("。", "！", "？", "；", ".", "!", "?", ";"):
        cut = head.rfind(mark)
        if cut >= budget // 2:
            return head[: cut + 1]
    return head.rstrip() + "…"


def build_articles(
    article: dict[str, Any],
    dna: dict[str, Any],
    *,
    thumb_media_id: str = "",
    open_comment: bool = False,
    fans_only_comment: bool = True,
) -> dict[str, Any]:
    """Shape one article into a WeChat draft payload plus the issues found.

    ``article`` carries ``title``, ``content`` (HTML, or ``body`` from
    delivery drafts) and optionally ``digest`` and ``source_url``. The result is
    data: nothing is uploaded, nothing is claimed, and every adjustment is
    recorded.
    """
    rules = graphic_specs.rules(PLATFORM)
    issues: list[dict[str, Any]] = []

    title_raw = str(article.get("title") or "").strip()
    title = title_raw
    if rules["title_max_hard"] and len(title_raw) > rules["title_max_hard"]:
        title = title_raw[: rules["title_max_hard"] - 1].rstrip("，、,· ") + "…"
        issues.append({
            "code": "TITLE_TRUNCATED",
            "severity": "warning",
            "detail": f"{len(title_raw)} -> {len(title)} 字符，原文保留",
        })
        issues.append({
            "code": "TITLE_OVER_HARD_LIMIT",
            "severity": "blocker",
            "detail": f"标题 {len(title_raw)} 字符超过硬上限 {rules['title_max_hard']}；不静默截断交付",
        })
    elif rules["title_max_soft"] and len(title_raw) > rules["title_max_soft"]:
        issues.append({
            "code": "TITLE_OVER_SOFT_LIMIT",
            "severity": "warning",
            "detail": f"{len(title_raw)} > {rules['title_max_soft']} 字符（约定值）",
        })

    content = str(article.get("content") or article.get("body") or "")
    if not normalise_html(content):
        issues.append({
            "code": "CONTENT_EMPTY", "severity": "blocker",
            "detail": "草稿正文为空",
        })
    visible_len = _visible_char_count(content)
    if rules["body_max_hard"] and visible_len > rules["body_max_hard"]:
        issues.append({
            "code": "BODY_OVER_HARD_LIMIT", "severity": "blocker",
            "detail": f"正文可见文本 {visible_len} 字符超过硬上限 {rules['body_max_hard']}；不静默删减交付",
        })
    raw_bytes = len(content.encode("utf-8"))
    if raw_bytes > HTML_MAX_BYTES_HARD:
        issues.append({
            "code": "HTML_PAYLOAD_OVER_HARD_LIMIT", "severity": "blocker",
            "detail": f"HTML 体积 {raw_bytes} 字节超过上限 {HTML_MAX_BYTES_HARD}；请精简内联样式",
        })

    digest_raw = str(article.get("digest") or "").strip()
    digest = digest_raw or _first_sentence(content, rules["summary_max"] or 120)
    if rules["summary_max"] and len(digest) > rules["summary_max"]:
        digest = digest[: rules["summary_max"] - 1].rstrip() + "…"
        issues.append({
            "code": "DIGEST_TRUNCATED", "severity": "warning",
            "detail": f"摘要收敛到 {rules['summary_max']} 字符",
        })

    if not thumb_media_id:
        issues.append({
            "code": "COVER_REQUIRED", "severity": "blocker",
            "detail": "缺少 thumb_media_id；微信不接受没有封面的草稿",
        })

    payload = {
        "title": title,
        "title_original": title_raw if title != title_raw else "",
        "author": author_for(dna),
        "digest": digest,
        "content": content,
        "content_source_url": str(article.get("source_url") or "").strip(),
        "thumb_media_id": thumb_media_id,
        "need_open_comment": 1 if open_comment else 0,
        "only_fans_can_comment": 1 if fans_only_comment else 0,
    }
    blocked = [i for i in issues if i["severity"] == "blocker"]
    return {
        "platform": PLATFORM,
        "article": payload,
        "issues": issues,
        "state": "BLOCKED" if blocked else "READY_FOR_DRAFT",
        "content_digest": content_digest(content),
    }


#: Account slug -> credential slot mapping (defaults to slot 1).
ACCOUNT_SLOTS: dict[str, int] = {
    "x-superplay-future-intelligence": 1,
    "x-superplay-1024": 2,
}


def credential_keys_for(account_slug: str = "", slot: int | None = None) -> tuple[str, str]:
    resolved = slot or ACCOUNT_SLOTS.get(account_slug.strip(), 1)
    return (f"WECHAT_{resolved}_APPID", f"WECHAT_{resolved}_APPSECRET")


def preflight(env: dict[str, Any], *, account_slug: str = "", slot: int | None = None) -> dict[str, Any]:
    """Check the credential *shape* without ever echoing a value.

    An offline check cannot prove the secret works, and it cannot see whether the
    caller's exit IP is whitelisted — WeChat answers ``40164`` for that. Both are
    reported as unknown rather than guessed, because a fake green here is what
    sends someone into a 30-minute debugging session.
    """
    checks: list[dict[str, Any]] = []
    appid_key, secret_key = credential_keys_for(account_slug, slot)

    appid = str(env.get(appid_key) or "").strip()
    secret = str(env.get(secret_key) or "").strip()

    if not appid:
        checks.append({"name": "appid_present", "ok": False, "detail": f"缺少 {appid_key}"})
    elif not appid.startswith("wx") or len(appid) < 16:
        checks.append({"name": "appid_shape", "ok": False,
                       "detail": f"AppID 形状不像微信的（长度 {len(appid)}，应以 wx 开头）"})
    elif _PLACEHOLDER.search(appid):
        checks.append({"name": "appid_placeholder", "ok": False, "detail": "AppID 仍是占位符"})
    else:
        checks.append({"name": "appid_present", "ok": True, "detail": f"长度 {len(appid)}"})

    if not secret:
        checks.append({"name": "secret_present", "ok": False, "detail": f"缺少 {secret_key}"})
    elif len(secret) < 32:
        checks.append({"name": "secret_shape", "ok": False,
                       "detail": f"AppSecret 长度 {len(secret)}，通常为 32"})
    elif _PLACEHOLDER.search(secret):
        checks.append({"name": "secret_placeholder", "ok": False, "detail": "AppSecret 仍是占位符"})
    else:
        checks.append({"name": "secret_present", "ok": True, "detail": f"长度 {len(secret)}"})

    ok = all(check["ok"] for check in checks)
    return {
        "ok": ok,
        "checks": checks,
        "ip_whitelist": "UNKNOWN",
        "ip_whitelist_note": "出口 IP 是否加白只能靠真实 token 请求判定；40164 即为未加白",
        "secrets_echoed": False,
    }


def plan(*, cover_to_upload: bool) -> list[dict[str, Any]]:
    """The ordered calls this script will make, with the reason for each.

    ``cover_to_upload`` means "a cover file is about to be uploaded", not "a
    thumb_media_id already exists". The distinction matters: passing a cover path
    and skipping the upload step would send ``draft/add`` without a media id and
    WeChat would reject it.
    """
    steps = [
        {"step": 1, "call": "token", "endpoint": DRAFT_ENDPOINTS["token"],
         "why": "拿 access_token；40164 说明出口 IP 未加白"},
    ]
    if cover_to_upload:
        steps.append({
            "step": 2, "call": "material_add_image",
            "endpoint": DRAFT_ENDPOINTS["material_add_image"],
            "why": "上传封面为永久素材，换取 thumb_media_id",
        })
    steps.extend([
        {"step": len(steps) + 1, "call": "draft_add", "endpoint": DRAFT_ENDPOINTS["draft_add"],
         "why": "创建草稿；只到草稿边界，不群发"},
        {"step": len(steps) + 2, "call": "draft_get", "endpoint": DRAFT_ENDPOINTS["draft_get"],
         "why": "回读草稿内容，回读通过才允许写 publish_completed"},
    ])
    return steps


def readback_check(requested: dict[str, Any], fetched: dict[str, Any]) -> dict[str, Any]:
    """Compare what we asked WeChat to store with what WeChat says it stored.

    Only the fields this module shaped are compared. A mismatch is a real failure:
    it means the platform edited, truncated or replaced something, and a receipt
    written before this check would be a claim about a draft that never existed.
    """
    issues: list[dict[str, Any]] = []

    if not fetched:
        return {"ok": False, "issues": [{"code": "DRAFT_NOT_FOUND", "detail": "draft/get 无返回"}]}

    for field in ("title", "digest"):
        want = str(requested.get(field) or "")
        got = str(fetched.get(field) or "")
        if want and got and want != got:
            issues.append({
                "code": f"{field.upper()}_MISMATCH",
                "detail": f"请求 {len(want)} 字符，回读 {len(got)} 字符",
            })

    want_digest = content_digest(str(requested.get("content") or ""))
    got_digest = content_digest(str(fetched.get("content") or ""))
    if want_digest != got_digest:
        issues.append({
            "code": "CONTENT_MISMATCH",
            "detail": f"请求 {want_digest[:12]}… vs 回读 {got_digest[:12]}…",
        })

    return {"ok": not issues, "issues": issues}


def attempt_path(root, appid, shaped_article, cover_digest):
    """Local official-API namespace; never store credentials or article bytes."""
    identity = json.dumps(
        [hashlib.sha256(appid.encode("utf-8")).hexdigest(), shaped_article, cover_digest],
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    return root / hashlib.sha256(identity.encode("utf-8")).hexdigest()


def valid_media_id(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 1024


def load_attempt(marker):
    try:
        data = json.loads(_fs_path(Path(marker) / "ids.json").read_text(encoding="utf-8"))
        thumb_id, media_id = data["thumb_id"], data["media_id"]
        if data["attempt"] == marker.name and all(map(valid_media_id, (thumb_id, media_id))):
            return thumb_id, media_id
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


def save_attempt(marker, thumb_id, media_id):
    marker = Path(marker)
    folder = _fs_path(marker)
    tmp = _fs_path(folder / "ids.tmp")
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                   "w", encoding="utf-8") as out:
        json.dump({"attempt": marker.name, "thumb_id": thumb_id, "media_id": media_id}, out)
        out.flush()
        os.fsync(out.fileno())
    tmp.replace(_fs_path(folder / "ids.json"))


def _valid_retry_receipt(marker):
    try:
        data = json.loads(_fs_path(Path(marker) / RETRY_AUTH_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    retry_id = str(data.get("retry_id") or "") if isinstance(data, dict) else ""
    if (not isinstance(data, dict) or data.get("schema") != RETRY_AUTH_SCHEMA
            or data.get("status") != "AUTHORIZED"
            or data.get("attempt_sha256") != Path(marker).name
            or data.get("confirmed_no_draft") is not True
            or not str(data.get("reviewer") or "").strip()
            or not str(data.get("reason") or "").strip()
            or not re.fullmatch(r"[0-9a-f]{32}", retry_id)):
        return None
    return data


def _retry_authorization(marker):
    marker = Path(marker)
    if _retry_ledger_unsafe(marker):
        return None
    data = _valid_retry_receipt(marker)
    if data is None:
        return None
    if _outcome_dir(marker) is not None:
        return None
    retry_marker = marker / "retries" / str(data["retry_id"])
    if _fs_path(retry_marker).exists() or retry_marker.is_symlink():
        return None
    return data


def claim_attempt(marker):
    """Reserve a new attempt or consume one signed, unused no-draft retry."""
    marker = Path(marker)
    if marker.is_symlink():
        return None
    try:
        marker.mkdir(mode=0o700)
        return marker
    except FileExistsError:
        authorization = _retry_authorization(marker)
        if authorization is None:
            return None
        retries_dir = marker / "retries"
        if retries_dir.is_symlink():
            return None
        retry_marker = _fs_path(marker / "retries" / str(authorization["retry_id"]))
        try:
            retry_marker.mkdir(parents=True, mode=0o700)
            return retry_marker
        except (FileExistsError, OSError):
            return None
    except OSError:
        return None


def authorize_retry(marker, *, reviewer, reason, confirmed_no_draft=False):
    """Authorize exactly one retry for a full SHA-256 attempt after manual reconciliation.

    A further authorization is allowed only when the previous authorized retry
    was consumed and is itself still unresolved (no saved draft id); earlier
    ``retries/<id>`` directories stay in place as the audit trail.
    """
    marker = Path(marker)
    marker_abs = _fs_path(marker)
    if (marker_abs.is_symlink() or not marker_abs.is_dir()
            or not re.fullmatch(r"[0-9a-f]{64}", marker.name)):
        raise ValueError("Expected an existing direct WeChat attempt marker with a SHA-256 name")
    if not str(reviewer or "").strip() or not str(reason or "").strip():
        raise ValueError("A named reviewer and retry reason are required")
    if not confirmed_no_draft:
        raise ValueError("A human must explicitly confirm that no WeChat draft exists")
    if load_attempt(marker) is not None:
        raise ValueError("An existing WeChat draft ID is present; verify it instead of retrying")
    ids_path = _fs_path(marker / "ids.json")
    if ids_path.exists() or ids_path.is_symlink():
        raise ValueError("An unreadable WeChat draft record is present; verify it instead of retrying")
    marker_manual = _fs_path(marker / MANUAL_FILE)
    if marker_manual.exists() or marker_manual.is_symlink():
        raise ValueError("A manually reconciled WeChat draft already exists; retry is refused")
    retries = marker / "retries"
    if retries.is_symlink():
        raise ValueError("Refusing a symlinked retry directory")
    retries_fs = _fs_path(retries)
    if retries_fs.exists() or retries_fs.is_symlink():
        if retries_fs.is_symlink() or not retries_fs.is_dir():
            raise ValueError("The retry ledger is unreadable; retry is refused")
        try:
            entries = sorted(retries_fs.iterdir(), key=lambda entry: entry.name)
        except OSError:
            raise ValueError("The retry ledger is unreadable; retry is refused") from None
        for entry in entries:
            if not re.fullmatch(r"[0-9a-f]{32}", entry.name):
                continue
            if entry.is_symlink() or not entry.is_dir():
                raise ValueError("The retry ledger contains an unsafe entry; retry is refused")
            if load_attempt(entry) is not None:
                raise ValueError("The authorized retry saved a draft id; verify it instead of retrying")
            entry_ids = _fs_path(entry / "ids.json")
            if entry_ids.exists() or entry_ids.is_symlink():
                raise ValueError("The authorized retry has an unreadable draft record; verify it instead of retrying")
            entry_manual = _fs_path(entry / MANUAL_FILE)
            if entry_manual.exists() or entry_manual.is_symlink():
                raise ValueError("The authorized retry was reconciled as an existing draft; retry is refused")
    auth_path = _fs_path(marker / RETRY_AUTH_FILE)
    supersedes = None
    if auth_path.exists() or auth_path.is_symlink():
        if auth_path.is_symlink():
            raise ValueError("A retry authorization already exists for this attempt")
        try:
            previous = json.loads(auth_path.read_text(encoding="utf-8"))
            previous_id = str(previous.get("retry_id") or "") if isinstance(previous, dict) else ""
        except (OSError, ValueError):
            previous_id = ""
        previous_dir = marker / "retries" / previous_id
        if (not re.fullmatch(r"[0-9a-f]{32}", previous_id)
                or not _fs_path(previous_dir).is_dir() or previous_dir.is_symlink()):
            raise ValueError("A retry authorization already exists for this attempt")
        supersedes = marker / RETRY_AUTH_FILE
    payload = {
        "schema": RETRY_AUTH_SCHEMA,
        "status": "AUTHORIZED",
        "attempt_sha256": marker.name,
        "retry_id": uuid.uuid4().hex,
        "reviewer": str(reviewer).strip(),
        "reason": str(reason).strip(),
        "confirmed_no_draft": True,
        "authorized_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
    }
    if supersedes is not None:
        temp = _fs_path(marker / f"retry-auth.{uuid.uuid4().hex}.tmp")
        with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                       "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, _fs_path(supersedes))
        return payload
    with _fs_path(marker / RETRY_AUTH_FILE).open("x", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    return payload


def _fs_path(path) -> Path:
    """Use Win32 extended-length paths when deep attempt dirs near MAX_PATH."""
    if os.name == "nt":
        raw = os.path.abspath(str(path))
        if len(raw) >= 200 and not raw.startswith("\\\\?\\"):
            if raw.startswith("\\\\"):
                return Path("\\\\?\\UNC\\" + raw[2:])
            return Path("\\\\?\\" + raw)
    return Path(path)


def _appid_digest(appid) -> str:
    return hashlib.sha256(str(appid or "").encode("utf-8")).hexdigest()


def write_attempt_meta(directory, *, appid, attempt, account="") -> None:
    """Record the target scope of a claimed attempt (AppID digest only)."""
    marker = Path(directory)
    if marker.is_symlink() or not marker.is_dir():
        raise ValueError("Expected a claimed WeChat attempt directory")
    payload = {"schema": ATTEMPT_META_SCHEMA, "platform": PLATFORM,
               "appid_sha256": _appid_digest(appid), "account": str(account or "").strip(),
               "attempt_sha256": str(attempt)}
    folder = _fs_path(marker)
    temp = _fs_path(folder / f"attempt.{uuid.uuid4().hex}.tmp")
    with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                   "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, sort_keys=True)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, _fs_path(folder / ATTEMPT_META_FILE))


def _read_attempt_meta(directory):
    """Return ``(state, meta)`` where state is absent / invalid / ok."""
    path = _fs_path(Path(directory) / ATTEMPT_META_FILE)
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return "absent", None
    except OSError:
        return "invalid", None
    try:
        data = json.loads(raw)
    except ValueError:
        return "invalid", None
    if not isinstance(data, dict) or data.get("schema") != ATTEMPT_META_SCHEMA:
        return "invalid", None
    return "ok", data


def pending_reconciliation(state_root=None, *, appid: str = "", account: str = "",
                           ignore: str = ""):
    """Cross-run guard: an unreconciled UNKNOWN attempt blocks this account.

    The attempt key binds the exact shaped article, inline images and cover, so
    a revised article gets a new key. Without this account-level scan a later
    run would upload and create a draft again while an earlier attempt's
    outcome is still UNKNOWN. Only a named human decision clears it: a saved
    draft id, or a no-draft retry authorization from ``authorize_retry``.
    """
    account = str(account or "").strip()
    if not str(appid or "").strip() and not account:
        return None
    root = Path(state_root) if state_root is not None else ATTEMPT_ROOT
    try:
        if root.is_symlink():
            return _unreadable_state("")
        if not root.exists():
            return None
        if not root.is_dir():
            return _unreadable_state("")
        markers = sorted(entry for entry in root.iterdir()
                         if entry.is_dir() and not entry.is_symlink()
                         and re.fullmatch(r"[0-9a-f]{64}", entry.name))
    except OSError:
        return _unreadable_state("")
    digest = _appid_digest(appid) if str(appid or "").strip() else ""
    for marker in markers:
        if ignore and marker.name == ignore:
            continue
        if _retry_ledger_unsafe(marker):
            return _unreadable_state(marker.name[:16])
        active, authorized_retry_pending = _active_attempt_dir(marker)
        if authorized_retry_pending:
            continue  # a named human authorized one retry that is not consumed yet
        meta_state, meta = _read_attempt_meta(active)
        if meta_state == "absent" and active != marker:
            meta_state, meta = _read_attempt_meta(marker)
        if meta_state == "absent":
            continue  # legacy reservation without a target scope record
        if meta_state != "ok":
            return {"ok": False, "status": "attempt_state_unavailable",
                    "attempt_id": active.name[:16], "prior_attempt_id": marker.name[:16],
                    "reason": "尝试范围记录无法读取；未再次上传或创建，请人工核验公众号草稿与本地状态"}
        if meta.get("attempt_sha256") != marker.name:
            return {"ok": False, "status": "attempt_state_unavailable",
                    "attempt_id": active.name[:16], "prior_attempt_id": marker.name[:16],
                    "reason": "尝试范围记录与预留不一致；未再次上传或创建，请人工核验公众号草稿与本地状态"}
        matches_appid = bool(digest) and meta.get("appid_sha256") == digest
        matches_account = bool(account) and str(meta.get("account") or "").strip() == account
        if not (matches_appid or matches_account):
            continue
        if _manual_reconciled(active, marker.name) or load_attempt(active) is not None:
            continue  # a human recorded the existing draft, or a draft id is saved
        return {"ok": False, "status": "reconciliation_required",
                "attempt_id": active.name[:16], "prior_attempt_id": marker.name[:16],
                "reason": "先前公众号草稿尝试结果未知且尚未对账；未重新上传或创建，请人工核验"}
    return None


def _unreadable_state(attempt_id: str) -> dict:
    return {"ok": False, "status": "attempt_state_unavailable", "attempt_id": attempt_id,
            "reason": "本地尝试账本无法读取；未再次上传或创建，请人工核验公众号草稿与本地状态"}


def _manual_reconciled(directory, key: str) -> bool:
    try:
        record = json.loads(_fs_path(Path(directory) / MANUAL_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    digest = record.get("media_id_sha256") if isinstance(record, dict) else None
    return bool(
        isinstance(record, dict) and record.get("state") == "manually_reconciled"
        and record.get("attempt_sha256") == key
        and isinstance(record.get("reviewer"), str) and record["reviewer"].strip()
        and isinstance(digest, str) and len(digest) == 64
        and all(ch in "0123456789abcdef" for ch in digest))


def _retry_dirs(marker):
    retries = _fs_path(Path(marker) / "retries")
    if retries.is_symlink():
        return []
    try:
        return sorted(
            (entry for entry in retries.iterdir()
             if entry.is_dir() and not entry.is_symlink()
             and re.fullmatch(r"[0-9a-f]{32}", entry.name)),
            key=lambda entry: entry.name)
    except OSError:
        return []


def _retry_ledger_unsafe(marker):
    retries = _fs_path(Path(marker) / "retries")
    if retries.is_symlink():
        return True
    try:
        if not retries.exists():
            return False
        if not retries.is_dir():
            return True
        for entry in retries.iterdir():
            if (re.fullmatch(r"[0-9a-f]{32}", entry.name)
                    and (entry.is_symlink() or not entry.is_dir())):
                return True
    except OSError:
        return True
    return False


def _latest_retry_dir(marker):
    try:
        candidates = _retry_dirs(marker)
        if not candidates:
            return None
        return max(candidates, key=lambda entry: (entry.stat().st_mtime_ns, entry.name))
    except OSError:
        return None


def _outcome_record_present(directory):
    directory = Path(directory)
    ids = _fs_path(directory / "ids.json")
    manual = _fs_path(directory / MANUAL_FILE)
    return bool(ids.exists() or ids.is_symlink() or manual.exists() or manual.is_symlink())


def _outcome_dir(marker):
    marker = Path(marker)
    if _outcome_record_present(marker):
        return marker
    latest = _latest_retry_dir(marker)
    if latest is not None and _outcome_record_present(latest):
        return latest
    for directory in reversed(_retry_dirs(marker)):
        if _outcome_record_present(directory):
            return directory
    return None


def _active_attempt_dir(marker):
    """The attempt directory that currently carries the outcome and whether a
    fully validated named-human retry authorization is still unconsumed."""
    marker = Path(marker)
    if _retry_ledger_unsafe(marker):
        return marker, False
    receipt = _valid_retry_receipt(marker)
    if receipt is not None:
        retry_id = str(receipt["retry_id"])
        retry_marker = marker / "retries" / retry_id
        if retry_marker.is_symlink():
            return marker, False
        if _fs_path(retry_marker).is_dir():
            return retry_marker, False
        if _fs_path(retry_marker).exists():
            return marker, False
        outcome = _outcome_dir(marker)
        return (outcome, False) if outcome is not None else (marker, True)
    try:
        raw = json.loads(_fs_path(marker / RETRY_AUTH_FILE).read_text(encoding="utf-8"))
        retry_id = str(raw.get("retry_id") or "") if isinstance(raw, dict) else ""
    except (OSError, ValueError):
        retry_id = ""
    if re.fullmatch(r"[0-9a-f]{32}", retry_id):
        retry_marker = marker / "retries" / retry_id
        if retry_marker.is_symlink():
            return marker, False
        if _fs_path(retry_marker).is_dir():
            return retry_marker, False
        if _fs_path(retry_marker).exists():
            return marker, False
    # The authorization pointer is missing, malformed or points nowhere: fall
    # back to the latest consumed reservation in the append-only retries/ trail.
    latest = _latest_retry_dir(marker)
    return (latest, False) if latest is not None else (marker, False)


def record_existing_draft(marker, *, media_id, reviewer) -> dict:
    """Record a human-confirmed existing WeChat draft for an unresolved attempt.

    Only digest fingerprints and the reviewer name are stored. This clears the
    cross-run UNKNOWN block without authorizing any resend.
    """
    marker = Path(marker)
    if marker.is_symlink() or not marker.is_dir() or not re.fullmatch(r"[0-9a-f]{64}", marker.name):
        raise ValueError("Expected an existing direct WeChat attempt marker with a SHA-256 name")
    if not str(reviewer or "").strip():
        raise ValueError("A named reviewer is required")
    if not valid_media_id(media_id):
        raise ValueError("A valid WeChat draft media_id is required")
    active, authorized_retry_pending = _active_attempt_dir(marker)
    if authorized_retry_pending:
        raise ValueError("A retry authorization is pending for this attempt; retry or refuse first")
    payload = {
        "state": "manually_reconciled",
        "attempt_sha256": marker.name,
        "reviewer": str(reviewer).strip(),
        "media_id_sha256": hashlib.sha256(str(media_id).encode("utf-8")).hexdigest(),
        "recorded_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
    }
    target = _fs_path(active / MANUAL_FILE)
    with target.open("x", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    return payload


def attempt_outcome(marker):
    """Classify one existing WeChat reservation as a refusal state.

    Returns ``(status, media_id, active_directory)`` where status is
    ``existing_draft_id``, ``manually_reconciled`` or
    ``reconciliation_required``. The active directory follows a consumed retry
    (including one whose authorized payload is malformed) so a human
    reconciliation recorded on that retry is honoured by every caller.
    """
    marker = Path(marker)
    active, _pending_retry = _active_attempt_dir(marker)
    prior = load_attempt(active)
    if prior is not None:
        return "existing_draft_id", prior[1], active
    if _manual_reconciled(active, marker.name):
        return "manually_reconciled", None, active
    return "reconciliation_required", None, active


def existing_attempt_outcome(state_root=None, appid: str = "", shaped_article=None,
                             cover_digest: str = "", account: str = ""):
    """Deterministic precheck for an existing official-API attempt marker.

    Runs before any network probe or ``wechatpy`` import so a replayed project
    never uploads a second cover or creates a duplicate draft. Returns ``None``
    when no marker exists; otherwise a refusal dict mirroring the publish-time
    reconciliation result.
    """
    root = Path(state_root) if state_root is not None else ATTEMPT_ROOT
    marker = attempt_path(root, str(appid or ""), shaped_article, str(cover_digest or ""))
    if marker.is_symlink() or (marker.exists() and not marker.is_dir()):
        return {"ok": False, "status": "attempt_state_unavailable", "attempt_id": marker.name[:16],
                "reason": "本地尝试记录不是安全目录；未重新上传或创建，请人工核验公众号草稿"}
    if not marker.exists():
        # No exact marker, but a direct return: an unreconciled UNKNOWN
        # attempt for this official account still blocks new content.
        return pending_reconciliation(root, appid=appid, account=account)
    if _retry_authorization(marker) is not None:
        # One human-authorized retry of this exact attempt is allowed, but not
        # while another UNKNOWN attempt for the same account is unreconciled.
        return pending_reconciliation(root, appid=appid, account=account)
    attempt_id = marker.name[:16]
    status, media_id, _active = attempt_outcome(marker)
    if status == "existing_draft_id":
        return {
            "ok": False,
            "status": "existing_draft_id",
            "attempt_id": attempt_id,
            "media_id": media_id,
            "reason": "已保存草稿 ID；请另行授权后用 verify 读取，不重新创建",
        }
    if status == "manually_reconciled":
        return {"ok": False, "status": "manually_reconciled", "attempt_id": attempt_id,
                "reason": "人工已登记存在公众号草稿；不再重新上传或创建"}
    return {
        "ok": False,
        "status": "reconciliation_required",
        "attempt_id": attempt_id,
        "reason": "已有草稿尝试但无可核回执；请人工对账，不重新上传或创建",
    }
