"""T3 (#585): unified v2 video producer, transaction promotion, canonical QC and review.

Seams under test (Spec #582):
- #7  final_identity / check_final / stage_review / production lock
- #6  produce_video_v2 / evaluate_v2_prerelease_gates
- #8  hyperframes_render / animation_render refuse final/ (see test_hyperframes_render.py)

Offline only: no network, no paid provider, no real TTS/ASR. Real ffmpeg
fixtures are small local files; canonical QC/review code is never mocked.
Run: python tests/test_video_production.py
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _item in (ROOT / "src", ROOT / "scripts"):
    if str(_item) not in sys.path:
        sys.path.insert(0, str(_item))

from contentops.workflow import m5_review_stage  # noqa: E402
from contentops.workflow import m5_transaction  # noqa: E402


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


def _identity_project(tmp: Path, slug: str = "demo") -> tuple[Path, Path, Path]:
    project = tmp / "proj"
    (project / "script").mkdir(parents=True)
    (project / "final").mkdir(parents=True)
    (project / "receipts").mkdir(parents=True)
    storyboard = project / "script" / "storyboard.json"
    storyboard.write_text(json.dumps({"shots": [{"id": "s1"}], "size": "1080x1920"},
                                     ensure_ascii=False), encoding="utf-8")
    final = project / "final" / f"{slug}.mp4"
    final.write_bytes(b"final-video-bytes-" + b"v" * 64)
    return project, storyboard, final


def _v2_compose(slug: str, final: Path, storyboard: Path,
                storyboard_path: str = "script/storyboard.json") -> dict:
    return {"compose_attempt": {
        "engine": "hyperframes",
        "composer_state": "CURRENT_ATTEMPT_FILE",
        "run_id": "a" * 32,
        "returncode": 0,
        "promotion": "PROMOTED",
        "output_sha256": _sha(final),
        "storyboard_sha256": _sha(storyboard),
        "storyboard_path": storyboard_path,
        "composition_inputs_sha256": "b" * 64,
    }}


def _easel_compose(final: Path, storyboard: Path) -> dict:
    return {"compose_attempt": {
        "upstream_output_state": "CURRENT_ATTEMPT_FILE",
        "run_id": "c" * 32,
        "returncode": 0,
        "promotion": "PROMOTED",
        "output_sha256": _sha(final),
        "storyboard_sha256": _sha(storyboard),
        "render_plan_sha256": "d" * 64,
        "upstream_video_sha256": "e" * 64,
    }}


class V2FinalIdentityTests(unittest.TestCase):
    """Seam #7: generalized final identity for the v2 HyperFrames compose dict."""

    def test_v2_identity_roundtrip_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as td:
            project, storyboard, final = _identity_project(Path(td))
            target = "project://final/demo.mp4"
            identity = m5_transaction.final_identity(
                project, "demo", _v2_compose("demo", final, storyboard))
            self.assertEqual(identity["engine"], "hyperframes")
            self.assertEqual(identity["storyboard_path"], "script/storyboard.json")
            self.assertEqual(identity["composition_inputs_sha256"], "b" * 64)
            self.assertEqual(identity["compose_attempt"], "a" * 32)
            self.assertEqual(identity["video_sha256"], _sha(final))
            self.assertTrue(m5_transaction.check_final(project, identity, target))

            storyboard.write_bytes(b'{"shots": [{"id": "tampered"}], "size": "1080x1920"}')
            self.assertFalse(m5_transaction.check_final(project, identity, target))
            storyboard.write_text(json.dumps({"shots": [{"id": "s1"}], "size": "1080x1920"},
                                             ensure_ascii=False), encoding="utf-8")
            self.assertTrue(m5_transaction.check_final(project, identity, target))

            final.write_bytes(final.read_bytes() + b"x")
            self.assertFalse(m5_transaction.check_final(project, identity, target))

    def test_v2_identity_honours_explicit_storyboard_path(self):
        with tempfile.TemporaryDirectory() as td:
            project, storyboard, final = _identity_project(Path(td))
            alt = project / "work" / "v2-storyboard.json"
            alt.parent.mkdir(parents=True)
            alt.write_bytes(storyboard.read_bytes())
            target = "project://final/demo.mp4"
            identity = m5_transaction.final_identity(
                project, "demo",
                _v2_compose("demo", final, alt, storyboard_path="work/v2-storyboard.json"))
            self.assertEqual(identity["storyboard_path"], "work/v2-storyboard.json")
            self.assertTrue(m5_transaction.check_final(project, identity, target))
            alt.write_bytes(b"changed")
            self.assertFalse(m5_transaction.check_final(project, identity, target))
            # The default location is not what this identity binds.
            storyboard.write_bytes(b"changed too")
            self.assertFalse(m5_transaction.check_final(project, identity, target))

    def test_v2_identity_requires_composer_state_and_composition_inputs(self):
        with tempfile.TemporaryDirectory() as td:
            project, storyboard, final = _identity_project(Path(td))
            compose = _v2_compose("demo", final, storyboard)
            bad = {"compose_attempt": {**compose["compose_attempt"],
                                       "composer_state": "STALE"}}
            with self.assertRaises(m5_transaction.VideoTransactionError):
                m5_transaction.final_identity(project, "demo", bad)
            bad = {"compose_attempt": {**compose["compose_attempt"],
                                       "composition_inputs_sha256": "not-a-digest"}}
            with self.assertRaises(m5_transaction.VideoTransactionError):
                m5_transaction.final_identity(project, "demo", bad)
            bad = {"compose_attempt": {**compose["compose_attempt"],
                                       "promotion": "NOT_PROMOTED"}}
            with self.assertRaises(m5_transaction.VideoTransactionError):
                m5_transaction.final_identity(project, "demo", bad)

    def test_legacy_easel_identity_is_preserved_with_engine_defaults(self):
        with tempfile.TemporaryDirectory() as td:
            project, storyboard, final = _identity_project(Path(td))
            target = "project://final/demo.mp4"
            identity = m5_transaction.final_identity(
                project, "demo", _easel_compose(final, storyboard))
            self.assertEqual(identity["engine"], "easel")
            self.assertEqual(identity["storyboard_path"], "script/storyboard.json")
            self.assertTrue(m5_transaction.check_final(project, identity, target))
            # identities written before engine/storyboard_path existed still verify
            legacy = {key: value for key, value in identity.items()
                      if key not in ("engine", "storyboard_path")}
            self.assertTrue(m5_transaction.check_final(project, legacy, target))
            storyboard.write_bytes(b"changed")
            self.assertFalse(m5_transaction.check_final(project, identity, target))

    def test_check_final_refuses_storyboard_path_escape(self):
        with tempfile.TemporaryDirectory() as td:
            project, storyboard, final = _identity_project(Path(td))
            identity = m5_transaction.final_identity(
                project, "demo", _v2_compose("demo", final, storyboard))
            escaped = {**identity, "storyboard_path": "../outside.json"}
            self.assertFalse(m5_transaction.check_final(
                project, escaped, "project://final/demo.mp4"))


class StageReviewEngineTests(unittest.TestCase):
    """Seam #7: stage_review records the composing engine explicitly."""

    def test_stage_review_defaults_to_easel_and_accepts_hyperframes(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            (project / "receipts").mkdir(parents=True)
            qc = {"report": {"overall": "PASS", "checks": [],
                             "graded_target": "project://final/demo.mp4",
                             "graded_video_sha256": None}}
            default = m5_review_stage.stage_review(
                project, "demo", qc, read_json_or_none=_read_json_or_none,
                write_json=_write_json)
            self.assertEqual(default["engine"], "easel")
            saved = json.loads((project / "receipts" / "human-review.json")
                               .read_text(encoding="utf-8"))
            self.assertEqual(saved["engine"], "easel")

            v2 = m5_review_stage.stage_review(
                project, "demo", qc, engine="hyperframes",
                read_json_or_none=_read_json_or_none, write_json=_write_json)
            self.assertEqual(v2["engine"], "hyperframes")
            self.assertEqual(v2["state"], "PENDING_FOUNDER_REVIEW")
            self.assertIs(v2["production_ready"], False)
            self.assertIsNone(v2["decision"])
            saved = json.loads((project / "receipts" / "human-review.json")
                               .read_text(encoding="utf-8"))
            self.assertEqual(saved["engine"], "hyperframes")


FAKE_MP4 = b"fake-video-v2-payload-" + b"v" * 20000  # > MIN_CANDIDATE_BYTES


def _minimal_project(tmp: Path, name: str = "proj") -> Path:
    project = tmp / name
    (project / "script").mkdir(parents=True)
    (project / "script" / "script.json").write_text(json.dumps({
        "schema": "contentops.m5-script/v1", "language": "en",
        "lines": [{"id": "l1", "narration": "Line one.", "caption": "One",
                   "visual_type": "title_card"}]}, ensure_ascii=False),
        encoding="utf-8")
    (project / "project.yaml").write_text(
        "slug: demo\naccount_slug: x-superplay-future-intelligence\n"
        "content_type: technical_explainer\n", encoding="utf-8")
    return project


class PreviewPathTests(unittest.TestCase):
    """Seam #6: preview renders only under work/ and never touches final/."""

    def _fake_compose(self, calls):
        def fake_compose(project, *, slug, output, preview, **kwargs):
            calls.append({"slug": slug, "preview": preview, "output": Path(output),
                          "bgm_audio": kwargs.get("bgm_audio")})
            output = Path(output)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(FAKE_MP4)
            return {
                "compose_receipt": {
                    "schema": "contentops.v2-compose/v1",
                    "engine": "hyperframes",
                    "output_sha256": _sha(output),
                    "composition_inputs_sha256": "b" * 64,
                    "composition_dir": "work/v2-composition",
                    "production_ready": False,
                    "publish_authorized": False,
                },
                "storyboard": {"schema": "contentops.v2-storyboard/v1",
                               "engine": "hyperframes", "size": "1080x1920",
                               "shots": [{"id": "l1", "start": 0.0, "end": 3.0,
                                          "duration_s": 3.0}]},
            }
        return fake_compose

    def test_preview_writes_only_work_preview_and_never_final(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = _minimal_project(Path(td))
            calls = []
            receipt = video_production.produce_video_v2(
                project, slug="demo", preview=True,
                compose_fn=self._fake_compose(calls))
            self.assertEqual(len(calls), 1)
            self.assertIs(calls[0]["preview"], True)
            self.assertEqual(calls[0]["output"].resolve(),
                             (project / "work" / "v2-preview" / "demo.mp4").resolve())
            preview_mp4 = project / "work" / "v2-preview" / "demo.mp4"
            self.assertTrue(preview_mp4.is_file())
            self.assertEqual(preview_mp4.read_bytes(), FAKE_MP4)
            self.assertFalse((project / "final").exists())
            self.assertFalse(
                (project / "assets" / "captions" / "default.srt")
                .exists(),
                "preview must not write the reference SRT under assets/")
            saved = json.loads(
                (project / "receipts" / "compose-v2-preview.json").read_text(
                    encoding="utf-8"))
            self.assertIs(saved["preview"], True)
            self.assertIs(saved["production_ready"], False)
            self.assertIs(saved["publish_authorized"], False)
            self.assertEqual(saved["output"], "work/v2-preview/demo.mp4")
            self.assertEqual(saved["output_sha256"], _sha(preview_mp4))
            self.assertEqual(saved["storyboard"]["size"], "1080x1920")
            self.assertIs(receipt["preview"], True)
            self.assertIs(receipt["production_ready"], False)

    def test_preview_forwards_bgm_audio_to_compose(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = _minimal_project(Path(td))
            bgm = project / "assets" / "bgm" / "bed.wav"
            bgm.parent.mkdir(parents=True, exist_ok=True)
            bgm.write_bytes(b"RIFF....bed")
            calls = []
            video_production.produce_video_v2(
                project, slug="demo", preview=True, bgm_audio=bgm,
                compose_fn=self._fake_compose(calls))
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["bgm_audio"], bgm)
            self.assertIs(calls[0]["preview"], True)

    def test_allow_injected_smoke_uses_preview_semantics(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = _minimal_project(Path(td))
            calls = []
            receipt = video_production.produce_video_v2(
                project, slug="demo", allow_injected=True,
                allow_short_for_smoke=True,
                compose_fn=self._fake_compose(calls))
            self.assertIs(calls[0]["preview"], True)
            self.assertTrue((project / "work" / "v2-preview" / "demo.mp4").is_file())
            self.assertFalse((project / "final").exists())
            self.assertIs(receipt["preview"], True)
            self.assertIs(receipt["production_ready"], False)

    def test_preview_never_overwrites_an_existing_final(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = _minimal_project(Path(td))
            final = project / "final" / "demo.mp4"
            final.parent.mkdir(parents=True)
            final.write_bytes(b"OLD-REVIEWED-FINAL")
            video_production.produce_video_v2(
                project, slug="demo", preview=True,
                compose_fn=self._fake_compose([]))
            self.assertEqual(final.read_bytes(), b"OLD-REVIEWED-FINAL")

    def test_preview_rejects_slug_traversal_and_absolute_paths(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _minimal_project(tmp)
            sentinel = project / "final" / "escape.mp4"
            sentinel.parent.mkdir(parents=True)
            sentinel.write_bytes(b"FINAL-SENTINEL-BYTES")
            outside = tmp / "outside"
            for slug in ("../../final/escape", str(outside / "escape"),
                         "..\\..\\final\\escape", "nested/path", "name:colon"):
                calls = []
                with self.subTest(slug=slug):
                    with self.assertRaises(video_production.VideoProductionError) as caught:
                        video_production.produce_video_v2(
                            project, slug=slug, preview=True,
                            compose_fn=self._fake_compose(calls))
                    self.assertIn("V2_SLUG_INVALID", str(caught.exception))
                    self.assertEqual(calls, [])
                    self.assertEqual(sentinel.read_bytes(), b"FINAL-SENTINEL-BYTES")
                    self.assertFalse(outside.exists())
                    preview_dir = project / "work" / "v2-preview"
                    if preview_dir.exists():
                        self.assertEqual(list(preview_dir.iterdir()), [])


class CliReceiptWriterTests(unittest.TestCase):
    """ST-2: the CLI receipt has one public atomic writer."""

    def test_public_write_cli_receipt_writes_atomically(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            path = video_production.write_cli_receipt(
                project, {"schema": "contentops.render-video-v2-cli/v1",
                          "state": "OK"})
            self.assertEqual(path, project / "receipts" / "render-v2-cli.json")
            self.assertEqual(
                json.loads(path.read_text(encoding="utf-8")),
                {"schema": "contentops.render-video-v2-cli/v1", "state": "OK"})
            leftovers = [item.name for item in
                         (project / "receipts").iterdir()
                         if item.name.startswith(".txn-")]
            self.assertEqual(leftovers, [])

    def test_cli_uses_the_public_receipt_writer(self):
        import render_video_v2
        source = Path(render_video_v2.__file__).read_text(encoding="utf-8")
        self.assertIn("write_cli_receipt", source)
        self.assertNotIn("_atomic_json", source)


class RenderCliTests(unittest.TestCase):
    """Seam #6 (CLI): a traversing --slug is rejected before any output."""

    def test_cli_preview_rejects_traversing_slug(self):
        import render_video_v2
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _minimal_project(tmp)
            rc = render_video_v2.main([
                "--project", str(project), "--slug", "../../x", "--preview",
                "--narration-audio", str(tmp / "missing.wav")])
            self.assertNotEqual(rc, 0)
            self.assertFalse((project / "final").exists())
            self.assertFalse((project / "x.mp4").exists())
            self.assertFalse((tmp / "x.mp4").exists())
            receipt = json.loads(
                (project / "receipts" / "render-v2-cli.json").read_text(
                    encoding="utf-8"))
            self.assertEqual(receipt["state"], "FAILED")
            self.assertIn("V2_SLUG_INVALID", receipt["error"])
            self.assertIs(receipt["production_ready"], False)


# ---------------------------------------------------------------------------
# Shared fixture helpers for the real gate chain (no mocking of the gates)
# ---------------------------------------------------------------------------

_FIXTURE_LINES = [
    {"id": "l1", "narration": "First line about evidence one.",
     "caption": "First caption", "visual_type": "title_card"},
    {"id": "l2", "narration": "Second line about evidence two.",
     "caption": "Second caption", "visual_type": "annotation"},
    {"id": "l3", "narration": "Third line about evidence three.",
     "caption": "Third caption", "visual_type": "formula_reveal"},
]
_FIXTURE_INTENT = {
    "schema": "contentops.content-intent/v1",
    "route_mode": "USER_TOPIC",
    "topic": "Fixture topic for the unified v2 producer tests",
    "account_id": "x-superplay-future-intelligence",
    "account_profile_version": "fixture-v1",
    "route_context": {"topic_origin": "USER_INPUT"},
}


def _seed_project_files(project: Path, *, account_slug: str | None =
                        "x-superplay-future-intelligence") -> None:
    for relative in ("script", "receipts", "sources", "assets/captions"):
        (project / relative).mkdir(parents=True, exist_ok=True)
    yaml_lines = ["slug: demo"]
    if account_slug is not None:
        yaml_lines.append(f"account_slug: {account_slug}")
        yaml_lines.append("content_type: technical_explainer")
    (project / "project.yaml").write_text("\n".join(yaml_lines) + "\n",
                                          encoding="utf-8")
    (project / "script" / "master.md").write_text(
        "# Master\n\nApproved fixture copy for tests.\n", encoding="utf-8")
    (project / "script" / "script.json").write_text(json.dumps({
        "schema": "contentops.m5-script/v1", "language": "en",
        "lines": _FIXTURE_LINES}, ensure_ascii=False), encoding="utf-8")


def _seed_preresearch(project: Path, *, intent: dict | None = None) -> None:
    from contentops.workflow import preresearch
    research = project / "00_preresearch"
    research.mkdir(parents=True, exist_ok=True)
    (research / "content-intent.json").write_text(
        json.dumps(intent or _FIXTURE_INTENT, ensure_ascii=False, indent=2),
        encoding="utf-8")
    (research / "project-reading.md").write_text(
        "# Project reading\n\n"
        "Read scripts/qc_video.py, src/contentops/workflow/preresearch.py and "
        "docs/GLOSSARY.md to ground the fixture research package. "
        + "Additional verified reading notes keep this document above the "
          "minimum length required by the gate. " * 3 + "\n", encoding="utf-8")
    (research / "outline.md").write_text(
        "# Outline\n\n- First evidence beat\n- Second evidence beat\n"
        "- Third evidence beat\n" + "Outline detail for the fixture. " * 5 + "\n",
        encoding="utf-8")
    (research / "evidence-list.json").write_text(json.dumps({
        "items": [{"url": "https://example.org/spec", "kind": "official",
                   "title": "Fixture official specification"}],
        "single_source_limit": "Single public specification fixture; runtime "
                               "claims stay unverified until independently checked.",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    (research / "boundary.md").write_text(
        "This fixture states its scope honestly: it proves the gate mechanics "
        "offline only, production_ready: false and publish_authorized: false.\n",
        encoding="utf-8")
    report = preresearch.check(project)
    assert report["state"] == "AWAITING_APPROVAL", report
    preresearch.approve(project, reviewer="Fixture Human",
                        opinion="Reviewed the fixture research package")
    assert preresearch.check(project)["ok"]


_FIXTURE_PRODUCTION_INTENT = {
    "schema": "contentops.production-intent/v1",
    "account_slug": "x-superplay-future-intelligence",
    "avatar_intro": "no", "avatar_outro": "no",
    "narration": "minimax-clone",
}


def _seed_production_intent(
        project: Path,
        account_slug: str = "x-superplay-future-intelligence") -> None:
    _write_json(project / "receipts" / "production-intent.json",
                {**_FIXTURE_PRODUCTION_INTENT, "account_slug": account_slug})


def _seed_copy_approval(project: Path) -> None:
    from contentops.workflow import copy_review
    copy_review.decide(project, status_value="APPROVED",
                       reviewer="Fixture Human",
                       opinion="Read the fixture copy end to end",
                       reviewed_at="2027-01-01T00:00:00Z")
    assert copy_review.status(project)["state"] == "APPROVED"


class PrereleaseGateTests(unittest.TestCase):
    """Seam #6: evaluate_v2_prerelease_gates fails closed and reports codes."""

    def _gated(self, tmp: Path, **kwargs) -> Path:
        project = tmp / "proj"
        _seed_project_files(project, **kwargs)
        _seed_preresearch(project)
        _seed_copy_approval(project)
        _seed_production_intent(project)
        return project

    def test_missing_production_intent_fails_closed_before_compose(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            _seed_project_files(project)
            _seed_preresearch(project)
            _seed_copy_approval(project)
            report = video_production.evaluate_v2_prerelease_gates(project, ROOT)
            self.assertFalse(report["ok"])
            self.assertIn("PRODUCTION_INTENT_REQUIRED", self._codes(report))
            intent_check = next(check for check in report["checks"]
                                if check["id"] == "intent")
            self.assertIs(intent_check["ok"], False)
            calls = []

            def compose_spy(*args, **kwargs):
                calls.append(1)
                raise AssertionError("compose must not run without production-intent")

            with self.assertRaises(video_production.VideoProductionError) as caught:
                video_production.produce_video_v2(
                    project, slug="demo", compose_fn=compose_spy)
            self.assertIn("PRODUCTION_INTENT_REQUIRED", str(caught.exception))
            self.assertEqual(calls, [])
            self.assertFalse((project / "final").exists())
            self.assertFalse((project / "work").exists())

    def _codes(self, report: dict) -> list[str]:
        return [row.get("code") for row in report.get("failures") or []]

    def test_fully_approved_project_passes_with_account_dna(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = self._gated(Path(td))
            report = video_production.evaluate_v2_prerelease_gates(project, ROOT)
            self.assertTrue(report["ok"], report)
            self.assertEqual(report["failures"], [])
            self.assertEqual(report["account_dna"]["slug"],
                             "x-superplay-future-intelligence")
            self.assertIs(report["production_ready"], False)
            self.assertIs(report["publish_authorized"], False)

    def _gated_with_pronunciation(self, tmp: Path, value):
        project = tmp / "proj"
        _seed_project_files(project)
        script_path = project / "script" / "script.json"
        script = json.loads(script_path.read_text(encoding="utf-8"))
        script["lines"][0]["pronunciation"] = value
        script_path.write_text(json.dumps(script, ensure_ascii=False),
                               encoding="utf-8")
        _seed_preresearch(project)
        _seed_copy_approval(project)
        _seed_production_intent(project)
        return project

    def test_pronunciation_override_fails_closed(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = self._gated_with_pronunciation(
                Path(td), [{"anchor": "evidence", "reading": "ˈɛvɪdəns"}])
            report = video_production.evaluate_v2_prerelease_gates(project, ROOT)
            self.assertFalse(report["ok"])
            self.assertIn("V2_PRONUNCIATION_UNSUPPORTED", self._codes(report))
            check = next(row for row in report["checks"]
                         if row["id"] == "pronunciation_support")
            self.assertIs(check["ok"], False)
            self.assertIn("retired M5 human-listening", check["detail"])

    def test_empty_pronunciation_list_does_not_fail_the_gate(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = self._gated_with_pronunciation(Path(td), [])
            report = video_production.evaluate_v2_prerelease_gates(project, ROOT)
            self.assertTrue(report["ok"], report)
            check = next(row for row in report["checks"]
                         if row["id"] == "pronunciation_support")
            self.assertIs(check["ok"], True)

    def test_missing_account_dna_and_script_inputs_are_reported(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            _seed_project_files(project, account_slug=None)
            (project / "script" / "master.md").write_text("", encoding="utf-8")
            (project / "script" / "script.json").write_text(
                json.dumps({"lines": []}), encoding="utf-8")
            report = video_production.evaluate_v2_prerelease_gates(project, ROOT)
            self.assertFalse(report["ok"])
            codes = self._codes(report)
            self.assertIn("ACCOUNT_SLUG_MISSING", codes)
            self.assertIn("MASTER_COPY_MISSING", codes)
            self.assertIn("SCRIPT_LINES_MISSING", codes)
            self.assertIn("PRECOPY_RESEARCH_REQUIRED", codes)
            self.assertIn("COPY_REVIEW_REQUIRED", codes)
            self.assertIsNone(report["account_dna"])

    def test_unknown_account_dna_is_reported(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            _seed_project_files(project, account_slug="no-such-account")
            report = video_production.evaluate_v2_prerelease_gates(project, ROOT)
            self.assertIn("ACCOUNT_DNA_MISSING", self._codes(report))

    def test_stale_copy_review_is_reported(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = self._gated(Path(td))
            (project / "script" / "master.md").write_text(
                "# Master\n\nEdited after approval.\n", encoding="utf-8")
            report = video_production.evaluate_v2_prerelease_gates(project, ROOT)
            self.assertFalse(report["ok"])
            self.assertIn("COPY_REVIEW_REQUIRED", self._codes(report))

    def test_intent_avatar_bookends_and_narration_fail_closed(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = self._gated(Path(td))
            bad_intent = {
                "schema": "contentops.production-intent/v1",
                "account_slug": "x-superplay-1024",
                "avatar_intro": "yes", "avatar_outro": "no",
                "narration": "sapi",
            }
            report = video_production.evaluate_v2_prerelease_gates(
                project, ROOT, intent=bad_intent)
            codes = self._codes(report)
            self.assertIn("AVATAR_BOOKENDS_RETIRED", codes)
            self.assertIn("NARRATION_MODE_UNSUPPORTED", codes)
            self.assertIn("ACCOUNT_SLUG_MISMATCH", codes)
            self.assertFalse(report["ok"])

    def test_intent_file_with_explicit_no_bookends_passes(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = self._gated(Path(td))
            _write_json(project / "receipts" / "production-intent.json", {
                "schema": "contentops.production-intent/v1",
                "account_slug": "x-superplay-future-intelligence",
                "avatar_intro": "no", "avatar_outro": "no",
                "narration": "minimax-clone",
            })
            report = video_production.evaluate_v2_prerelease_gates(project, ROOT)
            self.assertTrue(report["ok"], report)

    def test_brief_driven_project_requires_confirmed_creator_grill(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = self._gated(Path(td))
            _write_json(project / "00_brief" / "brief.json", {
                "schema": "contentops.content-brief/v1",
                "intent": _FIXTURE_INTENT,
            })
            report = video_production.evaluate_v2_prerelease_gates(project, ROOT)
            self.assertFalse(report["ok"])
            self.assertIn("CREATOR_GRILL_REQUIRED", self._codes(report))

    def test_gate_exceptions_are_reported_not_raised(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = self._gated(Path(td))
            _write_json(project / "00_brief" / "brief.json", {
                "schema": "contentops.content-brief/v1",
                "intent": _FIXTURE_INTENT,
            })
            (project / "00_preresearch" / "creator-grill.md").write_bytes(
                b"\xff\xfe\x00not-utf8")
            report = video_production.evaluate_v2_prerelease_gates(project, ROOT)
            self.assertFalse(report["ok"])
            codes = self._codes(report)
            self.assertIn("CREATOR_GRILL_REQUIRED", codes)
            self.assertIn("COPY_REVIEW_REQUIRED", codes)
            grill_check = next(check for check in report["checks"]
                               if check["id"] == "creator_grill")
            self.assertIs(grill_check["ok"], False)
            copy_check = next(check for check in report["checks"]
                              if check["id"] == "copy_review")
            self.assertIs(copy_check["ok"], False)

    def test_preresearch_exception_is_reported_not_raised(self):
        from contentops.workflow import preresearch, video_production
        with tempfile.TemporaryDirectory() as td:
            project = self._gated(Path(td))
            original = preresearch.check

            def broken_check(_project):
                raise RuntimeError("corrupt research artifact")

            preresearch.check = broken_check
            try:
                report = video_production.evaluate_v2_prerelease_gates(project, ROOT)
            finally:
                preresearch.check = original
            self.assertFalse(report["ok"])
            self.assertIn("PRECOPY_RESEARCH_REQUIRED", self._codes(report))
            check = next(row for row in report["checks"]
                         if row["id"] == "precopy_research")
            self.assertIs(check["ok"], False)
            # The report still carries every other check instead of aborting.
            self.assertTrue(any(row["id"] == "copy_review"
                                for row in report["checks"]))

    def test_formal_path_blocks_before_compose_tts_or_asr(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            _seed_project_files(project)
            calls = {"compose": 0, "narration": 0, "asr": 0}

            def compose_spy(*args, **kwargs):
                calls["compose"] += 1
                raise AssertionError("compose must not run before gates pass")

            def narration_spy(*args, **kwargs):
                calls["narration"] += 1
                raise AssertionError("TTS must not run before gates pass")

            def asr_spy(*args, **kwargs):
                calls["asr"] += 1
                raise AssertionError("ASR must not run before gates pass")

            with self.assertRaises(video_production.VideoProductionError) as caught:
                video_production.produce_video_v2(
                    project, slug="demo", compose_fn=compose_spy,
                    narration_fn=narration_spy, asr_fn=asr_spy)
            self.assertIn("V2_PRERELEASE_GATES_FAILED", str(caught.exception))
            self.assertEqual(calls, {"compose": 0, "narration": 0, "asr": 0})
            self.assertFalse((project / "final").exists())
            self.assertFalse((project / "work").exists())


# ---------------------------------------------------------------------------
# Transaction protection: contact sheets and legacy journal compatibility
# ---------------------------------------------------------------------------

#: Literal protected-key sets produced by the T3 implementation *before* the
#: review-fix round (no visual-shot-contact-sheet, captions sidecar or
#: shot-contact snapshots). A crashed RUNNING journal written by that code must
#: still recover.
_OLD_PROTECTED_V1 = [
    "final/demo.mp4", "receipts/compose-v2-preview.json",
    "receipts/compose-v2.json", "receipts/compose.json",
    "receipts/human-review.json", "receipts/m5-run.json",
    "receipts/produce-video.json", "receipts/qc-report-demo.json",
    "receipts/qc-report-demo.md", "receipts/qc-report.json",
    "receipts/qc-report.md", "receipts/render-v2-cli.json",
    "receipts/visual-contact-sheet.png", "receipts/visual-gate.json",
    "receipts/visual-qc.json",
]
_OLD_PROTECTED = [
    "assets/captions/default.srt", "assets/captions/en.srt",
    "assets/captions/zh.srt", "assets/voice/narration.wav",
    "final/demo.mp4", "receipts/asr-backcheck.json",
    "receipts/compose-v2-preview.json", "receipts/compose-v2.json",
    "receipts/compose.json", "receipts/human-review.json",
    "receipts/m5-run.json", "receipts/narration.json",
    "receipts/produce-video.json", "receipts/qc-report-demo.json",
    "receipts/qc-report-demo.md", "receipts/qc-report.json",
    "receipts/qc-report.md", "receipts/render-v2-cli.json",
    "receipts/subtitles.json", "receipts/visual-contact-sheet.png",
    "receipts/visual-gate.json", "receipts/visual-qc.json",
    "script/storyboard.json", "sources/assets.json",
]


def _forge_running_journal(project: Path, files: dict, *,
                           previous: dict | None = None) -> str:
    token = "1" * 32
    slot = project / "work" / "video-transactions" / token
    (slot / "previous").mkdir(parents=True, exist_ok=True)
    for relative, payload in (previous or {}).items():
        target = slot / "previous" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
    _write_json(slot / "journal.json", {
        "attempt": token, "slugs": ["demo"], "files": files, "state": "RUNNING"})
    _write_json(project / "work" / "video-transactions" / "active.json",
                {"attempt": token})
    return token


class TransactionProtectionTests(unittest.TestCase):
    """SP-8/SP-10: contact sheets roll back; old RUNNING journals still recover."""

    def test_visual_contact_sheets_roll_back_with_the_film(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            receipts = project / "receipts"
            receipts.mkdir(parents=True)
            sheet = receipts / "visual-shot-contact-sheet.png"
            sheet.write_bytes(b"OLD-SHEET")
            old_shot = receipts / "shot-contact-001-mid.png"
            old_shot.write_bytes(b"OLD-SHOT-MID")
            old_shot2 = receipts / "shot-contact-001.png"
            old_shot2.write_bytes(b"OLD-SHOT")
            with self.assertRaises(RuntimeError):
                with m5_transaction.production(project, slugs=("demo",)):
                    sheet.write_bytes(b"NEW-SHEET")
                    old_shot.write_bytes(b"NEW-SHOT-MID")
                    (receipts / "shot-contact-002-mid.png").write_bytes(b"NEW-SHOT-2")
                    raise RuntimeError("simulated visual QC failure")
            self.assertEqual(sheet.read_bytes(), b"OLD-SHEET")
            self.assertEqual(old_shot.read_bytes(), b"OLD-SHOT-MID")
            self.assertEqual(old_shot2.read_bytes(), b"OLD-SHOT")
            self.assertFalse((receipts / "shot-contact-002-mid.png").exists())
            # A committed run keeps the new contact sheets (no rollback).
            with m5_transaction.production(project, slugs=("demo",)):
                sheet.write_bytes(b"COMMITTED-SHEET")
                (receipts / "shot-contact-003-mid.png").write_bytes(b"NEW-OK")
            self.assertEqual(sheet.read_bytes(), b"COMMITTED-SHEET")
            self.assertTrue((receipts / "shot-contact-003-mid.png").is_file())

    def test_legacy_running_journal_from_pre_fix_protected_set_recovers(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            final = project / "final" / "demo.mp4"
            final.parent.mkdir(parents=True)
            final.write_bytes(b"NEW-UNCOMMITTED-BYTES")
            files = {relative: None for relative in _OLD_PROTECTED}
            files["final/demo.mp4"] = hashlib.sha256(b"OLD-BYTES").hexdigest()
            _forge_running_journal(
                project, files, previous={"final/demo.mp4": b"OLD-BYTES"})
            with m5_transaction.production(project, slugs=("demo",)):
                self.assertEqual(final.read_bytes(), b"OLD-BYTES")
            final.write_bytes(b"NEW-UNCOMMITTED-BYTES")
            files_v1 = {relative: None for relative in _OLD_PROTECTED_V1}
            files_v1["final/demo.mp4"] = hashlib.sha256(b"OLD-BYTES").hexdigest()
            _forge_running_journal(
                project, files_v1, previous={"final/demo.mp4": b"OLD-BYTES"})
            self.assertEqual(
                m5_transaction._current(project)[1]["state"], "RUNNING")
            with m5_transaction.production(project, slugs=("demo",)):
                self.assertEqual(final.read_bytes(), b"OLD-BYTES")

    def test_running_journal_with_snapshot_key_recovers(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            final = project / "final" / "demo.mp4"
            final.parent.mkdir(parents=True)
            final.write_bytes(b"NEW-UNCOMMITTED-BYTES")
            files = {relative: None for relative in _OLD_PROTECTED}
            files["final/demo.mp4"] = hashlib.sha256(b"OLD-BYTES").hexdigest()
            files["receipts/shot-contact-001-mid.png"] = None
            _forge_running_journal(
                project, files, previous={"final/demo.mp4": b"OLD-BYTES"})
            with m5_transaction.production(project, slugs=("demo",)):
                self.assertEqual(final.read_bytes(), b"OLD-BYTES")

    def test_v2_work_storyboard_is_protected_and_rolls_back(self):
        """#585: work/v2-storyboard.json rolls back with the film."""
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            work_board = project / "work" / "v2-storyboard.json"
            work_board.parent.mkdir(parents=True)
            work_board.write_bytes(b"OLD-WORK-STORYBOARD")
            self.assertIn("work/v2-storyboard.json",
                          m5_transaction._protected(("demo",)))
            with self.assertRaises(RuntimeError):
                with m5_transaction.production(project, slugs=("demo",)):
                    work_board.write_bytes(b"NEW-WORK-STORYBOARD")
                    raise RuntimeError("simulated failure after storyboard write")
            self.assertEqual(work_board.read_bytes(), b"OLD-WORK-STORYBOARD")
            # A work storyboard that did not exist before the attempt is removed.
            work_board.unlink()
            with self.assertRaises(RuntimeError):
                with m5_transaction.production(project, slugs=("demo",)):
                    work_board.write_bytes(b"NEW-WORK-STORYBOARD")
                    raise RuntimeError("simulated failure after storyboard write")
            self.assertFalse(work_board.exists())

    def test_reference_srt_is_protected_and_rolled_back(self):
        """#585: assets/captions/default.srt rolls back with the film."""
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            srt = project / "assets" / "captions" / "default.srt"
            srt.parent.mkdir(parents=True)
            srt.write_text("OLD-REFERENCE-SRT\n", encoding="utf-8")
            self.assertIn("assets/captions/default.srt",
                          m5_transaction._protected(("demo",)))
            with self.assertRaises(RuntimeError):
                with m5_transaction.production(project, slugs=("demo",)):
                    srt.write_text("NEW-REFERENCE-SRT\n", encoding="utf-8")
                    raise RuntimeError("simulated failure after SRT write")
            self.assertEqual(srt.read_text(encoding="utf-8"),
                             "OLD-REFERENCE-SRT\n")
            # A reference SRT that did not exist before the attempt is removed.
            srt.unlink()
            with self.assertRaises(RuntimeError):
                with m5_transaction.production(project, slugs=("demo",)):
                    srt.write_text("NEW-REFERENCE-SRT\n", encoding="utf-8")
                    raise RuntimeError("simulated failure after SRT write")
            self.assertFalse(srt.exists())

    def test_journal_without_work_storyboard_key_still_recovers(self):
        """#585: journals written before work/v2-storyboard.json stay valid."""
        self.assertNotIn("work/v2-storyboard.json", _OLD_PROTECTED)
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            final = project / "final" / "demo.mp4"
            final.parent.mkdir(parents=True)
            final.write_bytes(b"NEW-UNCOMMITTED-BYTES")
            files = {relative: None for relative in _OLD_PROTECTED}
            files["final/demo.mp4"] = hashlib.sha256(b"OLD-BYTES").hexdigest()
            _forge_running_journal(
                project, files, previous={"final/demo.mp4": b"OLD-BYTES"})
            with m5_transaction.production(project, slugs=("demo",)):
                self.assertEqual(final.read_bytes(), b"OLD-BYTES")

    def test_journal_with_foreign_path_is_still_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            (project / "final").mkdir(parents=True)
            files = {relative: None for relative in _OLD_PROTECTED}
            files["../../escape.txt"] = None
            _forge_running_journal(project, files)
            with self.assertRaises(m5_transaction.VideoTransactionError) as caught:
                m5_transaction._current(project)
            self.assertIn("JOURNAL_UNREADABLE", str(caught.exception))


class RollbackPathHardeningTests(unittest.TestCase):
    """#585: short archive labels and the original error is never masked."""

    def test_failed_archive_directory_uses_a_short_content_prefix(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            receipts = project / "receipts"
            receipts.mkdir(parents=True)
            target = receipts / "compose-v2.json"
            target.write_bytes(b"OLD-RECEIPT")
            with self.assertRaises(RuntimeError):
                with m5_transaction.production(project, slugs=("demo",)):
                    target.write_bytes(b"NEW-RECEIPT")
                    raise RuntimeError("simulated post-write failure")
            self.assertEqual(target.read_bytes(), b"OLD-RECEIPT")
            slot, journal = m5_transaction._current(project)
            self.assertEqual(journal["state"], "ROLLED_BACK")
            archives = sorted((slot / "failed").iterdir())
            self.assertTrue(archives, "candidate bytes must be archived, not dropped")
            for archive in archives:
                self.assertRegex(archive.name, r"^[0-9a-f]{16}$")
                self.assertEqual(len(archive.name), 16)
                archived_file = archive / "receipts" / "compose-v2.json"
                self.assertEqual(archived_file.read_bytes(), b"NEW-RECEIPT")

    def test_rollback_failure_keeps_the_original_error_in_the_raised_message(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            (project / "receipts").mkdir(parents=True)
            with mock.patch.object(
                    m5_transaction, "_rollback",
                    side_effect=OSError("simulated WinError 206")) as rollback:
                with self.assertRaises(m5_transaction.VideoTransactionError) as caught:
                    with m5_transaction.production(project, slugs=("demo",)):
                        raise ValueError("ORIGINAL_BUSINESS_FAILURE_MARKER")
            self.assertTrue(rollback.called)
            message = str(caught.exception)
            self.assertIn("ORIGINAL_BUSINESS_FAILURE_MARKER", message)
            self.assertIn("ValueError", message)
            self.assertIn("simulated WinError 206", message)
            self.assertIn("rollback also failed", message)
            self.assertIsInstance(caught.exception.__cause__, ValueError)
            # A rollback that failed never leaves the attempt marked committed.
            _, journal = m5_transaction._current(project)
            self.assertEqual(journal["state"], "RUNNING")


# ---------------------------------------------------------------------------
# Formal path: real canonical QC / visual QC / review over a local ffmpeg MP4
# ---------------------------------------------------------------------------

#: Legacy caption artifact read by the unrelated ``caption_srt_present`` WARN
#: check; the v2 burn proof itself comes from the native captions track.
_CAPTIONS_SRT = (
    "1\n00:00:00,000 --> 00:00:09,000\nFirst caption evidence\n\n"
    "2\n00:00:10,000 --> 00:00:19,000\nSecond caption evidence\n\n"
    "3\n00:00:20,000 --> 00:00:29,000\nThird caption evidence\n"
)


def _write_fixture_mp4(output: Path, *, duration: float = 30.0) -> None:
    """Real H.264/AAC MP4 with **no** embedded subtitle stream (v2 shape)."""
    from process_utils import hidden_run
    output.parent.mkdir(parents=True, exist_ok=True)
    third = duration / 3.0
    result = hidden_run([
        "ffmpeg", "-y", "-v", "error", "-nostdin",
        "-f", "lavfi", "-i", f"testsrc=size=1080x1920:rate=5:d={third}",
        "-f", "lavfi", "-i", f"smptebars=size=1080x1920:rate=5:d={third}",
        "-f", "lavfi", "-i", f"rgbtestsrc=size=1080x1920:rate=5:d={third}",
        "-f", "lavfi", "-i", f"sine=f=440:d={duration}",
        "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]",
        "-map", "[v]", "-map", "3:a",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-af", "volume=0.08",
        "-t", str(duration), "-movflags", "+faststart", str(output),
    ], timeout=180)
    assert result.returncode == 0, str(result.stderr)[-400:]


def _storyboard_for(project: Path, durations: list[float]) -> dict:
    """Storyboard with caption-bearing shots and **no** ``subtitle`` key."""
    from contentops.workflow import video_v2_compose as vc
    lines = json.loads((project / "script" / "script.json").read_text(
        encoding="utf-8"))["lines"]
    cursor = 0.0
    timings = []
    for duration in durations:
        timings.append({"start_s": round(cursor, 3),
                        "end_s": round(cursor + duration, 3)})
        cursor += duration
    dna = vc.load_account_dna_for_project(project)
    plan = vc.plan_scenes(lines, line_timings_s=timings, assets_by_id={},
                          total_duration_s=cursor, account_dna=dna)
    return vc.build_storyboard_from_plan(
        plan, account_dna=dna, total_duration_s=cursor,
        narration_rel="work/narration.wav")


def _fixture_caption_track() -> dict:
    from contentops.media import caption_track as ct
    words = [
        {"id": "w1", "start": 0.3, "end": 3.0, "speaker": "", "text": "\u7b2c\u4e00\u53e5\u65c1\u767d"},
        {"id": "w2", "start": 10.3, "end": 13.0, "speaker": "", "text": "\u7b2c\u4e8c\u53e5\u65c1\u767d"},
        {"id": "w3", "start": 20.3, "end": 23.0, "speaker": "", "text": "\u7b2c\u4e09\u53e5\u65c1\u767d"},
    ]
    return ct.build_caption_track(words)


def _write_native_composition(project: Path, caption: dict) -> tuple[Path, str]:
    """Write the v2 composition shape (captions lane + track) with a real digest."""
    from contentops.media import hyperframes_render as hr
    comp_dir = project / "work" / "v2-composition"
    comp_dir.mkdir(parents=True, exist_ok=True)
    cues_html = "".join(
        f'<div class="cap" id="caption-cue-{cue["id"]}">{cue["text"]}</div>\n'
        for cue in caption["cues"])
    document = (
        "<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\">"
        "<title>episode</title></head><body>\n"
        '<div id="episode-captions" class="clip" data-start="0" '
        'data-duration="30.0" data-track-index="30" data-track-kind="captions" '
        'style="position:absolute;inset:0;pointer-events:none">\n'
        + cues_html + "</div>\n"
        '<script src="./assets/gsap.min.js"></script>\n'
        "<script>\nconst tl = gsap.timeline({ paused: true });\n"
        'window.__timelines = window.__timelines || {};\n'
        'window.__timelines["episode"] = tl;\n</script>\n</body></html>\n')
    (comp_dir / "index.html").write_text(document, encoding="utf-8")
    _write_json(comp_dir / "caption-track.json", caption)
    _write_json(comp_dir / "scenes.json", {
        "schema": "contentops.v2-plan/v1", "total_duration_s": 30.0,
        "scenes": []})
    return comp_dir, hr.composition_inputs_sha256(comp_dir)


def _caption_proof_doc(final_path: Path, *, comp_dir: Path, project: Path,
                       inputs_sha: str, cue_count: int) -> dict:
    return {
        "schema": "contentops.captions-track-proof/v1",
        "method": "hyperframes_captions_track/v1",
        "status": "OK",
        "video_sha256": _sha(final_path),
        "composition_dir": comp_dir.relative_to(project).as_posix(),
        "composition_inputs_sha256": inputs_sha,
        "caption_track_sha256": _sha(comp_dir / "caption-track.json"),
        "cue_count": cue_count,
    }


def _formal_project(tmp: Path, *,
                    account_slug: str = "x-superplay-future-intelligence",
                    script_storyboard: bool = True) -> Path:
    project = tmp / "proj"
    _seed_project_files(project, account_slug=account_slug)
    (project / "assets" / "captions" / "default.srt").write_text(
        _CAPTIONS_SRT, encoding="utf-8")
    (project / "sources" / "screenshots").mkdir(parents=True, exist_ok=True)
    (project / "sources" / "screenshots" / "proof.png").write_bytes(b"png-fixture")
    _write_json(project / "sources" / "assets.json", {"assets": []})
    if script_storyboard:
        _write_json(project / "script" / "storyboard.json",
                    _storyboard_for(project, [4.0, 4.0, 4.0]))
    _seed_preresearch(project)
    _seed_copy_approval(project)
    _seed_production_intent(project, account_slug=account_slug or
                            "x-superplay-future-intelligence")
    return project


def _formal_compose_fn(project: Path, *, slug: str, output: Path, preview: bool,
                       **kwargs) -> dict:
    output = Path(output)
    _write_fixture_mp4(output, duration=30.0)
    caption = _fixture_caption_track()
    _comp_dir, inputs_sha = _write_native_composition(project, caption)
    digest = _sha(output)
    return {
        "candidate": output,
        "storyboard": _storyboard_for(project, [10.0, 10.0, 10.0]),
        "compose_receipt": {
            "schema": "contentops.v2-compose/v1",
            "engine": "hyperframes",
            "engine_version": "0.10.84",
            "master_chain_schema": "contentops.video-master-chain/v1",
            "master_chain_contract_version": "0.10.84",
            "master_chain_profile_sha256": "c" * 64,
            "project": project.name,
            "slug": slug,
            "composition_dir": "work/v2-composition",
            "composition_inputs_sha256": inputs_sha,
            "caption_cue_count": caption["cue_count"],
            "output": None,
            "output_sha256": digest,
            "staged_qc_sha256": digest,
            "duration_s": 30.0,
            "total_duration_s": 30.0,
            "production_ready": False,
            "publish_authorized": False,
            "easel_used": False,
            "ass_subtitle_burn_used": False,
            "human_review": "PENDING_HUMAN_REVIEW",
        },
    }


class NativeCaptionTrackProofTests(unittest.TestCase):
    """SP-2: qc_video accepts the v2 native captions proof, fail-closed."""

    def _native_project(self, tmp: Path):
        import qc_video
        project = tmp / "proj"
        caption = _fixture_caption_track()
        comp_dir, inputs_sha = _write_native_composition(project, caption)
        final = project / "final" / "demo.mp4"
        final.parent.mkdir(parents=True, exist_ok=True)
        final.write_bytes(b"native-captions-mp4-bytes-" + b"v" * 2048)
        proof = _caption_proof_doc(
            final, comp_dir=comp_dir, project=project, inputs_sha=inputs_sha,
            cue_count=len(caption["cues"]))
        _write_json(final.with_suffix(".mp4.captions-track.json"), proof)
        board = {"shots": [{"id": "s1", "caption": "\u7b2c\u4e00\u53e5\u65c1\u767d"}]}
        return qc_video, project, final, board, proof, comp_dir

    def test_native_captions_proof_is_accepted(self):
        with tempfile.TemporaryDirectory() as td:
            qc_video, project, final, board, proof, comp_dir = (
                self._native_project(Path(td)))
            result = qc_video._subtitles_burned(final, board, project)
            self.assertIs(result["ok"], True, result)
            self.assertEqual(result["method"], "hyperframes_captions_track/v1")
            self.assertIn("human review", result["note"])
            self.assertIsNone(result.get("layout_advice"))
            self.assertEqual(proof["cue_count"], 3)

    def test_missing_sidecar_falls_back_without_permissive_pass(self):
        with tempfile.TemporaryDirectory() as td:
            qc_video, project, final, board, proof, comp_dir = (
                self._native_project(Path(td)))
            final.with_suffix(".mp4.captions-track.json").unlink()
            result = qc_video._subtitles_burned(final, board, project)
            self.assertIs(result["ok"], False)

    def test_tampered_video_bytes_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            qc_video, project, final, board, proof, comp_dir = (
                self._native_project(Path(td)))
            self.assertIs(qc_video._subtitles_burned(final, board, project)["ok"], True)
            final.write_bytes(final.read_bytes() + b"x")
            self.assertIs(qc_video._subtitles_burned(final, board, project)["ok"], False)

    def test_tampered_index_html_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            qc_video, project, final, board, proof, comp_dir = (
                self._native_project(Path(td)))
            self.assertIs(qc_video._subtitles_burned(final, board, project)["ok"], True)
            html = comp_dir / "index.html"
            html.write_text(html.read_text(encoding="utf-8") + "<!-- tamper -->\n",
                            encoding="utf-8")
            self.assertIs(qc_video._subtitles_burned(final, board, project)["ok"], False)

    def test_tampered_caption_track_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            qc_video, project, final, board, proof, comp_dir = (
                self._native_project(Path(td)))
            self.assertIs(qc_video._subtitles_burned(final, board, project)["ok"], True)
            track_path = comp_dir / "caption-track.json"
            track = json.loads(track_path.read_text(encoding="utf-8"))
            track["cues"] = track["cues"][:2]
            _write_json(track_path, track)
            self.assertIs(qc_video._subtitles_burned(final, board, project)["ok"], False)

    def test_cue_count_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            qc_video, project, final, board, proof, comp_dir = (
                self._native_project(Path(td)))
            self.assertIs(qc_video._subtitles_burned(final, board, project)["ok"], True)
            sidecar = final.with_suffix(".mp4.captions-track.json")
            tampered = {**proof, "cue_count": 1}
            _write_json(sidecar, tampered)
            self.assertIs(qc_video._subtitles_burned(final, board, project)["ok"], False)

    def test_caption_track_digest_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            qc_video, project, final, board, proof, comp_dir = (
                self._native_project(Path(td)))
            self.assertIs(qc_video._subtitles_burned(final, board, project)["ok"], True)
            sidecar = final.with_suffix(".mp4.captions-track.json")
            _write_json(sidecar, {**proof, "caption_track_sha256": "0" * 64})
            self.assertIs(qc_video._subtitles_burned(final, board, project)["ok"], False)

    def test_missing_composition_dir_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            qc_video, project, final, board, proof, comp_dir = (
                self._native_project(Path(td)))
            self.assertIs(qc_video._subtitles_burned(final, board, project)["ok"], True)
            shutil.rmtree(comp_dir)
            self.assertIs(qc_video._subtitles_burned(final, board, project)["ok"], False)

    def test_forged_method_or_status_fails_closed(self):
        for patch in ({"method": "forged_burn/v1"}, {"method": "ass_burn/v1"},
                      {"status": "FAIL"}, {"schema": "contentops.other/v1"},
                      {"composition_inputs_sha256": "f" * 64}):
            with tempfile.TemporaryDirectory() as td:
                qc_video, project, final, board, proof, comp_dir = (
                    self._native_project(Path(td)))
                self.assertIs(
                    qc_video._subtitles_burned(final, board, project)["ok"], True)
                sidecar = final.with_suffix(".mp4.captions-track.json")
                _write_json(sidecar, {**proof, **patch})
                self.assertIs(
                    qc_video._subtitles_burned(final, board, project)["ok"], False,
                    patch)

    def test_composition_dir_escape_fails_closed(self):
        for bad in ("../outside", "/absolute/path", "work/../../escape"):
            with tempfile.TemporaryDirectory() as td:
                qc_video, project, final, board, proof, comp_dir = (
                    self._native_project(Path(td)))
                self.assertIs(
                    qc_video._subtitles_burned(final, board, project)["ok"], True)
                sidecar = final.with_suffix(".mp4.captions-track.json")
                _write_json(sidecar, {**proof, "composition_dir": bad})
                self.assertIs(
                    qc_video._subtitles_burned(final, board, project)["ok"], False,
                    bad)

    def test_sidecar_is_protected_and_restored_by_the_transaction(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td) / "proj"
            final = project / "final" / "demo.mp4"
            final.parent.mkdir(parents=True)
            final.write_bytes(b"old-final")
            sidecar = final.with_suffix(".mp4.captions-track.json")
            sidecar.write_bytes(b"OLD-PROOF")
            with self.assertRaises(RuntimeError):
                with m5_transaction.production(project, slugs=("demo",)):
                    sidecar.write_bytes(b"NEW-PROOF")
                    raise RuntimeError("simulated failure after promotion")
            self.assertEqual(sidecar.read_bytes(), b"OLD-PROOF")
            # A sidecar that did not exist before the attempt is removed too.
            final.unlink()
            sidecar.unlink()
            with self.assertRaises(RuntimeError):
                with m5_transaction.production(project, slugs=("demo",)):
                    sidecar.write_bytes(b"NEW-PROOF")
                    raise RuntimeError("simulated failure after promotion")
            self.assertFalse(sidecar.exists())


# ---------------------------------------------------------------------------
# SP-4: rights-declared assets merge into sources/assets.json
# ---------------------------------------------------------------------------

def _sp4_project(tmp: Path, *, permission: str | None = "LICENSED") -> Path:
    project = _formal_project(tmp)
    lines = [
        {"id": "l1", "narration": "First line about evidence one.",
         "caption": "First caption", "visual_type": "title_card"},
        {"id": "l2", "narration": "Second line about evidence two.",
         "caption": "Second caption", "visual_type": "media",
         "asset_id": "clip"},
        {"id": "l3", "narration": "Third line about evidence three.",
         "caption": "Third caption", "visual_type": "formula_reveal"},
    ]
    (project / "script" / "script.json").write_text(json.dumps({
        "schema": "contentops.m5-script/v1", "language": "en",
        "lines": lines}, ensure_ascii=False), encoding="utf-8")
    (project / "assets").mkdir(parents=True, exist_ok=True)
    (project / "assets" / "real-clip.mp4").write_bytes(b"clip-bytes")
    entry = {"id": "clip", "type": "recording",
             "repo_path": "assets/real-clip.mp4", "origin": "owner-capture"}
    if permission is not None:
        entry["permission"] = permission
    _write_json(project / "script" / "assets.json", {"assets": [entry]})
    # The declared behaviour starts from a missing sources/assets.json.
    (project / "sources" / "assets.json").unlink(missing_ok=True)
    _plan, board = _sp4_plan_and_storyboard(project)
    _write_json(project / "script" / "storyboard.json", board)
    _seed_copy_approval(project)
    return project


def _sp4_plan_and_storyboard(project: Path) -> tuple[dict, dict]:
    from contentops.workflow import video_v2_compose as vc
    lines = json.loads((project / "script" / "script.json").read_text(
        encoding="utf-8"))["lines"]
    manifest = json.loads((project / "script" / "assets.json").read_text(
        encoding="utf-8"))
    entry = manifest["assets"][0]
    assets_by_id = {"clip": {
        "kind": "video", "path": "assets/real-clip.mp4",
        **{key: entry[key] for key in
           ("type", "permission", "origin", "repo_path") if key in entry}}}
    timings = [{"start_s": 0.0, "end_s": 10.0},
               {"start_s": 10.0, "end_s": 20.0},
               {"start_s": 20.0, "end_s": 30.0}]
    dna = vc.load_account_dna_for_project(project)
    plan = vc.plan_scenes(lines, line_timings_s=timings,
                          assets_by_id=assets_by_id, total_duration_s=30.0,
                          account_dna=dna)
    storyboard = vc.build_storyboard_from_plan(
        plan, account_dna=dna, total_duration_s=30.0,
        narration_rel="work/narration.wav")
    return plan, storyboard


def _sp4_compose_fn(project: Path, *, slug: str, output: Path, preview: bool,
                    **kwargs) -> dict:
    output = Path(output)
    _write_fixture_mp4(output, duration=30.0)
    caption = _fixture_caption_track()
    _comp, inputs_sha = _write_native_composition(project, caption)
    plan, storyboard = _sp4_plan_and_storyboard(project)
    return {
        "candidate": output,
        "storyboard": storyboard,
        "plan": plan,
        "compose_receipt": {
            "schema": "contentops.v2-compose/v1",
            "engine": "hyperframes",
            "composition_dir": "work/v2-composition",
            "composition_inputs_sha256": inputs_sha,
            "output_sha256": _sha(output),
        },
    }


class SourceAssetMergeTests(unittest.TestCase):
    """SP-4: only explicitly rights-declared assets reach sources/assets.json."""

    def test_rights_declared_asset_merges_into_missing_sources_manifest(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = _sp4_project(Path(td))
            sources_manifest = project / "sources" / "assets.json"
            self.assertFalse(sources_manifest.exists())
            receipt = video_production.produce_video_v2(
                project, slug="demo", compose_fn=_sp4_compose_fn)
            self.assertEqual(receipt["state"], "QC_PASSED")
            merged = json.loads(sources_manifest.read_text(encoding="utf-8"))
            entries = [entry for entry in merged["assets"]
                       if entry.get("repo_path") == "assets/real-clip.mp4"]
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["permission"], "LICENSED")
            self.assertEqual(entries[0]["type"], "recording")
            self.assertEqual(entries[0]["origin"], "owner-capture")
            qc_doc = json.loads(
                (project / "receipts" / "qc-report-demo.json").read_text(
                    encoding="utf-8"))
            duration = next(check for check in qc_doc["checks"]
                            if check["id"] == "real_source_duration_ratio")
            self.assertEqual(duration["state"], "PASS")
            self.assertIsNone(duration.get("code"))
            self.assertGreater(duration["real_seconds"], 0)

    def test_existing_manifest_permission_is_not_overwritten_or_duplicated(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = _sp4_project(Path(td))
            _write_json(project / "sources" / "assets.json", {"assets": [
                {"id": "clip", "type": "recording",
                 "repo_path": "assets/real-clip.mp4",
                 "origin": "owner-capture", "permission": "OWNED"},
                {"id": "keep", "repo_path": "assets/keep.png",
                 "permission": "OWNED", "type": "real_screenshot"},
            ]})
            receipt = video_production.produce_video_v2(
                project, slug="demo", compose_fn=_sp4_compose_fn)
            self.assertEqual(receipt["state"], "QC_PASSED")
            merged = json.loads(
                (project / "sources" / "assets.json").read_text(encoding="utf-8"))
            clip_entries = [entry for entry in merged["assets"]
                            if entry.get("repo_path") == "assets/real-clip.mp4"]
            self.assertEqual(len(clip_entries), 1)
            self.assertEqual(clip_entries[0]["permission"], "OWNED")
            self.assertIn("keep", [entry.get("id") for entry in merged["assets"]])

    def test_asset_without_permission_is_never_granted_and_qc_blocks(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = _sp4_project(Path(td), permission=None)
            sources_manifest = project / "sources" / "assets.json"
            self.assertFalse(sources_manifest.exists())
            with self.assertRaises(video_production.VideoProductionError) as caught:
                video_production.produce_video_v2(
                    project, slug="demo", compose_fn=_sp4_compose_fn)
            self.assertIn("QC failed", str(caught.exception))
            self.assertFalse((project / "final" / "demo.mp4").exists())
            if sources_manifest.exists():
                merged = json.loads(sources_manifest.read_text(encoding="utf-8"))
                for entry in merged.get("assets") or []:
                    if entry.get("repo_path") == "assets/real-clip.mp4":
                        self.assertIsNone(entry.get("permission"))


class FormalProductionTests(unittest.TestCase):
    """Seam #6: formal path locks, promotes, runs canonical QC and human review."""

    def test_formal_path_runs_real_canonical_qc_and_review(self):
        from datetime import datetime, timezone
        from contentops.media.master_chain_profile import profile_sha256, load_master_chain_profile
        from contentops.workflow import copy_review, video_production
        from contentops.workflow.m5_review_stage import (
            current_human_review, current_quality_evidence,
        )
        from contentops.workflow.m5_transaction import check_final
        with tempfile.TemporaryDirectory() as td:
            project = _formal_project(Path(td))
            script_board = (project / "script" / "storyboard.json").read_bytes()
            before_fp = copy_review.copy_fingerprint(project)
            self.assertEqual(copy_review.status(project)["state"], "APPROVED")

            receipt = video_production.produce_video_v2(
                project, slug="demo", compose_fn=_formal_compose_fn)

            final = project / "final" / "demo.mp4"
            self.assertTrue(final.is_file())
            final_sha = _sha(final)
            self.assertEqual(sorted(p.name for p in (project / "final").iterdir()),
                             ["demo.mp4", "demo.mp4.captions-track.json"])
            self.assertEqual(receipt["schema"], "contentops.produce-video/v2")
            self.assertEqual(receipt["state"], "QC_PASSED")
            self.assertIs(receipt["rendered"], True)
            self.assertEqual(receipt["mode"], "STRICT")
            self.assertEqual(receipt["engine"], "hyperframes")
            self.assertEqual(receipt["video"], "project://final/demo.mp4")
            self.assertEqual(receipt["video_sha256"], final_sha)
            self.assertEqual(receipt["master_chain_profile_sha256"],
                             profile_sha256(load_master_chain_profile()))
            self.assertIs(receipt["production_ready"], False)
            self.assertIs(receipt["publish_authorized"], False)
            identity = receipt["final_identity"]
            self.assertEqual(identity["engine"], "hyperframes")
            self.assertEqual(identity["storyboard_path"], "work/v2-storyboard.json")
            self.assertTrue(check_final(project, identity,
                                        "project://final/demo.mp4"))
            quality = receipt["quality_evidence"]
            self.assertIsNotNone(quality)
            self.assertEqual(quality["schema"], "contentops.video-quality-evidence/v1")
            self.assertEqual(quality["video_sha256"], final_sha)
            self.assertEqual(
                current_quality_evidence(project, "project://final/demo.mp4",
                                         final_sha), quality)

            saved = json.loads((project / "receipts" / "produce-video.json")
                               .read_text(encoding="utf-8"))
            self.assertEqual(saved, receipt)
            compose_doc = json.loads((project / "receipts" / "compose-v2.json")
                                     .read_text(encoding="utf-8"))
            self.assertEqual(compose_doc["output"], "final/demo.mp4")
            self.assertEqual(compose_doc["output_sha256"], final_sha)
            self.assertEqual(compose_doc["compose_attempt"]["engine"], "hyperframes")
            self.assertEqual(compose_doc["compose_attempt"]["composer_state"],
                             "CURRENT_ATTEMPT_FILE")
            self.assertEqual(compose_doc["compose_attempt"]["promotion"], "PROMOTED")

            # Native captions proof sidecar bound to the promoted bytes and the
            # composition digest; recomputing the digest agrees with the proof.
            from contentops.media import hyperframes_render as hr
            proof = json.loads(
                (project / "final" / "demo.mp4.captions-track.json").read_text(
                    encoding="utf-8"))
            comp_dir = project / "work" / "v2-composition"
            self.assertEqual(proof["schema"], "contentops.captions-track-proof/v1")
            self.assertEqual(proof["method"], "hyperframes_captions_track/v1")
            self.assertEqual(proof["status"], "OK")
            self.assertEqual(proof["video_sha256"], final_sha)
            self.assertEqual(proof["composition_dir"], "work/v2-composition")
            self.assertEqual(proof["composition_inputs_sha256"],
                             hr.composition_inputs_sha256(comp_dir))
            self.assertEqual(proof["composition_inputs_sha256"],
                             compose_doc["composition_inputs_sha256"])
            self.assertEqual(proof["caption_track_sha256"],
                             _sha(comp_dir / "caption-track.json"))
            track = json.loads((comp_dir / "caption-track.json").read_text(
                encoding="utf-8"))
            self.assertEqual(proof["cue_count"], len(track["cues"]))
            self.assertGreater(proof["cue_count"], 0)
            html = (comp_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn('data-track-kind="captions"', html)
            self.assertEqual(html.count('id="caption-cue-'), proof["cue_count"])

            # The canonical QC subtitle check passed through the native proof,
            # not through a burned/embedded subtitle stream.
            qc_doc = json.loads(
                (project / "receipts" / "qc-report-demo.json").read_text(
                    encoding="utf-8"))
            subtitle = next(check for check in qc_doc["checks"]
                            if check["id"] == "subtitle_burned_or_track")
            self.assertIs(subtitle["ok"], True)
            self.assertEqual(subtitle["method"], "hyperframes_captions_track/v1")
            self.assertTrue((project / "receipts" / "qc-report-demo.json").is_file())
            self.assertTrue((project / "receipts" / "visual-gate.json").is_file())
            self.assertFalse((project / "receipts" /
                              "compose-v2-last-failure.json").exists())

            review = json.loads((project / "receipts" / "human-review.json")
                                .read_text(encoding="utf-8"))
            self.assertEqual(review["state"], "PENDING_FOUNDER_REVIEW")
            self.assertEqual(review["engine"], "hyperframes")
            self.assertIs(review["production_ready"], False)
            self.assertIsNone(review["decision"])
            self.assertIsNone(review["reviewer"])
            self.assertEqual(review["final_identity"], identity)
            self.assertEqual(review["quality_evidence"], quality)
            self.assertFalse(current_human_review(
                project, ROOT, video=final)["approved"])

            # Storyboard persisted under work/ with measured timings and a
            # stable copy fingerprint; the approved script/ tree is untouched.
            board = json.loads((project / "work" / "v2-storyboard.json")
                               .read_text(encoding="utf-8"))
            self.assertEqual([(s["start"], s["end"]) for s in board["shots"]],
                             [(0.0, 10.0), (10.0, 20.0), (20.0, 30.0)])
            self.assertEqual(
                (project / "script" / "storyboard.json").read_bytes(), script_board)
            self.assertEqual(copy_review.copy_fingerprint(project), before_fp)
            self.assertEqual(copy_review.status(project)["state"], "APPROVED")
            self.assertEqual(receipt["copy_review_after_storyboard"]["state"],
                             "APPROVED")

            # A named human signature binds the exact bytes; tampering stales it
            review.update({
                "decision": "APPROVE", "state": "APPROVED",
                "reviewer": "Fixture Human",
                "reviewed_at": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"),
                "scores": {"visual": 5}, "production_ready": True,
            })
            _write_json(project / "receipts" / "human-review.json", review)
            approved = current_human_review(project, ROOT, video=final)
            self.assertTrue(approved["approved"], approved)
            final.write_bytes(final.read_bytes() + b"tamper")
            stale = current_human_review(project, ROOT, video=final)
            self.assertFalse(stale["approved"])
            self.assertEqual(stale["reason"], "VIDEO_REVIEW_STALE")

    def test_formal_path_emits_reference_srt_from_the_native_caption_track(self):
        """#585: v2 writes assets/captions/default.srt from the caption track.

        The sidecar SRT is a platform/reference soft subtitle only; the burn
        proof stays the native HyperFrames captions track (no storyboard
        ``subtitle`` key, no ASS/SRT burn flag).
        """
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = _formal_project(Path(td))
            srt_path = project / "assets" / "captions" / "default.srt"
            srt_path.unlink()
            self.assertFalse(srt_path.exists())

            receipt = video_production.produce_video_v2(
                project, slug="demo", compose_fn=_formal_compose_fn)
            self.assertEqual(receipt["state"], "QC_PASSED")

            self.assertTrue(srt_path.is_file())
            srt_text = srt_path.read_text(encoding="utf-8")
            self.assertEqual(
                srt_text,
                "1\n00:00:00,250 --> 00:00:03,000\n"
                "\u7b2c\u4e00\u53e5\u65c1\u767d\n\n"
                "2\n00:00:10,240 --> 00:00:13,000\n"
                "\u7b2c\u4e8c\u53e5\u65c1\u767d\n\n"
                "3\n00:00:20,240 --> 00:00:23,000\n"
                "\u7b2c\u4e09\u53e5\u65c1\u767d\n")

            # Standard SRT shape: incrementing index, HH:MM:SS,mmm timestamps,
            # monotonic bounds, and text equal to the caption track cue text.
            track = json.loads(
                (project / "work" / "v2-composition" / "caption-track.json")
                .read_text(encoding="utf-8"))
            blocks = srt_text.rstrip("\n").split("\n\n")
            self.assertEqual(len(blocks), track["cue_count"])
            previous_end_ms = None
            for index, (block, cue) in enumerate(
                    zip(blocks, track["cues"]), start=1):
                lines = block.split("\n")
                self.assertEqual(lines[0], str(index))
                match = re.fullmatch(
                    r"(\d{2}):(\d{2}):(\d{2}),(\d{3}) --> "
                    r"(\d{2}):(\d{2}):(\d{2}),(\d{3})", lines[1])
                self.assertIsNotNone(match, lines[1])
                h1, m1, s1, ms1, h2, m2, s2, ms2 = (
                    int(part) for part in match.groups())
                start_ms = ((h1 * 60 + m1) * 60 + s1) * 1000 + ms1
                end_ms = ((h2 * 60 + m2) * 60 + s2) * 1000 + ms2
                self.assertLess(start_ms, end_ms)
                if previous_end_ms is not None:
                    self.assertGreaterEqual(start_ms, previous_end_ms)
                previous_end_ms = end_ms
                self.assertEqual(lines[2], cue["text"])

            # Canonical QC now reports the SRT present as PASS while the burn
            # proof remains the native captions track.
            qc_doc = json.loads(
                (project / "receipts" / "qc-report-demo.json").read_text(
                    encoding="utf-8"))
            srt_check = next(check for check in qc_doc["checks"]
                             if check["id"] == "caption_srt_present")
            self.assertIs(srt_check["ok"], True, srt_check)
            self.assertEqual(srt_check["severity"], "PASS")
            subtitle = next(check for check in qc_doc["checks"]
                            if check["id"] == "subtitle_burned_or_track")
            self.assertIs(subtitle["ok"], True)
            self.assertEqual(subtitle["method"],
                             "hyperframes_captions_track/v1")

            board = json.loads(
                (project / "work" / "v2-storyboard.json").read_text(
                    encoding="utf-8"))
            self.assertNotIn("subtitle", board)
            compose_doc = json.loads(
                (project / "receipts" / "compose-v2.json").read_text(
                    encoding="utf-8"))
            self.assertIs(compose_doc["ass_subtitle_burn_used"], False)

    def test_formal_path_uses_work_storyboard_and_keeps_script_tree_untouched(self):
        """#585: production writes work/v2-storyboard.json, never script/."""
        from contentops.media import real_source_duration as rsd
        from contentops.workflow import copy_review, video_production
        from contentops.workflow.m5_transaction import check_final
        with tempfile.TemporaryDirectory() as td:
            project = _formal_project(Path(td), script_storyboard=False)
            script_board = project / "script" / "storyboard.json"
            work_board = project / "work" / "v2-storyboard.json"
            self.assertFalse(script_board.exists())
            self.assertEqual(copy_review.status(project)["state"], "APPROVED")
            before_fp = copy_review.copy_fingerprint(project)

            receipt = video_production.produce_video_v2(
                project, slug="demo", compose_fn=_formal_compose_fn)

            self.assertEqual(receipt["state"], "QC_PASSED")
            self.assertFalse(
                script_board.exists(),
                "formal production must never create script/storyboard.json")
            self.assertTrue(work_board.is_file())
            self.assertEqual(copy_review.copy_fingerprint(project), before_fp)
            self.assertEqual(copy_review.status(project)["state"], "APPROVED")
            self.assertEqual(receipt["copy_review_after_storyboard"]["state"],
                             "APPROVED")

            identity = receipt["final_identity"]
            self.assertEqual(identity["storyboard_path"], "work/v2-storyboard.json")
            self.assertEqual(identity["storyboard_sha256"], _sha(work_board))
            self.assertTrue(check_final(project, identity,
                                        "project://final/demo.mp4"))
            compose_doc = json.loads(
                (project / "receipts" / "compose-v2.json").read_text(
                    encoding="utf-8"))
            attempt = compose_doc["compose_attempt"]
            self.assertEqual(attempt["storyboard_path"], "work/v2-storyboard.json")
            self.assertEqual(attempt["storyboard_sha256"], _sha(work_board))
            self.assertEqual(rsd.project_storyboard_path(project).resolve(),
                             work_board.resolve())

            qc_doc = json.loads(
                (project / "receipts" / "qc-report-demo.json").read_text(
                    encoding="utf-8"))
            exists = next(check for check in qc_doc["checks"]
                          if check["id"] == "storyboard_exists")
            self.assertIs(exists["ok"], True, exists)
            measured = next(check for check in qc_doc["checks"]
                            if check["id"] == "real_source_duration_ratio")
            expected = rsd.check(project, output_duration_s=30.0, min_ratio=0.0,
                                 storyboard_path=work_board)
            self.assertEqual(measured["value"],
                             expected["real_source_duration_ratio"])
            self.assertEqual(measured["state"], expected["state"])

    def test_qc_reads_declared_work_storyboard_over_a_legacy_distractor(self):
        """#585: work/v2-storyboard.json wins when a stale script board exists."""
        from contentops.media import real_source_duration as rsd
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = _formal_project(Path(td), script_storyboard=False)
            receipt = video_production.produce_video_v2(
                project, slug="demo", compose_fn=_formal_compose_fn)
            self.assertEqual(receipt["state"], "QC_PASSED")
            work_board = project / "work" / "v2-storyboard.json"
            # A stale/legacy storyboard appears beside the declared v2 one.
            _write_json(project / "script" / "storyboard.json", {"shots": []})
            self.assertEqual(rsd.project_storyboard_path(project).resolve(),
                             work_board.resolve())
            import qc_video
            report = qc_video.qc(project, "demo.mp4")
            exists = next(check for check in report["checks"]
                          if check["id"] == "storyboard_exists")
            self.assertIs(exists["ok"], True, exists)
            parsed = [check for check in report["checks"]
                      if check["id"] == "storyboard_parses" and not check.get("ok")]
            self.assertEqual(parsed, [])
            measured = next(check for check in report["checks"]
                            if check["id"] == "real_source_duration_ratio")
            self.assertEqual(measured["state"], "PASS")
            self.assertEqual(measured["value"],
                             rsd.check(project, output_duration_s=30.0,
                                       min_ratio=0.0,
                                       storyboard_path=work_board)
                             ["real_source_duration_ratio"])

    def test_qc_fails_storyboard_checks_when_declared_work_storyboard_is_missing(self):
        """#585: a declared-but-missing v2 storyboard fails closed, no fallback."""
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = _formal_project(Path(td), script_storyboard=False)
            receipt = video_production.produce_video_v2(
                project, slug="demo", compose_fn=_formal_compose_fn)
            self.assertEqual(receipt["state"], "QC_PASSED")
            (project / "work" / "v2-storyboard.json").unlink()
            # A legacy board at the old path must not be silently substituted.
            _write_json(project / "script" / "storyboard.json",
                        _storyboard_for(project, [10.0, 10.0, 10.0]))
            import qc_video
            report = qc_video.qc(project, "demo.mp4")
            exists = next(check for check in report["checks"]
                          if check["id"] == "storyboard_exists")
            self.assertIs(exists["ok"], False, exists)
            parsed = next(check for check in report["checks"]
                          if check["id"] == "storyboard_parses")
            self.assertIs(parsed["ok"], False, parsed)
            self.assertIs(parsed["severity"], "FAIL")
            measured = next(check for check in report["checks"]
                            if check["id"] == "real_source_duration_ratio")
            self.assertEqual(measured["state"], "BLOCKED", measured)

    def test_tampered_work_storyboard_fails_check_final_and_stales_review(self):
        """#585: the work/ storyboard is bound by final_identity and review."""
        from datetime import datetime, timezone
        from contentops.workflow import video_production
        from contentops.workflow.m5_review_stage import current_human_review
        from contentops.workflow.m5_transaction import check_final
        with tempfile.TemporaryDirectory() as td:
            project = _formal_project(Path(td), script_storyboard=False)
            receipt = video_production.produce_video_v2(
                project, slug="demo", compose_fn=_formal_compose_fn)
            final = project / "final" / "demo.mp4"
            identity = receipt["final_identity"]
            self.assertEqual(identity["storyboard_path"], "work/v2-storyboard.json")
            self.assertTrue(check_final(project, identity,
                                        "project://final/demo.mp4"))
            review = json.loads((project / "receipts" / "human-review.json")
                                .read_text(encoding="utf-8"))
            review.update({
                "decision": "APPROVE", "state": "APPROVED",
                "reviewer": "Fixture Human",
                "reviewed_at": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"),
                "scores": {"visual": 5}, "production_ready": True,
            })
            _write_json(project / "receipts" / "human-review.json", review)
            self.assertTrue(current_human_review(
                project, ROOT, video=final)["approved"])
            work_board = project / "work" / "v2-storyboard.json"
            work_board.write_bytes(work_board.read_bytes() + b" ")
            self.assertFalse(check_final(project, identity,
                                         "project://final/demo.mp4"))
            stale = current_human_review(project, ROOT, video=final)
            self.assertFalse(stale["approved"])
            self.assertEqual(stale["reason"], "VIDEO_REVIEW_STALE")

    def test_blocked_canonical_qc_rolls_back_old_final_and_receipts(self):
        from contentops.workflow import m5_transaction, video_production
        with tempfile.TemporaryDirectory() as td:
            # EVIDENCE_LED account + pure-card storyboard -> the 70% real-source
            # duration gate fails and canonical QC blocks after promotion.
            project = _formal_project(Path(td), account_slug="x-superplay-1024")
            final = project / "final" / "demo.mp4"
            final.parent.mkdir(parents=True)
            final.write_bytes(b"OLD-REVIEWED-FINAL")
            old_review = json.dumps({"decision": "APPROVE", "reviewer": "Prior Human",
                                     "note": "old edition"}).encode()
            (project / "receipts" / "human-review.json").write_bytes(old_review)
            old_compose = json.dumps({"output_sha256": "OLD-SHA",
                                      "engine": "hyperframes"}).encode()
            (project / "receipts" / "compose-v2.json").write_bytes(old_compose)
            old_produce = json.dumps({"state": "OLD"}).encode()
            (project / "receipts" / "produce-video.json").write_bytes(old_produce)
            old_storyboard = (project / "script" / "storyboard.json").read_bytes()
            old_assets = (project / "sources" / "assets.json").read_bytes()
            old_qc = json.dumps({"overall": "OLD"}).encode()
            (project / "receipts" / "qc-report-demo.json").write_bytes(old_qc)
            old_proof = json.dumps({"schema": "old-proof"}).encode()
            (project / "final" / "demo.mp4.captions-track.json").write_bytes(old_proof)
            old_srt = (project / "assets" / "captions" /
                       "default.srt").read_bytes()

            with self.assertRaises(video_production.VideoProductionError) as caught:
                video_production.produce_video_v2(
                    project, slug="demo", compose_fn=_formal_compose_fn)
            self.assertIn("QC failed", str(caught.exception))
            self.assertEqual(final.read_bytes(), b"OLD-REVIEWED-FINAL")
            self.assertEqual(
                (project / "receipts" / "human-review.json").read_bytes(), old_review)
            self.assertEqual(
                (project / "receipts" / "compose-v2.json").read_bytes(), old_compose)
            self.assertEqual(
                (project / "receipts" / "produce-video.json").read_bytes(), old_produce)
            self.assertEqual(
                (project / "script" / "storyboard.json").read_bytes(), old_storyboard)
            self.assertEqual(
                (project / "sources" / "assets.json").read_bytes(), old_assets)
            self.assertEqual(
                (project / "receipts" / "qc-report-demo.json").read_bytes(), old_qc)
            self.assertEqual(
                (project / "final" / "demo.mp4.captions-track.json").read_bytes(),
                old_proof)
            self.assertEqual(
                (project / "assets" / "captions" /
                 "default.srt").read_bytes(),
                old_srt)
            failure = json.loads(
                (project / "receipts" / "compose-v2-last-failure.json")
                .read_text(encoding="utf-8"))
            self.assertEqual(failure["state"], "FAILED")
            self.assertIs(failure["promoted"], False)
            self.assertIs(failure["production_ready"], False)
            self.assertIs(failure["publish_authorized"], False)
            self.assertIn("QC failed", failure["error"])
            self.assertFalse(
                (project / "work" / "v2-storyboard.json").exists(),
                "a rolled-back attempt must not leave its work storyboard")
            self.assertEqual(
                m5_transaction._current(project)[1]["state"], "ROLLED_BACK")

    def test_storyboard_that_stales_copy_review_is_blocked_and_rolled_back(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = _formal_project(Path(td))
            old_storyboard = (project / "script" / "storyboard.json").read_bytes()

            def rewriting_compose(project, *, slug, output, preview, **kwargs):
                output = Path(output)
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(FAKE_MP4)
                # An edit to the approved copy lands while compose is running,
                # after the pre-render gate has already passed.
                (project / "script" / "master.md").write_text(
                    "# Master\n\nCopy edited after approval.\n",
                    encoding="utf-8")
                board = _storyboard_for(project, [10.0, 10.0, 10.0])
                board["shots"][0]["caption"] = "Unapproved caption rewrite"
                return {
                    "candidate": output,
                    "storyboard": board,
                    "compose_receipt": {
                        "schema": "contentops.v2-compose/v1",
                        "engine": "hyperframes",
                        "composition_inputs_sha256": "b" * 64,
                        "output_sha256": _sha(output),
                    },
                }

            with self.assertRaises(video_production.VideoProductionError) as caught:
                video_production.produce_video_v2(
                    project, slug="demo", compose_fn=rewriting_compose)
            self.assertIn("V2_COPY_REVIEW_STALE_AFTER_STORYBOARD",
                          str(caught.exception))
            self.assertFalse((project / "final" / "demo.mp4").exists())
            self.assertEqual(
                (project / "script" / "storyboard.json").read_bytes(), old_storyboard)
            self.assertFalse((project / "work" / "v2-storyboard.json").exists())
            self.assertFalse((project / "receipts" / "produce-video.json").exists())
            failure = json.loads(
                (project / "receipts" / "compose-v2-last-failure.json")
                .read_text(encoding="utf-8"))
            self.assertIs(failure["promoted"], False)

    def test_compose_without_valid_storyboard_fails_and_rolls_back(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = _formal_project(Path(td))
            old_storyboard = (project / "script" / "storyboard.json").read_bytes()

            def bad_compose(project, *, slug, output, preview, **kwargs):
                output = Path(output)
                output.parent.mkdir(parents=True, exist_ok=True)
                _write_fixture_mp4(output, duration=30.0)
                caption = _fixture_caption_track()
                _comp, inputs_sha = _write_native_composition(project, caption)
                return {
                    "candidate": output,
                    "storyboard": bad_compose.missing,
                    "compose_receipt": {
                        "schema": "contentops.v2-compose/v1",
                        "engine": "hyperframes",
                        "composition_dir": "work/v2-composition",
                        "composition_inputs_sha256": inputs_sha,
                        "output_sha256": _sha(output),
                    },
                }

            for missing in (None, {}, {"shots": []}, {"shots": "not-a-list"}):
                with self.subTest(storyboard=missing):
                    bad_compose.missing = missing
                    with self.assertRaises(video_production.VideoProductionError) as caught:
                        video_production.produce_video_v2(
                            project, slug="demo", compose_fn=bad_compose)
                    self.assertIn("V2_STORYBOARD_MISSING", str(caught.exception))
                    self.assertFalse((project / "final" / "demo.mp4").exists())
                    self.assertEqual(
                        (project / "script" / "storyboard.json").read_bytes(),
                        old_storyboard)
                    self.assertFalse(
                        (project / "work" / "v2-storyboard.json").exists())

    def test_formal_path_rejects_run_canonical_qc_false(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = _formal_project(Path(td))
            calls = []

            def compose_spy(*args, **kwargs):
                calls.append(1)
                raise AssertionError("compose must not run when canonical QC is disabled")

            with self.assertRaises(video_production.VideoProductionError) as caught:
                video_production.produce_video_v2(
                    project, slug="demo", compose_fn=compose_spy,
                    run_canonical_qc=False)
            self.assertIn("V2_CANONICAL_QC_REQUIRED", str(caught.exception))
            self.assertEqual(calls, [])
            self.assertFalse((project / "final").exists())

    def test_injected_gate_still_rechecks_approved_copy_review_after_storyboard(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = _formal_project(Path(td))
            old_storyboard = (project / "script" / "storyboard.json").read_bytes()

            def rewriting_compose(project, *, slug, output, preview, **kwargs):
                output = Path(output)
                output.parent.mkdir(parents=True, exist_ok=True)
                _write_fixture_mp4(output, duration=30.0)
                caption = _fixture_caption_track()
                _comp, inputs_sha = _write_native_composition(project, caption)
                board_path = project / "script" / "storyboard.json"
                board = json.loads(board_path.read_text(encoding="utf-8"))
                board["shots"][0]["caption"] = "Unapproved caption rewrite"
                # An edit to the approved copy during compose stales the signed
                # fingerprint even when the pre-render gate is injected; the
                # post-storyboard re-check must still refuse it.
                board_path.write_text(json.dumps(board, ensure_ascii=False),
                                      encoding="utf-8")
                return {
                    "candidate": output,
                    "storyboard": board,
                    "compose_receipt": {
                        "schema": "contentops.v2-compose/v1",
                        "engine": "hyperframes",
                        "composition_dir": "work/v2-composition",
                        "composition_inputs_sha256": inputs_sha,
                        "output_sha256": _sha(output),
                    },
                }

            injected_gate = lambda p, r: {"ok": True, "failures": [],  # noqa: E731
                                          "checks": [], "account_dna": None}
            with self.assertRaises(video_production.VideoProductionError) as caught:
                video_production.produce_video_v2(
                    project, slug="demo", compose_fn=rewriting_compose,
                    gate_fn=injected_gate)
            self.assertIn("V2_COPY_REVIEW_STALE_AFTER_STORYBOARD",
                          str(caught.exception))
            self.assertFalse((project / "final" / "demo.mp4").exists())
            self.assertEqual(
                (project / "script" / "storyboard.json").read_bytes(),
                old_storyboard)

    def test_success_marks_prior_failure_resolved_and_clears_qc_failed(self):
        from contentops.workflow import video_production
        with tempfile.TemporaryDirectory() as td:
            project = _formal_project(Path(td))

            def failing_compose(*args, **kwargs):
                raise RuntimeError("boom before candidate")

            with self.assertRaises(Exception):
                video_production.produce_video_v2(
                    project, slug="demo", compose_fn=failing_compose)
            failure_path = project / "receipts" / "compose-v2-last-failure.json"
            failed = json.loads(failure_path.read_text(encoding="utf-8"))
            self.assertEqual(failed["state"], "FAILED")
            self.assertIs(failed["promoted"], False)

            qc_failed = project / "receipts" / "compose-v2-qc-failed.json"
            _write_json(qc_failed, {
                "schema": "contentops.v2-qc-failed/v1", "state": "FAILED",
                "promoted": False})

            receipt = video_production.produce_video_v2(
                project, slug="demo", compose_fn=_formal_compose_fn)
            resolved = json.loads(failure_path.read_text(encoding="utf-8"))
            self.assertEqual(resolved["state"], "RESOLVED")
            self.assertIs(resolved["promoted"], True)
            self.assertEqual(resolved["resolved_by_video_sha256"],
                             receipt["video_sha256"])
            self.assertEqual(resolved["error"], failed["error"])
            self.assertFalse(qc_failed.exists())

    def test_concurrent_production_lock_reports_video_project_busy(self):
        from process_utils import hidden_popen, python_executable
        from contentops.workflow import m5_transaction, video_production
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            project = _formal_project(tmp)
            ready = tmp / "ready"
            exit_signal = tmp / "exit"
            child = (
                "import sys, time\n"
                "from pathlib import Path\n"
                f"sys.path.insert(0, {str(ROOT / 'src')!r})\n"
                "from contentops.workflow.m5_transaction import production\n"
                "p, ready, exit_signal = map(Path, sys.argv[1:])\n"
                "with production(p, slugs=('demo',)):\n"
                "    ready.write_text('ready')\n"
                "    start = time.monotonic()\n"
                "    while not exit_signal.exists() and time.monotonic() - start < 30:\n"
                "        time.sleep(0.05)\n"
            )
            process = hidden_popen(
                [python_executable(), "-c", child, str(project), str(ready),
                 str(exit_signal)])
            calls = []
            try:
                import time
                deadline = time.monotonic() + 15
                while (not ready.exists() and process.poll() is None
                       and time.monotonic() < deadline):
                    time.sleep(0.05)
                self.assertTrue(ready.exists(), "child failed to acquire the lock")

                def compose_spy(*args, **kwargs):
                    calls.append("compose")
                    raise AssertionError("compose must not run while locked")

                with self.assertRaises(Exception) as caught:
                    video_production.produce_video_v2(
                        project, slug="demo",
                        gate_fn=lambda p, r: {"ok": True, "failures": [],
                                              "checks": [], "account_dna": None},
                        compose_fn=compose_spy)
                self.assertIn("VIDEO_PROJECT_BUSY", str(caught.exception))
                self.assertEqual(calls, [])
                self.assertFalse((project / "final" / "demo.mp4").exists())
            finally:
                exit_signal.write_text("exit")
                process.communicate(timeout=30)
            self.assertFalse((project / "receipts" /
                              "compose-v2-last-failure.json").exists())
            self.assertIsNotNone(m5_transaction)


# ---------------------------------------------------------------------------
# Shared produce-video receipt predicate: 11 consumer differences (#582)
# ---------------------------------------------------------------------------

_RECEIPT_DROP = object()


def _receipt_quality_chain(project: Path, final: Path, *, overall: str = "PASS") -> dict:
    """Current technical + visual evidence files and the matching quality bundle."""
    from contentops.workflow.m5_review_stage import current_quality_evidence

    target = f"project://final/{final.name}"
    digest = _sha(final)
    receipts = project / "receipts"
    receipts.mkdir(parents=True, exist_ok=True)
    sheet = receipts / "visual-contact-sheet.png"
    sheet.write_bytes(b"\x89PNG\r\n\x1a\ncontact-sheet-fixture")
    visual = {"video_sha256": digest, "status": overall,
              "contact_sheet_sha256": _sha(sheet),
              "summary": {"extraction_failures": 0}}
    visual_path = receipts / "visual-qc.json"
    visual_path.write_text(json.dumps(visual), encoding="utf-8")
    gate = {"schema": "contentops.visual-gate/v1", "state": overall,
            "video_sha256": digest,
            "contact_sheet": "project://receipts/visual-contact-sheet.png",
            "contact_sheet_sha256": _sha(sheet),
            "visual_qc_sha256": _sha(visual_path),
            "frame_sampling": overall, "frame_sampling_failures": 0}
    (receipts / "visual-gate.json").write_text(json.dumps(gate), encoding="utf-8")
    qc = {"schema": "contentops.qc-canonical/v1", "currency": "CURRENT",
          "project": project.name, "graded_target": target, "overall": overall,
          "graded_video_sha256": digest,
          "m5_checks": {"blocked": False, "audio_stream": True},
          "checks": [{"id": "_video", "ok": True, "severity": "INFO", "path": target},
                     {"id": "audio_present", "ok": True, "severity": "PASS"}]}
    (receipts / f"qc-report-{final.stem}.json").write_text(
        json.dumps(qc), encoding="utf-8")
    quality = current_quality_evidence(project, target, digest)
    assert quality is not None
    return quality


def _receipt_fixture(tmp: Path, *, schema: str = "v2", filename: str | None = None,
                     overall: str = "PASS", overrides: dict | None = None) -> dict:
    """A real final MP4 with receipts a current STRICT producer would write."""
    project = tmp / "proj"
    (project / "final").mkdir(parents=True)
    (project / "receipts").mkdir(parents=True)
    name = filename or f"{project.name}.mp4"
    final = project / "final" / name
    final.write_bytes(b"final-video-bytes-" + b"v" * 64)
    target = f"project://final/{name}"
    digest = _sha(final)
    story = project / "work" / "v2-storyboard.json"
    story.parent.mkdir(parents=True, exist_ok=True)
    story.write_text(json.dumps({"shots": [{"id": "s1", "start": 0.0, "end": 1.0}]}),
                     encoding="utf-8")
    identity = m5_transaction.final_identity(project, final.stem, {
        "compose_attempt": {
            "engine": "hyperframes", "composer_state": "CURRENT_ATTEMPT_FILE",
            "run_id": "a" * 32, "returncode": 0, "promotion": "PROMOTED",
            "output_sha256": digest, "storyboard_sha256": _sha(story),
            "storyboard_path": "work/v2-storyboard.json",
            "composition_inputs_sha256": "b" * 64,
        }})
    quality = _receipt_quality_chain(project, final, overall=overall)
    if schema == "v2":
        receipt = {
            "schema": "contentops.produce-video/v2",
            "state": "QC_PASSED", "rendered": True, "mode": "STRICT",
            "engine": "hyperframes", "project": project.name, "slug": final.stem,
            "preview": False, "video": target, "video_sha256": digest,
            "final_identity": identity, "quality_evidence": quality,
            "production_ready": False, "publish_authorized": False,
        }
    elif schema == "v1":
        receipt = {
            "schema": "contentops.produce-video/v1",
            "project": project.name, "mode": "STRICT", "state": "QC_PASSED",
            "rendered": True, "technical_qc": "PASS", "video": target,
            "video_sha256": digest, "qc_receipt": f"qc-report-{final.stem}.json",
            "production_ready": False, "publish_authorized": False,
        }
    else:
        receipt = {"schema": schema, "state": "QC_PASSED", "rendered": True,
                   "mode": "STRICT", "video": target, "video_sha256": digest}
    if overrides:
        for key, value in overrides.items():
            if value is _RECEIPT_DROP:
                receipt.pop(key, None)
            else:
                receipt[key] = value
    receipt_path = project / "receipts" / "produce-video.json"
    _write_json(receipt_path, receipt)
    return {"project": project, "final": final, "target": target, "digest": digest,
            "identity": identity, "quality": quality, "receipt": receipt,
            "receipt_path": receipt_path}


def _contentops_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "contentops_cli_produce_receipt_tests", ROOT / "scripts" / "contentops.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _evaluate_receipt_consumers(fx: dict) -> tuple[dict, dict, bool]:
    """Run the three real consumers (contentops status, delivery, driver)."""
    module = _contentops_module()
    video = module._current_final_video(fx["project"])
    state = module._video_production_state(fx["project"], video)
    import video_deliver
    try:
        selected_video, selection = video_deliver._production_selection(fx["project"])
    except video_deliver.DeliverySelectionError as exc:
        deliver = {"ok": False, "error": str(exc)}
    else:
        deliver = {"ok": True, "video": selected_video, "selection": selection}
    from contentops.easel import driver
    receipt_path = fx.get("driver_path") or fx["receipt_path"]
    driver_data = fx.get("driver_data")
    if driver_data is None:
        driver_data = json.loads(receipt_path.read_text(encoding="utf-8"))
    driver_ok = driver._produce_video_receipt_ok(
        receipt_path, driver_data, project=fx.get("driver_project"))
    return state, deliver, driver_ok


def _v1_valid(tmp: Path, **overrides) -> dict:
    return _receipt_fixture(tmp, schema="v1", overrides=overrides or None)


def _v2_valid(tmp: Path, **overrides) -> dict:
    return _receipt_fixture(tmp, schema="v2", overrides=overrides or None)


def _case_qc_warn(tmp: Path) -> dict:
    return _receipt_fixture(tmp, schema="v2", overall="WARN")


def _case_dotdot_target(tmp: Path) -> dict:
    return _receipt_fixture(tmp, schema="v2", filename="..demo.mp4")


def _case_tampered_bytes(tmp: Path) -> dict:
    fx = _receipt_fixture(tmp, schema="v2")
    fx["final"].write_bytes(fx["final"].read_bytes() + b"x")
    return fx


def _case_foreign_sha(tmp: Path) -> dict:
    return _receipt_fixture(tmp, schema="v2", overrides={"video_sha256": "0" * 64})


def _case_path_binding(tmp: Path) -> dict:
    fx = _receipt_fixture(tmp, schema="v2")
    alternate = fx["project"] / "receipts" / "other.json"
    _write_json(alternate, fx["receipt"])
    fx["driver_path"] = alternate
    return fx


def _case_project_binding(tmp: Path) -> dict:
    fx = _receipt_fixture(tmp, schema="v2",
                          overrides={"project": "someone-elses-project"})
    fx["driver_project"] = f"projects/{fx['project'].name}"
    return fx


_PRODUCE_RECEIPT_DIFFERENCE_CASES = (
    # 1. schema: driver is v2-only; contentops and delivery also accept v1.
    {"difference": 1, "id": "v1-schema", "build": _v1_valid,
     "contentops": {"ok": True, "state": "QC_PASSED"},
     "deliver": {"ok": True}, "driver": False},
    # 2. v1 state: contentops allows QC_WARN_HISTORICAL; delivery requires QC_PASSED.
    {"difference": 2, "id": "v1-historical-warn-state",
     "build": lambda tmp: _v1_valid(tmp, state="QC_WARN_HISTORICAL"),
     "contentops": {"ok": True, "state": "QC_WARN_HISTORICAL"},
     "deliver": {"error": "VIDEO_SELECTION_REQUIRED: run STRICT production with current technical QC"},
     "driver": False},
    # 3. preview: driver requires literal False; contentops/delivery reject only True (v2).
    {"difference": 3, "id": "v2-preview-missing",
     "build": lambda tmp: _v2_valid(tmp, preview=_RECEIPT_DROP),
     "contentops": {"ok": True}, "deliver": {"ok": True}, "driver": False},
    {"difference": 3, "id": "v2-preview-true",
     "build": lambda tmp: _v2_valid(tmp, preview=True),
     "contentops": {"ok": False,
                    "detail": "produce-video is a preview receipt, not formal production"},
     "deliver": {"error": "VIDEO_SELECTION_REQUIRED: a preview receipt is not formal production"},
     "driver": False},
    # 4. production_ready is False: only the driver requires it.
    {"difference": 4, "id": "v2-production-ready-true",
     "build": lambda tmp: _v2_valid(tmp, production_ready=True),
     "contentops": {"ok": True}, "deliver": {"ok": True}, "driver": False},
    # 5. rendered is True: contentops and driver require it; delivery does not.
    {"difference": 5, "id": "v2-rendered-false",
     "build": lambda tmp: _v2_valid(tmp, rendered=False),
     "contentops": {"ok": False, "detail": "produce-video rendered is not true"},
     "deliver": {"ok": True}, "driver": False},
    # 6. QC overall PASS: delivery requires it; contentops/driver accept WARN.
    {"difference": 6, "id": "v2-qc-warn-overall", "build": _case_qc_warn,
     "contentops": {"ok": True},
     "deliver": {"error": "SELECTED_QC_REQUIRED: selected version and current QC disagree"},
     "driver": True},
    # 7. qc_receipt field: only delivery validates it (v2 may omit it; v1 may not).
    {"difference": 7, "id": "v2-qc-receipt-wrong-name",
     "build": lambda tmp: _v2_valid(tmp, qc_receipt="qc-report-other.json"),
     "contentops": {"ok": True},
     "deliver": {"error": "SELECTED_QC_REQUIRED: receipt does not select this video's QC"},
     "driver": True},
    {"difference": 7, "id": "v1-qc-receipt-missing",
     "build": lambda tmp: _v1_valid(tmp, qc_receipt=_RECEIPT_DROP),
     "contentops": {"ok": True},
     "deliver": {"error": "SELECTED_QC_REQUIRED: receipt does not select this video's QC"},
     "driver": False},
    # 8. project field + receipts path binding: only the driver enforces them.
    {"difference": 8, "id": "v2-foreign-project-field", "build": _case_project_binding,
     "contentops": {"ok": True}, "deliver": {"ok": True}, "driver": False},
    {"difference": 8, "id": "v2-noncanonical-receipt-path", "build": _case_path_binding,
     "contentops": {"ok": True}, "deliver": {"ok": True}, "driver": False},
    # 9. target-name validation differs per consumer (driver strict, delivery named_final,
    #    contentops derives the target from the current final file).
    {"difference": 9, "id": "v2-target-parent-reference-name",
     "build": _case_dotdot_target,
     "contentops": {"ok": False, "state": "MISSING_ARTIFACT"},
     "deliver": {"ok": True}, "driver": False},
    {"difference": 9, "id": "v2-target-backslash-name",
     "build": lambda tmp: _v2_valid(tmp, video="project://final/a" + chr(92) + "b.mp4"),
     "contentops": {"ok": False, "state": "INVALID",
                    "detail": "produce-video target does not match the current final video"},
     "deliver": {"error": "SELECTED_VIDEO_INVALID: select one MP4 filename in final/"},
     "driver": False},
    # 10. digest handling: contentops compares the file digest, delivery binds the
    #     QC report and current bytes, driver validates 64-hex and hashes the file.
    {"difference": 10, "id": "v2-final-bytes-changed", "build": _case_tampered_bytes,
     "contentops": {"ok": False,
                    "detail": "produce-video video_sha256 does not match current final bytes"},
     "deliver": {"error": "SELECTED_VIDEO_CHANGED: review and grade the current output"},
     "driver": False},
    {"difference": 10, "id": "v2-receipt-digest-mismatch", "build": _case_foreign_sha,
     "contentops": {"ok": False,
                    "detail": "produce-video video_sha256 does not match current final bytes"},
     "deliver": {"error": "SELECTED_QC_REQUIRED: selected version and current QC disagree"},
     "driver": False},
    # 11. error surface: contentops dict + reason, delivery raises a code, driver bool.
    {"difference": 11, "id": "unknown-schema",
     "build": lambda tmp: _receipt_fixture(tmp, schema="contentops.produce-video/v9"),
     "contentops": {"ok": False, "detail": "produce-video schema mismatch"},
     "deliver": {"error": "VIDEO_SELECTION_REQUIRED: run STRICT production with current technical QC"},
     "driver": False},
)


class ProduceReceiptPredicateDifferencesTests(unittest.TestCase):
    """The three produce-video consumers keep their exact, differing acceptance
    rules while sharing one predicate (seam #582)."""

    def test_every_semantic_difference_is_covered(self):
        covered = {case["difference"] for case in _PRODUCE_RECEIPT_DIFFERENCE_CASES}
        self.assertEqual(covered, set(range(1, 12)))

    def test_each_difference_keeps_each_consumer_semantics(self):
        for case in _PRODUCE_RECEIPT_DIFFERENCE_CASES:
            with self.subTest(case=case["id"]):
                with tempfile.TemporaryDirectory() as td:
                    fx = case["build"](Path(td))
                    state, deliver, driver_ok = _evaluate_receipt_consumers(fx)
                    self._assert_contentops(case["contentops"], state)
                    self._assert_deliver(case["deliver"], deliver)
                    self.assertEqual(driver_ok, case["driver"])

    def _assert_contentops(self, expected, state):
        self.assertEqual(state["ok"], expected["ok"], state)
        if "state" in expected:
            self.assertEqual(state["state"], expected["state"], state)
        if "detail" in expected:
            self.assertIn(expected["detail"], state["detail"], state)

    def _assert_deliver(self, expected, deliver):
        if expected.get("ok"):
            self.assertTrue(deliver["ok"], deliver)
            selection = deliver["selection"]
            self.assertEqual(selection["scope"], "TECHNICAL_QC_BOUND")
            self.assertEqual(selection["production_receipt"],
                             "receipts/produce-video.json")
            self.assertEqual(selection["sha256"], _sha(deliver["video"]))
            self.assertTrue(selection["target"].startswith("project://final/"))
            self.assertTrue(selection["qc_receipt"].startswith("receipts/qc-report-"))
        else:
            self.assertFalse(deliver["ok"], deliver)
            self.assertEqual(deliver["error"], expected["error"])

    def test_valid_v2_receipt_accepted_by_all_and_tampered_sha_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            fx = _v2_valid(Path(td))
            state, deliver, driver_ok = _evaluate_receipt_consumers(fx)
            self.assertTrue(state["ok"], state)
            self.assertEqual(state["state"], "QC_PASSED")
            self.assertEqual(state["receipt"], "receipts/produce-video.json")
            self.assertEqual(
                state["detail"],
                "current unified v2 production receipt bound to the final bytes")
            self.assertTrue(deliver["ok"], deliver)
            self.assertEqual(deliver["selection"], {
                "scope": "TECHNICAL_QC_BOUND",
                "target": fx["target"],
                "sha256": fx["digest"],
                "production_receipt": "receipts/produce-video.json",
                "qc_receipt": f"receipts/qc-report-{fx['final'].stem}.json",
            })
            self.assertEqual(deliver["video"], fx["final"])
            self.assertIs(driver_ok, True)

            _write_json(fx["receipt_path"],
                        dict(fx["receipt"], video_sha256="0" * 64))
            state, deliver, driver_ok = _evaluate_receipt_consumers(fx)
            self.assertFalse(state["ok"])
            self.assertIn("video_sha256 does not match current final bytes",
                          state["detail"])
            self.assertFalse(deliver["ok"])
            self.assertTrue(deliver["error"].startswith("SELECTED_"), deliver)
            self.assertIs(driver_ok, False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
