"""Checkout-local reconciliation for reviewed graphic draft sends."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from contentops.platforms.wcs_bridge import parse_sync_result

ATTEMPT_ROOT = Path(__file__).resolve().parents[3] / ".runtime" / "graphic-draft-attempts"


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
    return _existing_marker_outcome(marker, key)


def submit_draft_once(*, state_root: Path, platform: str, article: Path,
                       title: str, cover: Path | None, send, account="", assets=(), locator=None) -> dict:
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
        return _existing_marker_outcome(marker, key)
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
            temp = marker / "confirmed.tmp"
            with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                           "w", encoding="utf-8") as receipt:
                # Retain a comparable receipt fingerprint, not private title or
                # a link that might carry account- or session-bound parameters.
                json.dump({"state": "bridge_reported", "attempt_sha256": key,
                           "locator_sha256": hashlib.sha256(url.encode("utf-8")).hexdigest()},
                          receipt)
                receipt.flush()
                os.fsync(receipt.fileno())
            os.replace(temp, marker / "confirmed.json")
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
    if not account.strip():
        raise ValueError("An account is required")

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
