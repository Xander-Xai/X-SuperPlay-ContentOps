"""Offline contract tests for the stock_fetch search/download CLI wiring.

CI runs this file directly: ``python tests/test_stock_fetch.py``.  No network,
no API key, no paid call: every provider response is injected through a fake
transport and every environment mapping is an explicit dictionary.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import socket
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _item in (ROOT / "src", ROOT / "scripts"):
    if str(_item) not in sys.path:
        sys.path.insert(0, str(_item))

from contentops.media import stock_fetch as sf  # noqa: E402
from contentops.media import stock_media as sm  # noqa: E402

CLI_PATH = ROOT / "scripts" / "stock_fetch.py"
_SPEC = importlib.util.spec_from_file_location("stock_fetch_cli_under_test", CLI_PATH)
cli = importlib.util.module_from_spec(_SPEC)
assert _SPEC is not None and _SPEC.loader is not None
_SPEC.loader.exec_module(cli)

PEXELS_PHOTO = {
    "photos": [{
        "id": 101, "width": 1080, "height": 1920,
        "url": "https://www.pexels.com/photo/101/",
        "photographer": "Ada", "alt": "server rack network cables",
        "src": {"original": "https://images.pexels.com/photos/101/photo.jpeg",
                "portrait": "https://images.pexels.com/photos/101/photo.jpeg?w=400"},
    }],
}
PIXABAY_PHOTO = {
    "hits": [{
        "id": 303, "pageURL": "https://pixabay.com/images/303/", "user": "Cy",
        "tags": "server,rack,network", "imageWidth": 1080, "imageHeight": 1920,
        "largeImageURL": "https://cdn.pixabay.com/photo/303.jpg",
        "previewURL": "https://cdn.pixabay.com/photo/303-150.jpg",
    }],
}
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF" + b"\x00" * 64

PEXELS_SECRET = "pexels-test-credential-not-real"
PIXABAY_SECRET = "pixabay-test-credential-not-real"
ENV = {"PEXELS_API_KEY": PEXELS_SECRET, "PIXABAY_API_KEY": PIXABAY_SECRET}


def _payload_for(url: str):
    if "v1/videos/search" in url:
        return {"videos": []}
    if "v1/search" in url:
        return PEXELS_PHOTO
    if "/api/videos/" in url:
        return {"hits": []}
    if "/api/" in url:
        return PIXABAY_PHOTO
    return {}


def _api_transport(calls=None):
    def transport(request):
        if calls is not None:
            calls.append(request.full_url)
        return 200, {}, json.dumps(_payload_for(request.full_url)).encode("utf-8")
    return transport


def _download_transport(calls=None, data=JPEG):
    def transport(request):
        if calls is not None:
            calls.append(request.full_url)
        return 200, {"Content-Length": str(len(data))}, data
    return transport


def _public_resolver(*_args, **_kwargs):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]


class StockFetchTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.cache = self.base / "cache"
        self.out = self.base / "work" / "candidates.json"
        self.project = self.base / "repo" / "projects" / "p1"
        self.project.mkdir(parents=True)


class SearchTests(StockFetchTestCase):
    def _search(self, **overrides):
        values = dict(query="server rack", kind="image", provider="pexels", limit=5,
                      out_path=self.out, authorize=True, granted_by="owner",
                      env=ENV, transport=_api_transport(), cache_root=self.cache)
        values.update(overrides)
        return sf.search_candidates(**values)

    def test_without_authorization_is_blocked_and_makes_no_network_call(self):
        calls = []
        payload = self._search(authorize=False, granted_by=None,
                               transport=_api_transport(calls))
        self.assertEqual(payload["state"], "BLOCKED")
        self.assertIn("authorize", payload["reason"])
        self.assertFalse(payload["network_performed"])
        self.assertEqual(calls, [])
        written = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual(written["state"], "BLOCKED")
        self.assertEqual(written["candidates"], [])
        self.assertNotIn(PEXELS_SECRET, self.out.read_text(encoding="utf-8"))

    def test_missing_authorization_without_grantor_is_blocked(self):
        calls = []
        payload = self._search(authorize=True, granted_by="   ",
                               transport=_api_transport(calls))
        self.assertEqual(payload["state"], "BLOCKED")
        self.assertEqual(calls, [])

    def test_missing_env_key_is_needs_credentials_without_secret_echo(self):
        calls = []
        payload = self._search(env={}, transport=_api_transport(calls))
        self.assertEqual(payload["state"], "NEEDS_CREDENTIALS")
        self.assertEqual(payload["missing_env"], ["PEXELS_API_KEY"])
        self.assertEqual(calls, [])
        self.assertNotIn(PEXELS_SECRET, json.dumps(payload))
        self.assertNotIn(PIXABAY_SECRET, json.dumps(payload))
        self.assertNotIn(PEXELS_SECRET, self.out.read_text(encoding="utf-8"))

        calls = []
        wrong_provider_env = {"PIXABAY_API_KEY": PIXABAY_SECRET}
        payload = self._search(env=wrong_provider_env, transport=_api_transport(calls))
        self.assertEqual(payload["state"], "NEEDS_CREDENTIALS")
        self.assertEqual(calls, [])
        self.assertNotIn(PIXABAY_SECRET, json.dumps(payload))
        self.assertNotIn(PIXABAY_SECRET, self.out.read_text(encoding="utf-8"))

    def test_fake_transport_parses_shortlist_fields_and_does_not_download(self):
        calls = []
        payload = self._search(transport=_api_transport(calls))
        self.assertEqual(payload["state"], "READY")
        self.assertEqual(len(calls), 1)
        self.assertIn("api.pexels.com/v1/search", calls[0])
        self.assertEqual(payload["search_query"], "server rack")
        self.assertEqual(len(payload["candidates"]), 1)
        row = payload["candidates"][0]
        self.assertEqual(row["provider"], "pexels_photos")
        self.assertEqual(row["provider_id"], "101")
        self.assertEqual(row["author"], "Ada")
        self.assertEqual(row["creator"], "Ada")
        self.assertEqual(row["license"], "Pexels-License")
        self.assertEqual(row["license_id"], "Pexels-License")
        self.assertEqual(row["source_url"], "https://www.pexels.com/photo/101/")
        self.assertEqual(row["source_page"], "https://www.pexels.com/photo/101/")
        self.assertEqual((row["width"], row["height"]), (1080, 1920))
        self.assertEqual(row["duration_s"], 0.0)
        self.assertTrue(row["preview_url"].startswith("https://images.pexels.com/"))
        self.assertTrue(row["thumbnail_url"].startswith("https://images.pexels.com/"))
        self.assertEqual(row["search_query"], "server rack")
        self.assertTrue(row["accepted"])
        self.assertFalse(row["evidence_capable"])

        written = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual(written["schema"], sf.SCHEMA)
        self.assertEqual(written["operation"], "search")
        self.assertEqual(written["search_query"], "server rack")
        self.assertEqual(written["candidates"][0]["provider_id"], "101")
        self.assertEqual(written["query"]["keyword"], "server rack")
        self.assertEqual(written["query"]["providers"], ["pexels_photos"])
        self.assertNotIn(PEXELS_SECRET, json.dumps(payload))
        self.assertNotIn(PEXELS_SECRET, self.out.read_text(encoding="utf-8"))
        # search must never create a project manifest or stock asset directory
        self.assertFalse((self.project / "sources" / "assets.json").exists())

    def test_pixabay_search_uses_pixabay_key_without_echoing_it(self):
        calls = []
        payload = self._search(provider="pixabay", transport=_api_transport(calls))
        self.assertEqual(payload["state"], "READY")
        self.assertEqual(len(calls), 1)
        self.assertIn("pixabay.com/api/", calls[0])
        self.assertEqual(payload["candidates"][0]["author"], "Cy")
        self.assertEqual(payload["candidates"][0]["license"], "Pixabay-Content-License")
        self.assertNotIn(PIXABAY_SECRET, json.dumps(payload))
        self.assertNotIn(PIXABAY_SECRET, self.out.read_text(encoding="utf-8"))
        self.assertNotIn(PEXELS_SECRET, json.dumps(payload))

    def test_cli_search_blocked_without_authorize_exits_1(self):
        calls = []
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = cli.main(
                ["search", "--query", "server rack", "--kind", "image",
                 "--provider", "pexels", "--limit", "5", "--out", str(self.out)],
                env=ENV, transport=_api_transport(calls), cache_root=self.cache,
            )
        self.assertEqual(code, 1)
        document = json.loads(stdout.getvalue())
        self.assertEqual(document["state"], "BLOCKED")
        self.assertTrue(document["reason"])
        self.assertEqual(calls, [])
        self.assertNotIn(PEXELS_SECRET, stdout.getvalue())

    def test_cli_search_missing_key_exits_1_without_secret(self):
        calls = []
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = cli.main(
                ["search", "--query", "server rack", "--kind", "image",
                 "--provider", "pexels", "--limit", "5", "--out", str(self.out),
                 "--authorize", "--granted-by", "owner"],
                env={"PIXABAY_API_KEY": PIXABAY_SECRET},
                transport=_api_transport(calls), cache_root=self.cache,
            )
        self.assertEqual(code, 1)
        document = json.loads(stdout.getvalue())
        self.assertEqual(document["state"], "NEEDS_CREDENTIALS")
        self.assertEqual(calls, [])
        self.assertNotIn(PIXABAY_SECRET, stdout.getvalue())

    def test_cli_search_with_fake_transport_exits_0_and_writes_shortlist(self):
        calls = []
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = cli.main(
                ["search", "--query", "server rack", "--kind", "image",
                 "--provider", "pexels", "--limit", "5", "--out", str(self.out),
                 "--authorize", "--granted-by", "owner"],
                env=ENV, transport=_api_transport(calls), cache_root=self.cache,
            )
        self.assertEqual(code, 0)
        document = json.loads(stdout.getvalue())
        self.assertEqual(document["state"], "READY")
        self.assertEqual(document["candidates"][0]["provider_id"], "101")
        self.assertEqual(len(calls), 1)
        self.assertNotIn(PEXELS_SECRET, stdout.getvalue())
        self.assertNotIn(PEXELS_SECRET, self.out.read_text(encoding="utf-8"))


class DownloadTests(StockFetchTestCase):
    def setUp(self):
        super().setUp()
        self.shortlist = self.base / "work" / "candidates.json"
        payload = sf.search_candidates(
            query="server rack", kind="image", provider="pexels", limit=5,
            out_path=self.shortlist, authorize=True, granted_by="owner",
            env=ENV, transport=_api_transport(), cache_root=self.cache,
        )
        self.assertEqual(payload["state"], "READY")

    def _download(self, **overrides):
        calls = overrides.pop("calls", None)
        values = dict(candidates_path=self.shortlist, candidate_id="101",
                      project_dir=self.project, authorize=True, granted_by="owner",
                      env=ENV, transport=_download_transport(calls),
                      resolver=_public_resolver, downloaded_at="2026-11-09")
        values.update(overrides)
        return sf.download_candidate(**values)

    def test_without_authorization_is_blocked_and_makes_no_network_call(self):
        calls = []
        payload = self._download(authorize=False, granted_by=None, calls=calls)
        self.assertEqual(payload["state"], "BLOCKED")
        self.assertTrue(payload["reason"])
        self.assertEqual(calls, [])
        self.assertFalse((self.project / "sources" / "assets.json").exists())

    def test_missing_env_key_is_needs_credentials_without_secret(self):
        calls = []
        payload = self._download(env={}, calls=calls)
        self.assertEqual(payload["state"], "NEEDS_CREDENTIALS")
        self.assertEqual(payload["missing_env"], ["PEXELS_API_KEY"])
        self.assertEqual(calls, [])
        self.assertNotIn(PEXELS_SECRET, json.dumps(payload))
        self.assertFalse((self.project / "sources" / "assets.json").exists())

    def test_download_registers_asset_with_evidence_capable_false(self):
        calls = []
        payload = self._download(calls=calls)
        self.assertEqual(payload["state"], "RIGHTS_REVIEW_REQUIRED")
        self.assertFalse(payload["evidence_capable"])
        self.assertFalse(payload["distribution_authorized"])
        self.assertFalse(payload["publish_authorized"])
        self.assertEqual(payload["human_rights_review"], "PENDING")
        self.assertEqual(payload["visual_role_allowlist"], ["context", "transition"])
        self.assertTrue(payload["asset_id"].startswith("stock-"))
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].startswith("https://images.pexels.com/"))

        manifest_path = self.project / "sources" / "assets.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["assets"]), 1)
        asset = manifest["assets"][0]
        self.assertEqual(asset["id"], payload["asset_id"])
        self.assertEqual(asset["sha256"], payload["sha256"])
        self.assertEqual(asset["origin"], "STOCK_PROVIDER")
        self.assertEqual(asset["type"], "EXTERNAL_BROLL_IMAGE")
        self.assertEqual(asset["permission"], sm.PENDING_PERMISSION)
        self.assertEqual(asset["usage_scope"], "LOCAL_PREVIEW_ONLY")
        self.assertFalse(asset["evidence_capable"])
        self.assertFalse(asset["distribution_authorized"])
        self.assertEqual(asset["visual_role_allowlist"], ["context", "transition"])
        self.assertEqual(asset["stock_provider"], "pexels_photos")
        self.assertEqual(asset["stock_provider_id"], "101")
        self.assertTrue(asset["repo_relative_path"].startswith("assets/imported/stock/"))
        self.assertTrue((self.project / asset["repo_relative_path"]).is_file())

        provenance_path = self.project / asset["source_provenance"]
        provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
        self.assertFalse(provenance["evidence_capable"])
        self.assertEqual(provenance["sha256"], payload["sha256"])
        self.assertEqual(provenance["provider_id"], "101")

        review_path = self.project / asset["rights"]["review_evidence"]
        review = json.loads(review_path.read_text(encoding="utf-8"))
        self.assertEqual(review["state"], "PENDING_HUMAN_REVIEW")
        self.assertEqual(review["reviewed_by"], "")

        for path in (manifest_path, provenance_path, review_path, self.shortlist):
            self.assertNotIn(PEXELS_SECRET, path.read_text(encoding="utf-8"))
        self.assertNotIn(PEXELS_SECRET, json.dumps(payload))

    def test_second_download_reuses_asset_without_overwriting_identity_or_review(self):
        first = self._download()
        self.assertEqual(first["state"], "RIGHTS_REVIEW_REQUIRED")
        manifest_path = self.project / "sources" / "assets.json"
        review_path = self.project / first["rights_review"]
        manifest_before = manifest_path.read_bytes()
        review_path.write_text(json.dumps({
            "schema": review_path.name,
            "state": "APPROVED",
            "reviewed_by": "human-reviewer",
            "reviewed_at": "2026-11-10",
        }), encoding="utf-8")
        review_before = review_path.read_bytes()

        second = self._download()
        self.assertEqual(second["state"], "RIGHTS_REVIEW_REQUIRED")
        self.assertTrue(second["reused"])
        self.assertEqual(second["asset_id"], first["asset_id"])
        self.assertEqual(second["sha256"], first["sha256"])
        self.assertEqual(manifest_path.read_bytes(), manifest_before)
        self.assertEqual(review_path.read_bytes(), review_before)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["assets"]), 1)
        self.assertFalse(manifest["assets"][0]["evidence_capable"])

    def test_tampered_shortlist_url_is_rejected_without_network(self):
        doc = json.loads(self.shortlist.read_text(encoding="utf-8"))
        doc["candidates"][0]["download_url"] = "https://evil.example/photo.jpg"
        tampered = self.base / "tampered.json"
        tampered.write_text(json.dumps(doc), encoding="utf-8")
        calls = []
        payload = self._download(candidates_path=tampered, calls=calls)
        self.assertEqual(payload["state"], "BLOCKED")
        self.assertIn("download host", payload["reason"])
        self.assertEqual(calls, [])
        self.assertFalse((self.project / "sources" / "assets.json").exists())

    def test_cli_download_exits_0_and_marks_asset_not_evidence(self):
        calls = []
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = cli.main(
                ["download", "--candidates", str(self.shortlist),
                 "--candidate", "101", "--project", str(self.project),
                 "--authorize", "--granted-by", "owner"],
                env=ENV, transport=_download_transport(calls), resolver=_public_resolver,
            )
        self.assertEqual(code, 0)
        document = json.loads(stdout.getvalue())
        self.assertEqual(document["state"], "RIGHTS_REVIEW_REQUIRED")
        self.assertFalse(document["evidence_capable"])
        self.assertEqual(len(calls), 1)
        self.assertNotIn(PEXELS_SECRET, stdout.getvalue())
        manifest = json.loads(
            (self.project / "sources" / "assets.json").read_text(encoding="utf-8"))
        self.assertTrue(all(asset["evidence_capable"] is False for asset in manifest["assets"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
