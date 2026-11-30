#!/usr/bin/env python3
"""P2 regression tests: cloud multimodal reference analyzer (`analyze_reference.py`) and style-preset planning."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for cand in (ROOT / "src", ROOT / "scripts"):
    if str(cand) not in sys.path:
        sys.path.insert(0, str(cand))

import analyze_reference as ar  # noqa: E402
import make_content  # noqa: E402
import production_gates as gates  # noqa: E402
from contentops.media.style_preset import STYLE_PRESET_SCHEMA, build_style_plan, load_style_preset  # noqa: E402
from process_utils import hidden_run  # noqa: E402


def _make_multicut_sample_mp4(path: Path) -> None:
    """Create a 7.5s 3-scene video (two clear scene cuts at 2.5s and 5.0s) via FFmpeg."""
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-nostdin",
        "-f", "lavfi", "-i", "color=c=#E9EDEF:s=360x640:r=30:d=2.5",
        "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=30:duration=2.5",
        "-f", "lavfi", "-i", "color=c=#18181B:s=360x640:r=30:d=2.5",
        "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]",
        "-map", "[v]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30", "-an", str(path),
    ]
    proc = hidden_run(cmd, cwd=str(ROOT), timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr)


class AnalyzeReferenceTests(unittest.TestCase):
    def test_mock_vision_produces_valid_style_preset_with_scene_stats_and_subtitles(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as td:
            root = Path(td)
            vid = root / "ref.mp4"
            _make_multicut_sample_mp4(vid)
            (root / "ref.srt").write_text(
                "1\n00:00:00,100 --> 00:00:02,400\n实测 3 次全挂了，核心就差这个参数。\n\n"
                "2\n00:00:02,500 --> 00:00:05,000\n直接看 HyperFrames 和 Manim 的色差对比。\n",
                encoding="utf-8",
            )
            out_json = root / "presets" / "demo.json"
            rc = ar.main([
                str(vid),
                "--out", str(out_json),
                "--work-dir", str(root / "work"),
                "--mock-vision",
                "--json",
            ])
            self.assertEqual(rc, 0)
            self.assertTrue(out_json.is_file())
            self.assertTrue((root / "work" / "contact_sheet.jpg").is_file())

            preset = load_style_preset(out_json)
            self.assertEqual(preset["schema"], STYLE_PRESET_SCHEMA)
            self.assertGreaterEqual(preset["objective_stats"]["cuts_first_5s"], 1)
            self.assertLessEqual(preset["pacing"]["max_static_sec"], 4.0)
            self.assertAlmostEqual(sum(preset["shot_mix"].values()), 1.0, places=2)
            for key in ("numbers", "contrast", "proper_nouns", "conclusion"):
                self.assertIn(key, preset["sync_triggers"])
            for key in ("background", "text_primary", "accent", "subtitle_safe_zone"):
                self.assertIn(key, preset["visual_tokens"])
            self.assertIn("avg_chars_per_sentence", preset["copy_rhythm"])
            self.assertIn("hook_0_to_3s_structure", preset["copy_rhythm"])

    def test_url_acquisition_uses_process_utils_yt_dlp(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            fake_mp4 = work / "source.mp4"

            def fake_hidden_run(cmd, **kwargs):
                if "yt_dlp" in " ".join(cmd) and "-c" in cmd:
                    return SimpleNamespace(returncode=0, stdout="", stderr="")
                fake_mp4.write_bytes(b"mp4")
                (work / "source.zh.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\n测试\n", encoding="utf-8")
                return SimpleNamespace(returncode=0, stdout="ok", stderr="")

            with mock.patch.object(ar.shutil, "which", return_value="yt-dlp"), \
                 mock.patch.object(ar, "hidden_run", side_effect=fake_hidden_run) as run_mock:
                vpath, subs = ar.acquire_reference_media("https://example.com/watch?v=1", work)
            self.assertEqual(vpath, fake_mp4)
            self.assertEqual(len(subs), 1)
            run_mock.assert_called()

    def test_make_content_style_preset_dry_run_and_style_plan_inheritance(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "projects" / "styled-demo"
            for folder in ("receipts", "sources", "script", "00_brief", "00_preresearch", "final"):
                (proj / folder).mkdir(parents=True, exist_ok=True)
            (proj / "project.yaml").write_text("id: styled-demo\ntitle: Styled Demo\n", encoding="utf-8")
            (proj / "sources" / "assets.json").write_text(
                json.dumps({"assets": [{"id": "shot_a", "sha256": "a" * 64, "type": "REAL_DOCUMENT", "repo_path": "docs/RUNBOOK.md"}]}),
                encoding="utf-8",
            )
            (proj / "sources" / "source-refs.json").write_text(
                json.dumps({"schema": "contentops.m5-source-refs/v1", "refs": []}),
                encoding="utf-8",
            )
            (proj / "script" / "claims.json").write_text(
                json.dumps({"schema": "contentops.claim-ledger/v1", "claims": []}),
                encoding="utf-8",
            )
            (proj / "script" / "script.json").write_text(
                json.dumps({
                    "lines": [
                        {"id": "b1", "narration": "实测 3 次全挂了，核心就差 1 个参数。", "caption": "3次全挂差1参数", "asset_id": "shot_a"},
                        {"id": "b2", "narration": "但是切到 HyperFrames 后，色差直接压到 1.7。", "caption": "色差压到1.7", "asset_id": "shot_a"},
                    ]
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            (proj / "00_brief" / "evidence-pack.json").write_text(
                json.dumps({"items": [{"evidence_id": "E-1", "url": "https://example.org", "sha256": "b" * 64, "excerpt": "ok"}]}),
                encoding="utf-8",
            )
            preset_path = Path(td) / "sample-style.json"
            preset_doc = {
                "schema": STYLE_PRESET_SCHEMA,
                "name": "fast-tech-demo",
                "pacing": {"first_5s_cuts": 2, "first_5s_density": "high", "max_static_sec": 2.8, "sfx_density_per_min": 12.0},
                "shot_mix": {"hook_card": 0.2, "tech_demo_pip": 0.4, "concept_card": 0.2, "formula_derivation": 0.1, "kinetic_callout": 0.1},
                "sync_triggers": {
                    "numbers": {"action": "zoom", "sfx": "tick_mech"},
                    "contrast": {"action": "highlight", "sfx": "whoosh_soft"},
                    "proper_nouns": {"action": "pip_in", "sfx": "pop_crisp"},
                    "conclusion": {"action": "highlight", "sfx": "thud_low"},
                },
                "visual_tokens": {"background": "#F4F2ED", "text_primary": "#18181B", "accent": "#087FA6", "subtitle_safe_zone": {"bottom_px": 360}},
                "copy_rhythm": {"avg_chars_per_sentence": 15.0, "hook_0_to_3s_structure": "counter_intuitive_claim_plus_metric", "max_spoken_clause_chars": 28},
            }
            preset_path.write_text(json.dumps(preset_doc, ensure_ascii=False), encoding="utf-8")

            # Verify build_style_plan assigns DNA-allowed slots and sync triggers
            plan = build_style_plan(
                json.loads((proj / "script" / "script.json").read_text(encoding="utf-8")),
                preset_doc,
                account_dna=json.loads((ROOT / "config" / "accounts" / "x-superplay-1024.json").read_text(encoding="utf-8")),
            )
            self.assertEqual(plan["max_static_sec"], 2.8)
            self.assertEqual(len(plan["beats"]), 2)
            self.assertTrue(any(t["category"] == "numbers" for t in plan["beats"][0]["sync_triggers"]))
            self.assertTrue(any(t["category"] == "contrast" for t in plan["beats"][1]["sync_triggers"]))

            # Verify make_content cmd_run --dry-run --style-preset materializes receipts/style-plan.json
            with mock.patch.object(gates, "_env_has", return_value=True), \
                 mock.patch.object(gates, "_copy_review_state", return_value={"ok": True, "state": "APPROVED", "detail": "ok"}), \
                 mock.patch.object(gates, "_preresearch_state", return_value={"ok": True, "state": "APPROVED", "detail": "ok", "remedy": ""}):
                gates.write_intent(
                    proj,
                    account="explorer",
                    asset_policy="supplement",
                    avatar_intro="no",
                    avatar_outro="no",
                    avatar_quota_budget=None,
                    narration="minimax_native",
                    motion_backend="hyperframes",
                    reviewer="Tester",
                    opinion="test preset",
                    style_preset=str(preset_path),
                    root=ROOT,
                )
                gates.apply_project_config(proj, gates.load_intent(proj))
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = make_content.cmd_run(SimpleNamespace(
                        project=str(proj),
                        mode="STRICT",
                        dry_run=True,
                        style_preset=str(preset_path),
                        brief="",
                        with_cards=False,
                    ))
                self.assertEqual(rc, 0, buf.getvalue())
                out_doc = json.loads(buf.getvalue())
                self.assertEqual(out_doc["state"], "PREFLIGHT_PASS_DRY_RUN")
                self.assertEqual(out_doc["style_plan"]["max_static_sec"], 2.8)
                self.assertTrue((proj / "receipts" / "style-plan.json").is_file())

    def test_extract_only_and_validate_only(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as td:
            root = Path(td)
            vid = root / "ref.mp4"
            _make_multicut_sample_mp4(vid)
            work = root / "extract-work"
            out_json = root / "preset.json"

            with mock.patch.object(ar, "_call_cloud_multimodal", side_effect=AssertionError("must not call HTTP")):
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = ar.main([
                        str(vid),
                        "--work-dir", str(work),
                        "--extract-only",
                        "--json",
                    ])
            self.assertEqual(rc, 0, buf.getvalue())
            ext = json.loads(buf.getvalue())
            self.assertTrue(ext["ok"])
            self.assertTrue(ext["extract_only"])
            self.assertTrue(Path(ext["contact_sheet_abs"]).is_file())
            self.assertTrue(Path(ext["stats_path"]).is_file())
            self.assertGreaterEqual(ext["objective_stats"]["cuts_first_5s"], 1)

            valid_preset = {
                "schema": STYLE_PRESET_SCHEMA,
                "name": "manual-vision-test",
                "pacing": {"first_5s_cuts": 2, "first_5s_density": "high", "max_static_sec": 3.0, "sfx_density_per_min": 10.0, "avg_shot_sec": 2.5, "max_shot_sec": 3.0},
                "shot_mix": {"hook_card": 0.2, "tech_demo_pip": 0.4, "concept_card": 0.2, "formula_derivation": 0.0, "kinetic_callout": 0.2},
                "sync_triggers": {
                    "numbers": {"action": "zoom", "sfx": "tick_mech"},
                    "contrast": {"action": "highlight", "sfx": "whoosh_soft"},
                    "proper_nouns": {"action": "pip_in", "sfx": "pop_crisp"},
                    "conclusion": {"action": "highlight", "sfx": "thud_low"},
                },
                "visual_tokens": {"background": "#F4F2ED", "text_primary": "#18181B", "accent": "#087FA6", "subtitle_safe_zone": {"bottom_px": 360}},
                "copy_rhythm": {"avg_chars_per_sentence": 14.0, "hook_0_to_3s_structure": "counter_intuitive_claim_plus_metric", "max_spoken_clause_chars": 24},
            }
            out_json.write_text(json.dumps(valid_preset, ensure_ascii=False), encoding="utf-8")

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = ar.main(["--validate-only", str(out_json), "--json"])
            self.assertEqual(rc2, 0, buf2.getvalue())
            val = json.loads(buf2.getvalue())
            self.assertTrue(val["ok"])
            self.assertTrue(val["validated"])

            bad_json = root / "bad.json"
            bad_json.write_text(json.dumps({"schema": "wrong/v0"}), encoding="utf-8")
            rc3 = ar.main(["--validate-only", str(bad_json)])
            self.assertEqual(rc3, 1)

    def test_extract_only_respects_max_seconds(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / ".verify-tmp") as td:
            root = Path(td)
            vid = root / "ref.mp4"
            _make_multicut_sample_mp4(vid)
            work = root / "extract-capped"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = ar.main([
                    str(vid),
                    "--work-dir", str(work),
                    "--extract-only",
                    "--max-seconds", "4.0",
                    "--json",
                ])
            self.assertEqual(rc, 0, buf.getvalue())
            ext = json.loads(buf.getvalue())
            self.assertEqual(ext["objective_stats"]["analyzed_duration_s"], 4.0)
            self.assertTrue(all(t <= 4.0 for t in ext["objective_stats"]["cut_timestamps_s"]))
            self.assertTrue(all(f["timestamp_s"] <= 4.0 for f in ext["frames_meta"]))


if __name__ == "__main__":
    unittest.main()
