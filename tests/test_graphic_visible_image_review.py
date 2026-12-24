"""Generated-image review follows displayed article content, not code examples."""
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from contentops.graphic import image_router
from contentops.platforms import graphic_brief


class VisibleArticleImagesTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        image = self.project / "example.png"
        image.write_bytes(b"synthetic visual-review fixture")
        self.digest = hashlib.sha256(image.read_bytes()).hexdigest()
        image.with_suffix(".png.receipt.json").write_text(json.dumps({
            "schema": image_router.RECEIPT_SCHEMA, "ok": True, "sha256": self.digest,
        }), encoding="utf-8")

    def check(self, body, **fields):
        (self.project / "article.md").write_text(body, encoding="utf-8")
        return graphic_brief.image_review_evidence(
            self.project, {"article_path": "article.md", **fields},
        )

    def test_fenced_and_inline_syntax_examples_are_not_displayed_images(self):
        for example in (
            "```markdown\n![example](example.png)\n```\n",
            "Example: `<img src='example.png'>`.",
            "Example: ``![`caption`](example.png)``.",
        ):
            with self.subTest(example=example):
                state = self.check(example)
                self.assertEqual((state["status"], state["images"]), ("NOT_APPLICABLE", []))

    def test_visible_and_explicit_images_keep_the_review_gate(self):
        example = "```markdown\n![example](example.png)\n```\n"
        for body, fields in (
            (example + "![shown](example.png)", {}),
            ("`sample` <img src='example.png'>", {}),
            (example, {"cover": "example.png"}),
            (example, {"images": [{"path": "example.png"}]}),
            ("```markdown\n![ambiguous](example.png)", {}),
            ("unmatched ` and ![visible](example.png)", {}),
        ):
            with self.subTest(body=body, fields=fields):
                result = self.check(body, **fields)
                self.assertEqual(result["status"], "BLOCKED")
                self.assertEqual(result["images"][0]["image_sha256"], self.digest)
                self.assertEqual(result["images"][0]["status"], "NOT_REVIEWED")


    def test_generation_never_calls_provider_for_examples_only(self):
        fenced = "```markdown\n![example](not-a-target.png)\n```\n"
        inline = "Use `![example](not-inline.png)`.\n"
        body = fenced + inline
        with patch.object(image_router, "generate_graphic_image", return_value={}) as runner:
            opts = dict(platform="zhihu", project_dir=self.project, brief={"title": "Fixture"})
            self.assertEqual(image_router.ensure_inline_images(md_text=body, **opts), [])
            runner.assert_not_called()
            result = image_router.ensure_inline_images(
                md_text=body + '![visible](real.png "Caption")', **opts,
            )
            self.assertEqual(len(result), 1)
            self.assertEqual(runner.call_count, 1)
            self.assertEqual(runner.call_args.kwargs["out_path"], self.project / "real.png")

    def test_daily_plan_counts_the_same_real_images_as_review(self):
        import graphic_daily as daily
        source = self.project / "article.md"
        opts = {"article_path": "article.md", "title": "Fixture"}
        body = "```markdown\n![example](not-a-target.png)\n```\n"
        row = {"platform": "zhihu"}
        with (patch.object(daily.graphic_specs, "shape", return_value={}),
              patch.object(daily.graphic_specs, "spec", return_value={}),
              patch.object(image_router, "inline_requirements", return_value={"minimum": 1, "recommended": 1}),
              patch.object(graphic_brief, "writing_context_state", return_value={"ok": True})):
            source.write_text(body, encoding="utf-8")
            plan = daily.target_shape(self.project, row, opts)
            self.assertEqual(plan["inline_images"], 0)
            self.assertIn("INLINE_IMAGES_BELOW_MINIMUM:0<1", plan["blockers"])
            self.assertNotIn("INLINE_IMAGE_MISSING:not-a-target.png", plan["blockers"])
            source.write_text(body + "![shown](example.png)", encoding="utf-8")
            plan = daily.target_shape(self.project, row, opts)
            self.assertEqual(plan["inline_images"], 1)
            self.assertEqual(plan["image_review"]["status"], "BLOCKED")
