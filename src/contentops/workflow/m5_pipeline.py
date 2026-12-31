"""M5 locked-build pipeline and compatibility facade bodies (Issue #461 slice).

Runs the pre-transaction stage sequence for one M5 project. All stage callables,
I/O helpers, constants and the blocked error type are resolved from the live
module-globals dict passed by ``scripts/m5_production.py`` on every call, so
runtime monkeypatch seams and existing refusal behavior stay unchanged. This
module never imports the script facade and never approves production or
publication.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional


def _select_motion_backend(shot: Dict[str, Any], default: Optional[str], *,
                           g: Dict[str, Any]) -> Optional[str]:
    return g["m5_account_dna"]._select_motion_backend(
        shot, default, blocked_error=g["M5Blocked"])


def _mirror_import_receipt(project: Path, imported: Any, *,
                           g: Dict[str, Any]) -> str:
    return g["m5_primitives"]._mirror_import_receipt(
        project, imported, tracked_dir=g["TRACKED_RECEIPT_DIR"])


def _read_yaml(path: Path, *, g: Dict[str, Any]) -> Dict[str, Any]:
    return g["m5_primitives"]._read_yaml(path, blocked_error=g["M5Blocked"])


def _load_digital_presenter_profile(project_config: Dict[str, Any], *,
                                    g: Dict[str, Any]) -> Dict[str, Any]:
    return g["m5_account_dna"]._load_digital_presenter_profile(
        project_config, repo_root=g["ROOT"])


def _motion_backend_token(motion: Any, *, g: Dict[str, Any]) -> Optional[str]:
    return g["m5_account_dna"]._motion_backend_token(motion)


def _declared_motion_none(project: Path, motion: Any, *,
                          g: Dict[str, Any]) -> bool:
    return g["m5_account_dna"]._declared_motion_none(project, motion)


def require_bookend_decision(profile: Optional[Dict[str, Any]], *,
                             provider: Optional[str] = None,
                             confirmed: bool = False,
                             confirmation: Optional[Dict[str, Any]] = None,
                             g: Dict[str, Any]) -> None:
    g["m5_account_dna"].require_bookend_decision(
        profile, provider=provider, confirmed=confirmed,
        confirmation=confirmation, blocked_error=g["M5Blocked"])


def _load_narration_profile(project_config: Dict[str, Any], *,
                            g: Dict[str, Any]) -> Dict[str, Any]:
    return g["m5_account_dna"]._load_narration_profile(
        project_config, repo_root=g["ROOT"])


def _resolve_narration_defaults(project_config: Dict[str, Any], *,
                                g: Dict[str, Any]) -> Dict[str, Optional[str]]:
    return g["m5_account_dna"]._resolve_narration_defaults(
        project_config, repo_root=g["ROOT"])


def _account_bound(config: Any) -> bool:
    if not isinstance(config, dict):
        return False
    return bool(str(config.get("account_slug") or config.get("account_id") or "").strip())


def effective_narration_provider(config: Dict[str, Any],
                                 narration_provider: Optional[str] = None,
                                 defaults: Optional[Dict[str, Optional[str]]] = None,
                                 *, g: Dict[str, Any]) -> str:
    """The provider the narration stage will actually use for this project.

    SAPI is a diagnostic-only local voice: an account-bound project may not
    resolve to it (explicitly or by fallback), because the production voice
    must come from a real/authorised provider.
    """
    if narration_provider:
        provider = str(narration_provider)
    else:
        declared = None
        if isinstance(config, dict):
            narration = config.get("narration")
            if isinstance(narration, dict):
                declared = narration.get("provider")
        if declared:
            provider = str(declared)
        else:
            if defaults is None:
                defaults = g["_resolve_narration_defaults"](
                    config if isinstance(config, dict) else {})
            provider = str((defaults or {}).get("provider") or "sapi")
    if provider == "sapi" and _account_bound(config):
        raise g["M5Blocked"](
            "NARRATION_PROVIDER_REQUIRED: account projects need a real/authorised "
            "narration provider; sapi is diagnostic only")
    return provider


def _duration(path: Path, *, g: Dict[str, Any]) -> float:
    return g["m5_primitives"]._duration(
        path, hidden_run=g["hidden_run"], blocked_error=g["M5Blocked"])


def _audio_sample_rate(path: Path, *, g: Dict[str, Any]) -> int:
    return g["m5_primitives"]._audio_sample_rate(
        path, hidden_run=g["hidden_run"], blocked_error=g["M5Blocked"])


# --- stage facades -----------------------------------------------------------


def stage_bundle(project: Path, config: Dict[str, Any], *,
                 g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow.m5_bundle_stage import stage_bundle as run_bundle
    return run_bundle(
        project, config, repo_root=g["ROOT"], blocked_error=g["M5Blocked"],
        video_format=g["VIDEO"], load_bundle=g["load_bundle_for_handoff"],
        build_handoff=g["build_handoff"], write_handoff=g["write_handoff"],
        handoff_error=g["HandoffError"])


def _declared_source_refs(project: Path, config: Dict[str, Any], *,
                          g: Dict[str, Any]) -> List[Dict[str, Any]]:
    return g["m5_source_stages"].declared_source_refs(
        project, config, blocked_error=g["M5Blocked"])


def stage_sources(project: Path, config: Dict[str, Any], *,
                  g: Dict[str, Any]) -> Dict[str, Any]:
    return g["m5_source_stages"].stage_sources(
        project, config, repo_root=g["ROOT"],
        source_ref_resolver=g["_declared_source_refs"],
        artifact_builder=g["build_artifacts"], write_json=g["_write_json"])


def _media_volume(request: Dict[str, Any], asset_id: str, default: float, *,
                  g: Dict[str, Any]) -> float:
    from contentops.workflow.m5_media_use_stage import media_volume
    return media_volume(request, asset_id, default, blocked_error=g["M5Blocked"])


def _media_sfx_at(request: Dict[str, Any], asset_id: str, *,
                  g: Dict[str, Any]) -> float:
    from contentops.workflow.m5_media_use_stage import media_sfx_at
    return media_sfx_at(request, asset_id, blocked_error=g["M5Blocked"])


def stage_media_use(project: Path, config: Dict[str, Any], *,
                    adapter: Any = None, g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow.m5_media_use_stage import stage_media_use as run_media_use
    return run_media_use(
        project, config, adapter=adapter, blocked_error=g["M5Blocked"],
        rights_error=g["RightsError"],
        validate_declared_asset=g["validate_declared_asset"],
        validate_request_rights=g["validate_request_rights"],
        mirror_import_receipt=g["_mirror_import_receipt"],
        relative_label=g["relative_label"], write_json=g["_write_json"],
    )


def stage_bgm_library(project: Path, config: Dict[str, Any], *,
                      media_audio: Optional[Dict[str, Any]] = None,
                      library_manifest: Optional[Path] = None,
                      library_root: Optional[Path] = None,
                      g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow.m5_bgm_library_stage import stage_bgm_library as run_bgm
    return run_bgm(
        project, config, media_audio=media_audio,
        library_manifest=library_manifest, library_root=library_root,
        repo_root=g["ROOT"], blocked_error=g["M5Blocked"],
        write_json=g["_write_json"], relative_label=g["relative_label"],
    )


def stage_bgm_library_mix(project: Path, config: Dict[str, Any], *,
                          bgm_library: Dict[str, Any],
                          narration: Dict[str, Any],
                          measure: Any = None,
                          g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow.m5_bgm_library_stage import stage_bgm_library_mix as run_mix
    return run_mix(
        project, config, bgm_library=bgm_library, narration=narration,
        repo_root=g["ROOT"], blocked_error=g["M5Blocked"],
        write_json=g["_write_json"], measure=measure,
    )


def stage_assets(project: Path,
                 extra_assets: Optional[Dict[str, Dict[str, Any]]] = None, *,
                 g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow.m5_asset_stage import stage_assets as verify_assets
    return verify_assets(
        project, extra_assets=extra_assets, repo_root=g["ROOT"],
        blocked_error=g["M5Blocked"], file_sha=g["_sha256"],
        validate_rights=g["validate_declared_asset"],
        rights_error_type=g["RightsError"], write_json=g["_write_json"])


_MATERIAL_PLAN_HINTS = {
    "direct_observation": "capture_terminal_evidence",
    "explanation": "diagram/card",
    "decoration": "decoration/stock",
}


def stage_material_plan(project: Path, root: Path) -> Dict[str, Any]:
    """Report material-needs coverage and write receipts/material-plan.json."""
    from .contract import WorkflowError
    from .m5_primitives import _write_json
    from .visual_route import _MATERIAL, material_plan_required

    plan_path = project / "script" / "material-needs.json"
    if not plan_path.is_file():
        if material_plan_required(project, root):
            raise WorkflowError("VISUAL_MATERIAL_PLAN",
                                "script/material-needs.json is required for this account")
        payload = {
            "schema": "contentops.material-plan/v1",
            "present": False,
            "beats": [],
            "satisfied": 0,
            "unsatisfied": 0,
            "production_ready": False,
        }
        _write_json(project / "receipts" / "material-plan.json", payload)
        return payload
    try:
        document = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        raise WorkflowError("VISUAL_MATERIAL_PLAN", "Unreadable script/material-needs.json.") from None
    beats = document.get("beats") if isinstance(document, dict) else None
    if (not isinstance(beats, list) or not beats
            or document.get("schema") != "contentops.material-needs/v1"):
        raise WorkflowError("VISUAL_MATERIAL_PLAN", "Expected contentops.material-needs/v1 with beats.")
    manifest_path = project / "sources" / "assets.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        manifest = {}
    assets = {}
    for asset in (manifest.get("assets") if isinstance(manifest, dict) else None) or []:
        if isinstance(asset, dict) and isinstance(asset.get("id"), str):
            assets[asset["id"]] = asset
    entries = []
    for beat in beats:
        if not isinstance(beat, dict):
            continue
        need = beat.get("material_need")
        expected = beat.get("expected_evidence")
        asset_id = beat.get("asset_id")
        asset = assets.get(asset_id) if isinstance(asset_id, str) else None
        satisfied = False
        if asset is not None and _MATERIAL.get(str(asset.get("type") or "").upper()) == expected:
            if need == "direct_observation":
                satisfied = (
                    asset.get("evidence_capable") is True
                    and asset.get("generated") is not True
                    and asset.get("local_preview_origin") is not True
                    and asset.get("permission") in {"OWNED", "CREATED_BY_OWNER", "LICENSED"}
                )
            else:
                satisfied = True
        entry = {
            "beat_id": beat.get("beat_id"),
            "material_need": need,
            "expected_evidence": expected,
            "asset_id": asset_id,
            "satisfied": satisfied,
        }
        if not satisfied:
            hint = _MATERIAL_PLAN_HINTS.get(str(need))
            if hint:
                entry["acquisition_hint"] = hint
        entries.append(entry)
    payload = {
        "schema": "contentops.material-plan/v1",
        "present": True,
        "beats": entries,
        "satisfied": sum(1 for row in entries if row["satisfied"]),
        "unsatisfied": sum(1 for row in entries if not row["satisfied"]),
        "production_ready": False,
    }
    _write_json(project / "receipts" / "material-plan.json", payload)
    return payload


def stage_claims(project: Path, artifacts: Dict[str, Any], *,
                 g: Dict[str, Any]) -> Dict[str, Any]:
    return g["m5_source_stages"].stage_claims(
        project, artifacts, repo_root=g["ROOT"],
        blocked_error=g["M5Blocked"], ledger_type=g["ClaimLedger"],
        write_json=g["_write_json"])


def _source_snapshot_for_refs(refs: List[Dict[str, Any]],
                              source_assets: List[Dict[str, Any]], *,
                              g: Dict[str, Any]) -> Optional[str]:
    from contentops.workflow.m5_motion_stage import source_snapshot_for_refs
    return source_snapshot_for_refs(refs, source_assets)


def _ocr_local_asset_for_placement(project: Path, placement_id: str,
                                   source_assets: List[Dict[str, Any]], *,
                                   g: Dict[str, Any]) -> Optional[str]:
    from contentops.workflow.m5_motion_stage import ocr_local_asset_for_placement
    return ocr_local_asset_for_placement(project, placement_id, source_assets)


def _forced_render_paths(project: Path, backend: str, asset: str, *,
                         g: Dict[str, Any]) -> list[Path]:
    from contentops.workflow.m5_motion_stage import forced_render_paths
    return forced_render_paths(project, backend, asset,
                               blocked_error=g["M5Blocked"])


def _forced_render_digest(project: Path, result: Dict[str, Any],
                          placement: str, asset: str, *,
                          g: Dict[str, Any]) -> str:
    from contentops.workflow.m5_motion_stage import forced_render_digest
    return forced_render_digest(
        project, result, placement, asset, blocked_error=g["M5Blocked"])


def stage_motion(project: Path, config: Dict[str, Any], script: Dict[str, Any], *,
                 require_copy_review: bool,
                 narration: Optional[Dict[str, Any]] = None,
                 rerender_shots: Optional[tuple[str, ...]] = None,
                 g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow.m5_motion_stage import stage_motion as run_motion
    return run_motion(
        project, config, script, require_copy_review=require_copy_review,
        narration=narration, rerender_shots=rerender_shots,
        repo_root=g["ROOT"], blocked_error=g["M5Blocked"],
        write_json=g["_write_json"], payload_sha256=g["_payload_sha256"],
        declared_motion_none=g["_declared_motion_none"],
        select_motion_backend=g["_select_motion_backend"],
        hidden_run=g["hidden_run"], python_executable=g["python_executable"],
    )


def _load_script(project: Path, *, g: Dict[str, Any]) -> Dict[str, Any]:
    path = project / "script" / "script.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema") != g["SCRIPT_SCHEMA"]:
        raise g["M5Blocked"](f"script schema is not {g['SCRIPT_SCHEMA']}")
    return payload


def stage_script(project: Path, ledger: Any, assets: Dict[str, Any], *,
                 g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow import m5_script_stage
    return m5_script_stage.stage_script(
        project, ledger, assets, repo_root=g["ROOT"],
        load_script=g["_load_script"], blocked_error=g["M5Blocked"],
        read_json_or_none=g["_read_json_or_none"], write_json=g["_write_json"])


def _synthesize_windows(lines: List[Dict[str, Any]], out_dir: Path, *,
                        g: Dict[str, Any]) -> List[Path]:
    from contentops.workflow.m5_narration_stage import synthesize_windows
    return synthesize_windows(
        lines, out_dir, blocked_error=g["M5Blocked"],
        write_json=g["_write_json"], hidden_run=g["hidden_run"])


def _concat_with_pauses(wavs: List[Path], out_path: Path, work: Path, *,
                        pause_seconds: Optional[List[float]] = None,
                        g: Dict[str, Any]) -> List[Dict[str, float]]:
    from contentops.workflow.m5_narration_stage import concat_with_pauses
    return concat_with_pauses(
        wavs, out_path, work, blocked_error=g["M5Blocked"],
        audio_sample_rate=g["_audio_sample_rate"], duration=g["_duration"],
        hidden_run=g["hidden_run"], silence_seconds=g["SILENCE_SECONDS"],
        pause_seconds=pause_seconds)


def require_pronunciation_review(script: Dict[str, Any], provider: Optional[str],
                                 narration_audio: Optional[Path],
                                 narration_receipt: Optional[Path], *,
                                 g: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    from contentops.workflow.m5_pronunciation import require_review
    return require_review(
        script, provider or "sapi", narration_audio, narration_receipt,
        sha256=g["_sha256"], duration=g["_duration"],
        blocked_error=g["M5Blocked"])


def stage_narration(project: Path, script: Dict[str, Any], *,
                    provider: str = "sapi",
                    narration_audio: Optional[Path] = None,
                    narration_receipt: Optional[Path] = None,
                    narration_voice: Optional[str] = None,
                    narration_model: Optional[str] = None,
                    temporary_voice: bool = False,
                    cost_budget_cny: float = 0.0,
                    g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow.m5_narration_stage import stage_narration as run_narration
    return run_narration(
        project, script, provider=provider,
        narration_audio=narration_audio, narration_receipt=narration_receipt,
        narration_voice=narration_voice, narration_model=narration_model,
        temporary_voice=temporary_voice, cost_budget_cny=cost_budget_cny,
        blocked_error=g["M5Blocked"], write_json=g["_write_json"],
        sha256=g["_sha256"], duration=g["_duration"],
        synthesize_windows_fn=g["_synthesize_windows"],
        concat_with_pauses_fn=g["_concat_with_pauses"])


def _declared_account(config: Dict[str, Any], *,
                      g: Dict[str, Any]) -> str:
    return str(config.get("account_slug") or config.get("account_id") or "").strip()


def stage_asr_backcheck(project: Path, config: Dict[str, Any],
                        script: Dict[str, Any], narration: Dict[str, Any], *,
                        transcriber: Optional[Any] = None,
                        online: Optional[Dict[str, Any]] = None,
                        credential_loader: Optional[Any] = None,
                        transport_opener: Optional[Any] = None,
                        now: Optional[Any] = None,
                        g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow import m5_asr_stage
    return m5_asr_stage.stage_asr_backcheck(
        project, config, script, narration, transcriber=transcriber,
        blocked_error=g["M5Blocked"], declared_account=g["_declared_account"],
        sha256=g["_sha256"], text_sha=g["_text_sha"],
        write_json=g["_write_json"], online=online,
        credential_loader=credential_loader, transport_opener=transport_opener,
        now=now, repo_root=g["ROOT"])


def stage_subtitles(project: Path, script: Dict[str, Any],
                    narration: Dict[str, Any], *,
                    g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow import m5_subtitles_stage
    return m5_subtitles_stage.stage_subtitles(
        project, script, narration, format_time=g["_srt_time"],
        blocked_error=g["M5Blocked"], write_json=g["_write_json"])


def _align_shots_to_narration(shots: List[Dict[str, Any]],
                              narration_lines: List[Dict[str, Any]], *,
                              duration_s: float | None = None,
                              g: Dict[str, Any]) -> List[Dict[str, Any]]:
    from contentops.workflow import m5_storyboard_stage
    return m5_storyboard_stage.align_shots_to_narration(
        shots, narration_lines, blocked_error=g["M5Blocked"],
        duration_s=duration_s)


def stage_storyboard(project: Path, config: Dict[str, Any], script: Dict[str, Any],
                     narration: Dict[str, Any], subtitles: Dict[str, Any],
                     assets: Dict[str, Any],
                     media_audio: Optional[Dict[str, Any]] = None, *,
                     g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow import m5_storyboard_stage
    return m5_storyboard_stage.stage_storyboard(
        project, config, script, narration, subtitles, assets, media_audio,
        repo_root=g["ROOT"], blocked_error=g["M5Blocked"],
        payload_sha256=g["_payload_sha256"],
        relative_label=g["relative_label"], write_json=g["_write_json"],
        align=g["_align_shots_to_narration"])


def _logical_path(path: Any, project: Path, *, g: Dict[str, Any]) -> Optional[str]:
    return g["m5_primitives"]._logical_path(path, project, repo_root=g["ROOT"])


def stage_compose(project: Path, slug: str, *, g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow import m5_compose_stage, renderer_route

    try:
        config = g["_read_yaml"](project / "project.yaml")
    except Exception:  # noqa: BLE001 - unreadable config uses the main-chain route
        config = {}
    try:
        engine = renderer_route.resolve_compose_engine(
            project, config=config, blocked_error=g["M5Blocked"])
    except Exception:
        engine = renderer_route.DEFAULT_COMPOSE_ENGINE
    if engine == "easel":
        import assemble_easel

        def compose():
            return assemble_easel.run(project, out_name=slug)
    else:
        from contentops.workflow.m5_ffmpeg_compose import compose_project

        def compose():
            return compose_project(
                project, out_name=slug, repo_root=g["ROOT"],
                hidden_run=g["hidden_run"], blocked_error=g["M5Blocked"])
    return m5_compose_stage.stage_compose(
        project, slug, compose=compose,
        logical_path=lambda path: g["_logical_path"](path, project),
        write_json=g["_write_json"], blocked_error=g["M5Blocked"])


def _registered_asset_path(asset_root: Path, manifest: Dict[str, Any],
                           asset_id: str, *, g: Dict[str, Any]) -> Path:
    from contentops.workflow.m5_avatar_stage import registered_asset_path
    return registered_asset_path(
        asset_root, manifest, asset_id, blocked_error=g["M5Blocked"],
        sha256=g["_sha256"])


def _run_h3_avatar_clip(project: Path, *, shot_id: str, line: str, role: str,
                        image: Path, voice_reference: Path, quota_budget: str,
                        consent_receipt: Path, g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow.m5_avatar_stage import run_h3_avatar_clip
    return run_h3_avatar_clip(
        project, shot_id=shot_id, line=line, role=role,
        image=image, voice_reference=voice_reference,
        quota_budget=quota_budget, consent_receipt=consent_receipt,
        repo_root=g["ROOT"], blocked_error=g["M5Blocked"],
        write_json=g["_write_json"], sha256=g["_sha256"],
        hidden_run=g["hidden_run"], python_executable=g["python_executable"])


def confirm_avatar_generation(project: Path, *, provider: Optional[str],
                              quota_budget: Optional[str], run_id: str,
                              reusable_clips: bool = False,
                              human_choice: Optional[str] = None,
                              confirmation_receipt: Optional[Dict[str, Any]] = None,
                              g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow.m5_avatar_stage import confirm_avatar_generation as confirm_fn
    return confirm_fn(
        project, provider=provider, quota_budget=quota_budget, run_id=run_id,
        reusable_clips=reusable_clips, human_choice=human_choice,
        confirmation_receipt=confirmation_receipt,
        repo_root=g["ROOT"], write_json=g["_write_json"])


def _cached_avatar_video_path(project: Path, role: str, expected_refs: set[str],
                              previous: Optional[Dict[str, Any]] = None, *,
                              g: Dict[str, Any]) -> Optional[Path]:
    from contentops.workflow.m5_avatar_stage import cached_avatar_video_path
    return cached_avatar_video_path(
        project, role, expected_refs, previous=previous,
        read_json_or_none=g["_read_json_or_none"], sha256=g["_sha256"])


def has_reusable_avatar_pair(project: Path, asset_root: Path, *,
                             g: Dict[str, Any]) -> bool:
    from contentops.workflow.m5_avatar_stage import has_reusable_avatar_pair as has_pair
    return has_pair(
        project, asset_root, blocked_error=g["M5Blocked"],
        read_json_or_none=g["_read_json_or_none"], sha256=g["_sha256"])


def stage_avatar(project: Path, slug: str, *, asset_root: Path,
                 quota_budget: Optional[str], intro_line: str, outro_line: str,
                 intro_video: Optional[Path] = None,
                 outro_video: Optional[Path] = None,
                 generation_confirmed: bool = False,
                 confirmation: Optional[Dict[str, Any]] = None,
                 g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow.m5_avatar_stage import stage_avatar as run_avatar
    return run_avatar(
        project, slug, asset_root=asset_root, quota_budget=quota_budget,
        intro_line=intro_line, outro_line=outro_line,
        intro_video=intro_video, outro_video=outro_video,
        generation_confirmed=generation_confirmed, confirmation=confirmation,
        blocked_error=g["M5Blocked"], write_json=g["_write_json"],
        read_json_or_none=g["_read_json_or_none"], sha256=g["_sha256"],
        logical_path=g["_logical_path"], run_h3_clip_fn=g["_run_h3_avatar_clip"],
        repo_root=g["ROOT"])


def _compose_avatar_bookends(project: Path, slug: str, avatar: Dict[str, Any],
                             video: Path, *, g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow.m5_avatar_stage import compose_avatar_bookends
    return compose_avatar_bookends(
        project, slug, avatar, video, repo_root=g["ROOT"],
        blocked_error=g["M5Blocked"], write_json=g["_write_json"],
        read_json_or_none=g["_read_json_or_none"], sha256=g["_sha256"],
        logical_path=g["_logical_path"], hidden_run=g["hidden_run"])


def _compose_partial_avatar_preview(project: Path, slug: str,
                                    avatar: Dict[str, Any], main_video: Path,
                                    output_video: Path, *,
                                    g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow.m5_avatar_stage import compose_partial_avatar_preview
    return compose_partial_avatar_preview(
        project, slug, avatar, main_video, output_video,
        repo_root=g["ROOT"], blocked_error=g["M5Blocked"],
        write_json=g["_write_json"], read_json_or_none=g["_read_json_or_none"],
        sha256=g["_sha256"], logical_path=g["_logical_path"],
        hidden_run=g["hidden_run"])


def _run_qc(project: Path, target: str = "", *, g: Dict[str, Any]) -> Dict[str, Any]:
    import qc_video
    return qc_video.qc(project, target)


def _run_visual_qc(project: Path, target: str = "", *,
                   g: Dict[str, Any]) -> Dict[str, Any]:
    import qc_visual
    return qc_visual.qc_visual(project, target)


def stage_qc(project: Path, slug: str, *, g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow import m5_qc_stage
    return m5_qc_stage.stage_qc(
        project, slug, repo_root=g["ROOT"], run_qc=g["_run_qc"],
        has_audio=g["_has_audio"], write_json=g["_write_json"],
        blocked_error=g["M5Blocked"])


def stage_preflight(project: Path, repo_root: Optional[Path] = None, *,
                    g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow import m5_preflight
    from resolve_easel import resolve_easel
    return m5_preflight.run_preflight(
        project, repo_root=repo_root if repo_root is not None else g["ROOT"],
        resolve_easel=lambda: resolve_easel(live=False),
        write_json=g["_write_json"], blocked_error=g["M5Blocked"])


def stage_visual_qc(project: Path, slug: str, *,
                    g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow import m5_visual_qc_stage
    return m5_visual_qc_stage.stage_visual_qc(
        project, slug, repo_root=g["ROOT"],
        python_executable=g["python_executable"], hidden_run=g["hidden_run"],
        run_qc=g["_run_visual_qc"], file_sha256=g["_file_sha256"],
        read_json_or_none=g["_read_json_or_none"], write_json=g["_write_json"],
        blocked_error=g["M5Blocked"])


def _has_audio(video: Path, *, g: Dict[str, Any]) -> bool:
    return g["m5_primitives"]._has_audio(video, hidden_run=g["hidden_run"])


def stage_review(project: Path, slug: str, qc: Dict[str, Any],
                 bundle: Optional[Dict[str, Any]] = None, *,
                 g: Dict[str, Any]) -> Dict[str, Any]:
    from contentops.workflow import m5_review_stage
    return m5_review_stage.stage_review(
        project, slug, qc, bundle,
        read_json_or_none=g["_read_json_or_none"], write_json=g["_write_json"])


def _complete_video_run(project: Path, slug: str, run_stage: Any,
                        stages: dict, avatar: dict | None, *,
                        g: Dict[str, Any]):
    return g["m5_finalize"].complete_video_run(
        project, slug, run_stage, stages, avatar,
        stage_compose=g["stage_compose"],
        compose_avatar_bookends=g["_compose_avatar_bookends"],
        stage_qc=g["stage_qc"], stage_visual_qc=g["stage_visual_qc"],
        stage_review=g["stage_review"], has_audio=g["_has_audio"],
        read_json_or_none=g["_read_json_or_none"],
        write_json=g["_write_json"], blocked_error=g["M5Blocked"])


# --- locked build stage sequence ---------------------------------------------


def build_locked(
    project: Path,
    context: Any,
    *,
    g: Dict[str, Any],
    skip_compose: bool = False,
    media_adapter: Any = None,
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
    require_copy_review: bool = True,
) -> Dict[str, Any]:
    """The existing locked stage sequence, with one identity and no approval."""
    stages = context.stages
    timings = context.timings
    run_stage = context.run_stage
    root = g["ROOT"]

    config = g["_read_yaml"](project / "project.yaml")
    slug = config.get("id") or project.name
    narration_defaults = g["_resolve_narration_defaults"](config)
    provider = g["effective_narration_provider"](
        config, narration_provider, narration_defaults)
    # Opt-in cue pronunciation on an existing script/script.json is refused
    # before asset import, preflight or any stage writes a file or receipt.
    current_script = g["_read_json_or_none"](project / "script" / "script.json")
    if isinstance(current_script, dict) and isinstance(current_script.get("lines"), list):
        g["require_pronunciation_review"](
            current_script, provider, narration_audio, narration_receipt)

    _, recorded_avatar_decision = g["m5_account_dna"].recorded_bookend_intent(
        project, blocked_error=g["M5Blocked"])
    confirmation_confirmed = (avatar_confirmation or {}).get("decision") == "CONFIRMED"
    if recorded_avatar_decision is False:
        g["m5_account_dna"].enforce_bookend_opt_out(
            False, provider=avatar_provider, intro_video=avatar_intro_video,
            outro_video=avatar_outro_video,
            positive_choice=(avatar_use_decision is True or avatar_generation_confirmed is True
                             or confirmation_confirmed),
            blocked_error=g["M5Blocked"])
        avatar_use_decision = False
    g["m5_account_dna"].enforce_bookend_opt_out(
        avatar_use_decision, provider=avatar_provider, intro_video=avatar_intro_video,
        outro_video=avatar_outro_video,
        positive_choice=(avatar_generation_confirmed is True or confirmation_confirmed),
        blocked_error=g["M5Blocked"])

    if assets_dir is not None:
        from contentops.media.local_assets import LocalAssetError, import_local_assets
        try:
            imported = run_stage("user_assets", import_local_assets, assets_dir,
                                 project, repo_root=root)
        except LocalAssetError as exc:
            raise g["M5Blocked"](f"user asset import: {exc}") from None
        stages["user_assets"] = {
            "state": "IMPORTED_LOCAL_PREVIEW_ONLY",
            "count": len(imported["assets"]),
            "receipt": "receipts/user-assets-import.json",
            "distribution_authorized": False,
            "evidence_capable": False,
        }

    # Required local runtimes are checked before any stage that can generate
    # media, call a provider or compose (Issue #256 AC4).
    if not skip_compose:
        preflight = run_stage("preflight", g["stage_preflight"], project, root)
        stages["preflight"] = {
            "state": preflight["state"],
            "receipt": "receipts/m5-preflight.json",
        }
    avatar_profile = g["_load_digital_presenter_profile"](config)
    if avatar_profile and avatar_use_decision is False:
        avatar_profile = {}
    if avatar_profile and avatar_use_decision is not False:
        avatar_provider = avatar_provider or avatar_profile.get("provider")
        avatar_assets_dir = avatar_assets_dir or (
            root / str(avatar_profile.get("asset_dir") or "assert")
        ).resolve()
    if avatar_profile and avatar_use_decision is not False and not avatar_provider:
        raise g["M5Blocked"](
            "account DNA enables digital_presenter but names no provider; refusing "
            "to silently skip the requested bookends"
        )
    if avatar_provider == "minimax-h3":
        reusable_pair_supplied = bool(avatar_intro_video and avatar_outro_video) or g["has_reusable_avatar_pair"](
            project, avatar_assets_dir or (root / "assert"))
        if avatar_generation_confirmed is None and avatar_use_decision is True:
            avatar_generation_confirmed = True
            avatar_confirmation = avatar_confirmation or {
                "decision": "CONFIRMED", "human_confirmation": True,
                "origin": "caller",
            }
        if avatar_generation_confirmed is None:
            avatar_confirmation = g["confirm_avatar_generation"](
                project, provider=avatar_provider, quota_budget=avatar_quota_budget,
                run_id=f"m5-{int(g['time'].time())}",
                reusable_clips=reusable_pair_supplied)
            avatar_generation_confirmed = avatar_confirmation.get("decision") == "CONFIRMED"
        elif avatar_confirmation is None:
            avatar_confirmation = {
                "decision": "CONFIRMED" if avatar_generation_confirmed else "NOT_CONFIRMED",
                "human_confirmation": bool(avatar_generation_confirmed),
                "origin": "caller",
            }
        # Fail closed on a rejected/undecided bookend instead of dropping it.
        g["require_bookend_decision"](
            avatar_profile, provider=avatar_provider,
            confirmed=bool(avatar_generation_confirmed),
            confirmation=avatar_confirmation)

    # A router project's copy is final only after the brief bridge writes
    # script.json and claims.json, so its review has to cover those files.
    # In AUTO, draft video rendering can proceed without a separate manual
    # copy sign-off; final publishing remains separately subject to review.
    reviewed_copy = None
    if require_copy_review:
        try:
            reviewed_copy = g["copy_review"].require_if_brief_driven(project)
        except g["copy_review"].CopyReviewRequired as exc:
            raise g["M5Blocked"](f"copy review: {exc}") from None

    bundle = run_stage("bundle", g["stage_bundle"], project, config)

    from production_gates import ensure_source_refs

    ensure_source_refs(project, root)
    if bundle["state"] != "NOT_CONFIGURED":
        stages["bundle"] = bundle
    sources = run_stage("sources", g["stage_sources"], project, config)
    stages["sources"] = {"count": sources["count"]}
    media = run_stage("media_use", g["stage_media_use"], project, config,
                      adapter=media_adapter)
    stages["media_use"] = {
        "state": media["state"], "count": media["count"],
        "bgm": bool(media["audio"]["bgm"]), "sfx": len(media["audio"]["sfx"]),
    }
    bgm_library = run_stage("bgm_library", g["stage_bgm_library"], project, config,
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
    claims = run_stage("claims", g["stage_claims"], project,
                       sources["artifacts"])
    stages["claims"] = {"count": claims["count"]}
    script_payload = g["_load_script"](project)
    assets = run_stage("assets", g["stage_assets"], project,
                       extra_assets=media["assets"])
    stages["assets"] = {"count": len(assets)}
    from .contract import WorkflowError
    try:
        material_plan = stage_material_plan(project, root)
    except WorkflowError as exc:
        raise g["M5Blocked"](f"{exc.code}: {exc.detail}") from None
    stages["material_plan"] = {
        "present": bool(material_plan.get("present")),
        "beats": len(material_plan.get("beats") or []),
        "satisfied": material_plan.get("satisfied", 0),
        "unsatisfied": material_plan.get("unsatisfied", 0),
        "receipt": "receipts/material-plan.json",
    }
    script = run_stage("script", g["stage_script"], project,
                       claims["ledger"], assets)
    stages["script"] = {"lines": script["lines"]}
    narration_voice = narration_voice or narration_defaults.get("voice")
    narration_model = narration_model or narration_defaults.get("model") or "speech-2.8-hd"
    narration = run_stage("narration", g["stage_narration"], project, script["script"],
                          provider=provider, narration_audio=narration_audio,
                          narration_receipt=narration_receipt,
                          narration_voice=narration_voice,
                          narration_model=narration_model,
                          temporary_voice=temporary_voice,
                          cost_budget_cny=cost_budget_cny)
    from contentops.workflow.m5_storyboard_stage import validate_storyboard_inputs
    run_stage("narration_timeline", validate_storyboard_inputs,
              script["script"], narration, blocked_error=g["M5Blocked"])
    stages["narration"] = {"duration_s": narration["duration_s"],
                           "engine": narration["engine"],
                           "provider": narration.get("voice_provider", provider)}
    # The library BGM gain is derived from the actual narration audio and the
    # imported track, never from a configured fixed percentage.
    library_bgm = None
    if bgm_library.get("state") == "OK":
        bgm_mix = run_stage("bgm_library_mix", g["stage_bgm_library_mix"],
                            project, config, bgm_library=bgm_library,
                            narration=narration)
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
    # skipped the backcheck is recorded as NOT_RUN, which is not a pass.
    if not skip_compose:
        asr = run_stage("asr_backcheck", g["stage_asr_backcheck"], project, config,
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
    motion = run_stage("motion", g["stage_motion"], project, config, script["script"],
                       require_copy_review=require_copy_review, narration=narration,
                       rerender_shots=rerender_shots)
    if motion["state"] != "NOT_CONFIGURED":
        stages["motion"] = motion
        assets = run_stage("motion_assets", g["stage_assets"], project,
                           extra_assets=media["assets"])
        stages["assets"] = {"count": len(assets)}
    subtitles = run_stage("subtitles", g["stage_subtitles"], project,
                          script["script"], narration)
    stages["subtitles"] = {"cues": subtitles["cues"]}
    storyboard_audio = {
        "bgm": library_bgm if library_bgm is not None else media["audio"].get("bgm"),
        "sfx": list(media["audio"].get("sfx") or []),
    }
    storyboard = run_stage("storyboard", g["stage_storyboard"], project, config,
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
            raise g["M5Blocked"](f"unsupported avatar provider {avatar_provider!r}")
        asset_root = (avatar_assets_dir or (root / "assert")).resolve()
        intro_line = avatar_intro_line or str(
            avatar_profile.get("intro_line") or "本期我们来拆解一个关键问题。"
        )
        outro_line = avatar_outro_line or str(
            avatar_profile.get("outro_line") or "关注我，继续拆解 AI 技术。"
        )
        try:
            avatar = run_stage("avatar", g["stage_avatar"], project, slug,
                               asset_root=asset_root,
                               quota_budget=avatar_quota_budget,
                               intro_line=intro_line, outro_line=outro_line,
                               intro_video=avatar_intro_video,
                               outro_video=avatar_outro_video,
                               generation_confirmed=bool(avatar_generation_confirmed),
                               confirmation=avatar_confirmation)
        except g["M5Blocked"] as exc:
            avatar = {"state": "BLOCKED", "blocked_reason": str(exc),
                      "production_ready": False}
            g["_write_json"](project / "receipts" / "avatar-bookends.json", avatar)
        stages["avatar"] = {
            "state": avatar.get("state"), "provider": avatar.get("provider", avatar_provider),
            "receipt": "receipts/avatar-bookends.json",
            "audio_mode": avatar.get("audio_mode"),
            "blocked_reason": avatar.get("blocked_reason"),
        }
        # A confirmed decision that produced no usable bookends is a failed
        # production, never a QC_PASSED film with the declared opening missing.
        if avatar.get("state") != "READY":
            raise g["M5Blocked"](
                "digital-human bookends are declared but not ready: "
                + str(avatar.get("blocked_reason") or avatar.get("state")))

    identity = None
    review = None
    if skip_compose:
        stages["compose"] = {"state": "NOT_RUN"}
        stages["qc"] = {"state": "NOT_RUN"}
    else:
        identity, review = g["_complete_video_run"](
            project, slug, run_stage, stages, avatar)

    run = {
        "schema": g["RUN_SCHEMA"],
        "project": g["relative_label"](project),
        "stages": stages,
        "stage_timings_seconds": timings,
        "production_ready": False,
        "copy_review_required_for_render": require_copy_review,
        **({"shared_copy_id": reviewed_copy["shared_copy_id"],
            "copy_sha256": reviewed_copy["copy_sha256"]}
           if reviewed_copy and reviewed_copy.get("shared_copy_id") else {}),
        "human_review": "PENDING_FOUNDER_REVIEW" if review else "NOT_RUN",
        **({"final_identity": identity, "quality_evidence": review["quality_evidence"]}
           if review else {}),
    }
    g["_write_json"](project / "receipts" / "m5-run.json", run)
    return run
