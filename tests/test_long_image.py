"""Offline tests for stacking normalized cards into one vertical long image.

CI runs this file directly: ``python tests/test_long_image.py``. Pillow is the
only dependency and it is already required by ``contentops.media``; no network,
no platform and no renderer is involved.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "src")]
from process_utils import hidden_run  # noqa: E402

from contentops.graphic import long_image as li  # noqa: E402


def _card(path: Path, size, color):
    from PIL import Image

    Image.new("RGB", size, color).save(path)
    return path


class GeometryTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_cli_flattens_rgba_and_palette_on_chosen_background(self):
        from PIL import Image

        project = self.tmp / "图文 审阅"
        project.mkdir()
        rgba = Image.new("RGBA", (3, 1))
        rgba.putdata([(255, 0, 0, 0), (200, 0, 0, 128), (3, 10, 90, 255)])
        rgba.save(project / "a.png")
        palette = Image.new("P", (3, 1))
        palette.putpalette([0, 255, 0, 0, 0, 200, 17, 23, 41] + [0] * 759)
        palette.putdata([0, 1, 2])
        palette.save(project / "b.png", transparency=bytes([0, 128, 255]))
        out = project / "long.png"
        for bg, expected in [
            ("255,255,255", [(255,255,255),(227,127,127),(3,10,90),(255,255,255),(127,127,227),(17,23,41)]),
            ("20,40,60", [(20,40,60),(110,20,30),(3,10,90),(20,40,60),(10,20,130),(17,23,41)]),
        ]:
            result = hidden_run(
                [sys.executable, str(ROOT / "scripts/graphic_long_image.py"), "--project", str(project),
                 "--cards-dir", str(project), "--out", str(out), "--background", bg,
                 "--pad", "0", "--gap", "0", "--json"], capture_output=True, text=False,
                env={**os.environ, "PYTHONIOENCODING": "cp1252"}, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            receipt = json.loads(result.stdout.decode("utf-8"))
            self.assertEqual(receipt["card_count"], 2)
            self.assertEqual(receipt["canvas"], {"width": 3, "height": 2})
            self.assertFalse(receipt["authoritative"])
            with Image.open(out) as flattened:
                self.assertEqual(flattened.mode, "RGB")
                pixels = [flattened.getpixel((x, y)) for y in range(2) for x in range(3)]
                self.assertEqual(pixels, expected)

    def test_height_formula(self):
        cards = [
            _card(self.tmp / "a.png", (1080, 1440), (200, 0, 0)),
            _card(self.tmp / "b.png", (1080, 1440), (0, 200, 0)),
            _card(self.tmp / "c.png", (1080, 1440), (0, 0, 200)),
        ]
        p = li.plan(cards, self.tmp / "out.png", gap=36, pad=60)

        self.assertEqual(p.canvas_width, 1080 + 60 * 2)
        self.assertEqual(p.canvas_height, 60 * 2 + 1440 * 3 + 36 * 2)
        self.assertEqual(p.offsets, (60, 60 + 1440 + 36, 60 + 2 * (1440 + 36)))

    def test_single_card_still_gets_the_padding(self):
        card = _card(self.tmp / "a.png", (1080, 1440), (10, 20, 30))
        p = li.plan([card], self.tmp / "out.png", gap=36, pad=60)

        self.assertEqual(p.canvas_height, 1440 + 120)
        self.assertEqual(p.offsets, (60,))

    def test_zero_gap_and_pad_are_allowed(self):
        cards = [
            _card(self.tmp / "a.png", (100, 50), (1, 1, 1)),
            _card(self.tmp / "b.png", (100, 50), (2, 2, 2)),
        ]
        p = li.plan(cards, self.tmp / "out.png", gap=0, pad=0)

        self.assertEqual((p.canvas_width, p.canvas_height), (100, 100))

    def test_variable_heights_are_kept(self):
        cards = [
            _card(self.tmp / "a.png", (100, 400), (5, 5, 5)),
            _card(self.tmp / "b.png", (100, 100), (6, 6, 6)),
        ]
        p = li.plan(cards, self.tmp / "out.png", gap=10, pad=0)

        self.assertEqual(p.canvas_height, 400 + 10 + 100)
        self.assertEqual(p.offsets, (0, 410))


class RefusalTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def _code(self, callable_):
        with self.assertRaises(li.LongImageError) as ctx:
            callable_()
        return ctx.exception.code

    def test_empty_input_is_refused(self):
        self.assertEqual(
            self._code(lambda: li.plan([], self.tmp / "out.png")), "EMPTY_INPUT")

    def test_missing_card_is_named(self):
        with self.assertRaises(li.LongImageError) as ctx:
            li.plan([self.tmp / "nope.png"], self.tmp / "out.png")
        self.assertEqual(ctx.exception.code, "CARD_MISSING")
        self.assertIn("nope.png", ctx.exception.detail)

    def test_mixed_widths_are_refused_not_padded(self):
        cards = [
            _card(self.tmp / "a.png", (1080, 1440), (9, 9, 9)),
            _card(self.tmp / "b.png", (1200, 1440), (9, 9, 9)),
        ]
        self.assertEqual(
            self._code(lambda: li.plan(cards, self.tmp / "out.png")), "MIXED_WIDTH")

    def test_undecodable_card_is_refused(self):
        broken = self.tmp / "broken.png"
        broken.write_bytes(b"not a png at all")
        self.assertEqual(
            self._code(lambda: li.plan([broken], self.tmp / "out.png")), "CARD_UNDECODABLE")

    def test_negative_geometry_is_refused(self):
        card = _card(self.tmp / "a.png", (100, 100), (0, 0, 0))
        self.assertEqual(
            self._code(lambda: li.plan([card], self.tmp / "out.png", gap=-1)),
            "GEOMETRY_INVALID")

    def test_bad_background_is_refused(self):
        card = _card(self.tmp / "a.png", (100, 100), (0, 0, 0))
        self.assertEqual(
            self._code(lambda: li.plan([card], self.tmp / "out.png", background=(0, 0))),
            "BACKGROUND_INVALID")
        self.assertEqual(
            self._code(lambda: li.plan([card], self.tmp / "out.png", background=(0, 0, 300))),
            "BACKGROUND_INVALID")

    def test_canvas_over_the_limit_is_refused(self):
        card = _card(self.tmp / "a.png", (100, 100), (0, 0, 0))
        self.assertEqual(
            self._code(lambda: li.plan([card], self.tmp / "out.png", max_pixels=10_000)),
            "CANVAS_TOO_LARGE")

    def test_missing_out_dir_is_refused(self):
        card = _card(self.tmp / "a.png", (100, 100), (0, 0, 0))
        self.assertEqual(
            self._code(lambda: li.plan([card], self.tmp / "nope" / "out.png")),
            "OUT_DIR_MISSING")

    def test_unsupported_suffix_is_refused(self):
        card = _card(self.tmp / "a.png", (100, 100), (0, 0, 0))
        self.assertEqual(
            self._code(lambda: li.plan([card], self.tmp / "out.gif")), "OUT_INVALID")


class StitchTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_pixels_land_where_the_plan_says(self):
        from PIL import Image

        cards = [
            _card(self.tmp / "a.png", (100, 100), (200, 0, 0)),
            _card(self.tmp / "b.png", (100, 100), (0, 200, 0)),
        ]
        out = self.tmp / "out.png"
        li.stitch(cards, out, gap=20, pad=10)

        with Image.open(out) as image:
            self.assertEqual(image.size, (120, 10 * 2 + 100 * 2 + 20))
            self.assertEqual(image.getpixel((10, 10)), (200, 0, 0))
            self.assertEqual(image.getpixel((10, 10 + 100 + 20)), (0, 200, 0))
            self.assertEqual(image.getpixel((0, 0)), li.DEFAULT_BACKGROUND)

            canvas = Image.open(out).convert("RGB")
            # the gap row between the two cards is background, not a card
            self.assertEqual(canvas.getpixel((10, 10 + 100 + 10)), li.DEFAULT_BACKGROUND)

    def test_alpha_composites_against_configured_background(self):
        from PIL import Image

        card = self.tmp / "alpha.png"
        with Image.new("RGBA", (3, 1)) as image:
            image.putdata([(10, 20, 30, 0), (100, 200, 0, 128), (10, 20, 30, 255)])
            image.save(card)
        out = self.tmp / "out.png"
        li.stitch([card], out, gap=0, pad=0, background=(200, 100, 100))
        with Image.open(out) as image:
            self.assertEqual(image.mode, "RGB")
            self.assertEqual([image.getpixel((x, 0)) for x in range(3)],
                             [(200, 100, 100), (150, 150, 50), (10, 20, 30)])

    def test_paletted_png_transparency_is_respected(self):
        from PIL import Image

        card = self.tmp / "palette.png"
        with Image.new("P", (2, 1)) as image:
            image.putpalette([244, 0, 5, 1, 222, 3] + [0] * (256 * 3 - 6))
            image.putdata([0, 1])
            image.save(card, transparency=0)
        out = self.tmp / "out.png"
        li.stitch([card], out, gap=0, pad=0, background=(255, 255, 255))
        with Image.open(out) as image:
            self.assertEqual([image.getpixel((x, 0)) for x in range(2)], [(255, 255, 255), (1, 222, 3)])

    def test_receipt_binds_inputs_and_output_by_digest(self):
        cards = [
            _card(self.tmp / "a.png", (1080, 1440), (200, 0, 0)),
            _card(self.tmp / "b.png", (1080, 1440), (0, 200, 0)),
        ]
        out = self.tmp / "out.png"
        receipt = li.stitch(cards, out)

        self.assertEqual(receipt["schema"], li.SCHEMA)
        self.assertEqual(receipt["card_count"], 2)
        self.assertEqual(receipt["canvas"], {"width": 1200, "height": 120 + 1440 * 2 + 36})
        self.assertFalse(receipt["authoritative"])

        self.assertEqual(
            [row["path"] for row in receipt["inputs"]],
            [card.resolve().as_posix() for card in cards],
        )
        self.assertEqual(
            [row["offset_y"] for row in receipt["inputs"]], [60, 60 + 1440 + 36])

        for row, card in zip(receipt["inputs"], cards):
            self.assertEqual(row["sha256"], li._sha256(card))
        self.assertEqual(receipt["output"]["sha256"], li._sha256(out))
        self.assertEqual(receipt["output"]["bytes"], out.stat().st_size)

    def test_no_partial_file_survives_a_finished_run(self):
        cards = [_card(self.tmp / "a.png", (100, 100), (1, 1, 1))]
        out = self.tmp / "out.png"
        li.stitch(cards, out)

        self.assertEqual(list(self.tmp.glob("*.partial*")), [])

    def test_cli_does_not_consume_its_own_output_or_own_partial(self):
        cards = self.tmp / "cards"
        cards.mkdir()
        _card(cards / "a.png", (4, 4), (40, 0, 0))
        _card(cards / "b.png", (4, 4), (0, 40, 0))
        out = cards / "joined.png"

        def run(*args):
            return hidden_run(
                [sys.executable, str(ROOT / "scripts" / "graphic_long_image.py"),
                 "--project", str(self.tmp), "--gap", "0", "--pad", "0", "--json", *args],
                capture_output=True, text=True, check=False)

        args = ["--cards-dir", str(cards), "--out", str(out)]
        first = run(*args)
        self.assertEqual(first.returncode, 0, first.stdout)
        before = json.loads(first.stdout)
        bits = out.read_bytes()
        for interrupted in (False, True):
            if interrupted:
                (cards / "joined.partial.png").write_bytes(b"incomplete previous write")
            again = run(*args)
            self.assertEqual(again.returncode, 0, again.stdout)
            after = json.loads(again.stdout)
            self.assertEqual(after["card_count"], 2)
            self.assertEqual(after["inputs"], before["inputs"])
            self.assertEqual(after["canvas"], {"width": 4, "height": 8})
            self.assertEqual(out.read_bytes(), bits)
        mistaken = run("--cards", str(out), "--out", str(out))
        self.assertNotEqual(mistaken.returncode, 0)
        self.assertEqual(json.loads(mistaken.stdout)["error"], "INPUT_OUTPUT_OVERLAP")
        self.assertEqual(out.read_bytes(), bits)
        separate = self.tmp / "outside.png"
        separate_run = run("--cards", str(cards / "a.png"), str(cards / "b.png"),
                           "--out", str(separate))
        self.assertEqual(separate_run.returncode, 0, separate_run.stdout)
        self.assertEqual(separate.read_bytes(), bits)

    def test_jpeg_output_is_supported(self):
        cards = [_card(self.tmp / "a.png", (100, 100), (1, 1, 1))]
        out = self.tmp / "out.jpg"
        receipt = li.stitch(cards, out)

        self.assertTrue(out.is_file())
        self.assertEqual(receipt["output"]["width"], 220)

    def test_write_receipt_puts_the_file_under_receipts(self):
        project = self.tmp / "project"
        project.mkdir()
        cards = [_card(self.tmp / "a.png", (100, 100), (1, 1, 1))]
        receipt = li.stitch(cards, self.tmp / "out.png")
        target = li.write_receipt(project, receipt)

        self.assertEqual(target, (project / "receipts" / "long-image.json").resolve())
        self.assertEqual(json.loads(target.read_text(encoding="utf-8")), receipt)


if __name__ == "__main__":
    unittest.main(verbosity=2)
