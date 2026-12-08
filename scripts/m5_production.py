#!/usr/bin/env python3
"""Run the M5 production chain for one project and write a receipt per stage.

The chain is deliberately narrow and refuses rather than improvises:

    sources → claims → script → narration → subtitles → storyboard → compose → QC → visual QC → review

Facts come from `project.yaml` source refs and are verified against quotes in
`script/claims.json`. Narration uses the MiniMax M Plan Speech
Provider (`minimax_native`), receipt-bound `existing` audio, or explicit test-only `--mock-tts`.
MiniMax is never replaced by SAPI/edge-tts after a failure. Everything else reuses the
existing MediaManifest-era storyboard contract, HyperFrames/Manim engine router and QC.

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
import wave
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
SILENCE_SECONDS = 0.04


class M5Blocked(RuntimeError):
    """A stage refused to continue; the run records the reason."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _load_design_tokens_doc() -> Dict[str, Any]:
    path = ROOT / "config" / "design_tokens.json"
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _select_motion_backend(shot: Dict[str, Any], default: Optional[str], *,
                           account_dna: Optional[Mapping[str, Any]] = None,
                           beat_type: Optional[str] = None) -> Optional[str]:
    """Resolve active engine ID strictly via EngineRouter + config/engine_registry.json."""
    from contentops.media.engine_router import EngineRouteError, EngineRouter

    explicit = shot.get("engine_id") or shot.get("motion_backend") or shot.get("backend") or default
    router = EngineRouter()
    if account_dna is not None:
        try:
            routed = router.resolve_engine(
                account_dna,
                beat_type=beat_type,
                explicit_engine=str(explicit).strip() if explicit else None,
            )
            return str(routed["engine_id"])
        except EngineRouteError as exc:
            raise M5Blocked(str(exc)) from None
    if explicit is None:
        return None
    req = str(explicit).strip()
    try:
        entry = router.get_engine(req)
    except EngineRouteError as exc:
        raise M5Blocked(f"unsupported motion backend {req!r}: {exc.detail}") from None
    if entry.get("status") != "active":
        raise M5Blocked(
            f"deprecated motion engine {req!r} is forbidden (superseded by {entry.get('superseded_by')!r})"
        )
    return req


def _apply_clip_overlay(project: Path, auto_plan: Dict[str, Any],
                        narration_lines: Sequence[Dict[str, Any]]) -> List[str]:
    """Replace selected Huashu shots with ready clip shots from an overlay.

    The overlay is written by ``scripts/plan_motion.py --materialize`` and names
    only the shots that have an honest, contract-valid clip spec. Every other
    shot keeps the Huashu spec just authored from the measured narration.
    Returns the placements switched to a clip backend.
    """
    from contentops.media.animation_backend import CLIP_BACKENDS

    overlay_path = project / "motion" / "orchestrated-plan.json"
    if not overlay_path.is_file():
        return []
    try:
        overlay = json.loads(overlay_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise M5Blocked(f"motion clip overlay invalid: {exc}") from None
    if overlay.get("schema") != "contentops.m5-motion-overlay/v1":
        raise M5Blocked("motion clip overlay has an unsupported schema")
    by_placement = {str(row.get("placement_id")): row
                    for row in overlay.get("shots") or [] if isinstance(row, dict)}
    timings = {str(row.get("line_id")): row for row in narration_lines}
    switched: List[str] = []
    for shot in auto_plan.get("shots") or []:
        if not isinstance(shot, dict):
            continue
        placement = str(shot.get("placement_id") or "")
        row = by_placement.get(placement)
        if row is None:
            continue
        backend = str(row.get("backend") or "")
        if backend not in CLIP_BACKENDS:
            raise M5Blocked(f"{placement}: clip overlay backend {backend!r} unsupported")
        spec = str(row.get("spec") or "").strip()
        spec_path = (project / spec).resolve()
        try:
            spec_path.relative_to(project.resolve())
        except ValueError:
            raise M5Blocked(f"{placement}: overlay spec escapes the project") from None
        if not spec_path.is_file():
            raise M5Blocked(f"{placement}: overlay spec is missing: {spec}")
        try:
            spec_doc = json.loads(spec_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise M5Blocked(f"{placement}: overlay spec invalid: {exc}") from None
        if str(spec_doc.get("backend") or "") != backend:
            raise M5Blocked(f"{placement}: overlay spec backend disagrees with assignment")
        # A clip shot is silent; its on-screen duration follows the measured
        # narration slot, clamped to the clip renderer's 2-8s contract.
        measured = float((timings.get(placement) or {}).get("duration") or 0.0)
        if measured <= 0:
            raise M5Blocked(f"{placement}: clip overlay needs a measured narration duration")
        duration = min(8.0, max(2.0, measured))
        spec_doc["duration_s"] = duration
        spec_path.write_text(json.dumps(spec_doc, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
        shot["backend"] = backend
        shot["motion_backend"] = backend
        shot["asset_id"] = str(row.get("asset_id") or f"orch-{placement}")
        shot["spec"] = spec
        shot["duration_s"] = duration
        switched.append(placement)
    return switched


def _enforce_orchestration(project: Path, shots: List[Dict[str, Any]],
                           shot_plan: Optional[Dict[str, Any]] = None) -> None:
    """Honour a *materialized* hybrid plan; ignore a planning-only receipt.

    ``scripts/plan_motion.py`` writes two kinds of record:

    * a planning receipt (``materialized: false``) -- advice only. It must never
      block the ordinary Huashu auto-plan, which is the default render path.
    * a materialized shot plan (``materialized: true``) -- the operator explicitly
      pointed ``motion.shot_plan`` at it. There, every assigned backend is
      load-bearing and a mismatch is BLOCKED, not degraded (AGENTS.md rule 7).

    That distinction is what makes hybrid planning safe to run before a normal
    production: merely planning a shot cannot change or break the render.
    """
    receipt_path = project / "receipts" / "motion-orchestration.json"
    if not receipt_path.is_file():
        return
    try:
        orchestration = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise M5Blocked(f"motion orchestration receipt invalid: {exc}") from None
    if orchestration.get("schema") != "contentops.animation-orchestration/v1":
        raise M5Blocked("motion orchestration receipt has an unsupported schema")
    # A planning-only receipt is advice. The auto-plan cannot satisfy it, and it
    # is not supposed to; block only when the operator opted into a materialized
    # shot plan. This is the guard that keeps `plan_motion.py` harmless by default.
    materialized = orchestration.get("materialized") is True or bool(
        (shot_plan or {}).get("orchestrated"))
    if not materialized:
        return
    assigned = {str(row.get("placement_id")): str(row.get("backend"))
                for row in orchestration.get("assignments") or []
                if isinstance(row, dict) and row.get("placement_id")}
    if not assigned:
        raise M5Blocked("motion orchestration receipt has no assignments")
    from contentops.media.animation_backend import HUASHU_BACKENDS

    def family(value: str) -> str:
        # Both Huashu names go through the same M5 adapter; choosing the motion
        # variant over the art variant is not a skill change.
        return "huashu" if value in HUASHU_BACKENDS else value

    # Enforce only what was actually materialized. A planning assignment that
    # had no honest clip spec stays on Huashu by design; enforcing it would
    # block the very run the overlay is meant to improve.
    overlay_path = project / "motion" / "orchestrated-plan.json"
    if overlay_path.is_file():
        try:
            overlay_doc = json.loads(overlay_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise M5Blocked(f"motion clip overlay invalid: {exc}") from None
        if overlay_doc.get("schema") == "contentops.m5-motion-overlay/v1":
            assigned = {str(row.get("placement_id")): str(row.get("backend"))
                        for row in overlay_doc.get("shots") or []
                        if isinstance(row, dict) and row.get("placement_id")}

    for shot in shots:
        if not isinstance(shot, dict):
            continue
        placement = str(shot.get("placement_id") or shot.get("id") or "")
        expected = assigned.get(placement)
        if expected is None:
            continue  # a shot the orchestrator did not plan is left to normal selection
        actual = str(shot.get("motion_backend") or shot.get("backend") or "")
        if actual and family(actual) != family(expected):
            raise M5Blocked(
                f"{placement}: shot backend {actual!r} contradicts orchestration {expected!r}")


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
    env_voice = os.environ.get("MINIMAX_VOICE_ID", "").strip()
    hint = str(voice.get("provider_hint") or "").strip()
    if not hint:
        return {"provider": None, "voice": env_voice or None, "model": None}
    provider, _, model = hint.partition("/")
    provider = provider.strip().casefold()
    if provider in {"minimax_m_plan", "minimax", "minimax-speech", "minimax_native"}:
        configured_voice = str(
            env_voice or voice.get("voice_id") or voice.get("voice_alias") or ""
        ).strip() or None
        return {
            "provider": "minimax_native",
            "voice": configured_voice,
            "model": model.strip() or "speech-2.8-hd",
        }
    return {"provider": provider, "voice": env_voice or None, "model": model.strip() or None}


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
            from contentops.media.media_use_adapter import MediaUseAdapter, MediaUseAuthorization
        except ImportError as exc:
            raise M5Blocked(
                "media-use adapter is not installed; PR #64 must be integrated before "
                "an enabled M5 media_use stage can run"
            ) from exc
        adapter = MediaUseAdapter()
    else:
        from contentops.media.media_use_adapter import MediaUseAuthorization

    # Index existing project-local files before choosing candidates. The same
    # reviewed adapter does this offline; no manual media-use CLI pre-step needed.
    if todo:
        try:
            adapter.adopt(project_dir=project)
        except Exception as exc:
            code = getattr(exc, "code", type(exc).__name__)
            raise M5Blocked(f"media-use local adopt failed ({code}): {exc}") from exc

    media_cfg = config.get("media_use") or {}
    allow_network = bool(media_cfg.get("allow_network", False))
    allow_cross_project = bool(media_cfg.get("allow_cross_project", False))
    auth = MediaUseAuthorization(
        allow_network=allow_network,
        allow_cross_project_reuse=allow_cross_project,
    )

    discovered: Dict[str, Dict[str, Any]] = {}
    audio: Dict[str, Any] = {"bgm": None, "sfx": []}
    imported_ids: Dict[str, str] = {}
    for asset_id, kind, intent, rights_info, volume, at in todo:
        license_name = rights_info["license_id"]
        attribution = rights_info["attribution"]
        try:
            resolved = adapter.resolve(kind, intent, project_dir=project, authorization=auth)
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
        "schema": "contentops.m5-media-use/v1",
        "mode": "authorized-network" if allow_network else "local-only",
        "network": allow_network,
        "paid": False,
        "cross_project": allow_cross_project,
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


def _effective_visual_template(
    beat_payload: Mapping[str, Any],
    *,
    engine_id: str = "hyperframes",
    beat_type: str = "",
    explicit_visual_tpl: str = "",
) -> str:
    """Resolve concrete visual template name, keeping HOOK_FULL/KINETIC_CALLOUT/SLOT_MATRIX/LIVE_WORKFLOW out of legacy collapse."""
    bt = str(beat_type or beat_payload.get("beat_type") or "").strip()
    explicit = str(explicit_visual_tpl or beat_payload.get("visual_beat_template") or "").strip()
    if engine_id == "manim":
        return explicit or bt
    if bt == "slot_matrix" or beat_payload.get("slot_matrix"):
        return explicit or "SLOT_MATRIX"
    if bt == "live_workflow" or beat_payload.get("live_workflow"):
        return explicit or "LIVE_WORKFLOW"
    has_hero = beat_payload.get("counter_to") is not None or beat_payload.get("hero_value") is not None or bool(beat_payload.get("hero_stat"))
    if bt == "hook_card" and (not explicit or explicit == "CONCEPT_CARD"):
        return "HOOK_FULL"
    if bt in ("kinetic_caption", "insight_cards") and has_hero and (not explicit or explicit == "CONCEPT_CARD"):
        return "KINETIC_CALLOUT"
    if explicit:
        return explicit
    return bt


def stage_motion(project: Path, config: Dict[str, Any], script: Dict[str, Any], *,
                 require_copy_review: bool,
                 narration: Optional[Dict[str, Any]] = None,
                 rerender_shots: Optional[tuple[str, ...]] = None,
                 style_preset_doc: Optional[Dict[str, Any]] = None,
                 reference_routing: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Route and render scene beats via `EngineRouter` + `BaseSceneEngine`."""
    from contentops.media.engine_router import EngineRouteError, EngineRouter
    from contentops.media.scene_engine import (
        BeatSpec,
        EngineRenderError,
        EngineUnavailableError,
        MAX_MANIM_STATIC_SUB_BEAT_MS,
        RenderedClip,
        build_manim_sub_beats,
        get_scene_engine,
        validate_manim_sub_beats,
    )
    from contentops.media.style_preset import build_style_plan

    motion = config.get("motion") or {}
    if not isinstance(motion, dict):
        motion = {}
    account_id = str(config.get("account_slug") or config.get("account_id") or "").strip()
    router = EngineRouter()
    account_dna: Optional[Dict[str, Any]] = None
    if account_id:
        try:
            account_dna = router.load_account_dna(account_id)
            policy_failures = router.validate_engine_policy(account_dna)
            if policy_failures:
                raise M5Blocked(f"invalid engine_policy for {account_id}: {'; '.join(policy_failures)}")
        except EngineRouteError as exc:
            raise M5Blocked(str(exc)) from None

    explicit_backend = motion.get("engine_id") or motion.get("backend")
    if explicit_backend is not None:
        _select_motion_backend({}, str(explicit_backend), account_dna=account_dna)

    plan_arg = str(motion.get("shot_plan") or "").strip()
    if not account_dna and not explicit_backend and not plan_arg:
        if rerender_shots:
            raise M5Blocked("cannot re-render a motion placement: no active engine configured")
        _write_json(project / "receipts" / "motion-stage.json", {
            "schema": "contentops.m5-motion-stage/v1",
            "backend": None,
            "state": "NOT_CONFIGURED",
            "script_sha256": _payload_sha256(script),
            "shots": [],
            "production_ready": False,
        })
        return {"state": "NOT_CONFIGURED", "shots": 0}

    style_plan: Optional[Dict[str, Any]] = None
    style_by_id: Dict[str, Dict[str, Any]] = {}
    routing_meta = dict(reference_routing or {})
    if style_preset_doc:
        style_plan = build_style_plan(script, style_preset_doc, account_dna=account_dna)
    elif routing_meta.get("reference_source") or routing_meta.get("template_pack") or routing_meta.get("style_preset"):
        style_plan = {
            "schema": "contentops.style-plan/v1",
            "preset_name": None,
            "beats": [],
        }
    if style_plan is not None:
        if routing_meta:
            style_plan["account_slug"] = account_id or routing_meta.get("account_slug")
            style_plan["preset_path"] = routing_meta.get("style_preset") or style_plan.get("preset_path")
            style_plan["reference_source"] = routing_meta.get("reference_source")
            style_plan["reference_source_tier"] = routing_meta.get("reference_source_tier")
            style_plan["style_preset_tier"] = routing_meta.get("style_preset_tier")
            style_plan["template_pack"] = routing_meta.get("template_pack")
            style_plan["template_pack_tier"] = routing_meta.get("template_pack_tier")
            style_plan["override_hierarchy"] = routing_meta.get("override_hierarchy") or "cli > brief.json > account_dna.reference_profile"
            style_plan["override_tiers"] = routing_meta.get("override_tiers") or {}
            if routing_meta.get("resolution_trace"):
                style_plan["resolution_trace"] = routing_meta["resolution_trace"]
        _write_json(project / "receipts" / "style-plan.json", style_plan)
        style_by_id = {str(b.get("id") or ""): b for b in (style_plan.get("beats") or []) if b.get("id")}

    semantic_lines = list(script.get("lines") or [])
    lines_by_segment = {str(row.get("id") or ""): dict(row) for row in semantic_lines}
    visual_plan = script.get("visual_shots")
    if visual_plan is None:
        line_by_id = {str(row.get("id")): dict(row) for row in semantic_lines}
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

    if plan_arg:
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
        shots = list(plan.get("shots") or []) if isinstance(plan, dict) else []
        if not shots:
            raise M5Blocked("motion shot plan must contain a non-empty shots list")
        _enforce_orchestration(project, shots, plan if isinstance(plan, dict) else None)
    else:
        # Derive Beat routing items automatically from script + narration timings
        shots = []
        policy = ((account_dna or {}).get("render") or {}).get("engine_policy") or {}
        routing_map = dict(policy.get("beat_routing") or {})
        default_slot = (
            "tech_demo_pip" if "tech_demo_pip" in routing_map
            else next(iter(routing_map), "tech_demo_pip")
        )
        nar_lines = list((narration or {}).get("lines") or [])
        dur_by_seg: Dict[str, float] = {}
        start_by_seg: Dict[str, float] = {}
        for idx, nr in enumerate(nar_lines):
            lid = str(nr.get("line_id") or (semantic_lines[idx].get("id") if idx < len(semantic_lines) else ""))
            if lid:
                start_s = float(nr.get("start") or 0.0)
                if idx + 1 < len(nar_lines) and nar_lines[idx + 1].get("start") is not None:
                    span_s = float(nar_lines[idx + 1].get("start") or 0.0) - start_s
                else:
                    span_s = float(nr.get("duration") or 2.0)
                dur_by_seg[lid] = max(0.5, round(span_s, 3))
                start_by_seg[lid] = start_s
        for pid, line in line_by_id.items():
            seg_id = str(line.get("segment_id") or pid)
            styled = style_by_id.get(seg_id) or style_by_id.get(pid) or {}
            btype = str(
                line.get("capability_slot")
                or line.get("beat_type")
                or styled.get("beat_type")
                or default_slot
            )
            # Map HyperFrames visual templates & Manim slots onto EngineRouter capability slot names cleanly
            kinetic_slot = "kinetic_caption" if "kinetic_caption" in routing_map else "ui_callout"
            slot_map = {
                "HOOK_FULL": "hook_card",
                "EVIDENCE_STAGE": "ui_callout",
                "PIP_OVERLAY": "tech_demo_pip",
                "CONCEPT_CARD": "insight_cards",
                "KINETIC_CALLOUT": kinetic_slot,
                "SLOT_MATRIX": "slot_matrix",
                "LIVE_WORKFLOW": "live_workflow",
                "CYCLE_GRAPH": "cycle_graph",
                "FORMULA_DERIVATION": "formula_derivation",
                "FORMULA_FOCUS": "formula_derivation",
                "ALGORITHM_DIAGRAM": "algorithm_diagram",
                "MATH_GRAPH": "math_graph",
                "MATH_FORMULA_REVEAL": "math_formula_reveal",
                "ATTENTION_MATRIX_FLOW": "attention_matrix_flow",
            }
            routed_slot = slot_map.get(btype.upper(), btype)
            if routed_slot not in routing_map:
                routed_slot = default_slot
            shots.append({
                "placement_id": pid,
                "asset_id": str(line.get("motion_asset_id") or f"scene-{pid}"),
                "source_asset_id": str(line.get("asset_id") or ""),
                "segment_id": seg_id,
                "beat_type": routed_slot,
                "visual_beat_template": btype,
                "start_ms": int(round(start_by_seg.get(seg_id, 0.0) * 1000)),
                "duration_s": dur_by_seg.get(seg_id, float(line.get("duration_s") or 3.0)),
                "headline": line.get("headline") or line.get("caption") or line.get("narration") or "",
                "chapter_boundary": bool(line.get("chapter_boundary", False)),
            })

    if len(shots) != len(line_by_id):
        raise M5Blocked("motion shot count must match the planned visual placements")

    script_assets_path = project / "script" / "assets.json"
    if not script_assets_path.exists():
        _write_json(script_assets_path, {"schema": "contentops.m5-script-assets/v1", "assets": {}})

    rerender_set = {str(v).strip() for v in (rerender_shots or ()) if str(v).strip()}
    planned_placements = {str(r.get("placement_id") or r.get("id") or "") for r in shots if isinstance(r, dict)}
    unknown_rerenders = sorted(rerender_set - planned_placements)
    if unknown_rerenders:
        raise M5Blocked("unknown motion placement requested for re-render: " + ", ".join(unknown_rerenders))

    design_tokens = _load_design_tokens_doc()
    wt_doc = _read_json_or_none(project / "assets" / "voice" / "word_timestamps.json")
    audio_wav = project / "assets" / "voice" / "narration.wav"
    assets_doc = _read_json_or_none(project / "sources" / "assets.json") or {}
    source_media_by_id = {
        str(row.get("id")): (
            row.get("repo_path")
            or row.get("file")
            or row.get("path")
            or row.get("origin")
            or ""
        )
        for row in (assets_doc.get("assets") or [])
        if isinstance(row, dict) and row.get("id")
    }

    current_script_sha = _payload_sha256(script)
    prev_routing_doc = _read_json_or_none(project / "receipts" / "engine_routing.json") or {}
    prev_routing_by_id = (
        {
            str(b.get("beat_id")): b
            for b in (prev_routing_doc.get("beats") or [])
            if isinstance(b, dict) and b.get("beat_id")
        }
        if prev_routing_doc.get("script_sha256") == current_script_sha
        else {}
    )
    prev_sa_doc = _read_json_or_none(script_assets_path) or {}
    prev_assets_map = prev_sa_doc.get("assets") if isinstance(prev_sa_doc.get("assets"), dict) else {}

    routing_records: List[Dict[str, Any]] = []
    results: List[Dict[str, Any]] = []
    seen_placements: set[str] = set()
    cursor_ms = 0
    mode = "REVIEW" if require_copy_review else "AUTO"
    dry_run_motion = bool(config.get("dry_run_motion") or motion.get("dry_run"))

    resolved_routes: Dict[str, tuple[str, str]] = {}
    for s_row in shots:
        if not isinstance(s_row, dict):
            continue
        pid = str(s_row.get("placement_id") or s_row.get("id") or "")
        bt = str(s_row.get("beat_type") or "tech_demo_pip")
        shot_exp = s_row.get("engine_id") or s_row.get("motion_backend") or s_row.get("backend")
        try:
            if account_dna is not None:
                routing_keys = ((account_dna.get("render") or {}).get("engine_policy") or {}).get("beat_routing", {})
                ri = router.resolve_engine(
                    account_dna,
                    beat_type=bt if shot_exp is None or bt in routing_keys else None,
                    explicit_engine=str(shot_exp).strip() if shot_exp else None,
                )
                resolved_routes[pid] = (str(ri["engine_id"]), str(ri.get("adapter_script") or ""))
            else:
                exp = shot_exp or explicit_backend
                eid = str(_select_motion_backend(s_row, exp))
                resolved_routes[pid] = (eid, str(router.get_engine(eid).get("adapter_script") or ""))
        except (EngineRouteError, Exception) as exc:
            if isinstance(exc, M5Blocked):
                raise
            raise M5Blocked(str(exc)) from None

    theme = (
        str(config.get("theme") or "").strip()
        or str(routing_meta.get("theme") or "").strip()
        or str(((style_preset_doc or {}).get("visual_tokens") or {}).get("theme") or "").strip()
        or str(((design_tokens.get("account_overrides") or {}).get(account_id) or {}).get("default_theme") or "").strip()
        or None
    )

    multi_engine_cut = (
        len({eng for eng, _ in resolved_routes.values()}) > 1
        or any(eng == "manim" for eng, _ in resolved_routes.values())
        or any(
            bool((s_row.get("custom_scene") or line_by_id[str(s_row.get("placement_id") or s_row.get("id") or "")].get("custom_scene")))
            for s_row in shots
            if isinstance(s_row, dict)
        )
    )

    prepared_beats: List[Dict[str, Any]] = []
    for shot in shots:
        if not isinstance(shot, dict):
            raise M5Blocked("motion shot entries must be objects")
        placement_id = str(shot.get("placement_id") or shot.get("id") or "")
        asset_id = str(shot.get("asset_id") or placement_id)
        if not placement_id or placement_id not in line_by_id:
            raise M5Blocked(f"motion placement does not map to an M5 line: {placement_id!r}")
        if placement_id in seen_placements:
            raise M5Blocked(f"duplicate motion placement: {placement_id}")
        seen_placements.add(placement_id)

        line = line_by_id[placement_id]
        beat_type = str(shot.get("beat_type") or "tech_demo_pip")
        engine_id, adapter_script = resolved_routes[placement_id]

        start_ms = int(shot.get("start_ms") if shot.get("start_ms") is not None else cursor_ms)
        dur_ms = max(400, int(round(float(shot.get("duration_s") or 3.0) * 1000)))
        end_ms = start_ms + dur_ms
        cursor_ms = end_ms

        src_asset_id = str(shot.get("source_asset_id") or line.get("asset_id") or "")
        explicit_media_rel = str(shot.get("media_path") or line.get("media_path") or "")
        fallback_media_rel = str(source_media_by_id.get(src_asset_id) or "")
        if fallback_media_rel and Path(fallback_media_rel).suffix.lower() not in {
            ".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".webm",
        }:
            fallback_media_rel = ""
        media_rel = explicit_media_rel or fallback_media_rel
        extra_manim_keys = (
            "steps", "nodes", "edges", "events", "layout", "loop_counter",
            "tex", "tex_parts", "formula_steps", "focus_terms", "annotations",
            "terms", "variables", "tokens", "matrix", "labels", "series", "curves",
            "definition_source", "title", "kicker", "summary", "subtitle",
            "custom_scene", "scene_class", "custom_props",
            "slot_matrix", "live_workflow",
            "hero_stat", "hero_label", "pill_label", "icon", "bars",
            "compare_labels", "gauge_label", "gauge_formula", "status_tone",
        )
        beat_payload = {
            "tag": str(shot.get("tag") or line.get("tag") or "实测"),
            "headline": str(shot.get("headline") or line.get("headline") or line.get("caption") or line.get("narration") or placement_id),
            "summary": str(shot.get("summary") or line.get("narration") or ""),
            **({"media_path": media_rel} if media_rel else {}),
            **({"media_fit": shot.get("media_fit") or line.get("media_fit")} if (shot.get("media_fit") or line.get("media_fit")) else {}),
            **({"media_label": shot.get("media_label") or line.get("media_label")} if (shot.get("media_label") or line.get("media_label")) else {}),
            **({"points": shot.get("points") or line.get("points")} if (shot.get("points") or line.get("points")) else {}),
            **({"strike_value": shot.get("strike_value") or line.get("strike_value"), "new_value": shot.get("new_value") or line.get("new_value"), **({"unit": shot.get("unit") or line.get("unit")} if (shot.get("unit") or line.get("unit")) else {})} if (shot.get("strike_value") or line.get("strike_value")) else {}),
            **({"counter_to": shot.get("counter_to") or line.get("counter_to"), **({"unit": shot.get("unit") or line.get("unit")} if (shot.get("unit") or line.get("unit")) else {})} if (shot.get("counter_to") is not None or line.get("counter_to") is not None) else {}),
            **({"focus_zoom": shot.get("focus_zoom") or line.get("focus_zoom")} if (shot.get("focus_zoom") or line.get("focus_zoom")) else {}),
            **({"highlight_sweep": shot.get("highlight_sweep") or line.get("highlight_sweep")} if (shot.get("highlight_sweep") or line.get("highlight_sweep")) else {}),
            **({"highlight_box": shot.get("highlight_box") or line.get("highlight_box")} if (shot.get("highlight_box") or line.get("highlight_box")) else {}),
            **({"pips": shot.get("pips") or line.get("pips")} if (shot.get("pips") or line.get("pips")) else {}),
            **{
                k: (shot.get(k) if shot.get(k) is not None else line.get(k))
                for k in (*extra_manim_keys, "sub_beats")
                if (shot.get(k) is not None or line.get(k) is not None)
            },
        }
        if custom_scene_ref := str(beat_payload.get("custom_scene") or "").strip():
            try:
                bespoke_info = router.resolve_bespoke_scene(
                    project,
                    custom_scene_ref,
                    account_or_dna=account_dna,
                    beat_type=beat_type,
                    explicit_engine=engine_id,
                )
                beat_payload["custom_scene"] = bespoke_info["registry_key"]
                bespoke_entry_path = Path(bespoke_info["entry_path"])
                bespoke_digest = _sha256(bespoke_entry_path) if bespoke_entry_path.is_file() else ""
            except EngineRouteError as exc:
                raise M5Blocked(str(exc)) from None
        else:
            bespoke_digest = ""
        if engine_id == "manim" and dur_ms > MAX_MANIM_STATIC_SUB_BEAT_MS and not beat_payload.get("custom_scene"):
            max_interval_ms = 3000
            if style_preset_doc:
                p_max_s = float((style_preset_doc.get("pacing") or {}).get("max_static_sec") or 3.0)
                max_interval_ms = max(2500, min(3500, int(round(p_max_s * 1000))))
            if not beat_payload.get("sub_beats"):
                beat_payload["sub_beats"] = build_manim_sub_beats(dur_ms, beat_payload, max_interval_ms=max_interval_ms)
            try:
                beat_payload["sub_beats"] = validate_manim_sub_beats(dur_ms, beat_payload.get("sub_beats"))
            except EngineRenderError as exc:
                raise M5Blocked(f"manim sub_beats planning failed for {placement_id}: {exc}") from None
        active_pack_id = str(
            shot.get("template_pack")
            or line.get("template_pack")
            or routing_meta.get("template_pack")
            or ""
        ).strip()
        explicit_visual_tpl = str(shot.get("visual_beat_template") or line.get("visual_beat_template") or "").strip()
        effective_visual_template = _effective_visual_template(
            beat_payload,
            engine_id=engine_id,
            beat_type=beat_type,
            explicit_visual_tpl=explicit_visual_tpl,
        )
        beat_spec = BeatSpec(
            beat_id=placement_id,
            start_ms=start_ms,
            end_ms=end_ms,
            duration_ms=dur_ms,
            beat_type=effective_visual_template,
            payload=beat_payload,
            trigger_keyword=shot.get("trigger_keyword") or line.get("trigger_keyword"),
            transition="fade" if shot.get("chapter_boundary") else "hard_cut",
            transition_duration_s=0.18 if shot.get("chapter_boundary") else 0.0,
            chapter_boundary=bool(shot.get("chapter_boundary", False)),
        )
        prepared_beats.append({
            "shot": shot,
            "line": line,
            "placement_id": placement_id,
            "asset_id": asset_id,
            "beat_type": beat_type,
            "engine_id": engine_id,
            "adapter_script": adapter_script,
            "start_ms": start_ms,
            "dur_ms": dur_ms,
            "end_ms": end_ms,
            "src_asset_id": src_asset_id,
            "media_rel": media_rel,
            "active_pack_id": active_pack_id,
            "custom_scene": str(beat_payload.get("custom_scene") or ""),
            "bespoke_digest": bespoke_digest,
            "beat_spec": beat_spec,
        })

    total_beats = len(prepared_beats)
    episode_duration_ms = max((item["end_ms"] for item in prepared_beats), default=0)
    master_out = project / "work" / "hyperframes" / "episode-master.mp4"
    continuous_hyperframes = (
        not multi_engine_cut
        and not rerender_set
        and total_beats > 0
        and all(item["engine_id"] == "hyperframes" for item in prepared_beats)
    )
    render_mode = "continuous_episode" if continuous_hyperframes else "per_beat"

    if continuous_hyperframes:
        hf_engine = get_scene_engine("hyperframes")
        beat_specs = [item["beat_spec"] for item in prepared_beats]
        shared_pack = next((item["active_pack_id"] for item in prepared_beats if item["active_pack_id"]), "")
        has_project_media = any(
            item["media_rel"]
            and not Path(item["media_rel"]).is_absolute()
            and (project / item["media_rel"]).exists()
            for item in prepared_beats
        )
        ep_ctx: Dict[str, Any] = {
            "project": project,
            "account_slug": account_id or "x-superplay-1024",
            "asset_base_dir": project if has_project_media else ROOT,
            "word_timestamps_doc": wt_doc,
            "audio_path": audio_wav if audio_wav.is_file() else None,
            "caption_highlights": list(script.get("caption_highlights") or []),
            "quality": str(motion.get("quality") or "draft"),
            "skip_render": dry_run_motion,
            "embed_captions": True,
            "purpose": "production",
            **({"theme": theme} if theme else {}),
            **({"template_pack": shared_pack} if shared_pack else {}),
        }
        try:
            ep_receipt = hf_engine.render_episode(
                beat_specs,
                design_tokens,
                work_dir=project / "work" / "hyperframes" / "episode-master",
                out_path=master_out,
                context=ep_ctx,
            )
        except EngineUnavailableError as exc:
            raise M5Blocked(f"hyperframes unavailable for continuous episode render: {exc}") from None
        except EngineRenderError as exc:
            raise M5Blocked(f"hyperframes continuous episode render failed: {exc}") from None

        master_rel_logical = _logical_path(master_out, project) or str(master_out)
        master_sha = _sha256(master_out) if (not dry_run_motion and master_out.is_file()) else ""
        try:
            master_repo_rel = master_out.resolve().relative_to(ROOT.resolve()).as_posix()
        except ValueError:
            master_repo_rel = str(master_out.resolve())

        for item in prepared_beats:
            placement_id = item["placement_id"]
            asset_id = item["asset_id"]
            shot = item["shot"]
            line = item["line"]
            beat_spec = item["beat_spec"]
            if not dry_run_motion and master_out.is_file():
                try:
                    sa_doc = json.loads(script_assets_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    sa_doc = {"schema": "contentops.m5-script-assets/v1", "assets": {}}
                sa_doc.setdefault("assets", {})[asset_id] = {
                    "asset_id": asset_id,
                    "type": "generated_hyperframes_clip",
                    "generated": True,
                    "evidence_capable": False,
                    "production_ready": False,
                    "publish_authorized": False,
                    "engine": "hyperframes",
                    "placement_id": placement_id,
                    "source_asset_id": item["src_asset_id"],
                    "displays_source_media": bool(item["media_rel"]),
                    "repo_path": master_repo_rel,
                    "file": master_rel_logical,
                    "sha256": master_sha,
                }
                _write_json(script_assets_path, sa_doc)

            routing_records.append({
                "beat_id": placement_id,
                "beat_type": item["beat_type"],
                "visual_template": str(beat_spec.beat_type),
                **({"template_pack": item["active_pack_id"]} if item["active_pack_id"] else {}),
                "engine_id": "hyperframes",
                "adapter_script": item["adapter_script"],
                "start_ms": item["start_ms"],
                "end_ms": item["end_ms"],
                "target_duration_ms": item["dur_ms"],
                "actual_duration_ms": item["dur_ms"],
                "drift_ms": 0,
                "clip_path": master_rel_logical,
                "chapter_boundary": beat_spec.chapter_boundary,
            })
            results.append({
                "placement_id": placement_id,
                "asset_id": asset_id,
                "source_asset_id": item["src_asset_id"],
                "segment_id": shot.get("segment_id", line.get("segment_id") or placement_id),
                "visual_role": shot.get("visual_role", line.get("visual_role") or "explain"),
                "evidence_ref": shot.get("evidence_ref", line.get("evidence_ref")),
                "content_point": shot.get("content_point", line.get("narration")),
                "backend": "hyperframes",
                "beat_type": item["beat_type"],
                "execution_state": "DRY_RUN" if dry_run_motion else "EXECUTED",
                "reused_render": False,
                "duration_s": round(item["dur_ms"] / 1000.0, 3),
                "clip_path": master_rel_logical,
                "visual_match": "PENDING_FRAME_REVIEW",
                "episode_master_duration_ms": int(ep_receipt.get("duration_ms") or episode_duration_ms),
            })
    else:
        if master_out.is_file():
            try:
                master_out.unlink()
            except OSError:
                pass
        for idx, item in enumerate(prepared_beats, start=1):
            shot = item["shot"]
            line = item["line"]
            placement_id = item["placement_id"]
            asset_id = item["asset_id"]
            beat_type = item["beat_type"]
            engine_id = item["engine_id"]
            adapter_script = item["adapter_script"]
            start_ms = item["start_ms"]
            dur_ms = item["dur_ms"]
            end_ms = item["end_ms"]
            src_asset_id = item["src_asset_id"]
            media_rel = item["media_rel"]
            active_pack_id = item["active_pack_id"]
            beat_spec = item["beat_spec"]

            clip_out = project / "assets" / "generated" / engine_id / f"{asset_id}.mp4"
            work_dir = project / "work" / engine_id / placement_id
            reused_render = False
            prev_row = prev_routing_by_id.get(placement_id)
            prev_asset_entry = prev_assets_map.get(asset_id) if isinstance(prev_assets_map.get(asset_id), dict) else {}
            if (
                not dry_run_motion
                and placement_id not in rerender_set
                and isinstance(prev_row, dict)
                and prev_row.get("engine_id") == engine_id
                and prev_row.get("beat_type") == beat_type
                and (
                    prev_row.get("visual_template") == beat_spec.beat_type
                    or (item["custom_scene"] and prev_row.get("visual_template") == item["custom_scene"])
                )
                and str(prev_row.get("custom_scene") or "") == item["custom_scene"]
                and str(prev_row.get("bespoke_digest") or "") == item["bespoke_digest"]
                and int(prev_row.get("target_duration_ms") or 0) == dur_ms
                and bool(prev_asset_entry.get("displays_source_media")) == bool(media_rel)
                and clip_out.is_file()
                and clip_out.stat().st_size > 1024
                and prev_asset_entry.get("sha256") == _sha256(clip_out)
            ):
                actual_dur = int(prev_row.get("actual_duration_ms") or dur_ms)
                rendered = RenderedClip(
                    beat_id=placement_id,
                    engine_id=engine_id,
                    clip_path=clip_out,
                    target_duration_ms=dur_ms,
                    actual_duration_ms=actual_dur,
                    drift_ms=actual_dur - dur_ms,
                    metadata={"reused": True},
                )
                reused_render = True
            else:
                engine = get_scene_engine(engine_id)
                try:
                    rendered = engine.render_beat(
                        beat_spec,
                        design_tokens,
                        work_dir=work_dir,
                        out_path=clip_out,
                        context={
                            "project": project,
                            "account_slug": account_id or "x-superplay-1024",
                            "asset_base_dir": project if media_rel and not Path(media_rel).is_absolute() and (project / media_rel).exists() else ROOT,
                            "word_timestamps_doc": wt_doc,
                            "audio_path": audio_wav if audio_wav.is_file() else None,
                            "caption_highlights": list(script.get("caption_highlights") or []),
                            "quality": str(motion.get("quality") or "draft"),
                            "skip_render": dry_run_motion,
                            "spec_path": shot.get("spec"),
                            "capability_slot": beat_type,
                            "asset_id": asset_id,
                            "beat_index": idx,
                            "total_beats": total_beats,
                            "episode_duration_ms": episode_duration_ms,
                            **({"theme": theme} if theme else {}),
                            "embed_captions": not multi_engine_cut,
                            "purpose": "production",
                            **({"template_pack": active_pack_id} if (engine_id == "hyperframes" and active_pack_id) else {}),
                        },
                    )
                except EngineUnavailableError as exc:
                    raise M5Blocked(f"{engine_id} unavailable for {placement_id}: {exc}") from None
                except EngineRenderError as exc:
                    raise M5Blocked(f"{engine_id} render failed for {placement_id}: {exc}") from None

            if not dry_run_motion and rendered.clip_path.is_file():
                try:
                    repo_rel = rendered.clip_path.resolve().relative_to(ROOT.resolve()).as_posix()
                except ValueError:
                    repo_rel = str(rendered.clip_path.resolve())
                try:
                    sa_doc = json.loads(script_assets_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    sa_doc = {"schema": "contentops.m5-script-assets/v1", "assets": {}}
                sa_doc.setdefault("assets", {})[asset_id] = {
                    "asset_id": asset_id,
                    "type": f"generated_{engine_id}_clip",
                    "generated": True,
                    "evidence_capable": False,
                    "production_ready": False,
                    "publish_authorized": False,
                    "engine": engine_id,
                    "placement_id": placement_id,
                    "source_asset_id": src_asset_id,
                    "displays_source_media": bool(media_rel),
                    "repo_path": repo_rel,
                    "file": _logical_path(rendered.clip_path, project) or rendered.clip_path.as_posix(),
                    "sha256": _sha256(rendered.clip_path),
                }
                _write_json(script_assets_path, sa_doc)

            used_pack_id = (rendered.metadata or {}).get("template_pack") if isinstance(rendered.metadata, dict) else None
            used_template = (rendered.metadata or {}).get("template") if isinstance(rendered.metadata, dict) else None
            routing_records.append({
                "beat_id": placement_id,
                "beat_type": beat_type,
                "visual_template": str(used_template or beat_spec.beat_type),
                **({"custom_scene": item["custom_scene"]} if item["custom_scene"] else {}),
                **({"bespoke_digest": item["bespoke_digest"]} if item["bespoke_digest"] else {}),
                **({"template_pack": used_pack_id} if used_pack_id else {}),
                "engine_id": engine_id,
                "adapter_script": adapter_script,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "target_duration_ms": rendered.target_duration_ms,
                "actual_duration_ms": rendered.actual_duration_ms,
                "drift_ms": rendered.drift_ms,
                "clip_path": _logical_path(rendered.clip_path, project) or str(rendered.clip_path),
                "chapter_boundary": beat_spec.chapter_boundary,
            })
            results.append({
                "placement_id": placement_id,
                "asset_id": asset_id,
                "source_asset_id": src_asset_id,
                "segment_id": shot.get("segment_id", line.get("segment_id") or placement_id),
                "visual_role": shot.get("visual_role", line.get("visual_role") or "explain"),
                "evidence_ref": shot.get("evidence_ref", line.get("evidence_ref")),
                "content_point": shot.get("content_point", line.get("narration")),
                "backend": engine_id,
                "beat_type": beat_type,
                "execution_state": "DRY_RUN" if dry_run_motion else "EXECUTED",
                "reused_render": reused_render,
                "duration_s": round(rendered.actual_duration_ms / 1000.0, 3),
                "clip_path": _logical_path(rendered.clip_path, project) or str(rendered.clip_path),
                "visual_match": "PENDING_FRAME_REVIEW",
            })

    engines_used = sorted({str(r["engine_id"]) for r in routing_records})
    policy_doc = ((account_dna or {}).get("render") or {}).get("engine_policy") or {}
    routing_payload = {
        "schema": "contentops.engine-routing/v1",
        "account_slug": account_id or None,
        "default_compositor": policy_doc.get("default_compositor") or "hyperframes",
        "primary_engine": policy_doc.get("primary_engine") or (engines_used[0] if engines_used else "hyperframes"),
        "engines_used": engines_used,
        "render_mode": render_mode,
        **({"theme": theme} if theme else {}),
        **({"master_video": _logical_path(master_out, project) or str(master_out)} if continuous_hyperframes else {}),
        "script_sha256": _payload_sha256(script),
        **({"reference_source": routing_meta.get("reference_source")} if routing_meta.get("reference_source") else {}),
        **({"template_pack": routing_meta.get("template_pack")} if routing_meta.get("template_pack") else {}),
        **({"override_tiers": routing_meta.get("override_tiers"), "override_hierarchy": routing_meta.get("override_hierarchy")} if routing_meta.get("override_tiers") else {}),
        **({"style_preset": style_preset_doc.get("name"), "preset_path": routing_meta.get("style_preset"), "max_static_sec": (style_preset_doc.get("pacing") or {}).get("max_static_sec")} if style_preset_doc else {}),
        "beats": routing_records,
        "production_ready": False,
    }
    _write_json(project / "receipts" / "engine_routing.json", routing_payload)

    motion_payload = {
        "schema": "contentops.m5-motion-stage/v2",
        "backend": engines_used[0] if len(engines_used) == 1 else "multi-engine",
        "mode": mode,
        "state": "OK",
        "script_sha256": _payload_sha256(script),
        "shots": results,
        "forced_rerender_placements": sorted(rerender_set),
        "engine_routing_receipt": "receipts/engine_routing.json",
        "production_ready": False,
    }
    _write_json(project / "receipts" / "motion-stage.json", motion_payload)
    return {
        "state": "OK",
        "backend": motion_payload["backend"],
        "shots": len(results),
        "engine_routing": "receipts/engine_routing.json",
    }


def _load_script(project: Path) -> Dict[str, Any]:
    path = project / "script" / "script.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema") != SCRIPT_SCHEMA:
        raise M5Blocked(f"script schema is not {SCRIPT_SCHEMA}")
    return payload


def _script_line_claim_ids(line: Dict[str, Any]) -> List[str]:
    """Return a line's complete claim set while retaining the legacy primary claim."""
    primary = str(line.get("claim") or "").strip()
    raw_claims = line.get("claims")
    if raw_claims is None:
        return [primary] if primary else []
    if not isinstance(raw_claims, list):
        raise M5Blocked(f"{line.get('id', '<line>')}: claims must be a list")
    claim_ids = [str(value).strip() for value in raw_claims]
    if any(not value for value in claim_ids):
        raise M5Blocked(f"{line.get('id', '<line>')}: claims must contain non-empty ids")
    if len(claim_ids) != len(set(claim_ids)):
        raise M5Blocked(f"{line.get('id', '<line>')}: claims contains duplicates")
    if primary and primary not in claim_ids:
        raise M5Blocked(f"{line.get('id', '<line>')}: primary claim must be included in claims")
    return claim_ids


def stage_script(project: Path, ledger: ClaimLedger, assets: Dict[str, Any]) -> Dict[str, Any]:
    script = _load_script(project)
    ids = [line["id"] for line in script["lines"]]
    if len(ids) != len(set(ids)):
        raise M5Blocked("duplicate script line id")
    known = ledger.by_id()
    claims_by_line = {str(line["id"]): _script_line_claim_ids(line)
                      for line in script["lines"]}
    cited = {claim_id for claim_ids in claims_by_line.values() for claim_id in claim_ids}
    unknown = sorted(cited - set(known))
    if unknown:
        raise M5Blocked(f"script cites unknown claims: {unknown}")
    unused = ledger.require_used(cited)
    if unused:
        raise M5Blocked(f"claims never appear in the script: {unused}")
    for line in script["lines"]:
        asset = assets.get(line.get("asset_id"))
        if asset is None:
            raise M5Blocked(f"{line['id']}: asset_id {line.get('asset_id')!r} is not in sources/assets.json")
        if not (ROOT / asset["repo_path"]).is_file():
            raise M5Blocked(f"{line['id']}: asset missing: {asset['repo_path']}")
        if not str(line.get("narration") or "").strip():
            raise M5Blocked(f"{line['id']}: narration is empty")
    payload = {
        "schema": "contentops.m5-script-check/v1",
        "ok": True,
        "lines": len(script["lines"]),
        "claims_cited": sorted(cited),
        "claims_unused": [],
    }
    master = project / "script" / "master.md"
    refs_doc = _read_json_or_none(project / "sources" / "source-refs.json") or {}
    refs_by_id = {str(row.get("id")): row
                  for row in (refs_doc.get("refs") or [])
                  if isinstance(row, dict) and row.get("id")}
    rows = ["| # | 旁白 | 字幕 | 事实来源 | 素材 |", "|---|---|---|---|---|"]
    citation_lines = []
    for line in script["lines"]:
        line_claim_ids = claims_by_line[str(line["id"])]
        citations = []
        citation_sources = []
        seen_sources = set()
        for claim_id in line_claim_ids:
            claim = known[claim_id]
            for artifact_id in claim.artifacts:
                ref = refs_by_id.get(str(artifact_id)) or {}
                target = str(ref.get("url") or ref.get("source_url") or ref.get("path") or "")
                if not target or str(artifact_id) in seen_sources:
                    continue
                seen_sources.add(str(artifact_id))
                title = str(ref.get("title") or artifact_id)
                escaped_title = title.replace("]", r"\]")
                citations.append(f"[{escaped_title}](<{target}>)")
                citation_sources.append({"id": str(artifact_id), "title": title, "url": target})
        source_cell = " · ".join(citations) if citations else "—"
        rows.append(
            f"| {line['id']} | {line['narration']} | {line['caption']} | "
            f"{source_cell} | {assets[line['asset_id']]['repo_path']} |"
        )
        citation_lines.append({"line_id": line["id"], "claim_id": line.get("claim"),
                               "claim_ids": line_claim_ids, "sources": citation_sources})

    if master.is_file():
        master_text = master.read_text(encoding="utf-8")
        cursor = 0
        for line in script["lines"]:
            narration = str(line.get("narration") or "").strip()
            position = master_text.find(narration, cursor)
            if position < 0:
                raise M5Blocked(
                    f"{line['id']}: narration does not match existing master.md; "
                    "refusing to overwrite the creator copy")
            cursor = position + len(narration)
    else:
        master.write_text(
            f"# {project.name} — 脚本文本\n\n"
            "由 `script/script.json` 生成；每条事实声明在 `script/claims.json` 中绑定到来源引文。\n\n"
            + "\n".join(rows) + "\n",
            encoding="utf-8",
        )

    _write_json(project / "receipts" / "script-citations.json", {
        "schema": "contentops.m5-script-citations/v1",
        "lines": citation_lines,
    })
    _write_json(project / "receipts" / "script-check.json", payload)
    return {"script": script, "lines": len(script["lines"])}


_CN_PUNCT_STRIP_RE = re.compile(r"[\s，。！？；：、“”‘’（）【】《》,.!?;:\"'()\-—…·]+")


def _count_effective_speech_chars(text: str) -> int:
    """Count spoken Chinese/ASCII characters while ignoring punctuation/whitespace."""
    return len(_CN_PUNCT_STRIP_RE.sub("", str(text or "")))


def _resolve_tts_speed_and_target(
    account_slug: Optional[str] = None,
    *,
    config: Optional[Dict[str, Any]] = None,
    style_preset_doc: Optional[Dict[str, Any]] = None,
    tts_speed: Optional[float] = None,
    target_cps: Optional[float] = None,
) -> tuple[float, float]:
    """Resolve MiniMax TTS speed & target chars/sec pacing from config/preset/account."""
    cfg = config or {}
    nar_cfg = cfg.get("narration") if isinstance(cfg.get("narration"), dict) else {}
    preset = style_preset_doc or {}
    preset_pacing = preset.get("pacing") if isinstance(preset.get("pacing"), dict) else {}
    dt_doc = _load_design_tokens_doc()
    acct = str(account_slug or cfg.get("account_slug") or cfg.get("account_id") or "").strip()
    dt_override = (dt_doc.get("account_overrides") or {}).get(acct) or {}

    dna_voice: Dict[str, Any] = {}
    if acct:
        dna_path = ROOT / "config" / "accounts" / f"{acct}.json"
        if dna_path.is_file():
            dna_doc = _read_json_or_none(dna_path) or {}
            dna_voice = ((dna_doc.get("audio") or {}).get("voice") or {})

    raw_speed = (
        tts_speed
        if tts_speed is not None
        else nar_cfg.get("tts_speed")
        or cfg.get("tts_speed")
        or preset.get("tts_speed")
        or preset_pacing.get("tts_speed")
        or dna_voice.get("tts_speed")
        or dt_override.get("tts_speed")
    )
    if raw_speed is None:
        raw_speed = 1.20 if "1024" in acct else 1.15
    speed_val = max(0.8, min(1.5, float(raw_speed)))

    raw_cps = (
        target_cps
        if target_cps is not None
        else nar_cfg.get("target_speech_cps")
        or cfg.get("target_speech_cps")
        or preset.get("target_speech_cps")
        or preset_pacing.get("target_speech_cps")
        or dt_override.get("target_speech_cps")
    )
    if raw_cps is None:
        raw_cps = 5.3 if "1024" in acct else 5.0
    cps_val = max(3.5, min(7.0, float(raw_cps)))
    return round(speed_val, 3), round(cps_val, 2)


def _detect_silences(
    wav_path: Path,
    *,
    noise_db: str = "-38dB",
    min_silence_s: float = 0.16,
) -> List[tuple[float, float]]:
    """Run FFmpeg silencedetect via hidden_run and return (start_s, end_s) spans."""
    proc = hidden_run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(wav_path),
            "-af", f"silencedetect=noise={noise_db}:d={min_silence_s}",
            "-f", "null", "-",
        ],
        timeout=90,
    )
    log_text = (proc.stderr or "") + "\n" + (proc.stdout or "")
    spans: List[tuple[float, float]] = []
    cur_start: Optional[float] = None
    for line in log_text.splitlines():
        m_start = re.search(r"silence_start:\s*([0-9]+(?:\.[0-9]+)?)", line)
        if m_start:
            cur_start = float(m_start.group(1))
            continue
        m_end = re.search(r"silence_end:\s*([0-9]+(?:\.[0-9]+)?)", line)
        if m_end:
            s_end = float(m_end.group(1))
            s_start = cur_start if cur_start is not None else 0.0
            if s_end > s_start:
                spans.append((s_start, s_end))
            cur_start = None
    if cur_start is not None:
        dur = _duration(wav_path)
        if dur > cur_start:
            spans.append((cur_start, dur))
    return spans


def _build_compacted_segments(
    total_dur_s: float,
    silences: List[tuple[float, float]],
    *,
    max_internal_pause_s: float = 0.22,
    target_internal_pause_s: float = 0.12,
    edge_pad_s: float = 0.03,
) -> List[tuple[float, float]]:
    """Compute kept [start_s, end_s] audio ranges after trimming & compacting pauses."""
    if total_dur_s <= 0.08 or not silences:
        return [(0.0, total_dur_s)]

    cuts: List[tuple[float, float]] = []
    half_keep = max(0.03, target_internal_pause_s / 2.0)
    for idx, (s_start, s_end) in enumerate(silences):
        s_start = max(0.0, s_start)
        s_end = min(total_dur_s, s_end)
        span = s_end - s_start
        if idx == 0 and s_start <= 0.03 and span > edge_pad_s + 0.02:
            cuts.append((0.0, min(s_end - edge_pad_s, s_end)))
        elif idx == len(silences) - 1 and s_end >= total_dur_s - 0.03 and span > edge_pad_s + 0.02:
            cuts.append((max(s_start + edge_pad_s, s_start), total_dur_s))
        elif span > max_internal_pause_s:
            cut_s = s_start + half_keep
            cut_e = s_end - half_keep
            if cut_e - cut_s > 0.04:
                cuts.append((cut_s, cut_e))

    if not cuts:
        return [(0.0, total_dur_s)]

    cuts.sort()
    merged_cuts: List[tuple[float, float]] = []
    for c_s, c_e in cuts:
        if c_e <= c_s:
            continue
        if merged_cuts and c_s <= merged_cuts[-1][1]:
            merged_cuts[-1] = (merged_cuts[-1][0], max(merged_cuts[-1][1], c_e))
        else:
            merged_cuts.append((c_s, c_e))

    kept: List[tuple[float, float]] = []
    cursor = 0.0
    for c_s, c_e in merged_cuts:
        if c_s - cursor > 0.01:
            kept.append((round(cursor, 4), round(c_s, 4)))
        cursor = max(cursor, c_e)
    if total_dur_s - cursor > 0.01:
        kept.append((round(cursor, 4), round(total_dur_s, 4)))
    return kept or [(0.0, total_dur_s)]


def _remap_timestamp_seconds(t_s: float, kept_segments: List[tuple[float, float]]) -> float:
    """Deterministically remap original timestamp ``t_s`` across kept audio segments."""
    out_cursor = 0.0
    for seg_start, seg_end in kept_segments:
        seg_len = max(0.0, seg_end - seg_start)
        if t_s <= seg_start:
            return out_cursor
        if t_s <= seg_end:
            return out_cursor + (t_s - seg_start)
        out_cursor += seg_len
    return out_cursor


def _compact_audio_pauses_and_remap_words(
    wav_path: Path,
    words: List[Dict[str, Any]],
    out_wav: Path,
) -> tuple[Path, List[Dict[str, Any]], Dict[str, Any]]:
    """Compress >0.22s silences down to ~0.12s and remap word timestamps accordingly."""
    orig_dur = _duration(wav_path)
    if orig_dur <= 0.12:
        return wav_path, list(words), {"applied": False, "orig_s": round(orig_dur, 3), "new_s": round(orig_dur, 3)}

    silences = _detect_silences(wav_path, noise_db="-38dB", min_silence_s=0.14)
    kept = _build_compacted_segments(orig_dur, silences)
    new_dur_est = sum(max(0.0, e - s) for s, e in kept)
    if (orig_dur - new_dur_est) < 0.05 or len(kept) > 24:
        return wav_path, list(words), {"applied": False, "orig_s": round(orig_dur, 3), "new_s": round(orig_dur, 3)}

    sr = _audio_sample_rate(wav_path)
    filter_parts: List[str] = []
    labels: List[str] = []
    for idx, (s_s, e_s) in enumerate(kept):
        lbl = f"a{idx}"
        filter_parts.append(f"[0:a]atrim=start={s_s:.4f}:end={e_s:.4f},asetpts=PTS-STARTPTS[{lbl}]")
        labels.append(f"[{lbl}]")
    if len(labels) == 1:
        filter_complex = f"{filter_parts[0]};[{labels[0].strip('[]')}]anull[out]"
    else:
        filter_complex = ";".join(filter_parts) + f";{''.join(labels)}concat=n={len(labels)}:v=0:a=1[out]"

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    proc = hidden_run(
        [
            "ffmpeg", "-y", "-i", str(wav_path),
            "-filter_complex", filter_complex,
            "-map", "[out]", "-ac", "1", "-ar", str(sr),
            "-c:a", "pcm_s16le", str(out_wav),
        ],
        timeout=180,
    )
    if proc.returncode != 0 or not out_wav.is_file() or _duration(out_wav) <= 0.05:
        return wav_path, list(words), {"applied": False, "orig_s": round(orig_dur, 3), "new_s": round(orig_dur, 3)}

    actual_new_dur = _duration(out_wav)
    scale_fix = actual_new_dur / max(new_dur_est, 1e-6) if new_dur_est > 0 else 1.0
    max_ms = max(1, int(round(actual_new_dur * 1000)))
    remapped: List[Dict[str, Any]] = []
    for item in words:
        w_s = max(0.0, float(item.get("start_ms", 0)) / 1000.0)
        w_e = max(w_s + 0.001, float(item.get("end_ms", 0)) / 1000.0)
        ns = _remap_timestamp_seconds(w_s, kept) * scale_fix
        ne = _remap_timestamp_seconds(w_e, kept) * scale_fix
        ns_ms = max(0, min(max_ms - 1, int(round(ns * 1000))))
        ne_ms = max(ns_ms + 1, min(max_ms, int(round(ne * 1000))))
        remapped.append({**item, "start_ms": ns_ms, "end_ms": ne_ms})

    return out_wav, remapped, {
        "applied": True,
        "orig_s": round(orig_dur, 3),
        "new_s": round(actual_new_dur, 3),
        "saved_s": round(max(0.0, orig_dur - actual_new_dur), 3),
        "segments_kept": len(kept),
    }


def _apply_atempo_and_scale_words(
    wav_path: Path,
    timings: List[Dict[str, float]],
    words: List[Dict[str, Any]],
    factor: float,
) -> tuple[bool, List[Dict[str, float]], List[Dict[str, Any]]]:
    """Apply bounded FFmpeg atempo (1.02..1.25) in-place and scale timings & words."""
    if factor < 1.02 or factor > 1.25:
        return False, timings, words
    sr = _audio_sample_rate(wav_path)
    tmp_wav = wav_path.with_name(wav_path.stem + ".tempo.wav")
    proc = hidden_run(
        [
            "ffmpeg", "-y", "-i", str(wav_path),
            "-af", f"atempo={factor:.4f}",
            "-ac", "1", "-ar", str(sr),
            "-c:a", "pcm_s16le", str(tmp_wav),
        ],
        timeout=180,
    )
    if proc.returncode != 0 or not tmp_wav.is_file() or _duration(tmp_wav) <= 0.1:
        if tmp_wav.is_file():
            tmp_wav.unlink(missing_ok=True)
        return False, timings, words

    old_dur = max(0.01, _duration(wav_path))
    shutil.move(str(tmp_wav), str(wav_path))
    new_dur = max(0.01, _duration(wav_path))
    ratio = new_dur / old_dur
    new_max_ms = max(1, int(round(new_dur * 1000)))
    scaled_timings = [
        {
            **t,
            "start": round(float(t["start"]) * ratio, 3),
            "duration": round(float(t["duration"]) * ratio, 3),
        }
        for t in timings
    ]
    scaled_words: List[Dict[str, Any]] = []
    for w in words:
        ns_ms = max(0, min(new_max_ms - 1, int(round(float(w["start_ms"]) * ratio))))
        ne_ms = max(ns_ms + 1, min(new_max_ms, int(round(float(w["end_ms"]) * ratio))))
        scaled_words.append({**w, "start_ms": ns_ms, "end_ms": ne_ms})
    return True, scaled_timings, scaled_words


def _concat_with_pauses(wavs: List[Path], out_path: Path, work: Path) -> List[Dict[str, float]]:
    """Join the lines with short pauses and return each line's start/duration."""
    if not wavs:
        raise M5Blocked("narration produced no line audio")
    sample_rate = _audio_sample_rate(wavs[0])
    silence = work / "silence.wav"
    if not silence.is_file() or abs(_duration(silence) - SILENCE_SECONDS) > 0.02:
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
            parts.append(f"file '{silence.resolve().as_posix()}'")
            cursor += SILENCE_SECONDS
        parts.append(f"file '{wav.resolve().as_posix()}'")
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


def stage_narration(project: Path, script: Dict[str, Any], *, provider: str = "minimax",
                    narration_audio: Optional[Path] = None,
                    narration_receipt: Optional[Path] = None,
                    narration_voice: Optional[str] = None,
                    narration_model: Optional[str] = None,
                    temporary_voice: bool = False,
                    mock_tts: bool = False,
                    cost_budget_cny: float = 0.0,
                    tts_speed: Optional[float] = None,
                    target_speech_cps: Optional[float] = None,
                    account_slug: Optional[str] = None,
                    style_preset_doc: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Produce the voice track from MiniMax cloned voice or receipt-bound audio.

    ``existing`` an audio file plus the receipt that binds it to this script;
    ``minimax_native`` / ``minimax`` uses MiniMax T2A v2 (with ``subtitle_enable=true``
    & ``subtitle_type="word"``) to produce audio + ``word_timestamps.json``.

    Legacy ``sapi`` and ``edge-tts`` fallbacks are removed/disabled: any error
    in MiniMax configuration or voice ID fails fast with diagnostic guidance.
    ``mock_tts=True`` is test-only and records ``is_mock: true``.
    """
    if mock_tts:
        if not isinstance(script.get("lines"), list) or not script["lines"]:
            raise M5Blocked("mock TTS needs at least one script line")
        work = project / "work" / "mock-narration"
        work.mkdir(parents=True, exist_ok=True)
        target = project / "assets" / "voice" / "narration.wav"
        word_timestamps_target = project / "assets" / "voice" / "word_timestamps.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        sr = 32000
        wavs: List[Path] = []
        merged_words: List[Dict[str, Any]] = []
        for idx, line in enumerate(script["lines"], start=1):
            wav_path = work / f"line-{idx:03d}.wav"
            dur_s = 1.0
            with wave.open(str(wav_path), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(b"\x00\x00" * int(sr * dur_s))
            wavs.append(wav_path)
        timings = _concat_with_pauses(wavs, target, work)
        for timing, line in zip(timings, script["lines"]):
            start_ms = int(round(float(timing["start"]) * 1000))
            end_ms = start_ms + int(round(float(timing["duration"]) * 1000))
            merged_words.append({
                "word": str(line.get("narration") or line.get("id") or "mock"),
                "start_ms": start_ms,
                "end_ms": end_ms,
                "line_id": line.get("id"),
            })
        _write_json(word_timestamps_target, {
            "schema": "contentops.word-timestamps/v1",
            "provider": "mock_tts",
            "is_mock": True,
            "audio": target.relative_to(project).as_posix(),
            "duration_ms": int(round(_duration(target) * 1000)),
            "words": merged_words,
        })
        text = "\n".join(line["narration"] for line in script["lines"])
        payload = {
            "schema": "contentops.m5-narration/v1",
            "engine": "mock_tts",
            "voice_provider": "mock_tts",
            "voice": "mock",
            "is_mock": True,
            "network": False,
            "cost": 0,
            "audio": target.relative_to(project).as_posix(),
            "word_timestamps": word_timestamps_target.relative_to(project).as_posix(),
            "sha256": _sha256(target),
            "text_sha256": _text_sha(text),
            "duration_s": round(_duration(target), 3),
            "lines": [
                {**timing, **{"line_id": script["lines"][i].get("id")}}
                for i, timing in enumerate(timings)
            ],
            "production_ready": False,
            "quality_note": "test-only mock TTS output (is_mock=true); never publish",
        }
        _write_json(project / "receipts" / "narration.json", payload)
        return payload

    if provider not in ("existing", "minimax", "minimax_native"):
        raise M5Blocked(
            f"narration provider {provider!r} is disabled/unsupported in video production; "
            "Windows SAPI and edge-tts fallbacks are prohibited — use 'minimax_native' or 'existing'"
        )

    text = "\n".join(line["narration"] for line in script["lines"])
    text_sha = _text_sha(text)
    target = project / "assets" / "voice" / "narration.wav"
    word_timestamps_target = project / "assets" / "voice" / "word_timestamps.json"
    target.parent.mkdir(parents=True, exist_ok=True)

    if provider in ("minimax", "minimax_native"):
        from decimal import Decimal, InvalidOperation
        from datetime import datetime, timezone
        from contentops.media.contract import SpeechRequest
        from contentops.media.credentials import resolve_credential
        from contentops.media.minimax_speech import (
            MiniMaxMPlanProvider, receipt_to_dict, resolve_cli,
        )
        from contentops.media.transport import CLI_ENV_VAR
        from synthesize_narration import (
            build_guard,
            resolve_base_url,
            synthesize_native_with_timestamps,
        )

        if not isinstance(script.get("lines"), list) or not script["lines"]:
            raise M5Blocked("MiniMax narration needs at least one script line")
        try:
            budget = Decimal(str(cost_budget_cny))
        except (InvalidOperation, ValueError):
            raise M5Blocked("cost budget must be a non-negative CNY amount") from None
        if budget < 0:
            raise M5Blocked("cost budget must be a non-negative CNY amount")
        voice = (narration_voice or os.environ.get("MINIMAX_VOICE_ID") or "").strip()
        if not voice:
            raise M5Blocked(
                "MiniMax requires an explicit --narration-voice (or MINIMAX_VOICE_ID); "
                "choose a verified cloned voice ID from `python scripts/synthesize_narration.py --list-voices`"
            )
        resolved = resolve_credential()
        base_url = resolve_base_url()
        guard = build_guard(resolved)
        clone_inventory = None
        if not temporary_voice:
            from contentops.media.minimax_voice_clone import MiniMaxVoiceCloneProvider
            try:
                clone_provider = MiniMaxVoiceCloneProvider(
                    credential=resolved, base_url=base_url)
                entries = clone_provider.list_cloned_voices()
            except Exception as exc:  # noqa: BLE001
                raise M5Blocked(
                    f"could not verify MiniMax clone inventory for {voice!r} "
                    f"({type(exc).__name__}: {exc}); no synthesis was attempted"
                ) from None
            available_ids = [
                str(item.get("voice_id") or item.get("id") or "")
                for item in entries
                if str(item.get("voice_id") or item.get("id") or "")
            ]
            entry = next(
                (
                    item for item in entries
                    if str(item.get("voice_id") or item.get("id") or "") == voice
                ),
                None,
            )
            if entry is None:
                raise M5Blocked(
                    f"voice_id {voice!r} is absent from the current MiniMax clone inventory; "
                    f"available cloned voices: {available_ids}"
                )
            created = entry.get("created_time")
            created_at = None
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
                    created_at = None
            age_seconds = (
                (datetime.now(timezone.utc) - created_at).total_seconds()
                if created_at is not None else 0.0
            )
            state = str(entry.get("status") or entry.get("state") or "").casefold()
            if state in {"inactive", "expired", "deleted", "disabled", "failed"}:
                raise M5Blocked(
                    f"{voice!r} inventory status is {state}; no synthesis was attempted"
                )
            clone_inventory = {
                "voice": voice,
                "created_time": created_at.isoformat() if created_at else str(created or ""),
                "age_seconds": int(max(0, age_seconds)),
                "outside_7_day_first_use_window": age_seconds > 7 * 24 * 3600,
                "inventory_status": state or "listed",
                "callability": "not_proven_until_a_real_tts_call",
            }

        work = project / "work" / "minimax-narration"
        work.mkdir(parents=True, exist_ok=True)
        eff_speed, eff_target_cps = _resolve_tts_speed_and_target(
            account_slug=account_slug,
            style_preset_doc=style_preset_doc,
            tts_speed=tts_speed,
            target_cps=target_speech_cps,
        )
        model = narration_model or "speech-2.8-hd"
        cli_override = bool(os.environ.get(CLI_ENV_VAR, "").strip())
        wavs: List[Path] = []
        line_receipts: List[Dict[str, Any]] = []
        line_words: List[List[Dict[str, Any]]] = []
        line_compactions: List[Dict[str, Any]] = []
        reused_count = 0
        billing_verdicts: List[str] = []

        if not cli_override:
            for index, line in enumerate(script["lines"], start=1):
                line_dir = work / f"line-{index:03d}"
                try:
                    outcome_dict = synthesize_native_with_timestamps(
                        text=str(line["narration"]),
                        voice_id=voice,
                        model=model,
                        speed=eff_speed,
                        out_dir=line_dir,
                        resolved=resolved,
                        guard=guard,
                        base_url=base_url,
                        word_timestamps_out=line_dir / "word_timestamps.json",
                    )
                except Exception as exc:  # noqa: BLE001
                    raise M5Blocked(
                        f"MiniMax narration line {index} failed ({type(exc).__name__}): "
                        f"{str(exc)[:320]}"
                    ) from None
                asset_info = outcome_dict.get("asset") or {}
                norm_path = str(asset_info.get("normalized_path") or "")
                if not norm_path:
                    raise M5Blocked(f"MiniMax narration line {index} has no normalized WAV")
                audio = Path(norm_path)
                if not audio.is_file() or _duration(audio) <= 0:
                    raise M5Blocked(f"MiniMax narration line {index} is not playable audio")
                reused_flag = bool(outcome_dict.get("reused_cached_asset"))
                reused_count += int(reused_flag)
                wt_file = Path(str(outcome_dict.get("word_timestamps_path") or (line_dir / "word_timestamps.json")))
                words = []
                if wt_file.is_file():
                    try:
                        words = list(json.loads(wt_file.read_text(encoding="utf-8")).get("words") or [])
                    except (OSError, ValueError):
                        words = []
                compacted_audio, remapped_words, comp_info = _compact_audio_pauses_and_remap_words(
                    audio,
                    words,
                    line_dir / f"line-{index:03d}-compacted.wav",
                )
                wavs.append(compacted_audio)
                line_words.append(remapped_words)
                line_compactions.append({"line_id": line.get("id"), **comp_info})
                line_receipts.append({
                    "line_id": line.get("id"),
                    "audio_sha256": _sha256(compacted_audio),
                    "audio_duration_s": round(_duration(compacted_audio), 3),
                    "raw_tts_duration_s": round(float(asset_info.get("duration_s") or _duration(audio)), 3),
                    "tts_speed": eff_speed,
                    "voice": voice,
                    "model": model,
                    "reused": reused_flag,
                    "word_count": len(remapped_words),
                    "pause_compaction": comp_info,
                    "provider_receipt": outcome_dict,
                })
                billing_verdicts.append(str(outcome_dict.get("billing_guard_verdict") or "SAFE_INCLUDED_PLAN"))
        else:
            speech = MiniMaxMPlanProvider(
                guard=guard,
                work_dir=work,
                cli=resolve_cli(),
                model=model,
                transport_credential=resolved,
            )
            for index, line in enumerate(script["lines"], start=1):
                request = SpeechRequest(
                    display_text=str(line["narration"]),
                    voice=voice,
                    language="en" if any(ord(c) < 128 for c in str(line["narration"]))
                    and not any("\u4e00" <= c <= "\u9fff" for c in str(line["narration"]))
                    else "zh",
                    model=model,
                    speed=eff_speed,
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
                compacted_audio, remapped_words, comp_info = _compact_audio_pauses_and_remap_words(
                    audio,
                    [],
                    work / f"line-{index:03d}-compacted.wav",
                )
                wavs.append(compacted_audio)
                reused_count += int(outcome.reused)
                line_words.append(remapped_words)
                line_compactions.append({"line_id": line.get("id"), **comp_info})
                line_receipts.append({
                    "line_id": line.get("id"),
                    "audio_sha256": _sha256(compacted_audio),
                    "audio_duration_s": round(_duration(compacted_audio), 3),
                    "tts_speed": eff_speed,
                    "voice": outcome.asset.voice,
                    "model": outcome.asset.model,
                    "reused": outcome.reused,
                    "pause_compaction": comp_info,
                    "provider_receipt": receipt_to_dict(outcome.receipt),
                })
                billing_verdicts.append(str(outcome.receipt.billing_guard_verdict))

        if clone_inventory is not None and line_receipts:
            clone_inventory["callability"] = "verified_by_real_tts_call"
            clone_inventory["first_synthesis_audio_sha256"] = line_receipts[0]["audio_sha256"]
        timings = _concat_with_pauses(wavs, target, work)

        merged_words: List[Dict[str, Any]] = []
        for timing, words, line in zip(timings, line_words, script["lines"]):
            offset_ms = int(round(float(timing["start"]) * 1000))
            for item in words:
                merged_words.append({
                    "word": item["word"],
                    "start_ms": int(item["start_ms"]) + offset_ms,
                    "end_ms": int(item["end_ms"]) + offset_ms,
                    "line_id": line.get("id"),
                })

        total_chars = sum(_count_effective_speech_chars(str(line.get("narration") or "")) for line in script["lines"])
        dur_before_tempo = _duration(target)
        raw_cps = total_chars / max(0.2, dur_before_tempo)
        tempo_applied = False
        tempo_factor = 1.0
        if dur_before_tempo > 1.0 and total_chars >= 20 and raw_cps < eff_target_cps:
            desired_factor = eff_target_cps / max(0.5, raw_cps)
            tempo_factor = round(min(1.25, max(1.02, desired_factor)), 4)
            tempo_applied, timings, merged_words = _apply_atempo_and_scale_words(
                target,
                timings,
                merged_words,
                tempo_factor,
            )

        final_dur_s = round(_duration(target), 3)
        measured_cps = round(total_chars / max(0.1, final_dur_s), 2)
        final_silences = _detect_silences(target, noise_db="-40dB", min_silence_s=0.15)
        silence_total_s = sum(max(0.0, e - s) for s, e in final_silences)
        silence_ratio = round(silence_total_s / max(0.1, final_dur_s), 4)

        _write_json(word_timestamps_target, {
            "schema": "contentops.word-timestamps/v1",
            "provider": "minimax",
            "model": model,
            "voice_id": voice,
            "tts_speed": eff_speed,
            "audio": target.relative_to(project).as_posix(),
            "duration_ms": int(round(final_dur_s * 1000)),
            "words": merged_words,
        })

        text_sha = _text_sha(text)
        payload = {
            "schema": "contentops.m5-narration/v1",
            "provider": "minimax_native",
            "engine": "minimax_speech",
            "is_mock": False,
            "voice_provider": "minimax_temporary_system_voice" if temporary_voice
            else "minimax_cloned_voice",
            "voice": voice,
            "voice_alias": voice,
            "temporary_audition_only": bool(temporary_voice),
            "model": model,
            "tts_speed": eff_speed,
            "target_speech_cps": eff_target_cps,
            "effective_chars": total_chars,
            "measured_cps": measured_cps,
            "silence_ratio": silence_ratio,
            "inter_line_silence_s": SILENCE_SECONDS,
            "pause_compaction": {
                "lines": line_compactions,
                "atempo_applied": tempo_applied,
                "atempo_factor": tempo_factor if tempo_applied else 1.0,
            },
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
            "word_timestamps": word_timestamps_target.relative_to(project).as_posix(),
            "sha256": _sha256(target),
            "text_sha256": text_sha,
            "duration_s": final_dur_s,
            "lines": [
                {**timing, **{"line_id": script["lines"][i].get("id")}}
                for i, timing in enumerate(timings)
            ],
            "line_receipts": line_receipts,
            "cache": {"line_count": len(wavs), "reused_line_count": reused_count},
            "clone_inventory": clone_inventory,
            "production_ready": False,
            "quality_note": "ordinary voice audition only; no clone identity or production quality is claimed"
            if temporary_voice else "cloned voice receipt + word_timestamps bound per narration line",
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
            "word_timestamps": payload["word_timestamps"],
            "text_sha256": text_sha,
            "cost_cny": 0,
            "cost_budget_cny": str(budget),
        })
        _write_json(project / "receipts" / "narration.json", payload)
        return payload

    # provider == "existing"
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
    if audio.resolve() != target.resolve():
        shutil.copyfile(audio, target)
    payload = {
        "schema": "contentops.m5-narration/v1",
        "provider": previous.get("provider", "existing"),
        "engine": previous.get("engine", "existing"),
        "is_mock": bool(previous.get("is_mock", False)),
        "voice_provider": previous.get("voice_provider", "existing"),
        "voice": previous.get("voice"),
        "tts_speed": previous.get("tts_speed"),
        "measured_cps": previous.get("measured_cps"),
        "silence_ratio": previous.get("silence_ratio"),
        "pause_compaction": previous.get("pause_compaction"),
        "network": False,
        "cost": 0,
        "audio": target.relative_to(project).as_posix(),
        **({"word_timestamps": previous["word_timestamps"]} if previous.get("word_timestamps") else ({"word_timestamps": word_timestamps_target.relative_to(project).as_posix()} if word_timestamps_target.is_file() else {})),
        "sha256": _sha256(target),
        "text_sha256": text_sha,
        "duration_s": round(_duration(target), 3),
        "lines": lines,
        **({"line_receipts": previous["line_receipts"]} if previous.get("line_receipts") else {}),
        **({"clone_inventory": previous["clone_inventory"]} if previous.get("clone_inventory") else {}),
        "quality_note": previous.get("quality_note") or "reused narration bound to this script by its receipt",
        "source_receipt": receipt_path.as_posix(),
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
    """Transcribe the narration and compare it with the spoken script.

    This is a **detector**, and the one place where the workflow decides what to
    do with an inconclusive detector. Three outcomes, deliberately asymmetric:

    ``NO_PROBLEM_DETECTED``  the transcript covers the script. Nothing is
                             approved and nothing becomes publishable.
    ``DETECTED_PROBLEM``     the audio may say something else. That is exactly
                             what human review is for, so it proceeds and the
                             receipt states the finding.
    ``SKIPPED``              no evidence was obtained. An account-bound project
                             cannot be reviewed on missing evidence, so it blocks
                             here — before compose, to avoid rendering a video
                             that cannot be reviewed.

    The comparison target is the spoken narration, never the on-screen subtitle
    text: the lexicon rewrites how a token is pronounced, so a subtitle-shaped
    expectation would report a false problem on a correct reading.
    """
    from contentops.media.asr_backcheck import backcheck_speech

    runner = transcriber
    if runner is None:
        from contentops.media.asr_siliconflow import transcribe
        runner = lambda path: transcribe(path)  # noqa: E731 - one-line binding

    audio = Path(narration.get("audio") or "assets/voice/narration.wav")
    if not audio.is_absolute():
        audio = project / audio
    if not audio.is_file():
        raise M5Blocked(f"ASR backcheck needs the narration track: {audio}")

    expected = "\n".join(str(line.get("narration") or "")
                         for line in (script.get("lines") or []))
    if not expected.strip():
        raise M5Blocked("ASR backcheck has no spoken script to compare against")

    result = backcheck_speech(
        audio, expected,
        transcriber=runner,
        provider="siliconflow",
    )

    account = _declared_account(config)
    blocked = bool(account) and result.status == "SKIPPED"

    receipt = {
        "schema": "contentops.asr-backcheck/v1",
        "provider": result.provider,
        "model": result.model,
        "capabilities": result.capabilities or {"text": False},
        "role": "DETECTOR_ONLY",
        "can_approve_quality": False,
        "audio": f"project://{audio.relative_to(project).as_posix()}",
        "audio_sha256": _sha256(audio),
        "audio_bytes": audio.stat().st_size,
        "expected_sha256": _text_sha(expected),
        "status": result.status,
        "coverage": result.coverage,
        "issues": result.issues,
        "missing": result.missing,
        "excess": result.duplicated,
        "detail": result.detail,
        "account_bound": bool(account),
        "blocks_human_review": blocked,
        "production_ready": False,
        "publish_authorized": False,
    }
    _write_json(project / "receipts" / "asr-backcheck.json", receipt)

    if blocked:
        raise M5Blocked(
            "ASR backcheck produced no usable evidence "
            f"({result.detail or 'unknown reason'}); an account-bound project "
            "cannot enter human review without it. Set SILICONFLOW_API_KEY and "
            "re-run, or treat this render as diagnostic only."
        )
    return receipt


def stage_subtitles(project: Path, script: Dict[str, Any], narration: Dict[str, Any]) -> Dict[str, Any]:
    lines = script["lines"]
    cues = []
    for line, timing in zip(lines, narration["lines"]):
        start = timing["start"]
        end = start + timing["duration"]
        cues.append(f"{len(cues) + 1}\n{_srt_time(start)} --> {_srt_time(end)}\n{line['caption']}\n")
    srt = project / "assets" / "captions" / "default.srt"
    srt.parent.mkdir(parents=True, exist_ok=True)
    srt.write_text("\n".join(cues), encoding="utf-8")
    covered = sum(t["duration"] for t in narration["lines"])
    ratio = covered / narration["duration_s"] if narration["duration_s"] else 0.0
    payload = {
        "schema": "contentops.m5-subtitles/v1",
        "path": srt.relative_to(project).as_posix(),
        "cues": len(cues),
        "coverage_ratio": round(ratio, 3),
        "audio_duration_s": narration["duration_s"],
    }
    _write_json(project / "receipts" / "subtitles.json", payload)
    if ratio < 0.8:
        raise M5Blocked(f"subtitle coverage {ratio:.2f} is below 0.8")
    return payload


def _align_shots_to_narration(shots: List[Dict[str, Any]],
                              narration_lines: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Align visual placements to the measured narration timeline.

    A semantic narration line can now own multiple visual shots. Their weights
    only divide that line's measured span; they never alter the speech text or
    audio. Legacy one-shot-per-line storyboards retain the same conversion.
    """
    if not shots or not narration_lines:
        return shots
    segment_ids = [str(line.get("line_id") or line.get("segment_id") or "")
                   for line in narration_lines]
    has_segment_ids = any(shot.get("segment_id") for shot in shots)
    if has_segment_ids and any(not value for value in segment_ids):
        ordered_segments = list(dict.fromkeys(str(shot.get("segment_id") or "")
                                              for shot in shots))
        if (any(not value for value in segment_ids)
                and all(not value for value in segment_ids)
                and len(ordered_segments) == len(narration_lines)):
            # Historical narration receipts may omit line_id. Their order is
            # still deterministic, so align the explicitly grouped storyboard
            # segments in order when the counts agree.
            segment_ids = ordered_segments
        else:
            raise M5Blocked("measured narration lines need line_id to align multi-shot segments")
    if not has_segment_ids and len(shots) != len(narration_lines):
        raise M5Blocked("storyboard shots do not match measured narration lines")

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    if has_segment_ids:
        for shot in shots:
            segment_id = str(shot.get("segment_id") or "")
            if segment_id not in segment_ids:
                raise M5Blocked(f"storyboard references unknown narration segment {segment_id!r}")
            grouped.setdefault(segment_id, []).append(shot)
    for index, line in enumerate(narration_lines):
        segment_id = segment_ids[index]
        rows = grouped.get(segment_id, []) if has_segment_ids else [shots[index]]
        if not rows:
            raise M5Blocked(f"narration segment {segment_id or index + 1!r} has no visual shot")
        start = float(line.get("start") or 0.0)
        if index + 1 < len(narration_lines):
            end = float(narration_lines[index + 1].get("start") or 0.0)
        else:
            end = start + float(line.get("duration") or 0.0)
        span = end - start
        if span <= 0:
            raise M5Blocked(f"narration line {index + 1} has a non-positive timeline span")
        weights = []
        for shot in rows:
            try:
                weight = float(shot.get("duration_weight") or shot.get("duration") or 1.0)
            except (TypeError, ValueError):
                weight = 0.0
            if weight <= 0:
                raise M5Blocked(f"shot {shot.get('shot_id')!r} has a non-positive timeline weight")
            weights.append(weight)
        cursor = start
        for row_index, (shot, weight) in enumerate(zip(rows, weights)):
            shot_end = end if row_index == len(rows) - 1 else cursor + span * weight / sum(weights)
            duration = shot_end - cursor
            shot["segment_id"] = segment_id or str(line.get("line_id") or index + 1)
            shot["start"] = round(cursor, 3)
            shot["end"] = round(shot_end, 3)
            shot["duration"] = round(duration, 3)
            shot["duration_s"] = round(duration, 3)
            cursor = shot_end
    return shots


def stage_storyboard(project: Path, config: Dict[str, Any], script: Dict[str, Any],
                     narration: Dict[str, Any], subtitles: Dict[str, Any],
                     assets: Dict[str, Any],
                     media_audio: Optional[Dict[str, Any]] = None,
                     style_preset_doc: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    from contentops.media.storyboard_adapter import (
        StoryboardContractError, build_shots,
    )
    motion_assets = {}
    motion_receipt = project / "receipts" / "motion-stage.json"
    motion_configured = bool(
        (config.get("motion") or {}).get("backend") in {"hyperframes", "manim"}
        or (config.get("motion") or {}).get("shot_plan")
    )
    if motion_configured and not motion_receipt.is_file():
        raise M5Blocked("motion backend was requested but no motion-stage receipt was written")
    generated_assets_map: Dict[str, Dict[str, Any]] = {}
    sa_path = project / "script" / "assets.json"
    if sa_path.is_file():
        try:
            sa_doc = json.loads(sa_path.read_text(encoding="utf-8"))
            if isinstance(sa_doc, dict) and isinstance(sa_doc.get("assets"), dict):
                generated_assets_map = dict(sa_doc["assets"])
        except (OSError, ValueError):
            generated_assets_map = {}
    merged_assets = {**generated_assets_map, **assets}
    if motion_receipt.is_file():
        try:
            motion_data = json.loads(motion_receipt.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise M5Blocked(f"motion stage receipt is invalid: {exc}") from None
        if motion_data.get("state") == "OK":
            expected_script_sha = _payload_sha256(script)
            if motion_data.get("script_sha256") != expected_script_sha:
                if motion_configured:
                    raise M5Blocked("motion-stage receipt does not match the current M5 script")
            else:
                motion_assets = {
                    str(row.get("placement_id")): str(row.get("asset_id"))
                    for row in motion_data.get("shots", [])
                    if row.get("placement_id") and row.get("asset_id")
                    and row.get("execution_state") != "DRY_RUN"
                    and str(row.get("asset_id")) in merged_assets
                }
    assets = merged_assets
    storyboard_lines = []
    for original in script["lines"]:
        line = dict(original)
        motion_id = str(motion_assets.get(str(line.get("id")))
                        or line.get("motion_asset_id") or "")
        if motion_id:
            motion_asset = assets.get(motion_id)
            if not motion_asset:
                raise M5Blocked(
                    f"{line.get('id')}: motion asset {motion_id!r} is not registered")
            if not (motion_asset.get("generated")
                    or str(motion_asset.get("type") or "").lower().startswith("generated_")):
                raise M5Blocked(
                    f"{line.get('id')}: motion asset {motion_id!r} is not generated visual support")
            line["asset_id"] = motion_id
        storyboard_lines.append(line)
    storyboard_visuals = None
    if script.get("visual_shots") is not None:
        storyboard_visuals = []
        for original in script.get("visual_shots") or []:
            row = dict(original)
            placement_id = str(row.get("shot_id") or row.get("placement_id") or "")
            motion_id = str(motion_assets.get(placement_id)
                            or row.get("motion_asset_id") or row.get("asset_id") or "")
            if motion_id:
                motion_asset = assets.get(motion_id)
                if not motion_asset:
                    raise M5Blocked(
                        f"{placement_id}: visual asset {motion_id!r} is not registered")
                if (motion_assets.get(placement_id)
                        and not (motion_asset.get("generated")
                                 or str(motion_asset.get("type") or "").lower().startswith("generated_"))):
                    raise M5Blocked(
                        f"{placement_id}: motion asset {motion_id!r} is not generated visual support")
                row["asset_id"] = motion_id
            storyboard_visuals.append(row)
    try:
        shots = build_shots(lines=storyboard_lines,
                            narration_lines=narration["lines"],
                            assets=assets, repo_root=ROOT,
                            visual_shots=storyboard_visuals)
    except StoryboardContractError as exc:
        raise M5Blocked(f"storyboard contract: {exc}")
    shots = _align_shots_to_narration(shots, narration["lines"])
    for shot in shots:
        motion_asset = assets.get(str(shot.get("asset_id") or ""))
        if isinstance(motion_asset, dict) and motion_asset.get("displays_source_media"):
            src_id = str(motion_asset.get("source_asset_id") or "")
            src_asset = assets.get(src_id)
            if isinstance(src_asset, dict) and src_asset.get("repo_path"):
                shot["evidence_source"] = str(src_asset["repo_path"])
                shot["evidence_source_type"] = str(src_asset.get("type") or "")
    target = (config.get("target") or {}).get("resolution", "1080x1920")
    generated_visual_ids = sorted({
        str(shot.get("asset_id")) for shot in shots
        if shot.get("asset_id") in assets
        and (bool(assets[shot["asset_id"]].get("generated"))
             or str(assets[shot["asset_id"]].get("type") or "").lower().startswith("generated_"))
    })
    routing_meta = _read_json_or_none(project / "receipts" / "engine_routing.json") or {}
    motion_cfg = config.get("motion") if isinstance(config.get("motion"), dict) else {}
    recorded_engine = str(
        routing_meta.get("primary_engine")
        or motion_cfg.get("backend")
        or "unified_compositor"
    )
    storyboard = {
        "size": target,
        "image_motion": "static",
        "pad_mode": "trim",
        "shots": shots,
        "narration": f"{relative_label(project)}/assets/voice/narration.wav",
        "subtitle": f"{relative_label(project)}/assets/captions/default.srt",
        "engine": recorded_engine,
        "voice_provider": (f"{narration.get('voice_provider', narration.get('engine', 'unknown'))}"
                           f"/{narration.get('voice') or 'unspecified'}"),
        "generated_visuals": {
            "count": len(generated_visual_ids),
            "asset_ids": generated_visual_ids,
            "policy": ("visual_support_not_claim_evidence" if generated_visual_ids
                       else "real_assets_only"),
        },
    }

    # Audio supplied by the media_use stage (or project config) is a support track
    # mixed underneath the narration by the unified master compositor. It is never
    # a claim source and never replaces the voice track.
    if media_audio and media_audio.get("bgm"):
        bgm = media_audio["bgm"]
        if not (ROOT / bgm["repo_path"]).is_file():
            raise M5Blocked(f"bgm file missing: {bgm['repo_path']}")
        storyboard["bgm"] = bgm["repo_path"]
        storyboard["bgm_volume"] = bgm["volume"]
    elif config.get("bgm"):
        local_bgm = str(config["bgm"]).strip()
        if (project / local_bgm).is_file():
            storyboard["bgm"] = local_bgm
        elif (ROOT / local_bgm).is_file():
            storyboard["bgm"] = local_bgm
    else:
        from contentops.media.bgm_planner import index_audio_library, select_track

        acct_slug = str(config.get("account_slug") or config.get("account_id") or "").strip()
        ctype = str(config.get("content_type") or "tech_review").strip()
        mood_pref = str(config.get("bgm_mood") or "").strip() or None
        lib_index = index_audio_library()
        selection = select_track(lib_index, account_slug=acct_slug, content_type=ctype, mood=mood_pref)
        if selection.get("state") == "SELECTED" and selection.get("selected"):
            sel = selection["selected"]
            sel_path = Path(str(sel.get("full_path") or ""))
            if sel_path.is_file():
                try:
                    storyboard["bgm"] = sel_path.resolve().relative_to(ROOT.resolve()).as_posix()
                except ValueError:
                    storyboard["bgm"] = str(sel_path)
                storyboard["bgm_selection"] = {
                    "asset_id": sel.get("asset_id"),
                    "reason": selection.get("selection_reason"),
                    "license_id": sel.get("license_id"),
                }
        elif config.get("mock_audio"):
            mock_bgm = project / "work" / "mock-bgm-bed.wav"
            mock_bgm.parent.mkdir(parents=True, exist_ok=True)
            import math as _math
            import struct as _struct
            import wave as _wave

            sr = 44100
            dur_s = max(6.0, float(narration.get("duration_s") or 10.0))
            frames = int(dur_s * sr)
            pcm = bytearray()
            for idx_f in range(frames):
                t = idx_f / sr
                val = (
                    0.09 * _math.sin(2.0 * _math.pi * 174.61 * t)
                    + 0.06 * _math.sin(2.0 * _math.pi * 220.00 * t)
                    + 0.04 * _math.sin(2.0 * _math.pi * 261.63 * t)
                )
                pcm.extend(_struct.pack("<h", int(val * 32767.0)))
            with _wave.open(str(mock_bgm), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(bytes(pcm))
            storyboard["bgm"] = "work/mock-bgm-bed.wav"
            storyboard["mock_audio"] = True
        else:
            print(
                "[BGM NOTICE] assets/audio_library/bgm/ 尚无已授权真实配乐"
                "（STRICT 模式严禁使用合成正弦波冒充 BGM）。请将无版权 .mp3/.wav 放入 "
                "assets/audio_library/bgm/ 并在 assets/audio_library/manifest.json 注册；"
                "开发测试可使用 --mock-audio 占位。",
                file=sys.stderr,
            )

    sfx_source = (media_audio.get("sfx") if media_audio else None) or config.get("sfx") or []
    if sfx_source:
        total = float(narration.get("duration_s") or 0.0)
        placements = []
        for sfx in sfx_source:
            if not isinstance(sfx, dict):
                continue
            raw_rel = str(sfx.get("repo_path") or sfx.get("file") or sfx.get("path") or "").strip()
            if not raw_rel:
                continue
            if not ((project / raw_rel).is_file() or (ROOT / raw_rel).is_file()):
                raise M5Blocked(f"sfx file missing: {raw_rel}")
            at = float(sfx.get("at") if sfx.get("at") is not None else float(sfx.get("time_ms") or 0.0) / 1000.0)
            if total and at >= total:
                raise M5Blocked(
                    f"{sfx.get('id', raw_rel)}: sfx placement {at:.3f}s is at or beyond the "
                    f"{total:.3f}s narration timeline"
                )
            entry = {"file": raw_rel, "at": at, "volume": float(sfx.get("volume", 0.35))}
            if any(old["file"] == entry["file"] and old["at"] == entry["at"]
                   for old in placements):
                raise M5Blocked(f"{sfx.get('id', raw_rel)}: duplicate sfx placement")
            placements.append(entry)
        if placements:
            storyboard["sfx"] = placements
    elif style_preset_doc:
        from contentops.media.bgm_planner import resolve_sfx_asset
        from contentops.media.style_preset import build_style_plan

        s_plan = build_style_plan(script, style_preset_doc)
        total = float(narration.get("duration_s") or 0.0)
        density_per_min = float((style_preset_doc.get("pacing") or {}).get("sfx_density_per_min") or 8.0)
        max_sfx = max(1, int(round((total / 60.0) * density_per_min))) if total > 0 else 4
        nar_by_id = {str(nr.get("line_id") or ""): float(nr.get("start") or 0.0) for nr in (narration.get("lines") or [])}
        semantic_map = {
            "numbers": "node_tick",
            "contrast": "camera_whoosh",
            "proper_nouns": "card_pop",
            "conclusion": "insight_chime",
            "problem": "alert_buzz",
            "metric": "counter_rise",
        }
        placements = []
        for idx, b in enumerate(s_plan.get("beats") or []):
            if len(placements) >= max_sfx:
                break
            triggers = list(b.get("sync_triggers") or [])
            if not triggers:
                continue
            cat = str(triggers[0].get("category") or "").strip().lower()
            sfx_name = semantic_map.get(cat) or str(triggers[0].get("sfx") or "node_tick").strip()
            resolved_sfx = resolve_sfx_asset(sfx_name)
            if resolved_sfx is None:
                continue
            try:
                rel_sfx = resolved_sfx.resolve().relative_to(ROOT.resolve()).as_posix()
            except ValueError:
                rel_sfx = str(resolved_sfx)
            at = round(nar_by_id.get(str(b.get("id") or ""), idx * 2.5), 3)
            if total > 0 and at >= total - 0.1:
                continue
            placements.append({"file": rel_sfx, "at": at, "volume": 0.25, "trigger": cat or triggers[0].get("sfx")})
        if placements:
            storyboard["sfx"] = placements

    # Collect pre-punchline BGM drop-out cues (explicit dropout_ms or dropout_keyword)
    dropouts: List[Dict[str, Any]] = list(config.get("bgm_dropouts") or [])
    wt_doc_sb = _read_json_or_none(project / "assets" / "voice" / "word_timestamps.json") or {}
    wt_words_sb = list(wt_doc_sb.get("words") or [])
    for line in (script.get("lines") or []):
        if not isinstance(line, dict):
            continue
        if line.get("dropout_ms") is not None:
            dropouts.append({
                "dropout_ms": int(line["dropout_ms"]),
                **({"duration_ms": int(line["dropout_duration_ms"])} if line.get("dropout_duration_ms") is not None else {}),
            })
        elif line.get("dropout_keyword") and wt_words_sb:
            import render_hyperframes as rh
            span = rh.align_keyword_ms(wt_words_sb, str(line["dropout_keyword"]))
            if span is not None:
                dropouts.append({
                    "dropout_ms": int(span[0]),
                    "keyword": str(line["dropout_keyword"]),
                })
    if dropouts:
        storyboard["bgm_dropouts"] = dropouts

    if style_preset_doc:
        storyboard["style_preset"] = style_preset_doc.get("name")
        storyboard["max_static_sec"] = (style_preset_doc.get("pacing") or {}).get("max_static_sec")

    path = project / "script" / "storyboard.json"
    _write_json(path, storyboard)
    return {"storyboard": storyboard, "shots": len(shots), "path": path}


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
    """Assemble final episode MP4 via engine-agnostic unified master compositor."""
    from contentops.media.compositor import CompositorError, compose_episode

    previous_video = project / "final" / f"{slug}.mp4"
    preserved_previous = project / "final" / f"{slug}-before-avatar-refresh.mp4"
    if previous_video.is_file() and not preserved_previous.exists():
        shutil.copy2(previous_video, preserved_previous)

    sb_path = project / "script" / "storyboard.json"
    if not sb_path.is_file():
        raise M5Blocked(f"compose: missing {sb_path}")
    storyboard = json.loads(sb_path.read_text(encoding="utf-8"))

    routing_doc = _read_json_or_none(project / "receipts" / "engine_routing.json") or {}
    routed_clips = list(routing_doc.get("beats") or [])
    master_cand = project / "work" / "hyperframes" / "episode-master.mp4"
    master_video = master_cand if master_cand.is_file() else None

    proj_cfg = _read_yaml(project / "project.yaml") if (project / "project.yaml").is_file() else {}
    acct_slug = str(
        routing_doc.get("account_slug")
        or proj_cfg.get("account_slug")
        or proj_cfg.get("account_id")
        or "x-superplay-1024"
    ).strip()
    dt_doc = _load_design_tokens_doc()
    acct_pal = dict((((dt_doc.get("account_overrides") or {}).get(acct_slug)) or {}).get("palette") or {})
    dna_doc = _read_json_or_none(ROOT / "config" / "accounts" / f"{acct_slug}.json") or {}
    dna_pal = dict(((dna_doc.get("brand") or {}).get("palette")) or {})
    active_theme = str(routing_doc.get("theme") or "").strip() or None
    theme_cfg = ((dt_doc.get("themes") or {}).get(active_theme) or {}) if active_theme else {}
    theme_pal = dict(theme_cfg.get("palette") or {})
    is_dark_theme = bool(theme_cfg.get("is_dark", False))
    bg_hex = str(
        theme_pal.get("base")
        or theme_pal.get("background")
        or dna_pal.get("base")
        or acct_pal.get("background")
        or (dt_doc.get("palette") or {}).get("background")
        or "#F4F2ED"
    )
    script_doc = _read_json_or_none(project / "script" / "script.json") or {}
    cap_style = dict(((dna_doc.get("visual") or {}).get("caption_style")) or {})
    safe_douyin = dict(((dt_doc.get("safe_zones") or {}).get("douyin")) or {})
    subtitle_style = {
        "primary": theme_pal.get("ink") or cap_style.get("primary") or dna_pal.get("ink") or "#18181B",
        "highlight": theme_pal.get("accent") or cap_style.get("highlight") or dna_pal.get("accent") or "#157F8B",
        "outline": "#141518" if is_dark_theme else bg_hex,
        "font": "Microsoft YaHei",
        "size_px": int(cap_style.get("size_px") or 46),
        "margin_v": int(safe_douyin.get("subtitle_bottom_px") or 190) + 12,
        "margin_l": int(safe_douyin.get("left_px") or 56),
        "margin_r": int(safe_douyin.get("right_px") or 120),
        "highlights": list(script_doc.get("caption_highlights") or []),
    }
    wt_path = project / "assets" / "voice" / "word_timestamps.json"

    out_mp4 = project / "final" / f"{slug}.mp4"
    try:
        result = compose_episode(
            project=project,
            storyboard=storyboard,
            out_mp4=out_mp4,
            routed_clips=routed_clips,
            master_video=master_video,
            bg_hex=bg_hex,
            word_timestamps_path=wt_path if wt_path.is_file() else None,
            subtitle_style=subtitle_style,
        )
    except CompositorError as exc:
        receipt = {"status": "BLOCKED", "compositor": "unified_ffmpeg_master", "reason": str(exc)}
        _write_json(project / "receipts" / "compose.json", receipt)
        raise M5Blocked(f"compose: {exc}") from None

    final_alias = project / "final" / "final.mp4"
    if out_mp4.is_file() and slug != "final":
        shutil.copy2(out_mp4, final_alias)

    receipt = {
        "schema": "contentops.m5-compose/v2",
        "status": result.get("status", "OK"),
        "compositor": result.get("compositor"),
        "video": _logical_path(result.get("video"), project),
        "subtitles_burned": bool(result.get("subtitles_burned")),
        "subtitle_mode": result.get("subtitle_mode"),
        "cut_stats": result.get("cut_stats"),
        "audio_stats": result.get("audio_stats"),
        "clips": result.get("clips"),
    }
    _write_json(project / "receipts" / "compose.json", receipt)
    return receipt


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
    from contentops.media.qc_canonical import (
        CURRENCY_CURRENT,
        canonical_qc_report,
        render_canonical_qc_markdown,
    )
    from contentops.media.qc_verdict import judge_technical_qc, project_is_account_bound

    proc = hidden_run(
        [python_executable(), str(ROOT / "scripts" / "qc_video.py"), str(project),
         "--video", f"{slug}.mp4"],
        cwd=str(ROOT), timeout=900,
    )
    report_path = project / "receipts" / f"qc-report-{slug}.json"
    legacy_path = project / "receipts" / "qc-report.json"
    if not report_path.is_file() and legacy_path.is_file():
        report_path = legacy_path
    if not report_path.is_file():
        raise M5Blocked(f"qc produced no report: {(proc.stderr or proc.stdout)[-300:]}")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    video = project / "final" / f"{slug}.mp4"
    graded_target = f"project://final/{slug}.mp4"
    has_audio = _has_audio(video)
    canonical = canonical_qc_report(
        report, repo_root=ROOT, project_root=project,
        graded_target=graded_target, currency=CURRENCY_CURRENT,
    )
    canonical["project"] = (
        project.relative_to(ROOT).as_posix() if project.is_relative_to(ROOT) else "project://"
    )
    judged = dict(canonical)
    declared = report.get("graded_target")
    if declared not in (None, "", graded_target):
        judged["graded_target"] = declared
    decision = judge_technical_qc(
        judged, has_audio=has_audio,
        account_bound=project_is_account_bound(project),
        graded_target=graded_target,
    )
    canonical["m5_checks"] = {
        "audio_stream": has_audio,
        "overall": decision["overall"],
        "blocked": decision["blocked"],
        "reason": decision["reason"],
        "historical_exception": decision["historical_exception"],
        "production_ready": False,
        "publish_authorized": False,
    }
    canonical["production_ready"] = False
    canonical["publish_authorized"] = False
    _write_json(report_path, canonical)
    (project / "receipts" / f"qc-report-{slug}.md").write_text(
        render_canonical_qc_markdown(canonical, project_name=project.name), encoding="utf-8"
    )
    if decision["blocked"]:
        raise M5Blocked("QC failed: " + json.dumps(canonical["m5_checks"]))
    return {"report": canonical, "video": str(video)}


def stage_visual_qc(project: Path, slug: str, *, max_static_sec: Optional[float] = None) -> Dict[str, Any]:
    """Run engine-agnostic universal visual + A/V + freeze + MiniMax QC gate.

    Generates ``receipts/qa_contact_sheet.png`` at 0%/20%/40%/60%/80%/95% with
    timestamp and engine-name corner labels. Never depends on Huashu film_gate.py.
    """
    from contentops.media.universal_visual_qc import MAX_STATIC_SEC, run_universal_visual_qc

    video = project / "final" / f"{slug}.mp4"
    if not video.is_file():
        raise M5Blocked("visual QC requires the composed final video")
    video_sha = _file_sha256(video)
    receipts = project / "receipts"
    visual_receipt_path = receipts / "visual-gate.json"
    eff_static = min(MAX_STATIC_SEC, float(max_static_sec)) if max_static_sec else MAX_STATIC_SEC

    try:
        result = run_universal_visual_qc(project=project, slug=slug, video_path=video, max_static_sec=eff_static)
    except Exception as exc:  # noqa: BLE001
        blocked = {
            "schema": "contentops.visual-gate/v2",
            "state": "BLOCKED",
            "reason": f"universal visual QC error: {exc}",
            "video_sha256": video_sha,
            "production_ready": False,
            "publish_authorized": False,
            "human_review": "PENDING_FOUNDER_REVIEW",
        }
        _write_json(visual_receipt_path, blocked)
        raise M5Blocked(blocked["reason"]) from None

    result["video_sha256"] = video_sha
    _write_json(visual_receipt_path, result)
    if result.get("state") in {"BLOCKED", "FAIL"}:
        raise M5Blocked(f"visual motion gate {result['state']}: {result.get('reason')}")
    return result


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
    report = qc["report"]
    fails = [c["id"] for c in report.get("checks", []) if c.get("severity") == "FAIL"]
    warns = [c["id"] for c in report.get("checks", []) if c.get("severity") == "WARN"]
    bundle_id = (bundle or {}).get("bundle_id")
    bundle_sha = (bundle or {}).get("bundle_sha256")

    # A review is bound to the Bundle bytes it saw. If those bytes moved, the
    # old review is revoked rather than left standing next to fresh evidence.
    previous = _read_json_or_none(project / "receipts" / "human-review.json")
    revoked = None
    if previous and bundle_sha is not None:
        reviewed = previous.get("reviewer") or previous.get("decision")
        if reviewed and previous.get("bundle_sha256") != bundle_sha:
            revoked = previous

    voice_check = next((check for check in report.get("checks", [])
                        if check.get("id") == "voice_quality_declared"), {})
    voice_quality = (voice_check.get("voice_quality")
                     or voice_check.get("voice_provider") or "unknown")

    payload = {
        "project": relative_label(project),
        "video": f"{relative_label(project)}/final/{slug}.mp4",
        "engine": "easel",
        "voice_quality": voice_quality,
        "bundle_id": bundle_id,
        "bundle_sha256": bundle_sha,
        "production_ready": False,
        "state": "PENDING_FOUNDER_REVIEW",
        "auto_qc_result": report.get("overall"),
        "auto_qc_checks": len(report.get("checks", [])),
        "auto_qc_fails": fails,
        "auto_qc_warns": warns,
        "reviewer": None,
        "reviewed_at": None,
        "scores": None,
        "decision": None,
        "note": "scores are null until a human fills them; this file is not an approval",
    }
    if revoked:
        payload["review_revoked_reason"] = "BUNDLE_CHANGED"
        payload["revoked_review"] = {
            key: revoked.get(key)
            for key in ("reviewer", "reviewed_at", "decision", "bundle_sha256")
        }
    _write_json(project / "receipts" / "human-review.json", payload)
    return payload


def _guard_checkout(project: Path) -> Dict[str, Any]:
    """Refuse to write into a dirty main checkout; projects/_local/ is exempt."""
    from contentops.media.checkout_guard import ensure_writable_checkout

    return ensure_writable_checkout(project, repo_root=ROOT)


def _require_shared_topic_copy(project: Path, *,
                               projects_root: Optional[Path] = None) -> None:
    """A shared-topic VIDEO child cannot bypass its source or copy reviews."""
    from contentops.workflow import topic_package

    lineage = topic_package.status_child(project, content_format="VIDEO",
                                         projects_root=projects_root)
    if not lineage.get("applicable"):
        return
    if not lineage.get("ok"):
        raise M5Blocked(
            f"shared topic package: {lineage.get('state')}: {lineage.get('detail')}")
    try:
        copy_review.require_approved(project, projects_root=projects_root)
    except copy_review.CopyReviewRequired as exc:
        raise M5Blocked(f"shared format-copy review: {exc}") from None


def build(project: Path, *, skip_compose: bool = False, media_adapter: Any = None,
          narration_provider: Optional[str] = None,
          narration_audio: Optional[Path] = None,
          narration_receipt: Optional[Path] = None,
          narration_voice: Optional[str] = None,
          narration_model: Optional[str] = None,
          temporary_voice: bool = False,
          mock_tts: bool = False,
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
          require_copy_review: bool = True,
          style_preset: Optional[Path | str] = None,
          reference_video: Optional[str] = None,
          template_pack: Optional[str] = None,
          brief_path: Optional[Path | str] = None,
          mock_audio: bool = False,
          mode: str = "REVIEW") -> Dict[str, Any]:
    if not project.is_dir():
        raise M5Blocked(f"project not found: {project}")
    # Same rule as produce_video: no stage of this run may write into a main
    # checkout that already holds unreviewed work.
    _guard_checkout(project)
    _require_shared_topic_copy(project)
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
    if mock_audio:
        config["mock_audio"] = True
    slug = config.get("id") or project.name
    avatar_profile = _load_digital_presenter_profile(config)
    if avatar_profile and avatar_use_decision is not False:
        avatar_provider = avatar_provider or avatar_profile.get("provider")
        avatar_assets_dir = avatar_assets_dir or (
            ROOT / str(avatar_profile.get("asset_dir") or "assert")
        ).resolve()
    if avatar_provider == "minimax-h3":
        reusable_pair_supplied = bool(avatar_intro_video and avatar_outro_video) or has_reusable_avatar_pair(
            project, avatar_assets_dir or (ROOT / "assert"))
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
        if not avatar_generation_confirmed:
            # An unanswered/declined choice disables avatar insertion too;
            # receipt-bound cached clips are not used without human selection.
            avatar_provider = None

    # A router project's copy is final only after the brief bridge writes
    # script.json and claims.json, so its review has to cover those files.
    # The gate therefore sits before narration, not at the draft. A project
    # with no 00_brief/brief.json is a legacy sample and is not retroactively
    # blocked; see copy_review.require_if_brief_driven.
    # In AUTO, draft video rendering can proceed without a separate manual
    # copy sign-off. Source/claim/asset checks still run; final publishing
    # remains separately subject to human review.
    if require_copy_review:
        try:
            copy_review.require_if_brief_driven(project)
        except copy_review.CopyReviewRequired as exc:
            raise M5Blocked(f"copy review: {exc}") from None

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

    is_strict_mode = str(mode or "REVIEW").upper() == "STRICT"
    if is_strict_mode:
        brief_file = project / "00_brief" / "brief.json"
        if brief_file.is_file():
            from contentops.routing.brief import validate_brief_materials

            b_doc = _read_json_or_none(brief_file) or {}
            b_check = validate_brief_materials(b_doc, project=project)
            if not b_check["ok"]:
                raise M5Blocked("STRICT brief.json raw-material contract failed: " + "; ".join(b_check["problems"]))
        if not mock_tts and narration_provider != "existing":
            import lint_copy as _lc

            spoken_text = "\n".join(
                str(row.get("narration") or "").strip()
                for row in (script["script"].get("lines") or [])
                if isinstance(row, dict) and str(row.get("narration") or "").strip()
            )
            if spoken_text:
                lint_res = _lc.lint_copy(spoken_text, mode="video")
                _write_json(project / "receipts" / "copy-lint.json", lint_res)
                if not lint_res["ok"]:
                    first_v = lint_res["violations"][0]
                    raise M5Blocked(
                        f"STRICT copy_lint blocked MiniMax TTS: L{first_v['line']} [{first_v['rule']}] "
                        f"{first_v['detail']} | 建议: {first_v.get('suggestion', '')}"
                    )

    from contentops.routing.brief import resolve_reference_routing

    intent_doc = _read_json_or_none(project / "receipts" / "production-intent.json") or {}
    reference_routing = resolve_reference_routing(
        project,
        account_slug=str(config.get("account_slug") or intent_doc.get("account_slug") or ""),
        intent=intent_doc,
        project_config=config,
        brief_path=(Path(brief_path) if brief_path else None),
        cli_reference_video=reference_video,
        cli_style_preset=(str(style_preset) if style_preset else None),
        cli_template_pack=template_pack,
        root=ROOT,
    )
    style_preset_doc: Optional[Dict[str, Any]] = None
    p_cand = reference_routing.get("style_preset_path")
    if p_cand is not None:
        from contentops.media.style_preset import load_style_preset

        style_preset_doc = load_style_preset(Path(p_cand))

    narration_defaults = _resolve_narration_defaults(config)
    provider = (narration_provider
                or (config.get("narration") or {}).get("provider")
                or narration_defaults.get("provider")
                # MiniMax M Plan is the production default. SAPI is a
                # diagnostic path and must be requested explicitly -- a
                # missing account DNA must never silently degrade narration
                # to the offline mechanical voice.
                or "minimax")
    narration_voice = narration_voice or narration_defaults.get("voice")
    narration_model = narration_model or narration_defaults.get("model") or "speech-2.8-hd"
    acct_slug_resolved = str(config.get("account_slug") or config.get("account_id") or intent_doc.get("account_slug") or "").strip() or None
    nar_cfg = config.get("narration") if isinstance(config.get("narration"), dict) else {}
    narration = run_stage("narration", stage_narration, project, script["script"],
                          provider=provider, narration_audio=narration_audio,
                          narration_receipt=narration_receipt,
                          narration_voice=narration_voice,
                          narration_model=narration_model,
                          temporary_voice=temporary_voice,
                          mock_tts=mock_tts,
                          cost_budget_cny=cost_budget_cny,
                          tts_speed=nar_cfg.get("tts_speed"),
                          target_speech_cps=nar_cfg.get("target_speech_cps"),
                          account_slug=acct_slug_resolved,
                          style_preset_doc=style_preset_doc)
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
                       rerender_shots=rerender_shots,
                       style_preset_doc=style_preset_doc,
                       reference_routing=reference_routing)
    if motion["state"] != "NOT_CONFIGURED":
        stages["motion"] = motion
        assets = run_stage("motion_assets", stage_assets, project,
                           extra_assets=media["assets"])
        stages["assets"] = {"count": len(assets)}
    subtitles = run_stage("subtitles", stage_subtitles, project, script["script"], narration)
    stages["subtitles"] = {"cues": subtitles["cues"]}
    storyboard = run_stage("storyboard", stage_storyboard, project, config,
                            script["script"], narration, subtitles, assets,
                            media_audio=media["audio"],
                            style_preset_doc=style_preset_doc)
    stages["storyboard"] = {
        "shots": storyboard["shots"],
        "bgm": "bgm" in storyboard["storyboard"],
        "sfx": len(storyboard["storyboard"].get("sfx") or []),
    }

    avatar = None
    if avatar_provider:
        if avatar_provider != "minimax-h3":
            stages["avatar"] = {"state": "BLOCKED", "reason": f"unsupported avatar provider {avatar_provider!r}"}
        elif not avatar_quota_budget and not (avatar_intro_video or avatar_outro_video):
            reason = "MiniMax H3 requires an explicit subscription quota budget"
            avatar = {
                "state": "BLOCKED", "provider": "minimax-h3",
                "asset_root": _logical_path(avatar_assets_dir or (ROOT / "assert"), project),
                "blocked_reason": reason, "production_ready": False,
                "publish_authorized": False,
            }
            _write_json(project / "receipts" / "avatar-bookends.json", avatar)
            stages["avatar"] = {
                "state": "BLOCKED", "provider": "minimax-h3",
                "reason": reason, "receipt": "receipts/avatar-bookends.json",
            }
        else:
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
        preset_max_static = (
            float((style_preset_doc.get("pacing") or {}).get("max_static_sec") or 4.0)
            if style_preset_doc
            else None
        )
        visual = run_stage("visual_qc", stage_visual_qc, project, slug, max_static_sec=preset_max_static)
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
    parser.add_argument("--skip-compose", action="store_true")
    parser.add_argument("--narration-provider", default=None,
                        choices=("existing", "minimax_native"),
                        help="default = MiniMax native cloned voice (POST /v1/t2a_v2); "
                             "existing = reuse audio bound to this script by a receipt. "
                             "Windows SAPI and edge-tts fallbacks are disabled.")
    parser.add_argument("--mock-tts", action="store_true",
                        help="Test-only offline mock narration; writes is_mock=true and production_ready=false")
    parser.add_argument("--mock-audio", action="store_true",
                        help="Dev-only mock BGM bed when assets/audio_library/bgm/ is empty; never for production")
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
                    mock_tts=args.mock_tts,
                    mock_audio=args.mock_audio,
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
