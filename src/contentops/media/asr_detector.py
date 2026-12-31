"""Local ASR detector discovery and the explicit detector policy (Issue #550).

The M5 ASR backcheck is a *detector*: it never approves quality, and its
absence is never a pass. Until this module existed, an account-bound project
was refused outright when no detector was wired in, which made the official
production chain permanently fail at the gate. Instead:

* the pinned local whisper.cpp detector is used when its reviewed runtime and
  the project's reviewed narration exist (``asr_local``);
* otherwise an installed ``faster-whisper`` or ``whisper`` package is used,
  lazily and offline, when present on this host — either in the current
  interpreter or in an isolated interpreter named by
  ``CONTENTOPS_FASTER_WHISPER_PYTHON`` (the recommended host layout is a
  venv under ``D:/Toolchains/faster-whisper/venv``; the path is host
  configuration, never committed);
* otherwise the project's explicit detector policy decides. Policy ``auto``
  (the default) and ``not-run`` record a ``NOT_RUN`` backcheck receipt with
  ``manual_listening_required: true`` and never claim detector evidence;
  policy ``local`` refuses to proceed without an installed detector.

The policy is a plain string: ``asr_detector`` in the signed production
intent, or ``asr.detector`` in ``project.yaml``. It is configuration, not
authority: no policy can mark the detector as passed.
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

POLICIES = ("auto", "local", "not-run")
DEFAULT_POLICY = "auto"
INTENT_KEY = "asr_detector"
ENV_PYTHON = "CONTENTOPS_FASTER_WHISPER_PYTHON"
_PROBE_CACHE: Dict[str, Any] = {}


class DetectorPolicyError(ValueError):
    """The recorded detector policy is not one of the known values."""


def _normalize(value: Any, origin: str) -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str):
        raise DetectorPolicyError(f"{origin} must be a string")
    text = value.strip().casefold().replace("_", "-")
    if not text:
        return None
    if text not in POLICIES:
        raise DetectorPolicyError(
            f"{origin} must be one of {', '.join(POLICIES)}; got {value!r}")
    return text


def normalize_policy(value: Any, origin: str = "asr detector policy") -> Optional[str]:
    """Validate one recorded policy token; ``None`` stays ``None``."""
    return _normalize(value, origin)


def detector_policy(project: Path, intent: Optional[Mapping[str, Any]] = None, *,
                    config: Optional[Mapping[str, Any]] = None) -> str:
    """Resolve the explicit detector policy; the intent wins over project.yaml."""
    if intent is not None and isinstance(intent, Mapping):
        chosen = _normalize(intent.get(INTENT_KEY), f"{INTENT_KEY} in the production intent")
        if chosen is not None:
            return chosen
    data: Any = config
    if data is None:
        try:
            import yaml

            path = Path(project) / "project.yaml"
            data = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.is_file() else {}
        except Exception:  # noqa: BLE001 - unreadable config falls back to the default
            data = {}
    block = data.get("asr") if isinstance(data, Mapping) else None
    if isinstance(block, Mapping):
        chosen = _normalize(block.get("detector"), "asr.detector in project.yaml")
        if chosen is not None:
            return chosen
    return DEFAULT_POLICY


def _pinned_runtime_available(root: Path) -> Optional[Dict[str, Any]]:
    try:
        from contentops.media import asr_local

        runtime = asr_local.load_runtime(Path(root))
    except Exception:  # noqa: BLE001 - absence is data, not a crash
        return None
    return {"kind": "whisper.cpp-local", "version": asr_local.VERSION,
            "detail": "pinned reviewed whisper.cpp runtime"}


def _module_available(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError, AttributeError):
        return False


def _configured_python() -> Optional[Path]:
    raw = os.environ.get(ENV_PYTHON, "").strip()
    if not raw:
        return None
    try:
        path = Path(raw).expanduser()
        return path if path.is_file() else None
    except OSError:
        return None


def _configured_python_probe(path: Path) -> Optional[Dict[str, Any]]:
    """Import faster_whisper in the configured interpreter, once per path+mtime.

    The interpreter is host configuration: a clean checkout has no such path
    and the detector simply stays unavailable. This probe never installs,
    downloads or reaches the network.
    """
    try:
        key = f"{path.resolve()}:{path.stat().st_mtime_ns}"
    except OSError:
        return None
    cached = _PROBE_CACHE.get(key)
    if cached is not None:
        return dict(cached) if cached.get("ok") else None
    try:
        from process_utils import hidden_run
    except ImportError:
        return None
    try:
        proc = hidden_run(
            [str(path), "-c",
             "import importlib.metadata as m; import faster_whisper; "
             "print(m.version('faster-whisper'))"],
            check=False, timeout=60)
    except Exception:  # noqa: BLE001 - a probe failure is absence, not a crash
        _PROBE_CACHE[key] = {"ok": False}
        return None
    version = (proc.stdout or "").strip().splitlines()[-1].strip() if (proc.stdout or "").strip() else ""
    if proc.returncode != 0:
        _PROBE_CACHE[key] = {"ok": False}
        return None
    result = {"ok": True, "version": version or None,
              "python": str(path),
              "detail": "faster-whisper is importable in the configured interpreter "
                        f"({ENV_PYTHON})"}
    _PROBE_CACHE[key] = result
    return dict(result)


def probe_local_detector(root: Path) -> Dict[str, Any]:
    """Report whether this host can actually run a local ASR detector.

    Read-only: it verifies a pinned runtime's hashes or imports nothing. A
    missing detector is ``available: False`` with a reason, never an error.
    """
    pinned = _pinned_runtime_available(root)
    if pinned is not None:
        return {"available": True, **pinned}
    configured = _configured_python()
    if configured is not None:
        probed = _configured_python_probe(configured)
        if probed is not None:
            return {"available": True, "kind": "faster-whisper",
                    "version": probed.get("version"), "python": probed.get("python"),
                    "detail": probed.get("detail")}
    if _module_available("faster_whisper"):
        return {"available": True, "kind": "faster-whisper",
                "version": None, "detail": "faster-whisper package is importable"}
    if _module_available("whisper"):
        return {"available": True, "kind": "whisper",
                "version": None, "detail": "openai whisper package is importable"}
    detail = "no local ASR detector installed: pinned whisper.cpp runtime, " \
             "faster-whisper and whisper are all absent"
    if os.environ.get(ENV_PYTHON, "").strip() and configured is None:
        detail += f" ({ENV_PYTHON} does not name an existing interpreter)"
    return {"available": False, "kind": None, "version": None, "detail": detail}


class _Transcript:
    def __init__(self, text: str, model: Optional[str], capabilities: Dict[str, Any]):
        self.text = text
        self.model = model
        self.capabilities = capabilities


def _faster_whisper_transcriber():
    model_name = os.environ.get("CONTENTOPS_LOCAL_ASR_MODEL", "small")

    def transcribe(audio_path: Path):
        from faster_whisper import WhisperModel  # type: ignore

        model = WhisperModel(model_name, device="cpu", compute_type="int8")
        segments, _info = model.transcribe(str(audio_path))
        text = "".join(segment.text for segment in segments).strip()
        return _Transcript(text, f"faster-whisper:{model_name}",
                           {"text": True, "timestamps": True, "language": True})

    return transcribe


def _whisper_transcriber():
    model_name = os.environ.get("CONTENTOPS_LOCAL_ASR_MODEL", "small")

    def transcribe(audio_path: Path):
        import whisper  # type: ignore

        model = whisper.load_model(model_name)
        result = model.transcribe(str(audio_path))
        text = str(result.get("text") or "").strip()
        return _Transcript(text, f"whisper:{model_name}",
                           {"text": True, "timestamps": True, "language": True})

    return transcribe


def local_transcriber(project: Path, root: Path, script: Mapping[str, Any], account: str,
                      narration: Mapping[str, Any]) -> Optional[Callable[[Path], Any]]:
    """Return a detector callable for this host/project, or ``None``.

    The pinned whisper.cpp detector keeps its own reviewed-narration contract;
    if its prerequisites are absent its wrapper raises, which the backcheck
    records as SKIPPED (never a silent pass).
    """
    if _pinned_runtime_available(root) is not None:
        from contentops.media import asr_local

        def transcribe(audio_path: Path):
            return asr_local.transcribe(project, root, dict(script), account,
                                        narration_audio=Path(audio_path),
                                        narration=dict(narration))

        return transcribe
    configured = _configured_python()
    if configured is not None and _configured_python_probe(configured) is not None:
        return _configured_python_transcriber(configured)
    if _module_available("faster_whisper"):
        return _faster_whisper_transcriber()
    if _module_available("whisper"):
        return _whisper_transcriber()
    return None


_INLINE_TRANSCRIBE = (
    "import json, sys\n"
    "from faster_whisper import WhisperModel\n"
    "model = WhisperModel(sys.argv[1], device='cpu', compute_type='int8')\n"
    "segments, _info = model.transcribe(sys.argv[2])\n"
    "text = ''.join(segment.text for segment in segments).strip()\n"
    "print(json.dumps({'text': text}))\n"
)


def _configured_python_transcriber(python_path: Path):
    """Transcribe in the isolated faster-whisper interpreter (offline, local)."""
    model_name = os.environ.get("CONTENTOPS_LOCAL_ASR_MODEL", "small")

    def transcribe(audio_path: Path):
        from process_utils import hidden_run

        proc = hidden_run(
            [str(python_path), "-c", _INLINE_TRANSCRIBE, model_name, str(audio_path)],
            check=False, timeout=1800)
        if proc.returncode != 0:
            raise RuntimeError(
                "local faster-whisper transcription failed: "
                + (proc.stderr or proc.stdout or "").strip()[-400:])
        lines = [line for line in (proc.stdout or "").splitlines() if line.strip()]
        payload = json.loads(lines[-1]) if lines else {}
        text = str(payload.get("text") or "").strip()
        return _Transcript(text, f"faster-whisper:{model_name}",
                           {"text": True, "timestamps": False, "language": True})

    return transcribe
