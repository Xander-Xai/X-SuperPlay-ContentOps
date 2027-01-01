"""Pure metadata/policy tests for the retained dub-audio strategy contract.

The legacy M5 media-use stage helpers (current audio path/rights recheck) were
deleted with the residual M5 cluster (ADR-031 final review); the retained
storyboard adapter still refuses native A-roll audio and is pinned here.
No generated, downloaded or heard audio is used. Runs via unittest.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for item in (ROOT / "src", ROOT / "scripts"):
    if str(item) not in sys.path:
        sys.path.insert(0, str(item))

from contentops.media.storyboard_adapter import StoryboardContractError, validate_dub_audio_strategy  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
