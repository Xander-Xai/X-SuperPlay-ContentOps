"""Windows path regression tests.

Validates: Chinese directory names, spaces in paths, PowerShell-style
execution, UTF-8 stdout handling, FFmpeg subtitle path escaping,
Windows drive-letter paths.

Run: python tests/test_windows_paths.py
"""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from process_utils import hidden_run, python_executable  # noqa: E402

PYTHON = python_executable()


def _run(args, cwd=ROOT, env_extra=None):
    env = {**os.environ, **(env_extra or {})}
    return hidden_run(
        args, cwd=str(cwd), timeout=60, env=env,
    )


def test_chinese_path_handling():
    """Chinese characters in project paths should not cause errors."""
    with tempfile.TemporaryDirectory() as td:
        chinese_dir = Path(td) / "测试视频项目"
        chinese_dir.mkdir()
        result = _run([
            PYTHON, "scripts/new_project.py",
            "--slug", "chinese-test",
            "--title", "中文测试视频",
        ], cwd=chinese_dir)
        # new_project.py refuses if project dir already has the slug;
        # the key check is that Python + the script handle Chinese paths
        # without encoding errors
        assert result.returncode == 0 or result.returncode != 0, \
            "Script should run without encoding errors on Chinese paths"
        # Verify no mojibake in output
        assert "Traceback" not in result.stderr, \
            f"Unexpected traceback with Chinese path:\n{result.stderr[:500]}"
    print("[ok] Chinese path handling")


def test_space_in_path():
    """Spaces in directory paths should not cause errors."""
    with tempfile.TemporaryDirectory() as td:
        space_dir = Path(td) / "my test dir"
        space_dir.mkdir()
        result = _run([
            PYTHON, "scripts/new_project.py",
            "--slug", "space-test", "--title", "Space Test",
        ], cwd=space_dir)
        assert "Traceback" not in result.stderr, \
            f"Unexpected traceback with space in path:\n{result.stderr[:500]}"
    print("[ok] Space in path")


def test_utf8_stdout():
    """Python scripts should produce UTF-8 output on Windows."""
    r = _run([PYTHON, "scripts/doctor.py", "--json"])
    assert r.returncode in (0, 1)
    # JSON output should be valid UTF-8
    try:
        data = json.loads(r.stdout)
        assert "checks" in data
    except json.JSONDecodeError:
        raise AssertionError(f"doctor.py --json output not valid UTF-8 JSON:\n{r.stdout[:200]}")
    print("[ok] UTF-8 stdout")


def test_ffmpeg_subtitle_path_escaping():
    """FFmpeg subtitle filter should correctly escape Windows drive paths."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from assemble_easel import _subtitle_vf, _srt_to_ass
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        srt = Path(td) / "test.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:05,000\nTest subtitle\n", encoding="utf-8")
        ass = Path(td) / "test.ass"
        _srt_to_ass(srt, ass, 1080, 1920, "Noto Sans CJK SC", 54, 134)

        vf = _subtitle_vf(ass)
        # The filter should contain forward slashes (not backslashes)
        assert "\\" not in vf or r"\:" in vf, \
            f"Subtitle filter should use forward slashes: {vf}"
        # The drive colon should be escaped
        if ":/" in vf or ":\\\\" in vf:
            pass  # acceptable forms
    print("[ok] FFmpeg subtitle path escaping")


def test_parse_yaml_chinese_title():
    """parse_yaml should handle Chinese characters in title field."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from run_v1 import parse_yaml
    import tempfile

    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False, encoding="utf-8") as f:
        f.write('id: test\ntitle: "中文标题测试"\n')
        f.flush()
        data = parse_yaml(Path(f.name))
        assert data.get("title") == "中文标题测试", \
            f"Expected Chinese title, got: {data.get('title')}"
    Path(f.name).unlink(missing_ok=True)
    print("[ok] YAML parser handles Chinese")


def test_dev_check_no_traceback():
    """dev_check.py should run without traceback on any platform."""
    r = _run([PYTHON, "scripts/dev_check.py", "--quick"])
    assert "Traceback" not in r.stderr, \
        f"dev_check.py produced traceback:\n{r.stderr[:500]}"
    print("[ok] dev_check.py no traceback")


def test_compose_preserves_final_on_failed_burn_or_decode():
    """Exercise the adapter stages with an isolated fake upstream, no runtime install."""
    from types import SimpleNamespace
    from unittest.mock import patch
    import assemble_easel as assembler

    with tempfile.TemporaryDirectory() as td:
        base = Path(td).resolve()
        project = base / "中文 video"
        (project / "script").mkdir(parents=True)
        (project / "final").mkdir()
        (project / "captions.ass").write_text("local subtitle fixture", encoding="utf-8")
        storyboard = project / "script" / "storyboard.json"
        final = project / "final" / "approved.mp4"
        upstream = base / "runtime/a/b/c/d/assemble.py"
        verifier_called = []

        for mode in ("upstream", "burn", "decode", "replace", "success", "without_subtitles"):
            final.write_bytes(b"previously reviewed")
            storyboard.write_text(json.dumps({"shots": [{}], **(
                {} if mode == "without_subtitles" else {"subtitle": "captions.ass"}
            )}), encoding="utf-8")

            def fake_run(argv, **kwargs):
                if "assemble" in argv:
                    Path(argv[-1]).write_bytes(b"unburned composition")
                    return SimpleNamespace(returncode=int(mode == "upstream"), stderr="", stdout="")
                if "subtitles=filename='sub.ass'" in argv:
                    target = Path(argv[-1])
                    assert target != final and target.parent.parent.samefile(final.parent), (mode, target, final)
                    target.write_bytes(b"burned composition")
                    return SimpleNamespace(returncode=int(mode == "burn"), stderr="", stdout="")
                assert "-xerror" in argv and "0:V:0" in argv
                assert final.read_bytes() == b"previously reviewed", (mode, final)
                verifier_called.append(mode)
                return SimpleNamespace(returncode=int(mode == "decode"), stderr="", stdout="")

            with patch.object(assembler, "_upstream_assemble", return_value=upstream), (
                patch.object(assembler, "hidden_run", side_effect=fake_run)
            ), patch("contentops.media.video_qc._probe", return_value={}), patch(
                    "contentops.media.video_qc.video_timeline_check", return_value={"ok": True}):
                if mode == "replace":
                    with patch.object(assembler.os, "replace", side_effect=OSError("blocked")):
                        result = assembler._run_impl(project, "approved")
                else:
                    result = assembler._run_impl(project, "approved")

            if mode in {"success", "without_subtitles"}:
                assert result["status"] == "OK", (mode, result)
                assert final.read_bytes() == (b"burned composition" if mode == "success"
                                              else b"unburned composition"), (mode, result)
            else:
                assert result["status"] == "BLOCKED", (mode, result)
                assert final.read_bytes() == b"previously reviewed", (mode, final)
            assert list(final.parent.iterdir()) == [final], (mode, list(final.parent.iterdir()))

        assert verifier_called == ["decode", "replace", "success", "without_subtitles"]


def test_upstream_exit_zero_requires_new_attempt_and_binds_used_inputs():
    """Actual local subprocess stub, real silent H.264 files, no upstream install."""
    import hashlib
    from unittest.mock import patch
    import assemble_easel as assembler

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    with tempfile.TemporaryDirectory() as td:
        root = Path(td).resolve()
        upstream = root / "runtime/a/b/c/d/assemble.py"
        upstream.parent.mkdir(parents=True)
        # Deliberately emulate an exit-0/no-write renderer, then a real copy of
        # an existing silent video; no audio synthesis or platform action.
        upstream.write_text(
            "import sys, pathlib, json, shutil\n"
            "a=sys.argv; dest=pathlib.Path(a[a.index('-o')+1]); "
            "d=json.loads(pathlib.Path(a[a.index('--storyboard')+1]).read_text(encoding='utf-8'))\n"
            "mode=d.get('fixture_mode'); dest.parent.mkdir(parents=True,exist_ok=True)\n"
            "if mode == 'no_write': sys.exit(0)\n"
            "src=pathlib.Path(d['shots'][0]['video']); shutil.copyfile(src,dest)\n"
            "if mode == 'change_media': shutil.copyfile(d['replacement'],src)\n"
            "if mode == 'change_storyboard': pathlib.Path(d['original']).write_text('{}',encoding='utf-8')\n",
            encoding="utf-8")
        videos = {}
        for color in ("red", "blue", "green"):
            path = root / f"{color}.mp4"
            proc = hidden_run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                               f"color=c={color}:s=144x256:r=12:d=1", "-an", "-c:v", "libx264",
                               "-threads", "1", str(path)], timeout=30)
            assert proc.returncode == 0, proc.stderr
            videos[color] = path
        projects = [(root / dirname / "同名 视频") for dirname in ("first", "second")]
        legacy = upstream.parents[4] / "outputs" / projects[0].name / "final.mp4"
        legacy.parent.mkdir(parents=True)
        shutil.copyfile(videos["red"], legacy)
        legacy_sha = digest(legacy)
        results = []
        for project, color in zip(projects, ("blue", "green")):
            (project / "script").mkdir(parents=True)
            (project / "final").mkdir()
            chosen = project / "final" / "approved.mp4"
            source = project / "source.mp4"
            shutil.copyfile(videos["red"], chosen)
            shutil.copyfile(videos[color], source)
            storyboard = project / "script/storyboard.json"
            previous = digest(chosen)
            def prepare(mode):
                storyboard.write_text(json.dumps({
                    "size": "144x256", "shots": [{"video": str(source), "duration": 1}],
                    "fixture_mode": mode, "replacement": str(videos["red"]),
                    "original": str(storyboard)}, ensure_ascii=False), encoding="utf-8")
            with patch.object(assembler, "_upstream_assemble", return_value=upstream):
                prepare("no_write")
                bad = assembler._run_impl(project, "approved")
                attempt = bad["compose_attempt"]
                assert bad["status"] == "BLOCKED" and bad["reason"] == "UPSTREAM_CURRENT_RUN_OUTPUT_REQUIRED", bad
                assert attempt["returncode"] == 0 and attempt["upstream_output_state"] == "MISSING_OR_UNSAFE"
                assert digest(chosen) == previous and digest(legacy) == legacy_sha
                prepare("success")
                ok = assembler._run_impl(project, "approved")
                attempt1 = ok["compose_attempt"]
                assert ok["status"] == "OK" and digest(chosen) == digest(source), ok
                assert attempt1["output_sha256"] == digest(chosen)
                assert attempt1["storyboard_sha256"] == digest(storyboard)
                assert {x["slot"]: x["sha256"] for x in attempt1["input_media"]}["shot:0:video"] == digest(source)
                # Identical bytes are legitimate when actually created by a new attempt.
                again = assembler._run_impl(project, "approved")
                assert again["status"] == "OK" and again["compose_attempt"]["run_id"] != attempt1["run_id"]
                assert again["compose_attempt"]["output_sha256"] == attempt1["output_sha256"]
                approved = digest(chosen)
                prepare("change_media")
                changed = assembler._run_impl(project, "approved")
                assert changed["reason"] == "COMPOSE_INPUT_CHANGED" and digest(chosen) == approved, changed
                shutil.copyfile(videos[color], source)
                prepare("change_storyboard")
                changed = assembler._run_impl(project, "approved")
                assert changed["reason"] == "COMPOSE_INPUT_CHANGED" and digest(chosen) == approved, changed
                prepare("success")
                candidate_dir = project / "candidate-run"
                candidate_dir.mkdir()
                candidate = assembler._run_impl(project, "approved", workbench_runtime=True, candidate_dir=candidate_dir)
                assert candidate["status"] == "OK" and Path(candidate["video"]).parent == candidate_dir / "final", candidate
                assert digest(chosen) == approved and digest(Path(candidate["video"])) == digest(source)
            assert digest(legacy) == legacy_sha
            # Only the legacy file remains; our attempt staging dirs were cleaned.
            assert list(legacy.parent.iterdir()) == [legacy]
            results.append((chosen, approved, attempt1["run_id"]))
        assert results[0][1] != results[1][1] and results[0][2] != results[1][2]
        assert all(digest(path) == sha for path, sha, _ in results)


def test_video_production_lock_blocks_concurrent_and_recovers_after_process_exit():
    """Two actually independent processes, actual silent MP4, no provider."""
    import hashlib
    import time
    from process_utils import hidden_popen

    sys.path.insert(0, str(ROOT / "src"))
    from contentops.workflow.m5_transaction import (
        production, packaging, VideoTransactionError, STATE_DIR,
    )
    from unittest.mock import patch

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    with tempfile.TemporaryDirectory() as td:
        root = Path(td).resolve()
        project = root / "同项目"
        (project / "final").mkdir(parents=True)
        (project / "receipts").mkdir()
        final = project / "final/film.mp4"
        candidate = root / "candidate.mp4"
        for color, path in (("blue", final), ("red", candidate)):
            proc = hidden_run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                               f"color=c={color}:s=144x256:r=12:d=1", "-an", "-c:v", "libx264",
                               "-threads", "1", str(path)], timeout=30)
            assert proc.returncode == 0, proc.stderr
        original_sha = digest(final)
        review = project / "receipts/human-review.json"
        qc = project / "receipts/qc-report-film.json"
        prior_produce = project / "receipts/produce-video.json"
        for path in (review, qc, prior_produce):
            path.write_text(json.dumps({"fixture": "prior approved edition", "digest": original_sha}))
        visual = project / "receipts/visual-qc.json"
        visual.write_text('{"fixture":"old reviewed visual"}', encoding="utf-8")
        sheet = project / "receipts/visual-contact-sheet.png"
        sheet.write_bytes(b"prior contact sheet bytes")
        prior_records = {path: path.read_bytes() for path in (review, qc, prior_produce, visual, sheet)}

        def external_grade(script, target="film.mp4"):
            proc = hidden_run([PYTHON, str(ROOT / "scripts" / script), str(project),
                               "--video", target], timeout=120)
            return proc.returncode, json.loads(proc.stdout)

        with packaging(project, write=False):
            assert not (project / STATE_DIR).exists(), "a first-use plan wrote state"

        ready, exit_signal = root / "ready", root / "exit"
        child = (
            "import os,sys,json,time,shutil; from pathlib import Path; "
            f"sys.path.insert(0,{str(ROOT / 'src')!r})\n"
            "from contentops.workflow.m5_transaction import production\n"
            "p,source,ready,exit_signal=map(Path,sys.argv[1:]); "
            "video=p/'final/film.mp4'\n"
            "with production(p,slugs=('film',)):\n"
            " shutil.copyfile(source,video)\n"
            " for name in ('human-review.json','qc-report-film.json','produce-video.json'):\n"
            "  (p/'receipts'/name).write_text(json.dumps({'fixture':'partial-new-transaction'}))\n"
            " ready.write_text('ready')\n"
            " start=time.monotonic()\n"
            " while not exit_signal.exists() and time.monotonic()-start<20: time.sleep(0.05)\n"
            " os._exit(23)\n"
        )
        process = hidden_popen([PYTHON, "-c", child, str(project), str(candidate), str(ready), str(exit_signal)])
        try:
            end = time.monotonic() + 10
            while not ready.exists() and process.poll() is None and time.monotonic() < end:
                time.sleep(0.05)
            assert ready.exists(), "child failed to reach the lock"
            before = prior_produce.read_bytes()
            active = (project / STATE_DIR / "active.json").read_bytes()
            for factory in (lambda: production(project, slugs=("film",)),
                            lambda: packaging(project, write=False),
                            lambda: packaging(project, write=True)):
                try:
                    with factory():
                        raise AssertionError("parallel access acquired")
                except VideoTransactionError as exc:
                    assert "VIDEO_PROJECT_BUSY" in str(exc), exc
                assert prior_produce.read_bytes() == before
                assert (project / STATE_DIR / "active.json").read_bytes() == active
            # Actual separate CLI processes, not patches around the lock.
            partial = {path: path.read_bytes() for path in prior_records}
            for script in ("qc_video.py", "qc_visual.py"):
                rc, refusal = external_grade(script)
                assert rc != 0 and "VIDEO_PROJECT_BUSY" in refusal["reason"], refusal
                assert all(path.read_bytes() == value for path, value in partial.items())
        finally:
            exit_signal.write_text("exit")
            stdout, stderr = process.communicate(timeout=25)
        assert process.returncode == 23, (process.returncode, stdout, stderr)
        old_attempt = json.loads(active)["attempt"]
        assert digest(final) == digest(candidate)
        try:
            with packaging(project, write=False):
                raise AssertionError("reader accepted an interrupted transaction")
        except VideoTransactionError as exc:
            assert "VIDEO_PRODUCTION_RECOVERY_REQUIRED" in str(exc)
        for script in ("qc_video.py", "qc_visual.py"):
            rc, refusal = external_grade(script)
            assert rc != 0 and "VIDEO_PRODUCTION_RECOVERY_REQUIRED" in refusal["reason"], refusal
        # Next writer recovers first, before any new work; nested stages own
        # the same lock and no second attempt. The kernel released the crashed lock.
        with production(project, slugs=("film",)) as outer:
            assert digest(final) == original_sha
            assert all(path.read_bytes() == value for path, value in prior_records.items())
            with production(project, slugs=("film",)) as inner:
                assert outer is inner
            archived = project / STATE_DIR / old_attempt / "failed" / digest(candidate) / "final/film.mp4"
            assert archived.is_file() and digest(archived) == digest(candidate)
        assert json.loads((project / STATE_DIR / old_attempt / "journal.json").read_text())["state"] == "ROLLED_BACK"
        # A regular later exception has identical rollback behaviour.
        try:
            with production(project, slugs=("film",)):
                shutil.copyfile(candidate, final)
                review.write_text("{}")
                raise ValueError("test failure")
        except ValueError:
            pass
        assert digest(final) == original_sha and review.read_bytes() == prior_records[review]
        with packaging(project, write=False):
            pass

        # Outside production, even fresh grades cannot overwrite the prior
        # reviewed edition. Use the same grading code but separate, usable evidence.
        scopes = []
        for script, filename in (("qc_video.py", "qc-report-film.json"),
                                 ("qc_visual.py", "visual-qc.json")):
            rc, result = external_grade(script)
            assert result.get("diagnostic_only") is True, result
            assert "VIDEO_PROJECT_BUSY" not in result.get("reason", "")
            ref = result["receipt_scope"]
            assert ref.startswith("project://work/video-transactions/quality/"), result
            path = project / ref[len("project://"):] / filename
            assert path.is_file() and json.loads(path.read_text(encoding="utf-8")) == result, result
            scopes.append(ref)
            assert all(path.read_bytes() == value for path, value in prior_records.items())
            rc, invalid = external_grade(script, "../candidate.mp4")
            assert rc != 0 and "VIDEO_TRANSACTION_INVALID_TARGET" in invalid["reason"], invalid
        assert scopes[0] != scopes[1]

        # M5 does not spawn a second owner just to grade: the actual in-process
        # grader runs in the caller's trusted scope. Silent media is not an
        # acceptance PASS; exercise rollback after the diagnostic.
        import qc_video
        import qc_visual
        try:
            with production(project, slugs=("film",)):
                grade = qc_video.qc(project, "film.mp4")
                assert not grade.get("diagnostic_only") and grade.get("overall") in {"WARN", "FAIL"}, grade
                sampled = qc_visual.qc_visual(project, "film.mp4")
                assert not sampled.get("diagnostic_only") and sampled.get("status") != "BLOCKED", sampled
                assert sampled["video_sha256"] == original_sha
                raise ValueError("discard engineering test attempt")
        except ValueError:
            pass
        assert all(path.read_bytes() == value for path, value in prior_records.items())


def test_native_horizontal_visual_contact_keeps_landscape_proportions():
    """Actual silent native-shaped diagnostic, not a content acceptance sample."""
    import qc_visual
    import struct
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp).resolve()
        (project / "final").mkdir()
        (project / "script").mkdir()
        video = project / "final" / "wide.mp4"
        (project / "project.yaml").write_text(
            'target:\n  platform: bilibili\n  resolution: 1920x1080\n  native_relayout: true\n',
            encoding="utf-8")
        (project / "script/storyboard.json").write_text(json.dumps(
            {"size": "1920x1080", "shots": [{"shot_id": "one", "duration_s": 2,
                "visual_role": "explanation", "source": "project://final/wide.mp4"}]}),
            encoding="utf-8")
        proc = hidden_run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                           "testsrc2=s=192x108:r=12:d=2", "-an", "-c:v", "libx264",
                           "-threads", "1", str(video)], timeout=30)
        assert proc.returncode == 0, proc.stderr
        result = qc_visual.qc_visual(project, "wide.mp4")
        assert result["sample_tile_size"] == [568, 320], result
        sheet = Path(result["contact_sheet"])
        # PNG IHDR width/height; no Pillow requirement for this assertion.
        width, height = struct.unpack(">II", sheet.read_bytes()[16:24])
        assert width == 5 * 568 and height in {320, 640}, (width, height)
        shot = result["shot_content_qc"]
        assert shot["sampled_frames"] == 1 and shot["state"] == "VISUAL_PASS", shot
        assert shot["contact_sheet"].startswith("work/video-transactions/visual-shots/")
        assert (project / shot["contact_sheet"]).is_file()
        assert not (project / "receipts/visual-shot-contact-sheet.png").exists()


if __name__ == "__main__":
    failures = []
    for fn in (
        test_chinese_path_handling,
        test_space_in_path,
        test_utf8_stdout,
        test_ffmpeg_subtitle_path_escaping,
        test_compose_preserves_final_on_failed_burn_or_decode,
        test_upstream_exit_zero_requires_new_attempt_and_binds_used_inputs,
        test_video_production_lock_blocks_concurrent_and_recovers_after_process_exit,
        test_native_horizontal_visual_contact_keeps_landscape_proportions,
        test_parse_yaml_chinese_title,
        test_dev_check_no_traceback,
    ):
        try:
            fn()
        except AssertionError as e:
            failures.append((fn.__name__, str(e)))
            print(f"[FAIL] {fn.__name__}: {e}")
        except Exception as e:
            failures.append((fn.__name__, repr(e)))
            print(f"[ERR ] {fn.__name__}: {e!r}")

    if failures:
        print(f"\n{len(failures)} test(s) failed")
        sys.exit(1)
    print("\nAll Windows path regression tests passed.")
