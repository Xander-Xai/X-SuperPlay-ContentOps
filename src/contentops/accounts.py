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
import math
import re
from pathlib import Path
from typing import Any, Dict, Iterator, Tuple

#: A video account: the shape every video producer and validator already reads.
VIDEO_SCHEMA = "contentops.account-dna/v2"
#: A text account: X posts, card images, editorial review. No renderer.
X_SCHEMA = "contentops.x-account/v1"

VIDEO = "video"
X = "x"
UNKNOWN = "unknown"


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


def read_project_config(project: Path) -> Dict[str, Any]:
    """One unambiguous account/target config shared by the normal VIDEO chain.

    YAML's ordinary last-key-wins behavior can disagree with legacy scalar
    readers. Reject ambiguous keys (including merge keys) and linked files
    rather than interpreting the same project differently at policy gates.
    """
    import yaml
    from contentops.media.media_paths import checked_asset_path

    path = checked_asset_path("project://project.yaml", repo_root=project,
                              project_root=project)
    try:
        text = path.read_text(encoding="utf-8")
        node = yaml.compose(text, Loader=yaml.SafeLoader)
        if not isinstance(node, yaml.MappingNode):
            raise ValueError("PROJECT_CONFIG_MAPPING_REQUIRED")
        active: set[int] = set()
        done: set[int] = set()

        def validate(value) -> None:
            identifier = id(value)
            if identifier in active:
                raise ValueError("PROJECT_CONFIG_RECURSIVE_ALIAS")
            if identifier in done:
                return
            active.add(identifier)
            if isinstance(value, yaml.MappingNode):
                seen: set[str] = set()
                for key, child in value.value:
                    if (not isinstance(key, yaml.ScalarNode)
                            or key.value in seen or key.value == "<<"):
                        raise ValueError("PROJECT_CONFIG_AMBIGUOUS_MAPPING")
                    seen.add(key.value)
                    validate(child)
            elif isinstance(value, yaml.SequenceNode):
                for child in value.value:
                    validate(child)
            active.remove(identifier)
            done.add(identifier)

        validate(node)
        result = yaml.safe_load(text)
    except yaml.YAMLError:
        raise ValueError("PROJECT_CONFIG_UNREADABLE") from None
    if not isinstance(result, dict):
        raise ValueError("PROJECT_CONFIG_MAPPING_REQUIRED")
    slug, legacy = result.get("account_slug"), result.get("account_id")
    if slug and legacy and slug != legacy:
        raise ValueError("PROJECT_ACCOUNT_IDENTITY_CONFLICT")
    return result


def validate_video_identity(project: Path, slug: str, *, formal: bool = False) -> None:
    """Keep the configured account, current router/precopy identity and lane aligned."""
    from contentops.routing import handoff
    from contentops.workflow import preresearch
    from contentops.media.media_paths import checked_asset_path
    from contentops.platforms.adaptation import is_video_slot_project
    import json

    config_path = project / "project.yaml"
    config = read_project_config(project) if config_path.exists() or config_path.is_symlink() else {}
    if any(config.get(k) and config[k] != slug for k in ("account_slug", "account_id")):
        raise ValueError("VIDEO_ACCOUNT_IDENTITY_CONFLICT")
    brief = None
    for label in ("00_brief/brief.json", preresearch.INTENT_FILE.as_posix()):
        path = project / label
        if not path.exists() and not path.is_symlink():
            continue
        item = json.loads(checked_asset_path("project://" + label, repo_root=project,
                                             project_root=project).read_text(encoding="utf-8"))
        if not isinstance(item, dict):
            raise ValueError("VIDEO_INPUT_IDENTITY_INVALID")
        if label == "00_brief/brief.json":
            if item.get("schema") != "contentops.content-brief/v1" and "intent" not in item:
                continue  # historical non-router summary
            brief = item
            intent = item.get("intent")
        else:
            intent = item
        if not isinstance(intent, dict) or intent.get("account_id") != slug or intent.get("target_pipeline") != "VIDEO":
            raise ValueError("VIDEO_BRIEF_OR_RESEARCH_IDENTITY_MISMATCH")
        if label != "00_brief/brief.json" and brief is not None and intent != brief.get("intent"):
            raise ValueError("VIDEO_RESEARCH_BRIEF_CHANGED")
    if formal and brief is not None:
        if not handoff.check(brief).get("ok"):
            raise ValueError("CURRENT_VIDEO_BRIEF_APPROVAL_REQUIRED")
        if config.get("content_bundle") and not is_video_slot_project(project, config):
            raise ValueError("VIDEO_MOTHER_PREPARE_NATIVE_SLOTS_REQUIRED")


def project_scalar(project: Path, key: str) -> str:
    """Return a declared string only; unknown or ambiguous is not a default."""
    try:
        value = read_project_config(project).get(key)
    except (OSError, ValueError, RuntimeError, TypeError):
        return ""
    return value if isinstance(value, str) else ""


def load_named_account(root: Path, slug: str) -> Dict[str, Any]:
    """Load exactly one portable, nonlinked account identity."""
    from contentops.media.media_paths import checked_asset_path
    if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug):
        raise ValueError("ACCOUNT_INVALID")
    try:
        path = checked_asset_path(f"config/accounts/{slug}.json", repo_root=root)
        dna = load_account(path)
    except (OSError, ValueError, TypeError):
        raise ValueError("ACCOUNT_DNA_MISSING") from None
    if not isinstance(dna, dict) or dna.get("slug") != slug or account_kind(dna) == UNKNOWN:
        raise ValueError("ACCOUNT_DNA_IDENTITY_MISMATCH")
    return dna


def video_duration_range(dna: Dict[str, Any]) -> Tuple[float, float]:
    """The existing account-owned duration window, not a platform maximum."""
    if account_kind(dna) != VIDEO:
        raise ValueError("VIDEO_ACCOUNT_REQUIRED")
    span = (dna.get("narrative") or {}).get("target_duration_s")
    if (not isinstance(span, list) or len(span) != 2
            or any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in span)
            or span[0] > span[1]):
        raise ValueError("VIDEO_ACCOUNT_DURATION_RANGE_REQUIRED")
    return float(span[0]), float(span[1])
