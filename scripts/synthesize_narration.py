#!/usr/bin/env python3
"""Synthesize narration through the MiniMax M Plan speech provider.

Supports:
1. Cloned-voice discovery (``--list-voices``) from MiniMax ``/v1/get_voice``.
2. Voice ID resolution: ``--voice`` -> ``MINIMAX_VOICE_ID`` env -> account DNA
   ``audio.voice.voice_id`` / ``voice_alias``. Never hardcodes an unverified ID.
3. Native ``POST /v1/t2a_v2`` with ``subtitle_enable: true``,
   ``subtitle_type: "word"``, ``<#0.4#>`` pause-tag passthrough, and durable
   ``word_timestamps.json`` output (millisecond word alignment).
4. Fail-fast policy: never falls back to Windows SAPI or ``edge-tts``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from process_utils import hidden_run  # noqa: E402

from contentops.media.audio import (  # noqa: E402
    NORMALISATION_TARGET_LUFS,
    NORMALISATION_TRUE_PEAK_DB,
    measure_audio,
    normalise_speech,
    technical_qc,
)
from contentops.media.billing_guard import BillingGuard  # noqa: E402
from contentops.media.contract import BillingBlocked, SpeechRequest  # noqa: E402
from contentops.media.credentials import (  # noqa: E402
    CredentialBindingError,
    resolve_credential,
)
from contentops.media.minimax_native_tts import (  # noqa: E402
    MINIMAX_CN_HOST,
    NativeTtsRefusal,
    build_t2a_payload,
    fetch_subtitle_words,
    host_is_documented_cn,
    send_t2a_once,
)
from contentops.media.minimax_speech import (  # noqa: E402
    MiniMaxMPlanProvider,
    receipt_to_dict,
    resolve_cli,
)
from contentops.media.minimax_voice_clone import MiniMaxVoiceCloneProvider  # noqa: E402
from contentops.media.transport import CLI_ENV_VAR  # noqa: E402

BASE_URL_ENV_VAR = "CONTENTOPS_MINIMAX_BASE_URL"
DEFAULT_MODEL = "speech-2.8-hd"


def _load_local_dotenv() -> None:
    """Populate missing env keys from repo-local ``.env`` without printing values."""
    env_path = ROOT / ".env"
    if not env_path.is_file():
        return
    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw in lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, val = stripped.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def resolve_base_url() -> str:
    override = os.environ.get(BASE_URL_ENV_VAR, "").strip()
    if override:
        return override
    cli = resolve_cli()
    if not cli:
        return ""
    result = hidden_run([cli, "config", "show", "--output", "json"], timeout=60)
    if result.returncode != 0:
        return ""
    try:
        return str(json.loads(result.stdout or "{}").get("base_url") or "")
    except json.JSONDecodeError:
        return ""


def build_guard(resolved) -> BillingGuard:
    """The gate authorises exactly the credential the transport will use."""
    return BillingGuard(base_url=resolve_base_url(), credential=resolved.key)


def list_available_cloned_voices(resolved, base_url: str) -> List[Dict[str, Any]]:
    """Query the current MiniMax cloned voice inventory via /v1/get_voice."""
    target_url = base_url or MINIMAX_CN_HOST
    provider = MiniMaxVoiceCloneProvider(credential=resolved, base_url=target_url)
    return provider.list_cloned_voices()


def resolve_voice_id(
    explicit_voice: Optional[str],
    *,
    account_slug: Optional[str] = None,
    cloned_voices: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Resolve voice ID: --voice -> MINIMAX_VOICE_ID -> account DNA config.

    Validates against ``cloned_voices`` when provided so an absent or stale ID
    fails fast with the live list of available voice IDs.
    """
    candidate = (explicit_voice or "").strip()
    if not candidate:
        candidate = os.environ.get("MINIMAX_VOICE_ID", "").strip()
    if not candidate and account_slug:
        dna_path = ROOT / "config" / "accounts" / f"{account_slug}.json"
        if dna_path.is_file():
            try:
                dna = json.loads(dna_path.read_text(encoding="utf-8"))
                voice_cfg = (dna.get("audio") or {}).get("voice") or {}
                candidate = str(
                    voice_cfg.get("voice_id") or voice_cfg.get("voice_alias") or ""
                ).strip()
            except (OSError, ValueError):
                candidate = ""

    available_ids = [
        str(item.get("voice_id") or item.get("id") or "").strip()
        for item in (cloned_voices or [])
        if str(item.get("voice_id") or item.get("id") or "").strip()
    ]
    if not candidate:
        hint = (
            f"Available cloned voice_id(s): {available_ids}"
            if available_ids
            else "No cloned voices found in MiniMax account."
        )
        raise RuntimeError(
            "No MiniMax voice_id configured (--voice, MINIMAX_VOICE_ID, or "
            f"account config audio.voice.voice_id). {hint}"
        )
    if cloned_voices is not None and available_ids and candidate not in available_ids:
        raise RuntimeError(
            f"Configured voice_id {candidate!r} is not in MiniMax cloned voice "
            f"inventory. Available cloned voice_id(s): {available_ids}"
        )
    return candidate


def synthesize_native_with_timestamps(
    *,
    text: str,
    voice_id: str,
    model: str,
    speed: float,
    out_dir: Path,
    resolved,
    guard: BillingGuard,
    base_url: str,
    word_timestamps_out: Optional[Path] = None,
    force: bool = False,
) -> Dict[str, Any]:
    """Synthesize via native POST /v1/t2a_v2 with word-level timestamps."""
    out_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(
        json.dumps(
            {"text": text, "voice": voice_id, "model": model, "speed": speed, "sub": "word"},
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()[:16]
    raw_path = (out_dir / f"narration-{digest}-raw.wav").resolve()
    normalized_path = (out_dir / f"narration-{digest}.wav").resolve()
    wt_path = (word_timestamps_out or (out_dir / "word_timestamps.json")).resolve()
    sidecar_path = (out_dir / f"narration-{digest}.native.json").resolve()

    if (
        not force
        and normalized_path.is_file()
        and wt_path.is_file()
        and sidecar_path.is_file()
    ):
        measured = measure_audio(normalized_path)
        tech = technical_qc(normalized_path, expected_sample_rate_hz=32000)
        if tech.get("approved"):
            cached = json.loads(sidecar_path.read_text(encoding="utf-8"))
            cached["reused_cached_asset"] = True
            cached["provider_request_made"] = False
            cached["word_timestamps_path"] = str(wt_path)
            cached["asset"]["duration_s"] = measured.duration_s
            return cached

    target_base = base_url if host_is_documented_cn(base_url) else MINIMAX_CN_HOST
    preflight = guard.authorize(modality="speech")
    payload = build_t2a_payload(
        text=text,
        voice_id=voice_id,
        model=model,
        speed=speed,
        sample_rate=32000,
        fmt="wav",
        channel=1,
        output_format="hex",
        stream=False,
        subtitle_enable=True,
        subtitle_type="word",
    )
    result = send_t2a_once(
        payload=payload,
        credential=resolved.key,
        base_url=target_base,
    )
    raw_path.write_bytes(result.audio_bytes)

    before = measure_audio(raw_path)
    norm = normalise_speech(raw_path, normalized_path)
    if not norm.get("ok"):
        raise RuntimeError(f"loudness normalisation failed: {norm.get('reason')}")
    after = measure_audio(normalized_path)
    tech = technical_qc(normalized_path, expected_sample_rate_hz=32000)

    words: List[Dict[str, Any]] = list(result.subtitles or [])
    if not words and result.subtitle_file:
        words = fetch_subtitle_words(result.subtitle_file)

    wt_payload = {
        "schema": "contentops.word-timestamps/v1",
        "provider": "minimax",
        "model": model,
        "voice_id": voice_id,
        "text": text,
        "audio_path": str(normalized_path),
        "duration_ms": int(round((after.duration_s or 0.0) * 1000)),
        "subtitle_file": result.subtitle_file,
        "words": words,
    }
    wt_path.parent.mkdir(parents=True, exist_ok=True)
    wt_path.write_text(json.dumps(wt_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    receipt_payload = {
        "schema": "contentops.minimax-native-narration/v1",
        "provider": "minimax",
        "transport": "native_http_t2a_v2",
        "model": model,
        "voice": voice_id,
        "subtitle_enable": True,
        "subtitle_type": "word",
        "trace_id": result.trace_id,
        "billing_guard_verdict": preflight.verdict,
        "billing_guard_reasons": list(preflight.reasons),
        "credential_class": resolved.credential_class,
        "credential_source": resolved.source,
        "word_timestamps_path": str(wt_path),
        "word_count": len(words),
        "usage_characters": result.usage_characters,
        "asset": {
            "raw_path": str(raw_path),
            "normalized_path": str(normalized_path),
            "duration_s": after.duration_s,
            "sample_rate_hz": after.sample_rate_hz,
            "channels": after.channels,
            "codec": after.codec,
            "peak_before_db": before.peak_db,
            "peak_after_db": after.peak_db,
            "loudness_before": before.integrated_lufs,
            "loudness_after": after.integrated_lufs,
            "target_lufs": NORMALISATION_TARGET_LUFS,
            "true_peak_ceiling_db": NORMALISATION_TRUE_PEAK_DB,
            "approved": bool(tech.get("approved")),
        },
        "technical_qc": tech,
        "reused_cached_asset": False,
        "provider_request_made": True,
        "fallback": {
            "used": False,
            "degraded": False,
            "policy": "explicit only; A silent swap to edge-tts is forbidden",
        },
        "human_review": "PENDING_FOUNDER_REVIEW",
        "production_ready": False,
    }
    sidecar_path.write_text(
        json.dumps(receipt_payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return receipt_payload


def recheck(asset: Path, *, language: str) -> int:
    """Re-run QC on an existing asset. No provider request, no quota consumed."""
    from contentops.media.asr_backcheck import backcheck_speech
    from contentops.media.lexicon import default_en_lexicon, default_zh_lexicon
    from contentops.media.minimax_speech import flatten_for_cli

    if not asset.is_file():
        print(f"[FAIL] no such asset: {asset}", file=sys.stderr)
        return 2

    lexicon = default_zh_lexicon() if language == "zh" else default_en_lexicon()
    text_path = ROOT / "projects/easel-review/script/narration.txt"
    expected = flatten_for_cli(lexicon.spoken_text(
        text_path.read_text(encoding="utf-8").strip()
    )) if text_path.is_file() else ""

    measured = measure_audio(asset)
    technical = technical_qc(asset, expected_sample_rate_hz=32000)
    semantic = (
        backcheck_speech(asset, expected).as_dict()
        if expected
        else {"status": "SKIPPED", "reason": "no reference text available"}
    )
    payload = {
        "asset": str(asset),
        "recheck_only": True,
        "provider_request_made": False,
        "measurements": measured.__dict__,
        "technical_qc": technical,
        "semantic_qc": semantic,
        "approved": bool(technical.get("approved")),
        "human_review": "PENDING_FOUNDER_REVIEW",
        "production_ready": False,
    }
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if payload["approved"] else 6


def main() -> int:
    _load_local_dotenv()
    parser = argparse.ArgumentParser(
        description="MiniMax M Plan narration (cloned voice + word timestamps)",
        epilog=(
            "credential: set MINIMAX_SUBSCRIPTION_KEY (preferred) or MINIMAX_API_KEY; "
            "if neither is set the official CLI config is read without printing the value. "
            "Only a Subscription Key class is accepted. "
            "on failure edge-tts is never substituted silently: A silent swap to edge-tts is forbidden; "
            "production_ready stays false and human_review stays PENDING_FOUNDER_REVIEW."
        ),
    )
    parser.add_argument("--text", help="display text to narrate (supports <#0.4#> pause tags)")
    parser.add_argument("--text-file", help="read display text from a file")
    parser.add_argument("--language", default="zh", choices=("zh", "en"))
    parser.add_argument("--voice", default=None, help="MiniMax voice ID (defaults to MINIMAX_VOICE_ID or account DNA)")
    parser.add_argument("--account", default=None, help="account slug to resolve voice_id from config/accounts/<slug>.json")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--speed", type=float, default=1.0)
    parser.add_argument("--out-dir", default=None,
                        help="where the audio and word_timestamps.json are written")
    parser.add_argument("--word-timestamps", default="",
                        help="optional explicit output path for word_timestamps.json")
    parser.add_argument("--receipt", default="", help="write the receipt JSON here")
    parser.add_argument("--native-t2a", action="store_true",
                        help="force native POST /v1/t2a_v2 with subtitle_enable=true & word timestamps")
    parser.add_argument("--list-voices", action="store_true",
                        help="list real cloned voices available on this MiniMax account and exit")
    parser.add_argument("--force", action="store_true",
                        help="regenerate even if a valid asset exists")
    parser.add_argument("--retry-reason", default=None,
                        help="named failure reason; required for attempt 2")
    parser.add_argument("--retry-from", default=None,
                        help="path to the durable attempt record of a FAILED "
                             "first attempt; required for attempt 2")
    parser.add_argument("--recheck", default="",
                        help="re-run technical and semantic QC on an existing "
                             "normalised asset; makes no provider request")
    parser.add_argument("--health", action="store_true",
                        help="report transport and billing state, generate nothing")
    args = parser.parse_args()
    if not args.out_dir:
        from contentops.paths import tmp_root

        args.out_dir = str(tmp_root() / "narration")

    if args.recheck:
        return recheck(Path(args.recheck), language=args.language)

    resolved = resolve_credential()
    base_url = resolve_base_url()
    guard = build_guard(resolved)

    if args.list_voices:
        try:
            voices = list_available_cloned_voices(resolved, base_url)
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({
                "status": "FAILED",
                "error": f"{type(exc).__name__}: {exc}",
            }, indent=2, ensure_ascii=False), file=sys.stderr)
            return 5
        print(json.dumps({
            "status": "OK",
            "count": len(voices),
            "voices": voices,
        }, indent=2, ensure_ascii=False))
        return 0

    # Test fixtures override CONTENTOPS_MINIMAX_CLI with fake_mmx_cli.py and test
    # the CLI attempt/retry state machine. Preserve that path when CLI override
    # is active and --native-t2a was not explicitly requested.
    cli_override_active = bool(os.environ.get(CLI_ENV_VAR, "").strip())
    use_native = bool(args.native_t2a) or (
        not args.health
        and not args.retry_from
        and not args.retry_reason
        and not cli_override_active
    )

    if args.health:
        provider = MiniMaxMPlanProvider(
            guard=guard,
            work_dir=Path(args.out_dir),
            cli=resolve_cli(),
            transport_credential=resolved,
        )
        health = provider.health()
        health["guard"] = {
            "verdict": guard.evaluate().verdict,
            "credential_class": resolved.credential_class,
            "credential_source": resolved.source,
        }
        print(json.dumps(health, indent=2, ensure_ascii=False))
        return 0 if health.get("reachable") else 2

    if not args.text and not args.text_file:
        parser.error("one of --text or --text-file is required")

    display_text = args.text
    if args.text_file:
        display_text = Path(args.text_file).read_text(encoding="utf-8").strip()

    if not shutil.which("ffmpeg"):
        print("[FAIL] ffmpeg is required for normalisation and QC", file=sys.stderr)
        return 3

    if use_native:
        try:
            cloned_voices = list_available_cloned_voices(resolved, base_url)
            voice_id = resolve_voice_id(
                args.voice,
                account_slug=args.account,
                cloned_voices=cloned_voices,
            )
            payload = synthesize_native_with_timestamps(
                text=display_text,
                voice_id=voice_id,
                model=args.model or DEFAULT_MODEL,
                speed=float(args.speed or 1.0),
                out_dir=Path(args.out_dir),
                resolved=resolved,
                guard=guard,
                base_url=base_url,
                word_timestamps_out=(
                    Path(args.word_timestamps) if args.word_timestamps else None
                ),
                force=args.force,
            )
        except BillingBlocked as blocked:
            print(json.dumps({
                "status": "BLOCKED",
                "verdict": blocked.verdict,
                "reasons": blocked.reasons,
                "generated": False,
            }, indent=2, ensure_ascii=False))
            return 4
        except NativeTtsRefusal as exc:
            print(f"[FAIL] MiniMax T2A refused: {exc}", file=sys.stderr)
            print(json.dumps({
                "status": "FAILED",
                "generated": False,
                "refusal": exc.structured(),
                "fallback_policy": "A silent swap to edge-tts is forbidden.",
            }, indent=2, ensure_ascii=False))
            return 5
        except Exception as exc:  # noqa: BLE001
            print(f"[FAIL] {type(exc).__name__}: {exc}", file=sys.stderr)
            print(json.dumps({
                "status": "FAILED",
                "generated": False,
                "error": str(exc),
                "fallback_policy": "A silent swap to edge-tts is forbidden.",
            }, indent=2, ensure_ascii=False))
            return 5

        print(json.dumps(payload, indent=2, ensure_ascii=False))
        if args.receipt:
            target = Path(args.receipt)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        if not payload["asset"].get("approved"):
            print("[FAIL] technical QC did not approve the asset", file=sys.stderr)
            return 6
        return 0

    provider = MiniMaxMPlanProvider(
        guard=guard,
        work_dir=Path(args.out_dir),
        cli=resolve_cli(),
        transport_credential=resolved,
    )
    request = SpeechRequest(
        display_text=display_text,
        language=args.language,
        voice=args.voice,
        model=args.model,
        speed=args.speed,
        force=args.force,
    )

    attempt = 2 if (args.retry_reason or args.retry_from) else 1
    retry_from = Path(args.retry_from) if args.retry_from else None
    try:
        outcome = provider.synthesize_speech(
            request,
            retry_reason=args.retry_reason,
            attempt=attempt,
            retry_from=retry_from,
        )
    except CredentialBindingError as unbound:
        print(
            json.dumps(
                {
                    "status": "BLOCKED",
                    "verdict": "CREDENTIAL_NOT_BOUND_TO_TRANSPORT",
                    "reasons": [str(unbound)],
                    "generated": False,
                },
                indent=2, ensure_ascii=False,
            )
        )
        return 7
    except BillingBlocked as blocked:
        print(
            json.dumps(
                {
                    "status": "BLOCKED",
                    "verdict": blocked.verdict,
                    "reasons": blocked.reasons,
                    "generated": False,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 4
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] {type(exc).__name__}: {exc}", file=sys.stderr)
        print(
            json.dumps(
                {
                    "status": "FAILED",
                    "generated": False,
                    "edge_tts_available": bool(shutil.which("edge-tts")),
                    "fallback_policy":
                        "explicit only. A silent swap to edge-tts is forbidden; "
                        "a deliberate fallback must set degraded=true, "
                        "provider=edge-tts and production_ready=false.",
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 5

    payload = receipt_to_dict(outcome.receipt)
    payload["asset"] = {
        "normalized_path": outcome.asset.normalized_path,
        "duration_s": outcome.asset.duration_s,
        "sample_rate_hz": outcome.asset.sample_rate_hz,
        "channels": outcome.asset.channels,
        "codec": outcome.asset.codec,
        "peak_before_db": outcome.asset.peak_before_db,
        "peak_after_db": outcome.asset.peak_after_db,
        "loudness_before": outcome.asset.loudness_before,
        "loudness_after": outcome.asset.loudness_after,
        "approved": outcome.asset.approved,
    }
    payload["reused_cached_asset"] = outcome.reused
    payload["provider_request_made"] = not outcome.reused
    payload["credential_binding"] = provider.credential_metadata()
    print(json.dumps(payload, indent=2, ensure_ascii=False))

    if args.receipt:
        target = Path(args.receipt)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    if not outcome.asset.approved:
        print("[FAIL] technical QC did not approve the asset", file=sys.stderr)
        return 6
    return 0


if __name__ == "__main__":
    sys.exit(main())
