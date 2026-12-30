"""Register one generated clip the way M5 already accepts visual support.

This is the shared inventory step. It does not render, does not approve, and
does not treat the file as a screen recording.
"""

from __future__ import annotations

import json
import shutil
from contextlib import contextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
from typing import Any, Dict, List, Optional

from contentops.media.image_contract import AssetKind, AssetRegistry, EvidenceUse
from contentops.media.media_envelope import (
    HUMAN_REVIEW_PENDING,
    TECHNICAL_PASS,
    MediaAssetEnvelope,
    MediaModality,
)
from contentops.media.quality_gate import (
    AssetQualityGate,
    GateDecision,
    MediaManifest,
    build_manifest,
)
from contentops.paths import relative_label


def _read(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _load_manifest(path: Path) -> Optional[MediaManifest]:
    """Load the shared per-backend manifest so a registration merges into it.

    ``work/m45/<backend>-media-manifest.json`` is the one M5 asset list for the
    backend, so a clip that registers itself must keep every other clip's rows.
    A file that does not parse as the manifest schema — or whose own assets
    lost their gate states — is refused loudly instead of silently restarted:
    overwriting it would delete the other clips' registrations, which is the
    multi-shot loss this merge exists to prevent. The ValueError lands in the
    render script's repair boundary and is reported BLOCKED, never as success.
    """
    if not path.is_file():
        return None
    try:
        return MediaManifest.load(path)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError(f"MEDIA_MANIFEST_UNREADABLE: {path.name} ({exc})") from exc


@contextmanager
def restore_clip_files_on_error(project: Path, paths: list[Path]):
    """Bounded rollback for a local single writer; not a crash transaction."""
    base = project.resolve()
    with TemporaryDirectory(prefix="shot-restore-", dir=base) as scratch:
        snapshots = []
        for index, path in enumerate(paths):
            if not path.resolve().is_relative_to(base):
                raise ValueError("clip restore path is outside the project")
            backup = None
            if path.is_file():
                backup = Path(scratch) / str(index)
                shutil.copy2(path, backup)
            snapshots.append((path, backup))
        try:
            yield
        except Exception:
            for path, backup in snapshots:
                if backup is not None:
                    backup.replace(path)
                else:
                    path.unlink(missing_ok=True)
            raise


def merge_clip_manifest(manifest_path: Path, envelope: MediaAssetEnvelope,
                        gate: GateDecision, *, source: str) -> MediaManifest:
    # The shared manifest is a multi-shot inventory, not a per-run scratch file:
    # merge this clip into whatever valid registrations it already carries.
    # Replacing only the current asset_id keeps the other clips' envelopes,
    # gate states and timeline slots intact, so a cache-hit repair can never
    # erase a sibling clip and re-trigger repairs in a ping-pong.
    existing = _load_manifest(manifest_path)
    envelopes: List[MediaAssetEnvelope] = []
    decisions: List[GateDecision] = []
    asset_id = envelope.asset_id
    replaced = False
    for old in (existing.assets if existing else []):
        if old.asset_id == asset_id:
            # Same clip registered again: replace in place. Keeping its
            # declaration position leaves the timeline policy's stable choice
            # (earliest declared wins) untouched across re-renders.
            envelopes.append(envelope)
            decisions.append(gate)
            replaced = True
            continue
        if old.path == envelope.path:
            raise ValueError(
                f"MEDIA_MANIFEST_PATH_COLLISION: {asset_id} and {old.asset_id} "
                f"both claim {envelope.path}"
            )
        state = (existing.gate_states if existing else {}).get(old.asset_id)
        if not state:
            raise ValueError(
                f"MEDIA_MANIFEST_GATE_MISSING: {old.asset_id} has no recorded "
                "gate state; refusing to carry it into the merged manifest"
            )
        envelopes.append(old)
        decisions.append(GateDecision(
            asset_id=old.asset_id,
            modality=str(old.modality),
            state=state,
            reasons=[f"carried over from the previous registration of {old.asset_id}"],
        ))
    if not replaced:
        envelopes.append(envelope)
        decisions.append(gate)
    manifest = build_manifest(
        envelopes, decisions,
        scheduling=dict(existing.scheduling) if existing else None,
        narration=dict(existing.narration) if existing else None,
        notes={"source": source, "production_ready": False,
               "human_review": HUMAN_REVIEW_PENDING},
    )
    manifest.write(manifest_path)
    return manifest


def _drop_asset_from_other_manifests(project: Path, asset_id: str, *, keep: Path) -> None:
    """Remove a replaced asset id from the previous engine's manifest.

    One asset id names one current clip. When the same placement is
    re-rendered by another engine, leaving the old backend's row behind would
    make two manifests claim the same id.
    """
    manifest_dir = project / "work" / "m45"
    if not manifest_dir.is_dir():
        return
    for path in sorted(manifest_dir.glob("*-media-manifest.json")):
        if path.resolve() == keep.resolve():
            continue
        payload = _read(path)
        rows = payload.get("assets")
        if not isinstance(rows, list) or not any(
                isinstance(row, dict) and row.get("asset_id") == asset_id for row in rows):
            continue
        payload["assets"] = [row for row in rows
                             if not (isinstance(row, dict) and row.get("asset_id") == asset_id)]
        states = payload.get("gate_states")
        if isinstance(states, dict):
            states.pop(asset_id, None)
        _write(path, payload)


def register_generated_clip(
    *,
    project: Path,
    repo_root: Path,
    asset_id: str,
    placement_id: str,
    output: Path,
    sha256: str,
    fingerprint: str,
    backend: str,
    receipt_name: str,
) -> Dict[str, Any]:
    """Write the inventory rows a later stage_assets / storyboard can verify."""
    logical = f"project://{output.resolve().relative_to(project.resolve()).as_posix()}"
    repo_path = relative_label(output, repo_root)
    registry = AssetRegistry()
    registry.register(
        asset_id=asset_id,
        kind=AssetKind.GENERATED_VIDEO,
        path=logical,
        evidence_use=EvidenceUse.VISUAL_SUPPORT,
        receipt_ref=receipt_name,
        sha256=sha256,
        notes={"adapter": backend, "placement_id": placement_id},
    )
    registry.assert_evidence_boundary()
    envelope = MediaAssetEnvelope(
        asset_id=asset_id,
        modality=MediaModality.VIDEO,
        path=logical,
        sha256=sha256,
        receipt_ref=receipt_name,
        fingerprint=fingerprint,
        asset_kind=AssetKind.GENERATED_VIDEO,
        generated=True,
        evidence_capable=False,
        evidence_use=EvidenceUse.VISUAL_SUPPORT,
        claim_refs=[],
        technical_status=TECHNICAL_PASS,
        human_review=HUMAN_REVIEW_PENDING,
        production_ready=False,
        placement_id=placement_id,
    )
    gate = AssetQualityGate().evaluate(envelope, repo_root=repo_root, project_root=project)
    if gate.blocked:
        raise ValueError("ASSET_GATE_BLOCKED: " + "; ".join(gate.reasons))
    manifest_path = project / "work" / "m45" / f"{backend}-media-manifest.json"
    merge_clip_manifest(manifest_path, envelope, gate, source=f"{backend} local clip render")

    sources_path = project / "sources" / "assets.json"
    sources = _read(sources_path)
    assets = list(sources.get("assets") or [])
    entry = {
        "id": asset_id,
        "type": "GENERATED_VIDEO",
        "repo_path": repo_path,
        "sha256": sha256,
        "permission": "CREATED_BY_OWNER",
        "usage_scope": "VISUAL_SUPPORT only",
        "origin": f"{backend} local code render",
        "generated": True,
        "evidence_capable": False,
        "notes": "Generated visual; not source evidence.",
    }
    replaced = False
    previous_repo_path = None
    for index, old in enumerate(assets):
        if old.get("id") == asset_id:
            old_path = old.get("repo_path")
            if old_path != repo_path:
                # Same asset id rendered by another engine is the same
                # generated placement, not a collision: both clips are local
                # code renders under assets/generated/. Real source evidence
                # (not generated) keeps the collision refusal.
                generated_old = bool(old.get("generated")) or str(old.get("type") or "").upper() == "GENERATED_VIDEO"
                old_norm = str(old_path or "").replace("\\", "/")
                new_norm = str(repo_path or "").replace("\\", "/")
                if not (generated_old and "/assets/generated/" in old_norm
                        and "/assets/generated/" in new_norm):
                    raise ValueError(f"ASSET_ID_COLLISION:{asset_id}")
                previous_repo_path = old_path
            assets[index] = {**old, **entry}
            replaced = True
            break
    if not replaced:
        assets.append(entry)
    sources["assets"] = assets
    if "schema" not in sources:
        sources["schema"] = "contentops.m5-source-assets/v1"
    _write(sources_path, sources)

    if previous_repo_path:
        _drop_asset_from_other_manifests(project, asset_id, keep=manifest_path)
    script_path = project / "script" / "assets.json"
    script_assets = _read(script_path)
    mapped = script_assets.get("assets")
    if not isinstance(mapped, dict):
        mapped = {}
    mapped[asset_id] = {
        "path": logical,
        "sha256": sha256,
        "evidence_use": "VISUAL_SUPPORT",
        "generated": True,
    }
    script_assets["assets"] = mapped
    if "schema" not in script_assets:
        script_assets["schema"] = "contentops.m5-script-assets/v1"
    _write(script_path, script_assets)
    return {
        "repo_path": repo_path,
        "logical": logical,
        "gate_state": gate.state,
        "manifest": f"project://{manifest_path.resolve().relative_to(project.resolve()).as_posix()}",
        "generated": True,
        "evidence_capable": False,
    }
