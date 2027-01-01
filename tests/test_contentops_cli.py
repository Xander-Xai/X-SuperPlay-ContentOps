#!/usr/bin/env python3
"""Tests for the unified creator guide CLI (scripts/contentops.py) and guides.

Covers the offline stage detector (`next`), the offline status summary
(`status`), read-only delegation (`matrix`, `ops`), the bilingual
getting-started guides, and CI manifest wiring.

Run standalone (no pytest): python tests/test_contentops_cli.py

All fixtures are throwaway temp directories. Offline, read-only, no secrets,
no network and no provider calls.
"""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from process_utils import hidden_run, python_executable  # noqa: E402
from contentops.publish import backfill  # noqa: E402
from contentops.workflow import copy_review, creator_grill, preresearch  # noqa: E402
import check_i18n  # noqa: E402

PYTHON = python_executable()
CLI = str(ROOT / "scripts" / "contentops.py")
HELP_CACHE: dict[str, str] = {}

VALID_GRILL = """# Creator POV Grill

## Q1 — 核心立场 / 反直觉判断（stance）
- **调研锚点**：测试夹具里的门禁顺序
- **问题**：你怎么看这条流水线？
- **我的回答**：我觉得先把门禁串起来比多写十个脚本更重要，顺序不能乱。

## Q2 — 真实经历 / 踩坑细节（experience）
- **调研锚点**：状态检查与回执
- **问题**：踩过什么坑？
- **我的回答**：我们之前跑流水线时漏了一个回执，结果整条链只能重来，所以现在先查状态再动手。

## Q3 — 取舍与劝退边界（tradeoff）
- **调研锚点**：自动化边界
- **问题**：什么时候劝退？
- **我的回答**：需要人判断的事情不要交给脚本，宁可停下来问清楚再继续。

## Q4 — 一句话金句 / 读者记忆点（emotion_or_hook）
- **调研锚点**：面向自媒体创作者
- **问题**：只能留一句怎么说？
- **我的回答**：让机器做检查，让真人做决定。
"""


def _run_cli(args: list[str], cwd: Path = ROOT):
    return hidden_run(
        [PYTHON, CLI, *args],
        cwd=str(cwd),
        timeout=120,
    )


def _assert_no_authorization(payload: dict) -> None:
    assert payload.get("production_ready") is False, payload
    assert payload.get("publish_authorized") is False, payload
    assert payload.get("auto_approved") is False, payload
    text = json.dumps(payload, ensure_ascii=False)
    assert '"production_ready": true' not in text
    assert '"publish_authorized": true' not in text


def _next_json(project: Path, track: str | None = None) -> dict:
    args = ["next", "--project", str(project), "--json"]
    if track:
        args += ["--track", track]
    proc = _run_cli(args)
    assert proc.returncode == 0, f"next failed: {proc.stdout}\n{proc.stderr}"
    data = json.loads(proc.stdout)
    _assert_no_authorization(data)
    return data


def _snapshot(root: Path) -> list[tuple]:
    entries = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_file():
            stat = path.stat()
            entries.append((rel, "file", stat.st_size, stat.st_mtime_ns, path.read_bytes()))
        else:
            entries.append((rel, "dir", None, None, b""))
    return entries


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _intent(pipeline: str) -> dict:
    return {
        "schema": preresearch.INTENT_SCHEMA,
        "account_id": "x-superplay-1024",
        "account_profile_version": "acc-x-superplay-1024@v3",
        "route_mode": "USER_TOPIC",
        "topic": "一次可复核的内容流水线演示",
        "target_pipeline": pipeline,
        "route_context": {"mode": "USER_TOPIC", "topic_origin": "USER_INPUT"},
        "created_at": "2026-12-29T00:00:00Z",
    }


def _write_research_artifacts(project: Path, pipeline: str) -> None:
    folder = project / "00_preresearch"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "content-intent.json").write_text(
        json.dumps(_intent(pipeline), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (folder / "project-reading.md").write_text(
        "# Reading\n\n## Files\n\n"
        "I read scripts/doctor.py, scripts/contentops.py and docs/RUNBOOK.md to "
        "understand the real entry points and gate behavior.\n\n"
        + "Additional verified context for the synthetic fixture. " * 6
        + "\n",
        encoding="utf-8",
    )
    (folder / "outline.md").write_text(
        "# Outline\n\n"
        "- point one with enough words to pass the minimum outline length gate\n"
        "- point two with enough words to pass the minimum outline length gate\n"
        "- point three with enough words to pass the minimum outline length gate\n",
        encoding="utf-8",
    )
    (folder / "evidence-list.json").write_text(
        json.dumps(
            {
                "schema": "contentops.precopy-research-evidence/v1",
                "items": [
                    {
                        "kind": "official",
                        "title": "Example official guide",
                        "url": "https://example.org/guide",
                        "excerpt": "synthetic fixture source",
                    }
                ],
                "single_source_limit": "One official guide only; not independently cross-checked.",
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (folder / "boundary.md").write_text(
        "# Boundary\n\nSynthetic fixture only. production_ready: false and "
        "publish_authorized: false for this research step.\n",
        encoding="utf-8",
    )


def _approve_research(project: Path) -> None:
    preresearch.approve(project, reviewer="Founder", opinion="Verified the sources")


def _confirm_grill(project: Path) -> None:
    (project / "00_preresearch" / "creator-grill.md").write_text(VALID_GRILL, encoding="utf-8")
    creator_grill.confirm_creator_grill(project, reviewer="Founder", opinion="Recorded answers")


def _approve_video_copy(project: Path) -> None:
    script = project / "script"
    script.mkdir(parents=True, exist_ok=True)
    (script / "master.md").write_text("# Master copy\n\nHello world.\n", encoding="utf-8")
    copy_review.decide(
        project,
        status_value="APPROVED",
        reviewer="Founder",
        opinion="Read the copy",
        reviewed_at="2026-12-29T00:00:00Z",
    )


def _write_graphic_copy(project: Path, platform: str = "zhihu",
                        content_id: str | None = None) -> dict:
    brief = {"platform": platform, "title": "测试标题", "account_slug": "x-superplay-1024"}
    if content_id:
        brief["content_id"] = content_id
    (project / "brief.json").write_text(
        json.dumps(brief, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (project / "article.md").write_text(
        "# 测试文章\n\n这是正文内容，用于测试图文交付审核指纹。\n",
        encoding="utf-8",
    )
    research = preresearch.check(project)
    copy_review.decide_delivery(
        project,
        status_value="APPROVED",
        reviewer="Founder",
        opinion="Read the article",
        reviewed_at="2026-12-29T00:00:00Z",
        research_sha256=research.get("artifacts_sha256"),
    )
    return copy_review.delivery_review_status(
        project, research_sha256=research.get("artifacts_sha256")
    )


def _prepared_graphic(project: Path, platform: str = "zhihu",
                      content_id: str | None = None) -> dict:
    _write_research_artifacts(project, "TEXT_ARTICLE")
    _approve_research(project)
    _confirm_grill(project)
    return _write_graphic_copy(project, platform=platform, content_id=content_id)


def _prepared_video(project: Path) -> None:
    _write_research_artifacts(project, "VIDEO")
    _approve_research(project)
    _confirm_grill(project)
    _approve_video_copy(project)


def _write_delivery_receipt(project: Path, gate: dict, *, platform: str = "zhihu",
                            account: str = "x-superplay-1024",
                            content_id: str | None = None,
                            relative: str | None = None,
                            **overrides) -> Path:
    prefix = "gzh" if platform == "wechat_article" else platform
    payload = {
        "schema": f"contentops.{prefix}-deliver/v1",
        "platform": platform,
        "status": "DRAFT_VERIFIED",
        "published": False,
        "publish_authorized": False,
        "production_ready": False,
        "account_slug": account,
        "content_id": content_id,
        "reviewed_semantic_sha256": gate.get("semantic_sha256"),
        "readback": {"ok": True},
        "readback_check": {"ok": True},
    }
    payload.update(overrides)
    rel = relative or (f"receipts/weibo-delivery-receipt.json" if platform == "weibo"
                       else f"{prefix}-delivery-receipt.json")
    path = project / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _write_backfill(project: Path, *, platform: str = "zhihu", content_id: str = "001",
                    path: Path | None = None, **overrides) -> Path:
    payload = {
        "schema": backfill.SCHEMA,
        "platform": platform,
        "content_id": content_id,
        "post_url": "https://zhuanlan.zhihu.com/p/123456789",
        "published_at": "2026-12-01T00:00:00Z",
        "confirmed_by": "Founder",
        "confirmed_at": "2026-12-01T00:00:00Z",
        "recorded_at": "2026-12-01T00:00:00Z",
        "status": backfill.STATUS_RECORDED,
    }
    payload.update(overrides)
    if path is None:
        path = project / "receipts" / "publish_backfill" / f"backfill-{platform}-{content_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _video_file(project: Path, data: bytes = b"\x00fake-mp4-bytes") -> Path:
    video = project / "final" / f"{project.name}.mp4"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(data)
    return video


def _write_produce_receipt(project: Path, video: Path, **overrides) -> Path:
    payload = {
        "schema": "contentops.produce-video/v1",
        "project": project.name,
        "mode": "STRICT",
        "state": "QC_PASSED",
        "rendered": True,
        "technical_qc": "PASS",
        "video": f"project://final/{video.name}",
        "video_sha256": _sha(video),
        "production_ready": False,
        "publish_authorized": False,
    }
    payload.update(overrides)
    path = project / "receipts" / "produce-video.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _write_qc_report(project: Path, video: Path, *, path: Path | None = None,
                     **overrides) -> Path:
    target = f"project://final/{video.name}"
    payload = {
        "schema": "contentops.qc-canonical/v1",
        "currency": "CURRENT",
        "project": project.name,
        "graded_target": target,
        "overall": "PASS",
        "checked_at": "2026-12-29T00:00:00Z",
        "graded_video_sha256": _sha(video),
        "checks": [
            {"id": "_video", "ok": True, "severity": "INFO", "path": target},
            {"id": "audio_present", "ok": True, "severity": "PASS"},
        ],
    }
    payload.update(overrides)
    if path is None:
        path = project / "receipts" / f"qc-report-{video.stem}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _write_human_review(project: Path, video: Path, **overrides) -> Path:
    payload = {
        "decision": "APPROVED",
        "state": "APPROVED",
        "production_ready": True,
        "reviewer": "Founder",
        "reviewed_at": "2026-12-29T00:00:00Z",
        "scores": {"clarity": 5},
        "video_target": f"project://final/{video.name}",
        "video_sha256": _sha(video),
    }
    payload.update(overrides)
    path = project / "receipts" / "human-review.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _write_v2_quality_evidence(project: Path, video: Path) -> dict:
    """A current quality-evidence bundle matching the canonical QC contract."""
    from contentops.workflow.m5_review_stage import current_quality_evidence
    target = f"project://final/{video.name}"
    digest = _sha(video)
    receipts = project / "receipts"
    receipts.mkdir(parents=True, exist_ok=True)
    sheet = receipts / "visual-contact-sheet.png"
    sheet.write_bytes(b"\x89PNG\r\n\x1a\ncontact-sheet-fixture")
    visual = {"video_sha256": digest, "status": "PASS",
              "contact_sheet_sha256": _sha(sheet),
              "summary": {"extraction_failures": 0}}
    visual_path = receipts / "visual-qc.json"
    visual_path.write_text(json.dumps(visual), encoding="utf-8")
    gate = {"schema": "contentops.visual-gate/v1", "state": "PASS",
            "video_sha256": digest,
            "contact_sheet": "project://receipts/visual-contact-sheet.png",
            "contact_sheet_sha256": _sha(sheet),
            "visual_qc_sha256": _sha(visual_path),
            "frame_sampling": "PASS", "frame_sampling_failures": 0}
    (receipts / "visual-gate.json").write_text(json.dumps(gate), encoding="utf-8")
    qc = {"schema": "contentops.qc-canonical/v1", "currency": "CURRENT",
          "project": project.name, "graded_target": target, "overall": "PASS",
          "graded_video_sha256": digest,
          "m5_checks": {"blocked": False, "audio_stream": True},
          "checks": [{"id": "_video", "ok": True, "severity": "INFO", "path": target},
                     {"id": "audio_present", "ok": True, "severity": "PASS"}]}
    (receipts / f"qc-report-{video.stem}.json").write_text(
        json.dumps(qc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    quality = current_quality_evidence(project, target, digest)
    assert quality is not None
    return quality


def _write_v2_produce_receipt(project: Path, video: Path, **overrides) -> Path:
    """Write the formal unified v2 receipt bound to the exact final bytes."""
    from contentops.workflow import m5_transaction
    target = f"project://final/{video.name}"
    digest = _sha(video)
    storyboard = project / "work" / "v2-storyboard.json"
    storyboard.parent.mkdir(parents=True, exist_ok=True)
    storyboard.write_text(
        json.dumps({"shots": [{"id": "s1", "start": 0.0, "end": 3.0}]}),
        encoding="utf-8")
    identity = m5_transaction.final_identity(project, video.stem, {
        "compose_attempt": {
            "engine": "hyperframes", "composer_state": "CURRENT_ATTEMPT_FILE",
            "run_id": "a" * 32, "returncode": 0, "promotion": "PROMOTED",
            "output_sha256": digest,
            "storyboard_sha256": _sha(storyboard),
            "storyboard_path": "work/v2-storyboard.json",
            "composition_inputs_sha256": "b" * 64,
        }})
    quality = _write_v2_quality_evidence(project, video)
    payload = {
        "schema": "contentops.produce-video/v2",
        "state": "QC_PASSED", "rendered": True, "mode": "STRICT",
        "engine": "hyperframes", "project": project.name, "slug": video.stem,
        "preview": False, "video": target, "video_sha256": digest,
        "final_identity": identity, "quality_evidence": quality,
        "production_ready": False, "publish_authorized": False,
    }
    payload.update(overrides)
    path = project / "receipts" / "produce-video.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return path


SUBSCRIPT_SCRIPTS = {"preresearch.py", "creator_grill.py", "make_content.py"}


def _script_help(script_name: str, subcommand: str = "") -> str:
    key = f"{script_name}:{subcommand}"
    if key not in HELP_CACHE:
        command = [PYTHON, str(ROOT / "scripts" / script_name)]
        if subcommand:
            command.append(subcommand)
        command.append("--help")
        proc = hidden_run(command, cwd=str(ROOT), timeout=120)
        assert proc.returncode == 0, (script_name, subcommand, proc.stdout, proc.stderr)
        HELP_CACHE[key] = proc.stdout + proc.stderr
    return HELP_CACHE[key]


class NextStageTests(unittest.TestCase):
    def test_stage1_blank_project_points_to_preresearch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "blank"
            project.mkdir()
            data = _next_json(project)
            self.assertEqual(data["stage"], "precopy-research")
            self.assertEqual(data["gate"], "precopy-research")
            self.assertEqual(data["state"], "NOT_STARTED")
            self.assertIn("preresearch.py", data["next_command"])
            self.assertIn("init", data["next_command"])
            self.assertIn("precopy-research", data["missing_gates"])
            self.assertTrue(data["read_only"])
            self.assertEqual(data["track"], "unknown")

    def test_stage2_research_approved_but_grill_missing_or_unsigned(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "research"
            project.mkdir()
            _write_research_artifacts(project, "VIDEO")

            # Artifacts complete but unsigned: still stage 1, points at approve.
            data = _next_json(project)
            self.assertEqual(data["stage"], "precopy-research")
            self.assertEqual(data["state"], "AWAITING_APPROVAL")
            self.assertIn("preresearch.py", data["next_command"])
            self.assertIn("approve", data["next_command"])

            _approve_research(project)
            data = _next_json(project)
            self.assertEqual(data["track"], "video")
            self.assertEqual(data["stage"], "creator-grill")
            self.assertEqual(data["state"], "MISSING")
            self.assertIn("creator_grill.py", data["next_command"])
            self.assertNotIn("precopy-research", data["missing_gates"])
            self.assertIn("creator-grill", data["missing_gates"])

            # Unsigned grill file still blocks and points at confirm.
            (project / "00_preresearch" / "creator-grill.md").write_text(VALID_GRILL, encoding="utf-8")
            data = _next_json(project)
            self.assertEqual(data["stage"], "creator-grill")
            self.assertEqual(data["state"], "UNSIGNED")
            self.assertIn("creator_grill.py", data["next_command"])
            self.assertIn("confirm", data["next_command"])

            _confirm_grill(project)
            data = _next_json(project)
            self.assertEqual(data["stage"], "copy-review")
            self.assertIn("copy_review.py", data["next_command"])

    def test_graphic_project_goes_grill_to_delivery_review_to_offline_preflight(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "graphic"
            project.mkdir()
            _write_research_artifacts(project, "TEXT_ARTICLE")
            _approve_research(project)
            _confirm_grill(project)
            data = _next_json(project)
            self.assertEqual(data["track"], "graphic")
            self.assertEqual(data["stage"], "copy-review")
            self.assertIn("copy_review.py", data["next_command"])
            self.assertIn("--delivery", data["next_command"])

            _write_graphic_copy(project, platform="zhihu")
            data = _next_json(project)
            self.assertEqual(data["stage"], "delivery")
            self.assertIn("zhihu_deliver.py", data["next_command"])
            self.assertIn("delivery", data["missing_gates"])
            # The default next command is the offline preflight; draft execution
            # is an external write that needs explicit prior authorization.
            self.assertNotIn("--execute", data["next_command"])
            for command in data["next_commands"]:
                self.assertNotIn("--execute", command)
            self.assertNotIn("--execute", json.dumps(data, ensure_ascii=False))
            self.assertFalse(data["checks"]["delivery"]["ok"])

    def test_delivery_receipt_moves_graphic_to_publish_backfill_and_ops(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "graphic-ops"
            project.mkdir()
            gate = _prepared_graphic(project, platform="zhihu")
            _write_delivery_receipt(project, gate, platform="zhihu")
            data = _next_json(project)
            self.assertEqual(data["stage"], "publish-backfill")
            self.assertIn("publish_backfill.py", data["next_command"])
            self.assertIn("--record", data["next_command"])
            self.assertNotIn("delivery", data["missing_gates"])
            self.assertTrue(data["checks"]["delivery"]["ok"])

            _write_backfill(project, platform="zhihu", content_id="001")
            data = _next_json(project)
            self.assertEqual(data["stage"], "ops-review")
            self.assertIn("ops_brief.py", data["next_command"])
            self.assertTrue(any("dual_draft_view.py" in c for c in data["next_commands"]))
            self.assertEqual(data["missing_gates"], [])
            self.assertTrue(data["checks"]["publish_backfill"]["ok"])

    def test_empty_failed_stale_or_mismatched_delivery_receipts_do_not_advance(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "graphic-invalid-delivery"
            project.mkdir()
            gate = _prepared_graphic(project, platform="zhihu")
            receipt = project / "receipts" / "zhihu-delivery-receipt.json"
            receipt.parent.mkdir(parents=True, exist_ok=True)

            # The exact reported reproduction: an empty JSON object is not a handoff.
            receipt.write_text("{}\n", encoding="utf-8")
            data = _next_json(project)
            self.assertEqual(data["stage"], "delivery")
            self.assertNotIn("publish-backfill", data["stage"])
            self.assertNotIn("operations", data["stage"])
            self.assertFalse(data["checks"]["delivery"]["ok"])
            self.assertIn("zhihu_deliver.py", data["next_command"])
            self.assertNotIn("--execute", json.dumps(data, ensure_ascii=False))

            invalid_payloads = [
                ("failed", {"status": "BLOCKED", "schema": "contentops.zhihu-deliver/v1",
                            "platform": "zhihu", "account_slug": "x-superplay-1024",
                            "published": False, "publish_authorized": False}),
                ("preview", {"status": "DRY_RUN_READY", "schema": "contentops.zhihu-deliver/v1",
                             "platform": "zhihu", "account_slug": "x-superplay-1024",
                             "published": False, "publish_authorized": False}),
                ("published", {"status": "DRAFT_VERIFIED", "schema": "contentops.zhihu-deliver/v1",
                               "platform": "zhihu", "account_slug": "x-superplay-1024",
                               "published": True, "publish_authorized": False,
                               "reviewed_semantic_sha256": gate["semantic_sha256"],
                               "readback": {"ok": True}, "readback_check": {"ok": True}}),
                ("publish_authorized", {"status": "DRAFT_VERIFIED", "schema": "contentops.zhihu-deliver/v1",
                                        "platform": "zhihu", "account_slug": "x-superplay-1024",
                                        "published": False, "publish_authorized": True,
                                        "reviewed_semantic_sha256": gate["semantic_sha256"],
                                        "readback": {"ok": True}, "readback_check": {"ok": True}}),
                ("stale_copy", {"status": "DRAFT_VERIFIED", "schema": "contentops.zhihu-deliver/v1",
                                "platform": "zhihu", "account_slug": "x-superplay-1024",
                                "published": False, "publish_authorized": False,
                                "reviewed_semantic_sha256": "0" * 64,
                                "readback": {"ok": True}, "readback_check": {"ok": True}}),
                ("wrong_platform", {"status": "DRAFT_VERIFIED", "schema": "contentops.zhihu-deliver/v1",
                                    "platform": "csdn", "account_slug": "x-superplay-1024",
                                    "published": False, "publish_authorized": False,
                                    "reviewed_semantic_sha256": gate["semantic_sha256"],
                                    "readback": {"ok": True}, "readback_check": {"ok": True}}),
                ("wrong_account", {"status": "DRAFT_VERIFIED", "schema": "contentops.zhihu-deliver/v1",
                                   "platform": "zhihu", "account_slug": "someone-else",
                                   "published": False, "publish_authorized": False,
                                   "reviewed_semantic_sha256": gate["semantic_sha256"],
                                   "readback": {"ok": True}, "readback_check": {"ok": True}}),
            ]
            for label, payload in invalid_payloads:
                with self.subTest(label=label):
                    receipt.write_text(json.dumps(payload, ensure_ascii=False) + "\n",
                                       encoding="utf-8")
                    data = _next_json(project)
                    self.assertEqual(data["stage"], "delivery", label)
                    self.assertFalse(data["checks"]["delivery"]["ok"], label)
                    self.assertNotIn("--execute", json.dumps(data, ensure_ascii=False), label)

            # A valid handoff at the canonical path does advance.
            receipt.unlink()
            _write_delivery_receipt(project, gate, platform="zhihu")
            data = _next_json(project)
            self.assertEqual(data["stage"], "publish-backfill")

        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "graphic-content-scope"
            project.mkdir()
            gate = _prepared_graphic(project, platform="zhihu", content_id="post-001")
            _write_delivery_receipt(project, gate, platform="zhihu", content_id="post-999")
            data = _next_json(project)
            self.assertEqual(data["stage"], "delivery")
            self.assertFalse(data["checks"]["delivery"]["ok"])

    def test_empty_or_invalid_backfill_receipts_do_not_advance_ops(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "graphic-bad-backfill"
            project.mkdir()
            gate = _prepared_graphic(project, platform="zhihu")
            _write_delivery_receipt(project, gate, platform="zhihu")
            data = _next_json(project)
            self.assertEqual(data["stage"], "publish-backfill")

            # The exact reported reproduction: a non-canonical empty file must not count.
            (project / "receipts" / "publish-backfill-empty.json").write_text(
                "{}\n", encoding="utf-8")
            data = _next_json(project)
            self.assertEqual(data["stage"], "publish-backfill")
            self.assertFalse(data["checks"]["publish_backfill"]["ok"])
            self.assertIn("publish_backfill.py", data["next_command"])

            canonical_empty = project / "receipts" / "publish_backfill" / "backfill-empty.json"
            canonical_empty.parent.mkdir(parents=True, exist_ok=True)
            canonical_empty.write_text("{}\n", encoding="utf-8")
            data = _next_json(project)
            self.assertEqual(data["stage"], "publish-backfill")
            self.assertFalse(data["checks"]["publish_backfill"]["ok"])

            invalid_backfills = [
                ("missing_url", {"schema": backfill.SCHEMA, "platform": "zhihu",
                                 "content_id": "001", "published_at": "2026-12-01T00:00:00Z",
                                 "confirmed_by": "Founder", "status": backfill.STATUS_RECORDED}),
                ("bad_url", {"schema": backfill.SCHEMA, "platform": "zhihu", "content_id": "001",
                             "post_url": "https://example.org/not-zhihu",
                             "published_at": "2026-12-01T00:00:00Z",
                             "confirmed_by": "Founder", "status": backfill.STATUS_RECORDED}),
                ("future", {"schema": backfill.SCHEMA, "platform": "zhihu", "content_id": "001",
                            "post_url": "https://zhuanlan.zhihu.com/p/123456789",
                            "published_at": "2099-01-01T00:00:00Z",
                            "confirmed_by": "Founder", "status": backfill.STATUS_RECORDED}),
                ("failed_readback", {"schema": backfill.SCHEMA, "platform": "zhihu",
                                     "content_id": "001",
                                     "post_url": "https://zhuanlan.zhihu.com/p/123456789",
                                     "published_at": "2026-12-01T00:00:00Z",
                                     "confirmed_by": "Founder",
                                     "status": backfill.STATUS_RECORDED,
                                     "readback": {"status": "FAILED",
                                                  "method": "MANUAL_INSPECT",
                                                  "checked_at": "2026-12-02T00:00:00Z",
                                                  "note": "post missing"}}),
                ("verified_without_readback", {
                    "schema": backfill.SCHEMA, "platform": "zhihu", "content_id": "001",
                    "post_url": "https://zhuanlan.zhihu.com/p/123456789",
                    "published_at": "2026-12-01T00:00:00Z",
                    "confirmed_by": "Founder", "status": backfill.STATUS_VERIFIED}),
                ("wrong_platform", {"schema": backfill.SCHEMA, "platform": "csdn",
                                    "content_id": "001",
                                    "post_url": "https://blog.csdn.net/someone/article/details/123",
                                    "published_at": "2026-12-01T00:00:00Z",
                                    "confirmed_by": "Founder",
                                    "status": backfill.STATUS_RECORDED}),
                ("unknown_status", {"schema": backfill.SCHEMA, "platform": "zhihu",
                                    "content_id": "001",
                                    "post_url": "https://zhuanlan.zhihu.com/p/123456789",
                                    "published_at": "2026-12-01T00:00:00Z",
                                    "confirmed_by": "Founder", "status": "DRAFT"}),
            ]
            for label, payload in invalid_backfills:
                with self.subTest(label=label):
                    canonical_empty.write_text(
                        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                    )
                    data = _next_json(project)
                    self.assertEqual(data["stage"], "publish-backfill", label)
                    self.assertFalse(data["checks"]["publish_backfill"]["ok"], label)

            canonical_empty.unlink()
            _write_backfill(project, platform="zhihu", content_id="001")
            data = _next_json(project)
            self.assertEqual(data["stage"], "ops-review")
            self.assertTrue(data["checks"]["publish_backfill"]["ok"])

        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "graphic-backfill-scope"
            project.mkdir()
            gate = _prepared_graphic(project, platform="zhihu", content_id="post-001")
            _write_delivery_receipt(project, gate, platform="zhihu", content_id="post-001")
            _write_backfill(project, platform="zhihu", content_id="post-999")
            data = _next_json(project)
            self.assertEqual(data["stage"], "publish-backfill")
            self.assertFalse(data["checks"]["publish_backfill"]["ok"])

    def test_video_production_qc_and_review_require_bound_current_receipts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "video"
            project.mkdir()
            _prepared_video(project)

            data = _next_json(project)
            self.assertEqual(data["stage"], "produce")
            self.assertIn("make_content.py", data["next_command"])

            video = _video_file(project)

            # A final file alone or an empty production receipt is not production.
            data = _next_json(project)
            self.assertEqual(data["stage"], "produce")
            self.assertFalse(data["checks"]["production"]["ok"])

            (project / "receipts" / "produce-video.json").write_text(
                "{}\n", encoding="utf-8")
            data = _next_json(project)
            self.assertEqual(data["stage"], "produce")
            self.assertFalse(data["checks"]["production"]["ok"])

            _write_produce_receipt(project, video, state="BLOCKED", rendered=False)
            data = _next_json(project)
            self.assertEqual(data["stage"], "produce")
            self.assertFalse(data["checks"]["production"]["ok"])

            _write_produce_receipt(project, video, mode="AUTO")
            data = _next_json(project)
            self.assertEqual(data["stage"], "produce")
            self.assertFalse(data["checks"]["production"]["ok"])

            _write_produce_receipt(project, video, video_sha256="0" * 64)
            data = _next_json(project)
            self.assertEqual(data["stage"], "produce")
            self.assertFalse(data["checks"]["production"]["ok"])

            _write_produce_receipt(project, video)
            data = _next_json(project)
            self.assertEqual(data["stage"], "qc")
            self.assertIn("qc_video.py", data["next_command"])
            self.assertFalse(data["checks"]["qc"]["ok"])

            # A historical bare {"overall":"PASS"} receipt cannot bind current bytes.
            (project / "receipts" / "qc-report.json").write_text(
                json.dumps({"overall": "PASS", "checks": []}) + "\n", encoding="utf-8")
            data = _next_json(project)
            self.assertEqual(data["stage"], "qc")
            self.assertFalse(data["checks"]["qc"]["ok"])

            # Wrong target, stale bytes, failed and non-current receipts are all refused.
            _write_qc_report(project, video, graded_target="project://final/other.mp4")
            data = _next_json(project)
            self.assertEqual(data["stage"], "qc")

            _write_qc_report(project, video, graded_video_sha256="0" * 64)
            data = _next_json(project)
            self.assertEqual(data["stage"], "qc")

            _write_qc_report(project, video, overall="FAIL")
            data = _next_json(project)
            self.assertEqual(data["stage"], "qc")

            _write_qc_report(project, video, currency="NON_CURRENT_DIAGNOSTIC")
            data = _next_json(project)
            self.assertEqual(data["stage"], "qc")

            (project / "receipts" / "qc-report.json").unlink()
            _write_qc_report(project, video)
            data = _next_json(project)
            self.assertEqual(data["stage"], "human-review")
            self.assertTrue(data["checks"]["qc"]["ok"])
            rendered = json.dumps(data, ensure_ascii=False)
            self.assertIn("human-review.json", rendered)
            self.assertIn("qc_visual.py", rendered)

            # Bare approval, wrong video binding, future time, missing scores and
            # bogus quality evidence all remain unreviewed.
            review_path = project / "receipts" / "human-review.json"
            invalid_reviews = [
                ("bare", {"decision": "APPROVE", "reviewer": "Founder"}),
                ("wrong_sha", {
                    "decision": "APPROVED", "state": "APPROVED", "production_ready": True,
                    "reviewer": "Founder", "reviewed_at": "2026-12-29T00:00:00Z",
                    "scores": {"clarity": 5},
                    "video_target": f"project://final/{video.name}",
                    "video_sha256": "0" * 64}),
                ("future", {
                    "decision": "APPROVED", "state": "APPROVED", "production_ready": True,
                    "reviewer": "Founder", "reviewed_at": "2099-01-01T00:00:00Z",
                    "scores": {"clarity": 5},
                    "video_target": f"project://final/{video.name}",
                    "video_sha256": _sha(video)}),
                ("unscored", {
                    "decision": "APPROVED", "state": "APPROVED", "production_ready": True,
                    "reviewer": "Founder", "reviewed_at": "2026-12-29T00:00:00Z",
                    "scores": None,
                    "video_target": f"project://final/{video.name}",
                    "video_sha256": _sha(video)}),
                ("stale_quality_evidence", {
                    "decision": "APPROVED", "state": "APPROVED", "production_ready": True,
                    "reviewer": "Founder", "reviewed_at": "2026-12-29T00:00:00Z",
                    "scores": {"clarity": 5},
                    "video_target": f"project://final/{video.name}",
                    "video_sha256": _sha(video),
                    "quality_evidence": {"video_sha256": "0" * 64}}),
            ]
            for label, payload in invalid_reviews:
                with self.subTest(label=label):
                    review_path.write_text(
                        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                    )
                    data = _next_json(project)
                    self.assertEqual(data["stage"], "human-review", label)
                    self.assertFalse(data["checks"]["human_review"]["ok"], label)

            _write_human_review(project, video)
            data = _next_json(project)
            self.assertEqual(data["stage"], "publish-backfill")
            self.assertIn("publish_backfill.py", data["next_command"])
            self.assertTrue(data["checks"]["human_review"]["ok"])

            _write_backfill(project, platform="zhihu", content_id="001")
            data = _next_json(project)
            self.assertEqual(data["stage"], "ops-review")
            self.assertTrue(data["checks"]["publish_backfill"]["ok"])

            # Replacing the final bytes invalidates both production and review binding.
            video.write_bytes(b"\x00different-mp4-bytes")
            data = _next_json(project)
            self.assertNotIn(data["stage"], {"publish-backfill", "ops-review"})
            self.assertIn("produce", data["missing_gates"])

    def test_v2_produce_receipt_advances_next_and_rejects_tamper(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "video-v2"
            project.mkdir()
            _prepared_video(project)
            video = _video_file(project)
            _write_v2_produce_receipt(project, video)

            # A valid v2 receipt plus its canonical QC report reaches human review
            # without prompting a re-run of the retired M5 producer.
            data = _next_json(project)
            self.assertEqual(data["stage"], "human-review")
            self.assertTrue(data["checks"]["production"]["ok"], data)
            self.assertTrue(data["checks"]["qc"]["ok"], data)

            # Tampered bytes or receipt bindings are refused, never accepted.
            original = video.read_bytes()
            video.write_bytes(original + b"x")
            broken = _next_json(project)
            self.assertFalse(broken["checks"]["production"]["ok"], broken)
            self.assertIn("produce", broken["missing_gates"])
            video.write_bytes(original)
            self.assertTrue(_next_json(project)["checks"]["production"]["ok"])

            _write_v2_produce_receipt(project, video, video_sha256="0" * 64)
            self.assertFalse(_next_json(project)["checks"]["production"]["ok"])

            # Missing/stale quality evidence, final identity or a preview
            # receipt is not production.
            _write_v2_produce_receipt(project, video)
            _write_v2_produce_receipt(
                project, video, quality_evidence={"video_sha256": "0" * 64})
            self.assertFalse(_next_json(project)["checks"]["production"]["ok"])
            _write_v2_produce_receipt(project, video, final_identity=None)
            self.assertFalse(_next_json(project)["checks"]["production"]["ok"])
            _write_v2_produce_receipt(project, video, preview=True)
            self.assertFalse(_next_json(project)["checks"]["production"]["ok"])

            # A storyboard change breaks the bound final identity.
            _write_v2_produce_receipt(project, video)
            self.assertTrue(_next_json(project)["checks"]["production"]["ok"])
            board = project / "work" / "v2-storyboard.json"
            board.write_bytes(board.read_bytes() + b" ")
            self.assertFalse(_next_json(project)["checks"]["production"]["ok"])

            # A named human APPROVE bound to the exact identity/evidence completes
            # the review gate; a v2 receipt never prompts a re-run of M5.
            receipt_path = _write_v2_produce_receipt(project, video)
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            _write_human_review(
                project, video,
                state="APPROVED",
                production_ready=True,
                scores={"clarity": 5},
                final_identity=receipt["final_identity"],
                quality_evidence=receipt["quality_evidence"],
            )
            data = _next_json(project)
            self.assertTrue(data["checks"]["human_review"]["ok"], data)
            self.assertNotIn("produce", data["missing_gates"])
            self.assertEqual(data["stage"], "publish-backfill")

    def test_next_is_strictly_read_only(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "readonly"
            project.mkdir()
            (project / "keep.md").write_text("do not touch\n", encoding="utf-8")
            before = _snapshot(project)
            _next_json(project)
            self.assertEqual(before, _snapshot(project))

        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "readonly-populated"
            project.mkdir()
            _prepared_video(project)
            before = _snapshot(project)
            data = _next_json(project)
            self.assertEqual(data["stage"], "produce")
            self.assertEqual(before, _snapshot(project))

    def test_next_missing_project_returns_nonzero_and_clear_error(self) -> None:
        missing = Path(tempfile.gettempdir()) / "contentops-539-missing-project-dir"
        proc = _run_cli(["next", "--project", str(missing), "--json"])
        self.assertNotEqual(proc.returncode, 0)
        combined = (proc.stdout + "\n" + proc.stderr).lower()
        self.assertIn("project_missing", combined)
        self.assertTrue("not found" in combined or "does not exist" in combined)

        proc_text = _run_cli(["next", "--project", str(missing)])
        self.assertNotEqual(proc_text.returncode, 0)
        self.assertIn("project_missing", (proc_text.stdout + proc_text.stderr).lower())

    def test_next_text_mode_is_human_readable(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "textmode"
            project.mkdir()
            proc = _run_cli(["next", "--project", str(project)])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("stage", proc.stdout.lower())
            self.assertIn("preresearch.py", proc.stdout)

    def test_generated_commands_quote_paths_with_spaces_and_match_cli_flags(self) -> None:
        commands: list[tuple[str, str]] = []
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "my project with spaces"
            project.mkdir()
            data = _next_json(project)
            commands.extend((data["stage"], c) for c in [data["next_command"], *data["next_commands"]])
            self.assertEqual(data["stage"], "precopy-research")

            _write_research_artifacts(project, "TEXT_ARTICLE")
            data = _next_json(project)
            commands.extend((data["stage"], c) for c in [data["next_command"], *data["next_commands"]])
            self.assertEqual(data["state"], "AWAITING_APPROVAL")

            _approve_research(project)
            data = _next_json(project)
            commands.extend((data["stage"], c) for c in [data["next_command"], *data["next_commands"]])
            self.assertEqual(data["stage"], "creator-grill")

            _confirm_grill(project)
            _write_graphic_copy(project, platform="zhihu")
            data = _next_json(project)
            commands.extend((data["stage"], c) for c in [data["next_command"], *data["next_commands"]])
            self.assertEqual(data["stage"], "delivery")
            self.assertNotIn("--execute", json.dumps(data, ensure_ascii=False))

        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "my video project with spaces"
            project.mkdir()
            _prepared_video(project)
            video = _video_file(project)
            data = _next_json(project)
            commands.extend((data["stage"], c) for c in [data["next_command"], *data["next_commands"]])
            self.assertEqual(data["stage"], "produce")

            _write_produce_receipt(project, video)
            data = _next_json(project)
            commands.extend((data["stage"], c) for c in [data["next_command"], *data["next_commands"]])
            self.assertEqual(data["stage"], "qc")

            _write_qc_report(project, video)
            data = _next_json(project)
            commands.extend((data["stage"], c) for c in [data["next_command"], *data["next_commands"]])
            self.assertEqual(data["stage"], "human-review")

            _write_human_review(project, video)
            data = _next_json(project)
            commands.extend((data["stage"], c) for c in [data["next_command"], *data["next_commands"]])
            self.assertEqual(data["stage"], "publish-backfill")

            _write_backfill(project, platform="zhihu", content_id="001")
            data = _next_json(project)
            commands.extend((data["stage"], c) for c in [data["next_command"], *data["next_commands"]])
            self.assertEqual(data["stage"], "ops-review")

        self.assertTrue(commands)
        for stage, command in commands:
            label = command
            for part in label.split(" && "):
                tokens = shlex.split(part)
                self.assertEqual(tokens[0], "python", (stage, command))
                script = tokens[1]
                self.assertTrue(script.startswith("scripts/"), (stage, command))
                script_path = ROOT / script
                self.assertTrue(script_path.is_file(), (stage, command, script))
                subcommand = ""
                if (Path(script).name in SUBSCRIPT_SCRIPTS
                        and len(tokens) >= 3 and not tokens[2].startswith("-")):
                    subcommand = tokens[2]
                help_text = _script_help(Path(script).name, subcommand)
                for token in tokens[2:]:
                    if token.startswith("--"):
                        flag = token.split("=", 1)[0]
                        if flag in {"--record", "--verify", "--list", "--check", "--approve",
                                    "--confirm", "--project", "--mode", "--json", "--delivery",
                                    "--reviewer", "--opinion", "--published-at",
                                    "--confirmed-by", "--artifact-sha256", "--method",
                                    "--evidence", "--url", "--id", "--platform", "--view"}:
                            self.assertIn(flag, help_text, (stage, command, flag))

    def test_space_path_commands_quote_the_project_argument(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "space path project"
            project.mkdir()
            data = _next_json(project)
            label = data["project"]
            self.assertIn(" ", label)
            command = data["next_command"]
            tokens = shlex.split(command)
            self.assertIn(label, tokens)
            self.assertEqual(tokens[tokens.index("--project") + 1], label)


class StatusAndDelegationTests(unittest.TestCase):
    def test_status_json_summarizes_registry_routes_offline(self) -> None:
        proc = _run_cli(["status", "--json"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["offline"])
        self.assertFalse(data["network_used"])
        self.assertFalse(data["credentials_read"])
        self.assertFalse(data["production_ready"])
        self.assertFalse(data["publish_authorized"])
        self.assertEqual(data["registry"]["total"], 9)
        self.assertEqual(data["registry"]["by_status"].get("INTEGRATED"), 1)
        self.assertEqual(data["registry"]["by_status"].get("PLANNED"), 8)
        self.assertIn("1 INTEGRATED / 8 PLANNED", data["registry"]["summary"])
        self.assertEqual(len(data["graphic_routes"]), 7)
        self.assertEqual(
            {row["platform_id"] for row in data["graphic_routes"]},
            {"wechat_article", "zhihu", "csdn", "juejin", "toutiao", "weibo", "x"},
        )
        for row in data["graphic_routes"]:
            self.assertTrue(row["primary_script"].startswith("scripts/"), row)
        self.assertIn("local_health", data)
        self.assertTrue(data["local_health"]["scripts_present"]["doctor.py"])

    def test_matrix_and_ops_delegation_stay_read_only(self) -> None:
        proc = _run_cli(["matrix", "--json", "--track", "graphic"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        matrix = json.loads(proc.stdout)
        self.assertIn("rows", matrix)

        proc_ops = _run_cli(["ops", "--view", "dual", "--json"])
        self.assertEqual(proc_ops.returncode, 0, proc_ops.stderr)
        payload = json.loads(proc_ops.stdout)
        self.assertEqual(payload.get("schema"), "contentops.dual-draft-view/v1")
        self.assertTrue(payload.get("read_only"))
        self.assertFalse(payload.get("network_called"))


class OssReadOnlyDelegationTests(unittest.TestCase):
    def test_help_lists_new_read_only_oss_subcommands(self) -> None:
        proc = _run_cli(["--help"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        help_text = proc.stdout + proc.stderr
        for command in ("extensions", "diagnostics", "breakdown", "handoff-audit", "gzh-readiness"):
            self.assertIn(command, help_text)

    def test_new_read_only_oss_subcommands_delegate_and_forward_arguments(self) -> None:
        proc_ext = _run_cli(["extensions", "--json"])
        self.assertEqual(proc_ext.returncode, 0, proc_ext.stderr)
        ext = json.loads(proc_ext.stdout)
        self.assertEqual(ext.get("schema"), "contentops.phase2-extensions-status/v1")
        self.assertTrue(ext.get("read_only"))
        self.assertFalse(ext.get("network_called"))
        self.assertEqual(ext.get("total"), 7)
        self.assertEqual(len(ext.get("extensions", [])), 7)
        self.assertTrue(
            all(row.get("default_enabled") is False for row in ext["extensions"]),
            ext,
        )

        proc_diag = _run_cli(["diagnostics", "--json"])
        self.assertEqual(proc_diag.returncode, 0, proc_diag.stderr)
        diag = json.loads(proc_diag.stdout)
        self.assertEqual(diag.get("schema"), "contentops.diagnostic-bundle/v1")
        self.assertTrue(diag.get("read_only"))
        self.assertFalse(diag.get("network_called"))
        self.assertFalse(diag.get("outbound_sent"))
        self.assertEqual(diag.get("mode"), "local_dry_run")

        with tempfile.TemporaryDirectory() as td:
            srt = Path(td) / "sample.srt"
            srt.write_text(
                "1\n00:00:00,000 --> 00:00:01,000\nhello local subtitle\n",
                encoding="utf-8",
            )
            proc_breakdown = _run_cli(["breakdown", "--srt", str(srt), "--json"])
        self.assertEqual(proc_breakdown.returncode, 0, proc_breakdown.stderr)
        breakdown = json.loads(proc_breakdown.stdout)
        self.assertEqual(breakdown.get("schema"), "contentops.content-breakdown/v1")
        self.assertEqual(breakdown.get("extraction_method"), "subtitles")
        self.assertFalse(breakdown.get("network_called"))
        self.assertFalse(breakdown.get("online_asr_enabled"))
        self.assertFalse(breakdown.get("paid_api_called"))
        self.assertEqual(len(breakdown.get("spoken_transcript", [])), 1)

        proc_audit = _run_cli(["handoff-audit", "--json"])
        self.assertEqual(proc_audit.returncode, 0, proc_audit.stderr)
        audit = json.loads(proc_audit.stdout)
        self.assertEqual(audit.get("schema"), "contentops.easel-handoff-audit/v1")
        self.assertTrue(audit.get("read_only"))
        self.assertFalse(audit.get("network_called"))
        self.assertFalse(audit.get("upstream_modified"))
        self.assertFalse(audit.get("publish_authorized"))
        self.assertFalse(audit.get("production_ready"))
        self.assertEqual(audit.get("live_workbench_handoff"), "NOT_RUN")
        self.assertEqual(audit.get("live_render"), "NOT_RUN")

        run_id = "run-cli-565"
        commit_sha = "a" * 40
        proc_ready = _run_cli([
            "gzh-readiness",
            "--account", "x-superplay-1024",
            "--content-version", "v1",
            "--run-id", run_id,
            "--commit-sha", commit_sha,
            "--json",
        ])
        self.assertEqual(proc_ready.returncode, 0, proc_ready.stderr)
        ready = json.loads(proc_ready.stdout)
        self.assertEqual(ready.get("schema"), "contentops.gzh-m1-readiness/v1")
        self.assertTrue(ready.get("read_only"))
        self.assertFalse(ready.get("network_called"))
        self.assertFalse(ready.get("ready_for_execute"))
        self.assertEqual(ready.get("live_acceptance_status"), "NOT_RUN")
        self.assertFalse(ready.get("publish_authorized"))
        self.assertFalse(ready.get("production_ready"))
        self.assertFalse(ready.get("mass_send_allowed"))
        evidence = ready.get("evidence", {})
        self.assertEqual(evidence.get("run_id"), run_id)
        self.assertEqual(evidence.get("commit_sha"), commit_sha)
        self.assertEqual(evidence.get("gate_result"), "NOT_RUN")
        self.assertEqual(evidence.get("owner_verdict"), "NOT_RUN")
        self.assertTrue(evidence.get("redacted"))

    def test_status_local_health_lists_new_oss_scripts(self) -> None:
        proc = _run_cli(["status", "--json"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data.get("schema"), "contentops.status/v1")
        for key in ("registry", "graphic_routes", "dual_draft_view", "local_health"):
            self.assertIn(key, data)
        scripts_present = data["local_health"]["scripts_present"]
        for name in (
            "content_breakdown.py",
            "easel_handoff_audit.py",
            "extensions_status.py",
            "diagnostic_bundle.py",
            "gzh_m1_readiness.py",
        ):
            self.assertIn(name, scripts_present)
            self.assertTrue(scripts_present[name], name)


class MakeContentNarrationCliTests(unittest.TestCase):
    """make_content.py records and enforces narration=external-audio offline."""

    MAKE_CONTENT = str(ROOT / "scripts" / "make_content.py")

    def _project(self, td: str) -> Path:
        project = Path(td) / "video-narr"
        (project / "receipts").mkdir(parents=True)
        (project / "project.yaml").write_text(
            "id: video-narr\ntitle: Video\nstatus: initialized\n", encoding="utf-8")
        return project

    def _answer(self, project: Path, *extra: str):
        return hidden_run(
            [PYTHON, self.MAKE_CONTENT, "answer", "--project", str(project),
             "--account", "explorer", "--asset-policy", "supplement",
             "--avatar-intro", "no", "--avatar-outro", "no",
             "--narration", "external-audio", "--motion", "none", "--bgm", "none",
             "--reviewer", "Fixture Reviewer", "--opinion", "CLI fixture only",
             *extra],
            cwd=str(ROOT), timeout=120,
        )

    def test_answer_records_external_audio_and_check_run_block_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = self._project(td)
            result = self._answer(
                project, "--narration-audio", "assets/voice/narration.wav")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["state"], "INTENT_RECORDED")
            intent = json.loads(
                (project / "receipts" / "production-intent.json")
                .read_text(encoding="utf-8"))
            self.assertEqual(intent["narration"], "external-audio")
            self.assertEqual(intent["narration_audio"], "assets/voice/narration.wav")

            # The path was only recorded, never invented: preflight fails closed.
            missing = hidden_run(
                [PYTHON, self.MAKE_CONTENT, "check", "--project", str(project)],
                cwd=str(ROOT), timeout=120)
            self.assertEqual(missing.returncode, 4, missing.stdout + missing.stderr)
            report = json.loads(missing.stdout)
            style = next(row for row in report["gates"] if row["gate"] == "style_audio")
            self.assertFalse(style["ok"])
            self.assertIn("NARRATION_AUDIO_INVALID", style["detail"])

            # run refuses before any producer and writes no run receipt.
            blocked = hidden_run(
                [PYTHON, self.MAKE_CONTENT, "run", "--project", str(project),
                 "--mode", "STRICT"],
                cwd=str(ROOT), timeout=120)
            self.assertEqual(blocked.returncode, 4, blocked.stdout + blocked.stderr)
            self.assertIn("NARRATION_AUDIO_INVALID", blocked.stdout)
            self.assertFalse((project / "receipts" / "make-content.json").exists())

    def test_answer_without_narration_audio_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = self._project(td)
            result = self._answer(project)
            self.assertEqual(result.returncode, 4, result.stdout + result.stderr)
            self.assertIn("NARRATION_AUDIO_REQUIRED", result.stdout)
            self.assertFalse(
                (project / "receipts" / "production-intent.json").exists())


class MakeContentBgmCliTests(unittest.TestCase):
    """make_content.py records and enforces the BGM answer offline."""

    MAKE_CONTENT = str(ROOT / "scripts" / "make_content.py")

    def _project(self, td: str) -> Path:
        project = Path(td) / "video-bgm"
        (project / "receipts").mkdir(parents=True)
        (project / "project.yaml").write_text(
            "id: video-bgm\ntitle: Video\nstatus: initialized\n", encoding="utf-8")
        return project

    def _answer(self, project: Path, *extra: str):
        return hidden_run(
            [PYTHON, self.MAKE_CONTENT, "answer", "--project", str(project),
             "--account", "explorer", "--asset-policy", "supplement",
             "--avatar-intro", "no", "--avatar-outro", "no",
             "--narration", "minimax-clone", "--motion", "none",
             "--reviewer", "Fixture Reviewer", "--opinion", "CLI fixture only",
             *extra],
            cwd=str(ROOT), timeout=120,
        )

    def test_answer_records_local_asset_bgm_audio_and_run_requires_runtime_lock(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = self._project(td)
            # local-asset without --bgm-audio is refused, nothing is recorded.
            refused = self._answer(project, "--bgm", "local-asset")
            self.assertEqual(refused.returncode, 4, refused.stdout + refused.stderr)
            self.assertIn("BGM_AUDIO_REQUIRED", refused.stdout)
            self.assertFalse(
                (project / "receipts" / "production-intent.json").exists())

            # --bgm-audio is only valid together with --bgm local-asset.
            unexpected = self._answer(
                project, "--bgm", "library", "--bgm-audio", "assets/bgm/bed.wav")
            self.assertEqual(unexpected.returncode, 4,
                             unexpected.stdout + unexpected.stderr)
            self.assertIn("BGM_AUDIO_UNEXPECTED", unexpected.stdout)
            self.assertFalse(
                (project / "receipts" / "production-intent.json").exists())

            recorded = self._answer(
                project, "--bgm", "local-asset", "--bgm-audio", "assets/bgm/bed.wav")
            self.assertEqual(recorded.returncode, 0,
                             recorded.stdout + recorded.stderr)
            payload = json.loads(recorded.stdout)
            self.assertEqual(payload["state"], "INTENT_RECORDED")
            intent = json.loads(
                (project / "receipts" / "production-intent.json")
                .read_text(encoding="utf-8"))
            self.assertEqual(intent["bgm_policy"], "local-asset")
            self.assertEqual(intent["bgm_audio"], "assets/bgm/bed.wav")

            # The path was only recorded, never invented; run without the
            # runtime lock refuses before any producer and writes no receipt.
            env = {key: value for key, value in os.environ.items()
                   if key != "CONTENTOPS_MEDIA_USE_RUNTIME_LOCK"}
            blocked = hidden_run(
                [PYTHON, self.MAKE_CONTENT, "run", "--project", str(project),
                 "--mode", "STRICT"],
                cwd=str(ROOT), timeout=120, env=env)
            self.assertEqual(blocked.returncode, 4,
                             blocked.stdout + blocked.stderr)
            self.assertIn("BGM_RUNTIME_LOCK_REQUIRED", blocked.stdout)
            self.assertFalse(
                (project / "receipts" / "make-content.json").exists())


class GettingStartedDocsTests(unittest.TestCase):
    def test_bilingual_guides_exist_and_are_indexed(self) -> None:
        en_path = ROOT / "docs" / "GETTING-STARTED.md"
        zh_path = ROOT / "docs" / "GETTING-STARTED.zh-CN.md"
        self.assertTrue(en_path.is_file())
        self.assertTrue(zh_path.is_file())
        en_text = en_path.read_text(encoding="utf-8")
        zh_text = zh_path.read_text(encoding="utf-8")

        # Bilingual pairing and front matter.
        self.assertIn("GETTING-STARTED.zh-CN.md", en_text)
        self.assertIn("GETTING-STARTED.md", zh_text)
        front = zh_text.split("---", 2)[1]
        self.assertIn("translation_of: docs/GETTING-STARTED.md", front)
        self.assertIn("language: zh-CN", front)
        self.assertIn("translation_status: synced", front)

        # Indexed in both indexes, registered for i18n and freshness.
        index_en = (ROOT / "docs" / "INDEX.md").read_text(encoding="utf-8")
        index_zh = (ROOT / "docs" / "INDEX.zh-CN.md").read_text(encoding="utf-8")
        self.assertIn("GETTING-STARTED.md", index_en)
        self.assertIn("GETTING-STARTED.md", index_zh)
        self.assertIn("docs/GETTING-STARTED.md", check_i18n.TIER1_DOCS)

        config = json.loads(
            (ROOT / "config" / "docs" / "doc-freshness.json").read_text(encoding="utf-8")
        )
        tracks = {track["doc"]: track for track in config.get("tracks", [])}
        self.assertIn("docs/GETTING-STARTED.md", tracks)
        mapped = tracks["docs/GETTING-STARTED.md"]["code"]
        for path in ("scripts/contentops.py", "scripts/doctor.py", "pyproject.toml"):
            self.assertIn(path, mapped)

        # Creator journey, troubleshooting SOP and owner handoff checklist facts.
        for needle in (
            "contentops.py",
            "doctor",
            "preresearch.py",
            "creator_grill.py",
            "copy_review.py",
            "publish_backfill.py",
            "ops_brief.py",
            "dual_draft_view.py",
            "x_learning_loop.py",
            "draft_attempts.py",
            "paid_lease.py",
            "platform_delivery.py",
            "diagnostic_bundle.py",
        ):
            self.assertIn(needle, en_text, f"missing {needle} in EN guide")
        for needle in (
            "gzh_m1_readiness.py",
            "NOT_RUN",
            "#521",
            "#464",
            "#314",
            "#51",
            "#56",
        ):
            self.assertIn(needle, en_text, f"missing {needle} in EN guide")
            self.assertIn(needle, zh_text, f"missing {needle} in ZH guide")
        for needle in (
            "preresearch.py",
            "creator_grill.py",
            "publish_backfill.py",
            "ops_brief.py",
            "dual_draft_view.py",
            "draft_attempts.py",
            "paid_lease.py",
            "diagnostic_bundle.py",
        ):
            self.assertIn(needle, zh_text, f"missing {needle} in ZH guide")

        # Bilingual command boundary: offline preflight is the default and
        # execution mode requires explicit prior authorization.
        self.assertNotIn("zhihu_deliver.py --project projects/my-article --execute", en_text)
        self.assertNotIn("zhihu_deliver.py --project projects/my-article --execute", zh_text)
        self.assertIn("offline preflight", en_text.lower())
        self.assertIn("preflight", zh_text.lower())
        self.assertIn("explicit prior authorization", en_text.lower())
        self.assertIn("显式授权", zh_text)
        self.assertIn("--execute", en_text)
        self.assertIn("--execute", zh_text)

    def test_test_suite_is_wired_into_ci_manifest(self) -> None:
        manifest = json.loads(
            (ROOT / "config" / "ci" / "test-suites.json").read_text(encoding="utf-8")
        )
        files = {entry["file"] for entry in manifest.get("suites", [])}
        self.assertIn("tests/test_contentops_cli.py".split("/")[-1], files)
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("scripts/run_ci_tests.py --verify-coverage", workflow)


if __name__ == "__main__":
    unittest.main(verbosity=2)
