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

import m5_production  # noqa: E402
import produce_video  # noqa: E402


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


def _source_receipt(script, audio, timings=None):
    """Synthetic listening declaration; proves hashing/binding, not hearing."""
    from contentops.workflow import m5_pronunciation as pron
    timings = list(timings if timings is not None else _timings())
    duration = round(m5_production._duration(audio), 3)
    measured = pron.material(script, audio_sha256=m5_production._sha256(audio),
                             timings=timings, duration_s=duration)
    review = {"method": "HUMAN_LISTENING", "decision": "ACCEPTED",
              "reviewer": "Fixture reviewer (not owner)",
              "reviewed_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
              **measured}
    record = {"sha256": m5_production._sha256(audio),
              "text_sha256": m5_production._text_sha(_text(script)),
              "lines": timings, "pronunciation_review": review}
    return record, review, measured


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


def test_non_local_provider_and_unreviewed_audio_block_before_work():
    from contentops.workflow import m5_pronunciation as pron

    script = _script()
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        target = project / "assets" / "voice" / "narration.wav"
        audio = _write_wav(project / "spoken.wav")
        with mock.patch.object(m5_production, "_synthesize_windows") as sapi, \
             mock.patch.object(m5_production, "hidden_run") as hidden, \
             mock.patch("contentops.media.credentials.resolve_credential") as credential:
            for provider in ("sapi", "minimax"):
                message = _raises(m5_production.M5Blocked, m5_production.stage_narration,
                                  project, script, provider=provider)
                assert "PRONUNCIATION_NEEDS_HUMAN" in message
            assert "PRONUNCIATION_NEEDS_HUMAN" in _raises(
                m5_production.M5Blocked, m5_production.stage_narration, project, script,
                provider="existing")
            assert "PRONUNCIATION_NEEDS_HUMAN" in _raises(
                m5_production.M5Blocked, m5_production.stage_narration, project, script,
                provider="existing", narration_audio=audio)
            sapi.assert_not_called()
            hidden.assert_not_called()
            credential.assert_not_called()
        assert not target.exists()
        assert not (project / "receipts" / "narration.json").exists()

        record, _, _ = _source_receipt(script, audio)
        receipt = project / "source.json"
        # A receipt with audio/text/timings but no listening declaration.
        receipt.write_text(json.dumps({key: value for key, value in record.items()
                                       if key != "pronunciation_review"}), encoding="utf-8")
        assert "PRONUNCIATION_NEEDS_HUMAN" in _raises(
            m5_production.M5Blocked, m5_production.stage_narration, project, script,
            provider="existing", narration_audio=audio, narration_receipt=receipt)
        for method in ("ASR", "subtitle", ""):
            invalid = copy.deepcopy(record)
            invalid["pronunciation_review"]["method"] = method
            receipt.write_text(json.dumps(invalid), encoding="utf-8")
            assert "PRONUNCIATION_NEEDS_HUMAN" in _raises(
                m5_production.M5Blocked, m5_production.stage_narration, project, script,
                provider="existing", narration_audio=audio, narration_receipt=receipt)
        assert not target.exists()

    # A script without any pronunciation opt-in is unchanged.
    plain = {"lines": [{"id": "l1", "narration": "普通句子"}]}
    assert m5_production.require_pronunciation_review(plain, "sapi", None, None) is None
    assert pron.plan(plain)["state"] == "NOT_REQUESTED"
    print("[ok] non-local providers and unreviewed/ASR audio are refused before work")


def test_only_current_local_reviewed_audio_is_accepted_and_recorded():
    script = _script()
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        audio = _write_wav(project / "spoken.wav")
        record, review, _ = _source_receipt(script, audio)
        receipt = project / "source.json"
        receipt.write_text(json.dumps(record), encoding="utf-8")
        payload = m5_production.stage_narration(
            project, script, provider="existing",
            narration_audio=audio, narration_receipt=receipt)
        target = project / "assets" / "voice" / "narration.wav"
        assert payload["pronunciation_review"] == review
        assert payload["voice_provider"] == "existing"
        assert payload["text_sha256"] == m5_production._text_sha(_text(script))
        assert target.read_bytes() == audio.read_bytes()
        saved = json.loads((project / "receipts" / "narration.json").read_text(encoding="utf-8"))
        assert saved["pronunciation_review"] == review
        # Narration and captions stay verbatim; only the cue reading is recorded.
        assert script == _script()

        def refused():
            return _raises(m5_production.M5Blocked, m5_production.stage_narration,
                           project, script, provider="existing",
                           narration_audio=audio, narration_receipt=receipt)

        changed = copy.deepcopy(script)
        changed["lines"][0]["pronunciation"][0]["reading"] = "zhè yì xíng"
        assert "PRONUNCIATION_NEEDS_HUMAN" in _raises(
            m5_production.M5Blocked, m5_production.stage_narration,
            project, changed, provider="existing",
            narration_audio=audio, narration_receipt=receipt)
        changed_timings = copy.deepcopy(record)
        changed_timings["lines"][0]["duration"] = 0.9
        receipt.write_text(json.dumps(changed_timings), encoding="utf-8")
        assert "PRONUNCIATION_NEEDS_HUMAN" in refused()
        changed_text = copy.deepcopy(record)
        changed_text["text_sha256"] = m5_production._text_sha("other script")
        receipt.write_text(json.dumps(changed_text), encoding="utf-8")
        refused()
        receipt.write_text(json.dumps(record), encoding="utf-8")
        _write_wav(audio, marker=1)
        assert "PRONUNCIATION_NEEDS_HUMAN" in refused()
    print("[ok] only exact current local reviewed audio is reused and recorded")


def test_producer_and_m5_build_cannot_reuse_old_cache_before_review():
    script = _script()
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        project = root / "projects" / "voice-fixture"
        (project / "script").mkdir(parents=True)
        (project / "receipts").mkdir(parents=True)
        (project / "project.yaml").write_text("id: voice-fixture\n", encoding="utf-8")
        (project / "script" / "script.json").write_text(json.dumps(script), encoding="utf-8")
        previous_receipt = {"state": "QC_PASSED", "input_sha256": "old", "runs": [],
                            "run_id": "previous-run"}
        (project / "receipts" / "produce-video.json").write_text(
            json.dumps(previous_receipt), encoding="utf-8")
        with mock.patch.object(produce_video, "ROOT", root), \
             mock.patch.object(produce_video, "_guard_checkout"), \
             mock.patch.object(produce_video, "_prepare_brief_inputs", return_value={}), \
             mock.patch.object(produce_video, "_reusable") as reuse:
            message = _raises(produce_video.m5_production.M5Blocked, produce_video.produce,
                              project, mode="AUTO", narration_provider="existing")
            assert "PRONUNCIATION_NEEDS_HUMAN" in message
            reuse.assert_not_called()
            saved = json.loads((project / "receipts" / "produce-video.json")
                               .read_text(encoding="utf-8"))
            assert saved["state"] == "QC_PASSED"

            audio = _write_wav(root / "spoken.wav")
            record, _, _ = _source_receipt(script, audio)
            receipt = root / "source.json"
            receipt.write_text(json.dumps(record), encoding="utf-8")
            reuse.return_value = {"run_id": "previous-run", "state": "QC_PASSED"}
            reused = produce_video.produce(project, mode="AUTO",
                                           narration_provider="existing",
                                           narration_audio=audio, narration_receipt=receipt)
            assert reused["reused"] is True
            reuse.assert_called_once()

        project2 = root / "projects" / "build-fixture"
        (project2 / "script").mkdir(parents=True)
        (project2 / "project.yaml").write_text("id: build-fixture\n", encoding="utf-8")
        (project2 / "script" / "script.json").write_text(json.dumps(script), encoding="utf-8")
        with mock.patch.object(m5_production, "_guard_checkout"), \
             mock.patch.object(m5_production, "stage_bundle") as bundle:
            message = _raises(m5_production.M5Blocked, m5_production.build,
                              project2, skip_compose=True, narration_provider="existing")
            assert "PRONUNCIATION_NEEDS_HUMAN" in message
            bundle.assert_not_called()
        assert not (project2 / "receipts" / "m5-run.json").exists()
    print("[ok] AUTO cache and M5 build refuse before a current pronunciation review")


def test_check_pronunciation_reports_material_without_producing():
    script = _script()
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp)
        (project / "script").mkdir(parents=True)
        (project / "project.yaml").write_text("id: cli-fixture\n", encoding="utf-8")
        (project / "script" / "script.json").write_text(json.dumps(script), encoding="utf-8")

        def run(*extra):
            stream = io.StringIO()
            with mock.patch.object(sys, "argv", ["m5_production.py", str(project), *extra]), \
                 contextlib.redirect_stdout(stream):
                code = m5_production.main()
            return code, json.loads(stream.getvalue())

        code, result = run("--check-pronunciation")
        assert code == 0 and result["state"] == "NEEDS_HUMAN_LISTENING"
        assert result["review_material"] is None and result["cues"]
        assert result["production_ready"] is False and result["publish_authorized"] is False
        # Unobserved real-world checks are stated explicitly, never implied by silence.
        assert result["real_voice_synthesis"] == "NOT_RUN"
        assert result["real_audio_acceptance"] == "NOT_RUN"
        assert not (project / "assets" / "voice" / "narration.wav").exists()

        audio = _write_wav(project / "spoken.wav")
        record, _, material = _source_receipt(script, audio)
        receipt = project / "source.json"
        receipt.write_text(json.dumps(record), encoding="utf-8")
        code, result = run("--check-pronunciation", "--narration-audio", str(audio),
                           "--narration-receipt", str(receipt))
        assert code == 0 and result["state"] == "NEEDS_HUMAN_LISTENING"
        assert result["review_material"] == material
        assert not (project / "assets" / "voice" / "narration.wav").exists()

        broken = copy.deepcopy(script)
        broken["lines"][0]["narration"] = "这一行这一行。"
        (project / "script" / "script.json").write_text(json.dumps(broken), encoding="utf-8")
        code, result = run("--check-pronunciation")
        assert code == 4 and result["state"] == "PRONUNCIATION_INPUT_BLOCKED"

        (project / "script" / "script.json").write_text(
            json.dumps({"schema": "contentops.m5-script/v1",
                        "lines": [{"id": "l1", "narration": "普通句子"}]}),
            encoding="utf-8")
        code, result = run("--check-pronunciation")
        assert code == 0 and result["state"] == "NOT_REQUESTED"
    print("[ok] --check-pronunciation prints review material without producing audio")


def test_refusal_precedes_asset_import_and_preflight():
    script = _script()
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        assets_dir = root / "user-assets"
        assets_dir.mkdir()
        (assets_dir / "photo.png").write_bytes(b"\x89PNG\r\n\x1a\n")

        # (a) M5 build: refusing an existing unreviewed script.json must not
        # import assets, run preflight or write a preflight receipt / asset dir.
        project = root / "m5-gate"
        (project / "script").mkdir(parents=True)
        (project / "project.yaml").write_text("id: m5-gate\n", encoding="utf-8")
        (project / "script" / "script.json").write_text(json.dumps(script), encoding="utf-8")
        with mock.patch.object(m5_production, "_guard_checkout"), \
             mock.patch.object(m5_production, "stage_preflight") as preflight, \
             mock.patch("contentops.media.local_assets.import_local_assets") as importer:
            message = _raises(m5_production.M5Blocked, m5_production._build_locked,
                              project, assets_dir=assets_dir,
                              narration_provider="existing")
            assert "PRONUNCIATION_NEEDS_HUMAN" in message
            preflight.assert_not_called()
            importer.assert_not_called()
        assert not (project / "receipts" / "m5-preflight.json").exists()
        assert not (project / "receipts").exists()
        assert not (project / "assets").exists()

        # (b) Producer: refusing an existing unreviewed script.json must not
        # import assets or prepare/draft brief inputs, and writes no receipt.
        project2 = root / "producer-gate"
        (project2 / "script").mkdir(parents=True)
        (project2 / "project.yaml").write_text("id: producer-gate\n", encoding="utf-8")
        (project2 / "script" / "script.json").write_text(json.dumps(script), encoding="utf-8")
        with mock.patch.object(produce_video, "ROOT", root), \
             mock.patch.object(produce_video, "_guard_checkout"), \
             mock.patch.object(produce_video, "_prepare_brief_inputs") as prepare, \
             mock.patch("contentops.media.local_assets.import_local_assets") as importer:
            message = _raises(produce_video.m5_production.M5Blocked,
                              produce_video._produce_locked, project2, mode="AUTO",
                              narration_provider="existing", assets_dir=assets_dir)
            assert "PRONUNCIATION_NEEDS_HUMAN" in message
            prepare.assert_not_called()
            importer.assert_not_called()
        assert not (project2 / "receipts").exists()
        assert not (project2 / "assets").exists()
    print("[ok] pronunciation refusal precedes asset import, preflight and brief preparation")


def test_caption_single_line_preference_and_layout_advice():
    import assemble_easel
    from contentops.workflow.m5_subtitles_stage import caption_pressure
    text = "注意力计算需要在保留维度的基础上再缩放"
    # 18 CJK units at 54px do not quite fit; one line should be preferred
    # without forcing tiny font. Longer copy should retain two clear lines.
    size, laid = assemble_easel._fit("矩"*18, 928, 54, strict=True)
    assert "\\N" not in laid and size >= 49, (size, laid)
    size, laid = assemble_easel._fit("矩"*27, 928, 54, strict=True)
    assert size == 54 and "\\N" in laid and laid.replace("\\N", "") == "矩"*27
    # Do not split an English technical word that fits on a fresh line.
    lines = assemble_easel._wrap("四四四四四 Transformer", 450, 54)
    assert "Transformer" in lines[-1] and "".join(lines) == "四四四四四 Transformer"
    bilingual = "先检查 Git merge 的两侧修改，再运行实际业务测试"
    rows = assemble_easel._wrap(bilingual, 928, 54)
    assert rows[0].endswith("，") and rows[1].startswith("再运行")
    assert "".join(rows) == bilingual
    assert "REVIEW_READING_PACE" in caption_pressure(text, 0.4)["issues"]
    with tempfile.TemporaryDirectory() as td:
        srt, ass = Path(td) / "original.srt", Path(td) / "prepared.ass"
        srt.write_text("1\n00:00:00,000 --> 00:00:00,800\n" + text + "\n",
                       encoding="utf-8")
        report = assemble_easel._srt_to_ass(srt, ass, 1080, 1920, "Noto Sans CJK SC",
                                          54, 134, strict=True)
        assert report["state"] == "REVIEW_SUGGESTED"
        assert report["flagged"][0]["cue"] == 1
        assert report["actual_visual_readability"] == "NOT_RUN"
        assert text in ass.read_text(encoding="utf-8").replace("\\N", "")
        assert srt.read_text(encoding="utf-8").endswith(text + "\n")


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
    test_caption_single_line_preference_and_layout_advice,
    test_subtitle_stage_reports_reading_risk_without_changing_cues,
    test_pronunciation_plan_is_per_cue_and_rejects_unsafe_anchors,
    test_listening_review_binds_plan_audio_text_and_cue_timings,
    test_non_local_provider_and_unreviewed_audio_block_before_work,
    test_only_current_local_reviewed_audio_is_accepted_and_recorded,
    test_producer_and_m5_build_cannot_reuse_old_cache_before_review,
    test_check_pronunciation_reports_material_without_producing,
    test_refusal_precedes_asset_import_and_preflight,
)


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, "M5 pronunciation gate")


if __name__ == "__main__":
    raise SystemExit(main())
