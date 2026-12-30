"""End-to-end offline tests for Reference Replication & Closed-Loop Attribution.

Covers:
  - T1: scripts/replication.py & scripts/motion_handoff.py CLIs
  - T2: reference_ingest.py (multi-platform scan, peers import, VIDEO.md parse,
        offline fallback VIDEO.md, observation draft & anti-reuse invariants)
  - T3: editorial_experiments.py source-pattern attribution & replication_loop.py

Run: python tests/test_reference_replication_loop.py
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


def _run_cli(module, argv: list[str]) -> tuple[int, str, str]:
    out = io.StringIO()
    err = io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = module.main(argv)
    return rc, out.getvalue(), err.getvalue()


def _ffmpeg_available() -> bool:
    """Real media work needs real ffmpeg/ffprobe; without them there is no claim."""
    return bool(shutil.which("ffmpeg")) and bool(shutil.which("ffprobe"))


def _ffmpeg(args: list[str], *, timeout: float = 600.0) -> None:
    """Run one ffmpeg command through the repository's process policy helper.

    ``process_utils.hidden_run`` is the only sanctioned way to spawn a child
    process here (see ``scripts/check_subprocess_policy.py``); a bare
    ``subprocess.run`` in this file would flash a console window on Windows and
    fail the policy gate.
    """
    from process_utils import hidden_run

    proc = hidden_run(
        ["ffmpeg", "-y", "-v", "error", "-nostdin", *args], timeout=timeout, text=True
    )
    if proc.returncode != 0:
        raise AssertionError(f"ffmpeg exited {proc.returncode}: {proc.stderr}")


# Real ``rea-video`` VideoMD v1 timeline lines, copied verbatim from the Ticket 03
# spike (``out/source/video/timeline.md``) so the regression fixture carries the
# Chinese ``made~`` labels and their ``· 次选 …`` secondary candidates.
_VIDEOMD_TIMELINE_SHOTS = (
    "#01 0.0-5.5 | camera 下摇/下降+拉远/缩小 → 看不出 → 固定 | overlay 字幕、文字 | "
    "made~ 3D 渲染 38% · 次选 实拍 24% | material~ 制作方渲染 | remake AI 生成 / 3D 渲染 · G1 | flag 低置信",
    "#02 5.5-12.5 | camera 固定 → 看不出 → 右摇/右移 → 看不出 → … | transition 划像 0.5s | "
    "made~ 代码/模板渲染 53% · 次选 3D 渲染 37% | material~ 制作方渲染 | remake 代码渲染 · 段1 | flag 低置信",
    "#03 12.5-20.0 | camera 固定 → 推近/放大 → 上摇/上升+推近/放大 → 推近/放大 | transition 叠化 0.2s | "
    "overlay 字幕、标题 | made~ 实拍 40% · 次选 AI 生成视频 37% | material~ 用户真实素材 | "
    "remake 实拍 · S1 | flag 低置信,待确认",
)

_VIDEOMD_TIMELINE_DOC = (
    "---\nvideomd: 1\npart: timeline\nshots: 3\ntokens: 353\n---\n\n# 时间线\n\n"
    "```videomd-timeline\n" + "\n".join(_VIDEOMD_TIMELINE_SHOTS) + "\n```\n"
)

# Root ``VIDEO.md`` shape: no inline timeline, a ``videomd-map`` pointing at
# ``video/timeline.md`` and the generator recorded in the frontmatter.
_VIDEOMD_ROOT_DOC = (
    "---\nvideomd: 1\nname: source\nsource:\n  file: source.mp4\n  duration: 20.0\n"
    "shots: 3\nlang: zh\ngenerator:\n  name: rea-video\n  version: 0.1.0\n---\n\n"
    "# source.mp4\n\n## 地图\n\n"
    "```videomd-map\n"
    "video/timeline.md | 368 | 时间线：一行一个镜头\n"
    "video/content.md | 72 | 内容与结构\n"
    "```\n"
)


class T1ReplicationAndHandoffCLITests(unittest.TestCase):
    def test_motion_handoff_cli_valid_and_invalid(self):
        import motion_handoff as handoff_cli  # noqa: E402

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "proj"
            (project / "assets" / "motion").mkdir(parents=True, exist_ok=True)
            asset = project / "assets" / "motion" / "m1.mp4"
            asset.write_bytes(b"motion-bytes")
            digest = hashlib.sha256(b"motion-bytes").hexdigest()
            payload = {
                "schema": "contentops.motion-handoff/v1",
                "asset_id": "motion-m1",
                "account_role": "explorer",
                "status": "RECEIVED",
                "runtime": {
                    "name": "MotionClone",
                    "version": "2.0.0",
                    "hyperframes_version": "0.8.33",
                },
                "project": {"original_sha256": "a" * 64, "rearranged_sha256": "b" * 64},
                "output": {
                    "path": "project://assets/motion/m1.mp4",
                    "sha256": digest,
                    "duration_s": 6.0,
                    "width": 1080,
                    "height": 1920,
                    "fps": 30.0,
                    "silent": True,
                    "codec": "h264",
                    "pix_fmt": "yuv420p",
                },
                "source_window": {"start_s": 10.0, "end_s": 16.0},
                "rights": {
                    "scope": "OWNED_SELF_MADE",
                    "reviewed_by": "Founder",
                    "reviewed_at": "2026-12-30",
                    "evidence": "receipts/rights.json",
                },
                "generated": True,
                "evidence_capable": False,
                "publish_authorized": False,
            }
            handoff_file = project / "handoff.json"
            handoff_file.write_text(json.dumps(payload), encoding="utf-8")

            rc, out, err = _run_cli(
                handoff_cli,
                [
                    "validate",
                    str(handoff_file),
                    "--project",
                    str(project),
                    "--write-receipt",
                    "receipts/motion-handoff-result.json",
                    "--json",
                ],
            )
            self.assertEqual(rc, 0, msg=err)
            result = json.loads(out)
            self.assertEqual(result["state"], "ACCEPTED_FOR_REVIEW")
            self.assertFalse(result["production_ready"])
            self.assertFalse(result["publish_authorized"])
            self.assertFalse(result["evidence_capable"])
            self.assertTrue((project / "receipts" / "motion-handoff-result.json").is_file())

            # Tamper with file -> fail-closed HASH_MISMATCH
            asset.write_bytes(b"tampered")
            rc_bad, _, err_bad = _run_cli(
                handoff_cli,
                ["validate", str(handoff_file), "--project", str(project), "--json"],
            )
            self.assertEqual(rc_bad, 2)
            bad_doc = json.loads(err_bad)
            self.assertEqual(bad_doc["code"], "HANDOFF_HASH_MISMATCH")
            self.assertFalse(bad_doc["production_ready"])

    def test_replication_cli_validate_and_derive_plan(self):
        import replication as repl_cli  # noqa: E402
        from contentops.workflow import replication as repl_lib  # noqa: E402

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "proj"
            (project / "reference" / "frames").mkdir(parents=True, exist_ok=True)
            (project / "project.yaml").write_text(
                "id: proj\naccount_slug: x-superplay-1024\n", encoding="utf-8"
            )
            ref_video = project / "reference" / "source.mp4"
            ref_video.write_bytes(b"fake-video-bytes")
            ref_sha = hashlib.sha256(b"fake-video-bytes").hexdigest()

            gray_bytes = bytes((i * 7) % 256 for i in range(repl_lib.FRAME_SIZE * repl_lib.FRAME_SIZE))
            gray_sha = hashlib.sha256(gray_bytes).hexdigest()
            (project / "reference" / "frames" / "001.gray").write_bytes(gray_bytes)
            (project / "reference" / "frames" / "001.png").write_bytes(b"png")
            (project / "reference" / "frames" / "002.gray").write_bytes(gray_bytes)
            (project / "reference" / "frames" / "002.png").write_bytes(b"png")

            obs = {
                "schema": repl_lib.SCHEMA_OBSERVATION,
                "account_slug": "x-superplay-1024",
                "source": {
                    "path": "reference/source.mp4",
                    "sha256": ref_sha,
                    "duration_s": 20.0,
                },
                "observation": {"mode": "FRAME_VIEWED", "observer": "Founder"},
                "rights": {
                    "cleared_by": "Founder",
                    "decided_at": "2026-12-30",
                    "scope": "study_only",
                },
                "shots": [
                    {
                        "start_s": 0.0,
                        "end_s": 3.0,
                        "function": "hook",
                        "evidence": "FRAME_VIEWED",
                        "frame": "reference/frames/001.png",
                        "frame_gray": "reference/frames/001.gray",
                        "frame_sha256": gray_sha,
                        "frame_at_s": 1.5,
                    },
                    {
                        "start_s": 3.0,
                        "end_s": 20.0,
                        "function": "measured_process",
                        "evidence": "FRAME_VIEWED",
                        "frame": "reference/frames/002.png",
                        "frame_gray": "reference/frames/002.gray",
                        "frame_sha256": gray_sha,
                        "frame_at_s": 11.5,
                    },
                ],
            }
            (project / "reference" / "observation.json").write_text(
                json.dumps(obs, indent=2), encoding="utf-8"
            )

            rc_val, out_val, err_val = _run_cli(repl_cli, ["validate", str(project), "--json"])
            self.assertEqual(rc_val, 0, msg=err_val)
            val_doc = json.loads(out_val)
            self.assertTrue(val_doc["ok"])
            self.assertFalse(val_doc["production_ready"])

            rc_plan, out_plan, err_plan = _run_cli(
                repl_cli, ["derive-plan", str(project), "--write", "--json"]
            )
            self.assertEqual(rc_plan, 0, msg=err_plan)
            plan_doc = json.loads(out_plan)
            self.assertEqual(plan_doc["schema"], repl_lib.SCHEMA_PLAN)
            self.assertFalse(plan_doc["reuse_reference_media"])
            self.assertTrue((project / "script" / "replication-plan.json").is_file())

    def test_replication_cli_derive_plan_write_accepts_relative_project_path(self):
        """Ticket 03b bug 2: relative project paths must not raise in ``written``."""
        import os
        import replication as repl_cli  # noqa: E402
        from contentops.workflow import replication as repl_lib  # noqa: E402

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "proj"
            (project / "reference" / "frames").mkdir(parents=True, exist_ok=True)
            (project / "project.yaml").write_text(
                "id: proj\naccount_slug: x-superplay-1024\n", encoding="utf-8"
            )
            ref_video = project / "reference" / "source.mp4"
            ref_video.write_bytes(b"fake-video-bytes")
            ref_sha = hashlib.sha256(b"fake-video-bytes").hexdigest()
            gray_bytes = bytes((i * 7) % 256 for i in range(repl_lib.FRAME_SIZE * repl_lib.FRAME_SIZE))
            gray_sha = hashlib.sha256(gray_bytes).hexdigest()
            (project / "reference" / "frames" / "001.gray").write_bytes(gray_bytes)
            (project / "reference" / "frames" / "001.png").write_bytes(b"png")
            (project / "reference" / "frames" / "002.gray").write_bytes(gray_bytes)
            (project / "reference" / "frames" / "002.png").write_bytes(b"png")
            obs = {
                "schema": repl_lib.SCHEMA_OBSERVATION,
                "account_slug": "x-superplay-1024",
                "source": {
                    "path": "reference/source.mp4",
                    "sha256": ref_sha,
                    "duration_s": 20.0,
                },
                "observation": {"mode": "FRAME_VIEWED", "observer": "Founder"},
                "rights": {
                    "cleared_by": "Founder",
                    "decided_at": "2026-12-30",
                    "scope": "study_only",
                },
                "shots": [
                    {
                        "start_s": 0.0,
                        "end_s": 3.0,
                        "function": "hook",
                        "evidence": "FRAME_VIEWED",
                        "frame": "reference/frames/001.png",
                        "frame_gray": "reference/frames/001.gray",
                        "frame_sha256": gray_sha,
                        "frame_at_s": 1.5,
                    },
                    {
                        "start_s": 3.0,
                        "end_s": 20.0,
                        "function": "measured_process",
                        "evidence": "FRAME_VIEWED",
                        "frame": "reference/frames/002.png",
                        "frame_gray": "reference/frames/002.gray",
                        "frame_sha256": gray_sha,
                        "frame_at_s": 11.5,
                    },
                ],
            }
            (project / "reference" / "observation.json").write_text(
                json.dumps(obs, indent=2), encoding="utf-8"
            )

            previous = os.getcwd()
            os.chdir(tmp)
            try:
                rc, out, err = _run_cli(
                    repl_cli, ["derive-plan", os.path.join("proj"), "--write", "--json"]
                )
            finally:
                os.chdir(previous)
            self.assertEqual(rc, 0, msg=err)
            plan_doc = json.loads(out)
            self.assertEqual(plan_doc["written"], "script/replication-plan.json")
            self.assertTrue((project / "script" / "replication-plan.json").is_file())


class T2ReferenceIngestAndVideoMdTests(unittest.TestCase):
    def test_scan_and_import_multiplatform_downloads(self):
        from contentops.workflow import reference_ingest as ingest  # noqa: E402
        import editorial_ops as ops  # noqa: E402

        with tempfile.TemporaryDirectory() as tmp:
            dl = Path(tmp) / "downloads"
            dy_dir = dl / "AuthorA" / "post" / "2026-12-20_Test_7696309053290564907"
            dy_dir.mkdir(parents=True, exist_ok=True)
            (dy_dir / "meta.json").write_text(
                json.dumps(
                    {
                        "aweme_id": "7696309053290564907",
                        "desc": "How I benchmarked an agent loop #ai",
                        "author": "AuthorA",
                        "share_url": "https://www.iesdouyin.com/share/video/7696309053290564907/?did=SECRET_DID&share_sign=TOK",
                        "create_time": 1797724800,
                        "size": 1024,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            (dy_dir / "video.srt").write_text(
                "1\n00:00:00,000 --> 00:00:03,000\n先看对比结果再看原理。\n\n"
                "2\n00:00:03,000 --> 00:00:08,000\n这是本地实测过程。\n",
                encoding="utf-8",
            )

            yt_dir = dl / "yt_creator"
            yt_dir.mkdir(parents=True, exist_ok=True)
            (yt_dir / "clip.info.json").write_text(
                json.dumps(
                    {
                        "id": "abc123XYZ",
                        "title": "Why RAG Fails in Production",
                        "uploader": "TechChannel",
                        "webpage_url": "https://www.youtube.com/watch?v=abc123XYZ",
                        "view_count": 48000,
                        "duration": 185,
                        "timestamp": 1797811200,
                        "extractor_key": "Youtube",
                    }
                ),
                encoding="utf-8",
            )

            wx_dir = dl / "wx_capture"
            wx_dir.mkdir(parents=True, exist_ok=True)
            (wx_dir / "wx_meta.json").write_text(
                json.dumps(
                    {
                        "platform": "shipinhao",
                        "id": "wx998877",
                        "title": "WeChat Channels local clip without public url",
                        "author": "WxCreator",
                        "like_count": 1200,
                        "duration": 62,
                        "publish_time": "2026-12-22T10:00:00+08:00",
                    }
                ),
                encoding="utf-8",
            )

            scan = ingest.scan_downloads(dl)
            self.assertEqual(scan["schema"], ingest.SCHEMA_INGEST)
            self.assertEqual(len(scan["items"]), 3)
            # Zero absolute host paths in scan output
            dumped = json.dumps(scan, ensure_ascii=False)
            self.assertNotIn(str(dl.resolve()), dumped)

            by_plat = {item["platform"]: item for item in scan["items"]}
            self.assertIn("douyin", by_plat)
            self.assertIn("youtube", by_plat)
            self.assertIn("shipinhao", by_plat)
            self.assertEqual(
                by_plat["douyin"]["source_url"],
                "https://www.douyin.com/video/7696309053290564907",
            )
            self.assertEqual(by_plat["shipinhao"]["url_status"], "MISSING_PUBLIC_URL")
            self.assertIsNotNone(by_plat["douyin"]["transcript_rel_path"])

            # Import into editorial-ops peers.csv + peer-context.csv (deduped)
            data_dir = Path(tmp) / "editorial"
            res1 = ingest.import_to_editorial_peers(
                scan["items"],
                data_dir,
                topic="agent-eval",
                observed_at="2026-12-23T10:00:00+08:00",
            )
            self.assertEqual(res1["imported"], 2)
            self.assertEqual(res1["skipped_missing_url"], 1)
            self.assertEqual(res1["skipped_duplicate"], 0)
            self.assertFalse(res1["publish_authorized"])

            # Re-importing same items must deduplicate cleanly
            res2 = ingest.import_to_editorial_peers(
                scan["items"],
                data_dir,
                topic="agent-eval",
                observed_at="2026-12-23T10:00:00+08:00",
            )
            self.assertEqual(res2["imported"], 0)
            self.assertEqual(res2["skipped_duplicate"], 2)

            rows = ops.load(data_dir, "peers.csv")
            self.assertEqual(len(rows), 2)

    def test_video_md_parse_fallback_and_observation_draft(self):
        from contentops.workflow import reference_ingest as ingest  # noqa: E402
        from contentops.workflow import replication as repl_lib  # noqa: E402
        import editorial_peer_patterns as peer_patterns  # noqa: E402

        sample_md = """# VIDEO.md Breakdown

| Shot | Time | Type | Visual | Transcript | Function | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 00:00-00:03 | live | Split screen result contrast | Why your RAG fails in 3 seconds | hook | Strong contrast opening |
| 2 | 00:03-00:11 | screen_recording | Terminal trace of failed query | Look at the real logs here | measured_process | Must record real terminal |
| 3 | 00:11-00:18 | code | Animated vector diagram | How chunking breaks retrieval | architecture_chain | Rebuild in Remotion/MotionClone |
| 4 | 00:18-00:24 | ai | Stylized warning card | When not to use this pattern | cost_and_limits | Keep as visual support |
"""
        parsed = ingest.parse_video_md(sample_md)
        self.assertEqual(parsed["schema"], ingest.SCHEMA_VIDEO_MD)
        self.assertEqual(len(parsed["shots"]), 4)
        self.assertEqual(parsed["shots"][0]["function"], "hook")
        self.assertEqual(parsed["shots"][1]["production_class"], "must_self_record")
        self.assertTrue(parsed["shots"][1]["evidence_capable_slot"])
        self.assertEqual(parsed["shots"][2]["production_class"], "visual_support_code")
        self.assertFalse(parsed["shots"][2]["evidence_capable_slot"])
        self.assertEqual(parsed["shots"][3]["production_class"], "visual_support_generated")

        # Offline fallback VIDEO.md round-trip from scene_detect + SRT
        fallback_md = ingest.build_fallback_video_md(
            source_id="ref-demo",
            duration_s=15.0,
            scenes=[
                {"start_s": 0.0, "end_s": 3.0},
                {"start_s": 3.0, "end_s": 10.0},
                {"start_s": 10.0, "end_s": 15.0},
            ],
            srt_text=(
                "1\n00:00:00,000 --> 00:00:03,000\n先看结论对比。\n\n"
                "2\n00:00:03,000 --> 00:00:10,000\n实测跑一遍终端代码。\n\n"
                "3\n00:00:10,000 --> 00:00:15,000\n总结边界与适用人群。\n"
            ),
        )
        reparsed = ingest.parse_video_md(fallback_md)
        self.assertEqual(len(reparsed["shots"]), 3)
        self.assertEqual(reparsed["source_engine"], "offline_fallback")
        self.assertTrue(reparsed["needs_human_review"])

        # Map parsed VIDEO.md -> valid replication observation draft + peer pattern candidate
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "proj"
            (project / "reference").mkdir(parents=True, exist_ok=True)
            (project / "project.yaml").write_text(
                "id: proj\naccount_slug: x-superplay-1024\n", encoding="utf-8"
            )
            ref_file = project / "reference" / "ref.mp4"
            ref_file.write_bytes(b"demo-ref-bytes")
            ref_sha = hashlib.sha256(b"demo-ref-bytes").hexdigest()

            draft, candidate = ingest.build_observation_draft(
                parsed,
                account_slug="x-superplay-1024",
                reference_rel_path="reference/ref.mp4",
                reference_sha256=ref_sha,
                duration_s=24.0,
                observer="Founder",
                case_id="douyin-7696309053290564907",
            )
            (project / "reference" / "observation.json").write_text(
                json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            # Must validate structurally without frames yet
            errors = repl_lib.validate_observation(project, require_frames=False)
            self.assertEqual(errors, [])
            # Rights cleared_by must stay empty until a human explicitly clears it
            self.assertEqual(draft["rights"]["cleared_by"], "")
            self.assertFalse(draft["publish_authorized"])
            # Candidate dimensions must strictly fit peer_patterns.DIMENSIONS
            for dim, allowed in peer_patterns.DIMENSIONS.items():
                self.assertIn(candidate[dim], allowed)
            self.assertEqual(candidate["status"], "CANDIDATE_NEEDS_HUMAN_REVIEW")

    def test_fallback_video_md_accepts_scene_candidates_seconds_keys(self):
        """Ticket 03b bug 1: scene_detect.py emits start_seconds/end_seconds."""
        from contentops.workflow import reference_ingest as ingest  # noqa: E402

        md = ingest.build_fallback_video_md(
            source_id="spike-check",
            duration_s=20.0,
            scenes=[
                {"scene_id": "SCENE-001", "start_seconds": 0.0, "end_seconds": 5.733},
                {"scene_id": "SCENE-002", "start_seconds": 5.733, "end_seconds": 12.367},
                {"scene_id": "SCENE-003", "start_seconds": 12.367, "end_seconds": 20.0},
            ],
        )
        # Real cut points, not the uniform 6s fallback beats.
        self.assertIn("| 1 | 00:00-00:05.73 |", md)
        self.assertIn("| 2 | 00:05.73-00:12.37 |", md)
        self.assertIn("| 3 | 00:12.37-00:20 |", md)
        reparsed = ingest.parse_video_md(md)
        self.assertEqual(reparsed["shot_count"], 3)
        self.assertEqual(
            [(s["start_s"], s["end_s"]) for s in reparsed["shots"]],
            [(0.0, 5.73), (5.73, 12.37), (12.37, 20.0)],
        )
        # The legacy start_s/end_s keys keep working.
        legacy = ingest.build_fallback_video_md(
            source_id="spike-check",
            duration_s=20.0,
            scenes=[{"start_s": 0.0, "end_s": 5.733}, {"start_s": 5.733, "end_s": 20.0}],
        )
        self.assertEqual(ingest.parse_video_md(legacy)["shot_count"], 2)

    def test_parse_video_md_reads_videomd_v1_timeline_block(self):
        """Ticket 03b bug 3: real rea-video VideoMD v1 timeline block."""
        from contentops.workflow import reference_ingest as ingest  # noqa: E402

        parsed = ingest.parse_video_md(_VIDEOMD_TIMELINE_DOC)
        self.assertEqual(parsed["shot_count"], 3)
        self.assertTrue(parsed["has_measured_timings"])
        self.assertEqual(parsed["duration_s"], 20.0)
        self.assertEqual(parsed["source_engine"], "rea-video")
        self.assertEqual(
            [(s["start_s"], s["end_s"]) for s in parsed["shots"]],
            [(0.0, 5.5), (5.5, 12.5), (12.5, 20.0)],
        )
        self.assertEqual(
            [s["production_class"] for s in parsed["shots"]],
            ["visual_support_code", "visual_support_code", "must_self_record"],
        )
        self.assertEqual(
            [s["evidence_capable_slot"] for s in parsed["shots"]],
            [False, False, True],
        )
        # Shot #1 says "次选 实拍 24%" — the secondary candidate must not flip
        # a primary 3D render into a live-action shot.
        self.assertIn("3D", parsed["shots"][0]["raw_type"])

        # Chinese and English labels map to the documented production classes,
        # always classified by the primary label before "·" / "次选".
        for label, expected in (
            ("实拍 40%", "must_self_record"),
            ("录屏 60%", "must_self_record"),
            ("live 80%", "must_self_record"),
            ("screen recording 80%", "must_self_record"),
            ("代码/模板渲染 53%", "visual_support_code"),
            ("3D 渲染 38% · 次选 实拍 24%", "visual_support_code"),
            ("motion graphics 70%", "visual_support_code"),
            ("AI 生成视频 37%", "visual_support_generated"),
            ("avatar 90% · 次选 实拍 5%", "visual_support_generated"),
        ):
            doc = "```videomd-timeline\n#01 0.0-5.0 | made~ " + label + "\n```\n"
            shot = ingest.parse_video_md(doc)["shots"][0]
            self.assertEqual(shot["production_class"], expected, msg=label)
            self.assertEqual(
                shot["evidence_capable_slot"], expected == "must_self_record", msg=label
            )

    def test_parse_root_videomd_loads_mapped_timeline_from_base_dir(self):
        """Ticket 03b bug 3: root VIDEO.md + videomd-map -> video/timeline.md."""
        from contentops.workflow import reference_ingest as ingest  # noqa: E402
        import reference_ingest as ingest_cli  # noqa: E402

        with tempfile.TemporaryDirectory() as tmp:
            source_dir = Path(tmp) / "source"
            (source_dir / "video").mkdir(parents=True, exist_ok=True)
            (source_dir / "VIDEO.md").write_text(_VIDEOMD_ROOT_DOC, encoding="utf-8")
            (source_dir / "video" / "timeline.md").write_text(
                _VIDEOMD_TIMELINE_DOC, encoding="utf-8"
            )

            parsed = ingest.parse_video_md(_VIDEOMD_ROOT_DOC, base_dir=source_dir)
            self.assertEqual(parsed["shot_count"], 3)
            # Root frontmatter identity survives the hop into video/timeline.md.
            self.assertEqual(parsed["source_engine"], "rea-video")
            self.assertEqual(parsed["source_id"], "source")
            self.assertEqual(parsed["shots"][2]["production_class"], "must_self_record")

            # Without base_dir the map cannot be followed: fail closed, silent
            # empty results are not acceptable.
            with self.assertRaises(ValueError):
                ingest.parse_video_md(_VIDEOMD_ROOT_DOC)

            # The CLI passes base_dir=args.video_md.parent.
            rc, out, err = _run_cli(
                ingest_cli, ["parse-video-md", str(source_dir / "VIDEO.md"), "--json"]
            )
            self.assertEqual(rc, 0, msg=err)
            self.assertEqual(json.loads(out)["shot_count"], 3)

            project = Path(tmp) / "proj"
            (project / "reference").mkdir(parents=True, exist_ok=True)
            (project / "reference" / "ref.mp4").write_bytes(b"spike-ref-bytes")
            rc, out, err = _run_cli(
                ingest_cli,
                [
                    "to-observation",
                    str(source_dir / "VIDEO.md"),
                    "--project",
                    str(project),
                    "--reference",
                    "reference/ref.mp4",
                    "--account",
                    "x-superplay-1024",
                    "--duration-s",
                    "20.0",
                    "--observer",
                    "Founder",
                    "--json",
                ],
            )
            self.assertEqual(rc, 0, msg=err)
            observation = json.loads(out)["observation"]
            self.assertEqual(len(observation["shots"]), 3)
            self.assertEqual(observation["observation"]["source_engine"], "rea-video")

    def test_parse_root_videomd_refuses_symlinked_timeline(self):
        """The mapped timeline must stay inside base_dir and never be a symlink."""
        from contentops.workflow import reference_ingest as ingest  # noqa: E402

        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp) / "outside-timeline.md"
            outside.write_text(_VIDEOMD_TIMELINE_DOC, encoding="utf-8")
            source_dir = Path(tmp) / "source"
            (source_dir / "video").mkdir(parents=True, exist_ok=True)
            (source_dir / "VIDEO.md").write_text(_VIDEOMD_ROOT_DOC, encoding="utf-8")
            link = source_dir / "video" / "timeline.md"
            try:
                link.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks are not available on this host")
            with self.assertRaises(ValueError):
                ingest.parse_video_md(_VIDEOMD_ROOT_DOC, base_dir=source_dir)

            # A missing timeline fails closed instead of returning zero shots.
            link.unlink()
            with self.assertRaises(ValueError):
                ingest.parse_video_md(_VIDEOMD_ROOT_DOC, base_dir=source_dir)


class T3ClosedLoopPatternAttributionTests(unittest.TestCase):
    def test_experiment_source_pattern_attribution_and_loop_summary(self):
        import csv
        from datetime import date
        import editorial_experiments as experiments  # noqa: E402
        import editorial_feedback as feedback  # noqa: E402
        import editorial_ops as ops  # noqa: E402
        import editorial_peer_patterns as peer_patterns  # noqa: E402
        import editorial_peers as peers  # noqa: E402
        import platform_learning_loop as learning  # noqa: E402
        import replication_loop as loop_cli  # noqa: E402

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "ops"
            metrics_dir = Path(tmp) / "metrics"
            feedback.init_links(data_dir)
            peer_patterns.init(data_dir)
            learning.initialize(metrics_dir)

            # Seed 7 organic peer posts from the same creator cohort so case-7 is a 3x outlier
            with (data_dir / "peers.csv").open("a", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=ops.FIELDS["peers.csv"])
                for idx in range(1, 8):
                    w.writerow(
                        {
                            "case_id": f"peer-case-{idx}",
                            "topic": "agent",
                            "platform": "douyin",
                            "source_url": f"https://www.douyin.com/video/700000000000000000{idx}",
                            "observed_at": "2026-12-21T10:00:00+08:00",
                            "hook": f"Hook {idx}",
                            "format": "video",
                            "lesson": "Observed structure",
                            "metric_name": "likes",
                            "metric_value": "3000" if idx >= 6 else "1000",
                        }
                    )
            with (data_dir / "peer-context.csv").open("a", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=peers.FIELDS)
                for idx in range(1, 8):
                    w.writerow(
                        {
                            "case_id": f"peer-case-{idx}",
                            "peer_alias": "top-creator",
                            "published_at": "2026-12-20T10:00:00+08:00",
                            "definition": "native_v1",
                            "window": "T+24H",
                            "organic_paid": "organic",
                        }
                    )
            with (data_dir / "peer-patterns.csv").open("a", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=peer_patterns.FIELDS)
                w.writerow(
                    {
                        "case_id": "peer-case-6",
                        "hook_type": "contrast",
                        "title_promise": "comparison",
                        "cover_type": "result",
                        "narrative": "comparison",
                        "evidence_location": "shots [1,2]",
                        "original_application": "Test split-screen contrast hook on own benchmark",
                        "reviewer": "Founder",
                    }
                )
                w.writerow(
                    {
                        "case_id": "peer-case-7",
                        "hook_type": "demonstration",
                        "title_promise": "explanation",
                        "cover_type": "diagram",
                        "narrative": "problem_solution",
                        "evidence_location": "shots [2,3]",
                        "original_application": "Test live terminal error demo opening",
                        "reviewer": "Founder",
                    }
                )

            # Preregister internal experiment linked to peer-case-6 (contrast hook)
            plan = experiments.create(
                data_dir,
                experiment="exp-contrast-hook",
                account="x-superplay-future-intelligence",
                platform="bilibili",
                topic="agent",
                variable="hook",
                a="Standard question opening",
                b="Result-first contrast opening (adapted from peer-case-6)",
                hypothesis="Contrast opening improves saves per 1000 views",
                start="2026-12-31",
                end="2027-01-14",
                reviewer="Founder",
                confirmed=True,
                today=date(2026, 12, 30),
                source_case_id="peer-case-6",
                source_dimension="hook_type",
                source_pattern="contrast",
            )
            self.assertEqual(plan["source_pattern"]["case_id"], "peer-case-6")
            self.assertEqual(plan["source_pattern"]["dimension"], "hook_type")
            self.assertEqual(plan["source_pattern"]["pattern"], "contrast")

            # Seed 5 Arm A + 5 Arm B real publications in metrics_dir and review
            for i in range(1, 11):
                arm = "a" if i <= 5 else "b"
                cid = f"vid-{i}"
                url = f"https://www.bilibili.com/video/BV1test{i:04d}"
                with (metrics_dir / "content-index.csv").open("a", encoding="utf-8", newline="") as f:
                    csv.DictWriter(f, fieldnames=learning.INDEX_COLUMNS).writerow(
                        {
                            "content_id": cid,
                            "post_url": url,
                            "platform": "bilibili",
                            "account_alias": "x-superplay-future-intelligence",
                            "content_format": "video",
                            "discovery_source": "search",
                            "topic_cluster": "agent",
                            "experiment_id": "exp-contrast-hook",
                            "published_at": "2027-01-02T10:00:00+08:00",
                            "publish_status": "reported_published",
                        }
                    )
                with (metrics_dir / "metric-snapshots.csv").open("a", encoding="utf-8", newline="") as f:
                    csv.DictWriter(f, fieldnames=learning.SNAPSHOT_COLUMNS).writerow(
                        {
                            "content_id": cid,
                            "experiment_id": "exp-contrast-hook",
                            "post_url": url,
                            "platform": "bilibili",
                            "account_alias": "x-superplay-future-intelligence",
                            "content_format": "video",
                            "published_at": "2027-01-02T10:00:00+08:00",
                            "observed_at": "2027-01-03T10:00:00+08:00",
                            "window": "T+24H",
                            "metric_definition_version": "native_v1",
                            "organic_paid": "organic",
                            "data_access": "available",
                            "metric_source": "native_manual",
                            "views_or_reads": "1000",
                            "saves": "20" if arm == "a" else "45",
                        }
                    )
                with (data_dir / "experiment-links.csv").open("a", encoding="utf-8", newline="") as f:
                    csv.DictWriter(f, fieldnames=feedback.LINKS).writerow(
                        {
                            "content_id": cid,
                            "post_url": url,
                            "experiment_id": "exp-contrast-hook",
                            "variable": "hook",
                            "variant": arm,
                        }
                    )

            rev = experiments.review(
                data_dir,
                metrics_dir,
                experiment="exp-contrast-hook",
                reviewer="Founder",
                confirmed=True,
            )
            self.assertEqual(rev["source_pattern"]["case_id"], "peer-case-6")
            self.assertEqual(rev["observed_priority"], "b")
            self.assertFalse(rev["dna_changed"])

            # Run closed-loop summary CLI
            rc, out, err = _run_cli(loop_cli, ["summary", "--data-dir", str(data_dir), "--json"])
            self.assertEqual(rc, 0, msg=err)
            summary = json.loads(out)
            self.assertEqual(summary["schema"], "contentops.replication-loop-summary/v1")
            self.assertEqual(summary["external_outliers_count"], 2)
            self.assertEqual(summary["linked_experiments_count"], 1)
            self.assertEqual(summary["reviewed_experiments_count"], 1)
            self.assertEqual(summary["linked_trials"][0]["observed_priority"], "b")
            # peer-case-7 was an outlier with annotated pattern NOT yet tested in any experiment
            untested_ids = [u["case_id"] for u in summary["untested_outlier_patterns"]]
            self.assertEqual(untested_ids, ["peer-case-7"])
            self.assertFalse(summary["dna_changed"])
            self.assertFalse(summary["publish_authorized"])


class T4RealFfmpegIntegrationTests(unittest.TestCase):
    """Real media, real pixels: the replication gate measured on actual files.

    Every fixture here is synthesized locally with FFmpeg inside a
    ``tempfile.TemporaryDirectory()``. Nothing is downloaded, nothing is
    recorded, and no third-party media enters the repository.

    Two design choices make the pixel comparison deterministic instead of
    hopeful:

    * The reference film is one static picture encoded **losslessly**
      (``-crf 0``), so every decoded frame is byte-identical. The stored proof
      frame therefore matches a reused frame no matter which timestamp the
      comparison samples.
    * The shipped cut is a different, continuously moving source, so its
      frames cannot coincide with the reference's.

    The cut is ~45 s because the account DNA's ``target_duration_s`` window is
    ``[45, 60]``: ``derive_plan`` clamps any budget into that window, so a
    shorter film could never satisfy the plan it is graded against. The
    resolution is deliberately tiny (160x90) to keep the fixture small.
    """

    # --- fixtures -------------------------------------------------------

    def _reference_film(self, work: Path) -> Path:
        """A static, lossless 8 s reference film with real, non-uniform pixels."""
        still = work / "reference-still.png"
        _ffmpeg([
            "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=1:duration=1",
            "-frames:v", "1", str(still),
        ])
        film = work / "reference-source.mp4"
        _ffmpeg([
            "-loop", "1", "-i", str(still), "-t", "8", "-r", "30",
            "-c:v", "libx264", "-crf", "0", "-pix_fmt", "yuv420p",
            "-preset", "ultrafast", str(film),
        ])
        return film

    def _moving_film(self, work: Path, name: str, seconds: int) -> Path:
        """A continuously moving cut: a different source from the reference."""
        film = work / name
        _ffmpeg([
            "-f", "lavfi", "-i", "mandelbrot=size=160x90:rate=30", "-t", str(seconds),
            "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
            "-preset", "ultrafast", str(film),
        ])
        return film

    def _cut_reusing_the_reference(self, work: Path, moving: Path, reference: Path) -> Path:
        """A cut whose tail *is* the reference film, pixel for pixel.

        The reference segment is re-encoded losslessly, so its decoded frames
        are byte-identical to the reference's: this is verbatim reuse, the
        thing the anti-reuse check exists to catch. The moving head is cut to
        37 s so the finished film is the same 45 s as the original cut and the
        reuse is the only thing that can fail.
        """
        film = work / "cut-reusing-reference.mp4"
        _ffmpeg([
            "-t", "37", "-i", str(moving), "-i", str(reference),
            "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]",
            "-c:v", "libx264", "-crf", "0", "-pix_fmt", "yuv420p",
            "-preset", "ultrafast", str(film),
        ])
        return film

    def _project(self, work: Path, reference: Path) -> Path:
        """A project whose observation points at a real, present reference film."""
        project = work / "proj"
        (project / "reference").mkdir(parents=True, exist_ok=True)
        (project / "script").mkdir(parents=True, exist_ok=True)
        (project / "final").mkdir(parents=True, exist_ok=True)
        (project / "project.yaml").write_text(
            "id: proj\naccount_slug: x-superplay-1024\n", encoding="utf-8"
        )
        shutil.copy(reference, project / "reference" / "source.mp4")
        digest = hashlib.sha256((project / "reference" / "source.mp4").read_bytes()).hexdigest()

        from contentops.workflow import replication as repl_lib  # noqa: E402

        bounds = [
            (0.0, 1.2), (1.2, 2.4), (2.4, 3.6), (3.6, 4.8),
            (4.8, 6.0), (6.0, 7.0), (7.0, 8.0),
        ]
        functions = [
            "hook", "task_statement", "measured_process", "failure_or_boundary",
            "cost_and_limits", "who_its_for", "next_validation",
        ]
        shots = [
            {
                "index": index,
                "start_s": start,
                "end_s": end,
                "function": function,
                "evidence": "FRAME_VIEWED",
            }
            for index, ((start, end), function) in enumerate(zip(bounds, functions), 1)
        ]
        observation = {
            "schema": repl_lib.SCHEMA_OBSERVATION,
            "account_slug": "x-superplay-1024",
            "source": {
                "path": "reference/source.mp4",
                "sha256": digest,
                "duration_s": 8.0,
            },
            "observation": {"mode": "FRAME_VIEWED", "observer": "Founder"},
            "rights": {
                "cleared_by": "Founder",
                "decided_at": "2026-12-30",
                "scope": "study_only",
            },
            "shots": shots,
        }
        (project / "reference" / "observation.json").write_text(
            json.dumps(observation, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return project

    def _storyboard(self, project: Path) -> None:
        """A storyboard whose composition matches the account DNA (70/25/5)."""
        storyboard = {
            "shots": [
                {"index": 1, "function": "hook", "dna_role": "comparison_card",
                 "source_type": "generated", "duration": 2.25,
                 "image": "assets/cards/hook.png"},
                {"index": 2, "function": "task_statement", "dna_role": "vector_animation",
                 "source_type": "generated", "duration": 2.0,
                 "image": "assets/anim/task.svg"},
                {"index": 3, "function": "measured_process",
                 "dna_role": "screen_recording_evidence", "source_type": "screen_recording",
                 "duration": 11.0, "image": "assets/cap/measure.png"},
                {"index": 4, "function": "failure_or_boundary",
                 "dna_role": "screen_recording_evidence", "source_type": "screen_recording",
                 "duration": 10.5, "image": "assets/cap/fail.png"},
                {"index": 5, "function": "cost_and_limits",
                 "dna_role": "screen_recording_evidence", "source_type": "screen_recording",
                 "duration": 10.5, "image": "assets/cap/cost.png"},
                {"index": 6, "function": "who_its_for", "dna_role": "vector_animation",
                 "source_type": "generated", "duration": 4.0,
                 "image": "assets/anim/who.svg"},
                {"index": 7, "function": "next_validation", "dna_role": "vector_animation",
                 "source_type": "generated", "duration": 4.75,
                 "image": "assets/anim/next.svg"},
            ]
        }
        (project / "script" / "storyboard.json").write_text(
            json.dumps(storyboard, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    # --- tests ----------------------------------------------------------

    def test_replication_cli_passes_an_original_cut_and_fails_a_reused_reference_frame(self):
        """extract-frames -> probe -> derive-plan --write -> check, on real media."""
        import replication as repl_cli  # noqa: E402

        if not _ffmpeg_available():
            self.skipTest("ffmpeg and ffprobe are required for the real-pixel check")

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            reference = self._reference_film(work)
            moving = self._moving_film(work, "original-cut.mp4", 45)
            project = self._project(work, reference)
            self._storyboard(project)

            # 1. extract the proof frames out of the real reference film
            rc, out, err = _run_cli(repl_cli, ["extract-frames", str(project), "--json"])
            self.assertEqual(rc, 0, msg=err)
            extract_doc = json.loads(out)
            self.assertTrue(extract_doc["ok"], msg=out)
            self.assertFalse(extract_doc["production_ready"])
            self.assertFalse(extract_doc["publish_authorized"])
            frames = sorted((project / "reference" / "frames").glob("*.gray"))
            self.assertEqual(len(frames), 7)
            self.assertTrue(all(f.stat().st_size == 32 * 32 for f in frames))

            # 2. the reference really is a film, and its frames really come from it
            rc, out, err = _run_cli(repl_cli, ["probe", str(project), "--json"])
            self.assertEqual(rc, 0, msg=err)
            probe_doc = json.loads(out)
            self.assertTrue(probe_doc["ok"], msg=out)
            self.assertEqual(probe_doc["errors"], [])

            # 3. derive the pacing budget and write it
            rc, out, err = _run_cli(
                repl_cli, ["derive-plan", str(project), "--write", "--json"]
            )
            self.assertEqual(rc, 0, msg=err)
            plan_doc = json.loads(out)
            self.assertEqual(plan_doc["schema"], "contentops.replication-plan/v1")
            self.assertFalse(plan_doc["reuse_reference_media"])
            self.assertTrue((project / "script" / "replication-plan.json").is_file())

            # 4a. an original cut passes the whole gate
            shutil.copy(moving, project / "final" / "easel.mp4")
            rc, out, err = _run_cli(repl_cli, ["check", str(project), "--json"])
            check_doc = json.loads(out or err)
            self.assertEqual(check_doc["overall"], "PASS", msg=json.dumps(check_doc))
            self.assertEqual(rc, 0, msg=json.dumps(check_doc))
            failed = [row["id"] for row in check_doc["checks"] if not row["ok"]]
            self.assertEqual(failed, [], msg=json.dumps(check_doc["checks"]))
            reuse_row = next(
                row for row in check_doc["checks"]
                if row["id"] == "reference_frames_not_in_cut"
            )
            self.assertTrue(reuse_row["ok"])
            self.assertIn("no frame of the reference reappears", reuse_row["detail"])

            # 4b. the same cut with the reference's pixels spliced in is refused
            reused = self._cut_reusing_the_reference(work, moving, reference)
            shutil.copy(reused, project / "final" / "easel.mp4")
            rc, out, err = _run_cli(repl_cli, ["check", str(project), "--json"])
            check_doc = json.loads(out or err)
            self.assertEqual(check_doc["overall"], "FAIL")
            self.assertEqual(rc, 2, msg=json.dumps(check_doc))
            failed = [row["id"] for row in check_doc["checks"] if not row["ok"]]
            self.assertEqual(
                failed, ["reference_frames_not_in_cut"], msg=json.dumps(check_doc["checks"])
            )
            reuse_row = next(
                row for row in check_doc["checks"]
                if row["id"] == "reference_frames_not_in_cut"
            )
            self.assertEqual(reuse_row["severity"], "FAIL")
            self.assertIn("reappears in the cut", reuse_row["detail"])

    def test_motion_handoff_cli_probe_media_accepts_silent_and_refuses_audio(self):
        """``validate --probe-media`` must read the real streams, not the record."""
        import motion_handoff as handoff_cli  # noqa: E402

        if not _ffmpeg_available():
            self.skipTest("ffmpeg and ffprobe are required for the media probe")

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "proj"
            (project / "assets" / "motion").mkdir(parents=True, exist_ok=True)

            silent = project / "assets" / "motion" / "m1.mp4"
            _ffmpeg([
                "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30", "-t", "6",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
                "-an", str(silent),
            ])
            with_audio = project / "assets" / "motion" / "m2.mp4"
            _ffmpeg([
                "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-t", "6",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
                "-c:a", "aac", "-shortest", str(with_audio),
            ])

            def _record(asset_id: str, rel: str, media: Path) -> dict:
                return {
                    "schema": "contentops.motion-handoff/v1",
                    "asset_id": asset_id,
                    "account_role": "explorer",
                    "status": "RECEIVED",
                    "runtime": {
                        "name": "MotionClone",
                        "version": "2.0.0",
                        "hyperframes_version": "0.8.33",
                    },
                    "project": {"original_sha256": "a" * 64, "rearranged_sha256": "b" * 64},
                    "output": {
                        "path": f"project://{rel}",
                        "sha256": hashlib.sha256(media.read_bytes()).hexdigest(),
                        "duration_s": 6.0,
                        "width": 1080,
                        "height": 1920,
                        "fps": 30.0,
                        "silent": True,
                        "codec": "h264",
                        "pix_fmt": "yuv420p",
                    },
                    "source_window": {"start_s": 10.0, "end_s": 16.0},
                    "rights": {
                        "scope": "OWNED_SELF_MADE",
                        "reviewed_by": "Founder",
                        "reviewed_at": "2026-12-30",
                        "evidence": "receipts/rights.json",
                    },
                    "generated": True,
                    "evidence_capable": False,
                    "publish_authorized": False,
                }

            # 1. a real silent 1080x1920 30fps H.264 film is accepted for review
            record = project / "handoff-silent.json"
            record.write_text(
                json.dumps(_record("motion-m1", "assets/motion/m1.mp4", silent)),
                encoding="utf-8",
            )
            rc, out, err = _run_cli(handoff_cli, [
                "validate", str(record), "--project", str(project),
                "--probe-media", "--json",
            ])
            self.assertEqual(rc, 0, msg=err)
            result = json.loads(out)
            self.assertEqual(result["state"], "ACCEPTED_FOR_REVIEW")
            self.assertFalse(result["production_ready"])
            self.assertFalse(result["publish_authorized"])
            self.assertFalse(result["evidence_capable"])

            # 2. the same record shape over a film that carries audio is refused
            audio_record = project / "handoff-audio.json"
            audio_record.write_text(
                json.dumps(_record("motion-m2", "assets/motion/m2.mp4", with_audio)),
                encoding="utf-8",
            )
            rc, out, err = _run_cli(handoff_cli, [
                "validate", str(audio_record), "--project", str(project),
                "--probe-media", "--json",
            ])
            self.assertEqual(rc, 2)
            blocked = json.loads(err)
            self.assertEqual(blocked["code"], "HANDOFF_AUDIO_PRESENT")
            self.assertFalse(blocked["production_ready"])
            self.assertFalse(blocked["publish_authorized"])

    def test_reference_ingest_breakdown_cli_reads_a_local_srt_and_refuses_a_missing_one(self):
        """The L1 breakdown is offline, local, and fail-closed on a missing SRT."""
        import reference_ingest as ingest_cli  # noqa: E402

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            srt = work / "clip.srt"
            srt.write_text(
                "1\n00:00:00,000 --> 00:00:02,500\n先看结论对比。\n\n"
                "2\n00:00:02,500 --> 00:00:05,000\n再讲实测原理。\n",
                encoding="utf-8",
            )

            rc, out, err = _run_cli(ingest_cli, ["breakdown", "--srt", str(srt), "--json"])
            self.assertEqual(rc, 0, msg=err)
            doc = json.loads(out)
            self.assertEqual(doc["schema"], "contentops.content-breakdown/v1")
            self.assertEqual(doc["extraction_method"], "subtitles")
            self.assertEqual(len(doc["spoken_transcript"]), 2)
            self.assertEqual(doc["spoken_transcript"][0]["text"], "先看结论对比。")
            self.assertFalse(doc["network_called"])
            self.assertFalse(doc["paid_api_called"])
            self.assertFalse(doc["production_ready"])
            self.assertFalse(doc["publish_authorized"])
            # No host absolute path may leak into the emitted JSON.
            self.assertNotIn(str(work.resolve()), out)

            # A scanned download item contributes its local .srt.
            downloads = work / "downloads"
            item = downloads / "douyin" / "post-1"
            item.mkdir(parents=True, exist_ok=True)
            (item / "meta.json").write_text(
                json.dumps({
                    "aweme_id": "7696309053290564907",
                    "desc": "Local capture",
                    "author": "AuthorA",
                    "share_url": "https://www.douyin.com/video/7696309053290564907",
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            (item / "clip.srt").write_text(
                "1\n00:00:00,000 --> 00:00:03,000\n下载目录里的字幕。\n",
                encoding="utf-8",
            )
            rc, out, err = _run_cli(
                ingest_cli, ["breakdown", "--download-dir", str(downloads), "--json"]
            )
            self.assertEqual(rc, 0, msg=err)
            doc = json.loads(out)
            self.assertEqual(doc["extraction_method"], "subtitles")
            self.assertEqual(doc["spoken_transcript"][0]["text"], "下载目录里的字幕。")
            self.assertNotIn(str(downloads.resolve()), out)

            # A missing local SRT fails closed.
            rc, out, err = _run_cli(
                ingest_cli, ["breakdown", "--srt", str(work / "missing.srt"), "--json"]
            )
            self.assertEqual(rc, 2)
            blocked = json.loads(err)
            self.assertEqual(blocked["status"], "BLOCKED")
            self.assertFalse(blocked["production_ready"])

            # A download item without a local .srt fails closed too.
            (item / "clip.srt").unlink()
            rc, out, err = _run_cli(
                ingest_cli, ["breakdown", "--download-dir", str(downloads), "--json"]
            )
            self.assertEqual(rc, 2)
            blocked = json.loads(err)
            self.assertEqual(blocked["status"], "BLOCKED")
            self.assertFalse(blocked["production_ready"])

    def test_review_fixes_word_boundary_classification_and_utf8_bom_video_md(self):
        from contentops.workflow import reference_ingest as ingest  # noqa: E402
        import reference_ingest as ingest_cli  # noqa: E402

        # F-2: "explainer" must not match "ai"; "olive" must not match "live"
        self.assertEqual(ingest._classify_production("explainer diagram 50%"), ("visual_support_code", False))
        self.assertEqual(ingest._classify_production("olive background 10%"), ("needs_classification", False))

        # F-3: UTF-8 BOM VIDEO.md still preserves frontmatter source_engine & source_id
        with tempfile.TemporaryDirectory() as tmp:
            vmd = Path(tmp) / "VIDEO.md"
            content = (
                "\ufeff---\nvideomd: 1\nname: bom-sample\ngenerator:\n  name: rea-video\n---\n\n"
                "```videomd-timeline\n"
                "#01 0.0-3.0 | made~ 实拍 90% | remake 实拍\n"
                "```\n"
            )
            vmd.write_text(content, encoding="utf-8")
            rc, out, err = _run_cli(ingest_cli, ["parse-video-md", str(vmd), "--json"])
            self.assertEqual(rc, 0, msg=err)
            parsed = json.loads(out)
            self.assertEqual(parsed["source_engine"], "rea-video")
            self.assertEqual(parsed["source_id"], "bom-sample")
            self.assertEqual(parsed["shots"][0]["production_class"], "must_self_record")


if __name__ == "__main__":
    unittest.main()
