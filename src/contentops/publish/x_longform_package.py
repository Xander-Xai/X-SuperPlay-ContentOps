"""Packaging a long form for a person, and refusing to be an API.

The short-post publisher (`contentops.publish.publisher`) makes the same
structural point: this repository can hand a person a package, and it cannot
post. A long form needs its own package because the paste target is different —
a Longer Post is one body plus attachments pasted into the compose box, while an
Article is a title, a subtitle, a cover and ordered sections with pictures
placed *inside* the body, assembled in the Articles editor.

Two things the package must carry that a short post does not
------------------------------------------------------------
1. **The frozen fact binding.** The package names the claim ledger and the digest
   it was written against, so a reviewer can tell which version of the numbers
   the prose and the charts used.
2. **One entry per delivered file.** The package lists exactly the media the
   record validated. It cannot merge four pictures into a sheet, and it cannot
   silently drop one.

What the status can be
----------------------
``AWAITING_MANUAL_PUBLISH`` always. There is no branch here that returns
``PUBLISHED``, because nothing here can publish. ``production_ready`` and
``publish_authorized`` are ``False`` on every package this module writes.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from contentops.publish import x_formats, x_image
from contentops.publish.x_longform import (
    delivery_verdict,
    longform_verdict,
    validate_delivery,
    validate_longform,
)
from contentops.publish.x_paths import resolve_inside

__all__ = [
    "AWAITING",
    "LONGFORM_PACKAGE_SCHEMA",
    "LongformPackageBlocked",
    "build_package",
    "write_package",
]

LONGFORM_PACKAGE_SCHEMA = "contentops.x-longform-package/v1"

#: The only status a package can carry. A person changes the record, not this.
AWAITING = "AWAITING_MANUAL_PUBLISH"

#: Two paste paths, because the editor affordances genuinely differ. Both end at
#: a real status URL, recorded by a person.
MANUAL_STEPS = {
    x_formats.LONGER_POST: (
        "Open https://x.com/compose/post and sign in on your own device.",
        "Paste the single body. The weighted estimate in this package is not "
        "authoritative — X's own counter is.",
        "Attach each file in the order listed, and paste its ALT text verbatim.",
        "Post once, then copy the real https://x.com/<handle>/status/<id> link "
        "and record it with `python scripts/x_longform.py --mark-published`.",
    ),
    x_formats.ARTICLE: (
        "Open the Articles editor on your own device and create a new article.",
        "Set the title and subtitle exactly as packaged, then upload the cover.",
        "Paste the sections in order; place each inline picture at its section "
        "and paste its ALT text verbatim.",
        "Check the cover crop and the mobile preview in the editor — the canvas "
        "in this package is a design candidate, not a confirmed platform rule.",
        "Publish once, then copy the real status URL and record it with "
        "`python scripts/x_longform.py --mark-published`.",
    ),
}


class LongformPackageBlocked(RuntimeError):
    """The record is not ready, so there is nothing honest to package."""


def _now(now: Optional[datetime] = None) -> str:
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00", "Z")


def _media_brief(entry: Dict[str, Any], project: Path) -> Dict[str, Any]:
    """One delivered file, measured rather than described."""
    path = resolve_inside(project, str(entry.get("path") or ""))
    if path is None:
        raise LongformPackageBlocked(
            f"media {entry.get('id')!r} path {entry.get('path')!r} leaves the project"
        )
    if not path.is_file():
        raise LongformPackageBlocked(
            f"media {entry.get('id')!r} points at {path}, which does not exist"
        )
    facts = x_image.image_facts(path)
    raw = path.read_bytes()
    try:
        # Both sides resolved: on Windows a temporary project can come back as an
        # 8.3 short path while the resolved file uses the long name, and a
        # string-wise relative_to would then reject a file that is plainly inside.
        recorded = path.relative_to(project.resolve()).as_posix()
    except ValueError as exc:
        # A receipt may never carry an absolute host path, so a file outside the
        # project is refused rather than recorded as one.
        raise LongformPackageBlocked(
            f"media {entry.get('id')!r} resolves outside {project}; move it next "
            "to the record") from exc
    brief = {
        "id": entry.get("id"),
        "role": entry.get("role"),
        "production": entry.get("production"),
        "path": recorded,
        "format": facts.format,
        "width": facts.width,
        "height": facts.height,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "alt": str(entry.get("alt") or "").strip(),
        "claims": [str(item) for item in (entry.get("claims") or [])],
        "section": str(entry.get("section") or "").strip() or None,
        "cover_copy": entry.get("cover_copy") or None,
        "rights": {key: entry["rights"].get(key) for key in
                   ("license_id", "attribution", "source_url", "review_evidence_sha256")},
    }
    # Generated material stays visible as generated in the package, so a person
    # pasting it cannot think a model picture was a capture.
    brief["generated"] = brief["production"] == "generated_support"
    brief["evidence_capable"] = brief["production"] == "real_capture"
    return brief


def _article_body(record: Dict[str, Any], media: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Sections in order, with each section's pictures attached to it."""
    body = record.get("body") or {}
    by_section: Dict[str, List[Dict[str, Any]]] = {}
    for brief in media:
        section = str(brief.get("section") or "")
        if section:
            by_section.setdefault(section, []).append(
                {key: brief[key] for key in ("id", "path", "alt", "role", "sha256")})
    sections: List[Dict[str, Any]] = []
    for section in body.get("sections") or []:
        if not isinstance(section, dict):
            continue
        identifier = str(section.get("id") or "")
        sections.append({
            "id": identifier,
            "heading": str(section.get("heading") or ""),
            "paragraphs": [str(item) for item in (section.get("paragraphs") or [])],
            "media": by_section.get(identifier, []),
        })
    return sections


def build_package(record: Dict[str, Any], account: Dict[str, Any], project: Path,
                  *, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Assemble the manual long-form package.

    Raises :class:`LongformPackageBlocked` when the record is not ``READY`` or,
    when the signed pre-copy research, the
    source artifacts or the review digest are not current. The returned status is
    always :data:`AWAITING`; publishing is a person's act.
    """
    project = Path(project)
    verdict = longform_verdict(record, account, root=project)
    if verdict not in ("READY", "PUBLISHED"):
        issues = validate_longform(record, account, root=project)
        detail = "; ".join(str(issue) for issue in issues) or "no issues were reported"
        raise LongformPackageBlocked(
            f"{record.get('content_id')!r} is {verdict}, not READY: {detail}")

    delivery_state = delivery_verdict(record, account, project)
    if delivery_state != AWAITING:
        issues = validate_delivery(record, account, project)
        detail = "; ".join(str(issue) for issue in issues) or "no issues were reported"
        raise LongformPackageBlocked(
            f"{record.get('content_id')!r} is {delivery_state}, not ready for a "
            f"manual handoff: {detail}")

    profile = x_formats.profile_for(record.get("format"), account)
    media = [_media_brief(entry, project)
             for entry in (record.get("media") or []) if isinstance(entry, dict)]
    facts = record.get("facts") or {}

    package: Dict[str, Any] = {
        "schema": LONGFORM_PACKAGE_SCHEMA,
        "content_id": str(record.get("content_id") or "x-longform"),
        "account_slug": account.get("slug"),
        "format": profile.key,
        "format_label": profile.label,
        "built_at": _now(now),
        "publication_mode": "MANUAL_ONLY",
        "status": AWAITING,
        "delivery_state": delivery_state,
        "verdict": verdict,
        "language": record.get("language"),
        "mode": record.get("mode"),
        "label": record.get("label"),
        "proof_grade": record.get("proof_grade"),
        "audience_job": record.get("audience_job"),
        "unique_artifact_ref": record.get("unique_artifact_ref"),
        "experiment_variable": record.get("experiment_variable"),
        "title": str(record.get("title") or "").strip() or None,
        "subtitle": str(record.get("subtitle") or "").strip() or None,
        "hook": record.get("hook"),
        "core_judgment": record.get("core_judgment"),
        "counter_evidence": record.get("counter_evidence"),
        "action": record.get("action"),
        "sources_note": record.get("sources_note"),
        "facts": {
            "ledger_ref": facts.get("ledger_ref"),
            "locked_sha256": facts.get("locked_sha256"),
            "frozen_at": facts.get("frozen_at"),
            "checked_at": facts.get("checked_at"),
            "claims": [str(item) for item in (facts.get("claims") or [])],
        },
        "numbers": record.get("numbers") or [],
        "media": media,
        "review": record.get("review"),
        "originality": record.get("originality"),
        "manual_steps": list(MANUAL_STEPS[profile.key]),
        "platform_confirmation": profile.platform_confirmation,
        "production_ready": False,
        "publish_authorized": False,
    }

    if profile.key == x_formats.LONGER_POST:
        parts = [str(part) for part in ((record.get("body") or {}).get("parts") or [])]
        package["body"] = {
            "parts": parts,
            "budget": profile.weight_budget,
            "note": "one body, pasted once; the composer is the length authority",
        }
    else:
        package["body"] = {
            "sections": _article_body(record, media),
            "note": "place each inline picture at its section in the Articles editor",
        }
    return package


def write_package(project: Path, record: Dict[str, Any], account: Dict[str, Any],
                  *, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Build the package and write it under ``receipts/``.

    Returns the package with ``receipt_path`` added. The receipt is evidence, not
    a publication: nothing in it can claim a post exists.
    """
    project = Path(project)
    package = build_package(record, account, project, now=now)
    receipts = project / "receipts"
    receipts.mkdir(parents=True, exist_ok=True)
    # One receipt per record, not one per project: a second long form must not
    # overwrite the evidence that the first was packaged and handed over.
    identifier = str(package.get("content_id") or "x-longform")
    target = receipts / f"x-longform-package-{identifier}.json"
    target.write_text(json.dumps(package, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    package["receipt_path"] = target.relative_to(project).as_posix()
    return package
