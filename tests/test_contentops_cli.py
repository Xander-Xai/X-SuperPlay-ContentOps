#!/usr/bin/env python3
"""Tests for the unified creator guide CLI (scripts/contentops.py) and guides.

Covers the offline stage detector (`next`), the offline status summary
(`status`), read-only delegation (`matrix`, `ops`), the bilingual
getting-started guides, and CI wiring.

Run standalone (no pytest): python tests/test_contentops_cli.py

All fixtures are throwaway temp directories. Offline, read-only, no secrets,
no network and no provider calls.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from process_utils import hidden_run, python_executable  # noqa: E402
from contentops.workflow import copy_review, creator_grill, preresearch  # noqa: E402
import check_i18n  # noqa: E402

PYTHON = python_executable()
CLI = str(ROOT / "scripts" / "contentops.py")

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


def _write_graphic_copy(project: Path, platform: str = "zhihu") -> None:
    (project / "brief.json").write_text(
        json.dumps(
            {"platform": platform, "title": "测试标题", "account_slug": "x-superplay-1024"},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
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

    def test_graphic_project_goes_grill_to_delivery_review_to_delivery(self) -> None:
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

    def test_delivery_receipt_moves_graphic_to_publish_backfill_and_ops(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "graphic-ops"
            project.mkdir()
            _write_research_artifacts(project, "TEXT_ARTICLE")
            _approve_research(project)
            _confirm_grill(project)
            _write_graphic_copy(project, platform="zhihu")
            (project / "receipts" / "zhihu-delivery-receipt.json").write_text(
                json.dumps(
                    {"platform": "zhihu", "published": False, "publish_authorized": False},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            data = _next_json(project)
            self.assertEqual(data["stage"], "publish-backfill")
            self.assertIn("publish_backfill.py", data["next_command"])
            self.assertIn("--record", data["next_command"])
            self.assertNotIn("delivery", data["missing_gates"])

            backfill_dir = project / "receipts" / "publish_backfill"
            backfill_dir.mkdir(parents=True, exist_ok=True)
            (backfill_dir / "backfill-zhihu-001.json").write_text(
                json.dumps(
                    {
                        "schema": "contentops.publish-backfill/v1",
                        "platform": "zhihu",
                        "content_id": "001",
                        "status": "PUBLISHED_RECORDED",
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            data = _next_json(project)
            self.assertEqual(data["stage"], "ops-review")
            self.assertIn("ops_brief.py", data["next_command"])
            self.assertTrue(any("dual_draft_view.py" in c for c in data["next_commands"]))
            self.assertEqual(data["missing_gates"], [])

    def test_video_project_produce_qc_human_review_publish_ops(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "video"
            project.mkdir()
            _write_research_artifacts(project, "VIDEO")
            _approve_research(project)
            _confirm_grill(project)
            _approve_video_copy(project)

            data = _next_json(project)
            self.assertEqual(data["stage"], "produce")
            self.assertIn("make_content.py", data["next_command"])

            (project / "final").mkdir()
            (project / "final" / "video.mp4").write_bytes(b"\x00fake-mp4-bytes")
            (project / "receipts").mkdir(exist_ok=True)
            (project / "receipts" / "produce-video.json").write_text(
                json.dumps({"project": "video"}, ensure_ascii=False), encoding="utf-8"
            )
            data = _next_json(project)
            self.assertEqual(data["stage"], "qc")
            self.assertIn("qc_video.py", data["next_command"])

            (project / "receipts" / "qc-report.json").write_text(
                json.dumps({"overall": "PASS", "checks": []}, ensure_ascii=False), encoding="utf-8"
            )
            data = _next_json(project)
            self.assertEqual(data["stage"], "human-review")
            rendered = json.dumps(data, ensure_ascii=False)
            self.assertIn("human-review.json", rendered)
            self.assertIn("qc_visual.py", rendered)

            (project / "receipts" / "human-review.json").write_text(
                json.dumps(
                    {
                        "decision": "APPROVE",
                        "reviewer": "Founder",
                        "reviewed_at": "2026-12-29T00:00:00Z",
                        "scores": {"clarity": 5},
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            data = _next_json(project)
            self.assertEqual(data["stage"], "publish-backfill")
            self.assertIn("publish_backfill.py", data["next_command"])

            (project / "receipts" / "publish-backfill-zhihu-001.json").write_text(
                json.dumps(
                    {
                        "schema": "contentops.publish-backfill/v1",
                        "platform": "zhihu",
                        "content_id": "001",
                        "status": "PUBLISHED_RECORDED",
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            data = _next_json(project)
            self.assertEqual(data["stage"], "ops-review")
            self.assertIn("ops_brief.py", data["next_command"])
            self.assertTrue(any("dual_draft_view.py" in c for c in data["next_commands"]))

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
            _write_research_artifacts(project, "VIDEO")
            _approve_research(project)
            _confirm_grill(project)
            _approve_video_copy(project)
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

    def test_test_suite_is_wired_into_ci(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("tests/test_contentops_cli.py", workflow)


if __name__ == "__main__":
    unittest.main(verbosity=2)
