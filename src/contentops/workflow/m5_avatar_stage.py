"""M5 H3 digital avatar bookend stage (Issue #140 slice).

M5's public stage functions remain in ``scripts/m5_production.py`` for
compatibility. Dependencies are passed explicitly so monkeypatching ``ROOT``
or ``hidden_run`` on the facade continues to apply.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from . import avatar_confirmation


def registered_asset_path(
    asset_root: Path,
    manifest: Dict[str, Any],
    asset_id: str,
    *,
    blocked_error: type[Exception],
    sha256: Callable[[Path], str],
) -> Path:
    """Resolve a local-only asset by its registered hash, tolerating renamed files."""
    row = next((item for item in manifest.get("assets", [])
                if isinstance(item, dict) and item.get("asset_id") == asset_id), None)
    if row is None or not row.get("sha256"):
        raise blocked_error(f"digital avatar asset {asset_id!r} is not registered")
    expected = str(row["sha256"]).casefold()
    declared = asset_root / str(row.get("relative_path") or "")
    candidates = [declared] if declared.is_file() else []
    if not candidates:
        candidates = [p for p in asset_root.rglob("*")
                      if p.is_file() and not p.is_symlink()]
    for candidate in candidates:
        if sha256(candidate).casefold() == expected:
            return candidate.resolve()
    raise blocked_error(f"digital avatar asset {asset_id!r} is missing or its hash changed")


def run_h3_avatar_clip(
    project: Path,
    *,
    shot_id: str,
    line: str,
    role: str,
    image: Path,
    voice_reference: Path,
    quota_budget: str,
    consent_receipt: Path,
    repo_root: Path,
    blocked_error: type[Exception],
    write_json: Callable[[Path, Dict[str, Any]], None],
    sha256: Callable[[Path], str],
    hidden_run: Callable[..., Any],
    python_executable: Callable[[], str],
) -> Dict[str, Any]:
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
    write_json(shot_file, shot)
    proc = hidden_run(
        [python_executable(), str(repo_root / "scripts" / "generate_h3_shot.py"),
         "--shot-file", str(shot_file), "--out-dir", str(work_dir),
         "--shot-id", shot_id, "--mode", "Ref2VA", "--duration", "4",
         "--ratio", "9:16", "--reference-image", str(image),
         "--reference-audio", str(voice_reference), "--quota-budget", quota_budget,
         "--human-confirmation-receipt", str(consent_receipt),
         "--test-objective", f"Generate {role} avatar with registered local references for this production."],
        cwd=str(repo_root), timeout=1800,
    )
    try:
        payload = json.loads(proc.stdout or "{}")
    except ValueError:
        payload = {}
    if proc.returncode != 0 or payload.get("status") != "OK":
        reasons = payload.get("reasons") or payload.get("billing_reasons") or []
        detail = "; ".join(str(item) for item in reasons) or (proc.stderr or proc.stdout or "H3 generation failed")
        raise blocked_error(f"MiniMax H3 {role} failed: {detail[-600:]}")
    video = Path(str(payload.get("canonical_path") or ""))
    if not video.is_absolute():
        video = repo_root / video
    receipt_path = video.with_name(video.name + ".receipt.json")
    if not video.is_file() or not receipt_path.is_file() or not payload.get("task_created"):
        raise blocked_error(f"MiniMax H3 {role} returned without a generated video and provider receipt")
    return {"video": video, "receipt": receipt_path, "sha256": sha256(video),
            "reused": bool(payload.get("reused")),
            "duration_s": payload.get("actual_duration_s"),
            "weekly_before": (payload.get("quota_before") or {}).get("weekly_remaining_percent"),
            "weekly_after": (payload.get("quota_after") or {}).get("weekly_remaining_percent")}


def _confirmed_receipt(
    record: Any,
    *,
    project: Path,
    provider: Optional[str],
    quota: Optional[str],
    repo_root: Optional[Path],
) -> Optional[Dict[str, Any]]:
    """Validate an explicit non-interactive confirmation record against this run.

    The caller (``produce_video``) already verified the signed receipt before
    brief preparation. Re-validating here keeps a forged, partial or expired
    dictionary passed straight to this gate from being accepted as a human
    confirmation, and preserves the complete bound record in the consent file
    the avatar stage and provider both read.
    """
    if record is None:
        return None
    return avatar_confirmation.validate_confirmation(
        record, project=project, provider=provider, quota=quota, repo_root=repo_root)


def confirm_avatar_generation(
    project: Path,
    *,
    provider: Optional[str],
    quota_budget: Optional[str],
    run_id: str,
    reusable_clips: bool = False,
    human_choice: Optional[str] = None,
    confirmation_receipt: Optional[Dict[str, Any]] = None,
    repo_root: Path,
    write_json: Callable[[Path, Dict[str, Any]], None],
) -> Dict[str, Any]:
    """Ask a human whether this run may use MiniMax H3 avatar clips.

    A supplied non-interactive ``confirmation_receipt`` is re-validated against
    the project, current intent, provider, quota and expiry before it can
    confirm the run without a terminal. An explicit ``no`` still declines
    rather than confirming, and without a receipt the interactive prompt /
    fail-closed default is unchanged.
    """
    receipt = (_confirmed_receipt(confirmation_receipt, project=project,
                                  provider=provider, quota=quota_budget,
                                  repo_root=repo_root)
               if provider == "minimax-h3" and confirmation_receipt is not None
               else None)
    if provider != "minimax-h3":
        decision, origin = "NOT_REQUESTED", "provider_not_selected"
        reason = "MiniMax H3 was not requested"
    elif human_choice and human_choice.casefold() in {"no", "n"}:
        decision, origin = "DECLINED", "explicit_human_choice"
        reason = "operator declined MiniMax H3 for this video"
    elif receipt is not None:
        decision, origin = "CONFIRMED", avatar_confirmation.ORIGIN
        reason = (f"non-interactive avatar confirmation receipt signed by {receipt['reviewer']} "
                  f"for {receipt['provider']} quota {receipt['quota']} until {receipt['expires_at']}")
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
        logical_project = resolved_project.relative_to(repo_root.resolve()).as_posix()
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
    if receipt is not None and origin == avatar_confirmation.ORIGIN:
        payload["reviewer"] = receipt["reviewer"]
        payload["confirmation_receipt"] = dict(receipt)
    if provider == "minimax-h3":
        write_json(project / "receipts" / "avatar-generation-consent.json", payload)
    return payload


def cached_avatar_video_path(
    project: Path,
    role: str,
    expected_refs: set[str],
    previous: Optional[Dict[str, Any]] = None,
    *,
    read_json_or_none: Callable[[Path], Optional[Dict[str, Any]]],
    sha256: Callable[[Path], str],
) -> Optional[Path]:
    """Resolve a prior H3 bookend only when its adjacent receipt still verifies."""
    previous = previous if previous is not None else (
        read_json_or_none(project / "receipts" / "avatar-bookends.json") or {})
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
            or receipt.get("output_sha256") != sha256(candidate)
            or not receipt.get("audio_stream_present")
            or not expected_refs.issubset(set(receipt.get("reference_asset_sha256") or []))):
        return None
    return candidate


def has_reusable_avatar_pair(
    project: Path,
    asset_root: Path,
    *,
    blocked_error: type[Exception],
    read_json_or_none: Callable[[Path], Optional[Dict[str, Any]]],
    sha256: Callable[[Path], str],
) -> bool:
    """Whether both prior bookends remain bound to today's registered identity."""
    try:
        manifest = json.loads((asset_root / "asset-manifest.json").read_text(encoding="utf-8"))
        image = registered_asset_path(
            asset_root, manifest, manifest.get("primary", {}).get("presenter_reference", ""),
            blocked_error=blocked_error, sha256=sha256)
        voice = registered_asset_path(
            asset_root, manifest, manifest.get("primary", {}).get("voice_reference", ""),
            blocked_error=blocked_error, sha256=sha256)
        refs = {sha256(image), sha256(voice)}
    except (OSError, ValueError, blocked_error, AttributeError):
        return False
    return all(
        cached_avatar_video_path(
            project, role, refs, read_json_or_none=read_json_or_none, sha256=sha256
        ) is not None
        for role in ("intro", "outro")
    )


def stage_avatar(
    project: Path,
    slug: str,
    *,
    asset_root: Path,
    quota_budget: Optional[str],
    intro_line: str,
    outro_line: str,
    intro_video: Optional[Path] = None,
    outro_video: Optional[Path] = None,
    generation_confirmed: bool = False,
    confirmation: Optional[Dict[str, Any]] = None,
    blocked_error: type[Exception],
    write_json: Callable[[Path, Dict[str, Any]], None],
    read_json_or_none: Callable[[Path], Optional[Dict[str, Any]]],
    sha256: Callable[[Path], str],
    logical_path: Callable[[Any, Path], Optional[str]],
    run_h3_clip_fn: Callable[..., Dict[str, Any]],
    repo_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Generate/cache H3 bookends from registered local assets; leave a preview on partial failure."""
    manifest_path = asset_root / "asset-manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise blocked_error(f"digital avatar asset manifest unavailable: {exc}") from None
    if manifest.get("local_only") is not True or manifest.get("do_not_commit_media") is not True:
        raise blocked_error("digital avatar assets must be explicitly registered as local-only")
    image = registered_asset_path(
        asset_root, manifest, manifest.get("primary", {}).get("presenter_reference", ""),
        blocked_error=blocked_error, sha256=sha256)
    voice = registered_asset_path(
        asset_root, manifest, manifest.get("primary", {}).get("voice_reference", ""),
        blocked_error=blocked_error, sha256=sha256)
    outputs: Dict[str, Any] = {
        "state": "GENERATING", "provider": "minimax-h3",
        "asset_root": logical_path(asset_root, project),
        "image_sha256": sha256(image), "voice_reference_sha256": sha256(voice),
        "audio_mode": "H3 native audio generated from a registered voice reference; not external TTS audio-driven lipsync",
        "generation_confirmation": confirmation or {
            "decision": "NOT_CONFIRMED",
            "human_confirmation": False,
        },
    }
    previous_bookends = read_json_or_none(project / "receipts" / "avatar-bookends.json") or {}
    write_json(project / "receipts" / "avatar-bookends.json", outputs)

    def save_receipt() -> None:
        payload = dict(outputs)
        for name in ("intro", "outro"):
            clip = payload.get(name)
            if isinstance(clip, dict):
                clip = dict(clip)
                clip["video"] = logical_path(clip.get("video"), project)
                clip["receipt"] = logical_path(clip.get("receipt"), project)
                payload[name] = clip
        write_json(project / "receipts" / "avatar-bookends.json", payload)

    try:
        expected_refs = {sha256(image), sha256(voice)}
        reused_any = False
        for role, candidate in (("intro", intro_video), ("outro", outro_video)):
            if candidate is None:
                candidate = cached_avatar_video_path(
                    project, role, expected_refs, previous=previous_bookends,
                    read_json_or_none=read_json_or_none, sha256=sha256)
            if candidate is None:
                continue
            receipt_path = candidate.with_name(candidate.name + ".receipt.json")
            try:
                receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                raise blocked_error(f"H3 {role} reuse requires its provider receipt") from None
            if (not candidate.is_file() or receipt.get("provider") != "minimax_m_plan"
                    or receipt.get("model") != "MiniMax-H3"
                    or receipt.get("credential_class") != "SUBSCRIPTION"
                    or receipt.get("payg_allowed") is not False
                    or receipt.get("output_sha256") != sha256(candidate)
                    or not receipt.get("audio_stream_present")):
                raise blocked_error(f"H3 {role} reuse failed provider, audio, or hash validation")
            if not expected_refs.issubset(set(receipt.get("reference_asset_sha256") or [])):
                raise blocked_error(f"H3 {role} receipt does not match the registered avatar and voice reference")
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
        receipt_origin = (consent_doc.get("origin") == avatar_confirmation.ORIGIN
                          or (confirmation or {}).get("origin") == avatar_confirmation.ORIGIN)
        if missing and receipt_origin:
            try:
                avatar_confirmation.validate_confirmation(
                    consent_doc.get("confirmation_receipt"), project=project,
                    provider=avatar_confirmation.PROVIDER, quota=quota_budget,
                    repo_root=repo_root)
            except avatar_confirmation.AvatarConfirmationError as exc:
                outputs.update({
                    "state": "PARTIAL", "missing_roles": missing,
                    "generation_skipped": True,
                    "blocked_reason": ("non-interactive avatar confirmation receipt was "
                                       f"rejected at stage_avatar ({exc.kind}): {exc.detail}"),
                    "production_ready": False, "publish_authorized": False,
                })
                save_receipt()
                return outputs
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
                raise blocked_error(
                    "MiniMax H3 requires a task-level weekly quota budget in percentage points, "
                    "for example 14pp for two clips"
                )
            task_budget_pp = float(match.group(1))
            required_pp = 7.0 * len(missing)
            if task_budget_pp + 1e-9 < required_pp:
                raise blocked_error(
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
                raise blocked_error(
                    "observed H3 quota use left less than the 7pp clip estimate; "
                    "remaining bookend generation was stopped"
                )
            outputs[role] = run_h3_clip_fn(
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
                    raise blocked_error(
                        f"H3 provider reported {observed_pp:g}pp use above the "
                        f"remaining task budget {remaining_pp:g}pp; no further clip was requested"
                    )
            else:
                quota_used_pp += 7.0
                outputs["quota_usage_estimated"] = True
        if reused_any:
            outputs["reused_provider_outputs"] = True
        outputs["state"] = "READY"
    except blocked_error as exc:
        outputs["state"] = "PARTIAL"
        outputs["blocked_reason"] = str(exc)
        outputs["production_ready"] = False
        save_receipt()
        return outputs
    save_receipt()
    return outputs


def compose_avatar_bookends(
    project: Path,
    slug: str,
    avatar: Dict[str, Any],
    video: Path,
    *,
    repo_root: Path,
    blocked_error: type[Exception],
    write_json: Callable[[Path, Dict[str, Any]], None],
    read_json_or_none: Callable[[Path], Optional[Dict[str, Any]]],
    sha256: Callable[[Path], str],
    logical_path: Callable[[Any, Path], Optional[str]],
    hidden_run: Callable[..., Any],
) -> Dict[str, Any]:
    """Place H3's native-audio intro/outro around the M5 render."""
    if avatar.get("state") != "READY":
        return {"state": avatar.get("state", "NOT_CONFIGURED")}
    intro, outro = avatar["intro"]["video"], avatar["outro"]["video"]
    if not intro.is_file() or not outro.is_file() or not video.is_file():
        raise blocked_error("avatar bookend or composed M5 video disappeared before assembly")
    base_copy = video.with_name(f"{slug}-main-only.mp4")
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
        cwd=str(repo_root), timeout=900,
    )
    if proc.returncode != 0 or not staged.is_file():
        raise blocked_error(f"avatar bookend concat failed: {(proc.stderr or '')[-500:]}")
    staged.replace(video)
    result = {"state": "COMPOSED", "video": logical_path(video, project),
              "main_only": logical_path(base_copy, project),
              "intro_duration_s": avatar["intro"].get("duration_s"),
              "outro_duration_s": avatar["outro"].get("duration_s"),
              "video_sha256": sha256(video), "audio": "H3 native intro and outro audio; M5 audio in the middle",
              "production_ready": False, "publish_authorized": False}
    avatar_receipt_path = project / "receipts" / "avatar-bookends.json"
    avatar_receipt = read_json_or_none(avatar_receipt_path) or {}
    avatar_receipt["composite"] = result
    write_json(avatar_receipt_path, avatar_receipt)
    return result


def compose_partial_avatar_preview(
    project: Path,
    slug: str,
    avatar: Dict[str, Any],
    main_video: Path,
    output_video: Path,
    *,
    repo_root: Path,
    blocked_error: type[Exception],
    write_json: Callable[[Path, Dict[str, Any]], None],
    read_json_or_none: Callable[[Path], Optional[Dict[str, Any]]],
    sha256: Callable[[Path], str],
    logical_path: Callable[[Any, Path], Optional[str]],
    hidden_run: Callable[..., Any],
) -> Dict[str, Any]:
    """Keep an available H3 bookend reviewable without presenting it as complete."""
    if not main_video.is_file() or output_video.resolve() == main_video.resolve():
        raise blocked_error("partial avatar preview needs a distinct output path and a main video")
    segments = []
    for name in ("intro", "outro"):
        row = avatar.get(name)
        candidate = row.get("video") if isinstance(row, dict) else None
        if candidate is not None:
            candidate = Path(candidate)
            if not candidate.is_file():
                raise blocked_error(f"partial avatar preview {name} clip is missing")
            segments.append((name, candidate))
    if not segments:
        raise blocked_error("partial avatar preview has no generated H3 clip to review")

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
         "-movflags", "+faststart", str(staged)], cwd=str(repo_root), timeout=900,
    )
    if proc.returncode != 0 or not staged.is_file():
        raise blocked_error(f"partial avatar preview concat failed: {(proc.stderr or '')[-500:]}")
    staged.replace(output_video)
    result = {
        "state": "PARTIAL_PREVIEW", "video": logical_path(output_video, project),
        "segments": [name for name, _ in ordered],
        "video_sha256": sha256(output_video), "production_ready": False,
        "publish_authorized": False,
    }
    receipt_path = project / "receipts" / "avatar-bookends.json"
    receipt = read_json_or_none(receipt_path) or {}
    receipt["partial_preview"] = result
    write_json(receipt_path, receipt)
    return result
