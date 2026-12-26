"""Tests for the WeChatSync bridge channel of the WeChat Official Account deliverer."""

from __future__ import annotations

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import batch_deliver  # noqa: E402
import gzh_deliver  # noqa: E402


def test_rewrite_wechat_image_srcs_replaces_quoted_refs() -> None:
    html = '<p><img src="assets/a.png" alt="a"><img src=\'assets/b.png\'></p>'
    out = gzh_deliver._rewrite_wechat_image_srcs(
        html, {"assets/a.png": "https://mmbiz.qpic.cn/a", "assets/b.png": "https://mmbiz.qpic.cn/b"}
    )
    assert 'src="https://mmbiz.qpic.cn/a"' in out
    assert "src='https://mmbiz.qpic.cn/b'" in out
    assert "assets/a.png" not in out and "assets/b.png" not in out


def test_appmsg_id_from_url() -> None:
    url = "https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit&action=edit&type=77&appmsgid=1234567890&token=999&lang=zh_CN"
    assert gzh_deliver._appmsg_id_from_url(url) == "1234567890"
    assert gzh_deliver._appmsg_id_from_url("https://mp.weixin.qq.com/") == ""


def test_batch_build_argv_adds_wechat_channel_only_when_requested(tmp_path: Path) -> None:
    api_argv = batch_deliver._build_argv(
        "wechat_article", tmp_path, execute=True, x_id="", require_upstream_review=True,
    )
    bridge_argv = batch_deliver._build_argv(
        "wechat_article", tmp_path, execute=True, x_id="", require_upstream_review=True,
        wechat_channel="wechatsync",
    )
    assert "--channel" not in api_argv
    assert bridge_argv[bridge_argv.index("--channel") + 1] == "wechatsync"
    assert batch_deliver._stage_of("wechat_article", wechat_bridge=True) == "stage3_shared_wechatsync"
    assert batch_deliver._stage_of("wechat_article", wechat_bridge=False) == "stage2_no_extension"
