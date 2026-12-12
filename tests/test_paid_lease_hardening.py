"""Adversarial regression tests for cross-process paid-request reservations (P0-07).

These tests attack the durable reservation itself, not a provider. They exist to
prove the exact properties the P0-07 hardening claims:

* a request whose outcome is unknown is ``AMBIGUOUS`` and stalling it is the
  default -- not ``DEFINITELY_NOT_SUBMITTED``;
* ``force``, an attempt reset, a process restart, a lock timeout or a deleted
  cache cannot turn an unknown billing state into a new create;
* two worktrees and two projects under the same account share one reservation
  for the same request identity, while different identities never block;
* a crash after the request left the machine stays recoverable through the
  recorded provider task reference;
* an operator can only resolve ``AMBIGUOUS`` through an explicit, named
  reconciliation -- the one path a restarted process cannot walk.

Everything here is offline and spends nothing.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.media.paid_lease import (  # noqa: E402
    AMBIGUOUS,
    DEFINITELY_NOT_SUBMITTED,
    RESERVED,
    RUNNING,
    SUCCEEDED,
    PaidLeaseBlocked,
    PaidRequestLease,
    claim_persisted_result,
    default_billing_state_dir,
    describe_request,
    list_requests,
    mark_orphan_ambiguous,
    orphan_requests,
    reconcile_ambiguous_request,
)

TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


FP_A = "a" * 64
FP_B = "b" * 64


def _lease(root: Path, *, work: str = "work", fingerprint: str = FP_A,
           allow: bool = False, resume: str | None = None,
           state_dir: Path | None = None) -> PaidRequestLease:
    return PaidRequestLease(
        provider="minimax",
        modality="speech",
        model="speech-2.8-hd",
        account_scope="acct-A",
        fingerprint=fingerprint,
        work_dir=root / work,
        state_dir=(root / "state") if state_dir is None else state_dir,
        resume_task_ref_hash=resume,
        allow_explicit_regeneration=allow,
    )


def _state(lease: PaidRequestLease) -> dict:
    return json.loads((lease._state_dir / f"{lease.request_key}.json").read_text(encoding="utf-8"))


def _expect_blocked(fn, needle: str) -> None:
    try:
        fn()
    except PaidLeaseBlocked as exc:
        assert needle in str(exc), f"expected {needle!r} in {exc!r}"
        return
    raise AssertionError(f"expected PaidLeaseBlocked mentioning {needle!r}")


@test
def test_reserved_running_succeeded_is_durable_and_blocks_a_plain_reissue():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with _lease(root) as lease:
            assert lease.status == RESERVED
            lease.mark_running()
            assert lease.status == RUNNING
            lease.mark_succeeded("c" * 64)
            assert lease.status == SUCCEEDED
        assert _state(_lease(root))["status"] == SUCCEEDED
        _expect_blocked(lambda: _lease(root).__enter__(), "already SUCCEEDED")
    print("[ok] 1. RESERVED -> RUNNING -> SUCCEEDED is durable and blocks a plain reissue")


@test
def test_ambiguous_blocks_identical_reissue_and_force_cannot_bypass():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with _lease(root) as lease:
            lease.mark_running()
            lease.mark_ambiguous()
            assert lease.status == AMBIGUOUS
        # force (explicit regeneration) is only allowed over SUCCEEDED, never OVER
        # an unknown outcome.
        _expect_blocked(
            lambda: _lease(root, allow=True).__enter__(), "already AMBIGUOUS"
        )
        _expect_blocked(lambda: _lease(root).__enter__(), "already AMBIGUOUS")
        assert _state(_lease(root))["status"] == AMBIGUOUS
    print("[ok] 2. AMBIGUOUS blocks a reissue and force cannot bypass it")


@test
def test_force_may_reissue_an_already_succeeded_request():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with _lease(root) as lease:
            lease.mark_running()
            lease.mark_succeeded("d" * 64)
        with _lease(root, allow=True) as again:
            assert again.status == RESERVED
            assert int(_state(again)["attempts"]) == 2
    print("[ok] 3. force may deliberately reissue a SUCCEEDED request")


@test
def test_cross_worktree_same_request_shares_one_reservation():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        # Worktrees have different working directories; the billing state is
        # shared, so the request key and its reservation are shared too.
        with _lease(root, work="tree-a") as first:
            first.mark_running()
            first.mark_succeeded("e" * 64)
            key_a = first.request_key
        second = _lease(root, work="tree-b")
        assert second.request_key == key_a, "same identity must map to the same key"
        _expect_blocked(lambda: second.__enter__(), "already SUCCEEDED")
    print("[ok] 4. a second worktree shares the reservation for the same request")


@test
def test_different_legal_requests_do_not_block_each_other():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        lease_a = _lease(root, fingerprint=FP_A)
        lease_b = _lease(root, fingerprint=FP_B)
        assert lease_a.request_key != lease_b.request_key
        with lease_a:
            lease_a.mark_running()
            # B is a different legitimate request: it must proceed while A is RUNNING.
            with lease_b:
                assert lease_b.status == RESERVED
            lease_a.mark_succeeded("f" * 64)
    print("[ok] 5. two different requests never block each other")


@test
def test_restart_cannot_bypass_running_without_the_task_reference():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        task_ref = "sha256:" + "1" * 32
        with _lease(root) as lease:
            lease.mark_running()
            lease.record_task_ref(task_ref)
        # A restart loses the raw task id unless the caller re-supplies the hash.
        _expect_blocked(lambda: _lease(root).__enter__(), "RUNNING without matching")
        with _lease(root, resume=task_ref) as resumed:
            assert resumed.status == RUNNING
        # A wrong hash is also refused.
        _expect_blocked(
            lambda: _lease(root, resume="sha256:" + "2" * 32).__enter__(),
            "RUNNING without matching",
        )
    print("[ok] 6. a restart resumes only with the recorded task reference")


@test
def test_crash_after_send_without_any_task_reference_fails_closed():
    """The worst case: the request may have been accepted, nothing was recorded."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with _lease(root) as lease:
            lease.mark_running()  # sent; process dies here
        _expect_blocked(lambda: _lease(root).__enter__(), "RUNNING without matching")
        assert _state(_lease(root))["status"] == RUNNING
    print("[ok] 7. a crash after send without a task reference fails closed")


@test
def test_corrupt_state_fails_closed():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        lease = _lease(root)
        (root / "state").mkdir(parents=True, exist_ok=True)
        (root / "state" / f"{lease.request_key}.json").write_text("{not json", encoding="utf-8")
        _expect_blocked(lambda: _lease(root).__enter__(), "corrupt")
    print("[ok] 8. corrupt billing state fails closed")


@test
def test_missing_state_with_an_attempt_record_fails_closed():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        attempts = root / "work" / "attempts"
        attempts.mkdir(parents=True, exist_ok=True)
        (attempts / "0001.json").write_text(
            json.dumps({"provider": "minimax", "modality": "speech", "fingerprint": FP_A}),
            encoding="utf-8",
        )
        _expect_blocked(lambda: _lease(root).__enter__(), "billing state is missing")
    print("[ok] 9. a missing state with a real attempt record fails closed")


@test
def test_reconcile_requires_ambiguous_and_a_named_reason():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with _lease(root) as lease:
            lease.mark_running()
            lease.mark_ambiguous()
            key = lease.request_key
        # A reason without evidence is not a reconciliation.
        try:
            reconcile_ambiguous_request(
                state_dir=root / "state", request_key=key,
                operator="reviewer", reason="checked provider: no task billed",
                evidence="no charge",
                evidence_source="none",
            )
        except PaidLeaseBlocked as exc:
            assert "recorded evidence" in str(exc)
        else:
            raise AssertionError("a bare assertion was accepted as evidence")
        payload = reconcile_ambiguous_request(
            state_dir=root / "state", request_key=key,
            operator="reviewer", reason="checked provider: no task billed",
            evidence="provider console opened; no matching request listed; balance snapshot unchanged",
            evidence_source="provider console 2026-12-12",
        )
        assert payload["status"] == DEFINITELY_NOT_SUBMITTED
        assert payload["reconciled_from"] == AMBIGUOUS
        assert "checked provider" in payload["reconcile_reason"]
        assert "provider console" in payload["reconcile_evidence"]
        assert payload["reconciled_at"]
        # Now the identical request may be reserved again.
        with _lease(root) as again:
            assert again.status == RESERVED
    print("[ok] 10. AMBIGUOUS is resolvable only through a named reconciliation")


@test
def test_reconcile_refuses_a_succeeded_request():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with _lease(root) as lease:
            lease.mark_running()
            lease.mark_succeeded("9" * 64)
            key = lease.request_key
        try:
            reconcile_ambiguous_request(
                state_dir=root / "state", request_key=key,
                operator="reviewer", reason="pretend it never billed",
                evidence="provider account check was not actually done",
                evidence_source="provider console 2026-12-12",
            )
        except PaidLeaseBlocked as exc:
            assert "ambiguous" in str(exc)
        else:
            raise AssertionError("a SUCCEEDED request was reconciled as not submitted")
    print("[ok] 11. reconciliation refuses anything that is not AMBIGUOUS")


@test
def test_definitely_not_submitted_permits_an_identical_reissue():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with _lease(root) as lease:
            lease.mark_running()
            lease.mark_definitely_not_submitted()
        with _lease(root) as again:
            assert again.status == RESERVED
    print("[ok] 12. a proven non-submission permits an identical reissue")


@test
def test_default_state_dir_is_machine_wide_and_env_overridable():
    previous = os.environ.get("CONTENTOPS_BILLING_STATE_DIR")
    try:
        os.environ["CONTENTOPS_BILLING_STATE_DIR"] = str(ROOT / "_lease_env_probe")
        assert default_billing_state_dir() == ROOT / "_lease_env_probe"
        os.environ.pop("CONTENTOPS_BILLING_STATE_DIR", None)
        resolved = default_billing_state_dir()
        assert resolved.is_absolute()
        # It must not be derived from any project/worktree directory.
        assert Path.cwd() not in resolved.parents, resolved
    finally:
        if previous is None:
            os.environ.pop("CONTENTOPS_BILLING_STATE_DIR", None)
        else:
            os.environ["CONTENTOPS_BILLING_STATE_DIR"] = previous
    print("[ok] 13. the default billing state dir is machine-wide, not worktree-derived")


@test
def test_lease_defaults_to_the_machine_wide_state_dir():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        lease = PaidRequestLease(
            provider="minimax",
            modality="speech",
            model="speech-2.8-hd",
            account_scope="acct-A",
            fingerprint=FP_A,
            work_dir=root / "work",
        )
        assert lease._state_dir == default_billing_state_dir()
    print("[ok] 14. a lease constructed without an explicit state dir is machine-wide")


@test
def test_orphan_requires_releasing_live_process_lock_and_becomes_ambiguous():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        lease = _lease(root)
        with lease:
            lease.mark_running()
            _expect_blocked(
                lambda: mark_orphan_ambiguous(
                    state_dir=root / "state", request_key=lease.request_key,
                    operator="reviewer", reason="process is still alive",
                ),
                "BUSY",
            )
            assert lease.status == RUNNING
            key = lease.request_key
        assert len(orphan_requests(root / "state")) == 1
        payload = mark_orphan_ambiguous(
            state_dir=root / "state", request_key=key,
            operator="reviewer", reason="child process exited; no task reference exists",
        )
        assert payload["status"] == AMBIGUOUS
        assert payload["orphaned_by"] == "reviewer"
        _expect_blocked(lambda: _lease(root).__enter__(), "already AMBIGUOUS")
    print("[ok] 15. orphan RUNNING requires an unlocked lease and remains AMBIGUOUS")


@test
def test_named_reconciliation_requires_evidence_and_never_releases_live_run():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        lease = _lease(root)
        with lease:
            lease.mark_running()
            key = lease.request_key
            _expect_blocked(
                lambda: reconcile_ambiguous_request(
                    state_dir=root / "state", request_key=key, operator="reviewer",
                    reason="looked fine", evidence="provider console opened; task lookup pending",
                    evidence_source="provider console 2026-12-12", allow_running_without_task_ref=True,
                ),
                "BUSY",
            )
        _expect_blocked(
            lambda: reconcile_ambiguous_request(
                state_dir=root / "state", request_key=key, operator="reviewer",
                reason="looked fine", evidence="provider console opened; task lookup pending",
                evidence_source="provider console 2026-12-12",
            ),
            "orphan step first",
        )
        mark_orphan_ambiguous(
            state_dir=root / "state", request_key=key,
            operator="reviewer", reason="process exited during test",
        )
        _expect_blocked(
            lambda: reconcile_ambiguous_request(
                state_dir=root / "state", request_key=key, operator="reviewer",
                reason="checked balance", evidence="short",
                evidence_source="provider console 2026-12-12",
            ),
            "recorded evidence",
        )
        result = reconcile_ambiguous_request(
            state_dir=root / "state", request_key=key, operator="reviewer",
            reason="provider console checked", evidence="opened provider console; no matching task listed; balance snapshot unchanged",
            evidence_source="provider console 2026-12-12",
        )
        assert result["status"] == DEFINITELY_NOT_SUBMITTED
        assert result["reconciled_from"] == AMBIGUOUS
        assert "provider console" in result["reconcile_evidence"]
    print("[ok] 16. reconciliation is locked, evidence-bound and records its operator")


@test
def test_cli_status_and_orphans_are_real_executable_commands():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with _lease(root) as lease:
            lease.mark_running()
            key = lease.request_key
            state_dir = root / "state"
        from process_utils import hidden_run, python_executable
        base = [python_executable(), str(ROOT / "scripts" / "paid_lease.py"), "--state-dir", str(state_dir)]
        status = hidden_run(base + ["status", "--key", key, "--json"], capture_output=True, text=True)
        assert status.returncode == 0, status.stderr
        assert json.loads(status.stdout)["active"] is False
        orphans = hidden_run(base + ["orphans", "--json"], capture_output=True, text=True)
        assert orphans.returncode == 0, orphans.stderr
        assert json.loads(orphans.stdout)[0]["request_key"] == key
    print("[ok] 17. the supported status and orphan CLI commands run in a subprocess")


@test
def test_claim_persisted_result_binds_verified_artifact_digest_without_provider_call():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        artifact = root / "paid.wav"
        artifact.write_bytes(b"mock-wav-payload")
        digest = __import__("hashlib").sha256(artifact.read_bytes()).hexdigest()
        with _lease(root) as lease:
            lease.mark_running()
            key = lease.request_key
        claimed = claim_persisted_result(
            state_dir=root / "state", request_key=key,
            result_sha256=digest, result_name=artifact.name,
            operator="reviewer", reason="read and hashed the existing paid artifact",
        )
        assert claimed["status"] == SUCCEEDED
        assert claimed["result_sha256"] == digest
        assert describe_request(root / "state", key)["result_name"] == "paid.wav"
    print("[ok] 18. persisted result claim binds the exact local artifact digest")


@test
def test_requests_with_task_reference_cannot_be_orphaned_or_reconciled_away():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        lease = _lease(root)
        task_ref = "sha256:" + "3" * 32
        with lease:
            lease.mark_running()
            lease.record_task_ref(task_ref)
            key = lease.request_key
        _expect_blocked(
            lambda: mark_orphan_ambiguous(
                state_dir=root / "state", request_key=key,
                operator="reviewer", reason="skip task resumption",
            ),
            "resume that task",
        )
    print("[ok] 19. a task-linked RUNNING request cannot be discarded as orphan")


@test
def test_active_request_report_does_not_offer_orphan_recovery():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with _lease(root) as lease:
            lease.mark_running()
            report = describe_request(root / "state", lease.request_key)
            assert report["active"] is True
            assert report["status"] == RUNNING
            assert orphan_requests(root / "state") == []
    print("[ok] 20. a live lock excludes an active request from the orphan list")
@test
def test_real_child_process_exit_leaves_orphan_then_recovery_cli_marks_ambiguous():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        state_dir = root / "state"
        work_dir = root / "work"
        child = r'''import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from contentops.media.paid_lease import PaidRequestLease
lease=PaidRequestLease(provider="minimax",modality="speech",model="speech-2.8-hd",account_scope="acct-A",fingerprint="%s",work_dir=Path(sys.argv[2]),state_dir=Path(sys.argv[3]))
lease.__enter__()
lease.mark_running()
Path(sys.argv[4]).write_text("transport_called",encoding="utf-8")
os._exit(23)
''' % FP_A
        marker = root / "sent.marker"
        from process_utils import hidden_run, python_executable
        proc = hidden_run(
            [python_executable(), "-c", child, str(ROOT / "src"), str(work_dir), str(state_dir), str(marker)],
            capture_output=True, text=True,
        )
        assert proc.returncode == 23, proc.stderr
        assert marker.read_text(encoding="utf-8") == "transport_called"
        rows = orphan_requests(state_dir)
        assert len(rows) == 1 and rows[0]["status"] == RUNNING
        key = rows[0]["request_key"]
        _expect_blocked(lambda: _lease(root).__enter__(), "RUNNING without matching")
        mark_orphan_ambiguous(
            state_dir=state_dir, request_key=key,
            operator="test-operator", reason="child exited after transport spy marker",
        )
        state = json.loads((state_dir / f"{key}.json").read_text(encoding="utf-8"))
        assert state["status"] == AMBIGUOUS
        _expect_blocked(lambda: _lease(root).__enter__(), "already AMBIGUOUS")
    print("[ok] 21. a real child-process exit after send marker is recoverable without re-create")
@test
def test_recovery_artifact_blocks_orphaning_a_task_that_is_only_in_private_state():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        lease = _lease(root)
        with lease:
            lease.mark_running()
            # The H3 provider writes its private attempt record (which holds the
            # raw task id) before the lease can bind a task reference.
            lease.record_recovery_artifact("0123456789abcdef.json")
            key = lease.request_key
        report = describe_request(root / "state", key)
        assert report["has_recovery_artifact"] is True
        _expect_blocked(
            lambda: mark_orphan_ambiguous(
                state_dir=root / "state", request_key=key,
                operator="reviewer", reason="looks idle",
            ),
            "recovery artifact",
        )
    print("[ok] 22. an unbound task with a private recovery record cannot be orphaned away")


@test
def test_reusing_a_succeeded_paid_artifact_sends_nothing_and_reports_no_metrics():
    import types
    import contentops.media.audio as audio_mod
    import process_utils
    import recover_cash_voice_activation as recovery

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        work = root / "work"
        work.mkdir(parents=True, exist_ok=True)
        state = root / "state"
        audio = b"RIFF" + b"\x00\x00\x00\x00" + b"WAVE" + b"\x10" * 100
        raw = work / "activation-raw.wav"
        raw.write_bytes(audio)
        digest = hashlib.sha256(audio).hexdigest()

        def make_lease(_payload=None, _credential=None):
            return PaidRequestLease(
                provider="minimax", modality="speech", model="speech-2.8-hd",
                account_scope="test", fingerprint=FP_B,
                work_dir=work, state_dir=state,
            )

        seeded = make_lease()
        with seeded:
            seeded.mark_running()
            seeded.mark_succeeded(digest, result_name=raw.name)

        def forbidden(*_a, **_k):  # noqa: ANN001
            raise AssertionError("the reuse path must not send a provider request")

        calls: list = []

        def record_run(command, **_k):
            calls.append(command)
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")

        saved = {
            "_activation_lease": recovery._activation_lease,
            "_work_dir": recovery._work_dir,
            "_write_private_provider_response": recovery._write_private_provider_response,
            "send_t2a_once": recovery.send_t2a_once,
        }
        saved_audio = (audio_mod.measure_audio, audio_mod.technical_qc)
        saved_run = process_utils.hidden_run
        try:
            recovery._activation_lease = make_lease
            recovery._work_dir = lambda: work
            recovery._write_private_provider_response = lambda *_a, **_k: None
            recovery.send_t2a_once = forbidden
            audio_mod.measure_audio = lambda _p: types.SimpleNamespace(
                duration_s=1.0, sample_rate_hz=44100, channels=1,
                codec="pcm_s16le", loudness_lufs=-16.0,
            )
            audio_mod.technical_qc = lambda _p, expected_sample_rate_hz=None: {"approved": True}
            process_utils.hidden_run = record_run
            receipt: dict = {}
            outcome = recovery._activate_once(
                base_url=recovery.MINIMAX_CN_HOST,
                payg=types.SimpleNamespace(key="not-used", credential_class="SUBSCRIPTION", source="test"),
                receipt=receipt,
            )
        finally:
            recovery._activation_lease = saved["_activation_lease"]
            recovery._work_dir = saved["_work_dir"]
            recovery._write_private_provider_response = saved["_write_private_provider_response"]
            recovery.send_t2a_once = saved["send_t2a_once"]
            audio_mod.measure_audio, audio_mod.technical_qc = saved_audio
            process_utils.hidden_run = saved_run

        assert calls and calls[0][0] == "ffmpeg", calls
        provider = outcome["provider_receipt"]
        assert provider["recovered_from_paid_lease"] is True
        assert provider["trace_id"] is None and provider["usage_voice_count"] is None
        assert receipt["request_transmitted"] is False
        assert receipt["prior_request_transmitted"] is True
    print("[ok] 23. a SUCCEEDED artifact is reused without a call, a crash or fake metrics")


@test
def test_reconcile_cli_can_resolve_a_marked_running_record_only_with_the_explicit_flag():
    from process_utils import hidden_run, python_executable
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        state = root / "state"
        lease = _lease(root)
        with lease:
            lease.mark_running()
            lease.record_recovery_artifact("0123456789abcdef.json")
            key = lease.request_key
        base = [python_executable(), str(ROOT / "scripts" / "paid_lease.py"), "--state-dir", str(state)]
        common = ["reconcile", "--key", key, "--operator", "reviewer",
                  "--reason", "task record does not describe a usable task",
                  "--evidence", "task listing checked; no matching entry",
                  "--evidence-source", "provider console 2026-12-12", "--confirm"]
        refused = hidden_run(base + common, capture_output=True, text=True)
        assert refused.returncode == 1, refused.stdout + refused.stderr
        assert "running-without-task-ref" in (refused.stdout + refused.stderr)
        accepted = hidden_run(base + common + ["--running-without-task-ref"], capture_output=True, text=True)
        assert accepted.returncode == 0, accepted.stdout + accepted.stderr
        final = json.loads((state / f"{key}.json").read_text(encoding="utf-8"))
        assert final["status"] == "DEFINITELY_NOT_SUBMITTED"
        assert final["reconciled_from"] == "RUNNING"
    print("[ok] 24. a marked RUNNING record has a reachable, evidence-gated CLI exit")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    failures = 0
    for fn in TESTS:
        try:
            fn()
        except AssertionError as exc:
            print(f"[FAIL] {fn.__name__}: {exc}")
            failures += 1
        except Exception as exc:  # noqa: BLE001
            print(f"[ERR ] {fn.__name__}: {type(exc).__name__}({exc})")
            failures += 1
    total = len(TESTS)
    if failures:
        print(f"\n{failures} of {total} test(s) failed")
        return 1
    print(f"\nAll {total} paid-lease hardening tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
