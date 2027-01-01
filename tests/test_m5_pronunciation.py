"""Cue-level pronunciation review gate and local override (Issue #291).

Offline contract tests only: synthetic silence WAVs, temporary projects and
fake HUMAN_LISTENING declarations. No synthesis, provider call, ASR or real
listening happens here, and no test asserts that a voice actually sounds right.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import sys
import tempfile
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


def _raises(exc, fn, *args, **kwargs) -> str:
    try:
        fn(*args, **kwargs)
    except exc as error:
        return str(error)
    raise AssertionError(f"expected {exc.__name__} from {getattr(fn, '__name__', fn)}")


def _script():
    return {"schema": "contentops.m5-script/v1", "lines": [
        {"id": "l1", "narration": "只切这一行。", "caption": "只切这一行",
         "pronunciation": [{"anchor": "这一行", "reading": "zhè yì háng",
                            "reason": "矩阵的行"}]},
        {"id": "l2", "narration": "行走。", "caption": "行走",
         "pronunciation": [{"anchor": "行走", "reading": "xíng zǒu"}]},
    ]}


def _timings():
    return [{"line_id": "l1", "start": 0.0, "duration": 1.0},
            {"line_id": "l2", "start": 1.2, "duration": 1.0}]


def _text(script: dict) -> str:
    return "\n".join(line["narration"] for line in script["lines"])


def _write_wav(path: Path, seconds: float = 2.2, marker: int = 0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = int(round(seconds * 8000))
    sample = marker.to_bytes(2, "little")
    with wave.open(str(path), "wb") as handle:
        handle.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        handle.writeframes(sample * frames)
    return path


def test_pronunciation_plan_is_per_cue_and_rejects_unsafe_anchors():
    from contentops.workflow import m5_pronunciation as pron

    script = _script()
    original = copy.deepcopy(script)
    planned = pron.plan(script, require_all=True)
    assert planned["state"] == "NEEDS_HUMAN_LISTENING"
    assert planned["requires_listening"] is True
    assert len(planned["plan_sha256"]) == 64
    assert [row["cue_id"] for row in planned["cues"]] == ["l1", "l2"]
    assert (planned["cues"][0]["rules"][0]["reading"]
            != planned["cues"][1]["rules"][0]["reading"])
    # No global substitution: the script text and captions are untouched.
    assert script == original
    assert script["lines"][1]["narration"] == "行走。"

    # The same anchor string in another cue is a separate reading, never a
    # global dictionary replacement across the film.
    shared = {"lines": [
        {"id": "l1", "narration": "这一行",
         "pronunciation": [{"anchor": "这一行", "reading": "zhè yì háng"}]},
        {"id": "l2", "narration": "这一行",
         "pronunciation": [{"anchor": "这一行", "reading": "zhè yì xíng"}]},
    ]}
    readings = [row["rules"][0]["reading"]
                for row in pron.plan(shared, require_all=True)["cues"]]
    assert readings == ["zhè yì háng", "zhè yì xíng"]
    assert [line["narration"] for line in shared["lines"]] == ["这一行", "这一行"]

    bad = copy.deepcopy(script)
    bad["lines"][0]["narration"] = "这一行这一行。"
    assert "PRONUNCIATION_ANCHOR_NOT_UNIQUE" in _raises(ValueError, pron.plan, bad)
    bad = copy.deepcopy(script)
    bad["lines"][0]["pronunciation"][0]["anchor"] = "不在这句"
    assert "PRONUNCIATION_ANCHOR_NOT_UNIQUE" in _raises(ValueError, pron.plan, bad)
    bad = copy.deepcopy(script)
    bad["lines"][0]["pronunciation"].append({"anchor": "一行", "reading": "yì háng"})
    assert "PRONUNCIATION_ANCHORS_OVERLAP" in _raises(ValueError, pron.plan, bad)
    bad = copy.deepcopy(script)
    bad["lines"][0]["pronunciation"] = [{"anchor": "这一行"}]
    assert "PRONUNCIATION_PLAN_INVALID" in _raises(ValueError, pron.plan, bad)
    bad = copy.deepcopy(script)
    bad["lines"][0]["pronunciation"] = [{"anchor": "这一行", "reading": " "}]
    assert "PRONUNCIATION_PLAN_INVALID" in _raises(ValueError, pron.plan, bad)
    missing = copy.deepcopy(script)
    missing["lines"][1].pop("pronunciation")
    assert "PRONUNCIATION_PLAN_REQUIRED" in _raises(ValueError, pron.plan, missing,
                                                    require_all=True)
    # Without require_all the legacy script stays untouched.
    assert pron.plan({"lines": [{"id": "l1", "narration": "普通句子"}]})["state"] == "NOT_REQUESTED"
    for line in missing["lines"]:
        line["pronunciation"] = []
    assert pron.plan(missing, require_all=True)["state"] == "NO_SPECIAL_READING_DECLARED"
    print("[ok] cue plan: unique non-overlapping anchors, per-cue readings, no rewriting")


def test_listening_review_binds_plan_audio_text_and_cue_timings():
    from contentops.workflow import m5_pronunciation as pron

    script = _script()
    timings = _timings()
    material = pron.material(script, audio_sha256="a" * 64, timings=timings, duration_s=2.2)
    listened = {**material, "method": "HUMAN_LISTENING", "decision": "ACCEPTED",
                "reviewer": "Fixture reviewer (not owner)",
                "reviewed_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()}
    metadata = {"sha256": "a" * 64, "text_sha256": pron.text_digest(script),
                "lines": timings, "pronunciation_review": listened}
    verified = pron.validate_review(script, metadata, actual_audio_sha256="a" * 64,
                                    actual_duration_s=2.2)
    assert verified == listened

    # ASR is not listening; a named reviewer and a real timestamp are required.
    for field, value in (("method", "ASR"), ("method", "SUBTITLE"),
                         ("decision", "PENDING"), ("reviewer", ""),
                         ("reviewed_at", "2026-12-25T00:00:00"),
                         ("reviewed_at", "9999-01-01T00:00:00Z")):
        invalid = copy.deepcopy(metadata)
        invalid["pronunciation_review"][field] = value
        _raises(ValueError, pron.validate_review, script, invalid,
                actual_audio_sha256="a" * 64, actual_duration_s=2.2)

    # Any change to the bound plan, text, audio or cue timings is stale.
    for change in ("audio", "reading", "text", "timing", "duration", "line_id", "anchor"):
        changed, candidate, audio_sha = copy.deepcopy(script), copy.deepcopy(metadata), "a" * 64
        actual_duration = 2.2
        if change == "audio":
            audio_sha = "b" * 64
        elif change == "reading":
            changed["lines"][0]["pronunciation"][0]["reading"] = "zhè yì xíng"
        elif change == "text":
            changed["lines"][0]["narration"] = "只切这一行吧。"
        elif change == "timing":
            candidate["lines"][1]["duration"] = 0.9
        elif change == "duration":
            actual_duration = 2.3
        elif change == "line_id":
            candidate["lines"][0]["line_id"] = "l2"
        elif change == "anchor":
            changed["lines"][0]["pronunciation"][0]["anchor"] = "行走"
        _raises(ValueError, pron.validate_review, changed, candidate,
                actual_audio_sha256=audio_sha, actual_duration_s=actual_duration)

    missing_ids = [{"start": 0.0, "duration": 1.0}, {"start": 1.2, "duration": 1.0}]
    assert "PRONUNCIATION_CUE_TIMING_IDS_REQUIRED" in _raises(
        ValueError, pron.material, script, audio_sha256="a" * 64,
        timings=missing_ids, duration_s=2.2)
    assert "PRONUNCIATION_CUE_TIMING_IDS_REQUIRED" in _raises(
        ValueError, pron.material, script, audio_sha256="a" * 64,
        timings=[{"line_id": "l2", "start": 0.0, "duration": 1.0},
                 {"line_id": "l1", "start": 1.2, "duration": 1.0}], duration_s=2.2)
    assert "PRONUNCIATION_AUDIO_SHA_REQUIRED" in _raises(
        ValueError, pron.material, script, audio_sha256="not-a-sha",
        timings=timings, duration_s=2.2)
    print("[ok] listening review binds plan, audio, text, cue timings and reviewer")


def test_subtitle_stage_reports_reading_risk_without_changing_cues():
    import hashlib
    from contentops.workflow.m5_subtitles_stage import stage_subtitles
    script = {"lines": [{"id": "l1", "caption": "十五个真实观察值是如何计算的"}]}
    narration = {"lines": [{"line_id": "l1", "start": 0.0, "duration": 0.5}],
                 "duration_s": 0.5}
    with tempfile.TemporaryDirectory() as td:
        project = Path(td)
        receipt = {}
        def save(path, data):
            receipt.update(data)
        def ts(sec):
            return "00:00:00,500" if sec else "00:00:00,000"
        result = stage_subtitles(project, script, narration, format_time=ts,
                                 blocked_error=RuntimeError, write_json=save)
        cue = project / result["path"]
        assert result["srt_sha256"] == hashlib.sha256(cue.read_bytes()).hexdigest()
        assert result["readability_advice"]["flagged"][0]["line_id"] == "l1"
        assert result["readability_advice"]["visual_verified"] is False
        assert script["lines"][0]["caption"] in cue.read_text(encoding="utf-8")
        assert "00:00:00,000 --> 00:00:00,500" in cue.read_text(encoding="utf-8")
        assert result == receipt


TESTS = (
    test_subtitle_stage_reports_reading_risk_without_changing_cues,
    test_pronunciation_plan_is_per_cue_and_rejects_unsafe_anchors,
    test_listening_review_binds_plan_audio_text_and_cue_timings,
)


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, "M5 pronunciation gate")


if __name__ == "__main__":
    raise SystemExit(main())
