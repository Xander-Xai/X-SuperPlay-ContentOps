"""Tests for the unified Juejin (掘金) delivery module."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.platforms.juejin_delivery import (
    extract_local_markdown_images,
    find_ai_cliches,
    render_juejin_cover_html,
    render_juejin_preview_html,
    validate_juejin_package,
)


def _good_body() -> str:
    return (
        "## 为什么本地跑通比 Demo 更难\n\n"
        "很多开发者把仓库克隆下来，跑完第一步就卡在环境与路径契约上。\n\n"
        "```python\nprint('hello juejin')\n```\n\n"
        + ("我们在真实机器上逐项拆解了依赖与门禁规则，确保每一步都可复现。\n" * 30)
    )


def test_validate_juejin_package_passes_valid_article(tmp_path: Path) -> None:
    res = validate_juejin_package(
        title="从 Demo 到可交付：Agent 工程化落地拆解",
        body=_good_body(),
        category="人工智能",
        tags=["AI Agent", "Python", "工程实践"],
        digest="拆解本地 Agent 工程化落地的三个关键门禁与验证闭环。",
        project_dir=tmp_path,
    )
    assert res.ok, res.blockers
    assert res.blockers == []


def test_validate_juejin_package_blocks_bare_code_fence_and_cliches(tmp_path: Path) -> None:
    body = "总而言之，这是一个测试。\n\n```\nx = 1\n```\n" + ("有效正文内容。\n" * 80)
    res = validate_juejin_package(
        title="测试标题",
        body=body,
        category="未知分类",
        tags=[],
        digest="",
        project_dir=tmp_path,
    )
    assert not res.ok
    joined = "|".join(res.blockers)
    assert "INVALID_CATEGORY" in joined
    assert "TAGS_REQUIRED" in joined
    assert "DIGEST_REQUIRED" in joined
    assert "CODE_FENCE_WITHOUT_LANGUAGE" in joined
    assert "AI_CLICHES_DETECTED" in joined


def test_extract_local_markdown_images_ignores_remote_urls() -> None:
    md = (
        "![a](assets/fig1.png)\n"
        "![b](https://example.com/x.png)\n"
        "![c](assets/fig1.png)\n"
        "示例：`![example](assets/not-a-real-img.png)`\n"
    )
    assert extract_local_markdown_images(md) == ["assets/fig1.png"]


def test_find_ai_cliches_detects_templates() -> None:
    assert "总而言之" in find_ai_cliches("总而言之，我们需要赋能团队。")
    assert "赋能" in find_ai_cliches("总而言之，我们需要赋能团队。")


def test_render_cover_and_preview_html(tmp_path: Path) -> None:
    cover_html = render_juejin_cover_html(title="真实工程拆解", subtitle="副标题测试")
    assert "1600px" in cover_html
    assert "真实工程拆解" in cover_html

    preview = render_juejin_preview_html(
        title="真实工程拆解",
        body_md=_good_body(),
        category="人工智能",
        tags=["AI Agent"],
        digest="摘要测试",
        cover_path=None,
        project_dir=tmp_path,
    )
    assert "真实工程拆解" in preview
    assert "人工智能" in preview


def test_juejin_execute_refuses_when_delivery_gate_denies(tmp_path: Path) -> None:
    import json
    from contentops.platforms.delivery_gate import Decision, REFUSED

    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    import juejin_deliver

    cover = tmp_path / "assets" / "cover-16x9.png"
    cover.parent.mkdir(parents=True, exist_ok=True)
    cover.write_bytes(b"\x89PNG\r\n\x1a\n")
    (tmp_path / "brief.json").write_text(json.dumps({
        "title": "从 Demo 到可交付：Agent 工程化落地拆解",
        "category": "人工智能",
        "tags": ["AI Agent", "Python", "工程实践"],
        "digest": "拆解本地 Agent 工程化落地的三个关键门禁与验证闭环。",
        "account_slug": "x-superplay-1024",
    }, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "article.md").write_text(_good_body(), encoding="utf-8")

    def _deny(*_args, **_kwargs):
        return Decision("juejin", REFUSED, ("TEST_DENIED",))

    old = juejin_deliver.delivery_gate.authorize_delivery
    juejin_deliver.delivery_gate.authorize_delivery = _deny
    try:
        rc = juejin_deliver.main(["--project", str(tmp_path), "--cover", str(cover), "--execute"])
    finally:
        juejin_deliver.delivery_gate.authorize_delivery = old
    assert rc == 2
    receipt = json.loads((tmp_path / "juejin-delivery-receipt.json").read_text(encoding="utf-8"))
    assert receipt["failed_stage"] == "delivery_gate"


if __name__ == "__main__":
    import tempfile

    for name, fn, needs_tmp in [
        ("test_validate_juejin_package_passes_valid_article", test_validate_juejin_package_passes_valid_article, True),
        ("test_validate_juejin_package_blocks_bare_code_fence_and_cliches", test_validate_juejin_package_blocks_bare_code_fence_and_cliches, True),
        ("test_extract_local_markdown_images_ignores_remote_urls", test_extract_local_markdown_images_ignores_remote_urls, False),
        ("test_find_ai_cliches_detects_templates", test_find_ai_cliches_detects_templates, False),
        ("test_render_cover_and_preview_html", test_render_cover_and_preview_html, True),
        ("test_juejin_execute_refuses_when_delivery_gate_denies", test_juejin_execute_refuses_when_delivery_gate_denies, True),
    ]:
        if needs_tmp:
            with tempfile.TemporaryDirectory() as td:
                fn(Path(td))
        else:
            fn()
        print(f"[ OK ] {name}")
    print("All 6 juejin_delivery tests passed.")
