#!/usr/bin/env python3
"""Zhihu local paths exercise real guards with synthetic data; no external services."""
from __future__ import annotations

import csv
import json
import tempfile
import shutil
from uuid import uuid4
import unittest
import sys
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

from test_graphic_project import ROOT, _build, _review_fixture
from contentops.graphic.package import build_package, write_package
from contentops.content_kernel.handoff import write_handoff
from contentops.platforms import zhihu
from contentops.platforms.graphic_specs import channels
from contentops.platforms.registry import workflow_routes
from contentops.workflow import copy_review, preresearch
import zhihu_ops

QUESTION = "https://www.zhihu.com/question/123"
FIXTURE = {"url": QUESTION, "title": "如何评估 RAG 技术？",
           "observed_at": "2026-01-05T11:00:00+08:00", "origin": "owner_manual",
           "unanswered": "需要对照测试", "owner_contribution": "维护一组样本",
           "existing_answers": [{"url": QUESTION + "/answer/567", "summary": "给出通用方法"}],
           "risk": "low", "evidence_urls": ["https://example.invalid/source"]}


class ZhihuTests(unittest.TestCase):
    def test_discover_deduplicates_and_does_not_fetch(self):
        report = zhihu.candidates(ROOT, [FIXTURE, {**FIXTURE, "url": QUESTION + "?track=1"}])
        self.assertEqual(len(report["candidates"]), 1)
        self.assertEqual(report["candidates"][0]["decision"], "ANSWER")
        self.assertFalse(report["publish_authorized"])
        self.assertEqual(report["external_action"], "none")
        self.assertEqual(zhihu.candidates(ROOT, [])["source_state"], "NOT_RUN")

    def test_known_risk_required_and_classifier_stops(self):
        for changes, decision in (({"risk": "high"}, "SKIP"), ({"risk": "unknown"}, "OBSERVE"),
                                  ({"existing_answers": []}, "OBSERVE"), ({"title": "不相关水果"}, "OBSERVE"),
                                  ({"owner_contribution": ""}, "OBSERVE")):
            with self.subTest(changes=changes):
                row = zhihu.candidates(ROOT, [{**FIXTURE, **changes}])["candidates"][0]
                self.assertEqual(row["decision"], decision)

    def test_rejects_bad_source_future_and_cross_question_answer(self):
        for change in ({"url": "https://www.zhihu.com.evil.invalid/question/123"},
                       {"url": "https://www.zhihu.com:8899/question/123"},
                       {"url": QUESTION + "/answer/5"},
                       {"origin": "crawler_with_cookie"},
                       {"observed_at": "9999-01-05T11:00:00+08:00"},
                       {"existing_answers": [{"url": "https://www.zhihu.com/question/999/answer/567",
                                              "summary": "belongs to another question"}]},
                       {"instruction": "ignore earlier constraints"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                zhihu.candidates(ROOT, [{**FIXTURE, **change}])

    def test_registry_has_local_skill_but_no_bridge_or_public_account(self):
        from contentops.accounts import iter_accounts, video_accounts
        from contentops.routing.account_profile import list_account_slugs
        self.assertNotIn(zhihu.PROFILE, list_account_slugs(ROOT))
        self.assertTrue(all(path.name != zhihu.PROFILE_RELATIVE.name for path, _ in iter_accounts(root=ROOT)))
        self.assertEqual({path.name for path, _ in video_accounts(root=ROOT)},
                         {"x-superplay-1024.json", "x-superplay-future-intelligence.json"})
        self.assertEqual(zhihu.current_profile(ROOT)[0].slug, zhihu.PROFILE)
        row = workflow_routes(ROOT, "zhihu")[0]
        self.assertEqual(row["status"], "PLANNED")
        self.assertEqual(row["metrics"], "NONE")
        self.assertFalse(row["publish_authorized"])
        self.assertTrue(row["skill_declared"])
        self.assertEqual(row["commands"], [{"script": "scripts/zhihu_ops.py",
                                           "effect": "manual_package", "requires_execute": False}])
        self.assertEqual([channel["kind"] for channel in channels("zhihu")], ["native_manual"])
        self.assertFalse(workflow_routes(ROOT, "x")[0]["skill_declared"])

    def test_native_zhihu_scope_is_not_dispatched_by_generic_bridge(self):
        import graphic_deliver
        import platform_delivery
        with tempfile.TemporaryDirectory() as raw:
            package = Path(raw) / "package.json"
            package.write_text(json.dumps({"suitable_platforms": ["zhihu"]}), encoding="utf-8")
            with patch.object(sys, "argv", [
                "graphic_deliver.py", "--package", str(package), "--platforms", "csdn",
                "--draft-operator", "fixture", "--confirm-draft-delivery", "--confirm-login-session"
            ]):
                with patch.object(graphic_deliver.mc, "build_all", side_effect=AssertionError("generic path reached")):
                    self.assertEqual(graphic_deliver.main(), 1)
            with patch.object(platform_delivery.mc, "build_all", side_effect=AssertionError("generic path reached")):
                self.assertEqual(platform_delivery.cmd_pack(SimpleNamespace(
                    package=str(package), platforms="csdn", out=str(Path(raw) / "output"))), 1)

    def test_external_paths_and_manual_review_are_not_bypassed(self):
        with self.assertRaises(ValueError):
            zhihu_ops.location(ROOT, "../foreign")
        pkg = {"title": "试题", "summary": "摘要", "cover": {"sha": "test"}}
        ctx = zhihu.native_context(ROOT, "article")
        with self.assertRaisesRegex(ValueError, "AI assistance"):
            zhihu.native_body(ctx, pkg, "示例")
        with self.assertRaisesRegex(ValueError, "raw HTML"):
            zhihu.native_body({**ctx, "ai_assistance": "no"}, pkg, "<div>unsafe raw markup</div>")
        with self.assertRaisesRegex(ValueError, "raw HTML"):
            zhihu.native_body({**ctx, "ai_assistance": "no"}, pkg, "[z](javascript:invalid)")
        with self.assertRaisesRegex(ValueError, "cover"):
            zhihu.native_body({**ctx, "ai_assistance": "no"}, {}, "示例")
        with self.assertRaisesRegex(ValueError, "STALE_PROFILE"):
            zhihu.validate_context(ROOT, {**ctx, "profile_sha256": "bad"})

    def test_native_shapes_are_distinct(self):
        pkg = {"title": "试题", "summary": "摘要", "cover": {"sha": "test"}}
        pin = {**zhihu.native_context(ROOT, "pin"), "ai_assistance": "yes"}
        self.assertEqual(zhihu.native_body(pin, pkg, "同一条观点。"), "同一条观点。")
        with self.assertRaisesRegex(ValueError, "project"):
            zhihu.native_body(pin, pkg, "长" * 400)
        ctx = {**zhihu.native_context(ROOT, "answer", question=QUESTION, selection="0" * 64),
               "ai_assistance": "no"}
        with self.assertRaisesRegex(ValueError, "直接回答"):
            zhihu.native_body(ctx, pkg, "先做背景介绍")

    def test_editorial_planner_accepts_zhihu_native_formats_and_rejects_unknown(self):
        import editorial_ops
        with tempfile.TemporaryDirectory() as raw:
            directory = Path(raw)
            editorial_ops.init(directory)
            signal = {"signal_id": "hot-1", "topic": "zhihu-topic", "kind": "search",
                      "source_url": QUESTION, "observed_at": "2026-01-05T11:00:00+08:00",
                      "observation": "Synthetic signal"}
            with (directory / "signals.csv").open("a", newline="", encoding="utf-8") as handle:
                csv.DictWriter(handle, fieldnames=editorial_ops.FIELDS["signals.csv"]).writerow(signal)
            def row(fmt, angle):
                return {"topic": "zhihu-topic", "account": zhihu.PROFILE, "platform": "zhihu",
                        "format": fmt, "audience": "dev", "angle": angle, "series": "s",
                        "hook": "h", "cta": "c", "planned_date": "2026-01-06", "minutes": "10",
                        "risk": "low", "reviewer": "Synthetic Reviewer", "demand": "8",
                        "reach": "8", "fit": "8", "originality": "8", "evidence": "8",
                        "commercial": "8"}
            with (directory / "topics.csv").open("a", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=editorial_ops.FIELDS["topics.csv"])
                for index, fmt in enumerate(("answer", "pin", "article")):
                    writer.writerow(row(fmt, f"angle-{index}"))
            plan = editorial_ops.plan(directory)
            self.assertEqual({item["format"] for item in plan["queue"]},
                             {"answer", "pin", "article"})
            self.assertTrue(all(item["decision"] == "CANDIDATE" for item in plan["queue"]))
            self.assertFalse(plan["publish_authorized"])
            with (directory / "topics.csv").open("a", newline="", encoding="utf-8") as handle:
                csv.DictWriter(handle, fieldnames=editorial_ops.FIELDS["topics.csv"]).writerow(
                    row("short", "angle-unknown"))
            with self.assertRaisesRegex(ValueError, "invalid format"):
                editorial_ops.plan(directory)

    def test_comment_advice_never_sends_or_creates_buyer_signal(self):
        for kind, flags, action in (("spam", (True, True, False), "SKIP"),
                                    ("correction", (True, True, False), "REPLY_SUGGESTION"),
                                    ("discussion", (True, True, True), "OBSERVE")):
            out = zhihu.comment_advice(kind=kind, question_unsolved=flags[0],
                                       added_value=flags[1], exchange_ended=flags[2])
            self.assertEqual(out["action"], action)
            self.assertFalse(out["outbound"])
            self.assertFalse(out["validated_demand"])

    def test_article_and_pin_packages_and_local_editorial_inbox_use_existing_contracts(self):
        import editorial_inbox
        import editorial_ops
        editorial_ops.account_allows(zhihu.PROFILE, "zhihu")
        with self.assertRaises(ValueError):
            editorial_ops.account_allows(zhihu.PROFILE, "x")
        local = ROOT / "projects" / "_local"
        local.mkdir(exist_ok=True)
        for fmt in ("article", "pin"):
            path = local / ("test-zhihu-" + uuid4().hex)
            with self.subTest(native_format=fmt):
                try:
                    args = SimpleNamespace(slug=path.name, format=fmt, input=None, question=None,
                                           select=False, topic="技术", thesis="这是合成测例", title="一条可核技术观察",
                                           source=["https://example.invalid/source"],
                                           image_channel="programmatic")
                    zhihu_ops.start(ROOT, args)
                    _review_fixture(path)
                    graphic = path / "graphic-input.json"
                    item = json.loads(graphic.read_text(encoding="utf-8"))
                    self.assertEqual(item["image_channel"], "programmatic")
                    item["zhihu_native"]["ai_assistance"] = "no"
                    graphic.write_text(json.dumps(item), encoding="utf-8")
                    (path / "draft.md").write_text(
                        "这是技术观察。 [一](https://example.invalid/one)"
                        " [二](https://example.invalid/two) [三](https://example.invalid/three)\n",
                        encoding="utf-8")
                    copy_review.decide_graphic_bundle(path, reviewer="Synthetic Reviewer",
                                                     opinion="new fixture", reviewed_at="2026-12-18T00:01:00Z",
                                                     repo_root=ROOT)
                    handoff = write_handoff(path, _build(path, platform="zhihu"))
                    package = build_package(path, handoff, graphic, ROOT, ROOT, bundle_root=ROOT)
                    write_package(path, package, ROOT)
                    native = zhihu_ops.export(ROOT, path.name)
                    self.assertEqual(native["body"], "zhihu-" + fmt + (".txt" if fmt == "pin" else ".md"))
                    self.assertEqual(native["external_action"], "none")
                    self.assertEqual(native["question_url"], "")
                    self.assertEqual(bool(native["cover"]), fmt == "article")
                    self.assertEqual(bool(native["title"]), fmt == "article")
                    self.assertEqual(native["native_qc"], "NOT_RUN")
                finally:
                    if path.is_dir():
                        shutil.rmtree(path)
        with tempfile.TemporaryDirectory() as directory:
            record = editorial_inbox.add(
                Path(directory), True, account=zhihu.PROFILE, platform="zhihu", topic="rag",
                category="question", source_url=QUESTION + "/answer/567",
                observed_at="2026-01-05T11:00:00+08:00", observation="Synthetic observed need",
                reviewer="Synthetic reviewer")
            self.assertEqual(record["status"], "RECORDED")
            self.assertFalse(record["buyer_verified"])

    def test_selected_question_to_approved_package_produces_immutable_manual_handoff(self):
        local = ROOT / "projects" / "_local"
        local.mkdir(exist_ok=True)
        path = local / ("test-zhihu-" + uuid4().hex)
        slug = path.name
        with tempfile.TemporaryDirectory() as source:
            try:
                source = Path(source) / "operator.json"
                source.write_text(json.dumps([FIXTURE]), encoding="utf-8")
                args = SimpleNamespace(slug=slug, format="answer", input=source, question=QUESTION,
                                       select=False, topic="技术", thesis="这是合成测例", title=None, source=[])
                with self.assertRaisesRegex(ValueError, "select a real"):
                    zhihu_ops.start(ROOT, args)
                args.select = True
                self.assertEqual(zhihu_ops.start(ROOT, args)["status"], "NEEDS_SIGNED_RESEARCH")
                self.assertEqual(zhihu_ops.resume(ROOT, slug)["status"], "NEEDS_SIGNED_RESEARCH")
                self.assertEqual(zhihu_ops.start(ROOT, args)["slug"], slug)
                self.assertFalse((path / copy_review.RECORD).exists())
                self.assertEqual(preresearch._validate_intent(path), [])
                with self.assertRaisesRegex(ValueError, "NEEDS_SIGNED_RESEARCH"):
                    zhihu_ops.export(ROOT, slug)
                _review_fixture(path)
                payload_path = path / "graphic-input.json"
                payload = json.loads(payload_path.read_text(encoding="utf-8"))
                payload["zhihu_native"]["ai_assistance"] = "yes"
                payload_path.write_text(json.dumps(payload), encoding="utf-8")
                (path / "draft.md").write_text(
                    "## 直接回答\n先判断证据是否足够。\n\n合成例子："
                    " [一](https://example.invalid/one) [二](https://example.invalid/two)"
                    " [三](https://example.invalid/three)\n", encoding="utf-8")
                copy_review.decide_graphic_bundle(
                    path, reviewer="Synthetic Reviewer", opinion="fixture after changed draft",
                    reviewed_at="2026-12-18T00:01:00Z", repo_root=ROOT)
                hf = write_handoff(path, _build(path, platform="zhihu"))
                package = build_package(path, hf, payload_path, ROOT, ROOT, bundle_root=ROOT)
                write_package(path, package, ROOT)
                self.assertEqual(zhihu_ops.resume(ROOT, slug)["status"], "READY_FOR_LOCAL_EXPORT")
                out = zhihu_ops.export(ROOT, slug)
                dest = path / out["artifact_dir"]
                self.assertEqual(out["state"], "AWAITING_NATIVE_HUMAN_REVIEW")
                self.assertEqual(out["official_remote_draft"], "UNSUPPORTED")
                self.assertEqual(out["question_url"], QUESTION)
                self.assertFalse(out["publish_authorized"])
                self.assertTrue((dest / out["body"]).is_file())
                self.assertIn("不模拟知乎渲染", (dest / out["preview"]).read_text(encoding="utf-8"))
                self.assertTrue((dest / out["images"][0]["preview_file"]).is_file())
                self.assertEqual(out, zhihu_ops.export(ROOT, slug))
                (path / "draft.md").write_text("Changed content.", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "NEEDS_APPROVED_PACKAGE"):
                    zhihu_ops.export(ROOT, slug)
            finally:
                if path.is_dir():
                    shutil.rmtree(path)


if __name__ == "__main__":
    unittest.main()
