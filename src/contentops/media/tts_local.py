"""Replaceable local non-paid TTS narration & WordBoundary-synced SRT builder.

Supports an explicit, swappable TTSProvider abstraction without binding the
production workflow to any single voice engine:
- ``EdgeTTSProvider`` (``edge-tts`` free neural voices + exact WordBoundary timing)
- ``WindowsSAPIProvider`` (``sapi`` / ``windows_sapi`` System.Speech local fallback)
- Extensible provider registry (``register_tts_provider``); paid cloud providers
  such as MiniMax remain separate and strictly blocked unless explicitly authorized.

Audio engineering guarantees:
- Separation of *display text* (SRT subtitles & on-screen captions) from
  *spoken text* processed via ``PronunciationLexicon``.
- Trimming leading/trailing TTS silence before tight scene padding (eliminating
  >0.5s dead air gaps at cuts).
- WordBoundary-aligned SRT subtitles when ``edge-tts`` emits boundaries, falling
  back cleanly to clause-weighted timing for offline SAPI.
- Honest provenance (`requested_provider`, `actual_provider`, `voice`, `fallback_reason`).
"""

from __future__ import annotations

import asyncio
import base64
import copy
import json
import os
import re
import shutil
import sys
import time
import wave
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

from contentops.media.lexicon import PronunciationLexicon, default_zh_lexicon
from contentops.workflow.editorial_draft import split_spoken_captions

_SCRIPTS_DIR = str(Path(__file__).resolve().parents[3] / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)
from process_utils import hidden_run  # noqa: E402

ACCOUNT_DEFAULT_VOICES: Mapping[str, tuple[str, str]] = {
    # (edge_tts_voice, edge_rate)
    "x-superplay-future-intelligence": ("zh-CN-YunyangNeural", "+5%"),
    "x-superplay-1024": ("zh-CN-YunxiNeural", "+7%"),
}
DEFAULT_EDGE_VOICE = ("zh-CN-YunyangNeural", "+5%")


class TTSError(RuntimeError):
    """Raised when a requested TTS provider fails or cannot be used safely."""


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


def _measure_leading_silence_s(audio_path: Path, *, threshold_db: float = -48.0) -> float:
    """Measure leading silence at t=0 via ffmpeg silencedetect so timestamps stay synced after trim."""
    proc = hidden_run(
        [
            "ffmpeg", "-i", str(audio_path),
            "-af", f"silencedetect=n={threshold_db}dB:d=0.03",
            "-f", "null", "-",
        ],
        timeout=60,
    )
    text = proc.stderr or ""
    lines = text.splitlines()
    started_at_zero = False
    for line in lines:
        if "silence_start:" in line:
            try:
                val = float(line.split("silence_start:")[1].strip().split()[0])
                started_at_zero = val <= 0.04
            except (ValueError, IndexError):
                started_at_zero = False
        elif started_at_zero and "silence_end:" in line:
            try:
                end_val = float(line.split("silence_end:")[1].strip().split()[0])
                return max(0.0, round(end_val, 3))
            except (ValueError, IndexError):
                return 0.0
    return 0.0


def _clean_trim_normalize_wav(src_audio: Path, out_wav: Path, *, target_lufs: float = -16.0) -> float:
    """Trim leading/trailing silence, normalize speech to -16 LUFS stereo 48kHz PCM; returns trimmed lead seconds."""
    lead_sil = _measure_leading_silence_s(src_audio)
    af = (
        "silenceremove=start_periods=1:start_threshold=-48dB:detection=peak,"
        "areverse,silenceremove=start_periods=1:start_threshold=-48dB:detection=peak,areverse,"
        f"loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=7,aresample=48000"
    )
    ff = hidden_run(
        ["ffmpeg", "-y", "-i", str(src_audio), "-af", af, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)],
        timeout=60,
    )
    if ff.returncode != 0 or not out_wav.is_file() or out_wav.stat().st_size < 1024:
        ff2 = hidden_run(
            ["ffmpeg", "-y", "-i", str(src_audio), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)],
            timeout=60,
        )
        if ff2.returncode != 0 or not out_wav.is_file():
            raise TTSError(f"ffmpeg failed normalizing TTS segment: {(ff2.stderr or '')[-300:]}")
        return 0.0
    return lead_sil


def _find_edge_tts_python() -> Optional[Path]:
    """Locate a Python interpreter in this environment that can import ``edge_tts``."""
    candidates: List[Path] = [Path(sys.executable)]
    exe_cli = shutil.which("edge-tts")
    if exe_cli:
        cli_dir = Path(exe_cli).resolve().parent
        candidates.extend([cli_dir.parent / "python.exe", cli_dir / "python.exe"])
    local_py313 = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Python" / "Python313" / "python.exe"
    if local_py313.is_file():
        candidates.append(local_py313)
    py_launcher = shutil.which("py")
    if py_launcher:
        p = hidden_run([py_launcher, "-3", "-c", "import sys; print(sys.executable)"], timeout=15)
        if p.returncode == 0 and (p.stdout or "").strip():
            candidates.append(Path(p.stdout.strip().splitlines()[-1]))
    seen: set[str] = set()
    for cand in candidates:
        key = str(cand).lower()
        if key in seen or not cand.is_file():
            continue
        seen.add(key)
        probe = hidden_run([str(cand), "-c", "import edge_tts"], timeout=15)
        if probe.returncode == 0:
            return cand
    return None


class TTSProvider(ABC):
    """Abstract swappable narration provider interface."""

    name: str

    @abstractmethod
    def synthesize(
        self,
        spoken_text: str,
        out_wav: Path,
        *,
        voice: Optional[str] = None,
        rate: int = 1,
        rate_str: Optional[str] = None,
        display_text: str = "",
    ) -> Dict[str, Any]:
        """Synthesize spoken audio into ``out_wav`` (48kHz stereo PCM WAV) and return metadata."""


class EdgeTTSProvider(TTSProvider):
    """Free neural Microsoft Edge online TTS with exact WordBoundary timestamps."""

    name = "edge-tts"

    def __init__(self, python_exe: Optional[Path] = None) -> None:
        self._python_exe = python_exe

    def _run_inline(self, text: str, mp3_path: Path, voice: str, rate_arg: str) -> List[Dict[str, Any]]:
        try:
            import edge_tts  # type: ignore

            events: List[Dict[str, Any]] = []

            async def _synth() -> None:
                comm = edge_tts.Communicate(text, voice, rate=rate_arg, boundary="WordBoundary")
                with mp3_path.open("wb") as fh:
                    async for msg in comm.stream():
                        mtype = msg.get("type")
                        if mtype == "audio":
                            fh.write(msg["data"])
                        elif mtype in ("WordBoundary", "SentenceBoundary"):
                            events.append({
                                "t": round(float(msg.get("offset") or 0) / 1e7, 3),
                                "d": round(float(msg.get("duration") or 0) / 1e7, 3),
                                "w": str(msg.get("text") or ""),
                            })

            asyncio.run(_synth())
            return events
        except ImportError:
            py = self._python_exe or _find_edge_tts_python()
            if py is None:
                raise TTSError("edge_tts Python package not found on host; install edge-tts or select sapi") from None
            self._python_exe = py
            helper = (
                "import asyncio, edge_tts, json, sys\n"
                "txt_path, mp3_path, voice, rate_arg, wb_path = sys.argv[1:6]\n"
                "text = open(txt_path, 'r', encoding='utf-8').read()\n"
                "async def run():\n"
                "    c = edge_tts.Communicate(text, voice, rate=rate_arg, boundary='WordBoundary')\n"
                "    wb = []\n"
                "    with open(mp3_path, 'wb') as f:\n"
                "        async for m in c.stream():\n"
                "            if m['type'] == 'audio': f.write(m['data'])\n"
                "            elif m['type'] in ('WordBoundary', 'SentenceBoundary'):\n"
                "                wb.append({'t': round(m['offset']/1e7, 3), 'd': round(m['duration']/1e7, 3), 'w': m['text']})\n"
                "    with open(wb_path, 'w', encoding='utf-8') as wf: json.dump(wb, wf, ensure_ascii=False)\n"
                "asyncio.run(run())\n"
            )
            txt_tmp = mp3_path.with_suffix(".edge.txt")
            wb_path = mp3_path.with_suffix(".wb.json")
            txt_tmp.write_text(text, encoding="utf-8")
            try:
                proc = hidden_run(
                    [str(py), "-c", helper, str(txt_tmp), str(mp3_path), voice, rate_arg, str(wb_path)],
                    timeout=90,
                )
                if proc.returncode != 0 or not mp3_path.is_file() or mp3_path.stat().st_size < 512:
                    raise TTSError(f"edge-tts subprocess failed (exit {proc.returncode}): {(proc.stderr or '')[-300:]}")
                return json.loads(wb_path.read_text(encoding="utf-8")) if wb_path.is_file() else []
            finally:
                txt_tmp.unlink(missing_ok=True)
                wb_path.unlink(missing_ok=True)

    def synthesize(
        self,
        spoken_text: str,
        out_wav: Path,
        *,
        voice: Optional[str] = None,
        rate: int = 1,
        rate_str: Optional[str] = None,
        display_text: str = "",
    ) -> Dict[str, Any]:
        out_wav = Path(out_wav).resolve()
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        cleaned = re.sub(r"\s+", " ", str(spoken_text or "")).strip()
        if not cleaned:
            _write_silence_wav(out_wav, 2.5)
            return {"provider": "silence_empty_text", "voice": "", "duration_s": 2.5, "word_boundaries": [], "ok": True}

        chosen_voice = voice or DEFAULT_EDGE_VOICE[0]
        if rate_str is None:
            pct = max(-25, min(35, int(rate) * 5))
            rate_str = f"{pct:+d}%"
        mp3_tmp = out_wav.with_suffix(".edge.mp3")
        raw_wb: List[Dict[str, Any]] = []
        last_err: Optional[Exception] = None
        for attempt in range(2):
            mp3_tmp.unlink(missing_ok=True)
            try:
                raw_wb = self._run_inline(cleaned, mp3_tmp, chosen_voice, rate_str)
                if mp3_tmp.is_file() and mp3_tmp.stat().st_size > 512:
                    last_err = None
                    break
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                if attempt == 0:
                    time.sleep(0.5)
        if last_err is not None or not mp3_tmp.is_file():
            mp3_tmp.unlink(missing_ok=True)
            raise TTSError(f"edge-tts failed for voice={chosen_voice}: {last_err}")

        try:
            lead_trimmed_s = _clean_trim_normalize_wav(mp3_tmp, out_wav)
        finally:
            mp3_tmp.unlink(missing_ok=True)
        dur = read_wav_duration_s(out_wav)
        shifted_wb = []
        for ev in raw_wb:
            t0 = max(0.0, round(float(ev["t"]) - lead_trimmed_s, 3))
            d0 = max(0.05, round(float(ev.get("d") or 0.15), 3))
            if t0 < dur:
                shifted_wb.append({"t": t0, "d": min(d0, round(dur - t0, 3)), "w": str(ev.get("w") or "")})
        return {
            "provider": f"edge-tts:{chosen_voice}",
            "voice": chosen_voice,
            "duration_s": dur,
            "word_boundaries": shifted_wb,
            "ok": True,
        }


class WindowsSAPIProvider(TTSProvider):
    """Windows native System.Speech SAPI offline fallback provider."""

    name = "windows_sapi"

    def synthesize(
        self,
        spoken_text: str,
        out_wav: Path,
        *,
        voice: Optional[str] = None,
        rate: int = 1,
        rate_str: Optional[str] = None,
        display_text: str = "",
    ) -> Dict[str, Any]:
        res = synth_sapi_wav(spoken_text, out_wav, rate=rate, voice=voice)
        res["word_boundaries"] = []
        return res


_CUSTOM_PROVIDERS: Dict[str, Callable[[], TTSProvider]] = {}


def register_tts_provider(name: str, factory: Callable[[], TTSProvider]) -> None:
    """Register an additional non-paid local/custom TTSProvider implementation."""
    _CUSTOM_PROVIDERS[str(name).strip().lower()] = factory


def resolve_tts_provider(provider: str = "edge-tts") -> TTSProvider:
    norm = str(provider or "edge-tts").strip().lower()
    if norm in _CUSTOM_PROVIDERS:
        return _CUSTOM_PROVIDERS[norm]()
    if norm in ("edge-tts", "edge_tts", "edge", "auto"):
        return EdgeTTSProvider()
    if norm in ("sapi", "windows_sapi", "windows-sapi"):
        return WindowsSAPIProvider()
    if norm == "minimax":
        raise TTSError("MINIMAX_BLOCKED_IN_LOCAL_SYNTH: MiniMax TTS requires separate ADR-014/BillingGuard path")
    raise TTSError(f"UNKNOWN_TTS_PROVIDER: {provider!r}")


def synth_sapi_wav(text: str, out_wav: Path, *, rate: int = 1, voice: Optional[str] = None) -> Dict[str, Any]:
    """Synthesize spoken Chinese/English text cleanly using Windows SAPI via EncodedCommand."""
    out_wav = Path(out_wav).resolve()
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    raw_wav = out_wav.with_suffix(".raw.wav")
    txt_file = out_wav.with_suffix(".txt")
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    if not cleaned:
        _write_silence_wav(out_wav, 2.5)
        return {"provider": "silence_empty_text", "voice": "", "duration_s": 2.5, "ok": True}

    txt_file.write_text(cleaned, encoding="utf-8")
    voice_select = (
        f"$s.SelectVoice('{str(voice).replace(chr(39), chr(39)*2)}')"
        if voice
        else "$zh = $s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'zh*' } | Select-Object -First 1\nif ($zh) { $s.SelectVoice($zh.VoiceInfo.Name) }"
    )
    ps_script = (
        "Add-Type -AssemblyName System.Speech\n"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer\n"
        f"{voice_select}\n"
        f"$s.Rate = {max(-4, min(6, int(rate)))}\n"
        f"$s.SetOutputToWaveFile('{str(raw_wav).replace(chr(39), chr(39)*2)}')\n"
        f"$txt = [System.IO.File]::ReadAllText('{str(txt_file).replace(chr(39), chr(39)*2)}', [System.Text.Encoding]::UTF8)\n"
        "$s.Speak($txt)\n"
        "$s.Dispose()\n"
    )
    encoded = base64.b64encode(ps_script.encode("utf-16le")).decode("ascii")
    ok = False
    voice_name = f"windows_sapi:{voice}" if voice else "windows_sapi"
    try:
        for attempt in range(2):
            raw_wav.unlink(missing_ok=True)
            proc = hidden_run(["powershell", "-NoProfile", "-EncodedCommand", encoded], timeout=60)
            if proc.returncode == 0 and raw_wav.is_file() and raw_wav.stat().st_size > 1024:
                _clean_trim_normalize_wav(raw_wav, out_wav)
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
        return {"provider": voice_name, "voice": voice or "zh-CN-SAPI", "duration_s": read_wav_duration_s(out_wav), "ok": True}

    fallback_dur = max(3.0, round(len(cleaned) / 4.2 + 0.5, 2))
    _write_silence_wav(out_wav, fallback_dur)
    return {"provider": "silence_diagnostic", "voice": "", "duration_s": fallback_dur, "ok": False}


def _fmt_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    h = ms_total // 3_600_000
    m = (ms_total % 3_600_000) // 60_000
    s = (ms_total % 60_000) // 1000
    ms = ms_total % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _chunks_aligned_to_boundaries(
    chunks: Sequence[str],
    spoken_dur: float,
    boundaries: Sequence[Mapping[str, Any]],
) -> List[tuple[str, float, float]]:
    """Map display SRT caption chunks monotonically onto real TTS WordBoundary intervals."""
    if not chunks:
        return []
    if not boundaries:
        weights = [max(2, len(c)) for c in chunks]
        total_w = float(sum(weights))
        cur = 0.0
        out: List[tuple[str, float, float]] = []
        for chunk, w in zip(chunks, weights):
            seg_d = max(0.35, round(spoken_dur * (w / total_w), 3))
            out.append((chunk, round(cur, 3), seg_d))
            cur += seg_d
        return out

    # Build monotonic boundary anchors by token character weight over the active spoken window
    wb_list = [
        {"t": float(ev.get("t") or 0.0), "d": max(0.05, float(ev.get("d") or 0.15)), "w": str(ev.get("w") or "")}
        for ev in boundaries
    ]
    speech_start = max(0.0, wb_list[0]["t"])
    speech_end = max(speech_start + 0.5, min(spoken_dur, wb_list[-1]["t"] + wb_list[-1]["d"]))
    wb_weights = [max(1, len(ev["w"].strip())) for ev in wb_list]
    total_wb_chars = float(sum(wb_weights))

    # Precompute cumulative speech fraction -> time piecewise linear interpolation over real WordBoundary timestamps
    anchors: List[tuple[float, float]] = [(0.0, speech_start)]
    cum = 0.0
    for ev, wt in zip(wb_list, wb_weights):
        cum += wt
        frac = cum / total_wb_chars
        anchors.append((frac, min(speech_end, round(ev["t"] + ev["d"], 3))))

    def _interp_time(frac: float) -> float:
        if frac <= 0.0:
            return anchors[0][1]
        if frac >= 1.0:
            return anchors[-1][1]
        for j in range(1, len(anchors)):
            f0, t0 = anchors[j - 1]
            f1, t1 = anchors[j]
            if frac <= f1 and f1 > f0:
                ratio = (frac - f0) / (f1 - f0)
                return round(t0 + ratio * (t1 - t0), 3)
        return speech_end

    chunk_weights = [max(1, len(re.sub(r"\s+", "", c))) for c in chunks]
    total_cw = float(sum(chunk_weights))
    out = []
    cum_cw = 0.0
    prev_end = speech_start
    for idx, (chunk, wt) in enumerate(zip(chunks, chunk_weights)):
        cum_cw += wt
        t_start = prev_end if idx > 0 else speech_start
        t_end = speech_end if idx == len(chunks) - 1 else max(t_start + 0.35, _interp_time(cum_cw / total_cw))
        t_end = min(speech_end, round(t_end, 3))
        if t_end <= t_start:
            t_end = round(t_start + 0.35, 3)
        out.append((chunk, round(t_start, 3), round(t_end - t_start, 3)))
        prev_end = t_end
    return out


def _build_aligned_srt_and_cues(
    timeline_entries: Sequence[Mapping[str, Any]],
    *,
    max_chars: int = 18,
) -> tuple[str, List[Dict[str, Any]]]:
    srt_lines: List[str] = []
    cues: List[Dict[str, Any]] = []
    idx = 1
    for entry in timeline_entries:
        slot_start_s = float(entry["start_s"])
        lead_s = float(entry.get("lead_pad_s") or 0.08)
        spoken_dur = max(0.6, float(entry["spoken_s"]))
        boundaries = list(entry.get("word_boundaries") or [])
        text = str(entry.get("narration") or "").strip()
        if not text:
            continue
        chunks = split_spoken_captions(text, max_chars=max_chars)
        if not chunks:
            continue
        spans = _chunks_aligned_to_boundaries(chunks, spoken_dur, boundaries)
        for chunk, rel_t, seg_d in spans:
            cur = round(slot_start_s + lead_s + rel_t, 3)
            seg_end = round(cur + seg_d, 3)
            srt_lines.append(f"{idx}\n{_fmt_srt_time(cur)} --> {_fmt_srt_time(seg_end)}\n{chunk}\n")
            cues.append({
                "word": chunk,
                "t": cur,
                "d": seg_d,
                "scene_id": entry.get("scene_id"),
            })
            idx += 1
    return "\n".join(srt_lines).strip() + "\n", cues


def synth_director_narration(
    scenes: Sequence[Mapping[str, Any]],
    *,
    out_dir: Path,
    aspect: str = "9:16",
    account_slug: str = "",
    provider: str = "auto",
    voice: Optional[str] = None,
    rate: int = 1,
    lead_pad_s: float = 0.08,
    tail_pad_s: float = 0.22,
    lexicon: Optional[PronunciationLexicon] = None,
) -> Dict[str, Any]:
    """Synthesize per-scene voiceover, apply PronunciationLexicon, sync durations & SRT cues."""
    out_dir = Path(out_dir).resolve()
    assets_dir = out_dir / "assets"
    segs_dir = assets_dir / "voice_scenes"
    segs_dir.mkdir(parents=True, exist_ok=True)

    lex = lexicon or default_zh_lexicon()
    req_provider = str(provider or "auto").strip().lower()
    active_provider = resolve_tts_provider("edge-tts" if req_provider == "auto" else req_provider)
    acc_voice, acc_rate = ACCOUNT_DEFAULT_VOICES.get(account_slug, DEFAULT_EDGE_VOICE)
    explicit_edge_voice = voice if (voice and re.match(r"^[a-z]{2,3}-[A-Z]{2}-.+Neural$", str(voice).strip())) else None
    chosen_voice = explicit_edge_voice if isinstance(active_provider, EdgeTTSProvider) else voice
    if chosen_voice is None and isinstance(active_provider, EdgeTTSProvider):
        chosen_voice = acc_voice
    rate_arg = acc_rate if isinstance(active_provider, EdgeTTSProvider) and explicit_edge_voice is None else None

    synced_scenes = copy.deepcopy(list(scenes))
    providers_used = set()
    timeline_entries: List[Dict[str, Any]] = []
    concat_inputs: List[Path] = []
    fallback_reason: Optional[str] = None
    lexicon_notes: List[Dict[str, str]] = []
    cursor = 0.0

    for i, sc in enumerate(synced_scenes, start=1):
        sid = str(sc.get("scene_id") or f"s{i:02d}")
        display_narr = re.sub(r"\s+", " ", str(sc.get("narration") or "")).strip()
        if not display_narr:
            fallback_parts = [str(sc.get("headline") or "").strip(), str(sc.get("subtext") or "").strip()]
            display_narr = re.sub(r"\s+", " ", "。".join(p for p in fallback_parts if p)).strip()
        spoken_narr = lex.spoken_text(display_narr) if display_narr else ""
        if spoken_narr != display_narr:
            lexicon_notes.append({"scene_id": sid, "display": display_narr, "spoken": spoken_narr})

        raw_scene_wav = segs_dir / f"{sid}_speech.wav"
        word_boundaries: List[Dict[str, Any]] = []
        if spoken_narr:
            try:
                res = active_provider.synthesize(
                    spoken_narr,
                    raw_scene_wav,
                    voice=chosen_voice,
                    rate=rate,
                    rate_str=rate_arg,
                    display_text=display_narr,
                )
            except TTSError as exc:
                if req_provider != "auto":
                    raise
                fallback_reason = f"{active_provider.name} unavailable ({exc}); explicit auto-fallback to windows_sapi"
                active_provider = WindowsSAPIProvider()
                chosen_voice = None
                res = active_provider.synthesize(spoken_narr, raw_scene_wav, rate=rate, display_text=display_narr)
            spoken_s = float(res["duration_s"])
            word_boundaries = list(res.get("word_boundaries") or [])
            providers_used.add(str(res["provider"]))
        else:
            spoken_s = 0.0
            _write_silence_wav(raw_scene_wav, 0.5)
            providers_used.add("no_narration")

        min_dur = float(sc.get("duration_s") or 3.5)
        dur = round(min(30.0, max(min_dur, spoken_s + lead_pad_s + tail_pad_s if spoken_narr else min_dur)), 2)
        padded_wav = segs_dir / f"{sid}_slot.wav"
        pad_tail = max(0.05, round(dur - lead_pad_s - spoken_s, 3)) if spoken_narr else dur

        if spoken_narr:
            proc = hidden_run(
                [
                    "ffmpeg", "-y", "-i", str(raw_scene_wav),
                    "-af", (
                        f"adelay={int(round(lead_pad_s * 1000))}|{int(round(lead_pad_s * 1000))},"
                        f"apad=pad_dur={pad_tail:.3f},atrim=0:{dur:.3f},aresample=48000"
                    ),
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
        timeline_entries.append({
            "scene_id": sid,
            "start_s": round(cursor, 3),
            "lead_pad_s": lead_pad_s,
            "spoken_s": spoken_s,
            "narration": display_narr,
            "word_boundaries": word_boundaries,
        })
        cursor += dur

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

    actual_prov = sorted(providers_used)[0] if len(providers_used) == 1 else ",".join(sorted(providers_used))
    return {
        "schema": "contentops.tts-sync/v2",
        "requested_provider": req_provider,
        "actual_provider": active_provider.name,
        "voice_provider": actual_prov,
        "voice": chosen_voice or "",
        "fallback_reason": fallback_reason,
        "requires_human_review": True,
        "lexicon_version": lex.version,
        "lexicon_applied_count": len(lexicon_notes),
        "voice_wav": str(voice_wav),
        "srt_path": str(srt_path),
        "cues": cues,
        "total_duration_s": round(cursor, 2),
        "synced_scenes": synced_scenes,
    }
