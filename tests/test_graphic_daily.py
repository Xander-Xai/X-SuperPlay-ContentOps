import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import graphic_daily as daily


class GraphicDailyTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.manifest = daily.template("2026-12-21")
        # Explicit historical fixture, not a current visual-evidence approval.
        self.manifest["required_gates"] = ["creator_grill"]
        self.manifest["source"]["reference"] = "A public AI engineering release"
        (self.root / "scripts").mkdir()
        for name, _ in daily.PLATFORMS.values():
            (self.root / "scripts" / name).touch()
        for account, record in self.manifest["editorial"].items():
            self.write(self.root / f"config/accounts/{account}.json", {
                "slug": account, "platform_roles": {
                    name.removesuffix("_deliver.py"): {"role": "editorial", "status": "DERIVED"}
                    for name, _ in daily.PLATFORMS.values()
                },
            })
            path = f"projects/_local/research/{account}"
            record.update(research_project=path, topic=f"Topic for {account}", angle=f"Angle for {account}")
            self.write(self.root / path / daily.preresearch.INTENT_FILE, {
                "account_id": account, "topic": record["topic"], "route_mode": "USER_TOPIC",
            })
            self.write(self.root / path / daily.preresearch.EVIDENCE_FILE, {"items": [account]})
        for row in self.manifest["targets"]:
            path = f'projects/_local/20261221/targets/{row["platform"]}/{row["account"]}'
            row["project"] = path
            target_dir = self.root / path
            (target_dir / "assets").mkdir(parents=True, exist_ok=True)
            (target_dir / "assets" / "cover-16x9.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (target_dir / "assets" / "fig1.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            meta = {
                "account_slug": row["account"],
                "content_id": row["content_id"],
                "title": f'Title for {row["platform"]} {row["account"]}'[:24],
                "post_copy": {"parts": [row["account"]]},
            }
            if row["platform"] == "weibo":
                meta["cover"] = "assets/cover-16x9.png"
                meta["images"] = [{"path": "assets/fig1.png", "alt": "fig"}]
            self.write(daily.target_metadata(target_dir, row), meta)
            (target_dir / "article.md").write_text(
                f'Article body for {row["account"]}\n\n![fig](assets/fig1.png)\n',
                encoding="utf-8",
            )
        verifier = patch.object(daily.preresearch, "check", return_value={
            "ok": True, "state": "APPROVED", "intent_bound_to_brief": True, "artifacts_sha256": "fixture-receipt",
        })
        verifier.start()
        self.addCleanup(verifier.stop)
        for record in self.manifest["editorial"].values():
            research = self.root / record["research_project"]
            grill_path = research / daily.creator_grill.GRILL_FILE
            grill_path.parent.mkdir(parents=True, exist_ok=True)
            grill_path.write_text(
                "# Creator POV Grill\n\n"
                "## Q1 — stance\n- **问题**：哪条判断最反直觉？\n"
                "- **我的回答**：先把边界写清楚，比堆叠更多自动化更可靠。\n\n"
                "## Q2 — experience\n- **问题**：实际踩过什么坑？\n"
                "- **我的回答**：我们之前因为缺少回滚记录，排查部署问题花了很久。\n\n"
                "## Q3 — tradeoff\n- **问题**：什么时候应该劝退？\n"
                "- **我的回答**：步骤固定或写操作不可回滚时，我会先选确定性代码。\n",
                encoding="utf-8",
            )
            daily.creator_grill.confirm_creator_grill(
                research, reviewer="FixtureReviewer", opinion="Answers confirmed")

    @staticmethod
    def write(path, payload):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")

    def test_plans_fourteen_targets_with_distinct_editorial_evidence(self):
        report = daily.plan(self.root, self.manifest)
        self.assertEqual(len(report["targets"]), 14)
        self.assertEqual(report["counts"], {"READY_TO_BUILD": 14})
        self.assertEqual({row["platform_account"] for row in report["targets"]}, {"1024", "未来智能"})
        self.assertFalse(report["publish_authorized"])

    def test_rejects_duplicate_aliases_and_shared_target_folders(self):
        first, second = self.manifest["targets"][:2]
        second["platform_account"] = first["platform_account"]
        with self.assertRaisesRegex(ValueError, "distinct aliases"):
            daily.plan(self.root, self.manifest)
        second["platform_account"] = "未来智能"
        second["project"] = first["project"] + "/nested"
        with self.assertRaisesRegex(ValueError, "own target project"):
            daily.plan(self.root, self.manifest)

    def test_blocks_copied_content_and_other_accounts_research(self):
        for row in self.manifest["targets"][:2]:
            title = row["account"]
            (self.root / row["project"] / "article.md").write_text(f"# {title}\n\nSame body", encoding="utf-8")
        report = daily.plan(self.root, self.manifest)
        self.assertTrue(all("DUPLICATE_ACCOUNT_COPY" in row["blockers"] for row in report["targets"][:2]))
        first, second = self.manifest["editorial"].values()
        second["research_project"] = first["research_project"]
        report = daily.plan(self.root, self.manifest)
        self.assertEqual(report["editorial"][daily.ACCOUNTS[1]]["status"], "RESEARCH_SCOPE_MISMATCH")

    def test_missing_or_unauthorized_accounts_are_blocked(self):
        first, second = daily.ACCOUNTS
        self.write(self.root / f"config/accounts/{first}.json", {"slug": first})
        (self.root / f"config/accounts/{second}.json").unlink()
        report = daily.plan(self.root, self.manifest)
        self.assertEqual(report["counts"], {"BLOCKED": 14})
        self.assertEqual(report["editorial"][second]["status"], "ACCOUNT_UNAVAILABLE")

    def test_plan_is_read_only_and_uses_only_canonical_adapters(self):
        self.manifest["targets"][0]["platform_account"] = ""
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        with patch("subprocess.Popen", side_effect=AssertionError("unexpected process")):
            report = daily.plan(self.root, self.manifest)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.assertEqual(report["targets"][0]["status"], "BLOCKED")
        for target in report["targets"]:
            platform = target["platform"]
            name = "gzh" if platform == "wechat_article" else platform
            self.assertEqual(target["adapter"], name + "_deliver.py")
            if target["account"] == daily.ACCOUNTS[1]:
                self.assertEqual(target["status"], "READY_TO_BUILD")

    def test_restricted_yaml_preserves_lock_diagnostic(self):
        with patch.object(daily.graphic_specs, "allowed_accounts", return_value=[daily.ACCOUNTS[0]]):
            report = daily.plan(self.root, self.manifest)
        for row in report["targets"]:
            if row["account"] == daily.ACCOUNTS[1]:
                self.assertIn("ADAPTER_LOCKED_TO_1024", row["blockers"])


    def test_weibo_role_and_shared_account_policy(self):
        report = daily.plan(self.root, self.manifest)
        weibo_rows = [row for row in report["targets"] if row["platform"] == "weibo"]
        self.assertEqual({row["role"] for row in weibo_rows}, {"headline-article+feed"})
        for row in weibo_rows:
            self.assertCountEqual(row["allowed_accounts"], daily.ACCOUNTS)
            self.assertTrue(row["account_allowed"])

    def test_weibo_prefers_brief_json_and_refuses_ambiguous_inputs(self):
        row = next(item for item in self.manifest["targets"]
                   if item["platform"] == "weibo" and item["account"] == daily.ACCOUNTS[0])
        project = self.root / row["project"]
        (project / "weibo-post.json").unlink()
        self.write(project / "brief.json", {
            "schema": "contentops.graphic-delivery-brief/v1",
            "platform": "weibo",
            "account_slug": row["account"],
            "title": "Weibo brief fixture",
            "content_id": row["content_id"],
            "article_path": "article.md",
            "cover": "assets/cover-16x9.png",
            "images": [{"path": "assets/fig1.png", "alt": "fig"}],
        })
        report = daily.plan(self.root, self.manifest)
        updated = next(item for item in report["targets"] if item["platform"] == "weibo"
                       and item["account"] == daily.ACCOUNTS[0])
        self.assertNotIn("TARGET_COPY_UNREADABLE", updated["blockers"])
        self.assertTrue(updated["copy_sha256"])

        self.write(project / "weibo-post.json", {
            "account_slug": row["account"],
            "title": "Different legacy title",
            "content_id": row["content_id"],
        })
        report = daily.plan(self.root, self.manifest)
        updated = next(item for item in report["targets"] if item["platform"] == "weibo"
                       and item["account"] == daily.ACCOUNTS[0])
        self.assertIn("TARGET_COPY_UNREADABLE", updated["blockers"])
        self.assertEqual(updated["copy_error"]["code"], "AMBIGUOUS_PROJECT_INPUT")

    def test_plan_preserves_research_project_and_rejects_duplicate_content_id(self):
        report = daily.plan(self.root, self.manifest)
        for account in daily.ACCOUNTS:
            self.assertEqual(
                report["editorial"][account]["research_project"],
                f"projects/_local/research/{account}",
            )
        same_platform = [row for row in self.manifest["targets"] if row["platform"] == "zhihu"]
        same_platform[1]["content_id"] = same_platform[0]["content_id"]
        with self.assertRaisesRegex(ValueError, "unique within each platform"):
            daily.validate(self.root, self.manifest)

    def test_scaffold_preview_confirm_and_shared_assets_copy(self):
        repo = self.root
        # Copy minimal copy-skills & prompt dirs so scaffold can fingerprint writing context.
        real_root = Path(__file__).resolve().parents[1]
        for rel in (
            "config/accounts/copy-skills/ade-judgment-card.md",
            "config/accounts/copy-skills/tension-narrative-arc.md",
            "config/accounts/copy-skills/cognition-list-card.md",
            "config/accounts/copy-skills/register-guide.md",
        ):
            dst = repo / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes((real_root / rel).read_bytes())
        batch = repo / "projects" / "_local" / "20261224-scaf"
        shared_assets = batch / "shared-src" / "assets"
        shared_assets.mkdir(parents=True)
        (shared_assets / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\nshared")
        manifest = daily.template("2026-12-24")
        manifest["source"]["reference"] = "Scaffold topic"
        manifest["shared_assets_project"] = "projects/_local/20261224-scaf/shared-src"
        manifest_path = batch / "daily-manifest.json"
        self.write(manifest_path, manifest)

        preview = daily.scaffold(repo, manifest_path, confirm=False)
        self.assertEqual(preview["status"], "PREVIEW")
        self.assertEqual(preview["targets"], 14)
        self.assertEqual(preview["shared_asset_copies"], 14)
        self.assertFalse((batch / "targets").exists())

        done = daily.scaffold(repo, manifest_path, confirm=True)
        self.assertEqual(done["status"], "SCAFFOLDED")
        self.assertEqual(done["shared_asset_copies"], 14)
        self.assertTrue((batch / "targets" / "zhihu" / "x-superplay-1024" / "brief.json").is_file())
        self.assertTrue((batch / "targets" / "zhihu" / "x-superplay-1024" / "assets" / "shared" / "logo.png").is_file())
        self.assertTrue((batch / "targets" / "x" / "x-superplay-1024" / "posts" / "20261224-x-1024.json").is_file())
        self.assertTrue((batch / "targets" / "x" / "x-superplay-1024" / "project.yaml").is_file())

    def test_scaffold_preserves_x_article_source_forms(self):
        manifest = daily.template("2026-12-24")
        batch = self.root / "projects/_local/x-articles"
        article_sources = []
        for row in manifest["targets"]:
            if row["platform"] != "x":
                row["skip_reason"] = "X-only fixture"
                continue
            project = batch / row["account"]
            row["project"] = project.relative_to(self.root).as_posix()
            if row["account"] == daily.ACCOUNTS[0]:
                existing = project / f'longform/{row["content_id"]}.json'
            else:
                existing = project / "brief.json"
            self.write(existing, {"content_id": row["content_id"], "title": "Current article"})
            if existing.name == "brief.json":
                (project / "article.md").write_text("Existing article", encoding="utf-8")
            article_sources.append((row, existing))
        manifest_path = batch / "daily-manifest.json"
        self.write(manifest_path, manifest)
        result = daily.scaffold(self.root, manifest_path, confirm=True)
        self.assertEqual(result["targets"], 2)
        for row, source in article_sources:
            project = self.root / row["project"]
            self.assertEqual(daily.target_metadata(project, row), source)
            self.assertFalse((project / "posts" / f'{row["content_id"]}.json').exists())
            self.assertTrue((project / "project.yaml").is_file())


if __name__ == "__main__":
    unittest.main()
