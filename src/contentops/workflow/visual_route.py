"""Visual route: choose a surface per beat, and refuse when evidence is missing.

A beat that observes a real result needs a recording or a screenshot. A beat
that explains a mechanism may use a diagram. A generated image may support but
never stand in for an observation. Leaving that choice to the renderer is how a
cut ends up with a stock card over a claim that needed a screen.

This module maps a beat's evidence need and the material actually available to
one route, and fails closed when a direct observation has no real capture. A
generated route is always ``evidence_capable: false``.

What is not claimed
-------------------
A route does not prove the material is legible, current or correctly licensed.
It proves the routing decision is explicit and does not use generated material
as evidence.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict

from .contract import WorkflowError

SCHEMA = "contentops.visual-route/v1"

ROUTES = ("RECORDING", "SCREENSHOT", "DOCUMENT", "DIAGRAM", "CARD", "GENERATED_SUPPORT")

#: Routes that can carry a direct observation.
CAPTURE_ROUTES = ("RECORDING", "SCREENSHOT", "DOCUMENT")

#: Routes that explain rather than observe.
EXPLANATION_ROUTES = ("DIAGRAM", "CARD", "GENERATED_SUPPORT")

EVIDENCE_NEEDS = ("direct_observation", "explanation", "none")


def choose_visual_route(beat: Dict[str, Any]) -> Dict[str, Any]:
    """Choose one route for a beat, or refuse.

    ``beat`` declares ``evidence_need`` and the material available as
    ``available`` (a list of route names), plus ``rights_ok`` for that material.
    """
    if not isinstance(beat, dict):
        raise WorkflowError("VISUAL_BEAT", "beat must be an object")
    need = str(beat.get("evidence_need") or "").strip().lower()
    if need not in EVIDENCE_NEEDS:
        raise WorkflowError(
            "VISUAL_EVIDENCE_NEED",
            f"evidence_need {need!r} is not one of {', '.join(EVIDENCE_NEEDS)}",
        )
    available = [str(item).upper() for item in (beat.get("available") or [])]
    unknown = [item for item in available if item not in ROUTES]
    if unknown:
        raise WorkflowError("VISUAL_ROUTE_UNKNOWN", f"unknown material route(s): {', '.join(unknown)}")
    rights_ok = beat.get("rights_ok") is True

    if need == "direct_observation":
        usable = [item for item in CAPTURE_ROUTES if item in available]
        if not usable or not rights_ok:
            raise WorkflowError(
                "VISUAL_EVIDENCE_REQUIRED",
                "a direct observation needs a rights-cleared recording, screenshot or document",
            )
        route = usable[0]
        evidence_capable = True
    elif need == "explanation":
        usable = [item for item in EXPLANATION_ROUTES + CAPTURE_ROUTES if item in available]
        if not usable:
            raise WorkflowError("VISUAL_MATERIAL_REQUIRED", "an explanation needs at least one declared material route")
        route = usable[0]
        evidence_capable = route in CAPTURE_ROUTES
        if route == "GENERATED_SUPPORT" and not rights_ok:
            raise WorkflowError("VISUAL_GENERATED_RIGHTS", "generated support still needs a rights record")
    else:
        route = "CARD"
        evidence_capable = False

    return {
        "schema": SCHEMA,
        "beat_id": str(beat.get("beat_id") or beat.get("id") or ""),
        "evidence_need": need,
        "route": route,
        "evidence_capable": evidence_capable,
        "production_ready": False,
        "note": "generated support is never evidence; a direct observation needs a real capture",
    }


def validate_visual_route(payload: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(payload, dict) or payload.get("schema") != SCHEMA:
        raise WorkflowError("VISUAL_SCHEMA", f"expected schema {SCHEMA}")
    if payload.get("route") not in ROUTES:
        raise WorkflowError("VISUAL_ROUTE_UNKNOWN", str(payload.get("route")))
    if payload.get("route") == "GENERATED_SUPPORT" and payload.get("evidence_capable") is not False:
        raise WorkflowError("VISUAL_GENERATED_EVIDENCE", "generated support must be evidence_capable: false")
    if payload.get("evidence_need") == "direct_observation" and payload.get("route") not in CAPTURE_ROUTES:
        raise WorkflowError("VISUAL_EVIDENCE_REQUIRED", "a direct observation cannot use an explanation route")
    if payload.get("production_ready") is not False:
        raise WorkflowError("VISUAL_PRODUCTION_READY", "a route may not claim production readiness")
    return payload


# These are the supported manifest spellings for this review, not a second catalog.
_MATERIAL = {
    "REAL_SCREENSHOT": "SCREENSHOT", "SCREENSHOT": "SCREENSHOT",
    "REAL_DOCUMENT": "DOCUMENT", "SCREEN_RECORDING": "RECORDING",
    "REAL_SCREEN_RECORDING": "RECORDING", "DIAGRAM": "DIAGRAM", "CARD": "CARD",
    "GENERATED_IMAGE": "GENERATED_SUPPORT", "GENERATED_VIDEO": "GENERATED_SUPPORT",
    # Simulated screen-recording stand-ins (T7): explanation support only,
    # never a capture route and never evidence.
    "SIMULATED_RECORDING": "GENERATED_SUPPORT",
    "SIMULATED_RECORDING_EDIT": "GENERATED_SUPPORT",
}


def _raw_recording(a, label=None):
    # Until #423's real derivative verifier is integrated, raw intake metadata
    # and its controlled path remain private even if relabelled. A recorded
    # crop is not a rendered crop.
    path = (label if label is not None else a.get("repo_path"))
    text = str(path or "").replace("\\", "/").casefold().removeprefix("project://").removeprefix("repo://")
    parts = Path(text).parts
    return (str(a.get("origin") or "").upper() == "SELF_CAPTURED"
            or a.get("usage_scope") == "EVIDENCE_REVIEW_REQUIRED"
            or a.get("permission") in {"SELF_CAPTURED", "SELF_CAPTURED_CROPPED"}
            or any(x == "assets" and y == "recordings" for x, y in zip(parts, parts[1:])))


def _proof_link(beat, line, asset, claims):
    claim = claims.get(line.get("claim"), {})
    reference = beat.get("evidence_ref")
    linked_claims = asset.get("claim_ids")
    artifacts = claim.get("artifacts") or []
    if (not isinstance(reference, str) or not reference.strip()
            or reference not in [claim.get("id"), *artifacts]
            or not ((isinstance(linked_claims, list) and claim.get("id") in linked_claims)
                    or any(asset.get(key) == reference for key in
                           ("source_ref", "source_artifact_id", "evidence_ref")))):
        raise WorkflowError("VISUAL_EVIDENCE_REFERENCE_MISMATCH",
                            "Proof must link to this cue's current claim and source.")


def _material_route(a, need, project: Path, root: Path):
    from contentops.media.local_assets import is_valid_local_preview_asset
    from contentops.media.rights_gate import RightsError, validate_declared_asset
    from contentops.paths import resolve_label
    from .shared_copy import inside

    from contentops.media.stock_media import is_stock, stock_reference
    route = _MATERIAL.get(str(a.get("type") or "").upper())
    if route is None:
        raise WorkflowError("VISUAL_MATERIAL_REQUIRED", "Register a supported material type.")
    label = a["repo_path"]
    path = resolve_label(label, root).resolve()
    project = project.resolve()
    if is_stock(a) or stock_reference(label) or stock_reference(path.as_posix()):
        raise WorkflowError("STOCK_PLACEMENT_REVIEW_REQUIRED", "Use the complete reviewed stock-selection route; ordinary material review is not enough.")
    if _raw_recording(a) or _raw_recording(a, path.as_posix()):
        raise WorkflowError("RECORDING_DERIVATIVE_REVIEW_REQUIRED", "Use the actual privacy-reviewed recording derivative, not its raw intake.")
    if not path.is_relative_to(project) or not path.is_file():
        raise WorkflowError("VISUAL_ASSET_UNAVAILABLE", "Choose a current project-local file.")
    with path.open("rb") as f:
        sha = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            sha.update(block)
    if a.get("sha256") != sha.hexdigest():
        raise WorkflowError("VISUAL_ASSET_STALE", "Recheck the source bytes and registration.")
    if a.get("permission") not in {"OWNED", "CREATED_BY_OWNER", "LICENSED", "USER_PROVIDED_LOCAL"}:
        raise RightsError("no usable permission")
    synthetic = bool(a.get("generated"))
    rights = {}
    if a.get("permission") == "USER_PROVIDED_LOCAL":
        inside(project, "receipts/user-assets-import.json")
        if not is_valid_local_preview_asset(a, project, root):
            raise RightsError("unverified preview")
    else:
        rights = validate_declared_asset(a, project)
        recorded_review = (a.get("rights") or {}).get("review_evidence_sha256")
        if recorded_review and rights.get("review_evidence_sha256") != recorded_review:
            raise RightsError("stale visual rights review")
        synthetic = synthetic or rights.get("synthetic") is True
        if rights.get("evidence_only") or rights.get("media_use_authorized") is False:
            raise WorkflowError("VISUAL_EVIDENCE_ONLY", "Keep this source off screen; choose displayable material.")
    if str(a.get("type") or "").upper() in {"SIMULATED_RECORDING", "SIMULATED_RECORDING_EDIT"} or a.get("simulated_recording") is True:
        labelled = str(a.get("label") or a.get("notes") or "")
        if (a.get("simulated_recording") is not True
                or a.get("real_recording") is not False
                or a.get("generated") is not True
                or a.get("evidence_capable") is not False
                or ("模拟" not in labelled and "simulated" not in labelled.casefold())):
            raise WorkflowError(
                "SIMULATED_RECORDING_MISLABELED",
                "Simulated recording material must declare simulated_recording: true, "
                "real_recording: false, generated: true, evidence_capable: false and an "
                "explicit simulated label.")
    if (need == "direct_observation" and
            (synthetic or a.get("evidence_capable") is not True
             or rights.get("local_preview_origin") is True)):
        raise WorkflowError("VISUAL_EVIDENCE_REQUIRED", "A generated/support-only asset cannot show an observation.")
    return route


def material_plan_required(project: Path, root: Path) -> bool:
    """Whether the project's account requires a written script/material-needs.json."""
    import json

    project = Path(project)
    config_path = project / "project.yaml"
    if not config_path.is_file():
        return False
    try:
        import yaml
        config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    except Exception:
        return False
    if not isinstance(config, dict):
        return False
    slug = str(config.get("account_slug") or config.get("account_id") or "").strip()
    if (not slug or "/" in slug or "\\" in slug or ".." in slug
            or Path(slug).name != slug):
        return False
    accounts = (Path(root) / "config" / "accounts").resolve()
    dna_path = (accounts / f"{slug}.json").resolve()
    if dna_path.parent != accounts:
        return False
    try:
        dna = json.loads(dna_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return False
    return isinstance(dna, dict) and dna.get("material_plan_required") is True


def require_material_needs(project: Path, root: Path, assets: Dict[str, Any]) -> None:
    """Read the acquisition plan before narration or motion starts.

    A project whose account sets ``material_plan_required`` must declare one;
    projects without such an account keep the historical optional behavior.
    """
    import json

    plan = project / "script" / "material-needs.json"
    if not plan.exists():
        if material_plan_required(project, root):
            raise WorkflowError("VISUAL_MATERIAL_PLAN",
                                "script/material-needs.json is required for this account")
        return
    try:
        document = json.loads(plan.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        raise WorkflowError("VISUAL_MATERIAL_PLAN", "Unreadable script/material-needs.json.") from None
    beats = document.get("beats") if isinstance(document, dict) else None
    if (not isinstance(beats, list) or not beats
            or document.get("schema") != "contentops.material-needs/v1"):
        raise WorkflowError("VISUAL_MATERIAL_PLAN", "Expected contentops.material-needs/v1 with beats.")
    by_id = {}
    for index, beat in enumerate(beats, 1):
        beat_id = beat.get("beat_id") if isinstance(beat, dict) else None
        if not isinstance(beat_id, str) or not beat_id.strip() or beat_id in by_id:
            raise WorkflowError("VISUAL_MATERIAL_PLAN", f"Beat {index} requires a unique beat_id.")
        by_id[beat_id] = beat
        need = beat.get("material_need")
        expected = beat.get("expected_evidence")
        if need not in ("direct_observation", "explanation", "decoration") or expected not in ROUTES:
            raise WorkflowError("VISUAL_MATERIAL_PLAN", f"Beat {index} requires a need and expected route.")
        if need != "direct_observation":
            continue
        asset_id = beat.get("asset_id")
        asset = assets.get(asset_id) if isinstance(asset_id, str) else None
        if (expected not in CAPTURE_ROUTES or not asset
                or _MATERIAL.get(str(asset.get("type") or "").upper()) != expected
                or asset.get("local_preview_origin") is True):
            raise WorkflowError("VISUAL_EVIDENCE_REQUIRED",
                                f"Beat {index} requires a verified {expected} asset.")
        _material_route(asset, need, project, root)

    script_path = project / "script" / "script.json"
    try:
        script = json.loads(script_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        # An acquisition brief can be checked before the formal script exists.
        return
    except (OSError, UnicodeError, ValueError):
        raise WorkflowError("VISUAL_MATERIAL_PLAN", "Cannot compare the plan with script/script.json.") from None
    if not isinstance(script, dict):
        raise WorkflowError("VISUAL_MATERIAL_PLAN", "Expected a script object.")
    identity = "shot_id" if "visual_shots" in script else "id"
    authored = script.get("visual_shots", script.get("lines"))
    if not isinstance(authored, list) or any(
            not isinstance(row, dict) or not isinstance(row.get(identity), str) for row in authored):
        raise WorkflowError("VISUAL_MATERIAL_PLAN", "Expected identified authored beats.")
    if len(authored) != len(by_id) or {row[identity] for row in authored} != by_id.keys():
        raise WorkflowError("VISUAL_MATERIAL_PLAN", "Material needs must cover the current authored beats.")
    for row in authored:
        beat = by_id[row[identity]]
        direct = beat["material_need"] == "direct_observation"
        if (row.get("evidence_need") == "direct_observation" and not direct
                or direct and row.get("asset_id") != beat.get("asset_id")):
            raise WorkflowError("VISUAL_MATERIAL_PLAN",
                                "A direct observation must agree with the authored evidence requirement and asset.")


def require_authored_shots(script, assets, project: Path, root: Path, *, final_shots=None, claims=None):
    """Validate explicit material nominations and refuse known false proof/stock.
    When present, final_shots are the real build_shots result with measured visual
    slots applied, grouped in the adapter's within-segment order. Never adopt a
    suggestion, change a shot, or grant rights.
    """
    from contentops.media.rights_gate import RightsError, is_local_preview_origin
    from .shared_copy import SharedCopyError

    from contentops.media.stock_media import is_stock, stock_reference
    planned = script.get("visual_shots")
    beats = script.get("lines", []) if planned is None else planned
    # Legacy unannotated proof must not override an explicit negative evidence
    # marker, generated origin or known stock identity. Keep old untyped
    # legacy captures readable, not equivalent to the strict new proof path.
    stock_hashes = {a.get("sha256") for a in assets.values()
                    if (is_stock(a) or stock_reference(a.get("repo_path"))) and a.get("sha256")}
    raw_hashes = {a.get("sha256") for a in assets.values() if _raw_recording(a) and a.get("sha256")}
    cue_by_id = {line.get("id"): line for line in script.get("lines", []) if isinstance(line, dict)}
    for beat, is_final in [(row, False) for row in beats] + [(row, True) for row in final_shots or ()]:
        if not isinstance(beat, dict):
            continue
        # The compatibility/source asset may feed a motion derivative. Check
        # both identities before even an unannotated legacy placement proceeds.
        for key in ("asset_id", "motion_asset_id"):
            chosen = beat.get(key)
            asset = assets.get(chosen, {}) if isinstance(chosen, str) else {}
            if (is_stock(asset) or stock_reference(asset.get("repo_path"))
                    or asset.get("sha256") in stock_hashes):
                raise WorkflowError("STOCK_PLACEMENT_REVIEW_REQUIRED",
                                    "Stock must enter through the complete reviewed placement path.")
            if _raw_recording(asset) or asset.get("sha256") in raw_hashes:
                raise WorkflowError("RECORDING_DERIVATIVE_REVIEW_REQUIRED",
                                    "Use the actual privacy-reviewed recording derivative, not its raw intake.")
            if (asset.get("usage_scope") == "CLAIM_VERIFICATION_ONLY"
                    or asset.get("media_use_authorized") is False):
                raise WorkflowError("VISUAL_EVIDENCE_ONLY", "A quote source is not display authorization.")
        if beat.get("motion_mode") == "ANIMATE" and is_final:
            from contentops.media.transport import ffprobe_json
            from contentops.media.media_validation import _is_image_pipe
            from contentops.media.video_qc import primary_video_stream, _finite, _stream_span
            from subprocess import TimeoutExpired
            try:
                video = beat.get("video")
                if not isinstance(video, str) or not video:
                    raise ValueError()
                from contentops.paths import resolve_label
                path = resolve_label(video, root).resolve()
                if not path.is_relative_to(project.resolve()) or not path.is_file():
                    raise ValueError()
                # A still renamed to .mp4 or declared GENERATED_VIDEO also
                # produces a "video" key; verify the physical container.
                report = ffprobe_json(path)
                fmt = report.get("format") or {}
                format_name = str(fmt.get("format_name") or "").lower()
                selected = primary_video_stream(report)
                if not format_name or _is_image_pipe(format_name) or selected is None:
                    raise ValueError()
                video_streams = [row for row in report.get("streams") or []
                                 if row.get("codec_type") == "video"]
                # Frozen Easel uses automatic FFmpeg selection with -an,
                # but maps 0:v:0 when native audio is present in any shot.
                # Only a single, non-cover video makes both routes unambiguous;
                # selecting a longer secondary stream here would not prove
                # the composer consumes it.
                if len(video_streams) != 1:
                    raise WorkflowError(
                        "VISUAL_ANIMATION_STREAM_AMBIGUOUS",
                        f"shot {beat['shot_id']}: choose a derivative with one display video stream "
                        "and no attached cover or secondary video.",
                    )
                origin = _finite(fmt.get("start_time"))
                container_duration = _finite(fmt.get("duration"))
                first, last = _stream_span(selected)
            except WorkflowError:
                raise
            except (OSError, ValueError, TypeError, RuntimeError, KeyError, AttributeError,
                    OverflowError, TimeoutExpired):
                raise WorkflowError("VISUAL_ANIMATION_REQUIRED",
                                    "Verify that the nominated derivative is an actual video clip.") from None
            # Fixed Easel trims from the input presentation origin, not from a
            # separately chosen visual stream offset. A known common nonzero
            # clock is fine. Missing/inconsistent stream or format timing is
            # not evidence of coverage: normalize a derivative or measure
            # its selected frames separately. Do not decode every shot here;
            # formal video QC still checks actual decoded picture coverage.
            import math
            tolerance = 0.05  # frozen trim's 50 ms rounding allowance
            if (any(value is None or not math.isfinite(value)
                    for value in (origin, container_duration, first, last))
                    or container_duration <= 0 or last <= first
                    or first < origin - tolerance - 1e-6):
                raise WorkflowError(
                    "VISUAL_ANIMATION_TIMELINE_UNVERIFIED",
                    f"shot {beat['shot_id']}: selected video or container timing is unavailable "
                    "or inconsistent; normalize and recheck the derivative.",
                )
            if first > origin + tolerance + 1e-6:
                raise WorkflowError(
                    "VISUAL_ANIMATION_START_GAP",
                    f"shot {beat['shot_id']}: selected video begins {first - origin:.3f}s "
                    "after the presentation start; trim cannot fill the missing picture.",
                )
            required = beat["duration_s"]
            # Only the overlap with the consumed [origin, origin + required]
            # interval counts. Audio/container tails and pre-origin video do
            # not fill a slot, and head/tail rounding shares one allowance.
            duration = max(0.0, min(last, origin + container_duration, origin + required)
                           - max(first, origin))
            if duration + 1e-6 < required - tolerance:
                raise WorkflowError(
                    "VISUAL_ANIMATION_TOO_SHORT",
                    f"shot {beat['shot_id']} requires {required:.3f}s; "
                    f"actual {duration:.3f}s; gap {required - duration:.3f}s "
                    "(trim cannot stretch, loop or freeze; choose a longer clip).",
                )
        if beat.get("visual_role") != "proof":
            continue
        chosen = beat.get("motion_asset_id") or beat.get("asset_id")
        asset = assets.get(chosen, {}) if isinstance(chosen, str) else {}
        if (asset.get("generated") or str(asset.get("type") or "").upper().startswith("GENERATED")
                or str(asset.get("type") or "").upper() == "MOTION"
                or asset.get("evidence_capable") is False or beat.get("motion_asset_id")
                or asset.get("usage_scope") == "LOCAL_PREVIEW_ONLY"
                or is_local_preview_origin(asset, project)
                or (asset.get("rights") or {}).get("synthetic") is True):
            raise WorkflowError("VISUAL_EVIDENCE_REQUIRED", "Generated or support-only media cannot show proof.")
        if any(k in beat for k in ("evidence_need", "roll", "motion_mode")):
            if beat.get("evidence_need") != "direct_observation":
                raise WorkflowError("VISUAL_EVIDENCE_REQUIRED", "Typed proof needs an actual observation.")
            if claims is None:
                from .shared_copy import document, inside
                try:
                    ledger = document(inside(project, "script/claims.json"))
                    if ledger.get("schema") != "contentops.claim-ledger/v1":
                        raise ValueError()
                    claims = {r["id"]: r for r in ledger["claims"]}
                except (KeyError, OSError, ValueError, TypeError, SharedCopyError):
                    raise WorkflowError("VISUAL_EVIDENCE_REFERENCE_MISMATCH",
                                        "Check the current claim ledger before using proof.") from None
            line = cue_by_id.get(beat.get("segment_id"), {}) if planned is not None else beat
            _proof_link(beat, line, asset, claims)
    if not any(isinstance(b, dict) and "evidence_need" in b
               and (b.get("motion_asset_id") or b.get("asset_id")) for b in beats):
        return
    mounted = {}
    for shot in final_shots or ():
        mounted.setdefault(shot["segment_id"], []).append(shot["asset_id"])
    offsets = {}
    for index, beat in enumerate(beats):
        if not isinstance(beat, dict):
            continue  # the existing M5 schema/adapter owns malformed placement checks
        segment = (str(beat.get("segment_id") or "").strip() if planned is not None else
                   str(beat.get("id") or f"segment-{index+1:03d}"))
        offset = offsets.get(segment, 0)
        offsets[segment] = offset + 1
        need = beat.get("evidence_need")
        chosen = beat.get("motion_asset_id") or beat.get("asset_id")
        if "evidence_need" not in beat or not chosen:
            continue
        if need not in ("direct_observation", "explanation"):
            raise WorkflowError("VISUAL_EVIDENCE_NEED", "Choose direct_observation or explanation.")
        if beat.get("visual_role") == "proof" and need != "direct_observation":
            raise WorkflowError("VISUAL_EVIDENCE_REQUIRED", "Proof needs a real observation, not generated support.")
        if not isinstance(chosen, str) or not re.fullmatch(r"[\w.-]{1,128}", chosen):
            raise WorkflowError("VISUAL_MATERIAL_REQUIRED", "Name one registered material.")
        if final_shots is not None:
            ids = mounted.get(segment, [])
            if offset >= len(ids) or ids[offset] != chosen:
                raise WorkflowError("VISUAL_AUTHORED_MISMATCH",
                                    "Motion changed the nominated material. Review the placement before composing.")
        elif need == "explanation" and beat.get("motion_asset_id") and chosen not in assets:
            # A named motion derivative need not exist before the motion stage. It must
            # be the exact registered, rights-checked item when the storyboard is built.
            continue
        try:
            route = _material_route(assets.get(chosen, {}), need, project, root)
            choose_visual_route({"evidence_need": need, "available": [route], "rights_ok": True})
        except WorkflowError:
            raise
        except RightsError:
            raise WorkflowError("VISUAL_RIGHTS_MISSING", "Review the current local rights record.") from None
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, SharedCopyError):
            raise WorkflowError("VISUAL_INPUT_UNAVAILABLE", "Check the nominated local material.") from None


def _advisory_material_route(asset, need, project, root):
    # A saved local preview or a research-only source is not a display nomination,
    # regardless of which type field the editor chooses in the project manifest.
    if asset.get("usage_scope") == "CLAIM_VERIFICATION_ONLY" or asset.get("media_use_authorized") is False:
        raise WorkflowError("VISUAL_EVIDENCE_ONLY", "This source is for verification, not on-screen use.")
    if asset.get("permission") == "USER_PROVIDED_LOCAL" or asset.get("usage_scope") == "LOCAL_PREVIEW_ONLY":
        from contentops.media.local_assets import is_valid_local_preview_asset
        from .shared_copy import inside
        inside(project, "receipts/user-assets-import.json")
        if (asset.get("type") in ("USER_PROVIDED_IMAGE", "USER_PROVIDED_VIDEO") and
                is_valid_local_preview_asset(asset, project, root)):
            raise WorkflowError("VISUAL_LOCAL_PREVIEW_ONLY",
                                "Verified local import: preview only. Review source, rights and intended use "
                                "through the existing intake; do not relabel it or use an illustration as proof.")
        raise WorkflowError("VISUAL_LOCAL_PREVIEW_INVALID", "Recheck the original preview import and receipt.")
    return _material_route(asset, need, project, root)


def _editor_review(need, route, asset, beat, authored):
    """Unperformed checks for the selected shot, never a claim about its pixels."""
    rights = asset.get("rights")
    synthetic = (route == "GENERATED_SUPPORT" or bool(asset.get("generated"))
                 or (isinstance(rights, dict) and bool(rights.get("synthetic"))))
    if need == "direct_observation":
        basis = "OBSERVATION_SOURCE"
        checks = (["Show the actual operation and result in the source recording; verify the cue timing."]
                  if route == "RECORDING" else
                  ["Keep the source context and exact evidence visible; verify that the close-up supports the claim."])
    elif synthetic:
        basis = "GENERATED_SUPPORT"
        checks = ["Label the illustration as support, not an observed result; verify facts against the original source."]
    elif route in EXPLANATION_ROUTES:
        basis = "GRAPHIC_EXPLANATION"
        checks = ["Check the diagram against the source; show the relation or mechanism, not decorative motion."]
    elif asset.get("evidence_capable") is True:
        basis = "SOURCE_EXPLANATION"
        checks = ["Keep the source and relevant detail identifiable; verify any highlighted action or value against it."]
    else:
        basis = "CONTEXT_EXPLANATION"
        checks = ["Use this material for context only; it has not been designated as observation evidence."]
    review = {"basis": basis, "checks": checks}
    # An explicit authored focus/variation is a reason to examine an edit, not a
    # command to animate. Never return its free text or guess the required effect.
    if authored and any(isinstance(beat.get(key), str) and beat[key].strip()
                        for key in ("visual_focus", "variation")):
        review["emphasis"] = ("If the declared focus or variation needs emphasis, check it at the actual "
                              "spoken/action cue and keep evidence and captions clear; otherwise omit it.")
    return review


def _review_cues(script):
    """Unique, nonblank current cue identities for new authoring advice only."""
    lines = script.get("lines")
    if not isinstance(lines, list):
        return {}
    unique, duplicates = {}, set()
    for line in lines:
        cue = line.get("id") if isinstance(line, dict) else None
        if not isinstance(cue, str) or not cue.strip() or cue in duplicates:
            continue
        if cue in unique:
            duplicates.add(cue)
            unique.pop(cue)
        else:
            unique[cue] = line
    return unique


def _linked_proof_checks(proofs, project):
    """Resolve individually linked authored proof hints, not the truth of the pixels.

    Missing or malformed optional linkage suppresses these hints without changing
    the existing advisory's gates. Two distinct linked digests permit only a
    conditional comparison reminder, not an assertion that a comparison occurred.
    """
    from .shared_copy import SharedCopyError, document, inside

    if not proofs:
        return set(), False
    try:
        ledger = document(inside(project, "script/claims.json"))
        if ledger.get("schema") != "contentops.claim-ledger/v1":
            return set(), False
        rows = ledger["claims"]
        if not isinstance(rows, list) or any(not isinstance(row, dict) or
                not isinstance(row.get("id"), str) or not isinstance(row.get("artifacts", []), list) for row in rows):
            return set(), False
        claims = {row["id"]: row for row in rows}
        if len(claims) != len(rows):
            return set(), False
        by_claim, linked = {}, set()
        for index, beat, asset, line in proofs:
            claim = line.get("claim")
            if not isinstance(claim, str) or not claim:
                continue
            try:
                _proof_link(beat, line, asset, claims)
            except WorkflowError:
                continue
            linked.add(index)
            # The verified file digest, not an alias for the same bytes, supplies
            # the distinct-source condition.
            by_claim.setdefault(claim, set()).add(asset["sha256"])
        return linked, any(len(digests) >= 2 for digests in by_claim.values())
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, SharedCopyError):
        return set(), False


def storyboard_advice(project: Path, root: Path) -> Dict[str, Any]:
    """Read only nominated local M5 materials; never grant use or change an authored shot."""
    from contentops.media.rights_gate import RightsError
    from contentops.paths import trusted_project_root
    from .shared_copy import SharedCopyError, document, inside

    report = {"state": "ADVISORY_ONLY", "shots": [], "production_ready": False,
              "publish_authorized": False, "rights_state": "NOT_VERIFIED_FOR_PUBLICATION"}
    try:
        trusted = trusted_project_root(project, root)
        if trusted is None or project == trusted or project.name == "_local":
            raise WorkflowError("VISUAL_PROJECT_REQUIRED", "Choose a content project.")
        script = document(inside(project, "script/script.json"))
        beats = script.get("visual_shots", script.get("lines"))
        if not isinstance(beats, list) or not beats:
            raise WorkflowError("VISUAL_BEATS_REQUIRED", "Declare the existing M5 shots or lines.")
        inventory = document(inside(project, "sources/assets.json"))
        assets = inventory["assets"]
        if not isinstance(assets, list) or any(not isinstance(a, dict) for a in assets):
            raise ValueError()
        by_id = {a["id"]: a for a in assets}
        if len(by_id) != len(assets):
            raise ValueError()

        proofs = []
        cues = _review_cues(script)
        for beat in beats:
            if not isinstance(beat, dict):
                raise ValueError()
            need = beat.get("evidence_need")
            if need not in ("direct_observation", "explanation"):
                raise WorkflowError("VISUAL_EVIDENCE_NEED", "Mark each reviewed beat as direct_observation or explanation.")
            if beat.get("visual_role") == "proof" and need != "direct_observation":
                raise WorkflowError("VISUAL_EVIDENCE_REQUIRED", "Typed proof needs an actual observation.")
            chosen = beat.get("motion_asset_id") or beat.get("asset_id")
            ids = [chosen] if chosen else beat.get("candidate_asset_ids")
            if not isinstance(ids, list) or not ids or any(not isinstance(i, str) or not re.fullmatch(r"[\w.-]{1,128}", i) for i in ids):
                raise WorkflowError("VISUAL_MATERIAL_REQUIRED", "Name an existing asset or list candidate_asset_ids.")
            options = []
            first_problem = None
            for asset_id in ids:
                try:
                    route = _advisory_material_route(by_id.get(asset_id, {}), need, project, root)
                    # Apply the same semantics before ranking: one unsuitable alternative must
                    # not poison a valid candidate, and an explicit choice must never switch.
                    choose_visual_route({"evidence_need": need, "available": [route], "rights_ok": True})
                    options.append((asset_id, route))
                except (WorkflowError, RightsError) as problem:
                    first_problem = first_problem or problem
                except (OSError, ValueError, KeyError, TypeError, RuntimeError, SharedCopyError):
                    first_problem = first_problem or WorkflowError("VISUAL_ASSET_UNAVAILABLE", "Check the selected material.")
            if not options:
                raise first_problem
            result = choose_visual_route({"evidence_need": need, "available": [r for _, r in options],
                                          "rights_ok": True})  # registered local inputs checked; not caller's flag
            nominated = next(i for i, route in options if route == result["route"])
            shot = {"shot": len(report["shots"]) + 1, "evidence_need": need,
                    "route": result["route"], "asset_id": nominated,
                    "selection": "AUTHORED" if chosen else "SUGGESTED"}
            if not chosen:
                # Expose only nominated alternatives that passed the same local checks for this beat.
                # A mechanism may still prefer a diagram; seeing another option never selects or approves it.
                other = [{"asset_id": aid, "route": route} for aid, route in dict.fromkeys(options)
                         if aid != nominated]
                if other:
                    shot["other_eligible_materials"] = other
            cue_id = (beat.get("segment_id")
                      if script.get("visual_shots") is not None else beat.get("id"))
            line = cues.get(cue_id) if isinstance(cue_id, str) else None
            # Retain existing asset-selection behavior for legacy/incomplete
            # inputs, but never give a concrete new editing hint without an
            # unambiguous current cue.
            if line is not None:
                asset = by_id[nominated]
                if beat.get("visual_role") == "proof":
                    # A proof nomination is not a current claim/source link. Until
                    # that explicit link is checked, return no execution or effects advice.
                    shot["edit_review"] = {
                        "basis": "PROOF_LINK_UNVERIFIED",
                        "checks": ["Check the current claim and source link before using this nomination as proof."],
                    }
                    if chosen and not beat.get("motion_asset_id"):
                        proofs.append((len(report["shots"]), beat, asset, line))
                else:
                    shot["edit_review"] = _editor_review(need, result["route"], asset, beat, bool(chosen))
            report["shots"].append(shot)
        linked, comparison = _linked_proof_checks(proofs, project)
        for index, beat, asset, _line in proofs:
            if index in linked:
                shot = report["shots"][index]
                shot["edit_review"] = _editor_review("direct_observation", shot["route"], asset, beat, True)
        if all("edit_review" in shot for shot in report["shots"]):
            report["edit_review"] = {
                "state": "NOT_RUN",
                "checks": [
                    "Watch the actual cut at normal speed: can a viewer explain the result, its source and what changed or what to do?",
                    "Check evidence and captions at the intended mobile size, and listen for intelligible, synchronized speech.",
                ],
            }
            if comparison:
                report["edit_review"]["comparison"] = (
                    "If these linked sources are intended as a comparison, keep conditions, scale and the changed factor visible; "
                    "check the before/after or counterexample against the actual sources.")
    except WorkflowError as exc:
        report.update(state="BLOCKED", reason=exc.code, next_step=exc.detail)
    except RightsError:
        report.update(state="BLOCKED", reason="VISUAL_RIGHTS_MISSING",
                      next_step="Review the local rights record; no material was acquired or approved.")
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, SharedCopyError):
        report.update(state="BLOCKED", reason="VISUAL_INPUT_UNAVAILABLE",
                      next_step="Check the current project-local M5 script, asset inventory and file references.")
    if report["state"] == "BLOCKED":
        # Keep the established partial-shot identities, not newly actionable
        # suggestions that could be mistaken for permission to continue.
        for shot in report["shots"]:
            shot.pop("edit_review", None)
        report.pop("edit_review", None)
    return report
