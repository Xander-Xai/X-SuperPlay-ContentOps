"""Import an explicit local HyperFrames short visual, never execute HTML here.

This is one M5 shot adapter, not a second production workflow. A locally supplied
export is only *declared* HyperFrames output; the verified facts are its actual
file, registered sources, native geometry, time span and visual-support role.
The pinned media-use runtime permission does not authorize rendering HTML.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import re
import os
import tempfile
from pathlib import Path
from typing import Any, Callable

import yaml
from contentops.evidence.claim_ledger import ClaimLedger
from contentops.evidence.source_artifact import build_artifacts
from contentops.media.generated_clip import register_generated_clip
from contentops.media.motion_sample import check_motion_sample
from contentops.media.rights_gate import validate_declared_asset
from contentops.paths import trusted_project_root
from contentops.easel.path_safety import is_linklike
from contentops.workflow.m5_source_stages import declared_source_refs
from contentops.workflow.m5_transaction import (
    VideoTransactionError, _sha, _safe, _dir, _atomic_json, motion_import,
)

SCHEMA = "contentops.hyperframes-import/v1"
RECEIPT = "contentops.hyperframes-import-receipt/v1"
#: Import-contract runtime pin (Round 6 alignment, Issue #550). 0.10.75 is the
#: runtime the shot-spec path (scripts/engine_render.py --engine hyperframes)
#: has rendered with since Round 1. 0.8.222 stays accepted only because the
#: approved media-use baseline (2026-10-31) still names it; a spec that
#: declares it is checked against that same baseline approval.
VERSION = "0.10.75"
SUPPORTED_VERSIONS = ("0.10.75", "0.8.222")
IDENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")
DIGEST = re.compile(r"^[0-9a-f]{64}$")
ACCOUNTS = {"x-superplay-1024", "x-superplay-future-intelligence"}
TARGETS = {"1080x1920": (1080, 1920), "1920x1080": (1920, 1080)}


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise ValueError("HYPERFRAMES_" + code)


def _object(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    _require(isinstance(data, dict), "JSON_OBJECT_REQUIRED")
    return data


def _file(project: Path, name: Any) -> Path:
    _require(isinstance(name, str) and name and ":" not in name
             and "\\" not in name and not name.startswith("/"), "PATH_REQUIRED")
    path = _safe(project, name)
    _require(path.is_file(), "INPUT_MISSING")
    return path


def _hash_match(project: Path, item: Any) -> Path:
    _require(isinstance(item, dict), "INPUT_DECLARATION_REQUIRED")
    path = _file(project, item.get("path"))
    digest = item.get("sha256")
    _require(isinstance(digest, str) and DIGEST.fullmatch(digest)
             and _sha(path) == digest, "INPUT_HASH_MISMATCH")
    return path


def _canonical_sha(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def approved_import_versions(baseline: dict) -> set[str]:
    """Runtime versions the committed baseline approves for the import contract.

    Two approval records exist in ``runtime/media-use-runtime-baseline.json``:
    the original offline media-use approval (top-level ``version``/``approval``,
    0.8.222) and the import-runtime approval (``import_runtime``, 0.10.75). A
    version is importable only when one of them names it with
    ``approval.status == "approved"``; anything else is refused with
    ``HYPERFRAMES_PIN_CHANGED``.
    """
    approved: set[str] = set()
    if baseline.get("package") != "hyperframes":
        return approved
    legacy = baseline.get("version")
    legacy_approval = baseline.get("approval")
    if (isinstance(legacy, str) and legacy in SUPPORTED_VERSIONS
            and isinstance(legacy_approval, dict)
            and legacy_approval.get("status") == "approved"):
        approved.add(legacy)
    runtime = baseline.get("import_runtime")
    if isinstance(runtime, dict) and runtime.get("package", "hyperframes") == "hyperframes":
        version = runtime.get("version")
        approval = runtime.get("approval")
        if (isinstance(version, str) and version in SUPPORTED_VERSIONS
                and isinstance(approval, dict) and approval.get("status") == "approved"):
            approved.add(version)
    return approved


def _context(project: Path, repo_root: Path, raw: dict, placement_id: str,
             asset_id: str, account_id: str, *, bind: bool = True) -> dict:
    config_file = _file(project, "project.yaml")
    config = yaml.safe_load(config_file.read_text(encoding="utf-8"))
    _require(isinstance(config, dict), "PROJECT_CONFIG_REQUIRED")
    target = str((config.get("target") or {}).get("resolution") or "1080x1920")
    _require(target in TARGETS and raw.get("target") == target, "NATIVE_TARGET_MISMATCH")
    _require(config.get("id", project.name) == project.name
             and raw.get("project_id") == project.name
             and config.get("account_slug") == account_id == raw.get("account_slug")
             and account_id in ACCOUNTS, "PROJECT_ACCOUNT_MISMATCH")
    _require(IDENT.fullmatch(placement_id) and IDENT.fullmatch(asset_id)
             and raw.get("placement_id") == placement_id
             and raw.get("asset_id") == asset_id, "PLACEMENT_MISMATCH")
    dna = _file(repo_root, f"config/accounts/{account_id}.json")
    script_path = _file(project, "script/script.json")
    claims_path = _file(project, "script/claims.json")
    script = _object(script_path)
    lines = script.get("lines") or []
    visuals = script.get("visual_shots")
    _require(isinstance(visuals, list), "EXPLICIT_VISUAL_PLACEMENT_REQUIRED")
    if visuals is not None:
        placements = [row for row in visuals
                      if (row.get("shot_id") or row.get("placement_id")) == placement_id]
        _require(len(placements) == 1 and str(placements[0].get("visual_role") or "").lower() not in {"proof", ""}, "PLACEMENT_MISMATCH")
        matches = [line for line in lines if line.get("id") == placements[0].get("segment_id")]
    _require(len(matches) == 1, "PLACEMENT_MISMATCH")
    line = matches[0]
    original = (placements[0].get("asset_id") or line.get("asset_id")) if visuals is not None else line.get("asset_id")
    _require(original and original != asset_id, "SOURCE_ASSET_REQUIRED")
    _require(raw.get("source_asset_id") == original, "SOURCE_ASSET_MISMATCH")
    ledger = ClaimLedger.load(claims_path)
    claim = ledger.by_id().get(str(line.get("claim") or ""))
    _require(claim is not None, "CLAIM_REQUIRED")
    refs = declared_source_refs(project, config, blocked_error=ValueError)
    # Verify only the actual existing project-local evidence; never fetch URLs.
    refs_by_id = {str(row.get("id")): row for row in refs}
    used = {ref for row in ledger.claims for ref in row.artifacts}
    _require(used <= refs_by_id.keys(), "CLAIM_SOURCE_MISSING")
    for key in used:
        declared = refs_by_id[key].get("path")
        _require(isinstance(declared, str) and declared and ":" not in declared
                 and "\\" not in declared and not declared.startswith("/"), "SOURCE_PATH")
        resolved = _safe(repo_root, declared)
        _require(resolved.is_file(), "SOURCE_PATH")
    artifacts = build_artifacts([refs_by_id[key] for key in sorted(used)], repo_root=repo_root)
    _require(not ledger.verify(artifacts, repo_root), "CLAIM_VERIFICATION_FAILED")
    evidence = {key: artifacts[key].sha256 for key in sorted(claim.artifacts)}
    _require(raw.get("claim_id") == claim.id and raw.get("source_sha256") == evidence,
             "CLAIM_SOURCE_CHANGED")
    registry = _object(_file(project, "sources/assets.json"))
    original_rows = [row for row in registry.get("assets", []) if row.get("id") == original]
    _require(len(original_rows) == 1, "SOURCE_ASSET_REQUIRED")
    orig = original_rows[0]
    _require(orig.get("permission") in {"OWNED", "CREATED_BY_OWNER", "LICENSED"}, "SOURCE_ASSET_RIGHTS")
    validate_declared_asset(orig, project)
    orig_path = _file(repo_root, orig.get("repo_path"))
    _require(orig.get("sha256") == _sha(orig_path), "SOURCE_ASSET_CHANGED")
    context = {
        "project_id": project.name, "account_slug": account_id, "target": target,
        "placement_id": placement_id, "asset_id": asset_id, "source_asset_id": original,
        "source_asset_sha256": orig["sha256"], "claim_id": claim.id,
        "source_sha256": evidence, "script_sha256": _sha(script_path),
        "claims_sha256": _sha(claims_path), "dna_sha256": _sha(dna),
    }
    if bind:
        _require(raw.get("context_sha256") == _canonical_sha(context), "CONTEXT_CHANGED")
    # Refuse a reused ID that was never registered as this adapter's visual support.
    for row in registry.get("assets", []):
        if row.get("id") == asset_id:
            _require(row.get("type") == "GENERATED_VIDEO" and row.get("evidence_capable") is False
                     and row.get("origin") == "hyperframes local code render", "ASSET_ID_COLLISION")
    return context


def _probe(path: Path, run: Callable[..., Any]) -> dict:
    result = run([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe", "-f", "mov",
        "-show_frames", "-show_streams", "-show_format", "-of", "json", str(path),
    ], timeout=90)
    _require(result.returncode == 0, "FFPROBE_FAILED")
    data = json.loads(result.stdout or "{}")
    streams = data.get("streams") or []
    _require(len(streams) == 1 and streams[0].get("codec_type") == "video", "VIDEO_ONLY_REQUIRED")
    video = streams[0]
    _require(not (video.get("disposition") or {}).get("attached_pic"), "COVER_NOT_VIDEO")
    _require(video.get("sample_aspect_ratio") == "1:1"
             and not (video.get("tags") or {}).get("rotate")
             and not any(row.get("rotation") for row in video.get("side_data_list") or []),
             "NATIVE_DISPLAY_GEOMETRY_REQUIRED")
    return {**video, "duration_s": (data.get("format") or {}).get("duration"),
            "has_audio": False, "frame_timestamps": [
                row.get("best_effort_timestamp_time") for row in data.get("frames", [])
                if row.get("media_type") == "video"]}


def validate(project: Path, repo_root: Path, spec: str, *, placement_id: str,
             asset_id: str, account_id: str, run: Callable[..., Any] | None,
             previous: dict | None = None) -> dict:
    project = project.resolve()
    _require(trusted_project_root(project, repo_root) is not None, "PROJECT_OUTSIDE_WORKSPACE")
    spec_path = _file(project, spec)
    _require(spec_path.relative_to(project).parts[0] == "motion", "SPEC_PATH")
    spec_sha = _sha(spec_path)
    raw = _object(spec_path)
    runtime_version = raw.get("runtime_version")
    _require(raw.get("schema") == SCHEMA and raw.get("backend") == "hyperframes"
             and runtime_version in SUPPORTED_VERSIONS, "SCHEMA_OR_VERSION")
    baseline = _object(_file(repo_root, "runtime/media-use-runtime-baseline.json"))
    _require(runtime_version in approved_import_versions(baseline), "PIN_CHANGED")
    _require(raw.get("purpose") == "visual_support" and raw.get("rights") == "SELF_AUTHORED_COMPOSITION",
             "RIGHTS_OR_VISUAL_ROLE_REQUIRED")
    inputs = raw.get("composition_files")
    _require(isinstance(inputs, list) and len(inputs) > 0, "COMPOSITION_FILES_REQUIRED")
    names = set()
    composition_root = _safe(project, "motion/composition", directory=True)
    _require(composition_root.is_dir(), "COMPOSITION_PATH")
    for item in inputs:
        path = _hash_match(project, item)
        _require(path.relative_to(project).as_posix() not in names, "DUPLICATE_COMPOSITION_INPUT")
        _require(path.relative_to(project).parts[:2] == ("motion", "composition"), "COMPOSITION_PATH")
        _require(path.suffix.lower() in {".html", ".js", ".mjs", ".css", ".json", ".txt", ".md",
                                          ".woff", ".woff2", ".ttf", ".otf", ".svg"}
                 or path.name == "LICENSE", "UNSUPPORTED_COMPOSITION_INPUT")
        names.add(path.relative_to(project).as_posix())
        if item.get("origin") == "SELF_AUTHORED":
            _require(item.get("license") == "SELF_AUTHORED", "COMPOSITION_RIGHTS_REQUIRED")
        else:
            from urllib.parse import urlsplit
            url = urlsplit(str(item.get("source_url") or ""))
            _require(item.get("origin") == "LICENSED_DEPENDENCY"
                     and item.get("license") in {"MIT", "Apache-2.0", "OFL-1.1",
                                                "Bitstream-Vera", "GSAP-standard", "DEPENDENCY_METADATA"}
                     and url.scheme == "https" and url.hostname and not url.username and not url.password,
                     "COMPOSITION_RIGHTS_REQUIRED")
    actual = set()
    for item in composition_root.rglob("*"):
        _require(not is_linklike(item), "COMPOSITION_PATH")
        if item.is_file():
            actual.add(item.relative_to(project).as_posix())
    _require(names == actual, "COMPOSITION_INVENTORY_CHANGED")
    _require({"motion/composition/index.html", "motion/composition/hyperframes.json",
              "motion/composition/package-lock.json"} <= names,
             "COMPOSITION_PROVENANCE_REQUIRED")
    context = _context(project, repo_root, raw, placement_id, asset_id, account_id)
    output = _hash_match(project, raw.get("export"))
    _require(output.relative_to(project).parts[:2] == ("motion", "exports"), "EXPORT_PATH")
    _require(output.suffix.lower() == ".mp4"
             and output.relative_to(project).as_posix() not in names, "MP4_REQUIRED")
    if run is not None:
        gate_kwargs: dict[str, Any] = {
            "probe": _probe(output, run),
            "expected_sha256": raw["export"]["sha256"],
        }
        # main's shared motion gate is fixed to 1080x1920 until the branch that
        # adds ``target_size`` lands; pass it only when the installed gate
        # accepts it, so landscape targets fail closed instead of raising.
        if "target_size" in inspect.signature(check_motion_sample).parameters:
            gate_kwargs["target_size"] = TARGETS[context["target"]]
        checked = check_motion_sample(output, **gate_kwargs)
    else:
        # Only revalidate a previously checked receipt's exact files. The
        # original full-decode gate cannot be replaced by this hash-only check.
        checked = ((previous or {}).get("technical_qc") or {}).get("motion_sample") or {}
        _require(checked.get("sha256") == raw["export"]["sha256"]
                 and (checked.get("width"), checked.get("height")) == TARGETS[context["target"]]
                 and checked.get("audio") is False and checked.get("fps") == 30,
                 "TECHNICAL_RECEIPT_MISMATCH")
    _require(checked.get("state") == "TECHNICALLY_CHECKED", "TECHNICAL_GATE")
    _require(isinstance(raw.get("duration_s"), (int, float))
             and not isinstance(raw.get("duration_s"), bool)
             and abs(checked["duration_s"] - raw["duration_s"]) <= 0.034, "DURATION_MISMATCH")
    if run is not None:
        decoded = run(["ffmpeg", "-v", "error", "-xerror", "-protocol_whitelist", "file,pipe",
                       "-f", "mov", "-i", str(output), "-map", "0:v:0", "-an", "-f", "null", "-"],
                      timeout=120)
        _require(decoded.returncode == 0, "DECODE_FAILED")
    # The media evidence is *import* evidence, not an attestation from the runtime.
    _require(_sha(spec_path) == spec_sha and _sha(output) == raw["export"]["sha256"],
             "INPUT_CHANGED_DURING_CHECK")
    for item in inputs:
        _hash_match(project, item)
    _require(_context(project, repo_root, raw, placement_id, asset_id, account_id) == context,
             "CONTEXT_CHANGED")
    fingerprint = _canonical_sha({"spec": spec_sha, "context": context,
                                  "mp4_sha256": checked["sha256"]})
    return {"schema": "contentops.video-receipt/v1", "import_schema": RECEIPT,
            "backend": "hyperframes", "runtime_version": runtime_version,
            "operation": "IMPORT_EXISTING", "runtime_render_verified": False,
            "spec": spec_path.relative_to(project).as_posix(), "spec_sha256": spec_sha,
            "output": output.relative_to(project).as_posix(), "sha256": checked["sha256"],
            "output_sha256": checked["sha256"],
            "context": context, "fingerprint": fingerprint, "duration_s": checked["duration_s"],
            "technical_qc": {"approved": True, "reasons": [], "motion_sample":
                             {k: v for k, v in checked.items() if k != "path"}},
            "generated": True, "evidence_capable": False, "production_ready": False,
            "publish_authorized": False, "human_review": "PENDING_FOUNDER_REVIEW"}


def receipt_name(placement_id: str) -> str:
    _require(IDENT.fullmatch(placement_id), "PLACEMENT_MISMATCH")
    return f"receipts/hyperframes-{placement_id}.json"


def import_clip(project: Path, repo_root: Path, spec: str, *, placement_id: str,
                asset_id: str, account_id: str, run: Callable[..., Any]) -> dict:
    project = project.resolve(strict=True)
    from contentops.media.checkout_guard import ensure_writable_checkout
    ensure_writable_checkout(project, repo_root=repo_root)
    with motion_import(project):
        receipt = validate(project, repo_root, spec, placement_id=placement_id,
                           asset_id=asset_id, account_id=account_id, run=run)
        # 1024 requires real recording intake even with an entirely separate visual.
        if account_id == "x-superplay-1024":
            from animation_render import _has_other_recording
            _require(_has_other_recording(project, asset_id), "MISSING_REAL_RECORDING")
        name = receipt_name(placement_id)
        _dir(project, Path("receipts"))
        path = _safe(project, name)
        output = _file(project, receipt["output"])
        sidecar = _safe(project, output.relative_to(project).as_posix() + ".receipt.json")
        # The sibling receipt is the existing AssetQualityGate input. The
        # project receipt is an exact mirror referenced by motion-stage.
        touched = [sidecar, path, _safe(project, "work/m45/hyperframes-media-manifest.json"),
                   _safe(project, "sources/assets.json"), _safe(project, "script/assets.json")]
        before = {item: item.read_bytes() if item.is_file() else None for item in touched}
        try:
            _atomic_json(sidecar, receipt)
            registered = register_generated_clip(
                project=project, repo_root=repo_root, asset_id=asset_id,
                placement_id=placement_id, output=output,
                sha256=receipt["sha256"], fingerprint=receipt["fingerprint"],
                backend="hyperframes", receipt_name=sidecar.name)
            _atomic_json(path, receipt)
        except BaseException:
            # Roll back only this import's writes. Never delete a supplied MP4,
            # prior final or a named human review.
            for item, previous in before.items():
                if previous is None:
                    item.unlink(missing_ok=True)
                else:
                    with tempfile.NamedTemporaryFile(dir=item.parent, delete=False) as handle:
                        handle.write(previous)
                        temp = Path(handle.name)
                    os.replace(temp, item)
            raise
        return {"execution": {"state": "EXECUTED", "operation": "IMPORT_EXISTING",
                              "adapter_receipt": name, "reused": False},
                "receipt": name, "registered": registered}


def verify_registered(project: Path, repo_root: Path, row: dict, *,
                      account_id: str, run: Callable[..., Any] | None) -> dict:
    name = receipt_name(str(row.get("placement_id") or ""))
    existing = _object(_file(project, name))
    _require(row.get("execution_receipt") == name and row.get("spec") == existing.get("spec"), "RECEIPT_IDENTITY")
    current = validate(project, repo_root, str(existing.get("spec") or ""),
                       placement_id=str(row.get("placement_id") or ""),
                       asset_id=str(row.get("asset_id") or ""),
                       account_id=account_id, run=run, previous=existing)
    sidecar = _object(_file(project, current["output"] + ".receipt.json"))
    _require(existing == current == sidecar, "RECEIPT_STALE")
    return current

def planned_rows(project: Path, config: dict) -> list[dict]:
    motion = config.get("motion") or {}
    default = motion.get("backend")
    plan = motion.get("shot_plan")
    if not plan:
        _require(default != "hyperframes", "EXPLICIT_SHOT_PLAN_REQUIRED")
        return []
    rows = _object(_file(project, plan)).get("shots")
    _require(isinstance(rows, list) and rows and all(isinstance(row, dict) for row in rows), "EXPLICIT_SHOT_PLAN_REQUIRED")
    from contentops.media.animation_backend import normalize_backend
    selected = [row for row in rows if normalize_backend(row.get("motion_backend") or row.get("backend")
                                                          or default) == "hyperframes"]
    _require(all(isinstance(row.get("placement_id") or row.get("id"), str) for row in selected), "PLACEMENT_MISMATCH")
    _require(len({row.get("placement_id") or row.get("id") for row in selected}) == len(selected),
             "DUPLICATE_PLACEMENT")
    return selected

def delivery_authority(project: Path, root: Path, config: dict) -> dict | None:
    """Read current explicit imported inputs for production/review/pack identity."""
    rows = planned_rows(project, config)
    if not rows:
        return None
    stage_path = _file(project, "receipts/motion-stage.json")
    stage = _object(stage_path)
    script = _object(_file(project, "script/script.json"))
    _require(stage.get("state") == "OK" and stage.get("script_sha256") == _canonical_sha(script),
             "MOTION_STAGE_STALE")
    registered = {str(row.get("placement_id")): row for row in stage.get("shots", [])
                  if row.get("backend") == "hyperframes"}
    _require(len(registered) == len(rows), "MOTION_STAGE_STALE")
    storyboard = _object(_file(project, "script/storyboard.json"))
    shots = {str(row.get("shot_id")): row for row in storyboard.get("shots", [])}
    authority = {}
    for raw in rows:
        placement = str(raw.get("placement_id") or raw.get("id"))
        row = registered.get(placement) or {}
        _require(row.get("asset_id") == (raw.get("asset_id") or placement)
                 and row.get("spec") == raw.get("spec"), "MOTION_STAGE_STALE")
        clip = verify_registered(project, root, row, account_id=config["account_slug"], run=None)
        shot = shots.get(placement) or {}
        _require(shot.get("asset_id") == clip["context"]["asset_id"]
                 and (root / str(shot.get("video") or "")).resolve() == (project / clip["output"]).resolve()
                 and storyboard.get("size") == clip["context"]["target"]
                 and abs(float(shot.get("duration_s") or 0) - clip["duration_s"]) <= 0.05,
                 "STORYBOARD_STALE")
        authority[placement] = {"fingerprint": clip["fingerprint"], "sha256": clip["sha256"],
                                "receipt_sha256": _sha(_file(project, receipt_name(placement)))}
    return {"stage_sha256": _sha(stage_path), "placements": authority}
