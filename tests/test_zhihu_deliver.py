"""Tests for the unified 1024 Zhihu Column delivery pipeline."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.graphic.zhihu_theme import (  # noqa: E402
    lint_zhihu_article,
    normalize_zhihu_markdown,
    render_zhihu_cover_html,
    render_zhihu_preview_html,
)
import zhihu_deliver  # noqa: E402


def _make_png(path: Path, size: tuple[int, int] = (1600, 900)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (15, 17, 23)).save(path, format="PNG")


def _valid_brief() -> dict:
    return {
        "title": "本地跑通一个知乎专栏自动投递链路：我踩了哪些坑",
        "digest": "记录用 Playwright 与浏览器桥接打通知乎专栏草稿箱的全过程、门禁设计和实测边界。",
        "tags": ["AI工具", "工程实践", "自动化", "知乎专栏"],
        "account_slug": "x-superplay-1024",
        "ai_assistance": "yes",
        "pillar": "AI 工程实测 · 1024",
    }


def _valid_markdown() -> str:
    para = "我把整套脚本在本地跑了三遍，发现最容易卡住的不是写稿，而是图片路径和浏览器会话状态。" * 8
    return (
        "# 本地跑通一个知乎专栏自动投递链路：我踩了哪些坑\n\n"
        f"{para}\n\n"
        "## 一、为什么传统推送容易静默失败\n\n"
        f"{para}\n\n"
        "![架构图](assets/arch.png)\n\n"
        "## 二、实测边界与结论\n\n"
        f"{para}\n"
    )


def test_lint_blocks_short_or_ai_cliche_articles(tmp_path: Path) -> None:
    _make_png(tmp_path / "assets" / "arch.png")
    brief = _valid_brief()
    bad_md = "综上所述，值得注意的是，总而言之这是一篇很短的测试稿。\n![图](assets/arch.png)\n"
    res = lint_zhihu_article(brief, bad_md, project_dir=tmp_path)
    assert not res.ok
    assert any("600" in e for e in res.errors)
    assert any("AI 套话" in e for e in res.errors)


def test_lint_requires_ai_assistance_and_alt(tmp_path: Path) -> None:
    _make_png(tmp_path / "assets" / "arch.png")
    brief = _valid_brief()
    brief["ai_assistance"] = ""
    md = _valid_markdown().replace("![架构图]", "![]")
    res = lint_zhihu_article(brief, md, project_dir=tmp_path)
    assert not res.ok
    assert any("ai_assistance" in e for e in res.errors)
    assert any("ALT" in e for e in res.errors)


def test_normalize_strips_duplicate_h1_and_resolves_images(tmp_path: Path) -> None:
    img = tmp_path / "assets" / "arch.png"
    _make_png(img)
    out = normalize_zhihu_markdown(_valid_markdown(), title=_valid_brief()["title"], project_dir=tmp_path)
    assert not out.lstrip().startswith("# 本地跑通一个知乎专栏自动投递链路")
    assert img.resolve().as_posix() in out


def test_render_cover_and_preview_html(tmp_path: Path) -> None:
    cover_html = render_zhihu_cover_html(title="实测标题", subtitle="副标题")
    assert "safe-zone" in cover_html
    assert "实测标题" in cover_html
    preview = render_zhihu_preview_html(
        brief=_valid_brief(),
        md_text=_valid_markdown(),
        cover_uri="file:///tmp/cover.png",
        project_dir=tmp_path,
    )
    assert "690px" in preview
    assert "已声明 AI 辅助创作" in preview


def test_zhihu_deliver_dry_run_end_to_end(tmp_path: Path) -> None:
    _make_png(tmp_path / "assets" / "arch.png")
    _make_png(tmp_path / "assets" / "cover-169.png", (1600, 900))
    (tmp_path / "brief.json").write_text(json.dumps(_valid_brief(), ensure_ascii=False), encoding="utf-8")
    (tmp_path / "article.md").write_text(_valid_markdown(), encoding="utf-8")

    rc = zhihu_deliver.main(["--project", str(tmp_path)])
    assert rc == 0
    receipt = json.loads((tmp_path / "zhihu-delivery-receipt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "DRY_RUN_READY"
    assert (tmp_path / "article.zhihu.md").is_file()
    assert (tmp_path / "preview-zhihu.html").is_file()


def test_zhihu_execute_refuses_when_delivery_gate_denies(tmp_path: Path) -> None:
    from contentops.platforms.delivery_gate import Decision, REFUSED

    _make_png(tmp_path / "assets" / "cover-169.png")
    _make_png(tmp_path / "assets" / "arch.png")
    (tmp_path / "brief.json").write_text(json.dumps(_valid_brief(), ensure_ascii=False), encoding="utf-8")
    (tmp_path / "article.md").write_text(_valid_markdown(), encoding="utf-8")

    def _deny(*_args, **_kwargs):
        return Decision("zhihu", REFUSED, ("TEST_DENIED",))

    old = zhihu_deliver.delivery_gate.authorize_delivery
    zhihu_deliver.delivery_gate.authorize_delivery = _deny
    try:
        rc = zhihu_deliver.main(["--project", str(tmp_path), "--execute"])
    finally:
        zhihu_deliver.delivery_gate.authorize_delivery = old
    assert rc == 2
    receipt = json.loads((tmp_path / "zhihu-delivery-receipt.json").read_text(encoding="utf-8"))
    assert receipt["failed_stage"] == "delivery_gate"


if __name__ == "__main__":
    import tempfile

    for name, fn in [
        ("test_lint_blocks_short_or_ai_cliche_articles", test_lint_blocks_short_or_ai_cliche_articles),
        ("test_lint_requires_ai_assistance_and_alt", test_lint_requires_ai_assistance_and_alt),
        ("test_normalize_strips_duplicate_h1_and_resolves_images", test_normalize_strips_duplicate_h1_and_resolves_images),
        ("test_render_cover_and_preview_html", test_render_cover_and_preview_html),
        ("test_zhihu_deliver_dry_run_end_to_end", test_zhihu_deliver_dry_run_end_to_end),
        ("test_zhihu_execute_refuses_when_delivery_gate_denies", test_zhihu_execute_refuses_when_delivery_gate_denies),
    ]:
        with tempfile.TemporaryDirectory() as td:
            fn(Path(td))
        print(f"[ OK ] {name}")
    print("All 6 zhihu_deliver tests passed.")
