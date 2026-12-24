"""One read-only view over the existing GRAPHIC_TEXT chain.

The Studio is a composition surface, not a second producer: it reads the
artifacts the existing pipeline already writes (Bundle, handoff, copy review,
package, workflow contract, offline packs) and names the one next step. It never
approves content, never publishes, never calls a provider and never writes a
receipt.

Why it exists: the graphic chain has several real entry points (bundle_handoff,
make_content, graphic_package, workflow_gate, platform_delivery) and a separate
platform-specific delivery gate. A local preview is never an external handoff.
"""

from __future__ import annotations

import json
from hashlib import sha256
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


def _pack_step(root: Path, project: Path, package: Dict[str, Any]):
    """Only inspect or suggest an offline preview. Never dispatch or publish."""
    from contentops.platforms import graphic_specs
    from contentops.workflow import shared_copy
    from contentops.graphic import offline_receipts
    from contentops.graphic.package import check_source_snapshots

    target = package.get("platform")
    pid = target.get("platform_id") if isinstance(target, dict) else None
    if not isinstance(pid, str) or pid not in graphic_specs.platform_ids():
        return [], _action("repair_package", "graphic package has no supported target", None,
                           ["GRAPHIC_PACKAGE_PLATFORM"])
    package_file = shared_copy.inside(project, PACKAGE)
    # This directory keeps a previous package's preview intact. A file name
    # or an unrelated JSON under shared-graphic/ is not a review receipt.
    path = project.as_posix()
    shared = package.get("shared_copy") or (project / shared_copy.GRAPHIC_RECORD).exists()
    if shared:
        if pid not in offline_receipts.SUPPORTED:
            return [], _action("native_editorial_review",
                               "shared-copy exports do not target X; use the native X editorial route")
        try:
            shared_copy.verify_package(root, project, package)
            check_source_snapshots(project, root)
            offline_receipts.verify_images(root, project, package)
        except (KeyError, OSError, ValueError, RuntimeError):
            return [], _action("repair_package", "shared-copy source, approval or assets have changed")
        packs_dir = shared_copy.inside(project, PACKS)
        for batch in sorted(packs_dir.glob("*")):
            if not re.fullmatch(r"[0-9a-f]{24}", batch.name) or not batch.is_dir() or batch.is_symlink():
                continue
            try:
                offline_receipts.verify(root, project, batch.name, [pid])
            except (KeyError, OSError, ValueError, RuntimeError):
                continue
            return [pid], _action("human_delivery_review",
                                  "open the verified offline target draft; no external handoff is authorized")
        return [], _action("pack", "build the target's offline author-review draft",
                           f'python scripts/graphic_offline.py --project "{path}" --platform {pid}')
    from contentops.platforms import multichannel as mc
    # Reuse the offline producer's projection; do not invent a parallel format
    # parser or accept its process exit code as proof a draft still exists.
    try:
        draft_info = package.get("draft") or {}
        source = shared_copy.inside(project, draft_info.get("path") or "")
        if sha256(source.read_bytes()).hexdigest() != draft_info.get("sha256"):
            raise ValueError("source drift")
        check_source_snapshots(project, root)
        offline_receipts.verify_images(root, project, package)
        draft, validation, receipt = mc.build_all(
            {**package, "_package_root": str(project)},
            {"account_slug": str(package.get("account") or "explorer")}, [pid])[0]
        if not validation.ok:
            raise ValueError("invalid local projection")
    except (KeyError, OSError, ValueError, RuntimeError):
        return [], _action("repair_package", "the current draft, evidence, assets or local projection is invalid")
    key = sha256(package_file.read_bytes()).hexdigest()
    out_dir = shared_copy.inside(project, Path("receipts") / "studio-preview" / key)
    if (_read_json(shared_copy.inside(out_dir, f"{pid}.draft.json")) == draft.as_dict()
            and _read_json(shared_copy.inside(out_dir, f"{pid}.receipt.json")) == receipt):
        return [pid], _action("human_delivery_review",
                              "open the matching local preview; platform delivery remains separately gated")
    return [], _action("pack", "build the selected target's local preview (never dispatch)",
                       f'python scripts/platform_delivery.py pack --package "{package_file.as_posix()}" '
                       f'--platforms {pid} --out "{out_dir.as_posix()}"')


def status(repo_root: Optional[Path] = None,
           project: Optional[Path] = None) -> Dict[str, Any]:
    """Read the chain's artifacts and return the single next step."""
    root = _root(repo_root)
    project_path = Path(project) if project else root / "projects"
    slug = project_path.name
    bundle = _read_json(project_path / "bundle.json")
    handoff = _read_json(project_path / HANDOFF)
    handoff_error = None
    if handoff:
        from contentops.content_kernel.handoff import HandoffError, verify_bundle_unchanged
        try:
            # The signed source may be repository-scoped rather than a copy in
            # this project. A local lookalike must never mask a changed source.
            bundle = verify_bundle_unchanged(handoff, repo_root=root, project_dir=project_path)
        except HandoffError as exc:
            handoff_error = exc.code
    graphic_input = (project_path / GRAPHIC_INPUT).is_file()
    review = _read_json(project_path / REVIEW)
    package = _read_json(project_path / PACKAGE)
    preview = (project_path / PREVIEW).is_file()
    workflow = _read_json(project_path / "workflow.json")
    packs = []
    stages = (workflow or {}).get("stages") or []
    stage_states = [{"id": str(stage.get("id")),
                     "status": str(stage.get("status") or "pending")}
                    for stage in stages if isinstance(stage, dict)]
    pending = [stage["id"] for stage in stage_states if stage["status"] != "approved"]
    account = str((workflow or {}).get("account") or "<account>")
    project_ref = project_path.as_posix()

    if handoff_error:
        next_action = _action("repair_handoff", "the GRAPHIC_TEXT handoff is not bound to the current source Bundle",
                              None, [handoff_error])
    elif not bundle:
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
    elif not stage_states:
        next_action = _action("repair_workflow", "the graphic package has no staged workflow to review",
                              None, ["GRAPHIC_WORKFLOW"])
    else:
        packs, next_action = _pack_step(root, project_path, package)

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
            "preview": preview,
            "workflow": stage_states,
            "packs": packs,
        },
        "next_action": next_action,
        "production_ready": False,
        "publish_authorized": False,
        "note": "read-only: the Studio never approves content, publishes, calls a "
                "provider or writes a receipt",
    }
