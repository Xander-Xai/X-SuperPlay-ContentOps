#!/usr/bin/env python3
"""Exercise local delivery with synthetic media and review receipts. No platform calls."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from test_video_platforms import (
    DNA_1024, _fixture_binding, _quality_receipt_fixture, _select_media, _test_media,
)

import ops_brief
import process_utils
import video_deliver
from contentops.platforms import video_package
from contentops.workflow import copy_review


ACCOUNT_1024 = "x-superplay-1024"
ACCOUNT_FI = "x-superplay-future-intelligence"
TARGETS_1024 = ("douyin", "xiaohongshu_video", "kuaishou", "bilibili", "shipinhao")
FIXTURE_REVIEW_TIME = "2026-12-19T00:00:00Z"
RATIOS = {"3:4", "4:3", "16:9"}


def cli(project: Path, verb: str, *options: str) -> tuple[int, dict]:
    stdout = io.StringIO()
    with redirect_stdout(stdout):
        code = video_deliver.main([verb, "--project", str(project), *options])
    return code, json.loads(stdout.getvalue())


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")


def review(project: Path, digest: str) -> None:
    write_json(project / "receipts/human-review.json", {
        **_fixture_binding(project), "decision": "APPROVE", "reviewer": "Synthetic test fixture",
        "reviewed_at": FIXTURE_REVIEW_TIME, "video_target": "project://final/episode.mp4",
        "video_sha256": digest,
    })


def episode(project: Path, account: str, targets: tuple[str, ...], *,
            horizontal: bool = False, reviewed: bool = True) -> tuple[Path, str]:
    (project / "final").mkdir(parents=True)
    (project / "script").mkdir()
    config = f"id: episode-{project.name}\naccount_slug: {account}\n"
    if horizontal:
        config += "target:\n  platform: bilibili\n  resolution: 1920x1080\n  native_relayout: true\n"
        write_json(project / "script/storyboard.json", {"size": "1920x1080"})
    (project / "project.yaml").write_text(config, encoding="utf-8")
    video = project / "final/episode.mp4"
    _test_media(video, "blue", 2, size="1920x1080" if horizontal else "144x256")
    digest = _select_media(project, video)
    if horizontal:
        production = project / "receipts/produce-video.json"
        updated = read_json(production)
        updated["quality_evidence"] = _quality_receipt_fixture(project, video, {
            "checks": [{"id": "native_storyboard_source_geometry", "ok": True}],
        })
        write_json(production, updated)
    write_json(project / "script/platform-copy.json", {
        pid: {"title": f"Git {pid[:8]}", "description": "This episode traces two parents.", "hashtags": ["git"]}
        for pid in targets
    })
    copy_review.decide(project, status_value="APPROVED", reviewer="Synthetic test fixture",
                       opinion="Offline fixture", reviewed_at=FIXTURE_REVIEW_TIME)
    if reviewed:
        review(project, digest)
    return video, digest


class SixPlatformDelivery(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        # Even a regression that attempts execution must remain offline.
        self.addCleanup(patch.stopall)
        patch.object(video_deliver, "_resolve_uploader", return_value=("fixture-sau", "on_path")).start()
        patch.object(video_deliver.video_delivery, "cookie_present", return_value=(True, "fixture.json")).start()

    def assert_pack(self, project: Path, target: str, aspect: str) -> dict:
        args = ("--platforms", target, "--thumbnails", "--tid", "231")
        code, summary = cli(project, "pack", *args)
        self.assertEqual(code, 0, summary)
        self.assertEqual(summary["state"], "READY_FOR_HANDOFF")
        self.assertEqual(summary["media"]["aspect"], aspect)
        self.assertEqual(summary["video_review"], "APPROVED_CURRENT_VIDEO")
        self.assertFalse(summary["publish_authorized"])
        self.assertFalse(summary["production_ready"])
        row = read_json(project / f"06_delivery/{target}.json")
        self.assertEqual(row["metadata"]["title"], f"Git {target[:8]}")
        code, result = cli(project, "dispatch", "--platforms", target)
        self.assertEqual(code, 0, result)
        self.assertEqual([row["outcome"] for row in result["results"]], ["PACKAGE_ONLY"])
        return summary

    def test_1024_five_targets_and_portable_handoff(self) -> None:
        project = self.root / "portrait"
        _, digest = episode(project, ACCOUNT_1024, TARGETS_1024)
        code, plan = cli(project, "plan")
        self.assertEqual(code, 0, plan)
        self.assertEqual([item["platform_id"] for item in plan["platforms"]], list(TARGETS_1024))
        for target in TARGETS_1024:
            with self.subTest(target=target):
                summary = self.assert_pack(project, target, "9:16")
        self.assertEqual(summary["media"]["path"], "project://final/episode.mp4")
        self.assertEqual(set(summary["thumbnails"]), RATIOS)
        moved = project.rename(self.root / "moved")
        for ref in summary["thumbnails"].values():
            self.assertTrue(ref.startswith("project://"))
            self.assertTrue((moved / ref.removeprefix("project://")).is_file())
        code, status = cli(moved, "status")
        self.assertEqual(code, 0, status)
        self.assertEqual(status["video_sha256"], digest)
        self.assertEqual(status["workflow_stage"], "LOCAL_HANDOFF_READY")
        self.assertEqual(cli(moved, "dispatch")[1]["results"][0]["outcome"], "PACKAGE_ONLY")

    def test_future_intelligence_native_horizontal_and_portrait_targets(self) -> None:
        portrait = self.root / "portrait-fi"
        episode(portrait, ACCOUNT_FI, ("douyin", "shipinhao"))
        native = self.root / "native-fi"
        episode(native, ACCOUNT_FI, ("bilibili",), horizontal=True)
        code, plan = cli(portrait, "plan")
        self.assertEqual(code, 0, plan)
        self.assertEqual([item["platform_id"] for item in plan["platforms"]], ["bilibili", "douyin", "shipinhao"])
        for target in ("douyin", "shipinhao"):
            with self.subTest(target=target):
                self.assert_pack(portrait, target, "9:16")
        summary = self.assert_pack(native, "bilibili", "16:9")
        self.assertEqual(summary["variant_selection"],
                         {"requested": "horizontal", "actual": "horizontal", "width": 1920, "height": 1080})

    def test_youtube_shorts_shaping_and_dispatch_boundaries(self) -> None:
        from contentops import accounts

        # Production account targets are unchanged. Enable the existing opt-in
        # YouTube spec for this offline account fixture.
        youtube = {**DNA_1024, "derived_platforms": [*DNA_1024["derived_platforms"], "youtube"]}
        project = self.root / "shorts"
        with patch.object(accounts, "load_named_account", return_value=youtube):
            _, digest = episode(project, ACCOUNT_1024, ("youtube",))
            summary = self.assert_pack(project, "youtube", "9:16")
            self.assertLessEqual(summary["media"]["duration_s"], 180)
            self.assert_draft_refused(project, "youtube", digest)
        copy = {"youtube": {"title": "Git", "description": "This episode.", "hashtags": ["git"]}}
        for duration, aspect, expected in ((180, "9:16", set()), (181, "9:16", {"DURATION_OVER_LIMIT"}),
                                           (180, "16:9", {"ASPECT_MISMATCH"})):
            shaped = video_package.build(
                project_id="shorts", account=youtube, platforms=["youtube"], project_copy=copy,
                media={**summary["media"], "aspect": aspect, "duration_s": duration},
            )
            self.assertEqual({r["code"] for r in shaped["platforms"][0]["issues"]} &
                             {"DURATION_OVER_LIMIT", "ASPECT_MISMATCH"}, expected)

    def assert_draft_refused(self, project: Path, target: str, digest: str) -> None:
        grant = project / "fixture-grant.json"
        write_json(grant, {"scope": "draft_only", "issuer": "Synthetic test fixture",
                           "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
                           "video_sha256": digest, "platforms": {target: {"execute": True}}})
        with patch.object(video_deliver, "hidden_run", side_effect=AssertionError("uploader called")):
            code, refused = cli(project, "dispatch", "--platforms", target, "--draft", "--execute",
                                "--grant", str(grant))
        self.assertEqual(code, 2, refused)
        self.assertTrue(refused["grant_verified"], refused)
        row = refused["results"][0]
        self.assertEqual(row["outcome"], "REFUSED")
        self.assertTrue(any("PLATFORM_DRAFT_NOT_VERIFIED" in reason for reason in row["reasons"]), row)

    def test_missing_review_tid_and_episode_copy(self) -> None:
        project = self.root / "unreviewed"
        _, digest = episode(project, ACCOUNT_1024, ("bilibili",), reviewed=False)
        code, missing = cli(project, "pack", "--platforms", "bilibili", "--tid", "231")
        self.assertEqual(code, 2, missing)
        self.assertEqual(missing["video_review"], "AWAITING_VIDEO_REVIEW")
        code, refused = cli(project, "dispatch", "--execute")
        self.assertEqual(code, 2, refused)
        self.assertTrue(refused["reason"].startswith(("VIDEO_REVIEW_REQUIRED", "VIDEO_PACK_REVIEW_CHANGED")), refused)
        review(project, digest)
        code, missing = cli(project, "pack", "--platforms", "bilibili")
        self.assertEqual(code, 2)
        self.assertIn("REQUIRED_ARG_MISSING", {r["code"] for r in missing["platforms"][0]["blockers"]})
        copy_file = project / "script/platform-copy.json"
        copy_file.rename(copy_file.with_suffix(".removed"))
        code, missing = cli(project, "pack", "--platforms", "bilibili", "--tid", "231")
        self.assertEqual(code, 2)
        self.assertIn("PROJECT_PLATFORM_COPY_REQUIRED", {r["code"] for r in missing["platforms"][0]["blockers"]})

    def test_channels_unverified_draft_and_url_blocked(self) -> None:
        project = self.root / "channels"
        _, digest = episode(project, ACCOUNT_FI, ("shipinhao",))
        self.assert_pack(project, "shipinhao", "9:16")
        self.assert_draft_refused(project, "shipinhao", digest)
        code, refused = self.record(project, "shipinhao", digest, "https://channels.weixin.qq.com/fixture")
        self.assertEqual(code, 2, refused)
        self.assertEqual(refused["state"], "BLOCKED")
        self.assertTrue(refused["reason"].startswith("VIDEO_WORK_URL_UNVERIFIED"))
        self.assertFalse((project / "receipts/video-published-shipinhao.json").exists())

    def test_thumbnails_single_ffmpeg_and_no_stale_fallback(self) -> None:
        project = self.root / "thumbnails"
        episode(project, ACCOUNT_1024, ("douyin",))
        runner = process_utils.hidden_run
        ffmpeg_calls = []

        def spy(argv, **kwargs):
            if argv[0] == "ffmpeg":
                ffmpeg_calls.append(argv)
            return runner(argv, **kwargs)

        with patch.object(video_deliver, "hidden_run", side_effect=spy), \
                patch.object(process_utils, "hidden_run", side_effect=spy):
            code, summary = cli(project, "pack", "--platforms", "douyin", "--thumbnails")
        self.assertEqual(code, 0, summary)
        self.assertEqual(set(summary["thumbnails"]), RATIOS)
        self.assertEqual(len(ffmpeg_calls), 1, ffmpeg_calls)
        self.assertIn("-filter_complex", ffmpeg_calls[0])
        self.assertIn("split=3", " ".join(ffmpeg_calls[0]))
        print(f"Thumbnail FFmpeg invocations: {len(ffmpeg_calls)}")

        def omit_outputs(argv, **kwargs):
            return CompletedProcess(argv, 0) if argv[0] == "ffmpeg" else runner(argv, **kwargs)

        with patch.object(video_deliver, "hidden_run", side_effect=omit_outputs), \
                patch.object(process_utils, "hidden_run", side_effect=omit_outputs):
            code, refused = cli(project, "pack", "--platforms", "douyin", "--thumbnails")
        self.assertEqual(code, 2, refused)
        self.assertEqual(refused["thumbnails"], {})
        self.assertEqual(refused["thumbnail_evidence"]["reason"], "NO_CURRENT_FRAME")
        self.assertTrue(all((project / ref.removeprefix("project://")).is_file()
                            for ref in summary["thumbnails"].values()))

    def record(self, project: Path, target: str, digest: str, url: str) -> tuple[int, dict]:
        return cli(project, "record", "--platform", target, "--url", url, "--confirmed-by",
                   "Synthetic test fixture", "--published-at", datetime.now(timezone.utc).isoformat(),
                   "--artifact-sha256", digest, "--confirm")

    def test_canonical_publication_visible_in_ops_brief(self) -> None:
        project = self.root / "publication"
        _, digest = episode(project, ACCOUNT_1024, ("bilibili",))
        self.assert_pack(project, "bilibili", "9:16")
        self.assertEqual(ops_brief._project_stage(project)["publication"][0]["state"], "NOT_RECORDED")
        for url in ("https://b23.tv/fixture", "http://www.bilibili.com/video/BV1ab411W7xQ"):
            code, refused = self.record(project, "bilibili", digest, url)
            self.assertEqual(code, 2, refused)
            self.assertTrue(refused["reason"].startswith("VIDEO_WORK_URL_UNVERIFIED"))
        receipt = project / "receipts/video-published-bilibili.json"
        self.assertFalse(receipt.exists())
        url = "https://www.bilibili.com/video/BV1ab411W7xQ"
        code, recorded = self.record(project, "bilibili", digest, url)
        self.assertEqual(code, 0, recorded)
        row = ops_brief._project_stage(project)
        self.assertEqual(row["publication"][0]["state"], "PUBLISHED_OPERATOR_RECORDED")
        self.assertFalse(row["publish_authorized"])
        self.assertFalse(recorded["live_verified"])
        self.assertEqual(recorded["receipt"], "receipts/video-published-bilibili.json")
        self.assertEqual(read_json(receipt)["post_url"], url)
        stale = read_json(receipt)
        stale["video_binding"]["package_sha256"] = "0" * 64
        write_json(receipt, stale)
        self.assertEqual(ops_brief._project_stage(project)["publication"][0]["state"], "UNBOUND_OR_STALE")


if __name__ == "__main__":
    unittest.main(verbosity=2)
