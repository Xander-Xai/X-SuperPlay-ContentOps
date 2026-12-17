"""Validate a selected shared image result at a consumer's input boundary."""

from pathlib import Path
from typing import Any, Mapping


def validate_visual_task_input(project: Path, path: Path, item: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """Require current task provenance for new provider output, not for local charts.

    This is not rights, ALT, copy approval or an evidence grant. Existing
    consumer checks still apply after the task/slot/result is bound.
    """
    rel = Path(path).resolve()
    root = Path(project).resolve()
    reserved = any(rel.is_relative_to(root / p) for p in
                   ("assets/image-imports", "image-tasks"))
    binding = item.get("image_task")
    from contentops.media.image_execution import is_known_provider_asset, returned_asset
    if binding is None and not reserved:
        try:
            tracked = is_known_provider_asset(root, rel)
        except (OSError, RuntimeError, ValueError) as exc:
            raise ValueError(f"cannot establish local image provenance: {exc}") from exc
        if not tracked:
            return None
    if not isinstance(binding, Mapping):
        raise ValueError("a provider image needs an image_task task_id/image_id binding")
    task_id, image_id = binding.get("task_id"), binding.get("image_id")
    if not all(isinstance(v, str) and v.strip() for v in (task_id, image_id)):
        raise ValueError("image_task requires a task_id and image_id")
    try:
        result = returned_asset(root, task_id, image_id)
        if (root / result["path"]).resolve() != rel:
            raise ValueError("image path does not match the current result")
    except (ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:
        raise ValueError(f"cannot use shared image result: {exc}") from exc
    return result
