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


def submit_draft_once(*, state_root: Path, platform: str, article: Path,
                       title: str, cover: Path | None, send) -> dict:
    # No bridge account identity is verified here. Keep a conservative shared
    # scope per checkout/platform/content; changing browser sessions or the
    # report path does not make an unresolved send safe to repeat.
    try:
        identity = {
            "platform": platform,
            "article_sha256": hashlib.sha256(article.read_bytes()).hexdigest(),
            "title": title,
            "cover_sha256": hashlib.sha256(cover.read_bytes()).hexdigest() if cover else None,
        }
        key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
        attempt_id = key[:16]
        marker = state_root / key
        state_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        marker.mkdir(mode=0o700)
    except FileExistsError:
        try:
            previous = json.loads((marker / "confirmed.json").read_text(encoding="utf-8"))
            locator_digest = previous.get("locator_sha256") if isinstance(previous, dict) else None
            if (isinstance(previous, dict) and previous.get("state") == "bridge_reported"
                    and previous.get("attempt_sha256") == key
                    and isinstance(locator_digest, str) and len(locator_digest) == 64
                    and all(ch in "0123456789abcdef" for ch in locator_digest)):
                return {"ok": False, "status": "previous_bridge_reported", "attempt_id": attempt_id,
                        "reason": "先前桥接器曾报告草稿；未重复提交，当前账号及平台状态需人工核验"}
        except (OSError, ValueError):
            pass
        return {"ok": False, "status": "reconciliation_required", "attempt_id": attempt_id,
                "reason": "已有发送尝试或记录缺失；未再次提交，请人工核验平台草稿"}
    except OSError:
        return {"ok": False, "status": "attempt_state_unavailable",
                "reason": "无法保留本地提交记录；未提交"}

    # Making the marker before invoking the transport is fail-closed even
    # when the process stops before it can write a result.
    try:
        out = send()
        parsed = parse_sync_result(out["stdout"])
        if out["returncode"] == 0 and parsed["ok"] and _usable_bridge_locator(parsed["url"]):
            temp = marker / "confirmed.tmp"
            with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                           "w", encoding="utf-8") as receipt:
                # Retain a comparable receipt fingerprint, not private title or
                # a link that might carry account- or session-bound parameters.
                json.dump({"state": "bridge_reported", "attempt_sha256": key,
                           "locator_sha256": hashlib.sha256(parsed["url"].encode("utf-8")).hexdigest()},
                          receipt)
                receipt.flush()
                os.fsync(receipt.fileno())
            os.replace(temp, marker / "confirmed.json")
            return {"ok": True, "status": "bridge_reported", "attempt_id": attempt_id,
                    "reason": "桥接器报告了草稿；平台及当前账号尚未独立核验",
                    "cli_returncode": out["returncode"]}
    except (OSError, KeyError, ValueError, TypeError):
        pass
    return {"ok": False, "status": "unknown_outcome", "attempt_id": attempt_id,
            "reason": "平台草稿结果未确认；不会自动重投，请人工核验"}
