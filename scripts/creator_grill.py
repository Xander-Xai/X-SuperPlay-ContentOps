#!/usr/bin/env python3
"""CLI for the mandatory creator POV grill gate (VIDEO and GRAPHIC_TEXT).

    python scripts/creator_grill.py init    --project projects/my-topic
    python scripts/creator_grill.py check   --project projects/my-topic
    python scripts/creator_grill.py confirm --project projects/my-topic \
        --reviewer "Your Name" --opinion "Answered from own experience" --confirm

Sits right after ``precopy-research`` (facts & sources) and before drafting
``canonical-copy.json``, ``master-article.md`` or ``script/master.md``.
Records the creator's own views, lived friction, tradeoffs and voice so the
copy carries genuine human perspective. AI may ask sharp questions based on
the research and transcribe the owner's answers verbatim — never invent them.

Exit codes: 0 ok, 2 usage, 4 blocked by gate.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.workflow import creator_grill  # noqa: E402

BLOCKED_EXIT = 4

TEMPLATE = """# Creator POV Grill（创作前真人观点访谈）

> 适用范围：**VIDEO（视频口播）与 GRAPHIC_TEXT（图文）共用**。
> 时机：`precopy-research` 调研完成后、动笔写 `canonical-copy.json` / `master-article.md` / `script/master.md` **之前**。
> 铁律：AI 只能基于调研事实发问并原话记录；**严禁 AI 代答或编造个人经历、踩坑与观点**。
> 轮次控制：1 轮 3–6 个高价值真问题，拒绝空泛套话。

## Q1 — 核心立场 / 反直觉判断（stance）
- **调研锚点**：TODO（填本次调研里最有争议或最反常识的一个发现）
- **问题**：TODO（基于上面的调研发现，问创作者哪里和主流说法不一样）
- **我的回答**：TODO（写你的真实判断，原话优先）

## Q2 — 真实经历 / 踩坑细节（experience）
- **调研锚点**：TODO（填一个容易翻车或和直觉相反的环节）
- **问题**：TODO（你亲手做/用/排障时最难忘的一次卡点或惊喜是什么）
- **我的回答**：TODO（没有亲测就如实写“未亲测，仅静态源码分析”）

## Q3 — 取舍与劝退边界（tradeoff）
- **调研锚点**：TODO（填成本、复杂性或适用边界）
- **问题**：TODO（什么情况下你会直接劝人别用、或换更简单的方案）
- **我的回答**：TODO（写出你的硬边界或取舍标准）

## Q4 — 一句话金句 / 读者记忆点（emotion_or_hook）
- **调研锚点**：TODO（填面向谁、解决什么痛点）
- **问题**：TODO（如果只能让读者记住一句大白话，你会跟朋友怎么说）
- **我的回答**：TODO（越口语、越像人话越好）

## Q5 — 不说什么 / 表达禁区（boundary）
- **调研锚点**：TODO（填调研中不能外推或未验证的部分）
- **问题**：TODO（这篇内容明确不吹什么、不碰什么、有哪些未验证边界）
- **我的回答**：TODO（列出你想划清的界线）
"""


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Scaffold 00_preresearch/creator-grill.md (never overwrites)")
    p_init.add_argument("--project", required=True, type=Path)

    p_check = sub.add_parser("check", help="Validate creator-grill.md and its confirmation receipt")
    p_check.add_argument("--project", required=True, type=Path)
    p_check.add_argument("--research-project", default=None, type=Path)

    p_conf = sub.add_parser("confirm", help="Sign off creator-grill.md with a named human reviewer")
    p_conf.add_argument("--project", required=True, type=Path)
    p_conf.add_argument("--research-project", default=None, type=Path)
    p_conf.add_argument("--reviewer", required=True)
    p_conf.add_argument("--opinion", default="")
    p_conf.add_argument("--confirm", action="store_true", help="Explicit confirmation flag (no --force)")

    args = parser.parse_args(argv)
    project = args.project.expanduser().resolve()

    if args.cmd == "init":
        target = project / creator_grill.GRILL_FILE
        if target.exists():
            print(json.dumps({"ok": False, "status": "EXISTS", "path": str(target)}, ensure_ascii=False, indent=2))
            return BLOCKED_EXIT
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(TEMPLATE, encoding="utf-8")
        print(json.dumps({"ok": True, "status": "INITIALIZED", "path": str(target)}, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "check":
        report = creator_grill.check_creator_grill(project, research_project=args.research_project)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["ok"] else BLOCKED_EXIT

    if args.cmd == "confirm":
        if not args.confirm:
            print(json.dumps({
                "ok": False,
                "status": "CONFIRM_FLAG_REQUIRED",
                "reason": "Pass --confirm to explicitly sign off your creator POV answers.",
            }, ensure_ascii=False, indent=2))
            return 2
        try:
            receipt = creator_grill.confirm_creator_grill(
                project,
                reviewer=args.reviewer,
                opinion=args.opinion,
                research_project=args.research_project,
            )
        except creator_grill.CreatorGrillError as exc:
            print(json.dumps({
                "ok": False,
                "status": exc.code,
                "reason": exc.detail,
            }, ensure_ascii=False, indent=2))
            return BLOCKED_EXIT
        print(json.dumps({"ok": True, "receipt": receipt}, ensure_ascii=False, indent=2))
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
