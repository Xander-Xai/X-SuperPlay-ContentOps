"""M5 narration synthesis stage (Issue #140 slice).

M5's public stage function remains in ``scripts/m5_production.py`` for
compatibility. Dependencies are passed explicitly so monkeypatching
``hidden_run`` or helpers on the facade continues to apply.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence


# Variable inter-line pauses derived from the line's closing punctuation so the
# narration rhythm is not a single mechanical gap after every sentence.
PAUSE_DEFAULT_SECONDS = 0.18
PAUSE_SENTENCE_BONUS_SECONDS = 0.12
PAUSE_CLAUSE_BONUS_SECONDS = 0.06
PAUSE_MIN_SECONDS = 0.15
PAUSE_MAX_SECONDS = 0.45
PAUSE_SENTENCE_ENDINGS = ("\u3002", "\uff01", "\uff1f", ".", "?", "!")
PAUSE_CLAUSE_ENDINGS = ("\uff0c", ",", "\uff1b", ";", "\uff1a", ":")


def pause_seconds_for_text(text: Any) -> float:
    """Return the pause after one line, derived only from its punctuation."""
    stripped = str(text or "").strip()
    pause = PAUSE_DEFAULT_SECONDS
    if stripped.endswith(PAUSE_SENTENCE_ENDINGS):
        pause += PAUSE_SENTENCE_BONUS_SECONDS
    elif stripped.endswith(PAUSE_CLAUSE_ENDINGS):
        pause += PAUSE_CLAUSE_BONUS_SECONDS
    return round(min(PAUSE_MAX_SECONDS, max(PAUSE_MIN_SECONDS, pause)), 3)


def text_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def synthesize_windows(
    lines: List[Dict[str, Any]],
    out_dir: Path,
    *,
    blocked_error: type[Exception],
    write_json: Callable[[Path, Dict[str, Any]], None],
    hidden_run: Callable[..., Any],
) -> List[Path]:
    """Synthesize one WAV per line with the local SAPI voice. No network."""
    if os.name != "nt":
        raise blocked_error(
            "offline narration requires the Windows SAPI voice; no network TTS is authorized"
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = out_dir / "lines.json"
    write_json(manifest, [{"id": line["id"], "text": line["narration"]} for line in lines])
    ps = out_dir / "synthesize.ps1"
    ps.write_text(
        "\n".join([
            "param([string]$Manifest, [string]$OutDir)",
            "Add-Type -AssemblyName System.Speech",
            "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer",
            "$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(24000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)",
            "$items = Get-Content -Raw -Encoding UTF8 $Manifest | ConvertFrom-Json",
            "foreach ($item in $items) {",
            "  $path = Join-Path $OutDir ($item.id + '.wav')",
            "  $synth.SetOutputToWaveFile($path, $fmt)",
            "  $synth.Speak($item.text)",
            "}",
            "$synth.Dispose()",
        ]) + "\n",
        encoding="utf-8",
    )
    proc = hidden_run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps),
         "-Manifest", str(manifest), "-OutDir", str(out_dir)],
        timeout=600,
    )
    if proc.returncode != 0:
        raise blocked_error(f"SAPI synthesis failed: {(proc.stderr or proc.stdout)[-400:]}")
    wavs = [out_dir / f"{line['id']}.wav" for line in lines]
    missing = [p.name for p in wavs if not p.is_file()]
    if missing:
        raise blocked_error(f"SAPI produced no audio for {missing}")
    return wavs


def concat_with_pauses(
    wavs: List[Path],
    out_path: Path,
    work: Path,
    *,
    blocked_error: type[Exception],
    audio_sample_rate: Callable[[Path], int],
    duration: Callable[[Path], float],
    hidden_run: Callable[..., Any],
    silence_seconds: float = 0.28,
    pause_seconds: Optional[Sequence[float]] = None,
) -> List[Dict[str, float]]:
    """Join the lines with pauses and return each line's start/duration.

    ``silence_seconds`` remains the uniform gap for existing callers. When
    ``pause_seconds`` is supplied it carries one pause per line (the gap after
    each line); only the first ``len(wavs) - 1`` pauses are inserted because
    the existing clock has no trailing silence. Per-line ``duration`` still
    comes solely from the measured audio.
    """
    if not wavs:
        raise blocked_error("narration produced no line audio")
    gaps: Optional[List[float]] = None
    if pause_seconds is not None:
        raw = list(pause_seconds)
        if len(raw) != len(wavs):
            raise blocked_error(
                "NARRATION_PAUSE_INVALID: pause_seconds must match the line count")
        gaps = []
        for value in raw:
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(float(value)) or float(value) < 0):
                raise blocked_error(
                    "NARRATION_PAUSE_INVALID: pauses must be finite non-negative numbers")
            gaps.append(float(value))
    sample_rate = audio_sample_rate(wavs[0])
    silences: Dict[float, Path] = {}

    def silence_for(seconds: float) -> Path:
        key = round(seconds, 3)
        if key in silences:
            return silences[key]
        if gaps is None:
            path = work / "silence.wav"
        else:
            path = work / f"silence-{key:.3f}.wav"
        if not path.is_file():
            proc = hidden_run(
                ["ffmpeg", "-y", "-f", "lavfi", "-i",
                 f"anullsrc=r={sample_rate}:cl=mono", "-t", str(seconds),
                 "-c:a", "pcm_s16le", str(path)],
                timeout=120,
            )
            if proc.returncode != 0:
                raise blocked_error("cannot generate silence")
        silences[key] = path
        return path

    listing = work / "concat.txt"

    def listing_path(path: Path) -> str:
        """Absolute path: the concat demuxer resolves relative entries
        against the listing's own directory, so a relative entry written from
        another cwd silently fails to open (and ffmpeg still exits 0)."""
        return (path if path.is_absolute() else path.absolute()).as_posix()

    timings: List[Dict[str, float]] = []
    cursor = 0.0
    parts: List[str] = []
    for index, wav in enumerate(wavs):
        if index:
            gap = gaps[index - 1] if gaps is not None else float(silence_seconds)
            if gap > 0:
                parts.append(f"file '{listing_path(silence_for(gap))}'")
                cursor += gap
        parts.append(f"file '{listing_path(wav)}'")
        seconds = duration(wav)
        timing: Dict[str, float] = {
            "start": round(cursor, 3), "duration": round(seconds, 3)}
        if gaps is not None:
            timing["pause_after"] = round(gaps[index], 3)
        timings.append(timing)
        cursor += seconds
    listing.write_text("\n".join(parts) + "\n", encoding="utf-8")
    proc = hidden_run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
         "-c:a", "pcm_s16le", str(out_path)],
        timeout=300,
    )
    if proc.returncode != 0 or not out_path.is_file():
        raise blocked_error(f"concat failed: {(proc.stderr or '')[-400:]}")
    return timings


def _concat_and_verify(
    concat_with_pauses_fn: Callable[..., List[Dict[str, float]]],
    wavs: List[Path],
    target: Path,
    work: Path,
    *,
    pauses: Sequence[float],
    duration: Callable[[Path], float],
    blocked_error: type[Exception],
) -> List[Dict[str, float]]:
    """Concatenate the lines and prove the written audio covers the full clock.

    ffmpeg's concat demuxer exits 0 even when it cannot open an entry and then
    writes only the lines before it (observed on Windows with a relative path
    in the listing). Trusting the exit status let the receipt carry 10 timed
    lines over a 6 s file. Compare the measured output against the timed clock.
    """
    timings = concat_with_pauses_fn(wavs, target, work, pause_seconds=list(pauses))
    if not timings:
        raise blocked_error("NARRATION_CONCAT_EMPTY: no line timings were produced")
    expected_total = round(float(timings[-1]["start"]) + float(timings[-1]["duration"]), 3)
    measured_total = round(duration(target), 3)
    if abs(measured_total - expected_total) > 0.15:
        raise blocked_error(
            "NARRATION_CONCAT_TRUNCATED: the concatenated narration is "
            f"{measured_total:.3f}s but the measured lines need {expected_total:.3f}s")
    return timings


def stage_narration(
    project: Path,
    script: Dict[str, Any],
    *,
    provider: str = "sapi",
    narration_audio: Optional[Path] = None,
    narration_receipt: Optional[Path] = None,
    narration_voice: Optional[str] = None,
    narration_model: Optional[str] = None,
    temporary_voice: bool = False,
    cost_budget_cny: float = 0.0,
    blocked_error: type[Exception],
    write_json: Callable[[Path, Dict[str, Any]], None],
    sha256: Callable[[Path], str],
    duration: Callable[[Path], float],
    synthesize_windows_fn: Callable[[List[Dict[str, Any]], Path], List[Path]],
    concat_with_pauses_fn: Callable[..., List[Dict[str, float]]],
) -> Dict[str, Any]:
    """Produce the voice track from an explicitly chosen source."""
    project = Path(project).resolve()
    if provider not in ("sapi", "existing", "minimax"):
        raise blocked_error(
            f"narration provider {provider!r} is not reachable in this build; "
            f"refusing to fall back to the offline SAPI voice")

    from contentops.workflow.m5_pronunciation import require_review
    from contentops.workflow.m5_storyboard_stage import validate_script_visual_order
    validate_script_visual_order(script, blocked_error=blocked_error)
    pauses = [pause_seconds_for_text(line.get("narration"))
              for line in script["lines"]]
    # Opt-in cue pronunciation needs a current HUMAN_LISTENING receipt bound to
    # the reviewed local audio and cue timings, before any provider or media work.
    listened = require_review(script, provider, narration_audio, narration_receipt,
                              sha256=sha256, duration=duration,
                              blocked_error=blocked_error)
    text = "\n".join(line["narration"] for line in script["lines"])
    digest = text_sha(text)
    target = project / "assets" / "voice" / "narration.wav"
    target.parent.mkdir(parents=True, exist_ok=True)

    if provider == "minimax":
        from datetime import datetime, timezone
        from decimal import Decimal, InvalidOperation
        from contentops.media.contract import SpeechRequest
        from contentops.media.credentials import resolve_credential
        from contentops.media.minimax_speech import (
            MiniMaxMPlanProvider, receipt_to_dict, resolve_cli,
        )
        from synthesize_narration import build_guard

        if not isinstance(script.get("lines"), list) or not script["lines"]:
            raise blocked_error("MiniMax narration needs at least one script line")
        try:
            budget = Decimal(str(cost_budget_cny))
        except (InvalidOperation, ValueError):
            raise blocked_error("cost budget must be a non-negative CNY amount") from None
        if budget < 0:
            raise blocked_error("cost budget must be a non-negative CNY amount")
        voice = (narration_voice or "").strip()
        if not voice:
            raise blocked_error(
                "MiniMax requires an explicit --narration-voice; choose the verified "
                "clone ID or opt into a named temporary system voice"
            )
        if voice == "founder_primary_v1" and temporary_voice:
            raise blocked_error("founder_primary_v1 cannot be labelled as a temporary system voice")
        if not temporary_voice and voice != "founder_primary_v1":
            raise blocked_error(
                "a non-clone MiniMax voice requires --temporary-narration-voice; "
                "ordinary voices are auditions, not production clones"
            )
        resolved = resolve_credential()
        guard = build_guard(resolved)
        clone_inventory = None
        if voice == "founder_primary_v1":
            from contentops.media.minimax_voice_clone import MiniMaxVoiceCloneProvider
            from synthesize_narration import resolve_base_url
            try:
                clone_provider = MiniMaxVoiceCloneProvider(
                    credential=resolved, base_url=resolve_base_url())
                entries = clone_provider.list_cloned_voices()
            except Exception as exc:  # noqa: BLE001
                raise blocked_error(
                    f"could not verify current founder_primary_v1 clone inventory "
                    f"({type(exc).__name__}); no synthesis was attempted"
                ) from None
            entry = next((item for item in entries
                          if str(item.get("voice_id") or item.get("id") or "") == voice), None)
            if entry is None:
                raise blocked_error(
                    "founder_primary_v1 is absent from the current MiniMax clone inventory; "
                    "no historical clone receipt is treated as current"
                )
            created = entry.get("created_time")
            try:
                numeric = float(created)
                if numeric > 10_000_000_000:
                    numeric /= 1000
                created_at = datetime.fromtimestamp(numeric, tz=timezone.utc)
            except (TypeError, ValueError, OSError):
                try:
                    created_at = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
                    if created_at.tzinfo is None:
                        created_at = created_at.replace(tzinfo=timezone.utc)
                except (TypeError, ValueError):
                    raise blocked_error(
                        "MiniMax clone inventory has no readable creation time for "
                        "founder_primary_v1; refusing a potentially expired voice"
                    ) from None
            age_seconds = (datetime.now(timezone.utc) - created_at).total_seconds()
            state = str(entry.get("status") or entry.get("state") or "").casefold()
            if state in {"inactive", "expired", "deleted", "disabled", "failed"}:
                raise blocked_error(
                    f"founder_primary_v1 inventory status is {state}; no synthesis was attempted"
                )
            clone_inventory = {
                "voice": voice, "created_time": created_at.isoformat(),
                "age_seconds": int(max(0, age_seconds)),
                "outside_7_day_first_use_window": age_seconds > 7 * 24 * 3600,
                "inventory_status": state or "listed",
                "callability": "not_proven_until_a_real_tts_call",
            }
        work = project / "work" / "minimax-narration"
        work.mkdir(parents=True, exist_ok=True)
        speech = MiniMaxMPlanProvider(
            guard=guard,
            work_dir=work,
            cli=resolve_cli(),
            model=narration_model or "speech-2.8-hd",
            transport_credential=resolved,
        )
        wavs: List[Path] = []
        line_receipts: List[Dict[str, Any]] = []
        reused_count = 0
        billing_verdicts: List[str] = []
        for index, line in enumerate(script["lines"], start=1):
            request = SpeechRequest(
                display_text=str(line["narration"]),
                voice=voice,
                language="en" if any(ord(c) < 128 for c in str(line["narration"]))
                and not any("\u4e00" <= c <= "\u9fff" for c in str(line["narration"]))
                else "zh",
                model=narration_model or "speech-2.8-hd",
            )
            try:
                outcome = speech.synthesize_speech(request)
            except Exception as exc:  # noqa: BLE001
                raise blocked_error(
                    f"MiniMax narration line {index} failed ({type(exc).__name__}): "
                    f"{str(exc)[:320]}"
                ) from None
            if not outcome.asset.normalized_path:
                raise blocked_error(f"MiniMax narration line {index} has no normalized WAV")
            audio = Path(outcome.asset.normalized_path)
            if not audio.is_file() or duration(audio) <= 0:
                raise blocked_error(f"MiniMax narration line {index} is not playable audio")
            wavs.append(audio)
            reused_count += int(outcome.reused)
            line_receipts.append({
                "line_id": line.get("id"),
                "audio_sha256": outcome.asset.normalized_sha256,
                "audio_duration_s": round(float(outcome.asset.duration_s or duration(audio)), 3),
                "voice": outcome.asset.voice,
                "model": outcome.asset.model,
                "reused": outcome.reused,
                "provider_receipt": receipt_to_dict(outcome.receipt),
            })
            billing_verdicts.append(str(outcome.receipt.billing_guard_verdict))
        if clone_inventory is not None:
            clone_inventory["callability"] = "verified_by_real_tts_call"
            clone_inventory["first_synthesis_audio_sha256"] = line_receipts[0]["audio_sha256"]
        timings = _concat_and_verify(
            concat_with_pauses_fn, wavs, target, work, pauses=pauses,
            duration=duration, blocked_error=blocked_error)
        digest = text_sha(text)
        payload = {
            "schema": "contentops.m5-narration/v1",
            "engine": "minimax_speech",
            "voice_provider": "minimax_temporary_system_voice" if temporary_voice
            else "minimax_cloned_voice",
            "voice": voice,
            "voice_alias": "founder_primary_v1" if voice == "founder_primary_v1" else None,
            "temporary_audition_only": bool(temporary_voice),
            "model": narration_model or "speech-2.8-hd",
            "network": True,
            "cost": 0,
            "cost_currency": "CNY",
            "cost_budget_cny": str(budget),
            "billing_guard_verdict": (
                "CACHE_ONLY_NO_NEW_AUTHORIZATION" if reused_count == len(wavs)
                else "SAFE_INCLUDED_PLAN" if all(v == "SAFE_INCLUDED_PLAN" for v in billing_verdicts)
                else "MIXED_CACHED_AND_GENERATED"),
            "credential_class": resolved.credential_class,
            "credential_source": resolved.source,
            "audio": target.relative_to(project).as_posix(),
            "sha256": sha256(target),
            "text_sha256": digest,
            "duration_s": round(duration(target), 3),
            "lines": [
                {**timing, **{"line_id": script["lines"][i].get("id")}}
                for i, timing in enumerate(timings)
            ],
            "line_receipts": line_receipts,
            "cache": {"line_count": len(wavs), "reused_line_count": reused_count},
            "clone_inventory": clone_inventory,
            "production_ready": False,
            "quality_note": "ordinary voice audition only; no clone identity or production quality is claimed"
            if temporary_voice else "cloned voice receipt bound per narration line",
        }
        write_json(project / "receipts" / "minimax-speech.json", {
            "schema": "contentops.m5-minimax-speech/v1",
            "voice": voice, "model": payload["model"],
            "temporary_audition_only": bool(temporary_voice),
            "credential_class": resolved.credential_class,
            "billing_guard_verdict": payload["billing_guard_verdict"],
            "line_receipts": line_receipts,
            "cache": payload["cache"],
            "audio_sha256": payload["sha256"],
            "text_sha256": digest,
            "cost_cny": 0,
            "cost_budget_cny": str(budget),
        })
        write_json(project / "receipts" / "narration.json", payload)
        return payload

    if provider == "existing":
        audio = Path(narration_audio) if narration_audio else None
        if audio is None or not audio.is_file():
            raise blocked_error("provider 'existing' needs --narration-audio <file>")
        receipt_path = Path(narration_receipt) if narration_receipt else None
        if receipt_path is None or not receipt_path.is_file():
            raise blocked_error(
                "provider 'existing' needs --narration-receipt: a path alone does not "
                "prove which text was spoken")
        try:
            receipt_bytes = receipt_path.read_bytes()
            previous = json.loads(receipt_bytes.decode("utf-8"))
        except (OSError, ValueError) as exc:
            raise blocked_error(f"narration receipt is not readable JSON: {exc}")
        if not isinstance(previous, dict):
            raise blocked_error("narration receipt must be an object")
        source_receipt_sha = hashlib.sha256(receipt_bytes).hexdigest()
        source_sha = sha256(audio).lower()
        if previous.get("text_sha256") != digest:
            raise blocked_error(
                "the narration receipt is not bound to the current script text — the "
                "audio speaks a different script")
        lines = previous.get("lines")
        if not isinstance(lines, list) or len(lines) != len(script["lines"]):
            raise blocked_error(
                "the narration receipt carries no usable per-line timings; subtitles "
                "cannot be aligned to this audio")
        declared_audio_sha = str(previous.get("sha256") or "").lower()
        if (len(declared_audio_sha) != 64
                or any(ch not in "0123456789abcdef" for ch in declared_audio_sha)):
            raise blocked_error("narration receipt must identify the actual audio bytes with sha256")
        if source_sha != declared_audio_sha:
            raise blocked_error("the supplied audio bytes do not match the narration receipt sha256")
        from contentops.workflow.m5_storyboard_stage import validate_storyboard_inputs
        measured_duration = round(duration(audio), 3)
        validate_storyboard_inputs(script, {"lines": lines, "duration_s": measured_duration},
                                   blocked_error=blocked_error)
        if listened is not None:
            from contentops.workflow.m5_pronunciation import validate_review
            try:
                renewed = validate_review(script, previous,
                                          actual_audio_sha256=source_sha,
                                          actual_duration_s=measured_duration)
            except (ValueError, OSError, TypeError, KeyError) as exc:
                raise blocked_error("PRONUNCIATION_INPUT_CHANGED: " + str(exc)) from None
            if renewed != listened:
                raise blocked_error("PRONUNCIATION_INPUT_CHANGED")
        if audio.resolve() != target.resolve():
            shutil.copyfile(audio, target)
        if (sha256(target).lower() != source_sha or sha256(audio).lower() != source_sha
                or sha256(receipt_path).lower() != source_receipt_sha):
            raise blocked_error("LOCAL_NARRATION_SOURCE_CHANGED")
        recorded_lines = [
            {**row, "pause_after": pauses[index]}
            for index, row in enumerate(lines)
        ]
        payload = {
            "schema": "contentops.m5-narration/v1",
            "engine": previous.get("engine", "existing"),
            "voice_provider": "existing",
            "voice": previous.get("voice"),
            "network": False,
            "cost": 0,
            "audio": target.relative_to(project).as_posix(),
            "sha256": sha256(target),
            "text_sha256": digest,
            "duration_s": measured_duration,
            "lines": recorded_lines,
            "quality_note": "reused narration bound to this script by its receipt",
            "source_receipt": receipt_path.as_posix(),
            "source_receipt_sha256": source_receipt_sha,
        }
        # Import is not an audition-to-production conversion. A source that
        # explicitly identifies itself as a local synthetic diagnostic or an
        # ordinary voice audition keeps that narrower classification.
        if (previous.get("schema") == "contentops.local-tts-diagnostic/v1"
                or previous.get("temporary_audition_only") is True):
            payload.update({
                "temporary_audition_only": True,
                "production_ready": False,
                "publish_authorized": False,
                "source_voice_kind": "SYNTHETIC_AUDITION",
                "quality_note": "local audition; import does not authenticate voice identity, pronunciation or publish approval",
            })
        if listened is not None:
            payload["pronunciation_review"] = listened
        write_json(project / "receipts" / "narration.json", payload)
        return payload

    work = project / "work" / "narration"
    if work.is_dir():
        shutil.rmtree(work)
    wavs = synthesize_windows_fn(script["lines"], work)
    timings = _concat_and_verify(
        concat_with_pauses_fn, wavs, target, work, pauses=pauses,
        duration=duration, blocked_error=blocked_error)
    if len(timings) != len(script["lines"]):
        raise blocked_error("NARRATION_ALIGNMENT_INVALID: SAPI timing count differs from script")
    payload = {
        "schema": "contentops.m5-narration/v1",
        "engine": "windows_sapi",
        "voice_provider": "sapi",
        "voice": "Microsoft Huihui Desktop (zh-CN)",
        "network": False,
        "cost": 0,
        "audio": target.relative_to(project).as_posix(),
        "sha256": sha256(target),
        "text_sha256": digest,
        "duration_s": round(duration(target), 3),
        "lines": [{**timing, "line_id": line["id"]}
                  for line, timing in zip(script["lines"], timings, strict=True)],
        "quality_note": "local SAPI voice; robotic, not a production-grade voice track",
    }
    write_json(project / "receipts" / "narration.json", payload)
    return payload
