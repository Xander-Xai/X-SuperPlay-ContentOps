"""Unit tests for the deterministic Markdown-to-WeChat HTML renderer."""

from __future__ import annotations

import sys
from pathlib import Path

from workflow_fixtures import legacy_transport_unit_authority  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentops.graphic.wechat_theme import _render_inline, _theme, render_markdown_to_wechat_html


def test_external_links_become_numbered_footnotes() -> None:
    md = "可以参考 [doocs/md](https://github.com/doocs/md) 和 [wenyan](https://github.com/caoliao/wenyan)。"
    out = render_markdown_to_wechat_html(md)
    assert "doocs/md[1]" in out
    assert "wenyan[2]" in out
    assert "参考资料" in out
    assert "https://github.com/doocs/md" in out
    assert "<a " not in out


def test_repeated_and_unique_footnotes_deduplicate_with_index_parity() -> None:
    md = (
        "第一段引用 [Alpha](https://example.com/a) 和 [Beta](https://example.com/b)，"
        "以及站内相对路径 [本地文档](docs/local.md)。\n\n"
        "> [!TIP] 再次引用 [Alpha别名](https://example.com/a) 和 [Gamma](https://example.com/c)。\n\n"
        "- 列表里引用 [Beta再现](https://example.com/b) 和 [Delta](https://example.com/d)\n\n"
        "| 项 | 说明 |\n|---|---|\n"
        "| 表格 | 提及 [Gamma再现](https://example.com/c) 与 [Epsilon](https://example.com/e) |\n"
    )
    out = render_markdown_to_wechat_html(md)
    assert "Alpha[1]" in out
    assert "Beta[2]" in out
    assert "Alpha别名[1]" in out
    assert "Gamma[3]" in out
    assert "Beta再现[2]" in out
    assert "Delta[4]" in out
    assert "Gamma再现[3]" in out
    assert "Epsilon[5]" in out
    assert "本地文档[" not in out
    assert "[1] Alpha: https://example.com/a" in out
    assert "[2] Beta: https://example.com/b" in out
    assert "[3] Gamma: https://example.com/c" in out
    assert "[4] Delta: https://example.com/d" in out
    assert "[5] Epsilon: https://example.com/e" in out
    assert "[6]" not in out
    assert out.count("https://example.com/a") == 1

    # Verify O(1) dict-backed footnote_index contract directly on _render_inline
    footnotes: list[tuple[str, str]] = []
    footnote_index: dict[str, int] = {}
    t = _theme("x-superplay-future-intelligence")
    rendered = _render_inline(
        "[One](https://example.org/1) [Two](https://example.org/2) [OneAgain](https://example.org/1)",
        t,
        footnotes,
        footnote_index=footnote_index,
    )
    assert "One[1]" in rendered and "Two[2]" in rendered and "OneAgain[1]" in rendered
    assert footnotes == [("One", "https://example.org/1"), ("Two", "https://example.org/2")]
    assert footnote_index == {"https://example.org/1": 1, "https://example.org/2": 2}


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


def test_gzh_brief_validates_account_pillar() -> None:
    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    import gzh_brief

    brief = gzh_brief.build_brief(account_slug="x-superplay-1024", topic="CLI 门禁", pillar="")
    assert brief["pillar"] == "AI 新物种"
    assert brief["cover_kicker"].startswith("AI 新物种")

    try:
        gzh_brief.build_brief(account_slug="x-superplay-1024", topic="CLI 门禁", pillar="不存在的栏目")
    except SystemExit as exc:
        assert "BLOCKED:" in str(exc) and "content_pillars" in str(exc)
    else:
        raise AssertionError("expected gzh_brief to refuse an undeclared pillar")


@legacy_transport_unit_authority("wechat_article")
def test_gzh_execute_refuses_when_delivery_gate_denies() -> None:
    import json
    import tempfile

    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    from contentops.platforms.delivery_gate import Decision, REFUSED
    import gzh_deliver

    calls: list[list[str]] = []

    def _deny(*_args, **_kwargs):
        return Decision("wechat_article", REFUSED, ("TEST_DENIED",))

    def _run(script, args, *, cwd):
        calls.append(list(args))
        if args and args[0] in {"probe", "publish"}:
            raise AssertionError("external write started after a denied gate")
        return 0, "{}"

    with tempfile.TemporaryDirectory() as td:
        project = Path(td)
        (project / "brief.json").write_text(
            json.dumps({"title": "门禁拒绝不应写草稿", "digest": "摘要", "account_slug": "x-superplay-future-intelligence"}),
            encoding="utf-8",
        )
        (project / "article.md").write_text("正文足够长。" * 40, encoding="utf-8")
        cover = project / "cover.png"
        cover.write_bytes(b"\x89PNG\r\n\x1a\n")
        validator = project / "validate.py"
        validator.write_text("raise SystemExit(0)\n", encoding="utf-8")
        old_validator = gzh_deliver.VALIDATOR
        old_run = gzh_deliver._run_py
        old_gate = gzh_deliver.delivery_gate.authorize_delivery
        gzh_deliver.VALIDATOR = validator
        gzh_deliver._run_py = _run
        gzh_deliver.delivery_gate.authorize_delivery = _deny
        try:
            rc = gzh_deliver.main([
                "--project", str(project),
                "--cover", str(cover),
                "--env", str(project / "wechat.env"),
                "--execute",
            ])
        finally:
            gzh_deliver.VALIDATOR = old_validator
            gzh_deliver._run_py = old_run
            gzh_deliver.delivery_gate.authorize_delivery = old_gate
        assert rc == 2
        receipt = json.loads((project / "gzh-delivery-receipt-attempt.json").read_text(encoding="utf-8"))
        assert receipt["failed_stage"] == "delivery_gate"
        assert not any(args and args[0] in {"probe", "publish"} for args in calls)


@legacy_transport_unit_authority("wechat_article")
def test_gzh_publish_claim_and_hard_limits_are_blockers_before_render() -> None:
    import json
    import tempfile

    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    import gzh_deliver

    def _never(*_args, **_kwargs):
        raise AssertionError("render/validator/probe must not run for a brief/limit blocker")

    with tempfile.TemporaryDirectory() as td:
        project = Path(td)
        base_brief = {
            "schema": "contentops.graphic-delivery-brief/v1",
            "platform": "wechat_article",
            "account_slug": "x-superplay-future-intelligence",
            "pillar": "AI 工程拆解",
            "digest": "摘要",
            "article_path": "article.md",
        }
        (project / "article.md").write_text("正文足够长。" * 40, encoding="utf-8")

        claiming = {**base_brief, "title": "声明发布授权必须被拒绝", "publish_authorized": True}
        (project / "brief.json").write_text(json.dumps(claiming, ensure_ascii=False), encoding="utf-8")
        from workflow_fixtures import approve_delivery_copy, prepare_research_and_grill
        prepare_research_and_grill(project, "x-superplay-future-intelligence")
        old_run = gzh_deliver._run_py
        gzh_deliver._run_py = _never
        try:
            rc = gzh_deliver.main(["--project", str(project), "--execute"])
            assert rc == 2
            receipt = json.loads((project / "gzh-delivery-receipt-attempt.json").read_text(encoding="utf-8"))
            assert receipt["failed_stage"] == "brief_check"
            assert any(b.startswith("PUBLISH_AUTHORIZED_CLAIM_REFUSED") for b in receipt["blockers"])

            long_title = {**base_brief, "title": "超" * 65}
            (project / "brief.json").write_text(json.dumps(long_title, ensure_ascii=False), encoding="utf-8")
            approve_delivery_copy(project)
            rc = gzh_deliver.main(["--project", str(project), "--execute"])
            assert rc == 2
            receipt = json.loads((project / "gzh-delivery-receipt-attempt.json").read_text(encoding="utf-8"))
            assert receipt["failed_stage"] == "content_limits"
            assert any(b.startswith("TITLE_OVER_HARD") for b in receipt["blockers"])

            long_body = {**base_brief, "title": "正常标题"}
            (project / "brief.json").write_text(json.dumps(long_body, ensure_ascii=False), encoding="utf-8")
            (project / "article.md").write_text("长" * 20001, encoding="utf-8")
            approve_delivery_copy(project)
            rc = gzh_deliver.main(["--project", str(project), "--execute"])
            assert rc == 2
            receipt = json.loads((project / "gzh-delivery-receipt-attempt.json").read_text(encoding="utf-8"))
            assert receipt["failed_stage"] == "content_limits"
            assert any(b.startswith("BODY_OVER_HARD") for b in receipt["blockers"])
        finally:
            gzh_deliver._run_py = old_run


@legacy_transport_unit_authority("wechat_article")
def test_gzh_attempt_precheck_runs_before_probe() -> None:
    import hashlib
    import json
    import tempfile

    if str(ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts"))
    from contentops.accounts import load_account
    from contentops.graphic.wechat_theme import render_markdown_to_wechat_html
    from contentops.platforms import wechat_draft
    import gzh_deliver

    account = "x-superplay-future-intelligence"
    appid = "wx1234567890abcdef"
    title = "预检命中不探测"
    digest = "摘要"
    article_md = "正文内容足够长。" * 40
    with tempfile.TemporaryDirectory() as td:
        project = Path(td)
        (project / "article.md").write_text(article_md, encoding="utf-8")
        (project / "brief.json").write_text(json.dumps({
            "schema": "contentops.graphic-delivery-brief/v1",
            "platform": "wechat_article",
            "account_slug": account,
            "pillar": "AI 工程拆解",
            "title": title,
            "digest": digest,
            "article_path": "article.md",
        }, ensure_ascii=False), encoding="utf-8")
        from workflow_fixtures import approve_delivery_copy, prepare_research_and_grill
        prepare_research_and_grill(project, account)
        approve_delivery_copy(project)
        cover = project / "cover.png"
        cover.write_bytes(b"\x89PNG\r\n\x1a\n")
        env = project / "wechat.env"
        env.write_text(
            f"WECHAT_1_APPID={appid}\nWECHAT_1_APPSECRET=0123456789abcdef0123456789abcdef\n",
            encoding="utf-8",
        )
        validator = project / "validate.py"
        validator.write_text("raise SystemExit(0)\n", encoding="utf-8")

        html_text = render_markdown_to_wechat_html(article_md, account_slug=account, highlights=None)
        dna = load_account(ROOT / "config" / "accounts" / f"{account}.json")
        shaped = wechat_draft.build_articles(
            {"title": title, "digest": digest, "content": html_text},
            dna, thumb_media_id="<cover-upload-id>",
        )
        marker_root = project / "attempts"
        marker = wechat_draft.attempt_path(
            marker_root, appid, dict(shaped["article"]),
            hashlib.sha256(cover.read_bytes()).hexdigest(),
        )
        marker.mkdir(parents=True)

        calls: list[list[str]] = []

        def _run(script, args, *, cwd):
            calls.append(list(args))
            if args and args[0] in {"probe", "publish"}:
                raise AssertionError("probe/publish started despite an existing attempt marker")
            return 0, "{}"

        saved = {
            "validator": gzh_deliver.VALIDATOR,
            "wrap": gzh_deliver.WRAP_PREVIEW,
            "run": gzh_deliver._run_py,
            "attempt": gzh_deliver.ATTEMPT_ROOT,
        }
        try:
            gzh_deliver.VALIDATOR = validator
            gzh_deliver.WRAP_PREVIEW = project / "missing-wrap.py"
            gzh_deliver._run_py = _run
            gzh_deliver.ATTEMPT_ROOT = marker_root
            rc = gzh_deliver.main([
                "--project", str(project),
                "--cover", str(cover),
                "--env", str(env),
                "--execute",
            ])
        finally:
            gzh_deliver.VALIDATOR = saved["validator"]
            gzh_deliver.WRAP_PREVIEW = saved["wrap"]
            gzh_deliver._run_py = saved["run"]
            gzh_deliver.ATTEMPT_ROOT = saved["attempt"]

        assert rc == 2
        receipt = json.loads((project / "gzh-delivery-receipt-attempt.json").read_text(encoding="utf-8"))
        assert receipt["failed_stage"] == "draft_attempt"
        assert receipt["attempt"]["status"] == "reconciliation_required"
        assert not any(args and args[0] in {"probe", "publish"} for args in calls)


if __name__ == "__main__":
    test_external_links_become_numbered_footnotes()
    test_repeated_and_unique_footnotes_deduplicate_with_index_parity()
    test_callout_and_table_header_have_valid_leaf_spans()
    test_gzh_brief_validates_account_pillar()
    test_gzh_execute_refuses_when_delivery_gate_denies()
    test_gzh_publish_claim_and_hard_limits_are_blockers_before_render()
    test_gzh_attempt_precheck_runs_before_probe()
    print("All wechat_theme tests passed.")
