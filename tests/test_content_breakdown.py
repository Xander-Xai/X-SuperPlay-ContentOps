"""Offline contract tests for 3-tier content breakdown (Issue #524 / OSS-06).

Every test uses synthetic offline fixtures and injected stubs only. No network
calls, paid APIs, real media files, or provider credentials are used.

Run: python tests/test_content_breakdown.py
"""

from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for item in (ROOT / "src", ROOT / "scripts"):
    if str(item) not in sys.path:
        sys.path.insert(0, str(item))

from contentops.media import content_breakdown  # noqa: E402
from process_utils import hidden_run, python_executable  # noqa: E402


def _assert_raises_value_error(fn, *, contains: str | None = None) -> ValueError:
    try:
        fn()
    except ValueError as exc:
        if contains is not None and contains not in str(exc):
            raise AssertionError(
                f"Expected ValueError containing {contains!r}, got {str(exc)!r}"
            ) from exc
        return exc
    raise AssertionError(f"Expected ValueError (contains={contains!r}), but no error was raised")


def test_subtitles_priority_skips_local_asr_and_ocr():
    srt = (
        "1\n"
        "00:00:00,000 --> 00:00:01,500\n"
        "Opening hook line\n"
        "\n"
        "2\n"
        "00:00:01,500 --> 00:00:03,250\n"
        "Second spoken cue\n"
    )
    local_asr_calls: list[int] = []
    ocr_calls: list[int] = []

    def local_asr_spy():
        local_asr_calls.append(1)
        return [{"start_ms": 0, "end_ms": 1000, "text": "should not run"}]

    def ocr_spy():
        ocr_calls.append(1)
        return [{"start_ms": 0, "end_ms": 1000, "text": "should not run"}]

    result = content_breakdown.build_content_breakdown(
        source_id="src-sub-1",
        language="en",
        duration_ms=4000,
        subtitles=srt,
        local_asr_fn=local_asr_spy,
        ocr_fn=ocr_spy,
    )

    assert result["schema"] == "contentops.content-breakdown/v1", result
    assert result["source_id"] == "src-sub-1", result
    assert result["language"] == "en", result
    assert result["duration_ms"] == 4000, result
    assert result["extraction_method"] == "subtitles", result
    assert local_asr_calls == [], f"local_asr_fn must not be called, got {local_asr_calls}"
    assert ocr_calls == [], f"ocr_fn must not be called, got {ocr_calls}"
    assert result["fallback_chain"]["subtitles"] == "used", result["fallback_chain"]
    assert result["fallback_chain"]["local_asr"] == "skipped", result["fallback_chain"]
    assert result["fallback_chain"]["ocr"] == "disabled", result["fallback_chain"]
    assert len(result["spoken_transcript"]) == 2, result["spoken_transcript"]
    assert result["spoken_transcript"][0]["start_ms"] == 0, result["spoken_transcript"][0]
    assert result["spoken_transcript"][0]["end_ms"] == 1500, result["spoken_transcript"][0]
    assert result["spoken_transcript"][0]["text"] == "Opening hook line", result["spoken_transcript"][0]
    assert result["spoken_transcript"][0]["method"] == "subtitles", result["spoken_transcript"][0]
    assert "provenance" in result["spoken_transcript"][0], result["spoken_transcript"][0]
    assert result["spoken_transcript"][1]["start_ms"] == 1500, result["spoken_transcript"][1]
    assert result["spoken_transcript"][1]["end_ms"] == 3250, result["spoken_transcript"][1]
    assert result["spoken_transcript"][1]["text"] == "Second spoken cue", result["spoken_transcript"][1]
    assert result["spoken_transcript"][1]["method"] == "subtitles", result["spoken_transcript"][1]
    assert "provenance" in result["spoken_transcript"][1], result["spoken_transcript"][1]
    assert result["on_screen_text"] == [], result["on_screen_text"]
    assert result["model_interpretation"] == [], result["model_interpretation"]
    assert isinstance(result["evidence"], list) and all(isinstance(e, dict) for e in result["evidence"])
    assert result["ocr_enabled"] is False, result
    assert result["online_asr_enabled"] is False, result
    assert result["network_called"] is False, result
    assert result["paid_api_called"] is False, result
    assert result["asr_backcheck_modified"] is False, result
    print("[ok] 1. subtitles priority skips local ASR and OCR")


def test_missing_subtitles_falls_back_to_local_asr_stub():
    asr_calls: list[int] = []
    ocr_calls: list[int] = []

    def local_asr_stub():
        asr_calls.append(1)
        return [
            {"start_ms": 0, "end_ms": 1200, "text": "第一句本地识别"},
            {"start_ms": 1200, "end_ms": 2400, "text": "第二句本地识别"},
        ]

    def ocr_spy():
        ocr_calls.append(1)
        return [{"start_ms": 0, "end_ms": 1000, "text": "should not run"}]

    result = content_breakdown.build_content_breakdown(
        source_id="src-asr-1",
        language="zh",
        duration_ms=3000,
        subtitles=None,
        local_asr_fn=local_asr_stub,
        ocr_fn=ocr_spy,
    )

    assert result["schema"] == "contentops.content-breakdown/v1", result
    assert asr_calls == [1], f"expected local_asr_fn once, got {asr_calls}"
    assert ocr_calls == [], f"ocr_fn must not be called when disabled, got {ocr_calls}"
    assert result["extraction_method"] == "local_asr", result
    assert result["fallback_chain"]["subtitles"] == "missing", result["fallback_chain"]
    assert result["fallback_chain"]["local_asr"] == "used", result["fallback_chain"]
    assert result["fallback_chain"]["ocr"] == "disabled", result["fallback_chain"]
    assert len(result["spoken_transcript"]) == 2, result["spoken_transcript"]
    for idx, (start_ms, end_ms, text) in enumerate(
        ((0, 1200, "第一句本地识别"), (1200, 2400, "第二句本地识别"))
    ):
        seg = result["spoken_transcript"][idx]
        assert seg["start_ms"] == start_ms, seg
        assert seg["end_ms"] == end_ms, seg
        assert seg["text"] == text, seg
        assert seg["method"] == "local_asr", seg
        assert "provenance" in seg, seg
    assert result["on_screen_text"] == [], result["on_screen_text"]
    assert result["online_asr_enabled"] is False, result
    assert result["network_called"] is False, result
    assert result["paid_api_called"] is False, result
    assert result["asr_backcheck_modified"] is False, result
    print("[ok] 2. missing subtitles falls back to local ASR stub")


def test_ocr_disabled_by_default_and_auth_required():
    ocr_calls: list[int] = []

    def ocr_spy():
        ocr_calls.append(1)
        return [{"start_ms": 0, "end_ms": 1000, "text": "unexpected ocr"}]

    default_result = content_breakdown.build_content_breakdown(
        source_id="src-none-1",
        ocr_fn=ocr_spy,
    )

    assert ocr_calls == [], f"ocr_fn must not be called by default, got {ocr_calls}"
    assert default_result["ocr_enabled"] is False, default_result
    assert default_result["extraction_method"] == "none", default_result
    assert default_result["fallback_chain"]["subtitles"] == "missing", default_result["fallback_chain"]
    assert default_result["fallback_chain"]["local_asr"] == "missing", default_result["fallback_chain"]
    assert default_result["fallback_chain"]["ocr"] == "disabled", default_result["fallback_chain"]
    assert default_result["spoken_transcript"] == [], default_result["spoken_transcript"]
    assert default_result["on_screen_text"] == [], default_result["on_screen_text"]
    assert isinstance(default_result["pending_verification"], list)
    assert len(default_result["pending_verification"]) >= 1, default_result["pending_verification"]
    assert any(
        token in item.lower()
        for item in default_result["pending_verification"]
        for token in ("no text", "not extracted", "empty", "none", "missing", "未提取", "无文本")
    ), default_result["pending_verification"]

    _assert_raises_value_error(
        lambda: content_breakdown.build_content_breakdown(
            source_id="src-ocr-unauth",
            ocr_enabled=True,
            ocr_authorized=False,
            ocr_fn=ocr_spy,
        ),
        contains="OCR_AUTHORIZATION_REQUIRED",
    )
    assert ocr_calls == [], f"unauthorized OCR must not call ocr_fn, got {ocr_calls}"
    print("[ok] 3. OCR disabled by default and authorization required")


def test_authorized_ocr_fallback_populates_on_screen_text_only():
    ocr_calls: list[int] = []

    def ocr_stub():
        ocr_calls.append(1)
        return [{"start_ms": 500, "end_ms": 2000, "text": "Slide Title: Offline Contract"}]

    result = content_breakdown.build_content_breakdown(
        source_id="src-ocr-auth",
        language="en",
        duration_ms=2500,
        ocr_enabled=True,
        ocr_authorized=True,
        ocr_fn=ocr_stub,
    )

    assert ocr_calls == [1], f"expected ocr_fn once, got {ocr_calls}"
    assert result["ocr_enabled"] is True, result
    assert result["extraction_method"] == "ocr", result
    assert result["fallback_chain"]["subtitles"] == "missing", result["fallback_chain"]
    assert result["fallback_chain"]["local_asr"] == "missing", result["fallback_chain"]
    assert result["fallback_chain"]["ocr"] == "used", result["fallback_chain"]
    assert result["spoken_transcript"] == [], result["spoken_transcript"]
    assert len(result["on_screen_text"]) == 1, result["on_screen_text"]
    seg = result["on_screen_text"][0]
    assert seg["start_ms"] == 500, seg
    assert seg["end_ms"] == 2000, seg
    assert seg["text"] == "Slide Title: Offline Contract", seg
    assert seg["method"] == "ocr", seg
    assert "provenance" in seg, seg
    assert result["online_asr_enabled"] is False, result
    assert result["network_called"] is False, result
    assert result["paid_api_called"] is False, result
    print("[ok] 4. authorized OCR fallback populates on_screen_text only")


def test_three_layers_kept_separate_with_advisory_interpretation():
    result = content_breakdown.build_content_breakdown(
        source_id="src-layers-1",
        language="en",
        duration_ms=2000,
        subtitles="1\n00:00:00,000 --> 00:00:01,500\nDirect quote\n",
        interpretations=[
            {"topic": "hook", "claim": "opening claim", "evidence_refs": ["seg-0"]},
            {
                "topic": "cta",
                "claim": "attempt override",
                "evidence_refs": ["seg-0"],
                "advisory_only": False,
                "needs_human_review": False,
            },
        ],
    )

    spoken = result["spoken_transcript"]
    on_screen = result["on_screen_text"]
    interp = result["model_interpretation"]

    assert spoken is not on_screen and spoken is not interp and on_screen is not interp
    assert len(spoken) == 1, spoken
    assert "topic" not in spoken[0] and "claim" not in spoken[0], spoken[0]
    assert on_screen == [], on_screen
    assert len(interp) == 2, interp

    assert interp[0]["topic"] == "hook", interp[0]
    assert interp[0]["claim"] == "opening claim", interp[0]
    assert interp[0]["evidence_refs"] == ["seg-0"], interp[0]
    for item in interp:
        assert item["advisory_only"] is True, item
        assert item["needs_human_review"] is True, item

    assert isinstance(result["pending_verification"], list)
    assert any(
        token in entry.lower()
        for entry in result["pending_verification"]
        for token in ("interpretation", "advisory", "review", "复核", "审阅", "解读")
    ), result["pending_verification"]
    print("[ok] 5. three layers kept separate with advisory interpretation")


def test_parse_srt_and_invalid_timecodes_rejected():
    srt = (
        "1\r\n"
        "00:00:01,005 --> 00:00:03,250\r\n"
        "First cue\r\n"
        "\r\n"
        "2\n"
        "01:02:03,456 --> 01:02:05,789\n"
        "Hour cue\n"
    )
    cues = content_breakdown.parse_srt(srt)
    assert len(cues) == 2, cues
    assert cues[0]["start_ms"] == 1005 and cues[0]["end_ms"] == 3250, cues[0]
    assert cues[0]["text"] == "First cue", cues[0]
    expected_hour_start = (1 * 3600 + 2 * 60 + 3) * 1000 + 456
    expected_hour_end = (1 * 3600 + 2 * 60 + 5) * 1000 + 789
    assert cues[1]["start_ms"] == expected_hour_start and cues[1]["end_ms"] == expected_hour_end, cues[1]
    assert cues[1]["text"] == "Hour cue", cues[1]

    # Invalid SRT cues rejected
    _assert_raises_value_error(
        lambda: content_breakdown.parse_srt("1\n00:00:05,000 --> 00:00:02,000\nbackwards\n")
    )
    _assert_raises_value_error(
        lambda: content_breakdown.parse_srt("1\n-00:00:01,000 --> 00:00:02,000\nnegative\n")
    )

    # Invalid structured subtitle segment timecodes rejected
    invalid_segments = [
        [{"start_ms": 500, "end_ms": 100, "text": "inverted"}],
        [{"start_ms": -10, "end_ms": 500, "text": "negative start"}],
        [{"start_ms": 0, "end_ms": -5, "text": "negative end"}],
        [{"start_ms": True, "end_ms": 500, "text": "bool start"}],
        [{"start_ms": 0, "end_ms": False, "text": "bool end"}],
    ]
    for bad in invalid_segments:
        _assert_raises_value_error(
            lambda segs=bad: content_breakdown.build_content_breakdown(subtitles=segs)
        )
    print("[ok] 6. parse_srt handles CRLF/LF/ms and rejects invalid timecodes")


def test_inputs_not_mutated_and_format_breakdown():
    subtitles_input = [{"start_ms": 0, "end_ms": 1000, "text": "Hello"}]
    interpretations_input = [
        {"topic": "value", "claim": "test claim", "evidence_refs": ["seg-0"]}
    ]
    subtitles_before = copy.deepcopy(subtitles_input)
    interpretations_before = copy.deepcopy(interpretations_input)

    breakdown = content_breakdown.build_content_breakdown(
        source_id="src-fmt-1",
        language="en",
        duration_ms=1500,
        subtitles=subtitles_input,
        interpretations=interpretations_input,
    )

    assert subtitles_input == subtitles_before, subtitles_input
    assert interpretations_input == interpretations_before, interpretations_input

    # Post-call caller mutation must not bleed into breakdown
    subtitles_input[0]["text"] = "caller-edited"
    interpretations_input[0]["evidence_refs"].append("seg-99")
    assert breakdown["spoken_transcript"][0]["text"] == "Hello", breakdown["spoken_transcript"]
    assert breakdown["model_interpretation"][0]["evidence_refs"] == ["seg-0"], (
        breakdown["model_interpretation"]
    )

    rendered = content_breakdown.format_breakdown(breakdown)
    assert isinstance(rendered, str) and rendered.strip() != "", rendered
    for token in (
        "contentops.content-breakdown/v1",
        "spoken_transcript",
        "on_screen_text",
        "model_interpretation",
        "pending_verification",
    ):
        assert token in rendered, f"missing {token!r} in formatted breakdown:\n{rendered}"
    print("[ok] 7. inputs not mutated and format_breakdown renders required sections")


def test_segments_from_asr_local_real_shape_and_legacy_seconds():
    def asr_local_shaped_stub() -> list[dict]:
        # Mirrors the real src/contentops/media/asr_local.py parse_output()
        # segment shape: strict int millisecond offsets plus text.
        return [
            {"start_ms": 0, "end_ms": 1200, "text": "第一句真实结构本地识别"},
            {"start_ms": 1200, "end_ms": 2600, "text": "第二句真实结构本地识别"},
        ]

    raw_real = asr_local_shaped_stub()
    before_real = copy.deepcopy(raw_real)
    converted_real = content_breakdown.segments_from_asr_local(raw_real)
    assert raw_real == before_real, "segments_from_asr_local must not mutate inputs"
    assert converted_real == [
        {"start_ms": 0, "end_ms": 1200, "text": "第一句真实结构本地识别"},
        {"start_ms": 1200, "end_ms": 2600, "text": "第二句真实结构本地识别"},
    ], converted_real

    result = content_breakdown.build_content_breakdown(
        source_id="src-real-asr",
        language="zh",
        duration_ms=3000,
        local_asr_fn=asr_local_shaped_stub,
    )
    assert result["schema"] == "contentops.content-breakdown/v1", result
    assert result["extraction_method"] == "local_asr", result
    assert result["fallback_chain"]["local_asr"] == "used", result["fallback_chain"]
    assert len(result["spoken_transcript"]) == 2, result["spoken_transcript"]
    for idx, (start_ms, end_ms, text) in enumerate(
        ((0, 1200, "第一句真实结构本地识别"), (1200, 2600, "第二句真实结构本地识别"))
    ):
        seg = result["spoken_transcript"][idx]
        assert seg["start_ms"] == start_ms, seg
        assert seg["end_ms"] == end_ms, seg
        assert seg["text"] == text, seg
        assert seg["method"] == "local_asr", seg
        assert seg["provenance"] == "local_asr", seg
    assert result["network_called"] is False, result
    assert result["online_asr_enabled"] is False, result
    assert result["paid_api_called"] is False, result
    assert result["asr_backcheck_modified"] is False, result

    legacy = [
        {"start": 0, "end": 1.5, "text": "legacy one"},
        {"start": 1.5, "end": 2.25, "text": "legacy two"},
    ]
    before_legacy = copy.deepcopy(legacy)
    converted_legacy = content_breakdown.segments_from_asr_local(legacy)
    assert legacy == before_legacy, "legacy inputs must not be mutated"
    assert converted_legacy == [
        {"start_ms": 0, "end_ms": 1500, "text": "legacy one"},
        {"start_ms": 1500, "end_ms": 2250, "text": "legacy two"},
    ], converted_legacy
    legacy_result = content_breakdown.build_content_breakdown(
        source_id="src-legacy-asr",
        language="en",
        local_asr_fn=lambda: legacy,
    )
    assert legacy_result["extraction_method"] == "local_asr", legacy_result
    assert legacy_result["spoken_transcript"][0]["end_ms"] == 1500, legacy_result["spoken_transcript"]
    assert legacy_result["spoken_transcript"][1]["start_ms"] == 1500, legacy_result["spoken_transcript"]
    print("[ok] 8. asr_local-shaped segments and legacy seconds pass through")


def test_segments_from_asr_local_rejects_invalid_shapes():
    invalid_shapes = [
        "not-a-list",
        [{"start_ms": 0, "end_ms": 100}],
        [{"start_ms": 0, "end_ms": 100, "text": 123}],
        [{"start_ms": True, "end_ms": 100, "text": "bool start"}],
        [{"start_ms": 0, "end_ms": False, "text": "bool end"}],
        [{"start_ms": -1, "end_ms": 100, "text": "negative start"}],
        [{"start_ms": 0, "end_ms": -1, "text": "negative end"}],
        [{"start_ms": 100, "end_ms": 50, "text": "inverted"}],
        [{"start_ms": 1.5, "end_ms": 100, "text": "float start"}],
        [{"start_ms": 0, "end_ms": 100.0, "text": "float end"}],
        [{"start_ms": "0", "end_ms": 100, "text": "string start"}],
        [{"start_ms": 0, "end": 1.0, "text": "mixed ms and legacy"}],
        [{"start": 0, "end_ms": 100, "text": "mixed legacy and ms"}],
        [{"start_ms": 0, "text": "missing end_ms"}],
        [{"start": 0, "text": "missing legacy end"}],
        [{"end": 1.0, "text": "missing legacy start"}],
        ["not-a-dict"],
        [{"start": 0, "end": float("nan"), "text": "nan end"}],
        [{"start": 0, "end": float("inf"), "text": "inf end"}],
        [{"start": 0, "end": 1e308, "text": "overflow end"}],
        [{"start": 0, "end": 10 ** 400, "text": "overflow int end"}],
    ]
    for bad in invalid_shapes:
        _assert_raises_value_error(
            lambda shape=bad: content_breakdown.segments_from_asr_local(shape)
        )
    print("[ok] 9. segments_from_asr_local rejects invalid and mixed shapes")


def test_cli_asr_segments_runs_local_asr_offline_and_rejects_malformed():
    script = str(ROOT / "scripts" / "content_breakdown.py")
    segments = [
        {"start_ms": 0, "end_ms": 1100, "text": "CLI 本地识别一"},
        {"start_ms": 1100, "end_ms": 2300, "text": "CLI 本地识别二"},
    ]
    with tempfile.TemporaryDirectory(prefix="content-breakdown-cli-") as tmp:
        tmp_path = Path(tmp)
        asr_path = tmp_path / "asr-segments.json"
        asr_path.write_text(
            json.dumps(segments, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        before = asr_path.read_bytes()
        proc = hidden_run(
            [
                python_executable(),
                script,
                "--asr-segments",
                str(asr_path),
                "--source-id",
                "src-cli-asr",
                "--language",
                "zh",
                "--duration-ms",
                "2500",
                "--json",
            ],
            cwd=str(ROOT),
            timeout=120,
        )
        assert proc.returncode == 0, (proc.stdout, proc.stderr)
        assert asr_path.read_bytes() == before, "CLI must not modify the ASR input file"
        data = json.loads(proc.stdout)
        assert data["schema"] == "contentops.content-breakdown/v1", data
        assert data["source_id"] == "src-cli-asr", data
        assert data["language"] == "zh", data
        assert data["duration_ms"] == 2500, data
        assert data["extraction_method"] == "local_asr", data
        assert data["fallback_chain"]["subtitles"] == "missing", data["fallback_chain"]
        assert data["fallback_chain"]["local_asr"] == "used", data["fallback_chain"]
        assert data["fallback_chain"]["ocr"] == "disabled", data["fallback_chain"]
        assert len(data["spoken_transcript"]) == 2, data["spoken_transcript"]
        for idx, (start_ms, end_ms, text) in enumerate(
            ((0, 1100, "CLI 本地识别一"), (1100, 2300, "CLI 本地识别二"))
        ):
            seg = data["spoken_transcript"][idx]
            assert seg["start_ms"] == start_ms, seg
            assert seg["end_ms"] == end_ms, seg
            assert seg["text"] == text, seg
            assert seg["method"] == "local_asr", seg
            assert seg["provenance"] == "local_asr", seg
        assert data["network_called"] is False, data
        assert data["online_asr_enabled"] is False, data
        assert data["paid_api_called"] is False, data
        assert data["ocr_enabled"] is False, data
        assert str(tmp_path) not in proc.stdout, proc.stdout

        bad_payloads = {
            "object_root": json.dumps({"segments": segments}),
            "nan": (
                '[{"start_ms": 0, "end_ms": 100, "text": "x"},'
                ' {"start_ms": NaN, "end_ms": 200, "text": "y"}]'
            ),
            "duplicate_keys": (
                '[{"start_ms": 0, "start_ms": 10, "end_ms": 100, "text": "x"}]'
            ),
            "invalid_segment": json.dumps(
                [{"start_ms": True, "end_ms": 100, "text": "bool"}]
            ),
            "overflow_legacy": '[{"start": 0, "end": 1e308, "text": "x"}]',
            "not_json": "{not valid",
        }
        for label, payload in bad_payloads.items():
            bad_path = tmp_path / f"bad-{label}.json"
            bad_path.write_text(payload, encoding="utf-8")
            bad_proc = hidden_run(
                [
                    python_executable(),
                    script,
                    "--asr-segments",
                    str(bad_path),
                    "--json",
                ],
                cwd=str(ROOT),
                timeout=120,
            )
            assert bad_proc.returncode == 2, (
                label,
                bad_proc.returncode,
                bad_proc.stdout,
                bad_proc.stderr,
            )
            assert bad_proc.stderr.strip().startswith("error:"), (label, bad_proc.stderr)
            assert "Traceback" not in bad_proc.stderr, (label, bad_proc.stderr)
            assert str(tmp_path) not in bad_proc.stderr, (label, bad_proc.stderr)
            assert str(tmp_path) not in bad_proc.stdout, (label, bad_proc.stdout)
            assert script not in bad_proc.stderr, (label, bad_proc.stderr)
            assert str(ROOT / "scripts") not in bad_proc.stderr, (label, bad_proc.stderr)
            assert "bad-" not in bad_proc.stderr, (label, bad_proc.stderr)

        missing_path = tmp_path / "missing-asr.json"
        missing_proc = hidden_run(
            [
                python_executable(),
                script,
                "--asr-segments",
                str(missing_path),
                "--json",
            ],
            cwd=str(ROOT),
            timeout=120,
        )
        assert missing_proc.returncode == 2, (missing_proc.stdout, missing_proc.stderr)
        assert "Traceback" not in missing_proc.stderr, missing_proc.stderr
        assert str(tmp_path) not in missing_proc.stderr, missing_proc.stderr
        assert "missing-asr" not in missing_proc.stderr, missing_proc.stderr

        dir_proc = hidden_run(
            [
                python_executable(),
                script,
                "--asr-segments",
                str(tmp_path),
                "--json",
            ],
            cwd=str(ROOT),
            timeout=120,
        )
        assert dir_proc.returncode == 2, (dir_proc.stdout, dir_proc.stderr)
        assert "Traceback" not in dir_proc.stderr, dir_proc.stderr
        assert str(tmp_path) not in dir_proc.stderr, dir_proc.stderr
    print("[ok] 10. CLI --asr-segments uses local_asr offline and rejects malformed input")


def test_cli_asr_segments_rejects_symlink_and_oversize():
    script = str(ROOT / "scripts" / "content_breakdown.py")
    with tempfile.TemporaryDirectory(prefix="content-breakdown-cli-limit-") as tmp:
        tmp_path = Path(tmp)
        real_path = tmp_path / "valid-asr.json"
        real_path.write_text(
            json.dumps([{"start_ms": 0, "end_ms": 100, "text": "ok"}]),
            encoding="utf-8",
        )
        link_path = tmp_path / "link-asr.json"
        os.symlink(real_path, link_path)
        link_proc = hidden_run(
            [
                python_executable(),
                script,
                "--asr-segments",
                str(link_path),
                "--json",
            ],
            cwd=str(ROOT),
            timeout=120,
        )
        assert link_proc.returncode == 2, (link_proc.stdout, link_proc.stderr)
        assert link_proc.stderr.strip().startswith("error:"), link_proc.stderr
        assert "symlink" in link_proc.stderr.lower(), link_proc.stderr
        assert "Traceback" not in link_proc.stderr, link_proc.stderr
        assert str(tmp_path) not in link_proc.stderr, link_proc.stderr
        assert script not in link_proc.stderr, link_proc.stderr

        big_path = tmp_path / "oversize-asr.json"
        with big_path.open("wb") as handle:
            handle.truncate(10 * 1024 * 1024 + 1)
        big_proc = hidden_run(
            [
                python_executable(),
                script,
                "--asr-segments",
                str(big_path),
                "--json",
            ],
            cwd=str(ROOT),
            timeout=120,
        )
        assert big_proc.returncode == 2, (big_proc.stdout, big_proc.stderr)
        assert big_proc.stderr.strip().startswith("error:"), big_proc.stderr
        assert "10 MB" in big_proc.stderr, big_proc.stderr
        assert "Traceback" not in big_proc.stderr, big_proc.stderr
        assert str(tmp_path) not in big_proc.stderr, big_proc.stderr
        assert script not in big_proc.stderr, big_proc.stderr
    print("[ok] 11. CLI --asr-segments rejects symlink and oversize input files")

TESTS = [
    test_subtitles_priority_skips_local_asr_and_ocr,
    test_missing_subtitles_falls_back_to_local_asr_stub,
    test_ocr_disabled_by_default_and_auth_required,
    test_authorized_ocr_fallback_populates_on_screen_text_only,
    test_three_layers_kept_separate_with_advisory_interpretation,
    test_parse_srt_and_invalid_timecodes_rejected,
    test_inputs_not_mutated_and_format_breakdown,
    test_segments_from_asr_local_real_shape_and_legacy_seconds,
    test_segments_from_asr_local_rejects_invalid_shapes,
    test_cli_asr_segments_runs_local_asr_offline_and_rejects_malformed,
    test_cli_asr_segments_rejects_symlink_and_oversize,
]


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, "content breakdown")


if __name__ == "__main__":
    sys.exit(main())
