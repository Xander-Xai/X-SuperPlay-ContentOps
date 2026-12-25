"""Shared source and native graphic projection; synthetic fixtures only."""
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from contentops.workflow import shared_copy, preresearch, copy_review, creator_grill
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
    fixture_text = "LangGraph uses a graph state."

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
        preresearch.approve(self.source, reviewer="Fixture", opinion="synthetic research")
        grill_path = self.source / creator_grill.GRILL_FILE
        grill_path.parent.mkdir(parents=True, exist_ok=True)
        grill_path.write_text(
            "# Creator POV Grill\n\n"
            "## Q1 — stance\n- **问题**：哪条判断最反直觉？\n"
            "- **我的回答**：可复算的来源边界比多堆自动化工具更重要。\n\n"
            "## Q2 — experience\n- **问题**：实际踩过什么坑？\n"
            "- **我的回答**：一次缺少回滚记录的改动，让我们多花一小时定位。\n\n"
            "## Q3 — tradeoff\n- **问题**：什么时候应该劝退？\n"
            "- **我的回答**：涉及不可回滚写入时，我会先用可验证的确定性步骤。\n",
            encoding="utf-8")
        creator_grill.confirm_creator_grill(
            self.source, reviewer="Fixture", opinion="synthetic creator answers")
        self.text = self.fixture_text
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

    def test_new_graphic_exports_verify_supplemental_local_text_snapshot(self):
        from contentops.graphic.package import check_source_snapshots

        source = self.graphic / "sample.txt"
        original = b"Supplemental text, independent of the shared master."
        source.write_bytes(original)
        pack = self.graphic / "00_brief/evidence-pack.json"
        pinned = {"document": source.name, "url": "https://example.org/note",
                  "sha256": hashlib.sha256(original).hexdigest()}
        write(pack, {"items": [pinned]})
        self.package()
        fresh = graphic_offline.build(self.root, self.graphic, ["juejin"])
        self.assertFalse(fresh["publish_authorized"])
        artifact = self.graphic / "receipts/shared-graphic" / fresh["batch"] / "juejin.json"
        before = artifact.read_bytes()
        for current in (b"Supplemental text updated.", None):
            if current is None:
                source.unlink()
            else:
                source.write_bytes(current)
            with self.assertRaisesRegex(GraphicPackageError, "EVIDENCE_SOURCE_STALE"):
                build_package(self.graphic, self.handoff, self.graphic / "input.json",
                              ROOT, self.root, bundle_root=self.root)
            with self.assertRaisesRegex(GraphicPackageError, "EVIDENCE_SOURCE_STALE"):
                graphic_offline.build(self.root, self.graphic, ["juejin"])
            self.assertEqual(artifact.read_bytes(), before)
        source.write_bytes(original)
        self.assertEqual(graphic_offline.build(self.root, self.graphic, ["juejin"])["batch"],
                         fresh["batch"])
        # A second, differently versioned local file must not disambiguate by hash alone.
        (self.root / source.name).write_bytes(b"another file with that legacy name")
        with self.assertRaisesRegex(GraphicPackageError, "EVIDENCE_SOURCE_STALE"):
            check_source_snapshots(self.graphic, self.root)
        write(pack, {"items": [{"url": "https://example.org/note", "excerpt": "citation only"},
                               {"document": "legacy.md", "excerpt": "no recorded digest"},
                               {"kind": "image_rights", "document": "image.png", "sha256": "f"*64}]})
        self.assertEqual(check_source_snapshots(self.graphic, self.root), 0)
        self.assertFalse(graphic_offline.build(self.root, self.graphic, ["juejin"])["publish_authorized"])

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
        self.assertEqual(native["weibo"], "html")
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
                       self.source / preresearch.INTENT_FILE, pack)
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

    def offline_cli(self, project, *args, platforms=("zhihu", "csdn")):
        # Run the actual parser and exporter in a separate process with a
        # synthetic repository root, not the installed/private projects tree.
        launcher = ("import sys; from pathlib import Path; "
                    "sys.path.insert(0, sys.argv.pop(1)); import graphic_offline as cli; "
                    "cli.ROOT = Path(sys.argv.pop(1)); sys.exit(cli.main())")
        targets = [flag for platform in platforms for flag in ("--platform", platform)]
        return hidden_run(
            [python_executable(), "-c", launcher, str(ROOT / "scripts"), str(self.root),
             "--project", str(project), *targets, *args],
            cwd=self.root, env={**os.environ, "PYTHONIOENCODING": "cp1252"},
            capture_output=True, text=False, check=False,
        )

    def test_zhihu_answer_and_article_are_distinct_offline_packages(self):
        self.package()
        def check(*args):
            r = self.offline_cli(self.graphic, *args)
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads(r.stdout)
        legacy = check()
        self.assertNotIn("zhihu_context", legacy["platforms"][0])
        answer = check("--zhihu-form", "answer", "--zhihu-question",
                       "https://zhihu.com/question/12345/?from=fixture")
        article = check("--zhihu-form", "article")
        self.assertNotEqual(answer["batch"], article["batch"])
        for result, form, target in ((answer, "answer", "https://www.zhihu.com/question/12345"),
                                     (article, "article", None)):
            row = result["platforms"][0]
            context = row["zhihu_context"]
            self.assertEqual((context["form"], context["question_url"]), (form, target))
            self.assertEqual(context["context_review"], "NEEDS_OWNER_ACTION")
            self.assertEqual(context["native_editor"], "NOT_RUN")
            self.assertFalse(result["publish_authorized"])
            raw = (self.graphic / row["draft_ref"].removeprefix("project://")).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), row["draft_file_sha256"])
            self.assertEqual(json.loads(raw)["zhihu_context"], context)
            self.assertIn(self.text, json.loads(raw)["body"])
            self.assertEqual(check("--verify-batch", result["batch"])["platforms"][0], row)
            self.assertNotIn("zhihu_context", result["platforms"][1])
        for args in (("--zhihu-form", "answer"),
                     ("--zhihu-form", "answer", "--zhihu-question", "https://zhihu.com/question/12345/answer/9"),
                     ("--zhihu-form", "answer", "--zhihu-question", "https://zhuanlan.zhihu.com/p/12345"),
                     ("--zhihu-form", "article", "--zhihu-question", "https://zhihu.com/question/12345"),
                     ("--verify-batch", answer["batch"], "--zhihu-form", "article")):
            self.assertNotEqual(self.offline_cli(self.graphic, *args).returncode, 0)
        cover = self.graphic / "assets/cover.png"
        original_cover = cover.read_bytes()
        cover.write_bytes(original_cover + b"drift")
        self.assertNotEqual(self.offline_cli(self.graphic, "--verify-batch", article["batch"]).returncode, 0)
        cover.write_bytes(original_cover)
        self.evidence.write_text("Changed synthetic original source", encoding="utf-8")
        self.assertNotEqual(self.offline_cli(self.graphic, "--verify-batch", answer["batch"]).returncode, 0)
        self.assertNotEqual(self.offline_cli(self.graphic, "--zhihu-form", "article").returncode, 0)

    def test_offline_cli_receipt_remains_historical_after_move_and_blocks_drift(self):
        self.package()
        run = self.offline_cli(self.graphic)
        self.assertEqual(run.returncode, 0, run.stderr)
        batch = json.loads(run.stdout)
        self.assertEqual([r["platform"] for r in batch["platforms"]], ["zhihu", "csdn"])
        paths = []
        for row in batch["platforms"]:
            self.assertEqual(row["status"], "AWAITING_PLATFORM_REVIEW")
            relative = row["draft_ref"].removeprefix("project://")
            self.assertTrue(relative.startswith(f"receipts/shared-graphic/{batch['batch']}/"))
            self.assertNotIn(chr(92), relative)
            self.assertFalse(PureWindowsPath(relative).is_absolute())
            self.assertEqual(PureWindowsPath(relative).as_posix(), relative)
            payload = (self.graphic / relative).read_bytes()
            paths.append(relative)
            self.assertEqual(hashlib.sha256(payload).hexdigest(), row["draft_file_sha256"])
            receipt = json.loads((self.graphic / row["receipt_ref"].removeprefix("project://")).read_bytes())
            self.assertEqual(json.loads(payload), receipt["draft"])
            self.assertIn(self.text, json.loads(payload)["body"])
            self.assertEqual(receipt["receipt"]["draft_ref"], row["draft_ref"])
            self.assertEqual(receipt["receipt"]["draft_file_sha256"], row["draft_file_sha256"])
            self.assertEqual(receipt["receipt"]["publication_state"], "NOT_PUBLISHED")
            self.assertFalse(receipt["receipt"]["publish_authorized"])
            self.assertFalse(receipt["production_ready"])
        self.assertEqual(json.loads(self.offline_cli(self.graphic).stdout), batch)
        verify_args = ("--verify-batch", batch["batch"])
        current = self.offline_cli(self.graphic, *verify_args)
        self.assertEqual(current.returncode, 0, current.stderr)
        self.assertEqual(json.loads(current.stdout)["platforms"], batch["platforms"])
        renamed = self.graphic.with_name("moved local review 中文")
        self.graphic.rename(renamed)
        # A moved package remains readable history, but cannot prove the
        # current routed project identity without a new shared-copy binding.
        result = self.offline_cli(renamed, *verify_args)
        self.assertEqual(result.returncode, 4, result.stderr)
        self.assertIn(b"invalid or unauthorized bundle handoff", result.stderr)
        for relative in paths:
            self.assertTrue((renamed / relative).is_file())
        package = renamed / "receipts/graphic-package.json"
        package_bytes = package.read_bytes()
        package.write_bytes(package_bytes + b" ")
        stale = self.offline_cli(renamed, *verify_args)
        self.assertEqual(stale.returncode, 4, stale.stderr)
        self.assertIn(b"offline draft source package changed", stale.stderr)
        package.write_bytes(package_bytes)
        changed = renamed / paths[0]
        original = changed.read_bytes()
        changed.write_bytes(original + b" ")
        result = self.offline_cli(renamed, *verify_args)
        self.assertEqual(result.returncode, 4, result.stderr)
        self.assertIn(b"offline draft file changed", result.stderr)
        self.assertEqual(changed.read_bytes(), original + b" ")
        changed.write_bytes(original)
        missing = renamed / paths[1]
        missing.unlink()
        result = self.offline_cli(renamed, *verify_args)
        self.assertEqual(result.returncode, 4, result.stderr)
        self.assertIn(b"missing or oversized artifact", result.stderr)
        self.assertFalse(missing.exists())
        renamed.rename(self.graphic)
        self.assertEqual(self.offline_cli(self.graphic).returncode, 4)
        self.assertFalse((self.graphic / paths[1]).exists())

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


class NativeAuthorCitationTests(unittest.TestCase):
    def test_actual_native_review_export_and_exact_preview_binding(self):
        from html.parser import HTMLParser

        class Parsed(HTMLParser):
            def __init__(self):
                super().__init__()
                self.links = []

            def handle_starttag(self, tag, attrs):
                if tag == "a":
                    self.links.append(dict(attrs)["href"])

        fixture = SharedCopyTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        project, root = fixture.graphic, fixture.root
        supplemental = project / "00_brief" / "supplemental.txt"
        collected = b"Fixture supplemental source snapshot."
        supplemental.parent.mkdir(parents=True, exist_ok=True)
        supplemental.write_bytes(collected)
        evidence_pack = project / "00_brief" / "evidence-pack.json"
        write(evidence_pack, {"items": [
            {"kind": "document", "document": "00_brief/supplemental.txt", "sha256": shared_copy.digest(collected)},
            {"kind": "external", "url": "https://example.org/uncaptured-source"},
        ]})
        fixture.package()
        package_path = project / "receipts/graphic-package.json"
        mother = project / "shared-copy.md"
        protected = [mother, package_path, fixture.evidence, supplemental, evidence_pack]
        previous = [path.read_bytes() for path in protected]
        directory = root / ".local" / "原生审阅"
        directory.mkdir(parents=True)

        def invoke(cmd, platform, *args):
            launcher = ("import sys; from pathlib import Path; "
                        "sys.path.insert(0, sys.argv.pop(1)); import native_editorial_draft as cli; "
                        "cli.ROOT = Path(sys.argv.pop(1)); cli.main()")
            return hidden_run(
                [python_executable(), "-c", launcher, str(ROOT / "scripts"), str(root),
                 cmd, "--project", str(project), "--platform", platform, *args],
                cwd=root, env={**os.environ, "PYTHONIOENCODING": "cp1252"},
                capture_output=True, text=False, check=False,
            )

        def result(cmd, platform, *args):
            run = invoke(cmd, platform, *args)
            self.assertEqual(run.returncode, 0, run.stderr)
            return json.loads(run.stdout)

        for platform, prefix in (("wechat_article", "WECHAT"), ("toutiao", "TOUTIAO")):
            with self.subTest(platform=platform):
                draft = result("plan", platform)
                draft["title"] = "How graph state works"
                draft["title_review_note"] = "Fixture human reads exact preview"
                draft["reviewer"] = "Fixture reviewer"
                item = draft["claims"][0]
                item["review_note"] = "Fixture note; no online action"
                item["draft_text"] = (
                    "    [开头的缩进示例](https://example.org/indent-start)\n\n"
                    "核对 [来源](https://example.org/spec?x=1&y=2#proof)。\n"
                    "> 对照 [说明](https://example.org/notes)。\n\n"
                    "> ```text\n> [引文代码](https://example.org/quoted-code)\n> ```\n\n"
                    "``[字面代码](https://example.org/inline)``\n"
                    "\t[内文缩进示例](https://example.org/indent-inner)\n"
                    "```text\n[程序样例](https://example.org/code)\n```\n"
                    "```text\n[未闭合](https://example.org/unclosed)"
                )
                draft_path = directory / f"{platform}-draft.json"
                write(draft_path, draft)
                draft_bytes = draft_path.read_bytes()
                draft_args = ("--draft", str(draft_path), "--confirm")
                sign = ("--reviewer", "Fixture reviewer", "--opinion", "Exact local preview")
                reviewed = result("review", platform, *draft_args)
                self.assertEqual(reviewed, result("review", platform, *draft_args))
                self.assertEqual(reviewed["status"], "REVIEWED_DRAFT_ONLY")
                self.assertEqual(reviewed["claim_ids"], [item["claim_id"]])
                self.assertEqual(reviewed["binding"], draft["binding"])
                self.assertFalse(reviewed["production_ready"] or reviewed["publish_authorized"])
                preview = reviewed["native_preview"]
                dom = Parsed()
                dom.feed(preview["body"])
                self.assertEqual(dom.links, ["https://example.org/spec?x=1&y=2#proof", "https://example.org/notes"])
                self.assertIn("&gt; 对照", preview["body"])
                self.assertIn("```text<br>[程序样例](https://example.org/code)<br>```", preview["body"])
                self.assertIn("[未闭合](https://example.org/unclosed)", preview["body"])
                self.assertEqual("（来源：" in preview["body"], platform == "wechat_article")
                self.assertTrue(any(w.startswith(prefix + "_NATIVE_LINKS_UNVERIFIED:") for w in preview["warnings"]))
                self.assertFalse(any(w.startswith("HTML_LINK_DEGRADED:") for w in preview["warnings"]))

                approval = result("approve", platform, *draft_args, *sign)
                self.assertEqual(approval["preview_sha256"], shared_copy.digest(shared_copy.encode(preview)))
                approval_path = directory / f"{platform}-approval.json"
                write(approval_path, approval)
                approval_bytes = approval_path.read_bytes()
                # The legacy renderer approved literal text, not these links.
                # Its fingerprint is not implicitly promoted to the new preview.
                from html import escape
                from contentops.platforms import graphic_specs
                old_preview = graphic_specs.shape(
                    platform, draft["title"], "<p>" + escape(item["draft_text"].strip()).replace("\n", "<br>") + "</p>"
                )
                old_path = directory / f"{platform}-legacy-approval.json"
                write(old_path, {**approval, "preview_sha256": shared_copy.digest(shared_copy.encode(old_preview))})
                old_bytes = old_path.read_bytes()
                stale_legacy_output = directory / "stale-legacy-output"
                stale_legacy = invoke("export", platform, *draft_args, "--approval", str(old_path),
                                      "--output-dir", str(stale_legacy_output))
                self.assertEqual(stale_legacy.returncode, 4, stale_legacy.stderr)
                self.assertIn(b"stale", stale_legacy.stderr)
                self.assertFalse(stale_legacy_output.exists())
                self.assertEqual(old_path.read_bytes(), old_bytes)

                export_dir = directory / f"{platform}-可移动产物"
                export_args = (*draft_args, "--approval", str(approval_path), "--output-dir", str(export_dir))
                manifest = result("export", platform, *export_args)
                self.assertEqual(manifest["status"], "OFFLINE_COPY_EXPORTED")
                self.assertFalse(manifest["production_ready"] or manifest["publish_authorized"])
                self.assertEqual(manifest["external_action"], "none")
                self.assertEqual(manifest["approval"], approval)
                body_name = manifest["body_file"]
                self.assertFalse(PureWindowsPath(body_name).is_absolute())
                self.assertEqual(PureWindowsPath(body_name).parent.as_posix(), ".")
                body = (export_dir / body_name).read_bytes()
                self.assertEqual(body, preview["body"].encode("utf-8"))
                self.assertEqual(hashlib.sha256(body).hexdigest(), manifest["body_sha256"])
                self.assertEqual(manifest, result("export", platform, *export_args))
                renamed = export_dir.with_name(export_dir.name + "另存")
                export_dir.rename(renamed)
                self.assertEqual(manifest, result("export", platform, *export_args[:-1], str(renamed)))
                self.assertEqual((renamed / body_name).read_bytes(), body)
                self.assertEqual(draft_path.read_bytes(), draft_bytes)

                if platform == "wechat_article":
                    # Preview/export for an existing receipt must not serve now-stale
                    # registered local bytes, and must not rewrite the prior batch.
                    refused_dir = directory / "no-stale-output"
                    original_output = (renamed / body_name).read_bytes()
                    for drift in ("changed", "missing"):
                        if drift == "changed":
                            supplemental.write_bytes(b"Updated source content")
                        else:
                            supplemental.unlink()
                        review_drift = invoke("review", platform, *draft_args)
                        export_drift = invoke("export", platform, *export_args[:-1], str(refused_dir))
                        for attempt in (review_drift, export_drift):
                            self.assertEqual(attempt.returncode, 4, attempt.stderr)
                            self.assertIn(b"EVIDENCE_SOURCE_STALE", attempt.stderr)
                        self.assertFalse(refused_dir.exists())
                        self.assertEqual((renamed / body_name).read_bytes(), original_output)
                        self.assertEqual(approval_path.read_bytes(), approval_bytes)
                    supplemental.write_bytes(collected)
                    self.assertEqual(manifest, result("export", platform, *export_args[:-1], str(renamed)))

                modified_path = directory / f"{platform}-modified.json"
                item["draft_text"] = item["draft_text"].replace("#proof", "#edited")
                write(modified_path, draft)
                stale = invoke("export", platform, "--draft", str(modified_path), "--confirm",
                               "--approval", str(approval_path), "--output-dir", str(renamed))
                self.assertEqual(stale.returncode, 4, stale.stderr)
                self.assertIn(b"stale", stale.stderr)
                self.assertEqual(approval_path.read_bytes(), approval_bytes)
                self.assertEqual((renamed / body_name).read_bytes(), body)

                item["draft_text"] = "请补 [空引用]() 或核对 [邮件](mailto:editor@example.org)。"
                write(modified_path, draft)
                modified_args = ("--draft", str(modified_path), "--confirm")
                unsupported = result("review", platform, *modified_args)["native_preview"]
                self.assertIn("[空引用]()", unsupported["body"])
                self.assertIn("[邮件](mailto:editor@example.org)", unsupported["body"])
                self.assertNotIn("<a ", unsupported["body"])
                self.assertTrue(any(w.startswith("HTML_LINK_DEGRADED:") for w in unsupported["warnings"]))
                declined = invoke("approve", platform, *modified_args, *sign)
                self.assertEqual(declined.returncode, 4, declined.stderr)
                self.assertIn(b"HTML_LINK_DEGRADED", declined.stderr)
                self.assertEqual(approval_path.read_bytes(), approval_bytes)
        self.assertEqual([path.read_bytes() for path in protected], previous)


class TechnicalBlocksExportTests(unittest.TestCase):
    def test_shared_citations_round_trip_in_the_actual_offline_cli(self):
        from html.parser import HTMLParser

        class Fixture(SharedCopyTests):
            fixture_text = (
                "核对 [原始文档](https://example.org/spec?mode=a&value=b#record)，保留 **原文**。\n\n"
                "> 出处：[说明](https://example.org/proof(test)#result)。\n\n"
                "原样保留 `` [行内代码](https://example.org/raw-inline) `` "
                "与空链接 [未填写]()；邮件不是 HTTP 引用：[编辑](mailto:editor@example.org)。\n\n"
                "```text\n[代码](https://example.org/code)\n```\n\n"
                "```text notes\n[仍是字面](https://example.org/opaque)\n```\n\n"
                "```text\n[未闭合](https://example.org/unfinished)"
            )

        class Parsed(HTMLParser):
            def __init__(self):
                super().__init__()
                self.links = []
                self.code = []
                self.in_code = False

            def handle_starttag(self, tag, attrs):
                if tag == "a":
                    self.links.append(dict(attrs)["href"])
                elif tag == "code":
                    self.in_code = True

            def handle_endtag(self, tag):
                if tag == "code":
                    self.in_code = False

            def handle_data(self, data):
                if self.in_code:
                    self.code.append(data)

        fixture = Fixture()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        record, _ = fixture.package()
        package = fixture.graphic / "receipts/graphic-package.json"
        mother = fixture.graphic / "shared-copy.md"
        previous = (package.read_bytes(), mother.read_bytes())
        ids = ("wechat_article", "toutiao", "juejin")
        run = fixture.offline_cli(fixture.graphic, platforms=ids)
        self.assertEqual(run.returncode, 0, run.stderr)
        batch = json.loads(run.stdout)
        for row in batch["platforms"]:
            platform = row["platform"]
            with self.subTest(platform=platform):
                draft_path = fixture.graphic / row["draft_ref"].removeprefix("project://")
                receipt_path = fixture.graphic / row["receipt_ref"].removeprefix("project://")
                raw = draft_path.read_bytes()
                draft = json.loads(raw)
                receipt = json.loads(receipt_path.read_bytes())
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row["draft_file_sha256"])
                self.assertEqual(receipt["draft"], draft)
                self.assertEqual(receipt["shared_copy_id"], record["shared_copy_id"])
                self.assertEqual(receipt["receipt"]["publication_state"], "NOT_PUBLISHED")
                self.assertFalse(receipt["production_ready"] or receipt["publish_authorized"])
                if platform == "juejin":
                    self.assertEqual(draft["body"], fixture.fixture_text)
                    continue
                dom = Parsed()
                dom.feed(draft["body"])
                self.assertEqual(dom.links, [
                    "https://example.org/spec?mode=a&value=b#record",
                    "https://example.org/proof(test)#result",
                ])
                self.assertEqual("".join(dom.code), "[代码](https://example.org/code)\n")
                self.assertIn("**原文**", draft["body"])
                self.assertIn("[未填写]()", draft["body"])
                self.assertIn("[编辑](mailto:editor@example.org)", draft["body"])
                self.assertIn("?mode=a&amp;value=b#record", draft["body"])
                self.assertTrue(any(w.startswith("HTML_LINK_DEGRADED:") for w in draft["warnings"]))
                own, other = (("WECHAT", "TOUTIAO") if platform == "wechat_article" else ("TOUTIAO", "WECHAT"))
                self.assertTrue(any(w.startswith(own + "_NATIVE_LINKS_UNVERIFIED:") for w in draft["warnings"]))
                self.assertFalse(any(w.startswith(other + "_NATIVE_LINKS_UNVERIFIED:") for w in draft["warnings"]))
                self.assertEqual("（来源：" in draft["body"], platform == "wechat_article")
        self.assertEqual((package.read_bytes(), mother.read_bytes()), previous)
        self.assertEqual(json.loads(fixture.offline_cli(fixture.graphic, platforms=ids).stdout), batch)
        history = fixture.offline_cli(fixture.graphic, "--verify-batch", batch["batch"], platforms=ids)
        self.assertEqual(history.returncode, 0, history.stderr)
        self.assertEqual(json.loads(history.stdout)["platforms"], batch["platforms"])

    def test_real_shared_html_retains_code_indentation_and_quote(self):
        from html.parser import HTMLParser

        class Fixture(SharedCopyTests):
            fixture_text = (
                "参数边界保留。\n\n"
                "```python\nif count < 3:\n    print(count)\n```\n\n"
                "> 注意：仅在小于 3 时输出。\n\n"
                "```text extra metadata\n保留字面。\n```\n\n"
                "```text\n未闭合仍保留。"
            )

        class Parsed(HTMLParser):
            def __init__(self):
                super().__init__()
                self.tags = []
                self.text = []
                self.code = ""
                self.inside_code = False

            def handle_starttag(self, tag, attrs):
                self.tags.append((tag, attrs))
                if tag == "code":
                    self.inside_code = True

            def handle_endtag(self, tag):
                if tag == "code":
                    self.inside_code = False

            def handle_data(self, text):
                self.text.append(text)
                if self.inside_code:
                    self.code += text

        import graphic_offline

        fixture = Fixture()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        record, package = fixture.package()
        package_path = fixture.graphic / "receipts/graphic-package.json"
        before = package_path.read_bytes()
        for platform in ("wechat_article", "toutiao", "juejin"):
            with self.subTest(platform=platform):
                batch = graphic_offline.build(fixture.root, fixture.graphic, [platform])
                target = fixture.graphic / "receipts/shared-graphic" / batch["batch"] / (platform + ".json")
                receipt = json.loads(target.read_text(encoding="utf-8"))
                draft = receipt["draft"]
                self.assertEqual(receipt["shared_copy_id"], record["shared_copy_id"])
                self.assertFalse(receipt["publish_authorized"] or receipt["production_ready"])
                if platform == "juejin":
                    self.assertIn("```python\nif count < 3:\n    print(count)", draft["body"])
                    continue
                html = Parsed()
                html.feed(draft["body"])
                self.assertIn(("pre", []), html.tags)
                self.assertIn(("code", []), html.tags)
                self.assertIn(("blockquote", []), html.tags)
                self.assertEqual(html.code, "if count < 3:\n    print(count)\n")
                self.assertIn("注意：仅在小于 3 时输出。", html.text)
                self.assertIn("参数边界保留。", html.text)
                self.assertIn("未闭合仍保留。", "".join(html.text))
                self.assertIn("```text extra metadata", "".join(html.text))
                self.assertTrue(any(w.startswith("SHARED_HTML_BLOCK_LITERAL") for w in draft["warnings"]))
        self.assertEqual(package_path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
