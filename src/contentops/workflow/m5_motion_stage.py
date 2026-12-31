"""M5 motion planning and local Huashua/clip render stage (Issue #140 slice).

M5's public stage function remains in ``scripts/m5_production.py`` for
compatibility. Dependencies are passed explicitly so monkeypatching ``ROOT``
or ``hidden_run`` on the facade continues to apply.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _read_json_or_none(path: Path) -> Optional[Dict[str, Any]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def forced_render_paths(project: Path, backend: str, asset: str, *,
                        blocked_error: type[Exception]) -> list[Path]:
    """Local files a forced render may replace, restored together on failure."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", asset):
        raise blocked_error("forced re-render needs a filename-safe asset identifier")
    registry = {
        "remotion": ("remotion", "animation", "remotion"),
        "huashu-art-motion": ("huashu", "huashu", "huashu"),
        "huashu-motion": ("huashu-motion", "huashu-motion", None),
    }
    if backend in registry:
        group, prefix, manifest = registry[backend]
    elif _engine_contract(backend) == "shot-spec":
        # Any registered shot-spec engine writes assets/generated/<engine>/,
        # receipts/<engine>-<asset>.json and work/m45/<engine>-media-manifest.json.
        group, prefix, manifest = backend, backend, backend
    else:
        raise blocked_error(f"forced re-render has no known paths for engine {backend!r}")
    video = project / "assets" / "generated" / group / f"{asset}.mp4"
    paths = [video, video.with_suffix(".mp4.receipt.json"),
             project / "receipts" / f"{prefix}-{asset}.json",
             project / "sources/assets.json", project / "script/assets.json"]
    if manifest:
        paths.append(project / "work/m45" / f"{manifest}-media-manifest.json")
    return paths


def forced_render_digest(project: Path, result: Dict[str, Any],
                         placement: str, asset: str, *,
                         blocked_error: type[Exception]) -> str:
    """Tie a completed forced render to its own canonical clip bytes."""
    ref = result.get("receipt")
    if isinstance(ref, dict):
        ref = (result.get("execution") or {}).get("adapter_receipt")
    base = project.resolve()
    if not isinstance(ref, str) or not ref.startswith("project://receipts/"):
        raise blocked_error(f"{placement}: forced render has no current clip receipt")
    receipt_path = (base / ref.removeprefix("project://")).resolve()
    if receipt_path.parent != base / "receipts":
        raise blocked_error(f"{placement}: forced render receipt is outside project receipts")
    receipt = _read_json_or_none(receipt_path) or {}
    output = receipt.get("output_path") or (receipt.get("output") or {}).get("path")
    digest = receipt.get("sha256") or receipt.get("output_sha256")
    if (not isinstance(output, str) or not output.startswith("project://assets/generated/")
            or receipt.get("placement_id") != placement or receipt.get("asset_id") != asset):
        raise blocked_error(f"{placement}: forced render receipt does not identify this shot")
    file = (base / output.removeprefix("project://")).resolve()
    if (not file.is_relative_to(base / "assets" / "generated")
            or not file.is_file() or not digest or _sha256(file) != digest):
        raise blocked_error(f"{placement}: forced render clip bytes do not match the receipt")
    return digest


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


def authored_material_placements(script: Dict[str, Any], *,
                                 blocked_error: type[Exception]) -> Dict[str, Dict[str, Any]]:
    """Typed visual nominations are not requests for the legacy auto renderer.

    The bridge owns authoring schema; enforce this narrower invariant also for
    direct M5 callers. A named animation derivative is consumed as a material,
    not implicitly authorized for (re)rendering.
    """
    explicit = script.get("visual_shots")
    rows = explicit if explicit is not None else script.get("lines", [])
    result = {}
    for row in rows:
        if not isinstance(row, dict) or "motion_mode" not in row:
            continue
        mode = row.get("motion_mode")
        placement = str(((row.get("shot_id") or row.get("placement_id")) if explicit is not None
                         else row.get("id")) or "")
        source = row.get("asset_id")
        derivative = row.get("motion_asset_id")
        if (not placement or mode not in ("SOURCE", "ANIMATE")
                or not isinstance(source, str) or not source
                or (mode == "SOURCE" and derivative)
                or (mode == "ANIMATE" and (not isinstance(derivative, str)
                                          or not derivative or derivative == source))):
            raise blocked_error("MOTION_AUTHORED_PLACEMENT_INVALID: review the nominated visual material")
        if placement in result:
            raise blocked_error("MOTION_AUTHORED_PLACEMENT_INVALID: duplicate authored placement")
        result[placement] = row
    return result


def reject_authored_render_outputs(shots: List[Dict[str, Any]],
                                  authored: Dict[str, Dict[str, Any]], *,
                                  blocked_error: type[Exception],
                                  registered: Optional[Dict[str, Any]] = None) -> None:
    # Even a differently named legacy placement must not overwrite a source or
    # the reviewed derivative nominated elsewhere in the script.
    protected_ids = {value for row in authored.values()
                     for value in (row.get("asset_id"), row.get("motion_asset_id"))
                     if isinstance(value, str)}
    # Renderers use asset IDs as MP4 filenames; a protected file may
    # have a different manifest ID. Also cover case-insensitive filesystems.
    protected_names = {value.casefold() for value in protected_ids}
    for asset_id in protected_ids:
        path = (registered or {}).get(asset_id, {}).get("repo_path")
        if isinstance(path, str):
            protected_names.add(Path(path.replace("\\", "/")).stem.casefold())
    for shot in shots:
        if not isinstance(shot, dict):
            continue
        placement = str(shot.get("placement_id") or shot.get("id") or "")
        asset_id = str(shot.get("asset_id") or placement)
        if placement in authored or asset_id.casefold() in protected_names:
            raise blocked_error("MOTION_AUTHORED_PLACEMENT_PROTECTED: keep the nominated material; "
                                "prepare a newly reviewed derivative outside legacy motion rendering")


def _engine_descriptor(name: str):
    """The registry entry of an engine, or None for an unknown name."""
    from pathlib import Path as _Path
    from contentops.media.engine_registry import get_engine
    return get_engine(name, _Path(__file__).resolve().parents[3])


def _engine_contract(name: str) -> Optional[str]:
    spec = _engine_descriptor(name)
    return spec.contract if spec is not None else None


def _validate_retained_motion_plan(
    project: Path, shots: List[Dict[str, Any]], slots: Dict[str, Dict[str, Any]], *,
    default_backend: str | None, auto_generated: bool,
    select_motion_backend: Callable[[Dict[str, Any], Optional[str]], Optional[str]],
    blocked_error: type[Exception],
) -> None:
    """Preflight the complete declared plan before launching any renderer.

    A manually authored clip with unknown end-state timing is not silently
    trimmed. Automatically planned Huashu art clips may include a renderer-
    required tail only when their declared event starts all remain visible.
    """
    import math
    from contentops.media.animation_backend import CLIP_BACKENDS
    from contentops.easel.path_safety import linked_component

    seen = set()
    base = project.resolve()
    for shot in shots:
        if not isinstance(shot, dict):
            raise blocked_error("MOTION_TIMELINE_MISMATCH: shot must be an object")
        placement = str(shot.get("placement_id") or shot.get("id") or "")
        if placement in seen or placement not in slots:
            raise blocked_error("MOTION_TIMELINE_MISMATCH: motion placement must match the current authored shot")
        seen.add(placement)
        slot = slots[placement]
        retained = slot["duration_s"]
        # Every declared output clip must be large enough to contain a frame;
        # no guessed hold or reuse is added to an explicitly measured slot.
        if retained < 1 / 30:
            raise blocked_error(f"{placement}: MOTION_TIMELINE_TOO_SHORT; split or merge semantic shots")
        if shot.get("duration_s") is not None:
            try:
                declared = float(shot["duration_s"])
                if (not math.isfinite(declared) or declared <= 0
                        or abs(declared - retained) > 0.001001):
                    raise ValueError()
            except (ValueError, TypeError, OverflowError):
                raise blocked_error(f"{placement}: MOTION_TIMELINE_MISMATCH; replan for {retained:.3f}s") from None
        backend = select_motion_backend(shot, default_backend)
        if backend is None:
            raise blocked_error(
                f"{placement}: MOTION_ENGINE_UNSET; choose a registered engine for this shot")
        engine_spec = _engine_descriptor(backend)
        if not (engine_spec is not None and engine_spec.contract == "shot-spec") and backend not in set(CLIP_BACKENDS) | {"huashu-art-motion"}:
            # Huashu-motion uses the actual slot as its required-duration
            # runtime contract; do not try to parse its authored HTML film.
            continue
        spec_ref = shot.get("spec")
        try:
            if not isinstance(spec_ref, str) or not spec_ref or ".." in Path(spec_ref).parts:
                raise ValueError()
            candidate = Path(spec_ref)
            if not candidate.is_absolute():
                candidate = base / candidate
            if linked_component(base, candidate) or not candidate.is_file():
                raise ValueError()
            spec = json.loads(candidate.read_text(encoding="utf-8"))
            if not isinstance(spec, dict):
                raise ValueError()
            if engine_spec is not None and engine_spec.contract == "shot-spec":
                # Engine-neutral shot spec: duration is carried in milliseconds.
                native = float(spec.get("duration_ms") or 0) / 1000.0
            else:
                native = float(spec.get("duration") if backend == "huashu-art-motion"
                               else spec.get("duration_s", 4.0))
            if not math.isfinite(native) or native <= 0:
                raise ValueError()
        except (ValueError, TypeError, OSError, OverflowError):
            raise blocked_error(f"{placement}: MOTION_TIMELINE_SPEC_UNAVAILABLE; choose a local timed spec") from None
        if auto_generated and backend == "huashu-art-motion":
            contract = spec.get("contentops_timing")
            if (not isinstance(contract, dict) or contract.get("retained_slot_s") != retained
                    or contract.get("absolute_start_s") != slot["start"]
                    or contract.get("absolute_end_s") != slot["end"]
                    or native < retained):
                raise blocked_error(f"{placement}: MOTION_TIMELINE_MISMATCH; regenerate the auto motion plan")
            # Recheck actual cue bytes read for this render, not only the
            # summary field, as a user may have edited a local spec.
            complete_frames = math.floor(retained * 30 + 1e-9)
            try:
                cues = spec["cues"]
                if not isinstance(cues, list) or not cues:
                    raise ValueError()
                for cue in cues:
                    at = float(cue["at"])
                    if (not math.isfinite(at) or at < 0
                            or math.ceil(at * 30 - 1e-8) >= complete_frames):
                        raise ValueError()
            except (ValueError, TypeError, OverflowError, KeyError):
                raise blocked_error(f"{placement}: MOTION_CUE_NOT_RETAINED; regenerate or split the shot") from None
        elif abs(native - retained) > 1 / 30 + 0.001:
            # A one-frame bound permits only encoder/timebase rounding.
            # A longer authored animation can otherwise lose its last meaning;
            # a shorter one needs an explicit new design, not a frozen patch.
            raise blocked_error(f"{placement}: MOTION_TIMELINE_MISMATCH; authored clip is {native:.3f}s "
                                f"but current slot is {retained:.3f}s. Retime or split before rendering.")
    if seen != set(slots):
        raise blocked_error("MOTION_TIMELINE_MISMATCH: every current placement needs its motion plan")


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
    authored = authored_material_placements(script, blocked_error=blocked_error)
    # Registered material is still subject to the existing stage_assets and
    # require_authored_shots checks. Do not start a renderer on an absent
    # authored derivative or treat its name as execution authority.
    derivatives = {row["motion_asset_id"] for row in authored.values()
                   if row["motion_mode"] == "ANIMATE"}
    registered = {}
    if authored:
        manifest = _read_json_or_none(project / "sources" / "assets.json") or {}
        rows = manifest.get("assets") or []
        if not isinstance(rows, list):
            raise blocked_error("MOTION_AUTHORED_PLACEMENT_INVALID: check the registered material list")
        registered = {row["id"]: row for row in rows
                      if isinstance(row, dict) and isinstance(row.get("id"), str)}
        if not derivatives <= registered.keys():
            raise blocked_error("MOTION_AUTHORED_DERIVATIVE_REQUIRED: register and review the actual named animation before producing")
    declared_motion = config.get("motion")
    motion = declared_motion if isinstance(declared_motion, dict) else {}
    from contentops.workflow import motion_backend
    from contentops.media.animation_backend import CLIP_BACKENDS

    if declared_motion_none(project, declared_motion):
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
    # Preflight resolved the backend once and bound its inputs. The stage
    # consumes that record; it never re-decides from account DNA. When
    # preflight was skipped (skip_compose), an effectively unset backend can
    # return cleanly, but any configured backend still needs its record.
    decision = motion_backend.load_preflight_backend(
        project, repo_root, config=config, blocked_error=blocked_error)
    if decision is None:
        resolved = motion_backend.resolve_motion_backend(
            project, repo_root, config=config, blocked_error=blocked_error)
        if resolved.get("disabled") or not resolved.get("effective_backend"):
            decision = resolved
        else:
            raise blocked_error(
                "MOTION_PREFLIGHT_REQUIRED: run M5 preflight before the motion stage")
    if decision.get("disabled"):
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
    default_backend = decision.get("effective_backend")
    shot_rows = [row for row in (script.get("visual_shots") or []) if isinstance(row, dict)]
    shot_declares_engine = any(
        row.get("motion_backend") or row.get("backend") for row in shot_rows)
    if not default_backend and not shot_declares_engine:
        # Issue #550: with no explicit engine the pipeline never picks one for
        # the operator. Per-shot engines still run when a shot names one.
        if rerender_shots:
            raise blocked_error("cannot re-render a motion placement: no motion engine is configured")
        write_json(project / "receipts" / "motion-stage.json", {
            "schema": "contentops.m5-motion-stage/v1",
            "backend": None,
            "state": "NOT_CONFIGURED",
            "reason": "no motion engine selected; set project motion.backend, intent motion_backend or a per-shot backend",
            "script_sha256": payload_sha256(script),
            "shots": [],
            "production_ready": False,
        })
        return {"state": "NOT_CONFIGURED", "shots": 0}
    plan_arg = str(motion.get("shot_plan") or "").strip()
    auto_generated = not plan_arg
    # Explicit, narration-free calls remain useful diagnostics, but cannot
    # produce a receipt accepted by the final timed storyboard.
    slots = None
    if narration is not None:
        from .m5_storyboard_stage import planned_visual_slots
        slots = planned_visual_slots(script, narration, blocked_error=blocked_error)
    slot_map = {row["placement_id"]: row for row in (slots or [])}
    timeline_sha256 = payload_sha256({
        "slots": slots, "narration_lines": narration["lines"],
        "duration_s": narration["duration_s"],
    }) if slots is not None else None
    render_slots = {key: value for key, value in slot_map.items() if key not in authored}
    visual_rows = script.get("visual_shots")
    row_count = len(visual_rows if visual_rows is not None else script.get("lines", []))
    if authored and len(authored) == row_count and not plan_arg:
        if rerender_shots:
            raise blocked_error("MOTION_AUTHORED_PLACEMENT_PROTECTED: authored materials cannot be re-rendered automatically")
        write_json(project / "receipts" / "motion-stage.json", {
            "schema": "contentops.m5-motion-stage/v1",
            "backend": None,
            "state": "NOT_CONFIGURED",
            "reason": "authored SOURCE/ANIMATE placements are retained as nominated",
            "script_sha256": payload_sha256(script),
            "narration_timeline_sha256": timeline_sha256,
            "shots": [],
            "production_ready": False,
        })
        return {"state": "NOT_CONFIGURED", "shots": 0}
    if not plan_arg and default_backend in CLIP_BACKENDS:
        raise blocked_error(
            "a clip backend needs an explicit motion.shot_plan; "
            "the Huashu auto-plan is not a substitute"
        )
    if not plan_arg:
        shot_spec_auto = _engine_contract(default_backend) == "shot-spec"
        if not narration:
            raise blocked_error("automatic motion needs measured narration")
        if not shot_spec_auto and (not account_id or not account_dna):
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
            plan_script = {**script, "lines": semantic_lines,
                           "visual_shots": enriched_visuals}
            generated = build_auto_plan(
                project=project, account_id=account_id, account_dna=account_dna,
                script=plan_script, narration=narration,
                source_assets={str(item.get("id")): item for item in source_assets},
                backend=default_backend,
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
                auto_plan = dict(generated["plan"])
                auto_plan["backend"] = "huashu-motion"
                for shot in auto_plan.get("shots") or []:
                    placement = str(shot.get("placement_id") or "")
                    line = lines_by_id.get(placement)
                    current_slot = slot_map.get(placement)
                    if not line or current_slot is None:
                        raise blocked_error(
                            f"{placement}: Huashu Motion needs a measured narration slot"
                        )
                    shot["asset_id"] = f"huashu-motion-{placement}"
                    shot["backend"] = "huashu-motion"
                    render_duration = current_slot["duration_s"]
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
    reject_authored_render_outputs(shots, authored, blocked_error=blocked_error,
                                  registered=registered)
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
    line_by_id = {key: value for key, value in line_by_id.items() if key not in authored}
    if len(shots) != len(line_by_id):
        raise blocked_error("motion shot count must match the planned visual placements")
    if slots is not None:
        _validate_retained_motion_plan(project, shots, render_slots,
                                       default_backend=default_backend,
                                       auto_generated=auto_generated,
                                       select_motion_backend=select_motion_backend,
                                       blocked_error=blocked_error)
    rerender_set = {str(value).strip() for value in (rerender_shots or ()) if str(value).strip()}
    planned_placements = {
        str(row.get("placement_id") or row.get("id") or "")
        for row in shots if isinstance(row, dict)
    }
    unknown_rerenders = sorted(rerender_set - planned_placements)
    if unknown_rerenders:
        raise blocked_error("unknown motion placement requested for re-render: "
                            + ", ".join(unknown_rerenders))
    if rerender_set:
        selected = [row for row in shots if isinstance(row, dict)]
        assets = [str(row.get("asset_id") or row.get("placement_id") or row.get("id") or "")
                  for row in selected]
        for row, asset in zip(selected, assets):
            placement = str(row.get("placement_id") or row.get("id") or "")
            if placement not in rerender_set:
                continue
            backend = select_motion_backend(row, default_backend)
            if (backend not in {"remotion", "huashu-motion", "huashu-art-motion"}
                    and _engine_contract(backend) != "shot-spec"):
                raise blocked_error(f"{placement}: forced render unsupported by {backend}")
            if assets.count(asset) != 1:
                raise blocked_error(f"{placement}: forced render needs an asset_id unique to this placement")
    seen_placements = set()
    adapter = repo_root / "scripts" / "huashu_motion_adapter.py"
    motion_adapter = repo_root / "scripts" / "huashu_motion_backend.py"
    results = []
    mode = "REVIEW" if require_copy_review else "AUTO"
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
        if not shot_backend:
            raise blocked_error(
                f"{placement_id}: MOTION_ENGINE_UNSET; choose a registered engine for this shot")
        source_asset_id = str(shot.get("source_asset_id") or line.get("asset_id") or "")
        if not source_asset_id or (line.get("motion_asset_id")
                                   and line.get("motion_asset_id") != asset_id):
            raise blocked_error(f"{placement_id}: motion asset_id must map to its visual shot")
        if not spec:
            raise blocked_error(f"{placement_id}: motion shot plan has no spec path")
        if shot_backend in CLIP_BACKENDS:
            command = [python_executable(), str(repo_root / "scripts" / "animation_render.py"),
                       str(project), "--render", "--backend", shot_backend,
                       "--spec", spec, "--placement-id", placement_id,
                       "--asset-id", asset_id, "--account", account_id, "--json"]
            if placement_id in rerender_set:
                command.append("--force-render")
            if str(shot.get("purpose") or "") == "test":
                command.extend(["--purpose", "test"])
        elif _engine_contract(shot_backend) == "shot-spec":
            # Issue #550: any registered shot-spec engine runs the same spec
            # through the same runner; adding an engine needs no code change.
            # The plan stores a project-relative spec path; resolve it before
            # handing it to a subprocess whose cwd is the repository root, and
            # register the output as a generated visual through the same
            # generated_clip boundary the clip engines use.
            spec_path = Path(spec)
            if not spec_path.is_absolute():
                spec_path = project / spec_path
            command = [python_executable(), str(repo_root / "scripts" / "engine_render.py"),
                       "--engine", shot_backend, "--spec", str(spec_path.resolve()),
                       "--out-dir", str(project / "work" / "engine-render" / shot_backend),
                       "--project", str(project), "--placement-id", placement_id,
                       "--asset-id", asset_id, "--json"]
        elif shot_backend == "huashu-motion":
            command = [python_executable(), str(motion_adapter), str(project),
                       "--film", spec, "--placement-id", placement_id,
                       "--asset-id", asset_id, "--account-id", account_id]
            current_slot = slot_map.get(placement_id)
            expected_duration = (current_slot["duration_s"] if current_slot
                                 else shot.get("duration_s"))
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

        preservation = (
            restore_clip_files_on_error(
                project,
                forced_render_paths(project, shot_backend, asset_id,
                                    blocked_error=blocked_error),
            )
            if placement_id in rerender_set else nullcontext()
        )
        with preservation:
            proc = hidden_run(command, timeout=3600, cwd=str(repo_root),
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
                raise blocked_error(f"{shot_backend} blocked for {placement_id}: {str(detail)[-700:]}")
            forced_digest = None
            if placement_id in rerender_set:
                if execution.get("state") != "EXECUTED" or execution.get("reused") is not False:
                    raise blocked_error(
                        f"{placement_id}: forced render did not execute; cached output cannot complete it")
                forced_digest = forced_render_digest(
                    project, result, placement_id, asset_id,
                    blocked_error=blocked_error)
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
                        "duration_s": (slot_map[placement_id]["duration_s"] if placement_id in slot_map
                                       else shot.get("duration_s")),
                        **({"retained_slot": slot_map[placement_id]} if placement_id in slot_map else {}),
                        "source_refs": shot.get("source_refs", []),
                        "visual_match": shot.get("visual_match", "PENDING_FRAME_REVIEW"),
                        "execution_receipt": result.get("receipt"),
                        "adapter_receipt": execution.get("adapter_receipt"),
                        **({"captions_in_frame": bool(
                            (result.get("receipt") or {}).get("caption_events"))}
                           if _engine_contract(shot_backend) == "shot-spec" else {})})
    backends = sorted({str(row.get("backend")) for row in results})
    payload = {"schema": "contentops.m5-motion-stage/v1",
               "backend": backends[0] if len(backends) == 1 else "hybrid",
               "mode": mode, "state": "OK",
               "script_sha256": payload_sha256(script), "shots": results,
               "narration_timeline_sha256": timeline_sha256,
               "narration_timeline_state": "MEASURED" if slots is not None else "NOT_RUN_NO_NARRATION",
               "forced_rerender_placements": sorted(rerender_set),
               "production_ready": False}
    write_json(project / "receipts" / "motion-stage.json", payload)
    return {"state": "OK", "backend": payload["backend"], "shots": len(results)}
