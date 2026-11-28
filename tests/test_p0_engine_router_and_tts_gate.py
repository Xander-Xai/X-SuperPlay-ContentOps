#!/usr/bin/env python3
"""P0 regression tests: EngineRouter SSOT, DNA/Prompt sync, and TTS Fail-Fast.

Run: python tests/test_p0_engine_router_and_tts_gate.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import check_account_dna  # noqa: E402
import doctor  # noqa: E402
import m5_production  # noqa: E402
import produce_video  # noqa: E402
import production_gates as gates  # noqa: E402
import run_v1  # noqa: E402
import synthesize_narration as sn  # noqa: E402
from contentops.media.engine_router import EngineRouteError, EngineRouter  # noqa: E402


class EngineRouterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.router = EngineRouter(root=ROOT)

    def test_1024_routes_practical_beats_to_hyperframes_and_math_to_manim(self) -> None:
        comp = self.router.resolve_compositor("x-superplay-1024")
        self.assertEqual(comp["engine_id"], "hyperframes")
        self.assertEqual(
            self.router.resolve_engine("x-superplay-1024", beat_type="tech_demo_pip")["engine_id"],
            "hyperframes",
        )
        self.assertEqual(
            self.router.resolve_engine("x-superplay-1024", beat_type="formula_derivation")["engine_id"],
            "manim",
        )

    def test_future_intelligence_mixes_manim_primary_and_hyperframes_cards(self) -> None:
        self.assertEqual(
            self.router.resolve_engine("x-superplay-future-intelligence")["engine_id"],
            "manim",
        )
        self.assertEqual(
            self.router.resolve_engine("x-superplay-future-intelligence", beat_type="algorithm_diagram")["engine_id"],
            "manim",
        )
        self.assertEqual(
            self.router.resolve_engine("x-superplay-future-intelligence", beat_type="insight_cards")["engine_id"],
            "hyperframes",
        )

    def test_deprecated_engine_and_adhoc_override_fail_closed(self) -> None:
        with self.assertRaises(EngineRouteError) as ctx_dep:
            self.router.resolve_engine(
                "x-superplay-1024", beat_type="tech_demo_pip", explicit_engine="remotion"
            )
        self.assertEqual(ctx_dep.exception.code, "ENGINE_DEPRECATED")

        with self.assertRaises(EngineRouteError) as ctx_conflict:
            self.router.resolve_engine(
                "x-superplay-1024", beat_type="formula_derivation", explicit_engine="hyperframes"
            )
        self.assertIn(ctx_conflict.exception.code, ("CAPABILITY_MISMATCH", "ENGINE_POLICY_CONFLICT"))

    def test_check_account_dna_passes_on_all_repo_accounts(self) -> None:
        warnings: list[str] = []
        with mock.patch.object(check_account_dna, "SHARED_SKILL_ROOT", ROOT / "no-such-store"):
            for slug in ("x-superplay-1024", "x-superplay-future-intelligence"):
                dna = self.router.load_account_dna(slug)
                failures = check_account_dna.check_account(dna, ROOT, warnings)
                self.assertEqual(failures, [], f"{slug}: {failures}")


class TtsFailFastAndMockTests(unittest.TestCase):
    def test_run_v1_synth_voice_wav_never_falls_back_to_sapi_or_silence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_wav = Path(td) / "out.wav"
            with self.assertRaises(RuntimeError) as ctx:
                run_v1.synth_voice_wav("你好", out_wav)
            self.assertIn("SAPI", str(ctx.exception))
            self.assertFalse(out_wav.exists())

    def test_m5_stage_narration_mock_tts_writes_is_mock_true(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = Path(td)
            res = m5_production.stage_narration(
                project,
                {"lines": [{"id": "L1", "narration": "实测第一句。"}]},
                mock_tts=True,
            )
            self.assertTrue(res["is_mock"])
            self.assertFalse(res["production_ready"])
            receipt = json.loads((project / "receipts" / "narration.json").read_text(encoding="utf-8"))
            self.assertEqual(receipt["engine"], "mock_tts")
            self.assertTrue(receipt["is_mock"])
            self.assertFalse(receipt["production_ready"])

    def test_m5_stage_narration_refuses_edge_and_sapi_without_mock(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            project = Path(td)
            for bad in ("sapi", "edge", "edge-tts"):
                with self.assertRaises(m5_production.M5Blocked):
                    m5_production.stage_narration(
                        project,
                        {"lines": [{"id": "L1", "narration": "测试"}]},
                        provider=bad,
                    )

    def test_doctor_minimax_fails_fast_on_bad_api_key_without_sapi_fallback(self) -> None:
        def _fail_list():
            raise RuntimeError("HTTP 401 unauthorized (invalid API key)")

        with mock.patch.dict(os.environ, {"MINIMAX_API_KEY": "sk-invalid-test-key-0000"}, clear=False), \
                mock.patch("contentops.media.minimax_voice_clone.MiniMaxVoiceCloneProvider.list_cloned_voices",
                           side_effect=_fail_list):
            res = doctor._check_minimax()
        self.assertFalse(res["ok"])
        self.assertFalse(res["sapi_fallback"])
        self.assertIn("invalid API key", res["reason"])

    def test_produce_video_parser_forbids_sapi_and_supports_mock_tts(self) -> None:
        self.assertEqual(gates.NARRATION_CHOICES, ("minimax_native",))
        with self.assertRaises(SystemExit):
            with mock.patch("sys.stderr"):
                produce_video.main(["--project", "projects/x-superplay-1024", "--narration-provider", "sapi"])


if __name__ == "__main__":
    unittest.main()
