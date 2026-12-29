"""Pure metadata/policy tests for current A/B-roll audio contract (slice 423-C).

No generated, downloaded or heard audio is used. Runs via unittest.
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for item in (ROOT / "src", ROOT / "scripts"):
    if str(item) not in sys.path:
        sys.path.insert(0, str(item))

from contentops.media.storyboard_adapter import StoryboardContractError, validate_dub_audio_strategy  # noqa: E402
from contentops.workflow.m5_media_use_stage import current_project_audio_path, current_support_audio  # noqa: E402


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


class CurrentVideoAudioContractTest(unittest.TestCase):
    def test_native_strategy_rejected_consistently(self) -> None:
        for settings in (
            {"audio_strategy": "NATIVE"},
            {"audio_strategy": "KEEP"},
            {"audio_strategy": None},
            {"target": {"audio_strategy": "mix"}},
            {"narration": {"audio_strategy": "NATIVE"}},
            {"audio": {"audio_strategy": False}},
        ):
            with self.assertRaisesRegex(StoryboardContractError, "NATIVE_AROLL_UNSUPPORTED"):
                validate_dub_audio_strategy(settings)
        for settings in (
            {},
            {"audio_strategy": "DUB_NARRATION"},
            {"target": {"audio_strategy": "DUB_NARRATION"}},
        ):
            validate_dub_audio_strategy(settings)

    def test_audio_labels_cannot_select_another_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            project = tmp_path / "project"
            target = project / "assets/voice/narration.wav"
            target.parent.mkdir(parents=True)
            target.write_bytes(b"NOT AUDIO - test bytes")
            other = target.with_name("other.wav")
            other.write_bytes(b"NOT AUDIO - test bytes")
            self.assertEqual(
                current_project_audio_path(project, tmp_path, "project://assets/voice/narration.wav", "assets/voice/narration.wav"),
                target,
            )
            for label in (
                "project://assets/voice/other.wav",
                str(other),
                "project://assets/voice/../voice/other.wav",
            ):
                with self.assertRaisesRegex(ValueError, "CURRENT_PROJECT_AUDIO_PATH_REQUIRED"):
                    current_project_audio_path(project, tmp_path, label, "assets/voice/narration.wav")

    def test_support_audio_current_metadata_and_scope(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            project = tmp_path / "project"
            asset = project / "assets/fixture.wav"
            asset.parent.mkdir(parents=True)
            asset.write_bytes(b"NOT AUDIO - contract fixture")
            digest = hashlib.sha256(asset.read_bytes()).hexdigest()
            rights = {"license_id": "TEST_LICENSE", "attribution": "TEST_ONLY", "review_evidence_sha256": "a" * 64}
            receipt = {
                "schema": "contentops.media-import/v1",
                "project_relative_path": "assets/fixture.wav",
                "output_sha256": digest,
                "imported_kind": "sfx",
                "license": "TEST_LICENSE",
                "attribution": "TEST_ONLY",
                "bytes": asset.stat().st_size,
                "provider_call": False,
                "cross_project_reuse": False,
            }
            _write(asset.with_name("fixture.wav.receipt.json"), receipt)
            _write(project / "receipts/media-use/fixture.json", receipt)
            row = {
                "id": "x", "kind": "sfx", "state": "IMPORTED", "provider_call": False,
                "evidence_capable": False, "path": "project://assets/fixture.wav",
                "receipt_ref": "receipts/media-use/fixture.json", "license": "TEST_LICENSE",
                "attribution": "TEST_ONLY", "rights": rights, "sha256": digest,
                "volume": 0.5, "at": 2.0,
            }
            stage = {
                "schema": "contentops.m5-media-use/v1", "mode": "local-only", "network": False,
                "paid": False, "cross_project": False, "results": [row],
            }
            stage_path = project / "receipts/media-use-stage.json"
            _write(stage_path, stage)
            config = {"media_use": {"enabled": True, "requests": [{"id": "x", "kind": "sfx", "license": "TEST_LICENSE", "volume": 0.5, "at": 2.0}]}}
            board = {"sfx": [{"file": "project://assets/fixture.wav", "volume": 0.5, "at": 2.0}]}
            with patch("contentops.media.rights_gate.validate_request_rights", return_value=rights):
                self.assertEqual(current_support_audio(project, tmp_path, config, board)["tracks"][0]["sha256"], digest)
                for changed in (
                    {"sfx": []},
                    {"sfx": [{**board["sfx"][0], "at": 3.0}]},
                    {"sfx": [{**board["sfx"][0], "file": "project://assets/other.wav"}]},
                    {"sfx": [{**board["sfx"][0], "volume": 0.9}]},
                ):
                    with self.assertRaises(ValueError):
                        current_support_audio(project, tmp_path, config, changed)
                with self.assertRaises(ValueError):
                    current_support_audio(project, tmp_path, {}, board)
                _write(stage_path, {**stage, "network": True})
                with self.assertRaises(ValueError):
                    current_support_audio(project, tmp_path, config, board)
                _write(stage_path, stage)
                _write(asset.with_name("fixture.wav.receipt.json"), {**receipt, "license": "OTHER"})
                with self.assertRaises(ValueError):
                    current_support_audio(project, tmp_path, config, board)
                _write(asset.with_name("fixture.wav.receipt.json"), receipt)
                asset.write_bytes(b"CHANGED NON-AUDIO FIXTURE")
                with self.assertRaises(ValueError):
                    current_support_audio(project, tmp_path, config, board)


if __name__ == "__main__":
    unittest.main()
