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

ATTEMPT_ROOT = Path(__file__).resolve().parents[3] / ".runtime" / "graphic-draft-attempts"
RETRY_AUTH_SCHEMA = "contentops.draft-attempt-retry/v1"
RETRY_AUTH_FILE = "retry-authorization.json"
#: Minimal target metadata inside each reservation. It holds no title, URL or
#: article bytes; only the platform, account and the attempt digest, so a later
#: run can find an unreconciled UNKNOWN outcome for the same platform + account
#: even when the reviewed bytes changed.
ATTEMPT_META_SCHEMA = "contentops.draft-attempt-scope/v1"
ATTEMPT_META_FILE = "attempt.json"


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
        manual = _fs_path(marker / "manual.json")
        confirmed = _fs_path(marker / "confirmed.json")
        previous = json.loads((manual if manual.exists() else confirmed).read_text(encoding="utf-8"))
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
        if len(raw) >= 200 and not raw.startswith("\\\\?\\"):
            if raw.startswith("\\\\"):
                return Path("\\\\?\\UNC\\" + raw[2:])
            return Path("\\\\?\\" + raw)
    return path


def _target(platform: object, account: object = "") -> tuple[str, str]:
    return (str(platform or "").strip().casefold(), str(account or "").strip())


def _write_attempt_meta(directory: Path, *, platform: str, account: str, key: str) -> None:
    names = _target(platform, account)
    payload = {"schema": ATTEMPT_META_SCHEMA, "platform": names[0], "account": names[1],
               "attempt_sha256": key}
    folder = _fs_path(directory)
    temp = _fs_path(folder / f"attempt.{uuid.uuid4().hex}.tmp")
    with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                   "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, sort_keys=True)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, _fs_path(folder / ATTEMPT_META_FILE))


def _read_attempt_meta(directory: Path) -> tuple[str, dict | None]:
    """Return ``(state, meta)`` where state is absent / invalid / ok."""
    path = _fs_path(directory / ATTEMPT_META_FILE)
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


def _marker_outcome_state(directory: Path, key: str) -> str:
    """Classify one reservation as reconciled, reported, or still UNKNOWN."""
    for name in ("manual.json", "confirmed.json"):
        try:
            data = json.loads(_fs_path(directory / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        digest = data.get("locator_sha256") if isinstance(data, dict) else None
        if (isinstance(data, dict) and data.get("attempt_sha256") == key
                and isinstance(digest, str) and len(digest) == 64
                and all(ch in "0123456789abcdef" for ch in digest)):
            if name == "manual.json" and data.get("state") == "manually_reconciled":
                return "reconciled"
            if name == "confirmed.json" and data.get("state") == "bridge_reported":
                return "confirmed"
    return "unknown"


def _retry_dirs(marker: Path) -> list[Path]:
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


def _retry_ledger_unsafe(marker: Path) -> bool:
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


def _latest_retry_dir(marker: Path) -> Path | None:
    try:
        candidates = _retry_dirs(marker)
        if not candidates:
            return None
        return max(candidates, key=lambda entry: (entry.stat().st_mtime_ns, entry.name))
    except OSError:
        return None


def _outcome_record_present(directory: Path) -> bool:
    for name in ("manual.json", "confirmed.json"):
        path = _fs_path(Path(directory) / name)
        if path.exists() or path.is_symlink():
            return True
    return False


def _outcome_dir(marker: Path, key: str) -> Path | None:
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


def _active_attempt_dir(marker: Path) -> tuple[Path, bool]:
    """The reservation that currently carries the outcome, and whether a
    fully validated, named-human retry authorization is still unconsumed."""
    marker = Path(marker)
    if _retry_ledger_unsafe(marker):
        return marker, False
    receipt = _valid_retry_receipt(marker, marker.name)
    retry_id = str(receipt["retry_id"]) if receipt is not None else ""
    if not retry_id:
        # Even a malformed, truncated or missing authorization names the retry
        # reservation only if it still carries a retry_id. Follow that consumed
        # directory without treating the file as authority, so an unreadable
        # ledger fails closed; when the pointer is lost, fall back to the
        # latest consumed reservation in the append-only retries/ trail.
        try:
            raw = json.loads(_fs_path(marker / RETRY_AUTH_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = None
        retry_id = str(raw.get("retry_id") or "") if isinstance(raw, dict) else ""
    if re.fullmatch(r"[0-9a-f]{32}", retry_id):
        retry_dir = marker / "retries" / retry_id
        if retry_dir.is_symlink():
            return marker, False  # broken ledger layout: never treated as authorized
        if _fs_path(retry_dir).is_dir():
            return retry_dir, False
        if _fs_path(retry_dir).exists():
            return marker, False
        if receipt is not None:
            # A valid but unconsumed authorization cannot override an outcome
            # already recorded on the marker or an earlier consumed retry.
            outcome = _outcome_dir(marker, marker.name)
            return (outcome, False) if outcome is not None else (marker, True)
    latest = _latest_retry_dir(marker)
    return (latest, False) if latest is not None else (marker, False)


def _unreadable(state: str) -> dict:
    return {"ok": False, "status": "attempt_state_unavailable", "attempt_id": state,
            "reason": "本地尝试账本无法读取；未再次提交，请人工核验平台草稿与本地状态"}


def pending_reconciliation(*, state_root=None, platform: str = "", account: str = "",
                           ignore: str = "") -> dict | None:
    """Cross-run guard: an unreconciled UNKNOWN attempt blocks this target.

    The attempt key binds the exact reviewed bytes, so a newly reviewed version
    has a new key. Without this target-level scan a separate run would send a
    draft again while an earlier attempt's outcome is still UNKNOWN. Only a
    named human decision clears it: ``reconcile_draft`` (draft exists) or a
    no-draft retry authorization from ``authorize_retry``.
    """
    names = _target(platform, account)
    if not names[1]:
        return None
    root = Path(state_root) if state_root else ATTEMPT_ROOT
    try:
        if root.is_symlink():
            return _unreadable("")
        if not root.exists():
            return None
        if not root.is_dir():
            return _unreadable("")
        markers = sorted(entry for entry in root.iterdir()
                         if entry.is_dir() and not entry.is_symlink()
                         and re.fullmatch(r"[0-9a-f]{64}", entry.name))
    except OSError:
        return _unreadable("")
    for marker in markers:
        if ignore and marker.name == ignore:
            continue
        if _retry_ledger_unsafe(marker):
            return _unreadable(marker.name[:16])
        current, authorized_retry_pending = _active_attempt_dir(marker)
        if authorized_retry_pending:
            continue
        meta_state, meta = _read_attempt_meta(current)
        if meta_state == "absent" and current != marker:
            meta_state, meta = _read_attempt_meta(marker)
        if meta_state == "absent":
            continue  # legacy reservation without a target scope record
        if meta_state != "ok":
            # A present but unreadable scope record cannot be attributed; fail
            # closed instead of silently dropping the UNKNOWN reservation.
            return {"ok": False, "status": "attempt_state_unavailable",
                    "attempt_id": current.name[:16], "prior_attempt_id": marker.name[:16],
                    "reason": "尝试范围记录无法读取；未再次提交，请人工核验平台草稿与本地状态"}
        if (meta.get("platform"), meta.get("account")) != names:
            continue
        if meta.get("attempt_sha256") != marker.name:
            return {"ok": False, "status": "attempt_state_unavailable",
                    "attempt_id": current.name[:16], "prior_attempt_id": marker.name[:16],
                    "reason": "尝试范围记录与预留不一致；未再次提交，请人工核验平台草稿与本地状态"}
        if _marker_outcome_state(current, marker.name) == "unknown":
            return {"ok": False, "status": "reconciliation_required",
                    "attempt_id": current.name[:16],
                    "prior_attempt_id": marker.name[:16],
                    "reason": "先前同一平台与账号的草稿尝试结果未知且尚未对账；未再次提交，请人工核验平台草稿"}
    return None


def _valid_retry_receipt(marker: Path, key: str) -> dict | None:
    """The fully validated no-draft authorization payload for this digest."""
    try:
        receipt = json.loads(_fs_path(Path(marker) / RETRY_AUTH_FILE).read_text(encoding="utf-8"))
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
    return receipt


def _retry_authorization(marker: Path, key: str) -> dict | None:
    """Return one valid, unused no-draft authorization for this exact digest."""
    receipt = _valid_retry_receipt(marker, key)
    if receipt is None:
        return None
    marker = Path(marker)
    if _retry_ledger_unsafe(marker):
        return None
    if _outcome_dir(marker, key) is not None:
        return None
    retry_marker = marker / "retries" / str(receipt["retry_id"])
    if retry_marker.is_symlink() or _fs_path(retry_marker).exists():
        return None
    return receipt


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
        # No exact reservation, but a separate run may still owe a human
        # reconciliation for this platform + account.
        return pending_reconciliation(state_root=state_root, platform=platform, account=account)
    if marker.is_symlink() or not marker.is_dir():
        return {"ok": False, "status": "reconciliation_required", "attempt_id": key[:16],
                "reason": "发送记录不是安全目录；未再次提交，请人工核验"}
    active, authorized_retry_pending = _active_attempt_dir(marker)
    if authorized_retry_pending:
        # A human authorized one retry of this exact attempt. Other
        # unreconciled UNKNOWN attempts for the same target still block it.
        return pending_reconciliation(state_root=state_root, platform=platform, account=account,
                                      ignore=key)
    return _existing_marker_outcome(active, key)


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
    fresh = False
    try:
        marker.mkdir(mode=0o700)
        fresh = True
    except FileExistsError:
        if marker.is_symlink() or not marker.is_dir():
            return {"ok": False, "status": "reconciliation_required", "attempt_id": key[:16],
                    "reason": "发送记录不是安全目录；未再次提交，请人工核验"}
        authorization = _retry_authorization(marker, key)
        if authorization is None:
            active, _pending_retry = _active_attempt_dir(marker)
            return _existing_marker_outcome(active, key)
        # One human-authorized retry of this exact attempt is allowed, but not
        # while another UNKNOWN attempt for the same target is unreconciled.
        pending = pending_reconciliation(state_root=state_root, platform=platform,
                                         account=account, ignore=key)
        if pending is not None:
            return pending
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
    if fresh:
        # A new reviewed version has a new key. A previous UNKNOWN outcome for
        # this platform + account still has to be reconciled by a named human
        # before any new reservation may send.
        pending = pending_reconciliation(state_root=state_root, platform=platform, account=account)
        if pending is not None:
            try:
                marker.rmdir()
            except OSError:
                pass
            return pending
    try:
        _write_attempt_meta(marker, platform=platform, account=account, key=key)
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
    if not account.strip():
        raise ValueError("An account is required")
    # The production wrapper cannot be used to reserve a marker or execute
    # a provider outside the current reviewed batch authority. X Articles keep
    # their own manual-policy path; the generic low-level attempt primitive
    # remains independently testable with a caller-supplied synthetic callback.
    if str(platform).strip().casefold() != "x":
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


def reconcile_draft(marker: Path, *, confirmed_url: str, reviewer: str) -> dict:
    """Record a human-confirmed existing draft. Never reopen a reservation for sending.

    Returns the exact record written to ``manual.json``.
    """
    if not reviewer.strip() or not _usable_bridge_locator(confirmed_url):
        raise ValueError("A reviewer and valid draft URL are required")
    marker = Path(marker)
    if marker.is_symlink() or not marker.is_dir() or len(marker.name) != 64:
        raise ValueError("Expected an existing attempt directory")
    active, authorized_retry_pending = _active_attempt_dir(marker)
    if authorized_retry_pending:
        raise ValueError("A retry authorization is pending for this attempt; retry or refuse first")
    # A consumed retry that is still unresolved is the reservation that carries
    # the outcome, so the reconciliation record belongs to that directory.
    target = active if active != marker else marker
    payload = {"state": "manually_reconciled", "attempt_sha256": marker.name,
               "reviewer": reviewer.strip(),
               "locator_sha256": hashlib.sha256(confirmed_url.encode()).hexdigest()}
    with _fs_path(target / "manual.json").open("x", encoding="utf-8") as receipt:
        json.dump(payload, receipt)
        receipt.flush()
        os.fsync(receipt.fileno())
    return payload


def authorize_retry(marker: Path, *, reviewer: str, reason: str,
                    confirmed_no_draft: bool = False) -> dict:
    """Authorize exactly one new attempt after a human verified no draft exists.

    The old marker stays in place. The next reservation is created below its
    ``retries/`` directory, making the audit trail append-only. A further
    authorization is allowed only when the previous authorized retry was
    consumed and is itself still unresolved (no reported draft and no manual
    reconciliation); earlier ``retries/<id>`` directories stay in place.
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
    marker_manual = _fs_path(marker / "manual.json")
    if marker_manual.is_file() or marker_manual.is_symlink():
        raise ValueError("A manually reconciled draft already exists; retry is refused")
    auth_path = _fs_path(marker / RETRY_AUTH_FILE)
    retries = _fs_path(marker / "retries")
    if retries.is_symlink():
        raise ValueError("Refusing a symlinked retry directory")
    retry_entries: list[Path] = []
    if retries.exists() or retries.is_symlink():
        if not retries.is_dir():
            raise ValueError("The retry ledger is unreadable; retry is refused")
        try:
            entries = sorted(retries.iterdir(), key=lambda entry: entry.name)
        except OSError:
            raise ValueError("The retry ledger is unreadable; retry is refused") from None
        for entry in entries:
            if not re.fullmatch(r"[0-9a-f]{32}", entry.name):
                continue
            if entry.is_symlink() or not entry.is_dir():
                raise ValueError("The retry ledger contains an unsafe entry; retry is refused")
            retry_entries.append(entry)
    _active, authorized_retry_pending = _active_attempt_dir(marker)
    if authorized_retry_pending:
        raise ValueError("A retry authorization already exists for this attempt")
    for directory in (marker, *retry_entries):
        manual = _fs_path(directory / "manual.json")
        if manual.is_file() or manual.is_symlink():
            raise ValueError("A manually reconciled draft already exists; retry is refused")
        if _marker_outcome_state(directory, key) != "unknown":
            raise ValueError("The attempt or authorized retry already has a recorded outcome; reconcile it instead")
        confirmed = _fs_path(directory / "confirmed.json")
        if confirmed.exists() or confirmed.is_symlink():
            # Any present outcome record that did not validate above is corrupt
            # or mismatched: never let a no-draft authorization override it.
            raise ValueError("The attempt has a recorded outcome that is unreadable; reconcile it instead")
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
    if auth_path.exists() or auth_path.is_symlink():
        if auth_path.is_symlink():
            raise ValueError("A retry authorization already exists for this attempt")
        # Supersede only a consumed, still-unresolved retry; the earlier
        # retries/<id> reservation remains as the audit trail.
        temp = _fs_path(marker / f"retry-auth.{uuid.uuid4().hex}.tmp")
        with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                       "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, auth_path)
        return payload
    with auth_path.open("x", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    return payload
