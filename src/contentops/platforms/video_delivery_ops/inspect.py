"""Inspect current video delivery and publication without writing."""

from __future__ import annotations

import argparse
from pathlib import Path

from contentops.platforms import video_package

from .pack import DELIVERY_DIR, _load_or_pack, _stored_delivery, pack
from .record import _metric_windows, _publication_status
from .selection import (
    ROOT, DeliverySelectionError, _account_for, _apply_review_state, _production_selection,
    _project_yaml, _requested_targets, _selection_record,
)


_NEXT_ACTIONS = {
    "PREPARED": ("RESEARCH_AND_CREATOR_GRILL", "完成本槽证据研究、本人观点质询和签审后进入制作"),
    "PREPARED_EVIDENCE_REQUIRED": ("RECONCILE_SOURCE_EVIDENCE", "补真实证据或收窄并重新批准母 Brief"),
    "NEEDS_PRODUCTION": ("PRODUCE_STRICT", "经现有 make_content.py 正式制作当前目标并实际质检"),
    "AWAITING_VIDEO_REVIEW": ("REVIEW_CURRENT_VIDEO", "打开当前成片及接触表，具名填完整评分并明确批准或返工"),
    "NEEDS_LOCAL_PACK": ("PACK_CURRENT_VIDEO", "使用 video_deliver.py pack 生成当前唯一平台本地交付包"),
    "LOCAL_HANDOFF_READY": ("OPEN_NATIVE_EDITOR", "由本人核对当前本地包并手工操作平台编辑器；不自动发布"),
    "PLATFORM_REQUIREMENTS_BLOCKED": ("FIX_PLATFORM_REQUIREMENTS", "补本期平台文案、封面、分类或明确画幅要求"),
    "PUBLICATION_RECONCILE": ("RECONCILE_PUBLICATION", "先核对旧发布或未知外部结果，不重复投递"),
    "PUBLICATION_RECORDED": ("COLLECT_METRICS", "按既有同龄窗口整理真实平台指标；未取得保留未知"),
    "METRICS_REVIEW_AVAILABLE": ("REVIEW_METRIC_WINDOWS", "审查现有同龄指标及实际需求反馈，不推断未经验证的收益"),
    "BLOCKED": ("RESOLVE_CURRENT_BLOCKER", "核对当前项目/母源/文件/回执阻断，不沿用旧审批"),
}


def _status_step(row: dict, stage: str, reason: str = "") -> dict:
    action, detail = _NEXT_ACTIONS[stage]
    return {**row, "workflow_stage": stage, "next_action": {"action": action, "detail": detail},
            "next": detail, **({"reason": reason} if reason else {}),
            "publish_authorized": False, "production_ready": False}


def _inspect_locked(project: Path, args: argparse.Namespace, metrics_dir: Path | None = None) -> dict:
    """One read-only current verdict for CLI status, the mother index and ops brief."""
    row = {"schema": "contentops.video-current-status/v1", "project": project.name,
           "state": "BLOCKED", "local_handoff_ready": False, "video_review": "NOT_RUN"}
    from contentops.platforms.adaptation import is_video_slot_project, video_slot_context, AdaptationError
    try:
        data = _project_yaml(project)
        account = _account_for(project, data)
        row["account"] = account.get("slug")
        targets = _requested_targets(account, getattr(args,"platforms",""), data)
        row["platform_ids"] = targets
        if is_video_slot_project(project, data):
            context = video_slot_context(project, ROOT)
            if context["brief_evidence_state"] != "READY":
                return _status_step(row, "PREPARED_EVIDENCE_REQUIRED", "VIDEO_SLOT_EVIDENCE_REQUIRED")
            from contentops.platforms.adaptation import require_video_slot_inputs
            try:
                require_video_slot_inputs(project, ROOT)
            except AdaptationError as exc:
                return _status_step(row, "PREPARED", str(exc))
        video, selection = _production_selection(project)
        row.update(video_selection=selection, video_sha256=selection["sha256"])
        review = _apply_review_state(project, {"video_selection": selection})
        row.update(video_review=review["video_review"], review_evidence=review["review_evidence"])
        path = project / DELIVERY_DIR / "video-package.json"
        if path.is_file():
            raw = _selection_record(path, "STALE_VIDEO_PACKAGE: run pack again")
            package = _load_or_pack(project, args)
            stored = None
            try:
                stored = _stored_delivery(project, raw)
            except DeliverySelectionError as exc:
                if review["video_review"] == "APPROVED_CURRENT_VIDEO":
                    return _status_step(row, "NEEDS_LOCAL_PACK", str(exc))
            if stored is not None and raw == package:
                row.update(stored)
                row["schema"] = "contentops.video-current-status/v1"
                row["local_handoff_ready"] = stored["state"] == video_package.STATE_READY
                if not row["local_handoff_ready"]:
                    return _status_step(row, "AWAITING_VIDEO_REVIEW" if review["video_review"]!="APPROVED_CURRENT_VIDEO"
                                        else "PLATFORM_REQUIREMENTS_BLOCKED",
                                        review["review_evidence"]["reason"] if review["video_review"]!="APPROVED_CURRENT_VIDEO" else "PLATFORM_PACKAGE_BLOCKED")
                current_targets = []
                for entry in package["platforms"]:
                    pub = _publication_status(project, entry["platform_id"], stored)
                    windows = _metric_windows(project, pub, metrics_dir) if pub["state"].startswith("PUBLISHED_") else {
                        "state": "UNKNOWN", "windows": {key:"UNKNOWN" for key in ("T+24H","T+72H","T+7D")}}
                    step = ("METRICS_REVIEW_AVAILABLE" if windows["state"] == "OBSERVED" and pub["state"].startswith("PUBLISHED_")
                            else "PUBLICATION_RECORDED" if pub["state"].startswith("PUBLISHED_")
                            else "LOCAL_HANDOFF_READY" if pub["state"] == "NOT_RECORDED"
                            else "PUBLICATION_RECONCILE")
                    current_targets.append(_status_step({"platform_id": entry["platform_id"],
                                            "publication": pub, "metrics": windows,
                                            "local_handoff_ready": step == "LOCAL_HANDOFF_READY"}, step))
                row["targets"] = current_targets
                # One slot has one action. Legacy multi-target packages retain
                # one next action per target; no aggregate approval of another.
                if len(current_targets) == 1:
                    step = current_targets[0]["workflow_stage"]
                elif any(x["workflow_stage"]=="PUBLICATION_RECONCILE" for x in current_targets):
                    step = "PUBLICATION_RECONCILE"
                elif any(x["workflow_stage"]=="LOCAL_HANDOFF_READY" for x in current_targets):
                    step = "LOCAL_HANDOFF_READY"
                else:
                    step = "PUBLICATION_RECORDED"
                row["local_handoff_ready"] = step == "LOCAL_HANDOFF_READY"
                if step != "LOCAL_HANDOFF_READY":
                    row["state"] = step
                return _status_step(row, step)
        else:
            package = pack(project, argparse.Namespace(**{**vars(args), "command": "plan"}))
        # A local plan/current review is useful, but not a durable current pack.
        row.update({k:package[k] for k in ("thumbnails","media","video_selection","video_sha256",
                    "video_review","review_evidence","platforms","caption_source","thumbnail_evidence")
                    if k in package})
        if review["video_review"] != "APPROVED_CURRENT_VIDEO":
            return _status_step(row, "AWAITING_VIDEO_REVIEW", review["review_evidence"]["reason"])
        if package.get("state") == "BLOCKED":
            return _status_step(row, "PLATFORM_REQUIREMENTS_BLOCKED", "PLATFORM_PACKAGE_BLOCKED")
        row["state"] = "PACK_REQUIRED"
        return _status_step(row, "NEEDS_LOCAL_PACK", "VIDEO_PACK_REQUIRED: write the current reviewed local package")
    except DeliverySelectionError as exc:
        reason = str(exc)
        stage = ("AWAITING_VIDEO_REVIEW" if reason.startswith("VIDEO_REVIEW_REQUIRED")
                 else "NEEDS_PRODUCTION" if reason.startswith("VIDEO_SELECTION_REQUIRED") else "BLOCKED")
        return _status_step(row, stage, reason)
    except (AdaptationError, OSError, ValueError, TypeError, KeyError, AttributeError):
        return _status_step(row, "BLOCKED", "VIDEO_CURRENT_CONTEXT_INVALID")


def inspect_video_status(project: Path, *, platforms: str = "", variant: str | None = None,
                         tid: str = "", metrics_dir: Path | None = None) -> dict:
    """Public read-only query. Never builds thumbnails, packages or receipts."""
    from contentops.workflow.m5_transaction import packaging, VideoTransactionError
    project = Path(project).resolve()
    args = argparse.Namespace(command="status", platforms=platforms, variant=variant, tid=tid,
                              diagnostic_video="", thumbnails=False, horizontal=False)
    try:
        with packaging(project, write=False):
            return _inspect_locked(project, args, metrics_dir)
    except (OSError, VideoTransactionError) as exc:
        return _status_step({"project":project.name, "state":"BLOCKED",
                             "local_handoff_ready":False}, "BLOCKED", str(exc))
