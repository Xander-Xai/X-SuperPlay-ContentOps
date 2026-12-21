"""Unit tests for the unified CSDN (x-superplay-1024) delivery gates and theme."""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentops.graphic.csdn_theme import render_csdn_cover_html, render_csdn_preview_html  # noqa: E402
from contentops.platforms.csdn_delivery import (  # noqa: E402
    prepare_csdn_sync_markdown,
    validate_csdn_package,
)


def _make_png(path: Path, size: tuple[int, int] = (1600, 900)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (15, 17, 23)).save(path, format="PNG")
    return path


def _valid_brief() -> dict:
    return {
        "account_slug": "x-superplay-1024",
        "title": "Playwright + Wechatsync 打通 CSDN 草稿箱的工程坑与根治方案",
        "digest": "实测记录 Windows 下 Playwright 浏览器路径漂移、本地图片相对路径丢失与 CSDN 会话传播延迟的根治方法。",
        "category": "工程实践",
        "tags": ["Python", "Playwright", "CSDN", "自动化"],
        "evidence": ["scripts/csdn_deliver.py", "src/contentops/platforms/wcs_bridge.py"],
    }


def _valid_body() -> str:
    para = (
        "在 Windows 环境下用 Playwright 驱动本地扩展桥接时，环境变量 PLAYWRIGHT_BROWSERS_PATH "
        "与系统 Python 安装的 Chromium 版本号经常不一致，导致 launch_persistent_context 直接报错。"
    )
    return "\n\n".join(
        [
            "# Playwright + Wechatsync 打通 CSDN 草稿箱的工程坑与根治方案",
            "## 问题现象与定位",
            para * 4,
            "![架构示意图](assets/fig1.png)",
            "## 根治方案与代码实现",
            para * 4,
            "```python\ndef check_bridge() -> bool:\n    return True\n```",
            "## 实测验收清单",
            "- 确认 `csdnimg.cn` 图床链接已替换\n- 确认封面图 16:9 比例正常",
        ]
    )


def test_valid_csdn_package_passes(tmp_path: Path) -> None:
    cover = _make_png(tmp_path / "assets" / "cover-16x9.png", (1600, 900))
    _make_png(tmp_path / "assets" / "fig1.png", (1600, 900))
    res = validate_csdn_package(
        project_dir=tmp_path,
        brief=_valid_brief(),
        md_text=_valid_body(),
        cover_path=cover,
    )
    assert res.ok, f"expected ok, got blockers={res.blockers}"
    assert res.cover_size == (1600, 900)
    assert res.images == ["assets/fig1.png"]


def test_unlabelled_fence_and_slop_and_missing_img_are_blocked(tmp_path: Path) -> None:
    cover = _make_png(tmp_path / "assets" / "cover-16x9.png", (800, 800))  # wrong size & ratio
    bad_md = (
        "## 背景\n\n在当今数字化时代，我们需要自动化。\n\n"
        "![missing](assets/not-there.png)\n\n"
        "![hotlink](https://example.com/a.png)\n\n"
        "```\nprint('bare fence')\n```\n"
    )
    res = validate_csdn_package(
        project_dir=tmp_path,
        brief=_valid_brief(),
        md_text=bad_md,
        cover_path=cover,
    )
    assert not res.ok
    joined = " | ".join(res.blockers)
    assert "CODE_FENCE_WITHOUT_LANGUAGE" in joined
    assert "AI_SLOP_DETECTED" in joined
    assert "INLINE_IMAGE_MISSING" in joined
    assert "EXTERNAL_HOTLINK_FORBIDDEN" in joined
    assert "COVER_TOO_SMALL" in joined
    assert "COVER_NOT_16_9" in joined
    assert "BODY_TOO_SHORT" in joined
    assert "INSUFFICIENT_H2_STRUCTURE" in joined


def test_prepare_csdn_sync_markdown_strips_duplicate_h1(tmp_path: Path) -> None:
    brief = _valid_brief()
    out = prepare_csdn_sync_markdown(
        project_dir=tmp_path,
        title=brief["title"],
        md_text=_valid_body(),
    )
    assert out.parent == tmp_path
    content = out.read_text(encoding="utf-8")
    assert not content.startswith("# ")
    assert "## 问题现象与定位" in content


def test_csdn_theme_renders_cover_and_preview() -> None:
    cover_html = render_csdn_cover_html(
        title="CSDN 主链路实测",
        kicker="X·超玩 1024",
        subtitle="副标题",
    )
    assert "1600px" in cover_html and "CSDN 主链路实测" in cover_html
    preview_html = render_csdn_preview_html(
        title="CSDN 主链路实测",
        digest="摘要内容",
        tags=["Python", "CSDN"],
        category="工程实践",
        md_text="## 第一节\n\n```python\nprint(1)\n```",
    )
    assert "CSDN 主链路实测" in preview_html and "code-lang" in preview_html


def test_csdn_execute_refuses_when_delivery_gate_denies(tmp_path: Path) -> None:
    import json
    from contentops.platforms.delivery_gate import Decision, REFUSED

    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    import csdn_deliver

    cover = _make_png(tmp_path / "assets" / "cover-16x9.png")
    _make_png(tmp_path / "assets" / "fig1.png")
    (tmp_path / "brief.json").write_text(json.dumps(_valid_brief(), ensure_ascii=False), encoding="utf-8")
    (tmp_path / "article.md").write_text(_valid_body(), encoding="utf-8")

    def _deny(*_args, **_kwargs):
        return Decision("csdn", REFUSED, ("TEST_DENIED",))

    old = csdn_deliver.delivery_gate.authorize_delivery
    csdn_deliver.delivery_gate.authorize_delivery = _deny
    try:
        rc = csdn_deliver.main(["--project", str(tmp_path), "--cover", str(cover), "--execute"])
    finally:
        csdn_deliver.delivery_gate.authorize_delivery = old
    assert rc == 2
    receipt = json.loads((tmp_path / "csdn-delivery-receipt.json").read_text(encoding="utf-8"))
    assert receipt["failed_stage"] == "delivery_gate"


if __name__ == "__main__":
    import tempfile

    for name, fn, needs_tmp in [
        ("test_valid_csdn_package_passes", test_valid_csdn_package_passes, True),
        ("test_unlabelled_fence_and_slop_and_missing_img_are_blocked", test_unlabelled_fence_and_slop_and_missing_img_are_blocked, True),
        ("test_prepare_csdn_sync_markdown_strips_duplicate_h1", test_prepare_csdn_sync_markdown_strips_duplicate_h1, True),
        ("test_csdn_theme_renders_cover_and_preview", test_csdn_theme_renders_cover_and_preview, False),
        ("test_csdn_execute_refuses_when_delivery_gate_denies", test_csdn_execute_refuses_when_delivery_gate_denies, True),
    ]:
        if needs_tmp:
            with tempfile.TemporaryDirectory() as td:
                fn(Path(td))
        else:
            fn()
        print(f"[ OK ] {name}")
    print("All 5 csdn_delivery tests passed.")
