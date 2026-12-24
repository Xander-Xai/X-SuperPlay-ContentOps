"""M5 human-review receipt stage (Issue #140 slice).

The stage records automated QC context and a pending review receipt only. It
never approves production or publication; bundle changes revoke prior review.
"""

from __future__ import annotations

import hashlib
import json
import re

from pathlib import Path
from typing import Any, Callable, Dict, Optional

from contentops.paths import relative_label


def delivery_context(project: Path, root: Path) -> dict | None:
    """Re-read the portable identity of the episode, account and actual Bundle.

    No named account, invalid/missing declared bundle, or an unbound old
    production is never evidence for a platform handoff. No external calls.
    """
    import yaml
    from contentops.content_kernel.handoff import handoff_filename, verify_bundle_unchanged
    from contentops.workflow.copy_review import film_fingerprint

    def sha(path: Path):
        return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None

    try:
        config = project / "project.yaml"
        data = yaml.safe_load(config.read_text(encoding="utf-8"))
        account = data.get("account_slug")
        if not isinstance(account, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", account):
            return None
        dna = sha(root / "config" / "accounts" / (account + ".json"))
        if not dna:
            return None
        bundle = None
        if data.get("content_bundle") is not None:
            handoff = json.loads((project / "receipts" / handoff_filename("VIDEO")).read_text(encoding="utf-8"))
            verify_bundle_unchanged(handoff, repo_root=root, project_dir=project)
            if not handoff.get("bundle_id") or not handoff.get("bundle_sha256"):
                return None
            bundle = {"id": handoff["bundle_id"], "sha256": handoff["bundle_sha256"]}
        authority = {p: sha(project / p) for p in (
            "00_brief/brief.json", "00_brief/evidence-pack.json", "00_brief/source-permissions.json",
            "sources/assets.json", "sources/source-refs.json", "script/asset-map.json",
            "script/storyboard.json")}
        slot = None
        from contentops.platforms.adaptation import is_video_slot_project
        if is_video_slot_project(project, data):
            from contentops.platforms.adaptation import video_slot_context
            slot = video_slot_context(project, root)
        return {"schema": "contentops.video-selection-context/v1", "account": account,
                **({"video_slot": slot} if slot is not None else {}),
                "account_dna_sha256": dna, "project_config_sha256": sha(config), "bundle": bundle,
                "film_source_sha256": film_fingerprint(project), "source_authority": authority}
    except (OSError, ValueError, TypeError, AttributeError, KeyError, yaml.YAMLError):
        return None


def platform_text_digest(project: Path) -> str | None:
    path = project / "script/platform-copy.json"
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def stage_review(
    project: Path,
    slug: str,
    qc: Dict[str, Any],
    bundle: Optional[Dict[str, Any]] = None,
    *,
    read_json_or_none: Callable[[Path], Any],
    write_json: Callable[[Path, Dict[str, Any]], None],
) -> Dict[str, Any]:
    """Write a pending human-review receipt bound to the current Bundle."""
    report = qc["report"]
    video_target = f"project://final/{slug}.mp4"
    video_sha = (report.get("graded_video_sha256")
                 if report.get("graded_target") == video_target else None)
    fails = [c["id"] for c in report.get("checks", []) if c.get("severity") == "FAIL"]
    warns = [c["id"] for c in report.get("checks", []) if c.get("severity") == "WARN"]
    bundle_id = (bundle or {}).get("bundle_id")
    bundle_sha = (bundle or {}).get("bundle_sha256")

    # A review is bound to the Bundle bytes it saw. If those bytes moved, the
    # old review is revoked rather than left standing next to fresh evidence.
    previous = read_json_or_none(project / "receipts" / "human-review.json")
    revoked = None
    if previous:
        reviewed = previous.get("reviewer") or previous.get("decision")
        bundle_changed = bundle_sha is not None and previous.get("bundle_sha256") != bundle_sha
        video_changed = previous.get("video_sha256") and (
            previous.get("video_target") != video_target or previous["video_sha256"] != video_sha)
        if reviewed and (bundle_changed or video_changed):
            revoked = previous

    voice_check = next((check for check in report.get("checks", [])
                        if check.get("id") == "voice_quality_declared"), {})
    voice_quality = (voice_check.get("voice_quality")
                     or voice_check.get("voice_provider") or "unknown")

    context = delivery_context(project, Path(__file__).resolve().parents[3])
    payload = {
        **({"final_identity": qc["final_identity"]} if qc.get("final_identity") else {}),
        "delivery_context": context,
        "platform_text_sha256": platform_text_digest(project),
        "project": relative_label(project),
        "video": f"{relative_label(project)}/final/{slug}.mp4",
        "video_target": video_target,
        "video_sha256": video_sha,
        "engine": "easel",
        "voice_quality": voice_quality,
        "bundle_id": bundle_id,
        "bundle_sha256": bundle_sha,
        "production_ready": False,
        "state": "PENDING_FOUNDER_REVIEW",
        "auto_qc_result": report.get("overall"),
        "auto_qc_checks": len(report.get("checks", [])),
        "auto_qc_fails": fails,
        "auto_qc_warns": warns,
        "reviewer": None,
        "reviewed_at": None,
        "scores": None,
        "decision": None,
        "note": "scores are null until a human fills them; this file is not an approval",
    }
    if revoked:
        payload["review_revoked_reason"] = (
            "BUNDLE_CHANGED" if bundle_sha is not None and revoked.get("bundle_sha256") != bundle_sha
            else "VIDEO_CHANGED_OR_UNBOUND")
        payload["revoked_review"] = {
            key: revoked.get(key)
            for key in ("reviewer", "reviewed_at", "decision", "bundle_sha256")
        }
    write_json(project / "receipts" / "human-review.json", payload)
    return payload
