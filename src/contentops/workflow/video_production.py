"""Unified v2 HyperFrames master-chain producer (ADR-031).

One business-layer entry for producing a video episode on the single master
chain: pre-release human gates, a work/ staging candidate that passes the
master-chain QC on its exact bytes, a project transaction lock around the only
``final/`` promotion, canonical ``qc_video`` + native visual QC + pending
human-review package, and the unified ``receipts/produce-video.json`` receipt.

Nothing here grants production readiness or publication: every receipt keeps
``production_ready: false`` and ``publish_authorized: false`` until a named
human signs ``receipts/human-review.json`` against the exact bytes.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from contentops.media.hyperframes_runtime import (
    DEFAULT_REPO_ROOT as REPO_ROOT,
    VERSION as ENGINE_VERSION,
)
from contentops.media.master_chain_profile import (
    assert_master_chain_backend,
    load_master_chain_profile,
    profile_sha256,
)
from contentops.workflow import video_v2_compose as _compose
from contentops.workflow.produce_receipt import PRODUCE_SCHEMA

ENGINE = "hyperframes"
GATES_SCHEMA = "contentops.v2-prerelease-gates/v1"
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_SCRIPTS_DIR = Path(__file__).resolve().parents[3] / "scripts"
#: The measured storyboard is a transaction-scoped build product written under
#: ``work/``. Writing it to ``script/`` after copy approval made the reviewed
#: copy fingerprint go STALE (#585); ``script/`` stays read-only after approval.
STORYBOARD_PATH = "work/v2-storyboard.json"


class VideoProductionError(RuntimeError):
    """A blocked unified video production; nothing was promoted or approved."""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _atomic_json(path: Path, data: dict) -> None:
    """Atomic JSON write via the shared transaction helper (ST-5)."""
    from contentops.workflow.m5_transaction import (  # noqa: PLC0415
        _atomic_json as transaction_atomic_json,
    )
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    transaction_atomic_json(path, data)


_write_json = _atomic_json


def _read_json_or_none(path: Path) -> dict | None:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _rel(path: Path, project: Path) -> str:
    path = Path(path)
    try:
        return path.resolve().relative_to(Path(project).resolve()).as_posix()
    except (OSError, ValueError):
        return path.name


def _scripts_on_path() -> None:
    if str(_SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS_DIR))


def _hidden_run(argv, **kwargs):
    _scripts_on_path()
    from process_utils import hidden_run  # noqa: E402
    return hidden_run(argv, **kwargs)


def _python_executable() -> str:
    _scripts_on_path()
    from process_utils import python_executable  # noqa: E402
    return python_executable()


def _file_sha256(path: Path) -> str | None:
    path = Path(path)
    return _sha256(path) if path.is_file() else None


def _run_qc(project: Path, target: str = "") -> dict:
    _scripts_on_path()
    import qc_video  # noqa: E402
    return qc_video.qc(project, target)


def _run_visual_qc(project: Path, target: str = "") -> dict:
    _scripts_on_path()
    import qc_visual  # noqa: E402
    return qc_visual.qc_visual(project, target)


def _has_audio(video: Path) -> bool:
    proc = _hidden_run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
         "stream=codec_type", "-of", "csv=p=0", str(video)],
        timeout=60,
    )
    return "audio" in (proc.stdout or "")


# ---------------------------------------------------------------------------
# pre-release gates
# ---------------------------------------------------------------------------

def evaluate_v2_prerelease_gates(project: Path, repo_root: Path, *,
                                 intent: dict | None = None) -> dict:
    """Evaluate the pre-render human gates for the unified v2 chain.

    Checks (all fail closed, none printed with secrets or host-private paths):

    - ``project.yaml`` declares an ``account_slug`` whose DNA exists in
      ``<repo_root>/config/accounts/<slug>.json``;
    - ``receipts/production-intent.json`` (or ``intent`` when supplied) is
      **required** (``PRODUCTION_INTENT_REQUIRED`` when missing/empty) and has
      ``avatar_intro``/``avatar_outro`` == ``"no"`` (H3 bookends are retired:
      ``AVATAR_BOOKENDS_RETIRED``), an account consistent with ``project.yaml``
      and a v2-supported narration mode (``minimax-clone``, ``external-audio``
      or unset);
    - ``script/master.md`` exists and is non-empty; ``script/script.json`` has
      lines and carries no cue-level ``pronunciation`` override (the retired M5
      human-listening review path is gone, so v2 fails closed with
      ``V2_PRONUNCIATION_UNSUPPORTED`` instead of silently ignoring it);
    - ``preresearch.check`` reports APPROVED;
    - creator grill is CONFIRMED when required (router/brief-driven projects,
      the same condition ``copy_review.status`` applies);
    - ``copy_review.require_approved`` passes for the current fingerprint.
    """
    project = Path(project)
    repo_root = Path(repo_root)
    checks: list[dict] = []
    failures: list[dict] = []
    dna: dict | None = None

    def add(check_id: str, ok: bool, detail: str, code: str | None = None) -> None:
        checks.append({"id": check_id, "ok": bool(ok), "detail": detail})
        if not ok:
            failures.append({"code": code or check_id, "detail": detail})

    slug = _project_account_slug(project)
    if not slug:
        add("account", False, "project.yaml declares no account_slug",
            "ACCOUNT_SLUG_MISSING")
    else:
        dna_doc = _read_json_or_none(repo_root / "config" / "accounts" / f"{slug}.json")
        if dna_doc is None:
            add("account", False,
                f"config/accounts/{slug}.json is missing or unreadable",
                "ACCOUNT_DNA_MISSING")
        else:
            dna = dna_doc
            add("account", True, f"account_slug={slug} DNA loaded")

    intent_doc = (intent if isinstance(intent, dict) else
                  _read_json_or_none(project / "receipts" / "production-intent.json"))
    if isinstance(intent_doc, dict) and intent_doc:
        intent_slug = str(intent_doc.get("account_slug")
                          or intent_doc.get("account") or "").strip()
        add("intent_account", not (intent_slug and slug and intent_slug != slug),
            f"intent account_slug={intent_slug or 'unset'} vs project "
            f"{slug or 'unset'}", "ACCOUNT_SLUG_MISMATCH")
        intro = str(intent_doc.get("avatar_intro") or "no").strip().lower()
        outro = str(intent_doc.get("avatar_outro") or "no").strip().lower()
        add("intent_avatar_bookends", intro == "no" and outro == "no",
            f"avatar_intro={intro}, avatar_outro={outro}",
            "AVATAR_BOOKENDS_RETIRED")
        narration_value = str(intent_doc.get("narration") or "").strip()
        add("intent_narration",
            narration_value in ("", "minimax-clone", "external-audio"),
            f"narration={narration_value or 'unset'}",
            "NARRATION_MODE_UNSUPPORTED")
    else:
        add("intent", False,
            "receipts/production-intent.json is required before formal production",
            "PRODUCTION_INTENT_REQUIRED")

    master = project / "script" / "master.md"
    master_ok = master.is_file() and master.stat().st_size > 0
    add("master_copy", master_ok,
        "script/master.md present and non-empty" if master_ok else
        "script/master.md is missing or empty", "MASTER_COPY_MISSING")
    script_doc = _read_json_or_none(project / "script" / "script.json")
    lines = script_doc.get("lines") if isinstance(script_doc, dict) else None
    lines_ok = isinstance(lines, list) and len(lines) > 0
    add("script_lines", lines_ok,
        "script/script.json has lines" if lines_ok else
        "script/script.json is missing or has no lines", "SCRIPT_LINES_MISSING")
    pronunciation_cues = []
    for row in (lines if isinstance(lines, list) else []):
        if not isinstance(row, dict):
            continue
        value = row.get("pronunciation")
        if value is None or value == [] or value == "" or value == {}:
            continue
        pronunciation_cues.append(str(row.get("id") or "?"))
    if pronunciation_cues:
        add("pronunciation_support", False,
            "cue-level pronunciation overrides were declared on line(s) "
            + ", ".join(pronunciation_cues)
            + "; they require the retired M5 human-listening review path, so "
            "the unified v2 chain refuses rather than silently ignoring them",
            "V2_PRONUNCIATION_UNSUPPORTED")
    else:
        add("pronunciation_support", True, "no cue-level pronunciation overrides")

    from contentops.workflow import copy_review, creator_grill, preresearch  # noqa: PLC0415

    # Each gate is queried independently and any exception becomes a failed
    # check (SP-7): a corrupt or non-UTF-8 artifact must yield a gate report,
    # never a raw traceback that skips the remaining checks.
    try:
        research = preresearch.check(project)
        research_ok = bool(research.get("ok")) and research.get("state") == "APPROVED"
        research_detail = (f"state={research.get('state')} "
                           f"detail={research.get('detail', '')}")
    except Exception as exc:  # noqa: BLE001 - gate errors fail closed
        research_ok = False
        research_detail = f"gate error: {type(exc).__name__}"
    add("precopy_research", research_ok, research_detail,
        "PRECOPY_RESEARCH_REQUIRED")

    try:
        brief_driven: bool | None = bool(copy_review.is_brief_driven(project))
    except Exception as exc:  # noqa: BLE001 - gate errors fail closed
        brief_driven = None
        add("creator_grill", False, f"gate error: {type(exc).__name__}",
            "CREATOR_GRILL_REQUIRED")
    if brief_driven is False:
        checks.append({"id": "creator_grill", "ok": True,
                       "detail": "not required (no router brief)"})
    elif brief_driven is True:
        try:
            grill = creator_grill.check_creator_grill(
                project, research_project=project)
            add("creator_grill", bool(grill.get("ok")),
                f"status={grill.get('status')} blockers="
                + "; ".join(grill.get("blockers") or []), "CREATOR_GRILL_REQUIRED")
        except Exception as exc:  # noqa: BLE001 - gate errors fail closed
            add("creator_grill", False, f"gate error: {type(exc).__name__}",
                "CREATOR_GRILL_REQUIRED")
    try:
        gate = copy_review.require_approved(project)
        add("copy_review", True, f"state={gate.get('state')}")
    except copy_review.CopyReviewRequired as exc:
        add("copy_review", False, str(exc), "COPY_REVIEW_REQUIRED")
    except Exception as exc:  # noqa: BLE001 - gate errors fail closed
        add("copy_review", False, f"gate error: {type(exc).__name__}",
            "COPY_REVIEW_REQUIRED")

    return {
        "schema": GATES_SCHEMA,
        "ok": not failures,
        "failures": failures,
        "checks": checks,
        "account_slug": slug or None,
        "account_dna": dna,
        "project": project.name,
        "checked_at": _now(),
        "production_ready": False,
        "publish_authorized": False,
    }


def write_cli_receipt(project: Path, payload: dict) -> Path:
    """Atomically write the CLI receipt ``receipts/render-v2-cli.json`` (ST-2).

    Public seam for ``scripts/render_video_v2.py`` so the CLI never reaches
    into a private atomic-write helper.
    """
    path = Path(project) / "receipts" / "render-v2-cli.json"
    _atomic_json(path, payload)
    return path


def _project_account_slug(project: Path) -> str:
    """The account slug declared by ``project.yaml`` (scalar-scan fallback)."""
    path = project / "project.yaml"
    if not path.is_file():
        return ""
    text = path.read_text(encoding="utf-8", errors="replace")
    try:
        import yaml  # type: ignore

        document = yaml.safe_load(text)
        if isinstance(document, dict):
            return str(document.get("account_slug")
                       or document.get("account_id") or "").strip()
    except Exception:  # noqa: BLE001 - fall back to the scalar line scan
        pass
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(("account_slug:", "account_id:")):
            return stripped.split(":", 1)[1].strip().strip("'\"")
    return ""


# ---------------------------------------------------------------------------
# producer
# ---------------------------------------------------------------------------

def _validated_slug(slug: str) -> str:
    """Only a plain file stem may name final/preview outputs (SP-1/ST-1).

    Reuses the transaction's ``_safe_slug`` contract so a slug can never carry
    a path separator, drive colon, traversal segment or absolute path into
    ``final/`` or ``work/v2-preview/``.
    """
    from contentops.workflow.m5_transaction import (  # noqa: PLC0415
        VideoTransactionError, _safe_slug,
    )
    try:
        return _safe_slug(slug)
    except VideoTransactionError:
        raise VideoProductionError(
            "V2_SLUG_INVALID: slug must be a plain file stem "
            "(no separators, drive colons or path traversal)") from None


def _default_compose(project: Path, *, slug: str, output: Path, preview: bool,
                     **kwargs) -> dict:
    """Default composition seam: the staging-only v2 candidate on work/.

    Uses the same candidate-preparation interface as
    :func:`contentops.workflow.video_v2_compose.compose_project_v2`; only this
    producer promotes the candidate into ``final/`` and writes
    ``receipts/compose-v2.json``.
    """
    receipt = _compose.compose_project_v2(
        project, slug=slug, output=Path(output),
        script_path=kwargs.get("script_path"), assets_dir=kwargs.get("assets_dir"),
        narration_audio=kwargs.get("narration_audio"),
        narration_fn=kwargs.get("narration_fn"), asr_fn=kwargs.get("asr_fn"),
        bgm_audio=kwargs.get("bgm_audio"), workers=int(kwargs.get("workers", 2)),
        quality=str(kwargs.get("quality", "looks")),
        allow_short_for_smoke=bool(kwargs.get("allow_short_for_smoke", False)),
    )
    compose_receipt = {key: value for key, value in receipt.items()
                       if key not in ("storyboard", "plan")}
    return {
        "candidate": Path(output),
        "compose_receipt": compose_receipt,
        "storyboard": receipt.get("storyboard"),
        "plan": receipt.get("plan"),
        "total_duration_s": receipt.get("total_duration_s"),
        "staged_sha256": receipt.get("candidate_sha256"),
    }


def _produce_preview(project: Path, *, slug: str, mode: str,
                     compose_fn: Callable[..., dict] | None,
                     compose_kwargs: dict, profile_sha: str) -> dict:
    if not (project / "project.yaml").is_file() and not (project / "script").is_dir():
        raise VideoProductionError(
            "V2_PROJECT_INVALID: project.yaml or script/ is required")
    preview_root = (project / "work" / "v2-preview").resolve()
    output = project / "work" / "v2-preview" / f"{slug}.mp4"
    if not output.resolve().is_relative_to(preview_root):
        raise VideoProductionError(
            "V2_SLUG_INVALID: preview output escapes work/v2-preview")
    output.parent.mkdir(parents=True, exist_ok=True)
    compose = compose_fn or _default_compose
    result = compose(project, slug=slug, output=output, preview=True, **compose_kwargs)
    if not isinstance(result, dict):
        raise VideoProductionError("V2_COMPOSE_INVALID: compose returned no mapping")
    candidate = Path(result.get("candidate") or output)
    if not candidate.is_file():
        raise VideoProductionError("V2_CANDIDATE_MISSING: preview produced no MP4")
    digest = _sha256(candidate)
    receipt_in = dict(result.get("compose_receipt") or {})
    receipt = {
        **receipt_in,
        "schema": receipt_in.get("schema") or _compose.SCHEMA,
        "engine": receipt_in.get("engine") or ENGINE,
        "project": project.name,
        "slug": slug,
        "mode": mode,
        "output": _rel(candidate, project),
        "output_sha256": digest,
        "preview": True,
        "production_ready": False,
        "publish_authorized": False,
        "master_chain_profile_sha256": profile_sha,
        "finished_at": _now(),
    }
    if isinstance(result.get("storyboard"), dict):
        receipt["storyboard"] = result["storyboard"]
    _atomic_json(project / "receipts" / "compose-v2-preview.json", receipt)
    return receipt


def produce_video_v2(
    project: Path,
    *,
    mode: str = "STRICT",
    slug: str | None = None,
    script_path: Path | None = None,
    assets_dir: Path | None = None,
    narration_audio: Path | None = None,
    narration_fn=None,
    asr_fn=None,
    bgm_audio: Path | None = None,
    workers: int = 2,
    quality: str = "looks",
    preview: bool = False,
    allow_injected: bool = False,
    allow_short_for_smoke: bool = False,
    gate_fn=None,
    compose_fn=None,
    run_canonical_qc: bool = True,
) -> dict:
    """Produce one episode on the unified v2 HyperFrames master chain.

    ``preview=True`` (or ``allow_injected=True`` offline smoke) skips the
    copy/research/intent gates and writes only ``work/v2-preview/<slug>.mp4``
    plus ``receipts/compose-v2-preview.json``; ``final/`` is never touched.

    The formal path (``preview=False``) first evaluates
    :func:`evaluate_v2_prerelease_gates` (or the injected ``gate_fn``), failing
    with ``V2_PRERELEASE_GATES_FAILED`` before any compose/TTS/ASR call. It
    then runs inside :func:`contentops.workflow.m5_transaction.production`:
    compose candidate -> persist storyboard -> atomic ``os.replace`` promotion
    into ``final/<slug>.mp4`` -> generalized ``final_identity`` -> native
    captions-track proof sidecar -> canonical ``stage_qc`` -> native
    ``stage_visual_qc`` -> ``current_quality_evidence`` ->
    ``stage_review(engine="hyperframes")`` -> unified receipt
    ``receipts/produce-video.json`` (``contentops.produce-video/v2``).
    ``run_canonical_qc=False`` is refused on the formal path
    (``V2_CANONICAL_QC_REQUIRED``); only preview may skip canonical QC.
    Any failure rolls the whole transaction back and records
    ``receipts/compose-v2-last-failure.json`` (``promoted: false``).
    """
    project = Path(project).resolve()
    slug = _validated_slug(slug or project.name)
    # ADR-031: the unified producer is the governed production entry. Refuse a
    # dirty main checkout before preview/formal writes (``work/`` + receipts/).
    from contentops.media.checkout_guard import ensure_writable_checkout  # noqa: PLC0415
    ensure_writable_checkout(project, repo_root=Path(REPO_ROOT))
    profile = load_master_chain_profile()
    assert_master_chain_backend(ENGINE, version=ENGINE_VERSION)
    profile_digest = profile_sha256(profile)
    compose_kwargs = {
        "script_path": script_path, "assets_dir": assets_dir,
        "narration_audio": narration_audio, "narration_fn": narration_fn,
        "asr_fn": asr_fn, "bgm_audio": bgm_audio, "workers": workers,
        "quality": quality, "allow_short_for_smoke": allow_short_for_smoke,
    }
    if preview or allow_injected:
        return _produce_preview(project, slug=slug, mode=mode,
                                compose_fn=compose_fn,
                                compose_kwargs=compose_kwargs,
                                profile_sha=profile_digest)
    if not run_canonical_qc:
        raise VideoProductionError(
            "V2_CANONICAL_QC_REQUIRED: formal production always runs canonical "
            "QC; only preview=True may skip it")
    gates = (gate_fn(project, REPO_ROOT) if gate_fn is not None
             else evaluate_v2_prerelease_gates(project, REPO_ROOT))
    if not isinstance(gates, dict) or not gates.get("ok"):
        failures = gates.get("failures") if isinstance(gates, dict) else None
        detail = "; ".join(
            f"{row.get('code')}: {row.get('detail')}"
            for row in (failures or []) if isinstance(row, dict)
        ) if isinstance(failures, list) else "invalid gate report"
        raise VideoProductionError(
            "V2_PRERELEASE_GATES_FAILED: " + (detail or "gates not ok"))
    return _produce_formal(
        project, slug=slug, mode=mode, compose_fn=compose_fn,
        compose_kwargs=compose_kwargs, profile_sha=profile_digest,
        run_canonical_qc=run_canonical_qc, gate_fn=gate_fn)


CAPTION_PROOF_SCHEMA = "contentops.captions-track-proof/v1"
CAPTION_PROOF_METHOD = "hyperframes_captions_track/v1"
CAPTION_PROOF_SUFFIX = ".captions-track.json"
#: Reference/platform soft-subtitle sidecar exported from the same caption
#: track bound by the native proof. It is not a burn proof; canonical QC still
#: proves the caption lane through ``hyperframes_captions_track/v1``.
REFERENCE_SRT_PATH = "assets/captions/default.srt"


def _srt_timestamp(seconds: float) -> str:
    """Render seconds as a standard SRT timestamp ``HH:MM:SS,mmm``."""
    millis = max(0, int(round(float(seconds) * 1000)))
    hours, rem = divmod(millis, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    whole, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole:02d},{millis:03d}"


def build_reference_srt(cues: list | None) -> str:
    """Build a standard SRT body from caption-track cues (pure function).

    The reference sidecar is for platform soft-subtitle upload and human
    reference only: it is not a burn proof. Cues without timed bounds or text
    are skipped; an empty track yields an empty string so callers write no
    file.
    """
    blocks: list[str] = []
    for cue in cues or []:
        if not isinstance(cue, dict):
            continue
        cue_text = str(cue.get("text") or "")
        if not cue_text.strip():
            continue
        try:
            start = float(cue.get("start"))
            end = float(cue.get("end"))
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(start) and math.isfinite(end)):
            continue
        index = len(blocks) + 1
        blocks.append(
            f"{index}\n{_srt_timestamp(start)} --> {_srt_timestamp(end)}\n"
            f"{cue_text}\n")
    return "\n".join(blocks)


def _write_reference_srt(project: Path, compose_in: dict, *,
                         expected_track_sha256: str | None = None
                         ) -> Path | None:
    """Export ``assets/captions/default.srt`` from the composition track.

    Runs inside the transaction lock right after the native captions proof so
    the sidecar text comes from the exact ``caption-track.json`` whose digest
    the proof binds. It is a platform/reference soft subtitle only: canonical
    QC keeps proving the caption lane through the native HyperFrames captions
    track, never this file. An empty cue track writes nothing.
    """
    relative = str(compose_in.get("composition_dir") or "").strip()
    project_root = project.resolve()
    comp_dir = (project_root / relative).resolve()
    if (not relative or Path(relative).is_absolute() or ":" in relative
            or "\\" in relative or ".." in Path(relative).parts
            or not comp_dir.is_relative_to(project_root)
            or not comp_dir.is_dir()):
        raise VideoProductionError(
            "V2_REFERENCE_SRT_INVALID: compose receipt composition_dir is invalid")
    track_path = comp_dir / "caption-track.json"
    if (expected_track_sha256 is not None
            and _sha256(track_path) != expected_track_sha256):
        raise VideoProductionError(
            "V2_REFERENCE_SRT_INVALID: caption-track.json changed after the "
            "native proof was written")
    try:
        track = json.loads(track_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise VideoProductionError(
            "V2_REFERENCE_SRT_INVALID: caption-track.json is missing or "
            "unreadable") from None
    cues = track.get("cues") if isinstance(track, dict) else None
    body = build_reference_srt(cues if isinstance(cues, list) else [])
    if not body:
        return None
    target = project_root / REFERENCE_SRT_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n",
                dir=target.parent, prefix=".srt-", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return target


def _write_caption_track_proof(project: Path, slug: str, final_path: Path,
                               final_sha: str, compose_in: dict) -> dict:
    """Write the native HyperFrames captions-track proof sidecar (SP-2).

    Runs inside the transaction lock after promotion and before ``stage_qc`` so
    ``qc_video`` can verify the v2 caption lane on the exact promoted bytes.
    The sidecar always fails closed: the composition directory must be
    project-relative, its inputs digest must recompute to the compose
    receipt's value, the caption track digest and cue count must match the
    composition HTML caption lane. Nothing here claims visual legibility or
    spoken sync.
    """
    from contentops.media import hyperframes_render  # noqa: PLC0415

    def invalid(detail: str) -> VideoProductionError:
        return VideoProductionError(
            "V2_CAPTION_TRACK_PROOF_INVALID: " + detail)

    relative = str(compose_in.get("composition_dir") or "").strip()
    declared_inputs = str(compose_in.get("composition_inputs_sha256") or "")
    if (not relative or Path(relative).is_absolute() or ":" in relative
            or "\\" in relative or ".." in Path(relative).parts):
        raise invalid("compose receipt composition_dir must be project-relative")
    project_root = project.resolve()
    comp_dir = (project_root / relative).resolve()
    if not comp_dir.is_relative_to(project_root) or not comp_dir.is_dir():
        raise invalid("composition directory is missing or escapes the project")
    track_path = comp_dir / "caption-track.json"
    try:
        track = json.loads(track_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise invalid("caption-track.json is missing or unreadable") from None
    cues = track.get("cues") if isinstance(track, dict) else None
    if not isinstance(cues, list) or not cues:
        raise invalid("caption-track.json declares no caption cues")
    cue_count = len(cues)
    recomputed = hyperframes_render.composition_inputs_sha256(comp_dir)
    if recomputed != declared_inputs:
        raise invalid("composition inputs changed after render; digest differs")
    try:
        html = (comp_dir / "index.html").read_text(encoding="utf-8")
    except OSError:
        raise invalid("composition index.html is missing") from None
    if ('data-track-kind="captions"' not in html
            or html.count('id="caption-cue-') != cue_count):
        raise invalid("composition HTML caption lane does not match the cue count")
    proof = {
        "schema": CAPTION_PROOF_SCHEMA,
        "method": CAPTION_PROOF_METHOD,
        "status": "OK",
        "video_sha256": final_sha,
        "composition_dir": comp_dir.relative_to(project_root).as_posix(),
        "composition_inputs_sha256": recomputed,
        "caption_track_sha256": _sha256(track_path),
        "cue_count": cue_count,
    }
    _atomic_json(final_path.with_suffix(final_path.suffix + CAPTION_PROOF_SUFFIX),
                 proof)
    return proof


_MERGE_ASSET_KEYS = ("id", "kind", "type", "source_type", "generated",
                     "permission", "evidence_capable", "origin", "repo_path",
                     "path")


def _merge_source_assets(project: Path, result: dict) -> dict | None:
    """Merge explicitly rights-declared assets into ``sources/assets.json`` (SP-4).

    Candidates come from the compose plan's resolved assets and
    ``script/assets.json``. Only entries that already carry an explicit
    ``permission`` in OWNED / CREATED_BY_OWNER / LICENSED and whose
    ``type``/``source_type`` do not contradict each other are merged. An asset
    without a permission is never granted one (so canonical QC still blocks
    unrighted real footage), existing declarations for the same path are kept
    verbatim and never duplicated, and an unreadable manifest is left untouched
    for canonical QC to reject.
    """
    from contentops.media.real_source_duration import (  # noqa: PLC0415
        NON_REAL_SOURCE_KINDS, REAL_SOURCE_KINDS, USABLE_PERMISSIONS,
        normalise_source_kind,
    )
    candidates: list[dict] = []
    plan = result.get("plan") if isinstance(result, dict) else None
    if isinstance(plan, dict):
        for scene in plan.get("scenes") or []:
            if isinstance(scene, dict) and isinstance(scene.get("asset"), dict):
                candidates.append(scene["asset"])
    script_manifest = _read_json_or_none(project / "script" / "assets.json")
    if isinstance(script_manifest, dict):
        candidates.extend(entry for entry in script_manifest.get("assets") or []
                          if isinstance(entry, dict))
    manifest_path = project / "sources" / "assets.json"
    existing_doc = (_read_json_or_none(manifest_path)
                    if manifest_path.is_file() else None)
    if manifest_path.is_file() and not isinstance(existing_doc, dict):
        return None
    existing_entries: list = []
    if isinstance(existing_doc, dict):
        raw_entries = existing_doc.get("assets", [])
        if not isinstance(raw_entries, list):
            return None
        existing_entries = list(raw_entries)
    seen: set[str] = set()
    for entry in existing_entries:
        if isinstance(entry, dict):
            for key in ("repo_path", "origin", "path"):
                value = str(entry.get(key) or "").strip()
                if value:
                    seen.add(value)
    merged: list[dict] = []
    for candidate in candidates:
        permission = str(candidate.get("permission") or "").strip().upper()
        if permission not in USABLE_PERMISSIONS:
            continue
        declared_type = normalise_source_kind(candidate.get("type"))
        declared_source = normalise_source_kind(candidate.get("source_type"))
        conflict = (
            (declared_type in REAL_SOURCE_KINDS
             and declared_source in NON_REAL_SOURCE_KINDS)
            or (declared_source in REAL_SOURCE_KINDS
                and declared_type in NON_REAL_SOURCE_KINDS))
        if conflict:
            continue
        paths = [str(candidate.get(key) or "").strip()
                 for key in ("repo_path", "origin", "path")]
        paths = [value for value in paths if value]
        if not paths or any(value in seen for value in paths):
            continue
        record = {key: candidate[key] for key in _MERGE_ASSET_KEYS
                  if candidate.get(key) is not None}
        record["permission"] = permission
        merged.append(record)
        seen.update(paths)
    if not merged:
        return None
    document = dict(existing_doc) if isinstance(existing_doc, dict) else {}
    document["assets"] = existing_entries + merged
    _atomic_json(manifest_path, document)
    return document


def _persist_storyboard(project: Path, *, result: dict, gate_fn
                        ) -> tuple[Path, str, dict]:
    """Persist the compose storyboard under ``work/`` and re-verify copy review.

    The storyboard must be a real compose result with shots; a missing one
    raises ``V2_STORYBOARD_MISSING`` instead of silently keeping the previous
    file. It is written to ``work/v2-storyboard.json`` so formal production
    never edits the reviewed ``script/`` tree (a post-approval
    ``script/storyboard.json`` would change the copy fingerprint and stale an
    APPROVED review; #585). An APPROVED copy review is still re-checked after
    the storyboard lands even when a gate function was injected, so a copy
    edited while compose ran cannot keep a stale signature.
    """
    from contentops.workflow import copy_review  # noqa: PLC0415

    storyboard_path = project / STORYBOARD_PATH
    storyboard_doc = result.get("storyboard")
    shots = (storyboard_doc.get("shots")
             if isinstance(storyboard_doc, dict) else None)
    if (not isinstance(storyboard_doc, dict) or not isinstance(shots, list)
            or not shots):
        raise VideoProductionError(
            "V2_STORYBOARD_MISSING: compose returned no valid storyboard "
            "document with shots; the existing storyboard is never reused")
    try:
        prior_review = copy_review.load(project)
    except Exception:  # noqa: BLE001 - an unreadable record is not approval
        prior_review = None
    prior_approved = (isinstance(prior_review, dict)
                      and str(prior_review.get("status") or "").upper()
                      == "APPROVED")
    _atomic_json(storyboard_path, storyboard_doc)
    try:
        after = copy_review.status(project)
    except Exception as exc:  # noqa: BLE001 - fail closed gate report
        after = {"state": f"UNREADABLE:{type(exc).__name__}", "ok": False}
    copy_recheck = {"state": after.get("state"), "ok": bool(after.get("ok"))}
    if not after.get("ok") and (gate_fn is None or prior_approved):
        raise VideoProductionError(
            "V2_COPY_REVIEW_STALE_AFTER_STORYBOARD: " + str(after.get("state")))
    if not storyboard_path.is_file():
        raise VideoProductionError(
            f"V2_STORYBOARD_MISSING: {STORYBOARD_PATH} is required")
    return storyboard_path, _sha256(storyboard_path), copy_recheck


def _promote_and_bind(project: Path, *, slug: str, candidate: Path,
                      staged_sha: str, compose_in: dict,
                      composition_inputs_sha: str, storyboard_sha: str
                      ) -> tuple[Path, str, dict, dict]:
    """Promote the staged candidate into final/ and bind its identity (locked)."""
    from contentops.workflow import m5_transaction  # noqa: PLC0415

    receipts = project / "receipts"
    final_path = project / "final" / f"{slug}.mp4"
    final_path.parent.mkdir(parents=True, exist_ok=True)
    os.replace(candidate, final_path)
    final_sha = _sha256(final_path)
    if final_sha != staged_sha:
        raise VideoProductionError(
            "V2_PROMOTE_SHA_MISMATCH: promoted bytes differ from QC'd bytes")
    attempt = {
        "engine": ENGINE,
        "run_id": uuid.uuid4().hex,
        "returncode": 0,
        "composer_state": "CURRENT_ATTEMPT_FILE",
        "promotion": "PROMOTED",
        "output_sha256": final_sha,
        "storyboard_sha256": storyboard_sha,
        "storyboard_path": STORYBOARD_PATH,
        "composition_inputs_sha256": composition_inputs_sha,
    }
    compose_receipt = {
        **compose_in,
        "schema": compose_in.get("schema") or _compose.SCHEMA,
        "engine": compose_in.get("engine") or ENGINE,
        "project": project.name,
        "slug": slug,
        "output": f"final/{slug}.mp4",
        "output_sha256": final_sha,
        "compose_attempt": attempt,
        "production_ready": False,
        "publish_authorized": False,
    }
    _atomic_json(receipts / "compose-v2.json", compose_receipt)
    identity = m5_transaction.final_identity(project, slug, compose_receipt)
    # Native captions-track proof sidecar on the promoted bytes, written
    # before canonical QC so qc_video verifies the v2 caption lane instead of
    # claiming a burned/embedded subtitle.
    caption_proof = _write_caption_track_proof(
        project, slug, final_path, final_sha, compose_receipt)
    # Reference/platform soft-subtitle sidecar from the same caption track.
    # Not a burn proof: the native captions track stays authoritative.
    _write_reference_srt(
        project, compose_receipt,
        expected_track_sha256=caption_proof["caption_track_sha256"])
    return final_path, final_sha, identity, caption_proof


def _run_qc_visual_review(project: Path, *, slug: str, final_sha: str,
                          identity: dict) -> tuple[dict, dict, dict]:
    """Canonical QC -> native visual QC -> evidence -> pending human review."""
    from contentops.workflow import (  # noqa: PLC0415
        m5_qc_stage, m5_review_stage, m5_visual_qc_stage,
    )
    target = f"project://final/{slug}.mp4"
    qc = m5_qc_stage.stage_qc(
        project, slug, repo_root=REPO_ROOT, run_qc=_run_qc,
        has_audio=_has_audio, write_json=_write_json,
        blocked_error=VideoProductionError)
    visual = m5_visual_qc_stage.stage_visual_qc(
        project, slug, repo_root=REPO_ROOT,
        python_executable=_python_executable, hidden_run=_hidden_run,
        run_qc=_run_visual_qc, file_sha256=_file_sha256,
        read_json_or_none=_read_json_or_none,
        write_json=_write_json,
        blocked_error=VideoProductionError)
    quality = m5_review_stage.current_quality_evidence(project, target, final_sha)
    if quality is None:
        raise VideoProductionError(
            "V2_QUALITY_EVIDENCE_MISSING: canonical QC evidence is incomplete")
    review = m5_review_stage.stage_review(
        project, slug,
        {"report": qc["report"], "final_identity": identity},
        engine=ENGINE,
        read_json_or_none=_read_json_or_none, write_json=_write_json)
    return visual, quality, review


def _record_last_failure(project: Path, *, slug: str, mode: str,
                         exc: BaseException) -> None:
    """Record the honest failure trail that deliberately survives rollback."""
    _atomic_json(project / "receipts" / "compose-v2-last-failure.json", {
        "schema": "contentops.v2-last-failure/v1",
        "state": "FAILED",
        "project": project.name,
        "slug": slug,
        "mode": mode,
        "engine": ENGINE,
        "error": f"{type(exc).__name__}: {exc}",
        "promoted": False,
        "production_ready": False,
        "publish_authorized": False,
        "recorded_at": _now(),
    })


def _produce_formal(project: Path, *, slug: str, mode: str,
                    compose_fn: Callable[..., dict] | None,
                    compose_kwargs: dict, profile_sha: str,
                    run_canonical_qc: bool, gate_fn) -> dict:
    """The locked formal production: promote once, then canonical QC/review."""
    from contentops.workflow import m5_transaction  # noqa: PLC0415

    compose = compose_fn or _default_compose
    receipts = project / "receipts"
    target = f"project://final/{slug}.mp4"
    candidate_out = project / "work" / "v2-qc" / f"candidate-{slug}.mp4"

    with m5_transaction.production(
            project, slugs=tuple(sorted({project.name, slug}))) as handle:
        try:
            result = compose(project, slug=slug, output=candidate_out,
                             preview=False, **compose_kwargs)
            if not isinstance(result, dict):
                raise VideoProductionError(
                    "V2_COMPOSE_INVALID: compose returned no mapping")
            candidate = Path(result.get("candidate") or candidate_out)
            if not candidate.is_file():
                raise VideoProductionError(
                    "V2_CANDIDATE_MISSING: compose produced no MP4")
            staged_sha = _sha256(candidate)
            compose_in = dict(result.get("compose_receipt") or {})
            composition_inputs_sha = str(
                compose_in.get("composition_inputs_sha256") or "")
            if not _DIGEST.fullmatch(composition_inputs_sha):
                raise VideoProductionError(
                    "V2_COMPOSITION_INPUTS_REQUIRED: compose receipt carries no "
                    "composition_inputs_sha256")

            # 1) Storyboard + copy re-verification, then rights-declared assets.
            _storyboard_path, storyboard_sha, copy_recheck = _persist_storyboard(
                project, result=result, gate_fn=gate_fn)
            _merge_source_assets(project, result)

            # 2) Atomic promotion, identity, compose receipt and captions proof.
            _final_path, final_sha, identity, caption_proof = _promote_and_bind(
                project, slug=slug, candidate=candidate, staged_sha=staged_sha,
                compose_in=compose_in,
                composition_inputs_sha=composition_inputs_sha,
                storyboard_sha=storyboard_sha)

            # 3) Canonical QC -> native visual QC -> evidence -> pending review.
            visual = quality = review = None
            state = "RENDERED_PENDING_QC"
            if run_canonical_qc:
                visual, quality, review = _run_qc_visual_review(
                    project, slug=slug, final_sha=final_sha, identity=identity)
                state = "QC_PASSED"

            produce_receipt = {
                "schema": PRODUCE_SCHEMA,
                "state": state,
                "rendered": True,
                "mode": mode,
                "engine": ENGINE,
                "engine_version": ENGINE_VERSION,
                "project": project.name,
                "slug": slug,
                "preview": False,
                "video": target,
                "video_sha256": final_sha,
                "final_identity": identity,
                "quality_evidence": quality,
                "master_chain_profile_sha256": profile_sha,
                "composition_inputs_sha256": composition_inputs_sha,
                "compose_receipt": "project://receipts/compose-v2.json",
                "captions_track_proof": {
                    "sidecar": f"final/{slug}.mp4{CAPTION_PROOF_SUFFIX}",
                    "method": caption_proof["method"],
                    "cue_count": caption_proof["cue_count"],
                    "caption_track_sha256":
                        caption_proof["caption_track_sha256"],
                },
                "visual_gate": visual,
                "human_review": ("PENDING_FOUNDER_REVIEW" if review
                                 else "NOT_GENERATED"),
                "copy_review_after_storyboard": copy_recheck,
                "transaction_attempt": handle.get("attempt"),
                "production_ready": False,
                "publish_authorized": False,
                "created_at": _now(),
            }
            _atomic_json(receipts / "produce-video.json", produce_receipt)
            committed_receipt = produce_receipt
        except BaseException as exc:
            _record_last_failure(project, slug=slug, mode=mode, exc=exc)
            raise
    # Committed: annotate any prior failure record as resolved by this edition
    # and clear a leftover QC-failed marker (SP-9). The audit trail is kept.
    _mark_prior_failures_resolved(project, committed_receipt["video_sha256"])
    return committed_receipt


def _mark_prior_failures_resolved(project: Path, final_sha: str) -> None:
    """Annotate the prior failure trail after a committed production (SP-9)."""
    receipts = project / "receipts"
    failure = receipts / "compose-v2-last-failure.json"
    old = _read_json_or_none(failure)
    if old is not None:
        _atomic_json(failure, {
            **old,
            "state": "RESOLVED",
            "resolved_by_video_sha256": final_sha,
            "promoted": True,
            "resolved_at": _now(),
        })
    qc_failed = receipts / "compose-v2-qc-failed.json"
    if qc_failed.is_file():
        qc_failed.unlink(missing_ok=True)
