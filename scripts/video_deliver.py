#!/usr/bin/env python3
"""Pack one finished film into per-platform delivery sets, and hand them over.

This is the runner the VIDEO line was missing. Before it, a run ended with a
film in ``final/`` (the gated production path writes ``final/<slug>.mp4``; the
legacy V1 engine wrote ``final/easel.mp4``) and every platform hand-off was a human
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
from contentops.media.video_qc import primary_video_stream  # noqa: E402
from contentops.platforms import video_delivery, video_package, video_specs  # noqa: E402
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
    import yaml  # noqa: PLC0415 - local import keeps startup cheap

    path = project_dir / "project.yaml"
    if not path.is_file():
        raise DeliverySelectionError("PROJECT_CONFIG_REQUIRED: project.yaml is missing")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _account_for(project_dir: Path, data: dict[str, Any]) -> dict[str, Any]:
    slug = str(data.get("account_slug") or "").strip()
    if not slug:
        raise DeliverySelectionError(
            "ACCOUNT_REQUIRED: project.yaml 未声明 account_slug；没有账号 DNA 就没有平台调性，"
            "不允许用通用模板顶替"
        )
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug):
        raise DeliverySelectionError("ACCOUNT_UNKNOWN: invalid account slug")
    path = ROOT / "config" / "accounts" / f"{slug}.json"
    if not path.is_file():
        raise DeliverySelectionError("ACCOUNT_UNKNOWN: account DNA is missing")
    return load_account(path)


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
            sep in name for sep in ("/", ":", "\\")):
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
    schema = production.get("schema")
    if (schema not in {"contentops.produce-video/v1",
                       "contentops.produce-video/v2"}
            or production.get("state") != "QC_PASSED"
            or production.get("mode") != "STRICT"):
        raise DeliverySelectionError(
            "VIDEO_SELECTION_REQUIRED: run STRICT production with current technical QC")
    unified_v2 = schema == "contentops.produce-video/v2"
    if unified_v2 and production.get("preview") is True:
        raise DeliverySelectionError(
            "VIDEO_SELECTION_REQUIRED: a preview receipt is not formal production")
    target = production.get("video")
    prefix = "project://final/"
    if not isinstance(target, str) or not target.startswith(prefix):
        raise DeliverySelectionError("SELECTED_VIDEO_INVALID: missing final target in production receipt")
    video = _named_final(project_dir, target[len(prefix):])
    qc_name = f"qc-report-{video.stem}.json"
    # The unified v2 receipt (contentops.produce-video/v2) does not carry a
    # separate qc_receipt field: stage_qc always writes qc-report-<slug>.json
    # for the promoted final/<slug>.mp4. When the field is present it must
    # still select that exact receipt.
    if production.get("qc_receipt") != qc_name and not (
            unified_v2 and production.get("qc_receipt") is None):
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
    from contentops.workflow.m5_transaction import check_final
    if unified_v2:
        # A v2 receipt must bind the exact final identity and the current
        # quality evidence; neither binding is optional.
        if (production.get("final_identity") is None
                or not check_final(project_dir, production.get("final_identity"), target)):
            raise DeliverySelectionError(
                "VIDEO_FINAL_IDENTITY_REQUIRED: rerun current complete production before handoff")
        from contentops.workflow.m5_review_stage import current_quality_evidence
        quality = current_quality_evidence(project_dir, target, digest)
        if not quality or production.get("quality_evidence") != quality:
            raise DeliverySelectionError(
                "VIDEO_QUALITY_EVIDENCE_REQUIRED: rerun complete current QC and review")
    else:
        if (production.get("final_identity") is not None
                and not check_final(project_dir, production.get("final_identity"), target)):
            raise DeliverySelectionError(
                "VIDEO_FINAL_IDENTITY_REQUIRED: rerun current complete production before handoff")
        if production.get("quality_evidence") is not None:
            from contentops.workflow.m5_review_stage import current_quality_evidence
            quality = current_quality_evidence(project_dir, target, digest)
            if not quality or production.get("quality_evidence") != quality:
                raise DeliverySelectionError(
                    "VIDEO_QUALITY_EVIDENCE_REQUIRED: rerun complete current QC and review")
    return video, {
        "scope": "TECHNICAL_QC_BOUND",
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
    try:
        payload = ffprobe_meta(path)
        stream = primary_video_stream(payload)
        if stream is None:
            raise ValueError("no primary display video stream")
        fmt = payload.get("format") or {}
        try:
            width, height, aspect = _strict_display_geometry(stream)
        except (KeyError, ValueError, TypeError, OverflowError, ZeroDivisionError):
            raise DeliverySelectionError("ASPECT_UNVERIFIED: invalid display geometry or rotation") from None
        seconds = float(fmt.get("duration") or 0.0)
        if width <= 0 or height <= 0 or not 0 < seconds < float("inf"):
            raise ValueError
        return {
            "path": str(path), "width": width, "height": height,
            "aspect": aspect, "geometry_basis": "ffprobe-display-ratio/v1",
            "duration_s": seconds,
            "video_duration_s": _stream_duration(stream, seconds),
            "size_bytes": int(fmt.get("size") or path.stat().st_size),
            "sha256": _sha256(path),
        }
    except (OSError, StopIteration, ValueError, TypeError, TimeoutExpired):
        raise DeliverySelectionError("SELECTED_VIDEO_UNREADABLE: ffprobe could not measure the selected file") from None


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
    HTML animation renderers lay out scenes whose layout is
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
            "真横版需要重排横版场景模板（绝对像素布局）"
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


def _caption_package_reference(project: Path) -> dict[str, Any] | None:
    from contentops.workflow.m5_transaction import _safe
    from contentops.workflow.m5_subtitles_stage import current_authored_tracks
    try:
        script_path = _safe(project, "script/script.json")
        script = json.loads(script_path.read_text(encoding="utf-8")) if script_path.is_file() else {}
        tracks = current_authored_tracks(project, script)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        raise DeliverySelectionError("STALE_VIDEO_CAPTION_SOURCE: reviewed language lanes must match the current script, speech and SRT") from exc
    ref = "project://assets/captions/default.srt"
    path = _local_package_path(project, ref)
    if not path.is_file():
        return None
    out = {"path": ref, "sha256": _sha256(path)}
    if tracks:
        out["clock"] = "MAIN_PROGRAM_ONLY"
        out["sidecar_content"] = ("SOURCE_ZH_AND_AUTHORED_TRANSCRIPT_EN"
                                  if script.get("caption_transcript_source") else "AUTHORED_DISPLAY_TEXT")
        out["tracks"] = {lane: {"path": "project://" + row["path"], "sha256": row["sha256"]}
                         for lane, row in tracks.items()}
    return out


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
    """Separate a byte-bound candidate for local review from a human-selected version."""
    selection = package["video_selection"]
    try:
        review = _selection_record(project_dir / "receipts" / "human-review.json", "")
    except DeliverySelectionError:
        review = {}
    reviewed = (
        review.get("decision") in ("APPROVE", "APPROVED")
        and all(isinstance(review.get(key), str) and review[key].strip()
                for key in ("reviewer", "reviewed_at"))
        and review.get("video_target") == selection["target"]
        and review.get("video_sha256") == selection["sha256"]
    )
    if (package.get("caption_source") or {}).get("tracks"):
        # An MP4-only approval is not permission to deliver replaceable SRTs.
        # Reuse the existing canonical review predicate rather than a second
        # signature format. Bookended copies are not on the narration zero.
        from contentops.workflow.m5_review_stage import current_human_review
        identity = review.get("final_identity") or {}
        whole_clock = isinstance(identity, dict) and identity.get("avatar_state") == "NOT_REQUESTED"
        media = _local_package_path(project_dir, selection["target"])
        reviewed = bool(reviewed and whole_clock and identity.get("authored_caption_edition")
                        and current_human_review(project_dir, ROOT, video=media)["approved"])
        package["sidecar_review"] = ("REVIEWED_CURRENT_EDITION" if reviewed else
                                     "MAIN_PROGRAM_ONLY_NOT_FINAL_CLOCK" if isinstance(identity, dict) and identity.get("avatar_state") == "COMPOSED" else
                                     "AWAITING_BOUND_VIDEO_AND_CAPTION_REVIEW")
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


def _requested_targets(account: dict[str, Any], raw: str) -> list[str]:
    declared = video_package.targets(account)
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
        measured = _probe(video)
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
        current_account = _account_for(project_dir, _project_yaml(project_dir))
        rows = package.get("platforms") or []
        recorded = [r["platform_id"] for r in rows]
        allowed = video_package.targets(current_account)
        if (not recorded or package.get("account") != current_account.get("slug")
                or not set(recorded) <= set(allowed)):
            raise DeliverySelectionError(
                "STALE_VIDEO_PLATFORM_SCOPE: run pack for the current account platforms")
        if args.command == "status" and getattr(args, "platforms", "") and (
                sorted(_requested_targets(current_account, args.platforms)) != sorted(recorded)):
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
        # Recompute shaping blockers too; a cached editable state is never authority.
        package.update({k: fresh[k] for k in ("state", "platforms", "blockers")})
        return _apply_review_state(project_dir, package)
    return pack(project_dir, args)


def pack(project_dir: Path, args: argparse.Namespace) -> dict[str, Any]:
    data = _project_yaml(project_dir)
    account = _account_for(project_dir, data)
    targets = _requested_targets(account, getattr(args, "platforms", ""))
    project_copy, copy_proof = _project_platform_copy(project_dir)
    diagnostic = getattr(args, "diagnostic_video", "")
    if diagnostic:
        if args.command != "plan":
            raise DeliverySelectionError("DIAGNOSTIC_ONLY: an unreviewed video is only available in plan")
        video = _named_final(project_dir, diagnostic)
        selection = {"scope": "DIAGNOSTIC_ONLY", "target": f"project://final/{video.name}"}
    else:
        video, selection = _production_selection(project_dir)
    media = _probe(video)
    if not diagnostic and media["sha256"] != selection["sha256"]:
        raise DeliverySelectionError("SELECTED_VIDEO_CHANGED: review and grade the current output")
    variant_selection = _validate_requested_variant(
        project_dir, video, selection, media, getattr(args, "variant", None))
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


def _write(project_dir: Path, package: dict[str, Any]) -> dict[str, Any]:
    delivery = project_dir / DELIVERY_DIR
    delivery.mkdir(parents=True, exist_ok=True)
    (delivery / "video-package.json").write_text(
        json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    for entry in package.get("platforms") or []:
        (delivery / f"{entry['platform_id']}.json").write_text(
            json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    receipts = project_dir / "receipts"
    receipts.mkdir(parents=True, exist_ok=True)
    summary = {
        "schema": "contentops.video-delivery/v1",
        "project": package.get("project"),
        "path_contract": package.get("path_contract"),
        "account": package.get("account"),
        "state": package.get("state"),
        "video_sha256": package.get("video_sha256"),
        "video_selection": package.get("video_selection"),
        "video_review": package.get("video_review"),
        **({"sidecar_review": package["sidecar_review"]} if "sidecar_review" in package else {}),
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
        "generated_at": _stamp(),
    }
    (receipts / "video-delivery.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary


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
    if requested_variant:
        video, selection = _production_selection(project_dir)
        if (package.get("video_selection") != selection or package.get("video") != selection["target"]
                or package.get("video_sha256") != selection["sha256"]):
            raise DeliverySelectionError("STALE_VIDEO_PACKAGE: run pack for the selected version")
        media = _probe(video)
        if media["sha256"] != selection["sha256"]:
            raise DeliverySelectionError("SELECTED_VIDEO_CHANGED: review and grade the current output")
        variant = _validate_requested_variant(project_dir, video, selection, media, requested_variant)
    if package.get("path_contract") != "project-relative/v1":
        raise DeliverySelectionError("VIDEO_PACKAGE_REPACK_REQUIRED: run pack before handoff")
    local_video = _local_package_path(project_dir, package.get("video"))
    if not local_video.is_file():
        raise DeliverySelectionError("SELECTED_VIDEO_MISSING: restore the selected media")
    if package.get("video_selection") and _sha256(local_video) != package.get("video_sha256"):
        raise DeliverySelectionError("SELECTED_VIDEO_CHANGED: review and grade the current output")
    _verify_package_captions(project_dir, package)
    if (package.get("caption_source") or {}).get("tracks"):
        _apply_review_state(project_dir, package)
    thumbnails = _verify_thumbnails(project_dir, package)
    grant = video_delivery.load_grant(Path(args.grant) if args.grant else None)
    grant_verified = True
    grant_reasons: list[str] = []
    # A grant file is a claim, not authority. Verify the parts the consumer owns
    # (named issuer, unexpired, digest-bound to this exact video) before it may
    # enable execution; an unverified claim is treated as no grant, so authorize
    # refuses and the uploader never runs.
    if args.grant:
        grant_verified, grant_reasons = video_delivery.verify_delivery_grant(
            grant, video_sha256=str(package.get("video_sha256") or ""))
        if not grant_verified:
            grant = {}
    wanted = [video_package.canonical_platform(p) or p.strip() for p in (args.platforms or "").split(",") if p.strip()]
    entries = {e["platform_id"]: e for e in package.get("platforms") or []}
    chosen = wanted or list(entries)

    account_name = args.account or package.get("account") or "default"
    executable, resolution = _resolve_uploader(args.sau_cmd)
    results: list[dict[str, Any]] = []

    variant_file = str(local_video)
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
    """Write down a real published URL a person actually saw."""
    receipt = video_delivery.record_publication(
        args.platform,
        args.url,
        metrics=_read_metrics(args.metrics),
        checked_at=_stamp(),
    )
    if not receipt["accepted"]:
        _emit(receipt)
        return receipt

    receipts = project_dir / "receipts"
    receipts.mkdir(parents=True, exist_ok=True)
    receipt["project"] = project_dir.name
    receipt["schema"] = "contentops.video-published/v1"
    path = receipts / f"video-published-{args.platform}.json"
    path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    receipt["receipt_path"] = str(path)
    _emit(receipt)
    return receipt


def _read_metrics(path: str) -> dict[str, Any]:
    if not path:
        return {}
    target = Path(path)
    if not target.is_file():
        return {}
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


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
    parser.add_argument("--metrics", default="", help="JSON file with real metric values (record)")
    parser.add_argument("--account", default="", help="uploader account name (cookie file stem)")
    parser.add_argument("--sau-cmd", default="sau", help="uploader executable name")
    parser.add_argument("--grant", default="", help="operator grant json path")
    parser.add_argument("--execute", action="store_true", help="actually run the uploader")
    parser.add_argument("--draft", action="store_true", help="use --draft where supported")
    parser.add_argument("--headed", action="store_true",
                        help="run the uploader with a visible browser (no headless-shell needed)")
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--storage-destination", default="",
                        help="pack only: after writing 06_delivery, plan/apply a storage delivery to this destination id")
    parser.add_argument("--storage-target", default="",
                        help="pack only: destination-relative target path for the storage delivery")
    parser.add_argument("--storage-sensitivity", default="L1", choices=("L0", "L1", "L2", "L3"),
                        help="pack only: sensitivity for the storage delivery (default: L1)")
    parser.add_argument("--storage-apply", action="store_true",
                        help="pack only: actually copy 06_delivery to the storage destination")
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

    if args.command == "record":
        if args.platform not in video_specs.platform_ids():
            _emit({"status": "BLOCKED", "reason": f"UNKNOWN_PLATFORM: {args.platform!r}"})
            return 1
        return 0 if record(project_dir, args)["accepted"] else 2

    from contentops.workflow.m5_transaction import packaging, VideoTransactionError
    try:
        with packaging(project_dir, write=args.command != "plan"):
            if args.diagnostic_video and args.command != "plan":
                raise DeliverySelectionError("DIAGNOSTIC_ONLY: an unreviewed video is only available in plan")
            package = _load_or_pack(project_dir, args)
            if args.command == "dispatch" and package.get("video_review") != "APPROVED_CURRENT_VIDEO":
                raise DeliverySelectionError("VIDEO_REVIEW_REQUIRED: approve this exact output before handoff")
            if args.command == "plan":
                _emit({
                    "project": package.get("project"),
                    "account": package.get("account"),
                    "state": package.get("state"),
                    "media": package.get("media"),
                    "caption_source": package.get("caption_source"),
                    "video_selection": package.get("video_selection"),
                    "variant_selection": package.get("variant_selection"),
                    "video_review": package.get("video_review"),
                    **({"sidecar_review": package["sidecar_review"]} if "sidecar_review" in package else {}),
                    "hook_s": package.get("hook_s"),
                    "platforms": [
                        {"platform_id": e["platform_id"], "state": e["state"],
                         "issues": [i["code"] for i in e["issues"]],
                         "uploader": e["uploader"]}
                        for e in package.get("platforms") or []
                    ],
                    "blockers": package.get("blockers"),
                    "note": "plan 不写文件；落盘请用 pack",
                })
                return 0
            if args.command in ("pack", "status"):
                summary = _write(project_dir, package)
                exit_code = 0 if summary["state"] == video_package.STATE_READY else 2
                if args.command == "pack" and args.storage_destination:
                    from contentops.storage import deliver as deliver_to_storage

                    storage_receipt = deliver_to_storage(
                        project_dir / DELIVERY_DIR,
                        destination=args.storage_destination,
                        target=args.storage_target or None,
                        sensitivity=args.storage_sensitivity,
                        dry_run=not args.storage_apply,
                    )
                    summary["storage_delivery"] = storage_receipt
                    storage_status = storage_receipt.get("status")
                    if storage_status not in ("DRY_RUN", "DELIVERED"):
                        exit_code = 2 if storage_status == "BLOCKED" else 1
                _emit(summary)
                return exit_code
            payload = dispatch(project_dir, package, args)
            _emit(payload)
            return dispatch_exit_code(payload, bool(args.execute))
    except DeliverySelectionError as exc:
        _emit({"state": "BLOCKED", "reason": str(exc),
               "publish_authorized": False, "production_ready": False})
        return DISPATCH_REFUSED_EXIT
    except VideoTransactionError as exc:
        _emit({"state": "BLOCKED", "reason": str(exc),
               "publish_authorized": False, "production_ready": False})
        return DISPATCH_REFUSED_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
