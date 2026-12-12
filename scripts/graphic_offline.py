#!/usr/bin/env python3
"""Offline native graphic package export for the six non-X editorial targets.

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

SUPPORTED = set(graphic_specs.DELIVERY_GRAPHIC_IDS)


def verify_images(root, project, package):
    # Check the existing image rights receipt and bytes again before export.
    from contentops.media.rights_gate import validate_request_rights
    for item in package.get("images") or []:
        path = item["path"]
        image = shared_copy.inside(root, path[len("repo://"):]) if path.startswith("repo://") else shared_copy.inside(project, path)
        if not image.is_file() or hashlib.sha256(image.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError("graphic asset drift")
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
    handoff = shared_copy.document(handoff_file)
    draft = package.get("draft") or {}
    draft_file = shared_copy.inside(project, draft.get("path") or "")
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
    return {"shared_copy_id": "", "copy_sha256": draft_sha, "source_project": None,
            "claim_lineage": [], "draft_sha256": draft_sha, "lineage": "standalone"}


def build(root, project, platforms):
    root, project = Path(root).resolve(), Path(project).resolve()
    shared_copy.project_ref(root, project)
    if not platforms or len(set(platforms)) != len(platforms):
        raise ValueError("select distinct configured platforms")
    allowed = SUPPORTED.intersection(graphic_specs.platform_ids())
    if set(platforms) - allowed:
        raise ValueError("only the six non-X editorial targets; X and Xiaohongshu are separate tracks")
    package_file = shared_copy.inside(project, "receipts/graphic-package.json")
    package = shared_copy.document(package_file)
    if (project / shared_copy.GRAPHIC_RECORD).is_file():
        lineage = shared_copy.verify_package(root, project, package)
        lineage = {**lineage, "lineage": "shared_copy"}
    else:
        lineage = _verify_standalone(root, project, package)
    package["_package_root"] = str(project)
    verify_images(root, project, package)
    outputs = []
    for pid in platforms:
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
                 "status": "AWAITING_PLATFORM_REVIEW" if preview is not None else "BLOCKED",
                 "publish_authorized": False, "production_ready": False, "external_action": "none"}
        outputs.append(entry)
    # Directory identity binds the exact source *and* the exact native bytes, so
    # a change to the native writer cannot silently overwrite a reviewed artifact
    # under the old batch digest.
    payloads = _native_payloads(outputs)
    key = shared_copy.digest(shared_copy.encode(
        {"outputs": outputs,
         "native": {pid: hashlib.sha256(raw).hexdigest()
                    for pid, (_, raw) in payloads.items()}}))[:24]
    for entry in outputs:
        name = entry["platform"]
        file = shared_copy.inside(project, "receipts/shared-graphic/" + key + "/" + name + ".json")
        shared_copy.write_once(file, shared_copy.json_bytes(entry))
    _write_native_files(project, outputs, key, payloads)
    return {"schema": "contentops.shared-graphic-batch/v1", "lineage": lineage["lineage"],
            "shared_copy_id": lineage["shared_copy_id"],
            "batch": key, "platforms": [{"platform": e["platform"], "status": e["status"],
                                        "native_format": e["receipt"].get("native_format") or graphic_specs.spec(e["platform"])["native_format"]}
                                       for e in outputs],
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


def _write_native_files(project: Path, outputs, batch: str, payloads) -> None:
    """Write the openable per-platform artifact next to the JSON receipts.

    A JSON receipt is not a deliverable an editor can open. Each shaped draft is
    written under ``04_layout/native/<batch>/<platform>.<md|html|txt>`` — keyed by
    both the batch and the native bytes — with a manifest binding it to the batch
    and the remaining human steps.
    """
    directory = shared_copy.inside(project, f"04_layout/native/{batch}")
    directory.mkdir(parents=True, exist_ok=True)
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
                         "images": list(draft.get("media_refs") or []),
                         "publish_authorized": False})
    document = {
        "schema": "contentops.graphic-native-manifest/v1",
        "project": project.name,
        "batch": batch,
        "artifacts": manifest,
        "next_action": "OWNER_REVIEW_THEN_PLATFORM_EDITOR_IMPORT",
        "production_ready": False,
        "publish_authorized": False,
    }
    # The styled WeChat article is the 公众号精排 product: validated against the
    # pinned gzh-design contract, with inline styles and span-leaf text. It is a
    # different artifact from the plain editor-paste body above, so it is copied
    # beside it and named explicitly instead of being conflated.
    styled = project / "assets" / "article" / "article-gzh.html"
    if styled.is_file():
        shared_copy.write_once(directory / "wechat_article.styled.html",
                               styled.read_bytes())
        document["styled_wechat_article"] = {
            "file": "wechat_article.styled.html",
            "sha256": hashlib.sha256(styled.read_bytes()).hexdigest(),
            "note": "validated by the pinned gzh-design validator; see receipts/gzh-article.json",
        }
    # The manifest is a derived index, not a reviewed artifact: rewrite it so a
    # re-run can record a newly added styled article without a new batch.
    (directory / "manifest.json").write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (project / "04_layout" / "native" / "LATEST.json").write_text(
        json.dumps({"batch": batch, "manifest": f"{batch}/manifest.json"},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project", required=True, type=Path)
    p.add_argument("--platform", action="append", required=True)
    a = p.parse_args(argv)
    try:
        print(json.dumps(build(ROOT, a.project, a.platform), ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, RuntimeError, KeyError) as exc:
        print("BLOCKED: " + str(exc), file=sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
