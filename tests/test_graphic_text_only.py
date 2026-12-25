"""Pure-text mother drafts, per-target covers, and static media (offline)."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from PIL import Image

import test_shared_copy as shared_fixtures
import test_graphic_workflow as package_fixtures
import test_production_gates as gate_fixtures

from contentops.graphic import GraphicPackageError, build_package, write_package
from contentops.graphic.package import verify_package_visuals
from contentops.workflow import shared_copy
from process_utils import hidden_run, python_executable

ROOT = Path(__file__).resolve().parents[1]


class GraphicTextOnlyTests(unittest.TestCase):
    def test_shared_plain_mother_is_openable_but_missing_cover_blocks_target_packs(self):
        case = shared_fixtures.SharedCopyTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        shared_copy.prepare(case.root, case.source, case.graphic)
        input_path = package_fixtures._input(
            case.graphic, title=shared_fixtures.TOPIC, draft="shared-copy.md", shared_copy=True, images=[])
        # Actual CLI uses the synthetic project root for Bundle identity, and
        # the repository's current registered delivery specification.
        bootstrap = ("import sys; from pathlib import Path; "
                     "sys.path.insert(0, sys.argv.pop(1)); import graphic_package as c; "
                     "c.ROOT=Path(sys.argv.pop(1)); sys.exit(c.main())")
        run = hidden_run(
            [python_executable(), "-c", bootstrap, str(ROOT / "scripts"), str(case.root),
             "--project", str(case.graphic), "--input", str(input_path), "--handoff", str(case.handoff),
             "--registry-root", str(ROOT), "--json"],
            capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        packet = json.loads(run.stdout)
        self.assertEqual(packet["images"], [])
        self.assertNotIn("cover_asset_id", packet)
        self.assertIn("COVER_REQUIRED", packet["blockers"])
        preview_path = case.graphic / "receipts/graphic-preview.md"
        content = preview_path.read_text(encoding="utf-8")
        self.assertIn(case.text, content)
        self.assertIn("No images declared (text-only draft).", content)
        self.assertNotIn("![", content)
        ledger = json.loads((case.graphic / "03_images/image-ledger.json").read_text())
        self.assertEqual((ledger["image_plan"], ledger["images"]), ("TEXT_ONLY", []))
        quality = json.loads((case.graphic / "05_quality/graphic-qc.json").read_text())
        self.assertEqual(quality["overall"], "FAIL")
        self.assertFalse(next(c for c in quality["checks"] if c["id"] == "target_cover_selected")["ok"])
        package = json.loads((case.graphic / "receipts/graphic-package.json").read_text())
        self.assertTruthyLineage(shared_copy.verify_package(case.root, case.graphic, package))
        offline = case.offline_cli(case.graphic, platforms=("wechat_article", "zhihu", "csdn", "juejin", "toutiao", "weibo"))
        self.assertEqual(offline.returncode, 0, offline.stderr)
        result = json.loads(offline.stdout)
        self.assertFalse(result["publish_authorized"])
        for entry in result["platforms"]:
            self.assertEqual(entry["status"], "BLOCKED")
            self.assertIsNone(entry["draft_ref"])
            self.assertIsNone(entry["draft_file_sha256"])
            history = json.loads((case.graphic / entry["receipt_ref"].removeprefix("project://")).read_text())
            self.assertIn("COVER_REQUIRED", history["receipt"]["blockers"])
            self.assertIsNone(history["draft"])
            self.assertFalse(history["publish_authorized"] or history["production_ready"])
        # A cover already on disk but not declared is neither generated nor
        # silently selected. Review the existing image as an explicit cover.
        old_path = case.graphic / result["platforms"][0]["receipt_ref"].removeprefix("project://")
        before = old_path.read_bytes()
        input_path = package_fixtures._input(case.graphic, title=shared_fixtures.TOPIC,
                                             draft="shared-copy.md", shared_copy=True, cover_asset_id="cover")
        actual = build_package(case.graphic, case.handoff, input_path, ROOT, case.root, bundle_root=case.root)
        write_package(case.graphic, actual, case.root)
        self.assertNotIn("COVER_REQUIRED", actual["blockers"])
        target = case.offline_cli(case.graphic, platforms=("juejin",))
        self.assertEqual(target.returncode, 0, target.stderr)
        accepted = json.loads(target.stdout)
        self.assertNotEqual(accepted["batch"], result["batch"])
        self.assertEqual(accepted["platforms"][0]["status"], "AWAITING_PLATFORM_REVIEW")
        self.assertEqual(old_path.read_bytes(), before)

    def assertTruthyLineage(self, lineage):
        self.assertTrue(lineage["shared_copy_id"])
        self.assertTrue(lineage["draft_sha256"])

    def test_actual_make_content_x_text_only_gate_and_local_projection(self):
        case = gate_fixtures.GraphicLineTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case._answer()
        case._make_graphic_handoff()
        input_path = case.project / "graphic-input.json"
        data = json.loads(input_path.read_bytes())
        data.pop("cover_asset_id")
        data.update(platform_id="x", images=[])
        gate_fixtures._write(input_path, data)
        case._approve()
        # Deliberately leave the unrelated legacy PNG in the project: it must
        # not be selected or generated by a text-only request.
        def cli(command, *extra):
            return hidden_run(
                [python_executable(), str(ROOT / "scripts/make_content.py"), command,
                 "--project", str(case.project), *extra], capture_output=True, text=True,
                encoding="utf-8", timeout=60)
        checked = cli("check")
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        report = json.loads(checked.stdout)
        rights = next(g for g in report["gates"] if g["gate"] == "asset_rights")
        self.assertTrue(rights["ok"])
        self.assertIn("text-only", rights["detail"])
        run = cli("run")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        run_report = json.loads(run.stdout)
        self.assertFalse(run_report["publish_authorized"] or run_report["production_ready"])
        packet_path = case.project / run_report["package"]
        packet = json.loads(packet_path.read_bytes())
        self.assertEqual(packet["images"], [])
        self.assertNotIn("COVER_REQUIRED", packet["blockers"])
        preview = (case.project / run_report["preview"]).read_text(encoding="utf-8")
        self.assertIn("No images declared (text-only draft).", preview)
        self.assertNotIn("![", preview)
        output = case.project / "offline-plain"
        shaped = hidden_run(
            [python_executable(), str(ROOT / "scripts/platform_delivery.py"), "pack", "--package", str(packet_path),
             "--platforms", "x,wechat_article", "--out", str(output)],
            capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(shaped.returncode, 0, shaped.stdout + shaped.stderr)
        x = json.loads((output / "x.draft.json").read_text())
        wechat = json.loads((output / "wechat_article.receipt.json").read_text())
        self.assertEqual(x["media_refs"], [])
        self.assertNotIn("COVER_REQUIRED", x["blockers"])
        self.assertIn("LoRA", x["body"])
        self.assertIn("COVER_REQUIRED", wechat["blockers"])
        self.assertEqual(wechat["publication_state"], "NOT_PUBLISHED")
        # Changing to a cover-requiring target without selecting a real cover
        # must fail the actual production preflight, not invent one.
        gate_fixtures._write(input_path, {**data, "platform_id": "wechat_article"})
        case._approve()
        blocked = cli("check")
        self.assertEqual(blocked.returncode, 4, blocked.stdout + blocked.stderr)
        new_report = json.loads(blocked.stdout)
        rights = next(g for g in new_report["gates"] if g["gate"] == "asset_rights")
        self.assertFalse(rights["ok"])
        self.assertIn("COVER_REQUIRED", rights["detail"])

    def test_named_copy_approval_is_stale_on_same_path_graphic_changes(self):
        from contentops.workflow import copy_review
        case = gate_fixtures.GraphicLineTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case._answer()
        initial = copy_review.status(case.project)
        self.assertEqual(initial["state"], "APPROVED")
        image = case.project / "assets/images/a.png"
        original = image.read_bytes()
        Image.new("RGB", (32, 24), "navy").save(image)
        # Actual formal check refuses the old named copy even if replacement
        # is a valid static image with current readable rights.
        report = gate_fixtures.gates.check(case.project, root=ROOT)
        review = next(g for g in report["gates"] if g["gate"] == "copy_review")
        rights = next(g for g in report["gates"] if g["gate"] == "asset_rights")
        self.assertFalse(review["ok"])
        self.assertTrue(rights["ok"])
        self.assertEqual(copy_review.status(case.project)["state"], "STALE")
        image.write_bytes(original)
        self.assertEqual(copy_review.status(case.project)["state"], "APPROVED")
        approval = case.project / "assets/a.rights.json"
        raw = approval.read_bytes()
        approval.write_bytes(raw + b" ")
        self.assertEqual(copy_review.status(case.project)["state"], "STALE")
        approval.write_bytes(raw)
        self.assertEqual(copy_review.status(case.project)["state"], "APPROVED")
        # Non-default declared source must not ride on draft.md's fingerprint.
        inputs = case.project / "graphic-input.json"
        input_data = json.loads(inputs.read_bytes())
        alternate = case.project / "alternate.md"
        alternate.write_bytes((case.project / "draft.md").read_bytes())
        gate_fixtures._write(inputs, {**input_data, "draft": "alternate.md"})
        case._approve()
        self.assertEqual(copy_review.status(case.project)["state"], "APPROVED")
        alternate.write_bytes(alternate.read_bytes() + b"\nNew assertion.")
        self.assertEqual(copy_review.status(case.project)["state"], "STALE")

    def test_plain_plan_rejects_visible_or_claimed_undeclared_images_and_invalid_ledger(self):
        with tempfile.TemporaryDirectory() as raw:
            project = package_fixtures._project(Path(raw))
            handoff = package_fixtures._handoff(project, platform="x")
            draft = project / "draft.md"
            input_path = package_fixtures._input(project, platform_id="x", images=[])
            for text in ("看如下图可知实际结果。", "见图1的实测结果。", "As shown in Figure 1, the output differs.",
                         "![test](assets/cover.png)", "![test](https://example.invalid/remote.png)",
                         "<img src='assets/cover.png'>", "![test][unknown]",
                         "Actual prose ![](assets/cover.png)"):
                with self.subTest(text=text):
                    draft.write_text(text, encoding="utf-8")
                    with self.assertRaises(GraphicPackageError):
                        build_package(project, handoff, input_path, ROOT)
            # A literal example does not become a media request.
            draft.write_text("Use this literal example:\n\n`![not an image](example.png)`\n\n"
                             "```md\n![literal](fixtures.png)\n```", encoding="utf-8")
            package = build_package(project, handoff, input_path, ROOT)
            self.assertEqual(package["images"], [])
            input_path = package_fixtures._input(project, platform_id="x", images=None)
            with self.assertRaisesRegex(GraphicPackageError, "IMAGES_REQUIRED"):
                build_package(project, handoff, input_path, ROOT)

    def test_static_image_ledger_and_cover_identity_still_recheck_actual_bytes(self):
        with tempfile.TemporaryDirectory() as raw:
            project = package_fixtures._project(Path(raw))
            handoff = package_fixtures._handoff(project)
            image = project / "assets/cover.png"
            original = image.read_bytes()
            path = package_fixtures._input(project, cover_asset_id="cover")
            packet = build_package(project, handoff, path, ROOT)
            self.assertNotIn("COVER_REQUIRED", packet["blockers"])
            draft_text = (project / "draft.md").read_text()
            verify_package_visuals(project, packet, draft_text, ROOT)
            # Truncation or an animated PNG is not a usable static image.
            image.write_bytes(original[:45])
            with self.assertRaisesRegex(GraphicPackageError, "IMAGE_UNDECODABLE"):
                build_package(project, handoff, path, ROOT)
            first = Image.new("RGB", (60, 40), "red")
            second = Image.new("RGB", (60, 40), "navy")
            first.save(image, format="PNG", save_all=True, append_images=[second], duration=100, loop=0)
            with self.assertRaisesRegex(GraphicPackageError, "IMAGE_ANIMATION_UNSUPPORTED"):
                build_package(project, handoff, path, ROOT)
            first.save(image, format="GIF", save_all=True, append_images=[second], duration=100, loop=0)
            with self.assertRaisesRegex(GraphicPackageError, "IMAGE_UNDECODABLE"):
                build_package(project, handoff, path, ROOT)
            image.write_bytes(original)
            rights = project / "assets/cover.rights.json"
            prior = rights.read_bytes()
            rights.write_bytes(prior + b" ")
            with self.assertRaisesRegex(GraphicPackageError, "IMAGE_PACKAGE_STALE"):
                verify_package_visuals(project, packet, draft_text, ROOT)
            rights.write_bytes(prior)
            verify_package_visuals(project, packet, draft_text, ROOT)
            # A rights file allowed by the package must also be a portable
            # bounded input to the named approval fingerprint.
            input_data = json.loads(path.read_text())
            input_data["images"][0]["rights"]["review_evidence"] = str(rights.resolve())
            path.write_text(json.dumps(input_data))
            with self.assertRaisesRegex(GraphicPackageError, "IMAGE_RIGHTS_INVALID"):
                build_package(project, handoff, path, ROOT)
            input_data["images"][0]["rights"]["review_evidence"] = "assets/cover.rights.json"
            path.write_text(json.dumps(input_data))
            rights.write_bytes(prior + b" " * (1024 * 1024))
            with self.assertRaisesRegex(GraphicPackageError, "IMAGE_RIGHTS_INVALID"):
                build_package(project, handoff, path, ROOT)
            rights.write_bytes(prior)
            # An inventory image without a nominated cover cannot prove a cover.
            none_selected = package_fixtures._input(project)
            no_cover = build_package(project, handoff, none_selected, ROOT)
            self.assertIn("COVER_REQUIRED", no_cover["blockers"])
            self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(), packet["images"][0]["sha256"])


if __name__ == "__main__":
    unittest.main()
