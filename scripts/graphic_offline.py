#!/usr/bin/env python3
"""Offline package export: six editor formats plus an optional native X input.

Two lineages are accepted:

* **Shared copy** — ``receipts/shared-copy-graphic.json`` exists, so the package
  is verified against the reviewed VIDEO source it was projected from.
* **Standalone graphic** — no shared-copy record; the package is verified
  against its own bundle boundary, draft hash, image hashes and rights receipts.
  This is the normal case for a mother copy authored directly as 图文, which has
  no VIDEO project to project from.

Both paths refuse an unauthorized or non-current package; neither publishes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.platforms import graphic_specs, multichannel as mc
from contentops.workflow import shared_copy

SUPPORTED = frozenset(graphic_specs.DELIVERY_GRAPHIC_IDS)


def verify_images(root, project, package):
    # Check the existing image rights receipt and bytes again before export.
    from contentops.media.rights_gate import validate_request_rights
    from contentops.media.visual_task_input import validate_visual_task_input
    cover = package.get("cover")
    for item in [*(package.get("images") or []), *([cover] if cover else [])]:
        path = item["path"]
        image = shared_copy.inside(root, path[len("repo://"):]) if path.startswith("repo://") else shared_copy.inside(project, path)
        if not image.is_file() or hashlib.sha256(image.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError("graphic asset drift")
        validate_visual_task_input(project, image, item)
        current_rights = validate_request_rights({"rights": item["rights"]}, project)
        if current_rights != item["rights"]:
            raise ValueError("graphic asset rights receipt changed")


def _verify_standalone(root, project, package):
    """Verify a mother copy that was authored as 图文, with no VIDEO source.

    Same refusals as the shared path — schema, unauthorized state, handoff
    binding, draft and image hashes — minus the VIDEO lineage that a standalone
    project cannot have.
    """
    handoff_file = project / "receipts" / shared_copy.handoff_filename(shared_copy.GRAPHIC_TEXT)
    if not handoff_file.is_file():
        raise ValueError("standalone graphic package needs receipts/bundle-handoff-graphic_text.json")
    handoff, _ = shared_copy.handoff_for(root, project, shared_copy.GRAPHIC_TEXT)
    draft = package.get("draft") or {}
    ref = draft.get("path") or ""
    draft_file = (shared_copy.inside(root, ref[len("repo://"):]) if ref.startswith("repo://")
                  else shared_copy.inside(project, ref))
    draft_sha = hashlib.sha256(draft_file.read_bytes()).hexdigest()
    if (package.get("schema") != "contentops.graphic-package/v1"
            or package.get("publish_authorized") is not False
            or package.get("production_ready") is not False
            or package.get("status") != "AWAITING_MANUAL_REVIEW"
            or not package.get("images")):
        raise ValueError("graphic package is not current or asserts unauthorized state")
    if (package.get("handoff_sha256") != shared_copy.digest(handoff_file.read_bytes())
            or package.get("bundle_sha256") != handoff.get("bundle_sha256")
            or draft.get("sha256") != draft_sha
            or package.get("account") != handoff.get("account")):
        raise ValueError("standalone graphic package is stale or its hashes drifted")
    from contentops.graphic.package import build_package
    current = build_package(project, handoff_file, project / "graphic-input.json",
                            root, root, bundle_root=root)
    if current != package:
        raise ValueError("graphic package does not match the current approved inputs")
    return {"shared_copy_id": "", "copy_sha256": draft_sha, "source_project": None,
            "claim_lineage": [], "draft_sha256": draft_sha, "lineage": "standalone"}


def read_current(root, project, *, validate_claims=True):
    from contentops.workflow import claim_evidence

    root, project = Path(root).resolve(), Path(project).resolve()
    package_file = shared_copy.inside(project, "receipts/graphic-package.json")
    package = shared_copy.document(package_file)
    if validate_claims:
        claims = claim_evidence.check(project)
        if claims["state"] not in {"NOT_PROVIDED", "VERIFIED"}:
            raise ValueError("CLAIM_EVIDENCE_REQUIRED: " + claims["detail"])
    if (project / shared_copy.GRAPHIC_RECORD).is_file():
        lineage = {**shared_copy.verify_package(root, project, package), "lineage": "shared_copy"}
    else:
        lineage = _verify_standalone(root, project, package)
    verify_images(root, project, package)
    return package_file, package, lineage


def _x_native_input(project, package_file, package, lineage):
    # A native delivery reference, NOT a rendered X draft or a user-authorship
    # declaration. The owner still chooses format and passes x_post/x_longform.
    draft = package["draft"]
    allowed = package.get("suitable_platforms") or graphic_specs.GRAPHIC_PLATFORM_IDS
    if "x" not in allowed:
        raise ValueError("this mother copy excludes X")
    return {
        "schema": "contentops.graphic-native-x-input/v1", "platform": "x",
        "status": "NEEDS_NATIVE_REVIEW", "production_line": "GRAPHIC_TEXT",
        "project": project.name, "bundle_sha256": package["bundle_sha256"],
        "mother_sha256": lineage["copy_sha256"], "version": package.get("version"),
        "source_package_sha256": shared_copy.digest(package_file.read_bytes()),
        "mother_draft": draft, "title": package["title"],
        "summary": package.get("summary") or "",
        "core_thesis": package.get("core_thesis") or "",
        "images": package["images"], "cover": package.get("cover"),
        "claim_lineage": lineage["claim_lineage"],
        "native_formats": ["short_post", "image_post", "thread", "longer_post", "article"],
        "next": "Use the existing x_post or make_content adapt route. Owner evidence and native gates still required.",
        "production_ready": False, "publish_authorized": False, "external_action": "none",
    }


def build(root, project, platforms):
    root, project = Path(root).resolve(), Path(project).resolve()
    if not platforms or len(set(platforms)) != len(platforms):
        raise ValueError("select distinct configured platforms")
    if set(platforms) - set(graphic_specs.GRAPHIC_PLATFORM_IDS):
        raise ValueError("select the seven graphic platforms; Xiaohongshu belongs to VIDEO")
    package_file, package, lineage = read_current(root, project)
    if package.get("suitable_platforms") and set(platforms) - set(package["suitable_platforms"]):
        raise ValueError("platform selection exceeds the reviewed mother-copy scope")
    x_input = _x_native_input(project, package_file, package, lineage) if "x" in platforms else None
    package["_package_root"] = str(project)
    outputs = []
    for pid in platforms:
        if pid == "x":
            continue
        adapter = mc.MultiChannelAdapter(pid, expected_bundle_sha256=package["bundle_sha256"], repo_root=root)
        draft = adapter.pack(package, {"account_slug": package["account"]})
        validation = adapter.validate(draft)
        receipt = adapter.prepare_handoff(draft)
        # A condensed hard-limit draft is not a safe projection. Preserve the
        # blocker but do not write the lossy text as a copyable artifact.
        hard = any(str(b).startswith(("BODY_OVER_HARD", "BODY_REWRITTEN", "TITLE_OVER_HARD")) for b in draft.blockers)
        preview = None if hard or not validation.ok else draft.body
        entry = {"schema": "contentops.shared-graphic-offline/v1", "platform": pid,
                 "lineage": lineage["lineage"],
                 "shared_copy_id": lineage["shared_copy_id"], "copy_sha256": lineage["copy_sha256"],
                 "claim_lineage": lineage["claim_lineage"], "source_package_sha256": shared_copy.digest(package_file.read_bytes()),
                 "draft": draft.as_dict() if preview is not None else None,
                 "validation": validation.as_dict(), "receipt": receipt,
                 "version": package.get("version"), "cover": package.get("cover"),
                 "images": package.get("images") or [],
                 "aigc_provenance": package.get("aigc_provenance"),
                 "status": "AWAITING_PLATFORM_REVIEW" if preview is not None else "BLOCKED",
                 "publish_authorized": False, "production_ready": False, "external_action": "none"}
        outputs.append(entry)
    styled = None
    if any(entry["platform"] == "wechat_article" and entry.get("draft") for entry in outputs):
        from contentops.graphic.render import render
        def img_row(item):
            path = item["path"]
            suffix = Path(path).suffix.lower()
            return {"src": f"media/{item['sha256']}{suffix}", "alt": item["alt"]}
        ref = package["draft"]["path"]
        draft_path = (shared_copy.inside(root, ref[len("repo://"):]) if ref.startswith("repo://")
                      else shared_copy.inside(project, ref))
        cover = img_row(package["cover"]) if package.get("cover") else None
        styled = render(draft_path.read_text(encoding="utf-8"), title=package["title"],
                        images=[img_row(image) for image in package["images"]], cover=cover).encode("utf-8")
    # Directory identity binds the exact source *and* the exact native bytes, so
    # a change to the native writer cannot silently overwrite a reviewed artifact
    # under the old batch digest.
    payloads = _native_payloads(outputs)
    key = shared_copy.digest(shared_copy.encode(
        {"outputs": outputs, "x_native_input": x_input,
         "wechat_styled": shared_copy.digest(styled) if styled is not None else None,
         "native": {pid: hashlib.sha256(raw).hexdigest()
                    for pid, (_, raw) in payloads.items()}}))[:24]
    for entry in outputs:
        name = entry["platform"]
        file = shared_copy.inside(project, "receipts/shared-graphic/" + key + "/" + name + ".json")
        shared_copy.write_once(file, shared_copy.json_bytes(entry))
    _write_native_files(root, project, outputs, key, payloads, x_input, styled)
    return {"schema": "contentops.shared-graphic-batch/v1", "lineage": lineage["lineage"],
            "shared_copy_id": lineage["shared_copy_id"],
            "batch": key, "platforms": [{"platform": e["platform"], "status": e["status"],
                                        "native_format": e["receipt"].get("native_format") or graphic_specs.spec(e["platform"])["native_format"]}
                                       for e in outputs] + ([{"platform": "x", "status": "NEEDS_NATIVE_REVIEW",
                                                               "native_format": "native_reference"}] if x_input else []),
            "native_dir": f"04_layout/native/{key}",
            "external_action": "none", "publish_authorized": False}


_SUFFIX = {"html": ".html", "markdown": ".md", "text": ".txt"}


def _native_payloads(outputs):
    """The exact bytes that will be written per platform: ``{pid: (fmt, raw)}``."""
    payloads = {}
    for entry in outputs:
        draft = entry.get("draft")
        if not draft:
            continue
        fmt = str(draft.get("native_format") or "text")
        title = str(draft.get("title") or "").strip()
        body = str(draft.get("body") or "")
        if fmt in ("text", "html"):
            content = body
        elif title and not body.lstrip().startswith(f"# {title}"):
            content = f"# {title}\n\n{body}\n"
        else:
            content = body + "\n"
        payloads[entry["platform"]] = (fmt, content.encode("utf-8"))
    return payloads


def _write_native_files(root: Path, project: Path, outputs, batch: str, payloads, x_input=None, styled=None) -> None:
    """Write the openable per-platform artifact next to the JSON receipts.

    A JSON receipt is not a deliverable an editor can open. Each shaped draft is
    written under ``04_layout/native/<batch>/<platform>.<md|html|txt>`` — keyed by
    both the batch and the native bytes — with a manifest binding it to the batch
    and the remaining human steps.
    """
    directory = shared_copy.inside(project, f"04_layout/native/{batch}")
    directory.mkdir(parents=True, exist_ok=True)
    def portable(item):
        if not item:
            return None
        ref = item["path"]
        src = shared_copy.inside(root, ref[len("repo://"):]) if ref.startswith("repo://") else shared_copy.inside(project, ref)
        raw = src.read_bytes()
        if shared_copy.digest(raw) != item["sha256"]:
            raise ValueError("image changed after validation")
        name = f"media/{item['sha256']}{src.suffix.lower()}"
        shared_copy.write_once(shared_copy.inside(directory, name), raw)
        return {**item, "preview_file": name}

    manifest = []
    for entry in outputs:
        pid = entry["platform"]
        if pid not in payloads:
            manifest.append({"platform": pid, "status": entry["status"], "file": None})
            continue
        fmt, raw = payloads[pid]
        draft = entry["draft"]
        name = f"{pid}{_SUFFIX.get(fmt, '.txt')}"
        shared_copy.write_once(directory / name, raw)
        manifest.append({"platform": pid, "status": entry["status"],
                         "native_format": fmt, "file": name,
                         "title": str(draft.get("title") or "").strip(),
                         "body_sha256": hashlib.sha256(raw).hexdigest(),
                         "body_bytes": len(raw),
                         "version": entry["version"], "summary": draft["digest"],
                         "tags": draft["suggested_tags"], "category": draft.get("category"),
                         "warnings": draft["warnings"], "blockers": draft["blockers"],
                         "images": [portable(item) for item in entry["images"]],
                         "cover": portable(entry["cover"]), "aigc_provenance": entry["aigc_provenance"],
                         "publish_authorized": False})
    if x_input:
        x_raw = shared_copy.json_bytes({**x_input,
                    "images": [portable(item) for item in x_input["images"]],
                    "cover": portable(x_input.get("cover"))})
        shared_copy.write_once(shared_copy.inside(directory, "x-native-input.json"), x_raw)
        manifest.append({"platform": "x", "status": "NEEDS_NATIVE_REVIEW",
                         "file": "x-native-input.json", "body_sha256": shared_copy.digest(x_raw),
                         "version": x_input["version"], "publish_authorized": False})
    document = {
        "schema": "contentops.graphic-native-manifest/v1",
        "project": project.name,
        "batch": batch,
        "artifacts": manifest,
        "next_action": "OWNER_REVIEW_THEN_PLATFORM_EDITOR_IMPORT",
        "production_ready": False,
        "publish_authorized": False,
    }
    if styled is not None:
        name = "wechat_article.styled.html"
        shared_copy.write_once(shared_copy.inside(directory, name), styled)
        document["styled_wechat_article"] = {"file": name, "sha256": shared_copy.digest(styled),
                                             "status": "LOCAL_PREVIEW_PENDING_NATIVE_QC"}
    (directory / "manifest.json").write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (project / "04_layout" / "native" / "LATEST.json").write_text(
        json.dumps({"batch": batch, "manifest": f"{batch}/manifest.json"},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project", required=True, type=Path)
    p.add_argument("--platform", action="append", choices=graphic_specs.GRAPHIC_PLATFORM_IDS)
    p.add_argument("--all-graphic", action="store_true", help="six editor files plus a separate X native input")
    a = p.parse_args(argv)
    try:
        if a.all_graphic and a.platform:
            raise ValueError("--all-graphic and --platform are mutually exclusive")
        platforms = graphic_specs.GRAPHIC_PLATFORM_IDS if a.all_graphic else (a.platform or graphic_specs.DELIVERY_GRAPHIC_IDS)
        print(json.dumps(build(ROOT, a.project, platforms), ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, RuntimeError, KeyError) as exc:
        print("BLOCKED: " + str(exc), file=sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
