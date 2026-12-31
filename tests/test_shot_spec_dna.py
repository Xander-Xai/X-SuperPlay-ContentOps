#!/usr/bin/env python3
"""Offline tests for account-DNA -> shot-spec style export and verification (#550).

Run standalone: ``python tests/test_shot_spec_dna.py``.
"""

from __future__ import annotations

import copy
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _candidate in (ROOT / "src", ROOT / "scripts"):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from contentops import accounts  # noqa: E402
from contentops.media import shot_engine as se  # noqa: E402
from contentops.media.engine_registry import EngineError  # noqa: E402

VIDEO_SLUGS = ("x-superplay-1024", "x-superplay-future-intelligence")


def _load_cli():
    spec = importlib.util.spec_from_file_location("shot_spec_dna_cli",
                                                  ROOT / "scripts" / "shot_spec_dna.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _dna(slug: str) -> dict:
    return accounts.load_account(accounts.accounts_dir(ROOT) / f"{slug}.json")


def _raw_spec() -> dict:
    """A minimal raw spec with no DNA-owned numbers written in."""
    return {
        "schema": se.SHOT_SPEC_SCHEMA,
        "shot_id": "dna-style-unit",
        "duration_ms": 3000,
        "width": 1080,
        "height": 1920,
        "fps": 30,
        "text": {"kicker": "X超玩", "headline": "样式导出", "subtext": "测试"},
        "data": {"rows": [["r1", "v1"]]},
        "typography": {"headline_px": 72},
        "layout": {"header_pct": [7, 4, 86], "caption_top_pct": 81},
        "caption_events": [{"start_ms": 0, "end_ms": 1200, "text": "第一句"}],
        "safe_area": {"top_pct": 5},
        "visual_goal": "unit",
        "evidence_refs": [],
    }


class DnaStyleExportTests(unittest.TestCase):
    def test_video_dnas_export_their_caption_palette_and_safe_zone(self):
        for slug in VIDEO_SLUGS:
            dna = _dna(slug)
            visual = dna["visual"]
            palette = visual["motion"]["motion_profile"]["palette"]
            style = se.style_from_account_dna(dna)
            self.assertEqual(style["palette"]["bg"], palette["bg"].upper())
            self.assertEqual(style["palette"]["surface"], palette["surface"].upper())
            self.assertEqual(style["palette"]["ink"], palette["ink"].upper())
            self.assertEqual(style["palette"]["sub"], palette["sub"].upper())
            self.assertEqual(style["palette"]["accent"], palette["accent"].upper())
            # accent2 is the DNA ink token, never the DNA background tint.
            self.assertEqual(style["palette"]["accent2"], palette["ink"].upper())
            caption = visual["caption_style"]
            self.assertEqual(style["typography"]["caption_px"], caption["size_px"])
            self.assertEqual(style["typography"]["caption_px"], 47)
            zone = caption["safe_zone"]
            self.assertAlmostEqual(style["safe_area"]["bottom_pct"],
                                   zone["margin_v_px"] / 1920 * 100, places=3)
            self.assertAlmostEqual(style["safe_area"]["bottom_pct"], 25.0, places=3)
            self.assertAlmostEqual(style["safe_area"]["top_pct"], 240 / 1920 * 100, places=3)
            self.assertAlmostEqual(style["safe_area"]["left_pct"],
                                   zone["side_margin_ratio"] * 100, places=3)
            self.assertAlmostEqual(style["safe_area"]["right_pct"], 16.67, places=3)
            self.assertEqual(caption["primary"].upper(), style["palette"]["ink"])
            self.assertEqual(caption["highlight"].upper(), style["palette"]["accent"])
            self.assertIn("typography.caption_px", style["provenance"])
            self.assertNotIn("caption_style.primary", style["consistency"])

    def test_canvas_height_scales_the_pixel_margin(self):
        dna = _dna("x-superplay-1024")
        style = se.style_from_account_dna(dna, height=1080)
        self.assertAlmostEqual(style["safe_area"]["bottom_pct"], 480 / 1080 * 100, places=3)

    def test_apply_writes_only_dna_owned_fields(self):
        dna = _dna("x-superplay-1024")
        raw = _raw_spec()
        before = copy.deepcopy(raw)
        styled = se.apply_account_dna(raw, dna, account="x-superplay-1024")
        self.assertEqual(raw, before, "apply must not mutate the input spec")
        normalized = se.validate_shot_spec(styled)
        self.assertEqual(normalized["palette"], se.style_from_account_dna(dna)["palette"])
        self.assertEqual(normalized["safe_area"]["bottom_pct"], 25.0)
        self.assertEqual(normalized["safe_area"]["left_pct"], 16.67)
        self.assertEqual(normalized["safe_area"]["right_pct"], 16.67)
        self.assertEqual(normalized["safe_area"]["top_pct"], round(240 / 1920 * 100, 4),
                         "top_margin_px is DNA-owned (T8)")
        self.assertEqual(normalized["typography"]["caption_px"], 47)
        self.assertEqual(normalized["typography"]["headline_px"], 72,
                         "other type sizes are layout choices")
        self.assertEqual(normalized["layout"]["caption_top_pct"], 81.0)
        self.assertEqual(styled["dna"]["schema"], se.DNA_STYLE_SCHEMA)
        self.assertEqual(styled["dna"]["account"], "x-superplay-1024")
        self.assertEqual(styled["dna"]["provenance"]["safe_area.bottom_pct"],
                         "visual.caption_style.safe_zone.margin_v_px / height")

    def test_check_is_clean_after_apply_and_names_each_tampered_field(self):
        for slug in VIDEO_SLUGS:
            dna = _dna(slug)
            styled = se.apply_account_dna(_raw_spec(), dna, account=slug)
            clean = se.check_account_dna_style(styled, dna)
            self.assertTrue(clean["ok"], clean["mismatches"])
            self.assertEqual(clean["mismatches"], [])

            for field, mutate in (
                ("typography.caption_px", lambda s: s["typography"].__setitem__("caption_px", 52)),
                ("safe_area.bottom_pct", lambda s: s["safe_area"].__setitem__("bottom_pct", 26.0)),
                ("safe_area.left_pct", lambda s: s["safe_area"].__setitem__("left_pct", 4.0)),
                ("safe_area.right_pct", lambda s: s["safe_area"].__setitem__("right_pct", 4.0)),
                ("palette.accent", lambda s: s["palette"].__setitem__("accent", "#FF0000")),
                ("palette.accent2", lambda s: s["palette"].__setitem__("accent2", "#1E293B")),
                ("palette.bg", lambda s: s["palette"].__setitem__("bg", "#FFFFFF")),
            ):
                tampered = copy.deepcopy(styled)
                mutate(tampered)
                report = se.check_account_dna_style(tampered, dna)
                self.assertFalse(report["ok"], field)
                self.assertIn(field, [row["field"] for row in report["mismatches"]])

    def test_spec_without_dna_fields_reports_defaults_as_mismatch(self):
        dna = _dna("x-superplay-1024")
        report = se.check_account_dna_style(_raw_spec(), dna)
        fields = {row["field"] for row in report["mismatches"]}
        self.assertFalse(report["ok"])
        # The validator's defaults already equal the DNA background and ink
        # tokens; the defaults that differ are reported by name.
        self.assertTrue({"palette.accent2", "safe_area.bottom_pct", "safe_area.left_pct",
                         "safe_area.right_pct", "typography.caption_px"}.issubset(fields))

    def test_invalid_or_incomplete_dna_is_refused(self):
        dna = _dna("x-superplay-1024")
        x_account = accounts.load_account(accounts.accounts_dir(ROOT) / "x-superplay-english.json")
        with self.assertRaises(EngineError) as ctx:
            se.style_from_account_dna(x_account)
        self.assertEqual(ctx.exception.code, "ACCOUNT_DNA_INVALID")
        no_palette = copy.deepcopy(dna)
        del no_palette["visual"]["motion"]["motion_profile"]["palette"]
        with self.assertRaises(EngineError):
            se.style_from_account_dna(no_palette)
        no_caption = copy.deepcopy(dna)
        del no_caption["visual"]["caption_style"]
        with self.assertRaises(EngineError):
            se.style_from_account_dna(no_caption)
        bad_size = copy.deepcopy(dna)
        bad_size["visual"]["caption_style"]["size_px"] = 0
        with self.assertRaises(EngineError):
            se.style_from_account_dna(bad_size)


class DnaStyleCliTests(unittest.TestCase):
    def setUp(self):
        self.cli = _load_cli()

    def _run(self, argv: list[str]) -> tuple[int, str]:
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = self.cli.main(argv)
        return code, buffer.getvalue()

    def test_export_then_check_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw.json"
            out = Path(tmp) / "styled.json"
            raw.write_text(json.dumps(_raw_spec(), ensure_ascii=False), encoding="utf-8")
            code, _ = self._run(["export", "--account", "x-superplay-1024",
                                 "--spec", str(raw), "--out", str(out), "--json"])
            self.assertEqual(code, 0)
            styled = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(styled["typography"]["caption_px"], 47)
            self.assertEqual(styled["palette"]["accent2"], "#F1F5F9")
            self.assertEqual(styled["dna"]["account"], "x-superplay-1024")

            code, text = self._run(["check", "--account", "x-superplay-1024",
                                    "--spec", str(out), "--json"])
            self.assertEqual(code, 0, text)
            self.assertEqual(json.loads(text)["state"], "OK")

            styled["safe_area"]["bottom_pct"] = 12.0
            out.write_text(json.dumps(styled, ensure_ascii=False), encoding="utf-8")
            code, text = self._run(["check", "--account", "x-superplay-1024",
                                    "--spec", str(out), "--json"])
            self.assertEqual(code, 1)
            payload = json.loads(text)
            self.assertEqual(payload["state"], "DNA_STYLE_MISMATCH")
            self.assertIn("safe_area.bottom_pct",
                          [row["field"] for row in payload["mismatches"]])

    def test_unknown_or_non_video_account_exits_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw.json"
            raw.write_text(json.dumps(_raw_spec(), ensure_ascii=False), encoding="utf-8")
            code, text = self._run(["check", "--account", "x-superplay-english",
                                    "--spec", str(raw), "--json"])
            self.assertEqual(code, 1)
            self.assertIn("ACCOUNT_DNA_INVALID", json.loads(text)["error"])
            code, text = self._run(["check", "--account", "no-such-account",
                                    "--spec", str(raw), "--json"])
            self.assertEqual(code, 1)
            self.assertIn("ACCOUNT_DNA_MISSING", json.loads(text)["error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
