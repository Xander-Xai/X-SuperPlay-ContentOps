"""Prepare a physically cropped, time-trimmed, silent recording for named review.

The existing recording intake owns raw material; the existing media-transform
receipt owns derivative bytes, and the existing rights review owns human
authorization. None of these steps authorizes a platform operation.
"""
from __future__ import annotations

import json
import math
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Mapping

from contentops.evidence._common import fingerprint, parse_ms_range
from contentops.media import recording_intake as intake
from contentops.media.media_paths import checked_asset_path
from contentops.media.media_transform import TransformReceipt, TRANSFORM_SCHEMA
from contentops.media.rights_gate import RIGHTS_SCHEMA, validate_declared_asset
from contentops.media.transport import ffprobe_json
from contentops.media.video_qc import primary_video_stream, video_timeline_check
from contentops.paths import trusted_project_root
from contentops.workflow.m5_transaction import _atomic_json, _dir, _safe, motion_import
from process_utils import hidden_run

DERIVATIVE_DIR = intake.ASSET_DIR / "derived"
TRANSFORM_DIR = Path("receipts/recording-derivatives")
TRANSFORM_TYPE = "RECORDING_CROP_TRIM_REDACT"
ORIGIN = "SELF_CAPTURED_DERIVATIVE"
SCOPE = "REVIEWED_RECORDING_DERIVATIVE"
ID_RE = re.compile(r"rec-cut-[a-f0-9]{24}")
RAW_ID_RE = re.compile(r"rec-[a-f0-9]{16}")
REVIEW_FLAGS = (
    "complete_clip_reviewed",
    "private_and_sensitive_content_cleared",
    "claim_context_preserved",
    "visual_inclusion_and_media_rights_confirmed",
)


class RecordingDerivativeError(ValueError):
    """A crop, source or named human review is not safe to consume."""


def _fail(code: str) -> None:
    raise RecordingDerivativeError(code)


def _read(path: Path) -> dict:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        _fail("RECORDING_RECEIPT_INVALID")
    return raw


def _sha(path: Path) -> str:
    return intake._sha(path)


def _roots(project: Path, root: Path) -> tuple[Path, Path]:
    project, root = project.resolve(strict=True), root.resolve()
    if trusted_project_root(project, root) is None:
        _fail("RECORDING_PROJECT_OUTSIDE_ROOT")
    return project, root


def _rows(project: Path) -> tuple[dict, dict]:
    manifest = _read(_safe(project, intake.MANIFEST))
    rows = manifest.get("assets")
    if manifest.get("schema") != intake.MANIFEST_SCHEMA or not isinstance(rows, list):
        _fail("RECORDING_MANIFEST_INVALID")
    if any(not isinstance(row, dict) or not row.get("id") for row in rows):
        _fail("RECORDING_MANIFEST_INVALID")
    by_id = {row["id"]: row for row in rows}
    if len(by_id) != len(rows):
        _fail("RECORDING_MANIFEST_DUPLICATE")
    return manifest, by_id


def raw_recording(asset: Mapping[str, Any]) -> bool:
    return (asset.get("origin") == "SELF_CAPTURED"
            and asset.get("type") == "recording"
            and asset.get("usage_scope") == "EVIDENCE_REVIEW_REQUIRED"
            and asset.get("permission") in {"SELF_CAPTURED", "SELF_CAPTURED_CROPPED"}
            and asset.get("distribution_authorized") is False
            and asset.get("requires_human_review") is True)


def derivative_recording(asset: Mapping[str, Any]) -> bool:
    return (asset.get("origin") == ORIGIN or asset.get("usage_scope") == SCOPE
            or bool(asset.get("recording_transform")))


def recording_path(path: Path, project: Path) -> bool:
    parts = [part.casefold() for part in path.resolve().parts]
    # A different project's raw intake cannot be relabelled into this one.
    return any(a == "assets" and b == "recordings" for a,b in zip(parts,parts[1:]))


def _source(project: Path, root: Path, raw_id: str) -> tuple[dict, Path]:
    if not isinstance(raw_id, str) or not RAW_ID_RE.fullmatch(raw_id):
        _fail("RECORDING_RAW_ID_INVALID")
    _, assets = _rows(project)
    asset = assets.get(raw_id)
    if asset is None or not raw_recording(asset):
        _fail("RECORDING_RAW_INTAKE_REQUIRED")
    path = checked_asset_path(asset["repo_path"], repo_root=root, project_root=project)
    if (not path.is_relative_to(project / intake.ASSET_DIR)
            or path.is_relative_to(project / DERIVATIVE_DIR)
            or _sha(path) != asset.get("sha256")
            or raw_id != "rec-" + str(asset["sha256"])[:16]):
        _fail("RECORDING_SOURCE_CHANGED")
    ref = asset.get("source_ref")
    if not isinstance(ref, str) or not ref.strip():
        _fail("RECORDING_SOURCE_REFERENCE_REQUIRED")
    return asset, path


def _claim_binding(project: Path, claim_ids: list[str], *, label: str | None = None) -> dict:
    """Use the draft's authoritative claim-map or the existing claim ledger.

    Never accept an arbitrary claim id or a free-form assertion of provenance.
    """
    if (not isinstance(claim_ids, list) or not claim_ids
            or any(not isinstance(i, str) or not i.strip() for i in claim_ids)
            or len(set(claim_ids)) != len(claim_ids)):
        _fail("RECORDING_CLAIM_IDS_REQUIRED")
    if label is None:
        label = ("script/claim-map.json" if _safe(project, intake.CLAIM_MAP).is_file()
                 else "script/claims.json")
    if label not in {"script/claim-map.json", "script/claims.json"}:
        _fail("RECORDING_CLAIM_AUTHORITY_INVALID")
    doc = _read(_safe(project, label))
    schema = "contentops.claim-map/v1" if label.endswith("claim-map.json") else "contentops.claim-ledger/v1"
    if doc.get("schema") != schema or not isinstance(doc.get("claims"), list):
        _fail("RECORDING_CLAIM_AUTHORITY_INVALID")
    key = "claim_id" if label.endswith("claim-map.json") else "id"
    rows = {}
    for row in doc["claims"]:
        if not isinstance(row, dict) or not row.get(key) or row[key] in rows:
            _fail("RECORDING_CLAIM_AUTHORITY_INVALID")
        rows[row[key]] = row
    if any(i not in rows or not str(rows[i].get("text") or "").strip() for i in claim_ids):
        _fail("RECORDING_CLAIM_UNKNOWN")
    # The script may be authored before the bridge exists. Later verification
    # combines this reviewed source with the actual ClaimLedger below.
    return {"path": label, "sha256": fingerprint({"claims": [rows[i] for i in claim_ids]}),
            "text_sha256": {i: fingerprint({"text": rows[i]["text"]}) for i in claim_ids}}


def _policy(project: Path, root: Path) -> dict:
    account = intake.account_policy(project, repo_root=root)
    if not account.get("declared") or account.get("manual_recording") not in intake.RECORDING_ALLOWED:
        _fail("RECORDING_FORBIDDEN_OR_UNDECLARED_BY_DNA")
    return {**{k: account[k] for k in ("slug", "manual_recording", "dna_sha256")},
            "project_slug": project.name}


def _geometry(path: Path, *, output: bool = False) -> dict:
    input_args=intake.local_video_input_args(path)
    payload = ffprobe_json(path,input_args=input_args)
    stream = primary_video_stream(payload)
    streams = payload.get("streams") or []
    if (stream is None or sum(s.get("codec_type") == "video" for s in streams) != 1
            or type(stream.get("index")) is not int):
        _fail("RECORDING_SINGLE_DISPLAY_TRACK_REQUIRED")
    tags = stream.get("tags") or {}
    if (str(stream.get("sample_aspect_ratio") or "1:1") not in {"1:1", "N/A"}
            or any("rotation" in s or s.get("side_data_type") == "Display Matrix"
                   for s in stream.get("side_data_list") or [])
            or "rotate" in tags):
        _fail("RECORDING_ROTATED_OR_NON_SQUARE: normalize the original explicitly")
    if output:
        chapters = hidden_run(["ffprobe","-v","error","-show_chapters","-of","json",*input_args,str(path)],timeout=120)
        if chapters.returncode or json.loads(chapters.stdout or "{}").get("chapters"):
            _fail("RECORDING_DERIVATIVE_CHAPTERS_REMAIN")
        if len(streams) != 1 or stream.get("codec_name") != "h264":
            _fail("RECORDING_DERIVATIVE_HIDDEN_STREAM")
        # Encoder/container bookkeeping is permitted, source-specific metadata
        # is not. Neither audio, chapters nor original filename is copied.
        allowed_format = {"major_brand", "minor_version", "compatible_brands", "encoder"}
        allowed_stream = {"language", "handler_name", "vendor_id", "encoder"}
        if (set((payload.get("format") or {}).get("tags") or {}) - allowed_format
                or set(tags) - allowed_stream
                or (tags.get("handler_name") not in (None, "VideoHandler"))
                or tags.get("language") not in (None, "und")
                or tags.get("vendor_id") not in (None, "[0][0][0][0]")):
            _fail("RECORDING_DERIVATIVE_METADATA_REMAINS")
    timeline = video_timeline_check(path, payload,input_args=input_args)
    if not timeline.get("ok"):
        _fail("RECORDING_DISPLAY_TIMELINE_UNVERIFIED")
    start, end = timeline["video_start_s"], timeline["video_end_s"]
    width, height = stream.get("width"), stream.get("height")
    if (abs(start) > 0.001 or not math.isfinite(end) or end - start < intake.MIN_DURATION_S
            or type(width) is not int or type(height) is not int
            or min(width, height) <= 0):
        _fail("RECORDING_DISPLAY_GEOMETRY_UNVERIFIED")
    try:
        n,d = str(stream.get("avg_frame_rate")).split("/")
        fps = int(n) / int(d)
    except (ValueError, ZeroDivisionError):
        fps = 0
    # At very sparse/variable rates trim can't preserve arbitrary endpoints.
    if not math.isfinite(fps) or fps < 10:
        _fail("RECORDING_FRAME_RATE_UNVERIFIED")
    return {"width": width, "height": height, "stream_index": stream["index"],
            "duration_s": round(end-start, 6), "frames": timeline["decoded_frames"], "fps": fps,
            "fps_ratio": f"{int(n)}/{int(d)}"}


def _rect(value: Any, width: int, height: int) -> dict:
    # Share CutPlan geometry validation instead of deriving an unrelated crop
    # vocabulary. Even coordinates avoid changing the privacy boundary in
    # subsampled formats, exact=1 is still passed to the actual filter.
    from contentops.media.cut_plan import _validate_crop
    if not isinstance(value, dict) or set(value) != {"x", "y", "width", "height"}:
        _fail("RECORDING_RECT_INVALID")
    try:
        _validate_crop({**value, "source_width": width, "source_height": height}, "recording")
    except ValueError:
        _fail("RECORDING_RECT_OUT_OF_BOUNDS")
    if any(n % 2 for n in value.values()):
        _fail("RECORDING_RECT_EVEN_PIXELS_REQUIRED")
    return dict(value)


def _recipe(project: Path, root: Path, raw_id: str, source: dict, measured: dict,
            crop: dict | None, in_ms: int | None, out_ms: int | None,
            redactions: list[dict] | None, claim_ids: list[str] | None) -> dict:
    policy = _policy(project, root)
    box = crop if crop is not None else source.get("crop")
    if box is None:
        if policy["manual_recording"] == "ALLOWED_CROPPED":
            _fail("RECORDING_CROP_REQUIRED")
        box = {"x":0,"y":0,"width":measured["width"],"height":measured["height"]}
    box = _rect(box, measured["width"], measured["height"])
    from contentops.media.cut_plan import _contains
    if source.get("crop") and not _contains(source["crop"], box):
        _fail("RECORDING_CROP_EXCEEDS_INTAKE_SCOPE")
    if policy["manual_recording"] == "ALLOWED_CROPPED" and (
            box["width"], box["height"]) == (measured["width"], measured["height"]):
        _fail("RECORDING_WHOLE_SCREEN_CROP_FORBIDDEN")
    original = source.get("trim_ms") or [None, None]
    first = in_ms if in_ms is not None else original[0]
    last = out_ms if out_ms is not None else original[1]
    first = first if first is not None else 0
    last = last if last is not None else round(measured["duration_s"] * 1000)
    try:
        parse_ms_range(first, last, "recording.source_range")
    except ValueError:
        _fail("RECORDING_TRIM_INVALID")
    if (original[0] is not None and first < original[0]) or (original[1] is not None and last > original[1]):
        _fail("RECORDING_TRIM_EXCEEDS_INTAKE_SCOPE")
    if last > round(measured["duration_s"]*1000) or last-first < 500:
        _fail("RECORDING_TRIM_OUTSIDE_DISPLAY_TRACK")
    # Source and selected clip are now independent time ranges, as in CutPlan.
    selected = list(claim_ids if claim_ids is not None else source["claim_ids"])
    if not set(selected) <= set(source["claim_ids"]):
        _fail("RECORDING_CLAIM_OUTSIDE_INTAKE_SCOPE")
    return {"raw_asset_id":raw_id, "raw_asset_sha256":source["sha256"],
            "raw_row_sha256":fingerprint(source), "account":policy,
            "claims":selected, "claim_binding":_claim_binding(project, selected),
            "source_geometry":measured, "source_time_range_ms":[first,last],
            "crop":box, "redactions":[_rect(rect,box["width"],box["height"])
                                        for rect in (redactions or [])],
            "audio_policy":"MUTE"}


def _filter_graph(recipe: dict) -> str:
    start,end=recipe["source_time_range_ms"]
    c=recipe["crop"]
    graph=[f"trim=start={start/1000:.3f}:end={end/1000:.3f}", "setpts=PTS-STARTPTS",
           f"crop={c['width']}:{c['height']}:{c['x']}:{c['y']}:exact=1"]
    for box in recipe["redactions"]:
        graph.append(f"drawbox=x={box['x']}:y={box['y']}:w={box['width']}:h={box['height']}:color=black@1:t=fill")
    return ",".join(graph+["setsar=1"])


def _visual_fingerprint(source: Path, output: Path, recipe: dict, measured: dict) -> str:
    """Hash every transformed source frame and every actual lossless output frame.

    Unlike geometry alone this rejects a full-screen or unrelated recording
    relabelled to a plausible crop and duration before review.
    """
    def frames(path: Path, index: int, filters: list[str]) -> list[str]:
        proc=hidden_run(["ffmpeg","-nostdin","-v","error","-xerror","-noautorotate",
                         *intake.local_video_input_args(path),"-i",str(path),"-map",f"0:{index}",
                         *filters,"-an","-sn","-dn","-c:v","rawvideo","-pix_fmt","yuv420p",
                         "-threads","1","-f","framehash","-hash","sha256","-"],timeout=600)
        result=[]
        for line in proc.stdout.splitlines():
            if line.startswith("#") or not line.strip():
                continue
            fields=line.split(",")
            if len(fields)!=6 or not re.fullmatch(r"[a-f0-9]{64}",fields[-1].strip()):
                _fail("RECORDING_FRAME_HASH_UNVERIFIED")
            result.append(fields[-1].strip())
        if proc.returncode or not result:
            _fail("RECORDING_FRAME_HASH_UNVERIFIED")
        return result
    source_frames=frames(source,recipe["source_geometry"]["stream_index"],
                         ["-vf",_filter_graph(recipe),"-r",recipe["source_geometry"]["fps_ratio"],"-fps_mode","cfr"])
    output_frames=frames(output,measured["stream_index"],["-fps_mode","passthrough"])
    if len(output_frames)!=measured["frames"] or source_frames!=output_frames:
        _fail("RECORDING_DERIVATIVE_PIXELS_DO_NOT_MATCH_ACTUAL_TRANSFORM")
    return fingerprint({"decoded_frame_sha256":output_frames})


def _paths(project: Path, asset_id: str) -> tuple[Path, Path]:
    if not isinstance(asset_id, str) or not ID_RE.fullmatch(asset_id):
        _fail("RECORDING_DERIVATIVE_ID_INVALID")
    return (_safe(project, DERIVATIVE_DIR / (asset_id + ".mp4")),
            _safe(project, TRANSFORM_DIR / (asset_id + ".json")))


def _transform(project: Path, root: Path, asset_id: str, *, inspect: bool = False) -> tuple[dict, Path, Path]:
    target, sidecar = _paths(project, asset_id)
    record = _read(sidecar)
    recipe = record.get("parameters")
    if (record.get("schema") != TRANSFORM_SCHEMA or record.get("transform_type") != TRANSFORM_TYPE
            or record.get("production_ready") is not False or record.get("provider_generated_bytes") is not False
            or record.get("derived") is not True or record.get("source_generated") is not False
            or record.get("visual_use_authorized") is not False or record.get("publish_authorized") is not False
            or record.get("output_path") != "project://" + target.relative_to(project).as_posix()
            or not isinstance(recipe, dict) or asset_id != "rec-cut-" + fingerprint(recipe)[:24]):
        _fail("RECORDING_TRANSFORM_INVALID")
    source, source_path = _source(project,root,recipe["raw_asset_id"])
    if (recipe.get("raw_asset_sha256") != source["sha256"]
            or record.get("source_asset_sha256") != source["sha256"]
            or recipe.get("raw_row_sha256") != fingerprint(source)
            or recipe.get("account") != _policy(project,root)
            or not isinstance(recipe.get("claims"), list)
            or not set(recipe["claims"]) <= set(source["claim_ids"])
            or recipe.get("claim_binding") != _claim_binding(project, recipe["claims"],
                                                           label=recipe["claim_binding"]["path"])
            or record.get("source_fingerprint") != fingerprint(recipe)
            or recipe.get("audio_policy") != "MUTE"
            or _sha(target) != record.get("output_sha256")):
        _fail("RECORDING_TRANSFORM_STALE")
    source_geometry = _geometry(source_path) if inspect else recipe["source_geometry"]
    start,end=recipe["source_time_range_ms"]
    recomputed = _recipe(project,root,recipe["raw_asset_id"],source,source_geometry,
                         recipe["crop"],start,end,recipe["redactions"],recipe["claims"])
    display = _geometry(target,output=True) if inspect else record["measured_display"]
    if (recomputed != recipe or display != record.get("measured_display")
            or display["width"] != recipe["crop"]["width"] or display["height"] != recipe["crop"]["height"]
            or abs(display["duration_s"]-(end-start)/1000)>min(.12,1/source_geometry["fps"]+.005)
            or not re.fullmatch(r"[a-f0-9]{64}",str(record.get("verified_visual_frame_fingerprint") or ""))):
        _fail("RECORDING_DERIVATIVE_MEASUREMENT_CHANGED")
    if inspect:
        _check_redactions(target, recipe["redactions"], display["frames"])
        if _visual_fingerprint(source_path,target,recipe,display)!=record["verified_visual_frame_fingerprint"]:
            _fail("RECORDING_DERIVATIVE_PIXELS_DO_NOT_MATCH_ACTUAL_TRANSFORM")
    return record, target, sidecar


def _frame_times(path: Path, index: int) -> list[float]:
    result = hidden_run(["ffprobe","-v","error","-select_streams",str(index),"-show_frames",
                         "-show_entries","frame=best_effort_timestamp_time,pts_time",
                         "-of","json",*intake.local_video_input_args(path),str(path)],timeout=300)
    if result.returncode or result.stderr.strip():
        _fail("RECORDING_SOURCE_FRAME_TIME_UNVERIFIED")
    stamps = [float(frame.get("best_effort_timestamp_time",frame.get("pts_time")))
              for frame in json.loads(result.stdout or "{}").get("frames",[])]
    if (not stamps or any(not math.isfinite(stamp) for stamp in stamps)
            or any(b <= a for a,b in zip(stamps,stamps[1:]))):
        _fail("RECORDING_SOURCE_FRAME_TIME_UNVERIFIED")
    return stamps


def _check_redactions(path: Path, boxes: list[dict], frames: int) -> None:
    # Check every output frame inside each real opaque rectangle, not just
    # a declaration. The human still reviews every frame for uncaught secrets.
    for box in boxes:
        vf = (f"crop={box['width']}:{box['height']}:{box['x']}:{box['y']}:exact=1,"
              "signalstats,metadata=mode=print:file=-")
        result = hidden_run(["ffmpeg","-nostdin","-v","error","-xerror",*intake.local_video_input_args(path),"-i",str(path),
                             "-map","0:V:0","-vf",vf,"-f","null","-"],timeout=300)
        for metric in ("YMAX","UMIN","UMAX","VMIN","VMAX"):
            values=[float(value) for value in re.findall(r"lavfi\.signalstats\."+metric+r"=([0-9.]+)",result.stdout)]
            invalid = (any(v>24 for v in values) if metric=="YMAX" else any(abs(v-128)>4 for v in values))
            if result.returncode or len(values)!=frames or invalid:
                _fail("RECORDING_REDACTION_NOT_OPAQUE_IN_EVERY_FRAME")


def prepare(project: Path, root: Path, raw_id: str, *,
            crop: dict | None = None, in_ms: int | None = None,
            out_ms: int | None = None, redactions: list[dict] | None = None,
            claim_ids: list[str] | None = None) -> dict:
    """Materialize a safe visual candidate. The actual clip remains unapproved."""
    project, root = _roots(project,root)
    with motion_import(project):
        _policy(project,root) # The account boundary comes before opening any media.
        source, path = _source(project,root,raw_id)
        recipe = _recipe(project,root,raw_id,source,_geometry(path),
                         crop,in_ms,out_ms,redactions,claim_ids)
        identity = fingerprint(recipe)
        asset_id = "rec-cut-" + identity[:24]
        _dir(project, DERIVATIVE_DIR)
        _dir(project, TRANSFORM_DIR)
        target, sidecar = _paths(project,asset_id)
        if sidecar.is_file():
            prior, _, _ = _transform(project,root,asset_id,inspect=True)
            return _result(project,asset_id,prior,sidecar,True)
        start,end = recipe["source_time_range_ms"]
        c = recipe["crop"]
        version=hidden_run(["ffmpeg","-version"],timeout=15)
        if version.returncode or not version.stdout.splitlines():
            _fail("RECORDING_TRANSFORM_TOOL_UNAVAILABLE")
        flags = ["-map",f"0:{recipe['source_geometry']['stream_index']}",
                 "-vf", _filter_graph(recipe), "-an","-sn","-dn","-map_metadata","-1",
                 "-map_metadata:s:v","-1","-map_chapters","-1", "-c:v","libx264",
                 "-pix_fmt","yuv420p","-preset","medium","-crf","0","-threads","1",
                 "-r",recipe["source_geometry"]["fps_ratio"],"-fps_mode","cfr","-movflags","+faststart"]
        source_times = _frame_times(path,recipe["source_geometry"]["stream_index"])
        cadence = 1/recipe["source_geometry"]["fps"]
        if any(abs((b-a)-cadence)>.002 for a,b in zip(source_times,source_times[1:])):
            _fail("RECORDING_VARIABLE_FRAME_RATE_UNSUPPORTED: explicitly normalize and review before intake")
        expected = [stamp for stamp in source_times if start/1000-1e-7 <= stamp < end/1000-1e-7]
        if not expected:
            _fail("RECORDING_DERIVATIVE_FRAME_SELECTION_MISMATCH")
        with tempfile.TemporaryDirectory(prefix=".recording-cut-", dir=target.parent) as temp:
            pending = Path(temp) / "candidate.mp4"
            job = hidden_run(["ffmpeg","-nostdin","-hide_banner","-v","error","-xerror",
                              "-noautorotate",*intake.local_video_input_args(path),"-i",str(path),*flags,str(pending)],timeout=600)
            if job.returncode or not pending.is_file():
                _fail("RECORDING_TRANSFORM_FAILED")
            measured = _geometry(pending,output=True)
            # One frame of boundary rounding, capped; no stretched or frozen tail.
            tolerance = min(.12, 1 / recipe["source_geometry"]["fps"] + .005)
            if (measured["width"] != c["width"] or measured["height"] != c["height"]
                    or abs(measured["duration_s"] - (end-start)/1000) > tolerance):
                _fail("RECORDING_DERIVATIVE_RANGE_MISMATCH")
            cut_times = _frame_times(pending,measured["stream_index"])
            if (len(cut_times) != len(expected)
                    or abs(measured["duration_s"] - len(expected)*cadence) > .002
                    or any(abs(actual-(original-expected[0])) > .002
                           for actual,original in zip(cut_times,expected))):
                _fail("RECORDING_DERIVATIVE_FRAME_SELECTION_MISMATCH")
            _check_redactions(pending,recipe["redactions"],measured["frames"])
            visual_fingerprint = _visual_fingerprint(path,pending,recipe,measured)
            # The frame probe above decodes the entire picture stream; separately
            # fail a decoder error explicitly before admitting actual output bytes.
            decoded = hidden_run(["ffmpeg","-nostdin","-v","error","-xerror",*intake.local_video_input_args(pending),"-i",str(pending),
                                  "-map","0:V:0","-f","null","-"],timeout=600)
            if decoded.returncode or _sha(path) != source["sha256"]:
                _fail("RECORDING_DERIVATIVE_DECODE_OR_SOURCE_CHANGED")
            source_now, _ = _source(project,root,raw_id)
            if fingerprint(source_now) != recipe["raw_row_sha256"]:
                _fail("RECORDING_TRANSFORM_CONTEXT_CHANGED")
            if recipe["claim_binding"] != _claim_binding(project,recipe["claims"],label=recipe["claim_binding"]["path"]) or recipe["account"] != _policy(project,root):
                _fail("RECORDING_TRANSFORM_CONTEXT_CHANGED")
            digest = _sha(pending)
            if target.is_file():
                # Preserve orphan/old output; reuse only a newly reproduced
                # identical artifact, never overwrite uncertain bytes.
                if _sha(target) != digest:
                    _fail("RECORDING_DERIVATIVE_COLLISION")
            else:
                os.replace(pending,target)
            record = TransformReceipt(
                transform_type=TRANSFORM_TYPE,source_asset_sha256=source["sha256"],
                source_receipt_ref=None,source_fingerprint=identity,
                output_path="project://"+target.relative_to(project).as_posix(),
                output_sha256=digest,parameters=recipe,tool_version=version.stdout.splitlines()[0],
                command_fingerprint=fingerprint({"flags":flags}),created_at=intake._now()
            ).as_dict()
            record.update({"measured_display":measured,"verified_visual_frame_fingerprint":visual_fingerprint,
                           "visual_use_authorized":False,
                           "publish_authorized":False,"distribution_authorized":False})
            _atomic_json(sidecar,record)
        return _result(project,asset_id,record,sidecar,False)


def _result(project: Path, asset_id: str, record: dict, sidecar: Path, reused: bool) -> dict:
    recipe=record["parameters"]
    _, assets = _rows(project)
    raw = assets[recipe["raw_asset_id"]]
    review_template={"schema":RIGHTS_SCHEMA,"source_url":raw["source_ref"],"license_id":None,
                     "reviewed_by":None,"reviewed_at":None,"synthetic":False,"attribution":"",
                     "recording_clip":{"asset_id":asset_id,"transform_receipt_sha256":_sha(sidecar),
                                       "source_sha256":recipe["raw_asset_sha256"],
                                       "output_sha256":record["output_sha256"],
                                       "claim_binding_sha256":recipe["claim_binding"]["sha256"],
                                       **{flag:False for flag in REVIEW_FLAGS}}}
    return {"asset_id":asset_id,"state":"NEEDS_HUMAN_VISUAL_AND_RIGHTS_REVIEW",
            "output_path":record["output_path"],"output_sha256":record["output_sha256"],
            "suggested_review_path":(TRANSFORM_DIR / (asset_id+".review.json")).as_posix(),
            "unapproved_review_template":review_template,
            "transform_receipt":sidecar.relative_to(project).as_posix(),
            "transform_receipt_sha256":_sha(sidecar),"measured_display":record["measured_display"],
            "reused":reused,"production_ready":False,"publish_authorized":False}


def _review_asset(project: Path, root: Path, asset_id: str, review_ref: str,
                  *, require_ledger: bool = False) -> tuple[dict, dict]:
    record, target, sidecar = _transform(project,root,asset_id)
    recipe = record["parameters"]
    review_path = _safe(project,review_ref)
    review = _read(review_path)
    clip = review.get("recording_clip")
    binding = {"asset_id":asset_id,"transform_receipt_sha256":_sha(sidecar),
               "source_sha256":recipe["raw_asset_sha256"],
               "output_sha256":record["output_sha256"],
               "claim_binding_sha256":recipe["claim_binding"]["sha256"]}
    if (review.get("schema") != RIGHTS_SCHEMA or not isinstance(clip,dict)
            or any(clip.get(key) != value for key,value in binding.items())
            or any(clip.get(flag) is not True for flag in REVIEW_FLAGS)):
        _fail("RECORDING_NAMED_PRIVACY_AND_RIGHTS_REVIEW_REQUIRED")
    raw,_ = _source(project,root,recipe["raw_asset_id"])
    if review.get("synthetic") is not False or review.get("source_url") != raw["source_ref"]:
        _fail("RECORDING_REVIEW_SOURCE_OR_LICENSE_MISMATCH")
    if require_ledger:
        ledger = _claim_binding(project,recipe["claims"],label="script/claims.json")
        if ledger["text_sha256"] != recipe["claim_binding"]["text_sha256"]:
            _fail("RECORDING_M5_CLAIM_CHANGED")
    rights = {key:review[key] for key in ("source_url","license_id","reviewed_by","reviewed_at",
                                         "synthetic","attribution") if key in review}
    rights["review_evidence"] = review_ref
    rights["review_evidence_sha256"] = _sha(review_path)
    asset = {"id":asset_id,"repo_path":record["output_path"],"sha256":record["output_sha256"],
             "type":"recording","origin":ORIGIN,"usage_scope":SCOPE,
             "permission":"OWNED" if rights.get("license_id")=="OWNED-BY-OPERATOR" else "LICENSED",
             "license":rights.get("license_id"),"rights":rights,"claim_ids":recipe["claims"],
             "source_ref":raw["source_ref"],"evidence_capable":True,"generated":False,
             "visual_use_authorized":True,"distribution_authorized":False,
             "requires_human_review":True,
             "recording_transform":sidecar.relative_to(project).as_posix(),
             "recording_transform_sha256":_sha(sidecar),
             "frame_size":{"width":record["measured_display"]["width"],"height":record["measured_display"]["height"]},
             "duration_s":record["measured_display"]["duration_s"]}
    normalized = validate_declared_asset(asset,project)
    if normalized.get("review_evidence_sha256") != rights["review_evidence_sha256"]:
        _fail("RECORDING_RIGHTS_REVIEW_CHANGED")
    return asset, {"transform_sha256":_sha(sidecar),
                   "rights_review_sha256":rights["review_evidence_sha256"],
                   "source_sha256":recipe["raw_asset_sha256"],
                   "output_sha256":record["output_sha256"]}


def register_reviewed(project: Path, root: Path, asset_id: str, review_ref: str) -> dict:
    """Only consume a separate named review of the exact already rendered clip."""
    project,root = _roots(project,root)
    with motion_import(project):
        _transform(project,root,asset_id,inspect=True)
        asset, authority = _review_asset(project,root,asset_id,review_ref)
        manifest, by_id = _rows(project)
        if asset_id in by_id and by_id[asset_id] != asset:
            # An explicit new review may replace a stale approval for the very
            # same immutable derivative, not its byte identity.
            previous = by_id[asset_id]
            if (previous.get("sha256") != asset["sha256"]
                    or previous.get("recording_transform_sha256") != asset["recording_transform_sha256"]):
                _fail("RECORDING_REGISTERED_ID_COLLISION")
            manifest["assets"] = [asset if row["id"]==asset_id else row for row in manifest["assets"]]
        elif asset_id not in by_id:
            manifest["assets"].append(asset)
        if by_id.get(asset_id) != asset:
            _atomic_json(_safe(project,intake.MANIFEST),manifest)
        return {"state":"REVIEWED_VISUAL_ASSET_REGISTERED","asset_id":asset_id,
                "authority":authority,"production_ready":False,"publish_authorized":False}


def verify_registered(project: Path, root: Path, asset: dict, *, require_ledger: bool = False) -> dict:
    project,root = _roots(project,root)
    if not derivative_recording(asset):
        _fail("RECORDING_DERIVATIVE_REVIEW_REQUIRED")
    rights = asset.get("rights")
    if not isinstance(rights,dict):
        _fail("RECORDING_NAMED_PRIVACY_AND_RIGHTS_REVIEW_REQUIRED")
    _, registered = _rows(project)
    if asset.get("id") not in registered:
        _fail("RECORDING_DERIVATIVE_NOT_REGISTERED")
    expected, authority = _review_asset(project,root,asset["id"],rights["review_evidence"],
                                        require_ledger=require_ledger)
    if any(asset.get(key) != value or registered[asset["id"]].get(key) != value
           for key,value in expected.items()):
        _fail("RECORDING_REGISTERED_METADATA_CHANGED")
    return authority


def raw_source_digests(rows) -> set[str]:
    result = set()
    for row in rows:
        if not isinstance(row,dict) or derivative_recording(row):
            continue
        path = str(row.get("repo_path") or "").replace("\\","/").casefold()
        if (raw_recording(row) or row.get("origin")=="SELF_CAPTURED"
                or row.get("usage_scope")=="EVIDENCE_REVIEW_REQUIRED"
                or "assets/recordings/" in path):
            if isinstance(row.get("sha256"),str):
                result.add(row["sha256"])
    return result


def verify_selected_shot(project: Path, root: Path, shot: dict) -> dict | None:
    """At actual QC/composition boundaries, never render an original recording."""
    label = shot.get("video") or shot.get("image")
    typed = bool(shot.get("roll") or shot.get("motion_mode"))
    manifest_path = _safe(project,intake.MANIFEST)
    rows = _read(manifest_path).get("assets",[]) if manifest_path.is_file() else []
    row = next((item for item in rows if isinstance(item,dict)
                and item.get("id") == shot.get("asset_id")),None)
    recording_id = str(shot.get("asset_id") or "")
    known = (RAW_ID_RE.fullmatch(recording_id) or ID_RE.fullmatch(recording_id)
             or (row and (raw_recording(row) or derivative_recording(row))))
    raw_hashes = raw_source_digests(rows)
    if not isinstance(label,str):
        if typed or known:
            _fail("RECORDING_SELECTED_PATH_INVALID")
        return None
    try:
        path = checked_asset_path(label,repo_root=root,project_root=project)
    except (OSError,ValueError):
        if (typed or known or raw_hashes or "assets/recordings/" in label.replace("\\","/").casefold()):
            _fail("RECORDING_SELECTED_PATH_INVALID")
        return None
    belongs = recording_path(path,project)
    if typed and (not row or row.get("repo_path") != label):
        _fail("TYPED_SHOT_SELECTED_ASSET_MISMATCH")
    actual_sha = _sha(path) if typed or raw_hashes else None
    if actual_sha in raw_hashes:
        _fail("RECORDING_RAW_ALIAS_FORBIDDEN")
    if typed and actual_sha != row.get("sha256"):
        _fail("TYPED_SHOT_SELECTED_MEDIA_CHANGED")
    if not belongs and not known:
        return None
    _, assets = _rows(project)
    row = assets.get(shot.get("asset_id"))
    if (not row or not derivative_recording(row) or row["repo_path"] != label
            or shot.get("video")!=label or shot.get("source") != label or shot.get("audio_mode") != "dub"
            or (shot.get("image") is not None and shot["image"] != label)
            or shot.get("motion_mode") != "SOURCE" or shot.get("roll") not in ("A_ROLL","B_ROLL")
            or shot.get("claim") not in row.get("claim_ids",[])):
        _fail("RECORDING_SELECTED_DERIVATIVE_REQUIRED")
    from contentops.media.storyboard_adapter import composer_duration, StoryboardContractError
    try:
        duration=composer_duration(shot)
    except StoryboardContractError as exc:
        _fail(str(exc))
    if duration>float(row["duration_s"])+.002:
        _fail("RECORDING_SELECTED_WINDOW_EXCEEDS_REVIEWED_CLIP")
    return verify_registered(project,root,row,require_ledger=True)
