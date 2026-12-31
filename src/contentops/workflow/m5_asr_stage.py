"""M5 narration ASR backcheck stage (Issue #140 slice).

The detector result is recorded without becoming an approval. Account-bound
runs still fail closed when the detector cannot produce evidence.

Online ASR remains off unless the caller presents an explicit opt-in request and
a grant bound to the current audio digest, processor, purpose, expiry and cost
scope. Invalid grants are denied before credentials or transport. Cost usage is
persisted per grant so a bounded grant cannot be replayed, and an indeterminate
transport outcome is recorded as ``UNKNOWN`` with a persistent reconciliation
requirement that blocks blind retry and acceptance until a named human
reconciles it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

from contentops.media import asr_egress_auth as auth
from contentops.media import asr_minimax
from contentops.media import asr_policy as asr_policy_mod
from contentops.media import asr_siliconflow as sf
from contentops.media.asr_backcheck import backcheck_speech, compare_transcript

_RECONCILIATION_REL = Path("receipts") / "asr-reconciliation.json"
_RECONCILIATION_FILE = "asr-reconciliation.json"
_USAGE_REL = Path("receipts") / "asr-usage.json"
_USAGE_SCHEMA = "contentops.asr-usage/v1"
_VALID_RECONCILIATION_OUTCOMES = ("DELIVERED", "NOT_DELIVERED")
_NETWORK_OBSERVED_KINDS = frozenset({
    sf.CREDENTIAL,
    sf.PROTOCOL,
    sf.EMPTY_TRANSCRIPT,
    sf.UNAVAILABLE,
})


def _default_write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def _load_usage(project: Path) -> Dict[str, Any]:
    path = Path(project) / _USAGE_REL
    if not path.is_file():
        return {"schema": _USAGE_SCHEMA, "grants": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError(f"unreadable ASR usage ledger: {exc}") from None
    if not isinstance(data, dict):
        raise ValueError("ASR usage ledger must be an object")
    grants = data.get("grants")
    if grants is None:
        data["grants"] = {}
    elif not isinstance(grants, dict):
        raise ValueError("ASR usage ledger grants must be an object")
    data.setdefault("schema", _USAGE_SCHEMA)
    return data


def _usage_snapshot(entry: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(entry, dict):
        return None
    return {
        "path": _USAGE_REL.as_posix(),
        "grant_id": entry.get("grant_id"),
        "requests_used": entry.get("requests_used"),
        "cost_units_used": entry.get("cost_units_used"),
        "attempts": entry.get("attempts"),
        "last_outcome": entry.get("last_outcome"),
    }


def _load_pending_reconciliation(receipts_dir: Path) -> Optional[Dict[str, Any]]:
    path = receipts_dir / _RECONCILIATION_FILE
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"state": "UNKNOWN", "reconciled": False,
                "detail": "unreadable reconciliation record"}
    if not isinstance(data, dict):
        return {"state": "UNKNOWN", "reconciled": False,
                "detail": "invalid reconciliation record"}
    if data.get("state") == "RECONCILED" or data.get("reconciled") is True:
        return None
    if data.get("state") == "UNKNOWN" or data.get("requires_reconciliation"):
        return data
    return {"state": "UNKNOWN", "reconciled": False,
            "detail": "unrecognised reconciliation state"}


def reconcile_unknown_asr(
    project: Path,
    *,
    outcome: str,
    reviewer: str,
    note: str = "",
    write_json: Optional[Callable[[Path, Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    """Resolve an UNKNOWN online ASR outcome with a named human decision.

    Only the reconciliation marker and the usage ledger are updated: the
    original detection receipt stays ``production_ready: false`` and
    ``publish_authorized: false``. A new online attempt may then run, still
    bounded by its own explicit grant and persisted usage.

    Usage semantics: ``DELIVERED`` keeps the indeterminate attempt charged
    against the grant's request/cost budget (so a ``max_requests: 1`` grant
    cannot be replayed). ``NOT_DELIVERED`` releases the reserved request/cost
    for that attempt because the provider confirmed no delivery; the attempt
    count remains recorded.
    """
    path = Path(project) / _RECONCILIATION_REL
    if not path.is_file():
        raise ValueError("no ASR reconciliation record exists for this project")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError(f"unreadable ASR reconciliation record: {exc}") from None
    if not isinstance(data, dict):
        raise ValueError("ASR reconciliation record must be an object")
    if data.get("state") == "RECONCILED" or data.get("reconciled") is True:
        raise ValueError("ASR reconciliation record is already reconciled")
    if not isinstance(outcome, str) or outcome not in _VALID_RECONCILIATION_OUTCOMES:
        raise ValueError(
            "outcome must be one of " + ", ".join(_VALID_RECONCILIATION_OUTCOMES)
        )
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("a named reviewer is required to reconcile an UNKNOWN ASR outcome")

    writer = write_json or _default_write_json
    record_grant_id = data.get("grant_id")
    try:
        reserved_requests = max(0, int(data.get("requests_reserved", 1)))
    except (TypeError, ValueError):
        reserved_requests = 1
    try:
        reserved_cost = max(0.0, float(
            data.get("cost_units_reserved", data.get("estimated_cost_units", 0.0))
        ))
    except (TypeError, ValueError):
        reserved_cost = 0.0

    usage_effect = "no_usage_entry"
    usage_path = Path(project) / _USAGE_REL
    if usage_path.is_file():
        try:
            usage = _load_usage(Path(project))
        except ValueError as exc:
            raise ValueError(str(exc)) from None
        grants = usage["grants"]
        target = (
            record_grant_id
            if isinstance(record_grant_id, str) and record_grant_id in grants
            else None
        )
        if target is None and len(grants) == 1:
            target = next(iter(grants))
        entry = grants.get(target) if target else None
        if isinstance(entry, dict):
            try:
                used_requests = int(entry.get("requests_used", 0))
                used_cost = float(entry.get("cost_units_used", 0.0))
            except (TypeError, ValueError):
                raise ValueError("ASR usage ledger entry has invalid counters") from None
            if outcome == "NOT_DELIVERED":
                entry["requests_used"] = max(0, used_requests - reserved_requests)
                entry["cost_units_used"] = max(0.0, used_cost - reserved_cost)
                entry["last_outcome"] = "NOT_DELIVERED_RELEASED"
                usage_effect = "released_reserved_attempt"
            else:
                entry["requests_used"] = max(used_requests, reserved_requests)
                entry["cost_units_used"] = max(used_cost, reserved_cost)
                entry["last_outcome"] = "DELIVERED"
                usage_effect = "kept_attempt_counted"
            entry["grant_id"] = target
            if not isinstance(entry.get("attempts"), int):
                entry["attempts"] = 1
            writer(usage_path, usage)
    elif outcome == "DELIVERED" and isinstance(record_grant_id, str):
        usage = {
            "schema": _USAGE_SCHEMA,
            "grants": {
                record_grant_id: {
                    "grant_id": record_grant_id,
                    "requests_used": reserved_requests,
                    "cost_units_used": reserved_cost,
                    "attempts": 1,
                    "last_outcome": "DELIVERED",
                }
            },
        }
        writer(usage_path, usage)
        usage_effect = "kept_attempt_counted"

    updated = dict(data)
    updated["state"] = "RECONCILED"
    updated["reconciled"] = True
    updated["requires_reconciliation"] = False
    updated["blind_retry_blocked"] = False
    updated["acceptance_blocked"] = False
    updated["resolution"] = {
        "outcome": outcome,
        "reviewer": reviewer.strip(),
        "note": str(note or ""),
        "usage_effect": usage_effect,
    }
    writer(path, updated)
    return updated


def _is_online_opt_in(request: Any) -> bool:
    if isinstance(request, Mapping):
        return request.get("opt_in") is True
    return request is True


def _minimax_transcriber(audio_path: Path, **kwargs: Any) -> Any:
    """Route an authorized M5 transcription through the MiniMax adapter.

    Only reached after a project policy has been verified and a per-audio
    grant derived; production uses the real urllib opener and the
    environment credential loader, tests inject fakes instead.
    """
    return asr_minimax.transcribe_authorized(
        audio_path,
        opt_in=kwargs.get("opt_in", True),
        grant=kwargs.get("grant"),
        processor=kwargs.get("processor"),
        purpose=kwargs.get("purpose"),
        credential_loader=kwargs.get("credential_loader")
        or asr_minimax.env_credential_loader,
        opener=kwargs.get("opener") or asr_minimax.default_opener,
        model=kwargs.get("model"),
        endpoint=kwargs.get("endpoint"),
        allow_live_transport=True,
        now=kwargs.get("now"),
        requests_used=kwargs.get("requests_used", 0),
        recorded_requests_used=kwargs.get("recorded_requests_used", 0),
        estimated_cost_units=kwargs.get("estimated_cost_units", 0.0),
        recorded_cost_units_used=kwargs.get("recorded_cost_units_used", 0.0),
        before_transport=kwargs.get("before_transport"),
    )


def _online_receipt_base(
    *,
    project: Path,
    audio: Path,
    audio_sha: str,
    audio_bytes: int,
    expected: str,
    text_sha: Callable[[str], str],
    status: str,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    capabilities: Optional[Dict[str, Any]] = None,
    account: str,
    extras: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    base = {
        "schema": "contentops.asr-backcheck/v1",
        "provider": provider,
        "model": model,
        "capabilities": capabilities or {"text": False},
        "role": "DETECTOR_ONLY",
        "can_approve_quality": False,
        "audio": f"project://{audio.relative_to(project).as_posix()}",
        "audio_sha256": audio_sha,
        "audio_bytes": audio_bytes,
        "expected_sha256": text_sha(expected),
        "status": status,
        "manual_listening_required": status in ("SKIPPED", "UNKNOWN"),
        "human_listening_approved": False,
        "account_bound": bool(account),
        "blocks_human_review": bool(account) and status in ("SKIPPED", "UNKNOWN"),
        "production_ready": False,
        "publish_authorized": False,
    }
    if extras:
        base.update(dict(extras))
    return base


def _stage_online_asr(
    *,
    project: Path,
    config: Dict[str, Any],
    audio: Path,
    expected: str,
    request: Any,
    blocked_error: type[Exception],
    declared_account: Callable[[Dict[str, Any]], str],
    sha256: Callable[[Path], str],
    text_sha: Callable[[str], str],
    write_json: Callable[[Path, Dict[str, Any]], None],
    credential_loader: Optional[Callable[[], str]],
    transport_opener: Optional[Callable[..., Any]],
    now: Optional[Any],
    transcriber: Optional[Callable[..., Any]] = None,
    provider_name: str = "siliconflow",
    extras: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    mapping = request if isinstance(request, Mapping) else {}
    grant = mapping.get("grant")
    processor = mapping.get("processor")
    purpose = mapping.get("purpose")
    account = declared_account(config)

    try:
        usage_data = _load_usage(project)
    except ValueError as exc:
        raise blocked_error(
            f"ONLINE_ASR_BLOCKED ASR_USAGE_INVALID: {exc}; no credential was "
            "read and no transport was called"
        )

    grant_key = auth.grant_id_for(grant) if grant is not None else None
    stored_entry = usage_data["grants"].get(grant_key) if grant_key else None
    if stored_entry is not None and not isinstance(stored_entry, dict):
        raise blocked_error(
            "ONLINE_ASR_BLOCKED ASR_USAGE_INVALID: usage entry must be an object; "
            "no credential was read and no transport was called"
        )
    recorded_requests = stored_entry.get("requests_used", 0) if stored_entry else 0
    recorded_cost = stored_entry.get("cost_units_used", 0.0) if stored_entry else 0.0
    usage_state: Dict[str, Any] = {"entry": stored_entry}

    def _reserve_usage(summary: Dict[str, Any]) -> None:
        grants = usage_data["grants"]
        grant_id = str(summary.get("grant_id") or "")
        if not grant_id:
            raise RuntimeError("authorization summary has no grant_id")
        current = grants.get(grant_id)
        if not isinstance(current, dict):
            current = {}
        current.update({
            "grant_id": grant_id,
            "audio_sha256": summary.get("audio_sha256"),
            "processor": summary.get("processor"),
            "purpose": summary.get("purpose"),
            "expires_at": summary.get("expires_at"),
            "requests_used": int(current.get("requests_used", 0) or 0) + 1,
            "cost_units_used": float(current.get("cost_units_used", 0.0) or 0.0)
            + float(summary.get("estimated_cost_units", 0.0) or 0.0),
            "attempts": int(current.get("attempts", 0) or 0) + 1,
            "last_outcome": "TRANSPORT_ATTEMPT",
        })
        grants[grant_id] = current
        usage_state["entry"] = current
        write_json(project / _USAGE_REL, usage_data)

    def _write_unknown(
        *,
        error_kind: str,
        detail: str,
        attempts: int,
        summary: Dict[str, Any],
        network_called: bool = True,
        credentials_read: bool = True,
    ) -> None:
        sha_value = summary.get("audio_sha256")
        if not isinstance(sha_value, str) or not sha_value:
            sha_value = sha256(audio)
        bytes_value = summary.get("audio_bytes")
        if isinstance(bytes_value, bool) or not isinstance(bytes_value, int):
            bytes_value = audio.stat().st_size
        receipt = _online_receipt_base(
            project=project, audio=audio, audio_sha=sha_value,
            audio_bytes=bytes_value, expected=expected, text_sha=text_sha,
            status="UNKNOWN", provider=provider_name,
            model=mapping.get("model"), account=account, extras=extras,
        )
        snapshot = _usage_snapshot(usage_state.get("entry"))
        receipt.update({
            "coverage": None,
            "issues": [error_kind],
            "missing": [],
            "excess": [],
            "detail": detail,
            "network_called": network_called,
            "credentials_read": credentials_read,
            "authorization": summary,
            "blocked_reason": auth.UNKNOWN_RECONCILIATION_REQUIRED,
            "reconciliation_required": True,
            "retry_blocked": True,
            "acceptance_blocked": True,
            "attempts": attempts,
        })
        if snapshot is not None:
            receipt["usage"] = snapshot
        write_json(project / "receipts" / "asr-backcheck.json", receipt)
        record = auth.reconciliation_record(
            audio_sha256=sha_value,
            processor=summary.get("processor") or processor,
            purpose=summary.get("purpose") or purpose,
            grant_id=summary.get("grant_id"),
            estimated_cost_units=float(summary.get("estimated_cost_units", 0.0) or 0.0),
            error_kind=error_kind,
            detail=detail,
            attempts=attempts,
        )
        write_json(project / _RECONCILIATION_REL, record)
        raise blocked_error(
            f"UNKNOWN_RECONCILIATION_REQUIRED: online ASR transport outcome is "
            f"unknown ({error_kind}: {detail}); blind retry and acceptance "
            "are blocked until a named human reconciles "
            f"{_RECONCILIATION_REL.as_posix()}"
        )

    try:
        authorized = (transcriber or sf.transcribe_authorized)(
            audio,
            opt_in=True,
            grant=grant,
            processor=processor,
            purpose=purpose,
            credential_loader=credential_loader,
            opener=transport_opener,
            model=mapping.get("model"),
            endpoint=mapping.get("endpoint"),
            now=now,
            requests_used=mapping.get("requests_used", 0),
            recorded_requests_used=recorded_requests,
            estimated_cost_units=mapping.get("estimated_cost_units", 0.0),
            recorded_cost_units_used=recorded_cost,
            before_transport=_reserve_usage,
        )
    except auth.EgressAuthorizationError as exc:
        summary = auth.denial_summary(
            exc, grant=grant, processor=processor, purpose=purpose
        )
        receipt = _online_receipt_base(
            project=project, audio=audio, audio_sha=sha256(audio),
            audio_bytes=audio.stat().st_size, expected=expected, text_sha=text_sha,
            status="ONLINE_ASR_DENIED", provider=provider_name,
            model=mapping.get("model"), account=account, extras=extras,
        )
        receipt.update({
            "coverage": None,
            "issues": [exc.kind],
            "missing": [],
            "excess": [],
            "detail": f"{exc.kind}: {exc.detail}",
            "network_called": False,
            "credentials_read": False,
            "authorization": summary,
            "blocked_reason": exc.kind,
            "reconciliation_required": False,
            "retry_blocked": False,
            "acceptance_blocked": True,
            "attempts": 0,
        })
        write_json(project / "receipts" / "asr-backcheck.json", receipt)
        raise blocked_error(
            f"ONLINE_ASR_BLOCKED {exc.kind}: {exc.detail}; no credential was read "
            "and no transport was called"
        )

    except (sf.AsrTransportError, asr_minimax.AsrTransportError) as exc:
        summary = getattr(exc, "authorization", None)
        if not isinstance(summary, dict):
            summary = {
                "schema": auth.AUTH_SCHEMA,
                "status": "UNKNOWN",
                "grant_id": auth.grant_id_for(grant),
                "processor": processor,
                "purpose": purpose,
            }
        attempts = int(getattr(exc, "attempts", 1) or 1)
        detail = f"{exc.kind}: {exc.detail}"
        if auth.is_unknown_outcome(exc):
            _write_unknown(
                error_kind=exc.kind,
                detail=detail,
                attempts=attempts,
                summary=summary,
                network_called=exc.kind in _NETWORK_OBSERVED_KINDS,
                credentials_read=credential_loader is not None,
            )

        sha_value = summary.get("audio_sha256")
        if not isinstance(sha_value, str) or not sha_value:
            sha_value = sha256(audio)
        bytes_value = summary.get("audio_bytes")
        if isinstance(bytes_value, bool) or not isinstance(bytes_value, int):
            bytes_value = audio.stat().st_size
        receipt = _online_receipt_base(
            project=project, audio=audio, audio_sha=sha_value,
            audio_bytes=bytes_value, expected=expected, text_sha=text_sha,
            status="SKIPPED", provider=provider_name,
            model=mapping.get("model"), account=account, extras=extras,
        )
        blocked = bool(account)
        snapshot = _usage_snapshot(usage_state.get("entry"))
        receipt.update({
            "coverage": None,
            "issues": [exc.kind],
            "missing": [],
            "excess": [],
            "detail": detail,
            "network_called": exc.kind in _NETWORK_OBSERVED_KINDS,
            "credentials_read": (
                credential_loader is not None
                and exc.kind != auth.ONLINE_ASR_BLOCKED
            ),
            "authorization": summary,
            "blocked_reason": exc.kind,
            "reconciliation_required": False,
            "retry_blocked": False,
            "acceptance_blocked": blocked,
            "attempts": attempts,
        })
        if snapshot is not None:
            receipt["usage"] = snapshot
        write_json(project / "receipts" / "asr-backcheck.json", receipt)
        if blocked:
            raise blocked_error(
                "ASR backcheck produced no usable evidence "
                f"({detail}); an account-bound project cannot enter automated "
                "review without it. Keep the output diagnostic and request manual "
                "listening; configuration alone cannot enable online ASR."
            )
        return receipt

    except Exception as exc:
        summary = getattr(exc, "authorization", None)
        if not isinstance(summary, dict):
            summary = {
                "schema": auth.AUTH_SCHEMA,
                "status": "UNKNOWN",
                "grant_id": auth.grant_id_for(grant),
                "processor": processor,
                "purpose": purpose,
            }
        _write_unknown(
            error_kind=type(exc).__name__ or "UNEXPECTED_TRANSPORT_ERROR",
            detail=f"{type(exc).__name__}: {exc}",
            attempts=1,
            summary=summary,
        )

    transcription = authorized.transcription
    summary = authorized.authorization
    result = compare_transcript(
        expected,
        transcription.text,
        provider=provider_name,
        model=transcription.model,
        capabilities=transcription.capabilities,
    )
    receipt = _online_receipt_base(
        project=project, audio=audio,
        audio_sha=summary["audio_sha256"], audio_bytes=summary["audio_bytes"],
        expected=expected, text_sha=text_sha, status=result.status,
        provider=provider_name, model=transcription.model,
        capabilities=result.capabilities, account=account, extras=extras,
    )
    blocked = bool(account) and result.status == "SKIPPED"
    snapshot = _usage_snapshot(usage_state.get("entry"))
    receipt.update({
        "coverage": result.coverage,
        "issues": result.issues,
        "missing": result.missing,
        "excess": result.duplicated,
        "detail": result.detail,
        **({"segments": list(transcription.timestamps)}
           if transcription.timestamps else {}),
        "network_called": True,
        "credentials_read": True,
        "authorization": summary,
        "reconciliation_required": False,
        "retry_blocked": False,
        "acceptance_blocked": blocked,
        "attempts": transcription.attempts,
    })
    if snapshot is not None:
        receipt["usage"] = snapshot
    write_json(project / "receipts" / "asr-backcheck.json", receipt)
    if blocked:
        raise blocked_error(
            "ASR backcheck produced no usable evidence "
            f"({result.detail or 'unknown reason'}); an account-bound project "
            "cannot enter automated review without it. Keep the output diagnostic "
            "and request manual listening; configuration alone cannot enable online ASR."
        )
    return receipt


def stage_asr_backcheck(
    project: Path,
    config: Dict[str, Any],
    script: Dict[str, Any],
    narration: Dict[str, Any],
    *,
    transcriber: Optional[Any] = None,
    blocked_error: type[Exception],
    declared_account: Callable[[Dict[str, Any]], str],
    sha256: Callable[[Path], str],
    text_sha: Callable[[str], str],
    write_json: Callable[[Path, Dict[str, Any]], None],
    online: Optional[Dict[str, Any]] = None,
    credential_loader: Optional[Callable[[], str]] = None,
    transport_opener: Optional[Callable[..., Any]] = None,
    now: Optional[Any] = None,
) -> Dict[str, Any]:
    """Transcribe narration for detection only; preserve the M5 gate contract."""
    audio = Path(narration.get("audio") or "assets/voice/narration.wav")
    if not audio.is_absolute():
        audio = project / audio
    if not audio.is_file():
        raise blocked_error(f"ASR backcheck needs the narration track: {audio}")

    expected = "\n".join(str(line.get("narration") or "")
                         for line in (script.get("lines") or []))
    if not expected.strip():
        raise blocked_error("ASR backcheck has no spoken script to compare against")

    pending = _load_pending_reconciliation(project / "receipts")
    if pending is not None:
        recorded = pending.get("audio_sha256")
        raise blocked_error(
            "UNKNOWN_RECONCILIATION_REQUIRED: a previous online ASR attempt "
            f"({pending.get('transport_error') or pending.get('detail') or 'unknown outcome'}"
            f"{', audio ' + str(recorded) if recorded else ''}) is not reconciled; "
            "blind retry and acceptance are blocked until a named human reconciles "
            f"{_RECONCILIATION_REL.as_posix()}"
        )

    online_request = online if online is not None else config.get("asr_online")

    # Project-policy MiniMax path: a valid signed policy authorizes the
    # subscription detector per audio; without one the run fails closed.
    provider_setting = str(config.get("asr_provider") or "").strip().lower()
    try:
        policy = asr_policy_mod.load_and_verify_policy(project, now=now)
        policy_valid = True
    except asr_policy_mod.AsrPolicyError as exc:
        policy, policy_valid, policy_error = None, False, exc
    if provider_setting == "minimax" or (
        policy_valid and policy.get("processor") == asr_minimax.PROCESSOR
    ):
        if not policy_valid:
            raise blocked_error(
                "MINIMAX_ASR_AUTHORIZATION_REQUIRED: "
                f"{policy_error.code}: {policy_error.detail}; no credential was "
                "read and no transport was called"
            )
        script_file = project / "script" / "script.json"
        bound_script_sha = (
            sha256(script_file)
            if policy.get("script_sha256") and script_file.is_file() else None
        )
        try:
            grant = asr_policy_mod.derive_grant(
                policy, sha256(audio), audio.stat().st_size, now=now,
                script_sha256=bound_script_sha,
            )
        except asr_policy_mod.AsrPolicyError as exc:
            raise blocked_error(
                f"MINIMAX_ASR_AUTHORIZATION_REQUIRED: {exc.code}: {exc.detail}; "
                "no credential was read and no transport was called"
            ) from None
        return _stage_online_asr(
            project=project,
            config=config,
            audio=audio,
            expected=expected,
            request={
                "opt_in": True,
                "authorization_origin": "project-policy",
                "grant": grant,
                "processor": asr_minimax.PROCESSOR,
                "purpose": asr_minimax.PURPOSE,
                "model": asr_minimax.DEFAULT_MODEL,
                "estimated_cost_units": 0.0,
            },
            blocked_error=blocked_error,
            declared_account=declared_account,
            sha256=sha256,
            text_sha=text_sha,
            write_json=write_json,
            credential_loader=credential_loader,
            transport_opener=transport_opener,
            now=now,
            transcriber=_minimax_transcriber if transcriber is None else transcriber,
            provider_name="minimax",
            extras={
                "authorization_origin": "project-policy",
                "policy_reviewer": policy.get("reviewer"),
            },
        )

    if _is_online_opt_in(online_request):
        return _stage_online_asr(
            project=project,
            config=config,
            audio=audio,
            expected=expected,
            request=online_request,
            blocked_error=blocked_error,
            declared_account=declared_account,
            sha256=sha256,
            text_sha=text_sha,
            write_json=write_json,
            credential_loader=credential_loader,
            transport_opener=transport_opener,
            now=now,
        )

    audio_sha = sha256(audio)

    result = backcheck_speech(
        audio, expected,
        transcriber=transcriber,
        provider="injected-detector" if transcriber is not None else None,
    )

    account = declared_account(config)
    blocked = bool(account) and result.status == "SKIPPED"

    receipt = {
        "schema": "contentops.asr-backcheck/v1",
        "provider": result.provider,
        "model": result.model,
        "capabilities": result.capabilities or {"text": False},
        "role": "DETECTOR_ONLY",
        "can_approve_quality": False,
        "audio": f"project://{audio.relative_to(project).as_posix()}",
        "audio_sha256": audio_sha,
        "audio_bytes": audio.stat().st_size,
        "expected_sha256": text_sha(expected),
        "status": result.status,
        "manual_listening_required": result.status == "SKIPPED",
        **({"network_called": False} if transcriber is None else {}),
        "coverage": result.coverage,
        "issues": result.issues,
        "missing": result.missing,
        "excess": result.duplicated,
        "detail": result.detail,
        "account_bound": bool(account),
        "blocks_human_review": blocked,
        "production_ready": False,
        "publish_authorized": False,
    }
    write_json(project / "receipts" / "asr-backcheck.json", receipt)

    if blocked:
        raise blocked_error(
            "ASR backcheck produced no usable evidence "
            f"({result.detail or 'unknown reason'}); an account-bound project "
            "cannot enter automated review without it. Keep the output diagnostic "
            "and request manual listening; configuration alone cannot enable online ASR."
        )
    return receipt
