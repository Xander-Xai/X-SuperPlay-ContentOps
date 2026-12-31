"""Unified evidence and rights ledger for one project (Issue #550 / T7).

One read-only derivation that answers, for the asset manifest and claim files
already on disk:

* **claim -> artifact -> permission**: every claim names artifacts; each
  artifact is resolved against ``sources/assets.json`` (asset), the
  ``receipts/source-artifacts.json`` / ``00_brief/evidence-pack.json``
  registries, or ``00_brief/source-permissions.json``. Missing, unresolvable,
  unusable-permission or non-evidence artifacts are recorded as problems.
* **asset -> license / provenance / checksum / generated flag**: each asset's
  recorded sha256 is compared with the actual file bytes; its permission and
  media-rights block are validated with the existing ``rights_gate``; its
  ``generated`` / ``simulated_recording`` flags are checked for the invariant
  that generated or simulated material is never evidence.

Generated media is never evidence. A claim that cites generated, simulated or
otherwise non-evidence material is a problem *unless* the claim itself is a
disclosure-only note (``claim_basis`` present, or ``non_evidence`` /
``disclosure_only`` is true) — the simulated-recording disclosure is recorded
as ``DISCLOSURE_ONLY`` and never counts as factual support.

This module never writes, approves, or publishes. ``ready`` in its output is
not ``production_ready``; that bit is set only by a named human review
signature.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .source_artifact import EVIDENCE_CAPABLE_PERMISSIONS

SCHEMA = "contentops.evidence-rights-ledger/v1"
ASSETS_REL = Path("sources") / "assets.json"
CLAIMS_REL = Path("script") / "claims.json"
CLAIM_MAP_REL = Path("script") / "claim-map.json"
PERMISSIONS_REL = Path("00_brief") / "source-permissions.json"
EVIDENCE_PACK_REL = Path("00_brief") / "evidence-pack.json"
SOURCE_ARTIFACTS_REL = Path("receipts") / "source-artifacts.json"
MATERIAL_NEEDS_REL = Path("script") / "material-needs.json"

USABLE_PERMISSIONS = set(EVIDENCE_CAPABLE_PERMISSIONS) | {"USER_PROVIDED_LOCAL"}
_SIMULATED_TYPES = {"SIMULATED_RECORDING", "SIMULATED_RECORDING_EDIT"}
_GENERATED_TYPES = {"GENERATED", "GENERATED_IMAGE", "GENERATED_VIDEO",
                    "GENERATED_AUDIO", "GENERATED_SUPPORT"}


def _read_json(path: Path) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    if not path.is_file():
        return None, None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        return None, f"unreadable {path.name}: {exc}"
    if not isinstance(payload, dict):
        return None, f"{path.name} is not a JSON object"
    return payload, None


def _sha256(path: Path) -> Optional[str]:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
        return digest.hexdigest()
    except OSError:
        return None


def _truthy(value: Any) -> bool:
    return value is True


def _is_simulated(asset: Mapping[str, Any]) -> bool:
    return (_truthy(asset.get("simulated_recording"))
            or str(asset.get("type") or "").upper() in _SIMULATED_TYPES)


def _is_generated(asset: Mapping[str, Any]) -> bool:
    if _is_simulated(asset):
        return True
    if _truthy(asset.get("generated")):
        return True
    return str(asset.get("type") or "").upper() in _GENERATED_TYPES


def _resolve_repo_path(label: Any, project: Path, root: Path) -> Optional[Path]:
    if not isinstance(label, str) or not label.strip():
        return None
    text = label.strip()
    if text.startswith("project://"):
        candidate = project / text[len("project://"):]
    elif text.startswith("repo://"):
        candidate = root / text[len("repo://"):]
    else:
        path = Path(text)
        candidate = path if path.is_absolute() else root / path
    try:
        return candidate.resolve()
    except OSError:
        return None


def _asset_row(asset: Mapping[str, Any], *, project: Path, root: Path) -> Dict[str, Any]:
    from contentops.media.rights_gate import (
        RightsError,
        is_local_preview_origin,
        validate_declared_asset,
    )
    from contentops.paths import relative_label

    problems: List[str] = []
    asset_id = str(asset.get("id") or "")
    asset_type = str(asset.get("type") or "").upper()
    permission = str(asset.get("permission") or "")
    generated = _is_generated(asset)
    simulated = _is_simulated(asset)
    evidence_capable = bool(asset.get("evidence_capable") is True)
    path = _resolve_repo_path(asset.get("repo_path"), project, root)
    actual_sha = _sha256(path) if path is not None and path.is_file() else None
    recorded_sha = str(asset.get("sha256") or "")
    checksum_ok: Optional[bool]
    if path is None or not path.is_file():
        checksum_ok = False
        problems.append(f"{asset_id}: file missing: {asset.get('repo_path')}")
    else:
        checksum_ok = bool(recorded_sha) and actual_sha == recorded_sha
        if not checksum_ok:
            problems.append(
                f"{asset_id}: sha256 mismatch (recorded {recorded_sha[:12] or 'none'}, "
                f"actual {str(actual_sha)[:12]})")
        try:
            path.relative_to(root.resolve())
        except ValueError:
            problems.append(f"{asset_id}: path escapes the repository")
    if not asset_id:
        problems.append("asset without an id")
    if permission not in USABLE_PERMISSIONS:
        problems.append(f"{asset_id}: permission {permission or 'missing'} is not usable")
    if generated and evidence_capable:
        problems.append(f"{asset_id}: generated/simulated asset is marked evidence_capable")
    if simulated:
        if asset.get("real_recording") is not False:
            problems.append(f"{asset_id}: simulated recording must declare real_recording: false")
        if asset.get("generated") is not True:
            problems.append(f"{asset_id}: simulated recording must declare generated: true")
        label = str(asset.get("label") or asset.get("notes") or "")
        if "模拟" not in label and "simulated" not in label.casefold():
            problems.append(f"{asset_id}: simulated recording needs an explicit simulated label")
    rights_status: Dict[str, Any] = {"declared": isinstance(asset.get("rights"), dict),
                                     "valid": None, "error": None}
    preview = False
    try:
        preview = is_local_preview_origin(dict(asset), project)
    except RightsError as exc:
        problems.append(f"{asset_id}: {exc}")
    if preview:
        rights_status["valid"] = False
        rights_status["error"] = "local preview origin is never evidence"
        if evidence_capable:
            problems.append(f"{asset_id}: local preview asset is marked evidence_capable")
    elif isinstance(asset.get("rights"), dict) or permission == "LICENSED":
        try:
            reviewed = validate_declared_asset(dict(asset), project)
            rights_status["valid"] = True
            rights_status["license_id"] = reviewed.get("license_id")
            rights_status["evidence_only"] = bool(reviewed.get("evidence_only"))
        except RightsError as exc:
            rights_status["valid"] = False
            rights_status["error"] = str(exc)
            problems.append(f"{asset_id}: rights: {exc}")
    else:
        rights_status["valid"] = True if permission in {"OWNED", "CREATED_BY_OWNER"} else None
    provenance: Dict[str, Any] = {
        "origin": asset.get("origin"),
        "notes": asset.get("notes"),
        "source_ref": asset.get("source_ref"),
        "usage_scope": asset.get("usage_scope"),
    }
    return {
        "id": asset_id,
        "type": asset_type,
        "repo_path": asset.get("repo_path"),
        "sha256_recorded": recorded_sha or None,
        "sha256_actual": actual_sha,
        "checksum_ok": checksum_ok,
        "permission": permission,
        "evidence_capable": evidence_capable and not generated,
        "generated": generated,
        "simulated_recording": simulated,
        "real_recording": asset.get("real_recording") if isinstance(asset.get("real_recording"), bool) else None,
        "license": asset.get("license") or (
            asset["rights"].get("license_id") if isinstance(asset.get("rights"), dict) else None),
        "attribution": asset.get("attribution") or (
            asset["rights"].get("attribution") if isinstance(asset.get("rights"), dict) else None),
        "provenance": provenance,
        "rights": rights_status,
        "local_preview_origin": bool(preview),
        "problems": problems,
        "path_label": relative_label(path, root) if path is not None and path.exists() else asset.get("repo_path"),
    }


def _claim_rows(project: Path, assets: Dict[str, Dict[str, Any]],
                artifacts: Dict[str, Dict[str, Any]],
                permissions: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for rel in (CLAIMS_REL, CLAIM_MAP_REL):
        document, error = _read_json(project / rel)
        if error:
            rows.append({"id": f"{rel.name}:UNREADABLE", "source": rel.as_posix(),
                         "text": "", "artifacts": [], "support": "ERROR",
                         "disclosure_only": False, "problems": [error]})
            continue
        if not document:
            continue
        claims = document.get("claims")
        if not isinstance(claims, list):
            continue
        for index, claim in enumerate(claims, 1):
            if not isinstance(claim, dict):
                continue
            claim_id = str(claim.get("id") or claim.get("claim_id") or f"claim-{index}")
            text = str(claim.get("text") or "")
            refs: List[str] = []
            for key in ("artifacts", "evidence_refs"):
                value = claim.get(key)
                if isinstance(value, list):
                    refs.extend(str(item) for item in value if isinstance(item, str))
            for item in claim.get("evidence") or []:
                if isinstance(item, dict) and item.get("evidence_id"):
                    refs.append(str(item["evidence_id"]))
            if not refs:
                refs = []
            disclosure_only = bool(
                (isinstance(claim.get("claim_basis"), str) and claim["claim_basis"].strip())
                or claim.get("non_evidence") is True
                or claim.get("disclosure_only") is True)
            resolved_refs: List[Dict[str, Any]] = []
            problems: List[str] = []
            evidence_backed = False
            for ref in refs:
                asset = assets.get(ref)
                artifact = artifacts.get(ref)
                permission = permissions.get(ref)
                if asset is not None:
                    usable = (asset["evidence_capable"] and not asset["generated"]
                              and not asset["local_preview_origin"]
                              and asset["permission"] in EVIDENCE_CAPABLE_PERMISSIONS
                              and asset["checksum_ok"])
                    resolved_refs.append({"ref": ref, "kind": "asset", "path": asset["repo_path"],
                                          "sha256": asset["sha256_actual"],
                                          "permission": asset["permission"],
                                          "evidence_capable": bool(usable),
                                          "generated": asset["generated"],
                                          "simulated_recording": asset["simulated_recording"]})
                    if usable:
                        evidence_backed = True
                    elif not disclosure_only:
                        problems.append(
                            f"{claim_id}: artifact {ref} is not evidence-capable "
                            f"({'generated/simulated' if asset['generated'] or asset['simulated_recording'] else 'rights or checksum'})")
                elif artifact is not None:
                    perm = artifact.get("permission")
                    usable = (perm in EVIDENCE_CAPABLE_PERMISSIONS
                              if isinstance(perm, str) and perm else True)
                    resolved_refs.append({"ref": ref, "kind": "artifact",
                                          "path": artifact.get("path"),
                                          "permission": perm,
                                          "evidence_capable": usable})
                    if usable:
                        evidence_backed = True
                    elif not disclosure_only:
                        problems.append(
                            f"{claim_id}: artifact {ref} permission {perm or 'missing'} cannot back a claim")
                elif permission is not None:
                    perm = str(permission.get("permission") or "")
                    usable = perm in EVIDENCE_CAPABLE_PERMISSIONS
                    resolved_refs.append({"ref": ref, "kind": "source-permission",
                                          "permission": perm, "evidence_capable": usable})
                    if usable:
                        evidence_backed = True
                    else:
                        problems.append(f"{claim_id}: source {ref} permission {perm or 'missing'} cannot back a claim")
                else:
                    resolved_refs.append({"ref": ref, "kind": "unknown", "evidence_capable": False})
                    if not disclosure_only:
                        problems.append(f"{claim_id}: artifact {ref} is not tracked in assets, source artifacts or permissions")
            if refs and not disclosure_only and not evidence_backed:
                problems.append(f"{claim_id}: no evidence-capable artifact supports this claim")
            if disclosure_only:
                support = "DISCLOSURE_ONLY"
            elif refs and evidence_backed and not problems:
                support = "EVIDENCE_BACKED"
            elif problems:
                support = "PROBLEM"
            else:
                support = "NOTICE"
            rows.append({
                "id": claim_id,
                "source": rel.as_posix(),
                "text": text,
                "claim_basis": claim.get("claim_basis"),
                "artifacts": resolved_refs,
                "support": support,
                "disclosure_only": disclosure_only,
                "problems": problems,
            })
    return rows


def _material_summary(project: Path) -> Dict[str, Any]:
    document, error = _read_json(project / MATERIAL_NEEDS_REL)
    if error:
        return {"present": True, "valid": False, "error": error, "beats": 0,
                "direct_observation": 0, "explanation": 0, "decoration": 0}
    if not document:
        return {"present": False, "valid": False, "error": None, "beats": 0,
                "direct_observation": 0, "explanation": 0, "decoration": 0}
    beats = document.get("beats") if isinstance(document.get("beats"), list) else []
    counts = {"direct_observation": 0, "explanation": 0, "decoration": 0}
    for beat in beats:
        if isinstance(beat, dict) and beat.get("material_need") in counts:
            counts[beat["material_need"]] += 1
    return {
        "present": True,
        "valid": (document.get("schema") == "contentops.material-needs/v1"
                  and bool(beats)
                  and all(isinstance(beat, dict) and beat.get("beat_id")
                          and beat.get("material_need") in counts
                          and beat.get("expected_evidence") for beat in beats)),
        "error": None,
        "beats": len(beats),
        **counts,
    }


def build_evidence_rights(project: "str | Path", *,
                          root: Optional["str | Path"] = None) -> Dict[str, Any]:
    """Derive the evidence/rights ledger read-only from project files."""
    project = Path(project).resolve()
    repo_root = Path(root).resolve() if root is not None else Path(__file__).resolve().parents[3]
    problems: List[str] = []

    assets_doc, assets_error = _read_json(project / ASSETS_REL)
    if assets_error:
        problems.append(assets_error)
    assets: Dict[str, Dict[str, Any]] = {}
    asset_rows: List[Dict[str, Any]] = []
    for raw in ((assets_doc or {}).get("assets") or []):
        if not isinstance(raw, dict):
            problems.append("sources/assets.json contains a non-object asset")
            continue
        row = _asset_row(raw, project=project, root=repo_root)
        if not row["id"] or row["id"] in assets:
            problems.append(f"duplicate or empty asset id: {row['id']!r}")
            continue
        assets[row["id"]] = row
        asset_rows.append(row)
        problems.extend(row["problems"])

    artifacts_doc, artifact_error = _read_json(project / SOURCE_ARTIFACTS_REL)
    if artifact_error:
        problems.append(artifact_error)
    artifacts: Dict[str, Dict[str, Any]] = {}
    for item in ((artifacts_doc or {}).get("artifacts") or []):
        if isinstance(item, dict) and item.get("id"):
            artifacts[str(item["id"])] = item
    # project.yaml source_refs are the repository's own index of evidence
    # sources (see contentops.workflow.m5_source_stages); include ids so a
    # claim citing a source ref resolves instead of reading as untracked.
    config: Dict[str, Any] = {}
    config_path = project / "project.yaml"
    if config_path.is_file():
        try:
            import yaml
            loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
            config = loaded if isinstance(loaded, dict) else {}
        except Exception:  # noqa: BLE001 - an unreadable yaml is reported elsewhere
            config = {}
    for ref in (config.get("source_refs") or []):
        if isinstance(ref, dict) and ref.get("id") and str(ref["id"]) not in artifacts:
            artifacts[str(ref["id"])] = {
                "id": str(ref["id"]), "path": ref.get("path"), "title": ref.get("title"),
                "permission": ref.get("permission") or config.get("permission"),
            }

    permissions_doc, permissions_error = _read_json(project / PERMISSIONS_REL)
    if permissions_error:
        problems.append(permissions_error)
    permissions: Dict[str, Dict[str, Any]] = {}
    perms = (permissions_doc or {}).get("permissions")
    if isinstance(perms, dict):
        permissions = {str(key): value for key, value in perms.items() if isinstance(value, dict)}
    for evidence_id, record in permissions.items():
        permission = str(record.get("permission") or "")
        if permission not in EVIDENCE_CAPABLE_PERMISSIONS:
            problems.append(
                f"source-permissions: {evidence_id} permission {permission or 'missing'} "
                "cannot back a claim")

    evidence_pack, pack_error = _read_json(project / EVIDENCE_PACK_REL)
    if pack_error:
        problems.append(pack_error)
    pack_items = evidence_pack.get("items") if isinstance(evidence_pack, dict) else None

    claims = _claim_rows(project, assets, artifacts, permissions)
    for claim in claims:
        problems.extend(claim["problems"])

    materials = _material_summary(project)
    if materials["present"] and not materials["valid"]:
        problems.append("script/material-needs.json is invalid")

    generated_assets = [row["id"] for row in asset_rows if row["generated"]]
    simulated_assets = [row["id"] for row in asset_rows if row["simulated_recording"]]
    evidence_assets = [row["id"] for row in asset_rows if row["evidence_capable"]]
    disclosure_claims = [row["id"] for row in claims if row["disclosure_only"]]

    return {
        "schema": SCHEMA,
        "project": project.name,
        "assets": asset_rows,
        "claims": claims,
        "source_permissions": {
            "present": bool(permissions_doc),
            "count": len(permissions),
            "evidence_capable": sorted(
                key for key, value in permissions.items()
                if str(value.get("permission") or "") in EVIDENCE_CAPABLE_PERMISSIONS),
        },
        "evidence_pack": {
            "present": bool(evidence_pack),
            "items": len(pack_items) if isinstance(pack_items, list) else 0,
        },
        "source_artifacts": {"present": bool(artifacts_doc), "count": len(artifacts)},
        "materials": materials,
        "summary": {
            "assets": len(asset_rows),
            "claims": len(claims),
            "evidence_capable_assets": len(evidence_assets),
            "generated_assets": len(generated_assets),
            "simulated_recording_assets": len(simulated_assets),
            "disclosure_only_claims": len(disclosure_claims),
            "problems": len(problems),
        },
        "problems": problems,
        "ok": not problems,
        "generated_assets": generated_assets,
        "simulated_recording_assets": simulated_assets,
        "production_ready": False,
        "publish_authorized": False,
        "note": ("Read-only derivation: generated or simulated material is never "
                 "evidence; only a named human review signature sets production_ready."),
    }


__all__ = ["SCHEMA", "build_evidence_rights"]
