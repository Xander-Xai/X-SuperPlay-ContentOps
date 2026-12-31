"""M5 optional local media-use resolution stage (Issue #140 slice).

M5's public stage function remains in ``scripts/m5_production.py`` for
compatibility. Dependencies are passed explicitly so monkeypatching or error
handling on the facade continues to apply without a second catalog or renderer.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Callable, Dict, List

VISUAL_MEDIA_KINDS = {"image", "icon", "logo"}
AUDIO_MEDIA_KINDS = {"bgm", "sfx"}


def media_volume(
    request: Dict[str, Any],
    asset_id: str,
    default: float,
    *,
    blocked_error: type[Exception],
) -> float:
    raw = request.get("volume", default)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise blocked_error(f"{asset_id}: volume must be a number between 0 and 1")
    value = float(raw)
    if not 0.0 < value <= 1.0:
        raise blocked_error(f"{asset_id}: volume must be greater than 0 and at most 1")
    return value


def media_sfx_at(
    request: Dict[str, Any],
    asset_id: str,
    *,
    blocked_error: type[Exception],
) -> float:
    raw = request.get("at")
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise blocked_error(f"{asset_id}: an sfx request needs a numeric 'at' placement in seconds")
    try:
        value = float(raw)
    except (ValueError, OverflowError):
        raise blocked_error(f"{asset_id}: 'at' must be a finite number") from None
    if not math.isfinite(value) or value < 0.0:
        raise blocked_error(f"{asset_id}: 'at' must be finite and cannot be negative")
    return value


def media_sfx_timing(request: Dict[str, Any], asset_id: str, *,
                     blocked_error: type[Exception]) -> Dict[str, Any]:
    """Parse only explicit absolute time or an authored narration cue offset.

    Cue offsets are resolved after the actual narration is measured; guessing
    an absolute time during local asset import would make revised speech drift.
    """
    anchored = "cue_id" in request or "offset_s" in request
    if not anchored:
        return {"at": media_sfx_at(request, asset_id, blocked_error=blocked_error)}
    if "at" in request:
        raise blocked_error(f"{asset_id}: use either absolute 'at' or cue_id and offset_s, not both")
    cue, offset = request.get("cue_id"), request.get("offset_s")
    try:
        valid_offset = type(offset) in (int, float) and math.isfinite(offset) and offset >= 0
    except (ValueError, OverflowError):
        valid_offset = False
    if (not isinstance(cue, str) or not cue.strip() or cue.strip() != cue or not valid_offset):
        raise blocked_error(f"{asset_id}: sfx cue_id needs a finite nonnegative explicit offset_s")
    return {"cue_id": cue, "offset_s": float(offset)}


def resolve_sfx_timing(request: Dict[str, Any], asset_id: str, *,
                       cue_bounds: Dict[str, tuple[float, float]],
                       duration_s: float, blocked_error: type[Exception]) -> Dict[str, Any]:
    """Resolve the semantic cue on the actual speech clock, never a shot guess."""
    timing = media_sfx_timing(request, asset_id, blocked_error=blocked_error)
    total_ms = round(duration_s * 1000)
    if "at" in timing:
        if timing["at"] >= duration_s:
            raise blocked_error(f"{asset_id}: sfx placement is at or beyond the narration timeline")
        at_ms = round(timing["at"] * 1000)
    else:
        cue_id = timing["cue_id"]
        if cue_id not in cue_bounds:
            raise blocked_error(f"{asset_id}: sfx cue_id {cue_id!r} is not in the current narration")
        start, end = cue_bounds[cue_id]
        if timing["offset_s"] >= end - start:
            raise blocked_error(f"{asset_id}: sfx offset_s lies outside its measured narration cue")
        at_ms = round((start + timing["offset_s"]) * 1000)
        if not round(start * 1000) <= at_ms < round(end * 1000):
            raise blocked_error(f"{asset_id}: sfx offset_s lies outside its measured narration cue")
    if not 0 <= at_ms < total_ms:
        raise blocked_error(
            f"{asset_id}: sfx placement {at_ms / 1000:.3f}s is at or beyond the "
            f"{duration_s:.3f}s narration timeline")
    return {**timing, "at": at_ms / 1000}


def stage_media_use(
    project: Path,
    config: Dict[str, Any],
    *,
    adapter: Any = None,
    blocked_error: type[Exception],
    rights_error: type[Exception],
    validate_declared_asset: Callable[[Dict[str, Any], Path], Any],
    validate_request_rights: Callable[[Dict[str, Any], Path], Dict[str, Any]],
    mirror_import_receipt: Callable[[Path, Any], str],
    relative_label: Callable[[Path], str],
    write_json: Callable[[Path, Dict[str, Any]], None],
) -> Dict[str, Any]:
    """Resolve configured local media-use needs automatically before M5 asset validation."""
    disabled = {"state": "DISABLED", "assets": {}, "audio": {"bgm": None, "sfx": []}, "count": 0}
    settings = config.get("media_use")
    if settings is None or settings is False:
        return disabled
    if not isinstance(settings, dict):
        raise blocked_error("media_use must be a mapping")
    if settings.get("enabled") is not True:
        return disabled
    if settings.get("mode", "local-only") != "local-only":
        raise blocked_error("media_use only supports local-only mode; network/paid use is not authorized")
    if any(settings.get(key) for key in ("allow_network", "allow_paid", "allow_cross_project_reuse")):
        raise blocked_error("media_use cannot enable network, paid, or cross-project reuse")
    requests = settings.get("requests")
    if not isinstance(requests, list) or not requests:
        raise blocked_error("media_use enabled requires nonempty requests")

    declared_path = project / "sources" / "assets.json"
    if not declared_path.is_file():
        raise blocked_error("sources/assets.json is required before media_use resolution")
    declared = json.loads(declared_path.read_text(encoding="utf-8"))
    declared_assets = {str(item.get("id")): item for item in declared.get("assets", [])}
    existing = set(declared_assets)
    seen = set()
    todo = []
    results: List[Dict[str, Any]] = []
    for request in requests:
        if not isinstance(request, dict):
            raise blocked_error("media_use request must be a mapping")
        asset_id = str(request.get("id") or "").strip()
        if not asset_id or asset_id in seen:
            raise blocked_error("media_use request ids must be nonempty and unique")
        seen.add(asset_id)
        if asset_id in existing:
            if str(request.get("kind") or "").strip() in AUDIO_MEDIA_KINDS:
                raise blocked_error(
                    f"{asset_id}: audio requests cannot be declared in "
                    f"sources/assets.json; declare them under media_use.requests"
                )
            try:
                validate_declared_asset(declared_assets[asset_id], project)
            except rights_error as exc:
                raise blocked_error(f"{asset_id}: {exc}") from exc
            results.append({"id": asset_id, "state": "REUSED_DECLARED", "provider_call": False})
            continue
        kind = str(request.get("kind") or "").strip()
        intent = str(request.get("intent") or "").strip()
        if kind not in VISUAL_MEDIA_KINDS | AUDIO_MEDIA_KINDS:
            raise blocked_error(
                f"{asset_id}: media_use in M5 accepts image/icon/logo/bgm/sfx only"
            )
        if not intent:
            raise blocked_error(f"{asset_id}: intent is required")
        try:
            rights_info = validate_request_rights(request, project)
        except rights_error as exc:
            raise blocked_error(f"{asset_id}: {exc}") from exc
        if kind == "bgm":
            if any(item[1] == "bgm" for item in todo):
                raise blocked_error("a project can declare at most one bgm request")
            volume = media_volume(request, asset_id, 0.25, blocked_error=blocked_error)
            todo.append((asset_id, kind, intent, rights_info, volume, None))
        elif kind == "sfx":
            volume = media_volume(request, asset_id, 0.9, blocked_error=blocked_error)
            todo.append((asset_id, kind, intent, rights_info, volume,
                         media_sfx_timing(request, asset_id, blocked_error=blocked_error)))
        else:
            todo.append((asset_id, kind, intent, rights_info, None, None))

    if todo and adapter is None:
        try:
            from contentops.media.media_use_adapter import MediaUseAdapter
        except ImportError as exc:
            raise blocked_error(
                "media-use adapter is not installed; PR #64 must be integrated before "
                "an enabled M5 media_use stage can run"
            ) from exc
        adapter = MediaUseAdapter()

    if todo:
        # Clean checkouts have no reviewed media-use runtime lock. That is an
        # expected state, not a crash: record an explicit NOT_RUN receipt (T7)
        # instead of failing the whole M5 stage, and never claim media evidence.
        status_fn = getattr(adapter, "status", None)
        status = None
        if callable(status_fn):
            try:
                status = status_fn()
            except Exception:  # noqa: BLE001 - a status probe must not mask the stage
                status = None
        if status is not None and getattr(status, "available", True) is False:
            runtime_state = getattr(status, "runtime_state", None)
            reasons = [str(item) for item in (getattr(status, "reasons", ()) or ())]
            payload = {
                "schema": "contentops.m5-media-use/v1", "mode": "local-only",
                "state": "NOT_RUN",
                "network": False, "paid": False, "cross_project": False,
                "not_run_reason": f"MEDIA_USE_RUNTIME_NOT_TRUSTED: {runtime_state or 'UNKNOWN'}",
                "runtime_state": runtime_state,
                "reasons": reasons,
                "detail": ("media-use runtime or skill is not trusted on this host "
                           "(missing reviewed lock / skill); nothing was resolved, "
                           "downloaded or imported"),
                "results": [{"id": asset_id, "state": "NOT_RUN",
                             "reason": "MEDIA_USE_RUNTIME_NOT_TRUSTED"}
                            for asset_id, *_ in todo],
            }
            write_json(project / "receipts" / "media-use-stage.json", payload)
            return {"state": "NOT_RUN", "assets": {}, "audio": {"bgm": None, "sfx": []},
                    "count": 0, "reason": payload["not_run_reason"],
                    "receipt": "receipts/media-use-stage.json"}
        try:
            adapter.adopt(project_dir=project)
        except Exception as exc:
            code = getattr(exc, "code", type(exc).__name__)
            raise blocked_error(f"media-use local adopt failed ({code}): {exc}") from exc

    discovered: Dict[str, Dict[str, Any]] = {}
    audio: Dict[str, Any] = {"bgm": None, "sfx": []}
    imported_ids: Dict[str, str] = {}
    for asset_id, kind, intent, rights_info, volume, timing in todo:
        license_name = rights_info["license_id"]
        attribution = rights_info["attribution"]
        try:
            resolved = adapter.resolve(kind, intent, project_dir=project)
            if not resolved.importable:
                raise blocked_error(f"{asset_id}: media-use returned an unimportable asset")
            imported = adapter.import_record(
                resolved.record, project_dir=project, kind=kind,
                license=license_name, attribution=attribution,
            )
            if imported.asset_id in imported_ids:
                raise blocked_error(
                    f"{asset_id}: the same media-use asset was already imported as "
                    f"{imported_ids[imported.asset_id]}; declare one request and "
                    f"reuse its id"
                )
            imported_ids[imported.asset_id] = asset_id
            if not imported.logical_path.startswith("project://"):
                raise blocked_error(f"{asset_id}: media-use returned a non-project asset path")
            relative = imported.logical_path[len("project://"):]
            verification = adapter.verify(
                project_dir=project, relative_path=relative,
                expected_sha256=imported.sha256,
            )
            if not verification.ok:
                raise blocked_error(f"{asset_id}: media-use import receipt/hash verification failed")
            receipt_ref = mirror_import_receipt(project, imported)
        except Exception as exc:
            if isinstance(exc, blocked_error):
                raise
            code = getattr(exc, "code", None)
            if code:
                raise blocked_error(f"{asset_id}: media-use {code}: {exc}") from exc
            raise

        resolved_path = (project / relative).resolve()
        repo_path = relative_label(resolved_path)
        if Path(repo_path).is_absolute():
            raise blocked_error(f"{asset_id}: imported asset lies outside this repository")
        if kind in VISUAL_MEDIA_KINDS:
            discovered[asset_id] = {
                "id": asset_id, "type": "LICENSED_EXTERNAL",
                "repo_path": repo_path, "sha256": imported.sha256,
                "permission": "LICENSED", "evidence_capable": False,
                "license": license_name, "attribution": attribution,
                "rights": rights_info,
                "media_use_asset_id": imported.asset_id,
                "receipt_ref": receipt_ref,
            }
        elif kind == "bgm":
            audio["bgm"] = {
                "id": asset_id, "repo_path": repo_path,
                "sha256": imported.sha256, "volume": volume,
                "license": license_name, "attribution": attribution,
                "rights": rights_info,
                "media_use_asset_id": imported.asset_id,
                "receipt_ref": receipt_ref,
            }
        else:
            audio["sfx"].append({
                "id": asset_id, "repo_path": repo_path,
                "sha256": imported.sha256, "volume": volume, **timing,
                "license": license_name, "attribution": attribution,
                "rights": rights_info,
                "media_use_asset_id": imported.asset_id,
                "receipt_ref": receipt_ref,
            })
        results.append({
            "id": asset_id, "state": "IMPORTED", "kind": kind,
            "source": resolved.source, "sha256": imported.sha256,
            "path": "project://" + relative, "receipt_ref": receipt_ref,
            "license": license_name, "attribution": attribution,
            "rights": rights_info,
            "evidence_capable": False, "provider_call": False,
            **({"volume": volume} if volume is not None else {}),
            **(timing or {}),
        })
    write_json(project / "receipts" / "media-use-stage.json", {
        "schema": "contentops.m5-media-use/v1", "mode": "local-only",
        "network": False, "paid": False, "cross_project": False,
        "results": results,
    })
    return {"state": "OK", "assets": discovered, "audio": audio,
            "count": len(discovered) + len(audio["sfx"]) + (1 if audio["bgm"] else 0)}


def current_project_audio_path(project: Path, root: Path, label: str, relative: str) -> Path:
    """Accept only the exact project-local artifact, never an arbitrary audio file."""
    from contentops.paths import relative_label
    from contentops.workflow.m5_transaction import _safe
    path = _safe(project, relative)
    if (not path.is_file() or not path.resolve().is_relative_to(project.resolve())
            or label not in {"project://" + relative, relative_label(path,root)}):
        raise ValueError("CURRENT_PROJECT_AUDIO_PATH_REQUIRED")
    return path


def current_support_audio(project: Path, root: Path, config: dict, board: dict) -> dict | None:
    """Verify only existing local media-use audio, its actual placement and rights.

    The previously resolved/imported track remains in the same asset contract.
    Recheck at composition and at current review; no provider or network work.
    """
    import hashlib
    import math
    from contentops.workflow.m5_transaction import _safe
    from contentops.media.rights_gate import validate_request_rights
    from contentops.media.storyboard_adapter import _media_sha

    settings = config.get("media_use")
    active = isinstance(settings,dict) and settings.get("enabled") is True
    requests = [row for row in settings.get("requests",[]) if isinstance(row,dict)
                and row.get("kind") in AUDIO_MEDIA_KINDS] if active else []
    if not requests and not board.get("bgm") and not board.get("sfx"):
        return None
    if (not active or settings.get("mode","local-only")!="local-only"
            or any(settings.get(k) for k in ("allow_network","allow_paid","allow_cross_project_reuse"))):
        raise ValueError("CURRENT_SUPPORT_AUDIO_LOCAL_RIGHTS_REQUIRED")
    stage_path = _safe(project,"receipts/media-use-stage.json")
    raw = stage_path.read_bytes()
    stage = json.loads(raw.decode("utf-8"))
    if (stage.get("schema")!="contentops.m5-media-use/v1" or stage.get("mode")!="local-only"
            or any(stage.get(k) is not False for k in ("network","paid","cross_project"))):
        raise ValueError("CURRENT_SUPPORT_AUDIO_LOCAL_RIGHTS_REQUIRED")
    rows=[row for row in stage["results"] if row.get("kind") in AUDIO_MEDIA_KINDS]
    if ([row.get("id") for row in rows]!=[row.get("id") for row in requests]
            or len({row.get("id") for row in rows})!=len(rows)
            or sum(row.get("kind")=="bgm" for row in rows)>1
            or sum(row.get("kind")=="bgm" for row in rows)!=bool(board.get("bgm"))
            or sum(row.get("kind")=="sfx" for row in rows)!=len(board.get("sfx") or [])):
        raise ValueError("CURRENT_SUPPORT_AUDIO_SELECTION_CHANGED")
    if type(board.get("sfx",[])) is not list:
        raise ValueError("CURRENT_SUPPORT_AUDIO_SELECTION_CHANGED")
    results=[]
    sfx_index=0
    for request,row in zip(requests,rows):
        kind=row["kind"]
        rights=validate_request_rights(request,project)
        if (request.get("kind")!=kind or row.get("state")!="IMPORTED"
                or row.get("provider_call") is not False or row.get("evidence_capable") is not False
                or row.get("rights")!=rights or row.get("license")!=rights["license_id"]
                or row.get("attribution")!=rights["attribution"]):
            raise ValueError("CURRENT_SUPPORT_AUDIO_RIGHTS_CHANGED")
        if kind=="bgm":
            label,volume=board.get("bgm"),board.get("bgm_volume")
            at=None
        else:
            placement=board["sfx"][sfx_index];sfx_index+=1
            label,volume,at=placement.get("file"),placement.get("volume"),placement.get("at")
            if (type(at) not in (int,float) or not math.isfinite(at)
                    or at!=row.get("at") or at!=media_sfx_at(request,row["id"],blocked_error=ValueError)):
                raise ValueError("CURRENT_SUPPORT_AUDIO_PLACEMENT_CHANGED")
        if (type(volume) not in (int,float) or volume!=row.get("volume") or
                volume!=media_volume(request,row["id"],.25 if kind=="bgm" else .9,blocked_error=ValueError)):
            raise ValueError("CURRENT_SUPPORT_AUDIO_PLACEMENT_CHANGED")
        if not isinstance(row.get("path"),str) or not row["path"].startswith("project://"):
            raise ValueError("CURRENT_SUPPORT_AUDIO_PATH_REQUIRED")
        relative=row["path"].removeprefix("project://")
        path=current_project_audio_path(project,root,label,relative)
        if _media_sha(path)!=row.get("sha256"):
            raise ValueError("CURRENT_SUPPORT_AUDIO_BYTES_CHANGED")
        mirror=_safe(project,row["receipt_ref"])
        sidecar=_safe(project,relative+".receipt.json")
        import_raw=mirror.read_bytes()
        imported=json.loads(import_raw.decode("utf-8"))
        if (sidecar.read_bytes()!=import_raw or imported.get("schema")!="contentops.media-import/v1"
                or imported.get("output_sha256")!=row.get("sha256")
                or imported.get("project_relative_path")!=relative or imported.get("imported_kind")!=kind
                or imported.get("license")!=row.get("license") or imported.get("attribution")!=row.get("attribution")
                or imported.get("bytes")!=path.stat().st_size or imported.get("provider_call") is not False
                or imported.get("cross_project_reuse") is not False):
            raise ValueError("CURRENT_SUPPORT_AUDIO_IMPORT_CHANGED")
        results.append({"kind":kind,"path":row["path"],"sha256":row["sha256"],"volume":volume,
                        "at":at,"import_receipt_sha256":hashlib.sha256(import_raw).hexdigest(),
                        "rights_review_sha256":rights["review_evidence_sha256"]})
    return {"stage_receipt_sha256":hashlib.sha256(raw).hexdigest(),"tracks":results}
