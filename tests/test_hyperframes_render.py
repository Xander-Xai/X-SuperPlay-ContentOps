"""Offline tests for the controlled HyperFrames render adapter.

Every test uses a fake runner and temporary directories: no real node
process, no real Chrome, no network. The fake runner records argv, "renders"
a synthetic MP4 candidate and answers ffprobe with a legal JSON document.
Run: python tests/test_hyperframes_render.py
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
for _item in (ROOT / "src", ROOT / "scripts"):
    if str(_item) not in sys.path:
        sys.path.insert(0, str(_item))

from contentops.media import hyperframes_render as hr  # noqa: E402
from contentops.media.hyperframes_runtime import VERSION  # noqa: E402


def scripts_loader(name: str):
    """Load a scripts/ CLI module under a stable import name (offline only)."""
    import importlib.util
    path = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_cli_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

MP4_BYTES = b"fake-mp4-payload-" + b"x" * 20000  # > MIN_CANDIDATE_BYTES


def _probe_json(*, width: int = 1080, height: int = 1920, duration: str = "2.0") -> str:
    return json.dumps({
        "streams": [{"codec_type": "video", "codec_name": "h264",
                     "pix_fmt": "yuv420p", "width": width, "height": height}],
        "format": {"duration": duration},
    })


def _fake_probe_stdout(argv):
    target = Path(argv[-1])
    if "bad" in target.name:
        return ""
    return _probe_json()


def _make_fake_runner(*, rc: int = 0, render_rc: int = None, bytes_written=None,
                      probe_rc: int = 0):
    calls: list[list[str]] = []

    def run(argv, timeout=None, env=None):
        calls.append(list(argv))
        first = str(argv[0])
        if "ffprobe" in first:
            if probe_rc != 0:
                return SimpleNamespace(returncode=probe_rc, stdout="", stderr="ffprobe boom")
            return SimpleNamespace(returncode=0, stdout=_fake_probe_stdout(argv),
                                   stderr="")
        if "-o" not in argv:  # check subcommand: nothing to probe
            return SimpleNamespace(returncode=rc, stdout="ok", stderr="")
        # node render: write the candidate file named by -o
        candidate = Path(argv[argv.index("-o") + 1])
        candidate.parent.mkdir(parents=True, exist_ok=True)
        payload = bytes_written if bytes_written is not None else MP4_BYTES
        candidate.write_bytes(payload)
        if render_rc is not None and render_rc != 0:
            return SimpleNamespace(returncode=render_rc, stdout="", stderr="render boom")
        return SimpleNamespace(returncode=rc, stdout="ok", stderr="")

    run.calls = calls
    return run


def _make_repo(tmp: Path, *, version: str = VERSION) -> Path:
    repo = tmp / "repo"
    pkg_dir = repo / "extensions" / "hyperframes-composer" / "node_modules" / "hyperframes"
    (pkg_dir / "bin").mkdir(parents=True, exist_ok=True)
    (pkg_dir / "bin" / "hyperframes.mjs").write_text("// cli", encoding="utf-8")
    (pkg_dir / "package.json").write_text(
        json.dumps({"name": "hyperframes", "version": version}), encoding="utf-8")
    return repo


def _make_composition(tmp: Path, name: str = "comp") -> Path:
    comp = tmp / name
    comp.mkdir(parents=True, exist_ok=True)
    (comp / "index.html").write_text("<!doctype html><div data-duration='2'>x</div>",
                                     encoding="utf-8")
    (comp / "timeline.js").write_text("export function animate() {}", encoding="utf-8")
    (comp / "style.css").write_text("div {}", encoding="utf-8")
    return comp


class RenderAdapterTests(unittest.TestCase):
    def test_uses_local_pinned_cli_never_npx(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _make_repo(tmp)
            comp = _make_composition(tmp)
            out = tmp / "out.mp4"
            run = _make_fake_runner()
            receipt = hr.render_composition(comp, out, repo_root=repo, runner=run)
            argv = run.calls[0]
            self.assertEqual(Path(argv[0]).name.lower().replace(".exe", ""), "node")
            self.assertIn("extensions\\hyperframes-composer", argv[1].replace("/", "\\"))
            self.assertTrue(argv[1].endswith("hyperframes.mjs"))
            self.assertNotIn("npx", argv)
            self.assertEqual(receipt["version"], VERSION)
            self.assertEqual(receipt["backend"], "hyperframes")

    def test_render_argv_carries_hard_contract_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _make_repo(tmp)
            comp = _make_composition(tmp)
            out = tmp / "out.mp4"
            run = _make_fake_runner()
            hr.render_composition(comp, out, repo_root=repo, runner=run,
                                  fps=30, quality="looks", strict=True,
                                  start=1.5, end=2.5, workers=2)
            argv = run.calls[0]
            self.assertIn("--no-best-effort", argv)
            self.assertIn("--no-wait", argv)
            self.assertIn("--strict", argv)
            self.assertIn("30", argv[argv.index("-f") + 1])
            self.assertIn("looks", argv[argv.index("-q") + 1])
            self.assertIn("1.5", argv[argv.index("--start") + 1])
            self.assertIn("2.5", argv[argv.index("--end") + 1])
            self.assertIn("2", argv[argv.index("-w") + 1])
            self.assertIn("-o", argv)
            self.assertIn(".candidate-", argv[argv.index("-o") + 1])

    def test_strict_false_omits_strict_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _make_repo(tmp)
            comp = _make_composition(tmp)
            run = _make_fake_runner()
            hr.render_composition(comp, tmp / "out.mp4", repo_root=repo,
                                  runner=run, strict=False)
            self.assertNotIn("--strict", run.calls[0])

    def test_missing_runtime_fails_closed_without_calling_runner(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = tmp / "empty-repo"
            repo.mkdir()
            comp = _make_composition(tmp)
            run = _make_fake_runner()
            with self.assertRaises(RuntimeError) as caught:
                hr.render_composition(comp, tmp / "out.mp4", repo_root=repo, runner=run)
            self.assertIn("HYPERFRAMES_RUNTIME_NOT_INSTALLED", str(caught.exception))
            self.assertEqual(run.calls, [])

    def test_version_mismatch_fails_closed_without_calling_runner(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _make_repo(tmp, version="0.10.83")
            comp = _make_composition(tmp)
            run = _make_fake_runner()
            with self.assertRaises(RuntimeError) as caught:
                hr.render_composition(comp, tmp / "out.mp4", repo_root=repo, runner=run)
            self.assertIn("HYPERFRAMES_RUNTIME_VERSION_MISMATCH", str(caught.exception))
            self.assertEqual(run.calls, [])

    def test_invalid_quality_and_fps_are_refused_before_runner(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _make_repo(tmp)
            comp = _make_composition(tmp)
            run = _make_fake_runner()
            for kwargs in ({"quality": "ultra"}, {"fps": 0}, {"fps": 999}):
                with self.assertRaises(RuntimeError) as caught:
                    hr.render_composition(comp, tmp / "out.mp4", repo_root=repo,
                                          runner=run, **kwargs)
                self.assertIn("HYPERFRAMES_", str(caught.exception))
            self.assertEqual(run.calls, [])

    def test_missing_composition_dir_or_entry_is_refused_before_runner(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _make_repo(tmp)
            run = _make_fake_runner()
            with self.assertRaises(RuntimeError) as caught:
                hr.render_composition(tmp / "nope", tmp / "out.mp4",
                                      repo_root=repo, runner=run)
            self.assertIn("HYPERFRAMES_COMPOSITION_DIR_MISSING", str(caught.exception))
            empty = tmp / "empty"
            empty.mkdir()
            with self.assertRaises(RuntimeError) as caught:
                hr.render_composition(empty, tmp / "out.mp4", repo_root=repo, runner=run)
            self.assertIn("HYPERFRAMES_COMPOSITION_ENTRY_MISSING", str(caught.exception))
            self.assertEqual(run.calls, [])

    def test_output_in_final_is_forbidden_even_with_allow_final(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _make_repo(tmp)
            comp = _make_composition(tmp)
            run = _make_fake_runner()
            out = tmp / "final" / "out.mp4"
            for kwargs in ({}, {"allow_final": True}):
                with self.assertRaises(RuntimeError) as caught:
                    hr.render_composition(comp, out, repo_root=repo, runner=run,
                                          **kwargs)
                self.assertIn("HYPERFRAMES_FINAL_PATH_FORBIDDEN",
                              str(caught.exception))
            self.assertEqual(run.calls, [])
            self.assertFalse(out.exists())

    def test_cli_refuses_allow_final_and_any_final_output(self):
        hr_cli = scripts_loader("hyperframes_render")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _make_repo(tmp)
            comp = _make_composition(tmp)
            out = tmp / "final" / "out.mp4"
            with self.assertRaises(SystemExit) as caught:
                hr_cli.main(["--composition-dir", str(comp), "--out", str(out),
                             "--allow-final", "--json"])
            self.assertEqual(caught.exception.code, 2)

    def test_animation_render_refuses_output_inside_final_directory(self):
        animation = scripts_loader("animation_render")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            project = tmp / "final" / "clip-project"
            project.mkdir(parents=True)
            import contextlib, io
            stream = io.StringIO()
            with contextlib.redirect_stdout(stream):
                rc = animation.main([str(project), "--render", "--json"])
            self.assertNotEqual(rc, 0)
            self.assertIn("ANIMATION_FINAL_PATH_FORBIDDEN", stream.getvalue())
            self.assertFalse((project / "assets" / "generated").exists())

    def test_non_mp4_output_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _make_repo(tmp)
            comp = _make_composition(tmp)
            run = _make_fake_runner()
            with self.assertRaises(RuntimeError) as caught:
                hr.render_composition(comp, tmp / "out.mov", repo_root=repo, runner=run)
            self.assertIn("HYPERFRAMES_OUTPUT_MP4_REQUIRED", str(caught.exception))

    def test_successful_atomic_replace_and_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _make_repo(tmp)
            comp = _make_composition(repo, "comp")
            out = tmp / "renders" / "out.mp4"
            receipt_file = tmp / "renders" / "out.receipt.json"
            run = _make_fake_runner()
            receipt = hr.render_composition(comp, out, repo_root=repo, runner=run,
                                            receipt_path=receipt_file)
            self.assertTrue(out.is_file())
            self.assertEqual(out.read_bytes(), MP4_BYTES)
            leftovers = [p.name for p in out.parent.iterdir()
                         if "candidate-" in p.name]
            self.assertEqual(leftovers, [])
            self.assertEqual(receipt["output_sha256"],
                             hashlib.sha256(MP4_BYTES).hexdigest())
            self.assertEqual(receipt["width"], 1080)
            self.assertEqual(receipt["height"], 1920)
            self.assertEqual(receipt["duration_s"], 2.0)
            self.assertEqual(receipt["input_dir"].replace("\\", "/"),
                             comp.relative_to(repo).as_posix())
            self.assertTrue(receipt["composition_inputs_sha256"])
            self.assertEqual(receipt["composition_inputs_sha256"],
                             hr.composition_inputs_sha256(comp))
            self.assertFalse(receipt["production_ready"])
            self.assertFalse(receipt["publish_authorized"])
            self.assertEqual(receipt["schema"], hr.SCHEMA)
            self.assertTrue(receipt["started_at"] and receipt["finished_at"])
            saved = json.loads(receipt_file.read_text(encoding="utf-8"))
            self.assertEqual(saved, receipt)

    def test_render_failure_never_overwrites_existing_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _make_repo(tmp)
            comp = _make_composition(tmp)
            out = tmp / "out.mp4"
            previous = b"previous-good-bytes"
            out.write_bytes(previous)
            run = _make_fake_runner(render_rc=1)
            with self.assertRaises(RuntimeError) as caught:
                hr.render_composition(comp, out, repo_root=repo, runner=run)
            self.assertIn("HYPERFRAMES_RENDER_FAILED", str(caught.exception))
            self.assertEqual(out.read_bytes(), previous)
            failed = [p for p in out.parent.iterdir() if p.name.startswith("out.failed-")]
            self.assertEqual(len(failed), 1)

    def test_tiny_candidate_or_bad_probe_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _make_repo(tmp)
            comp = _make_composition(tmp)
            out = tmp / "out.mp4"
            previous = b"previous-good-bytes"
            out.write_bytes(previous)
            run = _make_fake_runner(bytes_written=b"tiny")
            with self.assertRaises(RuntimeError) as caught:
                hr.render_composition(comp, out, repo_root=repo, runner=run)
            self.assertIn("HYPERFRAMES_RENDER_OUTPUT_INVALID", str(caught.exception))
            self.assertEqual(out.read_bytes(), previous)

            out2 = tmp / "bad.mp4"
            run = _make_fake_runner()
            with self.assertRaises(RuntimeError) as caught:
                hr.render_composition(comp, out2, repo_root=repo, runner=run)
            self.assertIn("HYPERFRAMES_VIDEO_STREAM_REQUIRED", str(caught.exception))

            run = _make_fake_runner(probe_rc=1)
            with self.assertRaises(RuntimeError) as caught:
                hr.render_composition(comp, out2, repo_root=repo, runner=run)
            self.assertIn("HYPERFRAMES_FFPROBE_FAILED", str(caught.exception))

    def test_run_check_ok_and_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _make_repo(tmp)
            comp = _make_composition(tmp)
            run = _make_fake_runner()
            result = hr.run_check(comp, repo_root=repo, runner=run)
            argv = run.calls[0]
            self.assertEqual(Path(argv[0]).name.lower().replace(".exe", ""), "node")
            self.assertIn("check", argv)
            self.assertIn("--json", argv)
            self.assertNotIn("npx", argv)
            self.assertEqual(result["state"], "OK")
            self.assertEqual(result["version"], VERSION)

            def failing(argv, timeout=None, env=None):
                return SimpleNamespace(returncode=3, stdout="lint errors", stderr="")

            result = hr.run_check(comp, repo_root=repo, runner=failing)
            self.assertEqual(result["state"], "BLOCKED")
            self.assertEqual(result["returncode"], 3)
            self.assertIn("lint errors", result["output_tail"])


class ReviewRenderRegressionTests(unittest.TestCase):
    def test_default_runner_scripts_dir_exists(self):
        self.assertEqual(Path(hr._SCRIPTS_DIR).name, "scripts")
        self.assertTrue(Path(hr._SCRIPTS_DIR).is_dir())
        self.assertTrue(callable(hr._runner()))

    def test_missing_chrome_fails_closed_without_spawning_process(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _make_repo(tmp)
            comp = _make_composition(tmp)
            run = _make_fake_runner()
            with mock.patch.object(hr, "_chrome_executable", return_value=None):
                with self.assertRaises(hr.RenderError):
                    hr.render_composition(comp, tmp / "out.mp4", repo_root=repo, runner=run)
                with self.assertRaises(hr.RenderError):
                    hr.run_check(comp, repo_root=repo, runner=run)
            self.assertEqual(run.calls, [])

    def test_probe_failure_quarantines_candidate_and_keeps_previous_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _make_repo(tmp)
            comp = _make_composition(tmp)
            out = tmp / "out.mp4"
            out.write_bytes(b"PREVIOUS-GOOD")
            run = _make_fake_runner(probe_rc=1)
            with self.assertRaises(hr.RenderError):
                hr.render_composition(comp, out, repo_root=repo, runner=run)
            self.assertEqual(out.read_bytes(), b"PREVIOUS-GOOD")
            self.assertEqual(list(tmp.glob("*.candidate-*.mp4")), [])
            self.assertTrue(list(tmp.glob("*.failed-*.mp4")))

    def test_composition_name_traversal_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = _make_repo(tmp)
            comp = _make_composition(tmp, "comp")
            (tmp / "escape.html").write_text("<div>x</div>", encoding="utf-8")
            run = _make_fake_runner()
            with self.assertRaises(hr.RenderError):
                hr.render_composition(comp, tmp / "out.mp4", repo_root=repo,
                                      runner=run, composition="../escape.html")
            self.assertEqual(run.calls, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
