"""M5 Content Bundle handoff stage (Issue #140 slice).

Bind a project to a Strategy Content Bundle before any media work. The stage
keeps its historical inputs, blocker reasons, exception type and handoff
receipt output. Dependencies are injected by the compatibility facade so its
runtime monkeypatch seams resolve at call time; this module owns no CLI, no
second Bundle model and no production or publication approval.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict


def stage_bundle(
    project: Path,
    config: Dict[str, Any],
    *,
    repo_root: Path,
    blocked_error: type[Exception],
    video_format: str,
    load_bundle: Callable[[Path], Dict[str, Any]],
    build_handoff: Callable[..., Dict[str, Any]],
    write_handoff: Callable[[Path, Dict[str, Any]], Path],
    handoff_error: type[Exception],
) -> Dict[str, Any]:
    """Bind this project to a Strategy Content Bundle before any media work.

    Optional: a project without ``content_bundle`` keeps the historical path.
    When configured, an invalid Bundle or source mapping blocks the run rather
    than producing media that cannot be traced back to the Bundle.
    """
    declared = config.get("content_bundle")
    if declared is None:
        return {"state": "NOT_CONFIGURED"}
    if not isinstance(declared, dict):
        raise blocked_error("content_bundle must be a mapping")
    path = declared.get("path")
    account = declared.get("account")
    source_map = declared.get("source_map")
    if not path or not account or not isinstance(source_map, dict) or not source_map:
        raise blocked_error("content_bundle requires path, account and source_map")

    bundle_path = Path(str(path))
    if not bundle_path.is_absolute():
        local = (project / bundle_path).resolve()
        bundle_path = local if local.is_file() else (repo_root / bundle_path).resolve()
    try:
        bundle = load_bundle(bundle_path)
        handoff = build_handoff(
            bundle, str(account), video_format,
            project_slug=project.name,
            source_map={str(key): str(value) for key, value in source_map.items()},
            bundle_path=bundle_path,
            repo_root=repo_root,
            project_dir=project,
            platform_id=declared.get("platform"),
            registry_root=repo_root,
            host_capability=str(declared.get("host_capability") or "UNVERIFIED"),
        )
        # A handoff blocker means this plan may not proceed to production: an
        # unavailable delivery platform would produce media that cannot be handed
        # off. Fail closed here, before a blocked handoff is written and before
        # any source/media/narration work runs. GRAPHIC_TEXT keeps its separate
        # READY_FOR_MANUAL_PACKAGE contract because this stage only builds VIDEO.
        if handoff["blockers"]:
            raise blocked_error(
                "bundle handoff blockers: " + ", ".join(handoff["blockers"]))
        written = write_handoff(project, handoff)
    except handoff_error as exc:
        raise blocked_error(f"{exc.code}: {exc.detail}") from None

    # write_handoff resolves the project dir, and on Windows an 8.3 alias
    # (C:\Users\RUNNER~1\...) expands there while the caller's `project` keeps
    # the short spelling; a raw relative_to raises ValueError. os.path.normpath
    # does not expand such aliases (it is lexical only), so both sides are
    # resolved before comparing — the same policy contentops.media_paths
    # documents for runner temp directories.
    handoff_receipt = written.resolve().relative_to(
        Path(project).resolve()).as_posix()
    return {
        "state": handoff["state"],
        "bundle_id": handoff["bundle_id"],
        "bundle_sha256": handoff["bundle_sha256"],
        "handoff": handoff_receipt,
        "blockers": handoff["blockers"],
    }
