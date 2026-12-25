"""Offline tests for the shared delivery brief, account lock and upstream hook."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.platforms import graphic_brief  # noqa: E402
from contentops.workflow import copy_review, creator_grill, preresearch  # noqa: E402


def _write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _valid_brief(platform: str = "zhihu", account: str = "x-superplay-1024") -> dict:
    brief = {
        "schema": graphic_brief.DELIVERY_BRIEF_SCHEMA,
        "platform": platform,
        "account_slug": account,
        "title": "本地跑通多平台图文草稿投递的工程记录",
        "digest": "记录统一简报契约、账号锁与门禁顺序的工程取舍。",
        "pillar": "AI 新物种",
        "article_path": "article.md",
        "creator_grill_required": True,
    }
    if platform == "weibo":
        brief.update({
            "content_id": "20261222-wb-001",
            "lead": "微博不是只有短帖，头条文章草稿需要 16:9 封面和 HTML 正文。",
            "feed_post": "实测把门禁放在渲染之前更稳。\n#AI开发#",
            "cover": "assets/cover.png",
            "images": [{"path": "assets/fig.png", "alt": "示意图"}],
            "red_team": ["核对头条文章编辑器"],
        })
    return brief


def _seed_research(project: Path, *, topic: str = "Delivery brief fixture topic") -> None:
    intent = {
        "schema": preresearch.INTENT_SCHEMA,
        "account_id": "x-superplay-1024",
        "account_profile_version": "acc-x-superplay-1024@v3",
        "route_mode": "USER_TOPIC",
        "topic": topic,
        "evidence_status": "verification_required",
        "approval_status": "pending",
        "target_pipeline": "VIDEO",
        "brief_status": "draft",
        "route_context": {"mode": "USER_TOPIC", "topic_origin": "USER_INPUT"},
        "created_at": "2026-12-22T09:00:00Z",
    }
    folder = project / preresearch.RESEARCH_DIR
    _write(folder / "content-intent.json", intent)
    _write(folder / "project-reading.md", (
        "# Project read-through\n\n"
        "- `docs/RUNBOOK.md` records the stable entry commands.\n"
        "- `scripts/copy_review.py` records the copy decision.\n"
        "- `src/contentops/workflow/copy_review.py` computes the fingerprint.\n\n"
        "## Findings\n\n- A copy decision is bound to a fingerprint.\n"))
    _write(folder / "outline.md", (
        "# Outline\n\n## Topic\n\n- Delivery brief fixture.\n\n"
        "## Video\n\n- One shot.\n\n## Graphic\n\n- One draft.\n\n"
        "## Evidence\n\n- Three sources.\n"))
    _write(folder / "evidence-list.json", {
        "schema": "contentops.precopy-research-evidence/v1",
        "items": [
            {"id": "S1", "kind": "primary", "title": "LoRA paper", "url": "https://arxiv.org/abs/2106.09685"},
            {"id": "S2", "kind": "primary", "title": "QLoRA paper", "url": "https://arxiv.org/abs/2305.14314"},
            {"id": "S3", "kind": "official", "title": "Runbook", "url": "repo://docs/RUNBOOK.md"},
        ],
    })
    _write(folder / "boundary.md", (
        "# Boundary\n\nThis phase does not render or publish.\n"
        "- `production_ready: false`\n- `publish_authorized: false`\n"
        "- Research approval is not copy approval.\n"))
    preresearch.approve(project, reviewer="Fixture Reviewer", opinion="fixture research reviewed")


class DeliveryBriefValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.project = Path(self._tmp.name)

    def test_valid_schema_and_legacy_warning(self):
        brief = _valid_brief()
        validation = graphic_brief.validate_delivery_brief(brief, "zhihu", self.project)
        self.assertTrue(validation.ok, validation.blockers)
        self.assertEqual(validation.schema_state, "VALID")
        self.assertNotIn("LEGACY_UNSCHEMA", validation.warnings)

        legacy = {k: v for k, v in brief.items() if k not in ("schema", "platform", "pillar")}
        validation = graphic_brief.validate_delivery_brief(legacy, "zhihu", self.project)
        self.assertTrue(validation.ok, validation.blockers)
        self.assertEqual(validation.schema_state, "LEGACY_UNSCHEMA")
        self.assertIn("LEGACY_UNSCHEMA", validation.warnings)

    def test_gzh_brief_schema_is_accepted(self):
        brief = {**_valid_brief("wechat_article"), "schema": graphic_brief.GZH_BRIEF_SCHEMA}
        validation = graphic_brief.validate_delivery_brief(brief, "wechat_article", self.project)
        self.assertTrue(validation.ok, validation.blockers)

    def test_unknown_schema_is_blocked(self):
        brief = {**_valid_brief(), "schema": "contentops.unknown/v9"}
        validation = graphic_brief.validate_delivery_brief(brief, "zhihu", self.project)
        self.assertFalse(validation.ok)
        self.assertTrue(any(b.startswith("BRIEF_SCHEMA_UNSUPPORTED") for b in validation.blockers))

    def test_account_lock_blocks_legacy_x_on_five_platforms(self):
        for platform in ("zhihu", "juejin", "toutiao", "csdn", "weibo"):
            for slug in ("x-superplay-1024", "x-superplay-future-intelligence"):
                brief = _valid_brief(platform, slug)
                if slug.endswith("intelligence"):
                    brief["pillar"] = "AI 工程拆解"
                result = graphic_brief.validate_delivery_brief(brief, platform, self.project)
                self.assertTrue(result.ok, result.blockers)
            brief = _valid_brief(platform, "x-superplay-english")
            validation = graphic_brief.validate_delivery_brief(brief, platform, self.project)
            self.assertFalse(validation.ok, platform)
            self.assertTrue(
                any(b.startswith("ACCOUNT_NOT_ALLOWED") for b in validation.blockers),
                (platform, validation.blockers),
            )

    def test_account_brands_and_replay_keys(self):
        from contentops.graphic.wechat_theme import THEMES
        from contentops.platforms import draft_attempts

        keys = set()
        for slug in ("x-superplay-1024", "x-superplay-future-intelligence"):
            self.assertTrue(THEMES[slug]["brand_name"])
            self.assertTrue(THEMES[slug]["accent"])
            for platform in ("zhihu", "juejin", "toutiao", "csdn", "weibo"):
                keys.add(draft_attempts._attempt_key(platform=platform, account=slug, title="Test",
                                                     article=None, article_bytes=b"same", cover=None))
        self.assertEqual(len(keys), 10)

    def test_wechat_article_allows_both_accounts(self):
        pillars = {
            "x-superplay-1024": "AI 新物种",
            "x-superplay-future-intelligence": "AI 工程拆解",
        }
        for account, pillar in pillars.items():
            brief = {**_valid_brief("wechat_article", account), "pillar": pillar}
            validation = graphic_brief.validate_delivery_brief(brief, "wechat_article", self.project)
            self.assertTrue(validation.ok, (account, validation.blockers))

    def test_unknown_account_and_missing_dna_block(self):
        brief = _valid_brief("zhihu", "x-superplay-1024")
        brief["account_slug"] = "no-such-account"
        validation = graphic_brief.validate_delivery_brief(brief, "zhihu", self.project)
        self.assertFalse(validation.ok)
        codes = " | ".join(validation.blockers)
        self.assertIn("ACCOUNT_NOT_ALLOWED", codes)
        self.assertIn("ACCOUNT_DNA_MISSING", codes)

        missing = _valid_brief("zhihu")
        missing["account_slug"] = ""
        validation = graphic_brief.validate_delivery_brief(missing, "zhihu", self.project)
        self.assertIn("ACCOUNT_REQUIRED", validation.blockers)

    def test_dna_platform_roles_authorises_platform(self):
        root = self.project / "root"
        slug = "x-superplay-future-intelligence"
        _write(root / "config" / "accounts" / f"{slug}.json", {
            "schema": "contentops.account-dna/v2",
            "slug": slug,
            "platform_roles": {"gzh": {"role": "Owned Depth Hub", "status": "DERIVED"}},
            "content_pillars": [{"name": "AI 工程拆解"}],
        })
        brief = {**_valid_brief("zhihu", slug), "pillar": "AI 工程拆解"}
        validation = graphic_brief.validate_delivery_brief(brief, "zhihu", self.project, root=root)
        self.assertFalse(validation.ok)
        self.assertTrue(any(b.startswith("PLATFORM_NOT_AUTHORIZED") for b in validation.blockers))
        # gzh role exists for the same custom DNA
        gzh = {**_valid_brief("wechat_article", slug), "pillar": "AI 工程拆解"}
        validation = graphic_brief.validate_delivery_brief(gzh, "wechat_article", self.project, root=root)
        self.assertTrue(validation.ok, validation.blockers)

    def test_pillar_check_is_blocker_for_schema_and_warning_for_legacy(self):
        brief = {**_valid_brief(), "pillar": "不存在的栏目"}
        validation = graphic_brief.validate_delivery_brief(brief, "zhihu", self.project)
        self.assertFalse(validation.ok)
        self.assertIn("PILLAR_NOT_IN_DNA:不存在的栏目", validation.blockers)

        legacy = {k: v for k, v in brief.items() if k != "schema"}
        validation = graphic_brief.validate_delivery_brief(legacy, "zhihu", self.project)
        self.assertTrue(validation.ok, validation.blockers)
        self.assertIn("PILLAR_NOT_IN_DNA:不存在的栏目", validation.warnings)

    def test_publish_authorized_claim_is_refused(self):
        brief = {**_valid_brief(), "publish_authorized": True}
        validation = graphic_brief.validate_delivery_brief(brief, "zhihu", self.project)
        self.assertFalse(validation.ok)
        self.assertTrue(
            any(b.startswith("PUBLISH_AUTHORIZED_CLAIM_REFUSED") for b in validation.blockers))

    def test_escaping_or_missing_title_refs(self):
        brief = {**_valid_brief(), "cover_art": "../outside.png"}
        validation = graphic_brief.validate_delivery_brief(brief, "zhihu", self.project)
        self.assertFalse(validation.ok)
        self.assertTrue(any(b.startswith("REF_ESCAPES_PROJECT") for b in validation.blockers))

        brief = {**_valid_brief(), "title": ""}
        validation = graphic_brief.validate_delivery_brief(brief, "zhihu", self.project)
        self.assertIn("TITLE_MISSING", validation.blockers)


class WeiboBriefProjectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.project = Path(self._tmp.name)
        (self.project / "article.md").write_text("正文内容。", encoding="utf-8")
        (self.project / "assets").mkdir()

    def test_brief_json_is_loaded_and_projected(self):
        brief = _valid_brief("weibo")
        _write(self.project / "brief.json", brief)
        loaded = graphic_brief.load_delivery_brief(self.project, "weibo")
        self.assertEqual(loaded["schema"], graphic_brief.DELIVERY_BRIEF_SCHEMA)
        self.assertEqual(loaded["platform"], "weibo")
        post = graphic_brief.brief_to_weibo_post(loaded)
        self.assertEqual(post["content_id"], "20261222-wb-001")
        self.assertEqual(post["cover"], "assets/cover.png")
        self.assertEqual(post["images"], [{"path": "assets/fig.png", "alt": "示意图"}])

    def test_legacy_weibo_post_projects_into_brief(self):
        _write(self.project / "weibo-post.json", {
            "content_id": "legacy-1",
            "account_slug": "x-superplay-1024",
            "title": "旧版微博输入",
            "lead": "导语",
            "feed_post": "导流\n#话题#",
            "cover": "assets/cover.png",
            "images": [{"path": "assets/fig.png", "alt": "图"}],
        })
        loaded = graphic_brief.load_delivery_brief(self.project, "weibo")
        self.assertEqual(loaded["platform"], "weibo")
        self.assertEqual(loaded["content_id"], "legacy-1")
        validation = graphic_brief.validate_delivery_brief(loaded, "weibo", self.project)
        self.assertTrue(validation.ok, validation.blockers)
        self.assertEqual(validation.schema_state, "LEGACY_UNSCHEMA")

    def test_both_present_equal_prefers_brief_and_disagree_is_ambiguous(self):
        brief = _valid_brief("weibo")
        post = graphic_brief.brief_to_weibo_post(brief)
        _write(self.project / "brief.json", brief)
        _write(self.project / "weibo-post.json", post)
        loaded = graphic_brief.load_delivery_brief(self.project, "weibo")
        self.assertEqual(loaded["schema"], graphic_brief.DELIVERY_BRIEF_SCHEMA)

        changed = dict(post, title="另一个标题")
        _write(self.project / "weibo-post.json", changed)
        with self.assertRaises(graphic_brief.BriefError) as ctx:
            graphic_brief.load_delivery_brief(self.project, "weibo")
        self.assertEqual(ctx.exception.code, "AMBIGUOUS_PROJECT_INPUT")


class UpstreamReviewTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.project = Path(self._tmp.name)
        _write(self.project / "brief.json", _valid_brief())
        _write(self.project / "article.md", "已经审核的交付正文。" * 20)

    def test_current_delivery_brief_requires_upstream_without_cli_flag(self):
        state = graphic_brief.upstream_review_state(self.project, _valid_brief())
        self.assertEqual(state["status"], "BLOCKED")
        self.assertFalse(state["ok"])
        self.assertIn("PRECOPY_RESEARCH_REQUIRED", " | ".join(state["blockers"]))

    def test_require_flag_blocks_without_research_and_copy_review(self):
        state = graphic_brief.upstream_review_state(self.project, _valid_brief(), require=True)
        self.assertEqual(state["status"], "BLOCKED")
        self.assertFalse(state["ok"])
        joined = " | ".join(state["blockers"])
        self.assertIn("PRECOPY_RESEARCH_REQUIRED", joined)
        self.assertIn("COPY_REVIEW_REQUIRED", joined)

    def test_creator_grill_is_a_required_upstream_gate(self):
        _seed_research(self.project)
        state = graphic_brief.upstream_review_state(self.project, _valid_brief())
        self.assertIn("CREATOR_GRILL_REQUIRED:MISSING", state["blockers"])

    def test_legacy_brief_without_grill_marker_keeps_historical_gate_set(self):
        _seed_research(self.project)
        legacy_brief = _valid_brief()
        legacy_brief.pop("creator_grill_required")
        _write(self.project / "brief.json", legacy_brief)
        copy_review.decide_delivery(
            self.project, status_value="APPROVED", reviewer="Fixture Reviewer",
            opinion="Existing review retained", reviewed_at="2026-12-22T10:00:00Z")
        state = graphic_brief.upstream_review_state(self.project, legacy_brief)
        self.assertTrue(state["ok"], state)
        self.assertIsNone(state["creator_grill"])

    def test_daily_manifest_links_target_to_account_research(self):
        repo = self.project / "repo"
        batch = repo / "projects" / "_local" / "20261224"
        target = batch / "targets" / "zhihu"
        research = batch / "research" / "1024"
        target.mkdir(parents=True)
        research.mkdir(parents=True)
        manifest = {
            "schema": "contentops.graphic-daily/v1",
            "editorial": {
                "x-superplay-1024": {"research_project": "projects/_local/20261224/research/1024"},
                "x-superplay-future-intelligence": {"research_project": "projects/_local/20261224/research/future"},
            },
            "targets": [{
                "platform": "zhihu", "account": "x-superplay-1024",
                "project": "projects/_local/20261224/targets/zhihu",
            }],
        }
        _write(batch / "daily-manifest.json", manifest)

        resolved = graphic_brief.resolve_research_project(target, _valid_brief(), root=repo)

        self.assertEqual(resolved, research.resolve())

    def test_shared_master_reference_parity_is_a_delivery_blocker(self):
        repo = self.project / "repo"
        batch = repo / "projects" / "_local" / "20261224"
        target = batch / "targets" / "zhihu"
        target.mkdir(parents=True)
        _write(batch / "shared" / "master-article.md", "来源：https://example.com/primary-source")
        _write(target / "brief.json", _valid_brief())
        _write(target / "article.md", "适配稿没有保留来源链接。" * 20)
        _write(batch / "daily-manifest.json", {
            "schema": "contentops.graphic-daily/v1",
            "editorial": {"x-superplay-1024": {"research_project": ""}},
            "targets": [{
                "platform": "zhihu", "account": "x-superplay-1024",
                "project": "projects/_local/20261224/targets/zhihu",
            }],
        })

        state = graphic_brief.upstream_review_state(target, _valid_brief(), root=repo)

        self.assertIn("REFERENCE_LINKS_MISSING:1", state["blockers"])
        self.assertFalse(state["reference_link_parity"]["ok"])

    def test_internal_metadata_leak_is_a_delivery_blocker(self):
        _write(self.project / "article.md", "production_ready: false\n" + "正文。" * 100)

        state = graphic_brief.upstream_review_state(self.project, _valid_brief())

        self.assertTrue(any(item.startswith("INTERNAL_METADATA_LEAK:") for item in state["blockers"]))

    def test_auto_enabled_by_research_and_copy_review_approval_then_stale(self):
        _seed_research(self.project)
        grill = self.project / creator_grill.GRILL_FILE
        grill.parent.mkdir(parents=True, exist_ok=True)
        grill.write_text(
            "# Creator POV Grill\n\n"
            "## Q1 — stance\n- **问题**：什么判断最反直觉？\n- **我的回答**：我踩过这个坑，明确的失败边界比堆更多自动化重要得多。\n\n"
            "## Q2 — experience\n- **问题**：具体踩过什么坑？\n- **我的回答**：我们之前因为没有留下回滚点，连续排查了两个小时才恢复。\n\n"
            "## Q3 — tradeoff\n- **问题**：什么时候应该劝退？\n- **我的回答**：低延迟和不可回滚场景我会劝退，直接用确定性流程更稳。\n",
            encoding="utf-8",
        )
        creator_grill.confirm_creator_grill(
            self.project, reviewer="Fixture Reviewer", opinion="Creator answers reviewed"
        )
        state = graphic_brief.upstream_review_state(self.project, _valid_brief())
        self.assertEqual(state["status"], "BLOCKED")
        self.assertTrue(any(b.startswith("COPY_REVIEW_REQUIRED") for b in state["blockers"]))

        copy_review.decide_delivery(
            self.project, status_value="APPROVED", reviewer="Fixture Reviewer",
            opinion="read the delivery copy", reviewed_at="2026-12-22T10:00:00Z")
        state = graphic_brief.upstream_review_state(self.project, _valid_brief())
        self.assertEqual(state["status"], "APPROVED", state)
        self.assertTrue(state["ok"])

        _write(self.project / "article.md", "批准后被修改的正文。" * 20)
        status = copy_review.delivery_review_status(self.project)
        self.assertEqual(status["state"], "STALE")
        state = graphic_brief.upstream_review_state(self.project, _valid_brief())
        self.assertEqual(state["status"], "BLOCKED")
        self.assertIn("COPY_REVIEW_STALE", state["blockers"])

    def test_delivery_copy_fingerprint_leaves_legacy_fingerprint_untouched(self):
        legacy = self.project / "legacy"
        _write(legacy / "draft.md", "# draft\n")
        _write(legacy / "graphic-input.json", {"images": []})
        before = copy_review.copy_fingerprint(legacy)
        _write(legacy / "brief.json", _valid_brief())
        _write(legacy / "article.md", "正文")
        self.assertEqual(copy_review.copy_fingerprint(legacy), before)
        self.assertNotEqual(
            copy_review.delivery_copy_fingerprint(legacy),
            copy_review.delivery_copy_fingerprint(self.project),
        )


class UpstreamProjectionTests(unittest.TestCase):
    def setUp(self) -> None:
        import shutil

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name) / "repo"
        shutil.copytree(ROOT / "config" / "accounts", self.repo / "config" / "accounts")
        self.upstream = self.repo / "projects" / "_local" / "20261224" / "research" / "upstream-project"
        (self.upstream / "02_draft").mkdir(parents=True)
        _write(self.upstream / "00_brief" / "brief.json", {
            "schema": "contentops.content-brief/v1",
            "intent": {
                "schema": preresearch.INTENT_SCHEMA,
                "account_id": "x-superplay-1024",
                "account_profile_version": "acc-x-superplay-1024@v3",
                "route_mode": "USER_TOPIC",
                "topic": "上游路由话题",
                "evidence_status": "verification_required",
                "approval_status": "pending",
                "target_pipeline": "VIDEO",
                "brief_status": "draft",
                "route_context": {"mode": "USER_TOPIC", "topic_origin": "USER_INPUT"},
                "created_at": "2026-12-22T09:00:00Z",
            },
            "candidate": {"thesis": "上游候选论点摘要"},
        })
        _write(self.upstream / "00_brief" / "graphic-brief.json", {
            "schema": "contentops.graphic-brief/v1",
            "title": "上游图文标题",
            "platform": "wechat_article",
        })
        _write(self.upstream / "02_draft" / "draft.md", "# 上游图文标题\n\n第一段正文。\n")
        _seed_research(self.upstream, topic="上游路由话题")

    def test_project_from_upstream_binds_digests_and_detects_staleness(self):
        brief = graphic_brief.project_from_upstream(self.upstream, root=self.repo)
        self.assertEqual(brief["schema"], graphic_brief.DELIVERY_BRIEF_SCHEMA)
        self.assertEqual(brief["platform"], "wechat_article")
        self.assertEqual(brief["account_slug"], "x-superplay-1024")
        self.assertEqual(brief["title"], "上游图文标题")
        self.assertIn("upstream", brief)
        binding = brief["upstream"]
        self.assertEqual(
            binding["source_project"],
            "projects/_local/20261224/research/upstream-project",
        )
        self.assertEqual(binding["source_project_ref_schema"], "repo-relative/v1")
        self.assertIn("route_brief_sha256", binding)
        self.assertIn("research_artifacts_sha256", binding)
        self.assertIn("copy_sha256", binding)

        # Target directory separate from upstream resolves repo-relative binding cleanly.
        target_dir = self.repo / "projects" / "_local" / "20261224" / "targets" / "wechat_article"
        target_dir.mkdir(parents=True)
        _write(target_dir / "brief.json", brief)
        # Missing writing-context receipt blocks newly built brief (L5).
        missing_ctx = graphic_brief.validate_delivery_brief(
            brief, "wechat_article", target_dir, root=self.repo,
        )
        self.assertFalse(missing_ctx.ok)
        self.assertIn("WRITING_CONTEXT_REQUIRED", missing_ctx.blockers)

        graphic_brief.record_writing_context(
            target_dir, "x-superplay-1024", "wechat_article", root=self.repo,
        )
        validation = graphic_brief.validate_delivery_brief(
            brief, "wechat_article", target_dir, root=self.repo, preparation_only=True,
        )
        self.assertTrue(validation.ok, validation.blockers)
        self.assertFalse(graphic_brief.validate_delivery_brief(
            brief, "wechat_article", target_dir, root=self.repo,
        ).ok)

        # Editing the upstream router brief makes the binding stale even from a separate target dir.
        route = json.loads((self.upstream / "00_brief" / "brief.json").read_text(encoding="utf-8"))
        route["candidate"]["thesis"] = "改写后的上游摘要"
        _write(self.upstream / "00_brief" / "brief.json", route)
        validation = graphic_brief.validate_delivery_brief(
            brief, "wechat_article", target_dir, root=self.repo,
        )
        self.assertFalse(validation.ok)
        self.assertIn("UPSTREAM_BINDING_STALE:route_brief_sha256", validation.blockers)

        # Refuses upstream project outside the configured repository root.
        outside = Path(self._tmp.name) / "outside-upstream"
        outside.mkdir()
        _write(outside / "00_brief" / "graphic-brief.json", {
            "platform": "zhihu", "account_slug": "x-superplay-1024", "title": "Outside",
        })
        with self.assertRaises(graphic_brief.BriefBuildError):
            graphic_brief.project_from_upstream(outside, root=self.repo)

    def test_cli_builds_dna_bound_brief_and_refuses_bad_pillar(self):
        from unittest.mock import patch
        import graphic_brief as cli

        out = self.repo / "out" / "brief.json"
        rc = cli.main([
            "--platform", "zhihu", "--account", "x-superplay-1024",
            "--topic", "统一简报", "--pillar", "AI 新物种",
            "--title", "统一简报标题", "--digest", "摘要", "--out", str(out),
        ])
        self.assertEqual(rc, 0)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], graphic_brief.DELIVERY_BRIEF_SCHEMA)
        self.assertEqual(data["platform"], "zhihu")
        self.assertEqual(data["pillar"], "AI 新物种")

        bad = self.repo / "bad.json"
        rc = cli.main([
            "--platform", "zhihu", "--account", "x-superplay-1024",
            "--topic", "统一简报", "--pillar", "不存在", "--out", str(bad),
        ])
        self.assertEqual(rc, 2)
        self.assertFalse(bad.exists())

        rc = cli.main([
            "--platform", "zhihu", "--account", "x-superplay-english",
            "--topic", "统一简报", "--out", str(bad),
        ])
        self.assertEqual(rc, 2)

        projected = self.repo / "projects" / "_local" / "20261224" / "targets" / "projected" / "brief.json"
        with patch.object(cli, "ROOT", self.repo):
            rc = cli.main(["--from-upstream", str(self.upstream), "--out", str(projected)])
        self.assertEqual(rc, 0)
        projected_data = json.loads(projected.read_text(encoding="utf-8"))
        self.assertIn("upstream", projected_data)
        self.assertEqual(projected_data["platform"], "wechat_article")
        self.assertEqual(
            projected_data["upstream"]["source_project"],
            "projects/_local/20261224/research/upstream-project",
        )

    def test_cli_cp1252_stdout_still_emits_parseable_json(self):
        """Windows CI uses charmap/cp1252. Chinese pillar and error text must not crash."""
        import io

        import graphic_brief as cli

        class _Cp1252(io.TextIOBase):
            encoding = "cp1252"

            def __init__(self):
                self.chunks = []

            def write(self, text):
                text.encode("cp1252")
                self.chunks.append(text)
                return len(text)

            def reconfigure(self, **_kwargs):
                raise OSError("cp1252 console cannot be reconfigured")

        out_stream = _Cp1252()
        err_stream = _Cp1252()
        out = Path(self._tmp.name) / "cp1252" / "brief.json"
        previous = sys.stdout, sys.stderr
        sys.stdout, sys.stderr = out_stream, err_stream
        try:
            rc = cli.main([
                "--platform", "zhihu", "--account", "x-superplay-1024",
                "--topic", "统一简报", "--pillar", "AI 新物种",
                "--title", "统一简报标题", "--digest", "摘要", "--out", str(out),
            ])
            self.assertEqual(rc, 0)
            payload = json.loads("".join(out_stream.chunks))
            self.assertEqual(payload["pillar"], "AI 新物种")
            self.assertTrue(payload["ok"])
            written = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(written["pillar"], "AI 新物种")

            bad = Path(self._tmp.name) / "cp1252-bad.json"
            rc = cli.main([
                "--platform", "zhihu", "--account", "x-superplay-1024",
                "--topic", "统一简报", "--pillar", "不存在", "--out", str(bad),
            ])
            self.assertEqual(rc, 2)
            self.assertTrue(err_stream.chunks)
            self.assertFalse(bad.exists())
        finally:
            sys.stdout, sys.stderr = previous


if __name__ == "__main__":
    unittest.main()
