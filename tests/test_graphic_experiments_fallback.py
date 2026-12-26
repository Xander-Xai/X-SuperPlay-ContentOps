"""Wave 2 Track B regressions: graphic experiments, manual fallback cards, self-test guards."""
import argparse
import contextlib
import csv
import hashlib
import json
import sys
import tempfile
import types
import unittest
from datetime import date, datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "scripts", ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import batch_deliver  # noqa: E402
import editorial_experiments as experiments  # noqa: E402
import editorial_feedback as feedback  # noqa: E402
import platform_delivery  # noqa: E402
import platform_learning_loop as learning  # noqa: E402
from contentops.platforms import graphic_brief, graphic_specs, wcs_bridge  # noqa: E402
from contentops.graphic import toutiao_theme  # noqa: E402


def _fake_bridge_modules():
    fake_pw_mod = types.ModuleType("playwright.sync_api")

    @contextlib.contextmanager
    def _fake_sync_pw():
        yield object()

    fake_pw_mod.sync_playwright = _fake_sync_pw

    @contextlib.contextmanager
    def _fake_bridge(pw, *, open_url="about:blank", refresh_token=False, profile_dir=None):
        yield {"token": "tok", "ext_id": "ext", "context": object()}

    return fake_pw_mod, _fake_bridge


class GraphicExperimentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.d = self.base / "ops"
        self.m = self.base / "metrics"
        feedback.init_links(self.d)
        learning.initialize(self.m)
        # Dates are relative to today (UTC) so the preregistration window
        # ("start must not be in the past") never expires as the clock moves.
        self.today = datetime.now(timezone.utc).date()
        self.start_day = self.today + timedelta(days=1)
        self.end_day = self.start_day + timedelta(days=6)
        self.start = self.start_day.isoformat()
        self.end = self.end_day.isoformat()
        self.published_at = self.start_day.isoformat() + "T10:00:00+08:00"
        self.observed_at = (self.start_day + timedelta(days=1)).isoformat() + "T10:00:00+08:00"

    def _kw(self, platform, account, **changes):
        kw = dict(experiment="gexp", account=account, platform=platform, topic="agent",
                  variable="title", a="标题A：实测记录", b="标题B：结论先行",
                  hypothesis="比较两种标题表达", start=self.start, end=self.end,
                  reviewer="Fixture", confirmed=True, today=self.today)
        kw.update(changes)
        return kw

    def test_graphic_plan_covers_all_seven_platforms_with_immutable_dna(self):
        for platform in graphic_specs.platform_ids():
            account = graphic_brief.allowed_accounts(platform)[0]
            import editorial_ops as ops
            raw = ops.ROOT / "config" / "accounts" / (ops.slug(account) + ".json")
            expected = hashlib.sha256(raw.read_bytes()).hexdigest()
            record = experiments.create(
                self.d, **self._kw(platform, account, experiment="gexp-" + platform), format="graphic")
            self.assertEqual(record["format"], "graphic")
            self.assertEqual(record["content_format"], experiments.graphic_content_format(platform))
            self.assertEqual(record["dna_sha256"], expected)
            self.assertEqual(record["minimum_valid_per_arm"], 5)
            self.assertFalse(record["publish_authorized"])
            self.assertFalse(record["dna_changed"])
        with self.assertRaises(ValueError):
            experiments.create(self.d, **self._kw("zhihu", "x-superplay-english"), format="graphic")
        with self.assertRaises(ValueError):
            experiments.create(self.d, **self._kw("zhihu", "x-superplay-1024", variable="duration"), format="graphic")

    def test_video_path_and_x_graphic_dna_scope(self):
        video = experiments.create(self.d, **self._kw(
            "bilibili", "x-superplay-future-intelligence", experiment="vexp", variable="hook"), format="video")
        self.assertEqual(video["format"], "video")
        self.assertEqual(video["content_format"], "video")
        with self.assertRaisesRegex(ValueError, "video pilot only"):
            experiments.create(self.d, **self._kw("xiaohongshu", "x-superplay-1024", experiment="vbad"), format="video")
        x_dna = experiments.dna_hash("x-superplay-english", "x", format="graphic")
        self.assertEqual(len(x_dna), 64)
        with self.assertRaises(ValueError):
            experiments.dna_hash("x-superplay-english", "zhihu", format="graphic")

    def test_graphic_cli_plan_and_review_descriptive_only(self):
        with contextlib.redirect_stdout(StringIO()):
            rc = experiments.main([
                "plan", "--data-dir", str(self.d), "--experiment", "gexp",
                "--account", "x-superplay-1024", "--platform", "zhihu", "--topic", "agent",
                "--variable", "title", "--a", "标题A", "--b", "标题B",
                "--hypothesis", "比较表达", "--start", self.start, "--end", self.end,
                "--reviewer", "Fixture", "--confirm", "--format", "graphic",
            ])
        self.assertEqual(rc, 0)
        plan = json.loads((self.d / "experiment-gexp.json").read_text(encoding="utf-8"))
        self.assertEqual(plan["content_format"], "article")

        for n in range(10):
            arm = "a" if n < 5 else "b"
            ident, url = str(n), "https://example.org/article/" + str(n)
            row = dict(content_id=ident, post_url=url, platform="zhihu",
                       account_alias="x-superplay-1024", content_format="article", discovery_source="search",
                       topic_cluster="agent", experiment_id="gexp",
                       published_at=self.published_at, publish_status="reported_published")
            self._append_csv(self.m / "content-index.csv", learning.INDEX_COLUMNS, row)
            snap = {k: v for k, v in row.items() if k in learning.SNAPSHOT_COLUMNS}
            snap.update(observed_at=self.observed_at, window="T+24H",
                        metric_definition_version="native_v1", organic_paid="organic", data_access="available",
                        metric_source="native_manual", views_or_reads="200",
                        saves="5" if arm == "a" else "12")
            self._append_csv(self.m / "metric-snapshots.csv", learning.SNAPSHOT_COLUMNS, snap)
            self._append_csv(self.d / "experiment-links.csv", feedback.LINKS,
                             dict(content_id=ident, post_url=url, experiment_id="gexp",
                                  variable="title", variant=arm))

        report = experiments.review(self.d, self.m, experiment="gexp", reviewer="Fixture", confirmed=True)
        self.assertEqual(report["status"], "DESCRIPTIVE_ONLY")
        self.assertEqual(report["format"], "graphic")
        self.assertEqual(report["observed_priority"], "b")
        self.assertFalse(report["publish_authorized"])
        self.assertFalse(report["dna_changed"])
        with patch.object(experiments, "dna_hash", return_value="different"):
            with self.assertRaises(ValueError):
                experiments.review(self.d, self.m, experiment="gexp", reviewer="Fixture", confirmed=True)

    @staticmethod
    def _append_csv(path, cols, row):
        with path.open("a", encoding="utf-8", newline="") as f:
            csv.DictWriter(f, fieldnames=cols).writerow(row)


class ManualFallbackCardTests(unittest.TestCase):
    def _run_failing_batch(self, platform, *, fail_message):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        pdir = root / platform
        pdir.mkdir()
        (pdir / "article.md").write_text("# 标题\n\n正文\n", encoding="utf-8")

        def _stub(argv, *, session=None):
            if "--execute" in argv:
                raise RuntimeError(fail_message)
            return 0

        fake_pw_mod, fake_bridge = _fake_bridge_modules()
        with patch.object(batch_deliver, "MODULES", {platform: types.SimpleNamespace(main=_stub)}), \
                patch.object(wcs_bridge, "bridge_session", fake_bridge), \
                patch.object(wcs_bridge, "ensure_playwright_browsers_path", lambda *a, **k: None), \
                patch.dict(sys.modules, {"playwright.sync_api": fake_pw_mod}), \
                contextlib.redirect_stdout(StringIO()):
            rc = batch_deliver.main(["--root", str(root), "--platforms", platform, "--execute"])
        receipt = json.loads((root / "batch-delivery-receipt.json").read_text(encoding="utf-8"))
        fb = receipt["results"][0]["manual_fallback"]
        card = pdir / "receipts" / f"manual-fallback-{platform}.md"
        return rc, fb, card.read_text(encoding="utf-8"), root

    def test_failure_card_is_logical_only_and_sanitized(self):
        secret = "SUPERSECRET_TOKEN_987654"
        path = str(Path(tempfile.gettempdir()) / "private-workspace" / "secret.md")
        rc, fb, card, root = self._run_failing_batch(
            "csdn", fail_message=f"DELIVERY_BLOCKED path={path} secret={secret}")
        self.assertEqual(rc, 2)
        self.assertEqual(fb["mode"], "MANUAL_FALLBACK")
        self.assertEqual(fb["fallback_card"], "project://receipts/manual-fallback-csdn.md")
        self.assertIn("project://article.md", card)
        for key in ("ai_disclosure", "originality_claim", "outbound_link_policy", "publish_authorized: false"):
            self.assertIn(key, card)
        self.assertIn("publish_backfill.py --record --project <project> --platform csdn", card)
        self.assertIn("DELIVERY_BLOCKED", card)
        self.assertNotIn(secret, card)
        self.assertNotIn(str(root), card)
        self.assertNotIn(path, card)

    def test_toutiao_card_and_offline_audit_regressions(self):
        rc, fb, card, _ = self._run_failing_batch("toutiao", fail_message="TOUTIAO_GATE_BLOCKED")
        self.assertEqual(rc, 2)
        self.assertEqual(fb["fallback_card"], "project://receipts/manual-fallback-toutiao.md")
        self.assertIn("外链一律转为文末 [1] 编号参考资料", card)
        self.assertIn("标题禁用标题党词", card)
        self.assertIn("16:9", card)
        self.assertIn(">= 800", card)
        self.assertIn("publish_backfill.py --record --project <project> --platform toutiao", card)

        md = ("# 工程复盘标题\n\n"
              "## 第一段实测\n\n"
              "这是一段用于头条离线核验的实测记录，说明如何在断网条件下复现构建流程并核对产物哈希。"
              "每一步都保留原始命令与可验证输出，避免把猜测写成结论；参照[官方文档](https://example.org/docs)整理边界。"
              "执行前先检查本地依赖版本与素材清单，确认封面与内文图片均为真实位图且宽高符合要求，再生成 HTML 草稿。"
              "如果中途出现字段缺失，直接记录阻断原因并交由人工处理，不把未知草稿当成成功结果重试。\n\n"
              "## 第二段取舍\n\n"
              "单图封面场景需要人工确认封面类型与比例，避免误设导致读回失败。"
              "正文外链只作为文末编号参考，不在编辑器里保留站外跳转；标题保持朴素，不夸大结果，也不替作者编造经历。"
              "离线校验还检查标题长度、正文篇幅、小标题数量、图片尺寸和摘要字数，任何一项不达标都会在交付前被拦下。"
              "本段同样写入足够长的中文正文，用来满足离线审核对篇幅和段落结构的基本要求，便于回归测试稳定复现。"
              "整套流程只产出可审阅的草稿与本地回执，不声明已发布，也不写入任何线上链接或授权状态。\n\n"
              "## 第三段交接\n\n"
              "当自动通道返回非零状态时，交接卡片只引用项目内的逻辑路径，不携带工作区绝对路径或任何凭据字段。"
              "卡片中列出账号范围、失败代码、合规核对项以及人工发布后的回填命令，方便操作者逐条复核。"
              "封面宽度不足、比例偏离十六比九、标题含夸张词或正文夹带可点击站外链接，都会在同一套离线规则下被记录为阻断项。"
              "这样即使浏览器环境不可用，也能保证每一篇进入人工队列的稿件都带着可追溯的证据与清晰的边界。\n")
        html = toutiao_theme.render_markdown_to_toutiao_html(md)
        self.assertIn("[1]", html)
        self.assertIn("参考资料", html)
        self.assertNotRegex(html, r'<a\s+href=["\']https?://')

        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            from PIL import Image
            cover = pdir / "cover.png"
            Image.new("RGB", (1280, 720), "white").save(cover)
            inline = pdir / "inline.png"
            Image.new("RGB", (1200, 675), "white").save(inline)
            md_with_image = md + "\n![实测截图](inline.png)\n"
            html_with_image = toutiao_theme.render_markdown_to_toutiao_html(md_with_image)
            ok = toutiao_theme.audit_toutiao_article(
                title="断网复现工程构建与单图封面核验",
                md_text=md_with_image, html_text=html_with_image,
                project_dir=pdir, cover_path=cover, tags=["工程", "实测", "复盘"])
            self.assertTrue(ok["ok"], ok["blockers"])
            self.assertEqual(len(ok["inline_images"]), 1)
            self.assertIn("INLINE_IMAGES_BELOW_3:1", ok["warnings"])

            clickbait = toutiao_theme.audit_toutiao_article(
                title="震惊：断网复现工程构建", md_text=md_with_image,
                html_text=html_with_image, project_dir=pdir, cover_path=cover)
            self.assertIn("TITLE_CLICKBAIT:震惊", clickbait["blockers"])

            bad_cover = pdir / "bad-cover.png"
            Image.new("RGB", (900, 900), "white").save(bad_cover)
            aspect = toutiao_theme.audit_toutiao_article(
                title="断网复现工程构建与单图封面核验", md_text=md_with_image,
                html_text=html_with_image, project_dir=pdir, cover_path=bad_cover)
            self.assertIn("COVER_IMAGE_WRONG_ASPECT", aspect["blockers"])

            missing = toutiao_theme.audit_toutiao_article(
                title="断网复现工程构建与单图封面核验", md_text=md_with_image,
                html_text=html_with_image, project_dir=pdir, cover_path=pdir / "missing.png")
            self.assertIn("COVER_IMAGE_ABSENT", missing["blockers"])


class SelfTestGuardsTests(unittest.TestCase):
    def test_rules_fresh_and_compliance_complete(self):
        out = StringIO()
        with contextlib.redirect_stdout(out):
            platform_delivery.cmd_self_test(argparse.Namespace(
                package=str(platform_delivery.DEFAULT_PACKAGE), output=None))
        payload = json.loads(out.getvalue())
        by_name = {c["check"]: c for c in payload["checks"]}
        self.assertEqual(by_name["platform_rules_fresh"]["status"], "passed")
        self.assertEqual(by_name["platform_compliance_complete"]["status"], "passed")
        self.assertIn("stale=[]", by_name["platform_rules_fresh"]["detail"])
        self.assertIn("missing=[]", by_name["platform_compliance_complete"]["detail"])
        self.assertEqual(by_name["canonical_graphic_routes_tracked"]["status"], "passed")
        blocked = {c["check"] for c in payload["checks"] if c["status"] == "blocked"}
        self.assertLessEqual(blocked, {"external_cli_installed", "external_cli_help"})


if __name__ == "__main__":
    unittest.main()
