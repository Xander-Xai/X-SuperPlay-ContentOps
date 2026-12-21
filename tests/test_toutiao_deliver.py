"""Unit tests for the unified Toutiao (1024) delivery pipeline."""

from __future__ import annotations

import json
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT, ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import pytest

from contentops.graphic.toutiao_theme import (
    audit_toutiao_article,
    render_markdown_to_toutiao_html,
)
import scripts.toutiao_deliver as toutiao_deliver


def _make_png(path: Path, width: int, height: int) -> None:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\xff\xff\xff" * width for _ in range(height))
    idat = zlib.compress(raw)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def _sample_md() -> str:
    p1 = "我今天在本地仓库实际跑通了整套命令行脚本，耗时 12 秒，生成了 3 张配图并核验了回执。把规则写成脚本门禁，比口头提示词稳定得多。" * 3
    p2 = "AI编程最怕每次都靠临时Prompt兜底，一旦换行或换人就翻车。把字数、配图尺寸和外链检查全部写进确定性门禁，才能交接给自动化。" * 3
    return (
        "# 忽略的H1标题\n\n"
        f"## 第一部分：真实问题\n\n{p1}\n\n"
        "![图1：真实架构](assets/fig1.png)\n\n"
        "> [!TIP] 先跑通单条链路，再做多平台扩展。\n\n"
        f"## 第二部分：实测结果\n\n{p2}\n\n"
        f"## 第三部分：落地结论\n\n{p1}\n\n"
        "参考项目文档 [Wechatsync](https://github.com/wechatsync/Wechatsync) 的桥接设计。\n"
    )


def test_render_toutiao_html_converts_links_and_callouts() -> None:
    html_out = render_markdown_to_toutiao_html(_sample_md())
    assert "<h1>" not in html_out
    assert "<h2>第一部分：真实问题</h2>" in html_out
    assert "<strong>【实践建议】</strong>" in html_out
    assert "<a " not in html_out
    assert "Wechatsync[1]" in html_out
    assert "<h3>参考资料</h3>" in html_out


def test_audit_blocks_clickbait_and_ai_slop(tmp_path: Path) -> None:
    cover = tmp_path / "assets" / "cover-16x9.png"
    fig1 = tmp_path / "assets" / "fig1.png"
    _make_png(cover, 1600, 900)
    _make_png(fig1, 1600, 900)

    bad_md = "## 小结\n\n值得注意的是，综上所述，不可否认，赋能抓手闭环。" + ("测试正文内容。" * 60)
    html_out = render_markdown_to_toutiao_html(bad_md)
    res = audit_toutiao_article(
        title="震惊！99%的人不知道的秘密",
        md_text=bad_md,
        html_text=html_out,
        project_dir=tmp_path,
        cover_path=cover,
    )
    assert not res["ok"]
    assert any(b.startswith("TITLE_CLICKBAIT") for b in res["blockers"])
    assert any(b.startswith("AI_CLICHE_EXCESS") for b in res["blockers"])
    assert "INLINE_IMAGES_ABSENT" in res["blockers"]


def test_toutiao_deliver_dry_run_passes(tmp_path: Path) -> None:
    cover = tmp_path / "assets" / "cover-16x9.png"
    fig1 = tmp_path / "assets" / "fig1.png"
    _make_png(cover, 1600, 900)
    _make_png(fig1, 1600, 900)

    (tmp_path / "brief.json").write_text(
        json.dumps(
            {
                "account_slug": "x-superplay-1024",
                "account_name": "X超玩·1024",
                "title": "AI编程别再堆Prompt：把规则写成脚本门禁",
                "tags": ["AI编程", "自动化", "工程实践"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (tmp_path / "article.md").write_text(_sample_md(), encoding="utf-8")

    rc = toutiao_deliver.main(["--project", str(tmp_path), "--skip-preview-png"])
    assert rc == 0
    receipt = json.loads((tmp_path / "toutiao-delivery-receipt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "DRY_RUN_READY"
    assert receipt["published"] is False
    assert (tmp_path / "article.html").is_file()
    assert (tmp_path / "preview.html").is_file()


if __name__ == "__main__":
    import tempfile

    for name, fn, needs_tmp in [
        ("test_render_toutiao_html_converts_links_and_callouts", test_render_toutiao_html_converts_links_and_callouts, False),
        ("test_audit_blocks_clickbait_and_ai_slop", test_audit_blocks_clickbait_and_ai_slop, True),
        ("test_toutiao_deliver_dry_run_passes", test_toutiao_deliver_dry_run_passes, True),
    ]:
        if needs_tmp:
            with tempfile.TemporaryDirectory() as td:
                fn(Path(td))
        else:
            fn()
        print(f"[ OK ] {name}")
    print("All 3 toutiao_deliver tests passed.")
