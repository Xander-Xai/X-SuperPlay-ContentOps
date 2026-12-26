"""One read-only view over the existing GRAPHIC_TEXT chain.

The Studio is a composition surface, not a second producer: it reads the
artifacts the existing pipeline already writes (Bundle, handoff, copy review,
package, workflow contract, offline packs) and names the one next step. It never
approves content, never publishes, never calls a provider and never writes a
receipt.

Why it exists: the graphic chain has several real entry points (bundle_handoff,
make_content, graphic_package, workflow_gate, platform_delivery) and two exits
(graphic_deliver, platform_delivery). A person should not have to memorise which
one is current.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

STUDIO_SCHEMA = "contentops.graphic-studio/v1"

HANDOFF = Path("receipts") / "bundle-handoff-graphic_text.json"
REVIEW = Path("receipts") / "script-review.json"
PACKAGE = Path("receipts") / "graphic-package.json"
PREVIEW = Path("receipts") / "graphic-preview.md"
PACKS = Path("receipts") / "shared-graphic"
GRAPHIC_INPUT = Path("graphic-input.json")


def _root(repo_root: Optional[Path] = None) -> Path:
    if repo_root is not None:
        return Path(repo_root).resolve()
    return Path(__file__).resolve().parents[3]


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _action(action: str, why: str, command: Optional[str] = None,
            missing: Optional[List[str]] = None) -> Dict[str, Any]:
    return {"action": action, "why": why, "command": command,
            "missing_inputs": list(missing or [])}


def _current_preview(project: Path, package: Optional[Dict[str, Any]]) -> bool:
    """Accept the preview only when it matches the current package draft.

    Line endings differ by platform (a Windows checkout writes CRLF), so compare
    normalized text. A missing or unreadable package/preview is simply not current.
    """
    if not isinstance(package, dict) or not isinstance(package.get("draft"), dict):
        return False
    try:
        from contentops.graphic.package import _inside
        source, _ = _inside(project, package["draft"]["path"], "draft", None)
        text = source.read_bytes().decode("utf-8")
        text = re.sub(r"\r+\n", "\n", text).replace("\r", "\n")
        preview = (project / PREVIEW).read_bytes().decode("utf-8")
        preview = re.sub(r"\r+\n", "\n", preview).replace("\r", "\n")
        return preview.startswith(f"# {package['title']}\n\n{text.strip()}\n\n## Images\n")
    except (OSError, ValueError, RuntimeError, KeyError, TypeError):
        return False


def status(repo_root: Optional[Path] = None,
           project: Optional[Path] = None) -> Dict[str, Any]:
    """Read the chain's artifacts and return the single next step."""
    root = _root(repo_root)
    project_path = Path(project) if project else root / "projects"
    slug = project_path.name
    bundle = _read_json(project_path / "bundle.json")
    handoff = _read_json(project_path / HANDOFF)
    graphic_input = (project_path / GRAPHIC_INPUT).is_file()
    review = _read_json(project_path / REVIEW)
    package = _read_json(project_path / PACKAGE)
    preview = (project_path / PREVIEW).is_file()
    workflow = _read_json(project_path / "workflow.json")
    pack_dir = project_path / PACKS
    packs = sorted(path.stem for path in pack_dir.glob("*.json")) if pack_dir.is_dir() else []
    stages = (workflow or {}).get("stages") or []
    stage_states = [{"id": str(stage.get("id")),
                     "status": str(stage.get("status") or "pending")}
                    for stage in stages if isinstance(stage, dict)]
    pending = [stage["id"] for stage in stage_states if stage["status"] != "approved"]
    account = str((workflow or {}).get("account") or "<account>")
    project_ref = project_path.as_posix()

    if not bundle:
        next_action = _action(
            "create_bundle",
            "no bundle.json; a GRAPHIC_TEXT project starts from an approved "
            "Strategy Content Bundle",
            f"python scripts/bundle_handoff.py <bundle.json> --account {account} "
            f"--format GRAPHIC_TEXT --project-slug {slug}",
            ["APPROVED_BUNDLE"])
    elif str(bundle.get("status") or "") != "approved":
        next_action = _action(
            "approve_bundle",
            "bundle.status is not 'approved'; only a human may approve content, "
            "and this Studio never does",
            None, ["HUMAN_BUNDLE_APPROVAL"])
    elif not handoff:
        next_action = _action(
            "bundle_handoff",
            "the Bundle is approved but has no GRAPHIC_TEXT handoff",
            f"python scripts/bundle_handoff.py {project_ref}/bundle.json "
            f"--account {account} --format GRAPHIC_TEXT --project-slug {slug}")
    elif not graphic_input:
        next_action = _action(
            "prepare_input",
            "the handoff exists but graphic-input.json is missing",
            f"python scripts/make_content.py answer --project {project_ref} "
            "--interactive", ["GRAPHIC_INPUT"])
    elif not review or str(review.get("status") or "") != "APPROVED":
        next_action = _action(
            "copy_review",
            "the copy has no current APPROVED review bound to draft.md and "
            "graphic-input.json",
            f"python scripts/copy_review.py {project_ref} --check",
            ["HUMAN_COPY_APPROVAL"])
    elif not package:
        next_action = _action(
            "package",
            "copy is approved; build the graphic package",
            f"python scripts/make_content.py check --project {project_ref} "
            f"--lane L1 && python scripts/make_content.py run --project "
            f"{project_ref} --lane L1")
    elif pending:
        next_action = _action(
            "workflow_gate",
            "the package exists but workflow stages are still open",
            f"python scripts/workflow_gate.py check --project {project_ref} "
            f"--stage {pending[0]}")
    elif not packs:
        next_action = _action(
            "pack",
            "the workflow is approved; build offline platform drafts",
            f"python scripts/platform_delivery.py pack --package "
            f"{project_ref}/receipts/graphic-package.json --platforms x,wechat_article")
    else:
        next_action = _action(
            "human_delivery_review",
            "offline platform drafts exist; a human reviews and publishes them")

    return {
        "schema": STUDIO_SCHEMA,
        "project": slug,
        "account": account,
        "steps": {
            "bundle": None if not bundle else {
                "bundle_id": bundle.get("bundle_id"),
                "status": bundle.get("status"),
            },
            "handoff": bool(handoff),
            "graphic_input": graphic_input,
            "copy_review": None if not review else review.get("status"),
            "package": bool(package),
            "preview": bool(preview) and _current_preview(project_path, package),
            "workflow": stage_states,
            "packs": packs,
        },
        "next_action": next_action,
        "production_ready": False,
        "publish_authorized": False,
        "note": "read-only: the Studio never approves content, publishes, calls a "
                "provider or writes a receipt",
    }
