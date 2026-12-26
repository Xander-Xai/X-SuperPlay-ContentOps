"""M5 narration ASR backcheck stage (Issue #140 slice).

The detector result is recorded without becoming an approval. Account-bound
runs still fail closed when the detector cannot produce evidence.

Online ASR remains off unless the caller presents an explicit opt-in request and
a grant bound to the current audio digest, processor, purpose, expiry and cost
scope. Invalid grants are denied before credentials or transport. An
indeterminate transport outcome is recorded as ``UNKNOWN`` with a persistent
reconciliation requirement that blocks blind retry and acceptance until a named
human reconciles it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

from contentops.media import asr_egress_auth as auth
from contentops.media import asr_siliconflow as sf
from contentops.media.asr_backcheck import backcheck_speech, compare_transcript

_RECONCILIATION_REL = Path("receipts") / "asr-reconciliation.json"
_RECONCILIATION_FILE = "asr-reconciliation.json"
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

    Only the reconciliation marker is updated: the original detection receipt
    stays ``production_ready: false`` and ``publish_authorized: false``. A new
    online attempt may then run, still bounded by its own explicit grant.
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
    }
    writer = write_json or _default_write_json
    writer(path, updated)
    return updated


def _is_online_opt_in(request: Any) -> bool:
    if isinstance(request, Mapping):
        return bool(request.get("opt_in"))
    return bool(request)


def _online_receipt_base(
    *,
    project: Path,
    audio: Path,
    audio_sha: str,
    expected: str,
    text_sha: Callable[[str], str],
    status: str,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    capabilities: Optional[Dict[str, Any]] = None,
    account: str,
) -> Dict[str, Any]:
    return {
        "schema": "contentops.asr-backcheck/v1",
        "provider": provider,
        "model": model,
        "capabilities": capabilities or {"text": False},
        "role": "DETECTOR_ONLY",
        "can_approve_quality": False,
        "audio": f"project://{audio.relative_to(project).as_posix()}",
        "audio_sha256": audio_sha,
        "audio_bytes": audio.stat().st_size,
        "expected_sha256": text_sha(expected),
        "status": status,
        "manual_listening_required": status in ("SKIPPED", "UNKNOWN"),
        "human_listening_approved": False,
        "account_bound": bool(account),
        "blocks_human_review": bool(account) and status in ("SKIPPED", "UNKNOWN"),
        "production_ready": False,
        "publish_authorized": False,
    }


def _stage_online_asr(
    *,
    project: Path,
    config: Dict[str, Any],
    audio: Path,
    expected: str,
    audio_sha: str,
    request: Any,
    blocked_error: type[Exception],
    declared_account: Callable[[Dict[str, Any]], str],
    text_sha: Callable[[str], str],
    write_json: Callable[[Path, Dict[str, Any]], None],
    credential_loader: Optional[Callable[[], str]],
    transport_opener: Optional[Callable[..., Any]],
    now: Optional[Any],
) -> Dict[str, Any]:
    mapping = request if isinstance(request, Mapping) else {}
    grant = mapping.get("grant")
    processor = mapping.get("processor")
    purpose = mapping.get("purpose")
    account = declared_account(config)
    base = dict(
        project=project, audio=audio, audio_sha=audio_sha, expected=expected,
        text_sha=text_sha, account=account,
    )

    try:
        authorized = sf.transcribe_authorized(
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
            estimated_cost_units=mapping.get("estimated_cost_units", 0.0),
        )
    except auth.EgressAuthorizationError as exc:
        summary = auth.denial_summary(
            exc, grant=grant, processor=processor, purpose=purpose
        )
        receipt = _online_receipt_base(
            **base, status="ONLINE_ASR_DENIED",
            provider="siliconflow", model=mapping.get("model"),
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
            "acceptance_blocked": bool(account),
            "attempts": 0,
        })
        write_json(project / "receipts" / "asr-backcheck.json", receipt)
        raise blocked_error(
            f"ONLINE_ASR_BLOCKED {exc.kind}: {exc.detail}; no credential was read "
            "and no transport was called"
        )

    except sf.AsrTransportError as exc:
        try:
            summary = auth.authorize_for_audio(
                grant,
                audio,
                processor=processor,
                purpose=purpose,
                requests_used=mapping.get("requests_used", 0),
                estimated_cost_units=mapping.get("estimated_cost_units", 0.0),
                now=now,
            )
        except auth.EgressAuthorizationError:
            summary = {"schema": auth.AUTH_SCHEMA, "status": "UNKNOWN"}
        attempts = int(getattr(exc, "attempts", 1) or 1)
        detail = f"{exc.kind}: {exc.detail}"
        if auth.is_unknown_outcome(exc):
            receipt = _online_receipt_base(
                **base, status="UNKNOWN", provider="siliconflow",
                model=mapping.get("model"),
            )
            receipt.update({
                "coverage": None,
                "issues": [exc.kind],
                "missing": [],
                "excess": [],
                "detail": detail,
                "network_called": exc.kind in _NETWORK_OBSERVED_KINDS,
                "credentials_read": credential_loader is not None,
                "authorization": summary,
                "blocked_reason": auth.UNKNOWN_RECONCILIATION_REQUIRED,
                "reconciliation_required": True,
                "retry_blocked": True,
                "acceptance_blocked": True,
                "attempts": attempts,
            })
            write_json(project / "receipts" / "asr-backcheck.json", receipt)
            record = auth.reconciliation_record(
                audio_sha256=audio_sha,
                processor=processor,
                purpose=purpose,
                error_kind=exc.kind,
                detail=detail,
                attempts=attempts,
            )
            write_json(project / _RECONCILIATION_REL, record)
            raise blocked_error(
                f"UNKNOWN_RECONCILIATION_REQUIRED: online ASR transport outcome is "
                f"unknown ({exc.kind}: {exc.detail}); blind retry and acceptance "
                "are blocked until a named human reconciles "
                f"{_RECONCILIATION_REL.as_posix()}"
            )

        receipt = _online_receipt_base(
            **base, status="SKIPPED", provider="siliconflow",
            model=mapping.get("model"),
        )
        blocked = bool(account)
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
        write_json(project / "receipts" / "asr-backcheck.json", receipt)
        if blocked:
            raise blocked_error(
                "ASR backcheck produced no usable evidence "
                f"({detail}); an account-bound project cannot enter automated "
                "review without it. Keep the output diagnostic and request manual "
                "listening; configuration alone cannot enable online ASR."
            )
        return receipt

    transcription = authorized.transcription
    result = compare_transcript(
        expected,
        transcription.text,
        provider="siliconflow",
        model=transcription.model,
        capabilities=transcription.capabilities,
    )
    receipt = _online_receipt_base(
        **base,
        status=result.status,
        provider="siliconflow",
        model=transcription.model,
        capabilities=result.capabilities,
    )
    blocked = bool(account) and result.status == "SKIPPED"
    receipt.update({
        "coverage": result.coverage,
        "issues": result.issues,
        "missing": result.missing,
        "excess": result.duplicated,
        "detail": result.detail,
        "network_called": True,
        "credentials_read": True,
        "authorization": authorized.authorization,
        "reconciliation_required": False,
        "retry_blocked": False,
        "acceptance_blocked": blocked,
        "attempts": transcription.attempts,
    })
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

    audio_sha = sha256(audio)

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
    if _is_online_opt_in(online_request):
        return _stage_online_asr(
            project=project,
            config=config,
            audio=audio,
            expected=expected,
            audio_sha=audio_sha,
            request=online_request,
            blocked_error=blocked_error,
            declared_account=declared_account,
            text_sha=text_sha,
            write_json=write_json,
            credential_loader=credential_loader,
            transport_opener=transport_opener,
            now=now,
        )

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
