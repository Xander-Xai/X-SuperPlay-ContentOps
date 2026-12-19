#!/usr/bin/env python3
"""Zhihu local paths exercise real guards with synthetic data; no external services."""
from __future__ import annotations

import csv
import json
import sqlite3
import tempfile
import shutil
from datetime import datetime, timedelta, timezone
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

def _add_claims(project: Path) -> None:
    """Synthetic frozen sources + ClaimLedger for an offline engineering test."""
    folder = project / "claims"
    (folder / "sources").mkdir(parents=True, exist_ok=True)
    texts = {
        "S1": "合成证据一：先判断证据是否足够，再给出直接回答。",
        "S2": "合成证据二：只引用可核查的公开材料。",
        "S3": "合成证据三：边界与限制要和结论一起写。",
    }
    for ident, body in texts.items():
        (folder / "sources" / f"{ident.lower()}.txt").write_text(body, encoding="utf-8")
    (folder / "source-refs.json").write_text(json.dumps({
        "schema": "contentops.source-refs/v1",
        "sources": [{"id": ident, "type": "public_source", "title": "Synthetic source",
                     "path": f"claims/sources/{ident.lower()}.txt",
                     "permission": "OWNED"} for ident in texts],
    }, ensure_ascii=False), encoding="utf-8")
    (folder / "claim-ledger.json").write_text(json.dumps({
        "schema": "contentops.claim-ledger/v1",
        "claims": [{"id": "C1", "text": "先判断证据是否足够",
                    "artifacts": ["S1"], "quotes": ["先判断证据是否足够"]}],
    }, ensure_ascii=False), encoding="utf-8")


def _trendradar_db(path: Path, rows, *, created_at: str) -> Path:
    connection = sqlite3.connect(path)
    connection.executescript(
        "CREATE TABLE platforms (id TEXT PRIMARY KEY, name TEXT NOT NULL);"
        "CREATE TABLE news_items ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " title TEXT NOT NULL, platform_id TEXT NOT NULL, rank INTEGER NOT NULL,"
        " url TEXT DEFAULT '', created_at TIMESTAMP, first_crawl_time TEXT);")
    connection.execute("INSERT INTO platforms VALUES ('zhihu','知乎')")
    connection.execute("INSERT INTO platforms VALUES ('baidu','百度热搜')")
    for index, (title, platform, rank, url) in enumerate(rows, start=1):
        connection.execute(
            "INSERT INTO news_items (title, platform_id, rank, url, created_at, "
            "first_crawl_time) VALUES (?, ?, ?, ?, ?, ?)",
            (title, platform, rank, url, created_at, "17-44"))
    connection.commit()
    connection.close()
    return path


QUESTION = "https://www.zhihu.com/question/123"
FIXTURE = {"url": QUESTION, "title": "如何评估 RAG 技术？",
           "question_detail": "希望了解可复现的 RAG 召回质量评估方法",
           "reader_need": "读者需要可复现的 RAG 评估方法与证据",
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

    def test_public_search_result_is_an_operator_supplied_provenance(self):
        report = zhihu.candidates(ROOT, [{**FIXTURE, "origin": "public_search_result"}])
        candidate = report["candidates"][0]
        self.assertEqual(candidate["origin"], "public_search_result")
        self.assertEqual(candidate["decision"], "ANSWER")
        self.assertFalse(report["publish_authorized"])
        self.assertEqual(report["external_action"], "none")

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
                    _add_claims(path)
                    _review_fixture(path)
                    graphic = path / "graphic-input.json"
                    item = json.loads(graphic.read_text(encoding="utf-8"))
                    self.assertEqual(item["image_channel"], "programmatic")
                    item["zhihu_native"]["ai_assistance"] = "no"
                    if fmt == "article":
                        item["audience"] = "需要复核方法的读者"
                        item["content_value"] = "给出可核查的合成技术观察"
                    graphic.write_text(json.dumps(item), encoding="utf-8")
                    if fmt == "article":
                        (path / "draft.md").write_text(
                            "# 一条可核技术观察\n\n"
                            "这是合成测例，核心判断是技术观察需要证据与适用边界。"
                            " [一](https://example.invalid/one)"
                            " [二](https://example.invalid/two) [三](https://example.invalid/three)\n\n"
                            "## 论证\n\n基于公开材料说明判断依据与取舍。\n\n"
                            "## 适用边界\n\n仅用于合成测试，不代表真实平台验证。\n",
                            encoding="utf-8")
                    else:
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
                _add_claims(path)
                _review_fixture(path)
                payload_path = path / "graphic-input.json"
                payload = json.loads(payload_path.read_text(encoding="utf-8"))
                payload["zhihu_native"]["ai_assistance"] = "yes"
                payload_path.write_text(json.dumps(payload), encoding="utf-8")
                (path / "draft.md").write_text(
                    "## 直接回答\n先判断证据是否足够，再按 RAG 评估方法核对证据。\n\n"
                    "合成例子，维护一组样本："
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
                self.assertEqual(out["claim_evidence"]["state"], "VERIFIED")
                self.assertEqual(out["claim_evidence"]["claims"], 1)
                self.assertTrue(out["creation_statement_local_only"])
                self.assertEqual(out["platform_declaration"], "OWNER_MUST_SET_IN_EDITOR")
                self.assertEqual(out["account_eligibility"], "UNKNOWN")
                self.assertTrue(out["draft_review"]["human_review_required"])
                self.assertFalse(out["draft_review"]["content_quality_passed"])
                self.assertEqual(out, zhihu_ops.export(ROOT, slug))
                import graphic_offline
                ledger = path / "claims" / "claim-ledger.json"
                original_ledger = ledger.read_text(encoding="utf-8")
                tampered = json.loads(original_ledger)
                tampered["claims"][0]["quotes"] = ["不存在的原文"]
                ledger.write_text(json.dumps(tampered, ensure_ascii=False), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "NEEDS_APPROVED_PACKAGE"):
                    zhihu_ops.export(ROOT, slug)
                with self.assertRaisesRegex(ValueError, "CLAIM_EVIDENCE_REQUIRED"):
                    graphic_offline.read_current(ROOT, path)
                ledger.write_text(original_ledger, encoding="utf-8")
                (path / "draft.md").write_text("Changed content.", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "NEEDS_APPROVED_PACKAGE"):
                    zhihu_ops.export(ROOT, slug)
            finally:
                if path.is_dir():
                    shutil.rmtree(path)


    def test_claim_evidence_gate_reuses_source_artifact_and_claim_ledger(self):
        from contentops.workflow import claim_evidence, copy_review
        with tempfile.TemporaryDirectory() as raw:
            project = Path(raw) / "claim-project"
            (project / "00_brief").mkdir(parents=True)
            (project / "00_brief" / "evidence-pack.json").write_text(json.dumps({
                "schema": "contentops.evidence-pack/v1",
                "items": [{"evidence_id": "E1", "url": "https://example.invalid/a", "title": "A"},
                          {"evidence_id": "E2", "url": "https://example.invalid/b", "title": "B"}],
            }), encoding="utf-8")
            created = claim_evidence.initialize(project)
            self.assertEqual(created["state"], "INITIALIZED")
            self.assertFalse(claim_evidence.check(project)["ok"])
            _add_claims(project)
            verified = claim_evidence.check(project)
            self.assertTrue(verified["ok"])
            self.assertEqual(verified["state"], "VERIFIED")
            self.assertEqual(verified["claims"], 1)
            self.assertEqual(verified["artifacts"], 3)

            ledger_path = project / "claims" / "claim-ledger.json"
            original_ledger = ledger_path.read_text(encoding="utf-8")
            ledger = json.loads(original_ledger)
            ledger["claims"][0]["quotes"] = ["这句原文不存在"]
            ledger_path.write_text(json.dumps(ledger, ensure_ascii=False), encoding="utf-8")
            bad = claim_evidence.check(project)
            self.assertFalse(bad["ok"])
            self.assertTrue(any("no quote occurs" in item for item in bad["problems"]))
            ledger_path.write_text(original_ledger, encoding="utf-8")

            refs_path = project / "claims" / "source-refs.json"
            original_refs = refs_path.read_text(encoding="utf-8")
            refs = json.loads(original_refs)
            refs["sources"][0]["permission"] = "NONE"
            refs_path.write_text(json.dumps(refs, ensure_ascii=False), encoding="utf-8")
            self.assertTrue(any("cannot back a claim" in item
                                for item in claim_evidence.check(project)["problems"]))
            refs = json.loads(original_refs)
            refs["sources"][0]["path"] = "../outside.txt"
            (project.parent / "outside.txt").write_text("先判断证据是否足够", encoding="utf-8")
            refs_path.write_text(json.dumps(refs, ensure_ascii=False), encoding="utf-8")
            self.assertFalse(claim_evidence.check(project)["ok"])
            refs = json.loads(original_refs)
            refs["sources"][0]["sha256"] = "0" * 64
            refs_path.write_text(json.dumps(refs, ensure_ascii=False), encoding="utf-8")
            self.assertTrue(any("source bytes differ" in item
                                for item in claim_evidence.check(project)["problems"]))
            refs_path.write_text(original_refs, encoding="utf-8")
            self.assertTrue(claim_evidence.require(project)["ok"])

            draft_project = Path(raw) / "fingerprint-project"
            draft_project.mkdir()
            (draft_project / "draft.md").write_text("draft", encoding="utf-8")
            (draft_project / "graphic-input.json").write_text("{}", encoding="utf-8")
            before = copy_review.copy_fingerprint(draft_project)
            (draft_project / "claims").mkdir()
            (draft_project / "claims" / "claim-ledger.json").write_text("{}", encoding="utf-8")
            self.assertNotEqual(before, copy_review.copy_fingerprint(draft_project))

    def test_comment_analysis_gives_advisory_reply_without_sending(self):
        question = zhihu.comment_advice(
            kind="auto", question_unsolved=True, added_value=True, exchange_ended=False,
            text="请问你用的 RAG 评测集是怎么构造的？", comment_id="c1")
        self.assertEqual(question["kind"], "question")
        self.assertEqual(question["action"], "REPLY_SUGGESTION")
        self.assertTrue(question["draft_requires_human_edit"])
        self.assertTrue(question["contains_placeholders"])
        self.assertIn("待本人", question["reply_draft"])
        self.assertIn("RAG 评测集", question["reply_draft"])
        self.assertFalse(question["outbound"])
        self.assertFalse(question["validated_demand"])
        self.assertTrue(question["signals"]["deterministic"])
        correction = zhihu.comment_advice(
            kind="auto", question_unsolved=True, added_value=True, exchange_ended=False,
            text="这里不对，引用版本写错了", comment_id="c2")
        self.assertEqual(correction["kind"], "correction")
        self.assertIn("核对", correction["reply_draft"])
        spam = zhihu.comment_advice(
            kind="auto", question_unsolved=True, added_value=True, exchange_ended=False,
            text="加微信领取资料", comment_id="c3")
        self.assertEqual(spam["kind"], "spam")
        self.assertEqual(spam["action"], "SKIP")
        self.assertIsNone(spam["reply_draft"])
        ended = zhihu.comment_advice(
            kind="question", question_unsolved=True, added_value=True, exchange_ended=True,
            text="还有一个问题", comment_id="c4")
        self.assertEqual(ended["action"], "OBSERVE")
        self.assertIsNone(ended["reply_draft"])
        mismatch = zhihu.comment_advice(
            kind="feedback", question_unsolved=True, added_value=True, exchange_ended=False,
            text="这个怎么用？", comment_id="c5")
        self.assertEqual(mismatch["kind"], "feedback")
        self.assertEqual(mismatch["kind_source"], "human")
        self.assertEqual(mismatch["signals"]["suggested_kind"], "question")
        for kwargs in (
                {"kind": "auto", "question_unsolved": True, "added_value": True,
                 "exchange_ended": False, "text": ""},
                {"kind": "auto", "question_unsolved": True, "added_value": True,
                 "exchange_ended": False, "text": "x" * 4001},
                {"kind": "unknown", "question_unsolved": True, "added_value": True,
                 "exchange_ended": False}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                zhihu.comment_advice(**kwargs)
        batch = zhihu.comment_batch(ROOT, [
            {"comment_id": "c1", "text": "请问怎么验证？", "question_unsolved": True,
             "added_value": True, "exchange_ended": False},
            {"comment_id": "c2", "text": "已结束", "kind": "feedback",
             "question_unsolved": False, "added_value": True, "exchange_ended": True},
        ])
        self.assertEqual(batch["count"], 2)
        self.assertFalse(batch["outbound"])
        self.assertEqual(batch["items"][0]["kind"], "question")
        self.assertIn("comment_sha256", batch["items"][0])
        self.assertNotIn("text", batch["items"][0])
        for rows in (
                [],
                [{"comment_id": "c1", "text": "x", "question_unsolved": True,
                  "added_value": True, "exchange_ended": False, "extra": "no"}],
                [{"comment_id": "c1", "text": "x", "question_unsolved": "yes",
                  "added_value": True, "exchange_ended": False}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                zhihu.comment_batch(ROOT, rows)

    def test_x_asset_index_import_and_zhihu_to_x_topic(self):
        from contentops.platforms import zhihu_x_assets
        from contentops.content_kernel.bundle import load_bundle, validate_bundle
        with tempfile.TemporaryDirectory() as raw:
            x_root = Path(raw) / "x-fixture"
            (x_root / "posts").mkdir(parents=True)
            (x_root / "longform").mkdir()
            (x_root / "assets").mkdir()
            (x_root / "sources").mkdir()
            (x_root / "posts" / "20261219-001.json").write_text(json.dumps({
                "schema": "contentops.x-post/v2", "content_id": "20261219-001",
                "topic": "RAG evaluation harness", "language": "en", "post_format": "text",
                "mode": "workflow_artifact", "status": "draft", "status_url": None,
                "sources": ["https://example.invalid/x"], "audience_job": "evaluate retrieval",
                "label": "WORKFLOW_ARTIFACT", "post_copy": {"parts": ["A RAG harness notes"]},
                "theses": [{"thesis": "RAG eval needs a fixed sample"}],
            }, ensure_ascii=False), encoding="utf-8")
            (x_root / "longform" / "20261219-002.json").write_text(json.dumps({
                "schema": "contentops.x-longform/v1", "content_id": "20261219-002",
                "format": "article", "language": "en", "mode": "source_analysis",
                "status": "draft", "topic": "Agent recovery",
                "title": "Recovering an agent run", "body": {"sections": ["agent"]},
            }, ensure_ascii=False), encoding="utf-8")
            (x_root / "assets" / "diagram.png").write_bytes(b"synthetic-png-bytes")
            (x_root / "sources" / "notes.md").write_text("RAG notes from the owner", encoding="utf-8")
            index = zhihu_x_assets.index_x_assets(x_root, query="RAG")
            ids = {item["asset_id"] for item in index["items"]}
            self.assertIn("short:20261219-001", ids)
            self.assertIn("research:sources/notes.md", ids)
            self.assertNotIn("longform:20261219-002", ids)
            self.assertFalse(index["network_used"])
            self.assertNotIn(str(x_root), json.dumps(index, ensure_ascii=False))
            self.assertEqual(zhihu_x_assets.index_x_assets(x_root, query="missing")["total"], 0)
            with self.assertRaises(ValueError):
                zhihu_x_assets.index_x_assets(Path(raw) / "missing")

            local = ROOT / "projects" / "_local"
            local.mkdir(exist_ok=True)
            project = local / ("test-zhihu-x-" + uuid4().hex)
            try:
                args = SimpleNamespace(slug=project.name, format="article", input=None,
                                       question=None, select=False, topic="技术",
                                       thesis="这是合成测例", title="一条可核技术观察",
                                       source=["https://example.invalid/source"],
                                       image_channel="existing")
                zhihu_ops.start(ROOT, args)
                with self.assertRaises(ValueError):
                    zhihu_x_assets.import_x_asset(project, ROOT, x_root, "short:20261219-001",
                                                  confirmed=False, owner_attested=True)
                imported = zhihu_x_assets.import_x_asset(
                    project, ROOT, x_root, "short:20261219-001",
                    confirmed=True, owner_attested=True)
                self.assertEqual(imported["status"], "IMPORTED")
                self.assertTrue(imported["imported_path"].startswith("00_research/x-assets/"))
                self.assertTrue(imported["bundle_ref"].startswith("repo://projects/_local/"))
                manifest_text = (project / imported["manifest"]).read_text(encoding="utf-8")
                self.assertNotIn(str(x_root), manifest_text)
                bundle = load_bundle(project / "bundle.json")
                self.assertIn(imported["bundle_ref"], bundle["source"]["source_refs"])
                self.assertIn(imported["bundle_ref"] + "#citation-only",
                              bundle["source"]["permission_refs"])
                self.assertEqual(validate_bundle(bundle, require_approved=False), [])
                self.assertEqual(zhihu_x_assets.import_x_asset(
                    project, ROOT, x_root, "short:20261219-001",
                    confirmed=True, owner_attested=True)["status"], "DUPLICATE")
                with self.assertRaises(ValueError):
                    zhihu_x_assets.zhihu_to_x_topic(ROOT, project)
                topic = zhihu_x_assets.zhihu_to_x_topic(
                    ROOT, project, source_url="https://zhuanlan.zhihu.com/p/123456",
                    observed_at="2026-12-19T10:00:00+08:00", insight="用于 X 的原创选题")
                self.assertEqual(topic["schema"], "contentops.zhihu-to-x-topic/v1")
                self.assertEqual(topic["status"], "CANDIDATE_FOR_X_HUMAN_ROUTING")
                self.assertEqual(topic["source_url"], "https://zhuanlan.zhihu.com/p/123456")
                self.assertIn(imported["bundle_ref"], topic["evidence_refs"])
                self.assertFalse(topic["publish_authorized"])
                self.assertTrue((project / topic["artifact"]).is_file())
                with self.assertRaises(ValueError):
                    zhihu_x_assets.zhihu_to_x_topic(ROOT, project, source_url="https://evil.invalid/p/1")
                with self.assertRaises(ValueError):
                    zhihu_x_assets.zhihu_to_x_topic(
                        ROOT, project, source_url="https://zhuanlan.zhihu.com/p/1",
                        observed_at="9999-01-01T00:00:00+00:00")
            finally:
                if project.is_dir():
                    shutil.rmtree(project)

    def test_hotspots_reuse_existing_mechanism_and_manual_import(self):
        import editorial_ops
        from contentops.routing import hotspot_route
        profile, _ = zhihu.current_profile(ROOT)
        row = {"title": "如何评估 RAG 系统的召回质量",
               "url": "https://www.zhihu.com/question/123",
               "source_id": "zhihu-hot", "published_at": "2026-12-19T00:00:00Z",
               "collected_at": "2026-12-19T01:00:00Z",
               "relevance": {"accepted": True, "matched_terms": ["RAG"]},
               "quality": {"verdict": "KEEP"},
               "sources": [{"source_id": "zhihu-hot", "url": "https://www.zhihu.com/question/123"}]}
        row["candidate_id"] = hotspot_route.candidate_id_for(profile, row)
        plan_only = zhihu_ops.hotspots(ROOT)
        self.assertEqual(plan_only["source_state"], "PLAN_ONLY")
        self.assertEqual([row["source_id"] for row in plan_only["source_plan"]["sources"]],
                         ["zhihu-hot", "trendradar-sqlite"])
        self.assertTrue(all(row["query_mode"] == "LIST_ONLY"
                            for row in plan_only["source_plan"]["sources"]))
        self.assertFalse(plan_only["network_used"])
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / "candidates.json"
            wrong = {**row, "candidate_id": "CAND-WRONG"}
            article = {**row, "url": "https://zhuanlan.zhihu.com/p/123",
                       "title": "一篇文章"}
            article["candidate_id"] = hotspot_route.candidate_id_for(profile, article)
            off = {**row, "relevance": {"accepted": False}, "candidate_id": "CAND-OFF"}
            path.write_text(json.dumps([row, wrong, article, off], ensure_ascii=False),
                            encoding="utf-8")
            out = zhihu_ops.hotspots(ROOT, input_path=path)
            self.assertFalse(out["network_used"])
            self.assertEqual(len(out["observations"]), 1)
            self.assertEqual(out["observations"][0]["origin"], "public_hotspot_export")
            self.assertEqual(out["report"]["candidates"][0]["decision"], "OBSERVE")
            self.assertEqual(out["skipped"].get("wrong_account_candidate"), 1)
            self.assertEqual(out["skipped"].get("not_question_url"), 1)
            self.assertEqual(out["skipped"].get("off_profile_candidate"), 1)

            fake = SimpleNamespace(candidates=[row],
                                   to_dict=lambda: {"fetched": 1, "candidates": 1, "failures": []})
            with patch.object(hotspot_route, "collect", return_value=fake) as collect:
                live = zhihu_ops.hotspots(ROOT, collect=True)
                collect.assert_called_once()
            self.assertTrue(live["network_used"])
            self.assertEqual(live["external_action"], "read_only_public_fetch")
            self.assertEqual(len(live["observations"]), 1)

            directory = Path(raw) / "editorial"
            editorial_ops.init(directory)
            candidates = Path(raw) / "editorial-candidates.json"
            candidates.write_text(json.dumps([row, wrong], ensure_ascii=False), encoding="utf-8")
            imported = editorial_ops.import_hotspots(directory, candidates, "agent", zhihu.PROFILE)
            self.assertEqual(imported["added"], 1)
            self.assertEqual(imported["skipped"], 1)
            with self.assertRaises(ValueError):
                editorial_ops.account_allows(zhihu.PROFILE, "x")

    def test_hotspots_read_only_trendradar_for_zhihu_platform(self):
        from contentops.hotspots.adapters import FixtureAdapter
        from contentops.routing import hotspot_route
        with tempfile.TemporaryDirectory() as raw:
            local = datetime.now(timezone(timedelta(hours=8)))
            db = _trendradar_db(
                Path(raw) / (local.strftime("%Y-%m-%d") + ".db"),
                [("RAG 百度热搜不应进入", "baidu", 1, QUESTION + "777"),
                 ("RAG 栏目文章链接不是问题", "zhihu", 1,
                  "https://zhuanlan.zhihu.com/p/555"),
                 ("RAG 检索增强生成如何评估？", "zhihu", 2, QUESTION + "555")],
                created_at=(local - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S"))
            original_collect = hotspot_route.collect

            def collect_with_empty_public(profile, plan, **kwargs):
                return original_collect(
                    profile, plan, adapters={"zhihu-hot": FixtureAdapter({"zhihu-hot": []})},
                    **kwargs)

            with patch.object(hotspot_route, "collect", side_effect=collect_with_empty_public) as collect:
                out = zhihu_ops.hotspots(ROOT, collect=True, limit=5, timeout=1.0,
                                         trendradar_db=str(db))
            self.assertEqual(collect.call_args.kwargs["trendradar_db"], str(db))
            self.assertEqual(collect.call_args.kwargs["trendradar_platforms"], ("zhihu",))
            self.assertEqual([row["url"] for row in out["observations"]], [QUESTION + "555"])
            self.assertEqual(out["skipped"].get("not_question_url"), 1)
            self.assertEqual(out["collection"]["stale_sources"], [])
            self.assertEqual(out["report"]["candidates"][0]["decision"], "OBSERVE")
            self.assertTrue(all("百度" not in row["title"] for row in out["report"]["candidates"]))
            self.assertEqual([row["url"] for row in out["hotspot_candidates"]],
                             [QUESTION + "555"])
            candidates_path = Path(raw) / "zhihu-hotspot-output.json"
            candidates_path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
            reimported = zhihu_ops.hotspots(ROOT, input_path=candidates_path)
            self.assertEqual([row["url"] for row in reimported["observations"]],
                             [QUESTION + "555"])
            import editorial_ops
            directory = Path(raw) / "editorial-hotspots"
            editorial_ops.init(directory)
            imported = editorial_ops.import_hotspots(directory, candidates_path, "agent",
                                                     zhihu.PROFILE)
            self.assertEqual(imported["added"], 1)
            signals = (directory / "signals.csv").read_text(encoding="utf-8")
            self.assertIn(QUESTION + "555", signals)

            stale = _trendradar_db(
                Path(raw) / "2020-01-01.db",
                [("RAG 旧数据", "zhihu", 1, QUESTION + "556")],
                created_at="2020-01-01 09:00:00")
            with patch.object(hotspot_route, "collect", side_effect=collect_with_empty_public):
                stale_out = zhihu_ops.hotspots(ROOT, collect=True, limit=5, timeout=1.0,
                                               trendradar_db=str(stale))
            self.assertEqual(stale_out["observations"], [])
            self.assertEqual(stale_out["collection"]["stale_sources"], ["trendradar-sqlite"])
            self.assertGreater(stale_out["collection"]["rejected_by_reason"].get("STALE_SOURCE", 0), 0)
            self.assertEqual(stale_out["report"]["source_state"], "NOT_RUN")

            missing = Path(raw) / "missing.db"
            with patch.object(hotspot_route, "collect", side_effect=collect_with_empty_public):
                missing_out = zhihu_ops.hotspots(ROOT, collect=True, limit=5, timeout=1.0,
                                                 trendradar_db=str(missing))
            self.assertEqual(missing_out["observations"], [])
            self.assertEqual(missing_out["report"]["source_state"], "NOT_RUN")
            self.assertTrue(any(item.get("source_id") == "trendradar-sqlite" and
                                item.get("error_code") == "SOURCE_UNAVAILABLE_STATE"
                                for item in missing_out["collection"]["failures"]))

    def test_export_requires_verified_claim_evidence_before_native_handoff(self):
        local = ROOT / "projects" / "_local"
        local.mkdir(exist_ok=True)
        path = local / ("test-zhihu-claims-" + uuid4().hex)
        try:
            args = SimpleNamespace(slug=path.name, format="article", input=None,
                                   question=None, select=False, topic="技术",
                                   thesis="这是合成测例", title="一条可核技术观察",
                                   source=["https://example.invalid/source"],
                                   image_channel="existing")
            zhihu_ops.start(ROOT, args)
            _review_fixture(path)
            graphic = path / "graphic-input.json"
            item = json.loads(graphic.read_text(encoding="utf-8"))
            item["zhihu_native"]["ai_assistance"] = "no"
            graphic.write_text(json.dumps(item), encoding="utf-8")
            item["audience"] = "需要复核方法的读者"
            item["content_value"] = "给出可核查的合成技术观察"
            graphic.write_text(json.dumps(item), encoding="utf-8")
            (path / "draft.md").write_text(
                "# 一条可核技术观察\n\n这是合成测例，核心判断是技术观察需要证据与适用边界。"
                " [一](https://example.invalid/one)"
                " [二](https://example.invalid/two) [三](https://example.invalid/three)\n\n"
                "## 论证\n\n基于公开材料说明判断依据与取舍。\n\n"
                "## 适用边界\n\n仅用于合成测试，不代表真实平台验证。\n",
                encoding="utf-8")
            copy_review.decide_graphic_bundle(path, reviewer="Synthetic Reviewer",
                                             opinion="template claims reviewed",
                                             reviewed_at="2026-12-18T00:01:00Z",
                                             repo_root=ROOT)
            handoff = write_handoff(path, _build(path, platform="zhihu"))
            package = build_package(path, handoff, graphic, ROOT, ROOT, bundle_root=ROOT)
            write_package(path, package, ROOT)
            self.assertEqual(zhihu_ops.resume(ROOT, path.name)["status"], "NEEDS_CLAIM_EVIDENCE")
            with self.assertRaisesRegex(ValueError, "NEEDS_CLAIM_EVIDENCE"):
                zhihu_ops.export(ROOT, path.name)
            _add_claims(path)
            self.assertEqual(zhihu_ops.resume(ROOT, path.name)["status"], "NEEDS_APPROVED_PACKAGE")
        finally:
            if path.is_dir():
                shutil.rmtree(path)

    def test_question_screening_uses_substance_and_treats_keywords_as_hints(self):
        report = zhihu.candidates(ROOT, [FIXTURE])
        candidate = report["candidates"][0]
        self.assertEqual(candidate["decision"], "ANSWER")
        self.assertTrue(candidate["keyword_hints_only"])
        self.assertEqual(candidate["fit_basis"], "keyword_hint")
        self.assertEqual(candidate["missing"], [])
        no_keyword = {**FIXTURE, "title": "怎样整理一套个人知识管理流程？",
                      "question_detail": "希望长期复用",
                      "reader_need": "读者需要能落地的整理流程与例子",
                      "owner_fit": "本人长期维护知识库，能提供真实实践与边界",
                      "owner_contribution": "本人长期维护一组知识库模板",
                      "with_kw": False}
        no_keyword.pop("with_kw")
        result = zhihu.candidates(ROOT, [no_keyword])["candidates"][0]
        self.assertEqual(result["matched_terms"], [])
        self.assertEqual(result["decision"], "ANSWER")
        self.assertEqual(result["fit_basis"], "owner_fit")
        missing = zhihu.candidates(ROOT, [{**FIXTURE, "reader_need": ""}])["candidates"][0]
        self.assertEqual(missing["decision"], "OBSERVE")
        self.assertIn("reader_need", missing["missing"])
        no_fit = zhihu.candidates(ROOT, [{**FIXTURE, "title": "水果怎么保存？"}])["candidates"][0]
        self.assertEqual(no_fit["decision"], "OBSERVE")
        self.assertEqual(no_fit["fit_basis"], "none")

    def test_answer_opening_accepts_direct_paragraph_and_rejects_preamble(self):
        ctx = {**zhihu.native_context(ROOT, "answer", question=QUESTION, selection="0" * 64),
               "ai_assistance": "no"}
        pkg = {"title": "如何评估 RAG 技术？", "summary": "", "cover": None}
        natural = "评估 RAG 系统时应先固定样本，再对照召回质量与证据。\n\n补充说明：[一](https://example.invalid/one)"
        self.assertEqual(zhihu.native_body(ctx, pkg, natural), natural)
        headed = "# 标题\n\n## 直接回答\n先给结论。\n\n展开说明。"
        self.assertEqual(zhihu.native_body(ctx, pkg, headed), headed)
        for bad in ("先做背景介绍，本文会从多个角度展开说明这个问题。",
                    "这是一个关于 RAG 技术的问题，下面会详细说明。",
                    "## 直接回答", "## 背景\n\n这里介绍背景。", "太短"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "直接回答"):
                zhihu.native_body(ctx, pkg, bad)

    def test_answer_review_flags_off_topic_unsupported_repetition_and_missing_increment(self):
        from contentops.platforms import zhihu_review
        local = ROOT / "projects" / "_local"
        local.mkdir(exist_ok=True)
        path = local / ("test-zhihu-review-a-" + uuid4().hex)
        with tempfile.TemporaryDirectory() as raw:
            source = Path(raw) / "obs.json"
            fixture = {**FIXTURE,
                       "existing_answers": [{"url": QUESTION + "/answer/567",
                                             "summary": "先按固定样本划分召回集，再以人工标注计算召回率和精确率，最后对照基线"}]}
            source.write_text(json.dumps([fixture], ensure_ascii=False), encoding="utf-8")
            try:
                zhihu_ops.start(ROOT, SimpleNamespace(
                    slug=path.name, format="answer", input=source, question=QUESTION,
                    select=True, topic="RAG 评估", thesis="固定样本加人工标注更可靠",
                    title=None, source=[], image_channel="existing"))
                _add_claims(path)
                good = ("## 直接回答\n评估 RAG 应固定样本，维护一组样本并按召回质量对照证据。\n\n"
                        "可核查来源：[一](https://example.invalid/one) [二](https://example.invalid/two)。\n")
                (path / "draft.md").write_text(good, encoding="utf-8")
                ok = zhihu_review.review_project(path)
                self.assertTrue(ok["ok"])
                self.assertFalse(ok["content_quality_passed"])
                self.assertTrue(ok["human_review_required"])
                self.assertEqual(ok["status"], "READY_FOR_HUMAN_REVIEW")

                (path / "draft.md").write_text(
                    "## 直接回答\n今天天气不错，适合去公园散步和晒太阳。\n\n"
                    "[一](https://example.invalid/one)\n", encoding="utf-8")
                off = zhihu_review.review_project(path)
                self.assertIn("OFF_TOPIC_SIGNAL", {item["code"] for item in off["findings"]})

                (path / "draft.md").write_text(good + "\n研究表明，该方法能提升 50% 的召回率。\n",
                                               encoding="utf-8")
                unsupported = zhihu_review.review_project(path)
                self.assertIn("UNSUPPORTED_CLAIM_SIGNAL",
                              {item["code"] for item in unsupported["findings"]})
                (path / "draft.md").write_text(
                    good + "\n研究表明，该方法能提升 50% 的召回率"
                    " [来源](https://example.invalid/paper)。\n", encoding="utf-8")
                supported = zhihu_review.review_project(path)
                self.assertNotIn("UNSUPPORTED_CLAIM_SIGNAL",
                                 {item["code"] for item in supported["findings"]})

                (path / "draft.md").write_text(
                    "## 直接回答\n" + fixture["existing_answers"][0]["summary"] + "。"
                    " [一](https://example.invalid/one)\n", encoding="utf-8")
                repeated = zhihu_review.review_project(path)
                codes = {item["code"] for item in repeated["findings"]}
                self.assertIn("REPETITION_SIGNAL", codes)
                (path / "draft.md").write_text(
                    "## 直接回答\n评估 RAG 应固定流程并按召回质量对照证据。\n\n"
                    "[一](https://example.invalid/one)\n", encoding="utf-8")
                missing_increment = zhihu_review.review_project(path)
                self.assertIn("ORIGINAL_INCREMENT_MISSING",
                              {item["code"] for item in missing_increment["findings"]})
            finally:
                if path.is_dir():
                    shutil.rmtree(path)

    def test_article_review_checks_context_argument_evidence_structure_and_boundary(self):
        from contentops.platforms import zhihu_review
        local = ROOT / "projects" / "_local"
        local.mkdir(exist_ok=True)
        path = local / ("test-zhihu-review-art-" + uuid4().hex)
        try:
            zhihu_ops.start(ROOT, SimpleNamespace(
                slug=path.name, format="article", input=None, question=None, select=False,
                topic="RAG 评估方法", thesis="可核技术观察需要证据与适用边界",
                title="RAG 评估：样本、证据与边界",
                source=["https://example.invalid/source"], image_channel="existing"))
            _add_claims(path)
            graphic = path / "graphic-input.json"
            item = json.loads(graphic.read_text(encoding="utf-8"))
            item.update({"summary": "说明 RAG 评估需要证据与边界",
                         "audience": "需要评估方法的开发者",
                         "content_value": "给出可复核的评估框架与边界",
                         "cover": {"asset_id": "c1"}})
            graphic.write_text(json.dumps(item, ensure_ascii=False), encoding="utf-8")
            good = ("# RAG 评估：样本、证据与边界\n\n"
                    "可核技术观察需要证据与适用边界，而不仅是单一指标。"
                    " [一](https://example.invalid/one) [二](https://example.invalid/two)\n\n"
                    "## 论点与证据\n\n固定样本并核对来源后，再比较召回质量。\n\n"
                    "## 适用边界\n\n方法只适用于可标注样本，结果不代表所有线上流量。\n")
            (path / "draft.md").write_text(good, encoding="utf-8")
            ok = zhihu_review.review_project(path)
            self.assertTrue(ok["ok"])
            self.assertNotIn("ARTICLE_BOUNDARY_MISSING",
                             {entry["code"] for entry in ok["findings"]})

            (path / "draft.md").write_text("这个工具很好用，值得关注。", encoding="utf-8")
            item["summary"] = ""
            item["audience"] = ""
            item["content_value"] = ""
            item["cover"] = None
            graphic.write_text(json.dumps(item, ensure_ascii=False), encoding="utf-8")
            bad = zhihu_review.review_project(path)
            codes = {entry["code"] for entry in bad["findings"]}
            self.assertFalse(bad["ok"])
            for code in ("ARTICLE_METADATA_MISSING", "NO_VISIBLE_EVIDENCE",
                         "ARTICLE_STRUCTURE_WEAK", "ARTICLE_THESIS_MISSING",
                         "ARTICLE_BOUNDARY_MISSING"):
                self.assertIn(code, codes)
        finally:
            if path.is_dir():
                shutil.rmtree(path)

    def test_comment_advice_uses_answer_context_and_correction_stays_unverified(self):
        answer = "## 直接回答\nRAG 评测集需要固定样本与人工标注。\n\n召回率按标注计算为 0.85。"
        follow = zhihu.comment_advice(
            kind="auto", question_unsolved=True, added_value=True, exchange_ended=False,
            text="你的 RAG 评测集是怎么做的？", comment_id="q1", answer_text=answer)
        self.assertEqual(follow["kind"], "question")
        self.assertTrue(follow["context"]["answer_provided"])
        self.assertTrue(follow["context"]["answer_matched"])
        self.assertIn("原回答中的", follow["reply_draft"])
        self.assertIn("RAG", follow["context"]["answer_excerpt"])
        self.assertTrue(follow["draft_requires_human_edit"])
        self.assertFalse(follow["outbound"])
        correction = zhihu.comment_advice(
            kind="auto", question_unsolved=True, added_value=True, exchange_ended=False,
            text="召回率 0.85 这个数字不对", comment_id="c1", answer_text=answer)
        self.assertEqual(correction["kind"], "correction")
        self.assertTrue(correction["context"]["answer_matched"])
        self.assertTrue(correction["correction_verification_required"])
        self.assertEqual(correction["verification_status"], "NOT_VERIFIED")
        self.assertIn("核对", correction["reply_draft"])
        off = zhihu.comment_advice(
            kind="auto", question_unsolved=True, added_value=True, exchange_ended=False,
            text="请问前端页面怎么布局？", comment_id="c2", answer_text=answer)
        self.assertFalse(off["context"]["answer_matched"])
        self.assertIn("answer_context_not_matched", off["context"]["unknowns"])
        no_context = zhihu.comment_advice(
            kind="question", question_unsolved=True, added_value=True, exchange_ended=False,
            text="请问怎么用？", comment_id="c3")
        self.assertIn("answer_not_provided", no_context["context"]["unknowns"])
        batch = zhihu.comment_batch(
            ROOT, [{"comment_id": "c1", "text": "RAG 评测集怎么做的？",
                    "question_unsolved": True, "added_value": True, "exchange_ended": False}],
            answer_text=answer, thread=["上一轮的追问：请说明样本量"])
        self.assertTrue(batch["items"][0]["context"]["answer_matched"])
        self.assertEqual(batch["items"][0]["context"]["thread_turns"], 1)
        with self.assertRaises(ValueError):
            zhihu.comment_advice(kind="question", question_unsolved=True, added_value=True,
                                 exchange_ended=False, text="x", thread=["t"] * 11)

    def test_claim_evidence_pin_and_recheck_detect_local_snapshot_change(self):
        from contentops.workflow import claim_evidence, copy_review
        with tempfile.TemporaryDirectory() as raw:
            project = Path(raw) / "claim-project"
            (project / "00_brief").mkdir(parents=True)
            (project / "draft.md").write_text("draft", encoding="utf-8")
            (project / "graphic-input.json").write_text("{}", encoding="utf-8")
            claim_evidence.initialize(project)
            _add_claims(project)
            unpinned = claim_evidence.recheck(project)
            self.assertEqual(unpinned["state"], "UNPINNED")
            pinned = claim_evidence.pin(project)
            self.assertEqual(pinned["state"], "PINNED")
            self.assertEqual(claim_evidence.recheck(project)["state"], "UNCHANGED")
            before = copy_review.copy_fingerprint(project)
            source = project / "claims" / "sources" / "s1.txt"
            source.write_text(source.read_text(encoding="utf-8") + "补充一句新事实。",
                              encoding="utf-8")
            changed = claim_evidence.recheck(project)
            self.assertEqual(changed["state"], "CHANGED")
            self.assertEqual(changed["counts"]["CHANGED"], 1)
            self.assertNotEqual(before, copy_review.copy_fingerprint(project))
            self.assertFalse(claim_evidence.check(project)["ok"])
            self.assertFalse(changed["network_used"])
            self.assertFalse(changed["auto_monitor"])


    def test_export_blocks_on_draft_review_findings_even_after_copy_review(self):
        local = ROOT / "projects" / "_local"
        local.mkdir(exist_ok=True)
        path = local / ("test-zhihu-review-gate-" + uuid4().hex)
        try:
            zhihu_ops.start(ROOT, SimpleNamespace(
                slug=path.name, format="article", input=None, question=None, select=False,
                topic="RAG 评估方法", thesis="可核技术观察需要证据与适用边界",
                title="RAG 评估：样本、证据与边界",
                source=["https://example.invalid/source"], image_channel="existing"))
            _add_claims(path)
            _review_fixture(path)
            graphic = path / "graphic-input.json"
            item = json.loads(graphic.read_text(encoding="utf-8"))
            item["zhihu_native"]["ai_assistance"] = "no"
            graphic.write_text(json.dumps(item, ensure_ascii=False), encoding="utf-8")
            (path / "draft.md").write_text("这个工具很好用，值得关注。", encoding="utf-8")
            copy_review.decide_graphic_bundle(
                path, reviewer="Synthetic Reviewer", opinion="synthetic off-topic fixture",
                reviewed_at="2026-12-18T00:02:00Z", repo_root=ROOT)
            handoff = write_handoff(path, _build(path, platform="zhihu"))
            package = build_package(path, handoff, graphic, ROOT, ROOT, bundle_root=ROOT)
            write_package(path, package, ROOT)
            self.assertEqual(zhihu_ops.resume(ROOT, path.name)["status"], "NEEDS_DRAFT_REVIEW")
            with self.assertRaisesRegex(ValueError, "NEEDS_DRAFT_REVIEW"):
                zhihu_ops.export(ROOT, path.name)
        finally:
            if path.is_dir():
                shutil.rmtree(path)

    def test_heuristic_review_false_positives_and_false_negatives_are_advisory(self):
        from contentops.platforms import zhihu_review
        local = ROOT / "projects" / "_local"
        local.mkdir(exist_ok=True)
        path = local / ("test-zhihu-review-limits-" + uuid4().hex)
        observation = {**FIXTURE,
                       "title": "如何衡量检索增强生成系统的质量？",
                       "question_detail": "",
                       "reader_need": "读者想知道有哪些可复现的衡量办法",
                       "owner_fit": "账号技术科普定位，本人长期维护评测样本",
                       "existing_answers": [{"url": QUESTION + "/answer/999",
                                             "summary": "只列出工具清单，没有说明怎样衡量效果"}]}
        with tempfile.TemporaryDirectory() as raw:
            source = Path(raw) / "obs.json"
            source.write_text(json.dumps([observation], ensure_ascii=False), encoding="utf-8")
            try:
                zhihu_ops.start(ROOT, SimpleNamespace(
                    slug=path.name, format="answer", input=source,
                    question=observation["url"], select=True, topic="评测",
                    thesis="评测设计决定结论", title=None, source=[],
                    image_channel="existing"))
                _add_claims(path)
                # False positive: a valid paraphrase with no shared term is flagged,
                # but the heuristic no longer blocks the human review path.
                (path / "draft.md").write_text(
                    "先固定测试集，再用人工标注计算召回表现，最后与基线对照并说明局限。"
                    " [一](https://example.invalid/one)\n", encoding="utf-8")
                paraphrase = zhihu_review.review_project(path)
                flagged = {item["code"]: item for item in paraphrase["findings"]}
                self.assertIn("OFF_TOPIC_SIGNAL", flagged)
                self.assertEqual(flagged["OFF_TOPIC_SIGNAL"]["severity"], "review_required")
                self.assertTrue(paraphrase["ok"])
                self.assertFalse(paraphrase["content_quality_passed"])
                # False negative: keyword + link presence can pass every blocking check
                # without proving relevance or quality; human review remains mandatory.
                (path / "draft.md").write_text(
                    "## 直接回答\n检索增强生成系统的质量取决于评测设计，这里先给结论。\n\n"
                    "业内普遍认为这种方法效果很好。 [一](https://example.invalid/one)\n",
                    encoding="utf-8")
                keyword_only = zhihu_review.review_project(path)
                codes = {item["code"] for item in keyword_only["findings"]}
                self.assertTrue(keyword_only["ok"])
                self.assertNotIn("OFF_TOPIC_SIGNAL", codes)
                self.assertNotIn("UNSUPPORTED_CLAIM_SIGNAL", codes)
                self.assertFalse(keyword_only["content_quality_passed"])
                self.assertTrue(keyword_only["human_review_required"])
                self.assertTrue(keyword_only["limitations"])
                # False positive: a personal-experience number is flagged heuristically
                # but is not treated as a blocking factual defect.
                (path / "draft.md").write_text(
                    "## 直接回答\n检索增强生成系统的质量取决于评测设计，"
                    "我把自己的等待时间降低了 50%。\n\n[一](https://example.invalid/one)\n",
                    encoding="utf-8")
                personal = zhihu_review.review_project(path)
                personal_flag = {item["code"]: item for item in personal["findings"]}
                self.assertIn("UNSUPPORTED_CLAIM_SIGNAL", personal_flag)
                self.assertEqual(personal_flag["UNSUPPORTED_CLAIM_SIGNAL"]["severity"],
                                 "review_required")
                self.assertTrue(personal["ok"])
            finally:
                if path.is_dir():
                    shutil.rmtree(path)

if __name__ == "__main__":
    unittest.main()
