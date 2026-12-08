#!/usr/bin/env python3
"""Render one Manim scene shot (`BaseSceneEngine` / `ManimEngine` & P3-A adapter).

Supports both:
* P1-B ``BeatSpec`` capability slots (``formula_derivation``, ``algorithm_diagram``,
  ``math_graph``, ``math_formula_reveal``, ``attention_matrix_flow``) with
  ``design_tokens.json`` anti-black-background injection and millisecond duration
  locking (<= 1 frame drift at 30fps via FFprobe + FFmpeg tpad/trim).
* Legacy P3-A 2-8s clip specs (``math_formula_reveal``, ``attention_matrix_flow``)
  through ``animation_backend.plan_clip`` + ``check_motion_sample``.

Manim runs in the isolated runtime resolved via ``engine_router._resolve_manim_python``
(env ``CONTENTOPS_MANIM_PYTHON`` -> ``config/engine_registry.json`` / ``runtime/manim.lock.json``
-> ``.venv-manim`` -> current Python). Stdout emits one JSON object.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT / "src", ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from process_utils import hidden_run  # noqa: E402
from contentops.media.animation_backend import (  # noqa: E402
    MANIM_VERSION,
    AnimationError,
    build_receipt,
    clip_fingerprint,
    palette_from_dna,
    plan_clip,
    preflight,
    production_gate,
    select_backend,
)
from contentops.media.engine_router import (  # noqa: E402
    EngineRouteError,
    EngineRouter,
    _resolve_manim_python,
    _resolve_manim_tex_bins,
)
from contentops.media.generated_clip import register_generated_clip  # noqa: E402
from contentops.media.motion_sample import check_motion_sample  # noqa: E402
from contentops.media.quality_gate import MediaManifest  # noqa: E402
from contentops.paths import relative_label  # noqa: E402

LOCK_PATH = ROOT / "runtime" / "manim.lock.json"
SCENE_MODULE = ROOT / "scripts" / "manim_scenes.py"
SCENE_CLASS = {
    "math_formula_reveal": "MathFormulaReveal",
    "attention_matrix_flow": "AttentionMatrixFlow",
    "formula_derivation": "FormulaFocusScene",
    "cycle_graph": "CycleGraphScene",
    "algorithm_diagram": "AlgorithmDiagramScene",
    "math_graph": "MathGraphScene",
}
LEGACY_TEMPLATES = frozenset({"math_formula_reveal", "attention_matrix_flow"})
TARGET_FPS = 30
MAX_FRAME_DRIFT_MS = 35  # <= 1 frame at 30fps (33.3ms + rounding tolerance)
_FINGERPRINT_ENV = "CONTENTOPS_MANIM_PROPS"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_json_bytes(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _emit(payload: Dict[str, Any], code: int) -> int:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    return code


def _blocked_execution(decision: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "execution": {"state": "BLOCKED", "error": decision.get("detail"), "reused": False},
        "decision": decision,
    }


def _load_lock() -> Dict[str, Any]:
    if not LOCK_PATH.is_file():
        return {"backend": "manim", "version": MANIM_VERSION}
    lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    if lock.get("backend") != "manim":
        raise ValueError("MANIM_LOCK_BACKEND: lock does not declare backend manim")
    return lock


def _resolve_python() -> tuple[Path, str]:
    try:
        router = EngineRouter(root=ROOT)
        probe_cfg = dict((router.get_engine("manim").get("probe") or {}))
    except Exception:  # noqa: BLE001
        probe_cfg = {"env_var": "CONTENTOPS_MANIM_PYTHON", "lock_file": "runtime/manim.lock.json"}
    py_path, source = _resolve_manim_python(ROOT, probe_cfg)
    if py_path is None or not py_path.is_file():
        raise ValueError(f"MANIM_VENV_MISSING: interpreter not found ({source})")
    return py_path, source


def _which(name: str) -> bool:
    import shutil
    return shutil.which(name) is not None


def _resolve_tex_info() -> Dict[str, Any]:
    try:
        router = EngineRouter(root=ROOT)
        probe_cfg = dict((router.get_engine("manim").get("probe") or {}))
    except Exception:  # noqa: BLE001
        probe_cfg = {}
    return _resolve_manim_tex_bins(ROOT, probe_cfg)


def environment_probe() -> Dict[str, Any]:
    """Probe the isolated Manim venv by importing manim, manimpango, and cairo."""
    try:
        lock = _load_lock()
        python, source = _resolve_python()
    except (OSError, ValueError) as exc:
        return {
            "manim": False, "node": True, "ffmpeg": _which("ffmpeg"),
            "error": "MANIM_VENV", "detail": str(exc),
        }
    proc = hidden_run(
        [str(python), "-c", "import manim, manimpango, cairo; print(manim.__version__)"],
        timeout=60,
    )
    lines = [ln.strip() for ln in (proc.stdout or "").splitlines() if ln.strip()]
    version = lines[-1] if (proc.returncode == 0 and lines) else None
    pinned = str(lock.get("version") or MANIM_VERSION)
    tex_info = _resolve_tex_info()
    latex_ok = bool(tex_info.get("mathtex_latex_available"))
    return {
        "manim": proc.returncode == 0 and bool(version),
        "manim_import": proc.returncode == 0,
        "version": version,
        "pinned_version": pinned,
        "venv_python": str(python),
        "python_source": source,
        "text_vector_ready": proc.returncode == 0,
        "mathtex_latex_available": bool(latex_ok),
        "tex_bin_dir": tex_info.get("bin_dir"),
        "tex_source": tex_info.get("source"),
        "latex_required": False,
        "node": True,
        "ffmpeg": _which("ffmpeg"),
        "detail": (proc.stderr or "")[-400:],
    }


def _scene_template_digest(lock: Mapping[str, Any], *, extra_paths: Sequence[Path] = ()) -> str:
    digest = hashlib.sha256()
    for path in sorted({SCENE_MODULE, LOCK_PATH, *extra_paths}):
        if path.is_file():
            digest.update(path.name.encode("utf-8"))
            digest.update(_sha256(path).encode("ascii"))
    return digest.hexdigest()


def _source_digests(spec_file: Path, raw: Mapping[str, Any]) -> List[str]:
    def walk(value: Any):
        if isinstance(value, str):
            text = value.strip().lower()
            if len(text) == 64 and all(c in "0123456789abcdef" for c in text):
                yield text
        elif isinstance(value, dict):
            for item in value.values():
                yield from walk(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                yield from walk(item)

    digests = [_sha256(spec_file)]
    digests.extend(walk(raw.get("props") or raw.get("payload") or {}))
    return list(dict.fromkeys(digests))


def _ffprobe(path: Path) -> Dict[str, Any]:
    proc = hidden_run([
        "ffprobe", "-v", "error", "-show_frames", "-show_streams", "-show_format",
        "-select_streams", "v:0", "-show_entries",
        "stream=codec_type,codec_name,width,height,pix_fmt,avg_frame_rate,r_frame_rate:"
        "format=duration:frame=best_effort_timestamp_time",
        "-of", "json", str(path),
    ], timeout=180)
    if proc.returncode != 0:
        return {"error": "FFPROBE_FAILED", "detail": (proc.stderr or "")[-400:]}
    try:
        raw = json.loads(proc.stdout or "{}")
    except ValueError:
        return {"error": "FFPROBE_FAILED", "detail": "ffprobe returned invalid JSON"}
    streams = raw.get("streams") or []
    video = next((row for row in streams if row.get("codec_type") == "video"), {})
    rate_raw = str(video.get("r_frame_rate") or "30/1")
    fps_val = 30.0
    if "/" in rate_raw:
        num, den = rate_raw.split("/", 1)
        if float(den or 1) > 0:
            fps_val = float(num or 30) / float(den or 1)
    elif rate_raw:
        fps_val = float(rate_raw)
    return {
        "codec_name": video.get("codec_name"),
        "width": video.get("width"),
        "height": video.get("height"),
        "pix_fmt": video.get("pix_fmt"),
        "avg_frame_rate": video.get("avg_frame_rate"),
        "r_frame_rate": video.get("r_frame_rate"),
        "duration_s": float((raw.get("format") or {}).get("duration") or 0.0),
        "has_audio": any(row.get("codec_type") == "audio" for row in streams),
        "frame_timestamps": [
            row.get("best_effort_timestamp_time")
            for row in (raw.get("frames") or [])
            if row.get("media_type", "video") != "audio"
        ],
        "fps": round(fps_val, 3),
    }


def _normalize(source: Path, target: Path, *, target_duration_ms: Optional[int] = None) -> Dict[str, Any]:
    """Normalize Manim render to 1080x1920 30fps yuv420p BT.709 tv-range and lock exact target duration."""
    target.parent.mkdir(parents=True, exist_ok=True)
    raw_probe = _ffprobe(source)
    raw_dur_s = float(raw_probe.get("duration_s") or 0.0)

    vf = (
        "scale=1080:1920:flags=lanczos:in_color_matrix=bt601:out_color_matrix=bt709:out_range=tv,"
        "fps=30,format=yuv420p,setsar=1,"
        "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv"
    )
    cmd = ["ffmpeg", "-y", "-hide_banner", "-nostdin", "-i", str(source)]
    trim_args: List[str] = []
    padded_ms = 0

    if target_duration_ms and target_duration_ms > 0:
        target_frames = max(1, int(round((target_duration_ms / 1000.0) * TARGET_FPS)))
        exact_s = target_frames / float(TARGET_FPS)
        if raw_dur_s > 0.0 and raw_dur_s < exact_s:
            pad_s = (exact_s - raw_dur_s) + 0.35
            padded_ms = int(round((exact_s - raw_dur_s) * 1000.0))
            vf = f"tpad=stop_mode=clone:stop_duration={pad_s:.4f},{vf}"
        trim_args = ["-t", f"{exact_s:.6f}"]

    cmd.extend([
        "-an", "-c:v", "libx264", "-threads", "4", "-pix_fmt", "yuv420p",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-color_range", "tv", "-r", str(TARGET_FPS),
        "-vf", vf, *trim_args, "-movflags", "+faststart", str(target),
    ])
    proc = hidden_run(cmd, timeout=300)
    if proc.returncode != 0 or not target.is_file():
        raise AnimationError("TRANSCODE", (proc.stderr or "ffmpeg failed")[-500:])
    return {"raw_duration_s": round(raw_dur_s, 3), "padded_ms": padded_ms}


def _extract_frames(video: Path, frames_dir: Path) -> List[Dict[str, Any]]:
    probe = _ffprobe(video)
    duration = float(probe.get("duration_s") or 0.0)
    times = [0.0, round(duration / 2, 3), max(0.0, round(duration - 0.1, 3))]
    frames_dir.mkdir(parents=True, exist_ok=True)
    extracted: List[Dict[str, Any]] = []
    for index, ts in enumerate(times):
        out = frames_dir / f"frame-{index}.png"
        proc = hidden_run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", str(ts),
             "-i", str(video), "-frames:v", "1", str(out)], timeout=120,
        )
        if proc.returncode == 0 and out.is_file():
            extracted.append({
                "position": ("first", "middle", "last")[index],
                "timestamp_s": ts, "path": relative_label(out),
            })
    return extracted


def _trusted_cache_hit(
    sidecar: Path,
    output: Path,
    fingerprint: str,
    *,
    legacy_sample_qc: bool,
    target_duration_ms: int,
) -> Optional[Dict[str, Any]]:
    if not sidecar.is_file() or not output.is_file():
        return None
    payload = _read_json(sidecar)
    if payload is None or str(payload.get("fingerprint") or "") != fingerprint:
        return None
    recorded = str((payload.get("output") or {}).get("output_sha256")
                   or payload.get("output_sha256") or "").lower()
    if recorded != _sha256(output):
        return None
    probe = _ffprobe(output)
    if probe.get("error"):
        return None
    actual_ms = int(round(float(probe.get("duration_s") or 0.0) * 1000.0))
    if abs(actual_ms - target_duration_ms) > MAX_FRAME_DRIFT_MS:
        return None
    if legacy_sample_qc:
        checked = check_motion_sample(output, probe=probe)
        if checked.get("state") != "TECHNICALLY_CHECKED":
            return None
    else:
        checked = {"state": "TECHNICALLY_CHECKED", "frame_count": len(probe.get("frame_timestamps") or [])}
    return {"sha256": recorded, "receipt": payload, "probe": probe, "qc": checked}


def _build_sidecar_payload(*, project: Path, asset_id: str, fingerprint: str,
                           template: str, account_id: str, placement_id: str,
                           probe: Mapping[str, Any], sha: str, spec_logical: str,
                           raw: Mapping[str, Any], dna: Mapping[str, Any]) -> Dict[str, Any]:
    digests = _source_digests(project / spec_logical[len("project://"):], raw) if spec_logical.startswith("project://") else []
    return {
        "schema": "contentops.video-receipt/v1",
        "run_id": f"{project.name}-{asset_id}-{fingerprint[:12]}",
        "engine": "manim",
        "backend": "manim",
        "backend_version": MANIM_VERSION,
        "account_id": account_id,
        "placement_id": placement_id,
        "asset_id": asset_id,
        "template": template,
        "fingerprint": fingerprint,
        "template_digest": _scene_template_digest(_load_lock()),
        "dna_digest": hashlib.sha256(json.dumps(
            dna, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")).hexdigest(),
        "source_digests": digests,
        "source_spec": spec_logical,
        "source_rights": "GENERATED_LOCAL_NO_COMMERCIAL_CLEARANCE",
        "output_sha256": sha,
        "output": {
            "path": f"project://assets/generated/manim/{asset_id}.mp4",
            "repo_path": f"projects/{project.name}/assets/generated/manim/{asset_id}.mp4",
            "output_sha256": sha,
        },
        "generated": True,
        "evidence_capable": False,
        "evidence_use": "VISUAL_SUPPORT",
        "counts_as_real_recording": False,
        "source_kind": "vector_animation",
        "technical_qc": {
            "approved": True, "reasons": [],
            "probe": {k: v for k, v in probe.items() if k != "frame_timestamps"},
        },
        "human_review": "PENDING_FOUNDER_REVIEW",
        "production_ready": False,
        "publish_authorized": False,
        "execution_authorized": False,
    }


def _register(*, project: Path, final: Path, asset_id: str, placement_id: str,
              fingerprint: str, sha: str, template: str, sidecar_name: str) -> Dict[str, Any]:
    return register_generated_clip(
        project=project, repo_root=ROOT, asset_id=asset_id, placement_id=placement_id,
        output=final, sha256=sha, fingerprint=fingerprint, backend="manim",
        receipt_name=sidecar_name,
    )


def validate_easel_input(project: Path, asset_id: str) -> Dict[str, Any]:
    manifest_path = project / "work" / "m45" / "manim-media-manifest.json"
    try:
        manifest = MediaManifest.load(manifest_path)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"state": "BLOCKED", "code": "EASEL_MANIFEST_UNREADABLE", "detail": str(exc),
                "accepted_by_easel": False, "production_ready": False, "publish_authorized": False}
    envelope = manifest.envelope_for(asset_id)
    if envelope is None:
        return {"state": "BLOCKED", "code": "EASEL_ASSET_MISSING", "detail": asset_id,
                "accepted_by_easel": False, "production_ready": False, "publish_authorized": False}
    try:
        active = manifest.timeline_assets()
    except Exception as exc:
        return {"state": "BLOCKED", "code": "EASEL_TIMELINE_INVALID", "detail": str(exc),
                "accepted_by_easel": False, "production_ready": False, "publish_authorized": False}
    active_ids = [row.asset_id for row in active]
    violations: List[str] = []
    if envelope.generated is not True:
        violations.append("generated")
    if envelope.evidence_capable is not False:
        violations.append("evidence_capable")
    if str(envelope.evidence_use or "") != "VISUAL_SUPPORT":
        violations.append("evidence_use")
    if envelope.production_ready is not False:
        violations.append("production_ready")
    if envelope.placement_id is None or not envelope.path.startswith("project://"):
        violations.append("path_or_placement")
    if violations:
        return {"state": "BLOCKED", "code": "EASEL_BOUNDARY", "detail": ", ".join(violations),
                "accepted_by_easel": False, "production_ready": False, "publish_authorized": False}
    return {
        "state": "ACCEPTED_AS_VISUAL_SUPPORT", "code": "EASEL_INPUT_OK",
        "detail": "one manifest, one timeline; generated visual support, no claim",
        "accepted_by_easel": True,
        "timeline_active_asset_ids": active_ids,
        "asset_id": asset_id,
        "placement_id": envelope.placement_id,
        "evidence_capable": False,
        "production_ready": False,
        "publish_authorized": False,
    }


def _normalize_template_name(raw_name: str) -> str:
    key = str(raw_name or "").strip().lower()
    aliases = {
        "formula_derivation": "formula_derivation",
        "formula_focus": "formula_derivation",
        "cycle_graph": "cycle_graph",
        "algorithm_diagram": "algorithm_diagram",
        "math_graph": "math_graph",
        "math_formula_reveal": "math_formula_reveal",
        "attention_matrix_flow": "attention_matrix_flow",
        "math": "formula_derivation",
        "attention": "attention_matrix_flow",
    }
    return aliases.get(key, key)


def render(
    project: Path,
    spec_path: Path,
    *,
    placement_id: str,
    asset_id: str,
    account_id: str,
    purpose: str,
    duration_ms_override: Optional[int] = None,
) -> int:
    project = project.resolve()
    spec_file = spec_path if spec_path.is_absolute() else project / spec_path
    try:
        spec_file.resolve().relative_to(project)
    except ValueError:
        return _emit(_blocked_execution({"state": "BLOCKED", "code": "PATH",
                                         "detail": "spec escapes the project"}), 1)
    raw = json.loads(spec_file.read_text(encoding="utf-8"))
    props_raw = dict(raw.get("props") or raw.get("payload") or {})
    custom_scene_ref = str(
        raw.get("custom_scene")
        or props_raw.get("custom_scene")
        or ""
    ).strip()
    template = _normalize_template_name(str(raw.get("template") or raw.get("beat_type") or ""))
    bespoke_entry: Optional[Dict[str, Any]] = None
    if custom_scene_ref:
        try:
            bespoke_entry = EngineRouter(root=ROOT).resolve_bespoke_scene(
                project,
                custom_scene_ref,
                account_or_dna=account_id,
                beat_type=template or None,
                explicit_engine="manim",
            )
        except EngineRouteError as exc:
            return _emit(_blocked_execution({"state": "BLOCKED", "code": exc.code, "detail": exc.detail}), 1)
        scene_module_path = Path(bespoke_entry["entry_path"])
        requested_cls = str(raw.get("scene_class") or props_raw.get("scene_class") or "").strip()
        avail_classes = list(bespoke_entry.get("scene_classes") or [])
        scene_class_name = requested_cls or str(bespoke_entry.get("default_scene_class") or "")
        if not scene_class_name or (avail_classes and scene_class_name not in avail_classes):
            return _emit(_blocked_execution({
                "state": "BLOCKED",
                "code": "BESPOKE_SCENE_CLASS_MISSING",
                "detail": f"bespoke scene {custom_scene_ref!r} missing TokenizedScene subclass (found: {avail_classes})",
            }), 1)
        if not template:
            template = "bespoke_manim"
    else:
        if template not in SCENE_CLASS:
            return _emit(_blocked_execution({"state": "BLOCKED", "code": "UNKNOWN_TEMPLATE",
                                             "detail": f"{template!r} is not a Manim capability slot"}), 1)
        scene_module_path = SCENE_MODULE
        scene_class_name = SCENE_CLASS[template]
    backend = "manim"

    lock = _load_lock()
    probe = environment_probe()
    if not probe.get("manim") or not probe.get("ffmpeg"):
        return _emit(_blocked_execution({
            "state": "BLOCKED",
            "code": "RUNTIME_MISSING",
            "detail": f"manim={probe.get('manim')} ffmpeg={probe.get('ffmpeg')}: {probe.get('detail', '')}",
        }), 1)

    is_legacy_shot = bool(
        template in LEGACY_TEMPLATES
        and "props" in raw
        and duration_ms_override is None
        and "beat_id" not in raw
    )
    if is_legacy_shot:
        decision = select_backend(
            account_id=account_id, shot_type=str(raw.get("shot_type") or "math"),
            explicit=backend,
            readiness={backend: preflight(backend, probe).get("state") == "READY"},
            purpose=purpose,
        )
        if decision.get("state") != "SELECTED":
            return _emit(_blocked_execution(decision), 1)

    dna = json.loads((ROOT / "config" / "accounts" / f"{account_id}.json").read_text(encoding="utf-8"))
    palette = palette_from_dna(dna)
    props = dict(raw.get("props") or raw.get("payload") or {})
    props["account_slug"] = account_id
    props["beat_type"] = template
    if raw.get("design_tokens"):
        props["design_tokens"] = dict(raw["design_tokens"])
    if raw.get("word_timestamps") and not props.get("word_timestamps"):
        props["word_timestamps"] = list(raw["word_timestamps"])
    if bespoke_entry:
        props["custom_scene"] = bespoke_entry["registry_key"]
        props["scene_class"] = scene_class_name
    props["palette"] = palette
    props["font"] = str((dna.get("visual") or {}).get("caption_style", {}).get("font") or "Noto Sans SC")

    target_ms = int(
        duration_ms_override
        or raw.get("duration_ms")
        or round(float(raw.get("duration_s") or 4.0) * 1000.0)
    )
    target_ms = max(400, target_ms)
    props["duration_ms"] = target_ms
    props["duration_s"] = round(target_ms / 1000.0, 3)

    if purpose == "test" and not str(props.get("testBanner") or "").strip():
        props["testBanner"] = "测试用途 · 技术样片"
    elif purpose != "test":
        props.pop("testBanner", None)

    if is_legacy_shot:
        try:
            spec = plan_clip(
                account_id=account_id, template=template, placement_id=placement_id,
                asset_id=asset_id, props=props,
                duration_s=float(raw.get("duration_s") or 4.0), backend=backend, dna=dna,
            )
            target_ms = int(round(float(spec["duration_s"]) * 1000.0))
        except AnimationError as exc:
            return _emit(_blocked_execution({"state": "BLOCKED", "code": exc.code, "detail": exc.detail}), 1)

    extra_digest_paths = (scene_module_path,) if bespoke_entry else ()
    template_digest = _scene_template_digest(lock, extra_paths=extra_digest_paths)
    gate = production_gate(account_id=account_id, has_real_recording=False, purpose=purpose)
    fingerprint = clip_fingerprint(
        account_id=account_id, template=template, placement_id=placement_id,
        asset_id=asset_id, purpose=purpose, duration_s=round(target_ms / 1000.0, 3),
        props=props, dna=dna, source_digests=_source_digests(spec_file, raw),
        version=str(probe.get("version") or MANIM_VERSION), backend=backend,
        template_digest=template_digest,
    )

    final = project / "assets" / "generated" / "manim" / f"{asset_id}.mp4"
    sidecar = final.with_name(final.name + ".receipt.json")
    logical = f"project://assets/generated/manim/{asset_id}.mp4"
    spec_logical = "project://" + spec_file.resolve().relative_to(project).as_posix()

    cached = _trusted_cache_hit(
        sidecar, final, fingerprint,
        legacy_sample_qc=is_legacy_shot,
        target_duration_ms=target_ms,
    )
    if cached is not None:
        registration = _register(
            project=project, final=final, asset_id=asset_id, placement_id=placement_id,
            fingerprint=fingerprint, sha=cached["sha256"], template=template,
            sidecar_name=sidecar.name,
        )
        easel = validate_easel_input(project, asset_id)
        return _emit({
            "execution": {
                "state": "REUSED", "reused": True,
                "output": logical,
                "adapter_receipt": "project://receipts/" + f"manim-{asset_id}.json",
            },
            "receipt": "project://receipts/" + f"manim-{asset_id}.json",
            "decision": {
                "state": "REUSED", "detail": "fingerprint, bytes and timing QC all match",
                "production_gate": gate.get("code"),
            },
            "registration": registration, "easel_input": easel,
            "sha256": cached["sha256"], "fingerprint": fingerprint,
        }, 0)

    work = project / "work" / "animation" / "manim" / asset_id
    work.mkdir(parents=True, exist_ok=True)
    media_dir = work / "media"
    props_path = work / f"{asset_id}.props.json"
    _write_json_bytes(props_path, props)
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    env[_FINGERPRINT_ENV] = str(props_path)
    tex_bin_dir = probe.get("tex_bin_dir")
    if tex_bin_dir:
        env["PATH"] = f"{tex_bin_dir}{os.pathsep}{env.get('PATH', '')}"
    py_path_parts = [str(ROOT / "scripts"), str(ROOT / "src")]
    if bespoke_entry:
        py_path_parts.insert(0, str(scene_module_path.parent))
    if env.get("PYTHONPATH"):
        py_path_parts.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(py_path_parts)
    python, _source = _resolve_python()
    command = [
        str(python), "-m", "manim", "render", "-q", "l", "--fps", str(TARGET_FPS),
        "--format", "mp4", "-r", "1080,1920", "--media_dir", str(media_dir),
        "-o", f"{asset_id}.raw", str(scene_module_path), scene_class_name,
    ]
    try:
        proc = hidden_run(command, cwd=str(ROOT), timeout=900, env=env)
    except Exception as exc:
        return _emit(_blocked_execution({"state": "BLOCKED", "code": "RENDER_TIMEOUT",
                                         "detail": str(exc)}), 1)
    log_path = work / f"{asset_id}.render.log"
    log_path.write_text((proc.stdout or "") + "\n" + (proc.stderr or ""), encoding="utf-8")

    candidates = sorted(media_dir.rglob(f"{asset_id}.raw.mp4"))
    if proc.returncode != 0 or not candidates:
        detail = (proc.stderr or proc.stdout or "manim render failed").strip()
        summary = " | ".join(line.strip() for line in detail.splitlines() if line.strip())[:600]
        return _emit(_blocked_execution({"state": "BLOCKED", "code": "RENDER_FAILED",
                                         "detail": summary or "manim render failed"}), 1)
    try:
        norm_meta = _normalize(candidates[0], final, target_duration_ms=target_ms)
    except AnimationError as exc:
        return _emit(_blocked_execution({"state": "BLOCKED", "code": exc.code, "detail": exc.detail}), 1)

    final_probe = _ffprobe(final)
    actual_ms = int(round(float(final_probe.get("duration_s") or 0.0) * 1000.0))
    drift_ms = actual_ms - target_ms
    if abs(drift_ms) > MAX_FRAME_DRIFT_MS:
        return _emit(_blocked_execution({
            "state": "BLOCKED", "code": "DURATION_DRIFT",
            "detail": f"normalized clip duration {actual_ms}ms drifts from target {target_ms}ms by {drift_ms}ms (> {MAX_FRAME_DRIFT_MS}ms)",
        }), 1)

    if is_legacy_shot:
        checked = check_motion_sample(final, probe=final_probe)
        if checked.get("state") != "TECHNICALLY_CHECKED":
            return _emit(_blocked_execution({"state": "BLOCKED", "code": "SAMPLE_QC",
                                             "detail": checked.get("reason")}), 1)
    else:
        if final_probe.get("width") != 1080 or final_probe.get("height") != 1920:
            return _emit(_blocked_execution({
                "state": "BLOCKED", "code": "SAMPLE_DIMENSIONS",
                "detail": f"got {final_probe.get('width')}x{final_probe.get('height')}, expected 1080x1920",
            }), 1)
        checked = {
            "state": "TECHNICALLY_CHECKED",
            "frame_count": len(final_probe.get("frame_timestamps") or []),
            "target_duration_ms": target_ms,
            "actual_duration_ms": actual_ms,
            "drift_ms": drift_ms,
            **norm_meta,
        }

    frames = _extract_frames(final, project / "receipts" / "frames" / asset_id)
    sha = _sha256(final)

    receipt = build_receipt(
        project_id=project.name, account_id=account_id, placement_id=placement_id,
        asset_id=asset_id, backend=backend, template=template, output_path=logical,
        sha256=sha, probe={**final_probe, "fps": TARGET_FPS}, purpose=purpose, source_spec=spec_logical,
        version=str(probe.get("version") or MANIM_VERSION), skill_source=None, technical_qc="TECHNICALLY_CHECKED",
    )
    receipt["fingerprint"] = fingerprint
    receipt["production_gate"] = gate
    receipt["template_digest"] = template_digest
    receipt["preview_frames"] = frames
    receipt["render_command"] = command
    receipt["timing_lock"] = {
        "target_duration_ms": target_ms,
        "actual_duration_ms": actual_ms,
        "drift_ms": drift_ms,
        "max_frame_drift_ms": MAX_FRAME_DRIFT_MS,
        **norm_meta,
    }
    receipt_path = project / "receipts" / f"manim-{asset_id}.json"
    _write_json_bytes(receipt_path, receipt)

    sidecar_payload = _build_sidecar_payload(
        project=project, asset_id=asset_id, fingerprint=fingerprint, template=template,
        account_id=account_id, placement_id=placement_id, probe=final_probe, sha=sha,
        spec_logical=spec_logical, raw=raw, dna=dna,
    )
    _write_json_bytes(sidecar, sidecar_payload)

    registration = _register(
        project=project, final=final, asset_id=asset_id, placement_id=placement_id,
        fingerprint=fingerprint, sha=sha, template=template, sidecar_name=sidecar.name,
    )
    receipt["asset_registration"] = registration
    easel = validate_easel_input(project, asset_id)
    receipt["easel_input"] = easel
    _write_json_bytes(receipt_path, receipt)

    media_report = {
        "schema": "contentops.manim-media-report/v1",
        "asset_id": asset_id, "template": template, "backend": "manim",
        "output": logical, "sha256": sha, "fingerprint": fingerprint,
        "ffprobe": {k: v for k, v in final_probe.items() if k != "frame_timestamps"},
        "frame_count": len(final_probe.get("frame_timestamps") or []),
        "preview_frames": frames,
        "motion_sample": {"state": checked.get("state"), "frame_count": checked.get("frame_count")},
        "governance": {
            "generated": True, "evidence_capable": False,
            "production_ready": False, "publish_authorized": False,
        },
    }
    _write_json_bytes(project / "receipts" / f"manim-{asset_id}-media.json", media_report)

    return _emit({
        "execution": {
            "state": "EXECUTED", "reused": False,
            "output": logical,
            "adapter_receipt": "project://receipts/" + receipt_path.name,
        },
        "receipt": "project://receipts/" + receipt_path.name,
        "decision": {
            "state": "RENDERED", "detail": "technically checked; awaiting review",
            "production_gate": gate.get("code"),
        },
        "registration": registration, "easel_input": easel,
        "sha256": sha, "fingerprint": fingerprint,
        "timing_lock": receipt["timing_lock"],
    }, 0)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Render one Manim scene shot")
    parser.add_argument("project", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--render", action="store_true")
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--validate-easel", action="store_true")
    parser.add_argument("--backend", default="manim")
    parser.add_argument("--spec", default="")
    parser.add_argument("--placement-id", default="")
    parser.add_argument("--asset-id", default="")
    parser.add_argument("--account", default="")
    parser.add_argument("--duration-ms", type=int, default=None)
    parser.add_argument("--purpose", default="production", choices=("production", "test"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    project = args.project

    if args.preflight:
        try:
            probe = environment_probe()
            decision = preflight("manim", probe)
        except (OSError, ValueError) as exc:
            decision = {"state": "BLOCKED", "code": "MANIM_PROBE", "detail": str(exc)}
        return _emit({"execution": {"state": "READY" if decision.get("state") == "READY" else "BLOCKED"},
                      "decision": decision}, 0 if decision.get("state") == "READY" else 1)
    if args.validate_easel:
        result = validate_easel_input(project, args.asset_id)
        return _emit(result, 0 if result.get("accepted_by_easel") else 1)
    if not (args.spec and args.placement_id and args.asset_id and args.account):
        parser.error("--render requires --spec, --placement-id, --asset-id and --account")
    try:
        return render(
            project, Path(args.spec), placement_id=args.placement_id,
            asset_id=args.asset_id, account_id=args.account, purpose=args.purpose,
            duration_ms_override=args.duration_ms,
        )
    except (OSError, ValueError, AnimationError) as exc:
        code = getattr(exc, "code", "RENDER_FAILED")
        return _emit(_blocked_execution({"state": "BLOCKED", "code": code, "detail": str(exc)}), 1)


if __name__ == "__main__":
    raise SystemExit(main())
