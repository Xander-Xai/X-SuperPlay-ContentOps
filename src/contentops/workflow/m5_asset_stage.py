"""M5 visual-asset verification stage, extracted without changing the evidence contract.

The original m5_production.stage_assets API remains as a facade. All
permissions, path containment, source hashes, rights policy and receipt
writing are delegated to the exact existing dependencies, not copied.
"""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

from contentops.media.probe import FileKey, file_key


@dataclass
class AssetChecks:
    """Successful in-run checks for assets with self-contained ownership."""

    reusable: dict[str, tuple[FileKey, Dict[str, Any]]] = field(default_factory=dict)


def stage_assets(project: Path, extra_assets: Optional[Dict[str, Dict[str, Any]]] = None, *,
                 repo_root: Path, blocked_error: type[Exception], file_sha: Any,
                 validate_rights: Any, rights_error_type: type[Exception],
                 write_json: Any, asset_checks: AssetChecks | None = None) -> Dict[str, Any]:
    """Check every declared visual against its recorded hash before it is used."""
    from contentops.media.local_assets import is_valid_local_preview_asset
    from contentops.media.media_paths import checked_asset_path
    from contentops.media import stock_media
    from contentops.media.stock_selection import selected_ids, stock_digests, verify_registered as verify_stock
    from contentops.media.recording_derivative import (raw_recording, derivative_recording,
                                                       recording_path, verify_registered, raw_source_digests)

    manifest_path = project / "sources" / "assets.json"
    if not manifest_path.is_file():
        raise blocked_error("sources/assets.json is missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    verified = {}
    reusable = {}
    problems = []
    generated = list((extra_assets or {}).values())
    declared = list(manifest.get("assets") or [])
    all_ids = [str(asset.get("id")) for asset in declared + generated]
    if len(all_ids) != len(set(all_ids)):
        raise blocked_error("duplicate declared/media-use asset id")
    root = repo_root.resolve()
    retained_raw = []
    raw_hashes=raw_source_digests(declared)
    stock_hashes=stock_digests(declared)
    selected_stock_ids=selected_ids(project) if any(stock_media.is_stock(row) for row in declared) else set()
    unused_stock=[]
    for asset in declared + generated:
        asset_id = asset["id"]
        if raw_recording(asset):
            # The original is retained for traceable private provenance, not
            # part of the set of visuals the script is allowed to select.
            retained_raw.append(asset["id"])
            continue
        if stock_media.is_stock(asset) and asset["id"] not in selected_stock_ids:
            # Pending/unselected stock remains inventory, never a usable asset
            # and never a problem for another unrelated production.
            unused_stock.append(asset["id"])
            continue
        try:
            path = checked_asset_path(asset["repo_path"],repo_root=root,project_root=project)
            if stock_media.is_stock(asset):
                verify_stock(project,root,asset)
            elif stock_media.stock_path(path):
                raise ValueError("STOCK_ALIAS_REVIEW_REQUIRED")
            if derivative_recording(asset):
                verify_registered(project,root,asset)
            elif recording_path(path,project):
                raise ValueError("RECORDING_DERIVATIVE_REVIEW_REQUIRED")
            reusable_owned = (asset_checks is not None
                              and asset.get("permission") in {"OWNED", "CREATED_BY_OWNER"}
                              and not asset.get("rights") and not stock_media.is_stock(asset)
                              and not derivative_recording(asset))
            identity = file_key(path) if reusable_owned else None
        except (ValueError, OSError, RuntimeError, KeyError, TypeError) as exc:
            reason = str(exc).split(":")[0]
            if reason == "unsafe asset reference":
                reason = "path escapes the repository or declared project root"
            problems.append(f"{asset['id']}: {reason}")
            continue
        previous = asset_checks.reusable.get(asset_id) if reusable_owned else None
        reused = previous is not None and previous == (identity, asset)
        actual = asset["sha256"] if reused else file_sha(path)
        if actual in stock_hashes and not stock_media.is_stock(asset):
            problems.append(f"{asset['id']}: STOCK_ALIAS_REVIEW_REQUIRED")
            continue
        if actual in raw_hashes:
            problems.append(f"{asset['id']}: RECORDING_RAW_ALIAS_FORBIDDEN")
            continue
        if actual != asset.get("sha256"):
            problems.append(f"{asset['id']}: sha256 {actual[:12]} != recorded {str(asset.get('sha256'))[:12]}")
            continue
        if reused:
            reusable[asset_id] = previous
            verified[asset_id] = {**asset, "verified_sha256": actual}
            continue
        local_preview = is_valid_local_preview_asset(asset, project, repo_root)
        if (asset.get("permission") not in {"OWNED", "CREATED_BY_OWNER", "LICENSED"}
                and not local_preview):
            problems.append(f"{asset['id']}: permission {asset.get('permission')} is not usable")
            continue
        if not local_preview:
            try:
                validate_rights(asset, project)
            except rights_error_type as exc:
                problems.append(f"{asset['id']}: {exc}")
                continue
        if identity is not None and file_key(path) == identity:
            reusable[asset_id] = identity, deepcopy(asset)
        verified[asset_id] = {**asset, "verified_sha256": actual}
    payload = {
        "schema": "contentops.m5-assets-check/v1",
        "ok": not problems,
        "problems": problems,
        "assets": len(verified),
        "retained_recording_sources_not_usable_as_visuals": retained_raw,
        "unused_stock_candidates_not_usable_as_visuals":unused_stock,
    }
    write_json(project / "receipts" / "asset-manifest.json", payload)
    if problems:
        raise blocked_error("; ".join(problems[:4]))
    if asset_checks is not None:
        asset_checks.reusable = reusable
    return verified
