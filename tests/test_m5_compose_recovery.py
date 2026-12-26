"""Issue #319 slice: project lock, crash recovery and stale QC/review refusal.

Offline only: real local silent MP4s and real separate processes, no provider,
no network and no publication.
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


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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

            import assemble_easel
            compose = assemble_easel.run(project, out_name=slug)
            assert compose["status"] == "BLOCKED"
            assert "VIDEO_PROJECT_BUSY" in compose["reason"], compose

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
            archived = (
                project / STATE_DIR / old_attempt / "failed" / _sha(candidate) / "final" / f"{slug}.mp4"
            )
            assert archived.is_file() and _sha(archived) == _sha(candidate)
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


def test_failed_declared_postprocess_blocks_review_and_preserves_prior_final() -> None:
    import m5_production
    from contentops.workflow.m5_transaction import production, VideoTransactionError

    with tempfile.TemporaryDirectory() as td:
        project = _make_project(td)
        slug = project.name
        storyboard = project / "script" / "storyboard.json"
        video = project / "final" / f"{slug}.mp4"
        receipts = project / "receipts"
        review_path = receipts / "human-review.json"
        previous = b"prior approved fixture"
        prior_review = b'{"review": "prior fixture"}'
        current = b"new staged fixture"
        sha = hashlib.sha256(current).hexdigest()
        story_sha = _sha(storyboard)

        for failure, expected, allowed_calls in (
            ("avatar_error", "fixture postprocess failed", ["compose", "_compose_avatar_bookends"]),
            ("avatar_no_output", "VIDEO_AVATAR_POSTPROCESS_NOT_COMPLETE",
             ["compose", "_compose_avatar_bookends"]),
            ("wrong_qc", "VIDEO_FINAL_QC_IDENTITY_MISMATCH", ["compose", "qc"]),
            ("wrong_visual", "VIDEO_FINAL_VISUAL_IDENTITY_MISMATCH",
             ["compose", "qc", "visual_qc"]),
            ("wrong_review", "VIDEO_FINAL_REVIEW_IDENTITY_MISMATCH",
             ["compose", "qc", "visual_qc", "human_review_package"]),
            ("", None, ["compose", "qc", "visual_qc", "human_review_package"]),
        ):
            video.write_bytes(previous)
            review_path.write_bytes(prior_review)
            calls = []
            stages = {}

            def run_stage(name, stage, *args, **kwargs):
                calls.append(name)
                if name == "compose":
                    video.write_bytes(current)
                    return {
                        "video": f"project://final/{slug}.mp4",
                        "compose_attempt": {
                            "run_id": "a" * 32,
                            "returncode": 0,
                            "upstream_output_state": "CURRENT_ATTEMPT_FILE",
                            "promotion": "PROMOTED",
                            "output_sha256": sha,
                            "storyboard_sha256": story_sha,
                            "render_plan_sha256": "c" * 64,
                            "upstream_video_sha256": "d" * 64,
                        },
                    }
                if name == "_compose_avatar_bookends":
                    if failure == "avatar_error":
                        raise m5_production.M5Blocked("fixture postprocess failed")
                    return {"state": "BLOCKED"}
                if name == "qc":
                    report = _quality_fixture(project, slug, video)
                    if failure == "wrong_qc":
                        report = {**report, "graded_video_sha256": "0" * 64}
                    else:
                        (receipts / f"qc-report-{slug}.json").write_text(
                            json.dumps(report), encoding="utf-8"
                        )
                    return {"report": report}
                if name == "visual_qc":
                    gate = json.loads((receipts / "visual-gate.json").read_text(encoding="utf-8"))
                    if failure == "wrong_visual":
                        gate = {**gate, "video_sha256": "0" * 64}
                    return gate
                if name == "human_review_package":
                    result = stage(*args, **kwargs)
                    return {**result, "final_identity": {}} if failure == "wrong_review" else result
                raise AssertionError(name)

            avatar = {"state": "READY"} if failure.startswith("avatar") else None
            try:
                with production(project, slugs=(slug,)), mock.patch.object(
                    m5_production, "_has_audio", return_value=True
                ):
                    identity, review = m5_production._complete_video_run(
                        project, slug, run_stage, stages, avatar
                    )
                    if failure:
                        raise AssertionError("failed stage reached review approval")
            except (m5_production.M5Blocked, VideoTransactionError) as error:
                assert expected and expected in str(error), (failure, error)
                assert video.read_bytes() == previous, failure
                assert review_path.read_bytes() == prior_review, failure
            else:
                assert identity["video_sha256"] == sha
                assert review["video_sha256"] == sha
                assert review["decision"] is None
                assert review["production_ready"] is False
                assert review["final_identity"] == identity
            assert calls == allowed_calls, (failure, calls)


def test_successful_replacement_never_inherits_old_qc_or_review() -> None:
    import m5_production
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
            read_json_or_none=m5_production._read_json_or_none,
            write_json=m5_production._write_json,
        )
        assert refreshed["final_identity"] == identity
        assert refreshed["quality_evidence"] == fresh_quality
        assert refreshed["video_sha256"] == _sha(video)
        assert refreshed["decision"] is None
        assert refreshed["production_ready"] is False
        assert refreshed["review_revoked_reason"] == "VIDEO_CHANGED_OR_UNBOUND"
        assert current_human_review(project, ROOT, video=video)["approved"] is False


def test_compose_stage_requires_current_attempt_identity() -> None:
    import assemble_easel
    import m5_production

    with tempfile.TemporaryDirectory() as td:
        project = _make_project(td)
        slug = project.name
        final = project / "final" / f"{slug}.mp4"
        final.write_bytes(b"previous render")
        storyboard = project / "script" / "storyboard.json"
        delivered = b"new synthetic composition fixture"

        def attempt_for(payload: bytes, **overrides):
            base = {
                "run_id": "1" * 32, "returncode": 0,
                "upstream_output_state": "CURRENT_ATTEMPT_FILE", "promotion": "PROMOTED",
                "storyboard_sha256": _sha(storyboard),
                "render_plan_sha256": "3" * 64,
                "upstream_video_sha256": "4" * 64,
                "output_sha256": hashlib.sha256(payload).hexdigest(),
            }
            base.update(overrides)
            return base

        def compose(current_project: Path, *, out_name: str) -> dict:
            assert out_name == slug
            final.write_bytes(delivered)
            return {
                "status": "OK", "video": str(final), "subtitles_burned": True,
                "upstream": "skills/builtin/auto-short-video/scripts/assemble.py",
                "easel": {
                    "engine_id": "easel-v030", "tag": "v0.3.0", "commit": "abc123",
                    "tree_sha256": "f" * 64, "layout": "builtin",
                },
                "compose_attempt": attempt_for(delivered),
            }

        with mock.patch.object(assemble_easel, "run", side_effect=compose):
            result = m5_production.stage_compose(project, slug)
        assert result["status"] == "OK"
        assert result["video"] == f"project://final/{slug}.mp4"
        assert result["compose_attempt"]["promotion"] == "PROMOTED"
        saved = json.loads((project / "receipts" / "compose.json").read_text(encoding="utf-8"))
        assert saved == result

        prior = final.read_bytes()
        for bad in (
            None,
            attempt_for(delivered, output_sha256="e" * 64),
            attempt_for(delivered, storyboard_sha256="b" * 64),
            attempt_for(delivered, promotion="NOT_RUN"),
        ):
            with mock.patch.object(
                assemble_easel, "run",
                return_value={"status": "OK", "video": str(final), "compose_attempt": bad},
            ):
                try:
                    m5_production.stage_compose(project, slug)
                except m5_production.M5Blocked as error:
                    assert "M5_COMPOSE_ATTEMPT_IDENTITY_REQUIRED" in str(error), error
                else:
                    raise AssertionError("old file or changed bytes were accepted")
            assert final.read_bytes() == prior
            rejected = json.loads(
                (project / "receipts" / "compose.json").read_text(encoding="utf-8")
            )
            assert rejected["status"] == "BLOCKED"


def test_real_compose_attempt_records_current_run_and_unique_id() -> None:
    import assemble_easel

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        print("[skip] ffmpeg unavailable for compose attempt fixture")
        return
    with tempfile.TemporaryDirectory() as td:
        root = Path(td).resolve()
        upstream = root / "runtime" / "a" / "b" / "c" / "d" / "assemble.py"
        upstream.parent.mkdir(parents=True)
        upstream.write_text(
            "import sys, pathlib, shutil, json\n"
            "a = sys.argv\n"
            "dest = pathlib.Path(a[a.index('-o') + 1])\n"
            "board = json.loads(pathlib.Path(a[a.index('--storyboard') + 1]).read_text(encoding='utf-8'))\n"
            "mode = board.get('fixture_mode')\n"
            "dest.parent.mkdir(parents=True, exist_ok=True)\n"
            "if mode == 'no_write':\n"
            "    sys.exit(0)\n"
            "shutil.copyfile(board['shots'][0]['video'], dest)\n",
            encoding="utf-8",
        )
        project = root / "film-project"
        (project / "script").mkdir(parents=True)
        (project / "final").mkdir()
        source = root / "source.mp4"
        proc = hidden_run(
            ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
             "color=c=blue:s=144x256:r=12:d=1", "-an", "-c:v", "libx264",
             "-threads", "1", str(source)], timeout=30,
        )
        assert proc.returncode == 0, proc.stderr
        storyboard = project / "script" / "storyboard.json"
        chosen = project / "final" / "film-project.mp4"
        chosen.write_bytes(b"prior reviewed bytes")

        def prepare(mode: str) -> None:
            storyboard.write_text(json.dumps({
                "size": "144x256", "shots": [{"video": str(source), "duration": 1}],
                "fixture_mode": mode,
            }), encoding="utf-8")

        with mock.patch.object(assemble_easel, "_upstream_assemble", return_value=upstream):
            prepare("no_write")
            blocked = assemble_easel._run_impl(project, "film-project")
            assert blocked["status"] == "BLOCKED", blocked
            assert "UPSTREAM_CURRENT_RUN_OUTPUT_REQUIRED" in blocked["reason"], blocked
            assert blocked["compose_attempt"]["returncode"] == 0
            assert blocked["compose_attempt"]["upstream_output_state"] != "CURRENT_ATTEMPT_FILE"
            assert chosen.read_bytes() == b"prior reviewed bytes"

            prepare("success")
            first = assemble_easel._run_impl(project, "film-project")
            assert first["status"] == "OK", first
            attempt = first["compose_attempt"]
            assert attempt["promotion"] == "PROMOTED"
            assert attempt["upstream_output_state"] == "CURRENT_ATTEMPT_FILE"
            assert attempt["returncode"] == 0
            assert attempt["output_sha256"] == _sha(chosen)
            assert attempt["storyboard_sha256"] == _sha(storyboard)
            assert len(attempt["render_plan_sha256"]) == 64
            assert len(attempt["upstream_video_sha256"]) == 64
            assert _sha(chosen) == _sha(source)

            second = assemble_easel._run_impl(project, "film-project")
            assert second["status"] == "OK", second
            assert second["compose_attempt"]["run_id"] != attempt["run_id"]
            assert second["compose_attempt"]["output_sha256"] == attempt["output_sha256"]


TESTS = (
    test_project_lock_blocks_concurrent_writers_and_recovers_after_crash,
    test_failed_declared_postprocess_blocks_review_and_preserves_prior_final,
    test_successful_replacement_never_inherits_old_qc_or_review,
    test_compose_stage_requires_current_attempt_identity,
    test_real_compose_attempt_records_current_run_and_unique_id,
)


def main() -> int:
    failures = []
    for fn in TESTS:
        try:
            fn()
            print(f"[ok] {fn.__name__}")
        except AssertionError as exc:
            failures.append((fn.__name__, str(exc)))
            print(f"[FAIL] {fn.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failures.append((fn.__name__, repr(exc)))
            print(f"[ERR ] {fn.__name__}: {exc!r}")
    if failures:
        print(f"\n{len(failures)} test(s) failed")
        return 1
    print(f"\nAll {len(TESTS)} compose lock/recovery tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
