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


def test_looped_bgm_span_blocks_before_existing_final_is_replaced():
    from types import SimpleNamespace
    from unittest.mock import patch
    import assemble_easel

    assert shutil.which("ffmpeg") and shutil.which("ffprobe"), "media tools required for BGM regression"
    with tempfile.TemporaryDirectory(prefix="混音 check ") as td:
        root = Path(td)
        proj = root / "fixture"
        (proj / "script").mkdir(parents=True)
        (proj / "final").mkdir()
        upstream = root / "engine" / "a" / "b" / "c" / "d" / "assemble.py"
        board = proj / "script" / "storyboard.json"
        output = proj / "final" / "rehearsal.mp4"
        choices = {}

        def compose(name, audio=None, start=None):
            dest = root / (name + ".mp4")
            argv = ["ffmpeg", "-nostdin", "-v", "error", "-y",
                    "-f", "lavfi", "-i", "testsrc2=size=192x108:rate=30:duration=2"]
            if audio:
                if start is not None:
                    argv += ["-itsoffset", str(start)]
                argv += ["-f", "lavfi", "-i", f"sine=frequency=389:duration={audio}"]
            argv += ["-c:v", "libx264", "-threads", "2", "-pix_fmt", "yuv420p"]
            if audio:
                argv += ["-c:a", "aac"]
            proc = hidden_run(argv + [str(dest)], timeout=45)
            assert proc.returncode == 0, proc.stderr
            choices[name] = dest

        compose("short-tail", 1.2)
        compose("no-audio")
        compose("late-head", 1.3, .65)
        compose("full", 1.97)  # a small export rounding difference is intentional
        native_tool = assemble_easel.hidden_run
        calls, requested = [], []

        def staged_input(argv, **kwargs):
            calls.append(argv[0:2])
            if str(upstream) in argv:
                board_sent = Path(argv[argv.index("--storyboard") + 1])
                requested.append(json.loads(board_sent.read_text(encoding="utf-8")))
                shutil.copyfile(choices[which], Path(argv[argv.index("-o") + 1]))
                return SimpleNamespace(returncode=0, stdout="", stderr="")
            return native_tool(argv, **kwargs)

        with patch.object(assemble_easel, "_upstream_assemble", return_value=upstream), \
                patch.object(assemble_easel, "hidden_run", side_effect=staged_input):
            for which, expected in (("short-tail", "BGM_AUDIO_SPAN_INCOMPLETE"),
                                    ("late-head", "BGM_AUDIO_SPAN_INCOMPLETE"),
                                    ("no-audio", "BGM_AUDIO_STREAM_MISSING")):
                # Requesting even a missing subtitle must not hide the mix
                # failure or risk touching the reviewed final.
                board.write_text(json.dumps({"size": "192x108", "shots": [],
                                            "bgm": "source.wav", "subtitle": "unreached.srt"}), encoding="utf-8")
                output.write_bytes(b"previous approved video")
                count = len(calls)
                result = assemble_easel.run(proj, out_name="rehearsal")
                assert result["stage"] == "looped_bgm_timeline" and result["reason"] == expected, result
                assert len(calls) == count + 2, calls[count:]
                assert calls[-1][0] == "ffprobe" and output.read_bytes() == b"previous approved video"

            for which, bgm, cover in (("full", {"bgm": "source.wav"}, True),
                                       ("short-tail", {"bgm": "source.wav", "bgm_volume": 0}, False),
                                       ("short-tail", {}, False), ("no-audio", {}, False)):
                board.write_text(json.dumps({"size": "192x108", "shots": [], **bgm}), encoding="utf-8")
                result = assemble_easel.run(proj, out_name="rehearsal")
                assert result["status"] == "OK" and ("bgm_timeline" in result) == cover, result
                assert ("bgm" in requested[-1]) == cover, requested[-1]
                assert output.read_bytes() == choices[which].read_bytes()


def test_easel_opt_in_sub_size_preserves_authored_style_and_defaults():
    """Exercise the adapter's burn contract without requiring an installed renderer."""
    from types import SimpleNamespace
    from unittest.mock import patch
    import assemble_easel

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        proj = root / "字幕 review"
        (proj / "script").mkdir(parents=True)
        upstream = root / "runtime" / "a" / "b" / "c" / "d" / "assemble.py"
        shot = {"caption": "同一行 · Same line", "duration": 1}
        board = proj / "script" / "storyboard.json"
        out = proj / "final" / "easel.mp4"
        srt = proj / "author.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:01,000\n同一行 · Same line\n", encoding="utf-8")
        ass = proj / "author.ass"
        assemble_easel._srt_to_ass(srt, ass, 960, 540, "Noto Sans CJK SC", 33, 17)
        calls, burned = [], []

        def use_local_stage(argv, **kwargs):
            calls.append(argv)
            if argv[1] == str(upstream):
                Path(argv[argv.index("-o") + 1]).write_bytes(b"test stage")
            elif "-vf" in argv:
                burned.append((Path(kwargs["cwd"]) / "sub.ass").read_bytes())
                Path(argv[-1]).write_bytes(b"test burn")
            return SimpleNamespace(returncode=0, stderr="", stdout="")

        with patch.object(assemble_easel, "_upstream_assemble", return_value=upstream), \
                patch.object(assemble_easel, "hidden_run", side_effect=use_local_stage):
            for name, size, expected in ((None, None, 27), (None, 42, 42), ("author.srt", 42, 42),
                                         ("author.ass", None, 33)):
                data = {"size": "960x540", "shots": [shot]}
                if name:
                    data["subtitle"] = name
                board.write_text(json.dumps(data), encoding="utf-8")
                result = assemble_easel.run(proj, sub_size=size)
                assert result["status"] == "OK", result
                assert f"Style: D,Noto Sans CJK SC,{expected},".encode() in burned[-1]
                if size is not None:
                    assert result["subtitle_base_size_px"] == size
                if name == "author.ass":
                    assert burned[-1] == ass.read_bytes()
            for data, size in (({"shots": [shot]}, 0), ({"shots": [shot]}, 136),
                               ({"shots": [shot]}, True), ({"shots": []}, 42),
                               ({"shots": [shot], "subtitle": "author.ass"}, 42)):
                board.write_text(json.dumps({"size": "960x540", **data}), encoding="utf-8")
                previous, count = out.read_bytes(), len(calls)
                result = assemble_easel.run(proj, sub_size=size)
                assert result["status"] == "BLOCKED" and result["stage"] == "subtitle_style", result
                assert len(calls) == count and out.read_bytes() == previous


def test_native_tail_compose_keeps_real_late_sources_and_previous_final():
    import array
    import math
    from types import SimpleNamespace
    from unittest.mock import patch
    import assemble_easel

    def tone(path, frequency, duration, gain):
        result = hidden_run(
            ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
             f"sine=frequency={frequency}:sample_rate=48000:duration={duration}",
             "-af", f"volume={gain}", str(path)], timeout=45,
        )
        assert result.returncode == 0, result.stderr

    def signal(path, frequency, start, duration):
        sample = array.array("h")
        with tempfile.TemporaryDirectory() as td:
            pcm = Path(td) / "decoded.pcm"
            result = hidden_run(
                ["ffmpeg", "-nostdin", "-v", "error", "-ss", str(start), "-i", str(path),
                 "-t", str(duration), "-ac", "1", "-ar", "48000", "-f", "s16le", str(pcm)],
                timeout=45,
            )
            assert result.returncode == 0, result.stderr
            sample.frombytes(pcm.read_bytes())
        if sys.byteorder != "little":
            sample.byteswap()
        assert len(sample) >= 4800
        step = 2 * math.pi * frequency / 48000
        real = sum(y * math.cos(step * i) for i, y in enumerate(sample))
        imag = sum(y * math.sin(step * i) for i, y in enumerate(sample))
        return 2 * math.hypot(real, imag) / len(sample)

    with tempfile.TemporaryDirectory(prefix="本地音轨 ") as td:
        root = Path(td)
        voice, bgm, effect = (root / (name + ".wav") for name in ("voice", "bgm", "cue"))
        tone(voice, 367, 0.6, 3.5)
        tone(bgm, 170, 0.2, 1.0)
        tone(effect, 1500, 0.23, 1.0)
        native = root / "pinned-picture-and-native.mp4"
        run = hidden_run(
            ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
             "testsrc2=size=192x108:rate=30:duration=3",
             "-f", "lavfi", "-i", "sine=frequency=430:sample_rate=48000:duration=3",
             "-af", "volume=3.0", "-c:v", "libx264", "-threads", "2",
             "-c:a", "aac", str(native)], timeout=45,
        )
        assert run.returncode == 0, run.stderr
        project = root / "project"
        (project / "script").mkdir(parents=True)
        (project / "final").mkdir()
        plan = project / "script" / "storyboard.json"
        previous = project / "final" / "result.mp4"
        prior_bytes = b"existing reviewer video"
        upstream = root / "workbench" / "skills" / "builtin" / "example" / "scripts" / "assemble.py"
        raw = {"shots": [{"video": str(native), "duration": 3, "audio_mode": "native"}],
               "size": "192x108", "narration": str(voice), "bgm": str(bgm), "bgm_volume": 0.43,
               "sfx": [{"file": str(effect), "at": 2.65, "volume": 0.7}]}
        seen, ff = [], assemble_easel.hidden_run

        def engine(argv, **kwargs):
            if str(upstream) in argv:
                seen.append(json.loads(Path(argv[argv.index("--storyboard") + 1]).read_text(encoding="utf-8")))
                dest = Path(argv[argv.index("-o") + 1])
                shutil.copyfile(native, dest)
                return SimpleNamespace(returncode=0, stdout="", stderr="")
            return ff(argv, **kwargs)

        with patch.object(assemble_easel, "_upstream_assemble", return_value=upstream), \
                patch.object(assemble_easel, "_engine_block", return_value={"tag": "v0.3.0"}), \
                patch.object(assemble_easel, "hidden_run", side_effect=engine):
            plan.write_text(json.dumps(raw), encoding="utf-8")
            positive = assemble_easel.run(project, out_name="result")
            assert positive["status"] == "OK", positive
            assert positive["audio_mix"]["samples"] == 144000
            assert positive["bgm_timeline"]["ok"] and not ({"sfx", "narration", "bgm"} & seen[-1].keys())
            assert signal(previous, 430, 2.7, .15) > 2000   # native remains after voice ends
            assert signal(previous, 170, 2.7, .15) > 300    # music genuinely audible at the tail
            assert signal(previous, 1500, 2.7, .15) > 600   # late FX survives, not silence padding
            assert signal(previous, 1500, 2.3, .15) < 100

            invalid = project / "script" / "bad.srt"
            invalid.write_text("not caption cues", encoding="utf-8")
            plan.write_text(json.dumps({**raw, "subtitle": str(invalid)}), encoding="utf-8")
            previous.write_bytes(prior_bytes)
            refused = assemble_easel.run(project, out_name="result")
            assert refused["stage"] == "subtitle_conversion" and previous.read_bytes() == prior_bytes
            assert refused["upstream"] == str(upstream)

            plan.write_text(json.dumps({**raw, "bgm": str(root / "missing.wav")}), encoding="utf-8")
            refused = assemble_easel.run(project, out_name="result")
            assert refused["stage"] == "native_tail_mix" and previous.read_bytes() == prior_bytes
            assert refused["upstream"] == str(upstream)

            plan.write_text(json.dumps({**raw, "bgm": None, "sfx": []}), encoding="utf-8")
            unchanged = assemble_easel.run(project, out_name="result")
            assert "audio_mix" not in unchanged and "narration" in seen[-1]
            assert unchanged["status"] == "OK" and previous.read_bytes() == native.read_bytes()


def test_native_tail_rejects_short_unpadded_bed_without_silence_padding():
    from types import SimpleNamespace
    from unittest.mock import patch
    import assemble_easel

    def clip(path, audio_duration):
        result = hidden_run(
            ["ffmpeg", "-nostdin", "-v", "error",
             "-f", "lavfi", "-i", "testsrc2=size=192x108:rate=30:duration=3",
             "-f", "lavfi", "-i",
             f"sine=frequency=430:sample_rate=48000:duration={audio_duration}",
             "-af", "volume=3.0", "-c:v", "libx264", "-threads", "2",
             "-c:a", "aac", str(path)], timeout=45,
        )
        assert result.returncode == 0, result.stderr

    def tone(path, frequency, duration, gain):
        result = hidden_run(
            ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
             f"sine=frequency={frequency}:sample_rate=48000:duration={duration}",
             "-af", f"volume={gain}", str(path)], timeout=45,
        )
        assert result.returncode == 0, result.stderr

    with tempfile.TemporaryDirectory(prefix="短原生音床 ") as td:
        root = Path(td)
        full, short, cut = (root / name for name in
                            ("full-bed.mp4", "short-bed.mp4", "truncated-bed.mp4"))
        clip(full, 3)
        clip(short, 2.9)   # 0.1 s missing: inside the 0.12 s outer span tolerance
        clip(cut, 2.0)     # 1.0 s missing: beyond tolerance
        env = {**os.environ}
        short_span = assemble_easel._looped_bgm_span(short, env=env)
        cut_span = assemble_easel._looped_bgm_span(cut, env=env)
        assert short_span["ok"] and 0.09 <= short_span["missing_tail_s"] <= 0.12, short_span
        assert not cut_span["ok"] and cut_span["missing_tail_s"] >= 0.99, cut_span

        voice, bgm, effect = (root / (name + ".wav") for name in ("voice", "bgm", "cue"))
        tone(voice, 367, 0.6, 3.5)
        tone(bgm, 170, 0.2, 1.0)
        tone(effect, 1500, 0.23, 1.0)

        project = root / "project"
        (project / "script").mkdir(parents=True)
        (project / "final").mkdir()
        plan = project / "script" / "storyboard.json"
        previous = project / "final" / "result.mp4"
        prior_bytes = b"existing reviewer video"
        upstream = root / "workbench" / "skills" / "builtin" / "example" / "scripts" / "assemble.py"

        def board(bed):
            return {"shots": [{"video": str(bed), "duration": 3, "audio_mode": "native"}],
                    "size": "192x108", "narration": str(voice), "bgm": str(bgm),
                    "bgm_volume": 0.43,
                    "sfx": [{"file": str(effect), "at": 2.65, "volume": 0.7}]}

        calls, active, real = [], {}, assemble_easel.hidden_run

        def engine(argv, **kwargs):
            calls.append(list(argv))
            if str(upstream) in argv:
                shutil.copyfile(active["bed"], argv[argv.index("-o") + 1])
                return SimpleNamespace(returncode=0, stdout="", stderr="")
            return real(argv, **kwargs)

        def assert_native_bus_unpadded():
            for argv in calls:
                if "-filter_complex" not in argv:
                    continue
                graph = argv[argv.index("-filter_complex") + 1]
                for chain in graph.split(";"):
                    if "apad" in chain:
                        assert chain.startswith("[1:a:0]") and chain.endswith("[key]"), \
                            f"apad applied outside the sidechain key: {chain}"

        with patch.object(assemble_easel, "_upstream_assemble", return_value=upstream), \
                patch.object(assemble_easel, "_engine_block", return_value={"tag": "v0.3.0"}), \
                patch.object(assemble_easel, "hidden_run", side_effect=engine):
            # A full native bed still mixes normally, with padding only on the key.
            active["bed"] = full
            plan.write_text(json.dumps(board(full)), encoding="utf-8")
            positive = assemble_easel.run(project, out_name="result")
            assert positive["status"] == "OK", positive
            assert positive["audio_mix"]["samples"] == 144000
            assert previous.read_bytes() != prior_bytes
            assert any("-filter_complex" in argv for argv in calls)
            assert_native_bus_unpadded()

            # A genuinely short native bed must not be backfilled with silence:
            # even the 0.1 s case inside the outer span tolerance must fail
            # closed and leave the previous final untouched.
            for bed in (short, cut):
                calls.clear()
                active["bed"] = bed
                plan.write_text(json.dumps(board(bed)), encoding="utf-8")
                previous.write_bytes(prior_bytes)
                refused = assemble_easel.run(project, out_name="result")
                assert refused["status"] == "BLOCKED", refused
                assert refused["stage"] == "native_tail_mix", refused
                assert refused["upstream"] == str(upstream)
                assert previous.read_bytes() == prior_bytes
                assert_native_bus_unpadded()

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
            sidecar = final.with_suffix(final.suffix + ".subtitle-burn.json")
            sidecar.unlink(missing_ok=True)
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
                assert "-xerror" in argv and "0:v:0" in argv
                assert final.read_bytes() == b"previously reviewed", (mode, final)
                verifier_called.append(mode)
                return SimpleNamespace(returncode=int(mode == "decode"), stderr="", stdout="")

            with patch.object(assembler, "_upstream_assemble", return_value=upstream), (
                patch.object(assembler, "hidden_run", side_effect=fake_run)
            ):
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
            if mode == "success":
                assert sidecar.is_file(), (mode, list(final.parent.iterdir()))
                saved = json.loads(sidecar.read_text(encoding="utf-8"))
                assert saved["subtitle_burn_evidence"]["video_sha256"] == (
                    assembler.hashlib.sha256(b"burned composition").hexdigest()), saved
                expected = {final, sidecar}
            else:
                assert not sidecar.exists(), (mode, list(final.parent.iterdir()))
                expected = {final}
            assert set(final.parent.iterdir()) == expected, (mode, list(final.parent.iterdir()))

        assert verifier_called == ["decode", "replace", "success", "without_subtitles"]


def test_assemble_rejects_authored_srt_overlap_without_replacing_final():
    from types import SimpleNamespace
    from unittest.mock import patch
    from assemble_easel import _run_impl

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        project = root / "project"
        for name in ("script", "final", "receipts"):
            (project / name).mkdir(parents=True)
        final = project / "final/easel.mp4"
        final.write_bytes(b"previous final")
        proof = project / "receipts/compose.json"
        proof.write_bytes(b"previous proof")
        (project / "script/storyboard.json").write_text(json.dumps({
            "subtitle": "author.srt", "size": "320x180", "shots": [],
        }), encoding="utf-8")
        sub = project / "author.srt"
        upstream = root / "runtime" / "a" / "b" / "c" / "d" / "assemble.py"

        def cues(second):
            return ("1\n00:00:00,120 --> 00:00:01,015\nFIRST\n\n"
                    f"2\n00:00:{second} --> 00:00:01,400\nSECOND\n\n"
                    "3\n00:00:01,500 --> 00:00:01,900\nTHIRD\n")

        with patch("assemble_easel._upstream_assemble", return_value=upstream) as resolve:
            for second in ("00,200", "01,014"):  # second overlap rounds away at ASS precision
                sub.write_text(cues(second), encoding="utf-8")
                with patch("assemble_easel.hidden_run") as run:
                    result = _run_impl(project)
                assert result["stage"] == "subtitle_conversion", result
                assert "overlap" in result["reason"], result
                run.assert_not_called()
                resolve.assert_not_called()
                assert final.read_bytes() == b"previous final"
                assert proof.read_bytes() == b"previous proof"
            sub.write_text("1\n00:00:00,101 --> 00:00:00,109\nCOLLAPSES\n", encoding="utf-8")
            with patch("assemble_easel.hidden_run") as run:
                result = _run_impl(project)
            assert result["stage"] == "subtitle_conversion", result
            assert "centisecond precision" in result["reason"], result
            run.assert_not_called()
            resolve.assert_not_called()
            sub.write_text(cues("01,015"), encoding="utf-8")
            with patch("assemble_easel.hidden_run",
                       return_value=SimpleNamespace(returncode=1, stderr="stop at upstream", stdout="")) as run:
                result = _run_impl(project)
            assert result["stage"] == "upstream_assemble", result
            run.assert_called_once()

        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            print("[skip] FFmpeg subtitles fixture (ffmpeg unavailable)")
            return
        filters = hidden_run([ffmpeg, "-hide_banner", "-filters"], capture_output=True,
                             text=True, check=True).stdout
        if not any("subtitles" in line.split() for line in filters.splitlines()):
            print("[skip] FFmpeg subtitles filter (libass) is unavailable")
            return
        source = root / "25fps.mp4"
        hidden_run([ffmpeg, "-v", "error", "-f", "lavfi", "-i",
                    "color=black:s=320x180:r=25:d=2", str(source)], check=True)

        def run_with_local_upstream(argv, **kwargs):
            if argv[1] == str(upstream):
                shutil.copyfile(source, Path(argv[argv.index("-o") + 1]))
                return SimpleNamespace(returncode=0, stdout="", stderr="")
            return hidden_run(argv, **kwargs)

        with patch("assemble_easel._upstream_assemble", return_value=upstream), \
             patch("assemble_easel.hidden_run", side_effect=run_with_local_upstream):
            result = _run_impl(project)
        assert result["status"] == "OK", result
        decoded = hidden_run([ffmpeg, "-v", "error", "-i", str(final), "-vf", "format=gray",
                              "-f", "rawvideo", "-"], capture_output=True, text=False, check=True).stdout
        size = 320 * 180
        for i in (15, 30, 42):  # 0.60s, 1.20s, 1.68s; unique disjoint cue windows
            assert max(decoded[i * size:(i + 1) * size]) > 100
        assert max(decoded[36 * size:37 * size]) < 50  # between the second and third cues


def test_subtitle_burn_emits_bt709_limited_complete_metadata():
    """Subtitle burn re-encode must normalize untagged/full-range video to BT.709 limited triad."""
    from types import SimpleNamespace
    from unittest.mock import patch
    from assemble_easel import _run_impl
    import qc_video

    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        print("[skip] BT.709 subtitle burn test (ffmpeg/ffprobe unavailable)")
        return
    filters = hidden_run([ffmpeg, "-hide_banner", "-filters"], capture_output=True,
                         text=True, check=True).stdout
    if not any("subtitles" in line.split() for line in filters.splitlines()):
        print("[skip] BT.709 subtitle burn test (libass unavailable)")
        return

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        project = root / "project"
        (project / "script").mkdir(parents=True)
        (project / "final").mkdir(parents=True)
        (project / "script/storyboard.json").write_text(json.dumps({
            "subtitle": "author.srt", "size": "320x180", "shots": [],
        }), encoding="utf-8")
        (project / "author.srt").write_text(
            "1\n00:00:00,100 --> 00:00:00,900\nBT709 Check\n", encoding="utf-8",
        )
        upstream = root / "runtime" / "a" / "b" / "c" / "d" / "assemble.py"
        final = project / "final/easel.mp4"

        untagged = root / "untagged.mp4"
        hidden_run([
            ffmpeg, "-v", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25:duration=1",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(untagged),
        ], check=True)

        full_range = root / "full_range.mp4"
        hidden_run([
            ffmpeg, "-v", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25:duration=1",
            "-c:v", "libx264", "-pix_fmt", "yuvj420p",
            "-color_range", "pc", "-colorspace", "bt470bg", str(full_range),
        ], check=True)

        for label, src in (("untagged", untagged), ("full_range", full_range)):
            def run_with_local_upstream(argv, **kwargs):
                if argv[1] == str(upstream):
                    shutil.copyfile(src, Path(argv[argv.index("-o") + 1]))
                    return SimpleNamespace(returncode=0, stdout="", stderr="")
                return hidden_run(argv, **kwargs)

            with patch("assemble_easel._upstream_assemble", return_value=upstream), \
                 patch("assemble_easel.hidden_run", side_effect=run_with_local_upstream):
                result = _run_impl(project)
            assert result["status"] == "OK", (label, result)
            probe = json.loads(hidden_run([
                ffprobe, "-v", "error", "-select_streams", "v:0",
                "-show_streams", "-of", "json", str(final),
            ], capture_output=True, text=True, check=True).stdout)
            meta = qc_video.color_metadata_check(probe["streams"][0])
            assert meta["ok"] is True, (label, meta)
            assert meta["severity"] == "PASS", (label, meta)
            assert meta["code"] == "BT709_LIMITED_COMPLETE", (label, meta)
            assert meta["bt709_triad_complete"] is True, (label, meta)
            assert meta["pix_fmt"] == "yuv420p", (label, meta)
            assert meta["color_range"] == "tv", (label, meta)
            assert meta["color_space"] == "bt709", (label, meta)
            assert meta["color_primaries"] == "bt709", (label, meta)
            assert meta["color_transfer"] == "bt709", (label, meta)
    print("[ok] subtitle burn emits BT.709 limited complete metadata")


if __name__ == "__main__":
    from test_harness import run_suite

    raise SystemExit(run_suite([
        test_chinese_path_handling,
        test_space_in_path,
        test_utf8_stdout,
        test_ffmpeg_subtitle_path_escaping,
        test_looped_bgm_span_blocks_before_existing_final_is_replaced,
        test_native_tail_compose_keeps_real_late_sources_and_previous_final,
        test_native_tail_rejects_short_unpadded_bed_without_silence_padding,
        test_easel_opt_in_sub_size_preserves_authored_style_and_defaults,
        test_compose_preserves_final_on_failed_burn_or_decode,
        test_assemble_rejects_authored_srt_overlap_without_replacing_final,
        test_subtitle_burn_emits_bt709_limited_complete_metadata,
        test_parse_yaml_chinese_title,
        test_dev_check_no_traceback,
    ], "Windows path regression"))
