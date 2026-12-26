"""Offline #320 online ASR egress/cost authorization and UNKNOWN reconciliation.

Every test uses synthetic audio bytes, a fake transport opener and an
instrumented credential loader. No real key is read, no network call is made and
no audio leaves the process. The decisive assertions are that an invalid or
missing bound grant fails closed with zero credential reads and zero transport
calls, and that an unknown transport outcome records UNKNOWN and blocks blind
retry or acceptance until a named reconciliation resolves it.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for item in (ROOT / "src", ROOT / "scripts"):
    if str(item) not in sys.path:
        sys.path.insert(0, str(item))

import m5_production as m5  # noqa: E402
from contentops.media import asr_egress_auth as auth  # noqa: E402
from contentops.media import asr_siliconflow as sf  # noqa: E402
from contentops.workflow import m5_asr_stage as stage  # noqa: E402

PROCESSOR = "siliconflow:XingChenAGI/XingChenASR-V3.2"
PURPOSE = "narration-asr-backcheck"
SCRIPT = {"lines": [{"id": "l1", "narration": "这一集我们讲清楚混合专家模型的训练成本"}]}
NOW = datetime(2026, 12, 26, 15, 0, 0, tzinfo=timezone.utc)
EXPIRES = "2026-12-26T16:00:00Z"
AUDIO_BYTES = b"RIFF" + b"\0" * 4096


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _text_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def _project(tmp: str, *, account: str | None = "acct") -> Path:
    project = Path(tmp) / "sample"
    (project / "assets" / "voice").mkdir(parents=True)
    (project / "receipts").mkdir(parents=True)
    (project / "assets" / "voice" / "narration.wav").write_bytes(AUDIO_BYTES)
    return project


def _config(account: str | None = "acct") -> dict:
    return {"account_slug": account} if account else {}


def _grant(project: Path, **overrides) -> dict:
    audio = project / "assets" / "voice" / "narration.wav"
    payload = {
        "audio_sha256": _sha256(audio),
        "processor": PROCESSOR,
        "purpose": PURPOSE,
        "expires_at": EXPIRES,
        "cost_scope": {"max_requests": 1, "max_audio_bytes": 64 * 1024,
                       "max_cost_units": 1.0},
    }
    payload.update(overrides)
    return payload


class CredentialSpy:
    def __init__(self, value: str = "sk-synthetic-not-real"):
        self.calls = 0
        self.value = value

    def __call__(self) -> str:
        self.calls += 1
        return self.value


class FakeOpener:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.requests = []

    def __call__(self, request, timeout):
        self.calls.append(request.full_url)
        self.requests.append(request)
        response = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(response, Exception):
            raise response
        if callable(response):
            return response(request, timeout)
        return response


def _body(text: str) -> bytes:
    return json.dumps({"text": text}, ensure_ascii=False).encode("utf-8")


def _online(grant, **overrides) -> dict:
    request = {"opt_in": True, "grant": grant,
               "processor": PROCESSOR, "purpose": PURPOSE}
    request.update(overrides)
    return request


def _run_online(project: Path, online: dict, *, credential_loader, transport_opener,
                account: str | None = "acct", now: datetime = NOW):
    return stage.stage_asr_backcheck(
        project, _config(account), SCRIPT,
        {"audio": "assets/voice/narration.wav"},
        blocked_error=m5.M5Blocked,
        declared_account=lambda cfg: str(cfg.get("account_slug") or ""),
        sha256=_sha256, text_sha=_text_sha, write_json=_write_json,
        online=online,
        credential_loader=credential_loader,
        transport_opener=transport_opener,
        now=now,
    )


def _receipt(project: Path) -> dict:
    return json.loads((project / "receipts" / "asr-backcheck.json")
                      .read_text(encoding="utf-8"))


class ValidGrantTests(unittest.TestCase):
    def test_valid_bound_grant_allows_stubbed_call_and_records_bound_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            grant = _grant(project)
            audio_sha = grant["audio_sha256"]
            creds = CredentialSpy()
            opener = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
            receipt = _run_online(
                project, _online(grant),
                credential_loader=creds, transport_opener=opener)

            self.assertEqual(creds.calls, 1)
            self.assertEqual(len(opener.calls), 1)
            self.assertEqual(receipt["status"], "NO_PROBLEM_DETECTED")
            self.assertEqual(receipt["role"], "DETECTOR_ONLY")
            self.assertFalse(receipt["production_ready"])
            self.assertFalse(receipt["publish_authorized"])
            self.assertFalse(receipt["human_listening_approved"])
            self.assertTrue(receipt["network_called"])
            self.assertTrue(receipt["credentials_read"])
            bound = receipt["authorization"]
            self.assertEqual(bound["status"], "AUTHORIZED")
            self.assertTrue(bound["grant_bound"])
            self.assertEqual(bound["audio_sha256"], audio_sha)
            self.assertEqual(bound["processor"], PROCESSOR)
            self.assertEqual(bound["purpose"], PURPOSE)
            self.assertEqual(bound["expires_at"], "2026-12-26T16:00:00+00:00")
            self.assertEqual(bound["cost_scope"]["max_requests"], 1)
            self.assertEqual(bound["cost_scope"]["max_audio_bytes"], 64 * 1024)
            self.assertEqual(_receipt(project), receipt)
            self.assertFalse((project / "receipts" / "asr-reconciliation.json").exists())

    def test_direct_transport_helper_refuses_before_audio_credentials_when_not_opted_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            creds = CredentialSpy()
            opener = FakeOpener([(200, _body("文本"))])
            with self.assertRaises(auth.EgressAuthorizationError) as ctx:
                sf.transcribe_authorized(
                    project / "assets" / "voice" / "narration.wav",
                    opt_in=False, grant=_grant(project),
                    processor=PROCESSOR, purpose=PURPOSE,
                    credential_loader=creds, opener=opener, now=NOW)
            self.assertEqual(ctx.exception.kind, auth.ONLINE_ASR_NOT_OPTED_IN)
            self.assertEqual(creds.calls, 0)
            self.assertEqual(opener.calls, [])


class DenialTests(unittest.TestCase):
    def _assert_denied(self, project, online, expected_kind, *, now=NOW):
        creds = CredentialSpy()
        opener = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
        with self.assertRaises(m5.M5Blocked) as ctx:
            _run_online(project, online, credential_loader=creds,
                        transport_opener=opener, now=now)
        self.assertIn("ONLINE_ASR_BLOCKED", str(ctx.exception))
        self.assertIn(expected_kind, str(ctx.exception))
        self.assertEqual(creds.calls, 0, "credential loader must not run")
        self.assertEqual(opener.calls, [], "transport must not run")
        receipt = _receipt(project)
        self.assertEqual(receipt["status"], "ONLINE_ASR_DENIED")
        self.assertEqual(receipt["authorization"]["status"], "DENIED")
        self.assertEqual(receipt["authorization"]["reason"], expected_kind)
        self.assertFalse(receipt["network_called"])
        self.assertFalse(receipt["credentials_read"])
        self.assertFalse(receipt["production_ready"])
        self.assertFalse(receipt["publish_authorized"])
        return receipt

    def test_missing_grant_denies_with_zero_egress_and_zero_credential_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            self._assert_denied(project, _online(None), auth.AUTHORIZATION_MISSING)

    def test_each_missing_required_field_denies_with_zero_egress(self):
        fields = ("audio_sha256", "processor", "purpose", "expires_at", "cost_scope")
        expected = {
            "audio_sha256": auth.AUTHORIZATION_INVALID,
            "processor": auth.AUTHORIZATION_INVALID,
            "purpose": auth.AUTHORIZATION_INVALID,
            "expires_at": auth.AUTHORIZATION_INVALID,
            "cost_scope": auth.COST_SCOPE_MISSING,
        }
        for field in fields:
            with self.subTest(field=field), tempfile.TemporaryDirectory() as tmp:
                project = _project(tmp)
                grant = _grant(project)
                grant.pop(field)
                self._assert_denied(project, _online(grant), expected[field])

    def test_expired_grant_denies_with_zero_egress(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            grant = _grant(project, expires_at="2026-12-26T14:59:59Z")
            self._assert_denied(project, _online(grant), auth.AUTHORIZATION_EXPIRED)

    def test_wrong_audio_sha256_denies_with_zero_egress(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            grant = _grant(project, audio_sha256="0" * 64)
            self._assert_denied(project, _online(grant), auth.AUDIO_SHA_MISMATCH)

    def test_replaced_audio_bytes_invalidate_the_bound_grant(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            grant = _grant(project)
            (project / "assets" / "voice" / "narration.wav").write_bytes(
                b"RIFF" + b"\xff" * 4096)
            self._assert_denied(project, _online(grant), auth.AUDIO_SHA_MISMATCH)

    def test_wrong_processor_denies_with_zero_egress(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            self._assert_denied(project, _online(_grant(project), processor="other-asr"),
                                auth.PROCESSOR_MISMATCH)

    def test_wrong_purpose_denies_with_zero_egress(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            self._assert_denied(project, _online(_grant(project), purpose="other-purpose"),
                                auth.PURPOSE_MISMATCH)

    def test_missing_cost_scope_denies_with_zero_egress(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            grant = _grant(project)
            grant.pop("cost_scope")
            self._assert_denied(project, _online(grant), auth.COST_SCOPE_MISSING)

    def test_exceeded_cost_scope_denies_with_zero_egress(self):
        cases = (
            ("audio_bytes", _grant, {"cost_scope": {"max_requests": 1, "max_audio_bytes": 16}},
             {}),
            ("request_count", _grant, {"cost_scope": {"max_requests": 1, "max_audio_bytes": 65536}},
             {"requests_used": 1}),
            ("cost_units", _grant,
             {"cost_scope": {"max_requests": 1, "max_audio_bytes": 65536,
                             "max_cost_units": 0.5}},
             {"estimated_cost_units": 0.75}),
        )
        for label, grant_fn, grant_overrides, request_overrides in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                project = _project(tmp)
                grant = grant_fn(project, **grant_overrides)
                self._assert_denied(project, _online(grant, **request_overrides),
                                    auth.COST_SCOPE_EXCEEDED)

    def test_invalid_cost_scope_shape_denies_with_zero_egress(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            grant = _grant(project, cost_scope={"max_requests": 0})
            self._assert_denied(project, _online(grant), auth.AUTHORIZATION_INVALID)


class UnknownOutcomeReconciliationTests(unittest.TestCase):
    def _run_unknown(self, transport):
        tmp = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        project = _project(tmp)
        grant = _grant(project)
        creds = CredentialSpy()
        opener = FakeOpener([transport] if not callable(transport) else [transport])
        with self.assertRaises(m5.M5Blocked) as ctx:
            _run_online(project, _online(grant), credential_loader=creds,
                        transport_opener=opener)
        self.assertIn("UNKNOWN_RECONCILIATION_REQUIRED", str(ctx.exception))
        self.assertIn("reconcile", str(ctx.exception).lower())
        self.assertEqual(creds.calls, 1)
        self.assertEqual(len(opener.calls), 1)
        receipt = _receipt(project)
        self.assertEqual(receipt["status"], "UNKNOWN")
        self.assertTrue(receipt["reconciliation_required"])
        self.assertTrue(receipt["retry_blocked"])
        self.assertTrue(receipt["acceptance_blocked"])
        self.assertTrue(receipt["manual_listening_required"])
        self.assertFalse(receipt["production_ready"])
        self.assertFalse(receipt["publish_authorized"])
        record = json.loads((project / "receipts" / "asr-reconciliation.json")
                            .read_text(encoding="utf-8"))
        self.assertEqual(record["schema"], auth.RECONCILIATION_SCHEMA)
        self.assertEqual(record["state"], "UNKNOWN")
        self.assertFalse(record["reconciled"])
        self.assertEqual(record["audio_sha256"], grant["audio_sha256"])
        self.assertTrue(record["blind_retry_blocked"])
        self.assertTrue(record["acceptance_blocked"])
        return project, grant

    def test_timeout_unknown_records_reconciliation_and_blocks_blind_retry(self):
        def timeout(_request, _timeout):
            raise TimeoutError("synthetic timeout")

        project, grant = self._run_unknown(timeout)
        creds = CredentialSpy()
        opener = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
        with self.assertRaises(m5.M5Blocked) as ctx:
            _run_online(project, _online(grant), credential_loader=creds,
                        transport_opener=opener)
        self.assertIn("UNKNOWN_RECONCILIATION_REQUIRED", str(ctx.exception))
        self.assertEqual(creds.calls, 0)
        self.assertEqual(opener.calls, [])
        self.assertEqual(_receipt(project)["status"], "UNKNOWN")

    def test_503_unknown_records_reconciliation(self):
        project, _grant_value = self._run_unknown((503, b"busy"))
        record = json.loads((project / "receipts" / "asr-reconciliation.json")
                            .read_text(encoding="utf-8"))
        self.assertEqual(record["state"], "UNKNOWN")

    def test_named_reconciliation_clears_the_retry_block(self):
        def timeout(_request, _timeout):
            raise TimeoutError("synthetic timeout")

        project, grant = self._run_unknown(timeout)
        with self.assertRaises(ValueError):
            stage.reconcile_unknown_asr(project, outcome="NOT_DELIVERED",
                                        reviewer="   ")
        resolved = stage.reconcile_unknown_asr(
            project, outcome="NOT_DELIVERED", reviewer="Owner",
            note="provider dashboard shows no delivered request")
        self.assertEqual(resolved["state"], "RECONCILED")
        self.assertTrue(resolved["reconciled"])
        self.assertEqual(resolved["resolution"]["reviewer"], "Owner")
        self.assertFalse(resolved["blind_retry_blocked"])

        creds = CredentialSpy()
        opener = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
        receipt = _run_online(project, _online(grant), credential_loader=creds,
                              transport_opener=opener)
        self.assertEqual(receipt["status"], "NO_PROBLEM_DETECTED")
        self.assertEqual(creds.calls, 1)
        self.assertEqual(len(opener.calls), 1)
        self.assertFalse(receipt["production_ready"])


class RegressionHardeningTests(unittest.TestCase):
    def test_b1_audio_swap_after_validation_uploads_authorized_bytes(self):
        swapped = b"RIFF" + b"\xff" * (len(AUDIO_BYTES) - 4)
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            grant = _grant(project)
            audio = project / "assets" / "voice" / "narration.wav"

            class SwappingCredentials(CredentialSpy):
                def __call__(self):
                    self.calls += 1
                    audio.write_bytes(swapped)
                    return self.value

            creds = SwappingCredentials()
            opener = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
            receipt = _run_online(project, _online(grant), credential_loader=creds,
                                  transport_opener=opener)
            self.assertEqual(creds.calls, 1)
            self.assertEqual(len(opener.calls), 1)
            self.assertEqual(receipt["authorization"]["audio_sha256"],
                             hashlib.sha256(AUDIO_BYTES).hexdigest())
            self.assertEqual(receipt["audio_sha256"],
                             hashlib.sha256(AUDIO_BYTES).hexdigest())
            self.assertEqual(receipt["audio_bytes"], len(AUDIO_BYTES))
            body = opener.requests[0].data or b""
            self.assertIn(AUDIO_BYTES, body)
            self.assertNotIn(swapped, body)

    def test_h1_second_call_with_same_max_requests_1_grant_is_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            grant = _grant(project)
            first = _run_online(
                project, _online(grant),
                credential_loader=CredentialSpy(),
                transport_opener=FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))]))
            self.assertEqual(first["status"], "NO_PROBLEM_DETECTED")
            usage = json.loads((project / "receipts" / "asr-usage.json")
                               .read_text(encoding="utf-8"))
            self.assertEqual(usage["grants"][first["authorization"]["grant_id"]]
                             ["requests_used"], 1)

            creds = CredentialSpy()
            opener = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
            with self.assertRaises(m5.M5Blocked) as ctx:
                _run_online(project, _online(grant), credential_loader=creds,
                            transport_opener=opener)
            self.assertIn(auth.COST_SCOPE_EXCEEDED, str(ctx.exception))
            self.assertEqual(creds.calls, 0)
            self.assertEqual(opener.calls, [])
            receipt = _receipt(project)
            self.assertEqual(receipt["status"], "ONLINE_ASR_DENIED")
            self.assertEqual(receipt["authorization"]["reason"], auth.COST_SCOPE_EXCEEDED)
            self.assertFalse(receipt["network_called"])
            self.assertFalse(receipt["credentials_read"])

    def test_h1_delivered_reconciliation_keeps_request_counted(self):
        def timeout(_request, _timeout):
            raise TimeoutError("synthetic timeout")

        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            grant = _grant(project)
            opener = FakeOpener([timeout])
            with self.assertRaises(m5.M5Blocked) as first:
                _run_online(project, _online(grant),
                            credential_loader=CredentialSpy(), transport_opener=opener)
            self.assertIn("UNKNOWN_RECONCILIATION_REQUIRED", str(first.exception))
            resolved = stage.reconcile_unknown_asr(
                project, outcome="DELIVERED", reviewer="Owner",
                note="provider confirms the request was delivered")
            self.assertEqual(resolved["resolution"]["outcome"], "DELIVERED")
            usage = json.loads((project / "receipts" / "asr-usage.json")
                               .read_text(encoding="utf-8"))
            entry = usage["grants"][resolved.get("grant_id", next(iter(usage["grants"])))]
            self.assertEqual(entry["requests_used"], 1)

            creds = CredentialSpy()
            retry = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
            with self.assertRaises(m5.M5Blocked) as ctx:
                _run_online(project, _online(grant), credential_loader=creds,
                            transport_opener=retry)
            self.assertIn(auth.COST_SCOPE_EXCEEDED, str(ctx.exception))
            self.assertEqual(creds.calls, 0)
            self.assertEqual(retry.calls, [])
            self.assertEqual(_receipt(project)["status"], "ONLINE_ASR_DENIED")

    def test_h1_not_delivered_reconciliation_releases_reserved_attempt(self):
        def timeout(_request, _timeout):
            raise TimeoutError("synthetic timeout")

        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            grant = _grant(project)
            with self.assertRaises(m5.M5Blocked):
                _run_online(project, _online(grant),
                            credential_loader=CredentialSpy(),
                            transport_opener=FakeOpener([timeout]))
            resolved = stage.reconcile_unknown_asr(
                project, outcome="NOT_DELIVERED", reviewer="Owner",
                note="provider confirms no delivery")
            usage = json.loads((project / "receipts" / "asr-usage.json")
                               .read_text(encoding="utf-8"))
            entry = usage["grants"][next(iter(usage["grants"]))]
            self.assertEqual(entry["requests_used"], 0)
            self.assertEqual(resolved["resolution"]["usage_effect"],
                             "released_reserved_attempt")
            creds = CredentialSpy()
            opener = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
            receipt = _run_online(project, _online(grant), credential_loader=creds,
                                  transport_opener=opener)
            self.assertEqual(receipt["status"], "NO_PROBLEM_DETECTED")
            self.assertEqual(creds.calls, 1)
            self.assertEqual(len(opener.calls), 1)

    def test_h1_cost_units_budget_persists_across_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            grant = _grant(project, cost_scope={"max_requests": 3,
                                                "max_audio_bytes": 64 * 1024,
                                                "max_cost_units": 0.5})
            first = _run_online(
                project, _online(grant, estimated_cost_units=0.3),
                credential_loader=CredentialSpy(),
                transport_opener=FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))]))
            self.assertEqual(first["status"], "NO_PROBLEM_DETECTED")
            creds = CredentialSpy()
            opener = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
            with self.assertRaises(m5.M5Blocked) as ctx:
                _run_online(project, _online(grant, estimated_cost_units=0.3),
                            credential_loader=creds, transport_opener=opener)
            self.assertIn(auth.COST_SCOPE_EXCEEDED, str(ctx.exception))
            self.assertEqual(creds.calls, 0)
            self.assertEqual(opener.calls, [])

    def test_h2_non_oserror_and_adapter_errors_record_unknown_and_block_retry(self):
        def bad_status_line(_request, _timeout):
            raise http.client.BadStatusLine("synthetic bad status line")

        def adapter_runtime(_request, _timeout):
            raise RuntimeError("synthetic adapter bug")

        for label, raiser in (("bad_status_line", bad_status_line),
                              ("adapter_runtime", adapter_runtime)):
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                project = _project(tmp)
                grant = _grant(project)
                creds = CredentialSpy()
                opener = FakeOpener([raiser])
                with self.assertRaises(m5.M5Blocked) as ctx:
                    _run_online(project, _online(grant), credential_loader=creds,
                                transport_opener=opener)
                self.assertIn("UNKNOWN_RECONCILIATION_REQUIRED", str(ctx.exception))
                self.assertEqual(creds.calls, 1)
                self.assertEqual(len(opener.calls), 1)
                receipt = _receipt(project)
                self.assertEqual(receipt["status"], "UNKNOWN")
                self.assertTrue(receipt["reconciliation_required"])
                self.assertTrue(receipt["retry_blocked"])
                self.assertTrue(receipt["acceptance_blocked"])
                record = json.loads((project / "receipts" / "asr-reconciliation.json")
                                    .read_text(encoding="utf-8"))
                self.assertEqual(record["state"], "UNKNOWN")
                self.assertFalse(record["reconciled"])
                retry_creds = CredentialSpy()
                retry = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
                with self.assertRaises(m5.M5Blocked) as retry_ctx:
                    _run_online(project, _online(grant), credential_loader=retry_creds,
                                transport_opener=retry)
                self.assertIn("UNKNOWN_RECONCILIATION_REQUIRED", str(retry_ctx.exception))
                self.assertEqual(retry_creds.calls, 0)
                self.assertEqual(retry.calls, [])

    def test_m1_datetime_expires_at_denial_receipt_is_json_safe(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            grant = _grant(project, expires_at=datetime(2026, 12, 26, 16, 0,
                                                        tzinfo=timezone.utc),
                           audio_sha256="0" * 64)
            creds = CredentialSpy()
            opener = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
            with self.assertRaises(m5.M5Blocked) as ctx:
                _run_online(project, _online(grant), credential_loader=creds,
                            transport_opener=opener)
            self.assertIn(auth.AUDIO_SHA_MISMATCH, str(ctx.exception))
            self.assertEqual(creds.calls, 0)
            self.assertEqual(opener.calls, [])
            receipt = _receipt(project)
            self.assertEqual(receipt["status"], "ONLINE_ASR_DENIED")
            self.assertEqual(receipt["authorization"]["expires_at"],
                             "2026-12-26T16:00:00+00:00")

    def test_m2_naive_expires_at_is_rejected(self):
        naive_values = ("2026-12-26T16:00:00", datetime(2026, 12, 26, 16, 0, 0))
        for value in naive_values:
            with self.subTest(expires_at=repr(value)), tempfile.TemporaryDirectory() as tmp:
                project = _project(tmp)
                grant = _grant(project, expires_at=value)
                creds = CredentialSpy()
                opener = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
                with self.assertRaises(m5.M5Blocked) as ctx:
                    _run_online(project, _online(grant), credential_loader=creds,
                                transport_opener=opener)
                self.assertIn(auth.AUTHORIZATION_INVALID, str(ctx.exception))
                self.assertEqual(creds.calls, 0)
                self.assertEqual(opener.calls, [])
                self.assertEqual(_receipt(project)["status"], "ONLINE_ASR_DENIED")

    def test_m3_bad_numeric_types_raise_authorization_error_not_raw_typeerror(self):
        cases = (("requests_used", {"requests_used": "1"}),
                 ("estimated_cost_units", {"estimated_cost_units": "0.2"}))
        for label, overrides in cases:
            with self.subTest(field=label), tempfile.TemporaryDirectory() as tmp:
                project = _project(tmp)
                grant = _grant(project)
                creds = CredentialSpy()
                opener = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
                with self.assertRaises(m5.M5Blocked) as ctx:
                    _run_online(project, _online(grant, **overrides),
                                credential_loader=creds, transport_opener=opener)
                self.assertIn(auth.AUTHORIZATION_INVALID, str(ctx.exception))
                self.assertEqual(creds.calls, 0)
                self.assertEqual(opener.calls, [])
                self.assertEqual(_receipt(project)["status"], "ONLINE_ASR_DENIED")
                with self.assertRaises(auth.EgressAuthorizationError):
                    auth.validate_grant(
                        grant, audio_sha256=grant["audio_sha256"],
                        audio_bytes=len(AUDIO_BYTES), processor=PROCESSOR,
                        purpose=PURPOSE, now=NOW, **overrides)

    def test_l2_opt_in_requires_strict_true_boolean(self):
        self.assertTrue(stage._is_online_opt_in({"opt_in": True}))
        self.assertFalse(stage._is_online_opt_in({"opt_in": "false"}))
        self.assertFalse(stage._is_online_opt_in({"opt_in": 1}))
        self.assertTrue(stage._is_online_opt_in(True))
        self.assertFalse(stage._is_online_opt_in("false"))
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            creds = CredentialSpy()
            opener = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
            with self.assertRaises(m5.M5Blocked) as ctx:
                stage.stage_asr_backcheck(
                    project, _config("acct"), SCRIPT,
                    {"audio": "assets/voice/narration.wav"},
                    blocked_error=m5.M5Blocked,
                    declared_account=lambda cfg: str(cfg.get("account_slug") or ""),
                    sha256=_sha256, text_sha=_text_sha, write_json=_write_json,
                    online={"opt_in": "false", "grant": _grant(project),
                            "processor": PROCESSOR, "purpose": PURPOSE},
                    credential_loader=creds, transport_opener=opener, now=NOW)
            self.assertIn("ONLINE_ASR_BLOCKED", str(ctx.exception))
            self.assertEqual(creds.calls, 0)
            self.assertEqual(opener.calls, [])
            self.assertEqual(_receipt(project)["status"], "SKIPPED")


class DefaultOfflinePreservationTests(unittest.TestCase):
    def test_no_opt_in_keeps_default_offline_manual_path_without_egress(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            creds = CredentialSpy()
            opener = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
            with self.assertRaises(m5.M5Blocked) as ctx:
                stage.stage_asr_backcheck(
                    project, _config("acct"), SCRIPT,
                    {"audio": "assets/voice/narration.wav"},
                    blocked_error=m5.M5Blocked,
                    declared_account=lambda cfg: str(cfg.get("account_slug") or ""),
                    sha256=_sha256, text_sha=_text_sha, write_json=_write_json,
                    online={"opt_in": False, "grant": _grant(project),
                            "processor": PROCESSOR, "purpose": PURPOSE},
                    credential_loader=creds, transport_opener=opener, now=NOW)
            self.assertIn("ONLINE_ASR_BLOCKED", str(ctx.exception))
            self.assertIn("manual listening", str(ctx.exception))
            self.assertEqual(creds.calls, 0)
            self.assertEqual(opener.calls, [])
            receipt = _receipt(project)
            self.assertEqual(receipt["status"], "SKIPPED")
            self.assertFalse(receipt["network_called"])
            self.assertTrue(receipt["manual_listening_required"])
            self.assertTrue(receipt["blocks_human_review"])
            self.assertFalse(receipt["production_ready"])
            self.assertFalse(receipt["publish_authorized"])
            self.assertTrue(receipt["account_bound"])
            self.assertNotIn("authorization", receipt)
            self.assertFalse((project / "receipts" / "asr-reconciliation.json").exists())

    def test_missing_credential_after_valid_grant_sends_no_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            creds = CredentialSpy("")
            opener = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
            with self.assertRaises(m5.M5Blocked) as ctx:
                _run_online(project, _online(_grant(project)),
                            credential_loader=creds, transport_opener=opener)
            self.assertIn("manual listening", str(ctx.exception))
            self.assertEqual(creds.calls, 1)
            self.assertEqual(opener.calls, [])
            receipt = _receipt(project)
            self.assertEqual(receipt["status"], "SKIPPED")
            self.assertFalse(receipt["network_called"])
            self.assertIn("MISSING_CREDENTIAL", receipt["detail"])
            self.assertFalse(receipt["production_ready"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
