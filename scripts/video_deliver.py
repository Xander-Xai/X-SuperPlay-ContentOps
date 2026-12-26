#!/usr/bin/env python3
"""Pack one finished film into per-platform delivery sets, and hand them over.

This is the runner the VIDEO line was missing. Before it, a run ended with a
film in ``final/`` (the gated production path writes ``final/<slug>.mp4``; the V1
engine writes ``final/easel.mp4``) and every platform hand-off was a human
retyping the same description into a different browser form while guessing that
platform's limits. Pack consumes the exact final output and QC digest from
STRICT production, not a file inferred from its name.

    probe -> shape from account DNA -> validate -> thumbnails -> package
          -> authorize -> argv (and, only with a grant, run the uploader)

Commands
--------
  plan      What would be produced and what is missing. Writes nothing.
  pack      Write 06_delivery/ packages, thumbnails and a receipt.
  status    Re-read an existing package and re-decide authorization.
  dispatch  Build the uploader argv per platform; run only with --execute plus
            an operator grant.
  login     Open the uploader's own login flow (visible window) so a human can
            scan once. Cookie state cannot be manufactured by code.
  check     Ask the uploader whether the stored login still works.
  record    Write down a real published URL a person actually saw. This is the
            only path from "tool exited 0" to "this work exists on the platform",
            because the uploader never returns a URL.

Honesty rules baked in
----------------------
* ``publish_authorized`` and ``production_ready`` are always false in a receipt.
* A title that had to be shortened keeps its original; nothing is reworded.
* Thumbnails are mechanical frame crops, not designed covers, and are labelled so.
* A successful uploader exit code is recorded as ``UPLOADER_EXIT_0``. It is never
  a published claim: only a real platform URL moves that, and the URL is filled
  in by a person.
* The uploader is an external tool invoked across a process boundary from the
  gitignored ``.runtime/`` tree. It is never imported.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from fractions import Fraction
from subprocess import TimeoutExpired
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.accounts import load_account  # noqa: E402
from contentops.media.qc_canonical import (  # noqa: E402
    CURRENCY_CURRENT, QC_CANONICAL_SCHEMA, matches_graded_video,
)
from contentops.platforms import video_delivery, video_package, video_specs  # noqa: E402
from contentops.workflow.m5_review_stage import (
    delivery_context, current_quality_evidence, current_human_review,
)
from process_utils import hidden_run, interactive_run  # noqa: E402

SAU_ROOT = ROOT / ".runtime" / "sau"
SAU_VENV_BIN = ROOT / ".runtime" / "sau-venv" / "Scripts"
DELIVERY_DIR = "06_delivery"
THUMB_RATIOS = {"3:4": 0.75, "4:3": 4.0 / 3.0, "16:9": 16.0 / 9.0}

#: The only per-platform outcome that means the uploader actually ran to
#: completion for this package. Everything else is a refusal or a failure.
DISPATCH_SUCCESS = "UPLOADER_EXIT_0"
#: Exit code for a dispatch whose execution request did not fully succeed.
DISPATCH_REFUSED_EXIT = 2


def _resolve_uploader(name: str) -> tuple[str, str]:
    """Locate the uploader without pretending a missing tool exists.

    The upstream project needs Python < 3.13, so it is installed into its own
    venv under ``.runtime/``. The console script is not on PATH, and a bare
    ``"sau"`` would therefore fail with "not found" on a machine where the tool
    is in fact installed. Resolution order is explicit path, PATH, repo venv;
    the answer is recorded in the receipt so nobody has to guess which binary ran.
    """
    if name and Path(name).is_file():
        return str(Path(name).resolve()), "explicit_path"
    found = shutil.which(name)
    if found:
        return found, "on_path"
    for candidate in (SAU_VENV_BIN / "sau.exe", SAU_VENV_BIN / "sau"):
        if candidate.is_file():
            return str(candidate), "repo_venv"
    return name, "not_found"


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _project_yaml(project_dir: Path) -> dict[str, Any]:
    from contentops.accounts import read_project_config
    try:
        return read_project_config(project_dir)
    except (OSError, ValueError, TypeError, RuntimeError):
        raise DeliverySelectionError("PROJECT_CONFIG_INVALID: current project.yaml is unreadable, linked or ambiguous") from None


def _account_for(project_dir: Path, data: dict[str, Any]) -> dict[str, Any]:
    from contentops.accounts import load_named_account, account_kind, VIDEO
    slug = data.get("account_slug")
    if not isinstance(slug, str) or not slug:
        raise DeliverySelectionError("ACCOUNT_REQUIRED: project.yaml has no declared account_slug")
    try:
        result = load_named_account(ROOT, slug)
    except (OSError, ValueError, TypeError):
        raise DeliverySelectionError("ACCOUNT_UNKNOWN: account DNA is missing or mismatched") from None
    if account_kind(result) != VIDEO:
        raise DeliverySelectionError("VIDEO_ACCOUNT_REQUIRED")
    return result


class DeliverySelectionError(RuntimeError):
    """The exact selected deliverable cannot be verified."""


def _selection_record(path: Path, reason: str) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise DeliverySelectionError(reason) from None
    if not isinstance(data, dict):
        raise DeliverySelectionError(reason)
    return data


def _named_final(project_dir: Path, name: str) -> Path:
    if not isinstance(name, str) or not name.lower().endswith(".mp4") or any(
            sep in name for sep in ("/", ":", "\\\\")):
        raise DeliverySelectionError("SELECTED_VIDEO_INVALID: select one MP4 filename in final/")
    final = project_dir / "final"
    path = final / name
    if not path.is_file():
        raise DeliverySelectionError("SELECTED_VIDEO_MISSING: restore the selected output or rerun review")
    try:
        local = path.resolve().is_relative_to(final.resolve())
    except (OSError, RuntimeError):
        local = False
    if not local:
        raise DeliverySelectionError("SELECTED_VIDEO_INVALID: select an MP4 inside final/")
    return path


def _production_selection(project_dir: Path) -> tuple[Path, dict[str, Any]]:
    receipts = project_dir / "receipts"
    production = _selection_record(
        receipts / "produce-video.json",
        "VIDEO_SELECTION_REQUIRED: no readable production receipt; choose and review a final render")
    if (production.get("schema") != "contentops.produce-video/v1"
            or production.get("state") != "QC_PASSED"
            or production.get("mode") != "STRICT"):
        raise DeliverySelectionError(
            "VIDEO_SELECTION_REQUIRED: run STRICT production with current technical QC")
    target = production.get("video")
    prefix = "project://final/"
    if not isinstance(target, str) or not target.startswith(prefix):
        raise DeliverySelectionError("SELECTED_VIDEO_INVALID: missing final target in production receipt")
    video = _named_final(project_dir, target[len(prefix):])
    qc_name = f"qc-report-{video.stem}.json"
    if production.get("qc_receipt") != qc_name:
        raise DeliverySelectionError("SELECTED_QC_REQUIRED: receipt does not select this video's QC")
    qc = _selection_record(
        receipts / qc_name, "SELECTED_QC_REQUIRED: rerun QC for the selected output")
    digest = production.get("video_sha256")
    if (qc.get("schema") != QC_CANONICAL_SCHEMA or qc.get("currency") != CURRENCY_CURRENT
            or qc.get("overall") != "PASS" or qc.get("graded_target") != target
            or qc.get("graded_video_sha256") != digest):
        raise DeliverySelectionError("SELECTED_QC_REQUIRED: selected version and current QC disagree")
    if not matches_graded_video(qc, video):
        raise DeliverySelectionError("SELECTED_VIDEO_CHANGED: review and grade the current output")
    context = delivery_context(project_dir, ROOT)
    if not context or production.get("delivery_context") != context:
        raise DeliverySelectionError("PRODUCTION_CONTEXT_CHANGED: rerun STRICT production and review this account, Bundle and episode; old receipts cannot authorize handoff")
    from contentops.workflow.m5_review_stage import roll_context_ready, asr_context_ready
    if not asr_context_ready(context):
        raise DeliverySelectionError("CURRENT_LOCAL_ASR_REQUIRED: exact audio and local detector evidence required")
    if not roll_context_ready(context):
        raise DeliverySelectionError("AB_ROLL_PLAN_REQUIRED: prepare and review the actual current A/B placements")
    from contentops.workflow.m5_transaction import check_final
    identity = production.get("final_identity")
    if not check_final(project_dir, identity, target):
        raise DeliverySelectionError("VIDEO_FINAL_IDENTITY_REQUIRED: rerun current complete production before handoff")
    if context.get("video_slot"):
        from contentops.platforms.adaptation import require_video_slot_inputs, AdaptationError
        try:
            require_video_slot_inputs(project_dir, ROOT)
        except AdaptationError as exc:
            raise DeliverySelectionError(str(exc)) from None
    quality = current_quality_evidence(project_dir, target, digest)
    if not quality or production.get("quality_evidence") != quality:
        raise DeliverySelectionError("VIDEO_QUALITY_EVIDENCE_REQUIRED: rerun complete current QC and review")
    return video, {
        "quality_evidence": quality,
        "final_identity": identity,
        "scope": "TECHNICAL_QC_BOUND",
        "delivery_context": context,
        "target": target,
        "sha256": digest,
        "production_receipt": "receipts/produce-video.json",
        "qc_receipt": f"receipts/{qc_name}",
    }


def _stream_duration(stream: dict[str, Any], fallback: float) -> float:
    try:
        duration = float(stream.get("duration"))
    except (TypeError, ValueError):
        return fallback
    return duration if 0 < duration < float("inf") else fallback


def _strict_display_geometry(stream: dict[str, Any]) -> tuple[int, int, str]:
    """Get an exact display ratio; integer display pixels are only descriptive."""
    width, height = int(stream["width"]), int(stream["height"])
    raw = stream.get("sample_aspect_ratio")
    sar = Fraction(1) if raw in (None, "", "N/A") else Fraction(str(raw).replace(":", "/"))
    if min(width, height) <= 0 or sar <= 0:
        raise ValueError("unknown geometry")
    rotation = next((row["rotation"] for row in stream.get("side_data_list") or []
                     if isinstance(row, dict) and "rotation" in row), None)
    if rotation is None:
        rotation = (stream.get("tags") or {}).get("rotate", 0)
    rotation = Fraction(str(rotation))
    if rotation % 90:
        raise ValueError("unsupported display rotation")
    display_w, display_h = width * sar, Fraction(height)
    if rotation % 180:
        display_w, display_h = display_h, display_w
    dar = display_w / display_h
    if min(round(display_w), round(display_h)) <= 0:
        raise ValueError("unknown display size")
    return round(display_w), round(display_h), f"{dar.numerator}:{dar.denominator}"


def _probe(path: Path) -> dict[str, Any]:
    from qc_video import ffprobe_meta
    from contentops.media.video_qc import primary_video_stream, video_timeline_check
    try:
        payload = ffprobe_meta(path)
        stream = primary_video_stream(payload)
        if stream is None:
            raise ValueError("no display video")
        timeline = video_timeline_check(path, payload)
        if not timeline["ok"]:
            raise DeliverySelectionError("VIDEO_TIMELINE_REQUIRED: " + timeline["code"])
        fmt = payload.get("format") or {}
        try:
            width, height, aspect = _strict_display_geometry(stream)
        except (KeyError, ValueError, TypeError, OverflowError, ZeroDivisionError):
            raise DeliverySelectionError("ASPECT_UNVERIFIED: invalid display geometry or rotation") from None
        seconds = timeline["media_end_s"] - timeline["media_start_s"]
        if width <= 0 or height <= 0 or not 0 < seconds < float("inf"):
            raise ValueError
        return {
            "path": str(path), "width": width, "height": height,
            "aspect": aspect, "geometry_basis": "ffprobe-display-ratio/v1",
            "duration_s": seconds,
            "video_duration_s": timeline["video_end_s"] - timeline["video_start_s"],
            "video_timeline": timeline,
            "size_bytes": int(fmt.get("size") or path.stat().st_size),
            "sha256": _sha256(path),
        }
    except (OSError, StopIteration, ValueError, TypeError, TimeoutExpired):
        raise DeliverySelectionError("SELECTED_VIDEO_UNREADABLE: ffprobe could not measure the selected file") from None


def _selected_probe(project: Path, video: Path) -> dict[str, Any]:
    """Recheck actual picture/audio even when historic QC predates the new gate."""
    from assemble_easel import _declared_audio_span, _looped_bgm_span
    import os

    measured = _probe(video)
    storyboard = project / "script" / "storyboard.json"
    if storyboard.is_file():
        source = _selection_record(storyboard, "VIDEO_STORYBOARD_UNREADABLE: prepare the reviewed storyboard")
        if _declared_audio_span(source):
            audio = _looped_bgm_span(video, env=dict(os.environ), picture=measured["video_timeline"])
            if not audio["ok"]:
                raise DeliverySelectionError("VIDEO_AUDIO_TIMELINE_REQUIRED: " + audio["code"])
            measured["audio_timeline"] = audio
    return measured


def _validate_requested_variant(project_dir: Path, video: Path, selection: dict[str, Any],
                                media: dict[str, Any], requested: str | None) -> dict[str, Any] | None:
    if not requested:
        return None
    from qc_video import _expected_canvas, _native_full_decode

    width, height = media["width"], media["height"]
    dar = Fraction(media["aspect"].replace(":", "/"))
    actual = "horizontal" if dar > 1 else "vertical" if dar < 1 else "square"
    if requested != actual:
        raise DeliverySelectionError(
            f"VARIANT_SELECTION_REQUIRED: requested {requested}; selected file displays {width}x{height}; "
            "no alternate file was selected")
    if requested == "horizontal" and selection["scope"] != "DIAGNOSTIC_ONLY":
        try:
            is_native = _expected_canvas(project_dir) == (1920, 1080, "16:9")
        except ValueError:
            is_native = False
        qc = _selection_record(project_dir / selection["qc_receipt"], "VARIANT_NATIVE_QC_REQUIRED")
        native = any(row.get("id") == "native_storyboard_source_geometry" and row.get("ok") is True
                     for row in qc.get("checks") or [] if isinstance(row, dict))
        if not is_native or (width, height) != (1920, 1080) or dar != Fraction(16, 9) or not native:
            raise DeliverySelectionError(
                "VARIANT_NATIVE_QC_REQUIRED: select a native 1920x1080 output with its native source QC; "
                "a padded carrier is diagnostic only")
    if (selection["scope"] != "DIAGNOSTIC_ONLY" and _apply_review_state(
            project_dir, {"video_selection": selection})["video_review"] != "APPROVED_CURRENT_VIDEO"):
        raise DeliverySelectionError("VIDEO_REVIEW_REQUIRED: approve the requested exact output before planning handoff")
    if not _native_full_decode(video, media["sha256"])["ok"]:
        raise DeliverySelectionError("SELECTED_VIDEO_DECODE_FAILED: selected output did not decode completely")
    return {"requested": requested, "actual": actual, "width": width, "height": height}



def _srt_seconds(text: str) -> float | None:
    match = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)", text.strip())
    if not match:
        return None
    hours, minutes, seconds, millis = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(millis) / 1000.0


def _hook_end(project_dir: Path) -> float | None:
    """End of the first subtitle cue: that is when the hook has landed."""
    srt = project_dir / "assets" / "captions" / "default.srt"
    if not srt.is_file():
        return None
    for line in srt.read_text(encoding="utf-8", errors="replace").splitlines():
        if "-->" in line:
            return _srt_seconds(line.split("-->")[1])
    return None


def _horizontal_variant(video: Path, out_dir: Path) -> dict[str, Any]:
    """Derive a 1920x1080 carrier from the vertical film, without re-rendering.

    Why a derived variant and not a real horizontal cut
    ---------------------------------------------------
    ``scripts/huashu_motion_adapter.py`` renders scenes from HTML whose layout is
    authored in absolute pixels for 1080x1920 (``#film{width:1080px;height:1920px}``,
    ``svg viewBox="0 0 1080 1920"``). A genuine 1920x1080 design is a re-layout of
    every scene template, not a parameter. So this produces a *carrier*: the same
    film, full height, centred on a blurred fill.

    It is labelled ``BLUR_PAD_VARIANT`` everywhere it appears, and the receipt
    states the two things a reader must know: the picture is scaled to 56% and
    this is not the account DNA's long-form horizontal edit.
    """
    if not shutil.which("ffmpeg"):
        return {"state": "BLOCKED", "reason": "FFMPEG_MISSING"}
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{video.stem}-1920x1080.mp4"
    graph = (
        "[0:v]scale=1920:1080:force_original_aspect_ratio=increase,"
        "crop=1920:1080,gblur=sigma=28,eq=brightness=-0.14[bg];"
        "[0:v]scale=-2:1080:force_original_aspect_ratio=decrease[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p[v]"
    )
    proc = hidden_run(
        ["ffmpeg", "-y", "-i", str(video), "-filter_complex", graph,
         "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "medium",
         "-crf", "20", "-c:a", "copy", str(target)],
        capture_output=True, text=True, timeout=900,
    )
    if proc.returncode != 0 or not target.is_file():
        return {"state": "BLOCKED", "reason": (proc.stderr or "")[-300:]}
    probe = _probe(target)
    source = _probe(video)
    return {
        "state": "DERIVED",
        "variant": "BLUR_PAD_VARIANT",
        "path": str(target),
        "width": probe["width"],
        "height": probe["height"],
        "duration_s": probe["duration_s"],
        "size_mb": round(probe["size_bytes"] / (1024 * 1024), 2),
        "sha256": probe["sha256"],
        "scale_of_original": round(1080 / max(source["height"], 1), 3),
        "quality_note": (
            "竖版成片居中 + 高斯模糊填充，画面按 56% 缩放；"
            "这不是账号 DNA 要求的 1920x1080 加长重构版，只是横屏载体"
        ),
        "requires_render_layer_change": (
            "真横版需要重排 huashu_motion_backend 的场景模板（绝对像素布局）"
        ),
    }


def _extract_thumbnails(video: Path, out_dir: Path, at_s: float,
                        media: dict[str, Any]) -> tuple[dict[str, str], dict[str, Any]]:
    """Fresh, content-bound stills; a successful exit without an image proves nothing."""
    from tempfile import TemporaryDirectory
    from PIL import Image

    video_sha = media["sha256"]
    evidence = {"state": "UNAVAILABLE", "video_sha256": video_sha, "requested_s": at_s, "images": {}}
    limit = media.get("video_duration_s") or media["duration_s"]
    if not 0 <= at_s < limit:
        evidence["reason"] = "FRAME_OUTSIDE_VIDEO"
        return {}, evidence
    if not shutil.which("ffmpeg"):
        evidence["reason"] = "FFMPEG_UNAVAILABLE"
        return {}, evidence

    out_dir.mkdir(parents=True, exist_ok=True)
    # The entire batch sees a single stable source fingerprint. Keep unrelated
    # renders and requested timestamps as history, not fallback candidates.
    prefix = out_dir / video_sha / f"at-{at_s:.6f}"
    if _sha256(video) != video_sha:
        raise DeliverySelectionError("SELECTED_VIDEO_CHANGED: thumbnail source bytes changed")
    fresh = {}
    with TemporaryDirectory(dir=out_dir) as scratch:
        for ratio, value in THUMB_RATIOS.items():
            filename = f"frame-{ratio.replace(':', 'x')}.png"
            staged = Path(scratch) / filename
            crop = (
                f"crop='min(iw,ih*{value:.4f})':'min(ih,iw/{value:.4f})',"
                "scale=trunc(iw/2)*2:trunc(ih/2)*2"
            )
            try:
                proc = hidden_run(
                    ["ffmpeg", "-nostdin", "-y", "-ss", f"{at_s:.6f}", "-i", str(video),
                     "-map", "0:v:0", "-frames:v", "1", "-vf", crop,
                     "-f", "image2", "-update", "1", str(staged)],
                    capture_output=True, text=True, timeout=180,
                )
                if proc.returncode or not staged.is_file() or not staged.stat().st_size:
                    continue
                with Image.open(staged) as image:
                    image.load()
                    if image.format != "PNG" or min(image.size) <= 0:
                        continue
                    width, height = image.size
                fresh[ratio] = (staged, _sha256(staged), width, height)
            except (OSError, ValueError, TimeoutExpired):
                continue
        if _sha256(video) != video_sha:
            raise DeliverySelectionError("SELECTED_VIDEO_CHANGED: thumbnail source bytes changed")
        if not fresh:
            evidence["reason"] = "NO_CURRENT_FRAME"
            return {}, evidence
        prefix.mkdir(parents=True, exist_ok=True)
        written = {}
        for ratio, (staged, digest, width, height) in fresh.items():
            target = prefix / staged.name
            staged.replace(target)
            written[ratio] = str(target)
            evidence["images"][ratio] = {"sha256": digest, "width": width, "height": height}
        evidence["state"] = "CURRENT" if len(fresh) == len(THUMB_RATIOS) else "PARTIAL_CURRENT"
        return written, evidence


def _local_package_path(project: Path, ref: str) -> Path:
    """Resolve the package's logical reference only within this project."""
    if not isinstance(ref, str) or not ref.startswith("project://"):
        raise DeliverySelectionError("VIDEO_PACKAGE_REPACK_REQUIRED: expected project-relative media")
    relative = ref.removeprefix("project://")
    if (not relative or any(part in ("", ".", "..") for part in relative.split("/"))
            or any(char in relative for char in ("\\", ":"))):
        raise DeliverySelectionError("VIDEO_PACKAGE_PATH_INVALID: invalid project media reference")
    base = project.resolve()
    path = (base / relative).resolve()
    if not path.is_relative_to(base):
        raise DeliverySelectionError("VIDEO_PACKAGE_PATH_INVALID: media lies outside the project")
    return path


def _package_ref(project: Path, path: Path) -> str:
    return "project://" + path.resolve().relative_to(project.resolve()).as_posix()


def _caption_package_reference(project: Path) -> dict[str, str] | None:
    ref = "project://assets/captions/default.srt"
    path = _local_package_path(project, ref)
    if not path.is_file():
        return None
    return {"path": ref, "sha256": _sha256(path)}


def _verify_package_captions(project: Path, package: dict[str, Any]) -> None:
    if package.get("caption_source") != _caption_package_reference(project):
        raise DeliverySelectionError("STALE_VIDEO_CAPTION_SOURCE: current caption file changed; run pack again")


def _verify_thumbnails(project: Path, package: dict[str, Any]) -> dict[str, str]:
    thumbs = package.get("thumbnails") or {}
    if not thumbs:
        return {}
    evidence = package.get("thumbnail_evidence") or {}
    images = evidence.get("images") or {}
    sha = package.get("video_sha256")
    if (not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{64}", sha)
            or evidence.get("video_sha256") != sha
            or evidence.get("state") not in {"CURRENT", "PARTIAL_CURRENT"}
            or thumbs.keys() != images.keys()):
        raise DeliverySelectionError("STALE_VIDEO_THUMBNAILS: repack thumbnails for this exact video")
    try:
        current = _local_package_path(project, package["video"])
        if _sha256(current) != sha:
            raise DeliverySelectionError("STALE_VIDEO_THUMBNAILS: selected video bytes changed; run pack again")
        at_s = float(evidence["requested_s"])
        current_anchor = _hook_end(project)
        if not 0 <= at_s < float("inf"):
            raise ValueError
        if at_s != (current_anchor if current_anchor is not None else 0.0):
            raise DeliverySelectionError("STALE_VIDEO_THUMBNAILS: the requested frame time changed; run pack again")
        root = (project / DELIVERY_DIR / "thumbnails" / sha / f"at-{at_s:.6f}").resolve()
        for ratio, path in thumbs.items():
            if ratio not in THUMB_RATIOS:
                raise ValueError
            expected = root / f"frame-{ratio.replace(':', 'x')}.png"
            item = _local_package_path(project, path)
            if item != expected or _sha256(item) != images[ratio].get("sha256"):
                raise ValueError
    except DeliverySelectionError:
        raise
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, AttributeError):
        raise DeliverySelectionError("STALE_VIDEO_THUMBNAILS: a current frame changed; run pack again") from None
    return {ratio: str(_local_package_path(project, ref)) for ratio, ref in thumbs.items()}



def _category_sources(project: dict[str, Any], account: dict[str, Any]) -> tuple[str, str]:
    """Where a numeric platform category may come from, most specific first.

    Kept separate from the CLI flag so a project can declare its section once
    instead of every run retyping ``--tid``.
    """
    target = project.get("target") or {}
    project_value = str(
        project.get("bilibili_tid") or target.get("bilibili_tid") or ""
    ).strip()
    dna_value = str(
        account.get("bilibili_tid") or account.get("platform_bilibili_tid") or ""
    ).strip()
    return project_value, dna_value


def _resolve_tid(args: argparse.Namespace, project: dict[str, Any], account: dict[str, Any]) -> dict[str, str]:
    value, _source = video_delivery.resolve_category(
        "bilibili",
        cli_value=str(getattr(args, "tid", "") or ""),
        project_value=_category_sources(project, account)[0],
        dna_value=_category_sources(project, account)[1],
    )
    return {"category": value} if value else {}


def _apply_review_state(project_dir: Path, package: dict[str, Any]) -> dict[str, Any]:
    """Reuse one quality-bound human review. Approval is not publication."""
    selection = package["video_selection"]
    review = current_human_review(
        project_dir, ROOT, video=_local_package_path(project_dir, selection["target"]),
        selection=selection)
    reviewed = review["approved"]
    package["review_evidence"] = review
    package["video_review"] = "APPROVED_CURRENT_VIDEO" if reviewed else "AWAITING_VIDEO_REVIEW"
    for row in [package, *(package.get("platforms") or [])]:
        if row.get("state") in (video_package.STATE_READY, "AWAITING_VIDEO_REVIEW"):
            row["state"] = video_package.STATE_READY if reviewed else "AWAITING_VIDEO_REVIEW"
    return package


def _project_platform_copy(project: Path) -> tuple[dict[str, Any], dict[str, str]]:
    from contentops.workflow import copy_review

    # This optional file participates in the existing script-review fingerprint;
    # projects with no such file keep their historical script fingerprint.
    path = _local_package_path(project, "project://script/platform-copy.json")
    if not path.is_file():
        return {}, {"state": "MISSING"}
    gate = copy_review.status(project)
    proof = {"state": str(gate["state"]), "sha256": _sha256(path),
             "copy_sha256": str(gate.get("copy_sha256") or "")}
    if not gate.get("ok"):
        return {}, proof
    doc = _selection_record(path, "PROJECT_PLATFORM_COPY_INVALID: expected a platform-keyed JSON object")
    return doc, proof


def _requested_targets(account: dict[str, Any], raw: str, project_data: dict | None = None) -> list[str]:
    declared = video_package.targets(account)
    slot = (project_data or {}).get("video_slot")
    if slot is not None:
        if not isinstance(slot, dict) or slot.get("platform") not in declared:
            raise DeliverySelectionError("VIDEO_SLOT_PLATFORM_NOT_DECLARED")
        declared = [slot["platform"]]
    if not raw:
        return declared
    chosen = []
    for name in raw.split(","):
        pid = video_package.canonical_platform(name)
        if not pid or pid not in declared:
            raise DeliverySelectionError("VIDEO_PLATFORM_NOT_DECLARED: select a video platform in this account DNA")
        if pid not in chosen:
            chosen.append(pid)
    return chosen


def _load_or_pack(project_dir: Path, args: argparse.Namespace) -> dict[str, Any]:
    package_file = project_dir / DELIVERY_DIR / "video-package.json"
    if args.command in ("status", "dispatch") and package_file.is_file():
        package = _selection_record(package_file, "STALE_VIDEO_PACKAGE: run pack again")
        if package.get("path_contract") != "project-relative/v1":
            raise DeliverySelectionError("VIDEO_PACKAGE_REPACK_REQUIRED: run pack to replace legacy absolute paths")
        video, selection = _production_selection(project_dir)
        if (package.get("video_selection") != selection
                or package.get("video_sha256") != selection["sha256"]
                or package.get("video") != selection["target"]):
            raise DeliverySelectionError("STALE_VIDEO_PACKAGE: run pack for the selected version")
        measured = _selected_probe(project_dir, video)
        if measured["sha256"] != selection["sha256"]:
            raise DeliverySelectionError("SELECTED_VIDEO_CHANGED: review and grade the current output")
        stored_media = package.get("media") or {}
        if any(stored_media.get(key) != measured[key] for key in ("aspect", "width", "height", "geometry_basis")):
            raise DeliverySelectionError("VIDEO_PACKAGE_REPACK_REQUIRED: cached display geometry is not current")
        # Keep native acceptance bound to the existing explicit variant; re-run the native
        # storyboard/QC/approval gate instead of trusting the package's cached label.
        requested = getattr(args, "variant", None) or (package.get("variant_selection") or {}).get("requested")
        if requested:
            package["variant_selection"] = _validate_requested_variant(
                project_dir, video, selection, measured, requested)
        else:
            package.pop("variant_selection", None)
        _verify_package_captions(project_dir, package)
        _verify_thumbnails(project_dir, package)
        current_project = _project_yaml(project_dir)
        current_account = _account_for(project_dir, current_project)
        rows = package.get("platforms") or []
        recorded = [r["platform_id"] for r in rows]
        allowed = _requested_targets(current_account, "", current_project)
        if (package.get("account") != current_account.get("slug")
                or (current_project.get("id") and package.get("project") != str(current_project["id"]))
                or not set(recorded) <= set(allowed)):
            raise DeliverySelectionError("STALE_VIDEO_PLATFORM_SCOPE: account or eligible platforms changed")
        if args.command == "status" and getattr(args, "platforms", "") and (
                _requested_targets(current_account, args.platforms, current_project) != recorded):
            raise DeliverySelectionError("VIDEO_PACKAGE_SCOPE_CHANGED: run pack for the requested subset")
        copy, proof = _project_platform_copy(project_dir)
        if proof != package.get("platform_copy_review"):
            raise DeliverySelectionError("STALE_VIDEO_PLATFORM_COPY: run pack using the current reviewed copy")
        fresh = video_package.build(project_id=str(package["project"]), account=current_account,
                                    media=measured, platforms=recorded, project_copy=copy,
                                    native_bilibili_horizontal=requested == "horizontal",
                                    thumbnails=package.get("thumbnails"),
                                    supplied_args=package.get("supplied_args"), hook_s=_hook_end(project_dir))
        if any(old.get("metadata") != new["metadata"] for old, new in zip(rows, fresh["platforms"])):
            raise DeliverySelectionError("STALE_VIDEO_PLATFORM_COPY: the cached platform text no longer matches")
        raw = _selection_record(package_file, "VIDEO_PACK_REQUIRED")
        # Recompute shaping blockers too; a cached editable state is never authority.
        package.update({k: fresh[k] for k in ("state", "platforms", "blockers")})
        package["media"].update({key: fresh["media"][key]
                                 for key in ("video_timeline", "audio_timeline", "duration_s")})
        package = _apply_review_state(project_dir, package)
        if args.command == "dispatch":
            _stored_delivery(project_dir, raw)
            if package != raw:
                raise DeliverySelectionError("VIDEO_PACK_REVIEW_CHANGED: run pack for the current reviewed edition")
        return package
    if args.command == "dispatch":
        # Preserve an earlier, more useful selection/variant refusal without
        # building derivatives or dispatching an unpersisted local package.
        pack(project_dir, argparse.Namespace(**{**vars(args), "command": "plan"}))
        raise DeliverySelectionError("VIDEO_PACK_REQUIRED: prepare the current local package first")
    return pack(project_dir, args)


def pack(project_dir: Path, args: argparse.Namespace) -> dict[str, Any]:
    data = _project_yaml(project_dir)
    account = _account_for(project_dir, data)
    from contentops.platforms.adaptation import is_video_slot_project
    if is_video_slot_project(project_dir, data):
        from contentops.platforms.adaptation import video_slot_context, AdaptationError
        try:
            video_slot_context(project_dir, ROOT)
        except (AdaptationError, OSError, ValueError, TypeError):
            raise DeliverySelectionError("VIDEO_SLOT_CONTEXT_CHANGED: recheck the current shared source") from None
    targets = _requested_targets(account, getattr(args, "platforms", ""), data)
    project_copy, copy_proof = _project_platform_copy(project_dir)
    diagnostic = getattr(args, "diagnostic_video", "")
    if diagnostic:
        if args.command != "plan":
            raise DeliverySelectionError("DIAGNOSTIC_ONLY: an unreviewed video is only available in plan")
        video = _named_final(project_dir, diagnostic)
        selection = {"scope": "DIAGNOSTIC_ONLY", "target": f"project://final/{video.name}"}
    else:
        video, selection = _production_selection(project_dir)
    media = _probe(video) if diagnostic else _selected_probe(project_dir, video)
    if not diagnostic and media["sha256"] != selection["sha256"]:
        raise DeliverySelectionError("SELECTED_VIDEO_CHANGED: review and grade the current output")
    request = getattr(args, "variant", None)
    derivative = (((account.get("render") or {}).get("canvas") or {}).get("derivative") or {})
    if (not diagnostic and targets == ["bilibili"] and derivative.get("platform") == "bilibili"
            and derivative.get("orientation") == "horizontal" and not request):
        request = "horizontal"
    variant_selection = _validate_requested_variant(project_dir, video, selection, media, request)
    caption_source = _caption_package_reference(project_dir)
    hook = _hook_end(project_dir)

    delivery = project_dir / DELIVERY_DIR
    write_derivatives = getattr(args, "command", None) != "plan"
    thumbnails: dict[str, str] = {}
    thumbnail_evidence = None
    if write_derivatives and getattr(args, "thumbnails", False):
        thumbnails, thumbnail_evidence = _extract_thumbnails(
            video, delivery / "thumbnails", hook if hook is not None else 0.0, media)

    horizontal: dict[str, Any] = {}
    if write_derivatives and getattr(args, "horizontal", False):
        horizontal = _horizontal_variant(video, delivery / "horizontal")
        horizontal["selection_scope"] = "DIAGNOSTIC_ONLY"

    thumbnails = {key: _package_ref(project_dir, Path(value)) for key, value in thumbnails.items()}
    if horizontal.get("path"):
        horizontal["path"] = _package_ref(project_dir, Path(horizontal["path"]))
    media["path"] = selection["target"]
    supplied = _resolve_tid(args, data, account)

    package = video_package.build(
        project_id=str(data.get("id") or project_dir.name),
        account=account,
        platforms=targets, project_copy=project_copy,
        native_bilibili_horizontal=not diagnostic and (variant_selection or {}).get("actual") == "horizontal",
        media=media,
        thumbnails=thumbnails,
        supplied_args=supplied,
        hook_s=hook,
    )
    package["platform_copy_review"] = copy_proof
    package["generated_at"] = _stamp()
    package["supplied_args"] = dict(supplied)
    package["path_contract"] = "project-relative/v1"
    package["caption_source"] = caption_source
    package.setdefault("media", {})["path"] = media["path"]
    package["video"] = media["path"]
    package["video_sha256"] = media["sha256"]
    package["video_selection"] = selection
    if variant_selection:
        package["variant_selection"] = variant_selection
    if diagnostic:
        package["state"] = "DIAGNOSTIC_ONLY"
        for entry in package.get("platforms") or []:
            entry["state"] = "DIAGNOSTIC_ONLY"
    package["thumbnail_kind"] = "MECHANICAL_FRAME_CROP" if thumbnails else "NONE"
    package["thumbnails"] = thumbnails
    if thumbnail_evidence is not None:
        package["thumbnail_evidence"] = thumbnail_evidence
    if horizontal:
        package["horizontal"] = horizontal
    package["source_platforms"] = list(account.get("platforms") or [])
    package["derived_platforms"] = list(account.get("derived_platforms") or [])
    return package if diagnostic else _apply_review_state(project_dir, package)


def _delivery_summary(package: dict[str, Any], package_sha: str,
                      platform_shas: dict[str, str]) -> dict[str, Any]:
    summary = {
        "schema": "contentops.video-delivery/v1",
        "project": package.get("project"),
        "content_id": package.get("project"),
        "package_sha256": package_sha,
        "platform_file_sha256": platform_shas,
        "built_at": package.get("generated_at"),
        "path_contract": package.get("path_contract"),
        "account": package.get("account"),
        "state": package.get("state"),
        "video_sha256": package.get("video_sha256"),
        "video_selection": package.get("video_selection"),
        "video_review": package.get("video_review"),
        "review_evidence": package.get("review_evidence"),
        "platform_copy_review": package.get("platform_copy_review"),
        "variant_selection": package.get("variant_selection"),
        "media": package.get("media"),
        "caption_source": package.get("caption_source"),
        "thumbnail_kind": package.get("thumbnail_kind"),
        "thumbnails": package.get("thumbnails") or {},
        "thumbnail_evidence": package.get("thumbnail_evidence"),
        "horizontal": package.get("horizontal") or {},
        "publish_authorized": False,
        "production_ready": False,
        "platforms": [
            {
                "platform_id": e["platform_id"],
                "state": e["state"],
                "blockers": [i for i in e["issues"] if i["severity"] == video_specs.ISSUE_BLOCKER],
                "warnings": [i for i in e["issues"] if i["severity"] == video_specs.ISSUE_WARNING],
            }
            for e in package.get("platforms") or []
        ],
        "generated_at": package.get("generated_at"),
    }
    return summary


def _stored_delivery(project: Path, raw: dict[str, Any]) -> dict[str, Any]:
    """Verify the existing aggregate and exact per-platform local products."""
    from contentops.workflow.m5_transaction import _safe, VideoTransactionError
    try:
        package_path = _safe(project, f"{DELIVERY_DIR}/video-package.json")
        receipt_path = _safe(project, "receipts/video-delivery.json")
        summary = _selection_record(receipt_path, "VIDEO_PACK_RECEIPT_REQUIRED: run pack")
        if _selection_record(package_path, "VIDEO_PACK_REQUIRED") != raw:
            raise DeliverySelectionError("VIDEO_PACK_RECEIPT_STALE: current package changed")
        hashes = {}
        for entry in raw.get("platforms") or []:
            pid = entry.get("platform_id")
            if pid not in video_specs.platform_ids() or pid in hashes:
                raise DeliverySelectionError("VIDEO_PACK_SCOPE_INVALID")
            entry_path = _safe(project, f"{DELIVERY_DIR}/{pid}.json")
            if _selection_record(entry_path, "VIDEO_PACK_PLATFORM_FILE_REQUIRED: run pack") != entry:
                raise DeliverySelectionError("VIDEO_PACK_PLATFORM_FILE_STALE: run pack")
            hashes[pid] = _sha256(entry_path)
        if not hashes:
            raise DeliverySelectionError("VIDEO_PACK_SCOPE_INVALID")
        expected = _delivery_summary(raw, _sha256(package_path), hashes)
        if summary != expected:
            raise DeliverySelectionError("VIDEO_PACK_RECEIPT_STALE: run pack for this exact edition")
        return summary
    except (OSError, ValueError, TypeError, KeyError, AttributeError, VideoTransactionError) as exc:
        raise DeliverySelectionError("VIDEO_PACK_RECEIPT_STALE: unreadable or unsafe local package") from None


def _write(project_dir: Path, package: dict[str, Any]) -> dict[str, Any]:
    from contentops.workflow.m5_transaction import _atomic_json, _safe, _dir
    project_dir = project_dir.resolve(strict=True)
    package_path = _safe(project_dir, f"{DELIVERY_DIR}/video-package.json")
    receipt_path = _safe(project_dir, "receipts/video-delivery.json")
    if package_path.is_file():
        try:
            previous = _selection_record(package_path, "VIDEO_PACK_REQUIRED")
            if ({k: v for k,v in previous.items() if k != "generated_at"}
                    == {k: v for k,v in package.items() if k != "generated_at"}):
                return _stored_delivery(project_dir, previous)
        except DeliverySelectionError:
            pass
    _dir(project_dir, Path(DELIVERY_DIR))
    _dir(project_dir, Path("receipts"))
    # The summary is promoted last; an interrupted multi-file write never
    # presents an old summary as matching the new local assets.
    hashes = {}
    for entry in package.get("platforms") or []:
        pid = entry["platform_id"]
        if pid not in video_specs.platform_ids() or pid in hashes:
            raise DeliverySelectionError("VIDEO_PACK_SCOPE_INVALID")
        entry_path = _safe(project_dir, f"{DELIVERY_DIR}/{pid}.json")
        _atomic_json(entry_path, entry)
        hashes[pid] = _sha256(entry_path)
    _atomic_json(package_path, package)
    summary = _delivery_summary(package, _sha256(package_path), hashes)
    _atomic_json(receipt_path, summary)
    return summary


_NEXT_ACTIONS = {
    "PREPARED": ("RESEARCH_AND_CREATOR_GRILL", "完成本槽证据研究、本人观点质询和签审后进入制作"),
    "PREPARED_EVIDENCE_REQUIRED": ("RECONCILE_SOURCE_EVIDENCE", "补真实证据或收窄并重新批准母 Brief"),
    "NEEDS_PRODUCTION": ("PRODUCE_STRICT", "经现有 make_content.py 正式制作当前目标并实际质检"),
    "AWAITING_VIDEO_REVIEW": ("REVIEW_CURRENT_VIDEO", "打开当前成片及接触表，具名填完整评分并明确批准或返工"),
    "NEEDS_LOCAL_PACK": ("PACK_CURRENT_VIDEO", "使用 video_deliver.py pack 生成当前唯一平台本地交付包"),
    "LOCAL_HANDOFF_READY": ("OPEN_NATIVE_EDITOR", "由本人核对当前本地包并手工操作平台编辑器；不自动发布"),
    "PLATFORM_REQUIREMENTS_BLOCKED": ("FIX_PLATFORM_REQUIREMENTS", "补本期平台文案、封面、分类或明确画幅要求"),
    "PUBLICATION_RECONCILE": ("RECONCILE_PUBLICATION", "先核对旧发布或未知外部结果，不重复投递"),
    "PUBLICATION_RECORDED": ("COLLECT_METRICS", "按既有同龄窗口整理真实平台指标；未取得保留未知"),
    "METRICS_REVIEW_AVAILABLE": ("REVIEW_METRIC_WINDOWS", "审查现有同龄指标及实际需求反馈，不推断未经验证的收益"),
    "BLOCKED": ("RESOLVE_CURRENT_BLOCKER", "核对当前项目/母源/文件/回执阻断，不沿用旧审批"),
}


def _status_step(row: dict, stage: str, reason: str = "") -> dict:
    action, detail = _NEXT_ACTIONS[stage]
    return {**row, "workflow_stage": stage, "next_action": {"action": action, "detail": detail},
            "next": detail, **({"reason": reason} if reason else {}),
            "publish_authorized": False, "production_ready": False}


def _publication_status(project: Path, platform: str, summary: dict) -> dict:
    """Read only the existing human backfill receipt, exact current edition.

    Older video-published files / unknown transport results are kept as
    reconciliation prompts, never used as evidence that this cut is posted.
    """
    from contentops.publish import backfill
    from contentops.workflow.m5_transaction import _safe, VideoTransactionError
    alias = "xiaohongshu" if platform == "xiaohongshu_video" else platform
    content_id = summary.get("content_id") or project.name
    state = {"state": "NOT_RECORDED", "live_verified": False}
    try:
        receipt_dir = _safe(project, "receipts/publish_backfill", directory=True)
        candidate = backfill._receipt_path(receipt_dir, alias, content_id)
        path = _safe(project, candidate.relative_to(project))
        old = _safe(project, f"receipts/video-published-{platform}.json")
        dispatch = _safe(project, f"{DELIVERY_DIR}/dispatch-plan.json")
        if path.is_file():
            record = _selection_record(path, "VIDEO_PUBLICATION_UNREADABLE")
            binding = record.get("video_binding")
            if (record.get("schema") != backfill.SCHEMA
                    or record.get("status") not in {backfill.STATUS_RECORDED, backfill.STATUS_VERIFIED}
                    or record.get("platform") != alias or record.get("content_id") != content_id
                    or not isinstance(binding, dict) or binding.get("platform_id") != platform
                    or binding.get("account_slug") != summary.get("account")
                    or binding.get("package_sha256") != summary.get("package_sha256")
                    or binding.get("review_sha256") != (summary.get("review_evidence") or {}).get("review_sha256")
                    or (record.get("published_version") or {}).get("artifact_sha256") != summary.get("video_sha256")
                    or record.get("package_receipt_ref") != "receipts/video-delivery.json"
                    or video_delivery.canonical_video_url(platform, record.get("post_url")) != record.get("post_url")):
                return {**state, "state": "UNBOUND_OR_STALE", "reason": "VIDEO_PUBLICATION_RECONCILE"}
            # A historical timestamp without its original UTC offset cannot
            # safely define an observation cohort. The generic legacy parser
            # otherwise silently assigns UTC to a naive local time.
            import platform_learning_loop as learning
            publication_time=learning._date(record.get("published_at"))
            confirmed_time=learning._date(record.get("confirmed_at"))
            checked = record.get("readback") or {}
            checked_time=learning._date(checked.get("checked_at")) if checked else None
            if (publication_time is None or confirmed_time is None or confirmed_time < publication_time
                    or (checked and (checked_time is None or checked_time < publication_time))):
                return {**state,"state":"UNBOUND_OR_STALE","reason":"VIDEO_PUBLICATION_TIMEZONE_RECONCILE"}
            # Reuse the same named-person / timestamp / URL validation, without writing.
            backfill._validate(record | {"artifact_sha256": summary["video_sha256"]},
                               now=datetime.now(timezone.utc))
            if checked.get("status") in {"FAILED", "UNAVAILABLE"}:
                return {**state, "state": "READBACK_UNCONFIRMED", "reason": "VIDEO_PUBLICATION_RECONCILE"}
            return {"state": "PUBLISHED_MANUAL_READBACK_RECORDED" if (
                        record["status"] == backfill.STATUS_VERIFIED and checked.get("status") == "VERIFIED")
                    else "PUBLISHED_OPERATOR_RECORDED",
                    "live_verified": False, "content_id": content_id, "account": summary["account"],
                    "platform": platform, "url": record["post_url"], "published_at": record["published_at"]}
        if old.is_file():
            return {**state, "state": "LEGACY_UNBOUND", "reason": "VIDEO_PUBLICATION_RECONCILE"}
        if dispatch.is_file():
            attempt = _selection_record(dispatch, "VIDEO_DISPATCH_UNREADABLE")
            if attempt.get("execute") is True and any(
                    row.get("platform_id") == platform and row.get("outcome") not in {"REFUSED", "PACKAGE_ONLY"}
                    for row in attempt.get("results") or [] if isinstance(row, dict)):
                return {**state, "state": "EXTERNAL_RESULT_UNKNOWN", "reason": "VIDEO_PUBLICATION_RECONCILE"}
    except (OSError, ValueError, TypeError, AttributeError, backfill.BackfillError,
            DeliverySelectionError, VideoTransactionError):
        return {**state, "state": "UNBOUND_OR_STALE", "reason": "VIDEO_PUBLICATION_RECONCILE"}
    return state


def _metric_windows(project: Path, publication: dict, metrics_dir: Path | None) -> dict:
    """Read the existing same-age local data only when explicitly selected."""
    unknown = {"state": "UNKNOWN", "windows": {window: "UNKNOWN" for window in ("T+24H", "T+72H", "T+7D")}}
    if not metrics_dir:
        # Legacy exports do not bind current package version or cohort.
        if (project / "receipts/metrics-review.json").is_file():
            unknown["reason"] = "LEGACY_METRICS_UNBOUND"
        return unknown
    import platform_learning_loop as learning
    try:
        directory = Path(metrics_dir)
        learning._local_guard(directory)
        index = learning._load(directory / "content-index.csv", learning.INDEX_COLUMNS)
        snapshots = learning._load(directory / "metric-snapshots.csv", learning.SNAPSHOT_COLUMNS)
        matches = [row for row in index if row["content_id"] == publication["content_id"]
                   and video_package.canonical_platform(row["platform"]) == publication["platform"]
                   and row["account_alias"] == publication["account"]
                   and row["content_format"] == "video"]
        if (len(matches) != 1 or matches[0]["publish_status"] not in learning.VALID_STATUS
                or matches[0]["post_url"] != publication["url"]
                or learning._date(matches[0]["published_at"]) != learning._date(publication["published_at"])):
            return {**unknown, "reason": "CURRENT_CONTENT_INDEX_REQUIRED"}
        record = matches[0]
        now = datetime.now(timezone.utc)
        published = learning._date(record["published_at"])
        if published is None:
            return unknown
        age = (now - published).total_seconds()/3600
        windows = {}
        names = (*learning.METRICS, "likes", "comments", "avg_watch_time", "completion_or_retention")
        for window, (low, high) in learning.WINDOW_HOURS.items():
            rows = [row for row in snapshots if row["content_id"] == publication["content_id"]
                    and video_package.canonical_platform(row["platform"]) == publication["platform"]
                    and row["account_alias"] == publication["account"]
                    and row["content_format"] == "video" and row["post_url"] == publication["url"]
                    and row["window"] == window]
            if rows:
                definitions = set()
                valid = True
                for row in rows:
                    observed = learning._date(row["observed_at"])
                    definition = row["metric_definition_version"]
                    if (observed is None or observed > now
                            or not low <= (observed-published).total_seconds()/3600 <= high
                            or learning._date(row["published_at"]) != published
                            or row["experiment_id"] != record["experiment_id"]
                            or row["data_access"] not in {"available", "partial"}
                            or row["metric_source"] not in {"native_manual", "native_export", "official_api", "api_public"}
                            or not definition or definition in definitions
                            or any(row.get(name) and learning._metric(row.get(name)) is None for name in names)
                            or not any(learning._metric(row.get(name)) is not None for name in names)):
                        valid = False
                        break
                    definitions.add(definition)
                windows[window] = "OBSERVED" if valid else "RECONCILE"
            else:
                windows[window] = "NOT_DUE" if age < low else "DUE_MISSING" if age > high else "DUE"
        return {"state": "RECONCILE" if "RECONCILE" in windows.values() else
                "OBSERVED" if any(v == "OBSERVED" for v in windows.values()) else "UNKNOWN",
                "windows": windows, "inference": "none"}
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError):
        return {**unknown, "reason": "METRICS_INPUT_UNAVAILABLE"}


def _inspect_locked(project: Path, args: argparse.Namespace, metrics_dir: Path | None = None) -> dict:
    """One read-only current verdict for CLI status, the mother index and ops brief."""
    row = {"schema": "contentops.video-current-status/v1", "project": project.name,
           "state": "BLOCKED", "local_handoff_ready": False, "video_review": "NOT_RUN"}
    from contentops.platforms.adaptation import is_video_slot_project, video_slot_context, AdaptationError
    try:
        data = _project_yaml(project)
        account = _account_for(project, data)
        row["account"] = account.get("slug")
        targets = _requested_targets(account, getattr(args,"platforms",""), data)
        row["platform_ids"] = targets
        if is_video_slot_project(project, data):
            context = video_slot_context(project, ROOT)
            if context["brief_evidence_state"] != "READY":
                return _status_step(row, "PREPARED_EVIDENCE_REQUIRED", "VIDEO_SLOT_EVIDENCE_REQUIRED")
            from contentops.platforms.adaptation import require_video_slot_inputs
            try:
                require_video_slot_inputs(project, ROOT)
            except AdaptationError as exc:
                return _status_step(row, "PREPARED", str(exc))
        video, selection = _production_selection(project)
        row.update(video_selection=selection, video_sha256=selection["sha256"])
        review = _apply_review_state(project, {"video_selection": selection})
        row.update(video_review=review["video_review"], review_evidence=review["review_evidence"])
        path = project / DELIVERY_DIR / "video-package.json"
        if path.is_file():
            raw = _selection_record(path, "STALE_VIDEO_PACKAGE: run pack again")
            package = _load_or_pack(project, args)
            stored = None
            try:
                stored = _stored_delivery(project, raw)
            except DeliverySelectionError as exc:
                if review["video_review"] == "APPROVED_CURRENT_VIDEO":
                    return _status_step(row, "NEEDS_LOCAL_PACK", str(exc))
            if stored is not None and raw == package:
                row.update(stored)
                row["schema"] = "contentops.video-current-status/v1"
                row["local_handoff_ready"] = stored["state"] == video_package.STATE_READY
                if not row["local_handoff_ready"]:
                    return _status_step(row, "AWAITING_VIDEO_REVIEW" if review["video_review"]!="APPROVED_CURRENT_VIDEO"
                                        else "PLATFORM_REQUIREMENTS_BLOCKED",
                                        review["review_evidence"]["reason"] if review["video_review"]!="APPROVED_CURRENT_VIDEO" else "PLATFORM_PACKAGE_BLOCKED")
                current_targets = []
                for entry in package["platforms"]:
                    pub = _publication_status(project, entry["platform_id"], stored)
                    windows = _metric_windows(project, pub, metrics_dir) if pub["state"].startswith("PUBLISHED_") else {
                        "state": "UNKNOWN", "windows": {key:"UNKNOWN" for key in ("T+24H","T+72H","T+7D")}}
                    step = ("METRICS_REVIEW_AVAILABLE" if windows["state"] == "OBSERVED" and pub["state"].startswith("PUBLISHED_")
                            else "PUBLICATION_RECORDED" if pub["state"].startswith("PUBLISHED_")
                            else "LOCAL_HANDOFF_READY" if pub["state"] == "NOT_RECORDED"
                            else "PUBLICATION_RECONCILE")
                    current_targets.append(_status_step({"platform_id": entry["platform_id"],
                                            "publication": pub, "metrics": windows,
                                            "local_handoff_ready": step == "LOCAL_HANDOFF_READY"}, step))
                row["targets"] = current_targets
                # One slot has one action. Legacy multi-target packages retain
                # one next action per target; no aggregate approval of another.
                if len(current_targets) == 1:
                    step = current_targets[0]["workflow_stage"]
                elif any(x["workflow_stage"]=="PUBLICATION_RECONCILE" for x in current_targets):
                    step = "PUBLICATION_RECONCILE"
                elif any(x["workflow_stage"]=="LOCAL_HANDOFF_READY" for x in current_targets):
                    step = "LOCAL_HANDOFF_READY"
                else:
                    step = "PUBLICATION_RECORDED"
                row["local_handoff_ready"] = step == "LOCAL_HANDOFF_READY"
                if step != "LOCAL_HANDOFF_READY":
                    row["state"] = step
                return _status_step(row, step)
        else:
            package = pack(project, argparse.Namespace(**{**vars(args), "command": "plan"}))
        # A local plan/current review is useful, but not a durable current pack.
        row.update({k:package[k] for k in ("thumbnails","media","video_selection","video_sha256",
                    "video_review","review_evidence","platforms","caption_source","thumbnail_evidence")
                    if k in package})
        if review["video_review"] != "APPROVED_CURRENT_VIDEO":
            return _status_step(row, "AWAITING_VIDEO_REVIEW", review["review_evidence"]["reason"])
        if package.get("state") == "BLOCKED":
            return _status_step(row, "PLATFORM_REQUIREMENTS_BLOCKED", "PLATFORM_PACKAGE_BLOCKED")
        row["state"] = "PACK_REQUIRED"
        return _status_step(row, "NEEDS_LOCAL_PACK", "VIDEO_PACK_REQUIRED: write the current reviewed local package")
    except DeliverySelectionError as exc:
        reason = str(exc)
        stage = ("AWAITING_VIDEO_REVIEW" if reason.startswith("VIDEO_REVIEW_REQUIRED")
                 else "NEEDS_PRODUCTION" if reason.startswith("VIDEO_SELECTION_REQUIRED") else "BLOCKED")
        return _status_step(row, stage, reason)
    except (AdaptationError, OSError, ValueError, TypeError, KeyError, AttributeError):
        return _status_step(row, "BLOCKED", "VIDEO_CURRENT_CONTEXT_INVALID")


def inspect_video_status(project: Path, *, platforms: str = "", variant: str | None = None,
                         tid: str = "", metrics_dir: Path | None = None) -> dict:
    """Public read-only query. Never builds thumbnails, packages or receipts."""
    from contentops.workflow.m5_transaction import packaging, VideoTransactionError
    project = Path(project).resolve()
    args = argparse.Namespace(command="status", platforms=platforms, variant=variant, tid=tid,
                              diagnostic_video="", thumbnails=False, horizontal=False)
    try:
        with packaging(project, write=False):
            return _inspect_locked(project, args, metrics_dir)
    except (OSError, VideoTransactionError) as exc:
        return _status_step({"project":project.name, "state":"BLOCKED",
                             "local_handoff_ready":False}, "BLOCKED", str(exc))


def dispatch_exit_code(payload: dict[str, Any], execute_requested: bool) -> int:
    """Return 0 only when an execution request actually succeeded.

    A dry run (no ``--execute``) merely builds the argv and is a success. Once
    ``--execute`` is set, success means every selected platform reached
    ``UPLOADER_EXIT_0``. A refusal (no grant, no login, uploader missing, package
    blocker) or an uploader failure returns non-zero, so automation cannot
    mistake a dispatch that never happened for a published work. This is the
    fail-closed signal beside the per-platform detail already recorded in the
    dispatch receipt.
    """
    if not execute_requested:
        return 0
    results = payload.get("results") or []
    if not results:
        return DISPATCH_REFUSED_EXIT
    if all(row.get("outcome") == DISPATCH_SUCCESS for row in results):
        return 0
    return DISPATCH_REFUSED_EXIT


def dispatch(project_dir: Path, package: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    requested_variant = getattr(args, "variant", None)
    variant = package.get("variant_selection") or {}
    resolved_video: Path | None = None
    resolved_selection: dict[str, Any] | None = None
    if requested_variant:
        video, selection = _production_selection(project_dir)
        if (package.get("video_selection") != selection or package.get("video") != selection["target"]
                or package.get("video_sha256") != selection["sha256"]):
            raise DeliverySelectionError("STALE_VIDEO_PACKAGE: run pack for the selected version")
        media = _selected_probe(project_dir, video)
        if media["sha256"] != selection["sha256"]:
            raise DeliverySelectionError("SELECTED_VIDEO_CHANGED: review and grade the current output")
        variant = _validate_requested_variant(project_dir, video, selection, media, requested_variant)
        resolved_video, resolved_selection = video, selection
    if package.get("path_contract") != "project-relative/v1":
        raise DeliverySelectionError("VIDEO_PACKAGE_REPACK_REQUIRED: run pack before handoff")
    local_video = _local_package_path(project_dir, package.get("video"))
    if not local_video.is_file():
        raise DeliverySelectionError("SELECTED_VIDEO_MISSING: restore the selected media")
    if package.get("video_selection") and _sha256(local_video) != package.get("video_sha256"):
        raise DeliverySelectionError("SELECTED_VIDEO_CHANGED: review and grade the current output")
    # The variant target is resolved before any digest is compared with the
    # grant. bind_sha256 then describes the exact bytes build_command receives
    # (vertical or horizontal), never the primary package field alone.
    target_video = resolved_video or local_video
    if resolved_video is not None and local_video.resolve() != resolved_video.resolve():
        raise DeliverySelectionError(
            "SELECTED_VIDEO_CHANGED: the resolved variant is not the packaged target")
    bind_sha256 = (_sha256(target_video)
                   if package.get("video_selection") or resolved_selection is not None
                   else str(package.get("video_sha256") or ""))
    if resolved_selection is not None and bind_sha256 != resolved_selection["sha256"]:
        raise DeliverySelectionError("SELECTED_VIDEO_CHANGED: review and grade the current output")
    _verify_package_captions(project_dir, package)
    thumbnails = _verify_thumbnails(project_dir, package)
    grant = video_delivery.load_grant(Path(args.grant) if args.grant else None)
    grant_verified = True
    grant_reasons: list[str] = []
    # A grant file is a claim, not authority. Verify the parts the consumer owns
    # (named issuer, unexpired, digest-bound to the exact bytes resolved above)
    # before it may enable execution; an unverified claim is treated as no
    # grant, so authorize refuses and the uploader never runs.
    if args.grant:
        grant_verified, grant_reasons = video_delivery.verify_delivery_grant(
            grant, video_sha256=bind_sha256)
        if not grant_verified:
            grant = {}
    wanted = [video_package.canonical_platform(p) or p.strip() for p in (args.platforms or "").split(",") if p.strip()]
    entries = {e["platform_id"]: e for e in package.get("platforms") or []}
    chosen = wanted or list(entries)

    account_name = args.account or package.get("account") or "default"
    executable, resolution = _resolve_uploader(args.sau_cmd)
    results: list[dict[str, Any]] = []

    variant_file = str(target_video)
    variant_note = variant.get("actual") or "SELECTED_PRIMARY"

    # The packer already resolved a category from project/DNA. A flag on this
    # invocation wins, because the operator is looking at the video right now.
    supplied = dict(package.get("supplied_args") or {})
    if getattr(args, "tid", ""):
        supplied["category"] = str(args.tid)

    for pid in chosen:
        entry = entries.get(pid)
        if not entry:
            results.append({"platform_id": pid, "outcome": "REFUSED",
                            "reasons": ["NOT_IN_PACKAGE: 该平台不在本次投递包内"]})
            continue

        ready, expected = video_delivery.cookie_present(SAU_ROOT, pid, account_name)
        argv = video_delivery.build_command(
            pid,
            executable=executable,
            account=account_name,
            video=variant_file,
            metadata=entry["metadata"],
            thumbnails=thumbnails,
            supplied_args=supplied,
            draft=bool(args.draft),
            headed=bool(args.headed),
        )
        decision = video_delivery.authorize(
            pid,
            package_state=entry["state"],
            publish_authorized_claim=bool(package.get("publish_authorized")),
            execute_requested=bool(args.execute),
            grant=grant,
            draft_requested=bool(args.draft),
            cookie_ready=ready,
            cookie_expected=str(expected),
            command=argv,
        )
        row = decision.to_dict()
        row["cookie_expected"] = str(expected)
        row["cookie_present"] = ready
        row["uploader_executable"] = executable
        row["uploader_resolution"] = resolution
        row["variant"] = variant_note

        if decision.executable:
            if resolution == "not_found":
                row["outcome"] = "REFUSED"
                row["reasons"] = list(row["reasons"]) + [
                    "UPLOADER_NOT_INSTALLED: 找不到上传器；"
                    "在 .runtime/sau 用 3.10 建 venv 后 uv pip install -e ."
                ]
            else:
                proc = hidden_run(list(decision.command), cwd=str(SAU_ROOT),
                                  capture_output=True, text=True, timeout=args.timeout)
                row["exit_code"] = proc.returncode
                row["outcome"] = "UPLOADER_EXIT_0" if proc.returncode == 0 else "UPLOADER_FAILED"
                row["stdout_tail"] = (proc.stdout or "")[-800:]
                row["stderr_tail"] = (proc.stderr or "")[-800:]
                row["published_url"] = None
                row["url_note"] = "上传器不回传 URL；发布真实性只能由人工回填真实链接确认"
        results.append(row)

    payload = {
        "schema": "contentops.video-dispatch/v1",
        "project": package.get("project"),
        "execute": bool(args.execute),
        "grant_file": str(args.grant) if args.grant else "",
        "grant_verified": grant_verified,
        "grant_reasons": list(grant_reasons),
        "results": results,
        "generated_at": _stamp(),
    }
    delivery = project_dir / DELIVERY_DIR
    delivery.mkdir(parents=True, exist_ok=True)
    (delivery / "dispatch-plan.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return payload


def login(platform_id: str, account: str, args: argparse.Namespace) -> dict[str, Any]:
    """Open the uploader's own login flow so a human can scan once.

    Cookie state is the one thing this pipeline cannot manufacture: every
    supported platform authenticates with a QR code or a password prompt. The
    uploader already implements that flow, so this command only locates the
    binary, keeps the browser visible and records what happened.
    """
    executable, resolution = _resolve_uploader(args.sau_cmd)
    if resolution == "not_found":
        return {"status": "BLOCKED",
                "reason": "UPLOADER_NOT_INSTALLED: 找不到上传器；先在 .runtime/sau 用 3.10 建 venv 并安装"}

    upstream = str(video_specs.uploader(platform_id)["platform"])
    argv = [executable, upstream, "login", "--account", account, "--headed"]
    print(f"RUNNING (可见窗口，需人工扫码): {' '.join(argv)}", flush=True)
    proc = interactive_run(argv, cwd=str(SAU_ROOT))
    ready, expected = video_delivery.cookie_present(SAU_ROOT, platform_id, account)
    return {
        "platform_id": platform_id,
        "upstream_platform": upstream,
        "exit_code": proc.returncode,
        "cookie_expected": str(expected),
        "cookie_present": ready,
        "status": "LOGIN_RECORDED" if ready else "LOGIN_NOT_CONFIRMED",
        "note": "只有 cookie 文件真实落盘才算登录成功；退出码 0 不算",
    }


def check(platform_id: str, account: str, args: argparse.Namespace) -> dict[str, Any]:
    """Ask the uploader whether the stored login still works."""
    executable, resolution = _resolve_uploader(args.sau_cmd)
    if resolution == "not_found":
        return {"status": "BLOCKED", "reason": "UPLOADER_NOT_INSTALLED"}
    upstream = str(video_specs.uploader(platform_id)["platform"])
    proc = hidden_run(
        [executable, upstream, "check", "--account", account],
        cwd=str(SAU_ROOT), capture_output=True, text=True, timeout=args.timeout,
    )
    ready, expected = video_delivery.cookie_present(SAU_ROOT, platform_id, account)
    return {
        "platform_id": platform_id,
        "exit_code": proc.returncode,
        "cookie_present": ready,
        "cookie_expected": str(expected),
        "output_tail": ((proc.stdout or "") + (proc.stderr or ""))[-600:],
        "status": "LOGIN_VALID" if proc.returncode == 0 and ready else "LOGIN_INVALID",
    }


def record(project_dir: Path, args: argparse.Namespace) -> dict[str, Any]:
    """Record a person's exact current native publication using existing backfill.

    Called under the same project lock as pack. It does not check the network,
    write a raw metrics snapshot, or turn an uploader exit code into a post.
    """
    from contentops.publish import backfill
    from contentops.workflow.m5_transaction import _safe, _dir
    import platform_learning_loop as learning
    if (not args.confirm or not str(args.confirmed_by or "").strip()
            or not learning._date(args.published_at) or not args.artifact_sha256):
        raise DeliverySelectionError("VIDEO_PUBLICATION_CONFIRMATION_REQUIRED: named person, time, artifact digest and --confirm")
    if args.metrics:
        raise DeliverySelectionError("VIDEO_METRICS_SEPARATE: use the existing video_metric_intake or real export workflow")
    pid = args.platform
    url = video_delivery.canonical_video_url(pid, args.url)
    if url is None:
        raise DeliverySelectionError("VIDEO_WORK_URL_UNVERIFIED: a direct identifiable work URL is required")
    package_path = _safe(project_dir, f"{DELIVERY_DIR}/video-package.json")
    raw = _selection_record(package_path, "VIDEO_PACK_REQUIRED: create the reviewed local package first")
    query = argparse.Namespace(command="status", platforms="", variant=None, tid="",
                               diagnostic_video="", thumbnails=False, horizontal=False)
    current = _load_or_pack(project_dir, query)
    stored = _stored_delivery(project_dir, raw)
    if current != raw:
        raise DeliverySelectionError("VIDEO_PACK_REVIEW_CHANGED: pack the exact reviewed edition first")
    if (pid not in [r["platform_id"] for r in raw["platforms"] if r["state"] == video_package.STATE_READY]
            or raw.get("video_sha256") != args.artifact_sha256
            or raw.get("video_review") != "APPROVED_CURRENT_VIDEO"):
        raise DeliverySelectionError("VIDEO_PUBLICATION_SCOPE_MISMATCH: selected account/platform/edition differs")
    alias = "xiaohongshu" if pid == "xiaohongshu_video" else pid
    content_id = stored["content_id"]
    receipts = _dir(project_dir, Path("receipts/publish_backfill"))
    target = _safe(project_dir, backfill._receipt_path(receipts, alias, content_id).relative_to(project_dir))
    if target.is_file():
        prior = _publication_status(project_dir, pid, stored)
        if (prior["state"].startswith("PUBLISHED_") and prior["url"] == url
                and prior["published_at"] == backfill._now(learning._date(args.published_at))
                and json.loads(target.read_text(encoding="utf-8")).get("confirmed_by") == args.confirmed_by.strip()):
            return {"accepted": True, "state": "ALREADY_RECORDED", "publication": prior,
                    "publish_authorized":False, "production_ready":False}
        raise DeliverySelectionError("VIDEO_PUBLICATION_RECONCILE: existing receipt retained; do not overwrite")
    payload = {"platform": alias, "content_id": content_id, "post_url": url,
               "published_at": args.published_at, "confirmed_by": args.confirmed_by,
               "artifact_sha256": args.artifact_sha256, "package_receipt_ref": "receipts/video-delivery.json",
               "video_binding": {"account_slug": stored["account"], "platform_id": pid,
                                 "package_sha256": stored["package_sha256"],
                                 "review_sha256": stored["review_evidence"]["review_sha256"]}}
    if args.account_handle:
        payload["account_handle"] = args.account_handle
    try:
        document = backfill.record_backfill(payload, receipts, project=project_dir)
    except backfill.BackfillError as exc:
        raise DeliverySelectionError("VIDEO_PUBLICATION_BACKFILL_REFUSED: " + exc.code) from None
    return {"accepted": True, "state": "PUBLISHED_OPERATOR_RECORDED",
            "receipt": document["receipt"].relative_to(project_dir).as_posix(),
            "live_verified": False, "publish_authorized":False, "production_ready":False}




def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "command",
        choices=("plan", "pack", "status", "dispatch", "login", "check", "record"),
    )
    parser.add_argument("--project", required=True, help="project directory")
    parser.add_argument("--diagnostic-video", default="", metavar="FILE.mp4",
                        help="plan only: inspect this filename in final/ without QC or handoff")
    parser.add_argument("--thumbnails", action="store_true",
                        help="extract mechanical frame stills per ratio (ffmpeg)")
    parser.add_argument("--horizontal", action="store_true",
                        help="derive a 1920x1080 blurred-pad carrier (labelled variant)")
    parser.add_argument("--variant", choices=("vertical", "horizontal"),
                        help="require this orientation on the selected output; never choose an alternate file")
    parser.add_argument("--tid", default="", help="bilibili category id (human supplied)")
    parser.add_argument("--platforms", default="", help="comma separated subset")
    parser.add_argument("--platform", default="", help="single platform (login/check/record)")
    parser.add_argument("--url", default="", help="real published URL (record)")
    parser.add_argument("--metrics", default="", help="deprecated: use existing metric intake separately")
    parser.add_argument("--metrics-dir", type=Path, help="explicit authorized local metric index for status")
    parser.add_argument("--confirmed-by", default="", help="named human who actually published (record)")
    parser.add_argument("--published-at", default="", help="actual timezone-aware observed publication time (record)")
    parser.add_argument("--artifact-sha256", default="", help="exact published video digest (record)")
    parser.add_argument("--account-handle", default="", help="optional actual account handle (record)")
    parser.add_argument("--confirm", action="store_true", help="operator assertion that publication really occurred")
    parser.add_argument("--account", default="", help="uploader account name (cookie file stem)")
    parser.add_argument("--sau-cmd", default="sau", help="uploader executable name")
    parser.add_argument("--grant", default="", help="operator grant json path")
    parser.add_argument("--execute", action="store_true", help="actually run the uploader")
    parser.add_argument("--draft", action="store_true", help="use --draft where supported")
    parser.add_argument("--headed", action="store_true",
                        help="run the uploader with a visible browser (no headless-shell needed)")
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args(argv)

    project_dir = Path(args.project).resolve()
    if not project_dir.is_dir():
        _emit({"status": "BLOCKED", "reason": f"项目目录不存在：{project_dir}"})
        return 1

    if args.command in ("login", "check"):
        platform = args.platform or args.platforms.split(",")[0].strip()
        if platform not in video_specs.platform_ids():
            _emit({"status": "BLOCKED", "reason": f"UNKNOWN_PLATFORM: {platform!r}"})
            return 1
        payload = (login if args.command == "login" else check)(platform, args.account or "default", args)
        _emit(payload)
        return 0 if payload.get("status", "").endswith(("RECORDED", "VALID")) else 2

    if args.command == "status":
        if args.diagnostic_video:
            _emit({"state":"BLOCKED","reason":"DIAGNOSTIC_ONLY: use plan", "publish_authorized":False})
            return 2
        payload = inspect_video_status(project_dir, platforms=args.platforms, variant=args.variant,
                                       tid=args.tid, metrics_dir=args.metrics_dir)
        _emit(payload)
        return 0 if payload.get("local_handoff_ready") or payload.get("workflow_stage") in {
            "PUBLICATION_RECORDED", "METRICS_REVIEW_AVAILABLE"} else 2

    from contentops.workflow.m5_transaction import packaging, VideoTransactionError
    try:
        with packaging(project_dir, write=args.command != "plan"):
            if args.command == "record":
                if args.platform not in video_specs.platform_ids():
                    raise DeliverySelectionError("UNKNOWN_PLATFORM")
                payload = record(project_dir, args)
                _emit(payload)
                return 0
            if args.diagnostic_video and args.command != "plan":
                raise DeliverySelectionError("DIAGNOSTIC_ONLY: an unreviewed video is only available in plan")
            package = _load_or_pack(project_dir, args)
            if args.command == "dispatch":
                if package.get("video_review") != "APPROVED_CURRENT_VIDEO":
                    raise DeliverySelectionError("VIDEO_REVIEW_REQUIRED: approve this exact output before handoff")
                current = _stored_delivery(project_dir, package)
                for item in current["platforms"]:
                    if _publication_status(project_dir, item["platform_id"], current)["state"] != "NOT_RECORDED":
                        raise DeliverySelectionError("VIDEO_PUBLICATION_RECONCILE: do not retry a published/unknown result")
            if args.command == "plan":
                advisory = {
                    "project": package.get("project"),
                    "account": package.get("account"),
                    "state": package.get("state"),
                    "production_ready": False, "publish_authorized": False,
                    "media": package.get("media"),
                    "caption_source": package.get("caption_source"),
                    "video_selection": package.get("video_selection"),
                    "variant_selection": package.get("variant_selection"),
                    "video_review": package.get("video_review"),
                    "hook_s": package.get("hook_s"),
                    "platforms": [
                        {"platform_id": e["platform_id"], "state": e["state"],
                         "issues": [i["code"] for i in e["issues"]],
                         "delivery_mode": "LOCAL_MANUAL_HANDOFF_ONLY",
                         "native_draft_verified": False, "live_platform_verification": "NOT_RUN",
                         "publish_authorized": False, "uploader": e["uploader"]}
                        for e in package.get("platforms") or []
                    ],
                    "blockers": package.get("blockers"),
                    "note": "plan 不写文件；落盘请用 pack",
                }

            else:
                if args.command == "pack":
                    summary = _write(project_dir, package)
                    _emit(summary)
                    return 0 if summary["state"] == video_package.STATE_READY else 2

                try:
                    payload = dispatch(project_dir, package, args)
                except DeliverySelectionError as exc:
                    _emit({"state": "BLOCKED", "reason": str(exc),
                           "publish_authorized": False, "production_ready": False})
                    return DISPATCH_REFUSED_EXIT
                _emit(payload)
                return dispatch_exit_code(payload, bool(args.execute))
        _emit(advisory)
        return 0
    except (VideoTransactionError, DeliverySelectionError) as exc:
        _emit({"state": "BLOCKED", "reason": str(exc),
               "publish_authorized": False, "production_ready": False})
        return DISPATCH_REFUSED_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
