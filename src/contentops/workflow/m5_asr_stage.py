"""M5 narration ASR backcheck stage (Issue #140 slice).

The detector result is recorded without becoming an approval. Account-bound
runs still fail closed when the detector cannot produce evidence.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Optional

from contentops.media.asr_backcheck import backcheck_speech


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
    repo_root: Path | None = None,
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

    account = declared_account(config)
    local_detector = None
    cue_findings = None
    if account and transcriber is None:
        from contentops.media import asr_local
        from contentops.media.asr_backcheck import AsrResult, compare_transcript, compare_cue_windows, ordered_token_similarity
        try:
            actual = asr_local.transcribe(project, repo_root or Path(__file__).resolve().parents[3],
                                          script, account, narration_audio=audio, narration=narration)
            local_detector = actual.evidence
            result = compare_transcript(expected, actual.text, provider="whisper.cpp-local", model=actual.model,
                                        capabilities=actual.capabilities)
            cue_findings = compare_cue_windows(script, narration["lines"], actual.segments)
            ordered = ordered_token_similarity(expected, actual.text)
            if ordered < .85:
                result.issues.append("possible whole-narration word-order mismatch")
            if any(row["status"] != "TEXT_TIMING_PLAUSIBLE" for row in cue_findings):
                result.issues.append("cue alignment requires exact human listening; see cue findings")
            if result.issues and result.status != "SKIPPED":
                result.status = "DETECTED_PROBLEM"
            if local_detector.get("execution") != "LOCAL_DETECTOR_EXECUTED":
                result.status = "SKIPPED"
                result.detail = "LOCAL_ASR_TEST_ONLY: injected execution is not actual detector evidence"
        except Exception as exc:
            # Never reveal source paths, raw transcript, secrets or external tool stdout.
            detail = str(exc).split(":", 1)[0] if isinstance(exc, asr_local.LocalAsrBlocked) else type(exc).__name__
            result = AsrResult(status="SKIPPED", provider="whisper.cpp-local", detail=detail)
    else:
        result = backcheck_speech(audio, expected, transcriber=transcriber,
                                  provider="injected-detector" if transcriber is not None else None)
    blocked = bool(account) and result.status == "SKIPPED"

    receipt = {
        "schema": "contentops.asr-backcheck/v1",
        "provider": result.provider,
        "model": result.model,
        "capabilities": result.capabilities or {"text": False},
        "role": "DETECTOR_ONLY",
        "can_approve_quality": False,
        "audio": f"project://{audio.relative_to(project).as_posix()}",
        "audio_sha256": sha256(audio),
        "audio_bytes": audio.stat().st_size,
        "expected_sha256": text_sha(expected),
        "status": result.status,
        "manual_listening_required": True,
        "detector_execution": "TEST_ONLY" if transcriber is not None else (local_detector or {}).get("execution", "NOT_RUN"),
        **({"local_detector": local_detector, "cue_findings": cue_findings,
            "narration_receipt_sha256": sha256(project / "receipts/narration.json")}
           if local_detector is not None and (project / "receipts/narration.json").is_file() else {}),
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
            "and request authorized local detector input and manual listening; configuration alone cannot enable online ASR."
        )
    return receipt
