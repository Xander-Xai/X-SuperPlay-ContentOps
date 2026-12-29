"""Offline unit + unmocked integration tests for A/B-roll storyboard authority (423-C).

Runs via unittest only; no network, no provider credentials, no media binaries.
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for item in (ROOT / "src", ROOT / "scripts"):
    if str(item) not in sys.path:
        sys.path.insert(0, str(item))

from contentops.media import motion_sample, stock_selection, storyboard_adapter as sa  # noqa: E402
from contentops.media.stock_selection import StockSelectionError  # noqa: E402


def _lines():
    return [
        {"id": "l1", "text": "First line.", "asset_id": "a1", "claim": "c1"},
        {"id": "l2", "text": "Second line.", "asset_id": "a2"},
    ]


def _visuals():
    return [
        {
            "shot_id": "s1", "segment_id": "l1", "asset_id": "a1", "visual_role": "proof",
            "evidence_ref": "c1", "roll": "A_ROLL", "motion_mode": "SOURCE",
            "visual_focus": "Input pipeline", "duration_weight": 1.0,
        },
        {
            "shot_id": "s2", "segment_id": "l2", "asset_id": "a2", "visual_role": "context",
            "roll": "B_ROLL", "motion_mode": "SOURCE", "visual_focus": "Detail crop",
            "duration_weight": 1.0,
        },
    ]


def _assets():
    return {
        "a1": {"id": "a1", "type": "IMAGE", "usage_scope": "VISUAL_USE", "sha256": "a" * 64,
               "evidence_capable": True, "claim_ids": ["c1"], "source_ref": "c1"},
        "a2": {"id": "a2", "type": "IMAGE", "usage_scope": "VISUAL_USE", "sha256": "b" * 64},
    }


def _narration():
    return {
        "schema": "contentops.m5-narration/v1",
        "duration_s": 4.0,
        "lines": [
            {"line_id": "l1", "start": 0.0, "duration": 2.0},
            {"line_id": "l2", "start": 2.0, "duration": 2.0},
        ],
    }


def _board():
    return {
        "ab_roll_policy": "CURRENT_EXPLICIT",
        "shots": [
            {"shot_id": "s1", "segment_id": "l1", "start": 0.0, "end": 2.0, "duration": 2.0,
             "duration_s": 2.0, "audio_mode": "dub"},
            {"shot_id": "s2", "segment_id": "l2", "start": 2.0, "end": 4.0, "duration": 2.0,
             "duration_s": 2.0, "audio_mode": "dub"},
        ],
    }


def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


class VisualOrderAndRollPlanTest(unittest.TestCase):
    def test_validate_visual_order_accepts_none_and_ordered(self) -> None:
        sa.validate_visual_order(_lines(), None)
        sa.validate_visual_order(_lines(), _visuals())

    def test_validate_visual_order_rejections(self) -> None:
        with self.assertRaisesRegex(sa.StoryboardContractError, "VISUAL_PLAN_REQUIRED"):
            sa.validate_visual_order(_lines(), [])
        swapped = list(reversed(_visuals()))
        with self.assertRaisesRegex(sa.StoryboardContractError, "VISUAL_SEGMENT_ORDER_MISMATCH"):
            sa.validate_visual_order(_lines(), swapped)
        bad_seg = _visuals()
        bad_seg[1]["segment_id"] = "missing"
        with self.assertRaisesRegex(sa.StoryboardContractError, "VISUAL_SEGMENT_UNKNOWN"):
            sa.validate_visual_order(_lines(), bad_seg)
        partial = [_visuals()[0], _visuals()[0]]
        with self.assertRaisesRegex(sa.StoryboardContractError, "VISUAL_SEGMENT_MISSING"):
            sa.validate_visual_order(_lines(), partial)
        for w in (0, -1, True, float("nan")):
            rows = _visuals()
            rows[0]["duration_weight"] = w
            with self.assertRaisesRegex(sa.StoryboardContractError, "VISUAL_DURATION_WEIGHT_INVALID"):
                sa.validate_visual_order(_lines(), rows)

    def test_validate_roll_plan_inactive_and_active(self) -> None:
        legacy = [{"segment_id": "l1", "asset_id": "a1"}, {"segment_id": "l2", "asset_id": "a2"}]
        self.assertIs(sa.validate_roll_plan(_lines(), legacy, required=False), False)
        self.assertIs(sa.validate_roll_plan(_lines(), _visuals()), True)

    def test_validate_roll_plan_rejects_unsupported_fields_and_shapes(self) -> None:
        rows = _visuals()
        rows[0]["crop"] = [0, 0, 10, 10]
        with self.assertRaisesRegex(sa.StoryboardContractError, "AB_ROLL_UNSUPPORTED_SHOT_FIELDS"):
            sa.validate_roll_plan(_lines(), rows)

        rows = _visuals()
        rows[1]["audio_mode"] = "native"
        with self.assertRaisesRegex(sa.StoryboardContractError, "AB_ROLL_UNSUPPORTED_SHOT_FIELDS"):
            sa.validate_roll_plan(_lines(), rows)

        rows = _visuals()
        rows[0]["visual_role"] = "transition"
        with self.assertRaisesRegex(sa.StoryboardContractError, "AB_ROLL_PRIMARY_REQUIRED"):
            sa.validate_roll_plan(_lines(), rows)

        rows = _visuals()
        for r in rows:
            r["roll"] = "B_ROLL"
        with self.assertRaisesRegex(sa.StoryboardContractError, "AB_ROLL_PRIMARY_REQUIRED"):
            sa.validate_roll_plan(_lines(), rows)

        rows = _visuals()
        rows[0]["motion_mode"] = "ANIMATE"
        with self.assertRaisesRegex(sa.StoryboardContractError, "AB_ROLL_EVIDENCE_MUST_REMAIN_SOURCE"):
            sa.validate_roll_plan(_lines(), rows)

        rows = _visuals()
        rows[1]["shot_id"] = "s1"
        with self.assertRaisesRegex(sa.StoryboardContractError, "AB_ROLL_SHOT_INVALID"):
            sa.validate_roll_plan(_lines(), rows)


class VisualAssetScopeTest(unittest.TestCase):
    def test_stock_only_as_illustrative_b_roll(self) -> None:
        stock = {"id": "s", "type": "IMAGE", "origin": "STOCK_PROVIDER", "usage_scope": "VISUAL_USE"}
        row = {"roll": "B_ROLL", "motion_mode": "SOURCE", "visual_role": "context", "asset_id": "s"}
        sa.validate_visual_asset(row, _lines()[1], stock, strict=True)
        for changed in (
            {**row, "roll": "A_ROLL"},
            {**row, "motion_mode": "ANIMATE"},
            {**row, "evidence_ref": "c2"},
        ):
            with self.assertRaisesRegex(sa.StoryboardContractError, "STOCK_BROLL_ILLUSTRATION_ONLY"):
                sa.validate_visual_asset(changed, _lines()[1], stock, strict=True)

    def test_claim_verification_only_and_proof_evidence_rules(self) -> None:
        with self.assertRaisesRegex(sa.StoryboardContractError, "VISUAL_MATERIAL_EVIDENCE_ONLY"):
            sa.validate_visual_asset(
                {"roll": "B_ROLL"}, _lines()[1],
                {"type": "IMAGE", "usage_scope": "CLAIM_VERIFICATION_ONLY"}, strict=False,
            )
        with self.assertRaisesRegex(sa.StoryboardContractError, "evidence_ref"):
            sa.validate_visual_asset(
                {"roll": "A_ROLL", "visual_role": "proof"}, _lines()[0],
                {"type": "IMAGE", "evidence_capable": True}, strict=False,
            )
        with self.assertRaisesRegex(sa.StoryboardContractError, "VISUAL_ASSET_NOT_FACTUAL_EVIDENCE"):
            sa.validate_visual_asset(
                {"roll": "A_ROLL", "visual_role": "proof", "evidence_ref": "c1"}, _lines()[0],
                {"type": "IMAGE", "generated": True, "evidence_capable": False}, strict=False,
            )

    def test_validate_script_visual_assets(self) -> None:
        self.assertIs(sa.validate_script_visual_assets({"lines": _lines(), "visual_shots": _visuals()}, _assets()), True)
        with self.assertRaisesRegex(sa.StoryboardContractError, "VISUAL_ASSET_UNREGISTERED"):
            sa.validate_script_visual_assets(
                {"lines": _lines(), "visual_shots": _visuals()},
                {"a1": _assets()["a1"]},
            )


class RollMediaWindowTest(unittest.TestCase):
    def _fixture(self, tmp: Path, content: bytes = b"media-bytes"):
        project = tmp / "project"
        f = project / "assets/shot.png"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(content)
        label = "project://assets/shot.png"
        sha = hashlib.sha256(content).hexdigest()
        asset = {"id": "a1", "repo_path": label, "sha256": sha, "type": "IMAGE"}
        shot = {"shot_id": "s1", "source": label, "image": label, "duration": 2.0}
        return project, asset, shot

    def test_still_window_happy_path(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            project, asset, shot = self._fixture(Path(d))
            out = sa.check_roll_media_window(shot, asset, ROOT, inspect=False, project=project)
            self.assertEqual(out, {"sha256": asset["sha256"], "kind": "STILL"})

    def test_media_identity_changed(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            project, asset, shot = self._fixture(Path(d))
            (project / "assets/shot.png").write_bytes(b"tampered")
            with self.assertRaisesRegex(sa.StoryboardContractError, "AB_ROLL_MEDIA_IDENTITY_CHANGED"):
                sa.check_roll_media_window(shot, asset, ROOT, inspect=False, project=project)

    def test_video_window_checks(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            project = tmp / "project"
            f = project / "assets/clip.mp4"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"mp4-bytes")
            label = "project://assets/clip.mp4"
            asset = {"id": "v1", "repo_path": label, "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "type": "VIDEO"}
            base_shot = {"shot_id": "s1", "source": label, "video": label, "duration": 3.0}

            with self.assertRaisesRegex(sa.StoryboardContractError, "AB_ROLL_VIDEO_WINDOW_UNVERIFIED"):
                sa.check_roll_media_window(base_shot, asset, ROOT, inspect=False, project=project)

            good = {"sha256": asset["sha256"], "kind": "VIDEO", "available_s": 3.5,
                    "decoded_frames": 105, "in_s": 0.0, "out_s": 3.0}
            shot = {**base_shot, "source_window": good}
            self.assertEqual(sa.check_roll_media_window(shot, asset, ROOT, inspect=False, project=project), good)

            with self.assertRaisesRegex(sa.StoryboardContractError, "AB_ROLL_VIDEO_WINDOW_STALE"):
                sa.check_roll_media_window({**shot, "source_window": {**good, "out_s": 2.0}}, asset, ROOT, inspect=False, project=project)

            short = {**good, "available_s": 1.0}
            with self.assertRaisesRegex(sa.StoryboardContractError, "AB_ROLL_SOURCE_TOO_SHORT"):
                sa.check_roll_media_window({**base_shot, "source_window": short}, asset, ROOT, inspect=False, project=project)


class CurrentBoardTimingTest(unittest.TestCase):
    def test_verify_current_board_timing_happy_and_stale(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            project = Path(d) / "project"
            _write_json(project / "receipts/narration.json", _narration())
            script = {"lines": _lines(), "visual_shots": _visuals()}
            board = _board()
            out = sa.verify_current_board_timing(project, script, board)
            self.assertEqual(set(out), {"s1", "s2"})
            self.assertEqual(out["s1"]["start"], 0.0)
            self.assertEqual(out["s1"]["end"], 2.0)
            self.assertEqual(out["s2"]["start"], 2.0)
            self.assertEqual(out["s2"]["end"], 4.0)
            self.assertEqual(len(out["s1"]["narration_receipt_sha256"]), 64)

            bad = _board()
            bad["shots"][1]["start"] = 2.5
            bad["shots"][1]["end"] = 4.0
            bad["shots"][1]["duration"] = 1.5
            bad["shots"][1]["duration_s"] = 1.5
            with self.assertRaisesRegex(sa.StoryboardContractError, "AB_ROLL_CURRENT_CUE_INTERVAL_CHANGED"):
                sa.verify_current_board_timing(project, script, bad)

            native = _board()
            native["shots"][0]["audio_mode"] = "native"
            with self.assertRaisesRegex(sa.StoryboardContractError, "NATIVE_AROLL_UNSUPPORTED"):
                sa.verify_current_board_timing(project, script, native)

    def test_missing_narration_receipt_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            project = Path(d) / "project"
            project.mkdir(parents=True)
            with self.assertRaisesRegex(sa.StoryboardContractError, "AB_ROLL_CURRENT_NARRATION_TIMING_REQUIRED"):
                sa.verify_current_board_timing(project, {"lines": _lines(), "visual_shots": _visuals()}, _board())

    def test_stock_selection_lazy_hooks_do_not_import_error(self) -> None:
        # Unmocked regression test for main's previously dangling lazy imports:
        # stock_selection.verify_board_timing / verify_board must reach the real
        # storyboard_adapter functions and surface StockSelectionError, never ImportError.
        with tempfile.TemporaryDirectory() as d:
            project = Path(d) / "project"
            project.mkdir(parents=True)
            stock_board = {"shots": [{"shot_id": "s1", "stock_review": True}]}
            with self.assertRaises(StockSelectionError):
                stock_selection.verify_board_timing(project, {"lines": _lines()}, stock_board)

    def test_current_roll_authority_returns_none_without_explicit_plan(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            project = Path(d) / "project"
            project.mkdir(parents=True)
            self.assertIsNone(sa.current_roll_authority(project, ROOT, {"lines": _lines()}))


class MotionSampleTargetSizeTest(unittest.TestCase):
    def _probe(self, w: int, h: int):
        return {
            "width": w, "height": h, "codec_name": "h264", "pix_fmt": "yuv420p",
            "has_audio": False, "duration_s": 4.0, "avg_frame_rate": "30/1",
            "r_frame_rate": "30/1", "frame_timestamps": [round(i / 30.0, 6) for i in range(120)],
        }

    def test_target_size_horizontal_and_default_vertical(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            sample = Path(d) / "sample.mp4"
            sample.write_bytes(b"probe-injected-sample")
            out_h = motion_sample.check_motion_sample(sample, probe=self._probe(1920, 1080), target_size=(1920, 1080))
            self.assertEqual(out_h["state"], "TECHNICALLY_CHECKED")
            self.assertEqual((out_h["width"], out_h["height"]), (1920, 1080))

            out_default = motion_sample.check_motion_sample(sample, probe=self._probe(1920, 1080))
            self.assertNotEqual(out_default.get("state"), "TECHNICALLY_CHECKED")

            out_v = motion_sample.check_motion_sample(sample, probe=self._probe(1080, 1920))
            self.assertEqual(out_v["state"], "TECHNICALLY_CHECKED")

            out_bad = motion_sample.check_motion_sample(sample, probe=self._probe(640, 360), target_size=(640, 360))
            self.assertEqual(out_bad["state"], "BLOCKED")
            self.assertTrue(out_bad["reason"].startswith("SAMPLE_DIMENSIONS"), out_bad["reason"])


if __name__ == "__main__":
    unittest.main()
