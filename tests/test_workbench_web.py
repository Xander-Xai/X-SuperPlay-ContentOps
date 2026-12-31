#!/usr/bin/env python3
"""Round 12 (Issue #550 T6): loopback web workbench over the Project Host.

Headless HTTP-level tests: the stdlib server runs on an ephemeral 127.0.0.1
port in a background thread and every request goes through ``urllib``.  No
browser is required (a screenshot pass is recorded separately in the round
report).

Covers:
* loopback bind + token auth on pages and API (401 without/with a wrong token);
* Host header and Origin checks, bounded body;
* project list page and JSON API;
* project board: stages, next step, review panel and the human signature forms;
* plan/validate/advance actions go through the Host (plan writes nothing);
* approve/reject require the confirm checkbox + reviewer and sign through the
  Host; a refused signature never touches the review receipt;
* unknown project / unknown command fail closed.

Offline; fixtures are throwaway projects under ``projects/_local/``.

Run standalone: python tests/test_workbench_web.py
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.workbench import web  # noqa: E402
from contentops.workbench.host import ProjectHost  # noqa: E402

LOCAL = ROOT / "projects" / "_local"
TOKEN = "test-token-0123456789abcdef"


def _write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _make_reviewable(project: Path, slug: str) -> None:
    from contentops.workflow.m5_review_stage import current_quality_evidence
    from contentops.workflow.m5_transaction import final_identity

    target = f"project://final/{slug}.mp4"
    _write(project / "script" / "storyboard.json", {"engine": "ffmpeg", "shots": []})
    story_sha = _sha((project / "script" / "storyboard.json").read_bytes())
    (project / "final").mkdir(parents=True, exist_ok=True)
    (project / "final" / f"{slug}.mp4").write_bytes(b"web-final-video-bytes")
    video_sha = _sha(b"web-final-video-bytes")
    identity = final_identity(project, slug, {"compose_attempt": {
        "run_id": "b" * 32, "promotion": "PROMOTED",
        "upstream_output_state": "CURRENT_ATTEMPT_FILE", "returncode": 0,
        "output_sha256": video_sha, "storyboard_sha256": story_sha}})
    contact = b"web-contact-sheet"
    (project / "receipts").mkdir(exist_ok=True)
    (project / "receipts" / "visual-contact-sheet.png").write_bytes(contact)
    contact_sha = _sha(contact)
    _write(project / "receipts" / "visual-qc.json", {
        "video_sha256": video_sha, "status": "PASS",
        "contact_sheet_sha256": contact_sha, "summary": {"extraction_failures": 0}})
    visual_sha = _sha((project / "receipts" / "visual-qc.json").read_bytes())
    _write(project / "receipts" / "visual-gate.json", {
        "schema": "contentops.visual-gate/v1", "state": "PASS",
        "video_sha256": video_sha,
        "contact_sheet": "project://receipts/visual-contact-sheet.png",
        "contact_sheet_sha256": contact_sha, "visual_qc_sha256": visual_sha,
        "frame_sampling": "PASS", "frame_sampling_failures": 0})
    _write(project / "receipts" / f"qc-report-{slug}.json", {
        "schema": "contentops.qc-canonical/v1", "currency": "CURRENT",
        "overall": "PASS", "graded_target": target,
        "graded_video_sha256": video_sha,
        "m5_checks": {"blocked": False, "audio_stream": True}, "checks": []})
    proof = current_quality_evidence(project, target, video_sha)
    assert proof is not None
    _write(project / "receipts" / "human-review.json", {
        "project": f"projects/_local/{project.name}", "video_target": target,
        "video_sha256": video_sha, "final_identity": identity,
        "quality_evidence": proof, "state": "PENDING_FOUNDER_REVIEW",
        "production_ready": False, "decision": None, "reviewer": None,
        "reviewed_at": None, "scores": None, "auto_qc_result": "PASS",
        "auto_qc_fails": [], "auto_qc_warns": []})


class WebFixture(unittest.TestCase):
    def setUp(self) -> None:
        LOCAL.mkdir(parents=True, exist_ok=True)
        self.project = Path(tempfile.mkdtemp(prefix="tmp-wbweb-", dir=LOCAL))
        self.slug = self.project.name
        _write(self.project / "project.yaml", f"id: {self.slug}\n")
        self.host = ProjectHost(ROOT)
        self.server, self.token = web.make_server(self.host, port=0, token=TOKEN)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        shutil.rmtree(self.project, ignore_errors=True)

    # ------------------------------------------------------------ helpers --
    def request(self, path: str, *, method: str = "GET", body: bytes | None = None,
                headers: dict | None = None):
        request = urllib.request.Request(self.base + path, data=body,
                                         method=method, headers=headers or {})
        try:
            # ``list_projects`` reads every project's status (and hashes its
            # assets), which takes a few seconds on a busy machine; a tight
            # client timeout turned that into a flaky TimeoutError.
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.status, response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8")

    def api(self, path: str, payload: dict | None = None, *, token: str = TOKEN,
            method: str = "POST", extra: dict | None = None):
        headers = {"X-Workbench-Token": token,
                   "Content-Type": "application/json"}
        headers.update(extra or {})
        body = None if method == "GET" else json.dumps(payload or {}).encode("utf-8")
        return self.request(path, method=method, body=body, headers=headers)

    def form(self, path: str, fields: dict):
        body = urllib.parse.urlencode(fields).encode("utf-8")
        return self.request(path, method="POST", body=body, headers={
            "Content-Type": "application/x-www-form-urlencoded"})


class AuthAndBoundaryTests(WebFixture):
    def test_server_binds_loopback_only(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertEqual(web.BIND_HOST, "127.0.0.1")

    def test_pages_and_api_require_the_token(self):
        for path in ("/", "/api/projects", f"/api/project/{self.slug}",
                     f"/project/{self.slug}"):
            status, body = self.request(path)
            self.assertEqual(status, 401, path)
            self.assertIn("TOKEN_REQUIRED", body)
        status, _ = self.request(web.with_token("/api/projects", "wrong-token-value"))
        self.assertEqual(status, 401)
        status, body = self.request(web.with_token("/api/projects", TOKEN))
        self.assertEqual(status, 200)
        self.assertIn(self.slug, body)

    def test_foreign_origin_and_unknown_routes_are_refused(self):
        status, body = self.api(f"/api/project/{self.slug}/plan", {},
                                extra={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        self.assertIn("ORIGIN_REFUSED", body)
        status, body = self.api("/api/project/no-such-project/plan", {})
        self.assertEqual(status, 404)
        status, body = self.api(f"/api/project/{self.slug}/publish", {})
        self.assertEqual(status, 409)
        self.assertIn("COMMAND_UNKNOWN", body)
        status, body = self.api(f"/api/project/{self.slug}/plan", {},
                                token="not-the-token")
        self.assertEqual(status, 401)

    def test_oversized_or_malformed_bodies_are_refused(self):
        # Repeated on purpose: answering an oversize POST without draining
        # the body let the server close the socket while the client was
        # still writing it, so the refusal surfaced as ConnectionAbortedError
        # on Windows instead of the 400.  The drain bound must cover the
        # oversize probe.
        self.assertGreaterEqual(web.DRAIN_LIMIT, web.MAX_BODY + 1)
        for _ in range(5):
            status, body = self.request(
                f"/api/project/{self.slug}/plan", method="POST",
                body=b"x" * (web.MAX_BODY + 1),
                headers={"X-Workbench-Token": TOKEN, "Content-Type": "application/json"})
            self.assertEqual(status, 400)
            self.assertIn("INVALID_LENGTH", body)
        status, body = self.request(
            f"/api/project/{self.slug}/plan", method="POST", body=b"not json",
            headers={"X-Workbench-Token": TOKEN, "Content-Type": "application/json"})
        self.assertEqual(status, 400)
        self.assertIn("INVALID_JSON", body)


class PagesAndApiTests(WebFixture):
    def test_list_page_and_projects_api(self):
        status, page = self.request(web.with_token("/", TOKEN))
        self.assertEqual(status, 200)
        self.assertIn("ContentOps Workbench", page)
        self.assertIn(self.slug, page)
        self.assertIn("Nothing here publishes", page)
        status, body = self.api("/api/projects", method="GET")
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertIn(self.slug, {item["slug"] for item in payload["projects"]})

    def test_board_page_shows_stages_next_step_and_receipts(self):
        status, page = self.request(web.with_token(f"/project/{self.slug}", TOKEN))
        self.assertEqual(status, 200)
        for text in ("Stages", "Next step", "Human review", "Receipts",
                     "Ledger events", "production", "review", "produce-video"):
            self.assertIn(text, page)
        self.assertIn("No signable review is pending", page)

    def test_board_page_offers_human_signature_forms_when_signable(self):
        _make_reviewable(self.project, self.slug)
        status, page = self.request(web.with_token(f"/project/{self.slug}", TOKEN))
        self.assertEqual(status, 200)
        self.assertIn("Sign APPROVE", page)
        self.assertIn("Sign REJECT", page)
        self.assertIn("I am the named reviewer", page)
        self.assertIn("name='confirm'", page)

    def test_api_project_status_and_read_commands(self):
        status, body = self.api(f"/api/project/{self.slug}", method="GET")
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertEqual(payload["status"]["schema"], "contentops.workbench-status/v1")
        self.assertEqual(payload["review"]["state"], "MISSING")
        for command, schema in (("plan", "contentops.workbench-plan/v1"),
                                ("validate", "contentops.workbench-validate/v1"),
                                ("review", "contentops.workbench-review/v1")):
            status, body = self.api(f"/api/project/{self.slug}/{command}", method="GET")
            self.assertEqual(status, 200, command)
            self.assertEqual(json.loads(body)["schema"], schema)

    def test_api_plan_is_dry_run_and_writes_nothing(self):
        status, body = self.api(f"/api/project/{self.slug}/plan", {})
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertTrue(payload["dry_run"])
        self.assertFalse(payload["executed"])
        self.assertFalse((self.project / "ledger").exists(),
                         "the web plan action must not write")

    def test_form_action_goes_through_the_host(self):
        status, page = self.form(f"/project/{self.slug}/action",
                                 {"token": TOKEN, "command": "plan"})
        self.assertEqual(status, 200)
        self.assertIn("Result:", page)
        self.assertIn("plan", page)
        self.assertFalse((self.project / "ledger").exists())
        status, page = self.form(f"/project/{self.slug}/action",
                                 {"token": TOKEN, "command": "validate"})
        self.assertEqual(status, 200)
        self.assertIn("validate", page)


class SignatureThroughWebTests(WebFixture):
    def setUp(self) -> None:
        super().setUp()
        _make_reviewable(self.project, self.slug)
        self.review_path = self.project / "receipts" / "human-review.json"

    def test_web_approve_without_confirm_is_refused_and_leaves_review_untouched(self):
        before = self.review_path.read_bytes()
        status, body = self.api(f"/api/project/{self.slug}/approve", {
            "reviewer": "Alice", "scores": "hook=4", "confirm": ""})
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result["status"], "REFUSED")
        self.assertEqual(result["error"]["code"], "CONFIRMATION_REQUIRED")
        self.assertEqual(self.review_path.read_bytes(), before)
        ops = list((self.project / "ledger" / "operations").glob("*.json"))
        self.assertEqual(len(ops), 1)
        refused = json.loads(ops[0].read_text(encoding="utf-8"))
        self.assertEqual(refused["status"], "REFUSED")
        self.assertEqual(refused["actor"]["kind"], "human")

    def test_web_approve_with_reviewer_scores_and_confirm_signs_through_host(self):
        status, body = self.api(f"/api/project/{self.slug}/approve", {
            "reviewer": "Alice", "scores": "hook=4, clarity=5",
            "note": "watched it", "confirm": "yes"})
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result["status"], "OK", result)
        self.assertEqual(result["decision"], "APPROVE")
        self.assertTrue(result["production_ready"])
        self.assertFalse(result["publish_authorized"])
        signed = json.loads(self.review_path.read_text(encoding="utf-8"))
        self.assertEqual(signed["decision"], "APPROVE")
        self.assertEqual(signed["reviewer"], "Alice")
        self.assertEqual(signed["scores"], {"hook": 4, "clarity": 5})
        self.assertIs(signed["production_ready"], True)
        # the board now reflects the signed review
        status, page = self.request(web.with_token(f"/project/{self.slug}", TOKEN))
        self.assertEqual(status, 200)
        self.assertIn("APPROVED", page)
        self.assertIn("No signable review is pending", page)

    def test_web_reject_form_records_rejection(self):
        status, page = self.form(f"/project/{self.slug}/action", {
            "token": TOKEN, "command": "reject", "reviewer": "Bob",
            "reason": "claim 2 is unsupported", "confirm": "yes"})
        self.assertEqual(status, 200)
        self.assertIn("reject", page)
        signed = json.loads(self.review_path.read_text(encoding="utf-8"))
        self.assertEqual(signed["decision"], "REJECT")
        self.assertEqual(signed["state"], "REJECTED")
        self.assertIs(signed["production_ready"], False)
        self.assertEqual(signed["rejection_reason"], "claim 2 is unsupported")

    def test_web_approve_with_wrong_token_is_refused_and_writes_nothing(self):
        before = self.review_path.read_bytes()
        status, body = self.api(f"/api/project/{self.slug}/approve", {
            "reviewer": "Alice", "scores": "hook=4", "confirm": "yes"},
            token="wrong-token-value")
        self.assertEqual(status, 401)
        self.assertEqual(self.review_path.read_bytes(), before)
        self.assertFalse((self.project / "ledger").exists())

    def test_web_validate_reports_a_clean_signed_project(self):
        self.api(f"/api/project/{self.slug}/approve", {
            "reviewer": "Alice", "scores": "hook=4", "confirm": "yes"})
        status, body = self.api(f"/api/project/{self.slug}/validate", {})
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertTrue(payload["ok"], payload["problems"])
        self.assertEqual(payload["checked"]["operations"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
