"""Tests for the unified X delivery pipeline (scripts/x_deliver.py)."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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


def _write_generated_image(
    path: Path,
    *,
    approve: bool = True,
    color: tuple[int, int, int] = (15, 17, 23),
) -> str:
    from PIL import Image
    from contentops.graphic import image_router

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (1600, 900), color).save(path, format="PNG")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    sidecar = path.with_suffix(path.suffix + ".receipt.json")
    sidecar.write_text(
        json.dumps(
            {
                "schema": image_router.RECEIPT_SCHEMA,
                "ok": True,
                "sha256": digest,
                "provider_used": "html",
                "strategy_id": "editorial-swiss-v1",
                "asset_kind": "cover",
                "requested_order": ["codex", "minimax", "html"],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    if approve:
        review = path.with_suffix(path.suffix + f".review-{digest}.json")
        review.write_text(
            json.dumps(
                {
                    "schema": image_router.VISUAL_REVIEW_SCHEMA,
                    "status": "APPROVED",
                    "image_sha256": digest,
                    "reviewer": "FixtureReviewer",
                    "opinion": "Visual review passed",
                    "reviewed_at": "2026-12-26T00:00:00Z",
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    return digest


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

    def test_regen_image_revalidates_upstream_approval_after_asset_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            post = _base_post()
            post["post_format"] = "image"
            post["image"] = {"path": "assets/20261220-test.png"}
            post["image_brief"] = "A diagram"
            post["alt_text"] = "A diagram showing gates."
            post["image_status"] = "generated"
            _write_generated_image(project / "assets" / "20261220-test.png", approve=True)
            _write_project(project, post)

            def _fake_regen(_platform, *, cover_path, **_kwargs):
                _write_generated_image(Path(cover_path), approve=True, color=(200, 10, 10))
                return {"ok": True}

            with patch.object(x_deliver.image_router, "ensure_cover", _fake_regen):
                with self.assertRaises(x_post.Refusal) as ctx:
                    x_deliver.deliver(project, "20261220-test", execute=True, regen_image=True)
            self.assertEqual(ctx.exception.code, "UPSTREAM_REVIEW_BLOCKED")
            self.assertIn("COPY_REVIEW_STALE", ctx.exception.detail)

    def test_missing_image_auto_generation_revalidates_upstream_approval(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            post = _base_post()
            post["post_format"] = "image"
            post["image"] = {"path": "assets/20261220-test.png"}
            post["image_brief"] = "A diagram"
            post["alt_text"] = "A diagram showing gates."
            post["image_status"] = "missing"
            _write_project(project, post)

            def _fake_generate(_platform, *, cover_path, **_kwargs):
                _write_generated_image(Path(cover_path), approve=True, color=(10, 200, 10))
                return {"ok": True}

            with patch.object(x_deliver.image_router, "ensure_cover", _fake_generate):
                with self.assertRaises(x_post.Refusal) as ctx:
                    x_deliver.deliver(project, "20261220-test", execute=True)
            self.assertEqual(ctx.exception.code, "UPSTREAM_REVIEW_BLOCKED")
            self.assertIn("COPY_REVIEW_STALE", ctx.exception.detail)

    def test_run_delivery_refusal_payload_is_sanitized_and_receipt_path_honest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _write_project(Path(tmp), _base_post())
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                result = x_deliver.run_delivery(
                    x_deliver.delivery_runner.DeliveryRequest(
                        platform="x",
                        project_dir=project,
                        content_id="20261220-missing",
                        execute=False,
                        emit=True,
                    )
                )
            self.assertFalse(result.ok)
            self.assertEqual(result.failed_stage, "POST_NOT_FOUND")
            self.assertIsNone(result.receipt_path)
            blob = json.dumps(result.receipt, ensure_ascii=False)
            self.assertNotIn(str(project.resolve()), blob)
            self.assertNotIn(str(project.resolve()), buf.getvalue())
            self.assertIn("project://", blob)

    def test_run_delivery_dry_run_does_not_report_nonexistent_preview_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _write_project(Path(tmp), _base_post())
            result = x_deliver.run_delivery(
                x_deliver.delivery_runner.DeliveryRequest(
                    platform="x",
                    project_dir=project,
                    content_id="20261220-test",
                    execute=False,
                    emit=False,
                )
            )
            self.assertTrue(result.ok)
            self.assertIsNone(result.receipt_path)
            preview = project / "deliveries" / "20261220-test" / "x-delivery-receipt-preview.json"
            self.assertFalse(preview.exists())

            executed = x_deliver.run_delivery(
                x_deliver.delivery_runner.DeliveryRequest(
                    platform="x",
                    project_dir=project,
                    content_id="20261220-test",
                    execute=True,
                    emit=False,
                )
            )
            self.assertTrue(executed.ok)
            self.assertIsNotNone(executed.receipt_path)
            self.assertTrue(executed.receipt_path.is_file())

    def test_run_delivery_ignores_stale_attempt_and_preview_receipts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = _write_project(Path(tmp), _base_post())
            out_dir = project / "deliveries" / "20261220-test"
            out_dir.mkdir(parents=True, exist_ok=True)
            stale_attempt = out_dir / "x-delivery-receipt-attempt.json"
            stale_preview = out_dir / "x-delivery-receipt-preview.json"
            stale_attempt.write_text('{"stale": "attempt"}\n', encoding="utf-8")
            stale_preview.write_text('{"stale": "preview"}\n', encoding="utf-8")

            dry = x_deliver.run_delivery(
                x_deliver.delivery_runner.DeliveryRequest(
                    platform="x",
                    project_dir=project,
                    content_id="20261220-test",
                    execute=False,
                    emit=False,
                )
            )
            self.assertTrue(dry.ok)
            self.assertIsNone(dry.receipt_path)
            self.assertEqual(json.loads(stale_attempt.read_text(encoding="utf-8")), {"stale": "attempt"})
            self.assertEqual(json.loads(stale_preview.read_text(encoding="utf-8")), {"stale": "preview"})

            missing_dir = project / "deliveries" / "20261220-missing"
            missing_dir.mkdir(parents=True, exist_ok=True)
            stale_missing = missing_dir / "x-delivery-receipt-attempt.json"
            stale_missing.write_text('{"stale": "missing"}\n', encoding="utf-8")
            refused = x_deliver.run_delivery(
                x_deliver.delivery_runner.DeliveryRequest(
                    platform="x",
                    project_dir=project,
                    content_id="20261220-missing",
                    execute=False,
                    emit=False,
                )
            )
            self.assertFalse(refused.ok)
            self.assertEqual(refused.failed_stage, "POST_NOT_FOUND")
            self.assertIsNone(refused.receipt_path)
            self.assertEqual(json.loads(stale_missing.read_text(encoding="utf-8")), {"stale": "missing"})

            fake_ready = {
                "schema": "contentops.x-deliver/v1",
                "platform": "x",
                "executed": False,
                "status": "READY",
                "verdict": "READY",
                "published": False,
                "publish_authorized": False,
            }
            with patch.object(x_deliver, "deliver", return_value=fake_ready):
                ready = x_deliver.run_delivery(
                    x_deliver.delivery_runner.DeliveryRequest(
                        platform="x",
                        project_dir=project,
                        content_id="20261220-test",
                        execute=False,
                        emit=False,
                    )
                )
            self.assertTrue(ready.ok)
            self.assertIsNone(ready.receipt_path)
            self.assertEqual(json.loads(stale_preview.read_text(encoding="utf-8")), {"stale": "preview"})


if __name__ == "__main__":
    unittest.main()
