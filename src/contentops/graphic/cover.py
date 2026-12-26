"""Selected graphic cover; never infer its role from media order."""
from __future__ import annotations

import hashlib
from pathlib import Path

from contentops.platforms import graphic_specs


class CoverError(ValueError):
    pass


def snapshot_matches(path, sha256):
    return path is not None and hashlib.sha256(path.read_bytes()).hexdigest() == sha256


def resolve_cover(package, project, repo_root):
    """Return a rights-checked selected path, or None when none was declared."""
    selection = package.get("cover_asset_id")
    if selection is None:
        return None
    from contentops.graphic.package import _inside
    from contentops.media.rights_gate import validate_request_rights
    from contentops.publish.x_image import image_facts

    images = [row for row in package.get("images", [])
              if isinstance(row, dict) and row.get("asset_id") == selection]
    if not isinstance(selection, str) or not selection or len(images) != 1:
        raise CoverError("COVER_SELECTION_INVALID")
    row = images[0]
    reference = str(row.get("path") or "")
    try:
        from PIL import Image
        path, scope = _inside(project, reference, "cover", repo_root)
        if scope != row.get("scope"):
            raise CoverError("COVER_SCOPE_MISMATCH")
        reviewed = validate_request_rights({"rights": row["rights"]}, project)
        if reviewed["review_evidence_sha256"] != row["rights"].get("review_evidence_sha256"):
            raise CoverError("COVER_RIGHTS_CHANGED")
        facts = image_facts(path)
        with Image.open(path) as image:
            image.load()
        if not snapshot_matches(path, row["sha256"]):
            raise CoverError("COVER_CHANGED")
    except CoverError:
        raise
    except (OSError, ValueError, KeyError, ImportError) as exc:
        raise CoverError("COVER_UNAVAILABLE_OR_UNREVIEWED") from exc
    return path, row["sha256"], facts


def cover_report(selected, platform, *, no_cover=False):
    if selected is None:
        return {"state": "NO_COVER", "reason": "EXPLICIT_NO_COVER" if no_cover else "NOT_SELECTED"}
    _, sha, facts = selected
    target = graphic_specs.rules(platform).get("cover_ratio", "none")
    result = {"state": "SELECTED", "sha256": sha, "width": facts.width,
              "height": facts.height, "target_ratio": target}
    try:
        wide, high = map(float, target.split(":"))
        if abs(facts.width / facts.height / (wide / high) - 1) > 0.03:
            result["state"] = "ADVISORY"
            result["reason"] = "COVER_RATIO_DIFFERS_FROM_LOCAL_TARGET"
    except (ValueError, ZeroDivisionError):
        result["reason"] = "NO_LOCAL_RATIO_TARGET"
    return result
