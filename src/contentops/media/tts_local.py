"""Local non-paid TTS narration & timeline-synced SRT caption builder.

Synthesizes per-scene voiceover tracks via Windows native System.Speech (SAPI,
preferring zh-CN Microsoft Huihui Desktop), measures true spoken WAV durations,
updates ``scenes[i]['duration_s']`` / ``start_s`` / ``end_s`` so picture and
voice never drift apart, normalizes voice loudness (-16 LUFS), builds aligned
9:16/16:9 ``captions.srt`` chunks, and emits word timing cues for Huashu
``om sound`` music ducking.

Never silently upgrades to paid cloud TTS. Always records ``voice_provider``.
"""

from __future__ import annotations

import base64
import copy
import json
import math
import re
import shutil
import time
import wave
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

import sys
from contentops.workflow.editorial_draft import split_spoken_captions

_SCRIPTS_DIR = str(Path(__file__).resolve().parents[3] / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)
from process_utils import hidden_run  # noqa: E402


def read_wav_duration_s(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate() or 1
        return round(frames / float(rate), 3)


def _write_silence_wav(path: Path, duration_s: float, sample_rate: int = 48000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n_frames = max(1, int(round(duration_s * sample_rate)))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00\x00\x00" * n_frames)


def synth_sapi_wav(text: str, out_wav: Path, *, rate: int = 1) -> Dict[str, Any]:
    """Synthesize spoken Chinese/English text cleanly using Windows SAPI via EncodedCommand."""
    out_wav = Path(out_wav).resolve()
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    raw_wav = out_wav.with_suffix(".raw.wav")
    txt_file = out_wav.with_suffix(".txt")
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    if not cleaned:
        _write_silence_wav(out_wav, 2.5)
        return {"provider": "silence_empty_text", "duration_s": 2.5, "ok": True}

    txt_file.write_text(cleaned, encoding="utf-8")
    ps_script = (
        "Add-Type -AssemblyName System.Speech\n"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer\n"
        "$zh = $s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'zh*' } | Select-Object -First 1\n"
        "if ($zh) { $s.SelectVoice($zh.VoiceInfo.Name) }\n"
        f"$s.Rate = {max(-4, min(6, int(rate)))}\n"
        f"$s.SetOutputToWaveFile('{str(raw_wav).replace(chr(39), chr(39)*2)}')\n"
        f"$txt = [System.IO.File]::ReadAllText('{str(txt_file).replace(chr(39), chr(39)*2)}', [System.Text.Encoding]::UTF8)\n"
        "$s.Speak($txt)\n"
        "$s.Dispose()\n"
    )
    encoded = base64.b64encode(ps_script.encode("utf-16le")).decode("ascii")
    ok = False
    voice_name = "windows_sapi"
    try:
        for attempt in range(2):
            raw_wav.unlink(missing_ok=True)
            proc = hidden_run(["powershell", "-NoProfile", "-EncodedCommand", encoded], timeout=60)
            if proc.returncode == 0 and raw_wav.is_file() and raw_wav.stat().st_size > 1024:
                # Convert cleanly to stereo 48kHz PCM WAV + trim leading/trailing dead air + normalize speech loudness
                ff = hidden_run(
                    [
                        "ffmpeg", "-y", "-i", str(raw_wav),
                        "-af", "silenceremove=start_periods=1:start_threshold=-55dB:detection=peak,loudnorm=I=-16:TP=-1.5:LRA=7,aresample=48000",
                        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
                        str(out_wav),
                    ],
                    timeout=60,
                )
                if ff.returncode == 0 and out_wav.is_file() and out_wav.stat().st_size > 1024:
                    ok = True
                    break
                shutil.copy2(raw_wav, out_wav)
                ok = True
                break
            if attempt == 0:
                time.sleep(0.35)
    except Exception:
        ok = False
    finally:
        raw_wav.unlink(missing_ok=True)
        txt_file.unlink(missing_ok=True)

    if ok and out_wav.is_file():
        return {"provider": voice_name, "duration_s": read_wav_duration_s(out_wav), "ok": True}

    fallback_dur = max(3.0, round(len(cleaned) / 4.2 + 0.5, 2))
    _write_silence_wav(out_wav, fallback_dur)
    return {"provider": "silence_diagnostic", "duration_s": fallback_dur, "ok": False}


def _fmt_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    h = ms_total // 3_600_000
    m = (ms_total % 3_600_000) // 60_000
    s = (ms_total % 60_000) // 1000
    ms = ms_total % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _build_aligned_srt_and_cues(
    timeline_entries: Sequence[Mapping[str, Any]],
    *,
    max_chars: int = 18,
) -> tuple[str, List[Dict[str, Any]]]:
    srt_lines: List[str] = []
    cues: List[Dict[str, Any]] = []
    idx = 1
    for entry in timeline_entries:
        start_s = float(entry["start_s"]) + 0.08
        spoken_dur = max(0.8, float(entry["spoken_s"]))
        text = str(entry.get("narration") or "").strip()
        if not text:
            continue
        chunks = split_spoken_captions(text, max_chars=max_chars)
        if not chunks:
            continue
        weights = [max(2, len(c)) for c in chunks]
        total_w = float(sum(weights))
        cur = start_s
        for chunk, w in zip(chunks, weights):
            seg_d = round(spoken_dur * (w / total_w), 3)
            seg_end = round(cur + seg_d, 3)
            srt_lines.append(f"{idx}\n{_fmt_srt_time(cur)} --> {_fmt_srt_time(seg_end)}\n{chunk}\n")
            cues.append({"word": chunk, "t": round(cur, 3), "d": seg_d})
            idx += 1
            cur = seg_end
    return "\n".join(srt_lines).strip() + "\n", cues


def synth_director_narration(
    scenes: Sequence[Mapping[str, Any]],
    *,
    out_dir: Path,
    aspect: str = "9:16",
    rate: int = 1,
    lead_pad_s: float = 0.12,
    tail_pad_s: float = 0.42,
) -> Dict[str, Any]:
    """Synthesize per-scene SAPI voiceover, sync scene durations, and emit voice.wav + captions.srt."""
    out_dir = Path(out_dir).resolve()
    assets_dir = out_dir / "assets"
    segs_dir = assets_dir / "voice_scenes"
    segs_dir.mkdir(parents=True, exist_ok=True)

    synced_scenes = copy.deepcopy(list(scenes))
    providers_used = set()
    timeline_entries: List[Dict[str, Any]] = []
    concat_inputs: List[Path] = []
    cursor = 0.0

    for i, sc in enumerate(synced_scenes, start=1):
        sid = str(sc.get("scene_id") or f"s{i:02d}")
        narr = re.sub(r"\s+", " ", str(sc.get("narration") or "")).strip()
        if not narr:
            fallback_parts = [str(sc.get("headline") or "").strip(), str(sc.get("subtext") or "").strip()]
            narr = re.sub(r"\s+", " ", "。".join(p for p in fallback_parts if p)).strip()
        raw_scene_wav = segs_dir / f"{sid}_speech.wav"
        if narr:
            res = synth_sapi_wav(narr, raw_scene_wav, rate=rate)
            spoken_s = float(res["duration_s"])
            providers_used.add(res["provider"])
        else:
            spoken_s = 0.0
            _write_silence_wav(raw_scene_wav, 0.5)
            providers_used.add("no_narration")

        min_dur = float(sc.get("duration_s") or 3.5)
        dur = round(min(30.0, max(min_dur, spoken_s + lead_pad_s + tail_pad_s if narr else min_dur)), 2)
        padded_wav = segs_dir / f"{sid}_slot.wav"
        pad_tail = max(0.05, round(dur - lead_pad_s - spoken_s, 3)) if narr else dur

        if narr:
            # Place lead silence + speech + tail silence matching exact scene `dur`
            proc = hidden_run(
                [
                    "ffmpeg", "-y", "-i", str(raw_scene_wav),
                    "-af", f"adelay={int(round(lead_pad_s * 1000))}|{int(round(lead_pad_s * 1000))},apad=pad_dur={pad_tail:.3f},atrim=0:{dur:.3f},aresample=48000",
                    "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(padded_wav),
                ],
                timeout=60,
            )
            if proc.returncode != 0 or not padded_wav.is_file():
                shutil.copy2(raw_scene_wav, padded_wav)
        else:
            _write_silence_wav(padded_wav, dur)

        concat_inputs.append(padded_wav)
        sc["start_s"] = round(cursor, 2)
        sc["duration_s"] = dur
        sc["end_s"] = round(cursor + dur, 2)
        timeline_entries.append({"scene_id": sid, "start_s": round(cursor, 3), "spoken_s": spoken_s, "narration": narr})
        cursor += dur

    # Concatenate slots cleanly into assets/voice.wav
    voice_wav = assets_dir / "voice.wav"
    concat_txt = segs_dir / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in concat_inputs) + "\n", encoding="utf-8")
    ff = hidden_run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(voice_wav)],
        timeout=120,
    )
    if ff.returncode != 0 or not voice_wav.is_file():
        raise RuntimeError("voice slot concatenation failed: " + (ff.stderr or "")[-400:])

    max_chars = 18 if aspect == "9:16" else 28
    srt_text, cues = _build_aligned_srt_and_cues(timeline_entries, max_chars=max_chars)
    srt_path = assets_dir / "captions.srt"
    srt_path.write_text(srt_text, encoding="utf-8")

    return {
        "schema": "contentops.tts-sync/v1",
        "voice_wav": str(voice_wav),
        "srt_path": str(srt_path),
        "cues": cues,
        "voice_provider": sorted(providers_used)[0] if len(providers_used) == 1 else ",".join(sorted(providers_used)),
        "total_duration_s": round(cursor, 2),
        "synced_scenes": synced_scenes,
    }
