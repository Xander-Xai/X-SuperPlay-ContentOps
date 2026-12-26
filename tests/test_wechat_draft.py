#!/usr/bin/env python3
"""Offline tests for the WeChat draft shaping, preflight and read-back check.

Nothing here talks to WeChat: no token, no upload, no credential. What is pinned
is the part that used to live only in an operator script outside the repository —
which title, whose byline, what the digest is capped at, and what counts as proof
that a draft exists.

Run: python tests/test_wechat_draft.py
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Callable, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.accounts import load_account  # noqa: E402
from contentops.platforms import wechat_draft  # noqa: E402

# The transport script shares a filename with the library module; load it by
# path so the script-level diagnostics are tested without shadowing the library.
_SCRIPT_SPEC = importlib.util.spec_from_file_location(
    "wechat_draft_script", ROOT / "scripts" / "wechat_draft.py")
assert _SCRIPT_SPEC and _SCRIPT_SPEC.loader
wechat_draft_script = importlib.util.module_from_spec(_SCRIPT_SPEC)
_SCRIPT_SPEC.loader.exec_module(wechat_draft_script)

DNA = load_account(ROOT / "config" / "accounts" / "x-superplay-future-intelligence.json")

ARTICLE = {
    "title": "接管 Easel 宿主，先接管它的边界",
    "content": "<p>接管宿主不是把上游工作台直接暴露出去。</p><p>ADR-016 把宿主限定为回环、只读入口。</p>",
    "digest": "",
    "source_url": "",
}


def test_byline_comes_from_the_account_dna() -> None:
    shaped = wechat_draft.build_articles(ARTICLE, DNA, thumb_media_id="mid")
    assert shaped["article"]["author"] == DNA["account"], shaped["article"]["author"]
    assert shaped["article"]["author"] != ""


def test_long_title_is_shortened_and_the_original_is_kept() -> None:
    long_title = dict(ARTICLE, title="超" * 80)
    shaped = wechat_draft.build_articles(long_title, DNA, thumb_media_id="mid")
    assert len(shaped["article"]["title"]) <= 64, len(shaped["article"]["title"])
    assert shaped["article"]["title_original"] == "超" * 80
    assert "TITLE_TRUNCATED" in [i["code"] for i in shaped["issues"]]


def test_digest_is_derived_when_absent_and_capped() -> None:
    shaped = wechat_draft.build_articles(
        dict(ARTICLE, content="<p>" + "内容描述。" * 40 + "</p>"), DNA, thumb_media_id="mid",
    )
    digest = shaped["article"]["digest"]
    assert 0 < len(digest) <= 120, len(digest)
    assert "<" not in digest, digest  # never ship HTML tags into the summary


def test_missing_cover_blocks_before_anything_is_sent() -> None:
    shaped = wechat_draft.build_articles(ARTICLE, DNA, thumb_media_id="")
    assert shaped["state"] == "BLOCKED"
    assert "COVER_REQUIRED" in [i["code"] for i in shaped["issues"]]


def test_empty_body_blocks() -> None:
    shaped = wechat_draft.build_articles(dict(ARTICLE, content="   "), DNA, thumb_media_id="mid")
    assert shaped["state"] == "BLOCKED"
    assert "CONTENT_EMPTY" in [i["code"] for i in shaped["issues"]]


def test_ready_state_needs_a_cover_and_a_body() -> None:
    shaped = wechat_draft.build_articles(ARTICLE, DNA, thumb_media_id="mid")
    assert shaped["state"] == "READY_FOR_DRAFT"
    assert shaped["content_digest"]


def test_preflight_reports_shape_without_echoing_secrets() -> None:
    secret = "0123456789abcdef0123456789abcdef"
    result = wechat_draft.preflight({"WECHAT_1_APPID": "wx1234567890abcdef", "WECHAT_1_APPSECRET": secret})
    assert result["ok"] is True, result
    assert result["secrets_echoed"] is False
    assert secret not in json.dumps(result), "preflight echoed the secret"


def test_preflight_refuses_placeholders_and_short_values() -> None:
    assert wechat_draft.preflight({})["ok"] is False
    assert wechat_draft.preflight(
        {"WECHAT_1_APPID": "your_appid", "WECHAT_1_APPSECRET": "changeme"}
    )["ok"] is False
    assert wechat_draft.preflight(
        {"WECHAT_1_APPID": "wx1234567890abcdef", "WECHAT_1_APPSECRET": "short"}
    )["ok"] is False


def test_preflight_will_not_pretend_to_know_the_ip_whitelist() -> None:
    result = wechat_draft.preflight(
        {"WECHAT_1_APPID": "wx1234567890abcdef", "WECHAT_1_APPSECRET": "0" * 32}
    )
    assert result["ip_whitelist"] == "UNKNOWN"
    assert "40164" in result["ip_whitelist_note"]


def test_plan_uploads_the_cover_before_creating_the_draft() -> None:
    calls = [step["call"] for step in wechat_draft.plan(cover_to_upload=True)]
    assert calls == ["token", "material_add_image", "draft_add", "draft_get"], calls
    # A draft cannot reference a media id that was never uploaded, so skipping the
    # upload is only correct when the caller already has one.
    no_cover = [step["call"] for step in wechat_draft.plan(cover_to_upload=False)]
    assert "material_add_image" not in no_cover, no_cover


def test_readback_passes_when_wechat_returns_what_was_asked() -> None:
    shaped = wechat_draft.build_articles(ARTICLE, DNA, thumb_media_id="mid")
    result = wechat_draft.readback_check(shaped["article"], shaped["article"])
    assert result["ok"] is True, result["issues"]


def test_readback_detects_a_rewritten_title() -> None:
    shaped = wechat_draft.build_articles(ARTICLE, DNA, thumb_media_id="mid")
    fetched = dict(shaped["article"], title="微信改过的标题")
    result = wechat_draft.readback_check(shaped["article"], fetched)
    assert result["ok"] is False
    assert "TITLE_MISMATCH" in [i["code"] for i in result["issues"]]


def test_readback_detects_dropped_content() -> None:
    shaped = wechat_draft.build_articles(ARTICLE, DNA, thumb_media_id="mid")
    fetched = dict(shaped["article"], content="<p>只剩一段。</p>")
    result = wechat_draft.readback_check(shaped["article"], fetched)
    assert "CONTENT_MISMATCH" in [i["code"] for i in result["issues"]]


def test_formatting_only_differences_are_not_a_mismatch() -> None:
    shaped = wechat_draft.build_articles(ARTICLE, DNA, thumb_media_id="mid")
    respaced = dict(shaped["article"], content=shaped["article"]["content"].replace("><", ">\n  <"))
    assert wechat_draft.readback_check(shaped["article"], respaced)["ok"] is True


def test_readback_refuses_an_empty_response() -> None:
    shaped = wechat_draft.build_articles(ARTICLE, DNA, thumb_media_id="mid")
    assert wechat_draft.readback_check(shaped["article"], {})["ok"] is False


def test_ip_hint_extracts_the_ip_wechat_actually_saw() -> None:
    # Real 2026-11-25 shape: WeChat's own body named .82 while local curl said .109.
    text = "WeChatAPIError: 40164 invalid ip, not in whitelist: 38.107.237.82"
    assert wechat_draft_script.extract_wechat_ip_hint(text) == "38.107.237.82"


def test_ip_hint_normalizes_and_accepts_ipv6() -> None:
    assert wechat_draft_script.extract_wechat_ip_hint(
        "40164 invalid ip, not in whitelist 2001:0db8:0000:0000:0000:0000:0000:0001"
    ) == "2001:db8::1"


def test_ip_hint_fails_closed_without_whitelist_context() -> None:
    # A 40164 with no whitelist wording, or an unrelated IP, must not be guessed.
    assert wechat_draft_script.extract_wechat_ip_hint("WECHAT_CALL_FAILED: 40164") is None
    assert wechat_draft_script.extract_wechat_ip_hint(
        "40001 invalid ip 1.2.3.4") is None  # wrong error code
    assert wechat_draft_script.extract_wechat_ip_hint(
        "40164 invalid ip, not in whitelist: 999.999.999.999") is None


def test_wechat_error_surfaces_the_hint_but_never_guesses() -> None:
    err = RuntimeError("40164 invalid ip, not in whitelist: 38.107.237.82")
    message = wechat_draft_script._wechat_error(err)
    assert "38.107.237.82" in message
    assert "本地 curl" in message
    plain = wechat_draft_script._wechat_error(RuntimeError("40164 invalid ip"))
    assert "38." not in plain and "微信看到的出口 IP" not in plain


def test_build_articles_accepts_delivery_body_field() -> None:
    dna = {"account": "X-SuperPlay-1024"}
    shaped = wechat_draft.build_articles(
        {"title": "测试标题", "body": "<p>来自 06_delivery 的正文</p>"},
        dna,
        thumb_media_id="thumb-123",
    )
    assert shaped["state"] == "READY_FOR_DRAFT"
    assert shaped["article"]["content"] == "<p>来自 06_delivery 的正文</p>"


def test_extract_and_rewrite_inline_local_images() -> None:
    html = (
        '<p><img src="images/fig1.png" alt="a">'
        '<img src="https://mmbiz.qpic.cn/existing.png">'
        '<img src="images/fig1.png" alt="dup">'
        '<img src="data:image/png;base64,AAA"></p>'
    )
    refs = wechat_draft.extract_local_image_refs(html)
    assert refs == ["images/fig1.png"]
    rewritten = wechat_draft.rewrite_image_urls(html, {"images/fig1.png": "https://mmbiz.qpic.cn/uploaded1.png"})
    assert rewritten.count("https://mmbiz.qpic.cn/uploaded1.png") == 2
    assert "https://mmbiz.qpic.cn/existing.png" in rewritten
    assert "data:image/png;base64,AAA" in rewritten


def test_official_cdn_url_normalises_http_and_refuses_other_hosts() -> None:
    assert wechat_draft.normalise_cdn_url("http://mmbiz.qpic.cn/a.png") == "https://mmbiz.qpic.cn/a.png"
    assert wechat_draft.normalise_cdn_url("https://mmbiz.qpic.cn/a.png") == "https://mmbiz.qpic.cn/a.png"
    assert wechat_draft.normalise_cdn_url("") == ""
    for value in (
        "https://example.invalid/a.png",
        "http://mmbiz.qpic.cn.evil.invalid/a.png",
        "https://user@mmbiz.qpic.cn/a.png",
        "https://mmbiz.qpic.cn:444/a.png",
        "https://mmbiz.qpic.cn/a b.png",
        "https://[malformed/a.png",
    ):
        try:
            wechat_draft.normalise_cdn_url(value)
        except ValueError as exc:
            assert str(exc) == "FORMAL_DRAFT_UPLOAD_URL_INVALID"
        else:
            raise AssertionError(f"expected refusal for {value!r}")


def test_over_hard_title_and_body_are_blockers_not_silent_truncation() -> None:
    long_title = wechat_draft.build_articles(dict(ARTICLE, title="超" * 65), DNA, thumb_media_id="mid")
    assert long_title["state"] == "BLOCKED"
    blockers = [i["code"] for i in long_title["issues"] if i["severity"] == "blocker"]
    assert "TITLE_OVER_HARD_LIMIT" in blockers, long_title["issues"]
    long_body = wechat_draft.build_articles(
        dict(ARTICLE, content="<p>" + "文" * 20001 + "</p>"), DNA, thumb_media_id="mid")
    assert long_body["state"] == "BLOCKED"
    blockers = [i["code"] for i in long_body["issues"] if i["severity"] == "blocker"]
    assert "BODY_OVER_HARD_LIMIT" in blockers, long_body["issues"]


def test_readback_handles_wechat_cdn_img_rewrite() -> None:
    sent = {
        "title": "标题",
        "digest": "摘要",
        "content": '<p><img src="http://mmbiz.qpic.cn/mmbiz_png/abc/0?from=appmsg" style="max-width:100%;"></p>',
    }
    fetched = {
        "title": "标题",
        "digest": "摘要",
        "content": '<p><img data-src="https://mmbiz.qpic.cn/mmbiz_png/abc/640?from=appmsg" style="max-width:100%;"></p>',
    }
    check = wechat_draft.readback_check(sent, fetched)
    assert check["ok"], check


def test_preflight_routes_1024_to_slot_2() -> None:
    keys = wechat_draft.credential_keys_for("x-superplay-1024")
    assert keys == ("WECHAT_2_APPID", "WECHAT_2_APPSECRET")
    missing = wechat_draft.preflight({}, account_slug="x-superplay-1024")
    assert not missing["ok"]
    assert any("WECHAT_2_APPID" in c["detail"] for c in missing["checks"])


def test_public_publish_and_probe_without_execute_stop_before_io() -> None:
    from unittest.mock import patch

    script = wechat_draft_script
    with patch.object(script, "_emit") as emit, patch.object(
        script, "_parse_env", side_effect=AssertionError("no credentials")
    ), patch.object(script, "_import_client", side_effect=AssertionError("no client")):
        assert script.main(["publish", "--execute", "--article", "absent.json"]) == 2
        assert emit.call_args.args[0]["reason"].startswith("DEPRECATED_ENTRY_POINT")
        assert script.main(["probe", "--account", "x-superplay-1024"]) == 2
        assert emit.call_args.args[0]["reason"] == "PROBE_REQUIRES_EXECUTE"


def test_internal_transport_rechecks_current_authority_and_exact_project_html() -> None:
    import tempfile
    from unittest.mock import patch
    from contentops.graphic.wechat_theme import render_markdown_to_wechat_html
    from contentops.platforms import graphic_brief
    from PIL import Image

    script = wechat_draft_script
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp).resolve()
        slug = "x-superplay-future-intelligence"
        brief = {"platform": "wechat_article", "account_slug": slug, "title": "Fixture title"}
        (project / "brief.json").write_text(json.dumps(brief), encoding="utf-8")
        body = "This is a synthetic project review. No external interaction."
        (project / "article.md").write_text(body, encoding="utf-8")
        (project / "article.json").write_text(json.dumps({
            "account_slug": slug, "title": "Fixture title", "digest": "",
            "publish_authorized": False}), encoding="utf-8")
        html = project / "article.html"
        html.write_text(render_markdown_to_wechat_html(body, account_slug=slug), encoding="utf-8")
        cover = project / "cover.png"
        Image.new("RGB", (100, 50), "navy").save(cover)
        argv = ["publish", "--article", str(project / "article.json"), "--html", str(html),
                "--cover", str(cover), "--out", str(project / "publish-receipt.json"), "--execute"]
        seen = []

        def authority(platform, resolved):
            seen.append((platform, resolved))

        with patch.object(script.delivery_gate, "require_formal_draft", side_effect=authority, create=True), patch.object(
            script.delivery_gate, "require_transport_file", side_effect=lambda _p, path, **_kw: path, create=True
        ) as files, patch.object(script.delivery_gate, "require_cover_file",
                                 side_effect=lambda _p, path: path, create=True), patch.object(
            graphic_brief, "image_review_evidence", return_value={"ok": True}
        ), patch.object(script, "_parse_env", side_effect=AssertionError("unexpected credential read")), patch.object(
            script, "_import_client", side_effect=AssertionError("no client")
        ), patch.object(script, "_emit") as emit:
            html.write_text("<p>unreviewed replacement</p>", encoding="utf-8")
            assert script._run_transport(argv, delivery=True) == 2
            assert emit.call_args.args[0]["reason"] == "CURRENT_PROJECT_AUTHORITY_REQUIRED"
            assert seen == [("wechat_article", project)]
            assert files.call_args_list[0].args == ("wechat_article", project / "article.md")
            assert files.call_args_list[0].kwargs == {"source": True}
            assert [call.args[1] for call in files.call_args_list] == [
                project / "article.md", project / "article.json", html]
        with patch.object(script.delivery_gate, "require_formal_draft", side_effect=RuntimeError("no authority"), create=True), patch.object(
            script, "_parse_env", side_effect=AssertionError("no credentials")
        ), patch.object(script, "_import_client", side_effect=AssertionError("no client")), patch.object(script, "_emit"):
            assert script._run_transport(argv, delivery=True) == 2


def test_official_publish_never_replays_after_ambiguous_add_or_failed_get() -> None:
    import json
    import tempfile
    from types import SimpleNamespace
    from unittest.mock import patch

    script = wechat_draft_script
    for fail_at in ("add", "get", "success"):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            article, cover = root / "article.json", root / "cover.png"
            html = root / "article.html"
            html.write_text("<p>body</p>", encoding="utf-8")
            article.write_text(json.dumps({"title": "test", "content": "<p>body</p>"}), encoding="utf-8")
            cover.write_bytes(b"synthetic local bytes")
            calls = []
            sent = []

            def add(**kwargs):
                calls.append("add")
                sent.extend(kwargs["articles"])
                if fail_at == "add":
                    raise TimeoutError("fake add reply lost")
                return {"media_id": "draft-id"}

            def get(_media_id):
                calls.append("get")
                if fail_at == "get":
                    raise TimeoutError("fake get timeout")
                return {"news_item": sent}

            def material(**kwargs):
                calls.append("material")
                assert kwargs["media_file"].read() == cover.read_bytes()
                return {"media_id": "cover-id"}

            credentials = []

            def client(*_args, **kwargs):
                assert kwargs == {"timeout": 30, "auto_retry": False}
                credentials.append(_args)
                calls.append("client")
                return SimpleNamespace(draft=SimpleNamespace(add=add, get=get),
                                       material=SimpleNamespace(add=material))

            env = {"WECHAT_1_APPID": "synthetic-app", "WECHAT_1_APPSECRET": "synthetic"}
            args = ["publish", "--article", str(article), "--html", str(html),
                    "--cover", str(cover), "--env", "fake"]
            with patch.object(script, "_configure_stdio"), patch.object(script, "_parse_env", return_value=env), (
                patch.object(script, "_load_account", return_value={"account": "synthetic"})
            ), patch.object(script.wechat_draft, "preflight", return_value={"ok": True}), (
                patch.object(script, "_import_client", return_value=client)
            ), patch.object(script, "ATTEMPT_ROOT", root / "attempts"), patch.object(script, "_emit"), patch.object(
                script, "_validate_project_inputs"
            ), patch.object(script.delivery_gate, "require_cover_file",
                           side_effect=lambda _p, path: path, create=True):
                assert script.main(args + ["--execute"]) == 2 and calls == []
                assert script._run_transport(args, delivery=True) == 1 and calls == []
                assert script._run_transport(args + ["--execute"], delivery=True) == (0 if fail_at == "success" else 2)
                prior_calls = list(calls)
                out = root / "other-receipt.json"
                env["WECHAT_1_APPSECRET"] = "different-synthetic"
                with patch.object(script, "_import_client", side_effect=AssertionError("no SDK needed to reconcile")):
                    assert script._run_transport(args + ["--execute", "--out", str(out)], delivery=True) == 2
                assert calls == prior_calls
                receipt = json.loads(out.read_text(encoding="utf-8"))
                if fail_at != "add":
                    assert prior_calls == ["client", "material", "add", "get"]
                    assert receipt["status"] == "EXISTING_DRAFT_ID"
                    assert receipt["media_id"] == "draft-id"
                    ids = next((root / "attempts").glob("*/ids.json"))
                    assert set(json.loads(ids.read_text(encoding="utf-8"))) == {"attempt", "thumb_id", "media_id"}
                    # Corrupted durable ID cannot grant permission for a replay.
                    ids.write_text("{", encoding="utf-8")
                    assert script._run_transport(args + ["--execute", "--out", str(out)], delivery=True) == 2
                    assert calls == prior_calls
                    receipt = json.loads(out.read_text(encoding="utf-8"))
                assert receipt["status"] == "RECONCILIATION_REQUIRED"
                assert receipt["publish_authorized"] is False
                env.update(WECHAT_2_APPID="second-app", WECHAT_2_APPSECRET="second-secret")
                script._run_transport(args + ["--execute", "--account", "x-superplay-1024"], delivery=True)
                assert calls == prior_calls * 2
                assert credentials[-1] == ("second-app", "second-secret")


TESTS: List[Tuple[str, Callable[[], None]]] = [
    (name, obj) for name, obj in sorted(globals().items())
    if name.startswith("test_") and callable(obj)
]


def main() -> int:
    failures: List[Tuple[str, str]] = []
    for name, fn in TESTS:
        try:
            fn()
            print(f"[ OK ] {name}")
        except Exception as exc:  # noqa: BLE001
            failures.append((name, repr(exc)))
            print(f"[FAIL] {name}: {exc!r}")
    if failures:
        print(f"\n{len(failures)} test(s) failed")
        return 1
    print(f"\nAll {len(TESTS)} wechat draft tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
