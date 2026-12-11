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
    default_billing_state_dir,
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
        # No reason: refused.
        try:
            reconcile_ambiguous_request(
                state_dir=root / "state", request_key=key, reason="   "
            )
        except PaidLeaseBlocked as exc:
            assert "named reason" in str(exc)
        else:
            raise AssertionError("an unnamed reconciliation was accepted")
        # A named reason reconciles, and the transition is auditable.
        payload = reconcile_ambiguous_request(
            state_dir=root / "state", request_key=key, reason="checked provider: no task billed"
        )
        assert payload["status"] == DEFINITELY_NOT_SUBMITTED
        assert payload["reconciled_from"] == AMBIGUOUS
        assert "checked provider" in payload["reconcile_reason"]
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
                state_dir=root / "state", request_key=key, reason="pretend it never billed"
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
