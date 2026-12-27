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


def effective_narration_provider(config: Dict[str, Any],
                                 narration_provider: Optional[str] = None,
                                 defaults: Optional[Dict[str, Optional[str]]] = None) -> str:
    """The provider the narration stage will actually use for this project.

    Shared by the M5 build and ``produce_video`` so both pronunciation gates
    judge the same effective provider: explicit flag, then project.yaml,
    then account DNA, then the offline SAPI default. Read-only.
    """
    if narration_provider:
        return str(narration_provider)
    declared = (config.get("narration") or {}).get("provider") if isinstance(config, dict) else None
    if declared:
        return str(declared)
    if defaults is None:
        defaults = _resolve_narration_defaults(config if isinstance(config, dict) else {})
    return str((defaults or {}).get("provider") or "sapi")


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
    from contentops.workflow.m5_media_use_stage import media_volume
    return media_volume(request, asset_id, default, blocked_error=M5Blocked)


def _media_sfx_at(request: Dict[str, Any], asset_id: str) -> float:
    from contentops.workflow.m5_media_use_stage import media_sfx_at
    return media_sfx_at(request, asset_id, blocked_error=M5Blocked)


def stage_media_use(project: Path, config: Dict[str, Any], *, adapter: Any = None) -> Dict[str, Any]:
    """Compatibility facade for the extracted M5 optional local media-use stage."""
    from contentops.workflow.m5_media_use_stage import stage_media_use as run_media_use
    return run_media_use(
        project,
        config,
        adapter=adapter,
        blocked_error=M5Blocked,
        rights_error=RightsError,
        validate_declared_asset=validate_declared_asset,
        validate_request_rights=validate_request_rights,
        mirror_import_receipt=_mirror_import_receipt,
        relative_label=relative_label,
        write_json=_write_json,
    )


def stage_bgm_library(project: Path, config: Dict[str, Any], *,
                      media_audio: Optional[Dict[str, Any]] = None,
                      library_manifest: Optional[Path] = None,
                      library_root: Optional[Path] = None) -> Dict[str, Any]:
    """Compatibility facade for the extracted M5 BGM library stage."""
    from contentops.workflow.m5_bgm_library_stage import stage_bgm_library as run_bgm

    return run_bgm(
        project, config, media_audio=media_audio,
        library_manifest=library_manifest, library_root=library_root,
        repo_root=ROOT, blocked_error=M5Blocked, write_json=_write_json,
        relative_label=relative_label,
    )


def stage_bgm_library_mix(project: Path, config: Dict[str, Any], *,
                          bgm_library: Dict[str, Any],
                          narration: Dict[str, Any],
                          measure: Any = None) -> Dict[str, Any]:
    """Compatibility facade for the post-narration measured BGM gain stage."""
    from contentops.workflow.m5_bgm_library_stage import stage_bgm_library_mix as run_mix

    return run_mix(
        project, config, bgm_library=bgm_library, narration=narration,
        repo_root=ROOT, blocked_error=M5Blocked, write_json=_write_json,
        measure=measure,
    )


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
    from contentops.workflow.m5_motion_stage import source_snapshot_for_refs
    return source_snapshot_for_refs(refs, source_assets)


def _ocr_local_asset_for_placement(project: Path, placement_id: str,
                                   source_assets: List[Dict[str, Any]]) -> Optional[str]:
    from contentops.workflow.m5_motion_stage import ocr_local_asset_for_placement
    return ocr_local_asset_for_placement(project, placement_id, source_assets)


def _forced_render_paths(project: Path, backend: str, asset: str) -> list[Path]:
    from contentops.workflow.m5_motion_stage import forced_render_paths
    return forced_render_paths(project, backend, asset, blocked_error=M5Blocked)


def _forced_render_digest(project: Path, result: Dict[str, Any],
                          placement: str, asset: str) -> str:
    from contentops.workflow.m5_motion_stage import forced_render_digest
    return forced_render_digest(
        project, result, placement, asset, blocked_error=M5Blocked)


def stage_motion(project: Path, config: Dict[str, Any], script: Dict[str, Any], *,
                 require_copy_review: bool,
                 narration: Optional[Dict[str, Any]] = None,
                 rerender_shots: Optional[tuple[str, ...]] = None) -> Dict[str, Any]:
    """Compatibility facade for the extracted M5 motion planning and render stage."""
    from contentops.workflow.m5_motion_stage import stage_motion as run_motion
    return run_motion(
        project,
        config,
        script,
        require_copy_review=require_copy_review,
        narration=narration,
        rerender_shots=rerender_shots,
        repo_root=ROOT,
        blocked_error=M5Blocked,
        write_json=_write_json,
        payload_sha256=_payload_sha256,
        declared_motion_none=_declared_motion_none,
        select_motion_backend=_select_motion_backend,
        hidden_run=hidden_run,
        python_executable=python_executable,
    )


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
    from contentops.workflow.m5_narration_stage import synthesize_windows
    return synthesize_windows(
        lines, out_dir, blocked_error=M5Blocked,
        write_json=_write_json, hidden_run=hidden_run,
    )


def _concat_with_pauses(wavs: List[Path], out_path: Path, work: Path) -> List[Dict[str, float]]:
    from contentops.workflow.m5_narration_stage import concat_with_pauses
    return concat_with_pauses(
        wavs, out_path, work, blocked_error=M5Blocked,
        audio_sample_rate=_audio_sample_rate, duration=_duration,
        hidden_run=hidden_run, silence_seconds=SILENCE_SECONDS,
    )


def _text_sha(text: str) -> str:
    from contentops.workflow.m5_narration_stage import text_sha
    return text_sha(text)


def require_pronunciation_review(script: Dict[str, Any], provider: Optional[str],
                                 narration_audio: Optional[Path],
                                 narration_receipt: Optional[Path]) -> Optional[Dict[str, Any]]:
    """Gate opt-in cue pronunciation on current HUMAN_LISTENING local evidence.

    Returns ``None`` when the script has no pronunciation plan, so unconfigured
    projects keep the existing workflow. No synthesis, provider call or ASR is
    performed here; a non-local provider is refused rather than assumed to
    support a cue-level reading override.
    """
    from contentops.workflow.m5_pronunciation import require_review
    return require_review(
        script, provider or "sapi", narration_audio, narration_receipt,
        sha256=_sha256, duration=_duration, blocked_error=M5Blocked)


def stage_narration(project: Path, script: Dict[str, Any], *, provider: str = "sapi",
                    narration_audio: Optional[Path] = None,
                    narration_receipt: Optional[Path] = None,
                    narration_voice: Optional[str] = None,
                    narration_model: Optional[str] = None,
                    temporary_voice: bool = False,
                    cost_budget_cny: float = 0.0) -> Dict[str, Any]:
    """Compatibility facade for the extracted M5 narration synthesis stage."""
    from contentops.workflow.m5_narration_stage import stage_narration as run_narration
    return run_narration(
        project,
        script,
        provider=provider,
        narration_audio=narration_audio,
        narration_receipt=narration_receipt,
        narration_voice=narration_voice,
        narration_model=narration_model,
        temporary_voice=temporary_voice,
        cost_budget_cny=cost_budget_cny,
        blocked_error=M5Blocked,
        write_json=_write_json,
        sha256=_sha256,
        duration=_duration,
        synthesize_windows_fn=_synthesize_windows,
        concat_with_pauses_fn=_concat_with_pauses,
    )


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
                        transcriber: Optional[Any] = None,
                        online: Optional[Dict[str, Any]] = None,
                        credential_loader: Optional[Any] = None,
                        transport_opener: Optional[Any] = None,
                        now: Optional[Any] = None) -> Dict[str, Any]:
    """Compatibility facade for the extracted M5 ASR detector stage."""
    from contentops.workflow import m5_asr_stage

    return m5_asr_stage.stage_asr_backcheck(
        project, config, script, narration, transcriber=transcriber,
        blocked_error=M5Blocked, declared_account=_declared_account,
        sha256=_sha256, text_sha=_text_sha, write_json=_write_json,
        online=online, credential_loader=credential_loader,
        transport_opener=transport_opener, now=now,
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
    from contentops.workflow.m5_avatar_stage import registered_asset_path
    return registered_asset_path(
        asset_root, manifest, asset_id, blocked_error=M5Blocked, sha256=_sha256,
    )


def _run_h3_avatar_clip(project: Path, *, shot_id: str, line: str, role: str,
                        image: Path, voice_reference: Path, quota_budget: str,
                        consent_receipt: Path) -> Dict[str, Any]:
    from contentops.workflow.m5_avatar_stage import run_h3_avatar_clip
    return run_h3_avatar_clip(
        project, shot_id=shot_id, line=line, role=role,
        image=image, voice_reference=voice_reference,
        quota_budget=quota_budget, consent_receipt=consent_receipt,
        repo_root=ROOT, blocked_error=M5Blocked, write_json=_write_json,
        sha256=_sha256, hidden_run=hidden_run, python_executable=python_executable,
    )


def confirm_avatar_generation(project: Path, *, provider: Optional[str],
                              quota_budget: Optional[str], run_id: str,
                              reusable_clips: bool = False,
                              human_choice: Optional[str] = None,
                              confirmation_receipt: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Compatibility facade for the extracted M5 H3 avatar consent helper."""
    from contentops.workflow.m5_avatar_stage import confirm_avatar_generation as confirm_fn
    return confirm_fn(
        project, provider=provider, quota_budget=quota_budget,
        run_id=run_id, reusable_clips=reusable_clips,
        human_choice=human_choice, confirmation_receipt=confirmation_receipt,
        repo_root=ROOT, write_json=_write_json,
    )


def _cached_avatar_video_path(project: Path, role: str,
                             expected_refs: set[str],
                             previous: Optional[Dict[str, Any]] = None) -> Optional[Path]:
    from contentops.workflow.m5_avatar_stage import cached_avatar_video_path
    return cached_avatar_video_path(
        project, role, expected_refs, previous=previous,
        read_json_or_none=_read_json_or_none, sha256=_sha256,
    )


def has_reusable_avatar_pair(project: Path, asset_root: Path) -> bool:
    from contentops.workflow.m5_avatar_stage import has_reusable_avatar_pair as has_pair
    return has_pair(
        project, asset_root, blocked_error=M5Blocked,
        read_json_or_none=_read_json_or_none, sha256=_sha256,
    )


def stage_avatar(project: Path, slug: str, *, asset_root: Path,
                 quota_budget: Optional[str], intro_line: str, outro_line: str,
                 intro_video: Optional[Path] = None,
                 outro_video: Optional[Path] = None,
                 generation_confirmed: bool = False,
                 confirmation: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Compatibility facade for the extracted M5 H3 digital avatar stage."""
    from contentops.workflow.m5_avatar_stage import stage_avatar as run_avatar
    return run_avatar(
        project, slug, asset_root=asset_root, quota_budget=quota_budget,
        intro_line=intro_line, outro_line=outro_line,
        intro_video=intro_video, outro_video=outro_video,
        generation_confirmed=generation_confirmed, confirmation=confirmation,
        blocked_error=M5Blocked, write_json=_write_json,
        read_json_or_none=_read_json_or_none, sha256=_sha256,
        logical_path=_logical_path, run_h3_clip_fn=_run_h3_avatar_clip,
        repo_root=ROOT,
    )


def _compose_avatar_bookends(project: Path, slug: str, avatar: Dict[str, Any],
                             video: Path) -> Dict[str, Any]:
    from contentops.workflow.m5_avatar_stage import compose_avatar_bookends
    return compose_avatar_bookends(
        project, slug, avatar, video, repo_root=ROOT,
        blocked_error=M5Blocked, write_json=_write_json,
        read_json_or_none=_read_json_or_none, sha256=_sha256,
        logical_path=_logical_path, hidden_run=hidden_run,
    )


def _compose_partial_avatar_preview(project: Path, slug: str, avatar: Dict[str, Any],
                                   main_video: Path, output_video: Path) -> Dict[str, Any]:
    from contentops.workflow.m5_avatar_stage import compose_partial_avatar_preview
    return compose_partial_avatar_preview(
        project, slug, avatar, main_video, output_video,
        repo_root=ROOT, blocked_error=M5Blocked, write_json=_write_json,
        read_json_or_none=_read_json_or_none, sha256=_sha256,
        logical_path=_logical_path, hidden_run=hidden_run,
    )


def _run_qc(project: Path, target: str = "") -> Dict[str, Any]:
    import qc_video
    return qc_video.qc(project, target)


def _run_visual_qc(project: Path, target: str = "") -> Dict[str, Any]:
    import qc_visual
    return qc_visual.qc_visual(project, target)


def stage_qc(project: Path, slug: str) -> Dict[str, Any]:
    """Compatibility facade for the extracted M5 technical QC stage."""
    from contentops.workflow import m5_qc_stage

    return m5_qc_stage.stage_qc(
        project, slug, repo_root=ROOT, run_qc=_run_qc,
        has_audio=_has_audio, write_json=_write_json, blocked_error=M5Blocked,
    )


def stage_preflight(project: Path, repo_root: Path = ROOT) -> Dict[str, Any]:
    """Fail closed before high-cost stages when a required runtime is missing."""
    from contentops.workflow import m5_preflight
    from resolve_easel import resolve_easel

    return m5_preflight.run_preflight(
        project, repo_root=repo_root,
        resolve_easel=lambda: resolve_easel(live=False),
        write_json=_write_json, blocked_error=M5Blocked,
    )


def stage_visual_qc(project: Path, slug: str) -> Dict[str, Any]:
    """Compatibility facade for the extracted M5 automated visual-QC stage."""
    from contentops.workflow import m5_visual_qc_stage

    return m5_visual_qc_stage.stage_visual_qc(
        project, slug, repo_root=ROOT, python_executable=python_executable,
        hidden_run=hidden_run, run_qc=_run_visual_qc, file_sha256=_file_sha256,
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


def _complete_video_run(project: Path, slug: str, run_stage, stages: dict, avatar: dict | None):
    """Existing final stages, with one identity and no best-effort approval."""
    if avatar is not None and avatar.get("state") != "READY":
        raise M5Blocked("VIDEO_AVATAR_REQUIRED_NOT_READY")
    compose = run_stage("compose", stage_compose, project, slug)
    composed_avatar = None
    if avatar is not None and avatar.get("state") == "READY":
        try:
            composed_avatar = run_stage(_compose_avatar_bookends.__name__,
                                        _compose_avatar_bookends, project, slug, avatar,
                                        project / "final" / f"{slug}.mp4")
            if not isinstance(composed_avatar, dict) or composed_avatar.get("state") != "COMPOSED":
                raise M5Blocked("VIDEO_AVATAR_POSTPROCESS_NOT_COMPLETE")
            stages["avatar_compose"] = composed_avatar
        except M5Blocked as exc:
            stages["avatar_compose"] = {"state": "BLOCKED", "reason": str(exc),
                                         "production_ready": False}
            avatar_receipt = _read_json_or_none(project / "receipts" / "avatar-bookends.json") or {}
            avatar_receipt["compose_blocked_reason"] = str(exc)
            _write_json(project / "receipts" / "avatar-bookends.json", avatar_receipt)
            raise
    stages["compose"] = {"state": "OK", "video": compose.get("video"),
                         "receipt": "receipts/compose.json",
                         "compose_attempt": compose.get("compose_attempt")}
    from contentops.workflow.m5_transaction import final_identity, check_final
    identity = final_identity(project, slug, compose, composed_avatar)
    qc = run_stage("qc", stage_qc, project, slug)
    report = qc["report"]
    if (report.get("graded_target") != identity["target"]
            or report.get("graded_video_sha256") != identity["video_sha256"]
            or not check_final(project, identity, identity["target"])):
        raise M5Blocked("VIDEO_FINAL_QC_IDENTITY_MISMATCH")
    from contentops.media.qc_verdict import judge_technical_qc, project_is_account_bound
    if judge_technical_qc(report, has_audio=_has_audio(project / "final" / f"{slug}.mp4"),
                          account_bound=project_is_account_bound(project),
                          graded_target=identity["target"])["blocked"]:
        raise M5Blocked("VIDEO_FINAL_TECHNICAL_QC_BLOCKED")
    qc["final_identity"] = identity
    stages["qc"] = {"overall": qc["report"].get("overall"),
                    "audio": qc["report"]["m5_checks"]["audio_stream"]}
    visual = run_stage("visual_qc", stage_visual_qc, project, slug)
    if (visual.get("video_sha256") != identity["video_sha256"]
            or not check_final(project, identity, identity["target"])):
        raise M5Blocked("VIDEO_FINAL_VISUAL_IDENTITY_MISMATCH")
    stages["visual_qc"] = {
        "state": visual["state"], "gate_light": visual.get("gate_light"),
        "receipt": "receipts/visual-gate.json",
        "contact_sheet": visual.get("contact_sheet"),
    }
    from contentops.workflow.m5_review_stage import current_quality_evidence
    quality = current_quality_evidence(project, identity["target"], identity["video_sha256"])
    if quality is None:
        raise M5Blocked("VIDEO_FINAL_QUALITY_EVIDENCE_REQUIRED")
    review = run_stage("human_review_package", stage_review, project, slug, qc,
                       bundle=stages.get("bundle"))
    if (review.get("final_identity") != identity
            or review.get("quality_evidence") != quality
            or review.get("video_sha256") != identity["video_sha256"]
            or not check_final(project, identity, identity["target"])):
        raise M5Blocked("VIDEO_FINAL_REVIEW_IDENTITY_MISMATCH")
    return identity, review


def _build_locked(project: Path, *, skip_compose: bool = False, media_adapter: Any = None,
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

    config = _read_yaml(project / "project.yaml")
    slug = config.get("id") or project.name
    narration_defaults = _resolve_narration_defaults(config)
    provider = effective_narration_provider(config, narration_provider, narration_defaults)
    # Opt-in cue pronunciation on an existing script/script.json is refused
    # before asset import, preflight or any stage writes a file or receipt.
    # stage_narration re-checks as defence-in-depth if a later stage generates
    # or changes script.json.
    current_script = _read_json_or_none(project / "script" / "script.json")
    if isinstance(current_script, dict) and isinstance(current_script.get("lines"), list):
        require_pronunciation_review(current_script, provider,
                                     narration_audio, narration_receipt)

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

    # Required local runtimes are checked before any stage that can generate
    # media, call a provider or compose (Issue #256 AC4). A project that skips
    # compose does not request visual QC and does not pay for this check.
    if not skip_compose:
        preflight = run_stage("preflight", stage_preflight, project, ROOT)
        stages["preflight"] = {
            "state": preflight["state"],
            "receipt": "receipts/m5-preflight.json",
        }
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
    bgm_library = run_stage("bgm_library", stage_bgm_library, project, config,
                            media_audio=media["audio"])
    if bgm_library.get("state") == "OK":
        stages["bgm_library"] = {
            "state": "OK",
            "track": bgm_library["track"]["id"],
            "title": bgm_library["track"]["title"],
            "selection": bgm_library["track"]["selection"],
            "asset_id": bgm_library["asset"]["id"],
            "volume_policy": "measured_after_narration",
            "receipt": "receipts/bgm-library-stage.json",
        }
    else:
        stages["bgm_library"] = {"state": bgm_library.get("state", "DISABLED")}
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
    # The library BGM gain is derived from the actual narration audio and the
    # imported track, never from a configured fixed percentage. Manual and
    # media_use BGM paths are left untouched.
    library_bgm = None
    if bgm_library.get("state") == "OK":
        bgm_mix = run_stage("bgm_library_mix", stage_bgm_library_mix, project, config,
                            bgm_library=bgm_library, narration=narration)
        stages["bgm_library_mix"] = {
            "state": "OK",
            "gain_db": bgm_mix["mix"]["gain_db"],
            "volume": bgm_mix["mix"]["volume"],
            "max_db_below_voice": bgm_mix["mix"]["max_db_below_voice"],
            "measured_margin_db": bgm_mix["mix"]["measured_margin_db"],
            "receipt": bgm_mix["receipt"],
        }
        library_bgm = bgm_mix["audio"]["bgm"]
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
    storyboard_audio = {
        "bgm": library_bgm if library_bgm is not None else media["audio"].get("bgm"),
        "sfx": list(media["audio"].get("sfx") or []),
    }
    storyboard = run_stage("storyboard", stage_storyboard, project, config,
                            script["script"], narration, subtitles, assets,
                            media_audio=storyboard_audio)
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

    identity = None
    review = None
    if skip_compose:
        stages["compose"] = {"state": "NOT_RUN"}
        stages["qc"] = {"state": "NOT_RUN"}
    else:
        identity, review = _complete_video_run(project, slug, run_stage, stages, avatar)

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
        **({"final_identity": identity, "quality_evidence": review["quality_evidence"]}
           if review else {}),
    }
    _write_json(project / "receipts" / "m5-run.json", run)
    return run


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
    _guard_checkout(project)
    from contentops.workflow.m5_transaction import production, VideoTransactionError
    try:
        declared = _read_yaml(project / "project.yaml")
        expected_slug = str(declared.get("id") or project.name)
        with production(project, slugs=(project.name, expected_slug)):
            return _build_locked(
                project, skip_compose=skip_compose, media_adapter=media_adapter,
                narration_provider=narration_provider, narration_audio=narration_audio,
                narration_receipt=narration_receipt, narration_voice=narration_voice,
                narration_model=narration_model, temporary_voice=temporary_voice,
                cost_budget_cny=cost_budget_cny, assets_dir=assets_dir,
                avatar_provider=avatar_provider, avatar_assets_dir=avatar_assets_dir,
                avatar_quota_budget=avatar_quota_budget,
                avatar_intro_line=avatar_intro_line, avatar_outro_line=avatar_outro_line,
                avatar_intro_video=avatar_intro_video, avatar_outro_video=avatar_outro_video,
                avatar_generation_confirmed=avatar_generation_confirmed,
                avatar_confirmation=avatar_confirmation,
                avatar_use_decision=avatar_use_decision, rerender_shots=rerender_shots,
                require_copy_review=require_copy_review,
            )
    except VideoTransactionError as exc:
        raise M5Blocked(str(exc)) from None


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    from contentops.media.checkout_guard import DirtyCheckoutError
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", help="project directory, e.g. projects/m5-easel-pin")
    parser.add_argument("--check-pronunciation", action="store_true",
                        help="read cue plan and optional current audio fingerprints; "
                             "no synthesis or approval")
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
        from contentops.workflow.m5_pronunciation import plan, material, source_metadata
        try:
            script = _load_script(project)
            current = plan(script)
            proof = None
            if current["requires_listening"] and (args.narration_audio or args.narration_receipt):
                previous, actual_sha, actual_duration = source_metadata(
                    Path(args.narration_audio) if args.narration_audio else None,
                    Path(args.narration_receipt) if args.narration_receipt else None,
                    sha256=_sha256, duration=_duration)
                proof = material(script, audio_sha256=actual_sha,
                                 timings=previous.get("lines"), duration_s=actual_duration)
        except (M5Blocked, ValueError, OSError, KeyError, TypeError):
            print(json.dumps({"state": "PRONUNCIATION_INPUT_BLOCKED",
                              "real_voice_synthesis": "NOT_RUN",
                              "real_audio_acceptance": "NOT_RUN",
                              "production_ready": False, "publish_authorized": False}))
            return 4
        print(json.dumps({"state": current["state"], "plan_sha256": current["plan_sha256"],
                          "cues": current["cues"], "review_material": proof,
                          "real_voice_synthesis": "NOT_RUN",
                          "real_audio_acceptance": "NOT_RUN",
                          "production_ready": False, "publish_authorized": False},
                         ensure_ascii=False))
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
