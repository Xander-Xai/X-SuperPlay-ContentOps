#!/usr/bin/env python3
"""Seven graphic platforms; six-site bridge and native X remain separate."""


from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.platforms import delivery_gate, graphic_specs, multichannel  # noqa: E402

EXPECTED = ("wechat_article", "zhihu", "csdn", "juejin", "toutiao", "weibo")


def test_the_canonical_constant_is_the_six() -> None:
    assert graphic_specs.DELIVERY_GRAPHIC_IDS == EXPECTED


def test_spec_reports_seven_but_sends_six() -> None:
    assert set(graphic_specs.platform_ids()) == {*EXPECTED, "x"}
    assert graphic_specs.delivery_ids() == EXPECTED


def test_registry_rows_include_the_native_x_row() -> None:
    # zhihu/csdn/wechat_article have registry rows; juejin/toutiao/weibo are
    # delivery-only and must never be upgraded to a registry row by this file.
    assert graphic_specs.platform_ids(registry_rows_only=True) == (
        "wechat_article", "zhihu", "csdn", "x")


def test_xiaohongshu_is_absent_and_x_is_native() -> None:
    assert graphic_specs.spec("x")["production_line"] == "GRAPHIC_TEXT"
    assert "x" not in graphic_specs.delivery_ids()
    assert graphic_specs.primary_channel("x") == "x:native-editor"
    assert not graphic_specs.can_publish_via_api("x")
    for pid in ("xiaohongshu_image", "xiaohongshu"):
        assert pid not in graphic_specs.platform_ids()
        assert pid not in graphic_specs.delivery_ids()
        assert pid not in multichannel.delivery_platform_ids()


def test_excluded_rows_are_documented_with_a_reason() -> None:
    excluded = {row["platform_id"]: row
                for row in graphic_specs.load_specs()["excluded"]}
    assert "x" not in excluded
    assert excluded["xiaohongshu_image"]["reason"]
    assert "xiaohongshu_image" in excluded


def test_multichannel_delivery_ids_are_the_six() -> None:
    assert multichannel.delivery_platform_ids() == EXPECTED
    assert "x" in multichannel.supported_platform_ids()


def test_delivery_gate_refuses_x_for_the_graphic_batch() -> None:
    decision = delivery_gate.authorize_delivery("x")
    assert decision.outcome == delivery_gate.REFUSED, decision.to_dict()
    allowed = delivery_gate.authorize_delivery("wechat_article")
    assert allowed.outcome == delivery_gate.DRAFT_ONLY, allowed.to_dict()


def test_offline_and_native_exporters_share_the_six() -> None:
    import graphic_offline
    import native_editorial_draft

    assert graphic_offline.SUPPORTED == set(EXPECTED)
    assert set(native_editorial_draft.PROFILES) == set(EXPECTED)


def test_third_party_limits_warn_and_official_limits_block() -> None:
    # Toutiao's 30-character title cap is a third-party measurement: a hint.
    hint = graphic_specs.shape("toutiao", "中" * 31, "正文")
    assert not any(b.startswith("TITLE_OVER_HARD") for b in hint["blockers"]), hint
    assert any(w.startswith("TITLE_OVER_HARD_HINT") for w in hint["warnings"]), hint

    # WeChat's 64-character title cap is official: it blocks.
    official = graphic_specs.shape("wechat_article", "中" * 65, "正文")
    assert any(b.startswith("TITLE_OVER_HARD") for b in official["blockers"]), official


def test_a_third_party_body_limit_does_not_rewrite_reviewed_copy() -> None:
    body = "这是一句话。" * 400  # 2400 chars, under 100000, over the 5000 soft
    shaped = graphic_specs.shape("zhihu", "标题", body)
    assert shaped["budget_method"] == "as_is"
    assert shaped["body"] == body
    assert not shaped["blockers"], shaped["blockers"]


def test_weibo_takes_the_authored_summary_not_a_condensed_article() -> None:
    # A 3000-character mother copy condensed to 2000 is still a long article,
    # not a weibo post. The short-post platform takes the reviewed summary.
    import tempfile

    with tempfile.TemporaryDirectory() as raw:
        project = Path(raw)
        (project / "draft.md").write_text(
            "# 标题\n\n" + "很长的正文段落。" * 400, encoding="utf-8")
        package = {
            "schema": "contentops.graphic-package/v1",
            "bundle_sha256": "b" * 64,
            "title": "标题",
            "summary": "这是经过审核的摘要，只讲一个观察。",
            "account": "explorer",
            "draft": {"path": "draft.md"},
            "images": [],
            "status": "AWAITING_MANUAL_REVIEW",
            "human_review": "NOT_STARTED",
            "production_ready": False,
            "publish_authorized": False,
            "_package_root": str(project),
        }
        draft = multichannel.MultiChannelAdapter(
            "weibo", expected_bundle_sha256="b" * 64).pack(
                package, {"account_slug": "explorer"})
        assert "这是经过审核的摘要" in draft.body
        assert "很长的正文段落" not in draft.body
        assert not draft.blockers, draft.blockers
        assert draft.native_format == "text"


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
    print(f"\nAll {len(TESTS)} graphic platform scope tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
