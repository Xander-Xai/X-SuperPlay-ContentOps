#!/usr/bin/env python3
"""Account-scoped adapter for local Huashu Art Motion visual-support clips.

The verified local, non-paid renderer can create a draft without a project
execution grant or copy approval. The output remains GENERATED_VIDEO /
VISUAL_SUPPORT only, cannot support or replace a factual claim, and does not
authorize publication. Paid providers, network calls and publication remain
outside this adapter and their own authorization boundaries.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT / "src", ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from process_utils import hidden_run, python_executable  # noqa: E402
import skill_route  # noqa: E402
from contentops.media.image_contract import AssetKind, AssetRegistry, EvidenceUse  # noqa: E402
from contentops.media.probe import MediaFacts, probe_media, sha256_file  # noqa: E402
from contentops.media.media_envelope import (  # noqa: E402
    HUMAN_REVIEW_PENDING,
    TECHNICAL_PASS,
    MediaAssetEnvelope,
    MediaModality,
)
from contentops.media.motion_sample import check_motion_sample  # noqa: E402
from contentops.media.huashu_runtime import find_runtime  # noqa: E402
from contentops.media.quality_gate import AssetQualityGate, build_manifest  # noqa: E402
from contentops.workflow import copy_review  # noqa: E402
from contentops.paths import (relative_label, resolve_label,  # noqa: E402
                            resolve_project, trusted_project_root)

SKILL_ID = "x-superplay-huashu-motion"
SKILL_VERSION = "0.1.0"
UPSTREAM_SKILL = "huashu-art-motion"
UPSTREAM_VERSION = "1.2.0"
ACCOUNTS = ("x-superplay-1024", "x-superplay-future-intelligence")
SCHEMA = "contentops.huashu-motion-receipt/v1"
ASSET_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")
NATIVE_CANVASES = ((1080, 1920), (1920, 1080))
DEFAULT_CANVAS = (1080, 1920)
_LEGACY_CACHE_KEYS = ("script", "claims", "source_refs", "spec")
_PTS_TIME_RE = re.compile(r"pts_time:(-?[0-9]+(?:\.[0-9]+)?)")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00", "Z")


def _sha(path: Path) -> str:
    return sha256_file(path)


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # LF only: git normalizes *.json to LF, so CRLF would make a fresh
    # checkout's receipt bytes differ from the bytes hashed during render.
    path.write_bytes(
        (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def _project_path(value: str) -> Path:
    project = resolve_project(value)
    root = trusted_project_root(project, ROOT)
    if root is None:
        raise ValueError("PROJECT_OUTSIDE_REPO: expected projects/<slug>") from None
    relative = project.relative_to(root)
    if len(relative.parts) != 1:
        raise ValueError("PROJECT_INVALID: expected one project directory under projects/")
    if not project.is_dir():
        raise ValueError("PROJECT_MISSING: project directory does not exist")
    return project


def _project_account(project: Path) -> str:
    config = project / "project.yaml"
    if not config.is_file() and not config.is_symlink():
        raise ValueError("ACCOUNT_SLUG_MISSING: project.yaml is missing; refusing to infer account from directory name")
    from contentops.accounts import read_project_config
    try:
        document = read_project_config(project)
    except (OSError, ValueError, RuntimeError, TypeError):
        raise ValueError(
            "ACCOUNT_CONFIG_INVALID: project.yaml is unreadable, linked or ambiguous"
        ) from None
    account = document.get("account_slug")
    if not isinstance(account, str) or not account.strip():
        # TEST_ONLY diagnostic projects may declare a scoped render identity
        # under motion.diagnostic_account_id. This reaches the Huashu grammar
        # route only; M5 treats the project as account-bound solely through the
        # top-level account_slug/account_id fields, so ASR and publication gates
        # are not weakened by this opt-in.
        motion = document.get("motion")
        diagnostic = motion.get("diagnostic_account_id") if isinstance(motion, dict) else None
        account = diagnostic if isinstance(diagnostic, str) else ""
    account = account.strip()
    if not account:
        raise ValueError("ACCOUNT_SLUG_MISSING: project.yaml declares no account_slug")
    if account not in ACCOUNTS:
        raise ValueError(f"ACCOUNT_OUT_OF_SCOPE: {account} is not in {', '.join(ACCOUNTS)}")
    return account


def _project_canvas(project: Path) -> tuple[int, int]:
    """The declared native canvas; vertical 1080x1920 is the project default."""
    try:
        from contentops.accounts import read_project_config
        config = read_project_config(project)
    except (OSError, ValueError, RuntimeError, TypeError):
        return DEFAULT_CANVAS
    target = config.get("target") if isinstance(config, dict) else None
    resolution = target.get("resolution") if isinstance(target, dict) else None
    if isinstance(resolution, str):
        match = re.fullmatch(r"\s*(\d+)\s*x\s*(\d+)\s*", resolution, re.I)
        if match:
            return int(match.group(1)), int(match.group(2))
    return DEFAULT_CANVAS


def _runtime() -> Dict[str, Any]:
    try:
        skill_root = find_runtime(ROOT)
    except FileNotFoundError as exc:
        raise ValueError(f"RUNTIME_MISSING: {exc}") from None
    skill_md = skill_root / "SKILL.md"
    renderer = skill_root / "scripts" / "engine" / "render.py"
    if not skill_md.is_file() or not renderer.is_file():
        raise ValueError(f"RUNTIME_MISSING: expected {skill_md} and {renderer}")
    text = skill_md.read_text(encoding="utf-8")
    version_match = re.search(r"^\s*version:\s*[\"']?([^\"'\s]+)", text, re.M)
    version = version_match.group(1) if version_match else ""
    if version != UPSTREAM_VERSION:
        raise ValueError(f"RUNTIME_VERSION_MISMATCH: installed {version!r}, expected {UPSTREAM_VERSION}")
    return {"skill_id": UPSTREAM_SKILL, "version": version,
            "skill_md_sha256": _sha(skill_md), "renderer_sha256": _sha(renderer),
            "renderer": "shared-skill/scripts/engine/render.py",
            "wrapper": "scripts/huashu_render.py"}


def _preflight(project: Path, *, mode: str = "AUTO") -> Dict[str, Any]:
    problems: List[str] = []
    account: Optional[str] = None
    try:
        account = _project_account(project)
    except ValueError as exc:
        problems.append(str(exc))
    required = (
        "script/script.json", "script/claims.json", "script/assets.json",
        "sources/source-refs.json", "sources/assets.json",
    )
    for relative in required:
        if not (project / relative).is_file():
            problems.append(f"INPUT_MISSING:{relative}")

    review = copy_review.status(project)
    if mode == "STRICT" and review.get("state") != "APPROVED":
        problems.append(f"COPY_REVIEW_{review.get('state', 'UNKNOWN')}")

    route: Dict[str, Any] = {"verdict": "BLOCKED", "reason": "ACCOUNT_SLUG_MISSING"}
    if account:
        route = skill_route.resolve_capability(
            SKILL_ID, account=account, pipeline="M5", stage="motion")
        if route.get("verdict") != "RESOLVABLE":
            problems.append(f"SKILL_ROUTE_{route.get('reason', 'BLOCKED')}")
    runtime = _runtime()
    return {"account_id": account, "state": "BLOCKED" if problems else "READY",
            "problems": problems, "copy_review": review,
            "skill_route": route, "runtime": runtime,
            "execution_policy": {
                "state": "LOCAL_ONLY_PERMITTED",
                "project_grant_required": False,
                "network": False, "paid": False, "publication": False,
                "technical_preview_requires_copy_review": False,
            }}


def _read_json(path: Path) -> Dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"INVALID_JSON_OBJECT:{path.relative_to(ROOT).as_posix()}")
    return payload


def _validate_spec(project: Path, value: str) -> tuple[Path, Dict[str, Any]]:
    candidate = (project / value).resolve()
    try:
        candidate.relative_to(project.resolve())
    except ValueError:
        raise ValueError("SPEC_PATH_ESCAPE: spec must stay inside the project") from None
    if not candidate.is_file():
        raise ValueError(f"SPEC_MISSING:{candidate.relative_to(project).as_posix()}")
    spec = _read_json(candidate)
    if not (2.0 <= float(spec.get("duration") or 0.0) <= 8.0):
        raise ValueError("SPEC_DURATION: motion clips must be 2-8 seconds")
    width, height, fps = spec.get("width"), spec.get("height"), spec.get("fps")
    if (width, height) not in NATIVE_CANVASES or fps != 30:
        raise ValueError("SPEC_FORMAT: expected 1080x1920 or 1920x1080 at 30 fps")
    project_canvas = _project_canvas(project)
    if (width, height) != project_canvas:
        raise ValueError(
            "SPEC_CANVAS_MISMATCH: spec declares "
            f"{width}x{height} but the project canvas is "
            f"{project_canvas[0]}x{project_canvas[1]}"
        )
    if not isinstance(spec.get("cues"), list) or not spec["cues"]:
        raise ValueError("SPEC_CUES: at least one animation cue is required")
    # Permit one registered still image as evidence-led visual support. The
    # image must resolve to the exact asset path and bytes recorded in the M5
    # manifest; frame sequences, remote URLs, data URLs and character packs
    # remain outside this adapter's approved source-media contract.
    source = spec.get("contentops_source")
    images = [cue.get("image") for cue in spec.get("cues", [])
              if isinstance(cue, dict) and cue.get("image")]
    if images:
        if len(images) != 1 or not isinstance(source, dict):
            raise ValueError("SPEC_SOURCE_MEDIA: one image requires a registered contentops_source anchor")
        asset_id = str(source.get("asset_id") or "")
        expected_sha = str(source.get("sha256") or "")
        if not asset_id or not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
            raise ValueError("SPEC_SOURCE_MEDIA: asset_id and sha256 are required")
        manifest_path = project / "sources" / "assets.json"
        if not manifest_path.is_file():
            raise ValueError("SPEC_SOURCE_MEDIA: sources/assets.json is missing")
        manifest = _read_json(manifest_path)
        row = next((item for item in manifest.get("assets", [])
                    if str(item.get("id")) == asset_id), None)
        from contentops.media.local_assets import is_valid_local_preview_asset
        local_preview = bool(row and str(row.get("type") or "").upper()
                             == "USER_PROVIDED_IMAGE"
                             and is_valid_local_preview_asset(row, project, ROOT))
        if not row:
            raise ValueError("SPEC_SOURCE_MEDIA: anchor is not a registered real screenshot or imported user image")
        if (str(row.get("type") or "").upper() not in
                ("REAL_SCREENSHOT", "SCREENSHOT", "CODE_SNAPSHOT")
                and not local_preview):
            raise ValueError("SPEC_SOURCE_MEDIA: anchor is not a registered source screenshot, "
                             "code snapshot, or imported user image")
        if (str(row.get("permission") or "").upper() not in ("CREATED_BY_OWNER", "USER_PROVIDED")
                and not local_preview):
            raise ValueError("SPEC_SOURCE_MEDIA: screenshot permission is not recorded")
        if not str(row.get("usage_scope") or "").strip():
            raise ValueError("SPEC_SOURCE_MEDIA: screenshot usage_scope is missing")
        repo_path = str(row.get("repo_path") or "")
        if not repo_path:
            raise ValueError("SPEC_SOURCE_MEDIA: screenshot repo_path is missing")
        registered = resolve_label(repo_path).resolve()
        image_path = (candidate.parent / str(images[0])).resolve()
        try:
            image_path.relative_to(ROOT.resolve())
        except ValueError:
            raise ValueError("SPEC_SOURCE_MEDIA: image path escapes the repository") from None
        if image_path != registered:
            raise ValueError("SPEC_SOURCE_MEDIA: cue image does not match the registered asset path")
        if not image_path.is_file():
            raise ValueError("SPEC_SOURCE_MEDIA: registered screenshot is missing")
        actual_sha = _sha(image_path)
        if actual_sha != expected_sha or actual_sha != str(row.get("sha256") or ""):
            raise ValueError("SPEC_SOURCE_MEDIA: screenshot hash does not match its manifest and spec")

    def check_unsupported_media(value: Any) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key == "image" and child:
                    # Only cue.image was accepted above. Any other image key
                    # (e.g. grammar data.image) needs a distinct rights contract.
                    if value not in spec.get("cues", []):
                        raise ValueError("SPEC_EXTERNAL_MEDIA: image requires a separate rights-reviewed asset handoff")
                elif key in ("frames", "character") and child:
                    raise ValueError(f"SPEC_EXTERNAL_MEDIA: {key} requires a separate rights-reviewed asset handoff")
                check_unsupported_media(child)
        elif isinstance(value, list):
            for child in value:
                check_unsupported_media(child)
    check_unsupported_media(spec)
    return candidate, spec


def _ffprobe(path: Path) -> Dict[str, Any]:
    """Preview probe: shared stream facts plus frame timestamps only."""
    try:
        facts = probe_media(path)
    except (OSError, ValueError) as exc:
        return {"error": (str(exc) or "ffprobe failed")[-800:]}
    proc = hidden_run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "frame=best_effort_timestamp_time", "-of", "json", str(path),
    ], timeout=180)
    if proc.returncode != 0:
        return {"error": (proc.stderr or "ffprobe failed")[-800:]}
    try:
        raw = json.loads(proc.stdout or "{}")
    except ValueError:
        return {"error": "ffprobe returned invalid JSON"}
    stream = next((row for row in facts.streams
                   if row.get("codec_type") == "video"), {})
    return {
        "codec_name": stream.get("codec_name"),
        "width": stream.get("width"),
        "height": stream.get("height"),
        "pix_fmt": stream.get("pix_fmt"),
        "avg_frame_rate": stream.get("avg_frame_rate"),
        "r_frame_rate": stream.get("r_frame_rate"),
        "duration_s": float((facts.format or {}).get("duration") or 0.0),
        "has_audio": any(row.get("codec_type") == "audio" for row in facts.streams),
        "frame_timestamps": [
            row.get("best_effort_timestamp_time")
            for row in raw.get("frames", []) if isinstance(row, dict)
        ],
    }


def _sample_probe(facts: MediaFacts, frame_timestamps: List[float]) -> Dict[str, Any]:
    stream = next((row for row in facts.streams
                   if row.get("codec_type") == "video"), {})
    try:
        duration_s = float((facts.format or {}).get("duration") or 0.0)
    except (TypeError, ValueError):
        duration_s = 0.0
    return {
        "codec_name": stream.get("codec_name"),
        "width": stream.get("width"),
        "height": stream.get("height"),
        "pix_fmt": stream.get("pix_fmt"),
        "avg_frame_rate": stream.get("avg_frame_rate"),
        "r_frame_rate": stream.get("r_frame_rate"),
        "duration_s": duration_s,
        "has_audio": any(row.get("codec_type") == "audio" for row in facts.streams),
        "frame_timestamps": frame_timestamps,
    }


def _decode_pass(path: Path) -> List[float]:
    """One full decode pass: decode errors, black segments and CFR timestamps."""
    proc = hidden_run([
        "ffmpeg", "-hide_banner", "-nostats", "-loglevel", "info", "-xerror",
        "-i", str(path),
        # Account palettes use #0F1117 as a valid dark slate. pix_th=0.10 labels
        # that designed background as black for almost the whole frame; 0.04 still
        # catches true zero-level black frames without rejecting the approved palette.
        "-vf", "blackdetect=d=0.033:pix_th=0.04,showinfo",
        "-an", "-f", "null", "-",
    ], timeout=600)
    stderr = proc.stderr or ""
    segments = [line.strip() for line in stderr.splitlines()
                if "black_start:" in line]
    if proc.returncode != 0:
        raise ValueError(f"FULL_DECODE_FAILED:{stderr[-800:]}")
    if segments:
        raise ValueError("BLACK_FRAME_CHECK_FAILED: " + "; ".join(segments[:6]))
    timestamps: List[float] = []
    for line in stderr.splitlines():
        if "Parsed_showinfo" not in line:
            continue
        match = _PTS_TIME_RE.search(line)
        if match:
            timestamps.append(float(match.group(1)))
    return timestamps


def _technical_check(path: Path, *,
                     target_size: tuple[int, int] = DEFAULT_CANVAS) -> Dict[str, Any]:
    try:
        facts = probe_media(path)
    except (OSError, ValueError) as exc:
        probe = {"error": "FFPROBE_FAILED", "detail": str(exc)}
        check = check_motion_sample(path, probe=probe, target_size=target_size)
        raise ValueError(f"MOTION_SAMPLE_BLOCKED:{check.get('reason')}") from None
    timestamps = _decode_pass(path)
    probe = _sample_probe(facts, timestamps)
    check = check_motion_sample(path, probe=probe, target_size=target_size)
    if check.get("state") != "TECHNICALLY_CHECKED":
        raise ValueError(f"MOTION_SAMPLE_BLOCKED:{check.get('reason')}")
    return {"sample_check": check, "probe": probe, "full_decode": "PASS",
            "black_frame_segments": [], "decode_passes": 1,
            "canvas": f"{target_size[0]}x{target_size[1]}@30"}


def _canvas_label(spec: Dict[str, Any]) -> str:
    return f"{spec.get('width')}x{spec.get('height')}@{spec.get('fps')}"


def _template_label(spec: Dict[str, Any]) -> str:
    scene = spec.get("contentops_scene")
    template = scene.get("template") if isinstance(scene, dict) else None
    parts = [str(spec.get("grammar") or ""), str(template or spec.get("template") or "")]
    return "|".join(part for part in parts if part)


def _shared_value(project: Path, name: str, relative: str,
                  shared: Optional[Dict[str, str]]) -> str:
    provided = shared.get(name) if isinstance(shared, dict) else None
    if provided not in (None, ""):
        text = str(provided).strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", text):
            raise ValueError(f"SHARED_DIGEST_INVALID: {name} must be a 64-character sha256")
        return text
    return _sha(project / relative)


def _input_assets_digest(project: Path, line: Dict[str, Any],
                         spec: Dict[str, Any]) -> str:
    """Byte identity of the registered source media this placement depends on."""
    ids = set()
    source = spec.get("contentops_source")
    if isinstance(source, dict) and source.get("asset_id"):
        ids.add(str(source["asset_id"]))
    for key in ("asset_id", "source_asset_id"):
        value = line.get(key) if isinstance(line, dict) else None
        if value:
            ids.add(str(value))
    manifest_rows: List[Any] = []
    manifest_path = project / "sources" / "assets.json"
    if ids and manifest_path.is_file():
        try:
            manifest = _read_json(manifest_path)
            manifest_rows = manifest.get("assets") or []
        except (OSError, ValueError):
            manifest_rows = []
    entries: List[str] = []
    for asset_id in sorted(ids):
        digest = ""
        for row in manifest_rows if isinstance(manifest_rows, list) else []:
            if isinstance(row, dict) and str(row.get("id") or "") == asset_id:
                digest = str(row.get("sha256") or "").strip().lower()
                break
        entries.append(f"{asset_id}:{digest}")
    if isinstance(source, dict) and source.get("sha256"):
        entries.append(f"spec_source:{str(source['sha256']).strip().lower()}")
    if not entries:
        return ""
    return hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()


def _shot_cache_inputs(project: Path, placement_id: str, spec_path: Path,
                       spec: Dict[str, Any], *, script_doc: Dict[str, Any],
                       line: Dict[str, Any],
                       shared: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Content-addressed shot cache key inputs.

    Canvas (width x height @ fps), template/spec digest and referenced input
    asset digests participate alongside the shared script/claim/source digests
    and the runtime renderer pin held by ``_motion_fingerprint``. An aspect
    change therefore never reuses a vertical clip for a horizontal shot.
    """
    return {
        "script": _placement_script_sha(script_doc, placement_id),
        "claims": _shared_value(project, "claims", "script/claims.json", shared),
        "source_refs": _shared_value(project, "source_refs",
                                     "sources/source-refs.json", shared),
        "spec": _sha(spec_path),
        "canvas": _canvas_label(spec),
        "template": _template_label(spec),
        "assets": _input_assets_digest(project, line, spec),
    }


def _asset_manifest_rows(asset_id: str, logical: str, repo_path: str,
                         digest: str) -> Dict[str, Any]:
    return {
        "asset_id": asset_id,
        "source": {
            "id": asset_id, "type": "GENERATED_VIDEO", "repo_path": repo_path,
            "sha256": digest, "permission": "CREATED_BY_OWNER",
            "usage_scope": "VISUAL_SUPPORT only",
            "origin": "huashu-art-motion local code render",
            "generated": True, "evidence_capable": False,
            "evidence_use": "VISUAL_SUPPORT",
            "notes": "Generated visual; not source evidence. Claim source remains separately registered.",
            "receipt_ref": f"project://receipts/huashu-{asset_id}.json",
        },
        "script": {"path": logical, "sha256": digest,
                   "evidence_use": "VISUAL_SUPPORT", "generated": True},
    }


def _manifest_entries(receipt: Dict[str, Any]) -> Dict[str, Any]:
    output = receipt.get("output") if isinstance(receipt.get("output"), dict) else {}
    asset_id = str(receipt.get("asset_id") or "")
    repo_path = str(output.get("repo_path") or "")
    logical = str(output.get("path") or "")
    digest = str(output.get("output_sha256")
                 or receipt.get("output_sha256") or "").strip().lower()
    if (not asset_id or not repo_path or not logical
            or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise ValueError("MANIFEST_ENTRY_INCOMPLETE: rendered receipt lacks canonical output identity")
    return _asset_manifest_rows(asset_id, logical, repo_path, digest)


def _write_source_manifest(project: Path, entry: Dict[str, Any]) -> None:
    sources_path = project / "sources" / "assets.json"
    sources = _read_json(sources_path)
    assets = list(sources.get("assets") or [])
    replaced = False
    for index, old in enumerate(assets):
        if old.get("id") == entry["id"]:
            if old.get("repo_path") not in (None, entry["repo_path"]):
                raise ValueError(f"ASSET_ID_COLLISION:{entry['id']} points to another path")
            assets[index] = {**old, **entry}
            replaced = True
            break
    if not replaced:
        assets.append(entry)
    sources["assets"] = assets
    _write_json(sources_path, sources)


def _write_script_manifest(project: Path, asset_id: str,
                           entry: Dict[str, Any]) -> None:
    script_assets_path = project / "script" / "assets.json"
    script_assets = _read_json(script_assets_path)
    mapped = script_assets.get("assets")
    if not isinstance(mapped, dict):
        raise ValueError("SCRIPT_ASSET_MAP_INVALID: expected script/assets.json assets object")
    mapped[asset_id] = entry
    script_assets["assets"] = mapped
    _write_json(script_assets_path, script_assets)


def _register(project: Path, account: str, asset_id: str, placement_id: str,
              line: Dict[str, Any], claim: Dict[str, Any], spec_path: Path,
              spec: Dict[str, Any], output: Path, runtime: Dict[str, Any],
              technical: Dict[str, Any], *,
              shared: Optional[Dict[str, str]] = None,
              defer_manifests: bool = False) -> Dict[str, Any]:
    digest = _sha(output)
    script_doc = _read_json(project / "script" / "script.json")
    inputs = _shot_cache_inputs(project, placement_id, spec_path, spec,
                                script_doc=script_doc, line=line, shared=shared)
    shared_script = str((shared or {}).get("script") or "").strip().lower()
    if shared_script:
        if not re.fullmatch(r"[0-9a-f]{64}", shared_script):
            raise ValueError("SHARED_DIGEST_INVALID: script must be a 64-character sha256")
    else:
        shared_script = _sha(project / "script" / "script.json")
    fingerprint = _motion_fingerprint(inputs, runtime, placement_id)
    rel_output = relative_label(output)
    receipt_path = project / "receipts" / f"huashu-{asset_id}.json"
    sidecar = output.with_suffix(output.suffix + ".receipt.json")
    receipt: Dict[str, Any] = {
        "schema": "contentops.video-receipt/v1",
        "adapter_schema": SCHEMA,
        "run_id": f"{project.name}-{asset_id}-{fingerprint[:12]}",
        "created_at": _now(),
        "status": "TECHNICALLY_CHECKED",
        "engine": UPSTREAM_SKILL,
        "skill_version": runtime["version"],
        "adapter_version": SKILL_VERSION,
        "account_id": account,
        "placement_id": placement_id,
        "asset_id": asset_id,
        "claim_id": claim.get("id"),
        "claim_basis": claim.get("claim_basis") or (
            "editorial_transition_no_factual_assertion"
            if claim.get("editorial_only") else "source_backed_factual_claim"),
        "claim_text_sha256": hashlib.sha256(
            str(claim.get("text") or "").encode("utf-8")).hexdigest(),
        "input_sha256": inputs,
        "fingerprint": fingerprint,
        "output_sha256": digest,
        "command": [python_executable(), "scripts/huashu_render.py", "--spec",
                    spec_path.relative_to(project).as_posix(), "--out",
                    output.relative_to(project).as_posix()],
        "output": {"path": f"project://{output.relative_to(project).as_posix()}",
                   "repo_path": rel_output, "output_sha256": digest},
        "generated": True,
        "evidence_capable": False,
        "evidence_use": "VISUAL_SUPPORT",
        "source_lineage": {"script": "project://script/script.json",
                           "script_sha256": shared_script,
                           "claims": "project://script/claims.json",
                           "source_refs": "project://sources/source-refs.json",
                           "source_claims_remain_separate": True},
        "runtime": runtime,
        "render_exit_code": 0,
        "technical_qc": {"approved": True, "reasons": [], **technical},
        "human_review": HUMAN_REVIEW_PENDING,
        "production_ready": False,
        "publish_authorized": False,
        "note": "Huashu output is explanatory visual support; it does not establish or replace any source claim.",
    }
    _write_json(receipt_path, receipt)
    _write_json(sidecar, receipt)

    registry = AssetRegistry()
    registry.register(asset_id=asset_id, kind=AssetKind.GENERATED_VIDEO,
                      path=f"project://{output.relative_to(project).as_posix()}",
                      evidence_use=EvidenceUse.VISUAL_SUPPORT,
                      receipt_ref=f"{output.name}.receipt.json", sha256=digest,
                      notes={"adapter": SKILL_ID, "placement_id": placement_id})
    registry.assert_evidence_boundary()

    # M4.5 uses its existing envelope, quality gate and manifest. Technical
    # success remains pending human review, and one explicit placement is active.
    envelope = MediaAssetEnvelope(
        asset_id=asset_id, modality=MediaModality.VIDEO,
        path=f"project://{output.relative_to(project).as_posix()}",
        sha256=digest, receipt_ref=sidecar.name,
        fingerprint=fingerprint, asset_kind=AssetKind.GENERATED_VIDEO,
        generated=True, evidence_capable=False,
        evidence_use=EvidenceUse.VISUAL_SUPPORT, claim_refs=[],
        technical_status=TECHNICAL_PASS, human_review=HUMAN_REVIEW_PENDING,
        production_ready=False, placement_id=placement_id)
    gate = AssetQualityGate().evaluate(envelope, repo_root=ROOT, project_root=project)
    if gate.blocked:
        raise ValueError("M45_ASSET_GATE_BLOCKED: " + "; ".join(gate.reasons))
    manifest = build_manifest(
        [envelope], [gate],
        notes={"source": "Huashu Art Motion local code render",
               "production_ready": False, "human_review": HUMAN_REVIEW_PENDING})
    manifest_path = project / "work" / "m45" / "huashu-media-manifest.json"
    manifest.write(manifest_path)
    receipt["m45"] = {"manifest": f"project://{manifest_path.relative_to(project).as_posix()}",
                      "fingerprint": manifest.fingerprint(),
                      "gate_state": gate.state}

    if not defer_manifests:
        # M5's source inventory receives the generated file as visual support only.
        rows = _asset_manifest_rows(
            asset_id, f"project://{output.relative_to(project).as_posix()}",
            rel_output, digest)
        _write_source_manifest(project, rows["source"])
        _write_script_manifest(project, asset_id, rows["script"])
    receipt["asset_registry"] = {"type": "GENERATED_VIDEO",
                                 "evidence_use": "VISUAL_SUPPORT",
                                 "evidence_capable": False}
    receipt["copy_review_after_asset_map"] = copy_review.status(project)
    _write_json(receipt_path, receipt)
    _write_json(sidecar, receipt)
    return receipt


def _motion_fingerprint(inputs: Dict[str, str], runtime: Dict[str, Any],
                        placement_id: str) -> str:
    payload = {"inputs": inputs, "runtime": runtime,
               "placement_id": placement_id}
    return hashlib.sha256(json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")).hexdigest()


def _placement_line(script: Dict[str, Any], placement_id: str) -> Optional[Dict[str, Any]]:
    """Resolve a visual placement back to its semantic narration segment."""
    lines = script.get("lines") or []
    direct = next((row for row in lines if row.get("id") == placement_id), None)
    if direct is not None:
        return dict(direct)
    visual = next((row for row in script.get("visual_shots") or []
                   if str(row.get("shot_id") or row.get("placement_id") or "")
                   == placement_id), None)
    if visual is None:
        return None
    segment_id = str(visual.get("segment_id") or "")
    semantic = next((row for row in lines if str(row.get("id") or "") == segment_id), None)
    if semantic is None:
        return None
    return {**semantic, **visual, "id": placement_id, "segment_id": segment_id}


def _placement_script_sha(script: Dict[str, Any], placement_id: str) -> str:
    """Hash only fields that affect this silent motion placement.

    Easel handles captions separately, so caption edits can reuse Huashu clips.
    Narration, claim, source, role, focus, and timing remain part of this key.
    """
    line = _placement_line(script, placement_id)
    if line is None:
        raise ValueError(f"PLACEMENT_MISSING:{placement_id}")
    dependency = {key: value for key, value in line.items() if key != "caption"}
    return hashlib.sha256(json.dumps(
        dependency, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")).hexdigest()


def _editorial_transition(project: Path, line: Dict[str, Any],
                         placement_id: str) -> Optional[Dict[str, Any]]:
    """Resolve literal non-factual copy with independently checked backing."""
    if line.get("claim") is not None:
        return None
    try:
        line_doc = _read_json(project / "script" / "lines.json")
        map_doc = _read_json(project / "script" / "claim-map.json")
    except (OSError, ValueError):
        return None
    beat = next((row for row in line_doc.get("beats", [])
                 if row.get("placement_id") == placement_id), None)
    if not beat or not beat.get("claim_id"):
        return None
    claim = next((row for row in map_doc.get("claims", [])
                  if row.get("claim_id") == beat.get("claim_id")), None)
    if (not claim or claim.get("kind") not in ("editorial_transition", "cta")
            or claim.get("assertion_about") != "none"
            or str(claim.get("text") or "").strip()
            != str(line.get("narration") or "").strip()):
        return None
    if claim.get("kind") == "editorial_transition":
        if claim.get("evidence"):
            return None
        return {"id": str(claim["claim_id"]), "text": str(claim["text"]),
                "artifacts": [], "editorial_only": True}

    # A source-reference CTA is non-factual only if all preceding factual beats
    # resolve to source artifacts present in the project's verified inventory.
    beats = line_doc.get("beats", [])
    beat_index = next(i for i, row in enumerate(beats)
                      if row.get("placement_id") == placement_id)
    prior_claim_ids = {row.get("claim_id") for row in beats[:beat_index]
                       if row.get("claim_id")}
    prior_claims = [row for row in map_doc.get("claims", [])
                    if row.get("claim_id") in prior_claim_ids
                    and row.get("assertion_about") != "none"]
    if not prior_claims or any(not row.get("evidence") for row in prior_claims):
        return None
    refs = {str(ref.get("evidence_id")) for row in prior_claims
            for ref in row.get("evidence", []) if ref.get("evidence_id")}
    try:
        inventory = _read_json(project / "receipts" / "source-artifacts.json")
    except (OSError, ValueError):
        return None
    inventory_hashes = {str(row.get("sha256"))
                        for row in inventory.get("artifacts", [])
                        if row.get("sha256")
                        and row.get("permission") in ("LICENSED", "PUBLISHABLE")}
    evidence_hashes = {str(ref.get("sha256")) for row in prior_claims
                       for ref in row.get("evidence", []) if ref.get("evidence_id")}
    if not refs or not evidence_hashes or not evidence_hashes.issubset(inventory_hashes):
        return None
    return {"id": str(claim["claim_id"]), "text": str(claim["text"]),
            "artifacts": sorted(refs), "editorial_only": False,
            "claim_basis": "source_referential_cta"}


def _cached_render(project: Path, asset_id: str, placement_id: str,
                   spec_arg: str, runtime: Dict[str, Any], *,
                   shared: Optional[Dict[str, str]] = None) -> Optional[Dict[str, Any]]:
    """Return a prior motion receipt only when its exact cache key and bytes match.

    Reuse requires matching script, claims, source refs, spec digest, canvas,
    template, input assets, runtime renderer pin and output hashes plus a
    passing technical QC receipt. It performs no external action.
    """
    spec_path, _spec = _validate_spec(project, spec_arg)
    script = _read_json(project / "script" / "script.json")
    claims = _read_json(project / "script" / "claims.json")
    line = _placement_line(script, placement_id)
    if not line or (line.get("motion_asset_id")
                    and line.get("motion_asset_id") != asset_id):
        return None
    claim = next((row for row in claims.get("claims", [])
                  if row.get("id") == line.get("claim")), None)
    if not claim:
        claim = _editorial_transition(project, line, placement_id)
    if not claim or (not claim.get("artifacts")
                     and not claim.get("editorial_only")):
        return None
    refs_path = project / "sources" / "source-refs.json"
    if not refs_path.is_file():
        return None
    inputs = _shot_cache_inputs(project, placement_id, spec_path, _spec,
                                script_doc=script, line=line, shared=shared)
    receipt_path = project / "receipts" / f"huashu-{asset_id}.json"
    if not receipt_path.is_file():
        return None
    try:
        receipt = _read_json(receipt_path)
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    receipt_inputs = receipt.get("input_sha256") or {}
    if not isinstance(receipt_inputs, dict):
        return None
    current_fingerprint = _motion_fingerprint(inputs, runtime, placement_id)
    dependencies_match = (
        receipt.get("fingerprint") == current_fingerprint
        and receipt_inputs == inputs
    )
    if not dependencies_match:
        # Legacy receipts recorded only script/claims/source_refs/spec. They
        # never bound a canvas, template or input-asset digest, so they may
        # only match a vertical 1080x1920@30 shot whose legacy fields and
        # script snapshot still prove the same visual inputs.
        legacy_shape = set(receipt_inputs) == set(_LEGACY_CACHE_KEYS)
        legacy_fingerprint = (
            legacy_shape
            and inputs.get("canvas") == "1080x1920@30"
            and receipt.get("fingerprint")
            == _motion_fingerprint(receipt_inputs, runtime, placement_id)
        )
        legacy_direct = (
            legacy_fingerprint
            and all(receipt_inputs.get(key) == inputs.get(key)
                    for key in _LEGACY_CACHE_KEYS)
        )
        prior_matches = False
        if legacy_fingerprint and not legacy_direct:
            prior_script_sha = str(receipt_inputs.get("script") or "")
            prior_script = (project / "work" / "script-snapshots"
                            / f"{prior_script_sha}.json")
            try:
                prior_document = _read_json(prior_script)
                prior_matches = (
                    prior_script.is_file()
                    and _sha(prior_script) == prior_script_sha
                    and _placement_script_sha(prior_document, placement_id) == inputs["script"]
                    and all(receipt_inputs.get(key) == inputs.get(key)
                            for key in ("claims", "source_refs", "spec"))
                )
            except (OSError, ValueError, json.JSONDecodeError):
                prior_matches = False
        if not (legacy_direct or prior_matches):
            return None
    output = project / "assets" / "generated" / "huashu" / f"{asset_id}.mp4"
    technical = receipt.get("technical_qc") or {}
    expected_repo_path = relative_label(output)
    if (receipt.get("schema") != "contentops.video-receipt/v1"
            or receipt.get("runtime") != runtime
            or receipt.get("placement_id") != placement_id
            or receipt.get("asset_id") != asset_id
            or receipt.get("output", {}).get("repo_path") != expected_repo_path
            or not output.is_file()
            or receipt.get("output", {}).get("output_sha256") != _sha(output)
            or technical.get("approved") is not True):
        return None
    return {"receipt": receipt, "spec_path": spec_path, "spec": _spec,
            "output": output, "line": line, "claim": claim,
            "technical": technical}


def _render(project: Path, account: str, spec_arg: str, placement_id: str,
            asset_id: str, runtime: Dict[str, Any], *,
            shared: Optional[Dict[str, str]] = None,
            defer_manifests: bool = False) -> Dict[str, Any]:
    if not ASSET_ID_RE.fullmatch(asset_id):
        raise ValueError("ASSET_ID_INVALID: use a short filename-safe asset id")
    spec_path, spec = _validate_spec(project, spec_arg)
    script_doc = _read_json(project / "script" / "script.json")
    claim_doc = _read_json(project / "script" / "claims.json")
    line = _placement_line(script_doc, placement_id)
    if line is None:
        raise ValueError(f"PLACEMENT_MISSING:{placement_id}")
    if line.get("motion_asset_id") and line.get("motion_asset_id") != asset_id:
        raise ValueError("ASSET_ID_MISMATCH: script line declares another motion asset_id")
    claims = claim_doc.get("claims") or []
    claim = next((row for row in claims if row.get("id") == line.get("claim")), None)
    if not claim:
        claim = _editorial_transition(project, line, placement_id)
    if not claim:
        raise ValueError("CLAIM_MISSING: placement has no matching factual or editorial record")
    if not claim.get("artifacts") and not claim.get("editorial_only"):
        raise ValueError("SOURCE_LINEAGE_MISSING: claim has no source artifact references")
    project_assets = _read_json(project / "sources" / "assets.json")
    target = next((row for row in project_assets.get("assets", [])
                   if row.get("id") == asset_id), None)
    if target and str(target.get("type") or "").upper() not in ("GENERATED_VIDEO",):
        raise ValueError("ASSET_TYPE_MISMATCH: asset id is registered as a non-video asset")

    output = project / "assets" / "generated" / "huashu" / f"{asset_id}.mp4"
    output.parent.mkdir(parents=True, exist_ok=True)
    proc = hidden_run([python_executable(), str(ROOT / "scripts" / "huashu_render.py"),
                       "--spec", str(spec_path), "--out", str(output)],
                      timeout=3600, cwd=str(ROOT), env=dict(os.environ, PYTHONUTF8="1",
                                                            PYTHONIOENCODING="utf-8"))
    if proc.returncode != 0 or not output.is_file():
        raise ValueError(f"RENDER_FAILED: exit={proc.returncode}; "
                         f"stdout={(proc.stdout or '')[-600:]}; stderr={(proc.stderr or '')[-600:]}")
    technical = _technical_check(
        output, target_size=(int(spec["width"]), int(spec["height"])))
    return _register(project, account, asset_id, placement_id, line, claim,
                     spec_path, spec, output, runtime, technical,
                     shared=shared, defer_manifests=defer_manifests)


def _shared_digests_from_args(args: argparse.Namespace) -> Dict[str, str]:
    shared: Dict[str, str] = {}
    for key, option, value in (
            ("claims", "--claims-sha256", args.claims_sha256),
            ("source_refs", "--source-refs-sha256", args.source_refs_sha256),
            ("script", "--script-sha256", args.script_sha256)):
        if value in (None, ""):
            continue
        text = str(value).strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", text):
            raise ValueError(f"SHARED_DIGEST_INVALID: {option} must be a 64-character sha256")
        shared[key] = text
    return shared


def main(argv: Optional[Sequence[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("project", help="project directory under projects/<slug>")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--render", action="store_true")
    parser.add_argument("--spec", help="project-relative JSON clip spec")
    parser.add_argument("--placement-id", help="M5 script line id for this animation")
    parser.add_argument("--asset-id", help="asset id already used by the M5 script line")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--force-render", action="store_true",
                        help="skip the verified shot cache and re-render this placement only")
    parser.add_argument("--claims-sha256", default="",
                        help="stage-computed digest of script/claims.json")
    parser.add_argument("--source-refs-sha256", default="",
                        help="stage-computed digest of sources/source-refs.json")
    parser.add_argument("--script-sha256", default="",
                        help="stage-computed digest of script/script.json")
    parser.add_argument("--defer-manifests", action="store_true",
                        help="return asset manifest rows for the batch writer instead of writing per shot")
    parser.add_argument("--mode", choices=("AUTO", "REVIEW", "STRICT"), default="AUTO",
                        help="render a local draft; all modes keep publication and content review separate")
    args = parser.parse_args(argv)

    project = _project_path(args.project)
    receipt_path = project / "receipts" / "huashu-motion-preflight.json"
    try:
        status = _preflight(project, mode=args.mode)
    except (OSError, ValueError) as exc:
        status = {"state": "BLOCKED", "problems": [str(exc)], "account_id": None,
                  "runtime": None}
    if args.preflight or status["state"] != "READY":
        payload = {"schema": SCHEMA, "project": project.relative_to(ROOT).as_posix(),
                   "created_at": _now(), **status, "production_ready": False,
                   "publish_authorized": False}
        _write_json(receipt_path, payload)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if status["state"] == "READY" else 1

    if not (args.spec and args.placement_id and args.asset_id):
        parser.error("--render requires --spec, --placement-id and --asset-id")
    account = status["account_id"]
    try:
        shared = _shared_digests_from_args(args)
        cached = (None if args.force_render else
                  _cached_render(project, args.asset_id, args.placement_id,
                                 args.spec, status["runtime"], shared=shared))
        if cached:
            rendered = _register(
                project, account, args.asset_id, args.placement_id,
                cached["line"], cached["claim"], cached["spec_path"],
                cached["spec"], cached["output"], status["runtime"],
                cached["technical"], shared=shared,
                defer_manifests=args.defer_manifests)
            rendered["reused_render"] = True
            _write_json(project / "receipts" / f"huashu-{args.asset_id}.json",
                        rendered)
            _write_json(cached["output"].with_suffix(
                cached["output"].suffix + ".receipt.json"), rendered)
            execution_state = "REUSED"
        else:
            rendered = _render(project, account, args.spec, args.placement_id,
                               args.asset_id, status["runtime"], shared=shared,
                               defer_manifests=args.defer_manifests)
            execution_state = "EXECUTED"
        manifest_payload = (_manifest_entries(rendered)
                            if args.defer_manifests else None)
    except (OSError, ValueError, KeyError) as exc:
        error = str(exc)
        if args.force_render and error.startswith("PLACEMENT_MISSING:"):
            error = "FORCE_RENDER_UNKNOWN_PLACEMENT:" + error.partition(":")[2]
        payload = {
            "schema": SCHEMA, "project": project.relative_to(ROOT).as_posix(),
            "decision": {"state": "NOT_REQUIRED_LOCAL_ONLY",
                         "execution_authorized": False},
            "execution": {"state": "FAILED", "operation": "render",
                          "external_effect": False, "error": error},
            "production_ready": False, "publish_authorized": False,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 1
    execution_payload = {"state": execution_state, "operation": "render",
                         "external_effect": False,
                         "reused": execution_state == "REUSED",
                         "adapter_receipt": rendered}
    if manifest_payload is not None:
        execution_payload["asset_manifests"] = manifest_payload
    payload = {
        "schema": SCHEMA,
        "project": project.relative_to(ROOT).as_posix(),
        "account_id": account,
        "decision": {"state": "NOT_REQUIRED_LOCAL_ONLY",
                     "reason": "no network, paid or publication effect",
                     "execution_authorized": False},
        "execution": execution_payload,
        "receipt": f"project://receipts/huashu-{args.asset_id}.json",
        "production_ready": False,
        "publish_authorized": False,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
