"""Controlled delivery of a finished artifact to a configured destination.

``deliver()`` is the single entry point. It never guesses and never falls
back: the destination is resolved from the registry, policy is checked before
any tool runs, the chosen adapter performs the copy, and the result is recorded
as a ``contentops.storage-delivery/v1`` receipt. A refusal is returned as a
receipt with ``status: BLOCKED``; it is not raised as an exception.

Dry run is the default. The CLI only performs a write with ``--apply``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .adapters import probe as probe_adapter
from .adapters import upload as adapter_upload
from .adapters import verify as adapter_verify
from .contract import (
    ASSET_SCHEMA,
    RECEIPT_SCHEMA,
    SENSITIVITY_LEVELS,
    STATUS_BLOCKED,
    STATUS_DELIVERED,
    STATUS_DRY_RUN,
    STATUS_FAILED,
    VERIFICATION_SCHEMA,
    Destination,
    StorageError,
    asset_id_for,
    normalize_relative_target,
)
from .manifest import build_manifest
from .registry import get_destination, load_registry


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _source_summary(source: Path, manifest: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if manifest is None:
        return {"kind": None, "name": Path(source).name, "file_count": None, "bytes": None, "digest": None}
    return {
        "kind": manifest["kind"],
        "name": manifest["name"],
        "file_count": manifest["file_count"],
        "bytes": manifest["bytes"],
        "digest": manifest["digest"],
        "sha256": manifest["sha256"],
        "tree_sha256": manifest["tree_sha256"],
    }


def _destination_summary(destination: Optional[Destination]) -> Optional[Dict[str, Any]]:
    if destination is None:
        return None
    return {
        "id": destination.id,
        "provider": destination.provider,
        "backend": destination.backend,
        "cross_border": destination.cross_border,
        "accepts_sensitivity": list(destination.accepts_sensitivity),
    }


def default_target(source: Path, *, today: Optional[str] = None) -> str:
    """Default destination-relative target for a deliverable.

    All destinations get a date-partitioned path (``YYYY-MM-DD/<name>``),
    matching the AI-Outputs archive convention. Feishu creates the date
    folder when the target does not exist yet.
    """
    name = Path(source).name
    date = today or datetime.now().strftime("%Y-%m-%d")
    return f"{date}/{name}"


def _receipt(
    *,
    status: str,
    dry_run: bool,
    source: Path,
    manifest: Optional[Dict[str, Any]],
    destination: Optional[Destination],
    target: Optional[str],
    uri: Optional[str],
    sensitivity: str,
    approve_overwrite: bool,
    authorize_cross_border: bool,
    blockers: List[Dict[str, Any]],
    transfer: Optional[Dict[str, Any]] = None,
    verification: Optional[Dict[str, Any]] = None,
    checks: Optional[Dict[str, Any]] = None,
    retention: str = "long_term",
    backup_policy: str = "standard",
    owner: str = "X-SuperPlay-ContentOps",
) -> Dict[str, Any]:
    asset: Optional[Dict[str, Any]] = None
    if manifest is not None and uri is not None:
        asset = {
            "schema": ASSET_SCHEMA,
            "asset_id": asset_id_for(manifest["digest"]),
            "owner": owner,
            "uri": uri,
            "sha256": manifest["digest"],
            "hash_kind": "tree_sha256" if manifest["kind"] == "directory" else "sha256",
            "sensitivity": sensitivity,
            "retention": retention,
            "backup_policy": backup_policy,
            "provider": destination.provider if destination else None,
            "updated_at": _now(),
        }
    return {
        "schema": RECEIPT_SCHEMA,
        "generated_at": _now(),
        "operation": "upload",
        "status": status,
        "dry_run": dry_run,
        "source": _source_summary(source, manifest),
        "destination": _destination_summary(destination),
        "target": {"path": target, "uri": uri},
        "sensitivity": sensitivity,
        "policy": {
            "overwrite_approved": approve_overwrite,
            "cross_border_authorized": authorize_cross_border,
            **(checks or {}),
        },
        "transfer": transfer or {"attempted": False, "performed": False, "overwrite": False},
        "verification": verification or {
            "verified": False,
            "method": None,
            "source_digest": manifest["digest"] if manifest else None,
            "target_digest": None,
        },
        "asset": asset,
        "asset_index_written": False,
        "production_ready": False,
        "publish_authorized": False,
        "blockers": blockers,
    }


def _policy_checks(
    destination: Destination,
    sensitivity: str,
    authorize_cross_border: bool,
) -> tuple[List[Dict[str, Any]], Dict[str, Any]]:
    blockers: List[Dict[str, Any]] = []
    if sensitivity not in SENSITIVITY_LEVELS:
        blockers.append(
            {
                "code": "INVALID_SENSITIVITY",
                "message": f"unknown sensitivity level {sensitivity!r}",
                "details": {"allowed": list(SENSITIVITY_LEVELS)},
            }
        )
    checks = {
        "destination_enabled": destination.enabled,
        "sensitivity_accepted": sensitivity in destination.accepts_sensitivity,
        "cross_border": destination.cross_border,
    }
    if not destination.enabled:
        blockers.append(
            {
                "code": "DESTINATION_DISABLED",
                "message": f"destination {destination.id!r} is disabled in the registry",
            }
        )
    if sensitivity == "L3":
        blockers.append(
            {
                "code": "SENSITIVITY_L3_LOCAL_ONLY",
                "message": "L3 material never travels through the delivery module; use the dedicated encrypted vault",
            }
        )
    elif sensitivity in SENSITIVITY_LEVELS and not destination.accepts(sensitivity):
        blockers.append(
            {
                "code": "SENSITIVITY_NOT_ACCEPTED",
                "message": f"destination {destination.id!r} does not accept {sensitivity} deliverables",
                "details": {"accepts": list(destination.accepts_sensitivity)},
            }
        )
    if destination.cross_border and sensitivity in ("L2", "L3") and not authorize_cross_border:
        blockers.append(
            {
                "code": "CROSS_BORDER_NOT_AUTHORIZED",
                "message": "cross-border transfer of L2+ material requires explicit authorisation",
            }
        )
    return blockers, checks


def deliver(
    source: Path,
    *,
    destination: Optional[str] = None,
    target: Optional[str] = None,
    sensitivity: str = "L1",
    dry_run: bool = True,
    approve_overwrite: bool = False,
    authorize_cross_border: bool = False,
    retention: str = "long_term",
    backup_policy: str = "standard",
    owner: str = "X-SuperPlay-ContentOps",
    registry_path: Optional[Path] = None,
    runner: Optional[Any] = None, today: Optional[str] = None,
) -> Dict[str, Any]:
    """Deliver ``source`` (file or directory) to the chosen destination.

    Returns a receipt dict; check ``status`` and ``verification.verified``.
    """
    source_path = Path(source)
    base_kwargs = dict(
        dry_run=dry_run,
        source=source_path,
        sensitivity=sensitivity,
        approve_overwrite=approve_overwrite,
        authorize_cross_border=authorize_cross_border,
    )
    try:
        registry = load_registry(registry_path)
    except StorageError as exc:
        return _receipt(
            status=STATUS_BLOCKED, manifest=None, destination=None, target=target, uri=None,
            blockers=[exc.as_blocker()], **base_kwargs,
        )
    try:
        dest = get_destination(registry, destination)
    except StorageError as exc:
        return _receipt(
            status=STATUS_BLOCKED, manifest=None, destination=None, target=target, uri=None,
            blockers=[exc.as_blocker()], **base_kwargs,
        )

    try:
        manifest = build_manifest(source_path)
    except StorageError as exc:
        return _receipt(
            status=STATUS_BLOCKED, manifest=None, destination=dest, target=target, uri=None,
            blockers=[exc.as_blocker()], **base_kwargs,
        )

    blockers, checks = _policy_checks(dest, sensitivity, authorize_cross_border)
    raw_target = target if target is not None else default_target(source_path, today=today)
    normalised: Optional[str] = None
    try:
        normalised = normalize_relative_target(raw_target)
    except StorageError as exc:
        blockers.append(exc.as_blocker())

    if not blockers:
        status = probe_adapter(dest)
        if not status.get("available"):
            blockers.append(
                {
                    "code": str(status.get("status") or "NOT_CONFIGURED"),
                    "message": str(status.get("detail") or "destination is not available"),
                    "details": {"hint": status.get("hint") or dest.setup},
                }
            )

    if blockers or normalised is None:
        return _receipt(
            status=STATUS_BLOCKED, manifest=manifest, destination=dest, target=normalised, uri=None,
            blockers=blockers, checks=checks, retention=retention, backup_policy=backup_policy,
            owner=owner, **base_kwargs,
        )

    try:
        result = adapter_upload(
            source_path,
            manifest,
            dest,
            normalised,
            dry_run=dry_run,
            approve_overwrite=approve_overwrite,
            runner=runner,
        )
    except StorageError as exc:
        failed_transfer = not exc.is_blocking()
        return _receipt(
            status=STATUS_FAILED if failed_transfer else STATUS_BLOCKED,
            manifest=manifest,
            destination=dest,
            target=normalised,
            uri=None,
            blockers=[exc.as_blocker()],
            checks=checks,
            transfer={
                "attempted": failed_transfer,
                "performed": False,
                "overwrite": False,
                "approved_overwrite": approve_overwrite,
                "outcome_unverified": failed_transfer,
            },
            retention=retention,
            backup_policy=backup_policy,
            owner=owner,
            **base_kwargs,
        )

    verification = result.get("verification") or {}
    if dry_run:
        status = STATUS_DRY_RUN
        blockers = []
    elif verification.get("verified"):
        status = STATUS_DELIVERED
        blockers = []
    else:
        status = STATUS_FAILED
        blockers = [
            {
                "code": "VERIFICATION_FAILED",
                "message": "transfer completed but read-back verification did not match the source manifest",
                "details": verification,
            }
        ]
    transfer = {
        "attempted": bool(result.get("performed")),
        "performed": bool(result.get("performed")),
        "overwrite": bool(result.get("target_exists")),
        "approved_overwrite": approve_overwrite,
        "target_exists_before": result.get("target_exists"),
    }
    return _receipt(
        status=status,
        manifest=manifest,
        destination=dest,
        target=normalised,
        uri=result.get("uri"),
        blockers=blockers,
        checks=checks,
        transfer=transfer,
        verification=verification,
        retention=retention,
        backup_policy=backup_policy,
        owner=owner,
        **base_kwargs,
    )


def verify_delivery(
    source: Path,
    *,
    destination: Optional[str] = None,
    target: Optional[str] = None,
    registry_path: Optional[Path] = None,
    runner: Optional[Any] = None, today: Optional[str] = None,
) -> Dict[str, Any]:
    """Read-only re-verification of an already delivered artifact."""
    source_path = Path(source)
    result: Dict[str, Any] = {
        "schema": VERIFICATION_SCHEMA,
        "generated_at": _now(),
        "status": STATUS_BLOCKED,
        "operation": "verify",
        "destination": None,
        "target": {"path": None, "uri": None},
        "verified": False,
        "verification": {"verified": False, "method": None},
        "production_ready": False,
        "publish_authorized": False,
        "blockers": [],
    }
    try:
        registry = load_registry(registry_path)
        dest = get_destination(registry, destination)
    except StorageError as exc:
        result["blockers"] = [exc.as_blocker()]
        return result
    result["destination"] = _destination_summary(dest)
    try:
        manifest = build_manifest(source_path)
    except StorageError as exc:
        result["blockers"] = [exc.as_blocker()]
        return result
    raw_target = target if target is not None else default_target(source_path, today=today)
    try:
        normalised = normalize_relative_target(raw_target)
    except StorageError as exc:
        result["blockers"] = [exc.as_blocker()]
        return result
    result["target"] = {"path": normalised, "uri": None}
    probe = probe_adapter(dest)
    if not probe.get("available"):
        result["blockers"] = [
            {
                "code": str(probe.get("status") or "NOT_CONFIGURED"),
                "message": str(probe.get("detail") or "destination is not available"),
                "details": {"hint": probe.get("hint") or dest.setup},
            }
        ]
        return result
    try:
        verification = adapter_verify(source_path, manifest, dest, normalised, runner=runner)
    except StorageError as exc:
        result["status"] = STATUS_FAILED if not exc.is_blocking() else STATUS_BLOCKED
        result["blockers"] = [exc.as_blocker()]
        return result
    result["verification"] = verification
    result["verified"] = bool(verification.get("verified"))
    if result["verified"]:
        result["status"] = "VERIFIED"
    else:
        result["status"] = "MISMATCH"
        result["blockers"] = [
            {
                "code": "VERIFICATION_FAILED",
                "message": "destination content does not match the source manifest",
                "details": verification,
            }
        ]
    return result


def destination_statuses(registry_path: Optional[Path] = None) -> Dict[str, Any]:
    """List every configured destination with its local availability probe."""
    registry = load_registry(registry_path)
    rows = []
    for dest in registry["destinations"].values():
        row = dest.public_dict()
        row["probe"] = probe_adapter(dest)
        row["default"] = dest.id == registry["default_destination"]
        rows.append(row)
    return {
        "schema": "contentops.storage-destinations-report/v1",
        "generated_at": _now(),
        "default_destination": registry["default_destination"],
        "destinations": rows,
    }
