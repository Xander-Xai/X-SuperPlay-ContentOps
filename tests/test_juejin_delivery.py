"""Tests for the unified Juejin (掘金) delivery module."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.platforms.juejin_delivery import (
    DEFAULT_PROFILE_DIR,
    extract_local_markdown_images,
    find_ai_cliches,
    render_juejin_preview_html,
    validate_juejin_package,
)
from contentops.platforms.wcs_bridge import PROFILE_DIR as WECHATSYNC_PROFILE_DIR


def test_juejin_uses_an_isolated_browser_profile() -> None:
    assert DEFAULT_PROFILE_DIR != WECHATSYNC_PROFILE_DIR
    assert DEFAULT_PROFILE_DIR.name == "juejin-browser"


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
    joined_blockers = "|".join(res.blockers)
    joined_warnings = "|".join(res.warnings)
    assert "INVALID_CATEGORY" in joined_blockers
    assert "TAGS_REQUIRED" in joined_blockers
    assert "DIGEST_REQUIRED" in joined_blockers
    assert "CODE_FENCE_WITHOUT_LANGUAGE" in joined_warnings
    assert "AI_CLICHES_DETECTED" in joined_warnings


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


def test_render_preview_html(tmp_path: Path) -> None:
    preview = render_juejin_preview_html(
        title="真实工程拆解",
        body_md=(_good_body() + "\n\n[Git](https://git-scm.com/docs/git-merge?a=1&b=2)"
                 "\n[不安全](javascript:alert) [文件](file:///tmp/local)"
                 "\n`[示意](https://example.invalid/inside-code)`"
                 "\n![示意 [[1,2],[3,4]] & \\[Q\\]](assets/arch.png)"),
        category="人工智能",
        tags=["AI Agent"],
        digest="摘要测试",
        cover_path=None,
        project_dir=tmp_path,
    )
    assert "真实工程拆解" in preview
    assert "人工智能" in preview
    assert 'name="viewport" content="width=device-width, initial-scale=1"' in preview
    assert "@media (max-width: 600px)" in preview
    assert 'href="https://git-scm.com/docs/git-merge?a=1&amp;b=2"' in preview
    assert 'href="javascript:' not in preview and 'href="file:' not in preview
    assert 'href="https://example.invalid/inside-code"' not in preview
    assert '<code>[示意](https://example.invalid/inside-code)</code>' in preview
    assert 'alt="示意 [[1,2],[3,4]] &amp; [Q]"' in preview
    assert extract_local_markdown_images(
        r"![向量 [1,2] \[Q\]](assets/arch.png)" + "\n`![例](assets/skip.png)`"
    ) == ["assets/arch.png"]


from workflow_fixtures import legacy_transport_unit_authority


@legacy_transport_unit_authority("juejin")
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


@legacy_transport_unit_authority("juejin")
def test_juejin_execute_routes_through_draft_attempt_and_blocks_replay(tmp_path: Path) -> None:
    import contextlib
    import io
    import json
    from contentops.platforms import draft_attempts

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

    pushes: list[dict] = []

    def _fake_probe(_profile):
        return {"ok": True, "user_name": "fixture"}

    def _fake_push(**kwargs):
        pushes.append(dict(kwargs))
        return {"ok": False, "draft_id": None, "draft_url": "", "readback": {}}

    saved = {
        "probe": juejin_deliver.probe_juejin_login,
        "push": juejin_deliver.push_juejin_draft,
        "root": draft_attempts.ATTEMPT_ROOT,
    }
    try:
        juejin_deliver.probe_juejin_login = _fake_probe
        juejin_deliver.push_juejin_draft = _fake_push
        draft_attempts.ATTEMPT_ROOT = tmp_path / "attempts"
        with contextlib.redirect_stdout(io.StringIO()):
            first_rc = juejin_deliver.main(["--project", str(tmp_path), "--cover", str(cover), "--execute"])
            first = json.loads((tmp_path / "juejin-delivery-receipt.json").read_text(encoding="utf-8"))
            second_rc = juejin_deliver.main(["--project", str(tmp_path), "--cover", str(cover), "--execute"])
            second = json.loads((tmp_path / "juejin-delivery-receipt.json").read_text(encoding="utf-8"))
    finally:
        juejin_deliver.probe_juejin_login = saved["probe"]
        juejin_deliver.push_juejin_draft = saved["push"]
        draft_attempts.ATTEMPT_ROOT = saved["root"]

    assert first_rc == 2, first_rc
    assert first["failed_stage"] == "draft_attempt", first
    assert first["attempt"]["status"] == "unknown_outcome", first["attempt"]
    assert second_rc == 2, second_rc
    assert second["failed_stage"] == "draft_attempt", second
    assert second["attempt"]["status"] == "reconciliation_required", second["attempt"]
    assert len(pushes) == 1, pushes
    assert any((tmp_path / "attempts").iterdir())


def test_juejin_blocks_legacy_x_account_and_publish_claim(tmp_path: Path) -> None:
    import contextlib
    import io
    import json

    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    import juejin_deliver

    cover = tmp_path / "assets" / "cover-16x9.png"
    cover.parent.mkdir(parents=True, exist_ok=True)
    cover.write_bytes(b"\x89PNG\r\n\x1a\n")
    (tmp_path / "article.md").write_text(_good_body(), encoding="utf-8")
    base = {
        "title": "从 Demo 到可交付：Agent 工程化落地拆解",
        "category": "人工智能",
        "tags": ["AI Agent", "Python", "工程实践"],
        "digest": "拆解本地 Agent 工程化落地的三个关键门禁与验证闭环。",
    }

    future = dict(base, account_slug="x-superplay-future-intelligence")
    (tmp_path / "brief.json").write_text(json.dumps(future, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        rc = juejin_deliver.main(["--project", str(tmp_path), "--cover", str(cover)])
    assert rc == 0

    locked = dict(base, account_slug="x-superplay-english")
    (tmp_path / "brief.json").write_text(json.dumps(locked, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        rc = juejin_deliver.main(["--project", str(tmp_path), "--cover", str(cover)])
    assert rc == 2
    receipt = json.loads((tmp_path / "juejin-delivery-receipt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "BLOCKED"
    assert receipt["failed_stage"] == "brief_check"
    assert any(b.startswith("ACCOUNT_NOT_ALLOWED") for b in receipt["blockers"])

    claiming = dict(base, account_slug="x-superplay-1024", publish_authorized=True)
    (tmp_path / "brief.json").write_text(json.dumps(claiming, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        rc = juejin_deliver.main(["--project", str(tmp_path), "--cover", str(cover)])
    assert rc == 2
    receipt = json.loads((tmp_path / "juejin-delivery-receipt.json").read_text(encoding="utf-8"))
    assert any(b.startswith("PUBLISH_AUTHORIZED_CLAIM_REFUSED") for b in receipt["blockers"])
    assert receipt["published"] is False

    upstream = dict(base, account_slug="x-superplay-1024", schema="contentops.graphic-delivery-brief/v1",
                    platform="juejin")
    (tmp_path / "brief.json").write_text(json.dumps(upstream, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        rc = juejin_deliver.main([
            "--project", str(tmp_path), "--cover", str(cover), "--require-upstream-review",
        ])
    assert rc == 2
    receipt = json.loads((tmp_path / "juejin-delivery-receipt.json").read_text(encoding="utf-8"))
    assert receipt["failed_stage"] == "upstream_review"
    assert receipt["upstream_gate"] == "BLOCKED"


if __name__ == "__main__":
    import tempfile

    for name, fn, needs_tmp in [
        ("test_juejin_uses_an_isolated_browser_profile", test_juejin_uses_an_isolated_browser_profile, False),
        ("test_validate_juejin_package_passes_valid_article", test_validate_juejin_package_passes_valid_article, True),
        ("test_validate_juejin_package_blocks_bare_code_fence_and_cliches", test_validate_juejin_package_blocks_bare_code_fence_and_cliches, True),
        ("test_extract_local_markdown_images_ignores_remote_urls", test_extract_local_markdown_images_ignores_remote_urls, False),
        ("test_find_ai_cliches_detects_templates", test_find_ai_cliches_detects_templates, False),
        ("test_render_preview_html", test_render_preview_html, True),
        ("test_juejin_execute_refuses_when_delivery_gate_denies", test_juejin_execute_refuses_when_delivery_gate_denies, True),
        ("test_juejin_execute_routes_through_draft_attempt_and_blocks_replay", test_juejin_execute_routes_through_draft_attempt_and_blocks_replay, True),
        ("test_juejin_blocks_legacy_x_account_and_publish_claim", test_juejin_blocks_legacy_x_account_and_publish_claim, True),
    ]:
        if needs_tmp:
            with tempfile.TemporaryDirectory() as td:
                fn(Path(td))
        else:
            fn()
        print(f"[ OK ] {name}")
    print("All 9 juejin_delivery tests passed.")
