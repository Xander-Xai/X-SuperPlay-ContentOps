"""Unit tests for the deterministic Markdown-to-WeChat HTML renderer."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentops.graphic.wechat_theme import render_markdown_to_wechat_html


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


if __name__ == "__main__":
    test_external_links_become_numbered_footnotes()
    test_callout_and_table_header_have_valid_leaf_spans()
    print("All wechat_theme tests passed.")
