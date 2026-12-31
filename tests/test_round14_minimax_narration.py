#!/usr/bin/env python3
"""Round 14 (Issue #550) MiniMax subscription narration end-to-end fixes.

Covers the code gaps found while running the official chain
``make_content answer -> check -> run --mode STRICT`` with a real MiniMax
subscription narration:

* ``synthesize_narration.resolve_base_url`` accepts the argv-prefix shape
  ``resolve_cli`` returns on Windows (npm ``mmx.cmd`` shim);
* ``production_gates.write_intent`` records and validates the MiniMax clone
  voice options (voice / model / temporary audition / cost budget);
* ``make_content run`` forwards those recorded options to ``produce_video``;
* ``runtime_readiness`` checks the MiniMax transport and Subscription
  credential class instead of only "a key is configured";
* the narration concat listing uses absolute paths and a truncated concat
  (ffmpeg exits 0) is refused;
* the FFmpeg composer allocates frames cumulatively so the final video is not
  shorter than the last subtitle cue;
* the Windows transaction rollback uses an extended-length path for deep
  archive scenes.

Offline: no provider, no network. The compose test uses local ffmpeg only and
skips cleanly when ffmpeg/ffprobe are absent. Run standalone:

    python tests/test_round14_minimax_narration.py
"""
from __future__ import annotations

import io
import json
import math
import os
import shutil
import sys
import tempfile
import unittest
import wave
from array import array
from pathlib import Path
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import make_content  # noqa: E402
import production_gates as gates  # noqa: E402
import synthesize_narration  # noqa: E402
from contentops.workflow import m5_narration_stage, m5_transaction  # noqa: E402

BASE_INTENT = {
    "account": "x-superplay-future-intelligence",
    "asset_policy": "local-free",
    "avatar_intro": "no",
    "avatar_outro": "no",
    "avatar_quota_budget": None,
    "narration": "minimax-clone",
    "motion_backend": "none",
    "reviewer": "Round 14 test",
    "opinion": "offline unit fixture",
}


def _write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")


class ResolveBaseUrlTests(unittest.TestCase):
    def test_argv_prefix_from_windows_shim_is_accepted(self):
        calls = {}

        def fake_hidden_run(argv, **kwargs):
            calls["argv"] = list(argv)
            return SimpleNamespace(returncode=0,
                                   stdout=json.dumps({"base_url": "https://api.example.test"}),
                                   stderr="")

        prefix = ["C:/node.exe", "C:/npm/mmx-cli/dist/mmx.mjs"]
        with mock.patch.object(synthesize_narration, "resolve_cli", return_value=prefix), \
                mock.patch.object(synthesize_narration, "hidden_run", fake_hidden_run), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(synthesize_narration.BASE_URL_ENV_VAR, None)
            url = synthesize_narration.resolve_base_url()
        self.assertEqual(url, "https://api.example.test")
        self.assertEqual(calls["argv"], prefix + ["config", "show", "--output", "json"])

    def test_plain_path_cli_is_still_supported(self):
        calls = {}

        def fake_hidden_run(argv, **kwargs):
            calls["argv"] = list(argv)
            return SimpleNamespace(returncode=0, stdout='{"base_url": "https://x.test"}',
                                   stderr="")

        with mock.patch.object(synthesize_narration, "resolve_cli", return_value="/usr/bin/mmx"), \
                mock.patch.object(synthesize_narration, "hidden_run", fake_hidden_run), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(synthesize_narration.BASE_URL_ENV_VAR, None)
            url = synthesize_narration.resolve_base_url()
        self.assertEqual(url, "https://x.test")
        self.assertEqual(calls["argv"][0], "/usr/bin/mmx")


class IntentNarrationOptionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name) / "round14"
        (self.project / "receipts").mkdir(parents=True)
        (self.project / "project.yaml").write_text(
            "id: round14\naccount_slug: x-superplay-future-intelligence\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, **overrides):
        kw = {**BASE_INTENT, **overrides}
        return gates.write_intent(self.project, **kw, root=ROOT)

    def test_defaults_keep_the_account_clone_voice(self):
        intent = self._write()
        self.assertIsNone(intent["narration_voice"])
        self.assertIsNone(intent["narration_model"])
        self.assertFalse(intent["temporary_narration_voice"])
        self.assertEqual(intent["cost_budget_cny"], 0.0)

    def test_temporary_system_voice_is_recorded_verbatim(self):
        intent = self._write(
            narration_voice="Chinese (Mandarin)_News_Anchor",
            temporary_narration_voice=True,
            narration_model="speech-2.8-hd", cost_budget_cny=1.5)
        self.assertEqual(intent["narration_voice"], "Chinese (Mandarin)_News_Anchor")
        self.assertTrue(intent["temporary_narration_voice"])
        self.assertEqual(intent["narration_model"], "speech-2.8-hd")
        self.assertEqual(intent["cost_budget_cny"], 1.5)

    def test_temporary_voice_needs_a_named_system_voice(self):
        for voice in (None, "founder_primary_v1"):
            with self.subTest(voice=voice), self.assertRaises(gates.GateError) as ctx:
                self._write(narration_voice=voice, temporary_narration_voice=True)
            self.assertEqual(ctx.exception.code, "NARRATION_TEMPORARY_VOICE_REQUIRED")
        for voice in ("", "   "):
            with self.subTest(voice=voice), self.assertRaises(gates.GateError) as ctx:
                self._write(narration_voice=voice, temporary_narration_voice=True)
            self.assertEqual(ctx.exception.code, "NARRATION_VOICE_INVALID")

    def test_non_clone_voice_without_temporary_flag_is_refused(self):
        with self.assertRaises(gates.GateError) as ctx:
            self._write(narration_voice="Chinese (Mandarin)_News_Anchor")
        self.assertEqual(ctx.exception.code, "NARRATION_VOICE_NEEDS_TEMPORARY_FLAG")

    def test_clone_options_are_refused_for_other_narration_choices(self):
        for overrides in ({"narration_voice": "x"}, {"narration_model": "speech-2.8-hd"},
                          {"temporary_narration_voice": True}, {"cost_budget_cny": 2.0}):
            kw = {**overrides, "narration": "sapi"}
            with self.subTest(overrides=overrides), self.assertRaises(gates.GateError) as ctx:
                self._write(**kw)
            self.assertEqual(ctx.exception.code, "NARRATION_CLONE_OPTIONS_ONLY_FOR_MINIMAX")

    def test_cost_budget_must_be_non_negative_number(self):
        for bad in (-1.0, True, "1"):
            with self.subTest(bad=bad), self.assertRaises(gates.GateError) as ctx:
                self._write(cost_budget_cny=bad)
            self.assertEqual(ctx.exception.code, "NARRATION_COST_BUDGET_INVALID")


class MakeContentForwardingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name) / "round14"
        (self.project / "receipts").mkdir(parents=True)
        (self.project / "project.yaml").write_text(
            "id: round14\naccount_slug: x-superplay-future-intelligence\n"
            "motion:\n  backend: none\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_recorded_voice_options_reach_the_producer(self):
        with redirect_stdout(io.StringIO()):
            code = make_content.main([
                "answer", "--project", str(self.project),
            "--account", "x-superplay-future-intelligence",
            "--asset-policy", "local-free", "--avatar-intro", "no", "--avatar-outro", "no",
            "--narration", "minimax-clone",
            "--narration-voice", "Chinese (Mandarin)_News_Anchor",
            "--temporary-narration-voice",
            "--narration-model", "speech-2.8-hd",
            "--cost-budget-cny", "1.5",
            "--motion", "none", "--bgm", "none",
                "--reviewer", "Round 14 test", "--opinion", "unit fixture",
            ])
        self.assertEqual(code, 0)
        report = {"ok": True, "checked_narration": "minimax-clone",
                  "intent_sha256": "0" * 64, "gates": []}
        with mock.patch.object(gates, "ensure_inputs", return_value={}), \
                mock.patch.object(gates, "require", return_value=report), \
                mock.patch("produce_video.produce",
                           return_value={"state": "QC_PASSED"}) as producer, \
                redirect_stdout(io.StringIO()):
            code = make_content.main(["run", "--project", str(self.project)])
        self.assertEqual(code, 0)
        kwargs = producer.call_args.kwargs
        self.assertEqual(kwargs["narration_provider"], "minimax")
        self.assertEqual(kwargs["narration_voice"], "Chinese (Mandarin)_News_Anchor")
        self.assertEqual(kwargs["narration_model"], "speech-2.8-hd")
        self.assertTrue(kwargs["temporary_narration_voice"])
        self.assertEqual(kwargs["cost_budget_cny"], 1.5)

    def test_default_voice_stays_founder_primary_v1(self):
        with redirect_stdout(io.StringIO()):
            code = make_content.main([
                "answer", "--project", str(self.project),
            "--account", "x-superplay-future-intelligence",
            "--asset-policy", "local-free", "--avatar-intro", "no", "--avatar-outro", "no",
            "--narration", "minimax-clone",
            "--motion", "none", "--bgm", "none",
                "--reviewer", "Round 14 test", "--opinion", "unit fixture",
            ])
        self.assertEqual(code, 0)
        report = {"ok": True, "checked_narration": "minimax-clone",
                  "intent_sha256": "0" * 64, "gates": []}
        with mock.patch.object(gates, "ensure_inputs", return_value={}), \
                mock.patch.object(gates, "require", return_value=report), \
                mock.patch("produce_video.produce",
                           return_value={"state": "QC_PASSED"}) as producer, \
                redirect_stdout(io.StringIO()):
            code = make_content.main(["run", "--project", str(self.project)])
        self.assertEqual(code, 0)
        kwargs = producer.call_args.kwargs
        self.assertEqual(kwargs["narration_voice"], "founder_primary_v1")
        self.assertFalse(kwargs["temporary_narration_voice"])
        self.assertEqual(kwargs["cost_budget_cny"], 0.0)
        self.assertNotIn("narration_model", kwargs)


class RuntimeReadinessMinimaxTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name) / "round14"
        for rel, body in (("script/script.json", "{}"), ("sources/assets.json", "{}"),
                          ("script/claims.json", "{}")):
            _write(self.project / rel, body)
        _write(self.project / "project.yaml",
               "id: round14\naccount_slug: x-superplay-future-intelligence\n"
               "motion:\n  backend: none\n")
        self.intent = {"account_slug": "x-superplay-future-intelligence",
                       "narration": "minimax-clone", "temporary_narration_voice": True,
                       "narration_voice": "Chinese (Mandarin)_News_Anchor"}

    def tearDown(self):
        self.tmp.cleanup()

    def _readiness(self, *, transport: bool, credential_class: str):
        with mock.patch.object(gates, "_env_has", return_value=True), \
                mock.patch.object(gates, "_minimax_transport_present", return_value=transport), \
                mock.patch.object(gates, "_minimax_credential_class", return_value=credential_class), \
                mock.patch("contentops.media.asr_detector.probe_local_detector",
                           return_value={"available": False, "kind": None, "version": None,
                                         "detail": "fixture"}):
            return gates.runtime_readiness(self.project, self.intent, ROOT)

    def test_subscription_cli_ready_passes_and_records_the_provider(self):
        result = self._readiness(transport=True, credential_class="SUBSCRIPTION")
        self.assertTrue(result["ok"], result["problems"])
        record = result["minimax_narration"]
        self.assertEqual(record["credential_class"], "SUBSCRIPTION")
        self.assertTrue(record["transport_resolvable"])
        self.assertEqual(record["voice"], "Chinese (Mandarin)_News_Anchor")

    def test_missing_cli_transport_blocks(self):
        result = self._readiness(transport=False, credential_class="SUBSCRIPTION")
        self.assertFalse(result["ok"])
        self.assertTrue(any(p.startswith("MINIMAX_CLI_MISSING")
                            for p in result["problems"]), result["problems"])

    def test_payg_credential_blocks(self):
        result = self._readiness(transport=True, credential_class="PAYG")
        self.assertFalse(result["ok"])
        self.assertTrue(any(p.startswith("MINIMAX_CREDENTIAL_NOT_SUBSCRIPTION")
                            for p in result["problems"]), result["problems"])

    def test_absent_or_unknown_credential_blocks(self):
        for cls in ("ABSENT", "UNKNOWN"):
            result = self._readiness(transport=True, credential_class=cls)
            self.assertFalse(result["ok"], cls)
            self.assertTrue(any(p.startswith("MINIMAX_CREDENTIAL_NOT_SUBSCRIPTION")
                                for p in result["problems"]), result["problems"])

    def test_probe_is_boolean_on_this_host(self):
        self.assertIsInstance(gates._minimax_transport_present(ROOT), bool)
        self.assertIsInstance(gates._minimax_credential_class(ROOT), str)


class NarrationConcatTests(unittest.TestCase):
    def test_listing_uses_absolute_paths_for_relative_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            work = tmp / "work"
            work.mkdir()
            wavs = [tmp / "a.wav", tmp / "b.wav"]
            for wav in wavs:
                wav.write_bytes(b"RIFF")
            listing_text = {}

            def fake_hidden_run(argv, **kwargs):
                if "lavfi" in argv:
                    Path(argv[-1]).write_bytes(b"RIFF")
                    return SimpleNamespace(returncode=0, stdout="", stderr="")
                listing = Path(argv[argv.index("-i") + 1])
                listing_text["text"] = listing.read_text(encoding="utf-8")
                Path(argv[-1]).write_bytes(b"RIFF")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            cwd = os.getcwd()
            os.chdir(tmp)
            try:
                relative_wavs = [Path("a.wav"), Path("b.wav")]
                m5_narration_stage.concat_with_pauses(
                    relative_wavs, Path("out.wav"), Path("work"),
                    blocked_error=ValueError,
                    audio_sample_rate=lambda _path: 24000,
                    duration=lambda _path: 1.0,
                    hidden_run=fake_hidden_run,
                    silence_seconds=0.28,
                    pause_seconds=[0.3, 0.2],
                )
            finally:
                os.chdir(cwd)
            entries = [line[len("file '"):-1] for line in listing_text["text"].splitlines()]
            self.assertEqual(len(entries), 3)
            for entry in entries:
                self.assertTrue(Path(entry).is_absolute(), entry)

    def test_stage_narration_refuses_a_truncated_concat(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            script = {"lines": [{"id": "A", "narration": "第一句。"},
                                {"id": "B", "narration": "第二句。"}]}

            def fake_synthesize(lines, out_dir):
                out_dir.mkdir(parents=True, exist_ok=True)
                paths = []
                for line in lines:
                    path = out_dir / f"{line['id']}.wav"
                    path.write_bytes(b"RIFF")
                    paths.append(path)
                return paths

            def fake_concat(wavs, out_path, work, *, pause_seconds=None):
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(b"RIFF")
                # Two timed lines that need 4.0 s, but the file is only 1.0 s.
                return [{"start": 0.0, "duration": 2.0, "pause_after": 0.3},
                        {"start": 2.3, "duration": 1.7, "pause_after": 0.3}]

            def write_json(path, payload):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

            with self.assertRaises(ValueError) as ctx:
                m5_narration_stage.stage_narration(
                    project, script, provider="sapi",
                    blocked_error=ValueError, write_json=write_json,
                    sha256=lambda _path: "0" * 64, duration=lambda _path: 1.0,
                    synthesize_windows_fn=fake_synthesize,
                    concat_with_pauses_fn=fake_concat)
            self.assertIn("NARRATION_CONCAT_TRUNCATED", str(ctx.exception))


def _has_ffmpeg() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def _wav_tone(path: Path, seconds: float, rate: int = 16000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = int(rate * seconds)
    samples = array("h", (int(6000 * math.sin(2 * math.pi * 220.0 * i / rate))
                          for i in range(frames)))
    with wave.open(str(path), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(samples.tobytes())


@unittest.skipUnless(_has_ffmpeg(), "ffmpeg/ffprobe required")
class ComposeFrameExactTests(unittest.TestCase):
    def test_shot_durations_are_frame_exact_and_cover_the_last_cue(self):
        from contentops.workflow.m5_ffmpeg_compose import compose_project
        from process_utils import hidden_run

        local = ROOT / "projects" / "_local"
        local.mkdir(parents=True, exist_ok=True)
        temp = Path(tempfile.mkdtemp(prefix="r14compose-", dir=local))
        self.addCleanup(shutil.rmtree, temp, True)
        project = temp / "compose"
        (project / "script").mkdir(parents=True)
        (project / "assets" / "voice").mkdir(parents=True)
        clip = project / "assets" / "clip.mp4"
        proc = hidden_run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
             "testsrc2=size=320x568:rate=30:duration=2", "-c:v", "libx264",
             "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(clip)],
            check=False, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        audio = project / "assets" / "voice" / "narration.wav"
        # Longer than the 3.03 s picture so the mux -shortest never trims a frame.
        _wav_tone(audio, 3.5)
        storyboard = {
            "size": "320x568",
            "shots": [
                {"shot_id": f"s{i}", "duration": 1.01, "duration_s": 1.01,
                 "video": clip.relative_to(ROOT).as_posix(),
                 "source": clip.relative_to(ROOT).as_posix()}
                for i in range(3)
            ],
            "narration": audio.relative_to(ROOT).as_posix(),
        }
        _write(project / "script" / "storyboard.json", storyboard)
        result = compose_project(project, out_name="compose", repo_root=ROOT,
                                 hidden_run=hidden_run, blocked_error=ValueError)
        self.assertEqual(result["status"], "OK", result.get("reason"))
        final = project / "final" / "compose.mp4"
        probe = hidden_run(
            ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
             "-show_entries", "stream=nb_read_frames", "-of", "json", str(final)],
            check=False, timeout=120)
        frames = int(json.loads(probe.stdout)["streams"][0]["nb_read_frames"])
        # 3 x 1.01 s = 3.03 s -> round(3.03 * 30) = 91 frames. Rounding each
        # shot independently (30 frames each) used to end at 90 frames = 3.0 s,
        # short of the last cue.
        self.assertEqual(frames, 91)


class TransactionLongPathTests(unittest.TestCase):
    def test_extended_prefix_is_added_only_for_long_windows_paths(self):
        short = Path("C:/x/y")
        self.assertEqual(m5_transaction._extended(short), short)
        already = Path("\\\\?\\C:\\x")
        self.assertEqual(m5_transaction._extended(already), already)
        long_path = Path("C:/" + "/".join(["segment"] * 40) + "/file.txt")
        extended = m5_transaction._extended(long_path)
        if os.name == "nt":
            self.assertTrue(str(extended).startswith("\\\\?\\"), str(extended)[:20])
            self.assertTrue(str(extended).endswith("file.txt"))
        else:
            self.assertEqual(extended, long_path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
