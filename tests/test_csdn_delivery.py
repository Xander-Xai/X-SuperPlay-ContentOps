"""Unit tests for the unified CSDN (x-superplay-1024) delivery gates and theme."""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentops.graphic.csdn_theme import render_csdn_preview_html  # noqa: E402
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
    joined_blockers = " | ".join(res.blockers)
    joined_warnings = " | ".join(res.warnings)
    assert "CODE_FENCE_WITHOUT_LANGUAGE" in joined_warnings
    assert "AI_SLOP_DETECTED" in joined_warnings
    assert "INLINE_IMAGE_MISSING" in joined_blockers
    assert "EXTERNAL_HOTLINK_FORBIDDEN" in joined_blockers
    assert "COVER_TOO_SMALL" in joined_blockers
    assert "COVER_NOT_16_9" in joined_blockers
    assert "BODY_TOO_SHORT" in joined_blockers
    assert "INSUFFICIENT_H2_STRUCTURE" in joined_blockers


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


def test_prepare_csdn_sync_markdown_linearizes_tables_for_mobile(tmp_path: Path) -> None:
    out = prepare_csdn_sync_markdown(
        project_dir=tmp_path,
        title="兼容表格",
        md_text=(
            "# 兼容表格\n\n"
            "| 维度 | A | B |\n| --- | --- | --- |\n| 控制权 | 高 | 中 |"
        ),
    )
    content = out.read_text(encoding="utf-8")

    assert "| --- |" not in content
    assert "维度：控制权" in content
    assert "A：高" in content and "B：中" in content


def test_csdn_theme_renders_preview() -> None:
    preview_html = render_csdn_preview_html(
        title="CSDN 主链路实测",
        digest="摘要内容",
        tags=["Python", "CSDN"],
        category="工程实践",
        md_text=("## 第一节\n\n```python\nprint(1)\n```\n\n"
                 "![A [1,2] & \\[Q\\] 图](assets/arch.png)\n\n"
                 "[Git](https://git-scm.com/docs/git-merge?a=1&b=2)\n"
                 "[不安全](javascript:alert) [文件](file:///tmp/local)"),
        cover_src="assets/cover.png",
    )
    assert "CSDN 主链路实测" in preview_html and "code-lang" in preview_html
    assert 'name="viewport" content="width=device-width, initial-scale=1"' in preview_html
    assert "@media (max-width: 600px)" in preview_html
    assert 'href="https://git-scm.com/docs/git-merge?a=1&amp;b=2"' in preview_html
    assert 'href="javascript:' not in preview_html and 'href="file:' not in preview_html
    assert 'alt="A [1,2] &amp; [Q] 图"' in preview_html and "<p><figure" not in preview_html
    assert 'alt="封面：CSDN 主链路实测"' in preview_html


from workflow_fixtures import legacy_transport_unit_authority


@legacy_transport_unit_authority("csdn")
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


@legacy_transport_unit_authority("csdn")
def test_csdn_execute_routes_through_draft_attempt_and_blocks_replay(tmp_path: Path) -> None:
    import contextlib
    import io
    import json
    import types
    from contentops.platforms import draft_attempts

    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    import csdn_deliver

    cover = _make_png(tmp_path / "assets" / "cover-16x9.png")
    _make_png(tmp_path / "assets" / "fig1.png")
    (tmp_path / "brief.json").write_text(json.dumps(_valid_brief(), ensure_ascii=False), encoding="utf-8")
    (tmp_path / "article.md").write_text(_valid_body(), encoding="utf-8")

    calls: list[list[str]] = []

    class _Sync:
        def __enter__(self):
            return object()

        def __exit__(self, *_exc):
            return False

    fake_api = types.ModuleType("playwright.sync_api")
    fake_api.sync_playwright = lambda: _Sync()

    def _fake_run_cli(args, *, timeout_ms=0, token=""):
        calls.append(list(args))
        return {"returncode": 1, "stdout": "✗ csdn\n推送失败\n", "stderr": "", "bridge_connected": True}

    saved = {
        "api": sys.modules.get("playwright.sync_api"),
        "mod": sys.modules.get("playwright"),
        "run": csdn_deliver.run_cli,
        "preupload": csdn_deliver.preupload_images,
        "pw_path": csdn_deliver.ensure_playwright_browsers_path,
        "ext": csdn_deliver.ensure_supported_extension,
        "token": csdn_deliver.TOKEN_FILE,
        "root": draft_attempts.ATTEMPT_ROOT,
    }
    try:
        sys.modules["playwright"] = types.ModuleType("playwright")
        sys.modules["playwright.sync_api"] = fake_api
        csdn_deliver.run_cli = _fake_run_cli
        csdn_deliver.preupload_images = lambda paths, **_kw: {
            "ok": True,
            "uploads": {str(Path(p).resolve()): f"https://img-blog.csdnimg.cn/{Path(p).name}" for p in paths},
            "failed": [],
        }
        csdn_deliver.ensure_playwright_browsers_path = lambda *_a, **_k: None
        csdn_deliver.ensure_supported_extension = lambda *_a, **_k: "2.0.11"
        csdn_deliver.TOKEN_FILE = tmp_path / "missing-token"
        draft_attempts.ATTEMPT_ROOT = tmp_path / "attempts"
        with contextlib.redirect_stdout(io.StringIO()):
            first_rc = csdn_deliver.main([
                "--project", str(tmp_path), "--cover", str(cover), "--execute", "--attach",
            ])
            first = json.loads((tmp_path / "csdn-delivery-receipt.json").read_text(encoding="utf-8"))
            second_rc = csdn_deliver.main([
                "--project", str(tmp_path), "--cover", str(cover), "--execute", "--attach",
            ])
            second = json.loads((tmp_path / "csdn-delivery-receipt.json").read_text(encoding="utf-8"))
    finally:
        if saved["api"] is None:
            sys.modules.pop("playwright.sync_api", None)
        else:
            sys.modules["playwright.sync_api"] = saved["api"]
        if saved["mod"] is None:
            sys.modules.pop("playwright", None)
        else:
            sys.modules["playwright"] = saved["mod"]
        csdn_deliver.run_cli = saved["run"]
        csdn_deliver.preupload_images = saved["preupload"]
        csdn_deliver.ensure_playwright_browsers_path = saved["pw_path"]
        csdn_deliver.ensure_supported_extension = saved["ext"]
        csdn_deliver.TOKEN_FILE = saved["token"]
        draft_attempts.ATTEMPT_ROOT = saved["root"]

    assert first_rc == 2, first_rc
    assert first["failed_stage"] == "draft_attempt", first
    assert first["attempt"]["status"] == "unknown_outcome", first["attempt"]
    assert second_rc == 2, second_rc
    assert second["failed_stage"] == "draft_attempt", second
    assert second["attempt"]["status"] == "reconciliation_required", second["attempt"]
    assert len(calls) == 1, calls
    assert any((tmp_path / "attempts").iterdir())


@legacy_transport_unit_authority("csdn")
def test_csdn_attach_enforces_extension_version_gate(tmp_path: Path) -> None:
    import contextlib
    import io
    import json

    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    import csdn_deliver
    from contentops.platforms import draft_attempts
    from contentops.platforms.wcs_bridge import BridgeError

    cover = _make_png(tmp_path / "assets" / "cover-16x9.png")
    _make_png(tmp_path / "assets" / "fig1.png")
    (tmp_path / "article.md").write_text(_valid_body(), encoding="utf-8")
    (tmp_path / "brief.json").write_text(json.dumps(_valid_brief(), ensure_ascii=False), encoding="utf-8")

    saved_ext = csdn_deliver.ensure_supported_extension
    saved_root = draft_attempts.ATTEMPT_ROOT
    try:
        draft_attempts.ATTEMPT_ROOT = tmp_path / "attempts"

        def _too_old(*_a, **_k):
            raise BridgeError("WeChatSync 扩展版本 2.0.9 过旧；至少需要 2.0.11")

        csdn_deliver.ensure_supported_extension = _too_old
        with contextlib.redirect_stdout(io.StringIO()):
            rc = csdn_deliver.main(["--project", str(tmp_path), "--cover", str(cover), "--execute", "--attach"])
    finally:
        csdn_deliver.ensure_supported_extension = saved_ext
        draft_attempts.ATTEMPT_ROOT = saved_root

    assert rc == 2
    receipt = json.loads((tmp_path / "csdn-delivery-receipt.json").read_text(encoding="utf-8"))
    assert receipt["failed_stage"] == "extension_version"
    assert "2.0.11" in receipt["reason"]


def test_csdn_blocks_legacy_x_account_and_publish_claim(tmp_path: Path) -> None:
    import contextlib
    import io
    import json

    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    import csdn_deliver

    cover = _make_png(tmp_path / "assets" / "cover-16x9.png")
    _make_png(tmp_path / "assets" / "fig1.png")
    (tmp_path / "article.md").write_text(_valid_body(), encoding="utf-8")

    future = {**_valid_brief(), "account_slug": "x-superplay-future-intelligence"}
    (tmp_path / "brief.json").write_text(json.dumps(future, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        rc = csdn_deliver.main(["--project", str(tmp_path), "--cover", str(cover)])
    assert rc == 0

    locked = {**_valid_brief(), "account_slug": "x-superplay-english"}
    (tmp_path / "brief.json").write_text(json.dumps(locked, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        rc = csdn_deliver.main(["--project", str(tmp_path), "--cover", str(cover)])
    assert rc == 2
    receipt = json.loads((tmp_path / "csdn-delivery-receipt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "BLOCKED"
    assert receipt["failed_stage"] == "account_check"
    assert any(b.startswith("ACCOUNT_NOT_ALLOWED") for b in receipt["blockers"])

    claiming = {**_valid_brief(), "publish_authorized": True}
    (tmp_path / "brief.json").write_text(json.dumps(claiming, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        rc = csdn_deliver.main(["--project", str(tmp_path), "--cover", str(cover)])
    assert rc == 2
    receipt = json.loads((tmp_path / "csdn-delivery-receipt.json").read_text(encoding="utf-8"))
    assert any(b.startswith("PUBLISH_AUTHORIZED_CLAIM_REFUSED") for b in receipt["blockers"])
    assert receipt["published"] is False
    assert receipt["publish_authorized"] is False


def test_csdn_regen_cover_gate_denied_never_imports_playwright(tmp_path: Path) -> None:
    import contextlib
    import io
    import json
    from contentops.platforms.delivery_gate import Decision, REFUSED

    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    import csdn_deliver

    _make_png(tmp_path / "assets" / "fig1.png")
    (tmp_path / "brief.json").write_text(json.dumps(_valid_brief(), ensure_ascii=False), encoding="utf-8")
    (tmp_path / "article.md").write_text(_valid_body(), encoding="utf-8")
    # No cover file: --regen-cover would normally render one via Playwright.
    assert not (tmp_path / "assets" / "cover-16x9.png").exists()

    rendered: list[str] = []
    old_render = csdn_deliver._render_cover_if_needed
    old_gate = csdn_deliver.delivery_gate.authorize_delivery
    saved_pw = sys.modules.get("playwright")
    saved_api = sys.modules.get("playwright.sync_api")

    def _deny(*_args, **_kwargs):
        return Decision("csdn", REFUSED, ("TEST_DENIED",))

    def _render(**_kwargs):
        rendered.append("called")

    try:
        csdn_deliver._render_cover_if_needed = _render
        csdn_deliver.delivery_gate.authorize_delivery = _deny
        sys.modules["playwright"] = None
        sys.modules["playwright.sync_api"] = None
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            rc = csdn_deliver.main([
                "--project", str(tmp_path), "--regen-cover", "--execute",
            ])
    finally:
        csdn_deliver._render_cover_if_needed = old_render
        csdn_deliver.delivery_gate.authorize_delivery = old_gate
        if saved_pw is None:
            sys.modules.pop("playwright", None)
        else:
            sys.modules["playwright"] = saved_pw
        if saved_api is None:
            sys.modules.pop("playwright.sync_api", None)
        else:
            sys.modules["playwright.sync_api"] = saved_api

    assert rc == 2
    assert rendered == []
    receipt = json.loads(output.getvalue())
    assert receipt["status"] == "BLOCKED"
    assert receipt["reason"] == "FORMAL_DRAFT_AUTHORITY_REQUIRED"
    assert not (tmp_path / "csdn-delivery-receipt.json").exists()


@legacy_transport_unit_authority("csdn")
def test_csdn_attach_execute_marks_draft_unverified(tmp_path: Path) -> None:
    import contextlib
    import io
    import json
    import types
    from contentops.platforms import draft_attempts

    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    import csdn_deliver

    cover = _make_png(tmp_path / "assets" / "cover-16x9.png")
    _make_png(tmp_path / "assets" / "fig1.png")
    (tmp_path / "brief.json").write_text(json.dumps(_valid_brief(), ensure_ascii=False), encoding="utf-8")
    (tmp_path / "article.md").write_text(_valid_body(), encoding="utf-8")

    class _Sync:
        def __enter__(self):
            return object()

        def __exit__(self, *_exc):
            return False

    fake_api = types.ModuleType("playwright.sync_api")
    fake_api.sync_playwright = lambda: _Sync()

    def _fake_run_cli(args, *, timeout_ms=0, token=""):
        return {
            "returncode": 0,
            "stdout": "✓ csdn\nhttps://blog.csdn.net/test/article/details/123\n同步完成\n",
            "stderr": "",
            "bridge_connected": True,
        }

    saved = {
        "api": sys.modules.get("playwright.sync_api"),
        "mod": sys.modules.get("playwright"),
        "run": csdn_deliver.run_cli,
        "preupload": csdn_deliver.preupload_images,
        "pw_path": csdn_deliver.ensure_playwright_browsers_path,
        "ext": csdn_deliver.ensure_supported_extension,
        "token": csdn_deliver.TOKEN_FILE,
        "root": draft_attempts.ATTEMPT_ROOT,
    }
    try:
        sys.modules["playwright"] = types.ModuleType("playwright")
        sys.modules["playwright.sync_api"] = fake_api
        csdn_deliver.run_cli = _fake_run_cli
        csdn_deliver.preupload_images = lambda paths, **_kw: {
            "ok": True,
            "uploads": {str(Path(p).resolve()): f"https://img-blog.csdnimg.cn/{Path(p).name}" for p in paths},
            "failed": [],
        }
        csdn_deliver.ensure_playwright_browsers_path = lambda *_a, **_k: None
        csdn_deliver.ensure_supported_extension = lambda *_a, **_k: "2.0.11"
        csdn_deliver.TOKEN_FILE = tmp_path / "missing-token"
        draft_attempts.ATTEMPT_ROOT = tmp_path / "attempts"
        with contextlib.redirect_stdout(io.StringIO()):
            rc = csdn_deliver.main([
                "--project", str(tmp_path), "--cover", str(cover), "--execute", "--attach",
            ])
    finally:
        if saved["api"] is None:
            sys.modules.pop("playwright.sync_api", None)
        else:
            sys.modules["playwright.sync_api"] = saved["api"]
        if saved["mod"] is None:
            sys.modules.pop("playwright", None)
        else:
            sys.modules["playwright"] = saved["mod"]
        csdn_deliver.run_cli = saved["run"]
        csdn_deliver.preupload_images = saved["preupload"]
        csdn_deliver.ensure_playwright_browsers_path = saved["pw_path"]
        csdn_deliver.ensure_supported_extension = saved["ext"]
        csdn_deliver.TOKEN_FILE = saved["token"]
        draft_attempts.ATTEMPT_ROOT = saved["root"]

    assert rc == 2
    receipt = json.loads((tmp_path / "csdn-delivery-receipt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "DRAFT_UNVERIFIED"
    assert receipt["verified"] is False
    assert receipt["readback"] == {"ok": False, "skipped": True}
    assert receipt["published"] is False
    assert receipt["publish_authorized"] is False
    assert receipt["production_ready"] is False
    assert receipt["generated_at"]
    assert receipt["platform"] == "csdn"


@legacy_transport_unit_authority("csdn")
def test_csdn_image_preupload_blocks_before_sync(tmp_path: Path) -> None:
    import contextlib
    import io
    import json
    import types
    from contentops.platforms import draft_attempts

    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    import csdn_deliver

    cover = _make_png(tmp_path / "assets" / "cover-16x9.png")
    _make_png(tmp_path / "assets" / "fig1.png")
    (tmp_path / "brief.json").write_text(json.dumps(_valid_brief(), ensure_ascii=False), encoding="utf-8")
    (tmp_path / "article.md").write_text(_valid_body(), encoding="utf-8")

    cli_called = False

    def _must_not_run(*_a, **_k):
        nonlocal cli_called
        cli_called = True
        raise AssertionError("sync must not run when image preupload fails")

    fake_session = {"token": "tok", "ext_id": "ext", "context": None}
    saved = {
        "run": csdn_deliver.run_cli,
        "preupload": csdn_deliver.preupload_images,
        "root": draft_attempts.ATTEMPT_ROOT,
    }
    try:
        csdn_deliver.run_cli = _must_not_run
        csdn_deliver.preupload_images = lambda paths, **_kw: {
            "ok": False,
            "uploads": {},
            "failed": [{"file": str(paths[0]), "error": "TIMEOUT"}],
        }
        draft_attempts.ATTEMPT_ROOT = tmp_path / "attempts"
        with contextlib.redirect_stdout(io.StringIO()):
            rc = csdn_deliver.main(
                ["--project", str(tmp_path), "--cover", str(cover), "--execute"],
                session=fake_session,
            )
    finally:
        csdn_deliver.run_cli = saved["run"]
        csdn_deliver.preupload_images = saved["preupload"]
        draft_attempts.ATTEMPT_ROOT = saved["root"]

    assert rc == 2
    assert cli_called is False
    assert not (tmp_path / "attempts").exists()
    receipt = json.loads((tmp_path / "csdn-delivery-receipt.json").read_text(encoding="utf-8"))
    assert receipt["failed_stage"] == "image_preupload"


def test_prepare_csdn_sync_markdown_preserves_pipes_in_code_fence(tmp_path: Path) -> None:
    from contentops.platforms.csdn_delivery import prepare_csdn_sync_markdown

    md = (
        "# 标题\n\n"
        "| 维度 | 值 |\n"
        "| --- | --- |\n"
        "| 模式 | 列表 |\n\n"
        "```text\n"
        "| raw_col_a | raw_col_b |\n"
        "| --- | --- |\n"
        "| keep_me | intact |\n"
        "```\n"
    )
    out_path = prepare_csdn_sync_markdown(project_dir=tmp_path, title="标题", md_text=md)
    out = out_path.read_text(encoding="utf-8")
    assert "**维度：模式**" in out
    assert "- 值：列表" in out
    assert "| raw_col_a | raw_col_b |" in out
    assert "| keep_me | intact |" in out


if __name__ == "__main__":
    import tempfile

    for name, fn, needs_tmp in [
        ("test_valid_csdn_package_passes", test_valid_csdn_package_passes, True),
        ("test_unlabelled_fence_and_slop_and_missing_img_are_blocked", test_unlabelled_fence_and_slop_and_missing_img_are_blocked, True),
        ("test_prepare_csdn_sync_markdown_strips_duplicate_h1", test_prepare_csdn_sync_markdown_strips_duplicate_h1, True),
        ("test_prepare_csdn_sync_markdown_linearizes_tables_for_mobile", test_prepare_csdn_sync_markdown_linearizes_tables_for_mobile, True),
        ("test_prepare_csdn_sync_markdown_preserves_pipes_in_code_fence", test_prepare_csdn_sync_markdown_preserves_pipes_in_code_fence, True),
        ("test_csdn_theme_renders_preview", test_csdn_theme_renders_preview, False),
        ("test_csdn_execute_refuses_when_delivery_gate_denies", test_csdn_execute_refuses_when_delivery_gate_denies, True),
        ("test_csdn_execute_routes_through_draft_attempt_and_blocks_replay", test_csdn_execute_routes_through_draft_attempt_and_blocks_replay, True),
        ("test_csdn_attach_enforces_extension_version_gate", test_csdn_attach_enforces_extension_version_gate, True),
        ("test_csdn_blocks_legacy_x_account_and_publish_claim", test_csdn_blocks_legacy_x_account_and_publish_claim, True),
        ("test_csdn_regen_cover_gate_denied_never_imports_playwright", test_csdn_regen_cover_gate_denied_never_imports_playwright, True),
        ("test_csdn_attach_execute_marks_draft_unverified", test_csdn_attach_execute_marks_draft_unverified, True),
        ("test_csdn_image_preupload_blocks_before_sync", test_csdn_image_preupload_blocks_before_sync, True),
    ]:
        if needs_tmp:
            with tempfile.TemporaryDirectory() as td:
                fn(Path(td))
        else:
            fn()
        print(f"[ OK ] {name}")
    print("All 10 csdn_delivery tests passed.")
