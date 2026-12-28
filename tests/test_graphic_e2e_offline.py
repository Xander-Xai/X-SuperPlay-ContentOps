#!/usr/bin/env python3
"""Standardized offline E2E regression suite for the 7-platform graphic pipeline.

Verifies the full graphic workflow end-to-end with zero network calls and zero
real browser logins:
  daily-manifest -> preresearch -> creator_grill -> writing-context
  -> shared/master-article.md -> graphic_brief -> copy_review
  -> real 7 platform deliverers (dry-run & fake-transport --execute)
  -> batch_deliver 4-stage orchestration -> sanitized, filename-separated receipts

Plus fail-closed negative gates:
  1. Toutiao unreviewed generated image after --regen-cover returns structured
     IMAGE_VISUAL_REVIEW_REQUIRED receipt & exit 2 (never UnboundLocalError).
  2. Missing or stale creator_grill blocks delivery (CREATOR_GRILL_REQUIRED).
  3. Missing reference URL vs shared/master-article.md blocks delivery
     (REFERENCE_LINKS_MISSING).
  4. Leaked internal metadata (production_ready: false) in article prose blocks
     delivery (INTERNAL_METADATA_LEAK).
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import shutil
import struct
import sys
import tempfile
import time
import types
import zlib
from pathlib import Path
from typing import Any, Callable
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import batch_deliver  # noqa: E402
import csdn_deliver  # noqa: E402
import graphic_daily  # noqa: E402
import gzh_deliver  # noqa: E402
import juejin_deliver  # noqa: E402
import toutiao_deliver  # noqa: E402
import wechat_draft as wechat_draft_cli  # noqa: E402
import weibo_deliver  # noqa: E402
import x_deliver  # noqa: E402
import zhihu_deliver  # noqa: E402
from contentops.graphic import image_router  # noqa: E402
from contentops.platforms import (  # noqa: E402
    draft_attempts,
    graphic_brief,
    juejin_delivery,
    wcs_bridge,
    wechat_draft as wechat_draft_mod,
)
from contentops.workflow import copy_review, creator_grill, preresearch  # noqa: E402
from test_graphic_visual_evidence import signed_asset  # noqa: E402

ACCOUNT_SLUG = "x-superplay-1024"
ALL_PLATFORMS = (
    "wechat_article",
    "zhihu",
    "csdn",
    "juejin",
    "toutiao",
    "weibo",
    "x",
)
REF_URL_1 = "https://example.com/e2e-gate-spec"
REF_URL_2 = "https://github.com/example/e2e-gate-demo"
FAKE_WECHAT_SECRET = "FIXTURE_PLACEHOLDER_SECRET_DO_NOT_LEAK"
FAKE_WCS_TOKEN = "fixture-wcs-bridge-token-do-not-leak"
ARTICLE_TITLE = "把规则写进门禁：七平台图文离线核验"
ARTICLE_DIGEST = "从选题研究、作者拷问、提示词上下文到七平台草稿回执的完整离线闭环验证。"

TESTS: list[tuple[str, Callable[[Path], None]]] = []


def register_test(fn: Callable[[Path], None]) -> Callable[[Path], None]:
    TESTS.append((fn.__name__, fn))
    return fn


def _make_png_bytes(width: int, height: int, rgb: tuple[int, int, int] = (24, 35, 43)) -> bytes:
    """Build a valid minimal RGB PNG with stdlib zlib (fast, deterministic)."""
    r, g, b = rgb
    row = b"\x00" + bytes((r, g, b)) * width

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(row * height, level=1))
        + chunk(b"IEND", b"")
    )


_PNG_CACHE: dict[tuple[int, int, tuple[int, int, int]], bytes] = {}


def _write_png(path: Path, width: int, height: int, rgb: tuple[int, int, int] = (24, 35, 43)) -> Path:
    key = (width, height, rgb)
    raw = _PNG_CACHE.get(key)
    if raw is None:
        raw = _make_png_bytes(width, height, rgb)
        _PNG_CACHE[key] = raw
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return path


def _sample_article_markdown(*, include_ref_2: bool = True, leak_metadata: bool = False) -> str:
    p1 = (
        "我在本地仓库把七个图文平台的交付前门禁统一接到了同一套核验链路上，耗时不到两秒，"
        "就能把研究回执、作者拷问签名、写作上下文指纹和成稿校验全部跑完。"
        "以前靠人工逐条核对标题、摘要、封面比例和外链，换一个人执行就会漏项。"
    )
    p2 = (
        "把这些约束全部固化成确定性脚本之后，任何一环缺失或内容被修改导致指纹失效，"
        "都会在真正触碰外部平台之前直接拦截，并留下脱敏后的结构化回执文件。"
        "草稿回执与失败尝试回执分开落盘，避免排障记录覆盖已经验证过的草稿结果。"
    )
    p3 = (
        "在实际落地时，我们把上游研究和作者本人立场放到最前面：先核验一手来源，再由本人回答"
        "反直觉判断、真实踩坑经历与劝退边界，最后才派生各平台版本。"
        "这样既能保持多平台同源，又不会把内部治理字段漏进面向读者的正文里。"
    )
    p4 = (
        "下面这段最小校验逻辑展示了如何在离线阶段阻断未核验资产进入外推通道，"
        "同时把草稿态与公开发布权限严格隔离开来，确保人工审阅始终是最后一道关卡。"
    )
    leak_block = "\n\nproduction_ready: false\n" if leak_metadata else ""
    ref2_line = f"- 示例代码仓库：[E2E Gate Demo]({REF_URL_2})\n" if include_ref_2 else ""
    return (
        f"# {ARTICLE_TITLE}\n\n"
        f"## 一、为什么要做离线统一门禁\n\n{p1}\n\n{p2}\n\n"
        f"![七平台离线门禁结构图](assets/fig1.png)\n\n"
        f"## 二、上下游回执如何串成闭环\n\n{p3}\n\n{p4}{leak_block}\n\n"
        "```python\n"
        "def verify_gate(status: str) -> bool:\n"
        "    return status in {'DRY_RUN_READY', 'DRAFT_VERIFIED'}\n"
        "```\n\n"
        f"## 三、落地边界与参考资料\n\n{p1}\n\n{p2}\n\n"
        f"- 门禁规范文档：[E2E Gate Spec]({REF_URL_1})\n"
        f"{ref2_line}"
    )


def _seed_research_and_grill(
    research_dir: Path,
    *,
    account_slug: str = ACCOUNT_SLUG,
    approve_research: bool = True,
    confirm_grill: bool = True,
) -> dict[str, Any]:
    (research_dir / "00_brief").mkdir(parents=True, exist_ok=True)
    (research_dir / "00_preresearch").mkdir(parents=True, exist_ok=True)
    intent = {
        "schema": preresearch.INTENT_SCHEMA,
        "route_mode": "USER_TOPIC",
        "topic": ARTICLE_TITLE,
        "account_id": account_slug,
        "account_profile_version": "v2",
        "route_context": {"mode": "USER_TOPIC", "topic_origin": "USER_INPUT"},
    }
    (research_dir / "00_brief" / "brief.json").write_text(
        json.dumps({"schema": "contentops.content-brief/v1", "intent": intent}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (research_dir / "00_preresearch" / "content-intent.json").write_text(
        json.dumps(intent, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (research_dir / "00_preresearch" / "project-reading.md").write_text(
        "# Project Reading\n\n"
        "Audited `scripts/batch_deliver.py`, `scripts/toutiao_deliver.py`, "
        "`src/contentops/platforms/graphic_brief.py`, and `src/contentops/workflow/creator_grill.py`.\n\n"
        "Confirmed that draft-only delivery never sets `publish_authorized` to true and separates "
        "preview, attempt, and verified receipts on disk.\n",
        encoding="utf-8",
    )
    (research_dir / "00_preresearch" / "outline.md").write_text(
        "# Outline\n\n"
        "## 1. Upstream gates\n- Pre-copy research, creator POV grill, writing context, copy review.\n\n"
        "## 2. Seven-platform offline delivery\n- Dry-run preview and fake-transport execute verification.\n\n"
        "## 3. Fail-closed boundaries\n- Image visual review, link parity, and metadata leak blocking.\n",
        encoding="utf-8",
    )
    (research_dir / "00_preresearch" / "evidence-list.json").write_text(
        json.dumps(
            {
                "schema": "contentops.precopy-research-evidence/v1",
                "items": [
                    {
                        "id": "S1",
                        "kind": "primary",
                        "title": "E2E Gate Spec",
                        "url": REF_URL_1,
                        "note": "Defines fail-closed draft-only boundaries across seven platforms.",
                    },
                    {
                        "id": "S2",
                        "kind": "official",
                        "title": "E2E Gate Demo",
                        "url": REF_URL_2,
                        "note": "Demonstrates offline receipt separation and sanitization.",
                    },
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (research_dir / "00_preresearch" / "boundary.md").write_text(
        "# Boundary\n\n"
        "- Offline verification only; no live platform publication.\n"
        "- `production_ready: false`\n"
        "- `publish_authorized: false`\n",
        encoding="utf-8",
    )
    if approve_research:
        checked = preresearch.check(research_dir)
        assert checked["state"] == "AWAITING_APPROVAL", checked
        preresearch.approve(
            research_dir,
            reviewer="FixtureReviewer",
            opinion="Verified offline E2E research artifacts and explicit boundaries",
        )
    if confirm_grill:
        grill_path = research_dir / creator_grill.GRILL_FILE
        grill_path.write_text(
            "# Creator POV Grill\n\n"
            "## Q1 — stance\n"
            "- **问题**：哪条工程判断最反直觉？\n"
            "- **我的回答**：把七平台门禁做成离线秒级回归，比每次真机点一遍更能挡住静默缺陷。\n\n"
            "## Q2 — experience\n"
            "- **问题**：实际踩过什么坑？\n"
            "- **我的回答**：头条未审图分支漏定义变量直接抛异常，单测没覆盖到离线链路就漏过去了。\n\n"
            "## Q3 — tradeoff\n"
            "- **问题**：什么时候应该劝退自动化外推？\n"
            "- **我的回答**：只要账号身份未核验或图片未视觉审阅，宁可退回人工卡片也绝不硬推草稿。\n",
            encoding="utf-8",
        )
        creator_grill.confirm_creator_grill(
            research_dir,
            reviewer="FixtureReviewer",
            opinion="Creator verbatim answers verified against research digest",
        )
    return preresearch.check(research_dir)


def _write_real_writing_context(target_dir: Path, account_slug: str, platform: str) -> dict[str, Any]:
    payload = graphic_brief.writing_context_payload(account_slug, platform, root=ROOT)
    payload["rendered_at"] = "2026-12-26T00:00:00Z"
    out = target_dir / "receipts" / "writing-context.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def _seed_platform_target(
    target_dir: Path,
    platform: str,
    research_rel: str,
    *,
    research_sha256: str,
    content_id: str,
    include_ref_2: bool = True,
    leak_metadata: bool = False,
    approve_copy: bool = True,
) -> Path:
    target_dir.mkdir(parents=True, exist_ok=True)
    if platform == "x":
        (target_dir / "project.yaml").write_text(
            f"schema: contentops.project/v1\naccount_slug: {ACCOUNT_SLUG}\n",
            encoding="utf-8",
        )
        (target_dir / "sources").mkdir(parents=True, exist_ok=True)
        (target_dir / "sources" / "owner-draft.md").write_text(
            "作者亲测笔记：离线七平台门禁比事后救火更稳，先过回执再人工发布。\n",
            encoding="utf-8",
        )
        _write_png(target_dir / "assets" / f"{content_id}.png", 1600, 900)
        image_asset = signed_asset(
            target_dir,
            target_dir / "assets" / f"{content_id}.png",
            role="illustration",
            origin="deterministic_raster",
            alt="深色工程卡片，展示研究、拷问、写作上下文与七平台离线回执核验链路。",
            synthetic=True,
        )
        image_asset["placement_anchor"] = "把七平台图文门禁压成一条不到 5 秒的离线回归"
        wc = _write_real_writing_context(target_dir, ACCOUNT_SLUG, "x")
        post = {
            "schema": "contentops.x-post/v2",
            "content_id": content_id,
            "account_slug": ACCOUNT_SLUG,
            "language": "zh",
            "post_format": "image",
            "mode": "ai_exploration",
            "topic": ARTICLE_TITLE,
            "sources": [REF_URL_1, REF_URL_2],
            "audience_job": "判断七平台离线门禁如何把静默缺陷挡在发布前",
            "proof_grade": "P1",
            "unique_artifact_ref": "repo://scripts/batch_deliver.py",
            "experiment_variable": "offline_e2e_gate",
            "label": "AI_EXPLORATION",
            "theses": [
                {
                    "thesis": "单测拼装无法替代全链路离线门禁",
                    "evidence": "头条未审图路径曾出现未绑定变量崩溃",
                    "counterexample": "小脚本单元测试仍适合定位纯函数边界",
                    "reader_action": "先跑通单条端到端离线回归再重构",
                },
                {
                    "thesis": "草稿回执与失败尝试必须分开落盘",
                    "evidence": "preview/attempt/receipt 三类文件名隔离",
                    "counterexample": "单文件覆盖会在重试后丢失已验证状态",
                    "reader_action": "检查落盘文件名而非只看退出码",
                },
                {
                    "thesis": "自动写入止步于草稿箱而非公开发布",
                    "evidence": "所有回执强制 publish_authorized 为 false",
                    "counterexample": "外部发布必须由人工审阅后手工完成",
                    "reader_action": "核对回执安全字段后再人工发布",
                },
            ],
            "red_team": [
                "离线假传输是否会掩盖真实浏览器选择器变更？会，因此仅作为离线门禁回归。",
                "是否会把测试凭证写进回执？脱敏检查强制阻断任何绝对路径与密钥字段。",
                "跳过人工视觉审阅会怎样？未审阅生图回执会被 fail-closed 拦截。",
            ],
            "post_copy": {
                "parts": [
                    f"把七平台图文门禁压成一条不到 5 秒的离线回归：未审图、缺拷问、漏链接全部在推草稿前拦截。参考 {REF_URL_1}"
                ]
            },
            "image_brief": "深色工程卡片：七平台离线门禁闭环",
            "image": image_asset,
            "image_status": "generated",
            "alt_text": "深色工程卡片，展示研究、拷问、写作上下文与七平台离线回执核验链路。",
            "prompt_ref": "",
            "provenance": None,
            "originality": {
                "purpose": "rewards_mainline",
                "author_input": {
                    "state": "provided",
                    "kind": "owner_draft",
                    "ref": "sources/owner-draft.md",
                    "declared_by": "OWNER",
                    "declared_at": "2026-12-26",
                },
                "ai_assistance": ["research", "fact_check", "edit_feedback"],
                "platform_eligibility": "NOT_ASSESSED",
            },
            "review": {
                "reviewer": "FixtureReviewer",
                "reviewed_at": "2026-12-26",
                "dimensions": {
                    "novelty": 4,
                    "evidence": 5,
                    "mechanism": 5,
                    "audience_decision": 4,
                    "falsifiable": 4,
                    "tension": 4,
                },
                "score": 26,
                "opinion": "Synthetic E2E fixture review; offline handoff only",
            },
            "upstream": {"source_project": research_rel},
            "visual_evidence_required": True,
            "creator_grill_required": True,
            "upstream_review_required": True,
            "writing_context_required": True,
            "writing_context_sha256": wc["context_sha256"],
            "status": "draft",
            "status_url": None,
            "scheduled_for": None,
            "metrics": None,
        }
        (target_dir / "posts").mkdir(parents=True, exist_ok=True)
        (target_dir / "posts" / f"{content_id}.json").write_text(
            json.dumps(post, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if approve_copy:
            copy_review.decide_delivery(
                target_dir,
                status_value="APPROVED",
                reviewer="FixtureReviewer",
                opinion="Approved X E2E offline fixture",
                reviewed_at="2026-12-26T00:01:00Z",
                brief={**post, "platform": "x"},
                research_sha256=research_sha256,
            )
        return target_dir

    cover_name = "cover-235.png" if platform == "wechat_article" else "cover-16x9.png"
    cover_dims = (1800, 766) if platform == "wechat_article" else (1600, 900)
    _write_png(target_dir / "assets" / cover_name, *cover_dims)
    _write_png(target_dir / "assets" / "fig1.png", 1600, 900, (32, 54, 72))
    cover_asset = signed_asset(
        target_dir, target_dir / "assets" / cover_name, role="cover",
        origin="deterministic_raster", alt="七平台离线门禁结构图", synthetic=True,
    )
    diagram_asset = signed_asset(
        target_dir, target_dir / "assets" / "fig1.png", role="diagram",
        origin="deterministic_raster", alt="七平台离线门禁结构图", synthetic=True,
    )
    diagram_asset["placement_anchor"] = "都会在真正触碰外部平台之前直接拦截"

    extra: dict[str, Any] = {
        "content_id": content_id,
        "upstream": {"source_project": research_rel},
        "category": "人工智能",
        "tags": ["AI编程", "工程门禁", "自动化"],
        "visual_evidence_required": True,
        "cover": f"assets/{cover_name}",
        "cover_evidence": cover_asset,
        "images": [diagram_asset],
    }
    if platform == "zhihu":
        extra["ai_assistance"] = "yes"
    if platform == "weibo":
        extra.update(
            {
                "lead": "把七平台门禁固化成脚本回执，先离线验证再推草稿。",
                "feed_post": f"离线 5 秒跑通七平台图文门禁：未审图、漏链接、元数据泄漏一律提前拦下。参考 {REF_URL_1} #AI实测# #工程门禁#",
            }
        )

    brief = graphic_brief.build_delivery_brief(
        platform=platform,
        account_slug=ACCOUNT_SLUG,
        topic=ARTICLE_TITLE,
        title=ARTICLE_TITLE,
        digest=ARTICLE_DIGEST,
        highlights=["先过上游研究与作者拷问", "再走七平台离线门禁", "草稿与失败回执分离落盘"],
        extra=extra,
        root=ROOT,
    )
    (target_dir / "brief.json").write_text(
        json.dumps(brief, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (target_dir / "article.md").write_text(
        _sample_article_markdown(include_ref_2=include_ref_2, leak_metadata=leak_metadata),
        encoding="utf-8",
    )
    _write_real_writing_context(target_dir, ACCOUNT_SLUG, platform)

    if approve_copy:
        copy_review.decide_delivery(
            target_dir,
            status_value="APPROVED",
            reviewer="FixtureReviewer",
            opinion=f"Approved {platform} E2E offline fixture",
            reviewed_at="2026-12-26T00:01:00Z",
            brief=brief,
            research_sha256=research_sha256,
        )
    return target_dir


def _seed_tmp_repo_support(tmp_root: Path) -> None:
    """Copy account DNA, prompts, copy-skills and style-samples into tmp_root."""
    (tmp_root / "scripts").mkdir(parents=True, exist_ok=True)
    for script_name, _ in graphic_daily.PLATFORMS.values():
        (tmp_root / "scripts" / script_name).touch()
    shutil.copytree(
        ROOT / "config" / "accounts",
        tmp_root / "config" / "accounts",
        dirs_exist_ok=True,
    )


def _assert_sanitized_receipt(
    receipt: dict[str, Any],
    *,
    tmp_root: Path,
    label: str,
) -> None:
    blob = json.dumps(receipt, ensure_ascii=False)
    assert receipt.get("published") is False, f"{label}: published must be False: {receipt}"
    assert receipt.get("publish_authorized") is False, f"{label}: publish_authorized must be False: {receipt}"
    assert receipt.get("production_ready") is False, f"{label}: production_ready must be False: {receipt}"
    for forbidden in (
        str(tmp_root),
        tmp_root.as_posix(),
        str(ROOT),
        ROOT.as_posix(),
        FAKE_WECHAT_SECRET,
        FAKE_WCS_TOKEN,
    ):
        assert forbidden not in blob, f"{label}: leaked forbidden string {forbidden!r} in receipt"


class _FakePage:
    def set_viewport_size(self, _size: dict[str, int]) -> None:
        return None

    def goto(self, _url: str, **_kwargs: Any) -> None:
        return None

    def wait_for_timeout(self, _ms: int) -> None:
        return None

    def screenshot(self, *, path: str, **_kwargs: Any) -> None:
        _write_png(Path(path), 640, 360)

    def close(self) -> None:
        return None


class _FakeContext:
    def __init__(self) -> None:
        self.pages = [_FakePage()]

    def new_page(self) -> _FakePage:
        return _FakePage()


def _receipt_path_for(platform: str, target_dir: Path, x_id: str) -> Path:
    if platform == "wechat_article":
        return target_dir / "gzh-delivery-receipt.json"
    if platform == "weibo":
        return target_dir / "receipts" / "weibo-delivery-receipt.json"
    if platform == "x":
        return target_dir / "deliveries" / x_id / "x-delivery-receipt.json"
    return target_dir / f"{platform}-delivery-receipt.json"


@register_test
def test_e2e_seven_platform_dry_run_and_batch_execute_with_real_gates(tmp_path: Path) -> None:
    tmp_root = (tmp_path / "repo").resolve()
    _seed_tmp_repo_support(tmp_root)

    batch_dir = tmp_root / "projects" / "_local" / "20261226-e2e"
    research_dir = batch_dir / "research" / ACCOUNT_SLUG
    research_state = _seed_research_and_grill(research_dir, approve_research=True, confirm_grill=True)
    assert research_state["ok"] is True, research_state
    research_sha = str(research_state["artifacts_sha256"])

    # Shared master article with primary reference URLs.
    master_article = batch_dir / "shared" / "master-article.md"
    master_article.parent.mkdir(parents=True, exist_ok=True)
    master_article.write_text(
        f"# {ARTICLE_TITLE}\n\n来源：{REF_URL_1}\n仓库：{REF_URL_2}\n",
        encoding="utf-8",
    )

    # Seed all 7 real platform target directories with real upstream gates.
    targets: dict[str, Path] = {}
    x_id = "20261226-x-1024"
    for platform in ALL_PLATFORMS:
        cid = x_id if platform == "x" else f"20261226-{platform}-1024"
        targets[platform] = _seed_platform_target(
            batch_dir / "targets" / platform,
            platform,
            f"../../research/{ACCOUNT_SLUG}",
            research_sha256=research_sha,
            content_id=cid,
        )

    # Build a real daily-manifest.json validated by graphic_daily.validate/plan.
    manifest = graphic_daily.template("2026-12-26")
    # The formal batch scope requires the current creator-grill + visual
    # evidence manifest gates.
    manifest["source"] = {"mode": "USER_TOPIC", "reference": ARTICLE_TITLE}
    manifest["editorial"][ACCOUNT_SLUG] = {
        "topic": ARTICLE_TITLE,
        "angle": "把七平台交付门禁压成离线回归",
        "research_project": research_dir.relative_to(tmp_root).as_posix(),
    }
    manifest["editorial"]["x-superplay-future-intelligence"] = {
        "topic": "Unused second account",
        "angle": "Skipped in single-account E2E",
        "research_project": "",
    }
    for row in manifest["targets"]:
        if row["account"] == ACCOUNT_SLUG:
            pid = row["platform"]
            row["project"] = targets[pid].relative_to(tmp_root).as_posix()
            row["content_id"] = x_id if pid == "x" else f"20261226-{pid}-1024"
        else:
            row["skip_reason"] = "single_account_e2e_fixture"

    manifest_path = batch_dir / "daily-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Verify real graphic_daily.plan succeeds on all 7 active targets with zero mocks.
    planned = graphic_daily.plan(tmp_root, manifest)
    active_planned = [t for t in planned["targets"] if t["account"] == ACCOUNT_SLUG]
    assert len(active_planned) == 7, active_planned
    assert all(t["status"] == "READY_TO_BUILD" for t in active_planned), active_planned

    # Verify real master-article reference-link parity passes for every non-X platform.
    for platform in ALL_PLATFORMS:
        if platform == "x":
            continue
        brief = graphic_brief.load_delivery_brief(targets[platform], platform)
        up = graphic_brief.upstream_review_state(targets[platform], brief, require=True, root=tmp_root)
        assert up["ok"] is True, (platform, up)
        assert up["reference_link_parity"]["state"] == "CHECKED", (platform, up)
        assert up["reference_link_parity"]["ok"] is True, (platform, up)

    # Local stub scripts for optional external GZH validator/preview wrapper (hermetic on CI without .runtime/).
    fake_validator = tmp_path / "stub_validate_gzh_html.py"
    fake_validator.write_text("import sys\nprint('OK')\nsys.exit(0)\n", encoding="utf-8")
    fake_wrapper = tmp_path / "stub_wrap_preview.py"
    fake_wrapper.write_text(
        "import pathlib, sys\n"
        "src, dst = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])\n"
        "dst.write_text('<!doctype html><html><body>' + src.read_text(encoding='utf-8') + '</body></html>', encoding='utf-8')\n",
        encoding="utf-8",
    )
    fake_wechat_env = tmp_path / "wechat.env"
    fake_wechat_env.write_text(
        f"WECHAT_2_APPID=wx_fixture_1024\nWECHAT_2_APPSECRET={FAKE_WECHAT_SECRET}\n",
        encoding="utf-8",
    )
    attempts_dir = tmp_path / "attempts"

    # Phase A: Direct real 7-platform dry-run via each *_deliver.py entrypoint.
    with patch.object(gzh_deliver, "VALIDATOR", fake_validator), \
         patch.object(gzh_deliver, "WRAP_PREVIEW", fake_wrapper):
        dry_calls: list[tuple[str, Callable[[], int]]] = [
            ("wechat_article", lambda: gzh_deliver.main(["--project", str(targets["wechat_article"]), "--require-upstream-review"])),
            ("zhihu", lambda: zhihu_deliver.main(["--project", str(targets["zhihu"]), "--require-upstream-review"])),
            ("csdn", lambda: csdn_deliver.main(["--project", str(targets["csdn"]), "--require-upstream-review"])),
            ("juejin", lambda: juejin_deliver.main(["--project", str(targets["juejin"]), "--require-upstream-review"])),
            ("toutiao", lambda: toutiao_deliver.main(["--project", str(targets["toutiao"]), "--require-upstream-review", "--skip-preview-png"])),
            ("weibo", lambda: weibo_deliver.main(["--project", str(targets["weibo"]), "--require-upstream-review"])),
            ("x", lambda: x_deliver.main(["--project", str(targets["x"]), "--id", x_id, "--require-upstream-review", "--require-ready"])),
        ]
        for platform, fn in dry_calls:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = fn()
            assert rc == 0, f"{platform} dry-run failed rc={rc}: {buf.getvalue()}"
            canonical = _receipt_path_for(platform, targets[platform], x_id)
            assert not canonical.exists(), f"{platform} dry-run must not write canonical receipt {canonical}"
            if platform == "x":
                parsed_out = json.loads(buf.getvalue())
                assert parsed_out["status"] == "READY"
                assert parsed_out["executed"] is False
                _assert_sanitized_receipt(parsed_out, tmp_root=tmp_root, label="x-dry-run")
            else:
                preview = canonical.with_name(f"{canonical.stem}-preview{canonical.suffix}")
                assert preview.is_file(), f"{platform} missing preview receipt {preview}"
                data = json.loads(preview.read_text(encoding="utf-8"))
                assert data["status"] == "DRY_RUN_READY", (platform, data)
                assert data["upstream_gate"] == "APPROVED", (platform, data)
                assert data["writing_context_gate"] == "READY", (platform, data)
                _assert_sanitized_receipt(data, tmp_root=tmp_root, label=f"{platform}-preview")

    # Phase B: Real batch_deliver.py Stage 1 dry-run + 4-stage --execute with fake transports only.
    real_gzh_run_py = gzh_deliver._run_py

    def _fake_gzh_run_py(script: Path, args: list[str], *, cwd: Path) -> tuple[int, str]:
        if script == gzh_deliver.WECHAT_DRAFT_CLI and args and args[0] == "probe":
            return 0, json.dumps({"ok": True, "probe": "fake_offline_ok"})
        return real_gzh_run_py(script, args, cwd=cwd)

    def _fake_wechat_run_transport(argv: list[str], *, delivery: bool = False) -> int:
        out_path = Path(argv[argv.index("--out") + 1])
        receipt = {
            "schema": "contentops.wechat-draft/v1",
            "status": "DRAFT_CREATED",
            "media_id": "fake-gzh-media-001",
            "cover": {"media_id": "fake-gzh-cover-001"},
            "inline_images": ["https://mmbiz.qpic.cn/fake-inline-1.png"],
            "readback": {"ok": True, "title_ok": True, "body_chars": 950},
            "published": False,
            "publish_authorized": False,
            "production_ready": False,
        }
        out_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(receipt, ensure_ascii=False))
        return 0

    @contextlib.contextmanager
    def _fake_bridge_session(_pw: Any, **_kwargs: Any):
        yield {"token": FAKE_WCS_TOKEN, "ext_id": "fake-ext", "context": _FakeContext()}

    fake_pw_mod = types.ModuleType("playwright.sync_api")

    @contextlib.contextmanager
    def _fake_sync_pw():
        yield object()

    fake_pw_mod.sync_playwright = _fake_sync_pw

    def _fake_preupload(paths: list[Path], *, platform: str = "", **_kwargs: Any) -> dict[str, Any]:
        from contentops.platforms import delivery_gate

        host = {
            "zhihu": "pic1.zhimg.com",
            "csdn": "img-blog.csdnimg.cn",
            "weibo": "wx1.sinaimg.cn",
        }.get(platform, "cdn.example.com")
        uploads = {str(Path(p).resolve()): f"https://{host}/fake-{i}.png" for i, p in enumerate(paths, 1)}
        # Only the transport is faked; the current formal scope still records
        # which approved local image each exact CDN URL belongs to.
        scope_platform = wcs_bridge.scope_platform(platform)
        for path_str, url in uploads.items():
            delivery_gate.register_uploaded_url(scope_platform, Path(path_str), url)
        return {"ok": True, "uploads": uploads}

    def _fake_run_cli(args: list[str], **_kwargs: Any) -> dict[str, Any]:
        if args and args[0] == "auth":
            return {
                "returncode": 0,
                "bridge_connected": True,
                "stdout": json.dumps({"isAuthenticated": True, "username": "X超玩·1024"}),
                "stderr": "",
            }
        platform_arg = ""
        for flag in ("-p", "--platforms"):
            if flag in args:
                platform_arg = args[args.index(flag) + 1]
                break
        urls = {
            "zhihu": "https://zhuanlan.zhihu.com/p/900001/edit",
            "csdn": "https://editor.csdn.net/md?articleId=900002",
            "toutiao": "https://mp.toutiao.com/profile_v4/graphic/publish?pgc_id=900003",
            "weibo": "https://card.weibo.com/article/v5/editor#/draft/900004",
        }
        return {
            "returncode": 0,
            "bridge_connected": True,
            "stdout": json.dumps(
                {
                    "success": True,
                    "successCount": 1,
                    "failedCount": 0,
                    "results": [{"platform": platform_arg, "success": True, "postUrl": urls[platform_arg]}],
                }
            ),
            "stderr": "",
        }

    def _fake_zhihu_readback(_ctx: Any, _url: str, screenshot_path: Path, cover_path: Path | None = None) -> dict[str, Any]:
        _write_png(screenshot_path, 640, 360)
        return {
            "draft_title": ARTICLE_TITLE,
            "body_chars": 950,
            "zhimg_count": 1,
            "broken_imgs": [],
            "table_count": 0,
            "has_raw_pipe_table": False,
            "cover_ok": True,
            "cover_src": "https://pic1.zhimg.com/fake-cover.png",
            "screenshot": str(screenshot_path),
        }

    def _fake_csdn_readback(_ctx: Any, *, draft_url: str, expected_title: str, screenshot_path: Path, **_kw: Any) -> dict[str, Any]:
        _write_png(screenshot_path, 640, 360)
        return {
            "ok": True,
            "title_ok": True,
            "body_ok": True,
            "images_ok": True,
            "cover_ok": True,
            "draft_url": draft_url,
            "observed_title": expected_title,
            "screenshot": str(screenshot_path),
        }

    def _fake_toutiao_readback(_ctx: Any, _url: str, expected_title: str, _n: int, _cover: Path, screenshot_path: Path) -> dict[str, Any]:
        _write_png(screenshot_path, 640, 360)
        return {
            "ok": True,
            "title_ok": True,
            "body_ok": True,
            "imgs_ok": True,
            "cover_ok": True,
            "observed_title": expected_title,
            "screenshot": str(screenshot_path),
        }

    def _fake_weibo_readback(_ctx: Any, url: str, screenshot_path: Path, cover_path: Path | None = None) -> dict[str, Any]:
        _write_png(screenshot_path, 640, 360)
        return {
            "url": url,
            "is_login_page": False,
            "title": ARTICLE_TITLE,
            "body_len": 950,
            "img_count": 1,
            "has_cover": True,
            "cover_src": "https://wx1.sinaimg.cn/fake-cover.png",
        }

    def _fake_toutiao_upload(_page: Any, img_file: Path) -> str:
        from contentops.platforms import delivery_gate

        url = "https://p3-sign.toutiaoimg.com/fake-1.png"
        delivery_gate.register_uploaded_url("toutiao", img_file, url)
        return url

    def _fake_juejin_push(*, readback_screenshot: Path, **_kw: Any) -> dict[str, Any]:
        _write_png(readback_screenshot, 640, 360)
        return {
            "ok": True,
            "draft_id": "900005",
            "draft_url": "https://juejin.cn/editor/drafts/900005",
            "uploaded_images": ["https://p3-juejin.byteimg.com/fake-1.png"],
            "readback": {"ok": True, "title_ok": True, "body_ok": True},
        }

    fake_juejin_probe = lambda _profile: {"ok": True, "user_name": "X超玩·1024", "user_id": "1024"}
    fake_popup_accounts = {
        "知乎": {"logged_in": True, "username": "X超玩·1024", "status": "X超玩·1024"},
        "CSDN": {"logged_in": True, "username": "X超玩·1024", "status": "X超玩·1024"},
        "头条": {"logged_in": True, "username": "X超玩·1024", "status": "X超玩·1024"},
        "微博": {"logged_in": True, "username": "X超玩·1024", "status": "X超玩·1024"},
    }

    with contextlib.ExitStack() as stack:
        for cm in (
            patch.dict(sys.modules, {"playwright": types.ModuleType("playwright"), "playwright.sync_api": fake_pw_mod}),
            patch.object(batch_deliver, "ROOT", tmp_root),
            patch.object(gzh_deliver, "VALIDATOR", fake_validator),
            patch.object(gzh_deliver, "WRAP_PREVIEW", fake_wrapper),
            patch.object(gzh_deliver, "DEFAULT_WECHAT_ENV", fake_wechat_env),
            patch.object(gzh_deliver, "ATTEMPT_ROOT", attempts_dir / "wechat"),
            patch.object(gzh_deliver, "_run_py", _fake_gzh_run_py),
            patch.object(wechat_draft_cli, "_run_transport", _fake_wechat_run_transport),
            patch.object(draft_attempts, "ATTEMPT_ROOT", attempts_dir / "platforms"),
            patch.object(wcs_bridge, "bridge_session", _fake_bridge_session),
            patch.object(wcs_bridge, "ensure_playwright_browsers_path", lambda *_a, **_k: None),
            patch.object(wcs_bridge, "probe_logged_in_accounts", lambda _c, _e: fake_popup_accounts),
            patch.object(wcs_bridge, "preupload_images", _fake_preupload),
            patch.object(wcs_bridge, "run_cli", _fake_run_cli),
            patch.object(zhihu_deliver, "preupload_images", _fake_preupload),
            patch.object(zhihu_deliver, "run_cli", _fake_run_cli),
            patch.object(zhihu_deliver, "_readback_zhihu_draft", _fake_zhihu_readback),
            patch.object(csdn_deliver, "preupload_images", _fake_preupload),
            patch.object(csdn_deliver, "run_cli", _fake_run_cli),
            patch.object(csdn_deliver, "verify_csdn_draft_readback", _fake_csdn_readback),
            patch.object(toutiao_deliver, "_render_preview_png", lambda _h, dst: _write_png(dst, 640, 360)),
            patch.object(toutiao_deliver, "_probe_toutiao_auth", lambda _c, page=None: {"logged_in": True, "err_no": 0, "user_id": "1024", "screen_name": "X超玩·1024"}),
            patch.object(toutiao_deliver, "_upload_image_to_toutiao", _fake_toutiao_upload),
            patch.object(toutiao_deliver, "run_cli", _fake_run_cli),
            patch.object(toutiao_deliver, "_verify_draft_readback", _fake_toutiao_readback),
            patch.object(weibo_deliver, "_launch_browser_readback", _fake_weibo_readback),
            patch.object(juejin_delivery, "probe_juejin_login", fake_juejin_probe),
            patch.object(juejin_deliver, "probe_juejin_login", fake_juejin_probe),
            patch.object(juejin_deliver, "push_juejin_draft", _fake_juejin_push),
        ):
            stack.enter_context(cm)
        # 1) batch_deliver dry-run over manifest
        out_dry = io.StringIO()
        with contextlib.redirect_stdout(out_dry):
            rc_batch_dry = batch_deliver.main(["--manifest", str(manifest_path), "--account", ACCOUNT_SLUG])
        assert rc_batch_dry == 0, out_dry.getvalue()
        batch_preview = json.loads((batch_dir / "batch-delivery-preview.json").read_text(encoding="utf-8"))
        assert batch_preview["status"] == "DRY_RUN_READY", batch_preview
        assert batch_preview["succeeded"] == 7, batch_preview
        assert batch_preview["failed"] == 0, batch_preview
        assert batch_preview["bridge_sessions_opened"] == 0, batch_preview
        assert not (batch_dir / "batch-delivery-receipt.json").exists()

        # 1b) Independent named human handoff review of each non-X local preview.
        for pid in ALL_PLATFORMS:
            if pid == "x":
                continue
            accepted = graphic_daily.handoff_review(
                tmp_root, manifest_path, pid, ACCOUNT_SLUG, "Fixture Handoff Reviewer", confirm=True,
            )
            assert accepted["handoff_review"]["handoff_kind"] == "LOCAL_PREVIEW"
            # The separate named-human batch confirmation the execute flags must match.
            confirmed = graphic_daily.draft_confirmation(
                tmp_root, manifest_path, pid, ACCOUNT_SLUG, confirmed_by="Fixture Human",
                observed_handle="1024", confirm=True,
            )
            assert confirmed["status"] == "RECORDED"

        # 2) batch_deliver --execute across all 4 stages with real deliverers
        confirm_args: list[str] = []
        for pid in ALL_PLATFORMS:
            confirm_args.extend(["--confirm-account", f"{pid}:1024"])
        out_exec = io.StringIO()
        with contextlib.redirect_stdout(out_exec):
            rc_batch_exec = batch_deliver.main(
                ["--manifest", str(manifest_path), "--account", ACCOUNT_SLUG, *confirm_args,
                 "--confirmed-by", "Fixture Human", "--execute"]
            )
        assert rc_batch_exec == 0, out_exec.getvalue()
        batch_receipt = json.loads((batch_dir / "batch-delivery-receipt.json").read_text(encoding="utf-8"))
        assert batch_receipt["status"] == "BATCH_VERIFIED", batch_receipt
        assert batch_receipt["succeeded"] == 7, batch_receipt
        assert batch_receipt["failed"] == 0, batch_receipt
        assert batch_receipt["bridge_sessions_opened"] == 1, batch_receipt

    # Verify all 7 canonical verified receipts exist, are separated from preview/attempt, and are sanitized.
    for platform in ALL_PLATFORMS:
        canonical = _receipt_path_for(platform, targets[platform], x_id)
        assert canonical.is_file(), f"{platform} missing canonical verified receipt {canonical}"
        receipt = json.loads(canonical.read_text(encoding="utf-8"))
        _assert_sanitized_receipt(receipt, tmp_root=tmp_root, label=f"{platform}-canonical")
        assert receipt["upstream_gate"] == "APPROVED", (platform, receipt)
        assert receipt["writing_context_gate"] == "READY", (platform, receipt)
        if platform == "x":
            assert receipt["status"] == "READY"
            assert receipt["handoff_ready"] is True
            assert receipt["gate"]["outcome"] == "MANUAL_ONLY"
        elif platform == "wechat_article":
            assert receipt["status"] == "DRAFT_CREATED"
            assert receipt["readback"]["ok"] is True
        else:
            assert receipt["status"] == "DRAFT_VERIFIED", (platform, receipt)


@register_test
def test_negative_missing_or_stale_creator_grill_blocks_delivery(tmp_path: Path) -> None:
    """Missing or edited (stale) creator_grill must block delivery with CREATOR_GRILL_REQUIRED."""
    batch_dir = tmp_path / "grill-neg"
    research_dir = batch_dir / "research"
    research_state = _seed_research_and_grill(research_dir, approve_research=True, confirm_grill=False)
    target_dir = _seed_platform_target(
        batch_dir / "targets" / "zhihu",
        "zhihu",
        "../../research",
        research_sha256=str(research_state["artifacts_sha256"]),
        content_id="20261226-zhihu-grill",
    )

    # Case 1: Missing creator_grill
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc_missing = zhihu_deliver.main(["--project", str(target_dir), "--require-upstream-review"])
    assert rc_missing == 2, buf.getvalue()
    attempt = target_dir / "zhihu-delivery-receipt-attempt.json"
    assert attempt.is_file()
    assert not (target_dir / "zhihu-delivery-receipt.json").exists()
    receipt = json.loads(attempt.read_text(encoding="utf-8"))
    assert receipt["status"] == "BLOCKED", receipt
    assert receipt["failed_stage"] == "upstream_review", receipt
    assert any(str(b).startswith("CREATOR_GRILL_REQUIRED") for b in receipt.get("blockers") or []), receipt
    _assert_sanitized_receipt(receipt, tmp_root=tmp_path, label="zhihu-grill-missing")

    # Case 2: Confirmed then tampered (STALE) creator_grill
    grill_path = research_dir / creator_grill.GRILL_FILE
    grill_path.write_text(
        "# Creator POV Grill\n\n"
        "## Q1 — stance\n- **问题**：哪条工程判断最反直觉？\n"
        "- **我的回答**：把七平台门禁做成离线秒级回归，比每次真机手点一遍更能提前挡住缺陷。\n\n"
        "## Q2 — experience\n- **问题**：实际踩过什么坑？\n"
        "- **我的回答**：我们曾因缺少离线全链路门禁，导致未审图路径上线前漏测并直接报错。\n\n"
        "## Q3 — tradeoff\n- **问题**：什么时候应该劝退？\n"
        "- **我的回答**：只要账号身份未核验或图片未视觉审阅，宁可退回人工卡片也绝不硬推草稿。\n",
        encoding="utf-8",
    )
    creator_grill.confirm_creator_grill(
        research_dir, reviewer="FixtureReviewer", opinion="Confirmed before tamper"
    )
    # Tamper after confirmation -> must go STALE and block.
    grill_path.write_text(grill_path.read_text(encoding="utf-8") + "\n未经重新签名的篡改内容。\n", encoding="utf-8")

    buf2 = io.StringIO()
    with contextlib.redirect_stdout(buf2):
        rc_stale = zhihu_deliver.main(["--project", str(target_dir), "--require-upstream-review"])
    assert rc_stale == 2, buf2.getvalue()
    receipt2 = json.loads(attempt.read_text(encoding="utf-8"))
    assert receipt2["status"] == "BLOCKED", receipt2
    assert receipt2["failed_stage"] == "upstream_review", receipt2
    assert "CREATOR_GRILL_REQUIRED:STALE" in (receipt2.get("blockers") or []), receipt2
    _assert_sanitized_receipt(receipt2, tmp_root=tmp_path, label="zhihu-grill-stale")


@register_test
def test_negative_missing_reference_url_vs_master_article_blocks_delivery(tmp_path: Path) -> None:
    """Omitting a reference URL from shared/master-article.md must trigger REFERENCE_LINKS_MISSING."""
    tmp_root = (tmp_path / "repo").resolve()
    _seed_tmp_repo_support(tmp_root)
    batch_dir = tmp_root / "projects" / "_local" / "20261226-parity"
    research_dir = batch_dir / "research" / ACCOUNT_SLUG
    research_state = _seed_research_and_grill(research_dir, approve_research=True, confirm_grill=True)

    master_article = batch_dir / "shared" / "master-article.md"
    master_article.parent.mkdir(parents=True, exist_ok=True)
    master_article.write_text(
        f"# {ARTICLE_TITLE}\n\n来源：{REF_URL_1}\n仓库：{REF_URL_2}\n",
        encoding="utf-8",
    )
    target_dir = _seed_platform_target(
        batch_dir / "targets" / "zhihu",
        "zhihu",
        f"../../research/{ACCOUNT_SLUG}",
        research_sha256=str(research_state["artifacts_sha256"]),
        content_id="20261226-zhihu-parity",
        include_ref_2=False,
    )
    (batch_dir / "daily-manifest.json").write_text(
        json.dumps(
            {
                "schema": "contentops.graphic-daily/v1",
                "editorial": {
                    ACCOUNT_SLUG: {
                        "research_project": research_dir.relative_to(tmp_root).as_posix(),
                    }
                },
                "targets": [
                    {
                        "platform": "zhihu",
                        "account": ACCOUNT_SLUG,
                        "project": target_dir.relative_to(tmp_root).as_posix(),
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    brief = graphic_brief.load_delivery_brief(target_dir, "zhihu")
    val = graphic_brief.validate_delivery_brief(brief, "zhihu", target_dir, root=tmp_root)
    up = graphic_brief.upstream_review_state(target_dir, brief, require=True, root=tmp_root)

    assert val.ok is False, val.as_dict()
    assert "REFERENCE_LINKS_MISSING:1" in val.blockers, val.blockers
    assert up["ok"] is False, up
    assert up["status"] == "BLOCKED", up
    assert "REFERENCE_LINKS_MISSING:1" in up["blockers"], up["blockers"]
    assert up["reference_link_parity"]["ok"] is False, up["reference_link_parity"]
    assert REF_URL_2 in (up["reference_link_parity"].get("missing_urls") or []), up["reference_link_parity"]


@register_test
def test_negative_internal_metadata_leak_in_prose_blocks_delivery(tmp_path: Path) -> None:
    """Leaking internal governance fields (production_ready: false) into prose must block delivery."""
    batch_dir = tmp_path / "metadata-leak"
    research_dir = batch_dir / "research"
    research_state = _seed_research_and_grill(research_dir, approve_research=True, confirm_grill=True)
    target_dir = _seed_platform_target(
        batch_dir / "targets" / "csdn",
        "csdn",
        "../../research",
        research_sha256=str(research_state["artifacts_sha256"]),
        content_id="20261226-csdn-leak",
        leak_metadata=True,
    )

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = csdn_deliver.main(["--project", str(target_dir), "--require-upstream-review"])

    assert rc == 2, f"Expected metadata leak to block delivery, got rc={rc}: {buf.getvalue()}"
    attempt = target_dir / "csdn-delivery-receipt-attempt.json"
    assert attempt.is_file(), "Expected blocked attempt receipt"
    assert not (target_dir / "csdn-delivery-receipt.json").exists(), "Blocked run must not write canonical receipt"
    receipt = json.loads(attempt.read_text(encoding="utf-8"))
    assert receipt["status"] == "BLOCKED", receipt
    assert any(str(b).startswith("INTERNAL_METADATA_LEAK:") for b in receipt.get("blockers") or []), receipt
    _assert_sanitized_receipt(receipt, tmp_root=tmp_path, label="csdn-metadata-leak")


@register_test
def test_negative_toutiao_unreviewed_generated_image_fails_closed(tmp_path: Path) -> None:
    """Toutiao --regen-cover writing an unreviewed generated image must fail closed, never UnboundLocalError."""
    batch_dir = tmp_path / "toutiao-img-review"
    research_dir = batch_dir / "research"
    research_state = _seed_research_and_grill(research_dir, approve_research=True, confirm_grill=True)
    target_dir = _seed_platform_target(
        batch_dir / "targets" / "toutiao",
        "toutiao",
        "../../research",
        research_sha256=str(research_state["artifacts_sha256"]),
        content_id="20261226-toutiao-neg",
    )

    def _fake_regen_cover(_platform: str, *, cover_path: Path, **_kwargs: Any) -> dict[str, Any]:
        _write_png(cover_path, 1600, 900, (90, 20, 20))
        digest = hashlib.sha256(cover_path.read_bytes()).hexdigest()
        sidecar = cover_path.with_suffix(cover_path.suffix + ".receipt.json")
        gen_receipt = {
            "schema": image_router.RECEIPT_SCHEMA,
            "ok": True,
            "platform": "toutiao",
            "asset_kind": "cover",
            "requested_order": ["codex", "minimax", "html"],
            "provider_used": "html",
            "strategy_id": "html-cover",
            "sha256": digest,
            "production_ready": False,
        }
        sidecar.write_text(json.dumps(gen_receipt, ensure_ascii=False, indent=2), encoding="utf-8")
        return gen_receipt

    buf = io.StringIO()
    with patch.object(toutiao_deliver.image_router, "ensure_cover", _fake_regen_cover), \
         contextlib.redirect_stdout(buf):
        # Direct CLI execute is refused at the formal boundary; the internal
        # runtime must still fail closed on an unreviewed regenerated image.
        rc = toutiao_deliver._deliver(
            project_dir=target_dir, require_upstream_review=True, skip_preview_png=True,
            execute=True, regen_cover=True, emit=False,
        ).returncode

    assert rc == 2, f"Expected fail-closed exit code 2, got {rc}: {buf.getvalue()}"
    attempt = target_dir / "toutiao-delivery-receipt-attempt.json"
    canonical = target_dir / "toutiao-delivery-receipt.json"
    assert attempt.is_file(), "Expected blocked attempt receipt to be written"
    assert not canonical.exists(), "Blocked run must never write canonical receipt"
    receipt = json.loads(attempt.read_text(encoding="utf-8"))
    assert receipt["status"] == "BLOCKED", receipt
    assert receipt["failed_stage"] == "image_review", receipt
    assert ({"VISUAL_BYTES_CHANGED", "VISUAL_HUMAN_REVIEW_REQUIRED", "IMAGE_VISUAL_REVIEW_REQUIRED"}
            & set(receipt.get("blockers") or [])), receipt
    assert isinstance(receipt.get("gate"), dict) and receipt["gate"].get("outcome") == "REFUSED", receipt
    _assert_sanitized_receipt(receipt, tmp_root=tmp_path, label="toutiao-image-review-blocked")


def main() -> int:
    t0 = time.monotonic()
    for name, fn in TESTS:
        step_t0 = time.monotonic()
        with tempfile.TemporaryDirectory() as td:
            fn(Path(td))
        elapsed = time.monotonic() - step_t0
        print(f"[ OK ] {name} ({elapsed:.2f}s)")
    total = time.monotonic() - t0
    print(f"All {len(TESTS)} offline graphic E2E tests passed in {total:.2f}s.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
