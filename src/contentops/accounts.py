"""One place that knows which kind of account a JSON file is.

`config/accounts/*.json` is not a homogeneous directory. Two files describe
video accounts (`contentops.account-dna/v2`): a film length, a composition that
sums to 100, a palette, a generated `easel.yaml`. The X account is a different
kind of thing entirely — a text account with a post-length budget, an image
target and an editorial score, and no renderer at all.

Bending the video schema around it would make the validator assert facts that
are not true (a 9:16 composition, an Easel render, 100% of a film). So there are
two schemas, and this module is the single place that decides which one a file
is. Four call sites glob the directory; three of them only understand video and
would raise `KeyError` on the X account rather than skip it:

    scripts/build_account_variants.py   load_specs() -> reads narrative/visual
    scripts/check_retention.py          run_account() -> reads a video project
    scripts/export_easel_yaml.py        writes projects/<slug>/easel.yaml

They iterate :func:`video_accounts` so the boundary is declared once. A schema
that is neither is reported by the account checker as a failure, not silently
ignored.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Iterator, List, Tuple

#: A video account: the shape every video producer and validator already reads.
VIDEO_SCHEMA = "contentops.account-dna/v2"
#: A text account: X posts, card images, editorial review. No renderer.
X_SCHEMA = "contentops.x-account/v1"

VIDEO = "video"
X = "x"
UNKNOWN = "unknown"
PACK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


def accounts_dir(root: Path) -> Path:
    return Path(root) / "config" / "accounts"


def load_account(path: Path) -> Dict[str, Any]:
    """Read one account document. The caller decides what schema it expects."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def account_kind(dna: Dict[str, Any]) -> str:
    """``"video"``, ``"x"``, or ``"unknown"`` for a schema nothing here owns."""
    schema = dna.get("schema")
    if schema == VIDEO_SCHEMA:
        return VIDEO
    if schema == X_SCHEMA:
        return X
    return UNKNOWN


def iter_accounts(directory: Path | None = None, root: Path | None = None) -> Iterator[Tuple[Path, Dict[str, Any]]]:
    """Every account document, whatever its schema, in stable order."""
    base = Path(directory) if directory is not None else accounts_dir(root or Path(__file__).resolve().parents[2])
    for path in sorted(base.glob("*.json")):
        yield path, load_account(path)


def video_accounts(directory: Path | None = None, root: Path | None = None) -> Iterator[Tuple[Path, Dict[str, Any]]]:
    """Only the accounts the video pipeline can actually read.

    This is not a permission check: an unknown schema is skipped here and refused
    by the account checker, so a stray file still fails loudly somewhere.
    """
    for path, dna in iter_accounts(directory, root):
        if account_kind(dna) == VIDEO:
            yield path, dna


def validate_reference_profile(dna: Dict[str, Any], root: Path) -> List[str]:
    """Validate `reference_profile` (`reference_dir`, `default_style_preset`, `default_template_packs`)."""
    failures: List[str] = []
    profile = dna.get("reference_profile")
    if not isinstance(profile, dict):
        return ["reference_profile is missing or not an object"]

    ref_dir = profile.get("reference_dir")
    if not isinstance(ref_dir, str) or not ref_dir.strip():
        failures.append("reference_profile.reference_dir must be a non-empty string")
    else:
        rel_p = Path(ref_dir.strip())
        if rel_p.is_absolute() or ".." in rel_p.parts:
            failures.append(f"reference_profile.reference_dir {ref_dir!r} must be a repo-relative path without '..'")

    preset_raw = profile.get("default_style_preset")
    if not isinstance(preset_raw, str):
        failures.append("reference_profile.default_style_preset must be a string (empty allowed)")
    elif preset_raw.strip():
        cand = Path(preset_raw.strip())
        if cand.is_absolute() or ".." in cand.parts:
            failures.append(f"reference_profile.default_style_preset {preset_raw!r} must be repo-relative")
        else:
            preset_path = (Path(root) / cand).resolve()
            if not preset_path.is_file():
                failures.append(f"reference_profile.default_style_preset not found: {preset_raw!r}")
            else:
                from contentops.media.style_preset import StylePresetError, load_style_preset

                try:
                    load_style_preset(preset_path)
                except StylePresetError as exc:
                    failures.append(f"reference_profile.default_style_preset invalid: {exc}")

    packs = profile.get("default_template_packs")
    if not isinstance(packs, list):
        failures.append("reference_profile.default_template_packs must be a list")
    else:
        seen: set[str] = set()
        for pack_id in packs:
            if not isinstance(pack_id, str) or not PACK_ID_RE.fullmatch(pack_id):
                failures.append(f"reference_profile.default_template_packs invalid pack_id {pack_id!r}")
                continue
            if pack_id in seen:
                failures.append(f"reference_profile.default_template_packs repeats {pack_id!r}")
                continue
            seen.add(pack_id)
            pack_dir = Path(root) / "templates" / "video" / "packs" / pack_id
            pack_json = pack_dir / "pack.json"
            manifest_json = pack_dir / "pack_manifest.json"
            if not pack_json.is_file() or not manifest_json.is_file():
                failures.append(
                    f"reference_profile.default_template_packs[{pack_id!r}] missing pack.json or pack_manifest.json under {pack_dir}"
                )
                continue
            try:
                manifest = json.loads(manifest_json.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                failures.append(f"template pack {pack_id!r} manifest unreadable: {exc}")
                continue
            if manifest.get("generated") is not True or manifest.get("evidence_capable") is not False or manifest.get("use") != "VISUAL_SUPPORT":
                failures.append(f"template pack {pack_id!r} violates VISUAL_SUPPORT evidence boundary")
    return failures
