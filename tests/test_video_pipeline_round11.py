#!/usr/bin/env python3
"""Round 11 (Issue #550) pipeline correction tests: T1, T2, T3.

Covers the three P0 breaks fixed in Round 11:

* T1 line unlock: ASR detector policy replaces the blanket ONLINE_ASR_BLOCKED,
  ``make_content`` accepts ``existing`` narration, direct entries are marked as
  diagnostic, and the official chain reaches QC_PASSED end to end;
* T2 renderer alignment: storyboard/review record the effective engine,
  preflight probes the selected renderer and the FFmpeg composer, visual QC no
  longer forces Huashu, and the FFmpeg composer writes a verified final;
* T3 shot-spec generator: ``build_auto_plan`` emits engine-neutral shot specs
  for shot-spec engines so no hand-written ``motion.shot_plan`` is required.

Offline except for local ffmpeg/Pillow media processing. No provider, no
network, no publication and no human approval is produced.

Run standalone: python tests/test_video_pipeline_round11.py
"""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import sys
import tempfile
import unittest
import wave
from array import array
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

LOCAL_PROJECTS = ROOT / "projects" / "_local"


def _has_media_tools() -> bool:
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    try:
        import PIL  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    return True


def _write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _wav_tone(path: Path, seconds: float, *, rate: int = 16000,
              frequency: float = 220.0, amplitude: int = 6000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = int(rate * seconds)
    samples = array("h", (int(amplitude * math.sin(2 * math.pi * frequency * i / rate))
                          for i in range(frames)))
    with wave.open(str(path), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(samples.tobytes())


def _small_mp4(path: Path, *, seconds: float = 1.0, size: str = "320x568") -> None:
    from process_utils import hidden_run

    path.parent.mkdir(parents=True, exist_ok=True)
    proc = hidden_run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         f"testsrc2=size={size}:rate=30:duration={seconds}", "-c:v", "libx264",
         "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)],
        check=False, timeout=300)
    assert proc.returncode == 0, proc.stderr


def _small_png(path: Path, size: tuple[int, int] = (320, 568)) -> None:
    from PIL import Image, ImageDraw

    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", size, (15, 17, 23))
    draw = ImageDraw.Draw(image)
    draw.rectangle((40, 80, size[0] - 40, size[1] - 120), outline=(56, 189, 248), width=6)
    image.save(path, format="PNG")


def _local_tmpdir(prefix: str) -> Path:
    LOCAL_PROJECTS.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=prefix, dir=LOCAL_PROJECTS))


class AsrDetectorPolicyTests(unittest.TestCase):
    def test_detector_policy_reads_intent_then_project_and_rejects_unknown(self):
        from contentops.media import asr_detector

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            self.assertEqual(asr_detector.detector_policy(project), "auto")
            _write(project / "project.yaml", "id: p\nasr:\n  detector: not-run\n")
            self.assertEqual(asr_detector.detector_policy(project), "not-run")
            # The signed intent wins over project.yaml.
            self.assertEqual(
                asr_detector.detector_policy(project, {"asr_detector": "local"}), "local")
            with self.assertRaises(asr_detector.DetectorPolicyError):
                asr_detector.detector_policy(project, {"asr_detector": "cloud-magic"})

    def test_probe_local_detector_reports_pinned_and_python_fallbacks(self):
        from contentops.media import asr_detector

        root = ROOT
        with mock.patch.object(asr_detector, "_pinned_runtime_available",
                               return_value={"kind": "whisper.cpp-local",
                                             "version": asr_detector_version(),
                                             "detail": "pinned"}):
            probe = asr_detector.probe_local_detector(root)
        self.assertTrue(probe["available"])
        self.assertEqual(probe["kind"], "whisper.cpp-local")

        with mock.patch.object(asr_detector, "_pinned_runtime_available", return_value=None), \
                mock.patch.object(asr_detector, "_module_available",
                                  side_effect=lambda name: name == "faster_whisper"):
            probe = asr_detector.probe_local_detector(root)
        self.assertTrue(probe["available"])
        self.assertEqual(probe["kind"], "faster-whisper")

        with mock.patch.object(asr_detector, "_pinned_runtime_available", return_value=None), \
                mock.patch.object(asr_detector, "_module_available",
                                  side_effect=lambda name: name == "whisper"):
            probe = asr_detector.probe_local_detector(root)
        self.assertEqual(probe["kind"], "whisper")

        with mock.patch.object(asr_detector, "_pinned_runtime_available", return_value=None), \
                mock.patch.object(asr_detector, "_module_available", return_value=False):
            probe = asr_detector.probe_local_detector(root)
        self.assertFalse(probe["available"])
        self.assertIsNone(probe["kind"])
        self.assertIn("no local ASR detector installed", probe["detail"])

    def test_asr_stage_uses_local_detector_when_available(self):
        import m5_production
        from contentops.media import asr_detector

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "assets" / "voice").mkdir(parents=True)
            (project / "assets" / "voice" / "narration.wav").write_bytes(b"RIFF" + b"\0" * 64)
            script = {"lines": [{"id": "l1", "narration": "这一集我们讲清楚混合专家模型的训练成本"}]}

            class _Transcript:
                text = "这一集我们讲清楚混合专家模型的训练成本"
                model = "local-fixture"
                capabilities = {"text": True, "timestamps": True, "language": True}

            with mock.patch.object(asr_detector, "local_transcriber",
                                   return_value=lambda _path: _Transcript()):
                receipt = m5_production.stage_asr_backcheck(
                    project, {"account_slug": "acct"}, script,
                    {"audio": "assets/voice/narration.wav"})
        self.assertEqual(receipt["status"], "NO_PROBLEM_DETECTED")
        self.assertEqual(receipt["provider"], "local-detector")
        self.assertEqual(receipt["detector_source"], "local")
        self.assertTrue(receipt["detector_evidence"])
        self.assertFalse(receipt["blocks_human_review"])
        self.assertFalse(receipt["production_ready"])

    def test_asr_stage_records_not_run_for_auto_policy_and_blocks_for_local(self):
        import m5_production
        from contentops.media import asr_detector

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "assets" / "voice").mkdir(parents=True)
            (project / "assets" / "voice" / "narration.wav").write_bytes(b"RIFF" + b"\0" * 64)
            script = {"lines": [{"id": "l1", "narration": "测试旁白内容"}]}
            with mock.patch.object(asr_detector, "local_transcriber", return_value=None):
                receipt = m5_production.stage_asr_backcheck(
                    project, {"account_slug": "acct"}, script,
                    {"audio": "assets/voice/narration.wav"})
            self.assertEqual(receipt["status"], "NOT_RUN")
            self.assertEqual(receipt["detector_policy"], "auto")
            self.assertFalse(receipt["detector_evidence"])
            self.assertTrue(receipt["manual_listening_required"])
            self.assertFalse(receipt["blocks_human_review"])
            with mock.patch.object(asr_detector, "local_transcriber", return_value=None):
                with self.assertRaises(m5_production.M5Blocked) as ctx:
                    m5_production.stage_asr_backcheck(
                        project, {"account_slug": "acct", "asr_detector": "local"}, script,
                        {"audio": "assets/voice/narration.wav"})
            self.assertIn("detector_policy=local", str(ctx.exception))


def asr_detector_version() -> str:
    from contentops.media import asr_local

    return asr_local.VERSION


class EntryConvergenceTests(unittest.TestCase):
    def test_m5_production_cli_requires_gates_and_marks_diagnostic(self):
        import io
        from contextlib import redirect_stdout
        import m5_production
        import production_gates

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "demo"
            project.mkdir()
            _write(project / "project.yaml", "id: demo\n")
            out = io.StringIO()
            with mock.patch.object(m5_production, "build") as build, \
                    mock.patch.object(sys, "argv", ["m5_production.py", str(project)]), \
                    redirect_stdout(out):
                code = m5_production.main()
            self.assertEqual(code, 4)
            self.assertIn("PRODUCTION_INTENT_MISSING", out.getvalue())
            build.assert_not_called()

            # With an intent but open gates the direct call is refused too.
            out = io.StringIO()
            with mock.patch.object(m5_production, "build") as build, \
                    mock.patch.object(production_gates, "load_intent", return_value={"x": 1}), \
                    mock.patch.object(production_gates, "require",
                                      side_effect=production_gates.GateError(
                                          "PRODUCTION_GATES_BLOCKED", "runtime_readiness")), \
                    mock.patch.object(sys, "argv", ["m5_production.py", str(project)]), \
                    redirect_stdout(out):
                code = m5_production.main()
            self.assertEqual(code, 4)
            self.assertIn("PRODUCTION_GATES_BLOCKED", out.getvalue())
            build.assert_not_called()

            # --diagnostic is an explicit, recorded diagnostic run.
            fake_run = {"schema": "contentops.m5-run/v1", "project": "demo",
                        "stages": {}, "production_ready": False}
            out = io.StringIO()
            with mock.patch.object(m5_production, "build", return_value=fake_run) as build, \
                    mock.patch.object(sys, "argv",
                                      ["m5_production.py", str(project), "--diagnostic",
                                       "--json"]), \
                    redirect_stdout(out):
                code = m5_production.main()
            self.assertEqual(code, 0)
            build.assert_called_once()
            marker = json.loads((project / "receipts" / "m5-diagnostic-run.json")
                                .read_text(encoding="utf-8"))
            self.assertTrue(marker["diagnostic"])
            self.assertFalse(marker["production_ready"])
            payload = json.loads(out.getvalue())
            self.assertTrue(payload["diagnostic"])
            self.assertFalse(payload["production_entry"])

    def test_produce_video_diagnostic_is_marked(self):
        import io
        import produce_video
        from contextlib import redirect_stderr, redirect_stdout

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "demo"
            project.mkdir()
            stdout, stderr = io.StringIO(), io.StringIO()
            with mock.patch.object(produce_video, "produce",
                                   return_value={"state": "QC_PASSED", "project": "demo",
                                                 "human_review": "PENDING_FOUNDER_REVIEW"}) as produce, \
                    redirect_stdout(stdout), redirect_stderr(stderr):
                code = produce_video.main(["--project", str(project), "--mode", "AUTO",
                                           "--diagnostic", "--json"])
            self.assertEqual(code, 0)
            self.assertTrue(produce.call_args.kwargs["diagnostic"])
            self.assertIn("DIAGNOSTIC ONLY", stderr.getvalue())
            payload = json.loads(stdout.getvalue())
            self.assertTrue(payload["diagnostic"])


class ShotSpecGeneratorTests(unittest.TestCase):
    def _project(self, root: Path) -> Path:
        project = root / "t3-project"
        project.mkdir(parents=True, exist_ok=True)
        _write(project / "project.yaml",
               "id: t3-project\naccount_slug: demo-round2\n"
               "motion:\n  backend: pillow-ffmpeg\n")
        script = {"schema": "contentops.m5-script/v1", "lines": [
            {"id": "L1", "caption": "第一镜：测试画面",
             "narration": "这是一条测试旁白。", "asset_id": "source-1"},
            {"id": "L2", "caption": "第二镜：继续",
             "narration": "第二句旁白内容。", "asset_id": "source-1"},
        ]}
        _write(project / "script" / "script.json", script)
        _write(project / "script" / "claims.json",
               {"schema": "contentops.claim-ledger/v1", "claims": []})
        _write(project / "sources" / "assets.json",
               {"schema": "contentops.m5-assets/v1", "assets": []})
        _write(project / "sources" / "source-refs.json",
               {"schema": "contentops.m5-source-refs/v1", "refs": []})
        _write(project / "script" / "assets.json",
               {"schema": "contentops.m5-script-assets/v1", "assets": {}})
        return project

    def test_build_auto_plan_generates_shot_spec_for_shot_spec_engines(self):
        from contentops.media import motion_planner, shot_engine

        with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
            project = self._project(Path(tmp))
            script = json.loads((project / "script" / "script.json")
                                .read_text(encoding="utf-8"))
            narration = {"duration_s": 3.0, "lines": [
                {"line_id": "L1", "start": 0.0, "duration": 1.5},
                {"line_id": "L2", "start": 1.5, "duration": 1.5}]}
            for backend in ("pillow-ffmpeg", "hyperframes"):
                with self.subTest(backend=backend):
                    generated = motion_planner.build_auto_plan(
                        project=project, account_id="", account_dna={},
                        script=script, narration=narration,
                        source_assets={}, backend=backend)
                    plan = generated["plan"]
                    self.assertEqual(plan["schema"], "contentops.motion-shot-plan/v1")
                    self.assertEqual(len(plan["shots"]), 2)
                    self.assertTrue(generated["path"].is_file())
                    first = plan["shots"][0]
                    self.assertEqual(first["backend"], backend)
                    self.assertEqual(first["placement_id"], "L1")
                    self.assertTrue(first["spec"].startswith("motion/auto/specs/"))
                    spec = shot_engine.load_shot_spec(project / first["spec"])
                    self.assertEqual(spec["duration_ms"], 1500)
                    self.assertEqual(spec["text"]["headline"], "第一镜：测试画面")
                    self.assertEqual(spec["caption_events"][0]["text"], "第一镜：测试画面")
                    self.assertNotIn("backend", spec)
                    # Deterministic: the same inputs resolve the same plan file.
                    again = motion_planner.build_auto_plan(
                        project=project, account_id="", account_dna={},
                        script=script, narration=narration,
                        source_assets={}, backend=backend)
                    self.assertEqual(again["path"], generated["path"])

    @unittest.skipUnless(_has_media_tools(), "ffmpeg/ffprobe/Pillow required")
    def test_stage_motion_auto_plans_shot_spec_without_handwritten_plan(self):
        import m5_production
        from contentops.workflow import motion_backend

        with tempfile.TemporaryDirectory(dir=ROOT / "projects") as tmp:
            project = self._project(Path(tmp))
            script = json.loads((project / "script" / "script.json")
                                .read_text(encoding="utf-8"))
            narration = {"duration_s": 3.0, "lines": [
                {"line_id": "L1", "start": 0.0, "duration": 1.5},
                {"line_id": "L2", "start": 1.5, "duration": 1.5}],
                "audio": "assets/voice/narration.wav"}
            config = {"account_slug": "demo-round2",
                      "motion": {"backend": "pillow-ffmpeg"}}
            decision = motion_backend.resolve_motion_backend(
                project, ROOT, config=config)
            _write(project / "receipts" / "m5-preflight.json", {
                "schema": "contentops.m5-preflight/v1", "state": "READY",
                "checks": {"motion_backend": decision}})
            # No motion.shot_plan anywhere: the generator must produce one.
            self.assertNotIn("shot_plan", config["motion"])
            result = m5_production.stage_motion(
                project, config, script, require_copy_review=False,
                narration=narration)
            self.assertEqual(result, {"state": "OK", "backend": "pillow-ffmpeg",
                                      "shots": 2})
            plans = list((project / "motion" / "auto").glob("pillow-ffmpeg-shot-plan-*.json"))
            self.assertEqual(len(plans), 1)
            assets = m5_production.stage_assets(project)
            board = m5_production.stage_storyboard(
                project, config, script, narration, {"cues": 2}, assets)
            storyboard = board["storyboard"]
            self.assertEqual(storyboard["engine"], "pillow-ffmpeg")
            self.assertTrue(storyboard["captions_in_frame"])
            self.assertTrue(all(shot["asset_id"].startswith("pillow-ffmpeg-")
                                for shot in storyboard["shots"]))
            for shot in storyboard["shots"]:
                self.assertTrue((ROOT / shot["video"]).is_file(), shot["video"])


class RendererAlignmentTests(unittest.TestCase):
    @unittest.skipUnless(_has_media_tools(), "ffmpeg/ffprobe/Pillow required")
    def test_ffmpeg_compose_produces_attempt_identity_and_subtitle_evidence(self):
        from contentops.workflow.m5_ffmpeg_compose import compose_project
        from process_utils import hidden_run

        temp = _local_tmpdir("r11-compose-")
        self.addCleanup(shutil.rmtree, temp, True)
        project = temp / "film"
        video_asset = project / "assets" / "clip.mp4"
        _small_mp4(video_asset, seconds=0.6)
        narration = project / "assets" / "voice" / "narration.wav"
        _wav_tone(narration, 0.6)
        srt = project / "assets" / "captions" / "default.srt"
        srt.parent.mkdir(parents=True, exist_ok=True)
        srt.write_text("1\n00:00:00,000 --> 00:00:00,600\n测试字幕\n", encoding="utf-8")
        storyboard = {
            "size": "320x568", "engine": "ffmpeg",
            "shots": [{"shot_id": "s1", "asset_id": "clip", "duration": 0.6,
                       "duration_s": 0.6, "video": "assets/clip.mp4",
                       "image": "assets/clip.mp4"}],
            "narration": "assets/voice/narration.wav",
            "subtitle": "assets/captions/default.srt",
            "captions_in_frame": False,
        }
        _write(project / "script" / "storyboard.json", storyboard)
        result = compose_project(project, out_name="film", repo_root=ROOT,
                                 hidden_run=hidden_run, blocked_error=RuntimeError)
        self.assertEqual(result["status"], "OK", result)
        self.assertEqual(result["composer"], "ffmpeg")
        self.assertTrue(result["subtitles_burned"])
        final = project / "final" / "film.mp4"
        self.assertTrue(final.is_file())
        attempt = result["compose_attempt"]
        self.assertEqual(attempt["promotion"], "PROMOTED")
        self.assertEqual(attempt["upstream_output_state"], "CURRENT_ATTEMPT_FILE")
        self.assertEqual(attempt["output_sha256"], _sha(final.read_bytes()))
        self.assertEqual(attempt["storyboard_sha256"],
                         _sha((project / "script" / "storyboard.json").read_bytes()))
        evidence = result["subtitle_burn_evidence"]
        self.assertEqual(evidence["method"], "ffmpeg_srt_burn/v1")
        self.assertEqual(evidence["srt_sha256"], _sha(srt.read_bytes()))
        self.assertEqual(evidence["video_sha256"], _sha(final.read_bytes()))

    @unittest.skipUnless(_has_media_tools(), "ffmpeg/ffprobe/Pillow required")
    def test_stage_compose_selects_ffmpeg_main_chain_and_records_composer(self):
        import m5_production

        temp = _local_tmpdir("r11-stagecompose-")
        self.addCleanup(shutil.rmtree, temp, True)
        project = temp / "film2"
        _write(project / "project.yaml", "id: film2\nmotion:\n  backend: pillow-ffmpeg\n")
        _small_mp4(project / "assets" / "clip.mp4", seconds=0.6)
        _wav_tone(project / "assets" / "voice" / "narration.wav", 0.6)
        _write(project / "script" / "storyboard.json", {
            "size": "320x568", "engine": "pillow-ffmpeg",
            "shots": [{"shot_id": "s1", "asset_id": "clip", "duration": 0.6,
                       "duration_s": 0.6, "video": "assets/clip.mp4"}],
            "narration": "assets/voice/narration.wav",
            "captions_in_frame": True,
        })
        result = m5_production.stage_compose(project, "film2")
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["composer"], "ffmpeg")
        self.assertEqual(result["engine"], "ffmpeg")
        self.assertEqual(result["video"], "project://final/film2.mp4")
        self.assertTrue((project / "final" / "film2.mp4").is_file())
        receipt = json.loads((project / "receipts" / "compose.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["composer"], "ffmpeg")
        self.assertNotIn("easel", receipt)

    def test_storyboard_and_review_record_the_effective_engine_not_easel(self):
        import m5_production
        from contentops.workflow import m5_review_stage

        temp = _local_tmpdir("r11-engine-")
        self.addCleanup(shutil.rmtree, temp, True)
        project = temp / "engine-demo"
        _small_png(project / "assets" / "card.png", (320, 568))
        _write(project / "project.yaml", "id: engine-demo\nmotion:\n  backend: none\n")
        _write(project / "sources" / "assets.json", {"schema": "contentops.m5-assets/v1",
                                                     "assets": []})
        script = {"schema": "contentops.m5-script/v1", "lines": [
            {"id": "l1", "narration": "一句话旁白", "caption": "字幕",
             "asset_id": "card"}]}
        narration = {"duration_s": 1.0, "lines": [
            {"line_id": "l1", "start": 0.0, "duration": 1.0}]}
        assets = {"card": {"id": "card", "repo_path": "assets/card.png",
                           "type": "CARD", "permission": "OWNED"}}
        board = m5_production.stage_storyboard(
            project, {"motion": {"backend": "none"}}, script, narration,
            {"cues": 1}, assets)
        self.assertEqual(board["storyboard"]["engine"], "ffmpeg")
        self.assertFalse(board["storyboard"]["captions_in_frame"])

        # The review receipt takes the storyboard's recorded engine.
        _write(project / "script" / "storyboard.json", {
            "schema": "contentops.storyboard/v1", "size": "320x568",
            "engine": "pillow-ffmpeg", "shots": []})
        final = project / "final" / "engine-demo.mp4"
        final.parent.mkdir(parents=True, exist_ok=True)
        final.write_bytes(b"fixture final bytes")
        digest = _sha(final.read_bytes())
        sheet = project / "receipts" / "visual-contact-sheet.png"
        sheet.parent.mkdir(parents=True, exist_ok=True)
        sheet.write_bytes(b"contact sheet fixture")
        qc_report = {
            "schema": "contentops.qc-canonical/v1", "currency": "CURRENT",
            "overall": "PASS", "graded_target": "project://final/engine-demo.mp4",
            "graded_video_sha256": digest, "checks": [],
            "m5_checks": {"blocked": False, "audio_stream": True}}
        _write(project / "receipts" / "qc-report-engine-demo.json", qc_report)
        visual = {
            "status": "PASS", "video_sha256": digest,
            "contact_sheet": "project://receipts/visual-contact-sheet.png",
            "contact_sheet_sha256": _sha(sheet.read_bytes()),
            "summary": {"extraction_failures": 0}}
        _write(project / "receipts" / "visual-qc.json", visual)
        gate = {
            "schema": "contentops.visual-gate/v1", "state": "PASS",
            "video_sha256": digest,
            "contact_sheet": "project://receipts/visual-contact-sheet.png",
            "contact_sheet_sha256": _sha(sheet.read_bytes()),
            "visual_qc_sha256": _sha((project / "receipts" / "visual-qc.json").read_bytes()),
            "frame_sampling": "PASS", "frame_sampling_failures": 0}
        _write(project / "receipts" / "visual-gate.json", gate)
        review = m5_review_stage.stage_review(
            project, "engine-demo",
            {"report": qc_report, "final_identity": None},
            read_json_or_none=m5_production._read_json_or_none,
            write_json=m5_production._write_json)
        self.assertEqual(review["engine"], "pillow-ffmpeg")
        self.assertEqual(review["state"], "PENDING_FOUNDER_REVIEW")
        self.assertIsNone(review["decision"])
        self.assertFalse(review["production_ready"])

    def test_visual_qc_local_gate_for_non_huashu_and_huashu_gate_when_selected(self):
        import m5_production
        import contentops.media.huashu_runtime as huashu_runtime
        import qc_visual

        temp = _local_tmpdir("r11-visualqc-")
        self.addCleanup(shutil.rmtree, temp, True)

        def build_case(name: str, engine: str):
            project = temp / name
            receipts = project / "receipts"
            receipts.mkdir(parents=True, exist_ok=True)
            video = project / "final" / "sample.mp4"
            video.parent.mkdir(parents=True, exist_ok=True)
            video.write_bytes(b"fixture video bytes")
            _write(project / "script" / "storyboard.json",
                   {"schema": "contentops.storyboard/v1", "size": "320x568",
                    "engine": engine, "shots": []})
            sheet = receipts / "visual-contact-sheet.png"
            sheet.write_bytes(b"contact sheet fixture")

            def grade(*_args, **_kwargs):
                payload = {
                    "status": "PASS", "video": str(video),
                    "video_sha256": _sha(video.read_bytes()),
                    "contact_sheet": str(sheet),
                    "contact_sheet_sha256": _sha(sheet.read_bytes()),
                    "summary": {"extraction_failures": 0},
                }
                (receipts / "visual-qc.json").write_text(json.dumps(payload), encoding="utf-8")
                return payload

            return project, grade

        # 1) non-Huashu renderer: local frame-sampling gate; Huashu is never probed.
        project, grade = build_case("non-huashu", "pillow-ffmpeg")
        with mock.patch.object(qc_visual, "qc_visual", side_effect=grade), \
                mock.patch.object(huashu_runtime, "find_runtime",
                                  side_effect=AssertionError("Huashu must not be required")):
            result = m5_production.stage_visual_qc(project, "sample")
        self.assertEqual(result["state"], "PASS")
        self.assertEqual(result["gate_source"], "local_frame_sampling")
        self.assertFalse(result["production_ready"])

        # 2) Huashu renderer with its runtime present uses the film gate.
        project, grade = build_case("huashu", "huashu-art-motion")
        runtime = temp / "fake-huashu"
        gate_script = runtime / "scripts" / "film_gate.py"
        gate_script.parent.mkdir(parents=True, exist_ok=True)
        gate_script.write_text("# fixture\n", encoding="utf-8")

        def hidden_run(command, **_kwargs):
            return type("R", (), {
                "returncode": 0,
                "stdout": json.dumps({"gate_light": "green", "verdict": "pass"}),
                "stderr": "",
            })()

        with mock.patch.object(qc_visual, "qc_visual", side_effect=grade), \
                mock.patch.object(huashu_runtime, "find_runtime", return_value=runtime), \
                mock.patch.object(m5_production, "hidden_run", side_effect=hidden_run):
            result = m5_production.stage_visual_qc(project, "sample")
        self.assertEqual(result["state"], "PASS")
        self.assertEqual(result["gate_source"], "huashu_film_gate")


@unittest.skipUnless(_has_media_tools(), "ffmpeg/ffprobe/Pillow required")
class OfficialChainEndToEndTests(unittest.TestCase):
    """make_content run -> produce_video -> M5 -> QC_PASSED on a real project.

    The whole chain runs for real (gates, existing narration, ASR NOT_RUN,
    subtitles, storyboard, FFmpeg compose, technical QC, local visual QC). The
    project lives in the gitignored ``projects/_local`` sandbox so a linked
    worktree and a clean CI checkout behave the same way.
    """

    def _build_project(self, project: Path) -> None:
        import production_gates as gates
        from contentops.workflow import copy_review, preresearch
        from process_utils import hidden_run

        for folder in ("receipts", "sources", "script", "00_brief", "final", "assets"):
            (project / folder).mkdir(parents=True, exist_ok=True)
        motion = project / "assets" / "source-motion.mp4"
        proc = hidden_run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
             "testsrc2=size=360x640:rate=30:duration=31", "-c:v", "libx264",
             "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(motion)],
            check=False, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        diagram = project / "assets" / "diagram.png"
        _small_png(diagram, (1080, 1920))
        audio = project / "assets" / "voice" / "recorded.wav"
        _wav_tone(audio, 31.0)
        script = {"schema": "contentops.m5-script/v1", "lines": [
            {"id": "l1",
             "narration": "这一段旁白用于主链端到端测试，保持画面持续变化并验证合成与质检闭环。",
             "caption": "端到端验证字幕", "asset_id": "motion-source"}]}
        _write(project / "script" / "script.json", script)
        _write(project / "script" / "claims.json",
               {"schema": "contentops.claim-ledger/v1", "claims": []})
        _write(project / "script" / "assets.json",
               {"schema": "contentops.m5-script-assets/v1", "assets": {}})
        _write(project / "script" / "material-needs.json", {
            "schema": "contentops.material-needs/v1", "beats": [
                {"beat_id": "l1", "material_need": "explanation",
                 "expected_evidence": "GENERATED_SUPPORT", "asset_id": "motion-source"}]})
        rel = lambda path: path.resolve().relative_to(ROOT).as_posix()  # noqa: E731
        _write(project / "sources" / "assets.json", {
            "schema": "contentops.m5-assets/v1", "assets": [
                {"id": "motion-source", "type": "GENERATED_VIDEO",
                 "repo_path": rel(motion), "sha256": _sha(motion.read_bytes()),
                 "permission": "CREATED_BY_OWNER", "generated": True,
                 "evidence_capable": False},
                {"id": "diagram-1", "type": "DIAGRAM", "repo_path": rel(diagram),
                 "sha256": _sha(diagram.read_bytes()), "permission": "CREATED_BY_OWNER"},
            ]})
        _write(project / "sources" / "source-refs.json",
               {"schema": "contentops.m5-source-refs/v1", "refs": []})
        _write(project / "00_brief" / "evidence-pack.json", {
            "items": [{"evidence_id": "E-1", "url": "https://example.org/doc",
                       "sha256": "b" * 64, "excerpt": "verbatim source"}]})
        text = "\n".join(line["narration"] for line in script["lines"])
        _write(project / "receipts" / "recorded-narration.json", {
            "text_sha256": _sha(text.encode()),
            "sha256": _sha(audio.read_bytes()),
            "engine": "fixture-recorded", "voice": "fixture",
            "lines": [{"line_id": "l1", "start": 0.0, "duration": 31.0}]})
        research = {
            "schema": preresearch.INTENT_SCHEMA,
            "account_id": "x-superplay-future-intelligence",
            "account_profile_version": "acc@v3", "route_mode": "USER_TOPIC",
            "topic": "E2E main chain fixture",
            "evidence_status": "verification_required", "approval_status": "pending",
            "target_pipeline": "VIDEO", "brief_status": "draft",
            "route_context": {"mode": "USER_TOPIC", "topic_origin": "USER_INPUT"},
            "created_at": "2026-11-12T09:00:00Z"}
        folder = project / preresearch.RESEARCH_DIR
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "content-intent.json").write_text(
            json.dumps(research, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
        (folder / "project-reading.md").write_text(
            "# Project read-through\n\n## Files read\n\n"
            "- `docs/RUNBOOK.md` records the stable entry commands and QC.\n"
            "- `scripts/make_content.py` records the gate decisions.\n"
            "- `docs/CONTENT-LIFECYCLE-STAGES.md` records the two production lines.\n\n"
            "## Findings\n\n- The stable entry is gated and never publishes.\n"
            "- A green QC is not production approval.\n", encoding="utf-8")
        (folder / "outline.md").write_text(
            "# Outline\n\n## Topic\n\n- Fixture outline.\n\n## Video\n\n- One shot with a "
            "source citation.\n\n## Graphic\n\n- One draft with three links.\n\n"
            "## Boundary\n\n- Research only.\n", encoding="utf-8")
        _write(folder / "evidence-list.json", {
            "schema": "contentops.precopy-research-evidence/v1", "items": [
                {"id": "S1", "kind": "primary", "title": "LoRA paper",
                 "url": "https://arxiv.org/abs/2106.09685"},
                {"id": "S2", "kind": "primary", "title": "QLoRA paper",
                 "url": "https://arxiv.org/abs/2305.14314"},
                {"id": "S3", "kind": "official", "title": "Runbook",
                 "url": "repo://docs/RUNBOOK.md"}]})
        (folder / "boundary.md").write_text(
            "# Boundary\n\nThis phase does not render or publish.\n"
            "- `production_ready: false`\n- `publish_authorized: false`\n"
            "- Research approval is not copy approval.\n", encoding="utf-8")
        preresearch.approve(project, reviewer="Test Reviewer",
                            opinion="fixture research reviewed")
        copy_review.decide(
            project, status_value="APPROVED", reviewer="Test Reviewer",
            opinion="copy reviewed",
            reviewed_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        intent = gates.write_intent(
            project, account="thinktank", asset_policy="local-free",
            avatar_intro="no", avatar_outro="no", avatar_quota_budget=None,
            narration="existing", narration_audio="assets/voice/recorded.wav",
            narration_receipt="receipts/recorded-narration.json",
            motion_backend="none", bgm_policy="none", reviewer="Test Reviewer",
            opinion="Round 11 E2E fixture", root=ROOT)
        gates.apply_project_config(project, intent)
        gates.ensure_inputs(project, ROOT)

    def test_existing_narration_official_chain_reaches_qc_passed(self):
        import make_content
        import production_gates as gates

        temp = _local_tmpdir("r11e2e-")
        self.addCleanup(shutil.rmtree, temp, True)
        project = temp / "e2e"
        self._build_project(project)

        report = gates.check(project, root=ROOT)
        self.assertTrue(report["ok"],
                        [(g["gate"], g["detail"][:200]) for g in report["gates"]
                         if not g["ok"]])
        readiness = next(g for g in report["gates"] if g["gate"] == "runtime_readiness")
        readiness_detail = gates.runtime_readiness(project, gates.load_intent(project), ROOT)
        self.assertEqual(readiness_detail["asr_detector"]["policy"], "auto")
        self.assertNotIn("ONLINE_ASR_BLOCKED", json.dumps(readiness))

        from contextlib import redirect_stdout
        import io

        stream = io.StringIO()
        with redirect_stdout(stream):
            code = make_content.main(["run", "--project", str(project), "--mode", "STRICT"])
        self.assertEqual(code, 0, stream.getvalue()[-1500:])

        receipt = json.loads((project / "receipts" / "produce-video.json")
                             .read_text(encoding="utf-8"))
        self.assertEqual(receipt["state"], "QC_PASSED")
        self.assertFalse(receipt["production_ready"])
        self.assertIsNot(receipt.get("publish_authorized"), True)
        self.assertFalse(receipt["published"])
        self.assertEqual(receipt["human_review"], "PENDING_FOUNDER_REVIEW")

        run = json.loads((project / "receipts" / "m5-run.json").read_text(encoding="utf-8"))
        self.assertEqual(run["stages"]["asr_backcheck"]["status"], "NOT_RUN")
        self.assertEqual(run["stages"]["preflight"]["state"], "READY")
        self.assertEqual(run["stages"]["compose"]["state"], "OK")
        self.assertEqual(run["production_ready"], False)

        asr = json.loads((project / "receipts" / "asr-backcheck.json")
                         .read_text(encoding="utf-8"))
        self.assertEqual(asr["status"], "NOT_RUN")
        self.assertEqual(asr["detector_policy"], "auto")
        self.assertFalse(asr["detector_evidence"])
        self.assertTrue(asr["manual_listening_required"])

        storyboard = json.loads((project / "script" / "storyboard.json")
                                .read_text(encoding="utf-8"))
        self.assertEqual(storyboard["engine"], "ffmpeg")

        compose = json.loads((project / "receipts" / "compose.json")
                             .read_text(encoding="utf-8"))
        self.assertEqual(compose["composer"], "ffmpeg")
        self.assertEqual(compose["video"], "project://final/e2e.mp4")
        final = project / "final" / "e2e.mp4"
        self.assertEqual(compose["compose_attempt"]["output_sha256"],
                         _sha(final.read_bytes()))
        self.assertTrue(compose["subtitles_burned"])
        self.assertEqual(compose["subtitle_burn_evidence"]["method"], "ffmpeg_srt_burn/v1")

        qc = json.loads((project / "receipts" / "qc-report-e2e.json")
                        .read_text(encoding="utf-8"))
        self.assertEqual(qc["overall"], "PASS")
        self.assertEqual(qc["graded_target"], "project://final/e2e.mp4")

        gate = json.loads((project / "receipts" / "visual-gate.json")
                          .read_text(encoding="utf-8"))
        self.assertEqual(gate["state"], "PASS")
        self.assertEqual(gate["gate_source"], "local_frame_sampling")

        review = json.loads((project / "receipts" / "human-review.json")
                            .read_text(encoding="utf-8"))
        self.assertEqual(review["state"], "PENDING_FOUNDER_REVIEW")
        self.assertEqual(review["engine"], "ffmpeg")
        self.assertIsNone(review["decision"])
        self.assertFalse(review["production_ready"])

        make_receipt = json.loads((project / "receipts" / "make-content.json")
                                  .read_text(encoding="utf-8"))
        self.assertEqual(make_receipt["schema"], "contentops.make-content-run/v1")
        self.assertEqual(make_receipt["producer_state"], "QC_PASSED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
