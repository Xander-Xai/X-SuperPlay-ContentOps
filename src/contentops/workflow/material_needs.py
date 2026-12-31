"""Generate ``script/material-needs.json`` from the project's authored beats (#550 T7).

Both real video account DNAs set ``material_plan_required: true``, and the
asset stage refuses a project without ``script/material-needs.json`` — but no
generator existed, so the gate could only be satisfied by hand. This module
derives a first plan from what the project already declares:

* ``script/script.json`` lines (``id`` / ``asset_id`` / ``claim`` / ``narration``)
  or ``script/storyboard.json`` shots (``shot_id``) or ``script/lines.json``
  beats (``placement_id``);
* ``script/capture-plan.json`` when present (its ``evidence_need`` and capture
  mode are the authored capture contract);
* ``sources/assets.json`` asset types for the expected evidence route.

The mapping is mechanical and conservative:

* ``direct_observation`` -> expected ``RECORDING`` / ``SCREENSHOT`` / ``DOCUMENT``
  from the linked asset's type (or the capture-plan surface), requiring an
  ``asset_id``; a generated/simulated asset is never accepted here.
* ``explanation`` -> ``DIAGRAM`` (or ``GENERATED_SUPPORT`` for a generated
  motion asset, ``CARD`` for a card-only beat).
* ``decoration`` -> ``CARD`` for a transition beat with no claim or asset.

It writes nothing unless ``write=True``; an existing, different
``material-needs.json`` is never overwritten without ``force=True``. The
output is a *proposal* — the asset stage still validates every direct
observation against the real registered asset.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA = "contentops.material-needs/v1"
GENERATED_BY = "contentops.workflow.material_needs/v1"
MATERIAL_NEEDS_REL = Path("script") / "material-needs.json"
SCRIPT_REL = Path("script") / "script.json"
STORYBOARD_REL = Path("script") / "storyboard.json"
LINES_REL = Path("script") / "lines.json"
CAPTURE_PLAN_REL = Path("script") / "capture-plan.json"
ASSETS_REL = Path("sources") / "assets.json"

NEEDS = ("direct_observation", "explanation", "decoration")
ROUTES = ("RECORDING", "SCREENSHOT", "DOCUMENT", "DIAGRAM", "CARD", "GENERATED_SUPPORT")
CAPTURE_ROUTES = ("RECORDING", "SCREENSHOT", "DOCUMENT")

#: ``sources/assets.json`` type -> material-needs expected route.
_ASSET_ROUTE = {
    "SCREEN_RECORDING": "RECORDING", "REAL_SCREEN_RECORDING": "RECORDING",
    "REAL_SCREENSHOT": "SCREENSHOT", "SCREENSHOT": "SCREENSHOT",
    "REAL_DOCUMENT": "DOCUMENT", "DOCUMENT": "DOCUMENT",
    "DIAGRAM": "DIAGRAM", "CARD": "CARD",
    "GENERATED_IMAGE": "GENERATED_SUPPORT", "GENERATED_VIDEO": "GENERATED_SUPPORT",
    "GENERATED_SUPPORT": "GENERATED_SUPPORT",
    "SIMULATED_RECORDING": "GENERATED_SUPPORT", "SIMULATED_RECORDING_EDIT": "GENERATED_SUPPORT",
}

#: capture-plan surface -> material-needs expected route.
_SURFACE_ROUTE = {
    "browser": "RECORDING", "terminal": "RECORDING", "task_screen": "RECORDING",
    "document": "DOCUMENT",
    "whiteboard": "DIAGRAM", "owned_demo": "DIAGRAM", "card": "CARD",
}


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _beats_from_script(project: Path) -> tuple[List[Dict[str, Any]], str]:
    """Authored beats in order, from whichever script file exists."""
    script = _read_json(project / SCRIPT_REL)
    if script:
        lines = script.get("visual_shots") if isinstance(script.get("visual_shots"), list) else script.get("lines")
        if isinstance(lines, list) and lines:
            beats = []
            for row in lines:
                if not isinstance(row, dict):
                    continue
                beat_id = row.get("shot_id") or row.get("id")
                if not isinstance(beat_id, str) or not beat_id.strip():
                    continue
                beats.append({
                    "beat_id": beat_id,
                    "start_ms": row.get("start_ms"),
                    "end_ms": row.get("end_ms"),
                    "text": row.get("narration") or row.get("caption") or "",
                    "asset_id": row.get("asset_id"),
                    "claim": row.get("claim"),
                    "evidence_need": row.get("evidence_need"),
                    "role": row.get("role") or row.get("kind"),
                })
            if beats:
                return beats, SCRIPT_REL.as_posix()
    storyboard = _read_json(project / STORYBOARD_REL)
    if storyboard and isinstance(storyboard.get("shots"), list):
        beats = []
        for row in storyboard["shots"]:
            if not isinstance(row, dict):
                continue
            beat_id = row.get("shot_id") or row.get("beat_id") or row.get("id")
            if not isinstance(beat_id, str) or not beat_id.strip():
                continue
            beats.append({
                "beat_id": beat_id,
                "start_ms": row.get("start_ms"),
                "end_ms": row.get("end_ms"),
                "text": row.get("narration") or row.get("text") or row.get("note") or "",
                "asset_id": row.get("asset_id"),
                "claim": row.get("claim"),
                "evidence_need": row.get("evidence_need"),
                "role": row.get("role") or row.get("source_type"),
            })
        if beats:
            return beats, STORYBOARD_REL.as_posix()
    lines_doc = _read_json(project / LINES_REL)
    if lines_doc and isinstance(lines_doc.get("beats"), list):
        beats = []
        for row in lines_doc["beats"]:
            if not isinstance(row, dict):
                continue
            beat_id = row.get("placement_id") or row.get("id")
            if not isinstance(beat_id, str) or not beat_id.strip():
                continue
            beats.append({
                "beat_id": beat_id,
                "start_ms": row.get("start_ms"),
                "end_ms": row.get("end_ms"),
                "text": row.get("text") or "",
                "asset_id": row.get("asset_id"),
                "claim": row.get("claim_id"),
                "evidence_need": row.get("evidence_need"),
                "role": row.get("role") or row.get("kind"),
            })
        if beats:
            return beats, LINES_REL.as_posix()
    return [], ""


def _capture_by_beat(project: Path) -> Dict[str, Dict[str, Any]]:
    document = _read_json(project / CAPTURE_PLAN_REL) or {}
    result: Dict[str, Dict[str, Any]] = {}
    for beat in document.get("beats") or []:
        if isinstance(beat, dict) and isinstance(beat.get("beat_id"), str):
            result[beat["beat_id"]] = beat
    return result


def _asset_types(project: Path) -> Dict[str, Dict[str, Any]]:
    document = _read_json(project / ASSETS_REL) or {}
    return {str(item["id"]): item for item in document.get("assets") or []
            if isinstance(item, dict) and item.get("id")}


def _truncate(text: str, limit: int = 80) -> str:
    cleaned = " ".join(str(text or "").split())
    return cleaned if len(cleaned) <= limit else cleaned[:limit - 1] + "…"


def _plan_beat(beat: Dict[str, Any], *, capture: Optional[Dict[str, Any]],
               assets: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    asset_id = beat.get("asset_id") if isinstance(beat.get("asset_id"), str) else None
    asset = assets.get(asset_id) if asset_id else None
    asset_route = _ASSET_ROUTE.get(str((asset or {}).get("type") or "").upper())
    generated = bool(asset and (asset.get("generated") is True
                                or str(asset.get("type") or "").upper().startswith(("GENERATED", "SIMULATED"))))
    need = None
    if isinstance(beat.get("evidence_need"), str) and beat["evidence_need"] in ("direct_observation", "explanation", "none"):
        need = beat["evidence_need"]
    if need is None and isinstance(capture, dict):
        declared = capture.get("evidence_need")
        if declared in ("direct_observation", "explanation", "none"):
            need = declared
    if need is None and isinstance(beat.get("material_need"), str) and beat["material_need"] in NEEDS:
        need = beat["material_need"]

    surface_route = None
    if isinstance(capture, dict):
        surface = (capture.get("capture") or {}).get("surface") if isinstance(capture.get("capture"), dict) else capture.get("surface")
        surface_route = _SURFACE_ROUTE.get(str(surface or ""))

    if need == "direct_observation":
        expected = asset_route if asset_route in CAPTURE_ROUTES else None
        if expected is None:
            expected = surface_route if surface_route in CAPTURE_ROUTES else "DOCUMENT"
        # A generated/simulated asset never satisfies a direct observation.
        if generated:
            expected = "DOCUMENT"
        return {"material_need": "direct_observation", "expected_evidence": expected,
                **({"asset_id": asset_id} if asset_id else {})}

    if need == "none":
        return {"material_need": "decoration", "expected_evidence": "CARD"}

    # Explanation or unclassified authored beat.
    if not beat.get("claim") and not asset_id and str(beat.get("role") or "").lower() in ("transition", "decoration"):
        return {"material_need": "decoration", "expected_evidence": "CARD"}
    if generated:
        expected = "GENERATED_SUPPORT"
    elif surface_route == "CARD":
        expected = "CARD"
    elif asset_route in ("DIAGRAM", "CARD", "GENERATED_SUPPORT"):
        expected = asset_route
    else:
        expected = "DIAGRAM"
    return {"material_need": "explanation", "expected_evidence": expected,
            **({"asset_id": asset_id} if asset_id and expected != "DIAGRAM" else {})}


def generate(project: "str | Path") -> Dict[str, Any]:
    """Derive a ``contentops.material-needs/v1`` document for this project."""
    project = Path(project)
    beats, source = _beats_from_script(project)
    if not beats:
        raise ValueError("MATERIAL_NEEDS_NO_BEATS: no script/script.json, storyboard.json "
                         "or lines.json beats found; write the script before generating")
    captures = _capture_by_beat(project)
    assets = _asset_types(project)
    planned: List[Dict[str, Any]] = []
    for beat in beats:
        capture = captures.get(beat["beat_id"])
        choice = _plan_beat(beat, capture=capture, assets=assets)
        row: Dict[str, Any] = {"beat_id": beat["beat_id"]}
        for key in ("start_ms", "end_ms"):
            if isinstance(beat.get(key), (int, float)) and not isinstance(beat.get(key), bool):
                row[key] = int(beat[key])
        row.update(choice)
        text = _truncate(beat.get("text") or "")
        if text:
            row["description"] = text
        if isinstance(beat.get("claim"), str) and beat["claim"]:
            row["claim"] = beat["claim"]
        if isinstance(beat.get("asset_id"), str) and beat["asset_id"] and "asset_id" not in row:
            row["asset_id"] = beat["asset_id"]
        if isinstance(capture, dict) and capture.get("route"):
            row["capture_route"] = capture.get("route")
        planned.append(row)
    return {
        "schema": SCHEMA,
        "scope": "Generated from authored beats; review before acquisition",
        "generated_by": GENERATED_BY,
        "source": source,
        "beats": planned,
    }


def validate_plan(document: Any) -> List[str]:
    """Structural problems for a material-needs document."""
    if not isinstance(document, dict):
        return ["material-needs must be a JSON object"]
    problems: List[str] = []
    if document.get("schema") != SCHEMA:
        problems.append(f"schema must be {SCHEMA!r}")
    beats = document.get("beats")
    if not isinstance(beats, list) or not beats:
        problems.append("beats must be a non-empty array")
        return problems
    seen = set()
    for index, beat in enumerate(beats, 1):
        if not isinstance(beat, dict):
            problems.append(f"beat {index} must be an object")
            continue
        beat_id = beat.get("beat_id")
        if not isinstance(beat_id, str) or not beat_id.strip():
            problems.append(f"beat {index} requires a beat_id")
        elif beat_id in seen:
            problems.append(f"duplicate beat_id {beat_id}")
        else:
            seen.add(beat_id)
        need = beat.get("material_need")
        expected = beat.get("expected_evidence")
        if need not in NEEDS:
            problems.append(f"beat {index} material_need must be one of {NEEDS}")
        if expected not in ROUTES:
            problems.append(f"beat {index} expected_evidence must be one of {ROUTES}")
        if need == "direct_observation":
            if expected not in CAPTURE_ROUTES:
                problems.append(f"beat {index} direct_observation needs a capture route")
            if not isinstance(beat.get("asset_id"), str) or not beat.get("asset_id"):
                problems.append(f"beat {index} direct_observation requires asset_id")
    return problems


def write_plan(project: "str | Path", document: Dict[str, Any], *,
               force: bool = False) -> Dict[str, Any]:
    """Write ``script/material-needs.json``; never overwrite a different plan by default."""
    project = Path(project)
    problems = validate_plan(document)
    if problems:
        raise ValueError("MATERIAL_NEEDS_INVALID: " + "; ".join(problems[:4]))
    target = project / MATERIAL_NEEDS_REL
    payload = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
    if target.is_file():
        try:
            existing = target.read_text(encoding="utf-8")
        except OSError:
            existing = ""
        if existing == payload:
            return {"written": False, "path": target.as_posix(), "state": "UNCHANGED"}
        if not force:
            raise ValueError(
                "MATERIAL_NEEDS_EXISTS: script/material-needs.json already exists and "
                "differs; review it or pass --force to replace")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(payload, encoding="utf-8", newline="\n")
    return {"written": True, "path": target.as_posix(), "state": "WRITTEN"}


__all__ = ["SCHEMA", "GENERATED_BY", "MATERIAL_NEEDS_REL", "generate", "validate_plan",
           "write_plan"]
