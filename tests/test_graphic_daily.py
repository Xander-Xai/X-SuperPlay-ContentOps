import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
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
        self.manifest["source"]["reference"] = "A public AI engineering release"
        (self.root / "scripts").mkdir()
        for name, _ in daily.PLATFORMS.values():
            (self.root / "scripts" / name).touch()
        for account, record in self.manifest["editorial"].items():
            self.write(self.root / f"config/accounts/{account}.json", {"slug": account})
            path = f"projects/_local/research/{account}"
            record.update(research_project=path, topic=f"Topic for {account}", angle=f"Angle for {account}")
            self.write(self.root / path / daily.preresearch.INTENT_FILE, {
                "account_id": account, "topic": record["topic"], "route_mode": "USER_TOPIC",
            })
            self.write(self.root / path / daily.preresearch.EVIDENCE_FILE, {"items": [account]})
        for row in self.manifest["targets"]:
            path = f'projects/_local/target/{row["platform"]}/{row["account"]}'
            row["project"] = path
            row["content_id"] = "daily-001" if row["platform"] == "x" else ""
            self.write(daily.target_metadata(self.root / path, row), {
                "account_slug": row["account"], "post_copy": {"parts": [row["account"]]},
            })
            (self.root / path / "article.md").write_text(f'Article body for {row["account"]}', encoding="utf-8")
        verifier = patch.object(daily.preresearch, "check", return_value={
            "ok": True, "state": "APPROVED", "intent_bound_to_brief": True, "artifacts_sha256": "fixture-receipt",
        })
        verifier.start()
        self.addCleanup(verifier.stop)

    @staticmethod
    def write(path, payload):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")

    def test_plans_fourteen_targets_with_distinct_editorial_evidence(self):
        report = daily.plan(self.root, self.manifest)
        self.assertEqual(len(report["targets"]), 14)
        self.assertEqual(report["counts"], {"READY_TO_BUILD": 12, "BLOCKED": 2})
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

    def test_build_isolates_outputs_and_never_executes_external_adapters(self):
        self.manifest["shared_assets_project"] = "projects/_local/shared"
        source = self.root / "projects/_local/shared/assets/card.png"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"fixture-image")
        calls = []

        def runner(command, **_):
            dest = Path(command[command.index("--project") + 1])
            self.assertEqual((dest / "assets/shared/card.png").read_bytes(), b"fixture-image")
            calls.append(command)
            if dest.parent.name == "zhihu":
                return SimpleNamespace(returncode=2, stdout='{"status":"BLOCKED"}')
            (dest / "preview.html").write_text("Preview", encoding="utf-8")
            return SimpleNamespace(returncode=0, stdout='{"status":"DRY_RUN_READY"}')

        with patch.object(daily, "hidden_run", side_effect=runner):
            first = daily.build(self.root, self.manifest, "articles")
            second = daily.build(self.root, self.manifest, "articles")
        self.assertNotEqual(first["output"], second["output"])
        self.assertEqual(first["counts"], {"AWAITING_CONTENT_REVIEW": 7, "BLOCKED": 4, "READY_TO_BUILD": 3})
        self.assertTrue(all("--execute" not in command and "--env" not in command for command in calls))
        self.assertTrue((self.root / first["output"] / "daily-receipt.json").is_file())


if __name__ == "__main__":
    unittest.main()
