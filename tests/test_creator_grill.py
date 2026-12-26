"""Tests for the mandatory creator POV grill gate (VIDEO & GRAPHIC_TEXT)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import creator_grill as cli  # noqa: E402
from contentops.workflow import creator_grill  # noqa: E402

VALID_GRILL_MD = """# Creator POV Grill

## Q1 — 核心立场 / 反直觉判断（stance）
- **调研锚点**：LangGraph 显式状态图与 Deep Agents Harness 的层级关系
- **问题**：调研显示很多人把它当三选一竞品，你怎么看？
- **我的回答**：我觉得三选一是最容易让人走弯路的说法，本质上是三层分工，能用简单图写死的别上自主代理。

## Q2 — 真实经历 / 踩坑细节（experience）
- **调研锚点**：GovernedChatOpenAI 配额拦截
- **问题**：实际接多轮模型调用时最容易踩什么坑？
- **我的回答**：不关 SDK 默认重试的话，限流和计费账本根本对不上，我们之前调试时遇到过重复扣配额的问题。

## Q3 — 取舍与劝退边界（tradeoff）
- **调研锚点**：默认工具面风险
- **问题**：什么情况下你会劝团队别上 Deep Agents？
- **我的回答**：低延迟在线查询、步骤完全固定、或者写操作不可回滚时，直接用 LangGraph 或普通 Python 更稳更省钱。

## Q4 — 一句话金句 / 读者记忆点（emotion_or_hook）
- **调研锚点**：面向 Python AI 工程师
- **问题**：只能留一句大白话怎么说？
- **我的回答**：先用最笨的确定性代码兜住底线，实在需要自主探索的地方再上 Harness。
"""


def _write_research_receipt(project: Path, sha: str) -> None:
    rec = project / "receipts" / "precopy-research.json"
    rec.parent.mkdir(parents=True, exist_ok=True)
    rec.write_text(json.dumps({
        "schema": "contentops.precopy-research/v1",
        "status": "APPROVED",
        "artifacts_sha256": sha,
    }), encoding="utf-8")


def test_missing_init_incomplete_unsigned_confirmed_stale(tmp_path: Path) -> None:
    # 1. Missing
    assert creator_grill.check_creator_grill(tmp_path)["status"] == "MISSING"
    assert cli.main(["check", "--project", str(tmp_path)]) == 4

    # 2. Init writes template with TODO markers -> INCOMPLETE
    assert cli.main(["init", "--project", str(tmp_path)]) == 0
    assert cli.main(["init", "--project", str(tmp_path)]) == 4  # never overwrites
    rep = creator_grill.check_creator_grill(tmp_path)
    assert rep["status"] == "INCOMPLETE" and rep["ok"] is False

    # 3. Valid content without receipt -> UNSIGNED
    _write_research_receipt(tmp_path, "a" * 64)
    grill_path = tmp_path / creator_grill.GRILL_FILE
    grill_path.write_text(VALID_GRILL_MD, encoding="utf-8")
    rep = creator_grill.check_creator_grill(tmp_path)
    assert rep["status"] == "UNSIGNED" and rep["answered_count"] == 4

    # 4. Confirm without --confirm flag refused (usage exit 2)
    assert cli.main(["confirm", "--project", str(tmp_path), "--reviewer", "Xander"]) == 2

    # 5. Confirm with --confirm succeeds -> CONFIRMED
    assert cli.main([
        "confirm", "--project", str(tmp_path),
        "--reviewer", "Xander", "--opinion", "Owner views recorded", "--confirm",
    ]) == 0
    rep = creator_grill.check_creator_grill(tmp_path)
    assert rep["status"] == "CONFIRMED" and rep["ok"] is True
    assert rep["research_sha256"] == "a" * 64
    assert cli.main(["check", "--project", str(tmp_path)]) == 0

    # 6. Editing grill markdown invalidates confirmation -> STALE
    grill_path.write_text(VALID_GRILL_MD + "\n补充一句新思考。\n", encoding="utf-8")
    rep = creator_grill.check_creator_grill(tmp_path)
    assert rep["status"] == "STALE" and rep["ok"] is False

    # 7. Re-confirm binds new hash; changing research hash also -> STALE
    assert cli.main(["confirm", "--project", str(tmp_path), "--reviewer", "Xander", "--confirm"]) == 0
    assert creator_grill.check_creator_grill(tmp_path)["status"] == "CONFIRMED"
    _write_research_receipt(tmp_path, "b" * 64)
    rep = creator_grill.check_creator_grill(tmp_path)
    assert rep["status"] == "STALE" and any("RESEARCH_STALE" in b for b in rep["blockers"])


def test_parse_qa_pairs_rejects_short_or_placeholder_answers(tmp_path: Path) -> None:
    md = (
        "# Grill\n\n"
        "## Q1 — stance\n"
        "- **问题**：你怎么看这个架构？\n"
        "- **我的回答**：不错\n\n"
        "## Q2 — experience\n"
        "- **问题**：踩过什么坑？\n"
        "- **我的回答**：TODO 待补充真实踩坑\n\n"
        "## Q3 — tradeoff\n"
        "- **问题**：什么时候劝退？\n"
        "- **我的回答**：步骤完全确定、要求低延迟的时候直接写状态机，千万别硬上自主代理框架。\n"
    )
    (tmp_path / creator_grill.GRILL_FILE).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / creator_grill.GRILL_FILE).write_text(md, encoding="utf-8")
    rep = creator_grill.check_creator_grill(tmp_path)
    assert rep["status"] == "INCOMPLETE"
    assert rep["answered_count"] == 1


if __name__ == "__main__":
    import tempfile

    for fn in (
        test_missing_init_incomplete_unsigned_confirmed_stale,
        test_parse_qa_pairs_rejects_short_or_placeholder_answers,
    ):
        with tempfile.TemporaryDirectory() as td:
            fn(Path(td))
    print("test_creator_grill OK")
