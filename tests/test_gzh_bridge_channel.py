"""Tests for the WeChatSync bridge channel of the WeChat Official Account deliverer."""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path
from unittest.mock import patch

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


def test_bridge_boot_failure_receipt_preserves_account_and_gate_evidence(tmp_path: Path) -> None:
    from contentops.platforms import wcs_bridge
    from workflow_fixtures import approve_delivery_copy, prepare_research_and_grill

    project = tmp_path
    account = "x-superplay-future-intelligence"
    (project / "article.md").write_text("正文足够长。" * 40, encoding="utf-8")
    brief = {
        "schema": "contentops.graphic-delivery-brief/v1",
        "platform": "wechat_article",
        "account_slug": account,
        "pillar": "AI 工程拆解",
        "title": "桥接启动失败保留账号与门禁证据",
        "digest": "摘要",
        "article_path": "article.md",
    }
    (project / "brief.json").write_text(json.dumps(brief, ensure_ascii=False), encoding="utf-8")
    prepare_research_and_grill(project, account)
    cover = project / "assets" / "cover-235.png"
    cover.parent.mkdir(parents=True, exist_ok=True)
    cover.write_bytes(b"\x89PNG\r\n\x1a\n")
    approve_delivery_copy(project)
    validator = project / "validate.py"
    validator.write_text("raise SystemExit(0)\n", encoding="utf-8")

    def _bridge_boot_failure(*_args, **_kwargs):
        raise wcs_bridge.BridgeError("bridge boot failed")

    with patch.object(wcs_bridge, "session_accounts", _bridge_boot_failure), \
         patch.object(gzh_deliver, "VALIDATOR", validator), \
         patch.object(gzh_deliver, "_run_py", lambda *a, **k: (0, "{}")):
        result = gzh_deliver._deliver(
            project_dir=project,
            channel="wechatsync",
            execute=True,
            require_upstream_review=True,
            session={"token": "t", "ext_id": "e", "context": object()},
            emit=False,
        )

    assert result.ok is False
    receipt = result.receipt
    assert receipt["failed_stage"] == "bridge_boot", receipt
    assert receipt["account_slug"] == account, receipt
    assert isinstance(receipt.get("gate"), dict), receipt
    assert receipt["gate"].get("outcome") == "DRAFT_ONLY", receipt
    assert receipt["upstream_gate"] == "APPROVED", receipt
    assert "warnings" in receipt, receipt
    assert receipt.get("image_review_gate") == "NOT_APPLICABLE", receipt
    assert receipt.get("writing_context_gate") == "NOT_REQUIRED", receipt
