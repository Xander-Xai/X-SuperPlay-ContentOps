"""One explicitly reviewed local whisper.cpp detector; never downloads or uploads.

The operator supplies a pinned, inventoried install and their exact authorized
narration. This adapter is not a recognizer, a provider switch or a voice judge.
Retained ASR helpers call it; the legacy M5 ASR stage is retired. Tests can
inject process responses; those
results carry TEST_ONLY instead of real detector authority.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import wave
from array import array
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from contentops.media.media_paths import checked_asset_path
from contentops.workflow.m5_pronunciation import digest, text_digest
from contentops.workflow.m5_subtitles_stage import validate_timings
from contentops.easel.path_safety import is_linklike

VERSION = "1.9.6"
SOURCE_REVISION = "96ec4d9823e9d0211944172da35f9f29134af990"
MODEL_NAME = "ggml-small.bin"  # multilingual, not .en
MODEL_SHA256 = "1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b"
MANIFEST = ".runtime/local-asr/runtime.json"
SCHEMA = "contentops.local-whisper-runtime/v1"
SCOPE = "LOCAL_ASR_DETECTOR_ONLY"
INPUT = "assets/voice/reviewed-input.wav"
INPUT_RECEIPT = "receipts/reviewed-narration.json"
NARRATION = "assets/voice/narration.wav"
NARRATION_RECEIPT = "receipts/narration.json"
BACKCHECK_RECEIPT = "receipts/asr-backcheck.json"
SHA_RE = re.compile(r"[0-9a-f]{64}\Z")
MAX_SECONDS = 600  # current account production is shorter; avoid unbounded local jobs


class LocalAsrBlocked(ValueError):
    """A missing or unverified prerequisite, not a successful detection."""


def _require(ok: Any, code: str) -> None:
    if not ok:
        raise LocalAsrBlocked(code)


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as reader:
        for chunk in iter(lambda: reader.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _current_name_date(by: Any, at: Any) -> bool:
    try:
        stamp = datetime.fromisoformat(str(at).replace("Z", "+00:00"))
        return bool(isinstance(by, str) and by.strip() and stamp.tzinfo is not None
                    and stamp <= datetime.now(timezone.utc))
    except (TypeError, ValueError):
        return False


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        _require(isinstance(data, dict), "LOCAL_ASR_RECORD_INVALID")
        return data
    except (OSError, ValueError, UnicodeError):
        raise LocalAsrBlocked("LOCAL_ASR_RECORD_INVALID") from None


def _local(project: Path, label: str) -> Path:
    try:
        return checked_asset_path("project://" + label, repo_root=project, project_root=project)
    except (OSError, ValueError, TypeError):
        raise LocalAsrBlocked("LOCAL_ASR_PROJECT_INPUT_MISSING_OR_UNSAFE") from None


@dataclass(frozen=True)
class Runtime:
    root: Path
    binary: Path
    model: Path
    ffmpeg: Path
    authority: dict


def load_runtime(root: Path) -> Runtime:
    """Verify actual bytes before any executable is invoked. No runtime discovery by name."""
    try:
        path = checked_asset_path(MANIFEST, repo_root=root)
        raw = path.read_bytes()
        doc = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, TypeError, UnicodeError):
        raise LocalAsrBlocked("LOCAL_ASR_RUNTIME_REQUIRED: install and review the pinned local detector") from None
    _require(isinstance(doc, dict) and doc.get("schema") == SCHEMA and
             doc.get("version") == VERSION and doc.get("source_revision") == SOURCE_REVISION and
             doc.get("license") == "MIT" and doc.get("offline_only") is True and
             _current_name_date(doc.get("reviewed_by"), doc.get("reviewed_at")),
             "LOCAL_ASR_RUNTIME_REVIEW_REQUIRED")
    home = path.parent
    # A directory of reviewed executable/dependency bytes: an unexpected DLL
    # next to the selected executable must not become an implicit extension.
    binary_name = "whisper-cli.exe" if os.name == "nt" else "whisper-cli"
    files = doc.get("bin_sha256")
    _require(isinstance(files, dict) and binary_name in files and len(files) <= 64,
             "LOCAL_ASR_RUNTIME_INVENTORY_REQUIRED")
    folder = home / "bin"
    _require(folder.is_dir() and not is_linklike(folder), "LOCAL_ASR_RUNTIME_PATH_UNSAFE")
    try:
        actual = {p.name for p in folder.iterdir()}
        _require(actual == set(files), "LOCAL_ASR_RUNTIME_INVENTORY_CHANGED")
        for name, fingerprint in files.items():
            _require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_.+-]+", name) and
                     name not in {".", ".."} and isinstance(fingerprint, str) and SHA_RE.fullmatch(fingerprint),
                     "LOCAL_ASR_RUNTIME_INVENTORY_INVALID")
            candidate = checked_asset_path(f".runtime/local-asr/bin/{name}", repo_root=root)
            _require(sha(candidate) == fingerprint, "LOCAL_ASR_RUNTIME_BINARY_CHANGED")
        model = checked_asset_path(f".runtime/local-asr/{MODEL_NAME}", repo_root=root)
        _require(doc.get("model_sha256") == MODEL_SHA256 and sha(model) == MODEL_SHA256,
                 "LOCAL_ASR_MODEL_CHANGED")
        binary = folder / binary_name
        # Existing local encoder is a shared runtime dependency, not another
        # bundled ffmpeg. Bind the resolved binary's bytes to the owner's review.
        found = shutil.which("ffmpeg")
        _require(bool(found), "LOCAL_ASR_FFMPEG_REQUIRED")
        ffmpeg = Path(found).resolve(strict=True)
        ff_hash = doc.get("ffmpeg_sha256")
        _require(ffmpeg.is_file() and isinstance(ff_hash, str) and SHA_RE.fullmatch(ff_hash)
                 and sha(ffmpeg) == ff_hash, "LOCAL_ASR_FFMPEG_CHANGED")
        _require(path.read_bytes() == raw, "LOCAL_ASR_RUNTIME_REVIEW_CHANGED")
    except LocalAsrBlocked:
        raise
    except (OSError, ValueError, TypeError):
        raise LocalAsrBlocked("LOCAL_ASR_RUNTIME_FILES_MISSING_OR_UNSAFE") from None
    authority = {"version": VERSION, "source_revision": SOURCE_REVISION, "model": MODEL_NAME,
                 "model_sha256": MODEL_SHA256, "binary_sha256": files[binary_name],
                 "ffmpeg_sha256": ff_hash, "inventory_sha256": digest(files),
                 "runtime_review_sha256": hashlib.sha256(raw).hexdigest()}
    return Runtime(path.parent, binary, model, ffmpeg, authority)


def _wave_info(path: Path, *, normalized: bool = False) -> dict:
    """Read actual local WAV header and (normalized mode) actual nonempty PCM.

    Signal presence is not speech detection. Near-silence/DC is not accepted
    as independent ASR evidence, and a noise track still requires listening.
    """
    try:
        with wave.open(str(path), "rb") as wav:
            rate, frames, channels, width = (wav.getframerate(), wav.getnframes(),
                                            wav.getnchannels(), wav.getsampwidth())
            _require(wav.getcomptype() == "NONE" and channels in (1, 2) and width in (2, 3, 4)
                     and 8000 <= rate <= 192000 and 0 < frames <= MAX_SECONDS * rate,
                     "LOCAL_ASR_AUDIO_FORMAT_UNSUPPORTED")
            if normalized:
                _require((rate, channels, width) == (16000, 1, 2), "LOCAL_ASR_NORMALIZATION_INVALID")
                count, active = 0, 0
                while data := wav.readframes(1600):
                    _require(len(data) % 2 == 0, "LOCAL_ASR_AUDIO_TRUNCATED")
                    samples = array("h", data)
                    if __import__("sys").byteorder != "little":
                        samples.byteswap()
                    count += len(samples)
                    if samples and max(samples) - min(samples) > 64:
                        active += len(samples)
                _require(count == frames and active >= min(1600, frames),
                         "LOCAL_ASR_AUDIO_EMPTY_OR_NEAR_SILENT")
            # A claimed header does not prove all frames exist; conversion below
            # decodes the entire approved original with -xerror before inference.
            return {"duration_s": frames / rate, "sample_rate": rate, "frames": frames,
                    "channels": channels, "sample_width": width}
    except LocalAsrBlocked:
        raise
    except (OSError, EOFError, wave.Error, ValueError, OverflowError):
        raise LocalAsrBlocked("LOCAL_ASR_AUDIO_FORMAT_UNSUPPORTED") from None


def source_review_material(project: Path, script: dict, account: str, *, audio: Path, receipt: Path) -> dict:
    """Read-only unsigned material for the existing narration review flow.

    No source type/rights or reviewer is invented. The operator must select
    those facts and authorize actual local analysis and work use themselves.
    """
    source, record = _local(project, INPUT), _local(project, INPUT_RECEIPT)
    _require(audio.resolve() == source.resolve() and receipt.resolve() == record.resolve() and account,
             "LOCAL_ASR_SOURCE_NOT_CANONICAL")
    data = _read(record)
    duration = _wave_info(source)["duration_s"]
    validate_timings(script, {"lines":data.get("lines"),"duration_s":duration},
                     blocked_error=LocalAsrBlocked, require_ids=True)
    return {"scope":SCOPE,"account_slug":account,"track_role":"DUB_NARRATION","language":None,
            "source_type":None,"rights_basis":None,"rights_evidence":None,"rights_evidence_sha256":None,
            "local_analysis":False,"work_use":False,
            "reviewer":None,"reviewed_at":None,"audio_sha256":sha(source),"text_sha256":text_digest(script),
            "timings_sha256":digest(data.get("lines"))}


def source_authority(project: Path, script: dict, account: str, *,
                     source: Path | None = None, receipt: Path | None = None) -> dict:
    """Review the explicitly permitted original; do not infer voice rights from a provider.

    Use the existing reviewed-narration receipt. This is an owner's attestation,
    not a newly generated approval or external licence verification.
    """
    canonical_audio, canonical_receipt = _local(project, INPUT), _local(project, INPUT_RECEIPT)
    _require(source is None or source.resolve() == canonical_audio.resolve(), "LOCAL_ASR_SOURCE_NOT_CANONICAL")
    _require(receipt is None or receipt.resolve() == canonical_receipt.resolve(), "LOCAL_ASR_SOURCE_RECEIPT_NOT_CANONICAL")
    raw_receipt = canonical_receipt.read_bytes()
    try:
        data = json.loads(raw_receipt.decode("utf-8"))
        _require(isinstance(data, dict), "LOCAL_ASR_SOURCE_RECEIPT_INVALID")
    except (ValueError, UnicodeError):
        raise LocalAsrBlocked("LOCAL_ASR_SOURCE_RECEIPT_INVALID") from None
    approval = data.get("local_asr_authorization")
    _require(isinstance(approval, dict) and approval.get("scope") == SCOPE and
             approval.get("account_slug") == account and approval.get("local_analysis") is True and
             approval.get("work_use") is True and approval.get("track_role") == "DUB_NARRATION" and approval.get("language") in {"zh", "en"} and
             approval.get("source_type") in {"OWNER_ORIGINAL_NARRATION", "AUTHORIZED_NARRATOR", "AUTHORIZED_SYNTHESIZED_NARRATION"} and
             isinstance(approval.get("rights_basis"), str) and approval["rights_basis"].strip() and
             _current_name_date(approval.get("reviewer"), approval.get("reviewed_at")),
             "LOCAL_ASR_SOURCE_RIGHTS_REQUIRED: named exact source permission and local analysis consent")
    # Third-party/narration-provider permission must point to actual local
    # evidence (e.g. named narrator consent or licence record). Do not read
    # unrelated private text or claim that a generic software licence covers it.
    rights_evidence_sha = None
    if approval["source_type"] != "OWNER_ORIGINAL_NARRATION":
        label = approval.get("rights_evidence")
        _require(isinstance(label,str) and label.startswith("project://"), "LOCAL_ASR_NARRATOR_RIGHTS_EVIDENCE_REQUIRED")
        rights = _local(project, label.removeprefix("project://"))
        _require(rights not in (canonical_audio,canonical_receipt) and rights.stat().st_size>0,
                 "LOCAL_ASR_NARRATOR_RIGHTS_EVIDENCE_REQUIRED")
        rights_evidence_sha = sha(rights)
        _require(approval.get("rights_evidence_sha256") == rights_evidence_sha,
                 "LOCAL_ASR_NARRATOR_RIGHTS_EVIDENCE_CHANGED")
    audio_hash = sha(canonical_audio)
    expected = text_digest(script)
    original = _wave_info(canonical_audio)
    _require(data.get("sha256") == audio_hash and data.get("text_sha256") == expected and
             approval.get("audio_sha256") == audio_hash and approval.get("text_sha256") == expected and
             approval.get("timings_sha256") == digest(data.get("lines")),
             "LOCAL_ASR_SOURCE_AUTHORIZATION_STALE")
    validate_timings(script, {"lines": data.get("lines"), "duration_s": original["duration_s"]},
                     blocked_error=LocalAsrBlocked, require_ids=True)
    _require(canonical_receipt.read_bytes() == raw_receipt and sha(canonical_audio) == audio_hash, "LOCAL_ASR_SOURCE_CHANGED")
    return {"source_receipt_sha256": hashlib.sha256(raw_receipt).hexdigest(), "audio_sha256": audio_hash,
            "expected_sha256": expected, "timings_sha256": digest(data.get("lines")),
            "authorization_sha256": digest(approval), "language": approval["language"],
            "source_type": approval["source_type"], "rights_evidence_sha256": rights_evidence_sha,
            "duration_s": original["duration_s"]}


def require_preflight(project: Path, root: Path, script: dict, account: str,
                      provider: str | None, audio: Path | None, receipt: Path | None) -> dict:
    if not account:
        return {}
    _require(provider == "existing", "ONLINE_ASR_BLOCKED: LOCAL_ASR_EXISTING_NARRATION_REQUIRED; no automatic voice generation")
    runtime = load_runtime(root)
    _require(audio is not None and receipt is not None, "LOCAL_ASR_AUTHORIZED_EXISTING_NARRATION_REQUIRED")
    authority = source_authority(project, script, account, source=audio, receipt=receipt)
    return {"runtime": runtime.authority, "source": authority}


@dataclass
class Transcription:
    text: str
    model: str
    segments: list[dict]
    capabilities: dict
    evidence: dict


def parse_output(payload: dict, *, language: str, duration_s: float, model: Path) -> tuple[str, list[dict]]:
    """The pinned CLI JSON contract, with real ordered millisecond intervals."""
    params = payload.get("params") or {}
    result = payload.get("result") or {}
    model_info = payload.get("model") or {}
    _require(isinstance(params, dict) and params.get("translate") is False and params.get("language") == language
             and isinstance(params.get("model"), str) and Path(params["model"]).resolve() == model.resolve()
             and isinstance(result, dict) and result.get("language") == language and isinstance(model_info, dict)
             and model_info.get("multilingual") is True and model_info.get("type") == "small",
             "LOCAL_ASR_OUTPUT_WRONG_MODEL_LANGUAGE_OR_TRANSLATION")
    rows = payload.get("transcription")
    _require(isinstance(rows, list) and 0 < len(rows) <= 5000, "LOCAL_ASR_OUTPUT_EMPTY")
    segments, last = [], 0
    for row in rows:
        offsets = row.get("offsets") if isinstance(row, dict) else None
        content = row.get("text") if isinstance(row, dict) else None
        _require(isinstance(offsets, dict) and isinstance(content, str), "LOCAL_ASR_OUTPUT_TIMESTAMPS_REQUIRED")
        start, end = offsets.get("from"), offsets.get("to")
        _require(type(start) is int and type(end) is int and start >= last and end > start
                 and end <= round(duration_s * 1000) + 250, "LOCAL_ASR_OUTPUT_TIMESTAMPS_INVALID")
        last = end
        # Blank/non-speech markers cannot manufacture a transcript.
        content = content.strip()
        if not content or not any(c.isalnum() for c in content) or re.fullmatch(r"\[[^\]]+\]|\([^)]*\)", content):
            continue
        _require(len(content) <= 10000, "LOCAL_ASR_OUTPUT_OVERSIZED")
        segments.append({"start_ms": start, "end_ms": end, "text": content})
    _require(bool(segments), "LOCAL_ASR_OUTPUT_EMPTY")
    return " ".join(row["text"] for row in segments), segments


def _env(work: Path, runtime: Runtime) -> dict:
    # No provider credentials, proxies, loader injection or model-download env.
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "COMSPEC", "LANG", "LC_ALL") if k in os.environ}
    env.update({"PATH": str(runtime.binary.parent), "HOME": str(work), "TMP": str(work),
                "TEMP": str(work), "TMPDIR": str(work)})
    return env


def transcribe(project: Path, root: Path, script: dict, account: str, *,
               narration_audio: Path, narration: dict, run: Callable | None = None) -> Transcription:
    """Execute only the local reviewed detector on actual source-equivalent bytes.

    The expected script never enters process arguments/environment/input files.
    Temporary normalized audio and recognizer JSON are private and removed by
    the context manager; only bounded identity/diagnostic evidence is retained.
    """
    from process_utils import hidden_run
    runner = run or hidden_run
    runtime = load_runtime(root)
    source = source_authority(project, script, account)
    audio = _local(project, NARRATION)
    _require(narration_audio.resolve() == audio.resolve() and narration.get("voice_provider") == "existing"
             and narration.get("sha256") == source["audio_sha256"] == sha(audio)
             and narration.get("text_sha256") == source["expected_sha256"]
             and digest(narration.get("lines")) == source["timings_sha256"],
             "LOCAL_ASR_CURRENT_NARRATION_CHANGED")
    from contentops.workflow.m5_transaction import _dir
    work_base = _dir(project, Path("work") / "local-asr")
    with tempfile.TemporaryDirectory(prefix="detect-", dir=work_base) as temp:
        work = Path(temp)
        env = _env(work, runtime)
        # Check the installed binary's actual CLI version, not its filename.
        ver = runner([str(runtime.binary), "--version"], cwd=work, env=env,
                     capture_output=True, text=True, encoding="utf-8", timeout=20)
        _require(ver.returncode == 0 and re.search(r"whisper\.cpp version:\s*" + re.escape(VERSION) + r"(?:\s|$)",
                 str(ver.stdout or "")), "LOCAL_ASR_RUNTIME_VERSION_MISMATCH")
        # Snapshot exact authorized local audio before conversion; no URLs or
        # protocols, no attached streams, no generated sound or source rewrite.
        snapshot = work / "source.wav"
        shutil.copyfile(audio, snapshot)
        _require(sha(snapshot) == source["audio_sha256"] and sha(audio) == source["audio_sha256"],
                 "LOCAL_ASR_SOURCE_CHANGED")
        normalized = work / "normalized.wav"
        conversion = runner([str(runtime.ffmpeg), "-nostdin", "-v", "error", "-xerror",
            "-protocol_whitelist", "file,pipe", "-f", "wav", "-i", str(snapshot), "-map", "0:a:0",
            "-vn", "-sn", "-dn", "-map_metadata", "-1", "-map_chapters", "-1", "-ac", "1",
            "-ar", "16000", "-c:a", "pcm_s16le", "-f", "wav", str(normalized)],
            cwd=work, env=env, capture_output=True, timeout=120)
        _require(conversion.returncode == 0 and normalized.is_file() and not is_linklike(normalized),
                 "LOCAL_ASR_NORMALIZATION_FAILED")
        info = _wave_info(normalized, normalized=True)
        _require(abs(info["duration_s"] - source["duration_s"]) <= .05, "LOCAL_ASR_NORMALIZATION_DURATION_CHANGED")
        normalized_hash = sha(normalized)
        stem = work / "result"
        # Pin native source language; no prompt, no translation, no network,
        # no unrelated tool paths or customizable CLI flags.
        result = runner([str(runtime.binary), "-m", str(runtime.model), "-f", str(normalized),
                         "-l", source["language"], "-t", "4", "-ng", "-np", "-oj", "-of", str(stem)],
                        cwd=work, env=env, capture_output=True, timeout=900)
        output = stem.with_suffix(".json")
        _require(result.returncode == 0 and output.is_file() and not is_linklike(output)
                 and 0 < output.stat().st_size <= 8 * 1024 * 1024, "LOCAL_ASR_NO_NEW_RESULT")
        text, segments = parse_output(_read(output), language=source["language"], duration_s=info["duration_s"], model=runtime.model)
        _require(sha(normalized) == normalized_hash and sha(audio) == source["audio_sha256"]
                 and sha(snapshot) == source["audio_sha256"] and source_authority(project, script, account) == source
                 and load_runtime(root).authority == runtime.authority,
                 "LOCAL_ASR_INPUT_OR_RUNTIME_CHANGED")
        return Transcription(text, MODEL_NAME, segments, {"text": True, "timestamps": True,
            "language": True, "phoneme_detection": False, "voice_quality": False},
            {"execution": "LOCAL_DETECTOR_EXECUTED" if run is None else "TEST_ONLY", "network_called": False,
             "runtime": runtime.authority, "source": source, "normalized_sha256": normalized_hash,
             "duration_s": info["duration_s"], "output_sha256": sha(output),
             "transcript_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
             "segments_sha256": digest(segments)})


def _valid_cue_findings(script: dict, timings: list[dict], receipt: dict) -> bool:
    findings = receipt.get("cue_findings")
    issues = receipt.get("issues")
    if not isinstance(findings, list) or len(findings) != len(timings) or not isinstance(issues, list) or any(
            not isinstance(issue,str) or not issue.strip() for issue in issues):
        return False
    statuses = {"NO_CUE_TRANSCRIPT", "AMBIGUOUS_CROSS_CUE", "POSSIBLE_CUE_WORD_OR_ORDER_MISMATCH", "TEXT_TIMING_PLAUSIBLE"}
    for line, timing, finding in zip(script["lines"],timings,findings):
        if not isinstance(finding,dict): return False
        start=round(timing["start"]*1000); end=start+round(timing["duration"]*1000)
        if (finding.get("line_id") != line["id"] or finding.get("start_ms") != start or finding.get("end_ms") != end
                or finding.get("status") not in statuses or any(type(finding.get(k)) not in (int,float) or not math.isfinite(finding[k])
                    or not 0 <= finding[k] <= 1 for k in ("coverage","ordered_similarity"))):
            return False
        if finding["status"]=="TEXT_TIMING_PLAUSIBLE" and (finding["coverage"] < .85 or finding["ordered_similarity"] < .85):
            return False
    concern = any(finding["status"] != "TEXT_TIMING_PLAUSIBLE" for finding in findings)
    return (not concern and not issues) if receipt.get("status")=="NO_PROBLEM_DETECTED" else bool(concern or issues)


def current_authority(project: Path, script: dict, account: str) -> dict:
    """Re-read the exact source, imported narration and actual detector receipt.

    Runtime does not have to remain installed to review already produced local
    work; the recorded runtime inventory and its actual execution are bound
    to the current audio. Changing an input/receipt revokes approval.
    """
    source = source_authority(project, script, account)
    audio, npath, rpath = (_local(project, name) for name in (NARRATION, NARRATION_RECEIPT, BACKCHECK_RECEIPT))
    try:
        nraw, rraw = npath.read_bytes(), rpath.read_bytes()
        narration, receipt = json.loads(nraw.decode("utf-8")), json.loads(rraw.decode("utf-8"))
        _require(isinstance(narration,dict) and isinstance(receipt,dict), "CURRENT_LOCAL_ASR_REQUIRED")
    except (OSError, ValueError, UnicodeError):
        raise LocalAsrBlocked("CURRENT_LOCAL_ASR_REQUIRED") from None
    nsha, receipt_raw_sha = hashlib.sha256(nraw).hexdigest(), hashlib.sha256(rraw).hexdigest()
    detector = receipt.get("local_detector") or {}
    evidence = detector.get("runtime") or {}
    _require(narration.get("voice_provider") == "existing" and sha(audio) == source["audio_sha256"] == narration.get("sha256")
             and narration.get("text_sha256") == source["expected_sha256"]
             and digest(narration.get("lines")) == source["timings_sha256"]
             and receipt.get("audio_sha256") == source["audio_sha256"]
             and receipt.get("expected_sha256") == source["expected_sha256"]
             and receipt.get("narration_receipt_sha256") == nsha
             and receipt.get("schema") == "contentops.asr-backcheck/v1" and receipt.get("provider") == "whisper.cpp-local"
             and receipt.get("model") == MODEL_NAME and receipt.get("role") == "DETECTOR_ONLY"
             and receipt.get("audio") == "project://"+NARRATION and receipt.get("audio_bytes") == audio.stat().st_size
             and receipt.get("can_approve_quality") is False and receipt.get("manual_listening_required") is True
             and receipt.get("production_ready") is False and receipt.get("publish_authorized") is False
             and receipt.get("account_bound") is True and receipt.get("detector_execution") == "LOCAL_DETECTOR_EXECUTED"
             and receipt.get("status") in {"NO_PROBLEM_DETECTED", "DETECTED_PROBLEM"}
             and receipt.get("network_called") is False and receipt.get("blocks_human_review") is False
             and detector.get("execution") == "LOCAL_DETECTOR_EXECUTED" and detector.get("source") == source
             and detector.get("network_called") is False and type(detector.get("duration_s")) in (int,float)
             and math.isfinite(detector["duration_s"]) and abs(detector["duration_s"]-source["duration_s"]) <= .05
             and evidence.get("version") == VERSION and evidence.get("source_revision") == SOURCE_REVISION
             and evidence.get("model") == MODEL_NAME and evidence.get("model_sha256") == MODEL_SHA256
             and all((receipt.get("capabilities") or {}).get(k) is True for k in ("text","timestamps","language"))
             and all((receipt.get("capabilities") or {}).get(k) is False for k in ("phoneme_detection","voice_quality"))
             and type(receipt.get("coverage")) in (int,float) and math.isfinite(receipt["coverage"]) and 0<=receipt["coverage"]<=1
             and _valid_cue_findings(script,narration["lines"],receipt)
             and all(isinstance(evidence.get(key), str) and SHA_RE.fullmatch(evidence[key])
                     for key in ("binary_sha256", "inventory_sha256", "ffmpeg_sha256", "runtime_review_sha256"))
             and all(isinstance(detector.get(key), str) and SHA_RE.fullmatch(detector[key]) for key in
                     ("normalized_sha256", "output_sha256", "transcript_sha256", "segments_sha256")),
             "CURRENT_LOCAL_ASR_REQUIRED")
    _require(sha(rpath) == receipt_raw_sha and sha(npath) == nsha, "CURRENT_LOCAL_ASR_REQUIRED")
    return {"state": "CURRENT", "receipt_sha256": receipt_raw_sha, "narration_receipt_sha256": nsha,
            "status": receipt["status"], "source": source, "runtime": evidence}
