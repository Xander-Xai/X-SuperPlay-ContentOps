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


if __name__ == "__main__":
    unittest.main()
