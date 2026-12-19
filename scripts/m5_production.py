#!/usr/bin/env python3
"""Run the M5 production chain for one project and write a receipt per stage.

The chain is deliberately narrow and refuses rather than improvises:

    sources → claims → script → narration → subtitles → storyboard → compose → QC → visual QC → review

Facts come from `project.yaml` source refs and are verified against quotes in
`script/claims.json`. Narration can use the existing MiniMax M Plan Speech
Provider, receipt-bound audio, or explicitly selected offline SAPI diagnostics.
MiniMax is never replaced by SAPI after a failure. Everything else reuses the
existing MediaManifest-era storyboard contract, pinned Easel composer and QC.

Nothing here approves a video. The run always ends at
`PENDING_FOUNDER_REVIEW` with `production_ready: false`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from process_utils import hidden_run, python_executable  # noqa: E402

from contentops.evidence import ClaimLedger, build_artifacts  # noqa: E402
from contentops.paths import relative_label, resolve_label  # noqa: E402
from contentops.content_kernel.handoff import (  # noqa: E402
    VIDEO,
    HandoffError,
    build_handoff,
    load_bundle_for_handoff,
    write_handoff,
)
from contentops.media.rights_gate import (  # noqa: E402
    RightsError,
    validate_declared_asset,
    validate_request_rights,
)
from contentops.workflow import copy_review  # noqa: E402
from contentops.workflow.m5_stage_runner import RunContext  # noqa: E402

RUN_SCHEMA = "contentops.m5-run/v1"
SCRIPT_SCHEMA = "contentops.m5-script/v1"
SILENCE_SECONDS = 0.28


class M5Blocked(RuntimeError):
    """A stage refused to continue; the run records the reason."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _select_motion_backend(shot: Dict[str, Any], default: Optional[str]) -> Optional[str]:
    """Resolve per-shot MotionBackend without silently changing an explicit request."""
    from contentops.media.animation_backend import CLIP_BACKENDS, HUASHU_BACKENDS, normalize_backend
    selected = shot.get("motion_backend") or shot.get("backend") or default
    if selected is None:
        return None
    selected = normalize_backend(str(selected))
    allowed = set(HUASHU_BACKENDS) | set(CLIP_BACKENDS)
    if selected not in allowed:
        raise M5Blocked(f"unsupported motion backend {selected!r}")
    return selected


def _payload_sha256(value: Dict[str, Any]) -> str:
    """Stable digest for the in-memory script passed between M5 stages."""
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


#: Where a media-use import receipt is mirrored so a clone can read it.
TRACKED_RECEIPT_DIR = Path("receipts") / "media-use"


def _mirror_import_receipt(project: Path, imported: Any) -> str:
    """Copy an adapter import receipt to a repository-tracked path.

    The adapter writes each receipt beside the asset it describes. For audio the
    skill resolves from the pinned runtime, that is ``.media/``, which this
    repository ignores — so the receipt carrying the licence and attribution could
    not be checked from a clone. The mirror keeps the same bytes (the adapter
    redacts them before writing) under ``receipts/media-use/``. The original stays
    where it is, so ``.media/manifest.jsonl`` and the adapter's own lookup are not
    disturbed, and nothing here is a second registry: these are the same receipts
    at a path this repository tracks.
    """
    source = getattr(imported, "receipt_path", None)
    reference = str(getattr(imported, "receipt_ref", "") or "")
    if not source:
        return reference
    source = Path(str(source))
    if not source.is_file():
        return reference
    directory = Path(project) / TRACKED_RECEIPT_DIR
    directory.mkdir(parents=True, exist_ok=True)
    (directory / source.name).write_bytes(source.read_bytes())
    return (TRACKED_RECEIPT_DIR / source.name).as_posix()


def _read_yaml(path: Path) -> Dict[str, Any]:
    """Read the small subset of YAML these projects use, without a dependency."""
    try:
        import yaml  # type: ignore
    except ImportError:
        raise M5Blocked("PyYAML is required to read project.yaml")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _load_digital_presenter_profile(project_config: Dict[str, Any]) -> Dict[str, Any]:
    """Load the enabled account avatar defaults without reading private media."""
    account_slug = str(project_config.get("account_slug") or project_config.get("account_id") or "")
    if not account_slug:
        return {}
    path = ROOT / "config" / "accounts" / f"{account_slug}.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    audio = payload.get("audio") if isinstance(payload, dict) else None
    profile = audio.get("digital_presenter") if isinstance(audio, dict) else None
    return profile if isinstance(profile, dict) and profile.get("enabled") is True else {}


#: Tokens that explicitly disable motion. A human answered ``motion: none``;
#: that decision is authoritative and account DNA must not re-enable it.
MOTION_DISABLED_TOKENS = frozenset({"none", "off", "disabled", "static"})


def _motion_backend_token(motion: Any) -> Optional[str]:
    """The backend token in a ``motion`` block, or the block itself as a string."""
    if isinstance(motion, str):
        return motion.strip().lower() or None
    if isinstance(motion, dict):
        value = str(motion.get("backend") or "").strip().lower()
        return value or None
    return None


def _declared_motion_none(project: Path, motion: Any) -> bool:
    """Whether motion was explicitly disabled in project.yaml or the intent.

    ``motion: none`` is a human decision, not a missing value. It is honoured
    both as ``motion: none`` and as ``motion: {backend: none}``, and the signed
    production intent carries the same authority when project.yaml has not
    materialised the block yet.
    """
    if _motion_backend_token(motion) in MOTION_DISABLED_TOKENS:
        return True
    try:
        intent = json.loads(
            (Path(project) / "receipts" / "production-intent.json")
            .read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return (str((intent or {}).get("motion_backend") or "").strip().lower()
            in MOTION_DISABLED_TOKENS)


def require_bookend_decision(profile: Optional[Dict[str, Any]], *,
                             provider: Optional[str] = None,
                             confirmed: bool = False,
                             confirmation: Optional[Dict[str, Any]] = None) -> None:
    """Fail closed when a declared or requested digital-human bookend is unresolved.

    The account DNA is the authority: if it enables the presenter, a rejected
    or undecided bookend decision is a failed run, not a silently skipped
    opening. A caller that never asked for bookends (no DNA profile and no
    explicit provider) is unaffected.
    """
    declared = isinstance(profile, dict) and bool(profile)
    if not declared and provider != "minimax-h3":
        return
    if confirmed is True:
        return
    decision = str((confirmation or {}).get("decision") or "UNDECIDED")
    raise M5Blocked(
        f"digital-human bookend decision {decision}: the account declares MiniMax H3 "
        "bookends, so the run cannot continue without an explicit CONFIRMED decision")


def _load_narration_profile(project_config: Dict[str, Any]) -> Dict[str, Any]:
    """Read the account's declared voice route and alias for M5 defaults."""
    account_slug = str(project_config.get("account_slug") or project_config.get("account_id") or "")
    if not account_slug:
        return {}
    path = ROOT / "config" / "accounts" / f"{account_slug}.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    audio = payload.get("audio") if isinstance(payload, dict) else None
    voice = audio.get("voice") if isinstance(audio, dict) else None
    return voice if isinstance(voice, dict) else {}


def _resolve_narration_defaults(project_config: Dict[str, Any]) -> Dict[str, Optional[str]]:
    """Translate account DNA provider hints into the normal M5 provider contract."""
    voice = _load_narration_profile(project_config)
    hint = str(voice.get("provider_hint") or "").strip()
    if not hint:
        return {"provider": None, "voice": None, "model": None}
    provider, _, model = hint.partition("/")
    provider = provider.strip().casefold()
    if provider in {"minimax_m_plan", "minimax", "minimax-speech"}:
        return {
            "provider": "minimax",
            "voice": str(voice.get("voice_alias") or "founder_primary_v1"),
            "model": model.strip() or "speech-2.8-hd",
        }
    return {"provider": provider, "voice": None, "model": model.strip() or None}


def _duration(path: Path) -> float:
    proc = hidden_run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        timeout=60,
    )
    try:
        return float((proc.stdout or "").strip())
    except ValueError:
        raise M5Blocked(f"cannot measure duration of {path}")


def _audio_sample_rate(path: Path) -> int:
    proc = hidden_run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=sample_rate", "-of", "default=nw=1:nk=1", str(path)],
        timeout=60,
    )
    try:
        rate = int((proc.stdout or "").strip())
    except ValueError:
        rate = 0
    if rate <= 0:
        raise M5Blocked(f"cannot read audio sample rate of {path}")
    return rate


# --- stages -----------------------------------------------------------------


def stage_bundle(project: Path, config: Dict[str, Any]) -> Dict[str, Any]:
    """Bind this project to a Strategy Content Bundle before any media work.

    Optional: a project without ``content_bundle`` keeps the historical path.
    When configured, an invalid Bundle or source mapping blocks the run rather
    than producing media that cannot be traced back to the Bundle.
    """
    declared = config.get("content_bundle")
    if declared is None:
        return {"state": "NOT_CONFIGURED"}
    if not isinstance(declared, dict):
        raise M5Blocked("content_bundle must be a mapping")
    path = declared.get("path")
    account = declared.get("account")
    source_map = declared.get("source_map")
    if not path or not account or not isinstance(source_map, dict) or not source_map:
        raise M5Blocked("content_bundle requires path, account and source_map")

    bundle_path = Path(str(path))
    if not bundle_path.is_absolute():
        local = (project / bundle_path).resolve()
        bundle_path = local if local.is_file() else (ROOT / bundle_path).resolve()
    try:
        bundle = load_bundle_for_handoff(bundle_path)
        handoff = build_handoff(
            bundle, str(account), VIDEO,
            project_slug=project.name,
            source_map={str(key): str(value) for key, value in source_map.items()},
            bundle_path=bundle_path,
            repo_root=ROOT,
            project_dir=project,
            platform_id=declared.get("platform"),
            registry_root=ROOT,
            host_capability=str(declared.get("host_capability") or "UNVERIFIED"),
        )
        # A handoff blocker means this plan may not proceed to production: an
        # unavailable delivery platform would produce media that cannot be handed
        # off. Fail closed here, before a blocked handoff is written and before
        # any source/media/narration work runs. GRAPHIC_TEXT keeps its separate
        # READY_FOR_MANUAL_PACKAGE contract because this stage only builds VIDEO.
        if handoff["blockers"]:
            raise M5Blocked(
                "bundle handoff blockers: " + ", ".join(handoff["blockers"]))
        written = write_handoff(project, handoff)
    except HandoffError as exc:
        raise M5Blocked(f"{exc.code}: {exc.detail}") from None

    # write_handoff resolves the project dir, and on Windows an 8.3 alias
    # (C:\Users\RUNNER~1\...) expands there while the caller's `project` keeps
    # the short spelling; a raw relative_to raises ValueError. os.path.normpath
    # does not expand such aliases (it is lexical only), so both sides are
    # resolved before comparing — the same policy contentops.media_paths
    # documents for runner temp directories.
    handoff_receipt = written.resolve().relative_to(
        Path(project).resolve()).as_posix()
    return {
        "state": handoff["state"],
        "bundle_id": handoff["bundle_id"],
        "bundle_sha256": handoff["bundle_sha256"],
        "handoff": handoff_receipt,
        "blockers": handoff["blockers"],
    }


# Public compatibility facade: scripts, tests and other callers keep the same API.
# The implementation lives in contentops.workflow.m5_source_stages. Do not let
# this extraction create a second evidence schema or change exception identity.
from contentops.workflow import m5_source_stages  # noqa: E402

SOURCE_REFS_SCHEMA = m5_source_stages.SOURCE_REFS_SCHEMA


def _declared_source_refs(project: Path, config: Dict[str, Any]) -> List[Dict[str, Any]]:
    return m5_source_stages.declared_source_refs(
        project, config, blocked_error=M5Blocked)


def stage_sources(project: Path, config: Dict[str, Any]) -> Dict[str, Any]:
    return m5_source_stages.stage_sources(
        project, config, repo_root=ROOT, source_ref_resolver=_declared_source_refs,
        artifact_builder=build_artifacts, write_json=_write_json)


VISUAL_MEDIA_KINDS = {"image", "icon", "logo"}
AUDIO_MEDIA_KINDS = {"bgm", "sfx"}


def _media_volume(request: Dict[str, Any], asset_id: str, default: float) -> float:
    raw = request.get("volume", default)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise M5Blocked(f"{asset_id}: volume must be a number between 0 and 1")
    value = float(raw)
    if not 0.0 < value <= 1.0:
        raise M5Blocked(f"{asset_id}: volume must be greater than 0 and at most 1")
    return value


def _media_sfx_at(request: Dict[str, Any], asset_id: str) -> float:
    raw = request.get("at")
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise M5Blocked(f"{asset_id}: an sfx request needs a numeric 'at' placement in seconds")
    value = float(raw)
    if value < 0.0:
        raise M5Blocked(f"{asset_id}: 'at' cannot be negative")
    return value


def stage_media_use(project: Path, config: Dict[str, Any], *, adapter: Any = None) -> Dict[str, Any]:
    """Resolve configured local media-use needs automatically before M5 asset validation.

    This is an optional material-source stage, NOT a second catalog or renderer.
    Already-declared M5 assets take precedence. Missing licensed visuals and
    audio beds/effects are resolved by the approved MediaUseAdapter, imported
    with their sidecars, verified, then offered to the existing M5 asset and
    storyboard path. Visual imports stay ``evidence_capable=false``; audio is a
    support track and never enters ``sources/assets.json``.
    """
    disabled = {"state": "DISABLED", "assets": {}, "audio": {"bgm": None, "sfx": []}, "count": 0}
    settings = config.get("media_use")
    if settings is None or settings is False:
        return disabled
    if not isinstance(settings, dict):
        raise M5Blocked("media_use must be a mapping")
    if settings.get("enabled") is not True:
        return disabled
    if settings.get("mode", "local-only") != "local-only":
        raise M5Blocked("media_use only supports local-only mode; network/paid use is not authorized")
    if any(settings.get(key) for key in ("allow_network", "allow_paid", "allow_cross_project_reuse")):
        raise M5Blocked("media_use cannot enable network, paid, or cross-project reuse")
    requests = settings.get("requests")
    if not isinstance(requests, list) or not requests:
        raise M5Blocked("media_use enabled requires nonempty requests")

    declared_path = project / "sources" / "assets.json"
    if not declared_path.is_file():
        raise M5Blocked("sources/assets.json is required before media_use resolution")
    declared = json.loads(declared_path.read_text(encoding="utf-8"))
    declared_assets = {str(item.get("id")): item for item in declared.get("assets", [])}
    existing = set(declared_assets)
    seen = set()
    todo = []
    results: List[Dict[str, Any]] = []
    for request in requests:
        if not isinstance(request, dict):
            raise M5Blocked("media_use request must be a mapping")
        asset_id = str(request.get("id") or "").strip()
        if not asset_id or asset_id in seen:
            raise M5Blocked("media_use request ids must be nonempty and unique")
        seen.add(asset_id)
        if asset_id in existing:
            if str(request.get("kind") or "").strip() in AUDIO_MEDIA_KINDS:
                raise M5Blocked(
                    f"{asset_id}: audio requests cannot be declared in "
                    f"sources/assets.json; declare them under media_use.requests"
                )
            try:
                validate_declared_asset(declared_assets[asset_id], project)
            except RightsError as exc:
                raise M5Blocked(f"{asset_id}: {exc}") from exc
            results.append({"id": asset_id, "state": "REUSED_DECLARED", "provider_call": False})
            continue
        kind = str(request.get("kind") or "").strip()
        intent = str(request.get("intent") or "").strip()
        if kind not in VISUAL_MEDIA_KINDS | AUDIO_MEDIA_KINDS:
            raise M5Blocked(
                f"{asset_id}: media_use in M5 accepts image/icon/logo/bgm/sfx only"
            )
        if not intent:
            raise M5Blocked(f"{asset_id}: intent is required")
        try:
            rights_info = validate_request_rights(request, project)
        except RightsError as exc:
            raise M5Blocked(f"{asset_id}: {exc}") from exc
        license_name = rights_info["license_id"]
        attribution = rights_info["attribution"]
        if kind == "bgm":
            if any(item[1] == "bgm" for item in todo):
                raise M5Blocked("a project can declare at most one bgm request")
            volume = _media_volume(request, asset_id, 0.25)
            todo.append((asset_id, kind, intent, rights_info, volume, None))
        elif kind == "sfx":
            volume = _media_volume(request, asset_id, 0.9)
            todo.append((asset_id, kind, intent, rights_info, volume,
                         _media_sfx_at(request, asset_id)))
        else:
            todo.append((asset_id, kind, intent, rights_info, None, None))

    if todo and adapter is None:
        try:
            from contentops.media.media_use_adapter import MediaUseAdapter
        except ImportError as exc:
            raise M5Blocked(
                "media-use adapter is not installed; PR #64 must be integrated before "
                "an enabled M5 media_use stage can run"
            ) from exc
        adapter = MediaUseAdapter()

    # Index existing project-local files before choosing candidates. The same
    # reviewed adapter does this offline; no manual media-use CLI pre-step needed.
    if todo:
        try:
            adapter.adopt(project_dir=project)
        except Exception as exc:
            code = getattr(exc, "code", type(exc).__name__)
            raise M5Blocked(f"media-use local adopt failed ({code}): {exc}") from exc

    discovered: Dict[str, Dict[str, Any]] = {}
    audio: Dict[str, Any] = {"bgm": None, "sfx": []}
    imported_ids: Dict[str, str] = {}
    for asset_id, kind, intent, rights_info, volume, at in todo:
        license_name = rights_info["license_id"]
        attribution = rights_info["attribution"]
        try:
            resolved = adapter.resolve(kind, intent, project_dir=project)
            if not resolved.importable:
                raise M5Blocked(f"{asset_id}: media-use returned an unimportable asset")
            imported = adapter.import_record(
                resolved.record, project_dir=project, kind=kind,
                license=license_name, attribution=attribution,
            )
            if imported.asset_id in imported_ids:
                raise M5Blocked(
                    f"{asset_id}: the same media-use asset was already imported as "
                    f"{imported_ids[imported.asset_id]}; declare one request and "
                    f"reuse its id"
                )
            imported_ids[imported.asset_id] = asset_id
            if not imported.logical_path.startswith("project://"):
                raise M5Blocked(f"{asset_id}: media-use returned a non-project asset path")
            relative = imported.logical_path[len("project://"):]
            verification = adapter.verify(
                project_dir=project, relative_path=relative,
                expected_sha256=imported.sha256,
            )
            if not verification.ok:
                raise M5Blocked(f"{asset_id}: media-use import receipt/hash verification failed")
            receipt_ref = _mirror_import_receipt(project, imported)
        except Exception as exc:
            if isinstance(exc, M5Blocked):
                raise
            code = getattr(exc, "code", None)
            if code:
                raise M5Blocked(f"{asset_id}: media-use {code}: {exc}") from exc
            raise

        resolved_path = (project / relative).resolve()
        repo_path = relative_label(resolved_path)
        if Path(repo_path).is_absolute():
            # Neither the repository nor the configured output root holds
            # it, so there is no relative name for it -- and an absolute
            # host path must never reach a receipt.
            raise M5Blocked(f"{asset_id}: imported asset lies outside this repository")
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
                "sha256": imported.sha256, "volume": volume, "at": at,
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
            **({"at": at} if at is not None else {}),
        })
    _write_json(project / "receipts" / "media-use-stage.json", {
        "schema": "contentops.m5-media-use/v1", "mode": "local-only",
        "network": False, "paid": False, "cross_project": False,
        "results": results,
    })
    return {"state": "OK", "assets": discovered, "audio": audio,
            "count": len(discovered) + len(audio["sfx"]) + (1 if audio["bgm"] else 0)}

def stage_assets(project: Path, extra_assets: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Backward-compatible M5 asset stage using the existing evidence and rights gates."""
    from contentops.workflow.m5_asset_stage import stage_assets as verify_assets

    return verify_assets(
        project, extra_assets=extra_assets, repo_root=ROOT, blocked_error=M5Blocked,
        file_sha=_sha256, validate_rights=validate_declared_asset,
        rights_error_type=RightsError, write_json=_write_json)


def stage_claims(project: Path, artifacts: Dict[str, Any]) -> Dict[str, Any]:
    return m5_source_stages.stage_claims(
        project, artifacts, repo_root=ROOT, blocked_error=M5Blocked,
        ledger_type=ClaimLedger, write_json=_write_json)


def _source_snapshot_for_refs(refs: List[Dict[str, Any]],
                             source_assets: List[Dict[str, Any]]) -> Optional[str]:
    """Return the source snapshot whose exact source document backs a claim."""
    snapshots = [item for item in source_assets
                 if str(item.get("type") or "").upper() == "CODE_SNAPSHOT"]
    for ref in refs:
        ref_path = str(ref.get("path") or "").replace("\\", "/")
        marker = "/sources/"
        source_suffix = ref_path.split(marker, 1)[1] if marker in ref_path else ""
        if not source_suffix:
            continue
        matching = next((item for item in snapshots
                         if str(item.get("source_document") or "")
                         .replace("\\", "/").endswith(source_suffix)), None)
        if matching and matching.get("id"):
            return str(matching["id"])
    return None


def _ocr_local_asset_for_placement(project: Path, placement_id: str,
                                   source_assets: List[Dict[str, Any]]) -> Optional[str]:
    """Return a registered local screenshot only when OCR matched this beat.

    ``prepare_m5_contracts`` writes both the per-placement asset map and the
    OCR match receipt. Requiring both keeps a stale or hand-edited mapping from
    replacing the source artifact used to verify the claim.
    """
    semantic_path = project / "receipts" / "local-asset-semantic-map.json"
    asset_map_path = project / "script" / "asset-map.json"
    try:
        semantic = json.loads(semantic_path.read_text(encoding="utf-8"))
        asset_map = json.loads(asset_map_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if (semantic.get("state") != "OCR_MATCHED"
            or asset_map.get("schema") != "contentops.asset-map/v1"):
        return None
    mapped_id = str((asset_map.get("mapping") or {}).get(placement_id) or "")
    matched = any(str(row.get("placement_id") or "") == placement_id
                  and str(row.get("asset_id") or "") == mapped_id
                  for row in semantic.get("matches") or [] if isinstance(row, dict))
    if not mapped_id or not matched:
        return None
    asset = next((row for row in source_assets
                  if isinstance(row, dict) and str(row.get("id") or "") == mapped_id), None)
    if (not asset or asset.get("permission") != "USER_PROVIDED_LOCAL"
            or str(asset.get("type") or "").upper() != "USER_PROVIDED_IMAGE"):
        return None
    return mapped_id


def _forced_render_paths(project: Path, backend: str, asset: str) -> list[Path]:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", asset):
        raise M5Blocked("forced re-render needs a filename-safe asset identifier")
    group, prefix, manifest = {
        "remotion": ("remotion", "animation", "remotion"),
        "huashu-art-motion": ("huashu", "huashu", "huashu"),
        "huashu-motion": ("huashu-motion", "huashu-motion", None),
    }[backend]
    video = project / "assets" / "generated" / group / f"{asset}.mp4"
    paths = [video, video.with_suffix(".mp4.receipt.json"),
             project / "receipts" / f"{prefix}-{asset}.json",
             project / "sources/assets.json", project / "script/assets.json"]
    if manifest:
        paths.append(project / "work/m45" / f"{manifest}-media-manifest.json")
    return paths


def _forced_render_digest(project: Path, result: Dict[str, Any],
                          placement: str, asset: str) -> str:
    """Tie a completed forced render to its own canonical clip bytes."""
    ref = result.get("receipt")
    base = project.resolve()
    if not isinstance(ref, str) or not ref.startswith("project://receipts/"):
        raise M5Blocked(f"{placement}: forced render has no current clip receipt")
    receipt_path = (base / ref.removeprefix("project://")).resolve()
    if receipt_path.parent != base / "receipts":
        raise M5Blocked(f"{placement}: forced render receipt is outside project receipts")
    receipt = _read_json_or_none(receipt_path) or {}
    output = receipt.get("output_path") or (receipt.get("output") or {}).get("path")
    digest = receipt.get("sha256") or receipt.get("output_sha256")
    if (not isinstance(output, str) or not output.startswith("project://assets/generated/")
            or receipt.get("placement_id") != placement or receipt.get("asset_id") != asset):
        raise M5Blocked(f"{placement}: forced render receipt does not identify this shot")
    file = (base / output.removeprefix("project://")).resolve()
    if (not file.is_relative_to(base / "assets" / "generated")
            or not file.is_file() or not digest or _sha256(file) != digest):
        raise M5Blocked(f"{placement}: forced render clip bytes do not match the receipt")
    return digest


def stage_motion(project: Path, config: Dict[str, Any], script: Dict[str, Any], *,
                 require_copy_review: bool,
                 narration: Optional[Dict[str, Any]] = None,
                 rerender_shots: Optional[tuple[str, ...]] = None) -> Dict[str, Any]:
    """Render account-profile or explicitly planned local Huashua clips.

    An M5 video account with a Huashua profile receives an automatic plan when
    no hand-authored plan is present. Unsupported content or missing source
    anchors stop before execution. The managed adapter remains the only render
    path; this local, non-paid action does not use a project execution grant.
    """
    declared_motion = config.get("motion")
    motion = declared_motion if isinstance(declared_motion, dict) else {}
    if _declared_motion_none(project, declared_motion):
        # An explicit motion:none is the human decision. Account DNA must not
        # quietly re-enable a backend the operator turned off.
        if rerender_shots:
            raise M5Blocked(
                "cannot re-render a motion placement: motion is explicitly disabled")
        _write_json(project / "receipts" / "motion-stage.json", {
            "schema": "contentops.m5-motion-stage/v1",
            "backend": None,
            "state": "NOT_CONFIGURED",
            "reason": "motion:none is an explicit human decision",
            "script_sha256": _payload_sha256(script),
            "shots": [],
            "production_ready": False,
        })
        return {"state": "NOT_CONFIGURED", "shots": 0}
    account_id = str(config.get("account_slug") or config.get("account_id") or "")
    dna_path = ROOT / "config" / "accounts" / f"{account_id}.json" if account_id else None
    account_dna = None
    if dna_path and dna_path.is_file():
        try:
            account_dna = json.loads(dna_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise M5Blocked(f"account DNA is invalid: {account_id}") from None
    if not motion.get("backend") and account_dna:
        visual = account_dna.get("visual") or {}
        profile = visual.get("motion", {}).get("motion_profile") or visual.get("motion_profile")
        if ((account_dna.get("pipeline") or "M5") == "M5"
                and isinstance(profile, dict)
                and profile.get("backend") in {"huashu-art-motion", "huashu-motion"}):
            motion = {**motion, "backend": profile["backend"], "auto_profile": True}
    from contentops.media.animation_backend import CLIP_BACKENDS, HUASHU_BACKENDS, normalize_backend
    default_backend = motion.get("backend")
    normalized_default = normalize_backend(str(default_backend)) if default_backend else None
    if default_backend and normalized_default not in set(HUASHU_BACKENDS) | set(CLIP_BACKENDS):
        raise M5Blocked(f"unsupported motion backend {default_backend!r}")
    default_backend = normalized_default
    if not default_backend:
        default_backend = None
    if default_backend is None:
        if rerender_shots:
            raise M5Blocked("cannot re-render a motion placement: no Huashu backend is configured")
        _write_json(project / "receipts" / "motion-stage.json", {
            "schema": "contentops.m5-motion-stage/v1",
            "backend": None,
            "state": "NOT_CONFIGURED",
            "script_sha256": _payload_sha256(script),
            "shots": [],
            "production_ready": False,
        })
        return {"state": "NOT_CONFIGURED", "shots": 0}
    plan_arg = str(motion.get("shot_plan") or "").strip()
    if not plan_arg and default_backend in CLIP_BACKENDS:
        raise M5Blocked(
            "a clip backend needs an explicit motion.shot_plan; "
            "the Huashu auto-plan is not a substitute"
        )
    if not plan_arg:
        if not account_id or not account_dna or not narration:
            raise M5Blocked("automatic Huashua motion needs account DNA and measured narration")
        from contentops.media.motion_planner import MotionPlanError, build_auto_plan
        try:
            claim_doc = json.loads((project / "script" / "claims.json")
                                   .read_text(encoding="utf-8"))
            refs_doc = json.loads((project / "sources" / "source-refs.json")
                                  .read_text(encoding="utf-8"))
            source_doc = json.loads((project / "sources" / "assets.json")
                                    .read_text(encoding="utf-8"))
            claims_by_id = {str(row.get("id")): row
                            for row in (claim_doc.get("claims") or [])}
            refs_by_id = {str(row.get("id")): row
                          for row in (refs_doc.get("refs") or [])}
            source_assets = source_doc.get("assets") or []
            semantic_lines = script.get("lines") or []
            lines_by_segment = {str(row.get("id") or ""): dict(row)
                                for row in semantic_lines}
            visual_plan = script.get("visual_shots")
            if visual_plan is None:
                planning_rows = [
                    {"shot_id": str(row.get("id") or ""),
                     "segment_id": str(row.get("id") or ""),
                     "asset_id": row.get("asset_id"),
                     "visual_role": row.get("visual_role"),
                     "evidence_ref": row.get("evidence_ref")}
                    for row in semantic_lines
                ]
            else:
                planning_rows = list(visual_plan)
            enriched_visuals = []
            for visual_row in planning_rows:
                segment_id = str(visual_row.get("segment_id") or "")
                original = lines_by_segment.get(segment_id)
                if original is None:
                    raise M5Blocked(
                        f"visual shot references unknown narration segment {segment_id!r}")
                placement = str(visual_row.get("shot_id") or visual_row.get("placement_id") or "")
                line = {**original, **visual_row, "id": placement,
                        "asset_id": visual_row.get("asset_id") or original.get("asset_id"),
                        "segment_id": segment_id}
                claim = claims_by_id.get(str(line.get("claim"))) or {}
                artifacts = [refs_by_id.get(str(ref), {})
                             for ref in (claim.get("artifacts") or [])]
                line["source_refs"] = [str(item.get("url") or item.get("path") or "")
                                       for item in artifacts
                                       if item.get("url") or item.get("path")]
                # Legacy script lines often all point to anchor-01, which
                # repeats the wrong file for engine/retriever claims.
                ocr_asset_id = _ocr_local_asset_for_placement(
                    project, placement, source_assets)
                snapshot_id = (None if ocr_asset_id else
                               _source_snapshot_for_refs(artifacts, source_assets))
                requested_asset_id = str(visual_row.get("asset_id") or "")
                requested_asset = next((item for item in source_assets
                                        if str(item.get("id") or "") == requested_asset_id), None)
                requested_matches_claim = bool(
                    requested_asset
                    and str(requested_asset.get("type") or "").upper() == "CODE_SNAPSHOT"
                    and requested_asset.get("evidence_capable") is False
                    and any(str(requested_asset.get("source_document_sha256") or "").lower()
                            == str(artifact.get("sha256") or "").lower()
                            for artifact in artifacts)
                )
                if requested_matches_claim:
                    line["asset_id"] = requested_asset_id
                elif ocr_asset_id:
                    line["asset_id"] = ocr_asset_id
                elif snapshot_id:
                    line["asset_id"] = snapshot_id
                enriched_visuals.append({
                    **visual_row,
                    "shot_id": placement,
                    "segment_id": segment_id,
                    "asset_id": line["asset_id"],
                    "source_refs": line["source_refs"],
                })
            # Keep narration semantic: the planner itself splits each measured
            # segment span across its visual placements using duration_weight.
            plan_script = {**script, "lines": semantic_lines,
                           "visual_shots": enriched_visuals}
            generated = build_auto_plan(
                project=project, account_id=account_id, account_dna=account_dna,
                script=plan_script, narration=narration,
                source_assets={str(item.get("id")): item for item in source_assets},
            )
            if default_backend == "huashu-motion":
                from huashu_motion_backend import BackendError, author_auto_film
                lines_by_id = {}
                semantic_by_id = {str(row.get("id") or ""): row
                                  for row in plan_script.get("lines") or []}
                for visual_row in plan_script.get("visual_shots") or []:
                    placement = str(visual_row.get("shot_id") or "")
                    segment_id = str(visual_row.get("segment_id") or "")
                    semantic = semantic_by_id.get(segment_id)
                    if placement and semantic:
                        lines_by_id[placement] = {
                            **semantic, **visual_row, "id": placement,
                            "segment_id": segment_id,
                        }
                narration_lines = narration.get("lines") or []
                timings_by_id = {str(row.get("line_id")): row
                                 for row in narration_lines if row.get("line_id")}
                slots_by_placement = {}
                total_audio_duration = float(narration.get("duration_s") or 0.0)
                for index, timing_row in enumerate(narration_lines):
                    placement_key = str(timing_row.get("line_id") or
                                        (plan_script.get("lines") or [{}])[index].get("id", ""))
                    start_s = float(timing_row.get("start") or 0.0)
                    if index + 1 < len(narration_lines):
                        end_s = float(narration_lines[index + 1].get("start") or 0.0)
                    else:
                        end_s = total_audio_duration or start_s + float(timing_row.get("duration") or 0.0)
                    if placement_key:
                        slots_by_placement[placement_key] = max(
                            float(timing_row.get("duration") or 0.0), end_s - start_s)
                timings_by_placement = {
                    str(line_row.get("id")): narration_lines[index]
                    for index, line_row in enumerate(plan_script.get("lines") or [])
                    if index < len(narration_lines)
                }
                auto_plan = dict(generated["plan"])
                auto_plan["backend"] = "huashu-motion"
                for shot in auto_plan.get("shots") or []:
                    placement = str(shot.get("placement_id") or "")
                    line = lines_by_id.get(placement)
                    timing = timings_by_id.get(placement) or timings_by_placement.get(placement) or {}
                    if not line or not (timing.get("duration") or shot.get("duration_s")):
                        raise M5Blocked(
                            f"{placement}: Huashu Motion needs a measured narration duration"
                        )
                    shot["asset_id"] = f"huashu-motion-{placement}"
                    shot["backend"] = "huashu-motion"
                    render_duration = float(shot.get("duration_s")
                                            or slots_by_placement.get(placement)
                                            or timing["duration"])
                    shot["duration_s"] = render_duration
                    shot["spec"] = author_auto_film(
                        project, shot, line, account_dna, render_duration
                    )
                auto_path = project / "motion" / "auto" / (
                    f"huashu-motion-shot-plan-{generated['input_sha256'][:12]}.json"
                )
                auto_path.write_text(
                    json.dumps(auto_plan, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                generated = {**generated, "path": auto_path, "plan": auto_plan}
        except (OSError, ValueError, RuntimeError, MotionPlanError) as exc:
            raise M5Blocked(f"automatic Huashua shot plan: {exc}") from None
        plan_arg = generated["path"].relative_to(project).as_posix()
        motion = {**motion, "shot_plan": plan_arg,
                  "plan_sha256": generated["input_sha256"], "auto_profile": True}
    plan_path = (project / plan_arg).resolve()
    try:
        plan_path.relative_to(project.resolve())
    except ValueError:
        raise M5Blocked("motion.shot_plan must stay inside the project") from None
    if not plan_path.is_file():
        raise M5Blocked(f"motion shot plan is missing: {plan_arg}")
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise M5Blocked(f"motion shot plan is invalid: {exc}") from None
    shots = plan.get("shots") if isinstance(plan, dict) else None
    if not isinstance(shots, list) or not shots:
        raise M5Blocked("motion shot plan must contain a non-empty shots list")
    script_assets = project / "script" / "assets.json"
    if not script_assets.exists():
        # This is an adapter-maintained output map, not an approval record.
        # M5 owns its empty initialization so callers need not hand-author it.
        _write_json(script_assets, {"schema": "contentops.m5-script-assets/v1",
                                    "assets": {}})
    else:
        try:
            mapped = json.loads(script_assets.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise M5Blocked(f"script asset map is invalid: {exc}") from None
        if not isinstance(mapped, dict) or not isinstance(mapped.get("assets"), dict):
            raise M5Blocked("script/assets.json must contain an assets object")
    semantic_lines = script.get("lines") or []
    lines_by_segment = {str(row.get("id") or ""): dict(row) for row in semantic_lines}
    visual_plan = script.get("visual_shots")
    if visual_plan is None:
        line_by_id = {str(row.get("id")): row for row in semantic_lines}
    else:
        line_by_id = {}
        for visual_row in visual_plan:
            segment_id = str(visual_row.get("segment_id") or "")
            original = lines_by_segment.get(segment_id)
            placement_id = str(visual_row.get("shot_id") or visual_row.get("placement_id") or "")
            if not original or not placement_id:
                raise M5Blocked("motion visual shot must map to a segment and shot_id")
            if placement_id in line_by_id:
                raise M5Blocked(f"duplicate motion placement: {placement_id}")
            line_by_id[placement_id] = {
                **original, **visual_row, "id": placement_id,
                "segment_id": segment_id,
                "asset_id": visual_row.get("asset_id") or original.get("asset_id"),
            }
    if len(shots) != len(line_by_id):
        raise M5Blocked("motion shot count must match the planned visual placements")
    rerender_set = {str(value).strip() for value in (rerender_shots or ()) if str(value).strip()}
    planned_placements = {
        str(row.get("placement_id") or row.get("id") or "")
        for row in shots if isinstance(row, dict)
    }
    unknown_rerenders = sorted(rerender_set - planned_placements)
    if unknown_rerenders:
        raise M5Blocked("unknown motion placement requested for re-render: "
                        + ", ".join(unknown_rerenders))
    if rerender_set:
        selected = [row for row in shots if isinstance(row, dict)]
        assets = [str(row.get("asset_id") or row.get("placement_id") or row.get("id") or "") for row in selected]
        for row, asset in zip(selected, assets):
            placement = str(row.get("placement_id") or row.get("id") or "")
            if placement not in rerender_set:
                continue
            backend = _select_motion_backend(row, default_backend)
            if backend not in {"remotion", "huashu-motion", "huashu-art-motion"}:
                raise M5Blocked(f"{placement}: forced render unsupported by {backend}")
            if assets.count(asset) != 1:
                raise M5Blocked(f"{placement}: forced render needs an asset_id unique to this placement")
    seen_placements = set()
    adapter = ROOT / "scripts" / "huashu_motion_adapter.py"
    motion_adapter = ROOT / "scripts" / "huashu_motion_backend.py"
    results = []
    mode = "REVIEW" if require_copy_review else "AUTO"
    narration_timings = {
        str(row.get("line_id")): row
        for row in (narration or {}).get("lines", [])
        if row.get("line_id") is not None
    }
    ordered_narration = (narration or {}).get("lines", [])
    narration_slots = {}
    total_audio_duration = float((narration or {}).get("duration_s") or 0.0)
    for index, timing_row in enumerate(ordered_narration):
        placement = str(timing_row.get("line_id") or "")
        start_s = float(timing_row.get("start") or 0.0)
        if index + 1 < len(ordered_narration):
            end_s = float(ordered_narration[index + 1].get("start") or 0.0)
        else:
            end_s = total_audio_duration or start_s + float(timing_row.get("duration") or 0.0)
        if placement:
            narration_slots[placement] = max(float(timing_row.get("duration") or 0.0),
                                             end_s - start_s)
    for shot in shots:
        if not isinstance(shot, dict):
            raise M5Blocked("motion shot entries must be objects")
        placement_id = str(shot.get("placement_id") or shot.get("id") or "")
        asset_id = str(shot.get("asset_id") or placement_id)
        spec = str(shot.get("spec") or "").strip()
        if not placement_id or placement_id not in line_by_id:
            raise M5Blocked(f"motion placement does not map to an M5 line: {placement_id!r}")
        if placement_id in seen_placements:
            raise M5Blocked(f"duplicate motion placement: {placement_id}")
        seen_placements.add(placement_id)
        line = line_by_id[placement_id]
        shot_backend = _select_motion_backend(shot, default_backend)
        source_asset_id = str(shot.get("source_asset_id") or line.get("asset_id") or "")
        if not source_asset_id or (line.get("motion_asset_id")
                                   and line.get("motion_asset_id") != asset_id):
            raise M5Blocked(f"{placement_id}: motion asset_id must map to its visual shot")
        if not spec:
            raise M5Blocked(f"{placement_id}: motion shot plan has no spec path")
        if shot_backend in CLIP_BACKENDS:
            command = [python_executable(), str(ROOT / "scripts" / "animation_render.py"),
                       str(project), "--render", "--backend", shot_backend,
                       "--spec", spec, "--placement-id", placement_id,
                       "--asset-id", asset_id, "--account", account_id, "--json"]
            if placement_id in rerender_set:
                command.append("--force-render")
            if str(shot.get("purpose") or "") == "test":
                command.extend(["--purpose", "test"])
        elif shot_backend == "huashu-motion":
            command = [python_executable(), str(motion_adapter), str(project),
                       "--film", spec, "--placement-id", placement_id,
                       "--asset-id", asset_id, "--account-id", account_id]
            timing = narration_timings.get(placement_id) or {}
            expected_duration = (narration_slots.get(placement_id)
                                 or timing.get("duration") or shot.get("duration_s"))
            if expected_duration:
                command.extend(["--expected-duration", str(expected_duration)])
            if placement_id in rerender_set:
                command.append("--force-render")
        else:
            command = [python_executable(), str(adapter), str(project), "--render",
                       "--mode", mode, "--spec", spec, "--placement-id", placement_id,
                       "--asset-id", asset_id, "--json"]
            if placement_id in rerender_set:
                command.append("--force-render")
        from contextlib import nullcontext
        from contentops.media.generated_clip import restore_clip_files_on_error

        preservation = (restore_clip_files_on_error(project, _forced_render_paths(project, shot_backend, asset_id))
                        if placement_id in rerender_set else nullcontext())
        with preservation:
            proc = hidden_run(command, timeout=3600, cwd=str(ROOT),
                              env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"))
            try:
                result = json.loads(proc.stdout or "{}")
            except ValueError:
                result = {}
            execution = result.get("execution") or {}
            if proc.returncode != 0 or execution.get("state") not in ("EXECUTED", "REUSED"):
                detail = (execution.get("error") or
                          (result.get("decision") or {}).get("detail") or
                          (proc.stderr or proc.stdout or "adapter returned no execution receipt"))
                raise M5Blocked(f"{shot_backend} blocked for {placement_id}: {str(detail)[-700:]}")
            forced_digest = None
            if placement_id in rerender_set:
                if execution.get("state") != "EXECUTED" or execution.get("reused") is not False:
                    raise M5Blocked(f"{placement_id}: forced render did not execute; cached output cannot complete it")
                forced_digest = _forced_render_digest(project, result, placement_id, asset_id)
        results.append({"placement_id": placement_id, "asset_id": asset_id,
                        "source_asset_id": shot.get("source_asset_id", line.get("asset_id")),
                        "segment_id": shot.get("segment_id", line.get("segment_id") or placement_id),
                        "visual_role": shot.get("visual_role", line.get("visual_role") or "explain"),
                        "evidence_ref": shot.get("evidence_ref", line.get("evidence_ref")),
                        "content_point": shot.get("content_point", line.get("narration")),
                        "backend": shot_backend,
                        "motion_syntax": shot.get("motion_syntax", "explicit-shot-plan"),
                        "execution_state": execution.get("state"),
                        **({"forced_render_state": "RENDERED", "output_sha256": forced_digest}
                           if forced_digest else {}),
                        "reused_render": execution.get("reused") is True,
                        "duration_s": shot.get("duration_s"),
                        "source_refs": shot.get("source_refs", []),
                        "visual_match": shot.get("visual_match", "PENDING_FRAME_REVIEW"),
                        "execution_receipt": result.get("receipt"),
                        "adapter_receipt": execution.get("adapter_receipt")})
    backends = sorted({str(row.get("backend")) for row in results})
    payload = {"schema": "contentops.m5-motion-stage/v1",
               "backend": backends[0] if len(backends) == 1 else "hybrid",
               "mode": mode, "state": "OK",
               "script_sha256": _payload_sha256(script), "shots": results,
               "forced_rerender_placements": sorted(rerender_set),
               "production_ready": False}
    _write_json(project / "receipts" / "motion-stage.json", payload)
    return {"state": "OK", "backend": payload["backend"], "shots": len(results)}


def _load_script(project: Path) -> Dict[str, Any]:
    path = project / "script" / "script.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema") != SCRIPT_SCHEMA:
        raise M5Blocked(f"script schema is not {SCRIPT_SCHEMA}")
    return payload


def stage_script(project: Path, ledger: ClaimLedger, assets: Dict[str, Any]) -> Dict[str, Any]:
    """Compatibility facade for the extracted M5 script stage."""
    from contentops.workflow import m5_script_stage

    return m5_script_stage.stage_script(
        project, ledger, assets, repo_root=ROOT, load_script=_load_script,
        blocked_error=M5Blocked, read_json_or_none=_read_json_or_none,
        write_json=_write_json,
    )


def _synthesize_windows(lines: List[Dict[str, Any]], out_dir: Path) -> List[Path]:
    """Synthesize one WAV per line with the local SAPI voice. No network."""
    if os.name != "nt":
        raise M5Blocked(
            "offline narration requires the Windows SAPI voice; no network TTS is authorized"
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = out_dir / "lines.json"
    _write_json(manifest, [{"id": line["id"], "text": line["narration"]} for line in lines])
    ps = out_dir / "synthesize.ps1"
    ps.write_text(
        "\n".join([
            "param([string]$Manifest, [string]$OutDir)",
            "Add-Type -AssemblyName System.Speech",
            "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer",
            "$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(24000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)",
            "$items = Get-Content -Raw -Encoding UTF8 $Manifest | ConvertFrom-Json",
            "foreach ($item in $items) {",
            "  $path = Join-Path $OutDir ($item.id + '.wav')",
            "  $synth.SetOutputToWaveFile($path, $fmt)",
            "  $synth.Speak($item.text)",
            "}",
            "$synth.Dispose()",
        ]) + "\n",
        encoding="utf-8",
    )
    proc = hidden_run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps),
         "-Manifest", str(manifest), "-OutDir", str(out_dir)],
        timeout=600,
    )
    if proc.returncode != 0:
        raise M5Blocked(f"SAPI synthesis failed: {(proc.stderr or proc.stdout)[-400:]}")
    wavs = [out_dir / f"{line['id']}.wav" for line in lines]
    missing = [p.name for p in wavs if not p.is_file()]
    if missing:
        raise M5Blocked(f"SAPI produced no audio for {missing}")
    return wavs


def _concat_with_pauses(wavs: List[Path], out_path: Path, work: Path) -> List[Dict[str, float]]:
    """Join the lines with short pauses and return each line's start/duration."""
    if not wavs:
        raise M5Blocked("narration produced no line audio")
    sample_rate = _audio_sample_rate(wavs[0])
    silence = work / "silence.wav"
    if not silence.is_file():
        proc = hidden_run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i",
             f"anullsrc=r={sample_rate}:cl=mono", "-t", str(SILENCE_SECONDS),
             "-c:a", "pcm_s16le", str(silence)],
            timeout=120,
        )
        if proc.returncode != 0:
            raise M5Blocked("cannot generate silence")
    listing = work / "concat.txt"
    timings: List[Dict[str, float]] = []
    cursor = 0.0
    parts: List[str] = []
    for index, wav in enumerate(wavs):
        if index:
            parts.append(f"file '{silence.as_posix()}'")
            cursor += SILENCE_SECONDS
        parts.append(f"file '{wav.as_posix()}'")
        seconds = _duration(wav)
        timings.append({"start": round(cursor, 3), "duration": round(seconds, 3)})
        cursor += seconds
    listing.write_text("\n".join(parts) + "\n", encoding="utf-8")
    proc = hidden_run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
         "-c:a", "pcm_s16le", str(out_path)],
        timeout=300,
    )
    if proc.returncode != 0 or not out_path.is_file():
        raise M5Blocked(f"concat failed: {(proc.stderr or '')[-400:]}")
    return timings


def _text_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _pronunciation_plan_sha(script: Dict[str, Any]) -> str | None:
    """Bind opt-in instructions to unambiguous spans of the spoken cue."""
    rows = []
    for line in script["lines"]:
        if "pronunciation" not in line:
            continue
        rules = line["pronunciation"]
        if not isinstance(rules, list) or not rules:
            raise M5Blocked("PRONUNCIATION_PLAN_INVALID")
        spans = []
        for rule in rules:
            if not isinstance(rule, dict) or set(rule) != {"anchor", "reading"}:
                raise M5Blocked("PRONUNCIATION_PLAN_INVALID")
            anchor, reading = rule["anchor"], rule["reading"]
            if (not isinstance(anchor, str) or not anchor.strip()
                    or not isinstance(reading, str) or not reading.strip()):
                raise M5Blocked("PRONUNCIATION_ANCHOR_NOT_UNIQUE")
            start = line["narration"].find(anchor)
            if start < 0 or start != line["narration"].rfind(anchor):
                raise M5Blocked("PRONUNCIATION_ANCHOR_NOT_UNIQUE")
            end = start + len(anchor)
            if any(start < b and end > a for a, b in spans):
                raise M5Blocked("PRONUNCIATION_ANCHORS_OVERLAP")
            spans.append((start, end))
        rows.append([line.get("id"), line["narration"], rules])
    return _text_sha(json.dumps(rows, sort_keys=True, ensure_ascii=False)) if rows else None


def _pronunciation_review_material(script, audio, lines):
    plan_sha = _pronunciation_plan_sha(script)
    if plan_sha is None:
        return None
    if not audio or not Path(audio).is_file() or not isinstance(lines, list):
        raise M5Blocked("PRONUNCIATION_NEEDS_HUMAN: supply local audio and per-cue timings")
    from contentops.workflow.m5_storyboard_stage import validate_storyboard_inputs
    validate_storyboard_inputs(script, {"lines": lines, "duration_s": round(_duration(Path(audio)), 3)},
                               blocked_error=M5Blocked)
    return {"plan_sha256": plan_sha, "audio_sha256": _sha256(Path(audio)),
            "text_sha256": _text_sha("\n".join(line["narration"] for line in script["lines"])),
            "timings_sha256": _text_sha(json.dumps(lines, sort_keys=True, ensure_ascii=False))}


def _require_pronunciation_review(script, provider, audio, receipt):
    plan_sha = _pronunciation_plan_sha(script)
    if plan_sha is None:
        return None
    if provider != "existing":
        raise M5Blocked("PRONUNCIATION_NEEDS_HUMAN: use reviewed local audio; "
                        "this provider has no verified cue-level override")
    previous = _read_json_or_none(Path(receipt)) if receipt else None
    previous = previous if isinstance(previous, dict) else {}
    listened = previous.get("pronunciation_review")
    material = _pronunciation_review_material(script, audio, previous.get("lines"))
    if (not isinstance(listened, dict)
            or listened.get("method") != "HUMAN_LISTENING"
            or not isinstance(listened.get("reviewer"), str)
            or not listened["reviewer"].strip()
            or listened.get("decision") != "ACCEPTED"
            or str(previous.get("sha256") or "").lower() != material["audio_sha256"]
            or previous.get("text_sha256") != material["text_sha256"]
            or any(listened.get(key) != value for key, value in material.items())):
        raise M5Blocked("PRONUNCIATION_NEEDS_HUMAN: verify the current cue, requested "
                        "reading and exact audio; ASR is not a review")
    return {**material, **{key: listened[key] for key in ("method", "reviewer", "decision")}}



def stage_narration(project: Path, script: Dict[str, Any], *, provider: str = "sapi",
                    narration_audio: Optional[Path] = None,
                    narration_receipt: Optional[Path] = None,
                    narration_voice: Optional[str] = None,
                    narration_model: Optional[str] = None,
                    temporary_voice: bool = False,
                    cost_budget_cny: float = 0.0) -> Dict[str, Any]:
    """Produce the voice track from an explicitly chosen source.

    ``sapi``     the offline Windows voice — a compatibility and diagnostic path;
    ``existing`` an audio file plus the receipt that binds it to this script;
    ``minimax`` uses the existing M Plan Speech Provider once per line. The
    ordinary system voice path is accepted only when explicitly marked as a
    temporary audition; it is never labelled as a clone or final voice.
    Anything else is BLOCKED, never silently replaced with SAPI.
    """
    if provider not in ("sapi", "existing", "minimax"):
        raise M5Blocked(
            f"narration provider {provider!r} is not reachable in this build; "
            f"refusing to fall back to the offline SAPI voice")

    from contentops.workflow.m5_storyboard_stage import validate_script_visual_order
    validate_script_visual_order(script, blocked_error=M5Blocked)
    text = "\n".join(line["narration"] for line in script["lines"])
    text_sha = _text_sha(text)
    listened = _require_pronunciation_review(script, provider, narration_audio, narration_receipt)
    target = project / "assets" / "voice" / "narration.wav"
    target.parent.mkdir(parents=True, exist_ok=True)

    if provider == "minimax":
        from decimal import Decimal, InvalidOperation
        from datetime import datetime, timezone
        from contentops.media.contract import SpeechRequest
        from contentops.media.credentials import resolve_credential
        from contentops.media.minimax_speech import (
            MiniMaxMPlanProvider, receipt_to_dict, resolve_cli,
        )
        from synthesize_narration import build_guard

        if not isinstance(script.get("lines"), list) or not script["lines"]:
            raise M5Blocked("MiniMax narration needs at least one script line")
        try:
            budget = Decimal(str(cost_budget_cny))
        except (InvalidOperation, ValueError):
            raise M5Blocked("cost budget must be a non-negative CNY amount") from None
        if budget < 0:
            raise M5Blocked("cost budget must be a non-negative CNY amount")
        voice = (narration_voice or "").strip()
        if not voice:
            raise M5Blocked(
                "MiniMax requires an explicit --narration-voice; choose the verified "
                "clone ID or opt into a named temporary system voice"
            )
        if voice == "founder_primary_v1" and temporary_voice:
            raise M5Blocked("founder_primary_v1 cannot be labelled as a temporary system voice")
        if not temporary_voice and voice != "founder_primary_v1":
            raise M5Blocked(
                "a non-clone MiniMax voice requires --temporary-narration-voice; "
                "ordinary voices are auditions, not production clones"
            )
        resolved = resolve_credential()
        guard = build_guard(resolved)
        clone_inventory = None
        if voice == "founder_primary_v1":
            from contentops.media.minimax_voice_clone import MiniMaxVoiceCloneProvider
            from synthesize_narration import resolve_base_url
            try:
                clone_provider = MiniMaxVoiceCloneProvider(
                    credential=resolved, base_url=resolve_base_url())
                entries = clone_provider.list_cloned_voices()
            except Exception as exc:  # noqa: BLE001
                raise M5Blocked(
                    f"could not verify current founder_primary_v1 clone inventory "
                    f"({type(exc).__name__}); no synthesis was attempted"
                ) from None
            entry = next((item for item in entries
                          if str(item.get("voice_id") or item.get("id") or "") == voice), None)
            if entry is None:
                raise M5Blocked(
                    "founder_primary_v1 is absent from the current MiniMax clone inventory; "
                    "no historical clone receipt is treated as current"
                )
            created = entry.get("created_time")
            try:
                numeric = float(created)
                if numeric > 10_000_000_000:
                    numeric /= 1000
                created_at = datetime.fromtimestamp(numeric, tz=timezone.utc)
            except (TypeError, ValueError, OSError):
                try:
                    created_at = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
                    if created_at.tzinfo is None:
                        created_at = created_at.replace(tzinfo=timezone.utc)
                except (TypeError, ValueError):
                    raise M5Blocked(
                        "MiniMax clone inventory has no readable creation time for "
                        "founder_primary_v1; refusing a potentially expired voice"
                    ) from None
            age_seconds = (datetime.now(timezone.utc) - created_at).total_seconds()
            state = str(entry.get("status") or entry.get("state") or "").casefold()
            if state in {"inactive", "expired", "deleted", "disabled", "failed"}:
                raise M5Blocked(
                    f"founder_primary_v1 inventory status is {state}; no synthesis was attempted"
                )
            clone_inventory = {
                "voice": voice, "created_time": created_at.isoformat(),
                "age_seconds": int(max(0, age_seconds)),
                "outside_7_day_first_use_window": age_seconds > 7 * 24 * 3600,
                "inventory_status": state or "listed",
                "callability": "not_proven_until_a_real_tts_call",
            }
        work = project / "work" / "minimax-narration"
        work.mkdir(parents=True, exist_ok=True)
        speech = MiniMaxMPlanProvider(
            guard=guard,
            work_dir=work,
            cli=resolve_cli(),
            model=narration_model or "speech-2.8-hd",
            transport_credential=resolved,
        )
        wavs: List[Path] = []
        line_receipts: List[Dict[str, Any]] = []
        reused_count = 0
        billing_verdicts: List[str] = []
        for index, line in enumerate(script["lines"], start=1):
            request = SpeechRequest(
                display_text=str(line["narration"]),
                voice=voice,
                language="en" if any(ord(c) < 128 for c in str(line["narration"]))
                and not any("\u4e00" <= c <= "\u9fff" for c in str(line["narration"]))
                else "zh",
                model=narration_model or "speech-2.8-hd",
            )
            try:
                outcome = speech.synthesize_speech(request)
            except Exception as exc:  # noqa: BLE001
                raise M5Blocked(
                    f"MiniMax narration line {index} failed ({type(exc).__name__}): "
                    f"{str(exc)[:320]}"
                ) from None
            if not outcome.asset.normalized_path:
                raise M5Blocked(f"MiniMax narration line {index} has no normalized WAV")
            audio = Path(outcome.asset.normalized_path)
            if not audio.is_file() or _duration(audio) <= 0:
                raise M5Blocked(f"MiniMax narration line {index} is not playable audio")
            wavs.append(audio)
            reused_count += int(outcome.reused)
            line_receipts.append({
                "line_id": line.get("id"),
                "audio_sha256": outcome.asset.normalized_sha256,
                "audio_duration_s": round(float(outcome.asset.duration_s or _duration(audio)), 3),
                "voice": outcome.asset.voice,
                "model": outcome.asset.model,
                "reused": outcome.reused,
                "provider_receipt": receipt_to_dict(outcome.receipt),
            })
            billing_verdicts.append(str(outcome.receipt.billing_guard_verdict))
        if clone_inventory is not None:
            clone_inventory["callability"] = "verified_by_real_tts_call"
            clone_inventory["first_synthesis_audio_sha256"] = line_receipts[0]["audio_sha256"]
        timings = _concat_with_pauses(wavs, target, work)
        text_sha = _text_sha(text)
        payload = {
            "schema": "contentops.m5-narration/v1",
            "engine": "minimax_speech",
            "voice_provider": "minimax_temporary_system_voice" if temporary_voice
            else "minimax_cloned_voice",
            "voice": voice,
            "voice_alias": "founder_primary_v1" if voice == "founder_primary_v1" else None,
            "temporary_audition_only": bool(temporary_voice),
            "model": narration_model or "speech-2.8-hd",
            "network": True,
            "cost": 0,
            "cost_currency": "CNY",
            "cost_budget_cny": str(budget),
            "billing_guard_verdict": (
                "CACHE_ONLY_NO_NEW_AUTHORIZATION" if reused_count == len(wavs)
                else "SAFE_INCLUDED_PLAN" if all(v == "SAFE_INCLUDED_PLAN" for v in billing_verdicts)
                else "MIXED_CACHED_AND_GENERATED"),
            "credential_class": resolved.credential_class,
            "credential_source": resolved.source,
            "audio": target.relative_to(project).as_posix(),
            "sha256": _sha256(target),
            "text_sha256": text_sha,
            "duration_s": round(_duration(target), 3),
            "lines": [
                {**timing, **{"line_id": script["lines"][i].get("id")}}
                for i, timing in enumerate(timings)
            ],
            "line_receipts": line_receipts,
            "cache": {"line_count": len(wavs), "reused_line_count": reused_count},
            "clone_inventory": clone_inventory,
            "production_ready": False,
            "quality_note": "ordinary voice audition only; no clone identity or production quality is claimed"
            if temporary_voice else "cloned voice receipt bound per narration line",
        }
        _write_json(project / "receipts" / "minimax-speech.json", {
            "schema": "contentops.m5-minimax-speech/v1",
            "voice": voice, "model": payload["model"],
            "temporary_audition_only": bool(temporary_voice),
            "credential_class": resolved.credential_class,
            "billing_guard_verdict": payload["billing_guard_verdict"],
            "line_receipts": line_receipts,
            "cache": payload["cache"],
            "audio_sha256": payload["sha256"],
            "text_sha256": text_sha,
            "cost_cny": 0,
            "cost_budget_cny": str(budget),
        })
        _write_json(project / "receipts" / "narration.json", payload)
        return payload

    if provider == "existing":
        audio = Path(narration_audio) if narration_audio else None
        if audio is None or not audio.is_file():
            raise M5Blocked("provider 'existing' needs --narration-audio <file>")
        receipt_path = Path(narration_receipt) if narration_receipt else None
        if receipt_path is None or not receipt_path.is_file():
            raise M5Blocked(
                "provider 'existing' needs --narration-receipt: a path alone does not "
                "prove which text was spoken")
        try:
            previous = json.loads(receipt_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise M5Blocked(f"narration receipt is not readable JSON: {exc}")
        declared_audio_sha = str(previous.get("sha256") or "").lower()
        if declared_audio_sha and _sha256(audio).lower() != declared_audio_sha:
            raise M5Blocked(
                "the supplied audio bytes do not match the narration receipt sha256")
        if previous.get("text_sha256") != text_sha:
            raise M5Blocked(
                "the narration receipt is not bound to the current script text — the "
                "audio speaks a different script")
        lines = previous.get("lines")
        if not isinstance(lines, list) or len(lines) != len(script["lines"]):
            raise M5Blocked(
                "the narration receipt carries no usable per-line timings; subtitles "
                "cannot be aligned to this audio")
        from contentops.workflow.m5_storyboard_stage import validate_storyboard_inputs
        measured_duration = round(_duration(audio), 3)
        validate_storyboard_inputs(script, {"lines": lines, "duration_s": measured_duration},
                                   blocked_error=M5Blocked)
        if audio.resolve() != target.resolve():
            shutil.copyfile(audio, target)
        payload = {
            "schema": "contentops.m5-narration/v1",
            "engine": previous.get("engine", "existing"),
            "voice_provider": "existing",
            "voice": previous.get("voice"),
            "network": False,
            "cost": 0,
            "audio": target.relative_to(project).as_posix(),
            "sha256": _sha256(target),
            "text_sha256": text_sha,
            "duration_s": measured_duration,
            "lines": lines,
            "quality_note": "reused narration bound to this script by its receipt",
            "source_receipt": receipt_path.as_posix(),
        }
        if listened is not None:
            payload["pronunciation_review"] = listened
        _write_json(project / "receipts" / "narration.json", payload)
        return payload

    work = project / "work" / "narration"
    if work.is_dir():
        shutil.rmtree(work)
    wavs = _synthesize_windows(script["lines"], work)
    timings = _concat_with_pauses(wavs, target, work)
    if len(timings) != len(script["lines"]):
        raise M5Blocked("NARRATION_ALIGNMENT_INVALID: SAPI timing count differs from script")
    payload = {
        "schema": "contentops.m5-narration/v1",
        "engine": "windows_sapi",
        "voice_provider": "sapi",
        "voice": "Microsoft Huihui Desktop (zh-CN)",
        "network": False,
        "cost": 0,
        "audio": target.relative_to(project).as_posix(),
        "sha256": _sha256(target),
        "text_sha256": text_sha,
        "duration_s": round(_duration(target), 3),
        "lines": [{**timing, "line_id": line["id"]}
                  for line, timing in zip(script["lines"], timings, strict=True)],
        "quality_note": "local SAPI voice; robotic, not a production-grade voice track",
    }
    _write_json(project / "receipts" / "narration.json", payload)
    return payload


def _srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _declared_account(config: Dict[str, Any]) -> str:
    return str(config.get("account_slug") or config.get("account_id") or "").strip()


def stage_asr_backcheck(project: Path, config: Dict[str, Any],
                        script: Dict[str, Any],
                        narration: Dict[str, Any], *,
                        transcriber: Optional[Any] = None) -> Dict[str, Any]:
    """Compatibility facade for the extracted M5 ASR detector stage."""
    from contentops.workflow import m5_asr_stage

    return m5_asr_stage.stage_asr_backcheck(
        project, config, script, narration, transcriber=transcriber,
        blocked_error=M5Blocked, declared_account=_declared_account,
        sha256=_sha256, text_sha=_text_sha, write_json=_write_json,
    )


def stage_subtitles(project: Path, script: Dict[str, Any], narration: Dict[str, Any]) -> Dict[str, Any]:
    """Compatibility facade for the extracted M5 subtitle stage."""
    from contentops.workflow import m5_subtitles_stage

    return m5_subtitles_stage.stage_subtitles(
        project, script, narration, format_time=_srt_time,
        blocked_error=M5Blocked, write_json=_write_json,
    )


def _align_shots_to_narration(shots: List[Dict[str, Any]],
                              narration_lines: List[Dict[str, Any]],
                              *, duration_s: float | None = None) -> List[Dict[str, Any]]:
    """Compatibility facade for storyboard timeline alignment."""
    from contentops.workflow import m5_storyboard_stage

    return m5_storyboard_stage.align_shots_to_narration(
        shots, narration_lines, blocked_error=M5Blocked, duration_s=duration_s)


def stage_storyboard(project: Path, config: Dict[str, Any], script: Dict[str, Any],
                     narration: Dict[str, Any], subtitles: Dict[str, Any],
                     assets: Dict[str, Any],
                     media_audio: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Compatibility facade for the extracted M5 storyboard stage."""
    from contentops.workflow import m5_storyboard_stage

    return m5_storyboard_stage.stage_storyboard(
        project, config, script, narration, subtitles, assets, media_audio,
        repo_root=ROOT, blocked_error=M5Blocked, payload_sha256=_payload_sha256,
        relative_label=relative_label, write_json=_write_json,
        align=_align_shots_to_narration,
    )


def _logical_path(path: Any, project: Path) -> Optional[str]:
    """Repo- or project-relative spelling for a receipt; never an absolute path."""
    if not path:
        return None
    resolved = Path(str(path)).resolve()
    for root, prefix in ((project.resolve(), "project://"), (ROOT.resolve(), "")):
        try:
            return prefix + resolved.relative_to(root).as_posix()
        except ValueError:
            continue
    return None


def stage_compose(project: Path, slug: str) -> Dict[str, Any]:
    """Compatibility facade for the extracted pinned-Easel compose stage."""
    import assemble_easel
    from contentops.workflow import m5_compose_stage

    return m5_compose_stage.stage_compose(
        project, slug,
        compose=lambda: assemble_easel.run(project, out_name=slug),
        logical_path=lambda path: _logical_path(path, project),
        write_json=_write_json,
        blocked_error=M5Blocked,
    )


def _registered_asset_path(asset_root: Path, manifest: Dict[str, Any], asset_id: str) -> Path:
    """Resolve a local-only asset by its registered hash, tolerating renamed files."""
    row = next((item for item in manifest.get("assets", [])
                if isinstance(item, dict) and item.get("asset_id") == asset_id), None)
    if row is None or not row.get("sha256"):
        raise M5Blocked(f"digital avatar asset {asset_id!r} is not registered")
    expected = str(row["sha256"]).casefold()
    declared = asset_root / str(row.get("relative_path") or "")
    candidates = [declared] if declared.is_file() else []
    if not candidates:
        candidates = [p for p in asset_root.rglob("*")
                      if p.is_file() and not p.is_symlink()]
    for candidate in candidates:
        if _sha256(candidate).casefold() == expected:
            return candidate.resolve()
    raise M5Blocked(f"digital avatar asset {asset_id!r} is missing or its hash changed")


def _run_h3_avatar_clip(project: Path, *, shot_id: str, line: str, role: str,
                        image: Path, voice_reference: Path, quota_budget: str,
                        consent_receipt: Path) -> Dict[str, Any]:
    """Call the existing H3 provider CLI and require a real generated receipt."""
    shot = {
        "shot_id": shot_id,
        "purpose": f"Digital presenter {role} for a local video preview",
        "duration": 4,
        "aspect_ratio": "9:16",
        "mode": "Ref2VA",
        "subject": ("The same male presenter shown in reference image 1, maintaining his "
                    "facial identity, proportions, hair and clothing. He speaks one exact "
                    f"short Mandarin line: {line}"),
        "environment": "A restrained technology creator studio with warm practical lighting and a softly blurred bookshelf background.",
        "action": ("He looks into the camera, blinks naturally, gives one subtle "
                   f"{('concluding' if role == 'outro' else 'welcoming')} nod while speaking "
                   "the exact line in clear Mandarin. No on-screen text, subtitles, logos "
                   "or extra people."),
        "camera": "Static Shot",
        "sound": "Natural clean Mandarin speech matching the provided voice reference, synchronized to the visible speaker. No music or other voices.",
        "visual_style": "Natural live-action presenter, realistic skin and eye movement, editorial technology channel, soft cinematic key light",
        "reference_assets": ["the authorized male presenter portrait", "the authorized Mandarin voice sample"],
    }
    work_dir = project / "h3-avatar"
    work_dir.mkdir(parents=True, exist_ok=True)
    shot_file = work_dir / f"{shot_id}.json"
    _write_json(shot_file, shot)
    proc = hidden_run(
        [python_executable(), str(ROOT / "scripts" / "generate_h3_shot.py"),
         "--shot-file", str(shot_file), "--out-dir", str(work_dir),
         "--shot-id", shot_id, "--mode", "Ref2VA", "--duration", "4",
         "--ratio", "9:16", "--reference-image", str(image),
         "--reference-audio", str(voice_reference), "--quota-budget", quota_budget,
         "--human-confirmation-receipt", str(consent_receipt),
         "--test-objective", f"Generate {role} avatar with registered local references for this production."],
        cwd=str(ROOT), timeout=1800,
    )
    try:
        payload = json.loads(proc.stdout or "{}")
    except ValueError:
        payload = {}
    if proc.returncode != 0 or payload.get("status") != "OK":
        reasons = payload.get("reasons") or payload.get("billing_reasons") or []
        detail = "; ".join(str(item) for item in reasons) or (proc.stderr or proc.stdout or "H3 generation failed")
        raise M5Blocked(f"MiniMax H3 {role} failed: {detail[-600:]}")
    video = Path(str(payload.get("canonical_path") or ""))
    if not video.is_absolute():
        video = ROOT / video
    receipt_path = video.with_name(video.name + ".receipt.json")
    if not video.is_file() or not receipt_path.is_file() or not payload.get("task_created"):
        raise M5Blocked(f"MiniMax H3 {role} returned without a generated video and provider receipt")
    return {"video": video, "receipt": receipt_path, "sha256": _sha256(video),
            "reused": bool(payload.get("reused")),
            "duration_s": payload.get("actual_duration_s"),
            "weekly_before": (payload.get("quota_before") or {}).get("weekly_remaining_percent"),
            "weekly_after": (payload.get("quota_after") or {}).get("weekly_remaining_percent")}


def confirm_avatar_generation(project: Path, *, provider: Optional[str],
                              quota_budget: Optional[str], run_id: str,
                              reusable_clips: bool = False,
                              human_choice: Optional[str] = None) -> Dict[str, Any]:
    """Ask a human whether this run may use MiniMax H3 avatar clips.

    A non-interactive caller fails closed. Existing receipt-bound clips may be
    reused without spending quota, but no avatar is used unless the operator
    answered yes. Missing clips additionally require a task-level quota budget.
    """
    from datetime import datetime, timezone
    if provider != "minimax-h3":
        decision, origin = "NOT_REQUESTED", "provider_not_selected"
        reason = "MiniMax H3 was not requested"
    elif human_choice and human_choice.casefold() in {"no", "n"}:
        decision, origin = "DECLINED", "explicit_human_choice"
        reason = "operator declined MiniMax H3 for this video"
    elif not sys.stdin.isatty():
        decision, origin = "NOT_CONFIRMED", "non_interactive_caller"
        reason = "interactive human choice is required before MiniMax H3 can be used"
    else:
        try:
            answer = input(
                f"本次视频是否使用 MiniMax H3 数字人片头/片尾？预算上限 {quota_budget or '未配置'}，"
                "仅使用 SUBSCRIPTION 额度；缺少可复用片段时，只有配置预算后才会生成。"
                "输入 y 确认使用，其它输入跳过："
            ).strip().casefold()
        except EOFError:
            decision, origin = "NOT_CONFIRMED", "stdin_unavailable"
            reason = "no human answer was available; H3 generation was skipped"
        else:
            decision = "CONFIRMED" if answer in {"y", "yes"} else "DECLINED"
            origin = "interactive_terminal"
            if decision == "CONFIRMED" and not quota_budget and not reusable_clips:
                decision = "NOT_CONFIRMED"
                origin = "quota_budget_missing"
                reason = "operator selected H3, but new generation needs a task-level subscription quota budget"
            else:
                reason = ("operator confirmed this run's H3 generation budget"
                          if decision == "CONFIRMED"
                          else "operator declined this run's H3 generation")
    resolved_project = project.resolve()
    try:
        logical_project = resolved_project.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        logical_project = project.name
    payload = {
        "schema": "contentops.avatar-generation-consent/v1",
        "project": logical_project,
        "run_id": run_id,
        "provider": provider,
        "decision": decision,
        "origin": origin,
        "quota_budget": quota_budget,
        "quota_policy": "SUBSCRIPTION only; PAYG, credit packs and vouchers disabled",
        "recorded_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "reason": reason,
        "human_confirmation": decision == "CONFIRMED",
    }
    if provider == "minimax-h3":
        _write_json(project / "receipts" / "avatar-generation-consent.json", payload)
    return payload


def _cached_avatar_video_path(project: Path, role: str,
                             expected_refs: set[str],
                             previous: Optional[Dict[str, Any]] = None) -> Optional[Path]:
    """Resolve a prior H3 bookend only when its adjacent receipt still verifies."""
    previous = previous if previous is not None else (
        _read_json_or_none(project / "receipts" / "avatar-bookends.json") or {})
    row = previous.get(role)
    if not isinstance(row, dict):
        return None
    reference = str(row.get("video") or "")
    if reference.startswith("project://"):
        candidate = (project / reference[len("project://"):]).resolve()
    else:
        return None
    try:
        candidate.relative_to(project.resolve())
        receipt = json.loads(candidate.with_name(candidate.name + ".receipt.json")
                             .read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if (not candidate.is_file()
            or receipt.get("provider") != "minimax_m_plan"
            or receipt.get("model") != "MiniMax-H3"
            or receipt.get("credential_class") != "SUBSCRIPTION"
            or receipt.get("payg_allowed") is not False
            or receipt.get("output_sha256") != _sha256(candidate)
            or not receipt.get("audio_stream_present")
            or not expected_refs.issubset(set(receipt.get("reference_asset_sha256") or []))):
        return None
    return candidate


def has_reusable_avatar_pair(project: Path, asset_root: Path) -> bool:
    """Whether both prior bookends remain bound to today's registered identity."""
    try:
        manifest = json.loads((asset_root / "asset-manifest.json").read_text(encoding="utf-8"))
        image = _registered_asset_path(
            asset_root, manifest, manifest.get("primary", {}).get("presenter_reference", ""))
        voice = _registered_asset_path(
            asset_root, manifest, manifest.get("primary", {}).get("voice_reference", ""))
        refs = {_sha256(image), _sha256(voice)}
    except (OSError, ValueError, M5Blocked, AttributeError):
        return False
    return all(_cached_avatar_video_path(project, role, refs) is not None
               for role in ("intro", "outro"))


def stage_avatar(project: Path, slug: str, *, asset_root: Path,
                 quota_budget: Optional[str], intro_line: str, outro_line: str,
                 intro_video: Optional[Path] = None,
                 outro_video: Optional[Path] = None,
                 generation_confirmed: bool = False,
                 confirmation: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Generate/cache H3 bookends from registered local assets; leave a preview on partial failure."""
    manifest_path = asset_root / "asset-manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise M5Blocked(f"digital avatar asset manifest unavailable: {exc}") from None
    if manifest.get("local_only") is not True or manifest.get("do_not_commit_media") is not True:
        raise M5Blocked("digital avatar assets must be explicitly registered as local-only")
    image = _registered_asset_path(asset_root, manifest, manifest.get("primary", {}).get("presenter_reference", ""))
    voice = _registered_asset_path(asset_root, manifest, manifest.get("primary", {}).get("voice_reference", ""))
    outputs: Dict[str, Any] = {"state": "GENERATING", "provider": "minimax-h3",
                               "asset_root": _logical_path(asset_root, project),
                               "image_sha256": _sha256(image), "voice_reference_sha256": _sha256(voice),
                               "audio_mode": "H3 native audio generated from a registered voice reference; not external TTS audio-driven lipsync",
                               "generation_confirmation": confirmation or {
                                   "decision": "NOT_CONFIRMED",
                                   "human_confirmation": False,
                               }}
    previous_bookends = _read_json_or_none(project / "receipts" / "avatar-bookends.json") or {}
    _write_json(project / "receipts" / "avatar-bookends.json", outputs)

    def save_receipt() -> None:
        payload = dict(outputs)
        for name in ("intro", "outro"):
            clip = payload.get(name)
            if isinstance(clip, dict):
                clip = dict(clip)
                clip["video"] = _logical_path(clip.get("video"), project)
                clip["receipt"] = _logical_path(clip.get("receipt"), project)
                payload[name] = clip
        _write_json(project / "receipts" / "avatar-bookends.json", payload)

    try:
        expected_refs = {_sha256(image), _sha256(voice)}
        reused_any = False
        for role, candidate in (("intro", intro_video), ("outro", outro_video)):
            if candidate is None:
                candidate = _cached_avatar_video_path(
                    project, role, expected_refs, previous=previous_bookends)
            if candidate is None:
                continue
            receipt_path = candidate.with_name(candidate.name + ".receipt.json")
            try:
                receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                raise M5Blocked(f"H3 {role} reuse requires its provider receipt") from None
            if (not candidate.is_file() or receipt.get("provider") != "minimax_m_plan"
                    or receipt.get("model") != "MiniMax-H3"
                    or receipt.get("credential_class") != "SUBSCRIPTION"
                    or receipt.get("payg_allowed") is not False
                    or receipt.get("output_sha256") != _sha256(candidate)
                    or not receipt.get("audio_stream_present")):
                raise M5Blocked(f"H3 {role} reuse failed provider, audio, or hash validation")
            if not expected_refs.issubset(set(receipt.get("reference_asset_sha256") or [])):
                raise M5Blocked(f"H3 {role} receipt does not match the registered avatar and voice reference")
            outputs[role] = {
                "video": candidate.resolve(), "receipt": receipt_path.resolve(),
                "sha256": receipt["output_sha256"], "reused": True,
                "duration_s": receipt.get("actual_duration_s"),
                "weekly_before": (receipt.get("quota_before") or {}).get("weekly_remaining_percent"),
                "weekly_after": (receipt.get("quota_after") or {}).get("weekly_remaining_percent"),
            }
            reused_any = True

        missing = [role for role in ("intro", "outro") if role not in outputs]
        if missing and not generation_confirmed:
            outputs.update({
                "state": "PARTIAL",
                "missing_roles": missing,
                "generation_skipped": True,
                "blocked_reason": "new MiniMax H3 clips require an interactive human confirmation for this run",
                "production_ready": False,
                "publish_authorized": False,
            })
            save_receipt()
            return outputs
        consent_path = project / "receipts" / "avatar-generation-consent.json"
        try:
            consent_doc = json.loads(consent_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            consent_doc = {}
        if missing and (consent_doc.get("decision") != "CONFIRMED"
                        or consent_doc.get("human_confirmation") is not True
                        or (confirmation or {}).get("run_id") != consent_doc.get("run_id")):
            outputs.update({
                "state": "PARTIAL", "missing_roles": missing,
                "generation_skipped": True,
                "blocked_reason": "no valid interactive human consent receipt is bound to this run",
                "production_ready": False, "publish_authorized": False,
            })
            save_receipt()
            return outputs
        task_budget_pp: Optional[float] = None
        if missing:
            match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*pp\s*", quota_budget or "", re.IGNORECASE)
            if match is None:
                raise M5Blocked(
                    "MiniMax H3 requires a task-level weekly quota budget in percentage points, "
                    "for example 14pp for two clips"
                )
            task_budget_pp = float(match.group(1))
            required_pp = 7.0 * len(missing)
            if task_budget_pp + 1e-9 < required_pp:
                raise M5Blocked(
                    f"H3 task budget {task_budget_pp:g}pp is below the estimated "
                    f"{required_pp:g}pp needed for {len(missing)} missing clip(s); "
                    "no H3 request was sent"
                )
            outputs["task_quota_budget_pp"] = task_budget_pp
            outputs["estimated_quota_required_pp"] = required_pp
        quota_used_pp = 0.0
        for role in missing:
            remaining_pp = (task_budget_pp - quota_used_pp
                            if task_budget_pp is not None else 0.0)
            if remaining_pp + 1e-9 < 7.0:
                raise M5Blocked(
                    "observed H3 quota use left less than the 7pp clip estimate; "
                    "remaining bookend generation was stopped"
                )
            outputs[role] = _run_h3_avatar_clip(
                project, shot_id=f"{slug}-avatar-{role}",
                line=intro_line if role == "intro" else outro_line, role=role,
                image=image, voice_reference=voice,
                quota_budget=(f"7pp maximum for this H3 clip; task total "
                              f"{task_budget_pp:g}pp, remaining before this clip "
                              f"{remaining_pp:g}pp; included subscription only"),
                consent_receipt=consent_path)
            clip = outputs[role]
            before, after = clip.get("weekly_before"), clip.get("weekly_after")
            if isinstance(before, (int, float)) and isinstance(after, (int, float)):
                observed_pp = max(0.0, float(before) - float(after))
                quota_used_pp += observed_pp
                if observed_pp > remaining_pp + 1e-9:
                    raise M5Blocked(
                        f"H3 provider reported {observed_pp:g}pp use above the "
                        f"remaining task budget {remaining_pp:g}pp; no further clip was requested"
                    )
            else:
                # Without provider quota receipts the next billable clip cannot
                # be safely bounded against the task total.
                quota_used_pp += 7.0
                outputs["quota_usage_estimated"] = True
        if reused_any:
            outputs["reused_provider_outputs"] = True
        outputs["state"] = "READY"
    except M5Blocked as exc:
        outputs["state"] = "PARTIAL"
        outputs["blocked_reason"] = str(exc)
        outputs["production_ready"] = False
        save_receipt()
        return outputs
    save_receipt()
    return outputs


def _compose_avatar_bookends(project: Path, slug: str, avatar: Dict[str, Any],
                             video: Path) -> Dict[str, Any]:
    """Place H3's native-audio intro/outro around the M5 render."""
    if avatar.get("state") != "READY":
        return {"state": avatar.get("state", "NOT_CONFIGURED")}
    intro, outro = avatar["intro"]["video"], avatar["outro"]["video"]
    if not intro.is_file() or not outro.is_file() or not video.is_file():
        raise M5Blocked("avatar bookend or composed M5 video disappeared before assembly")
    base_copy = video.with_name(f"{slug}-main-only.mp4")
    # M5 has just rendered a fresh body, which may contain repaired shots.
    # Reusing an older main-only file here silently discarded those changes
    # when bookends were concatenated around a stale body.
    staged_base = base_copy.with_name(f"{base_copy.stem}.tmp{base_copy.suffix}")
    shutil.copy2(video, staged_base)
    staged_base.replace(base_copy)
    staged = video.with_name(f"{slug}.avatar.tmp.mp4")
    filter_complex = (
        "[0:v]fps=30,scale=1080:1920:force_original_aspect_ratio=decrease,"
        "pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p[v0];"
        "[1:v]fps=30,scale=1080:1920:force_original_aspect_ratio=decrease,"
        "pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p[v1];"
        "[2:v]fps=30,scale=1080:1920:force_original_aspect_ratio=decrease,"
        "pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p[v2];"
        "[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a0];"
        "[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a1];"
        "[2:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a2];"
        "[v0][a0][v1][a1][v2][a2]concat=n=3:v=1:a=1[outv][outa]"
    )
    proc = hidden_run(
        ["ffmpeg", "-y", "-i", str(intro), "-i", str(base_copy), "-i", str(outro),
         "-filter_complex", filter_complex, "-map", "[outv]", "-map", "[outa]",
         "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(staged)],
        cwd=str(ROOT), timeout=900,
    )
    if proc.returncode != 0 or not staged.is_file():
        raise M5Blocked(f"avatar bookend concat failed: {(proc.stderr or '')[-500:]}")
    staged.replace(video)
    result = {"state": "COMPOSED", "video": _logical_path(video, project),
              "main_only": _logical_path(base_copy, project),
              "intro_duration_s": avatar["intro"].get("duration_s"),
              "outro_duration_s": avatar["outro"].get("duration_s"),
              "video_sha256": _sha256(video), "audio": "H3 native intro and outro audio; M5 audio in the middle",
              "production_ready": False, "publish_authorized": False}
    avatar_receipt_path = project / "receipts" / "avatar-bookends.json"
    avatar_receipt = _read_json_or_none(avatar_receipt_path) or {}
    avatar_receipt["composite"] = result
    _write_json(avatar_receipt_path, avatar_receipt)
    return result


def _compose_partial_avatar_preview(project: Path, slug: str, avatar: Dict[str, Any],
                                   main_video: Path, output_video: Path) -> Dict[str, Any]:
    """Keep an available H3 bookend reviewable without presenting it as complete."""
    if not main_video.is_file() or output_video.resolve() == main_video.resolve():
        raise M5Blocked("partial avatar preview needs a distinct output path and a main video")
    segments = []
    for name in ("intro", "outro"):
        row = avatar.get(name)
        candidate = row.get("video") if isinstance(row, dict) else None
        if candidate is not None:
            candidate = Path(candidate)
            if not candidate.is_file():
                raise M5Blocked(f"partial avatar preview {name} clip is missing")
            segments.append((name, candidate))
    if not segments:
        raise M5Blocked("partial avatar preview has no generated H3 clip to review")

    ordered = []
    if any(name == "intro" for name, _ in segments):
        ordered.extend([("intro", dict(segments)["intro"]), ("main", main_video)])
    else:
        ordered.append(("main", main_video))
    if any(name == "outro" for name, _ in segments):
        ordered.append(("outro", dict(segments)["outro"]))
    output_video.parent.mkdir(parents=True, exist_ok=True)
    staged = output_video.with_name(output_video.stem + ".partial.tmp.mp4")
    inputs = []
    filters = []
    concat_labels = []
    for idx, (name, path) in enumerate(ordered):
        inputs.extend(["-i", str(path)])
        filters.extend([
            f"[{idx}:v]fps=30,scale=1080:1920:force_original_aspect_ratio=decrease,"
            f"pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p[v{idx}];",
            f"[{idx}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a{idx}];",
        ])
        concat_labels.extend([f"[v{idx}]", f"[a{idx}]"])
    filters.append(
        "".join(concat_labels) + f"concat=n={len(ordered)}:v=1:a=1[outv][outa]"
    )
    proc = hidden_run(
        ["ffmpeg", "-y", *inputs, "-filter_complex", "".join(filters),
         "-map", "[outv]", "-map", "[outa]", "-c:v", "libx264", "-preset", "medium",
         "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", str(staged)], cwd=str(ROOT), timeout=900,
    )
    if proc.returncode != 0 or not staged.is_file():
        raise M5Blocked(f"partial avatar preview concat failed: {(proc.stderr or '')[-500:]}")
    staged.replace(output_video)
    result = {
        "state": "PARTIAL_PREVIEW", "video": _logical_path(output_video, project),
        "segments": [name for name, _ in ordered],
        "video_sha256": _sha256(output_video), "production_ready": False,
        "publish_authorized": False,
    }
    receipt_path = project / "receipts" / "avatar-bookends.json"
    receipt = _read_json_or_none(receipt_path) or {}
    receipt["partial_preview"] = result
    _write_json(receipt_path, receipt)
    return result


def stage_qc(project: Path, slug: str) -> Dict[str, Any]:
    """Compatibility facade for the extracted M5 technical QC stage."""
    from contentops.workflow import m5_qc_stage

    return m5_qc_stage.stage_qc(
        project, slug, repo_root=ROOT, python_executable=python_executable,
        hidden_run=hidden_run, has_audio=_has_audio,
        write_json=_write_json, blocked_error=M5Blocked,
    )


def stage_visual_qc(project: Path, slug: str) -> Dict[str, Any]:
    """Compatibility facade for the extracted M5 automated visual-QC stage."""
    from contentops.workflow import m5_visual_qc_stage

    return m5_visual_qc_stage.stage_visual_qc(
        project, slug, repo_root=ROOT, python_executable=python_executable,
        hidden_run=hidden_run, file_sha256=_file_sha256,
        read_json_or_none=_read_json_or_none, write_json=_write_json,
        blocked_error=M5Blocked,
    )


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _has_audio(video: Path) -> bool:
    proc = hidden_run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
         "stream=codec_type", "-of", "csv=p=0", str(video)],
        timeout=60,
    )
    return "audio" in (proc.stdout or "")


def _read_json_or_none(path: Path) -> Optional[Dict[str, Any]]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def stage_review(project: Path, slug: str, qc: Dict[str, Any],
                 bundle: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Compatibility facade for the pending human-review receipt stage."""
    from contentops.workflow import m5_review_stage

    return m5_review_stage.stage_review(
        project, slug, qc, bundle,
        read_json_or_none=_read_json_or_none, write_json=_write_json,
    )


def _guard_checkout(project: Path) -> Dict[str, Any]:
    """Refuse to write into a dirty main checkout; projects/_local/ is exempt."""
    from contentops.media.checkout_guard import ensure_writable_checkout

    return ensure_writable_checkout(project, repo_root=ROOT)


def build(project: Path, *, skip_compose: bool = False, media_adapter: Any = None,
          narration_provider: Optional[str] = None,
          narration_audio: Optional[Path] = None,
          narration_receipt: Optional[Path] = None,
          narration_voice: Optional[str] = None,
          narration_model: Optional[str] = None,
          temporary_voice: bool = False,
          cost_budget_cny: float = 0.0,
          assets_dir: Optional[Path] = None,
          avatar_provider: Optional[str] = None,
          avatar_assets_dir: Optional[Path] = None,
          avatar_quota_budget: Optional[str] = None,
          avatar_intro_line: Optional[str] = None,
          avatar_outro_line: Optional[str] = None,
          avatar_intro_video: Optional[Path] = None,
          avatar_outro_video: Optional[Path] = None,
          avatar_generation_confirmed: Optional[bool] = None,
          avatar_confirmation: Optional[Dict[str, Any]] = None,
          avatar_use_decision: Optional[bool] = None,
          rerender_shots: Optional[tuple[str, ...]] = None,
           require_copy_review: bool = True) -> Dict[str, Any]:
    if not project.is_dir():
        raise M5Blocked(f"project not found: {project}")
    # Same rule as produce_video: no stage of this run may write into a main
    # checkout that already holds unreviewed work.
    _guard_checkout(project)
    context = RunContext(clock=time.monotonic)
    stages = context.stages
    timings = context.timings
    run_stage = context.run_stage

    if assets_dir is not None:
        from contentops.media.local_assets import LocalAssetError, import_local_assets
        try:
            imported = run_stage("user_assets", import_local_assets, assets_dir,
                                 project, repo_root=ROOT)
        except LocalAssetError as exc:
            raise M5Blocked(f"user asset import: {exc}") from None
        stages["user_assets"] = {
            "state": "IMPORTED_LOCAL_PREVIEW_ONLY",
            "count": len(imported["assets"]),
            "receipt": "receipts/user-assets-import.json",
            "distribution_authorized": False,
            "evidence_capable": False,
        }

    config = _read_yaml(project / "project.yaml")
    slug = config.get("id") or project.name
    avatar_profile = _load_digital_presenter_profile(config)
    if avatar_profile and avatar_use_decision is False:
        # The caller recorded a decision not to use bookends for this run (an
        # explicit no/no or a diagnostic skip). Honour it; do not re-enable
        # them from account DNA.
        avatar_profile = {}
    if avatar_profile and avatar_use_decision is not False:
        avatar_provider = avatar_provider or avatar_profile.get("provider")
        avatar_assets_dir = avatar_assets_dir or (
            ROOT / str(avatar_profile.get("asset_dir") or "assert")
        ).resolve()
    if avatar_profile and avatar_use_decision is not False and not avatar_provider:
        # DNA says bookends are enabled but names no provider. Shipping without
        # them would silently drop a requested feature, so fail closed instead.
        raise M5Blocked(
            "account DNA enables digital_presenter but names no provider; refusing "
            "to silently skip the requested bookends"
        )
    if avatar_provider == "minimax-h3":
        reusable_pair_supplied = bool(avatar_intro_video and avatar_outro_video) or has_reusable_avatar_pair(
            project, avatar_assets_dir or (ROOT / "assert"))
        if avatar_generation_confirmed is None and avatar_use_decision is True:
            avatar_generation_confirmed = True
            avatar_confirmation = avatar_confirmation or {
                "decision": "CONFIRMED", "human_confirmation": True,
                "origin": "caller",
            }
        if avatar_generation_confirmed is None:
            avatar_confirmation = confirm_avatar_generation(
                project, provider=avatar_provider, quota_budget=avatar_quota_budget,
                run_id=f"m5-{int(time.time())}", reusable_clips=reusable_pair_supplied)
            avatar_generation_confirmed = avatar_confirmation.get("decision") == "CONFIRMED"
        elif avatar_confirmation is None:
            avatar_confirmation = {
                "decision": "CONFIRMED" if avatar_generation_confirmed else "NOT_CONFIRMED",
                "human_confirmation": bool(avatar_generation_confirmed),
                "origin": "caller",
            }
        # Fail closed on a rejected/undecided bookend instead of dropping it.
        require_bookend_decision(avatar_profile, provider=avatar_provider,
                                 confirmed=bool(avatar_generation_confirmed),
                                 confirmation=avatar_confirmation)

    # A router project's copy is final only after the brief bridge writes
    # script.json and claims.json, so its review has to cover those files.
    # The gate therefore sits before narration, not at the draft. A project
    # with no 00_brief/brief.json is a legacy sample and is not retroactively
    # blocked; see copy_review.require_if_brief_driven.
    # In AUTO, draft video rendering can proceed without a separate manual
    # copy sign-off. Source/claim/asset checks still run; final publishing
    # remains separately subject to human review.
    reviewed_copy = None
    if require_copy_review:
        try:
            reviewed_copy = copy_review.require_if_brief_driven(project)
        except copy_review.CopyReviewRequired as exc:
            raise M5Blocked(f"copy review: {exc}") from None

    narration_defaults = _resolve_narration_defaults(config)
    provider = (narration_provider
                or (config.get("narration") or {}).get("provider")
                or narration_defaults.get("provider")
                or "sapi")
    if (project / "script/script.json").is_file():
        _require_pronunciation_review(_load_script(project), provider, narration_audio, narration_receipt)

    bundle = run_stage("bundle", stage_bundle, project, config)

    # stage_script cites sources/source-refs.json and stage_motion's automatic
    # shot plan reads it. It used to be written only by the brief bridge, so a
    # project that entered any other way produced uncited copy and a static-card
    # film. Materialise it here, before the script stage, idempotently.
    from production_gates import ensure_source_refs

    ensure_source_refs(project, ROOT)
    if bundle["state"] != "NOT_CONFIGURED":
        stages["bundle"] = bundle
    sources = run_stage("sources", stage_sources, project, config)
    stages["sources"] = {"count": sources["count"]}
    media = run_stage("media_use", stage_media_use, project, config, adapter=media_adapter)
    stages["media_use"] = {
        "state": media["state"], "count": media["count"],
        "bgm": bool(media["audio"]["bgm"]), "sfx": len(media["audio"]["sfx"]),
    }
    claims = run_stage("claims", stage_claims, project, sources["artifacts"])
    stages["claims"] = {"count": claims["count"]}
    script_payload = _load_script(project)
    assets = run_stage("assets", stage_assets, project, extra_assets=media["assets"])
    stages["assets"] = {"count": len(assets)}
    script = run_stage("script", stage_script, project, claims["ledger"], assets)
    stages["script"] = {"lines": script["lines"]}
    narration_voice = narration_voice or narration_defaults.get("voice")
    narration_model = narration_model or narration_defaults.get("model") or "speech-2.8-hd"
    narration = run_stage("narration", stage_narration, project, script["script"],
                          provider=provider, narration_audio=narration_audio,
                          narration_receipt=narration_receipt,
                          narration_voice=narration_voice,
                          narration_model=narration_model,
                          temporary_voice=temporary_voice,
                          cost_budget_cny=cost_budget_cny)
    from contentops.workflow.m5_storyboard_stage import validate_storyboard_inputs
    run_stage("narration_timeline", validate_storyboard_inputs, script["script"], narration,
              blocked_error=M5Blocked)
    stages["narration"] = {"duration_s": narration["duration_s"],
                           "engine": narration["engine"],
                           "provider": narration.get("voice_provider", provider)}
    # ASR verifies the narration that will actually be heard. When compose is
    # skipped there is no render and nothing can enter review, so the backcheck is
    # not run and not faked: it is recorded as NOT_RUN, which is not a pass.
    if not skip_compose:
        asr = run_stage("asr_backcheck", stage_asr_backcheck, project, config,
                        script["script"], narration)
        stages["asr_backcheck"] = {
            "status": asr["status"], "provider": asr["provider"], "model": asr["model"],
            "coverage": asr["coverage"], "blocks_human_review": asr["blocks_human_review"],
            "receipt": "receipts/asr-backcheck.json",
        }
    else:
        stages["asr_backcheck"] = {
            "status": "NOT_RUN", "reason": "compose skipped", "blocks_human_review": False,
        }
    motion = run_stage("motion", stage_motion, project, config, script["script"],
                       require_copy_review=require_copy_review, narration=narration,
                       rerender_shots=rerender_shots)
    if motion["state"] != "NOT_CONFIGURED":
        stages["motion"] = motion
        assets = run_stage("motion_assets", stage_assets, project,
                           extra_assets=media["assets"])
        stages["assets"] = {"count": len(assets)}
    subtitles = run_stage("subtitles", stage_subtitles, project, script["script"], narration)
    stages["subtitles"] = {"cues": subtitles["cues"]}
    storyboard = run_stage("storyboard", stage_storyboard, project, config,
                            script["script"], narration, subtitles, assets,
                            media_audio=media["audio"])
    stages["storyboard"] = {
        "shots": storyboard["shots"],
        "bgm": "bgm" in storyboard["storyboard"],
        "sfx": len(storyboard["storyboard"].get("sfx") or []),
    }

    avatar = None
    if avatar_provider:
        if avatar_provider != "minimax-h3":
            stages["avatar"] = {"state": "BLOCKED",
                                "reason": f"unsupported avatar provider {avatar_provider!r}"}
            raise M5Blocked(f"unsupported avatar provider {avatar_provider!r}")
        asset_root = (avatar_assets_dir or (ROOT / "assert")).resolve()
        intro_line = avatar_intro_line or str(
            avatar_profile.get("intro_line") or "本期我们来拆解一个关键问题。"
        )
        outro_line = avatar_outro_line or str(
            avatar_profile.get("outro_line") or "关注我，继续拆解 AI 技术。"
        )
        try:
            avatar = run_stage("avatar", stage_avatar, project, slug,
                               asset_root=asset_root,
                               quota_budget=avatar_quota_budget,
                               intro_line=intro_line, outro_line=outro_line,
                               intro_video=avatar_intro_video,
                               outro_video=avatar_outro_video,
                               generation_confirmed=bool(avatar_generation_confirmed),
                               confirmation=avatar_confirmation)
        except M5Blocked as exc:
            avatar = {"state": "BLOCKED", "blocked_reason": str(exc),
                      "production_ready": False}
            _write_json(project / "receipts" / "avatar-bookends.json", avatar)
        stages["avatar"] = {
            "state": avatar.get("state"), "provider": avatar.get("provider", avatar_provider),
            "receipt": "receipts/avatar-bookends.json",
            "audio_mode": avatar.get("audio_mode"),
            "blocked_reason": avatar.get("blocked_reason"),
        }
        # A confirmed decision that produced no usable bookends is a failed
        # production, never a QC_PASSED film with the declared opening missing.
        if avatar.get("state") != "READY":
            raise M5Blocked(
                "digital-human bookends are declared but not ready: "
                + str(avatar.get("blocked_reason") or avatar.get("state")))

    if skip_compose:
        stages["compose"] = {"state": "NOT_RUN"}
        stages["qc"] = {"state": "NOT_RUN"}
        review = None
    else:
        compose = run_stage("compose", stage_compose, project, slug)
        if avatar is not None and avatar.get("state") == "READY":
            try:
                composed_avatar = run_stage(_compose_avatar_bookends.__name__,
                                            _compose_avatar_bookends, project, slug, avatar,
                                            project / "final" / f"{slug}.mp4")
                stages["avatar_compose"] = composed_avatar
            except M5Blocked as exc:
                stages["avatar_compose"] = {"state": "BLOCKED", "reason": str(exc),
                                             "production_ready": False}
                avatar_receipt = _read_json_or_none(project / "receipts" / "avatar-bookends.json") or {}
                avatar_receipt["compose_blocked_reason"] = str(exc)
                _write_json(project / "receipts" / "avatar-bookends.json", avatar_receipt)
        elif avatar is not None and avatar.get("state") == "PARTIAL":
            available_clips = any(
                isinstance(avatar.get(name), dict) and avatar[name].get("video")
                for name in ("intro", "outro")
            )
            if available_clips:
                try:
                    preview = run_stage(
                        _compose_partial_avatar_preview.__name__,
                        _compose_partial_avatar_preview, project, slug, avatar,
                        project / "final" / f"{slug}.mp4",
                        project / "final" / f"{slug}-avatar-preview.mp4",
                    )
                    stages["avatar_preview"] = preview
                except M5Blocked as exc:
                    stages["avatar_preview"] = {
                        "state": "BLOCKED", "reason": str(exc),
                        "production_ready": False,
                    }
        stages["compose"] = {"state": "OK", "video": compose.get("video")}
        qc = run_stage("qc", stage_qc, project, slug)
        stages["qc"] = {"overall": qc["report"].get("overall"),
                        "audio": qc["report"]["m5_checks"]["audio_stream"]}
        visual = run_stage("visual_qc", stage_visual_qc, project, slug)
        stages["visual_qc"] = {
            "state": visual["state"], "gate_light": visual.get("gate_light"),
            "receipt": "receipts/visual-gate.json",
            "contact_sheet": visual.get("contact_sheet"),
        }
        review = run_stage("human_review_package", stage_review, project, slug, qc,
                           bundle=stages.get("bundle"))

    run = {
        "schema": RUN_SCHEMA,
        "project": relative_label(project),
        "stages": stages,
        "stage_timings_seconds": timings,
        "production_ready": False,
        "copy_review_required_for_render": require_copy_review,
        **({"shared_copy_id": reviewed_copy["shared_copy_id"], "copy_sha256": reviewed_copy["copy_sha256"]}
           if reviewed_copy and reviewed_copy.get("shared_copy_id") else {}),
        "human_review": "PENDING_FOUNDER_REVIEW" if review else "NOT_RUN",
    }
    _write_json(project / "receipts" / "m5-run.json", run)
    return run


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    from contentops.media.checkout_guard import DirtyCheckoutError
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", help="project directory, e.g. projects/m5-easel-pin")
    parser.add_argument("--check-pronunciation", action="store_true",
                        help="list local review fingerprints without signing or producing")
    parser.add_argument("--skip-compose", action="store_true")
    parser.add_argument("--narration-provider", default=None,
                        choices=("sapi", "existing", "minimax"),
                        help="sapi = offline Windows voice (compatibility/diagnostic); "
                             "existing = reuse audio bound to this script by a receipt; "
                             "minimax = official M Plan Speech Provider, with an explicit voice ID. "
                             "Any other provider is refused, never silently replaced")
    parser.add_argument("--narration-audio", default=None,
                        help="with --narration-provider existing: the audio file to reuse")
    parser.add_argument("--narration-receipt", default=None,
                        help="with --narration-provider existing: a prior narration.json "
                             "carrying text_sha256 and per-line timings")
    parser.add_argument("--narration-voice", default=None,
                        help="MiniMax voice ID; use founder_primary_v1 only after current availability is verified")
    parser.add_argument("--narration-model", default="speech-2.8-hd")
    parser.add_argument("--temporary-narration-voice", action="store_true",
                        help="label a named ordinary MiniMax system voice as an audition, never as the clone")
    parser.add_argument("--cost-budget-cny", type=float, default=0.0,
                        help="task-level CNY ceiling; current M5 MiniMax path allows included-plan-only calls")
    parser.add_argument("--avatar-provider", choices=("minimax-h3",), default=None,
                        help="optional registered-asset MiniMax H3 intro/outro generation")
    parser.add_argument("--avatar-assets-dir", default=None,
                        help="local-only asset root containing asset-manifest.json; defaults to ./assert")
    parser.add_argument("--avatar-quota-budget", default=None,
                        help="explicit included-subscription weekly quota budget for H3 tasks")
    parser.add_argument("--avatar-intro-line", default=None,
                        help="short Mandarin digital presenter intro line")
    parser.add_argument("--avatar-outro-line", default=None,
                        help="short Mandarin digital presenter outro line")
    parser.add_argument("--avatar-intro-video", default=None,
                        help="reuse a real H3 intro MP4 only with its adjacent provider receipt")
    parser.add_argument("--avatar-outro-video", default=None,
                        help="reuse a real H3 outro MP4 only with its adjacent provider receipt")
    parser.add_argument("--rerender-shot", action="append", default=[], metavar="PLACEMENT_ID",
                        help="force only selected Huashu placement renders; other shots use their verified cache")
    parser.add_argument("--assets", default=None,
                        help="explicit user-selected image/video folder; imported files are "
                             "local-preview-only and do not grant distribution or evidence rights")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    project = Path(args.project)
    if not project.is_absolute():
        # ``projects/_local/<slug>`` may have moved to the external output
        # root; ``resolve_project`` redirects that short form when it is
        # there and otherwise resolves against the repository exactly as
        # before.
        from contentops.paths import resolve_project

        project = resolve_project(args.project)
    if args.check_pronunciation:
        try:
            previous = _read_json_or_none(Path(args.narration_receipt)) if args.narration_receipt else None
            material = _pronunciation_review_material(
                _load_script(project), args.narration_audio,
                previous.get("lines") if isinstance(previous, dict) else None)
        except (M5Blocked, ValueError, OSError, KeyError, TypeError, AttributeError):
            print(json.dumps({"state": "PRONUNCIATION_INPUT_BLOCKED"}))
            return 4
        print(json.dumps({"state": "NEEDS_HUMAN" if material else "NOT_REQUESTED",
                          "review_material": material, "production_ready": False}))
        return 0
    try:
        run = build(project, skip_compose=args.skip_compose,
                    narration_provider=args.narration_provider,
                    narration_audio=(Path(args.narration_audio)
                                     if args.narration_audio else None),
                    narration_receipt=(Path(args.narration_receipt)
                                       if args.narration_receipt else None),
                    narration_voice=args.narration_voice,
                    narration_model=args.narration_model,
                    temporary_voice=args.temporary_narration_voice,
                    cost_budget_cny=args.cost_budget_cny,
                    assets_dir=(Path(args.assets).expanduser().resolve()
                                if args.assets else None),
                    avatar_provider=args.avatar_provider,
                    avatar_assets_dir=(Path(args.avatar_assets_dir).expanduser().resolve()
                                       if args.avatar_assets_dir else None),
                    avatar_quota_budget=args.avatar_quota_budget,
                    avatar_intro_line=args.avatar_intro_line,
                    avatar_outro_line=args.avatar_outro_line,
                    avatar_intro_video=(Path(args.avatar_intro_video).expanduser().resolve()
                                        if args.avatar_intro_video else None),
                    avatar_outro_video=(Path(args.avatar_outro_video).expanduser().resolve()
                                        if args.avatar_outro_video else None),
                    rerender_shots=tuple(args.rerender_shot))
    except M5Blocked as exc:
        result = {"ok": False, "state": "BLOCKED", "reason": str(exc)}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 4
    except DirtyCheckoutError as exc:
        result = {"ok": False, "state": "BLOCKED", "reason": str(exc),
                  "reason_code": exc.state.get("reason")}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 4
    if args.json:
        print(json.dumps(run, ensure_ascii=False, indent=2))
    else:
        print(f"project          {run['project']}")
        for name, stage in run["stages"].items():
            print(f"  {name:12} {json.dumps(stage, ensure_ascii=False)[:90]}")
        print(f"  production_ready {run['production_ready']}  ({run['human_review']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
