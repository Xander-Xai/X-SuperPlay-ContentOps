"""Build, verify and hand off local video packages."""

from __future__ import annotations

import argparse
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from contentops.media.probe import sha256_file as _sha256
from contentops.platforms import video_delivery, video_package, video_specs

from .selection import (
    ROOT, DeliverySelectionError, _account_for, _apply_review_state, _local_package_path,
    _named_final, _probe, _production_selection, _project_yaml, _requested_targets,
    _selected_probe, _selection_record, _validate_requested_variant,
)
from .thumbnails import THUMB_RATIOS, _extract_thumbnails, _hook_end, _horizontal_variant

SAU_ROOT = ROOT / ".runtime" / "sau"
SAU_VENV_BIN = ROOT / ".runtime" / "sau-venv" / "Scripts"
DELIVERY_DIR = "06_delivery"

DISPATCH_SUCCESS = "UPLOADER_EXIT_0"
DISPATCH_REFUSED_EXIT = 2


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat()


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


def dispatch(project_dir: Path, package: dict[str, Any], args: argparse.Namespace,
             *, run, resolve_uploader) -> dict[str, Any]:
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
    executable, resolution = resolve_uploader(args.sau_cmd)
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
                proc = run(list(decision.command), cwd=str(SAU_ROOT),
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


def login(platform_id: str, account: str, args: argparse.Namespace,
          *, run, resolve_uploader) -> dict[str, Any]:
    """Open the uploader's own login flow so a human can scan once.

    Cookie state is the one thing this pipeline cannot manufacture: every
    supported platform authenticates with a QR code or a password prompt. The
    uploader already implements that flow, so this command only locates the
    binary, keeps the browser visible and records what happened.
    """
    executable, resolution = resolve_uploader(args.sau_cmd)
    if resolution == "not_found":
        return {"status": "BLOCKED",
                "reason": "UPLOADER_NOT_INSTALLED: 找不到上传器；先在 .runtime/sau 用 3.10 建 venv 并安装"}

    upstream = str(video_specs.uploader(platform_id)["platform"])
    argv = [executable, upstream, "login", "--account", account, "--headed"]
    print(f"RUNNING (可见窗口，需人工扫码): {' '.join(argv)}", flush=True)
    proc = run(argv, cwd=str(SAU_ROOT))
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


def check(platform_id: str, account: str, args: argparse.Namespace,
          *, run, resolve_uploader) -> dict[str, Any]:
    """Ask the uploader whether the stored login still works."""
    executable, resolution = resolve_uploader(args.sau_cmd)
    if resolution == "not_found":
        return {"status": "BLOCKED", "reason": "UPLOADER_NOT_INSTALLED"}
    upstream = str(video_specs.uploader(platform_id)["platform"])
    proc = run(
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
