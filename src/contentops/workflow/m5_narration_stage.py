"""M5 narration synthesis stage (Issue #140 slice).

M5's public stage function remains in ``scripts/m5_production.py`` for
compatibility. Dependencies are passed explicitly so monkeypatching
``hidden_run`` or helpers on the facade continues to apply.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from contentops.media.probe import probe_media


def audio_metadata(path: Path) -> tuple[float | None, int | None]:
    """Read PCM WAV headers, with the shared media probe for other audio."""
    try:
        with path.open("rb") as source, wave.open(source, "rb") as clip:
            rate = clip.getframerate()
            frames = clip.getnframes()
            pcm_bytes = frames * clip.getsampwidth() * clip.getnchannels()
            if source.tell() + pcm_bytes <= os.fstat(source.fileno()).st_size:
                return round(frames / rate, 6), rate
    except (wave.Error, EOFError):
        pass
    facts = probe_media(path, timeout=60)
    audio = next((stream for stream in facts.streams if stream.get("codec_type") == "audio"), {})
    try:
        duration = float(facts.format["duration"])
    except (KeyError, ValueError, TypeError):
        duration = None
    try:
        rate = int(audio["sample_rate"])
    except (KeyError, ValueError, TypeError):
        rate = None
    return duration, rate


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
    silence_seconds: float,
) -> List[Dict[str, float]]:
    """Join the lines with short pauses and return each line's start/duration."""
    if not wavs:
        raise blocked_error("narration produced no line audio")
    sample_rate = audio_sample_rate(wavs[0])
    silence = work / "silence.wav"
    if not silence.is_file():
        proc = hidden_run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i",
             f"anullsrc=r={sample_rate}:cl=mono", "-t", str(silence_seconds),
             "-c:a", "pcm_s16le", str(silence)],
            timeout=120,
        )
        if proc.returncode != 0:
            raise blocked_error("cannot generate silence")
    listing = work / "concat.txt"
    timings: List[Dict[str, float]] = []
    cursor = 0.0
    parts: List[str] = []
    for index, wav in enumerate(wavs):
        if index:
            parts.append(f"file '{silence.as_posix()}'")
            cursor += silence_seconds
        parts.append(f"file '{wav.as_posix()}'")
        seconds = duration(wav)
        timings.append({"start": round(cursor, 3), "duration": round(seconds, 3)})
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
    concat_with_pauses_fn: Callable[[List[Path], Path, Path], List[Dict[str, float]]],
) -> Dict[str, Any]:
    """Produce the voice track from an explicitly chosen source."""
    if provider not in ("sapi", "existing", "minimax"):
        raise blocked_error(
            f"narration provider {provider!r} is not reachable in this build; "
            f"refusing to fall back to the offline SAPI voice")

    from contentops.workflow.m5_pronunciation import require_review
    from contentops.workflow.m5_subtitles_stage import validate_timings
    identified = any(isinstance(line, dict) and any(key in line for key in ("pronunciation", "caption_zh", "caption_en", "caption_exception"))
                     for line in (script.get("lines") or []))
    listened = require_review(script, provider, narration_audio, narration_receipt,
                              sha256=sha256, duration=duration, blocked_error=blocked_error)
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
        timings = concat_with_pauses_fn(wavs, target, work)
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
            previous = json.loads(receipt_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise blocked_error(f"narration receipt is not readable JSON: {exc}")
        declared_audio_sha = str(previous.get("sha256") or "").lower()
        source_sha = sha256(audio).lower()
        if (identified and not declared_audio_sha) or (declared_audio_sha and source_sha != declared_audio_sha):
            raise blocked_error(
                "the supplied audio bytes do not match the narration receipt sha256")
        if previous.get("text_sha256") != digest:
            raise blocked_error(
                "the narration receipt is not bound to the current script text — the "
                "audio speaks a different script")
        lines = previous.get("lines")
        if not isinstance(lines, list) or len(lines) != len(script["lines"]):
            raise blocked_error(
                "the narration receipt carries no usable per-line timings; subtitles "
                "cannot be aligned to this audio")
        measured_duration = round(duration(audio), 3)
        validate_timings(script, {"lines": lines, "duration_s": measured_duration},
                         blocked_error=blocked_error, require_ids=identified)
        if listened is not None:
            from contentops.workflow.m5_pronunciation import validate_review
            try:
                renewed = validate_review(script, previous, actual_audio_sha256=sha256(audio).lower(),
                                          actual_duration_s=measured_duration)
            except (ValueError, OSError, TypeError, KeyError) as exc:
                raise blocked_error("PRONUNCIATION_INPUT_CHANGED: " + str(exc)) from None
            if renewed != listened:
                raise blocked_error("PRONUNCIATION_INPUT_CHANGED")
        if audio.resolve() != target.resolve():
            import tempfile
            with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".wav", delete=False) as stream:
                staged = Path(stream.name)
            try:
                shutil.copyfile(audio, staged)
                if sha256(staged).lower() != source_sha or sha256(audio).lower() != source_sha:
                    raise blocked_error("LOCAL_NARRATION_SOURCE_CHANGED")
                os.replace(staged, target)
            finally:
                staged.unlink(missing_ok=True)
        if sha256(target).lower() != source_sha:
            raise blocked_error("LOCAL_NARRATION_SOURCE_CHANGED")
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
            "duration_s": round(duration(target), 3),
            "lines": lines,
            "quality_note": "reused narration bound to this script by its receipt",
            "source_receipt": ("project://" + receipt_path.resolve().relative_to(project.resolve()).as_posix()
                               if receipt_path.resolve().is_relative_to(project.resolve())
                               else "external-local-input"),
        }
        if listened is not None:
            payload["pronunciation_review"] = listened
        write_json(project / "receipts" / "narration.json", payload)
        return payload

    work = project / "work" / "narration"
    if work.is_dir():
        shutil.rmtree(work)
    wavs = synthesize_windows_fn(script["lines"], work)
    timings = concat_with_pauses_fn(wavs, target, work)
    if len(timings) != len(script["lines"]):
        raise blocked_error("NARRATION_CUE_TIMELINE_INVALID: exact cue count required")
    if identified:
        timings = [{**timing,"line_id":line["id"]} for timing, line in zip(timings, script["lines"])]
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
        "lines": timings,
        "quality_note": "local SAPI voice; robotic, not a production-grade voice track",
    }
    write_json(project / "receipts" / "narration.json", payload)
    return payload
