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
    render_zhihu_preview_html,
)
import zhihu_deliver  # noqa: E402
from contentops.platforms import graphic_specs  # noqa: E402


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


def test_platform_spec_distinguishes_manual_markdown_from_sync_html() -> None:
    spec = graphic_specs.spec("zhihu")
    assert spec["native_format"] == "markdown"
    assert spec["sync_input_format"] == "html"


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
    assert any("AI 套话" in w for w in res.warnings)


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


def test_render_preview_html(tmp_path: Path) -> None:
    preview = render_zhihu_preview_html(
        brief=_valid_brief(),
        md_text=(_valid_markdown() + "\n" + r"![向量 [[1,2],[3,4]] \[Q\]](assets/vector.png)"),
        cover_uri="file:///tmp/cover.png",
        project_dir=tmp_path,
    )
    assert "690px" in preview
    assert "已声明 AI 辅助创作" in preview
    assert 'name="viewport" content="width=device-width, initial-scale=1"' in preview
    assert "@media (max-width: 600px)" in preview
    assert 'alt="架构图"' in preview and 'alt="封面：' in preview
    assert 'alt="向量 [[1,2],[3,4]] [Q]"' in preview and 'assets/vector.png' in preview
    for unconfirmed in (None, "unknown", "pending"):
        brief = {**_valid_brief(), "ai_assistance": unconfirmed}
        html = render_zhihu_preview_html(
            brief=brief, md_text=_valid_markdown(),
            cover_uri="file:///tmp/cover.png", project_dir=tmp_path,
        )
        assert "AI 辅助情况待作者核对" in html and "人工独立创作" not in html
        lint = lint_zhihu_article(brief, _valid_markdown(), project_dir=tmp_path)
        assert not lint.ok and any("ai_assistance" in error for error in lint.errors)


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


from workflow_fixtures import legacy_transport_unit_authority


@legacy_transport_unit_authority("zhihu")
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


@legacy_transport_unit_authority("zhihu")
def test_zhihu_execute_routes_through_draft_attempt_and_blocks_replay(tmp_path: Path) -> None:
    import contextlib
    import io
    import types
    from contentops.platforms import draft_attempts

    _make_png(tmp_path / "assets" / "cover-169.png")
    _make_png(tmp_path / "assets" / "arch.png")
    (tmp_path / "brief.json").write_text(json.dumps(_valid_brief(), ensure_ascii=False), encoding="utf-8")
    (tmp_path / "article.md").write_text(_valid_markdown(), encoding="utf-8")

    calls: list[list[str]] = []

    class _Sync:
        def __enter__(self):
            return object()

        def __exit__(self, *_exc):
            return False

    class _Browser:
        def new_page(self, **_kwargs):
            return self

        def goto(self, *_args, **_kwargs):
            return None

        def screenshot(self, **_kwargs):
            return None

        def close(self):
            return None

    fake_api = types.ModuleType("playwright.sync_api")
    fake_api.sync_playwright = lambda: _Sync()

    @contextlib.contextmanager
    def _fake_bridge(_pw, open_url=""):
        yield {"token": "t", "context": object()}

    def _fake_run_cli(args, *, timeout_ms=0, token=""):
        calls.append(list(args))
        return {"returncode": 1, "stdout": "✗ zhihu\n同步失败\n", "stderr": "", "bridge_connected": True}

    saved = {
        "api": sys.modules.get("playwright.sync_api"),
        "mod": sys.modules.get("playwright"),
        "launch": zhihu_deliver._launch_playwright_browser,
        "bridge": zhihu_deliver.bridge_session,
        "run": zhihu_deliver.run_cli,
        "preupload": zhihu_deliver.preupload_images,
        "root": draft_attempts.ATTEMPT_ROOT,
    }
    try:
        sys.modules["playwright"] = types.ModuleType("playwright")
        sys.modules["playwright.sync_api"] = fake_api
        zhihu_deliver._launch_playwright_browser = lambda _pw: _Browser()
        zhihu_deliver.bridge_session = _fake_bridge
        zhihu_deliver.run_cli = _fake_run_cli
        zhihu_deliver.preupload_images = lambda paths, **_kw: {
            "ok": True,
            "uploads": {str(Path(p).resolve()): f"https://pic1.zhimg.com/{Path(p).name}" for p in paths},
            "failed": [],
        }
        draft_attempts.ATTEMPT_ROOT = tmp_path / "attempts"
        with contextlib.redirect_stdout(io.StringIO()):
            first_rc = zhihu_deliver.main(["--project", str(tmp_path), "--execute"])
            first = json.loads((tmp_path / "zhihu-delivery-receipt.json").read_text(encoding="utf-8"))
            second_rc = zhihu_deliver.main(["--project", str(tmp_path), "--execute"])
            second = json.loads((tmp_path / "zhihu-delivery-receipt.json").read_text(encoding="utf-8"))
    finally:
        if saved["api"] is None:
            sys.modules.pop("playwright.sync_api", None)
        else:
            sys.modules["playwright.sync_api"] = saved["api"]
        if saved["mod"] is None:
            sys.modules.pop("playwright", None)
        else:
            sys.modules["playwright"] = saved["mod"]
        zhihu_deliver._launch_playwright_browser = saved["launch"]
        zhihu_deliver.bridge_session = saved["bridge"]
        zhihu_deliver.run_cli = saved["run"]
        zhihu_deliver.preupload_images = saved["preupload"]
        draft_attempts.ATTEMPT_ROOT = saved["root"]

    assert first_rc == 2, first_rc
    assert first["failed_stage"] == "draft_attempt", first
    assert first["attempt"]["status"] == "unknown_outcome", first["attempt"]
    assert second_rc == 2, second_rc
    assert second["failed_stage"] == "draft_attempt", second
    assert second["attempt"]["status"] == "reconciliation_required", second["attempt"]
    assert len(calls) == 1, calls
    assert any((tmp_path / "attempts").iterdir())


def test_zhihu_blocks_legacy_x_account_and_publish_claim(tmp_path: Path) -> None:
    _make_png(tmp_path / "assets" / "arch.png")
    _make_png(tmp_path / "assets" / "cover-169.png", (1600, 900))
    (tmp_path / "article.md").write_text(_valid_markdown(), encoding="utf-8")

    future = {**_valid_brief(), "account_slug": "x-superplay-future-intelligence"}
    (tmp_path / "brief.json").write_text(json.dumps(future, ensure_ascii=False), encoding="utf-8")
    rc = zhihu_deliver.main(["--project", str(tmp_path)])
    assert rc == 0

    locked = {**_valid_brief(), "account_slug": "x-superplay-english"}
    (tmp_path / "brief.json").write_text(json.dumps(locked, ensure_ascii=False), encoding="utf-8")
    rc = zhihu_deliver.main(["--project", str(tmp_path)])
    assert rc == 2
    receipt = json.loads((tmp_path / "zhihu-delivery-receipt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "BLOCKED"
    assert receipt["failed_stage"] == "brief_check"
    assert any(b.startswith("ACCOUNT_NOT_ALLOWED") for b in receipt["blockers"])

    claiming = {**_valid_brief(), "publish_authorized": True}
    (tmp_path / "brief.json").write_text(json.dumps(claiming, ensure_ascii=False), encoding="utf-8")
    rc = zhihu_deliver.main(["--project", str(tmp_path)])
    assert rc == 2
    receipt = json.loads((tmp_path / "zhihu-delivery-receipt.json").read_text(encoding="utf-8"))
    assert any(b.startswith("PUBLISH_AUTHORIZED_CLAIM_REFUSED") for b in receipt["blockers"])
    assert receipt["published"] is False
    assert receipt["publish_authorized"] is False
    assert receipt["production_ready"] is False


@legacy_transport_unit_authority("zhihu")
def test_zhihu_readback_title_mismatch_fails_verification(tmp_path: Path) -> None:
    import contextlib
    import io
    import types
    from contentops.platforms import draft_attempts

    _make_png(tmp_path / "assets" / "cover-169.png")
    _make_png(tmp_path / "assets" / "arch.png")
    (tmp_path / "brief.json").write_text(json.dumps(_valid_brief(), ensure_ascii=False), encoding="utf-8")
    (tmp_path / "article.md").write_text(_valid_markdown(), encoding="utf-8")

    class _Sync:
        def __enter__(self):
            return object()

        def __exit__(self, *_exc):
            return False

    class _Browser:
        def new_page(self, **_kwargs):
            return self

        def goto(self, *_args, **_kwargs):
            return None

        def screenshot(self, **_kwargs):
            return None

        def close(self):
            return None

    fake_api = types.ModuleType("playwright.sync_api")
    fake_api.sync_playwright = lambda: _Sync()

    @contextlib.contextmanager
    def _fake_bridge(_pw, open_url=""):
        yield {"token": "t", "context": object()}

    def _fake_run_cli(args, *, timeout_ms=0, token=""):
        return {
            "returncode": 0,
            "stdout": "✓ zhihu\nhttps://zhuanlan.zhihu.com/p/123\n同步完成\n",
            "stderr": "",
            "bridge_connected": True,
        }

    def _fake_readback(_context, _url, _path, cover_path=None):
        return {
            "url": "https://zhuanlan.zhihu.com/p/123",
            "page_title": "完全不相关的标题",
            "draft_title": "完全不相关的标题",
            "body_chars": 800,
            "zhimg_count": 1,
            "broken_imgs": [],
        }

    saved = {
        "api": sys.modules.get("playwright.sync_api"),
        "mod": sys.modules.get("playwright"),
        "launch": zhihu_deliver._launch_playwright_browser,
        "bridge": zhihu_deliver.bridge_session,
        "run": zhihu_deliver.run_cli,
        "preupload": zhihu_deliver.preupload_images,
        "readback": zhihu_deliver._readback_zhihu_draft,
        "root": draft_attempts.ATTEMPT_ROOT,
    }
    try:
        sys.modules["playwright"] = types.ModuleType("playwright")
        sys.modules["playwright.sync_api"] = fake_api
        zhihu_deliver._launch_playwright_browser = lambda _pw: _Browser()
        zhihu_deliver.bridge_session = _fake_bridge
        zhihu_deliver.run_cli = _fake_run_cli
        zhihu_deliver.preupload_images = lambda paths, **_kw: {
            "ok": True,
            "uploads": {str(Path(p).resolve()): f"https://pic1.zhimg.com/{Path(p).name}" for p in paths},
            "failed": [],
        }
        zhihu_deliver._readback_zhihu_draft = _fake_readback
        draft_attempts.ATTEMPT_ROOT = tmp_path / "attempts"
        with contextlib.redirect_stdout(io.StringIO()):
            rc = zhihu_deliver.main(["--project", str(tmp_path), "--execute"])
    finally:
        if saved["api"] is None:
            sys.modules.pop("playwright.sync_api", None)
        else:
            sys.modules["playwright.sync_api"] = saved["api"]
        if saved["mod"] is None:
            sys.modules.pop("playwright", None)
        else:
            sys.modules["playwright"] = saved["mod"]
        zhihu_deliver._launch_playwright_browser = saved["launch"]
        zhihu_deliver.bridge_session = saved["bridge"]
        zhihu_deliver.run_cli = saved["run"]
        zhihu_deliver.preupload_images = saved["preupload"]
        zhihu_deliver._readback_zhihu_draft = saved["readback"]
        draft_attempts.ATTEMPT_ROOT = saved["root"]

    assert rc == 2
    receipt = json.loads((tmp_path / "zhihu-delivery-receipt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "BLOCKED"
    assert receipt["failed_stage"] == "readback_verify"
    assert receipt["readback_check"]["title_ok"] is False
    assert receipt["readback_check"]["ok"] is False


def test_zhihu_sync_html_linearizes_gfm_table_for_mobile_and_readback_check(tmp_path: Path) -> None:
    from contentops.graphic.zhihu_theme import render_zhihu_sync_html

    _make_png(tmp_path / "assets" / "fig1.png")
    md = (
        "# 标题\n\n"
        "![图1](assets/fig1.png)\n\n"
        "| 维度 | A | B |\n"
        "| --- | --- | --- |\n"
        "| 控制权 | 高 | 中 |\n"
    )
    out = render_zhihu_sync_html(title="标题", md_text=md, project_dir=tmp_path)
    assert "<table" not in out
    assert "维度：控制权" in out
    assert "<strong>A：</strong>高" in out and "<strong>B：</strong>中" in out
    assert "| --- |" not in out
    assert (tmp_path / "assets" / "fig1.png").resolve().as_posix() in out
    assert zhihu_deliver._count_markdown_tables(md) == 1

    rb_bad = {
        "draft_title": "测试标题够长十二个字以上测试",
        "body_chars": 500,
        "broken_imgs": [],
        "table_count": 0,
        "has_raw_pipe_table": True,
    }
    chk_bad = zhihu_deliver._verify_zhihu_readback(rb_bad, "测试标题够长十二个字以上测试", expected_tables=1)
    assert chk_bad["tables_ok"] is False and chk_bad["ok"] is False

    rb_ok = {**rb_bad, "table_count": 0, "has_raw_pipe_table": False, "cover_ok": True, "cover_src": "https://pic4.zhimg.com/cover.jpg"}
    chk_ok = zhihu_deliver._verify_zhihu_readback(rb_ok, "测试标题够长十二个字以上测试", expected_tables=1)
    assert chk_ok["tables_ok"] is True and chk_ok["cover_ok"] is True and chk_ok["ok"] is True

    missing_image = {**rb_ok, "zhimg_count": 1}
    assert not zhihu_deliver._verify_zhihu_readback(
        missing_image, "测试标题够长十二个字以上测试", expected_images=2
    )["images_ok"]
    enough_images = {**rb_ok, "zhimg_count": 2}
    assert zhihu_deliver._verify_zhihu_readback(
        enough_images, "测试标题够长十二个字以上测试", expected_images=2
    )["images_ok"]

    rb_nocover = {**rb_ok, "cover_ok": False, "cover_src": ""}
    chk_nocover = zhihu_deliver._verify_zhihu_readback(rb_nocover, "测试标题够长十二个字以上测试", expected_tables=1)
    assert chk_nocover["cover_ok"] is False and chk_nocover["ok"] is False


if __name__ == "__main__":
    import tempfile

    for name, fn in [
        ("test_lint_blocks_short_or_ai_cliche_articles", test_lint_blocks_short_or_ai_cliche_articles),
        ("test_lint_requires_ai_assistance_and_alt", test_lint_requires_ai_assistance_and_alt),
        ("test_normalize_strips_duplicate_h1_and_resolves_images", test_normalize_strips_duplicate_h1_and_resolves_images),
        ("test_render_preview_html", test_render_preview_html),
        ("test_zhihu_deliver_dry_run_end_to_end", test_zhihu_deliver_dry_run_end_to_end),
        ("test_zhihu_execute_refuses_when_delivery_gate_denies", test_zhihu_execute_refuses_when_delivery_gate_denies),
        ("test_zhihu_execute_routes_through_draft_attempt_and_blocks_replay", test_zhihu_execute_routes_through_draft_attempt_and_blocks_replay),
        ("test_zhihu_blocks_legacy_x_account_and_publish_claim", test_zhihu_blocks_legacy_x_account_and_publish_claim),
        ("test_zhihu_readback_title_mismatch_fails_verification", test_zhihu_readback_title_mismatch_fails_verification),
        ("test_zhihu_sync_html_linearizes_gfm_table_for_mobile_and_readback_check", test_zhihu_sync_html_linearizes_gfm_table_for_mobile_and_readback_check),
    ]:
        with tempfile.TemporaryDirectory() as td:
            fn(Path(td))
        print(f"[ OK ] {name}")
    print("All 10 zhihu_deliver tests passed.")
