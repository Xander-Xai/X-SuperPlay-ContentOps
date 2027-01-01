"""Video transaction lock, rollback, review binding and native visual-QC contracts.

Shared, engine-neutral primitives kept after ADR-031 absorbed the legacy M5/Easel
producer: project locking and crash recovery, stale QC/review refusal after a
byte change, and the native visual-QC stage. Offline only: real local silent
MP4s and real separate processes, no provider, no network and no publication.

Run: python tests/test_video_transaction_and_qc.py
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "src", ROOT / "scripts"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from process_utils import hidden_popen, hidden_run, python_executable

PYTHON = python_executable()


class Blocked(RuntimeError):
    """Local refusal type passed as the stage blocked_error seam."""


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def _read_json_or_none(path: Path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _make_project(td: str, slug: str = "film-project") -> Path:
    project = Path(td).resolve() / slug
    for name in ("final", "receipts", "script"):
        (project / name).mkdir(parents=True, exist_ok=True)
    (project / "script" / "storyboard.json").write_text('{"shots": []}', encoding="utf-8")
    return project


def _quality_fixture(project: Path, slug: str, video: Path) -> dict:
    receipts = project / "receipts"
    receipts.mkdir(exist_ok=True)
    target = f"project://final/{slug}.mp4"
    digest = _sha(video)
    sheet = receipts / "visual-contact-sheet.png"
    sheet.write_bytes(b"contact sheet fixture")
    qc = {
        "schema": "contentops.qc-canonical/v1",
        "currency": "CURRENT",
        "overall": "PASS",
        "graded_target": target,
        "graded_video_sha256": digest,
        "checks": [],
        "m5_checks": {"blocked": False, "audio_stream": True},
    }
    visual = {
        "status": "PASS",
        "video_sha256": digest,
        "contact_sheet": "project://receipts/visual-contact-sheet.png",
        "contact_sheet_sha256": _sha(sheet),
        "summary": {"extraction_failures": 0},
    }
    visual_path = receipts / "visual-qc.json"
    visual_path.write_text(json.dumps(visual), encoding="utf-8")
    gate = {
        "schema": "contentops.visual-gate/v1",
        "state": "PASS",
        "video_sha256": digest,
        "contact_sheet": "project://receipts/visual-contact-sheet.png",
        "contact_sheet_sha256": _sha(sheet),
        "visual_qc_sha256": _sha(visual_path),
        "frame_sampling": "PASS",
        "frame_sampling_failures": 0,
    }
    receipts.mkdir(exist_ok=True)
    (receipts / "visual-gate.json").write_text(json.dumps(gate), encoding="utf-8")
    (receipts / f"qc-report-{slug}.json").write_text(json.dumps(qc), encoding="utf-8")
    return qc


def test_project_lock_blocks_concurrent_writers_and_recovers_after_crash() -> None:
    from contentops.workflow.m5_transaction import (
        STATE_DIR, VideoTransactionError, packaging, production,
    )
    from contentops.workflow.video_production import produce_video_v2

    with tempfile.TemporaryDirectory() as td:
        project = _make_project(td)
        slug = project.name
        final = project / "final" / f"{slug}.mp4"
        candidate = Path(td) / "candidate.mp4"
        for color, path in (("blue", final), ("red", candidate)):
            proc = hidden_run(
                ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                 f"color=c={color}:s=144x256:r=12:d=1", "-an", "-c:v", "libx264",
                 "-threads", "1", str(path)], timeout=30,
            )
            assert proc.returncode == 0, proc.stderr
        original_sha = _sha(final)
        receipts = project / "receipts"
        review = receipts / "human-review.json"
        qc = receipts / f"qc-report-{slug}.json"
        prior_produce = receipts / "produce-video.json"
        visual = receipts / "visual-qc.json"
        sheet = receipts / "visual-contact-sheet.png"
        for path, payload in (
            (review, {"fixture": "prior approved edition", "video_sha256": original_sha}),
            (qc, {"fixture": "prior qc", "graded_video_sha256": original_sha}),
            (prior_produce, {"fixture": "prior production receipt"}),
            (visual, {"fixture": "old reviewed visual"}),
        ):
            path.write_text(json.dumps(payload), encoding="utf-8")
        sheet.write_bytes(b"prior contact sheet bytes")
        prior_records = {
            path: path.read_bytes()
            for path in (review, qc, prior_produce, visual, sheet)
        }

        with packaging(project, write=False):
            assert not (project / STATE_DIR).exists()

        ready, exit_signal = Path(td) / "ready", Path(td) / "exit"
        child = (
            "import os,sys,json,time,shutil; from pathlib import Path\n"
            f"sys.path.insert(0, {str(ROOT / 'src')!r})\n"
            "from contentops.workflow.m5_transaction import production\n"
            "p, source, ready, exit_signal = map(Path, sys.argv[1:])\n"
            "video = p / 'final/film-project.mp4'\n"
            "with production(p, slugs=('film-project',)):\n"
            "    shutil.copyfile(source, video)\n"
            "    for name in ('human-review.json', 'qc-report-film-project.json', 'produce-video.json'):\n"
            "        (p / 'receipts' / name).write_text(json.dumps({'fixture': 'partial-new-transaction'}))\n"
            "    ready.write_text('ready')\n"
            "    start = time.monotonic()\n"
            "    while not exit_signal.exists() and time.monotonic() - start < 30:\n"
            "        time.sleep(0.05)\n"
            "    os._exit(23)\n"
        )
        process = hidden_popen(
            [PYTHON, "-c", child, str(project), str(candidate), str(ready), str(exit_signal)]
        )
        try:
            deadline = time.monotonic() + 15
            while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)
            assert ready.exists(), "child failed to acquire the project lock"
            before = prior_produce.read_bytes()
            active = (project / STATE_DIR / "active.json").read_bytes()
            for factory in (
                lambda: production(project, slugs=(slug,)),
                lambda: packaging(project, write=False),
                lambda: packaging(project, write=True),
            ):
                try:
                    with factory():
                        raise AssertionError("parallel access acquired the project lock")
                except VideoTransactionError as exc:
                    assert "VIDEO_PROJECT_BUSY" in str(exc), exc
                assert prior_produce.read_bytes() == before
                assert (project / STATE_DIR / "active.json").read_bytes() == active

            def _forbidden_compose(*_args, **_kwargs):
                raise AssertionError("v2 compose ran while the project lock was busy")

            try:
                produce_video_v2(project, gate_fn=lambda *_args, **_kwargs: {"ok": True},
                                 compose_fn=_forbidden_compose)
            except VideoTransactionError as exc:
                assert "VIDEO_PROJECT_BUSY" in str(exc), exc
            else:
                raise AssertionError("the unified v2 producer acquired a busy project lock")
            assert prior_produce.read_bytes() == before
            assert (project / STATE_DIR / "active.json").read_bytes() == active

            partial = {path: path.read_bytes() for path in prior_records}
            for script in ("qc_video.py", "qc_visual.py"):
                proc = hidden_run(
                    [PYTHON, str(ROOT / "scripts" / script), str(project), "--video", f"{slug}.mp4"],
                    timeout=120,
                )
                assert proc.returncode != 0, (script, proc.stdout, proc.stderr)
                refusal = json.loads(proc.stdout)
                assert "VIDEO_PROJECT_BUSY" in refusal["reason"], refusal
                assert all(path.read_bytes() == value for path, value in partial.items())
        finally:
            exit_signal.write_text("exit")
            stdout, stderr = process.communicate(timeout=30)
        assert process.returncode == 23, (process.returncode, stdout, stderr)

        old_attempt = json.loads(active)["attempt"]
        assert _sha(final) == _sha(candidate)
        try:
            with packaging(project, write=False):
                raise AssertionError("reader accepted an interrupted transaction")
        except VideoTransactionError as exc:
            assert "VIDEO_PRODUCTION_RECOVERY_REQUIRED" in str(exc), exc
        for script in ("qc_video.py", "qc_visual.py"):
            proc = hidden_run(
                [PYTHON, str(ROOT / "scripts" / script), str(project), "--video", f"{slug}.mp4"],
                timeout=120,
            )
            assert proc.returncode != 0, (script, proc.stdout, proc.stderr)
            refusal = json.loads(proc.stdout)
            assert "VIDEO_PRODUCTION_RECOVERY_REQUIRED" in refusal["reason"], refusal

        with production(project, slugs=(slug,)) as outer:
            assert _sha(final) == original_sha
            assert all(path.read_bytes() == value for path, value in prior_records.items())
            with production(project, slugs=(slug,)) as inner:
                assert outer is inner
            # Archive directories use the short 16-hex content prefix (#585).
            digest = _sha(candidate)
            archived = (
                project / STATE_DIR / old_attempt / "failed" / digest[:16] / "final" / f"{slug}.mp4"
            )
            assert archived.is_file() and _sha(archived) == digest
        journal = json.loads(
            (project / STATE_DIR / old_attempt / "journal.json").read_text(encoding="utf-8")
        )
        assert journal["state"] == "ROLLED_BACK"

        try:
            with production(project, slugs=(slug,)):
                shutil.copyfile(candidate, final)
                review.write_text("{}", encoding="utf-8")
                raise ValueError("fixture failure")
        except ValueError:
            pass
        assert _sha(final) == original_sha
        assert review.read_bytes() == prior_records[review]
        with packaging(project, write=False):
            pass
    print("[ok] project lock blocks concurrent writers and recovers after crash")


def test_successful_replacement_never_inherits_old_qc_or_review() -> None:
    from contentops.workflow.m5_review_stage import (
        current_human_review, current_quality_evidence, stage_review,
    )
    from contentops.workflow.m5_transaction import (
        check_final, final_identity, production,
    )

    with tempfile.TemporaryDirectory() as td:
        project = _make_project(td)
        slug = project.name
        storyboard = project / "script" / "storyboard.json"
        video = project / "final" / f"{slug}.mp4"
        target = f"project://final/{slug}.mp4"
        old_bytes, new_bytes = b"previously reviewed video bytes", b"replacement video bytes"
        video.write_bytes(old_bytes)
        old_sha = _sha(video)
        old_qc = _quality_fixture(project, slug, video)
        old_quality = current_quality_evidence(project, target, old_sha)
        assert old_quality is not None
        old_identity = final_identity(
            project,
            slug,
            {"compose_attempt": {
                "run_id": "b" * 32, "returncode": 0,
                "upstream_output_state": "CURRENT_ATTEMPT_FILE", "promotion": "PROMOTED",
                "output_sha256": old_sha, "storyboard_sha256": _sha(storyboard),
                "render_plan_sha256": "c" * 64, "upstream_video_sha256": "d" * 64,
            }},
        )
        assert check_final(project, old_identity, target)
        review_path = project / "receipts" / "human-review.json"
        review_path.write_text(json.dumps({
            "decision": "APPROVE", "reviewer": "Prior Human", "reviewed_at": "2026-12-20T00:00:00Z",
            "video_target": target, "video_sha256": old_sha,
            "final_identity": old_identity, "quality_evidence": old_quality,
            "production_ready": True, "state": "APPROVED",
        }), encoding="utf-8")
        approved = current_human_review(project, ROOT, video=video)
        assert approved["approved"] is True, approved
        qc_bytes = (project / "receipts" / f"qc-report-{slug}.json").read_bytes()

        with production(project, slugs=(slug,)):
            video.write_bytes(new_bytes)
        assert _sha(video) != old_sha
        assert (project / "receipts" / f"qc-report-{slug}.json").read_bytes() == qc_bytes

        assert check_final(project, old_identity, target) is False
        assert current_quality_evidence(project, target, old_sha) is None
        assert current_quality_evidence(project, target, _sha(video)) is None
        stale = current_human_review(project, ROOT, video=video)
        assert stale["approved"] is False, stale

        compose = {"compose_attempt": {
            "run_id": "e" * 32, "returncode": 0,
            "upstream_output_state": "CURRENT_ATTEMPT_FILE", "promotion": "PROMOTED",
            "output_sha256": _sha(video), "storyboard_sha256": _sha(storyboard),
            "render_plan_sha256": "f" * 64, "upstream_video_sha256": "1" * 64,
        }}
        identity = final_identity(project, slug, compose)
        assert identity["video_sha256"] == _sha(video) and identity != old_identity
        fresh_qc = _quality_fixture(project, slug, video)
        fresh_qc["final_identity"] = identity
        fresh_quality = current_quality_evidence(project, target, _sha(video))
        assert fresh_quality is not None and fresh_quality != old_quality
        refreshed = stage_review(
            project, slug,
            {"report": fresh_qc, "final_identity": identity},
            read_json_or_none=_read_json_or_none,
            write_json=_write_json,
        )
        assert refreshed["final_identity"] == identity
        assert refreshed["quality_evidence"] == fresh_quality
        assert refreshed["video_sha256"] == _sha(video)
        assert refreshed["decision"] is None
        assert refreshed["production_ready"] is False
        assert refreshed["review_revoked_reason"] == "VIDEO_CHANGED_OR_UNBOUND"
        assert current_human_review(project, ROOT, video=video)["approved"] is False
    print("[ok] successful replacement never inherits old QC or review")


def _run_visual_qc_stage(project: Path, *, extraction_failures: int) -> dict:
    video = project / "final" / "sample.mp4"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"fixture video bytes")
    receipts = project / "receipts"
    receipts.mkdir(parents=True, exist_ok=True)
    contact_sheet = receipts / "visual-contact-sheet.png"
    contact_sheet.write_bytes(b"contact sheet fixture")

    def grade(*_args, **_kwargs):
        payload = {
            "status": "PASS", "video": str(video),
            "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
            "contact_sheet": str(contact_sheet),
            "contact_sheet_sha256": hashlib.sha256(contact_sheet.read_bytes()).hexdigest(),
            "summary": {"total_samples": 10, "black_frames": 0,
                        "extraction_failures": extraction_failures},
        }
        (receipts / "visual-qc.json").write_text(json.dumps(payload), encoding="utf-8")
        return payload

    def forbidden_subprocess(*_args, **_kwargs):
        raise AssertionError("native visual gate must not spawn an external film_gate process")

    import qc_visual
    from contentops.workflow import m5_visual_qc_stage
    with mock.patch.object(qc_visual, "qc_visual", side_effect=grade):
        return m5_visual_qc_stage.stage_visual_qc(
            project, "sample",
            repo_root=ROOT,
            python_executable=python_executable,
            hidden_run=forbidden_subprocess,
            run_qc=lambda target_project, target="": qc_visual.qc_visual(
                target_project, target),
            file_sha256=lambda path: hashlib.sha256(path.read_bytes()).hexdigest(),
            read_json_or_none=_read_json_or_none,
            write_json=_write_json,
            blocked_error=Blocked,
        )


def _project() -> Path:
    work = Path(tempfile.mkdtemp(dir=_ensure_workroot()))
    (work / "sources").mkdir(parents=True, exist_ok=True)
    (work / "sources" / "assets.json").write_text(
        json.dumps({"schema": "contentops.m5-assets/v1", "assets": []}), encoding="utf-8")
    return work


def _ensure_workroot() -> Path:
    root = ROOT / ".verify-tmp" / "m5-tests"
    root.mkdir(parents=True, exist_ok=True)
    return root


def test_stage_visual_qc_binds_pass_to_video_and_keeps_review_pending() -> None:
    project = _project()
    result = _run_visual_qc_stage(project, extraction_failures=0)
    assert result["state"] == "PASS"
    assert result["production_ready"] is False
    assert result["publish_authorized"] is False
    assert result["human_review"] == "PENDING_FOUNDER_REVIEW"
    assert len(result["video_sha256"]) == 64
    saved = json.loads((project / "receipts" / "visual-gate.json").read_text(
        encoding="utf-8"))
    assert saved == result
    print("[ok] visual PASS is video-bound and never replaces founder review")


def test_stage_visual_qc_blocks_incomplete_frame_sampling_even_on_gate_pass() -> None:
    project = _project()
    try:
        _run_visual_qc_stage(project, extraction_failures=4)
    except Blocked as exc:
        message = str(exc)
    else:
        raise AssertionError("expected Blocked from incomplete frame sampling")
    assert "visual motion gate BLOCKED" in message
    saved = json.loads((project / "receipts" / "visual-gate.json").read_text(
        encoding="utf-8"))
    assert saved["state"] == "BLOCKED"
    assert saved["frame_sampling_failures"] == 4
    print("[ok] incomplete frame sampling blocks an otherwise green visual gate")


def test_shared_receipt_io_canonical_json_bom_read_and_relative_path() -> None:
    from contentops.receipt_io import atomic_write_json, read_json_dict, rel_path
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        target = root / "receipts" / "nested" / "receipt.json"
        payload = {"z": 1, "a": "中文", "nested": {"b": 2, "a": 3}}
        atomic_write_json(target, payload)
        raw = target.read_bytes()
        expected = (json.dumps(payload, ensure_ascii=False, indent=2,
                               sort_keys=True) + "\n").encode("utf-8")
        assert raw == expected, raw
        assert raw.endswith(b"\n") and b"\r\n" not in raw
        assert sorted(item.name for item in target.parent.iterdir()) == ["receipt.json"]

        # A failed write leaves no temp file and never truncates an existing receipt.
        before = target.read_bytes()
        bad = target.parent / "bad.json"
        try:
            atomic_write_json(bad, {"bad": object()})
        except TypeError:
            pass
        else:
            raise AssertionError("unserializable payload must raise TypeError")
        assert not bad.exists()
        assert sorted(item.name for item in target.parent.iterdir()) == ["receipt.json"]
        assert target.read_bytes() == before

        # BOM-tolerant dict read; missing, non-dict and malformed all return None.
        bom = root / "receipts" / "bom.json"
        bom.write_bytes(b"\xef\xbb\xbf" + json.dumps({"ok": True}).encode("utf-8"))
        assert read_json_dict(bom) == {"ok": True}
        assert read_json_dict(root / "receipts" / "missing.json") is None
        (root / "receipts" / "list.json").write_text("[1, 2]", encoding="utf-8")
        assert read_json_dict(root / "receipts" / "list.json") is None
        (root / "receipts" / "broken.json").write_text("{bad", encoding="utf-8")
        assert read_json_dict(root / "receipts" / "broken.json") is None

        # Project-relative POSIX path inside root; file name when outside.
        inside = root / "work" / "clip.mp4"
        inside.parent.mkdir(parents=True)
        inside.write_bytes(b"x")
        assert rel_path(inside, root) == "work/clip.mp4"
        with tempfile.TemporaryDirectory() as other_td:
            outside = Path(other_td) / "other.bin"
            outside.write_bytes(b"y")
            assert rel_path(outside, root) == "other.bin"
    print("[ok] shared receipt IO writes canonical atomic JSON, reads BOM and falls back to file name")


TESTS = (
    test_project_lock_blocks_concurrent_writers_and_recovers_after_crash,
    test_successful_replacement_never_inherits_old_qc_or_review,
    test_stage_visual_qc_binds_pass_to_video_and_keeps_review_pending,
    test_stage_visual_qc_blocks_incomplete_frame_sampling_even_on_gate_pass,
    test_shared_receipt_io_canonical_json_bom_read_and_relative_path,
)


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, "video transaction and QC")


if __name__ == "__main__":
    raise SystemExit(main())
