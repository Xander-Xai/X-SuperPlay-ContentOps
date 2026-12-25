"""Platform media selection does not treat technical code examples as publication assets."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from contentops.graphic import zhihu_theme
from contentops.platforms import csdn_delivery


class AdapterVisibleImageTests(unittest.TestCase):
    def test_csdn_and_zhihu_use_visible_markdown_but_keep_native_html_behavior(self):
        ticks = chr(96)
        source = (
            ticks * 3 + "markdown\n![demo](not-a-real-asset.png)\n" + ticks * 3 + "\n"
            + ticks + "![inline](missing-inline.png)" + ticks + "\n"
            + ticks * 2 + "![" + ticks + "markup" + ticks + "](missing-nested.png)" + ticks * 2 + "\n"
            + "![ 图 ](assets/%E5%9B%BE.png)\n![again](assets/%E5%9B%BE.png)\n"
            + "![remote](https://images.example.invalid/native.png)\n"
            + '<img src="html-only.png">'
        )
        self.assertEqual(csdn_delivery.extract_image_refs(source), [
            "assets/%E5%9B%BE.png", "https://images.example.invalid/native.png", "html-only.png",
        ])
        self.assertEqual(zhihu_theme.extract_markdown_images(source), [
            ("图", "assets/%E5%9B%BE.png"), ("again", "assets/%E5%9B%BE.png"),
            ("remote", "https://images.example.invalid/native.png"),
        ])


    def test_zhihu_sync_preserves_literal_text_but_still_resolves_real_inline_image(self):
        project = Path("/synthetic-fixture/creator-workspace").resolve()
        ticks = chr(96)
        lit = ticks + "![demo](example.png)" + ticks
        nested = ticks * 2 + "![" + ticks + "demo" + ticks + "](nested.png)" + ticks * 2
        fenced = ticks * 3 + "markdown\n![demo](fenced.png)\n" + ticks * 3
        remote = "![remote](https://images.example.invalid/a.png)"
        real = "![shown](assets/photo.png)"
        text = f"{lit} {real} {nested} {remote}\n\n{fenced}\n"
        normalized = zhihu_theme.normalize_zhihu_markdown(text, title="Fixture", project_dir=project)
        for original in (lit, nested, remote, fenced):
            self.assertIn(original, normalized)
        self.assertIn(f"![shown]({(project / 'assets/photo.png').as_posix()})", normalized)
        self.assertNotIn((project / "example.png").as_posix(), normalized)
