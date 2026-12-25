"""Checkout-local reconciliation for reviewed graphic draft sends."""

from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from contentops.platforms.wcs_bridge import parse_sync_result
from contentops.platforms.delivery_gate import X_POLICY_REFUSAL, x_policy_applies

ATTEMPT_ROOT = Path(__file__).resolve().parents[3] / ".runtime" / "graphic-draft-attempts"
RETRY_AUTH_SCHEMA = "contentops.draft-attempt-retry/v1"
RETRY_AUTH_FILE = "retry-authorization.json"


@contextmanager
def staged_draft(prepare, cover: Path | None = None):
    """Stage exactly the private bytes the delivery caller will use."""
    with tempfile.TemporaryDirectory(prefix="graphic-draft-") as temp:
        root = Path(temp)
        article = prepare(root)
        snapshot = None
        if cover is not None:
            snapshot = root / ("cover" + cover.suffix)
            snapshot.write_bytes(cover.read_bytes())
        yield article, snapshot


def _usable_bridge_locator(value: object) -> bool:
    if not isinstance(value, str) or not value or any(ch.isspace() for ch in value):
        return False
    try:
        url = urlsplit(value)
        return bool(url.scheme in {"http", "https"} and url.hostname and not url.username and not url.password)
    except ValueError:
        return False


def _attempt_key(*, platform: str, account: str, article: Path | None, title: str,
                 cover: Path | None, assets=(), article_bytes: bytes | None = None) -> str:
    # No bridge account identity is verified here. Keep a conservative shared
    # scope per checkout/platform/content; changing browser sessions or the
    # report path does not make an unresolved send safe to repeat.
    raw_article = article_bytes if article_bytes is not None else article.read_bytes()
    identity = {
        "platform": platform,
        "article_sha256": hashlib.sha256(raw_article).hexdigest(),
        "title": title,
        "cover_sha256": hashlib.sha256(cover.read_bytes()).hexdigest() if cover else None,
    }
    if account:
        identity["account"] = account.strip()
    if assets:
        identity["assets"] = [hashlib.sha256(path.read_bytes()).hexdigest() for path in assets]
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def _existing_marker_outcome(marker: Path, key: str) -> dict:
    attempt_id = key[:16]
    try:
        manual = marker / "manual.json"
        previous = json.loads((manual if manual.exists() else marker / "confirmed.json").read_text(encoding="utf-8"))
        locator_digest = previous.get("locator_sha256") if isinstance(previous, dict) else None
        if (isinstance(previous, dict) and previous.get("state") in ("bridge_reported", "manually_reconciled")
                and previous.get("attempt_sha256") == key
                and isinstance(locator_digest, str) and len(locator_digest) == 64
                and all(ch in "0123456789abcdef" for ch in locator_digest)):
            if previous["state"] == "manually_reconciled":
                return {"ok": False, "status": "manually_reconciled", "attempt_id": attempt_id,
                        "reason": "Existing draft confirmed by reviewer. No resend."}
            return {"ok": False, "status": "previous_bridge_reported", "attempt_id": attempt_id,
                    "reason": "先前桥接器曾报告草稿；未重复提交，当前账号及平台状态需人工核验"}
    except (OSError, ValueError):
        pass
    return {"ok": False, "status": "reconciliation_required", "attempt_id": attempt_id,
            "reason": "已有发送尝试或记录缺失；未再次提交，请人工核验平台草稿"}


def _fs_path(path: Path) -> Path:
    """Use Win32 extended-length paths when deep attempt/retry dirs near MAX_PATH."""
    if os.name == "nt":
        raw = os.path.abspath(str(path))
        if len(raw) >= 240 and not raw.startswith("\\\\?\\"):
            if raw.startswith("\\\\"):
                return Path("\\\\?\\UNC\\" + raw[2:])
            return Path("\\\\?\\" + raw)
    return path


def _retry_authorization(marker: Path, key: str) -> dict | None:
    """Return one valid, unused no-draft authorization for this exact digest."""
    try:
        receipt = json.loads(_fs_path(marker / RETRY_AUTH_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(receipt, dict):
        return None
    retry_id = str(receipt.get("retry_id") or "")
    if (receipt.get("schema") != RETRY_AUTH_SCHEMA
            or receipt.get("state") != "AUTHORIZED"
            or receipt.get("attempt_sha256") != key
            or receipt.get("confirmed_no_draft") is not True
            or not str(receipt.get("reviewer") or "").strip()
            or not str(receipt.get("reason") or "").strip()
            or not re.fullmatch(r"[0-9a-f]{32}", retry_id)):
        return None
    retry_marker = _fs_path(marker / "retries" / retry_id)
    return None if retry_marker.exists() else receipt


def existing_attempt_outcome(*, platform, account, article=None, title, cover=None,
                            assets=(), state_root=None, article_bytes=None) -> dict | None:
    """Return the refusal for an existing attempt marker without reserving or sending.

    Callers use this before starting Playwright so a replay is refused without
    importing a browser driver. ``submit_platform_draft_once`` still performs
    the atomic reservation before any send. ``article_bytes`` lets a caller
    (Weibo) precheck the rendered HTML before writing pack files.
    """
    if not account.strip():
        raise ValueError("An account is required")
    try:
        key = _attempt_key(platform=platform, account=account, article=article,
                           title=title, cover=cover, assets=assets,
                           article_bytes=article_bytes)
    except OSError:
        return {"ok": False, "status": "attempt_state_unavailable", "reason": "Cannot prepare attempt"}
    marker = (Path(state_root) if state_root else ATTEMPT_ROOT) / key
    if not marker.exists():
        return None
    if marker.is_symlink() or not marker.is_dir():
        return {"ok": False, "status": "reconciliation_required", "attempt_id": key[:16],
                "reason": "发送记录不是安全目录；未再次提交，请人工核验"}
    authorization = _retry_authorization(marker, key)
    if authorization:
        return None
    try:
        retry_receipt = json.loads(_fs_path(marker / RETRY_AUTH_FILE).read_text(encoding="utf-8"))
        retry_id = str(retry_receipt.get("retry_id") or "") if isinstance(retry_receipt, dict) else ""
        retry_marker = _fs_path(marker / "retries" / retry_id)
        if retry_id and retry_marker.is_dir():
            return _existing_marker_outcome(retry_marker, key)
    except (OSError, ValueError):
        pass
    return _existing_marker_outcome(marker, key)


def submit_draft_once(*, state_root: Path, platform: str, article: Path,
                       title: str, cover: Path | None, send, account="", assets=(), locator=None) -> dict:
    # Refuse before reading any content, reserving or consuming a retry marker.
    if x_policy_applies(platform):
        return {"ok": False, "status": "platform_policy_refused", "reason": X_POLICY_REFUSAL}
    try:
        key = _attempt_key(platform=platform, account=account, article=article,
                           title=title, cover=cover, assets=assets)
        attempt_id = key[:16]
        marker = state_root / key
        state_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    except OSError:
        return {"ok": False, "status": "attempt_state_unavailable", "reason": "Cannot prepare attempt"}
    try:
        marker.mkdir(mode=0o700)
    except FileExistsError:
        if marker.is_symlink() or not marker.is_dir():
            return {"ok": False, "status": "reconciliation_required", "attempt_id": key[:16],
                    "reason": "发送记录不是安全目录；未再次提交，请人工核验"}
        authorization = _retry_authorization(marker, key)
        if authorization is None:
            return _existing_marker_outcome(marker, key)
        retry_marker = _fs_path(marker / "retries" / str(authorization["retry_id"]))
        try:
            retry_marker.mkdir(parents=True, mode=0o700)
            marker = retry_marker
        except FileExistsError:
            return _existing_marker_outcome(retry_marker, key)
        except OSError:
            return {"ok": False, "status": "attempt_state_unavailable",
                    "reason": "无法保留经人工授权的重试记录；未提交"}
    except OSError:
        return {"ok": False, "status": "attempt_state_unavailable",
                "reason": "无法保留本地提交记录；未提交"}

    # Making the marker before invoking the transport is fail-closed even
    # when the process stops before it can write a result.
    try:
        out = send()
        if locator is None:
            parsed = parse_sync_result(out["stdout"])
            url = parsed["url"] if out["returncode"] == 0 and parsed["ok"] else None
        else:
            url = locator(out)
        if _usable_bridge_locator(url):
            marker_fs = _fs_path(marker)
            temp = _fs_path(marker_fs / "confirmed.tmp")
            with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                           "w", encoding="utf-8") as receipt:
                # Retain a comparable receipt fingerprint, not private title or
                # a link that might carry account- or session-bound parameters.
                json.dump({"state": "bridge_reported", "attempt_sha256": key,
                           "locator_sha256": hashlib.sha256(url.encode("utf-8")).hexdigest()},
                          receipt)
                receipt.flush()
                os.fsync(receipt.fileno())
            os.replace(temp, _fs_path(marker_fs / "confirmed.json"))
            return {"ok": True, "status": "bridge_reported", "attempt_id": attempt_id,
                    "reason": "桥接器报告了草稿；平台及当前账号尚未独立核验",
                    "cli_returncode": out.get("returncode")}
    except Exception:  # Transport errors cannot establish whether a draft exists.
        pass
    return {"ok": False, "status": "unknown_outcome", "attempt_id": attempt_id,
            "reason": "平台草稿结果未确认；不会自动重投，请人工核验"}


def submit_platform_draft_once(*, platform, account, article, title, send, cover=None,
                               assets=(), locator=None, state_root=None):
    """Call send once on reviewed inputs. Return its original result only on confirmation."""
    if x_policy_applies(platform):
        return {"ok": False, "status": "platform_policy_refused", "reason": X_POLICY_REFUSAL}
    if not account.strip():
        raise ValueError("An account is required")
    # The production wrapper cannot be used to reserve a marker or execute
    # a provider outside the current reviewed batch authority. The generic
    # low-level attempt primitive remains independently testable with a
    # caller-supplied synthetic send callback.
    from contentops.platforms import delivery_gate
    scope = delivery_gate.require_formal_draft(platform)
    if scope.stamp.get("account") != account:
        raise delivery_gate.DraftAuthorityError("FORMAL_DRAFT_ACCOUNT_NOT_CURRENT")
    delivery_gate.require_transport_file(platform, article, source=platform == "juejin")
    delivery_gate.require_transport_title(platform, title)
    if cover is not None:
        delivery_gate.require_cover_file(platform, cover)
    for asset in assets:
        delivery_gate.require_transport_file(platform, asset, visual=True)

    def capture():
        nonlocal result
        result = send()
        return result

    result = None
    outcome = submit_draft_once(state_root=state_root or ATTEMPT_ROOT, platform=platform,
                                account=account, article=article, title=title, cover=cover,
                                assets=assets, locator=locator, send=capture)
    return result if outcome["ok"] else outcome


def reconcile_draft(marker: Path, *, confirmed_url: str, reviewer: str) -> None:
    """Record a human-confirmed existing draft. Never reopen a reservation for sending."""
    if not reviewer.strip() or not _usable_bridge_locator(confirmed_url):
        raise ValueError("A reviewer and valid draft URL are required")
    if marker.is_symlink() or not marker.is_dir() or len(marker.name) != 64:
        raise ValueError("Expected an existing attempt directory")
    with (marker / "manual.json").open("x", encoding="utf-8") as receipt:
        json.dump({"state": "manually_reconciled", "attempt_sha256": marker.name,
                   "reviewer": reviewer.strip(),
                   "locator_sha256": hashlib.sha256(confirmed_url.encode()).hexdigest()}, receipt)
        receipt.flush()
        os.fsync(receipt.fileno())


def authorize_retry(marker: Path, *, reviewer: str, reason: str,
                    confirmed_no_draft: bool = False) -> dict:
    """Authorize exactly one new attempt after a human verified no draft exists.

    The old marker stays in place. The next reservation is created below its
    ``retries/`` directory, making the audit trail append-only.
    """
    marker = Path(marker)
    reviewer_clean = (reviewer or "").strip()
    reason_clean = (reason or "").strip()
    key = marker.name
    if marker.is_symlink() or not marker.is_dir() or not re.fullmatch(r"[0-9a-f]{64}", key):
        raise ValueError("Expected an existing direct attempt marker with a SHA-256 name")
    if not reviewer_clean or not reason_clean:
        raise ValueError("A named reviewer and retry reason are required")
    if not confirmed_no_draft:
        raise ValueError("A human must explicitly confirm that no platform draft exists")
    if (marker / "manual.json").is_file():
        raise ValueError("A manually reconciled draft already exists; retry is refused")
    payload = {
        "schema": RETRY_AUTH_SCHEMA,
        "state": "AUTHORIZED",
        "attempt_sha256": key,
        "retry_id": uuid.uuid4().hex,
        "reviewer": reviewer_clean,
        "reason": reason_clean,
        "confirmed_no_draft": True,
        "authorized_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
    }
    auth_path = marker / RETRY_AUTH_FILE
    with auth_path.open("x", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    return payload
