"""Offline deterministic tests for the Weibo 1024 delivery pipeline."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

from workflow_fixtures import legacy_transport_unit_authority  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from contentops.platforms import weibo_draft  # noqa: E402
import weibo_deliver  # noqa: E402


def _make_png(path: Path, size: tuple[int, int] = (1600, 900)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color=(15, 17, 23)).save(path, format="PNG")


def _seed_project(tmp_path: Path) -> Path:
    proj = tmp_path / "weibo-sample"
    (proj / "evidence").mkdir(parents=True)
    (proj / "assets").mkdir(parents=True)

    _make_png(proj / "assets" / "cover.png", (1600, 900))
    _make_png(proj / "assets" / "diagram.png", (1600, 900))

    (proj / "evidence" / "evidence-lock.json").write_text(
        json.dumps({
            "topic": "本地 Agent 自动化内容交付实测",
            "sources": [{"id": "S1", "title": "Wechatsync Weibo Adapter", "ref": ".runtime/wechatsync-ext"}],
            "claims": [{"id": "C1", "text": "wechatsync:weibo 实际走 card.weibo.com 头条文章草稿接口", "source": "S1"}],
        }, ensure_ascii=False),
        encoding="utf-8",
    )

    article_md = "\n\n".join([
        "别再拿纯文本脚本硬怼微博接口了，先看清平台真正吃什么格式。",
        "## 1. 为什么旧配置会踩坑",
        "很多团队在多平台分发里把微博当成 140 字纯文本，但实际跑 wechatsync:weibo 时，底层调的是 `card.weibo.com/article/v5/editor`。",
        "这意味着没有 32 字以内的标题和 16:9 封面图，草稿根本立不住。",
        "![架构拆解](assets/diagram.png)",
        "## 2. 实测跑通的三道硬门禁",
        "第一道门禁卡死证据来源，没有 `evidence-lock.json` 直接阻断。",
        "第二道门禁卡死每段不超过 180 字，手机端刷长文不会糊成一堵墙。",
        "第三道门禁在推送后用 Playwright 回读后台草稿箱，截图核对标题和正文。",
        "把这套脚本拉下来跑一遍 preflight，比盲猜接口省一半时间。",
    ])
    (proj / "article.md").write_text(article_md, encoding="utf-8")

    (proj / "weibo-post.json").write_text(
        json.dumps({
            "content_id": "20261220-wb-001",
            "account_slug": "x-superplay-1024",
            "title": "别再拿纯文本硬怼微博了：1024实测头条草稿全链路",
            "lead": "以为微博只能发短帖？拆开适配器源码才发现它要16:9封面和HTML富文本。",
            "feed_post": "拆完多平台同步源码才发现坑在哪：微博适配器走的其实是头条文章草稿，缺封面和HTML结构直接废。\n\n把预研证据、去AI味门禁和Playwright回读全串成了一条命令👇\n#AI开发# #程序员日常#",
            "article_path": "article.md",
            "cover": "assets/cover.png",
            "images": [{"path": "assets/diagram.png", "alt": "架构拆解"}],
            "red_team": ["核对 wechatsync:weibo 实际接口为 card.weibo.com"],
        }, ensure_ascii=False),
        encoding="utf-8",
    )
    return proj


def test_valid_weibo_project_packs_cleanly(tmp_path: Path) -> None:
    proj = _seed_project(tmp_path)
    post = weibo_draft.load_weibo_project(proj)
    val = weibo_draft.validate_weibo_post(post, proj)
    assert val.ok, val.as_dict()
    rc = weibo_deliver.main(["pack", "--project", str(proj)])
    assert rc == 0
    assert (proj / "deliveries" / "20261220-wb-001" / "weibo-article.html").is_file()
    assert (proj / "deliveries" / "20261220-wb-001" / "preview-weibo.html").is_file()


def test_weibo_account_scope_and_brand(tmp_path: Path) -> None:
    proj = _seed_project(tmp_path)
    path = proj / "weibo-post.json"
    post = json.loads(path.read_text(encoding="utf-8"))
    for slug, expected in [("x-superplay-english", 2), ("x-superplay-future-intelligence", 0)]:
        post["account_slug"] = slug
        path.write_text(json.dumps(post), encoding="utf-8")
        assert weibo_deliver.main(["pack", "--project", str(proj)]) == expected
    preview = proj / "deliveries" / "20261220-wb-001" / "preview-weibo.html"
    assert "X超玩·未来智能" in preview.read_text(encoding="utf-8")


def test_ai_cliche_and_missing_evidence_are_blocked(tmp_path: Path) -> None:
    proj = _seed_project(tmp_path)
    (proj / "evidence" / "evidence-lock.json").unlink()
    md = (proj / "article.md").read_text(encoding="utf-8")
    (proj / "article.md").write_text("综上所述，随着人工智能的飞速发展，我们要赋能生态位。\n\n" + md, encoding="utf-8")

    post = weibo_draft.load_weibo_project(proj)
    val = weibo_draft.validate_weibo_post(post, proj)
    codes = {b.code for b in val.blockers}
    warn_codes = {w.code for w in val.warnings}
    assert not val.ok
    assert "EVIDENCE_MISSING" in codes
    assert "AI_CLICHE_DETECTED" in warn_codes


def test_bad_cover_aspect_and_missing_hashtags_blocked(tmp_path: Path) -> None:
    proj = _seed_project(tmp_path)
    _make_png(proj / "assets" / "cover.png", (1000, 1000))  # 1:1 instead of 16:9
    post_file = proj / "weibo-post.json"
    data = json.loads(post_file.read_text(encoding="utf-8"))
    data["feed_post"] = "没有话题标签的导流文案"
    post_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    val = weibo_draft.validate_weibo_post(weibo_draft.load_weibo_project(proj), proj)
    codes = {b.code for b in val.blockers}
    assert "COVER_BAD_ASPECT" in codes
    assert "HASHTAGS_MISSING" in codes


def test_readback_check_rejects_login_redirect() -> None:
    res = weibo_draft.readback_check(
        "测试标题",
        {"url": "https://weibo.com/login.php", "is_login_page": True, "title": "微博登录", "body_len": 50},
    )
    assert not res["ok"]

    ok_res = weibo_draft.readback_check(
        "别再拿纯文本硬怼微博了：1024实测",
        {"url": "https://card.weibo.com/article/v5/editor#/draft/123", "is_login_page": False,
         "title": "别再拿纯文本硬怼微博了：1024实测", "body_len": 800, "has_cover": True, "img_count": 2},
    )
    assert ok_res["ok"]


@legacy_transport_unit_authority("weibo")
def test_weibo_execute_refuses_when_delivery_gate_denies(tmp_path: Path) -> None:
    from contentops.platforms.delivery_gate import Decision, REFUSED

    proj = _seed_project(tmp_path)

    def _deny(*_args, **_kwargs):
        return Decision("weibo", REFUSED, ("TEST_DENIED",))

    old = weibo_deliver.delivery_gate.authorize_delivery
    weibo_deliver.delivery_gate.authorize_delivery = _deny
    try:
        rc = weibo_deliver.main(["publish", "--project", str(proj), "--execute"])
    finally:
        weibo_deliver.delivery_gate.authorize_delivery = old
    assert rc == 2


@legacy_transport_unit_authority("weibo")
def test_weibo_execute_routes_through_draft_attempt_and_blocks_replay(tmp_path: Path) -> None:
    import contextlib
    import io
    import types
    from contentops.platforms import draft_attempts

    proj = _seed_project(tmp_path)
    sync_calls: list[list[str]] = []

    class _Sync:
        def __enter__(self):
            return object()

        def __exit__(self, *_exc):
            return False

    fake_api = types.ModuleType("playwright.sync_api")
    fake_api.sync_playwright = lambda: _Sync()

    @contextlib.contextmanager
    def _fake_bridge(_pw, open_url="", profile_dir=None):
        yield {"token": "t", "context": object()}

    def _fake_run_cli(args, *, timeout_ms=0, token=""):
        if args[:1] == ["auth"]:
            return {"returncode": 0, "stdout": "已登录 weibo", "stderr": "", "bridge_connected": True}
        sync_calls.append(list(args))
        return {"returncode": 1, "stdout": "✗ weibo\n推送失败\n", "stderr": "", "bridge_connected": True}

    saved = {
        "api": sys.modules.get("playwright.sync_api"),
        "mod": sys.modules.get("playwright"),
        "bridge": weibo_deliver.wcs_bridge.bridge_session,
        "run": weibo_deliver.wcs_bridge.run_cli,
        "preupload": weibo_deliver.wcs_bridge.preupload_images,
        "root": draft_attempts.ATTEMPT_ROOT,
    }
    try:
        sys.modules["playwright"] = types.ModuleType("playwright")
        sys.modules["playwright.sync_api"] = fake_api
        weibo_deliver.wcs_bridge.bridge_session = _fake_bridge
        weibo_deliver.wcs_bridge.run_cli = _fake_run_cli
        weibo_deliver.wcs_bridge.preupload_images = lambda paths, **_kw: {
            "ok": True,
            "uploads": {str(Path(p).resolve()): "https://wx1.sinaimg.cn/large/test-cover.jpg" for p in paths},
            "failed": [],
        }
        draft_attempts.ATTEMPT_ROOT = tmp_path / "attempts"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            first_rc = weibo_deliver.main(["publish", "--project", str(proj), "--execute"])
        first = json.loads(buf.getvalue())
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            second_rc = weibo_deliver.main(["publish", "--project", str(proj), "--execute"])
        second = json.loads(buf.getvalue())
    finally:
        if saved["api"] is None:
            sys.modules.pop("playwright.sync_api", None)
        else:
            sys.modules["playwright.sync_api"] = saved["api"]
        if saved["mod"] is None:
            sys.modules.pop("playwright", None)
        else:
            sys.modules["playwright"] = saved["mod"]
        weibo_deliver.wcs_bridge.bridge_session = saved["bridge"]
        weibo_deliver.wcs_bridge.run_cli = saved["run"]
        weibo_deliver.wcs_bridge.preupload_images = saved["preupload"]
        draft_attempts.ATTEMPT_ROOT = saved["root"]

    assert first_rc == 2, first_rc
    assert first["ok"] is False
    assert first["reason"] == "DRAFT_ATTEMPT_BLOCKED"
    assert first["attempt"]["status"] == "unknown_outcome", first["attempt"]
    assert second_rc == 2, second_rc
    assert second["attempt"]["status"] == "reconciliation_required", second["attempt"]
    assert len(sync_calls) == 1, sync_calls
    assert "https://wx1.sinaimg.cn/large/test-cover.jpg" in sync_calls[0]
    assert any((tmp_path / "attempts").iterdir())


def test_weibo_top_level_cli_and_brief_json_input(tmp_path: Path) -> None:
    import contextlib
    import io
    from contentops.platforms import graphic_brief

    proj = _seed_project(tmp_path)
    data = json.loads((proj / "weibo-post.json").read_text(encoding="utf-8"))
    brief = graphic_brief.weibo_post_to_brief(data)
    brief["schema"] = graphic_brief.DELIVERY_BRIEF_SCHEMA
    brief["platform"] = "weibo"
    (proj / "weibo-post.json").unlink()
    (proj / "brief.json").write_text(json.dumps(brief, ensure_ascii=False), encoding="utf-8")
    from workflow_fixtures import approve_delivery_copy, prepare_research_and_grill
    prepare_research_and_grill(proj, "x-superplay-1024")
    approve_delivery_copy(proj)

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = weibo_deliver.main(["--project", str(proj)])
    assert rc == 0, buf.getvalue()
    payload = json.loads(buf.getvalue())
    assert payload["status"] == "DRY_RUN_READY"
    assert payload["platform"] == "weibo"
    assert payload["published"] is False
    assert (proj / "deliveries" / "20261220-wb-001" / "weibo-article.html").is_file()
    assert (proj / "deliveries" / "20261220-wb-001" / "preview-weibo.html").is_file()

    # Both files present and disagreeing -> AMBIGUOUS_PROJECT_INPUT, receipt written.
    disagreeing = dict(data, title="另一个不同的标题")
    (proj / "weibo-post.json").write_text(json.dumps(disagreeing, ensure_ascii=False), encoding="utf-8")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = weibo_deliver.main(["--project", str(proj)])
    assert rc == 2
    payload = json.loads(buf.getvalue())
    assert payload["status"] == "BLOCKED"
    assert payload["reason"] == "AMBIGUOUS_PROJECT_INPUT"
    receipt = json.loads((proj / "receipts" / "weibo-delivery-receipt-attempt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "BLOCKED"
    assert receipt["published"] is False


@legacy_transport_unit_authority("weibo")
def test_weibo_failure_paths_write_blocked_receipts(tmp_path: Path) -> None:
    import contextlib
    import io

    proj = _seed_project(tmp_path)
    post_file = proj / "weibo-post.json"
    post = json.loads(post_file.read_text(encoding="utf-8"))
    post["publish_authorized"] = True
    post_file.write_text(json.dumps(post, ensure_ascii=False), encoding="utf-8")

    with contextlib.redirect_stdout(io.StringIO()):
        rc = weibo_deliver.main(["publish", "--project", str(proj), "--execute"])
    assert rc == 2
    receipt = json.loads((proj / "receipts" / "weibo-delivery-receipt-attempt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "BLOCKED"
    assert receipt["reason"] == "PACK_GATES_BLOCKED"
    assert receipt["published"] is False
    assert receipt["publish_authorized"] is False
    assert receipt["production_ready"] is False
    assert receipt["generated_at"]
    assert receipt["platform"] == "weibo"
    assert any(b.startswith("PUBLISH_AUTHORIZED_CLAIM_REFUSED") for b in receipt["blockers"])

    # Validation failure (missing evidence lock) also writes a blocked receipt.
    other = _seed_project(tmp_path / "other")
    (other / "evidence" / "evidence-lock.json").unlink()
    with contextlib.redirect_stdout(io.StringIO()):
        rc = weibo_deliver.main(["publish", "--project", str(other), "--execute"])
    assert rc == 2
    receipt = json.loads((other / "receipts" / "weibo-delivery-receipt-attempt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "BLOCKED"
    assert receipt["reason"] == "PACK_GATES_BLOCKED"
    assert any("EVIDENCE_MISSING" in b for b in receipt["blockers"])


@legacy_transport_unit_authority("weibo")
def test_weibo_not_logged_in_writes_blocked_receipt(tmp_path: Path) -> None:
    import contextlib
    import io
    import types
    from contentops.platforms import draft_attempts

    proj = _seed_project(tmp_path)

    class _Sync:
        def __enter__(self):
            return object()

        def __exit__(self, *_exc):
            return False

    fake_api = types.ModuleType("playwright.sync_api")
    fake_api.sync_playwright = lambda: _Sync()

    @contextlib.contextmanager
    def _fake_bridge(_pw, open_url="", profile_dir=None):
        yield {"token": "t", "context": object()}

    def _fake_run_cli(args, *, timeout_ms=0, token=""):
        if args[:1] == ["auth"]:
            return {"returncode": 0, "stdout": "未登录 weibo", "stderr": "", "bridge_connected": True}
        raise AssertionError("sync must not run when logged out")

    saved = {
        "api": sys.modules.get("playwright.sync_api"),
        "mod": sys.modules.get("playwright"),
        "bridge": weibo_deliver.wcs_bridge.bridge_session,
        "run": weibo_deliver.wcs_bridge.run_cli,
        "root": draft_attempts.ATTEMPT_ROOT,
    }
    try:
        sys.modules["playwright"] = types.ModuleType("playwright")
        sys.modules["playwright.sync_api"] = fake_api
        weibo_deliver.wcs_bridge.bridge_session = _fake_bridge
        weibo_deliver.wcs_bridge.run_cli = _fake_run_cli
        draft_attempts.ATTEMPT_ROOT = tmp_path / "attempts"
        with contextlib.redirect_stdout(io.StringIO()):
            rc = weibo_deliver.main(["publish", "--project", str(proj), "--execute"])
    finally:
        if saved["api"] is None:
            sys.modules.pop("playwright.sync_api", None)
        else:
            sys.modules["playwright.sync_api"] = saved["api"]
        if saved["mod"] is None:
            sys.modules.pop("playwright", None)
        else:
            sys.modules["playwright"] = saved["mod"]
        weibo_deliver.wcs_bridge.bridge_session = saved["bridge"]
        weibo_deliver.wcs_bridge.run_cli = saved["run"]
        draft_attempts.ATTEMPT_ROOT = saved["root"]

    assert rc == 2
    receipt = json.loads((proj / "receipts" / "weibo-delivery-receipt-attempt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "BLOCKED"
    assert receipt["reason"] == "WEIBO_NOT_LOGGED_IN"
    assert receipt["published"] is False
    assert receipt["publish_authorized"] is False
    assert receipt["production_ready"] is False


def test_weibo_html_renders_headings_tables_code_and_inline_code(tmp_path: Path) -> None:
    project = tmp_path / "weibo-html"
    project.mkdir()
    post = {
        "title": "完整渲染",
        "_article_markdown": (
            "# 一级标题\n\n"
            "调用 `create_deep_agent()`。\n\n"
            "| 能力 | 结果 |\n| --- | --- |\n| 规划 | 可追踪 |\n\n"
            "```python\nprint('<unsafe>')\n```"
        ),
    }

    rendered = weibo_draft.render_weibo_html(post, project)

    assert "<h1>一级标题</h1>" in rendered
    assert "<code>create_deep_agent()</code>" in rendered
    assert "<table>" in rendered and "<th>能力</th>" in rendered
    assert "<pre><code class=\"language-python\">" in rendered
    assert "print(&#x27;&lt;unsafe&gt;&#x27;)" in rendered


def test_weibo_inline_image_upload_rewrites_only_known_local_sources(tmp_path: Path) -> None:
    asset = tmp_path / "diagram.png"
    source = asset.resolve()
    rendered = f'<figure><img src="{source}" alt="diagram" /></figure>'

    uploaded = weibo_deliver._replace_uploaded_inline_image_urls(
        rendered,
        [asset],
        {str(source): "https://wx1.sinaimg.cn/large/diagram.png"},
    )

    assert 'src="https://wx1.sinaimg.cn/large/diagram.png"' in uploaded
    assert str(source) not in uploaded


def test_weibo_collects_markdown_images_not_listed_in_brief(tmp_path: Path) -> None:
    brief_img = tmp_path / "assets" / "listed.png"
    md_only_img = tmp_path / "assets" / "md-only.png"
    _make_png(brief_img, (800, 600))
    _make_png(md_only_img, (800, 600))
    post = {
        "images": [{"path": "assets/listed.png", "alt": "listed"}],
        "_article_markdown": (
            "![listed](assets/listed.png)\n\n"
            "![extra](assets/md-only.png)\n\n"
            "```md\n![code-example](assets/ignored.png)\n```\n"
        ),
    }

    collected = weibo_deliver._collect_weibo_assets(post, tmp_path)
    assert collected == [brief_img.resolve(), md_only_img.resolve()]


if __name__ == "__main__":
    import tempfile

    for name, fn, needs_tmp in [
        ("test_valid_weibo_project_packs_cleanly", test_valid_weibo_project_packs_cleanly, True),
        ("test_weibo_account_scope_and_brand", test_weibo_account_scope_and_brand, True),
        ("test_ai_cliche_and_missing_evidence_are_blocked", test_ai_cliche_and_missing_evidence_are_blocked, True),
        ("test_bad_cover_aspect_and_missing_hashtags_blocked", test_bad_cover_aspect_and_missing_hashtags_blocked, True),
        ("test_readback_check_rejects_login_redirect", test_readback_check_rejects_login_redirect, False),
        ("test_weibo_execute_refuses_when_delivery_gate_denies", test_weibo_execute_refuses_when_delivery_gate_denies, True),
        ("test_weibo_execute_routes_through_draft_attempt_and_blocks_replay", test_weibo_execute_routes_through_draft_attempt_and_blocks_replay, True),
        ("test_weibo_top_level_cli_and_brief_json_input", test_weibo_top_level_cli_and_brief_json_input, True),
        ("test_weibo_failure_paths_write_blocked_receipts", test_weibo_failure_paths_write_blocked_receipts, True),
        ("test_weibo_not_logged_in_writes_blocked_receipt", test_weibo_not_logged_in_writes_blocked_receipt, True),
        ("test_weibo_html_renders_headings_tables_code_and_inline_code", test_weibo_html_renders_headings_tables_code_and_inline_code, True),
        ("test_weibo_inline_image_upload_rewrites_only_known_local_sources", test_weibo_inline_image_upload_rewrites_only_known_local_sources, True),
        ("test_weibo_collects_markdown_images_not_listed_in_brief", test_weibo_collects_markdown_images_not_listed_in_brief, True),
    ]:
        if needs_tmp:
            with tempfile.TemporaryDirectory() as td:
                fn(Path(td))
        else:
            fn()
        print(f"[ OK ] {name}")
    print("All 13 weibo_deliver tests passed.")
