"""M5 motion planning and local Huashua/clip render stage (Issue #140 slice).

M5's public stage function remains in ``scripts/m5_production.py`` for
compatibility. Dependencies are passed explicitly so monkeypatching ``ROOT``
or ``hidden_run`` on the facade continues to apply.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from contentops.media.probe import HashCache


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    """Replace one manifest atomically so a crash cannot leave it truncated."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=f".{path.name}-", suffix=".tmp",
                                     delete=False, newline="\n") as stream:
        temporary = Path(stream.name)
    try:
        temporary.write_bytes(
            (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _apply_manifest_batch(project: Path, entries: List[Dict[str, Any]],
                          blocked_error: type[Exception]) -> None:
    """Merge every shot's manifest rows and write each manifest once."""
    if not entries:
        return
    sources_path = project / "sources" / "assets.json"
    script_path = project / "script" / "assets.json"
    try:
        if sources_path.is_file():
            sources = json.loads(sources_path.read_text(encoding="utf-8"))
        else:
            sources = {"schema": "contentops.m5-source-assets/v1", "assets": []}
        if script_path.is_file():
            script_assets = json.loads(script_path.read_text(encoding="utf-8"))
        else:
            script_assets = {"schema": "contentops.m5-script-assets/v1", "assets": {}}
    except (OSError, ValueError) as exc:
        raise blocked_error(f"ASSET_MANIFEST_INVALID: {exc}") from None
    assets = sources.get("assets")
    if not isinstance(assets, list):
        raise blocked_error("M5_ASSET_MANIFEST_INVALID: assets must be a list")
    mapped = script_assets.get("assets")
    if not isinstance(mapped, dict):
        raise blocked_error("SCRIPT_ASSET_MAP_INVALID: expected script/assets.json assets object")
    for row in entries:
        source_entry = row.get("source") if isinstance(row, dict) else None
        script_entry = row.get("script") if isinstance(row, dict) else None
        asset_id = str(row.get("asset_id") or "") if isinstance(row, dict) else ""
        if (not isinstance(source_entry, dict) or not isinstance(script_entry, dict)
                or not asset_id or str(source_entry.get("id") or "") != asset_id):
            raise blocked_error(f"ASSET_MANIFEST_INVALID: malformed batch entry {asset_id!r}")
        repo_path = str(source_entry.get("repo_path") or "")
        if not repo_path:
            raise blocked_error(f"ASSET_MANIFEST_INVALID: {asset_id} has no repo_path")
        replaced = False
        for index, old in enumerate(assets):
            if isinstance(old, dict) and str(old.get("id") or "") == asset_id:
                if old.get("repo_path") not in (None, repo_path):
                    raise blocked_error(f"ASSET_ID_COLLISION:{asset_id} points to another path")
                assets[index] = {**old, **source_entry}
                replaced = True
                break
        if not replaced:
            assets.append(dict(source_entry))
        mapped[asset_id] = dict(script_entry)
    sources["assets"] = assets
    if "schema" not in sources:
        sources["schema"] = "contentops.m5-source-assets/v1"
    script_assets["assets"] = mapped
    if "schema" not in script_assets:
        script_assets["schema"] = "contentops.m5-script-assets/v1"
    _atomic_write_json(sources_path, sources)
    _atomic_write_json(script_path, script_assets)


def source_snapshot_for_refs(
    refs: List[Dict[str, Any]],
    source_assets: List[Dict[str, Any]],
) -> Optional[str]:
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


def ocr_local_asset_for_placement(
    project: Path,
    placement_id: str,
    source_assets: List[Dict[str, Any]],
) -> Optional[str]:
    """Return a registered local screenshot only when OCR matched this beat."""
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


def stage_motion(
    project: Path,
    config: Dict[str, Any],
    script: Dict[str, Any],
    *,
    require_copy_review: bool,
    narration: Optional[Dict[str, Any]] = None,
    rerender_shots: Optional[tuple[str, ...]] = None,
    repo_root: Path,
    blocked_error: type[Exception],
    write_json: Callable[[Path, Dict[str, Any]], None],
    payload_sha256: Callable[[Dict[str, Any]], str],
    declared_motion_none: Callable[[Path, Any], bool],
    select_motion_backend: Callable[[Dict[str, Any], Optional[str]], Optional[str]],
    hidden_run: Callable[..., Any],
    python_executable: Callable[[], str],
) -> Dict[str, Any]:
    """Render account-profile or explicitly planned local Huashua clips."""
    declared_motion = config.get("motion")
    motion = declared_motion if isinstance(declared_motion, dict) else {}
    from contentops.media.storyboard_adapter import validate_roll_plan, StoryboardContractError
    try:
        explicit_roll = validate_roll_plan(script.get("lines") or [], script.get("visual_shots"))
    except StoryboardContractError as exc:
        raise blocked_error(str(exc)) from None
    animate_ids = ({row["shot_id"] for row in script["visual_shots"] if row["motion_mode"] == "ANIMATE"}
                   if explicit_roll else None)
    if animate_ids is not None and not animate_ids:
        if rerender_shots or motion.get("shot_plan"):
            raise blocked_error("AB_ROLL_SOURCE_ONLY: remove stale motion plan; do not replace reviewed source clips")
        write_json(project / "receipts" / "motion-stage.json", {
            "schema": "contentops.m5-motion-stage/v1", "backend": "SOURCE_ONLY",
            "state": "OK", "script_sha256": payload_sha256(script),
            "shots": [], "production_ready": False})
        return {"state": "OK", "backend": "SOURCE_ONLY", "shots": 0}
    if declared_motion_none(project, declared_motion):
        if animate_ids:
            raise blocked_error("AB_ROLL_MOTION_DISABLED: selected ANIMATE shots need a valid renderer")
        if rerender_shots:
            raise blocked_error(
                "cannot re-render a motion placement: motion is explicitly disabled")
        write_json(project / "receipts" / "motion-stage.json", {
            "schema": "contentops.m5-motion-stage/v1",
            "backend": None,
            "state": "NOT_CONFIGURED",
            "reason": "motion:none is an explicit human decision",
            "script_sha256": payload_sha256(script),
            "shots": [],
            "production_ready": False,
        })
        return {"state": "NOT_CONFIGURED", "shots": 0}
    account_id = str(config.get("account_slug") or config.get("account_id") or "")
    dna_path = repo_root / "config" / "accounts" / f"{account_id}.json" if account_id else None
    account_dna = None
    if dna_path and dna_path.is_file():
        try:
            account_dna = json.loads(dna_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise blocked_error(f"account DNA is invalid: {account_id}") from None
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
        raise blocked_error(f"unsupported motion backend {default_backend!r}")
    default_backend = normalized_default
    if not default_backend:
        default_backend = None
    if default_backend is None:
        if animate_ids:
            raise blocked_error("AB_ROLL_MOTION_REQUIRED: selected ANIMATE shots need a valid renderer")
        if rerender_shots:
            raise blocked_error("cannot re-render a motion placement: no Huashu backend is configured")
        write_json(project / "receipts" / "motion-stage.json", {
            "schema": "contentops.m5-motion-stage/v1",
            "backend": None,
            "state": "NOT_CONFIGURED",
            "script_sha256": payload_sha256(script),
            "shots": [],
            "production_ready": False,
        })
        return {"state": "NOT_CONFIGURED", "shots": 0}
    plan_arg = str(motion.get("shot_plan") or "").strip()
    if not plan_arg and default_backend in CLIP_BACKENDS:
        raise blocked_error(
            "a clip backend needs an explicit motion.shot_plan; "
            "the Huashu auto-plan is not a substitute"
        )
    if not plan_arg:
        if not account_id or not account_dna or not narration:
            raise blocked_error("automatic Huashua motion needs account DNA and measured narration")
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
                    raise blocked_error(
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
                ocr_asset_id = ocr_local_asset_for_placement(
                    project, placement, source_assets)
                snapshot_id = (None if ocr_asset_id else
                               source_snapshot_for_refs(artifacts, source_assets))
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
                if explicit_roll:
                    # The reviewed visual plan names its evidence/material. Auto
                    # planning must not substitute it with a different OCR or
                    # source snapshot, even when another image looks relevant.
                    line["asset_id"] = requested_asset_id
                elif requested_matches_claim:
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
            plan_script = {**script, "lines": semantic_lines,
                           "visual_shots": enriched_visuals}
            generated = build_auto_plan(
                project=project, account_id=account_id, account_dna=account_dna,
                script=plan_script, narration=narration,
                source_assets={str(item.get("id")): item for item in source_assets},
            )
            if default_backend == "huashu-motion":
                from huashu_motion_backend import author_auto_film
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
                        raise blocked_error(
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
            raise blocked_error(f"automatic Huashua shot plan: {exc}") from None
        plan_arg = generated["path"].relative_to(project).as_posix()
        motion = {**motion, "shot_plan": plan_arg,
                  "plan_sha256": generated["input_sha256"], "auto_profile": True}
    plan_path = (project / plan_arg).resolve()
    try:
        plan_path.relative_to(project.resolve())
    except ValueError:
        raise blocked_error("motion.shot_plan must stay inside the project") from None
    if not plan_path.is_file():
        raise blocked_error(f"motion shot plan is missing: {plan_arg}")
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise blocked_error(f"motion shot plan is invalid: {exc}") from None
    shots = plan.get("shots") if isinstance(plan, dict) else None
    if not isinstance(shots, list) or not shots:
        raise blocked_error("motion shot plan must contain a non-empty shots list")
    script_assets = project / "script" / "assets.json"
    if not script_assets.exists():
        write_json(script_assets, {"schema": "contentops.m5-script-assets/v1",
                                   "assets": {}})
    else:
        try:
            mapped = json.loads(script_assets.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise blocked_error(f"script asset map is invalid: {exc}") from None
        if not isinstance(mapped, dict) or not isinstance(mapped.get("assets"), dict):
            raise blocked_error("script/assets.json must contain an assets object")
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
                raise blocked_error("motion visual shot must map to a segment and shot_id")
            if placement_id in line_by_id:
                raise blocked_error(f"duplicate motion placement: {placement_id}")
            line_by_id[placement_id] = {
                **original, **visual_row, "id": placement_id,
                "segment_id": segment_id,
                "asset_id": visual_row.get("asset_id") or original.get("asset_id"),
            }
    expected_placements = set(line_by_id) if animate_ids is None else animate_ids
    actual_placements = [str(row.get("placement_id") or row.get("id") or "")
                         for row in shots if isinstance(row, dict)]
    if len(set(actual_placements)) != len(actual_placements):
        raise blocked_error("duplicate motion placement")
    if set(actual_placements) - set(line_by_id):
        raise blocked_error("motion placement does not map to an M5 line")
    if (len(actual_placements) != len(shots)
            or set(actual_placements) != expected_placements):
        raise blocked_error("motion shot count must match the planned visual placements; SOURCE is not a render target")
    if explicit_roll:
        for shot, placement in zip(shots, actual_placements):
            line = line_by_id[placement]
            if ((shot.get("source_asset_id") and shot["source_asset_id"] != line.get("asset_id"))
                    or any(key in shot and shot[key] != line.get(key)
                           for key in ("visual_role","evidence_ref","segment_id"))):
                raise blocked_error("AB_ROLL_MOTION_CONTEXT_CHANGED: the motion plan disagrees with the reviewed placement")
    rerender_set = {str(value).strip() for value in (rerender_shots or ()) if str(value).strip()}
    planned_placements = {
        str(row.get("placement_id") or row.get("id") or "")
        for row in shots if isinstance(row, dict)
    }
    unknown_rerenders = sorted(rerender_set - planned_placements)
    if unknown_rerenders:
        raise blocked_error("FORCE_RENDER_UNKNOWN_PLACEMENT: unknown motion placement "
                            "requested for re-render: " + ", ".join(unknown_rerenders))
    seen_placements = set()
    adapter = repo_root / "scripts" / "huashu_motion_adapter.py"
    motion_adapter = repo_root / "scripts" / "huashu_motion_backend.py"
    results = []
    pending_manifests: List[Dict[str, Any]] = []
    shared_digests: Dict[str, str] = {}
    hash_cache = HashCache()
    for key, relative in (("claims", "script/claims.json"),
                          ("source_refs", "sources/source-refs.json"),
                          ("script", "script/script.json")):
        shared_path = project / relative
        if shared_path.is_file():
            try:
                shared_digests[key] = hash_cache.sha256_file(shared_path)
            except OSError as exc:
                raise blocked_error(f"SHARED_INPUT_UNREADABLE: {relative}: {exc}") from None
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
            raise blocked_error("motion shot entries must be objects")
        placement_id = str(shot.get("placement_id") or shot.get("id") or "")
        asset_id = str(shot.get("asset_id") or placement_id)
        spec = str(shot.get("spec") or "").strip()
        if not placement_id or placement_id not in line_by_id:
            raise blocked_error(f"motion placement does not map to an M5 line: {placement_id!r}")
        if placement_id in seen_placements:
            raise blocked_error(f"duplicate motion placement: {placement_id}")
        seen_placements.add(placement_id)
        line = line_by_id[placement_id]
        shot_backend = select_motion_backend(shot, default_backend)
        source_asset_id = str(shot.get("source_asset_id") or line.get("asset_id") or "")
        if not source_asset_id or (line.get("motion_asset_id")
                                   and line.get("motion_asset_id") != asset_id):
            raise blocked_error(f"{placement_id}: motion asset_id must map to its visual shot")
        if not spec:
            raise blocked_error(f"{placement_id}: motion shot plan has no spec path")
        if shot_backend == "hyperframes":
            if shot.get("purpose") == "test":
                raise blocked_error("HyperFrames test-only clips cannot enter the visual-support path")
            if placement_id in rerender_set:
                raise blocked_error("FORCE_RENDER_UNSUPPORTED: HyperFrames requires a fresh explicit local export, not automatic rerender")
            from contentops.media.hyperframes_import import import_clip
            try:
                result = import_clip(project, repo_root, spec,
                                     placement_id=placement_id, asset_id=asset_id,
                                     account_id=account_id, run=hidden_run)
            except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
                raise blocked_error(f"HyperFrames local import blocked for {placement_id}: {exc}") from None
            command = None
        elif shot_backend in CLIP_BACKENDS:
            command = [python_executable(), str(repo_root / "scripts" / "animation_render.py"),
                       str(project), "--render", "--backend", shot_backend,
                       "--spec", spec, "--placement-id", placement_id,
                       "--asset-id", asset_id, "--account", account_id, "--json"]
            if str(shot.get("purpose") or "") == "test":
                command.extend(["--purpose", "test"])
            if placement_id in rerender_set:
                command.append("--force-render")
        elif shot_backend == "huashu-motion":
            command = [python_executable(), str(motion_adapter), str(project),
                       "--film", spec, "--placement-id", placement_id,
                       "--asset-id", asset_id, "--account-id", account_id]
            timing = narration_timings.get(placement_id) or {}
            expected_duration = (narration_slots.get(placement_id)
                                 or timing.get("duration") or shot.get("duration_s"))
            if expected_duration:
                command.extend(["--expected-duration", str(expected_duration)])
            if shared_digests.get("claims"):
                command.extend(["--claims-sha256", shared_digests["claims"]])
            if shared_digests.get("source_refs"):
                command.extend(["--source-refs-sha256", shared_digests["source_refs"]])
            if shared_digests.get("script"):
                command.extend(["--script-sha256", shared_digests["script"]])
            command.append("--defer-manifests")
            if placement_id in rerender_set:
                command.append("--force-render")
        else:
            command = [python_executable(), str(adapter), str(project), "--render",
                       "--mode", mode, "--spec", spec, "--placement-id", placement_id,
                       "--asset-id", asset_id, "--json"]
            if shared_digests.get("claims"):
                command.extend(["--claims-sha256", shared_digests["claims"]])
            if shared_digests.get("source_refs"):
                command.extend(["--source-refs-sha256", shared_digests["source_refs"]])
            if shared_digests.get("script"):
                command.extend(["--script-sha256", shared_digests["script"]])
            command.append("--defer-manifests")
            if placement_id in rerender_set:
                command.append("--force-render")
        if command is not None:
            proc = hidden_run(command, timeout=3600, cwd=str(repo_root),
                              env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"))
            try:
                result = json.loads(proc.stdout or "{}")
            except ValueError:
                result = {}
            returncode, diagnostic = proc.returncode, proc.stderr or proc.stdout
        else:
            returncode, diagnostic = 0, "local import returned no execution receipt"
        execution = result.get("execution") or {}
        if returncode != 0 or execution.get("state") not in ("EXECUTED", "REUSED"):
            detail = (execution.get("error") or
                      (result.get("decision") or {}).get("detail") or
                      (diagnostic or "adapter returned no execution receipt"))
            raise blocked_error(f"{shot_backend} blocked for {placement_id}: {str(detail)[-700:]}")
        if (placement_id in rerender_set
                and (execution.get("state") == "REUSED"
                     or execution.get("reused") is True)):
            raise blocked_error(
                f"FORCE_RENDER_UNSUPPORTED: {shot_backend} reported REUSED "
                f"for forced placement {placement_id}")
        if execution.get("asset_manifests") is not None:
            pending_manifests.append(execution["asset_manifests"])
        results.append({"placement_id": placement_id, "asset_id": asset_id,
                        "source_asset_id": shot.get("source_asset_id", line.get("asset_id")),
                        "segment_id": shot.get("segment_id", line.get("segment_id") or placement_id),
                        "visual_role": shot.get("visual_role", line.get("visual_role") or "explain"),
                        "evidence_ref": shot.get("evidence_ref", line.get("evidence_ref")),
                        "content_point": shot.get("content_point", line.get("narration")),
                        "backend": shot_backend,
                        **({"spec": spec} if shot_backend == "hyperframes" else {}),
                        "motion_syntax": shot.get("motion_syntax", "explicit-shot-plan"),
                        "execution_state": execution.get("state"),
                        "reused_render": execution.get("reused") is True,
                        "duration_s": shot.get("duration_s"),
                        "source_refs": shot.get("source_refs", []),
                        "visual_match": shot.get("visual_match", "PENDING_FRAME_REVIEW"),
                        "execution_receipt": result.get("receipt"),
                        "adapter_receipt": execution.get("adapter_receipt")})
    _apply_manifest_batch(project, pending_manifests, blocked_error)
    backends = sorted({str(row.get("backend")) for row in results})
    payload = {"schema": "contentops.m5-motion-stage/v1",
               "backend": backends[0] if len(backends) == 1 else "hybrid",
               "mode": mode, "state": "OK",
               "script_sha256": payload_sha256(script), "shots": results,
               "forced_rerender_placements": sorted(rerender_set),
               "production_ready": False}
    write_json(project / "receipts" / "motion-stage.json", payload)
    return {"state": "OK", "backend": payload["backend"], "shots": len(results)}
