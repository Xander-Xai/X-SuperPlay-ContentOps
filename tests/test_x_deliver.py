"""Tests for the unified X delivery pipeline (scripts/x_deliver.py)."""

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

import x_deliver  # noqa: E402
import x_post  # noqa: E402


def _write_project(root: Path, post_payload: dict, account_slug: str = "x-superplay-english") -> Path:
    (root / "project.yaml").write_text(
        f"schema: contentops.project/v1\naccount_slug: {account_slug}\n",
        encoding="utf-8",
    )
    posts_dir = root / "posts"
    posts_dir.mkdir(parents=True, exist_ok=True)
    cid = post_payload["content_id"]
    (posts_dir / f"{cid}.json").write_text(
        json.dumps(post_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    from workflow_fixtures import approve_delivery_copy, prepare_research_and_grill
    if not (root / "00_preresearch" / "content-intent.json").is_file():
        prepare_research_and_grill(root, account_slug)
    approve_delivery_copy(root)
    return root


def _base_post(content_id: str = "20261220-test") -> dict:
    return {
        "schema": "contentops.x-post/v1",
        "content_id": content_id,
        "account_slug": "x-superplay-english",
        "language": "en",
        "post_format": "text",
        "mode": "workflow_artifact",
        "topic": "Verification gates in AI pipelines",
        "sources": ["repo://scripts/x_deliver.py"],
        "audience_job": "See why structural gates beat prompt-only checks",
        "proof_grade": "P1",
        "unique_artifact_ref": "repo://scripts/x_deliver.py",
        "experiment_variable": "gate check",
        "label": "WORKFLOW_ARTIFACT",
        "theses": [
            {
                "thesis": "T1",
                "evidence": "E1",
                "counterexample": "C1",
                "reader_action": "A1",
            },
            {
                "thesis": "T2",
                "evidence": "E2",
                "counterexample": "C2",
                "reader_action": "A2",
            },
            {
                "thesis": "T3",
                "evidence": "E3",
                "counterexample": "C3",
                "reader_action": "A3",
            },
        ],
        "red_team": ["R1", "R2", "R3"],
        "post_copy": {
            "parts": ["Exit code 0 is not a delivery receipt. Add structural gates before shipping."]
        },
        "image_brief": "",
        "image": None,
        "image_status": "missing",
        "alt_text": "",
        "prompt_ref": "post_brief",
        "provenance": None,
        "originality": {
            "purpose": "general_writing",
            "author_input": {"state": "none", "kind": None, "ref": None, "declared_by": None, "declared_at": None},
            "ai_assistance": ["research", "formatting"],
            "platform_eligibility": "NOT_ASSESSED",
        },
        "source_category": "workflow_artifact",
        "source_angles": ["gates"],
        "review": None,
        "status": "draft",
        "status_url": None,
        "scheduled_for": None,
        "metrics": None,
    }


class TestXDeliver(unittest.TestCase):
    def test_deliver_text_draft_writes_preview_and_card(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _write_project(Path(tmp), _base_post())
            receipt = x_deliver.deliver(project, "20261220-test", execute=True)
            self.assertEqual(receipt["verdict"], "DRAFT")
            self.assertTrue(Path(receipt["preview_html"]).is_file())
            self.assertTrue(Path(receipt["delivery_card"]).is_file())
            self.assertIsNone(receipt["package_receipt"])

    def test_deliver_image_format_refuses_missing_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            post = _base_post()
            post["post_format"] = "image"
            post["image_brief"] = "A diagram"
            post["alt_text"] = "A diagram showing gates."
            project = _write_project(Path(tmp), post)
            with self.assertRaises(x_post.Refusal) as ctx:
                x_deliver.deliver(project, "20261220-test", execute=True)
            self.assertEqual(ctx.exception.code, "IMAGE_MISSING")

    def test_deliver_refuses_over_280_weighted_chars(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            post = _base_post()
            post["post_copy"]["parts"] = ["中" * 141]  # 282 weighted chars
            project = _write_project(Path(tmp), post)
            with self.assertRaises(x_post.Refusal) as ctx:
                x_deliver.deliver(project, "20261220-test", execute=True)
            self.assertEqual(ctx.exception.code, "BLOCKED")

    def test_1024_accepts_zh_and_refuses_en(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            post = _base_post()
            post["account_slug"] = "x-superplay-1024"
            post["mode"] = "ai_exploration"
            post["language"] = "zh"
            post["post_copy"]["parts"] = ["把未知玩成结果：跑完 3 道硬门禁再发帖，比靠提示词许愿靠谱得多。"]
            project = _write_project(Path(tmp), post, account_slug="x-superplay-1024")
            receipt = x_deliver.deliver(project, "20261220-test", execute=True)
            self.assertEqual(receipt["account_slug"], "x-superplay-1024")
            self.assertEqual(receipt["verdict"], "DRAFT")

            post["language"] = "en"
            _write_project(Path(tmp), post, account_slug="x-superplay-1024")
            with self.assertRaises(x_post.Refusal) as ctx:
                x_deliver.deliver(project, "20261220-test", execute=True)
            self.assertEqual(ctx.exception.code, "LANGUAGE_MISMATCH")

    def test_future_intelligence_accepts_en_and_refuses_zh(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            post = _base_post()
            post["account_slug"] = "x-superplay-future-intelligence"
            post["mode"] = "engineering_breakdown"
            post["language"] = "en"
            project = _write_project(Path(tmp), post, account_slug="x-superplay-future-intelligence")
            receipt = x_deliver.deliver(project, "20261220-test", execute=True)
            self.assertEqual(receipt["account_slug"], "x-superplay-future-intelligence")
            self.assertEqual(receipt["verdict"], "DRAFT")

            post["language"] = "zh"
            _write_project(Path(tmp), post, account_slug="x-superplay-future-intelligence")
            with self.assertRaises(x_post.Refusal) as ctx:
                x_deliver.deliver(project, "20261220-test", execute=True)
            self.assertEqual(ctx.exception.code, "LANGUAGE_MISMATCH")


if __name__ == "__main__":
    unittest.main()
