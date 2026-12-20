"""Unit tests for the deterministic Markdown-to-WeChat HTML renderer."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentops.graphic.wechat_theme import render_markdown_to_wechat_html, render_wechat_cover_html


def test_external_links_become_numbered_footnotes() -> None:
    md = "可以参考 [doocs/md](https://github.com/doocs/md) 和 [wenyan](https://github.com/caoliao/wenyan)。"
    out = render_markdown_to_wechat_html(md)
    assert "doocs/md[1]" in out
    assert "wenyan[2]" in out
    assert "参考资料" in out
    assert "https://github.com/doocs/md" in out
    assert "<a " not in out


def test_callout_and_table_header_have_valid_leaf_spans() -> None:
    md = (
        "> [!WARNING] 切勿跳过回读校验。\n\n"
        "| 层级 | 作用 |\n|---|---|\n| L1 | 选题 |\n"
    )
    out = render_markdown_to_wechat_html(md)
    assert "避坑提醒" in out
    assert '<span leaf="">层级</span>' in out
    assert '\\"\\"' not in out
    assert "<div" not in out


def test_editorial_cover_has_1x1_safe_zone_and_multiply_art() -> None:
    html = render_wechat_cover_html(
        title="别把 Prompt\n当流水线",
        kicker="AI 工程拆解 · NO.01",
        subtitle="Muse 多平台自媒体 4 层门禁实录",
        art_uri="data:image/png;base64,AAA",
    )
    assert "width:1800px;height:766px" in html
    assert "width:766px;height:766px" in html
    assert "#F5F4F0" in html
    assert "mix-blend-mode:multiply" in html
    assert "data:image/png;base64,AAA" in html


if __name__ == "__main__":
    test_external_links_become_numbered_footnotes()
    test_callout_and_table_header_have_valid_leaf_spans()
    test_editorial_cover_has_1x1_safe_zone_and_multiply_art()
    print("All wechat_theme tests passed.")
