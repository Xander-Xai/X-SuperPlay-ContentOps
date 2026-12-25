"""Synthetic offline tests; no real account actions."""
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import editorial_ops as ops


class EditorialTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = ops.init(Path(tmp.name))
        self.topic = dict(zip(ops.FIELDS["topics.csv"], [
            "agent", "x-superplay-english", "x", "text", "developers", "recovery",
            "agent-series", "What failed?", "Discuss", "2026-11-26",
            "10", "low", "Founder", "9", "9", "9", "9", "9", "9"]))
        self.signal = dict(zip(ops.FIELDS["signals.csv"], [
            "s1", "agent", "issue", "https://example.org/issue/1",
            "2026-11-26T00:00:00+08:00", "Synthetic problem"]))

    def add(self, name, row):
        with (self.directory / name).open("a", encoding="utf-8", newline="") as f:
            csv.DictWriter(f, fieldnames=ops.FIELDS[name]).writerow(row)

    def test_dedup_and_plan(self):
        self.add("signals.csv", self.signal)
        self.add("signals.csv", dict(self.signal, signal_id="s2"))
        self.add("topics.csv", self.topic)
        ops.init(self.directory)
        report = ops.plan(self.directory)
        item = report["queue"][0]
        self.assertEqual(item["decision"], "CANDIDATE")
        self.assertEqual(item["unique_source_urls"], 1)
        self.assertEqual(item["cost_lane"], "L1")
        self.assertEqual(item["score"], 90)
        self.assertFalse(item["publish_authorized"])
        ops.save(self.directory, report)
        self.assertTrue((self.directory / "editorial-plan.json").is_file())

    def test_score_explanation(self):
        # The plan must explain a decision, not only state a score: which
        # weighted dimension is weakest and how far the next band is.
        self.add("signals.csv", self.signal)
        self.add("topics.csv", self.topic)
        item = ops.plan(self.directory)["queue"][0]
        self.assertEqual(item["score"], 90)
        self.assertEqual(item["weakest_dimension"], "commercial")
        self.assertEqual(sum(item["score_breakdown"].values()), item["score"] * 10)
        self.assertIn("CANDIDATE", item["next_gate"])

    def test_search_finds_history_across_ledgers(self):
        self.add("signals.csv", self.signal)
        self.add("topics.csv", self.topic)
        self.assertEqual(ops.search(self.directory, "nonexistent-xyz"), [])
        hits = ops.search(self.directory, "agent")
        tables = {h["table"] for h in hits}
        self.assertIn("signals.csv", tables)
        self.assertIn("topics.csv", tables)
        self.assertTrue(all(h["line"] >= 2 for h in hits))
        with self.assertRaises(ValueError):
            ops.search(self.directory, "")

    def test_quick_create_needs_human_scores_then_scores(self):
        # 4 operator inputs replace 19 hand-typed fields; the six subjective
        # scores are never invented -- they start as NEEDS_SCORING.
        result = ops.quick_create(
            self.directory, topic="Easel 冻结", account="x-superplay-english",
            platform="x", format="text", source_url="https://example.org/a")
        self.assertEqual(result["fields_total"], 19)
        self.assertEqual(len(result["fields_from_operator"]), 4)
        self.assertTrue(result["signal_added"])
        item = ops.plan(self.directory)["queue"][0]
        self.assertEqual(item["decision"], "NEEDS_SCORING")
        self.assertIsNone(item["score"])
        ops.score(self.directory, item["id"],
                  {"demand": 9, "reach": 9, "fit": 9,
                   "originality": 9, "evidence": 9, "commercial": 9})
        self.assertEqual(ops.plan(self.directory)["queue"][0]["decision"], "CANDIDATE")

    def test_quick_create_rejects_partial_scores(self):
        ops.quick_create(self.directory, topic="x-partial", account="x-superplay-english",
                         platform="x", format="text")
        item = ops.plan(self.directory)["queue"][0]
        ops.score(self.directory, item["id"], {"demand": 5})
        with self.assertRaises(ValueError):
            ops.plan(self.directory)  # a lone score is neither all-6 nor all -1

    def test_ops_brief_combines_queue_and_project_stage(self):
        import ops_brief
        ops.quick_create(self.directory, topic="brief-test", account="x-superplay-english",
                         platform="x", format="text")
        projects = Path(self.directory) / "projects"
        receipts = projects / "demo" / "receipts"
        receipts.mkdir(parents=True)
        (receipts / "human-review.json").write_text(
            json.dumps({"state": "PENDING_FOUNDER_REVIEW"}), encoding="utf-8")
        brief = ops_brief.build(Path(self.directory), projects)
        stages = {p["project"]: p["stage"] for p in brief["projects"]}
        # A receipt-shaped file without account/current film is not
        # a reviewable video edition. Old APPROVED/metrics labels must not
        # promote it or advertise publication.
        self.assertEqual(stages.get("demo"), "BLOCKED")
        (receipts / "human-review.json").write_text('{"decision": "APPROVED"}', encoding="utf-8")
        (receipts / "metrics-review.json").write_text('{}', encoding="utf-8")
        self.assertEqual(ops_brief._project_stage(receipts.parent)["stage"], "BLOCKED")
        self.assertIn("NEEDS_SCORING", brief["editorial"]["by_decision"])
        text = ops_brief.render_text(brief)
        self.assertIn("今日运营简报", text)
        self.assertIn("demo", text)
        self.assertFalse(brief["publish_authorized"])

    def test_ops_brief_video_and_graphic_days_preserve_both_next_steps(self):
        import ops_brief
        from unittest.mock import patch

        projects = Path(self.directory) / "projects"
        old = projects / "_local" / "video-old" / "receipts"
        old.mkdir(parents=True)
        (old / "human-review.json").write_text('{"decision":"APPROVED"}', encoding="utf-8")
        (old / "metrics-review.json").write_text('{}', encoding="utf-8")
        matrix = {
            "state": "OK", "day": "2026-12-25", "total": 1,
            "ready": 0, "blocked": 0, "skipped": 0, "missing_inputs": [],
            "distribution": {"warnings": ["FIRST_RELEASE_NOT_DECLARED: fixture"]},
            "targets": [{"platform": "x", "account": "x-superplay-1024",
                         "workflow": {"stage": "AWAITING_MANUAL_PUBLICATION", "reasons": []}}],
        }
        health = {"state": "OK", "summary": {"total": 7, "ready_local": 0,
                                              "rules_fresh": False},
                  "live_login_verified": False, "network_called": False}
        with patch.object(ops_brief, "_graphic_matrix", return_value=matrix), \
                patch.object(ops_brief, "_channel_health", return_value=health):
            brief = ops_brief.build(Path(self.directory), projects)
        self.assertEqual(brief["projects"][0]["stage"], "BLOCKED")
        self.assertFalse(brief["publish_authorized"])
        steps = ops_brief._next_steps(brief)
        self.assertEqual(sum("video-old" in item for item in steps), 1)
        self.assertTrue(any("AWAITING_MANUAL_PUBLICATION" in item for item in steps))
        for view in (ops_brief.render_text(brief), ops_brief.render_html(brief)):
            self.assertIn("video-old", view)
            self.assertIn("FIRST_RELEASE_NOT_DECLARED", view)
            self.assertIn("rules_fresh=false", view)
            self.assertIn("live_login_verified=false", view)

    def test_ops_brief_needs_a_readable_graphic_pair_and_handles_cp1252(self):
        from process_utils import hidden_run

        import os
        from test_graphic_workflow import ROOT, _project, _handoff, _input
        from contentops.graphic import build_package, write_package

        data = Path(self.directory)
        project = data / "projects" / "图文简报审阅"
        project.mkdir(parents=True)
        _project(project)
        package = build_package(project, _handoff(project), _input(project), ROOT)
        write_package(project, package)
        (data / "editorial-plan.json").write_text('{"queue": []}', encoding="utf-8")

        def brief(*args):
            run = hidden_run([sys.executable, str(ROOT / "scripts/ops_brief.py"),
                              "--data-dir", str(data), "--projects", str(project.parent),
                              *args], capture_output=True, text=False,
                             env=dict(os.environ, PYTHONIOENCODING="cp1252"), timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr)
            return run.stdout.decode("utf-8")

        def stage():
            projects = json.loads(brief("--json"))["projects"]
            return next(p["stage"] for p in projects if p["project"] == project.name)

        self.assertEqual(stage(), "AWAITING_REVIEW")
        self.assertIn("今日运营简报", brief())
        preview = project / "receipts/graphic-preview.md"
        original = preview.read_text(encoding="utf-8")
        preview.write_text("# 另一个项目\n" + original, encoding="utf-8")
        self.assertEqual(stage(), "GRAPHIC_REVIEW_INCOMPLETE")
        preview.unlink()
        self.assertEqual(stage(), "GRAPHIC_REVIEW_INCOMPLETE")
        self.assertIn("inspect or rebuild", brief())
        package = project / "receipts/graphic-package.json"
        package.write_text("{", encoding="utf-8")
        preview.write_text(original, encoding="utf-8")
        self.assertEqual(stage(), "GRAPHIC_REVIEW_INCOMPLETE")
        package.unlink()
        (project / "receipts/m5-run.json").write_text('{"mode": "STRICT"}', encoding="utf-8")
        # This is an explicit graphic project, not a current video slot.
        # An orphan M5 receipt must not conceal the incomplete graphic pair.
        self.assertEqual(stage(), "GRAPHIC_REVIEW_INCOMPLETE")
        # A zero-byte MP4 is not a current video, and must not change the graph status.
        final = project / "final"
        final.mkdir(exist_ok=True)
        (final / "review.mp4").touch()
        self.assertEqual(stage(), "GRAPHIC_REVIEW_INCOMPLETE")
        package.write_text("{", encoding="utf-8")
        self.assertEqual(stage(), "GRAPHIC_REVIEW_INCOMPLETE")


    def test_no_evidence(self):
        self.add("topics.csv", self.topic)
        self.assertEqual(ops.plan(self.directory)["queue"][0]["decision"], "NEEDS_EVIDENCE")

    def test_invalid_score(self):
        self.add("topics.csv", dict(self.topic, demand="11"))
        with self.assertRaises(ValueError):
            ops.plan(self.directory)

    def test_wrong_platform(self):
        self.add("topics.csv", dict(self.topic, platform="douyin"))
        with self.assertRaises(ValueError):
            ops.plan(self.directory)

    def test_bad_source(self):
        self.add("signals.csv", dict(self.signal, source_url="https://user:pw@example.org/a"))
        with self.assertRaises(ValueError):
            ops.plan(self.directory)

    def test_cost(self):
        self.assertEqual(ops.lane(10, "high"), "L3")
        self.assertEqual(ops.lane(45, "low"), "L2")

    def test_hotspot_import(self):
        path = self.directory / "candidates.json"
        candidate = {"url": self.signal["source_url"],
                     "title": "Synthetic", "collected_at": self.signal["observed_at"],
                     "relevance": {"accepted": True}}
        candidate["candidate_id"] = ops.hotspot_identity("x-superplay-english", candidate)
        other = dict(candidate, candidate_id=ops.hotspot_identity("other", candidate))
        path.write_text(json.dumps([candidate, other]), encoding="utf-8")
        self.assertEqual(ops.import_hotspots(self.directory, path, "agent", "x-superplay-english")["added"], 1)
        self.assertEqual(ops.import_hotspots(self.directory, path, "agent", "x-superplay-english")["added"], 0)

    def test_dashboard_and_handoff(self):
        self.add("signals.csv", self.signal)
        self.add("topics.csv", dict(self.topic, angle="<script>alert(1)</script>"))
        report = ops.plan(self.directory)
        ops.dashboard(self.directory, report)
        page = (self.directory / "editorial-workspace.html").read_text(encoding="utf-8")
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<script>", page)
        ident = report["queue"][0]["id"]
        with self.assertRaises(ValueError):
            ops.prepare_handoff(self.directory, report, ident, "Founder", False)
        result = ops.prepare_handoff(self.directory, report, ident, "Founder", True)
        self.assertEqual(result["route_target"], "x_daily.start_topic")
        self.assertEqual(result["route_mode"], "USER_TOPIC")
        self.assertEqual(result["source_urls"], [self.signal["source_url"]])
        self.assertIn("--source-url", result["argv"])
        self.assertIn(self.signal["source_url"], result["argv"])
        self.assertIn("--candidate-id", result["argv"])
        self.assertIn(ident, result["argv"])
        self.assertFalse(result["publish_authorized"])

    def test_explicit_router_execution(self):
        from types import SimpleNamespace
        self.add("signals.csv", self.signal)
        self.add("topics.csv", self.topic)
        report = ops.plan(self.directory)
        ident = report["queue"][0]["id"]
        calls = []
        def runner(argv, **kw):
            calls.append(argv)
            intent = {
                "schema": "contentops.content-intent/v1",
                "account_id": self.topic["account"],
                "route_mode": "USER_TOPIC",
                "topic": self.topic["angle"],
                "content_angle": self.topic["hook"],
                "source_artifact_refs": [self.signal["source_url"]],
                "approval_status": "pending",
                "route_context": {
                    "mode": "USER_TOPIC", "candidate_id": ident,
                    "topic_origin": "USER_INPUT",
                    "detail": {"source": "x_daily.start_topic", "candidate_id": ident},
                },
            }
            return SimpleNamespace(returncode=0, stdout=json.dumps({
                "schema": "contentops.x-daily-topic/v1",
                "intent": intent, "intent_id": "INTENT-FIXTURE",
                "intent_digest": "digest-fixture", "topic": self.topic["angle"],
                "route_mode": "USER_TOPIC",
                "account_slug": self.topic["account"]}))
        with self.assertRaises(ValueError):
            ops.route(self.directory, report, ident, "Founder", False, runner)
        result = ops.route(self.directory, report, ident, "Founder", True, runner)
        self.assertEqual(result["status"], "ROUTED_FOR_HUMAN_REVIEW")
        self.assertEqual(result["route_target"], "x_daily.start_topic")
        self.assertEqual(result["router_intent_id"], "INTENT-FIXTURE")
        self.assertEqual(result["content_intent"]["candidate_id"], ident)
        self.assertEqual(result["content_intent"]["source_artifact_refs"],
                         [self.signal["source_url"]])
        self.assertIn("--json", calls[0])
        self.assertTrue(calls[0][1].endswith("x_daily.py"))
        self.assertIn("--candidate-id", calls[0])
        self.assertIn(ident, calls[0])
        self.assertIn("--source-url", calls[0])
        self.assertIn(self.signal["source_url"], calls[0])
        self.assertFalse(result["publish_authorized"])
        with self.assertRaises(ValueError):
            ops.route(self.directory, report, ident, "Founder", True, runner)
        self.assertEqual(len(calls), 1)

    def test_x_route_rejects_a_mismatched_intent_candidate(self):
        from types import SimpleNamespace
        self.add("signals.csv", self.signal)
        self.add("topics.csv", self.topic)
        report = ops.plan(self.directory)
        ident = report["queue"][0]["id"]
        def bad_runner(argv, **kw):
            return SimpleNamespace(returncode=0, stdout=json.dumps({
                "schema": "contentops.x-daily-topic/v1",
                "intent": {
                    "schema": "contentops.content-intent/v1",
                    "account_id": self.topic["account"],
                    "route_mode": "USER_TOPIC",
                    "topic": self.topic["angle"],
                    "content_angle": self.topic["hook"],
                    "source_artifact_refs": [self.signal["source_url"]],
                    "approval_status": "pending",
                    "route_context": {"mode": "USER_TOPIC",
                                      "candidate_id": "wrong-candidate",
                                      "topic_origin": "USER_INPUT",
                                      "detail": {"source": "x_daily.start_topic",
                                                 "candidate_id": "wrong-candidate"}},
                },
                "intent_id": "INTENT-BAD", "intent_digest": "bad",
                "route_mode": "USER_TOPIC", "account_slug": self.topic["account"]}))
        result = ops.route(self.directory, report, ident, "Founder", True, bad_runner)
        self.assertEqual(result["status"], "RECONCILIATION_REQUIRED")
        self.assertNotIn("router_intent_id", result)

    def test_safe_file_normalizes_directory(self):
        nested = self.directory / "nested"
        nested.mkdir()
        alias = nested / ".."
        self.assertEqual(ops.safe_file(alias, "signals.csv"), self.directory / "signals.csv")
        with self.assertRaises(ValueError):
            ops.safe_file(alias, "../outside.csv")

    def test_local_only(self):
        with self.assertRaises(ValueError):
            ops.local_dir(ops.ROOT / "docs")


if __name__ == "__main__":
    unittest.main()
