"""Offline deterministic tests for the Weibo 1024 delivery pipeline."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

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


def test_ai_cliche_and_missing_evidence_are_blocked(tmp_path: Path) -> None:
    proj = _seed_project(tmp_path)
    (proj / "evidence" / "evidence-lock.json").unlink()
    md = (proj / "article.md").read_text(encoding="utf-8")
    (proj / "article.md").write_text("综上所述，随着人工智能的飞速发展，我们要赋能生态位。\n\n" + md, encoding="utf-8")

    post = weibo_draft.load_weibo_project(proj)
    val = weibo_draft.validate_weibo_post(post, proj)
    codes = {b.code for b in val.blockers}
    assert not val.ok
    assert "EVIDENCE_MISSING" in codes
    assert "AI_CLICHE_DETECTED" in codes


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


if __name__ == "__main__":
    import tempfile

    for name, fn, needs_tmp in [
        ("test_valid_weibo_project_packs_cleanly", test_valid_weibo_project_packs_cleanly, True),
        ("test_ai_cliche_and_missing_evidence_are_blocked", test_ai_cliche_and_missing_evidence_are_blocked, True),
        ("test_bad_cover_aspect_and_missing_hashtags_blocked", test_bad_cover_aspect_and_missing_hashtags_blocked, True),
        ("test_readback_check_rejects_login_redirect", test_readback_check_rejects_login_redirect, False),
        ("test_weibo_execute_refuses_when_delivery_gate_denies", test_weibo_execute_refuses_when_delivery_gate_denies, True),
    ]:
        if needs_tmp:
            with tempfile.TemporaryDirectory() as td:
                fn(Path(td))
        else:
            fn()
        print(f"[ OK ] {name}")
    print("All 5 weibo_deliver tests passed.")
