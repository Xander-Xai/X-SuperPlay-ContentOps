#!/usr/bin/env python3
"""Run the M5 production chain for one project and write a receipt per stage.

The chain is deliberately narrow and refuses rather than improvises:

    bundle → sources → media_use → claims → assets → script → narration → motion
    → subtitles → storyboard → avatar → compose → QC → visual QC → review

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
import json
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
from contentops.paths import relative_label  # noqa: E402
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
from contentops.workflow import (  # noqa: E402
    copy_review,
    m5_account_dna,
    m5_finalize,
    m5_pipeline,
    m5_primitives,
    m5_source_stages,
)
from contentops.workflow.m5_stage_runner import RunContext  # noqa: E402

RUN_SCHEMA = "contentops.m5-run/v1"
SCRIPT_SCHEMA = "contentops.m5-script/v1"
SILENCE_SECONDS = 0.28


class M5Blocked(RuntimeError):
    """A stage refused to continue; the run records the reason."""


# Shared value/IO/ffprobe primitives live in contentops.workflow.m5_primitives
# (Issue #459) and facade bodies in contentops.workflow.m5_pipeline (Issue #461).
# Every facade below passes the live module globals so runtime monkeypatch seams
# (hidden_run, ROOT, M5Blocked, TRACKED_RECEIPT_DIR, stage callables, ...) stay
# working without the extracted module importing this script.
_sha256 = m5_primitives._sha256
_payload_sha256 = m5_primitives._payload_sha256
_write_json = m5_primitives._write_json
_file_sha256 = m5_primitives._file_sha256
_read_json_or_none = m5_primitives._read_json_or_none
_srt_time = m5_primitives._srt_time
_text_sha = m5_primitives._text_sha
TRACKED_RECEIPT_DIR = m5_primitives.TRACKED_RECEIPT_DIR
MOTION_DISABLED_TOKENS = m5_account_dna.MOTION_DISABLED_TOKENS
SOURCE_REFS_SCHEMA = m5_source_stages.SOURCE_REFS_SCHEMA
VISUAL_MEDIA_KINDS = {"image", "icon", "logo"}
AUDIO_MEDIA_KINDS = {"bgm", "sfx"}


def _select_motion_backend(shot: Dict[str, Any], default: Optional[str]) -> Optional[str]:
    return m5_pipeline._select_motion_backend(shot, default, g=globals())


def _mirror_import_receipt(project: Path, imported: Any) -> str:
    return m5_pipeline._mirror_import_receipt(project, imported, g=globals())


def _read_yaml(path: Path) -> Dict[str, Any]:
    return m5_pipeline._read_yaml(path, g=globals())


def _load_digital_presenter_profile(project_config: Dict[str, Any]) -> Dict[str, Any]:
    return m5_pipeline._load_digital_presenter_profile(project_config, g=globals())


def _motion_backend_token(motion: Any) -> Optional[str]:
    return m5_pipeline._motion_backend_token(motion, g=globals())


def _declared_motion_none(project: Path, motion: Any) -> bool:
    return m5_pipeline._declared_motion_none(project, motion, g=globals())


def require_bookend_decision(profile: Optional[Dict[str, Any]], *,
                             provider: Optional[str] = None,
                             confirmed: bool = False,
                             confirmation: Optional[Dict[str, Any]] = None) -> None:
    m5_pipeline.require_bookend_decision(
        profile, provider=provider, confirmed=confirmed,
        confirmation=confirmation, g=globals())


def _load_narration_profile(project_config: Dict[str, Any]) -> Dict[str, Any]:
    return m5_pipeline._load_narration_profile(project_config, g=globals())


def _resolve_narration_defaults(project_config: Dict[str, Any]) -> Dict[str, Optional[str]]:
    return m5_pipeline._resolve_narration_defaults(project_config, g=globals())


def effective_narration_provider(config: Dict[str, Any],
                                 narration_provider: Optional[str] = None,
                                 defaults: Optional[Dict[str, Optional[str]]] = None) -> str:
    return m5_pipeline.effective_narration_provider(
        config, narration_provider, defaults, g=globals())


def _duration(path: Path) -> float:
    return m5_pipeline._duration(path, g=globals())


def _audio_sample_rate(path: Path) -> int:
    return m5_pipeline._audio_sample_rate(path, g=globals())


# --- stages -----------------------------------------------------------------


def stage_bundle(project: Path, config: Dict[str, Any]) -> Dict[str, Any]:
    return m5_pipeline.stage_bundle(project, config, g=globals())


def _declared_source_refs(project: Path, config: Dict[str, Any]) -> List[Dict[str, Any]]:
    return m5_pipeline._declared_source_refs(project, config, g=globals())


def stage_sources(project: Path, config: Dict[str, Any]) -> Dict[str, Any]:
    return m5_pipeline.stage_sources(project, config, g=globals())


def _media_volume(request: Dict[str, Any], asset_id: str, default: float) -> float:
    return m5_pipeline._media_volume(request, asset_id, default, g=globals())


def _media_sfx_at(request: Dict[str, Any], asset_id: str) -> float:
    return m5_pipeline._media_sfx_at(request, asset_id, g=globals())


def stage_media_use(project: Path, config: Dict[str, Any], *, adapter: Any = None) -> Dict[str, Any]:
    return m5_pipeline.stage_media_use(project, config, adapter=adapter, g=globals())


def stage_bgm_library(project: Path, config: Dict[str, Any], *,
                      media_audio: Optional[Dict[str, Any]] = None,
                      library_manifest: Optional[Path] = None,
                      library_root: Optional[Path] = None) -> Dict[str, Any]:
    return m5_pipeline.stage_bgm_library(
        project, config, media_audio=media_audio,
        library_manifest=library_manifest, library_root=library_root, g=globals())


def stage_bgm_library_mix(project: Path, config: Dict[str, Any], *,
                          bgm_library: Dict[str, Any],
                          narration: Dict[str, Any],
                          measure: Any = None) -> Dict[str, Any]:
    return m5_pipeline.stage_bgm_library_mix(
        project, config, bgm_library=bgm_library, narration=narration,
        measure=measure, g=globals())


def stage_assets(project: Path, extra_assets: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
    return m5_pipeline.stage_assets(project, extra_assets=extra_assets, g=globals())


def stage_claims(project: Path, artifacts: Dict[str, Any]) -> Dict[str, Any]:
    return m5_pipeline.stage_claims(project, artifacts, g=globals())


def _source_snapshot_for_refs(refs: List[Dict[str, Any]],
                             source_assets: List[Dict[str, Any]]) -> Optional[str]:
    return m5_pipeline._source_snapshot_for_refs(refs, source_assets, g=globals())


def _ocr_local_asset_for_placement(project: Path, placement_id: str,
                                   source_assets: List[Dict[str, Any]]) -> Optional[str]:
    return m5_pipeline._ocr_local_asset_for_placement(
        project, placement_id, source_assets, g=globals())


def _forced_render_paths(project: Path, backend: str, asset: str) -> list[Path]:
    return m5_pipeline._forced_render_paths(project, backend, asset, g=globals())


def _forced_render_digest(project: Path, result: Dict[str, Any],
                          placement: str, asset: str) -> str:
    return m5_pipeline._forced_render_digest(
        project, result, placement, asset, g=globals())


def stage_motion(project: Path, config: Dict[str, Any], script: Dict[str, Any], *,
                 require_copy_review: bool,
                 narration: Optional[Dict[str, Any]] = None,
                 rerender_shots: Optional[tuple[str, ...]] = None) -> Dict[str, Any]:
    return m5_pipeline.stage_motion(
        project, config, script, require_copy_review=require_copy_review,
        narration=narration, rerender_shots=rerender_shots, g=globals())


def _load_script(project: Path) -> Dict[str, Any]:
    return m5_pipeline._load_script(project, g=globals())


def stage_script(project: Path, ledger: ClaimLedger, assets: Dict[str, Any]) -> Dict[str, Any]:
    return m5_pipeline.stage_script(project, ledger, assets, g=globals())


def _synthesize_windows(lines: List[Dict[str, Any]], out_dir: Path) -> List[Path]:
    return m5_pipeline._synthesize_windows(lines, out_dir, g=globals())


def _concat_with_pauses(wavs: List[Path], out_path: Path, work: Path, *,
                        pause_seconds: Optional[List[float]] = None) -> List[Dict[str, float]]:
    return m5_pipeline._concat_with_pauses(
        wavs, out_path, work, pause_seconds=pause_seconds, g=globals())


def require_pronunciation_review(script: Dict[str, Any], provider: Optional[str],
                                 narration_audio: Optional[Path],
                                 narration_receipt: Optional[Path]) -> Optional[Dict[str, Any]]:
    return m5_pipeline.require_pronunciation_review(
        script, provider, narration_audio, narration_receipt, g=globals())


def stage_narration(project: Path, script: Dict[str, Any], *, provider: str = "sapi",
                    narration_audio: Optional[Path] = None,
                    narration_receipt: Optional[Path] = None,
                    narration_voice: Optional[str] = None,
                    narration_model: Optional[str] = None,
                    temporary_voice: bool = False,
                    cost_budget_cny: float = 0.0) -> Dict[str, Any]:
    return m5_pipeline.stage_narration(
        project, script, provider=provider,
        narration_audio=narration_audio, narration_receipt=narration_receipt,
        narration_voice=narration_voice, narration_model=narration_model,
        temporary_voice=temporary_voice, cost_budget_cny=cost_budget_cny,
        g=globals())


def _declared_account(config: Dict[str, Any]) -> str:
    return m5_pipeline._declared_account(config, g=globals())


def stage_asr_backcheck(project: Path, config: Dict[str, Any],
                        script: Dict[str, Any],
                        narration: Dict[str, Any], *,
                        transcriber: Optional[Any] = None,
                        online: Optional[Dict[str, Any]] = None,
                        credential_loader: Optional[Any] = None,
                        transport_opener: Optional[Any] = None,
                        now: Optional[Any] = None) -> Dict[str, Any]:
    return m5_pipeline.stage_asr_backcheck(
        project, config, script, narration, transcriber=transcriber,
        online=online, credential_loader=credential_loader,
        transport_opener=transport_opener, now=now, g=globals())


def stage_subtitles(project: Path, script: Dict[str, Any], narration: Dict[str, Any]) -> Dict[str, Any]:
    return m5_pipeline.stage_subtitles(project, script, narration, g=globals())


def _align_shots_to_narration(shots: List[Dict[str, Any]],
                              narration_lines: List[Dict[str, Any]],
                              *, duration_s: float | None = None) -> List[Dict[str, Any]]:
    return m5_pipeline._align_shots_to_narration(
        shots, narration_lines, duration_s=duration_s, g=globals())


def stage_storyboard(project: Path, config: Dict[str, Any], script: Dict[str, Any],
                     narration: Dict[str, Any], subtitles: Dict[str, Any],
                     assets: Dict[str, Any],
                     media_audio: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return m5_pipeline.stage_storyboard(
        project, config, script, narration, subtitles, assets, media_audio,
        g=globals())


def _logical_path(path: Any, project: Path) -> Optional[str]:
    return m5_pipeline._logical_path(path, project, g=globals())


def stage_compose(project: Path, slug: str) -> Dict[str, Any]:
    return m5_pipeline.stage_compose(project, slug, g=globals())


def _registered_asset_path(asset_root: Path, manifest: Dict[str, Any], asset_id: str) -> Path:
    return m5_pipeline._registered_asset_path(
        asset_root, manifest, asset_id, g=globals())


def _run_h3_avatar_clip(project: Path, *, shot_id: str, line: str, role: str,
                        image: Path, voice_reference: Path, quota_budget: str,
                        consent_receipt: Path) -> Dict[str, Any]:
    return m5_pipeline._run_h3_avatar_clip(
        project, shot_id=shot_id, line=line, role=role,
        image=image, voice_reference=voice_reference,
        quota_budget=quota_budget, consent_receipt=consent_receipt, g=globals())


def confirm_avatar_generation(project: Path, *, provider: Optional[str],
                              quota_budget: Optional[str], run_id: str,
                              reusable_clips: bool = False,
                              human_choice: Optional[str] = None,
                              confirmation_receipt: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return m5_pipeline.confirm_avatar_generation(
        project, provider=provider, quota_budget=quota_budget, run_id=run_id,
        reusable_clips=reusable_clips, human_choice=human_choice,
        confirmation_receipt=confirmation_receipt, g=globals())


def _cached_avatar_video_path(project: Path, role: str,
                             expected_refs: set[str],
                             previous: Optional[Dict[str, Any]] = None) -> Optional[Path]:
    return m5_pipeline._cached_avatar_video_path(
        project, role, expected_refs, previous=previous, g=globals())


def has_reusable_avatar_pair(project: Path, asset_root: Path) -> bool:
    return m5_pipeline.has_reusable_avatar_pair(project, asset_root, g=globals())


def stage_avatar(project: Path, slug: str, *, asset_root: Path,
                 quota_budget: Optional[str], intro_line: str, outro_line: str,
                 intro_video: Optional[Path] = None,
                 outro_video: Optional[Path] = None,
                 generation_confirmed: bool = False,
                 confirmation: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return m5_pipeline.stage_avatar(
        project, slug, asset_root=asset_root, quota_budget=quota_budget,
        intro_line=intro_line, outro_line=outro_line,
        intro_video=intro_video, outro_video=outro_video,
        generation_confirmed=generation_confirmed, confirmation=confirmation,
        g=globals())


def _compose_avatar_bookends(project: Path, slug: str, avatar: Dict[str, Any],
                             video: Path) -> Dict[str, Any]:
    return m5_pipeline._compose_avatar_bookends(
        project, slug, avatar, video, g=globals())


def _compose_partial_avatar_preview(project: Path, slug: str, avatar: Dict[str, Any],
                                   main_video: Path, output_video: Path) -> Dict[str, Any]:
    return m5_pipeline._compose_partial_avatar_preview(
        project, slug, avatar, main_video, output_video, g=globals())


def _run_qc(project: Path, target: str = "") -> Dict[str, Any]:
    return m5_pipeline._run_qc(project, target, g=globals())


def _run_visual_qc(project: Path, target: str = "") -> Dict[str, Any]:
    return m5_pipeline._run_visual_qc(project, target, g=globals())


def stage_qc(project: Path, slug: str) -> Dict[str, Any]:
    return m5_pipeline.stage_qc(project, slug, g=globals())


def stage_preflight(project: Path, repo_root: Path = ROOT) -> Dict[str, Any]:
    return m5_pipeline.stage_preflight(project, repo_root=repo_root, g=globals())


def stage_visual_qc(project: Path, slug: str) -> Dict[str, Any]:
    return m5_pipeline.stage_visual_qc(project, slug, g=globals())


def _has_audio(video: Path) -> bool:
    return m5_pipeline._has_audio(video, g=globals())


def stage_review(project: Path, slug: str, qc: Dict[str, Any],
                 bundle: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return m5_pipeline.stage_review(project, slug, qc, bundle, g=globals())


def _guard_checkout(project: Path) -> Dict[str, Any]:
    """Refuse to write into a dirty main checkout; projects/_local/ is exempt."""
    from contentops.media.checkout_guard import ensure_writable_checkout

    return ensure_writable_checkout(project, repo_root=ROOT)


def _complete_video_run(project: Path, slug: str, run_stage, stages: dict, avatar: dict | None):
    """Compatibility facade for the extracted M5 finalization chain."""
    return m5_pipeline._complete_video_run(
        project, slug, run_stage, stages, avatar, g=globals())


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
    return m5_pipeline.build_locked(
        project, context, g=globals(),
        skip_compose=skip_compose, media_adapter=media_adapter,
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
    parser.add_argument("--diagnostic", action="store_true",
                        help="run directly without the production gates; recorded as diagnostic only "
                             "(the official entry is scripts/make_content.py run)")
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
    if not args.diagnostic:
        # Issue #550 / T1: a direct call is not a gate bypass. The official
        # entry is make_content.py run; without --diagnostic this entry runs
        # the same production gates first and refuses when they are open.
        import production_gates

        intent = production_gates.load_intent(project)
        if intent is None:
            print(json.dumps({
                "ok": False, "state": "BLOCKED",
                "reason": "no receipts/production-intent.json; the official entry is "
                          "scripts/make_content.py run. Pass --diagnostic for an "
                          "ungated diagnostic run.",
                "reason_code": "PRODUCTION_INTENT_MISSING",
            }, ensure_ascii=False, indent=2))
            return 4
        try:
            production_gates.require(project, root=ROOT)
        except production_gates.GateError as exc:
            print(json.dumps({
                "ok": False, "state": "BLOCKED", "code": exc.code,
                "reason_code": "PRODUCTION_GATES_BLOCKED", "reason": exc.detail,
            }, ensure_ascii=False, indent=2))
            return 4
    else:
        from datetime import datetime, timezone

        _write_json(project / "receipts" / "m5-diagnostic-run.json", {
            "schema": "contentops.m5-diagnostic-run/v1", "diagnostic": True,
            "reason": "direct m5_production --diagnostic run bypasses make_content gates",
            "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "production_ready": False, "publish_authorized": False,
        })
        print("DIAGNOSTIC ONLY: direct m5_production --diagnostic run; not a "
              "production entry and not approved for delivery.", file=sys.stderr)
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
    if args.diagnostic:
        run = {**run, "diagnostic": True, "production_entry": False}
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
