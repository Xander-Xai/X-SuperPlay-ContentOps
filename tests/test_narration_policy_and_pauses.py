#!/usr/bin/env python3
"""Variable narration pauses and narration/motion/preflight policy gates.

Covers:
- per-line pause computation from closing punctuation with clamping;
- concat_with_pauses accepting per-line pauses and recording them next to the
  measured start/duration (legacy uniform ``silence_seconds`` still works);
- SAPI refused for account-bound projects while non-account diagnostics keep it;
- MOTION_CHOICES (and the make_content CLI) accepting the clip backends the
  motion stage already dispatches;
- preflight blocking an enabled media-use stage when its verified runtime is
  unavailable, before any expensive stage runs.

Offline: ffmpeg, TTS and the media-use runtime are stubbed; no network and no
real project is touched.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import make_content  # noqa: E402
import m5_production  # noqa: E402
import production_gates as gates  # noqa: E402
from contentops.workflow import m5_narration_stage, m5_preflight  # noqa: E402
from contentops.media import animation_backend  # noqa: E402


def test_pause_seconds_depend_on_closing_punctuation():
    pause = m5_narration_stage.pause_seconds_for_text
    assert pause("plain line") == 0.18
    assert pause("plain line\n") == 0.18
    for text in ("句子。", "完成！", "真的？", "Done.", "Really?", "Stop!"):
        assert pause(text) == 0.30, (text, pause(text))
    for text in ("一句话，", "clause,", "分号；", "semi;", "冒号：", "colon:"):
        assert pause(text) == 0.24, (text, pause(text))
    assert pause("  句子。  ") == 0.30
    assert pause(None) == 0.18


def test_pause_seconds_are_clamped_to_the_configured_range():
    pause = m5_narration_stage.pause_seconds_for_text
    with mock.patch.object(m5_narration_stage, "PAUSE_DEFAULT_SECONDS", 0.01), \
            mock.patch.object(m5_narration_stage, "PAUSE_SENTENCE_BONUS_SECONDS", 0.0), \
            mock.patch.object(m5_narration_stage, "PAUSE_CLAUSE_BONUS_SECONDS", 0.0):
        assert pause("plain") == 0.15
    with mock.patch.object(m5_narration_stage, "PAUSE_DEFAULT_SECONDS", 0.90):
        assert pause("plain") == 0.45
        assert pause("句子。") == 0.45


def _concat_fixture(tmp: Path, durations):
    wavs = []
    for index in range(len(durations)):
        wav = tmp / f"line-{index}.wav"
        wav.write_bytes(b"RIFF")
        wavs.append(wav)
    durations_by_name = {wav.name: value for wav, value in zip(wavs, durations)}
    lavfi_durations = {}
    listing_text = {}
    calls = []

    def hidden_run(argv, timeout=0, **_kwargs):
        calls.append(list(argv))
        if "lavfi" in argv:
            text = argv[argv.index("-t") + 1]
            out = argv[-1]
            lavfi_durations[Path(out).name] = float(text)
            Path(out).write_bytes(b"RIFF")
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        listing = Path(argv[argv.index("-i") + 1])
        listing_text["text"] = listing.read_text(encoding="utf-8")
        Path(argv[-1]).write_bytes(b"RIFF")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    return wavs, durations_by_name, lavfi_durations, listing_text, hidden_run


def test_concat_with_variable_pauses_records_pauses_and_expected_total():
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        work = tmp / "work"
        work.mkdir()
        out = tmp / "narration.wav"
        durations = [1.0, 0.5, 0.75]
        wavs, durations_by_name, lavfi_durations, listing_text, hidden_run = _concat_fixture(
            tmp, durations)
        pauses = [0.30, 0.18, 0.24]  # last value is recorded but not inserted
        timings = m5_narration_stage.concat_with_pauses(
            wavs, out, work,
            blocked_error=ValueError,
            audio_sample_rate=lambda _path: 24000,
            duration=lambda path: {"1.0": 1.0, "0.5": 0.5, "0.75": 0.75}[
                str(durations_by_name[path.name])],
            hidden_run=hidden_run,
            silence_seconds=0.28,
            pause_seconds=pauses,
        )
        assert timings == [
            {"start": 0.0, "duration": 1.0, "pause_after": 0.3},
            {"start": 1.3, "duration": 0.5, "pause_after": 0.18},
            {"start": 1.98, "duration": 0.75, "pause_after": 0.24},
        ], timings
        assert out.is_file()
        # Per-pause silence files were built as needed; the unused trailing
        # pause creates no silence file.
        assert (work / "silence-0.300.wav").is_file()
        assert (work / "silence-0.180.wav").is_file()
        assert not (work / "silence-0.240.wav").exists()
        assert not (work / "silence.wav").exists()
        assert lavfi_durations == {"silence-0.300.wav": 0.3, "silence-0.180.wav": 0.18}

        # The concat listing order mirrors the computed clock.
        listing = listing_text["text"].splitlines()
        assert listing == [
            f"file '{wavs[0].as_posix()}'",
            f"file '{(work / 'silence-0.300.wav').as_posix()}'",
            f"file '{wavs[1].as_posix()}'",
            f"file '{(work / 'silence-0.180.wav').as_posix()}'",
            f"file '{wavs[2].as_posix()}'",
        ], listing
        total_from_listing = 0.0
        for line in listing:
            name = Path(line[len("file '"):-1]).name
            total_from_listing += (lavfi_durations[name] if name in lavfi_durations
                                   else {"line-0.wav": 1.0, "line-1.wav": 0.5,
                                         "line-2.wav": 0.75}[name])
        expected_total = sum(durations) + sum(pauses[:-1])
        assert abs(total_from_listing - expected_total) < 1e-9, (
            total_from_listing, expected_total)
        assert timings[-1]["start"] + timings[-1]["duration"] == round(expected_total, 3)


def test_concat_with_uniform_silence_keeps_legacy_timing_shape():
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        work = tmp / "work"
        work.mkdir()
        out = tmp / "narration.wav"
        wavs, durations_by_name, _lavfi, listing_text, hidden_run = _concat_fixture(
            tmp, [1.0, 0.5])
        timings = m5_narration_stage.concat_with_pauses(
            wavs, out, work,
            blocked_error=ValueError,
            audio_sample_rate=lambda _path: 24000,
            duration=lambda path: (1.0 if path.name == "line-0.wav" else 0.5),
            hidden_run=hidden_run,
            silence_seconds=0.28,
        )
        assert timings == [
            {"start": 0.0, "duration": 1.0},
            {"start": 1.28, "duration": 0.5},
        ], timings
        assert (work / "silence.wav").is_file()
        assert "silence.wav" in listing_text["text"]


def test_concat_refuses_a_pause_list_that_does_not_match_the_lines():
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        work = tmp / "work"
        work.mkdir()
        wavs = [tmp / "a.wav", tmp / "b.wav"]
        for wav in wavs:
            wav.write_bytes(b"RIFF")
        try:
            m5_narration_stage.concat_with_pauses(
                wavs, tmp / "out.wav", work,
                blocked_error=ValueError,
                audio_sample_rate=lambda _path: 24000,
                duration=lambda _path: 1.0,
                hidden_run=lambda *_a, **_k: None,
                silence_seconds=0.28,
                pause_seconds=[0.2],
            )
        except ValueError as exc:
            assert "NARRATION_PAUSE_INVALID" in str(exc), exc
        else:
            raise AssertionError("a mismatched pause list must be refused")


def test_narration_stage_passes_computed_pauses_to_concat():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        script = {"lines": [
            {"id": "A", "narration": "第一句。"},
            {"id": "B", "narration": "第二句，" },
            {"id": "C", "narration": "第三句"}]}
        seen = {}

        def fake_synthesize(lines, out_dir):
            out_dir.mkdir(parents=True, exist_ok=True)
            paths = []
            for line in lines:
                path = out_dir / f"{line['id']}.wav"
                path.write_bytes(b"RIFF")
                paths.append(path)
            return paths

        def fake_concat(wavs, out_path, work, *, pause_seconds=None):
            seen["pauses"] = list(pause_seconds)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(b"RIFF")
            return [{"start": 0.0, "duration": 1.0, "pause_after": pause_seconds[0]},
                    {"start": 1.3, "duration": 1.0, "pause_after": pause_seconds[1]},
                    {"start": 2.54, "duration": 1.0, "pause_after": pause_seconds[2]}]

        def write_json(path, payload):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

        payload = m5_narration_stage.stage_narration(
            project, script, provider="sapi",
            blocked_error=ValueError, write_json=write_json,
            sha256=lambda _path: "0" * 64, duration=lambda _path: 3.54,
            synthesize_windows_fn=fake_synthesize,
            concat_with_pauses_fn=fake_concat)
        assert seen["pauses"] == [0.30, 0.24, 0.18], seen
        assert [row["pause_after"] for row in payload["lines"]] == [0.30, 0.24, 0.18]
        assert [row["duration"] for row in payload["lines"]] == [1.0, 1.0, 1.0]


def test_sapi_is_refused_for_account_bound_projects():
    for config in ({"account_slug": "x-superplay-1024"},
                   {"account_id": "x-superplay-future-intelligence"}):
        try:
            m5_production.effective_narration_provider(config, "sapi")
        except m5_production.M5Blocked as exc:
            assert "NARRATION_PROVIDER_REQUIRED" in str(exc), exc
        else:
            raise AssertionError("account-bound sapi must be refused")
    # Declared sapi in project.yaml is refused too.
    try:
        m5_production.effective_narration_provider(
            {"account_slug": "x-superplay-1024", "narration": {"provider": "sapi"}})
    except m5_production.M5Blocked as exc:
        assert "NARRATION_PROVIDER_REQUIRED" in str(exc), exc
    else:
        raise AssertionError("declared sapi on an account project must be refused")
    # A real provider on the same account project is fine.
    assert m5_production.effective_narration_provider(
        {"account_slug": "x-superplay-1024"}, "minimax") == "minimax"


def test_sapi_still_works_for_non_account_diagnostic_projects():
    assert m5_production.effective_narration_provider({"id": "demo"}, "sapi") == "sapi"
    assert m5_production.effective_narration_provider({"id": "demo"}) == "sapi"


def test_production_gate_refuses_sapi_for_account_intent_and_names_the_fix():
    try:
        gates.require_narration_provider(
            {"account_slug": "x-superplay-1024", "narration": "sapi"})
    except gates.GateError as exc:
        assert exc.code == "NARRATION_SAPI_DIAGNOSTIC_ONLY", exc.code
        assert "--narration minimax-clone" in exc.detail, exc.detail
        assert "answer" in exc.detail, exc.detail
    else:
        raise AssertionError("account-bound sapi intent must be refused")
    # Non-account intent, and real providers, pass untouched.
    assert gates.require_narration_provider({"narration": "sapi"}) is None
    assert gates.require_narration_provider(
        {"account_slug": "x-superplay-1024", "narration": "minimax-clone"}) is None


def test_motion_choices_include_the_clip_backends_the_stage_supports():
    for backend in ("remotion", "manim", "motion-canvas"):
        assert backend in animation_backend.CLIP_BACKENDS, backend
        assert backend in gates.MOTION_CHOICES, gates.MOTION_CHOICES
    args = make_content.build_parser().parse_args(
        ["answer", "--project", "projects/x", "--motion", "remotion"])
    assert args.motion == "remotion"
    args = make_content.build_parser().parse_args(
        ["answer", "--project", "projects/x", "--motion", "manim"])
    assert args.motion == "manim"

    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp) / "clip-intent"
        project.mkdir()
        intent = gates.write_intent(
            project, account="explorer", asset_policy="supplement",
            avatar_intro="no", avatar_outro="no", avatar_quota_budget=None,
            narration="minimax-clone", motion_backend="remotion",
            reviewer="Fixture Reviewer", opinion="fixture intent", root=ROOT)
        assert intent["motion_backend"] == "remotion"


def _preflight_repo(tmp: Path, *, media_use_enabled: bool) -> tuple[Path, Path]:
    repo = tmp / "repo"
    (repo / "scripts").mkdir(parents=True)
    (repo / "scripts" / "qc_visual.py").write_text("# qc\n", encoding="utf-8")
    project = tmp / "project"
    project.mkdir()
    media_block = ""
    if media_use_enabled:
        media_block = (
            "media_use:\n"
            "  enabled: true\n"
            "  mode: local-only\n"
            "  requests:\n"
            "    - id: bed\n"
            "      kind: bgm\n"
            "      intent: bed\n")
    (project / "project.yaml").write_text(
        "id: preflight-media-use\n"
        "motion:\n"
        "  backend: none\n" + media_block, encoding="utf-8")
    return repo, project


def test_preflight_blocks_enabled_media_use_when_runtime_is_unavailable():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        repo, project = _preflight_repo(tmp, media_use_enabled=True)
        missing_lock = tmp / "missing-runtime-lock.json"
        preflight = m5_preflight.evaluate_preflight(
            repo, project=project,
            resolve_easel=lambda: {"status": "OK", "engine_id": "v0.3.0"},
            environ={"HUASHU_ART_MOTION_ROOT": str(tmp / "absent-huashu"),
                     "CONTENTOPS_MEDIA_USE_RUNTIME_LOCK": str(missing_lock)})
        assert preflight["state"] == "BLOCKED", preflight
        assert any(problem.startswith("MEDIA_USE_RUNTIME_UNAVAILABLE")
                   for problem in preflight["problems"]), preflight["problems"]
        check = preflight["checks"]["media_use_runtime"]
        assert check["state"] == "BLOCKED", check
        assert check["runtime_state"] == "RUNTIME_MISSING", check
        assert "media_use_runtime.py" in check["repair"], check
        assert "CONTENTOPS_MEDIA_USE_RUNTIME_LOCK" in check["repair"], check
        # The receipt never records absolute host paths.
        assert str(tmp) not in json.dumps(preflight, ensure_ascii=False)


def test_preflight_skips_media_use_check_when_disabled():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        repo, project = _preflight_repo(tmp, media_use_enabled=False)
        preflight = m5_preflight.evaluate_preflight(
            repo, project=project,
            resolve_easel=lambda: {"status": "OK", "engine_id": "v0.3.0"},
            environ={"HUASHU_ART_MOTION_ROOT": str(tmp / "absent-huashu"),
                     "CONTENTOPS_MEDIA_USE_RUNTIME_LOCK": str(tmp / "missing.lock")})
        assert preflight["state"] == "READY", preflight
        assert not any(problem.startswith("MEDIA_USE_RUNTIME_UNAVAILABLE")
                       for problem in preflight["problems"]), preflight["problems"]
        assert preflight["checks"]["media_use_runtime"]["state"] == "DISABLED"


TESTS = [
    test_pause_seconds_depend_on_closing_punctuation,
    test_pause_seconds_are_clamped_to_the_configured_range,
    test_concat_with_variable_pauses_records_pauses_and_expected_total,
    test_concat_with_uniform_silence_keeps_legacy_timing_shape,
    test_concat_refuses_a_pause_list_that_does_not_match_the_lines,
    test_narration_stage_passes_computed_pauses_to_concat,
    test_sapi_is_refused_for_account_bound_projects,
    test_sapi_still_works_for_non_account_diagnostic_projects,
    test_production_gate_refuses_sapi_for_account_intent_and_names_the_fix,
    test_motion_choices_include_the_clip_backends_the_stage_supports,
    test_preflight_blocks_enabled_media_use_when_runtime_is_unavailable,
    test_preflight_skips_media_use_check_when_disabled,
]


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, "narration policy and pauses")


if __name__ == "__main__":
    sys.exit(main())
