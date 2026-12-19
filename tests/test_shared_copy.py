"""Shared source and native graphic projection; synthetic fixtures only."""
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from contentops.workflow import shared_copy, preresearch, copy_review
from contentops.content_kernel.handoff import build_handoff, write_handoff, VIDEO, GRAPHIC_TEXT
from contentops.graphic import build_package, write_package, GraphicPackageError
from contentops.platforms.multichannel import MultiChannelAdapter, AdapterError
import graphic_offline
from process_utils import hidden_run, python_executable
from test_script_draft import _sandbox, _approved_topic, TOPIC
from test_graphic_workflow import _project, _input


def write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


class SharedCopyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = _sandbox(str(Path(tmp.name) / "图文 审阅")).resolve()
        self.source = _approved_topic(self.root)
        self.graphic = self.root / "projects" / "graphic"
        self.graphic.mkdir()
        _project(self.graphic)
        preresearch.bind_intent(self.source)
        folder = self.source / preresearch.RESEARCH_DIR
        (folder / "project-reading.md").write_text(
            "# Project read-through\n\n## Files read\n- docs/RUNBOOK.md records stable commands.\n"
            "- scripts/copy_review.py records decisions.\n- src/contentops/workflow/copy_review.py computes fingerprints.\n\n"
            "## Findings\n- A copy decision is bound to a fingerprint.\n", encoding="utf-8")
        (folder / "outline.md").write_text("# Outline\n\n## Topic\n- One source claim.\n\n## Video\n- One shot.\n\n## Graphic\n- One draft preserving the same wording and evidence.\n\n## Evidence\n- Three sources; no measured runtime result or publication claim.\n", encoding="utf-8")
        write(folder / "evidence-list.json", {"schema": "contentops.precopy-research-evidence/v1", "items": [
            {"id": "S1", "kind": "primary", "title": "Fixture one", "url": "https://example.org/a"},
            {"id": "S2", "kind": "primary", "title": "Fixture two", "url": "https://example.org/b"},
            {"id": "S3", "kind": "official", "title": "Fixture three", "url": "https://example.org/c"}]})
        (folder / "boundary.md").write_text("# Boundary\n\nThis phase does not render or publish.\n- `production_ready: false`\n- `publish_authorized: false`\n- Research approval is not copy approval.\n", encoding="utf-8")
        (self.source / preresearch.AUTHOR_DIRECTION).write_text(json.dumps({
            "schema": preresearch.AUTHOR_SCHEMA, "audience": "Synthetic fixture audience",
            "thesis": "Synthetic statement for a test", "basis": "Fixture inputs only",
            "boundary": "No real operating claims", "confirmed_by_author": True,
            "intent_sha256": hashlib.sha256((self.source / preresearch.INTENT_FILE).read_bytes()).hexdigest(),
        }), encoding="utf-8")
        preresearch.approve(self.source, reviewer="Fixture", opinion="synthetic research")
        self.text = "LangGraph uses a graph state."
        self.evidence = self.source / "script" / "evidence.txt"
        self.evidence.parent.mkdir(exist_ok=True)
        self.evidence.write_text(self.text, encoding="utf-8")
        item = {"evidence_id": "E-01", "kind": "document", "sha256": hashlib.sha256(self.evidence.read_bytes()).hexdigest(),
                "logical_path": "project://script/evidence.txt", "permission_scope": "publishable"}
        claim = {"claim_id": "C-01", "revision": 1, "text": self.text, "kind": "source", "assertion_about": "source",
                 "support_status": "SUPPORTED", "permission_scope": "publishable", "limitation": "",
                 "evidence": [item], "appearances": [{"surface": "narration", "text": self.text}]}
        write(self.source / "script/claim-map.json", {"schema": "contentops.claim-map/v1", "map_id": "CM-01", "package_id": self.source.name, "claims": [claim]})
        write(self.source / "script/lines.json", {"schema": "contentops.audio-first-lines/v1", "beats": [{"placement_id": "P-01", "claim_id": "C-01", "text": self.text}]})
        write(self.source / "script/storyboard.json", {"shots": [{"narration": self.text, "claim": "C-01"}]})
        (self.source / "script/master.md").write_text(self.text, encoding="utf-8")
        write(self.source / "00_brief/source-permissions.json", {"schema": "contentops.source-permissions/v1", "permissions": {"E-01": {"permission": "OWNED"}}})
        copy_review.decide(self.source, status_value="APPROVED", reviewer="Fixture", opinion="synthetic copy",
                           reviewed_at="2026-11-26T00:00:00Z")
        bundle = json.loads((ROOT / "projects/bundle-dual-line/bundle.json").read_text(encoding="utf-8"))
        bundle["source"]["topic_thesis"] = TOPIC
        # V7/P0-06: a Bundle is only consumable once a human has approved it. The
        # tracked sample predates that rule, so the fixture is marked approved here
        # rather than editing the historical artifact.
        bundle["status"] = "approved"
        self.bundle = self.root / "bundle.json"
        write(self.bundle, bundle)
        for project, fmt, platform in ((self.source, VIDEO, "bilibili"), (self.graphic, GRAPHIC_TEXT, "wechat_article")):
            handoff = build_handoff(bundle, "thinktank", fmt, project_slug=project.name,
                                    source_map={bundle["source"]["source_id"]: "fixture"},
                                    bundle_path=self.bundle, repo_root=self.root, project_dir=project,
                                    platform_id=platform, registry_root=ROOT)
            path = write_handoff(project, handoff)
            if fmt == GRAPHIC_TEXT:
                self.handoff = path

    def package(self):
        record = shared_copy.prepare(self.root, self.source, self.graphic)
        input_path = _input(self.graphic, title=TOPIC, draft="shared-copy.md", shared_copy=True)
        package = build_package(self.graphic, self.handoff, input_path, ROOT, self.root, bundle_root=self.root)
        write_package(self.graphic, package, self.root)
        return record, package

    def test_shared_copy_and_native_export(self):
        record, package = self.package()
        self.assertEqual(package["shared_copy"]["shared_copy_id"], record["shared_copy_id"])
        self.assertEqual(shared_copy.verify_video(self.root, self.source), record)
        self.assertEqual((self.graphic / "shared-copy.md").read_text(encoding="utf-8").strip(), self.text)
        result = graphic_offline.build(self.root, self.graphic, ["wechat_article", "zhihu", "csdn", "juejin", "toutiao", "weibo"])
        self.assertEqual(len(result["platforms"]), 6)
        native = {p["platform"]: p["native_format"] for p in result["platforms"]}
        self.assertEqual(native["wechat_article"], "html")
        self.assertEqual(native["zhihu"], "markdown")
        self.assertEqual(native["weibo"], "text")
        self.assertFalse(result["publish_authorized"])
        self.assertEqual(result["external_action"], "none")
        with self.assertRaises(ValueError):
            graphic_offline.build(self.root, self.graphic, ["x"])
        with self.assertRaises(ValueError):
            graphic_offline.build(self.root, self.graphic, ["xiaohongshu_image"])

    def _video_approve(self):
        return copy_review.decide(self.source, status_value="APPROVED", reviewer="New Fixture Reviewer",
                                  opinion="Synthetic current copy and scoped source",
                                  reviewed_at="2026-12-18T00:00:00Z")

    def _local_cli(self, module, *args):
        # Same parser and producers, with only their project root pointed at
        # the synthetic sandbox. No network, provider or visibility changes.
        launcher = ("import importlib,sys; from pathlib import Path; "
                    "sys.path.insert(0, sys.argv.pop(1)); "
                    "cli = importlib.import_module(sys.argv.pop(1)); "
                    "cli.ROOT = Path(sys.argv.pop(1)); sys.exit(cli.main())")
        return hidden_run([python_executable(), "-c", launcher, str(ROOT / "scripts"), module, str(self.root), *args],
                          capture_output=True, text=False, env={**os.environ, "PYTHONIOENCODING": "cp1252"},
                          cwd=self.root, timeout=45, check=False)

    def test_approved_graphic_and_native_cli_survive_video_retiming_and_reapproval(self):
        import native_editorial_draft as native

        timeline = self.source / copy_review.VIDEO_TIMELINE
        write(timeline, {"shots": [{"placement_id": "P-01", "duration": 2}]})
        approval = self._video_approve()
        bound = self._local_cli("shared_copy", "--source", str(self.source), "--project", str(self.graphic))
        self.assertEqual(bound.returncode, 0, bound.stderr)
        self.assertEqual(json.loads(bound.stdout)["title"], TOPIC)
        record, package = self.package()
        self.assertEqual(record[copy_review.SHARED_PROJECTION], approval[copy_review.SHARED_PROJECTION])
        before = self._local_cli("graphic_offline", "--project", str(self.graphic), "--platform", "zhihu")
        self.assertEqual(before.returncode, 0, before.stderr)
        draft = native.current(self.root, self.graphic, "zhihu")
        draft["reviewer"] = "Fixture Person"
        draft["title_review_note"] = "Synthetic title retained"
        draft["claims"][0]["review_note"] = "Synthetic claim retained"
        draft_file = self.graphic / "fixture-native-draft.json"
        approval_file = self.graphic / "fixture-native-approval.json"
        write(draft_file, draft)
        receipt = native.approval(self.root, self.graphic, "zhihu", draft, reviewer="Fixture Person",
                                  opinion="Synthetic independent native preview", confirmed=True)
        write(approval_file, receipt)
        native_args = ("export", "--project", str(self.graphic), "--platform", "zhihu", "--confirm",
                       "--draft", str(draft_file), "--approval", str(approval_file),
                       "--output-dir", str(self.graphic / "native-output"))
        exported = self._local_cli("native_editorial_draft", *native_args)
        self.assertEqual(exported.returncode, 0, exported.stderr)
        manifest = json.loads(exported.stdout)
        self.assertFalse(manifest["production_ready"] or manifest["publish_authorized"])
        art = self.graphic / "native-output" / manifest["body_file"]
        self.assertEqual(hashlib.sha256(art.read_bytes()).hexdigest(), manifest["body_sha256"])
        self.assertIn(self.text, art.read_text(encoding="utf-8"))

        write(timeline, {"shots": [{"placement_id": "P-01", "duration": 5}]})
        self.assertEqual(copy_review.status(self.source)["state"], "STALE")
        with self.assertRaises(shared_copy.SharedCopyError):
            shared_copy.verify_video(self.root, self.source)
        after = self._local_cli("graphic_offline", "--project", str(self.graphic), "--platform", "zhihu")
        self.assertEqual((after.returncode, after.stdout), (0, before.stdout), after.stderr)
        retimed = self._local_cli("native_editorial_draft", *native_args)
        self.assertEqual((retimed.returncode, retimed.stdout), (0, exported.stdout), retimed.stderr)

        changed_approval = self._video_approve()
        self.assertNotEqual(changed_approval["copy_sha256"], approval["copy_sha256"])
        self.assertEqual(changed_approval[copy_review.SHARED_PROJECTION], approval[copy_review.SHARED_PROJECTION])
        self.assertEqual(shared_copy.verify_video(self.root, self.source), record)
        new_review = self._local_cli("native_editorial_draft", *native_args)
        self.assertEqual((new_review.returncode, new_review.stdout), (0, exported.stdout), new_review.stderr)
        draft["title"] = "A different graphic title"
        write(draft_file, draft)
        self.assertEqual(self._local_cli("native_editorial_draft", *native_args).returncode, 4)
        self.assertEqual(shared_copy.verify_video(self.root, self.source), record)
        self.assertFalse(package["publish_authorized"])

    def test_shared_bytes_and_author_revocation_still_block_graphic_and_video(self):
        pack = self.source / "00_brief/evidence-pack.json"
        write(pack, {"fixture": "approved local evidence pack"})
        self._video_approve()
        _, package = self.package()
        authorities = (self.source / "script/master.md", self.source / "script/claim-map.json",
                       self.source / "00_brief/source-permissions.json", self.evidence,
                       self.source / preresearch.AUTHOR_DIRECTION, pack)
        for path in authorities:
            with self.subTest(path=path.name):
                before = path.read_bytes()
                path.write_bytes(before + b" ")
                with self.assertRaises(shared_copy.SharedCopyError):
                    shared_copy.verify_package(self.root, self.graphic, package)
                with self.assertRaises(shared_copy.SharedCopyError):
                    shared_copy.verify_video(self.root, self.source)
                path.write_bytes(before)
        original_bundle = self.bundle.read_bytes()
        bundle = json.loads(original_bundle)
        write(self.bundle, {**bundle, "status": "draft"})
        with self.assertRaises(shared_copy.SharedCopyError):
            shared_copy.verify_package(self.root, self.graphic, package)
        with self.assertRaises(shared_copy.SharedCopyError):
            shared_copy.verify_video(self.root, self.source)
        self.bundle.write_bytes(original_bundle)
        # A new VIDEO approval over changed shared wording is valid for the
        # video review gate but cannot bless the existing graphic binding.
        master = self.source / "script/master.md"
        original_master = master.read_bytes()
        master.write_text("Changed master wording", encoding="utf-8")
        self._video_approve()
        self.assertTrue(copy_review.status(self.source)["ok"])
        stale = self._local_cli("graphic_offline", "--project", str(self.graphic), "--platform", "zhihu")
        self.assertEqual(stale.returncode, 4, stale.stderr)
        master.write_bytes(original_master)
        self._video_approve()
        self.assertTrue(shared_copy.verify_package(self.root, self.graphic, package))
        copy_review.decide(self.source, status_value="CHANGES_REQUESTED", reviewer="Fixture Person",
                           opinion="Withdraw synthetic decision", reviewed_at="2026-12-18T01:00:00Z")
        self.assertFalse(copy_review.status(self.source)["ok"])
        with self.assertRaises(shared_copy.SharedCopyError):
            shared_copy.verify_package(self.root, self.graphic, package)

    def test_historical_binding_is_read_only_and_cannot_assume_a_graphic_scope(self):
        # Materialise an actual v1 binding by reconstructing its exact old
        # record against a still-current named review (no guessed digest).
        historical, _ = shared_copy._snapshot(self.root, self.source, stored={"schema": shared_copy.LEGACY_SCHEMA})
        record_path = self.source / shared_copy.VIDEO_RECORD
        record_path.write_bytes(shared_copy.json_bytes(historical))
        record, package = self.package()
        self.assertEqual(record, historical)
        shared_copy.verify_package(self.root, self.graphic, package)
        write(self.source / copy_review.VIDEO_TIMELINE, {"shots": [{"duration": 5}]})
        with self.assertRaisesRegex(shared_copy.SharedCopyError, "historical shared copy.*re-review"):
            shared_copy.verify_package(self.root, self.graphic, package)
        self.assertEqual(json.loads(record_path.read_bytes()), historical)

    def test_video_production_requires_converted_inputs(self):
        record, _ = self.package()
        from unittest.mock import patch
        from contentops.script import m5_bridge
        with patch.object(m5_bridge, "check", return_value={"ok": True, "problems": []}):
            self.assertEqual(shared_copy.verify_video_production(self.root, self.source), record)
        with patch.object(m5_bridge, "check", return_value={"ok": False, "problems": ["script/script.json changed"]}):
            with self.assertRaises(shared_copy.SharedCopyError):
                shared_copy.verify_video_production(self.root, self.source)

    def test_drift_blocks_both_paths(self):
        _, package = self.package()
        self.evidence.write_text("Changed", encoding="utf-8")
        with self.assertRaises(shared_copy.SharedCopyError):
            shared_copy.verify_video(self.root, self.source)
        with self.assertRaises(shared_copy.SharedCopyError):
            shared_copy.verify_package(self.root, self.graphic, package)

    def test_graphic_copy_tamper_blocks(self):
        _, package = self.package()
        (self.graphic / "shared-copy.md").write_text("Invented results", encoding="utf-8")
        with self.assertRaises(shared_copy.SharedCopyError):
            shared_copy.verify_package(self.root, self.graphic, package)
        with self.assertRaises(ValueError):
            graphic_offline.build(self.root, self.graphic, ["zhihu"])

    def test_research_stale_blocks(self):
        self.package()
        (self.source / preresearch.RESEARCH_DIR / "outline.md").write_text("Changed", encoding="utf-8")
        with self.assertRaises(shared_copy.SharedCopyError):
            shared_copy.verify_video(self.root, self.source)



    def test_native_draft_review_preserves_lineage(self):
        import native_editorial_draft as native
        self.package()
        draft = native.current(self.root, self.graphic, "zhihu")
        draft["title"] = "How does graph state work?"
        draft["title_review_note"] = "Fixture title matches the one claim"
        draft["reviewer"] = "Fixture reviewer"
        draft["claims"][0]["draft_text"] = "LangGraph uses graph state."
        draft["claims"][0]["review_note"] = "Fixture paraphrase; no new fact"
        out = native.review(self.root, self.graphic, "zhihu", draft)
        self.assertEqual(out["status"], "REVIEWED_DRAFT_ONLY")
        self.assertFalse(out["publish_authorized"])
        self.assertEqual(out["claim_ids"], ["C-01"])
        self.assertIn("LangGraph uses graph state.", out["native_preview"]["body"])
        self.assertEqual((self.graphic / "shared-copy.md").read_text(encoding="utf-8").strip(), self.text)
        draft["claims"][0]["evidence"] = []
        with self.assertRaisesRegex(ValueError, "lineage modified"):
            native.review(self.root, self.graphic, "zhihu", draft)

    def test_native_draft_missing_review_and_stale(self):
        import native_editorial_draft as native
        self.package()
        draft = native.current(self.root, self.graphic, "csdn")
        with self.assertRaisesRegex(ValueError, "reviewer"):
            native.review(self.root, self.graphic, "csdn", draft)
        with self.assertRaisesRegex(ValueError, "unsupported"):
            native.current(self.root, self.graphic, "x")
        self.evidence.write_text("Changed", encoding="utf-8")
        with self.assertRaises(ValueError):
            native.review(self.root, self.graphic, "csdn", draft)



    def test_native_reviewed_export_rechecks_copy_and_rights(self):
        import native_editorial_draft as native
        self.package()
        draft = native.current(self.root, self.graphic, "zhihu")
        draft["title"] = "Graph state in LangGraph"
        draft["title_review_note"] = "Fixture title"
        draft["reviewer"] = "Fixture"
        draft["claims"][0]["draft_text"] = "LangGraph uses graph state."
        draft["claims"][0]["review_note"] = "Fixture semantic review"
        receipt = native.approval(self.root, self.graphic, "zhihu", draft,
                                  reviewer="Fixture", opinion="Reviewed exact preview",
                                  confirmed=True)
        outdir = self.root / ".local" / "native-export"
        result = native.export(self.root, self.graphic, "zhihu", draft, receipt,
                               outdir, confirmed=True)
        body = outdir / result["body_file"]
        self.assertEqual(body.read_text(encoding="utf-8"), "LangGraph uses graph state.")
        self.assertEqual(result["status"], "OFFLINE_COPY_EXPORTED")
        self.assertFalse(result["publish_authorized"])
        self.assertEqual(native.export(self.root, self.graphic, "zhihu", draft, receipt,
                                       outdir, confirmed=True), result)
        draft["claims"][0]["draft_text"] = "Different text"
        with self.assertRaisesRegex(ValueError, "stale"):
            native.export(self.root, self.graphic, "zhihu", draft, receipt, outdir, confirmed=True)
        draft["claims"][0]["draft_text"] = "LangGraph uses graph state."
        (self.graphic / "assets/cover.png").write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "asset drift"):
            native.export(self.root, self.graphic, "zhihu", draft, receipt, outdir, confirmed=True)

    def test_native_html_preview_escapes_markup(self):
        import native_editorial_draft as native
        self.package()
        draft = native.current(self.root, self.graphic, "wechat_article")
        draft["reviewer"] = "Fixture"
        draft["title_review_note"] = "Fixture"
        draft["claims"][0]["draft_text"] = "<script>fixture</script>"
        draft["claims"][0]["review_note"] = "Fixture markup escaping only"
        out = native.review(self.root, self.graphic, "wechat_article", draft)
        self.assertNotIn("<script>", out["native_preview"]["body"])
        self.assertIn("&lt;script&gt;", out["native_preview"]["body"])


if __name__ == "__main__":
    unittest.main()
