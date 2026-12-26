"""Standalone integration tests using real FFmpeg renders and Pillow."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # pragma: no cover - optional local dependency
    Image = None

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from process_utils import hidden_run, python_executable  # noqa: E402

VERTICAL = {"douyin", "shipinhao", "xiaohongshu_video", "bilibili_vertical", "kuaishou", "youtube"}
CRITERIA = {"hook_clarity", "claim_visual_truth", "motion_av_sync", "captions_readability", "audio_finish"}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe") and Image is not None,
                     "ffmpeg/ffprobe and Pillow are required")
class MultimodalPacketTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="multimodal-packet-test-")
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)

    def render(self, width=160, height=284, *, duration=4, antiphase=False) -> Path:
        video = self.work / "source.mp4"
        right = "-1*c0" if antiphase else "c0"
        result = hidden_run([
            "ffmpeg", "-nostdin", "-v", "error", "-y",
            "-f", "lavfi", "-i", f"testsrc2=s={width}x{height}:r=12:d={duration}",
            "-f", "lavfi", "-i", f"sine=f=440:r=48000:d={duration}",
            "-af", f"pan=stereo|c0=c0|c1={right}",
            "-c:v", "libx264", "-threads", "1", "-pix_fmt", "yuv420p", "-c:a", "aac", str(video),
        ], timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        return video

    def build(self, video, *, cli=False, **options):
        out = self.work / "packet"
        if cli:
            result = hidden_run([
                python_executable(), str(ROOT / "scripts/build_multimodal_packet.py"), str(video),
                "--out-dir", str(out), "--storyboard", str(options["storyboard"]),
                "--captions", str(options["captions"]),
            ], timeout=90)
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            from contentops.media.multimodal_packet import build_multimodal_packet
            build_multimodal_packet(video, out, **options)
        return out, json.loads((out / "packet.json").read_text(encoding="utf-8"))

    def assert_packet(self, video, out, packet, platforms):
        self.assertEqual(packet["schema"], "contentops.multimodal-packet/v1")
        self.assertEqual(packet["video_sha256"], digest(video))
        rubric = packet["rubric_template"]
        self.assertIs(rubric["production_ready"], False)
        self.assertIs(rubric["publish_authorized"], False)
        self.assertEqual(set(rubric["criteria"]), CRITERIA)
        for row in rubric["criteria"].values():
            self.assertEqual(set(row["allowed_verdicts"]), {"PASS", "FAIL", "REVIEW_REQUIRED", "NOT_OBSERVED"})
        paths = {artifact["path"] for artifact in packet["artifacts"]}
        self.assertEqual(paths, {png.relative_to(out).as_posix() for png in out.rglob("*.png")})
        self.assertEqual({p for p in paths if p.startswith("hud-overlay-")},
                         {f"hud-overlay-{platform}.png" for platform in platforms})
        self.assertTrue({"contact-sheet.png", "hook-strip.png"}.issubset(paths))
        for artifact in packet["artifacts"]:
            target = out / artifact["path"]
            self.assertEqual(artifact["sha256"], digest(target), target)
            with Image.open(target) as image:
                self.assertEqual(image.format, "PNG")
                self.assertGreater(image.width, 10)
                self.assertGreater(image.height, 10)
                image.load()

    def test_vertical_cli_binds_storyboard_samples_and_srt_coverage(self):
        video = self.render(162, 288)
        storyboard = self.work / "storyboard.json"
        storyboard.write_text(json.dumps({"shots": [
            {"shot_id": "hook", "start_s": 0, "end_s": 2, "claim_ids": ["claim-1"]},
            {"shot_id": "proof", "start_s": 2, "end_s": 4},
        ]}), encoding="utf-8")
        captions = self.work / "video.srt"
        captions.write_text("1\n00:00:00,000 --> 00:00:02,000\nFirst cue\n\n"
                            "2\n00:00:01,000 --> 00:00:03,000\nOverlap\n\n"
                            "3\n00:00:02,000 --> 00:00:04,000\nLast cue\n", encoding="utf-8")
        out, packet = self.build(video, cli=True, storyboard=storyboard, captions=captions)
        self.assert_packet(video, out, packet, VERTICAL)
        self.assertEqual(len(packet["contact_samples"]), 6)
        self.assertEqual({row["shot_id"] for row in packet["contact_samples"]}, {"hook", "proof"})
        self.assertEqual([row["requested_s"] for row in packet["hook_samples"]], [i / 2 for i in range(7)])
        self.assertEqual([row["pts_s"] for row in packet["hook_samples"]], [i / 2 for i in range(7)])
        summary = packet["subtitle_summary"]
        self.assertEqual(summary["coverage"]["coverage_ratio"], 1.0)
        self.assertEqual(summary["coverage"]["covered_duration_s"], 4.0)
        self.assertIn("claim-1", summary["cues"][0]["claim_ids"])
        self.assertEqual(summary["cues"][0]["geometry"], "SRT_LAYOUT_UNSPECIFIED")
        self.assertGreaterEqual(len(list((out / "subtitle-crops").glob("*.png"))), 2)
        self.assertFalse(packet["audio_telemetry"]["mono_cancellation_flagged"])

    def test_horizontal_defaults_and_short_hook_clamping(self):
        video = self.render(320, 180, duration=1)
        out, packet = self.build(video)
        self.assert_packet(video, out, packet, {"bilibili_horizontal"})
        self.assertEqual(len(packet["hook_samples"]), 7)
        self.assertLess(packet["hook_samples"][-1]["pts_s"], 1.0)
        self.assertEqual(packet["hook_samples"][2]["pts_s"], packet["hook_samples"][-1]["pts_s"])
        self.assertEqual(packet["subtitle_summary"]["cues"], [])
        self.assertTrue((out / "subtitle-crops").is_dir())
        self.assertIsInstance(packet["audio_telemetry"]["lufs_i"], float)
        self.assertIsInstance(packet["audio_telemetry"]["true_peak_dbtp"], float)
        self.assertEqual(packet["media_facts"]["streams"][0]["width"], 320)

    def test_seeded_collision_and_antiphase_are_visible_in_packet(self):
        video = self.render(162, 288, antiphase=True)
        captions = self.work / "video.ass"
        captions.write_text("""[Script Info]
PlayResX: 162
PlayResY: 288
[V4+ Styles]
Format: Name, Fontsize, Outline, Alignment, MarginL, MarginR, MarginV
Style: Safe,12,1,2,0,0,75
Style: Edge,16,1,3,0,1,4
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:01.00,Safe,,0,0,0,,First
Dialogue: 0,0:00:01.00,0:00:02.00,Safe,,0,0,0,,Middle
Dialogue: 0,0:00:02.00,0:00:04.00,Edge,,0,0,0,,At the edge
""", encoding="utf-8")
        platforms = {"douyin", "xiaohongshu_video"}
        out, packet = self.build(video, captions=captions, platforms=sorted(platforms))
        self.assert_packet(video, out, packet, platforms)
        audio = packet["audio_telemetry"]
        self.assertTrue(audio["mono_cancellation_flagged"])
        self.assertGreater(audio["mono_loss_db"], 6)
        summary = packet["subtitle_summary"]
        self.assertEqual(summary["hud_stamp"], "HUD_HYPOTHESIS_UNVERIFIED")
        for platform in platforms:
            collisions = summary["hud_collisions"][platform]["collisions"]
            self.assertIn("bottom_caption_bar", {hit["region"] for hit in collisions})
            self.assertIn("right_interaction_rail", {hit["region"] for hit in collisions})
        with Image.open(out / "hud-overlay-douyin.png") as dy, Image.open(out / "hud-overlay-xiaohongshu_video.png") as xhs:
            self.assertNotEqual(dy.tobytes(), xhs.tobytes())
        flagged = summary["cues"][-1]
        self.assertIsNotNone(flagged["crop_path"])
        with Image.open(out / flagged["crop_path"]) as crop:
            x0, y0, x1, y1 = flagged["crop_box_px"]
            self.assertEqual(crop.size, (x1 - x0, y1 - y0))
            self.assertEqual(y1, 288)

    def test_rejects_unknown_platform_and_preserves_existing_receipt(self):
        from contentops.media.multimodal_packet import build_multimodal_packet
        video = self.render()
        out = self.work / "packet"
        with self.assertRaisesRegex(ValueError, "platform"):
            build_multimodal_packet(video, out, platforms=["unknown"])
        self.assertFalse((out / "packet.json").exists())
        out.mkdir(exist_ok=True)
        existing = out / "packet.json"
        existing.write_text("previous packet", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            build_multimodal_packet(video, out)
        self.assertEqual(existing.read_text(encoding="utf-8"), "previous packet")


if __name__ == "__main__":
    unittest.main(verbosity=2)
