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
        self.assertEqual(stages.get("demo"), "AWAITING_REVIEW")
        self.assertIn("NEEDS_SCORING", brief["editorial"]["by_decision"])
        text = ops_brief.render_text(brief)
        self.assertIn("今日运营简报", text)
        self.assertIn("demo", text)
        self.assertFalse(brief["publish_authorized"])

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

        # The historical fixture has no canonical bound handoff. A matching
        # title and a status flag are not proof of a current preview.
        self.assertEqual(stage(), "REPAIR_HANDOFF")
        self.assertIn("今日运营简报", brief())
        preview = project / "receipts/graphic-preview.md"
        original = preview.read_text(encoding="utf-8")
        preview.write_text("# 另一个项目\n" + original, encoding="utf-8")
        self.assertEqual(stage(), "REPAIR_HANDOFF")
        preview.unlink()
        self.assertEqual(stage(), "REPAIR_HANDOFF")
        self.assertIn("recover the source binding", brief())
        package = project / "receipts/graphic-package.json"
        package.write_text("{", encoding="utf-8")
        preview.write_text(original, encoding="utf-8")
        self.assertEqual(stage(), "REPAIR_HANDOFF")
        package.unlink()
        (project / "receipts/m5-run.json").write_text('{"mode": "STRICT"}', encoding="utf-8")
        # Stale video and metrics markers cannot override an explicit graphic
        # workflow. A separate pure-video project keeps its existing behavior.
        package.write_text("{", encoding="utf-8")
        self.assertEqual(stage(), "REPAIR_HANDOFF")
        video = project.parent / "video-fixture"
        (video / "receipts").mkdir(parents=True)
        (video / "receipts/m5-run.json").write_text('{"mode": "STRICT"}', encoding="utf-8")
        def video_stage():
            return next(p["stage"] for p in json.loads(brief("--json"))["projects"]
                        if p["project"] == video.name)
        self.assertEqual(video_stage(), "IN_PRODUCTION")
        (video / "final").mkdir()
        (video / "final/review.mp4").touch()
        self.assertEqual(video_stage(), "RENDERED")
        (project / "receipts/metrics-review.json").write_text("{}", encoding="utf-8")
        self.assertEqual(stage(), "REPAIR_HANDOFF")
        self.assertEqual(video_stage(), "RENDERED")



    def test_ops_brief_and_studio_share_selected_target_and_read_only_state(self):
        import hashlib
        import os
        from process_utils import hidden_run
        from test_bundle_two_formats import _bundle
        from contentops.content_kernel import GRAPHIC_TEXT, build_handoff, write_handoff
        from contentops.workflow import graphic_studio

        root = Path(__file__).resolve().parents[1]
        data = Path(self.directory)
        projects = data / "projects"
        projects.mkdir()
        (data / "editorial-plan.json").write_text('{"queue": []}', encoding="utf-8")

        def write(path, record):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(record), encoding="utf-8")

        def snapshots():
            return {p.relative_to(projects).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in projects.rglob("*") if p.is_file()}

        def run(script, *args):
            proc = hidden_run([sys.executable, str(root / "scripts" / script), *args, "--json"],
                              capture_output=True, check=False, timeout=60,
                              env=dict(os.environ, PYTHONIOENCODING="cp1252"))
            self.assertIn(proc.returncode, {0, 1})
            return json.loads(proc.stdout)

        def same_stage(project, expected):
            before = snapshots()
            studio = run("graphic_studio.py", "status", "--root", str(root), "--project", str(project))
            brief = run("ops_brief.py", "--data-dir", str(data), "--projects", str(projects))
            stage = next(p for p in brief["projects"] if p["project"] == project.name)
            self.assertEqual(studio["next_action"]["action"], expected)
            self.assertEqual(stage["stage"], expected.upper())
            self.assertEqual(stage["next"], studio["next_action"]["why"])
            self.assertEqual(stage["production_line"], "GRAPHIC_TEXT")
            self.assertFalse(studio["publish_authorized"])
            self.assertFalse(studio["production_ready"])
            self.assertFalse(brief["publish_authorized"])
            self.assertEqual(snapshots(), before)
            return studio, brief

        # Standalone X without receipts, even a single draft: no inferred ID
        # and no default Bundle. Existing files may later include other drafts.
        x = projects / "x-native"
        (x / "posts").mkdir(parents=True)
        (x / "project.yaml").write_text("account_slug: x-superplay-english\n", encoding="utf-8")
        write(x / "posts" / "private-fixture-01.json", {"status": "published"})
        native, brief = same_stage(x, "native_select_content")
        self.assertIn("CURRENT_X_CONTENT_ID", native["next_action"]["missing_inputs"])
        self.assertIsNone(native["next_action"]["command"])
        self.assertNotIn("private-fixture-01", json.dumps(brief))
        write(x / "longform" / "private-fixture-02.json", {"status": "published"})
        write(x / "receipts" / "metrics-review.json", {"fake": True})
        same_stage(x, "native_select_content")
        self.assertFalse((x / "bundle.json").exists())
        # Standalone native brief, not a second Bundle or unpublished video.
        native_target = projects / "native-target"
        write(native_target / "brief.json", {"schema": "contentops.graphic-delivery-brief/v1",
              "platform": "csdn", "account_slug": "x-superplay-future-intelligence", "title": "Fixture"})
        (native_target / "article.md").write_text("A fixture draft.", encoding="utf-8")
        (native_target / "posts").mkdir()
        state, _ = same_stage(native_target, "native_review")
        self.assertEqual(state["steps"]["native"]["platform"], "csdn")
        # Real Bundle bound to a non-default source name: no project/bundle.json.
        # A stale native brief and X record cannot take over that formal target.
        formal = projects / "graphic-formal"
        source = formal / "source" / "approved.json"
        bundle = _bundle()
        write(source, bundle)
        handoff = build_handoff(bundle, "thinktank", GRAPHIC_TEXT, project_slug=formal.name,
                                source_map={bundle["source"]["source_id"]: "fixture"},
                                bundle_path=source, project_dir=formal, platform_id="csdn", registry_root=root)
        write_handoff(formal, handoff)
        write(formal / "brief.json", {"platform": "x"})
        (formal / "longform").mkdir()
        write(formal / "receipts" / "human-review.json", {"decision": "APPROVED"})
        state, _ = same_stage(formal, "prepare_input")
        self.assertTrue(state["steps"]["handoff"])
        self.assertIsNone(state["steps"]["native"])
        bundle["source"]["topic_thesis"] += " revised"
        write(source, bundle)
        same_stage(formal, "repair_handoff")
        invalid = projects / "x-no-account"
        (invalid / "posts").mkdir(parents=True)
        same_stage(invalid, "repair_native_brief")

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
