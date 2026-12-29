"""QC receipts keep their original verdict and share one release rule.

Account-bound projects stop on WARN or FAIL. A historical sample with no
account may keep WARN, but the receipt must say so. Nothing here can approve
or publish a video.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from contentops.media.qc_verdict import judge_technical_qc  # noqa: E402

import m5_production  # noqa: E402
import qc_video  # noqa: E402

TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def _report(overall: str, target: str = "project://final/demo.mp4") -> dict:
    return {"overall": overall, "graded_target": target, "checks": []}


@test
def test_pass_keeps_pass_and_cannot_approve():
    decision = judge_technical_qc(
        _report("PASS"), has_audio=True, account_bound=True,
        graded_target="project://final/demo.mp4",
    )
    assert decision["blocked"] is False, decision
    assert decision["overall"] == "PASS"
    assert decision["production_ready"] is False
    assert decision["publish_authorized"] is False
    print("[ok] PASS stays PASS and cannot approve")


@test
def test_account_warn_stays_warn_and_blocks():
    decision = judge_technical_qc(
        _report("WARN"), has_audio=True, account_bound=True,
        graded_target="project://final/demo.mp4",
    )
    assert decision["blocked"] is True, decision
    assert decision["overall"] == "WARN"
    assert decision["overall"] != "PASS"
    assert decision["historical_exception"] is False
    print("[ok] account WARN is not rewritten to PASS")


@test
def test_fail_blocks_without_rewriting():
    decision = judge_technical_qc(
        _report("FAIL"), has_audio=True, account_bound=False,
        graded_target="project://final/demo.mp4",
    )
    assert decision["blocked"] is True, decision
    assert decision["overall"] == "FAIL"
    print("[ok] FAIL blocks a historical sample too")


@test
def test_missing_audio_blocks_even_when_overall_is_pass():
    decision = judge_technical_qc(
        _report("PASS"), has_audio=False, account_bound=False,
        graded_target="project://final/demo.mp4",
    )
    assert decision["blocked"] is True, decision
    assert decision["reason"] == "MISSING_AUDIO", decision
    print("[ok] missing audio blocks")


@test
def test_a_report_for_another_render_blocks():
    decision = judge_technical_qc(
        _report("PASS", "project://final/other.mp4"), has_audio=True,
        account_bound=False, graded_target="project://final/demo.mp4",
    )
    assert decision["blocked"] is True, decision
    assert decision["reason"] == "REPORT_TARGET_MISMATCH", decision
    print("[ok] a mismatched graded target blocks")


@test
def test_historical_warn_is_kept_and_named():
    decision = judge_technical_qc(
        _report("WARN"), has_audio=True, account_bound=False,
        graded_target="project://final/demo.mp4",
    )
    assert decision["blocked"] is False, decision
    assert decision["overall"] == "WARN"
    assert decision["historical_exception"] is True
    assert decision["production_ready"] is False
    print("[ok] historical WARN stays WARN and is labeled")


@test
def test_stage_qc_preserves_pass_receipt_without_approving():
    slug = "historical-pass"
    original_has_audio = m5_production._has_audio
    original_qc = qc_video.qc
    try:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / slug
            (project / "receipts").mkdir(parents=True)
            (project / "final").mkdir()
            (project / "final" / f"{slug}.mp4").write_bytes(b"not-a-video")
            report_path = project / "receipts" / f"qc-report-{slug}.json"
            report_path.write_text(json.dumps({
                "overall": "PASS", "graded_target": f"project://final/{slug}.mp4",
                "graded_video_sha256": hashlib.sha256(b"not-a-video").hexdigest(),
                "checks": [],
            }), encoding="utf-8")
            m5_production._has_audio = lambda _video: True
            qc_video.qc = lambda *_args, **_kwargs: json.loads(report_path.read_text(encoding="utf-8"))

            result = m5_production.stage_qc(project, slug)
            saved = json.loads(report_path.read_text(encoding="utf-8"))
            assert result["report"] == saved
            assert saved["overall"] == "PASS"
            assert saved["graded_video_sha256"] == hashlib.sha256(b"not-a-video").hexdigest()
            assert saved["m5_checks"]["blocked"] is False
            assert saved["production_ready"] is False
            assert saved["publish_authorized"] is False
            assert (project / "receipts" / f"qc-report-{slug}.md").is_file()
            print("[ok] stage_qc preserves PASS while leaving approval false")
    finally:
        m5_production._has_audio = original_has_audio
        qc_video.qc = original_qc


@test
def test_stage_qc_blocks_an_account_warn_and_preserves_the_receipt():
    slug = "acct-warn"
    original_has_audio = m5_production._has_audio
    original_qc = qc_video.qc
    try:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / slug
            (project / "receipts").mkdir(parents=True)
            (project / "final").mkdir()
            (project / "final" / f"{slug}.mp4").write_bytes(b"not-a-video")
            (project / "project.yaml").write_text(
                "account_slug: x-superplay-1024\n", encoding="utf-8",
            )
            report_path = project / "receipts" / f"qc-report-{slug}.json"
            report_path.write_text(
                json.dumps({"overall": "WARN", "checks": [],
                            "graded_video_sha256": hashlib.sha256(b"not-a-video").hexdigest()}),
                encoding="utf-8",
            )
            m5_production._has_audio = lambda _video: True
            qc_video.qc = lambda *_args, **_kwargs: json.loads(report_path.read_text(encoding="utf-8"))
            try:
                m5_production.stage_qc(project, slug)
            except m5_production.M5Blocked:
                saved = json.loads(report_path.read_text(encoding="utf-8"))
                assert saved["overall"] == "WARN", saved
                assert saved["m5_checks"]["reason"] == "QC_WARN_ACCOUNT_BOUND"
                assert saved.get("production_ready") is not True
                assert saved.get("publish_authorized") is not True
                print("[ok] stage_qc blocks account WARN without rewriting it")
                return
            raise AssertionError("account WARN was released by stage_qc")
    finally:
        m5_production._has_audio = original_has_audio
        qc_video.qc = original_qc


@test
def test_stage_qc_blocks_stale_bytes_and_failed_process_without_rewriting():
    slug = "qc-recovery"
    with tempfile.TemporaryDirectory() as directory:
        project = Path(directory) / slug
        (project / "receipts").mkdir(parents=True)
        (project / "final").mkdir()
        video = project / "final" / f"{slug}.mp4"
        video.write_bytes(b"new local video fixture")
        receipt = project / "receipts" / f"qc-report-{slug}.json"
        payload = {"overall": "PASS", "graded_target": f"project://final/{slug}.mp4",
                   "checks": []}
        from unittest.mock import patch

        for digest, returncode, expected in (
            (None, 0, "QC_VIDEO_IDENTITY_REQUIRED"),
            (hashlib.sha256(b"old fixture").hexdigest(), 0, "QC_VIDEO_IDENTITY_REQUIRED"),
            (hashlib.sha256(video.read_bytes()).hexdigest(), 1, "QC_PROCESS_FAILED"),
        ):
            report = dict(payload)
            if digest is not None:
                report["graded_video_sha256"] = digest
            raw = json.dumps(report)
            receipt.write_text(raw, encoding="utf-8")
            completed = report if returncode == 0 else {"state": "BLOCKED", "reason": "failed grade"}
            with patch.object(qc_video, "qc", return_value=completed), \
                    patch.object(m5_production, "_has_audio", return_value=True):
                try:
                    m5_production.stage_qc(project, slug)
                except m5_production.M5Blocked as error:
                    assert expected in str(error), error
                else:
                    raise AssertionError("stale video or failed process did not block")
            assert receipt.read_text(encoding="utf-8") == raw
        report = {**payload, "graded_video_sha256": hashlib.sha256(video.read_bytes()).hexdigest()}
        raw = json.dumps(report)
        receipt.write_text(raw, encoding="utf-8")
        with patch.object(qc_video, "qc", return_value={"overall": "PASS"}):
            try:
                m5_production.stage_qc(project, slug)
            except m5_production.M5Blocked as exc:
                assert "QC_PROCESS_NO_CURRENT_REPORT" in str(exc), exc
            else:
                raise AssertionError("retained QC passed on an empty invocation")
        assert receipt.read_text(encoding="utf-8") == raw
    print("[ok] stale QC and failed rerun are blocked without rewriting the receipt")


@test
def test_stage_qc_binds_fresh_verdict_to_current_bytes_and_recovers_after_replacement():
    slug = "qc-recovery"
    with tempfile.TemporaryDirectory() as directory:
        project = Path(directory) / slug
        (project / "receipts").mkdir(parents=True)
        (project / "final").mkdir()
        video = project / "final" / f"{slug}.mp4"
        video.write_bytes(b"first current video bytes")
        receipt = project / "receipts" / f"qc-report-{slug}.json"
        payload = {
            "overall": "PASS",
            "graded_target": f"project://final/{slug}.mp4",
            "graded_video_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
            "checks": [],
        }
        receipt.write_text(json.dumps(payload), encoding="utf-8")

        from unittest.mock import patch

        with patch.object(qc_video, "qc", return_value=payload), \
                patch.object(m5_production, "_has_audio", return_value=True):
            result = m5_production.stage_qc(project, slug)
        assert result["report"]["graded_video_sha256"] == payload["graded_video_sha256"]
        assert result["report"]["overall"] == "PASS"
        assert result["report"]["production_ready"] is False
        saved = json.loads(receipt.read_text(encoding="utf-8"))

        video.write_bytes(b"replaced video bytes")
        before = receipt.read_bytes()
        with patch.object(qc_video, "qc", return_value=saved), \
                patch.object(m5_production, "_has_audio", return_value=True):
            try:
                m5_production.stage_qc(project, slug)
            except m5_production.M5Blocked as error:
                assert "QC_VIDEO_IDENTITY_REQUIRED" in str(error), error
            else:
                raise AssertionError("stale PASS for replaced bytes was promoted")
        assert receipt.read_bytes() == before

        fresh = dict(saved, graded_video_sha256=hashlib.sha256(video.read_bytes()).hexdigest())

        def fresh_run(*_args, **_kwargs):
            receipt.write_text(json.dumps(fresh), encoding="utf-8")
            return fresh

        with patch.object(qc_video, "qc", side_effect=fresh_run), \
                patch.object(m5_production, "_has_audio", return_value=True):
            recovered = m5_production.stage_qc(project, slug)
        saved = json.loads(receipt.read_text(encoding="utf-8"))
        assert saved["graded_video_sha256"] == fresh["graded_video_sha256"]
        assert recovered["report"]["overall"] == "PASS"
        assert saved["production_ready"] is False
        assert saved["publish_authorized"] is False
    print("[ok] fresh QC identity survives unchanged bytes and restores after fresh recheck")


@test
def test_legacy_path_only_and_failed_process_never_promote_an_old_pass():
    slug = "qc-legacy"
    with tempfile.TemporaryDirectory() as directory:
        project = Path(directory) / slug
        (project / "receipts").mkdir(parents=True)
        (project / "final").mkdir()
        video = project / "final" / f"{slug}.mp4"
        video.write_bytes(b"current local video bytes")
        receipt = project / "receipts" / f"qc-report-{slug}.json"
        live_digest = hashlib.sha256(video.read_bytes()).hexdigest()
        base = {"overall": "PASS", "graded_target": f"project://final/{slug}.mp4", "checks": []}
        from unittest.mock import patch

        cases = (
            ("legacy path-only receipt remains historical", {}, 0, "QC_VIDEO_IDENTITY_REQUIRED"),
            ("replaced bytes are stale", {"graded_video_sha256": hashlib.sha256(b"old bytes").hexdigest()}, 0,
             "QC_VIDEO_IDENTITY_REQUIRED"),
            ("mutable input must not promote old PASS", {"graded_video_sha256": live_digest}, 1,
             "QC_PROCESS_FAILED"),
        )
        with patch.object(m5_production, "_has_audio", return_value=True):
            for label, extra, returncode, expected in cases:
                raw = json.dumps({**base, **extra})
                receipt.write_text(raw, encoding="utf-8")
                completed = ({**base, **extra} if returncode == 0
                             else {"state": "BLOCKED", "reason": "failed grade"})
                with patch.object(qc_video, "qc", return_value=completed):
                    try:
                        m5_production.stage_qc(project, slug)
                    except m5_production.M5Blocked as error:
                        assert expected in str(error), (label, error)
                    else:
                        raise AssertionError(label)
                assert receipt.read_text(encoding="utf-8") == raw, label
    print("[ok] legacy receipt, stale bytes and failed rerun never promote an old PASS")


@test
def test_qc_video_emit_preserves_measured_digest_and_legacy_has_none():
    import io
    from contextlib import redirect_stdout
    from contentops.media.qc_canonical import canonical_qc_report, matches_graded_video
    import qc_video

    slug = "digest-manifest"
    with tempfile.TemporaryDirectory() as directory:
        project = Path(directory) / slug
        (project / "final").mkdir(parents=True)
        (project / "receipts").mkdir(parents=True)
        video = project / "final" / f"{slug}.mp4"
        video.write_bytes(b"measured video bytes")
        digest = hashlib.sha256(video.read_bytes()).hexdigest()
        checks = [
            {"id": "_video", "ok": True, "severity": "INFO", "path": str(video)},
            {"id": "file_size", "ok": True, "severity": "PASS"},
        ]
        with redirect_stdout(io.StringIO()):
            out = qc_video._emit(project, checks, slug, graded_video_sha256=digest)
        saved = json.loads(
            (project / "receipts" / f"qc-report-{slug}.json").read_text(encoding="utf-8"))
        markdown = (project / "receipts" / f"qc-report-{slug}.md").read_text(encoding="utf-8")
        assert out["graded_video_sha256"] == digest
        assert saved["graded_video_sha256"] == digest
        assert saved["graded_target"] == f"project://final/{slug}.mp4"
        assert digest in markdown
        assert matches_graded_video(saved, video) is True
        video.write_bytes(b"replaced video bytes")
        assert matches_graded_video(saved, video) is False

        legacy = canonical_qc_report(
            {"overall": "PASS", "checks": []}, repo_root=ROOT,
            project_root=project, graded_target=f"project://final/{slug}.mp4")
        assert "graded_video_sha256" not in legacy
        assert matches_graded_video(legacy, video) is False
    print("[ok] canonical QC emits a measured digest; legacy path-only stays historical")


@test
def test_color_metadata_check_flags_full_range_and_reports_bt709_triad():
    complete = qc_video.color_metadata_check({
        "pix_fmt": "yuv420p",
        "color_range": "tv",
        "color_space": "bt709",
        "color_primaries": "bt709",
        "color_transfer": "bt709",
    })
    assert complete["id"] == "color_metadata"
    assert complete["ok"] is True
    assert complete["severity"] == "PASS"
    assert complete["code"] == "BT709_LIMITED_COMPLETE"
    assert complete["bt709_triad_complete"] is True

    partial = qc_video.color_metadata_check({
        "pix_fmt": "yuv420p",
        "color_range": "tv",
        "color_space": "bt709",
        "color_primaries": None,
        "color_transfer": None,
    })
    assert partial["ok"] is True
    assert partial["severity"] == "INFO"
    assert partial["code"] == "BT709_METADATA_INCOMPLETE"
    assert partial["bt709_triad_complete"] is False

    full_range = qc_video.color_metadata_check({
        "pix_fmt": "yuvj420p",
        "color_range": "pc",
        "color_space": "bt470bg",
    })
    assert full_range["ok"] is False
    assert full_range["severity"] == "WARN"
    assert full_range["code"] == "FULL_RANGE_OR_YUVJ"
    assert full_range["bt709_triad_complete"] is False

    pc_only = qc_video.color_metadata_check({
        "pix_fmt": "yuv420p",
        "color_range": "pc",
        "color_space": "bt709",
        "color_primaries": "bt709",
        "color_transfer": "bt709",
    })
    assert pc_only["ok"] is False
    assert pc_only["severity"] == "WARN"
    assert pc_only["code"] == "FULL_RANGE_OR_YUVJ"
    print("[ok] color_metadata_check flags full-range/yuvj420p and distinguishes complete BT.709 triad")


def main() -> int:
    failures = []
    for fn in TESTS:
        try:
            fn()
        except AssertionError as exc:
            failures.append((fn.__name__, str(exc)))
            print(f"[FAIL] {fn.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failures.append((fn.__name__, repr(exc)))
            print(f"[ERR ] {fn.__name__}: {exc!r}")
    if failures:
        print(f"\n{len(failures)} test(s) failed")
        return 1
    print(f"\nAll {len(TESTS)} QC verdict tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
