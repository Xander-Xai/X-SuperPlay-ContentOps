"""Real local CLI/image placement tests with synthetic, non-private fixtures."""
import hashlib
import json
import unittest
from html.parser import HTMLParser
from urllib.parse import unquote

import test_shared_copy as fixtures


class Figures(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            self.images.append(dict(attrs))

    def handle_data(self, data):
        self.text.append(data)


class OfflineVisibleTests(unittest.TestCase):
    def fixture(self, text=None):
        class Fixture(fixtures.SharedCopyTests):
            fixture_text = text if text is not None else fixtures.SharedCopyTests.fixture_text
        scenario = Fixture()
        scenario.setUp()
        self.addCleanup(scenario.doCleanups)
        return scenario

    def verify(self, scenario, batch, platforms=("juejin",)):
        return scenario.offline_cli(scenario.graphic, "--verify-batch", batch["batch"], platforms=platforms)

    def test_ordinary_batch_rechecks_current_inputs_without_rewriting_history(self):
        scenario = self.fixture()
        supplemental = scenario.graphic / "source.txt"
        original_supplemental = b"Independent synthetic source."
        supplemental.write_bytes(original_supplemental)
        fixtures.write(scenario.graphic / "00_brief/evidence-pack.json", {
            "items": [{"document": "source.txt", "sha256": hashlib.sha256(original_supplemental).hexdigest()}]})
        scenario.package()
        current = scenario.offline_cli(scenario.graphic, platforms=("juejin",))
        self.assertEqual(current.returncode, 0, current.stderr)
        batch = json.loads(current.stdout)
        row = batch["platforms"][0]
        draft = scenario.graphic / row["draft_ref"].removeprefix("project://")
        receipt = scenario.graphic / row["receipt_ref"].removeprefix("project://")
        history = (draft.read_bytes(), receipt.read_bytes())
        self.assertEqual(self.verify(scenario, batch).returncode, 0)
        for target in (scenario.evidence, scenario.graphic / "assets/cover.png",
                       scenario.graphic / "assets/cover.rights.json", supplemental):
            with self.subTest(target=target.name):
                original = target.read_bytes()
                target.write_bytes(original + b" ")
                stale = self.verify(scenario, batch)
                self.assertEqual(stale.returncode, 4, stale.stderr)
                self.assertEqual((draft.read_bytes(), receipt.read_bytes()), history)
                target.write_bytes(original)
                self.assertEqual(self.verify(scenario, batch).returncode, 0)
        # Internally consistent edited draft/receipt hashes still don't prove
        # the deterministic projection from the unchanged approved master.
        edited = json.loads(history[0])
        edited["body"] += "\n\nUnauthorized replacement text."
        changed = fixtures.shared_copy.json_bytes(edited)
        record = json.loads(history[1])
        record["draft"] = edited
        record["receipt"]["draft_file_sha256"] = hashlib.sha256(changed).hexdigest()
        draft.write_bytes(changed)
        receipt.write_bytes(fixtures.shared_copy.json_bytes(record))
        stale = self.verify(scenario, batch)
        self.assertEqual(stale.returncode, 4, stale.stderr)
        self.assertIn(b"current projection changed", stale.stderr)
        self.assertEqual(draft.read_bytes(), changed)

    def test_html_actual_figure_is_local_bound_and_preserves_order(self):
        scenario = self.fixture(
            "FIRST: technical context.\n\n"
            "![Actual diagnostic figure](assets/cover.png)\n\n"
            "SECOND: explain the evidence.\n\n"
            "`![literal](https://example.invalid/not-fetched.png)`\n\n"
            "```text\n![code](https://example.invalid/not-fetched.png)\n```"
        )
        # A distinct real PNG, not remote data and not a production-quality
        # work. The test is decoding/path/position evidence only.
        from PIL import Image
        local = scenario.graphic / "assets/cover.png"
        Image.new("RGB", (80, 60), "steelblue").save(local)
        _, package = scenario.package()
        run = scenario.offline_cli(scenario.graphic, platforms=("wechat_article", "toutiao", "weibo"))
        self.assertEqual(run.returncode, 0, run.stderr)
        output = json.loads(run.stdout)
        for row in output["platforms"]:
            with self.subTest(platform=row["platform"]):
                path = scenario.graphic / row["draft_ref"].removeprefix("project://")
                draft = json.loads(path.read_bytes())
                self.assertEqual(draft["native_format"], "html")
                # Open the actual rendered HTML bytes as a project-relative
                # local artifact, then resolve/decode its actual picture.
                html_path = scenario.graphic / ("native-review-" + row["platform"] + ".html")
                html_path.write_text("<!doctype html><meta charset='utf-8'>" + draft["body"], encoding="utf-8")
                dom = Figures()
                dom.feed(html_path.read_text(encoding="utf-8"))
                self.assertEqual(dom.images, [{"src": "assets/cover.png", "alt": "Actual diagnostic figure"}])
                image = scenario.graphic / unquote(dom.images[0]["src"])
                with Image.open(image) as decoded:
                    self.assertEqual(decoded.size, (80, 60))
                self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(), package["images"][0]["sha256"])
                self.assertLess(draft["body"].index("FIRST:"), draft["body"].index("<img"))
                self.assertLess(draft["body"].index("<img"), draft["body"].index("SECOND:"))
                self.assertIn("Actual diagnostic figure", "".join(dom.text))
                self.assertIn("![code]", "".join(dom.text))
                self.assertFalse(output["publish_authorized"])
        self.assertEqual(self.verify(scenario, output, ("wechat_article", "toutiao", "weibo")).returncode, 0)

    def test_html_rejects_unreviewed_remote_and_unsupported_visible_syntax(self):
        for text in ("![outside](https://example.invalid/unreviewed.png)",
                     "![outside](assets/no-ledger.png)",
                     "![outside](../assets/cover.png)",
                     "<img src='https://example.invalid/unknown.png'>",
                     "actual inline ![figure](assets/cover.png)",
                     "![reference][proof]\n\n[proof]: assets/cover.png"):
            with self.subTest(text=text):
                scenario = self.fixture("Verified text.\n\n" + text)
                if text.startswith("actual inline "):
                    # A valid local ledger reference can still use unsupported
                    # native layout syntax; the actual HTML exporter must refuse.
                    scenario.package()
                    result = scenario.offline_cli(scenario.graphic, platforms=("wechat_article",))
                    self.assertEqual(result.returncode, 4, result.stderr)
                    self.assertIn(b"SHARED_HTML_IMAGE_", result.stderr)
                else:
                    # The package's earlier shared visual-source gate now
                    # catches these outright. It must not create a draft.
                    from contentops.graphic import GraphicPackageError
                    with self.assertRaisesRegex(GraphicPackageError, "IMAGE_"):
                        scenario.package()
                    self.assertFalse((scenario.graphic / "receipts/graphic-package.json").exists())
                self.assertFalse((scenario.graphic / "receipts/shared-graphic").exists())


if __name__ == "__main__":
    unittest.main()
