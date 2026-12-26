"""Offline tests for the operator BGM library, its M5 stage and the gate policy.

Run standalone: ``python tests/test_bgm_library.py``. No ffmpeg, no provider,
no network and no download: all audio bytes are tiny synthetic fixtures.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import m5_production as m5  # noqa: E402
import production_gates as gates  # noqa: E402
import make_content  # noqa: E402
from contentops.media import bgm_library as lib  # noqa: E402
from contentops.paths import relative_label  # noqa: E402
from contentops.workflow import m5_bgm_library_stage as stage_mod  # noqa: E402

MANIFEST = ROOT / "config" / "media" / "bgm-library.json"
FIVE_TITLES = ["The king", "Winning game", "Among the stars", "Lifetime", "Coming days"]
FIVE_IDS = ["the-king", "winning-game", "among-the-stars", "lifetime", "coming-days"]


def _rights_record(**overrides):
    record = {
        "schema": "contentops.media-rights-review/v1",
        "license_id": "OWNED-BY-OPERATOR",
        "source_url": "OWNED",
        "reviewed_by": "fixture-reviewer",
        "reviewed_at": "2026-10-31",
        "attribution": "operator-owned synthetic test track",
        "synthetic": False,
    }
    record.update(overrides)
    return record


def _write_usable_track(root: Path, track_id: str, filename: str,
                        data: bytes | None = None) -> bytes:
    root.mkdir(parents=True, exist_ok=True)
    body = data if data is not None else f"synthetic-{track_id}-audio".encode("utf-8")
    (root / filename).write_bytes(body)
    (root / f"{track_id}.rights.json").write_text(
        json.dumps(_rights_record(), ensure_ascii=False, indent=2), encoding="utf-8")
    return body


def _repo_label(path: Path, repo_root: Path) -> str:
    return relative_label(path, repo_root)


class CatalogTests(unittest.TestCase):
    def test_catalog_declares_the_five_operator_tracks(self):
        catalog = lib.load_library(MANIFEST)
        self.assertEqual(catalog["schema"], lib.LIBRARY_SCHEMA)
        self.assertEqual([row["title"] for row in catalog["tracks"]], FIVE_TITLES)
        self.assertEqual([row["id"] for row in catalog["tracks"]], FIVE_IDS)
        self.assertGreaterEqual(catalog["max_db_below_voice"], 18.0)
        self.assertTrue(0.0 < catalog["default_volume"] <= 1.0)
        self.assertEqual(catalog["local_root"], "assert/bgm")

    def test_invalid_catalog_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "library.json"
            cases = [
                {"schema": "wrong", "tracks": [{"id": "a", "title": "A"}]},
                {"schema": lib.LIBRARY_SCHEMA, "tracks": []},
                {"schema": lib.LIBRARY_SCHEMA,
                 "tracks": [{"id": "a", "title": "A"}, {"id": "a", "title": "B"}]},
                {"schema": lib.LIBRARY_SCHEMA, "max_db_below_voice": 10,
                 "tracks": [{"id": "a", "title": "A"}]},
                {"schema": lib.LIBRARY_SCHEMA, "default_volume": 0,
                 "tracks": [{"id": "a", "title": "A"}]},
                {"schema": lib.LIBRARY_SCHEMA, "local_root": "../escape",
                 "tracks": [{"id": "a", "title": "A"}]},
            ]
            for payload in cases:
                bad.write_text(json.dumps(payload), encoding="utf-8")
                with self.assertRaises(lib.BgmLibraryError):
                    lib.load_library(bad)


class ResolutionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "bgm"
        self.catalog = lib.load_library(MANIFEST)

    def test_title_or_id_match_and_rights_record_make_a_track_usable(self):
        body = _write_usable_track(self.root, "the-king", "The king.mp3")
        _write_usable_track(self.root, "winning-game", "WINNING_GAME.wav")
        resolved = lib.resolve_library(self.catalog, ROOT, library_root=self.root)
        self.assertEqual(resolved["state"], "READY")
        by_id = {row["id"]: row for row in resolved["tracks"]}
        self.assertEqual(by_id["the-king"]["state"], lib.USABLE)
        self.assertEqual(by_id["the-king"]["file_name"], "The king.mp3")
        self.assertEqual(by_id["the-king"]["sha256"],
                         hashlib.sha256(body).hexdigest())
        self.assertEqual(by_id["the-king"]["rights"]["license_id"], "OWNED-BY-OPERATOR")
        self.assertEqual(by_id["winning-game"]["state"], lib.USABLE)
        self.assertEqual(by_id["lifetime"]["state"], lib.MISSING_FILE)
        self.assertEqual(resolved["usable_count"], 2)

    def test_missing_or_refused_rights_stays_pending(self):
        self.root.mkdir(parents=True)
        (self.root / "lifetime.mp3").write_bytes(b"synthetic-lifetime")
        resolved = lib.resolve_library(self.catalog, ROOT, library_root=self.root)
        row = next(item for item in resolved["tracks"] if item["id"] == "lifetime")
        self.assertEqual(row["state"], lib.RIGHTS_PENDING)
        self.assertTrue(any("rights record missing" in p for p in row["problems"]))
        # A software licence cannot clear media; fail closed as well.
        (self.root / "lifetime.rights.json").write_text(
            json.dumps(_rights_record(license_id="MIT")), encoding="utf-8")
        resolved = lib.resolve_library(self.catalog, ROOT, library_root=self.root)
        row = next(item for item in resolved["tracks"] if item["id"] == "lifetime")
        self.assertEqual(row["state"], lib.RIGHTS_PENDING)
        self.assertTrue(any("refused" in p for p in row["problems"]))

    def test_ambiguous_or_missing_files_are_refused(self):
        _write_usable_track(self.root, "the-king", "The king.mp3")
        (self.root / "the-king.wav").write_bytes(b"second-copy")
        resolved = lib.resolve_library(self.catalog, ROOT, library_root=self.root)
        row = next(item for item in resolved["tracks"] if item["id"] == "the-king")
        self.assertEqual(row["state"], lib.AMBIGUOUS_FILE)
        missing = lib.resolve_library(self.catalog, ROOT,
                                      library_root=Path(self.tmp.name) / "absent")
        self.assertEqual(missing["state"], lib.NO_USABLE_TRACK)
        self.assertFalse(missing["root_exists"])


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "bgm"
        for track_id, filename in (("the-king", "The king.mp3"),
                                   ("lifetime", "Lifetime.mp3"),
                                   ("coming-days", "Coming days.mp3")):
            _write_usable_track(self.root, track_id, filename)
        self.catalog = lib.load_library(MANIFEST)
        self.resolved = lib.resolve_library(self.catalog, ROOT, library_root=self.root)

    def test_explicit_track_wins_and_unknown_or_unusable_is_refused(self):
        selected = lib.select_track(self.resolved, track_id="lifetime",
                                    selection_key="project-a")
        self.assertEqual(selected["state"], "SELECTED")
        self.assertEqual(selected["selection"], "explicit")
        self.assertEqual(selected["track"]["id"], "lifetime")
        with self.assertRaises(lib.BgmLibraryError) as ctx:
            lib.select_track(self.resolved, track_id="not-a-track")
        self.assertEqual(ctx.exception.code, "BGM_TRACK_UNKNOWN")
        with self.assertRaises(lib.BgmLibraryError) as ctx:
            lib.select_track(self.resolved, track_id="winning-game")
        self.assertEqual(ctx.exception.code, "BGM_TRACK_NOT_USABLE")

    def test_auto_selection_rotates_deterministically_by_project(self):
        first = lib.select_track(self.resolved, selection_key="project-a")["track"]["id"]
        second = lib.select_track(self.resolved, selection_key="project-a")["track"]["id"]
        self.assertEqual(first, second)
        chosen = {lib.select_track(self.resolved, selection_key=f"project-{i}")["track"]["id"]
                  for i in range(30)}
        self.assertGreaterEqual(len(chosen), 2)
        empty = lib.resolve_library(self.catalog, ROOT,
                                    library_root=Path(self.tmp.name) / "empty")
        with self.assertRaises(lib.BgmLibraryError) as ctx:
            lib.select_track(empty)
        self.assertEqual(ctx.exception.code, "BGM_NO_USABLE_TRACK")


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "repo"
        self.project = self.repo / "projects" / "p1"
        (self.project / "sources").mkdir(parents=True)
        (self.project / "sources" / "assets.json").write_text(
            json.dumps({"schema": lib.ASSET_MANIFEST_SCHEMA, "assets": []}),
            encoding="utf-8")
        self.library_root = self.repo / "assert" / "bgm"
        _write_usable_track(self.library_root, "the-king", "The king.mp3")
        _write_usable_track(self.library_root, "lifetime", "Lifetime.mp3")
        self.catalog = lib.load_library(MANIFEST)
        resolved = lib.resolve_library(self.catalog, self.repo,
                                       library_root=self.library_root)
        self.resolve = {row["id"]: row for row in resolved["tracks"]}

    def _import(self, track_id):
        return lib.import_track(self.project, self.resolve[track_id], self.library_root,
                                repo_root=self.repo, relative_label=_repo_label)

    def test_import_copies_bytes_and_registers_a_rights_checked_asset(self):
        result = self._import("the-king")
        row = result["asset"]
        self.assertEqual(row["id"], "bgm-the-king")
        self.assertEqual(row["type"], "BGM")
        self.assertEqual(row["origin"], "BGM_LIBRARY")
        self.assertEqual(row["repo_path"], "projects/p1/assets/bgm/the-king.mp3")
        self.assertEqual(row["rights"]["review_evidence"],
                         "assets/bgm/the-king.rights.json")
        self.assertTrue((self.project / "assets" / "bgm" / "the-king.mp3").is_file())
        self.assertTrue((self.project / "assets" / "bgm" / "the-king.rights.json").is_file())
        manifest = json.loads(
            (self.project / "sources" / "assets.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["assets"]), 1)
        from contentops.media.rights_gate import validate_declared_asset
        validate_declared_asset(manifest["assets"][0], self.project)

    def test_import_is_idempotent_and_replaces_an_older_library_choice(self):
        self._import("the-king")
        self._import("the-king")
        manifest = json.loads(
            (self.project / "sources" / "assets.json").read_text(encoding="utf-8"))
        self.assertEqual([r["id"] for r in manifest["assets"]], ["bgm-the-king"])
        self._import("lifetime")
        manifest = json.loads(
            (self.project / "sources" / "assets.json").read_text(encoding="utf-8"))
        self.assertEqual([r["id"] for r in manifest["assets"]], ["bgm-lifetime"])

    def test_non_library_bgm_declaration_conflicts(self):
        manifest_path = self.project / "sources" / "assets.json"
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        payload["assets"].append({"id": "manual-bed", "type": "BGM",
                                  "repo_path": "projects/p1/assets/bed.mp3",
                                  "sha256": "0" * 64, "permission": "OWNED"})
        manifest_path.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaises(lib.BgmLibraryError) as ctx:
            self._import("the-king")
        self.assertEqual(ctx.exception.code, "BGM_SOURCE_CONFLICT")

    def test_library_audio_changed_after_resolution_is_refused(self):
        (self.library_root / "The king.mp3").write_bytes(b"different-bytes")
        with self.assertRaises(lib.BgmLibraryError) as ctx:
            self._import("the-king")
        self.assertEqual(ctx.exception.code, "BGM_SOURCE_CHANGED")


class StageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.library_root = Path(self.tmp.name) / "library"
        _write_usable_track(self.library_root, "the-king", "The king.mp3")
        self.manifest = Path(self.tmp.name) / "catalog.json"
        self.manifest.write_text(json.dumps({
            "schema": lib.LIBRARY_SCHEMA,
            "local_root": "assert/bgm",
            "default_volume": 0.18,
            "max_db_below_voice": 18,
            "tracks": [{"id": "the-king", "title": "The king"}],
        }), encoding="utf-8")
        self.fixture_parent = ROOT / "projects" / "_local"
        self.fixture_parent.mkdir(parents=True, exist_ok=True)
        self.project = self.fixture_parent / f"bgm-library-test-{uuid.uuid4().hex[:10]}"
        (self.project / "sources").mkdir(parents=True)
        (self.project / "script").mkdir(parents=True)
        (self.project / "assets").mkdir(parents=True)
        self.addCleanup(lambda: shutil.rmtree(self.project, ignore_errors=True))
        visual = self.project / "assets" / "support.png"
        visual.write_bytes(b"synthetic-visual-fixture")
        rel_visual = _repo_label(visual, ROOT)
        (self.project / "sources" / "assets.json").write_text(json.dumps({
            "schema": lib.ASSET_MANIFEST_SCHEMA,
            "assets": [{
                "id": "support_visual", "type": "REAL_SCREENSHOT",
                "repo_path": rel_visual, "permission": "CREATED_BY_OWNER",
                "sha256": hashlib.sha256(visual.read_bytes()).hexdigest(),
                "usage_scope": "fixture", "evidence_capable": False,
            }],
        }), encoding="utf-8")

    def _stage(self, config, **kwargs):
        return stage_mod.stage_bgm_library(
            self.project, config, repo_root=ROOT, blocked_error=ValueError,
            write_json=m5._write_json, relative_label=_repo_label,
            library_manifest=self.manifest, library_root=self.library_root,
            **kwargs)

    def test_stage_writes_receipt_and_storyboard_uses_bgm_volume(self):
        config = {"id": self.project.name,
                  "bgm_library": {"enabled": True, "track": "the-king"}}
        result = self._stage(config)
        self.assertEqual(result["state"], "OK")
        bgm = result["audio"]["bgm"]
        self.assertEqual(bgm["volume"], 0.18)
        self.assertTrue(bgm["repo_path"].endswith("assets/bgm/the-king.mp3"))
        receipt_path = self.project / "receipts" / "bgm-library-stage.json"
        receipt_text = receipt_path.read_text(encoding="utf-8")
        self.assertNotIn(str(Path(self.tmp.name)), receipt_text)
        receipt = json.loads(receipt_text)
        self.assertEqual(receipt["schema"], lib.STAGE_SCHEMA)
        self.assertFalse(receipt["download_attempted"])
        self.assertFalse(receipt["production_ready"])
        self.assertEqual(receipt["human_review"], "PENDING_FOUNDER_REVIEW")
        self.assertEqual(receipt["selected_track"]["id"], "the-king")

        assets = m5.stage_assets(self.project)
        self.assertIn("bgm-the-king", assets)
        script = {"lines": [{"id": "s1", "asset_id": "support_visual",
                             "narration": "fixture narration", "caption": "fixture",
                             "claim": None}]}
        narration = {"duration_s": 5.0, "lines": [{"start": 0.0, "duration": 5.0}]}
        storyboard = m5.stage_storyboard(
            self.project, config, script, narration, {"lines": []}, assets,
            media_audio=result["audio"])["storyboard"]
        self.assertEqual(storyboard["bgm"], bgm["repo_path"])
        self.assertEqual(storyboard["bgm_volume"], 0.18)

    def test_stage_refuses_conflicts_local_only_flags_and_bad_volume(self):
        with self.assertRaises(ValueError):
            self._stage({"bgm_library": {"enabled": True}},
                        media_audio={"bgm": {"repo_path": "assets/other.mp3"},
                                     "sfx": []})
        with self.assertRaises(ValueError):
            self._stage({"bgm_library": {"enabled": True, "allow_network": True}})
        with self.assertRaises(ValueError):
            self._stage({"bgm_library": {"enabled": True, "volume": 0}})
        with self.assertRaises(ValueError):
            self._stage({"bgm_library": {"enabled": True, "volume": "loud"}})
        self.assertEqual(self._stage({})["state"], "DISABLED")
        self.assertEqual(self._stage({"bgm_library": {"enabled": False}})["state"],
                         "DISABLED")


class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name) / "project"
        self.project.mkdir()

    def _intent(self, **overrides):
        kw = {
            "account": "explorer", "asset_policy": "supplement",
            "avatar_intro": "no", "avatar_outro": "no", "avatar_quota_budget": None,
            "narration": "sapi", "motion_backend": "none",
            "reviewer": "Fixture Reviewer", "opinion": "fixture intent",
            "bgm_policy": "library", "bgm_track": "lifetime",
            "root": ROOT,
        }
        kw.update(overrides)
        return gates.write_intent(self.project, **kw)

    def test_answer_records_library_policy_and_writes_project_block(self):
        intent = self._intent()
        self.assertEqual(intent["bgm_policy"], "library")
        self.assertEqual(intent["bgm_track"], "lifetime")
        gates.apply_project_config(self.project, intent)
        text = (self.project / "project.yaml").read_text(encoding="utf-8")
        self.assertIn("bgm_library:", text)
        self.assertIn("track: lifetime", text)
        gates.apply_project_config(self.project, intent)
        self.assertEqual((self.project / "project.yaml").read_text(encoding="utf-8"), text)

    def test_track_option_requires_library_policy_and_known_id(self):
        with self.assertRaises(gates.GateError) as ctx:
            self._intent(bgm_policy="none", bgm_track="lifetime")
        self.assertEqual(ctx.exception.code, "BGM_TRACK_POLICY_CONFLICT")
        with self.assertRaises(gates.GateError) as ctx:
            self._intent(bgm_track="not-a-track")
        self.assertEqual(ctx.exception.code, "BGM_TRACK_UNKNOWN")

    def test_runtime_readiness_requires_a_usable_local_track(self):
        root = Path(self.tmp.name) / "repo"
        (root / "config" / "media").mkdir(parents=True)
        (root / "config" / "media" / "bgm-library.json").write_text(json.dumps({
            "schema": lib.LIBRARY_SCHEMA,
            "local_root": "assert/bgm",
            "default_volume": 0.18,
            "max_db_below_voice": 18,
            "tracks": [{"id": "the-king", "title": "The king"}],
        }), encoding="utf-8")
        (root / "script").mkdir(parents=True)
        (root / "sources").mkdir(parents=True)
        (root / "script" / "script.json").write_text('{"lines": []}', encoding="utf-8")
        (root / "script" / "claims.json").write_text('{"claims": []}', encoding="utf-8")
        (root / "sources" / "assets.json").write_text('{"assets": []}', encoding="utf-8")
        (self.project / "script").mkdir()
        (self.project / "sources").mkdir()
        (self.project / "script" / "script.json").write_text('{"lines": []}', encoding="utf-8")
        (self.project / "script" / "claims.json").write_text('{"claims": []}', encoding="utf-8")
        (self.project / "sources" / "assets.json").write_text('{"assets": []}', encoding="utf-8")
        library_dir = Path(self.tmp.name) / "library"
        library_dir.mkdir()
        intent = {"bgm_policy": "library", "bgm_track": "auto",
                  "narration": "sapi", "motion_backend": "none"}
        with mock.patch.dict(os.environ, {"CONTENTOPS_BGM_LIBRARY": str(library_dir)}):
            report = gates.runtime_readiness(self.project, intent, root=root)
            self.assertTrue(any("bgm=library" in item for item in report["problems"]))
            _write_usable_track(library_dir, "the-king", "The king.mp3")
            report = gates.runtime_readiness(self.project, intent, root=root)
            self.assertFalse(any("bgm=library" in item for item in report["problems"]))
        (self.project / "project.yaml").write_text(
            "id: fixture\nbgm_library:\n  enabled: false\n", encoding="utf-8")
        report = gates.runtime_readiness(self.project, intent, root=root)
        self.assertTrue(any("disabled" in item for item in report["problems"]))

    def test_make_content_accepts_bgm_track_argument(self):
        parser = make_content.build_parser()
        args = parser.parse_args(["answer", "--project", "projects/x",
                                  "--bgm", "library", "--bgm-track", "lifetime"])
        self.assertEqual(args.bgm, "library")
        self.assertEqual(args.bgm_track, "lifetime")
        self.assertIn("library", gates.BGM_POLICIES)


class M5BuildIntegrationTests(unittest.TestCase):
    def test_build_runs_library_stage_and_passes_bgm_to_storyboard(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        library_dir = Path(tmp.name) / "library"
        _write_usable_track(library_dir, "the-king", "The king.mp3")
        fixture_parent = ROOT / "projects" / "_local"
        fixture_parent.mkdir(parents=True, exist_ok=True)
        project = fixture_parent / f"bgm-build-test-{uuid.uuid4().hex[:10]}"
        self.addCleanup(lambda: shutil.rmtree(project, ignore_errors=True))
        (project / "sources").mkdir(parents=True)
        (project / "script").mkdir(parents=True)
        (project / "assets").mkdir(parents=True)
        visual = project / "assets" / "support.png"
        visual.write_bytes(b"synthetic-visual-fixture")
        (project / "sources" / "assets.json").write_text(json.dumps({
            "schema": lib.ASSET_MANIFEST_SCHEMA,
            "assets": [{
                "id": "support_visual", "type": "REAL_SCREENSHOT",
                "repo_path": _repo_label(visual, ROOT),
                "permission": "CREATED_BY_OWNER",
                "sha256": hashlib.sha256(visual.read_bytes()).hexdigest(),
                "usage_scope": "fixture", "evidence_capable": False,
            }],
        }), encoding="utf-8")
        (project / "script" / "claims.json").write_text(
            json.dumps({"schema": "contentops.claim-ledger/v1", "claims": []}),
            encoding="utf-8")
        (project / "script" / "script.json").write_text(json.dumps({
            "schema": "contentops.m5-script/v1",
            "lines": [{"id": "s1", "asset_id": "support_visual",
                       "narration": "fixture narration", "caption": "fixture"}],
        }), encoding="utf-8")
        config = {"id": project.name, "source_refs": [],
                  "bgm_library": {"enabled": True, "track": "the-king"}}
        captured = {}

        def fake_storyboard(project_arg, config_arg, script, narration, subtitles,
                            assets, media_audio=None):
            captured["media_audio"] = media_audio
            captured["assets"] = assets
            return {"shots": len(assets), "storyboard": {}}

        originals = (m5._read_yaml, m5.stage_narration, m5.stage_subtitles,
                     m5.stage_storyboard)
        try:
            m5._read_yaml = lambda path: config
            m5.stage_narration = lambda project_arg, script, **kwargs: {
                "duration_s": 1.0, "engine": "fixture",
                "lines": [{"line_id": "s1", "start": 0.0, "duration": 1.0}]}
            m5.stage_subtitles = lambda project_arg, script, narration: {"cues": 0}
            m5.stage_storyboard = fake_storyboard
            with mock.patch.dict(os.environ, {"CONTENTOPS_BGM_LIBRARY": str(library_dir)}):
                result = m5.build(project, skip_compose=True, require_copy_review=False)
        finally:
            (m5._read_yaml, m5.stage_narration, m5.stage_subtitles,
             m5.stage_storyboard) = originals
        self.assertEqual(result["stages"]["bgm_library"]["state"], "OK")
        self.assertEqual(result["stages"]["bgm_library"]["track"], "the-king")
        self.assertIn("bgm-the-king", captured["assets"])
        bgm = captured["media_audio"]["bgm"]
        self.assertEqual(bgm["volume"], 0.18)
        self.assertTrue(bgm["repo_path"].endswith("assets/bgm/the-king.mp3"))
        self.assertFalse(result["production_ready"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
