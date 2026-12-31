"""MiniMax subscription ASR (asr-1.0) adapter, policy grant derivation and the
policy-gated M5 path.

Every test uses synthetic audio bytes, a fake transport opener / injected
transcriber and an instrumented credential loader. No real key is read, no
network call is made and no audio leaves the process. The decisive assertions
are that every denial happens before any credential read or transport call,
and that the M5 MiniMax path works only behind a verified project policy.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
for item in (ROOT / "src", ROOT / "scripts"):
    if str(item) not in sys.path:
        sys.path.insert(0, str(item))

import m5_production as m5  # noqa: E402
import asr_authorize  # noqa: E402
from contentops.media import asr_egress_auth as auth  # noqa: E402
from contentops.media import asr_minimax as mm  # noqa: E402
from contentops.media import asr_policy as asr_policy  # noqa: E402
from contentops.media import asr_siliconflow as sf  # noqa: E402
from contentops.workflow import m5_asr_stage as stage  # noqa: E402

PROCESSOR = mm.PROCESSOR
PURPOSE = mm.PURPOSE
TEST_KEY = "sk-minimax-synthetic-not-real"
NOW = datetime(2026, 12, 31, 12, 0, 0, tzinfo=timezone.utc)
EXPIRES = "2027-01-31T00:00:00Z"
AUDIO_BYTES = b"RIFF" + b"\0" * 4096
SCRIPT = {"lines": [{"id": "l1", "narration": "这一集我们讲清楚混合专家模型的训练成本"}]}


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


def _policy_payload(**overrides) -> dict:
    payload = {
        "schema": asr_policy.POLICY_SCHEMA,
        "processor": PROCESSOR,
        "purpose": PURPOSE,
        "reviewer": "Founder",
        "approved_at": "2026-12-31T00:00:00Z",
        "expires_at": EXPIRES,
        "cost_scope": {"max_requests": 5, "max_audio_bytes": 64 * 1024,
                       "max_cost_units": 600.0},
        "note": "synthetic fixture policy",
    }
    payload.update(overrides)
    return payload


def _seed_policy(project: Path, **overrides) -> Path:
    return asr_policy.write_policy(project / asr_policy.POLICY_REL,
                                   _policy_payload(**overrides), now=NOW)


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
    def __init__(self, value: str = TEST_KEY):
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


def _body(text: str, *, segments=None, trace_id="trace-1", duration=12.5) -> bytes:
    payload = {"text": text, "duration": duration,
               "n_speakers": 1, "trace_id": trace_id}
    if segments is not None:
        payload["segments"] = segments
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


class PublicAdapterTests(unittest.TestCase):
    def test_public_transcribe_refuses_before_any_audio_or_credential_read(self):
        creds = CredentialSpy()
        opener = FakeOpener([(200, _body("文本"))])
        with self.assertRaises(mm.AsrTransportError) as ctx:
            mm.transcribe(Path("/nowhere/audio.wav"))
        self.assertEqual(ctx.exception.kind, "ONLINE_ASR_BLOCKED")
        self.assertEqual(creds.calls, 0)
        self.assertEqual(opener.calls, [])

    def test_no_opt_in_denies_with_zero_egress_and_zero_credential_reads(self):
        creds = CredentialSpy()
        opener = FakeOpener([(200, _body("文本"))])
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            with self.assertRaises(auth.EgressAuthorizationError) as ctx:
                mm.transcribe_authorized(
                    project / "assets" / "voice" / "narration.wav",
                    opt_in=False, grant=_grant(project),
                    processor=PROCESSOR, purpose=PURPOSE,
                    credential_loader=creds, opener=opener, now=NOW)
        self.assertEqual(ctx.exception.kind, auth.ONLINE_ASR_NOT_OPTED_IN)
        self.assertEqual(creds.calls, 0)
        self.assertEqual(opener.calls, [])


class PreTransportDenialTests(unittest.TestCase):
    """Every invalid grant is refused before the credential loader runs."""

    def _assert_denied(self, *, grant, processor=PROCESSOR, purpose=PURPOSE,
                       now=NOW, requests_used=0, estimated=0.0):
        creds = CredentialSpy()
        opener = FakeOpener([(200, _body("文本"))])
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            with self.assertRaises((auth.EgressAuthorizationError,
                                    mm.AsrTransportError)) as ctx:
                mm.transcribe_authorized(
                    project / "assets" / "voice" / "narration.wav",
                    opt_in=True, grant=grant, processor=processor, purpose=purpose,
                    credential_loader=creds, opener=opener, now=now,
                    requests_used=requests_used, estimated_cost_units=estimated)
        self.assertEqual(creds.calls, 0, "credential loader must not run")
        self.assertEqual(opener.calls, [], "transport must not run")
        return ctx.exception

    def test_missing_grant_denies_before_credentials(self):
        exc = self._assert_denied(grant=None)
        self.assertEqual(exc.kind, auth.AUTHORIZATION_MISSING)

    def test_expired_grant_denies_before_credentials(self):
        exc = self._assert_denied(grant=_grant(_project(tempfile.mkdtemp()),
                                               expires_at="2026-12-31T11:59:59Z"))
        self.assertEqual(exc.kind, auth.AUTHORIZATION_EXPIRED)

    def test_wrong_audio_sha256_denies_before_credentials(self):
        exc = self._assert_denied(grant=_grant(_project(tempfile.mkdtemp()),
                                               audio_sha256="0" * 64))
        self.assertEqual(exc.kind, auth.AUDIO_SHA_MISMATCH)

    def test_processor_mismatch_denies_before_credentials(self):
        exc = self._assert_denied(grant=_grant(_project(tempfile.mkdtemp())),
                                  processor="other-asr")
        self.assertEqual(exc.kind, auth.PROCESSOR_MISMATCH)

    def test_cost_scope_exceeded_denies_before_credentials(self):
        exc = self._assert_denied(
            grant=_grant(_project(tempfile.mkdtemp()),
                         cost_scope={"max_requests": 1, "max_audio_bytes": 16}),
            requests_used=0)
        self.assertEqual(exc.kind, auth.COST_SCOPE_EXCEEDED)

    def test_opener_none_without_live_transport_blocks_before_credentials(self):
        creds = CredentialSpy()
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            with self.assertRaises(mm.AsrTransportError) as ctx:
                mm.transcribe_authorized(
                    project / "assets" / "voice" / "narration.wav",
                    opt_in=True, grant=_grant(project),
                    processor=PROCESSOR, purpose=PURPOSE,
                    credential_loader=creds, opener=None, now=NOW)
        # The grant above is valid, so the denial must be the live-transport
        # block, and it must happen before the credential loader runs.
        self.assertEqual(ctx.exception.kind, "ONLINE_ASR_BLOCKED")
        self.assertEqual(creds.calls, 0)


class PolicyGrantTests(unittest.TestCase):
    def test_policy_derived_grant_passes_validate_grant_and_runs_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            _seed_policy(project)
            policy = asr_policy.load_and_verify_policy(project, now=NOW)
            grant = asr_policy.derive_grant(
                policy, _sha256(project / "assets" / "voice" / "narration.wav"),
                len(AUDIO_BYTES), now=NOW)
            summary = auth.validate_grant(
                grant, audio_sha256=grant["audio_sha256"],
                audio_bytes=len(AUDIO_BYTES), processor=PROCESSOR,
                purpose=PURPOSE, now=NOW)
            self.assertEqual(summary["status"], "AUTHORIZED")
            self.assertEqual(grant["policy_reviewer"], "Founder")

            before = []
            creds = CredentialSpy()
            opener = FakeOpener([(200, _body("这一集我们讲清楚混合专家模型的训练成本"))])
            authorized = mm.transcribe_authorized(
                project / "assets" / "voice" / "narration.wav",
                opt_in=True, grant=grant, processor=PROCESSOR, purpose=PURPOSE,
                credential_loader=creds, opener=opener, now=NOW,
                before_transport=before.append)
            self.assertEqual(len(before), 1, "before_transport must run exactly once")
            self.assertEqual(creds.calls, 1)
            self.assertEqual(len(opener.calls), 1)
            self.assertEqual(authorized.authorization["status"], "AUTHORIZED")

    def test_policy_rejected_when_expired_or_reviewer_not_a_named_human(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            with self.assertRaises(asr_policy.AsrPolicyError) as expired:
                asr_policy.write_policy(
                    project / asr_policy.POLICY_REL,
                    _policy_payload(expires_at="2026-01-01T00:00:00Z"), now=NOW)
            self.assertEqual(expired.exception.code, asr_policy.POLICY_EXPIRED)
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            for reviewer in ("agent", "auto", ""):
                with self.subTest(reviewer=reviewer), self.assertRaises(
                        asr_policy.AsrPolicyError) as ctx:
                    asr_policy.write_policy(
                        project / asr_policy.POLICY_REL,
                        _policy_payload(reviewer=reviewer), now=NOW)
                self.assertEqual(ctx.exception.code, asr_policy.REVIEWER_REQUIRED)

    def test_load_policy_fails_closed_when_missing_or_corrupt(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            with self.assertRaises(asr_policy.AsrPolicyError) as missing:
                asr_policy.load_and_verify_policy(project, now=NOW)
            self.assertEqual(missing.exception.code, asr_policy.POLICY_MISSING)
            (project / asr_policy.POLICY_REL).write_text("{not json", encoding="utf-8")
            with self.assertRaises(asr_policy.AsrPolicyError) as corrupt:
                asr_policy.load_and_verify_policy(project, now=NOW)
            self.assertEqual(corrupt.exception.code, asr_policy.POLICY_INVALID)

    def test_script_sha256_binding_is_enforced_on_derivation(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            _seed_policy(project, script_sha256="a" * 64)
            policy = asr_policy.load_and_verify_policy(project, now=NOW)
            with self.assertRaises(asr_policy.AsrPolicyError) as ctx:
                asr_policy.derive_grant(policy, "b" * 64, len(AUDIO_BYTES),
                                        now=NOW, script_sha256="c" * 64)
            self.assertEqual(ctx.exception.code, asr_policy.SCRIPT_SHA_MISMATCH)
            grant = asr_policy.derive_grant(policy, "b" * 64, len(AUDIO_BYTES),
                                            now=NOW, script_sha256="a" * 64)
            self.assertEqual(grant["audio_sha256"], "b" * 64)

    def test_derived_grant_id_is_stable_and_audit_bound(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            _seed_policy(project)
            policy = asr_policy.load_and_verify_policy(project, now=NOW)
            sha = _sha256(project / "assets" / "voice" / "narration.wav")
            grant = asr_policy.derive_grant(policy, sha, len(AUDIO_BYTES), now=NOW)
            self.assertEqual(auth.grant_id_for(grant), auth.grant_id_for(grant))
            self.assertEqual(grant["processor"], PROCESSOR)
            self.assertEqual(grant["purpose"], PURPOSE)


class CliTests(unittest.TestCase):
    def test_cli_without_confirm_refuses_to_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "proj"
            project.mkdir()
            code = asr_authorize.main([
                "--project", str(project), "--reviewer", "Founder",
                "--expires-at", EXPIRES, "--max-requests", "5",
                "--max-audio-bytes", str(64 * 1024)])
            self.assertEqual(code, 4)
            self.assertFalse((project / asr_policy.POLICY_REL).exists())

    def test_cli_confirm_writes_policy_and_check_verifies_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "proj"
            project.mkdir()
            code = asr_authorize.main([
                "--project", str(project), "--reviewer", "Founder",
                "--expires-at", EXPIRES, "--max-requests", "5",
                "--max-audio-bytes", str(64 * 1024), "--max-cost-units", "600",
                "--confirm"])
            self.assertEqual(code, 0)
            policy = asr_policy.load_and_verify_policy(project)
            self.assertEqual(policy["reviewer"], "Founder")
            self.assertEqual(asr_authorize.main(
                ["--project", str(project), "--check"]), 0)

    def test_cli_check_reports_missing_policy_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "proj"
            project.mkdir()
            self.assertEqual(asr_authorize.main(
                ["--project", str(project), "--check"]), 4)


class TransportContractTests(unittest.TestCase):
    """The wire contract: headers, form fields and response parsing."""

    def _run_once(self, tmp: str, *, opener=None, body=None, status=200):
        project = _project(tmp)
        grant = _grant(project)
        creds = CredentialSpy()
        opener = opener or FakeOpener([(status, body or _body("文本"))])
        return mm.transcribe_authorized(
            project / "assets" / "voice" / "narration.wav",
            opt_in=True, grant=grant, processor=PROCESSOR, purpose=PURPOSE,
            credential_loader=creds, opener=opener, now=NOW), opener, creds

    def test_verbose_json_parses_text_segments_trace_and_billed_duration(self):
        segments = [
            {"id": 0, "start": 0.1, "end": 1.66, "speaker": "S1", "text": "这一集"},
            {"id": 1, "start": 1.7, "end": 3.2, "speaker": "S1", "text": "讲成本"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            authorized, _, _ = self._run_once(
                tmp, body=_body("这一集 讲成本", segments=segments,
                                trace_id="trace-abc", duration=42.5))
        t = authorized.transcription
        self.assertEqual(t.text, "这一集 讲成本")
        self.assertEqual(t.request_id, "trace-abc")
        self.assertEqual(len(t.timestamps), 2)
        self.assertEqual(t.timestamps[0]["text"], "这一集")
        self.assertEqual(t.capabilities["billed_duration_s"], 42.5)
        self.assertEqual(t.capabilities["timestamp_level"], "word")
        self.assertEqual(t.capabilities["response_format"], "verbose_json")
        self.assertFalse(t.capabilities["can_approve_quality"])

    def test_request_carries_bearer_language_header_and_minimax_form_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, opener, _ = self._run_once(tmp)
        request: urllib.request.Request = opener.requests[0]
        self.assertEqual(request.full_url, mm.DEFAULT_ENDPOINT)
        self.assertEqual(request.get_header("Authorization"),
                         f"Bearer {TEST_KEY}")
        self.assertEqual(request.headers["Language"], "zh")
        body = (request.data or b"").decode("utf-8", errors="replace")
        self.assertIn('name="model"', body)
        self.assertIn(mm.DEFAULT_MODEL, body)
        self.assertIn('name="response_format"', body)
        self.assertIn("verbose_json", body)
        self.assertIn('name="timestamp_level"', body)
        self.assertIn("word", body)
        self.assertNotIn('name="language"', body)

    def test_status_errors_are_classified_without_leaking_the_key(self):
        cases = ((401, "CREDENTIAL"), (402, "REQUEST"), (400, "REQUEST"),
                 (413, "OVERSIZE"), (500, "UNAVAILABLE"), (429, "UNAVAILABLE"))
        for status, kind in cases:
            with self.subTest(status=status), tempfile.TemporaryDirectory() as tmp:
                opener = FakeOpener([(status, json.dumps(
                    {"error": {"message": f"bad request {TEST_KEY}"}}).encode("utf-8"))])
                with self.assertRaises(mm.AsrTransportError) as ctx:
                    self._run_once(tmp, opener=opener)
                self.assertEqual(ctx.exception.kind, kind)
                self.assertNotIn(TEST_KEY, ctx.exception.detail)
                self.assertIn("[redacted]", ctx.exception.detail)

    def test_empty_text_is_empty_transcript_not_a_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(mm.AsrTransportError) as ctx:
                self._run_once(tmp, body=_body("   "))
        self.assertEqual(ctx.exception.kind, "EMPTY_TRANSCRIPT")

    def test_non_object_and_invalid_json_are_protocol_errors(self):
        for raw in (b'["not", "an", "object"]', b"definitely not json"):
            with self.subTest(raw=raw[:12]), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(mm.AsrTransportError) as ctx:
                    self._run_once(tmp, body=raw)
                self.assertEqual(ctx.exception.kind, "PROTOCOL")

    def test_oversize_audio_refused_before_transport(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            big = project / "assets" / "voice" / "narration.wav"
            big.write_bytes(b"\0" * (mm.MAX_FILE_BYTES + 1))
            creds = CredentialSpy()
            opener = FakeOpener([(200, _body("文本"))])
            with self.assertRaises(mm.AsrTransportError) as ctx:
                mm.transcribe_authorized(
                    big, opt_in=True,
                    grant={"audio_sha256": _sha256(big), "processor": PROCESSOR,
                           "purpose": PURPOSE, "expires_at": EXPIRES,
                           "cost_scope": {"max_requests": 1,
                                          "max_audio_bytes": mm.MAX_FILE_BYTES + 8}},
                    processor=PROCESSOR, purpose=PURPOSE,
                    credential_loader=creds, opener=opener, now=NOW)
            self.assertEqual(ctx.exception.kind, "OVERSIZE")
        self.assertEqual(opener.calls, [])


class FakeMinimaxTranscriber:
    """Injected fake for the M5 MiniMax path; never touches the network."""

    def __init__(self, text="这一集我们讲清楚混合专家模型的训练成本",
                 segments=None, error=None):
        self.calls = []
        self.text = text
        self.segments = segments or ()
        self.error = error

    def __call__(self, audio_path: Path, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        summary = auth.validate_grant(
            kwargs["grant"],
            audio_sha256=hashlib.sha256(Path(audio_path).read_bytes()).hexdigest(),
            audio_bytes=Path(audio_path).stat().st_size,
            processor=kwargs["processor"], purpose=kwargs["purpose"],
            now=kwargs.get("now"))
        if kwargs.get("before_transport") is not None:
            kwargs["before_transport"](summary)
        transcription = mm.Transcription(
            text=self.text, model="asr-1.0", endpoint=mm.DEFAULT_ENDPOINT,
            attempts=1, language="zh", timestamps=tuple(self.segments),
            capabilities={"text": True, "timestamps": bool(self.segments),
                          "billed_duration_s": 12.5,
                          "role": "DETECTOR_ONLY", "can_approve_quality": False},
            request_id="trace-stage")
        return mm.AuthorizedTranscription(transcription=transcription,
                                          authorization=summary)


def _run_stage(project: Path, *, config=None, transcriber=None, credential_loader=None,
               transport_opener=None, now=NOW):
    return stage.stage_asr_backcheck(
        project, config or {"account_slug": "acct"}, SCRIPT,
        {"audio": "assets/voice/narration.wav"},
        blocked_error=m5.M5Blocked,
        declared_account=lambda cfg: str(cfg.get("account_slug") or ""),
        sha256=_sha256, text_sha=_text_sha, write_json=_write_json,
        transcriber=transcriber,
        credential_loader=credential_loader,
        transport_opener=transport_opener,
        now=now)


def _receipt(project: Path) -> dict:
    return json.loads((project / "receipts" / "asr-backcheck.json")
                      .read_text(encoding="utf-8"))


class M5MinimaxStageTests(unittest.TestCase):
    def test_policy_backed_minimax_stage_runs_without_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            _seed_policy(project)
            fake = FakeMinimaxTranscriber(segments=[
                {"id": 0, "start": 0.1, "end": 1.66, "speaker": "S1", "text": "这一集"}])
            receipt = _run_stage(project, transcriber=fake)
            self.assertEqual(len(fake.calls), 1)
            self.assertEqual(receipt["provider"], "minimax")
            self.assertEqual(receipt["model"], "asr-1.0")
            self.assertEqual(receipt["schema"], "contentops.asr-backcheck/v1")
            self.assertEqual(receipt["authorization_origin"], "project-policy")
            self.assertEqual(receipt["policy_reviewer"], "Founder")
            self.assertEqual(receipt["status"], "NO_PROBLEM_DETECTED")
            self.assertEqual(receipt["segments"][0]["text"], "这一集")
            self.assertFalse(receipt["production_ready"])
            self.assertFalse(receipt["publish_authorized"])
            usage = json.loads((project / "receipts" / "asr-usage.json")
                               .read_text(encoding="utf-8"))
            self.assertEqual(len(usage["grants"]), 1)

    def test_minimax_provider_without_policy_fails_closed_with_zero_egress(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            fake = FakeMinimaxTranscriber()
            creds = CredentialSpy()
            opener = FakeOpener([(200, _body("文本"))])
            with self.assertRaises(m5.M5Blocked) as ctx:
                _run_stage(project, config={"account_slug": "acct",
                                            "asr_provider": "minimax"},
                           transcriber=fake, credential_loader=creds,
                           transport_opener=opener)
            self.assertIn("MINIMAX_ASR_AUTHORIZATION_REQUIRED", str(ctx.exception))
            self.assertEqual(fake.calls, [])
            self.assertEqual(creds.calls, 0)
            self.assertEqual(opener.calls, [])
            self.assertFalse((project / "receipts" / "asr-usage.json").exists())

    def test_unknown_transport_outcome_writes_reconciliation_and_blocks_retry(self):
        error = sf.AsrTransportError("UNAVAILABLE",
                                     "synthetic unknown transport outcome")
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp)
            _seed_policy(project)
            fake = FakeMinimaxTranscriber(error=error)
            with self.assertRaises(m5.M5Blocked) as ctx:
                _run_stage(project, transcriber=fake)
            self.assertIn("UNKNOWN_RECONCILIATION_REQUIRED", str(ctx.exception))
            self.assertEqual(len(fake.calls), 1)
            receipt = _receipt(project)
            self.assertEqual(receipt["status"], "UNKNOWN")
            self.assertEqual(receipt["provider"], "minimax")
            self.assertTrue(receipt["retry_blocked"])
            record = json.loads((project / "receipts" / "asr-reconciliation.json")
                                .read_text(encoding="utf-8"))
            self.assertEqual(record["schema"], auth.RECONCILIATION_SCHEMA)
            self.assertEqual(record["state"], "UNKNOWN")
            # Blind retry is blocked by the pending reconciliation record.
            retry = FakeMinimaxTranscriber()
            with self.assertRaises(m5.M5Blocked) as retry_ctx:
                _run_stage(project, transcriber=retry)
            self.assertIn("UNKNOWN_RECONCILIATION_REQUIRED", str(retry_ctx.exception))
            self.assertEqual(retry.calls, [])


class ReviewRegressionTests(unittest.TestCase):
    def test_expired_policy_rejected_by_real_entry_points_without_now(self):
        import production_gates as gates
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            p = _project(tmp)
            expired = _policy_payload(approved_at="2020-01-01T00:00:00Z",
                                      expires_at="2020-01-02T00:00:00Z")
            with self.assertRaises(asr_policy.AsrPolicyError):
                asr_policy.write_policy(p / asr_policy.POLICY_REL, expired, now=None)
            _write_json(p / asr_policy.POLICY_REL, expired)
            with self.assertRaises(asr_policy.AsrPolicyError):
                asr_policy.load_and_verify_policy(p)
            with mock.patch.object(gates, "_env_has", return_value=True):
                ready = gates.runtime_readiness(p, {"account_slug": "acct"})
            self.assertFalse(ready["ok"])
            self.assertIn("MINIMAX_ASR_AUTHORIZATION_REQUIRED",
                          " ".join(ready["problems"]))

    def test_real_minimax_credential_error_is_not_unknown_reconciliation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _project(tmp)
            _seed_policy(p)

            class CredFail:
                def __call__(self, *args, **kwargs):
                    raise mm.AsrTransportError(mm.CREDENTIAL, "HTTP 401: invalid key",
                                               attempts=1)

            with self.assertRaises(m5.M5Blocked) as ctx:
                _run_stage(p, transcriber=CredFail(), now=None)
            self.assertNotIn("UNKNOWN_RECONCILIATION_REQUIRED", str(ctx.exception))
            rec = _receipt(p)
            self.assertFalse(rec.get("reconciliation_required", False))
            self.assertIn("CREDENTIAL", json.dumps(rec))
            self.assertFalse((p / "receipts" / "asr-reconciliation.json").exists())

    def test_real_minimax_unavailable_still_blocks_unknown_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = _project(tmp)
            _seed_policy(p)

            class NetFail:
                def __call__(self, *args, **kwargs):
                    raise mm.AsrTransportError(mm.UNAVAILABLE, "socket timeout",
                                               attempts=1)

            with self.assertRaises(m5.M5Blocked) as ctx:
                _run_stage(p, transcriber=NetFail(), now=None)
            self.assertIn("UNKNOWN_RECONCILIATION_REQUIRED", str(ctx.exception))
            self.assertTrue((p / "receipts" / "asr-reconciliation.json").exists())

    def test_default_opener_redacts_bearer_key_on_http_error(self):
        import io
        import urllib.error
        from unittest import mock

        key = "sk-live-synthetic-secret-999"
        req = urllib.request.Request(
            mm.DEFAULT_ENDPOINT, headers={"Authorization": f"Bearer {key}"})
        err = urllib.error.HTTPError(
            mm.DEFAULT_ENDPOINT, 401, "Unauthorized", hdrs=None,
            fp=io.BytesIO(json.dumps({"error": f"bad token {key}"}).encode()))
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(mm.AsrTransportError) as ctx:
                mm.default_opener(req, 1.0)
        self.assertNotIn(key, ctx.exception.detail)
        self.assertIn("[redacted]", ctx.exception.detail)


if __name__ == "__main__":
    unittest.main(verbosity=2)
