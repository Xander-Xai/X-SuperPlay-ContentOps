#!/usr/bin/env python3
"""Grade, package and record an X long form — a Longer Post or an X Article.

This is the long-form sibling of ``scripts/x_post.py``. It never publishes: a
``--package`` run writes a manual handoff receipt and stops. A person pastes into
the composer or the Articles editor and records the real status URL afterwards.

Why a second entry point instead of more flags
----------------------------------------------
``x_post.py`` grades a short post and its 280/3 contract is pinned by the account
DNA checker. Growing that command into "sometimes an article" would put the
short-post gate behind a branch, which is exactly where a 280-character post
eventually slips through as a long one. The two record types have separate
files, separate schemas and separate receipts.

Usage
-----
```
python scripts/x_longform.py projects/x-growth-en --formats
python scripts/x_longform.py projects/x-growth-en --new --id 20261212-001 \
    --format article --language en --mode source_analysis \
    --purpose rewards_mainline --original-input notes/topic.md --declared-by Xander
python scripts/x_longform.py projects/x-growth-en --id 20261212-001 --check
python scripts/x_longform.py projects/x-growth-en --id 20261212-001 --package
python scripts/x_longform.py projects/x-growth-en --id 20261212-001 \
    --mark-published --url https://x.com/<handle>/status/<id>
```

Exit codes: ``0`` ready/packaged, ``1`` refused or blocked, ``2`` unusable input.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from x_post import Refusal, account_for, valid_status_url  # noqa: E402

from contentops.platforms import graphic_brief, x_article_sync  # noqa: E402
from contentops.publish import x_formats  # noqa: E402
from contentops.publish import x_posts_table  # noqa: E402
from contentops.publish.x_paths import (  # noqa: E402
    ContentRecordPathError, content_record_path, create_content_record, verify_record_id,
)
from contentops.publish.x_tables import PENDING_STATUS  # noqa: E402
from contentops.publish.x_longform import (  # noqa: E402
    SCHEMA,
    attached_graphic_bundle_digest,
    LongformFormatError,
    delivery_verdict,
    load_longform,
    longform_verdict,
    validate_delivery,
    validate_longform,
)
from contentops.publish.x_longform_package import (  # noqa: E402
    LongformPackageBlocked,
    write_package,
)

RECORD_DIR = "longform"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00", "Z")


def record_path(project: Path, content_id: str) -> Path:
    try:
        return content_record_path(project, content_id, kind="longform")
    except ContentRecordPathError as exc:
        raise Refusal(exc.code, exc.detail) from None


def _load_exact_longform(path: Path, content_id: str) -> Dict[str, Any]:
    record = load_longform(path)
    try:
        verify_record_id(record, content_id)
    except ContentRecordPathError as exc:
        raise Refusal(exc.code, exc.detail) from None
    return record


def action_new(project: Path, account: Dict[str, Any], content_id: str,
               fmt: str, language: str, mode: str, purpose: str,
               original_input: str, declared_by: str, topic: str) -> Dict[str, Any]:
    """Scaffold a record that fails loudly until an author fills it in.

    The scaffold deliberately does not pre-fill prose: an empty article that
    "checks" because defaults were supplied is how a template becomes a post.
    """
    language = language or account.get("default_post_language") or "en"
    modes = [p["name"] for p in account.get("content_pillars") or [] if p.get("name")]
    mode = mode or ("source_analysis" if "source_analysis" in modes else next(iter(modes), ""))
    x_formats.profile_for(fmt, account)  # refuses an unknown format here
    path = record_path(project, content_id)
    if path.exists():
        raise Refusal("RECORD_EXISTS", f"{path} already exists")
    try:
        bundle_digest = attached_graphic_bundle_digest(project)
    except LongformFormatError as exc:
        raise Refusal("GRAPHIC_BUNDLE_BLOCKED", str(exc)) from None
    record: Dict[str, Any] = {
        "schema": SCHEMA,
        "account_slug": account.get("slug"),
        "content_id": content_id,
        "format": fmt,
        "language": language,
        "mode": mode,
        "status": "draft",
        "status_url": None,
        "topic": topic or "",
        **({"source_bundle_sha256": bundle_digest} if bundle_digest else {}),
        "title": "",
        "subtitle": "",
        "hook": "",
        "core_judgment": "",
        "counter_evidence": "",
        "action": "",
        "sources_note": "",
        "body": {"parts": []} if fmt == x_formats.LONGER_POST else {"sections": []},
        "facts": {
            "ledger_ref": "",
            "locked_sha256": "",
            "frozen_at": "",
            "checked_at": "",
            "claims": [],
        },
        "numbers": [],
        "media": [],
        "visual_evidence_required": True,
        "deliverables": 0,
        "audience_job": "",
        "proof_grade": "",
        "unique_artifact_ref": "",
        "experiment_variable": "",
        "theses": [],
        "red_team": [],
        "review": None,
        "originality": {
            "purpose": purpose,
            "ai_assistance": [],
            "platform_eligibility": "NOT_ASSESSED",
            "author_input": {
                "state": "provided" if original_input else "unknown",
                "kind": "owner_notes",
                "ref": original_input,
                "declared_by": declared_by,
                "declared_at": _now() if original_input else "",
            },
        },
    }
    try:
        create_content_record(project, record, kind="longform")
    except ContentRecordPathError as exc:
        raise Refusal(exc.code, exc.detail) from None
    except FileExistsError:
        raise Refusal("RECORD_EXISTS", f"{path.name} already exists") from None
    return {"action": "new", "content_id": content_id, "record": path.as_posix(),
            "next": "fill the prose, facts and media, then run --check"}


def _issues_payload(issues: List[Any]) -> List[Dict[str, str]]:
    return [issue.as_dict() for issue in issues]


def action_check(project: Path, account: Dict[str, Any], content_id: str) -> Dict[str, Any]:
    record = _load_exact_longform(record_path(project, content_id), content_id)
    issues = validate_longform(record, account, root=Path(project))
    verdict = longform_verdict(record, account, root=Path(project))
    delivery = delivery_verdict(record, account, Path(project))
    delivery_issues = validate_delivery(record, account, Path(project))
    return {"action": "check", "content_id": content_id, "verdict": verdict,
            "delivery_verdict": delivery, "issues": _issues_payload(issues),
            "delivery_issues": _issues_payload(delivery_issues)}


def action_package(project: Path, account: Dict[str, Any], content_id: str) -> Dict[str, Any]:
    record = _load_exact_longform(record_path(project, content_id), content_id)
    verdict = longform_verdict(record, account, root=Path(project))
    delivery = delivery_verdict(record, account, Path(project))
    if verdict not in ("READY", "PUBLISHED") or delivery != "AWAITING_MANUAL_PUBLISH":
        issues = validate_delivery(record, account, Path(project))
        raise Refusal(
            "PACKAGE_REFUSED",
            f"{content_id} is {verdict} / {delivery}; a long-form package is built "
            "from a record whose research, facts and review are all current, not "
            "from an intention",
            issues)
    package = write_package(Path(project), record, account)
    return {"action": "package", "content_id": content_id, "verdict": verdict,
            "delivery_verdict": delivery,
            "status": package["status"], "receipt": package["receipt_path"],
            "portable_path": package["portable_path"],
            "format": package["format"]}


def action_sync_draft(
    project: Path,
    account: Dict[str, Any],
    content_id: str,
    *,
    session: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Sync a validated X Article record to X Articles draft via ``wechatsync:x``."""
    project = Path(project).resolve()
    record = _load_exact_longform(record_path(project, content_id), content_id)
    if str(record.get("format") or "").strip().lower() != x_formats.ARTICLE:
        raise Refusal(
            "X_ARTICLE_FORMAT_REQUIRED",
            f"{content_id} has format {record.get('format')!r}; wechatsync:x only syncs "
            "X Articles drafts (format='article'). Use --package for Longer Posts.",
        )
    verdict = longform_verdict(record, account, root=project)
    delivery = delivery_verdict(record, account, project)
    if verdict not in ("READY", "PUBLISHED") or delivery != "AWAITING_MANUAL_PUBLISH":
        issues = validate_delivery(record, account, project)
        raise Refusal(
            "SYNC_DRAFT_REFUSED",
            f"{content_id} is {verdict} / {delivery}; all longform and delivery gates "
            "must pass before syncing a draft to X Articles",
            issues,
        )
    out_dir = project / "deliveries" / content_id
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path, local_assets, cover_path = x_article_sync.render_longform_article_markdown(
        record, project_dir=project, out_path=out_dir / "x-article-sync.md",
    )
    screenshot_path = out_dir / "x-article-draft-readback.png"
    sync_res = x_article_sync.sync_x_article_draft(
        project_dir=project,
        account_slug=str(account.get("slug") or record.get("account_slug") or ""),
        title=str(record.get("title") or "").strip(),
        markdown_path=md_path,
        cover_path=cover_path,
        assets=local_assets,
        session=session,
        readback_screenshot=screenshot_path,
    )
    receipt_path = out_dir / "x-article-draft-receipt.json"
    disk_receipt = graphic_brief.sanitize_receipt({
        **sync_res,
        "content_id": content_id,
        "format": x_formats.ARTICLE,
        "sync_markdown": graphic_brief.relative_ref(md_path, project),
    }, project)
    receipt_path.write_text(json.dumps(disk_receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if not sync_res.get("ok"):
        raise Refusal(
            str(sync_res.get("failed_stage") or "SYNC_DRAFT_FAILED").upper(),
            str(sync_res.get("reason") or "wechatsync:x draft sync failed"),
        )
    return {
        "action": "sync-draft",
        "content_id": content_id,
        "format": x_formats.ARTICLE,
        "status": sync_res.get("status"),
        "draft_id": sync_res.get("draft_id"),
        "draft_url": sync_res.get("draft_url"),
        "readback": sync_res.get("readback"),
        "receipt": receipt_path.relative_to(project).as_posix(),
        "draft_only": True,
        "published": False,
        "publish_authorized": False,
        "production_ready": False,
    }


def action_mark_published(project: Path, account: Dict[str, Any], content_id: str,
                          url: str) -> Dict[str, Any]:
    path = record_path(project, content_id)
    record = _load_exact_longform(path, content_id)
    verdict = longform_verdict(record, account, root=Path(project))
    repeated_report = (verdict == "USER_REPORTED_UNVERIFIED"
                       and record.get("status_url") == url.strip())
    if verdict != "READY" and not repeated_report:
        raise Refusal(
            "NOT_READY",
            f"{content_id} is {verdict}; publication is recorded for a record that "
            "passed every gate, and a URL does not make a draft ready",
            validate_longform(record, account, root=Path(project)))
    delivery = delivery_verdict(record, account, Path(project))
    if (delivery != "AWAITING_MANUAL_PUBLISH" and
            not (repeated_report and delivery == "PUBLICATION_ALREADY_REPORTED")):
        raise Refusal(
            "NOT_DELIVERABLE",
            f"{content_id} is {delivery}; the research, the facts or the human "
            "review is not current, so a URL cannot make it published",
            validate_delivery(record, account, Path(project)))

    publication = account.get("publication") or {}
    handle = str(publication.get("handle") or "").strip()
    if not valid_status_url(url):
        raise Refusal("URL_INVALID",
                      f"{url!r} is not an https://x.com/<handle>/status/<id> link")
    if publication.get("handle_status") != "CONFIRMED" or not handle:
        raise Refusal("HANDLE_UNCONFIRMED", "Confirm this account's X handle first")
    if not valid_status_url(url, handle=handle):
        raise Refusal("URL_FOREIGN",
                      f"{url!r} was not posted by @{handle}; a different account's "
                      "post is not evidence that this one went out")

    recorded_handle = handle
    record["status"] = PENDING_STATUS
    record["publication_evidence"] = "USER_REPORTED_UNVERIFIED"
    record["status_url"] = url.strip()
    record.setdefault("publication_reported_at", _now())
    record["status_url_handle"] = recorded_handle
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")

    # Enter the private posts table the learning loop already reads. Without this
    # row a published long form is invisible to the T+24H/T+72H/T+7D windows.
    row_path = x_posts_table.upsert_row(Path(project), {
        "content_id": content_id,
        "status": PENDING_STATUS,
        "x_post_url": url.strip(),
        "account_handle": recorded_handle,
        "notes": (f"long form ({record.get('format')}); status and URL recorded by "
                  "scripts/x_longform.py --mark-published; post_published_at stays "
                  "blank until it is observed"),
    })
    return {"action": "mark-published", "content_id": content_id, "url": url,
            "posts_table": row_path.relative_to(Path(project)).as_posix(),
            "account_handle": recorded_handle,
            "url_syntax_valid": True, "account_handle_matches": True if handle else None,
            "publication_evidence": "USER_REPORTED_UNVERIFIED", "verified": False,
            "note": "recorded from a URL a person supplied; this tool cannot verify "
                    "the link and did not post anything"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Grade, package and record an X long form. Never publishes.")
    parser.add_argument("project", help="X project directory, e.g. projects/x-growth-en")
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--formats", action="store_true",
                         help="print the native format catalog and exit")
    actions.add_argument("--new", action="store_true", help="scaffold a record")
    actions.add_argument("--check", action="store_true", help="grade a record")
    actions.add_argument("--package", action="store_true",
                         help="write the manual package receipt")
    actions.add_argument("--sync-draft", action="store_true",
                         help="sync an X Article record to X Articles draft via wechatsync:x (draft only)")
    actions.add_argument("--mark-published", action="store_true",
                         help="record a real status URL a person supplied")
    parser.add_argument("--id", dest="content_id", help="content id, e.g. 20261212-001")
    parser.add_argument("--format", dest="fmt",
                        choices=(x_formats.LONGER_POST, x_formats.ARTICLE),
                        default=x_formats.ARTICLE)
    parser.add_argument("--language", choices=("zh", "en"))
    parser.add_argument("--mode")
    parser.add_argument("--purpose", choices=("rewards_mainline", "general_writing"),
                        default="rewards_mainline")
    parser.add_argument("--original-input", default="",
                        help="repo- or project-relative owner artifact")
    parser.add_argument("--topic", default="", help="the subject, for --new")
    parser.add_argument("--declared-by", default="", help="the person declaring the input")
    parser.add_argument("--url", help="the real x.com/<handle>/status/<id> URL")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)

    if args.formats:
        project = Path(args.project)
        account: Dict[str, Any] = {}
        try:
            account = account_for(project)
        except Refusal:
            # The catalog is also useful without a project; the defaults are the
            # account's own numbers only when an account resolves.
            account = {}
        payload = x_formats.describe(account)
        print(json.dumps(payload, indent=2, ensure_ascii=False) if args.json
              else _format_catalog(payload))
        return 0

    if not args.content_id:
        print("[x_longform] --id is required for this action", file=sys.stderr)
        return 2

    try:
        project = Path(args.project)
        account = account_for(project)
        if args.new:
            result = action_new(project, account, args.content_id, args.fmt,
                                args.language, args.mode, args.purpose,
                                args.original_input, args.declared_by, args.topic)
        elif args.check:
            result = action_check(project, account, args.content_id)
        elif args.package:
            result = action_package(project, account, args.content_id)
        elif args.sync_draft:
            result = action_sync_draft(project, account, args.content_id)
        else:
            if not args.url:
                print("[x_longform] --mark-published needs --url", file=sys.stderr)
                return 2
            result = action_mark_published(project, account, args.content_id, args.url)
    except Refusal as refusal:
        print(f"[x_longform] REFUSED {refusal.code}: {refusal.detail}", file=sys.stderr)
        for issue in refusal.issues:
            print(f"  {issue}", file=sys.stderr)
        return 1
    except (LongformFormatError, LongformPackageBlocked, x_posts_table.TableError) as exc:
        print(f"[x_longform] BLOCKED: {exc}", file=sys.stderr)
        return 1
    except x_formats.UnknownFormat as exc:
        print(f"[x_longform] BLOCKED: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        _print_result(result)
    if result.get("action") == "check":
        return 0 if result.get("verdict") in ("READY", "USER_REPORTED_UNVERIFIED") else 1
    return 0


def _format_catalog(payload: Dict[str, Any]) -> str:
    lines = [f"X native formats ({payload['schema']})", ""]
    for profile in payload["formats"]:
        parts = (f"{profile['parts_min']}" if profile["parts_min"] == profile["parts_max"]
                 else f"{profile['parts_min']}-{profile['parts_max']}")
        lines.append(f"  {profile['key']:<12} {profile['label']}")
        lines.append(f"    record      {profile['record_schema']}")
        lines.append(f"    parts       {parts}")
        lines.append(f"    budget      {profile['weight_budget'] or 'n/a (rich text)'}")
        lines.append(f"    title       {'required' if profile['needs_title'] else 'no'}")
        lines.append(f"    cover       {'required' if profile['needs_cover'] else 'no'}")
        lines.append(f"    inline media {'yes' if profile['inline_media'] else 'no'}")
        lines.append(f"    limits      {profile['limits_source']}")
        lines.append(f"    confirmed   {profile['platform_confirmation']}")
        lines.append("")
    lines.append(payload["note"])
    return "\n".join(lines)


def _print_result(result: Dict[str, Any]) -> None:
    action = result.get("action")
    if action == "new":
        print(f"created {result['record']}")
        print(result["next"])
        return
    if action == "check":
        print(f"{result['content_id']}: {result['verdict']} "
              f"(delivery: {result['delivery_verdict']})")
        for issue in result["issues"]:
            print(f"  {issue['code']}: {issue['detail']}")
        delivered = {issue["code"] for issue in result["issues"]}
        for issue in result["delivery_issues"]:
            if issue["code"] in delivered:
                continue
            print(f"  [delivery] {issue['code']}: {issue['detail']}")
        return
    if action == "package":
        print(f"{result['content_id']}: {result['status']} ({result['format']})")
        print(f"receipt: {result['receipt']}")
    if result.get("portable_path"):
        print(f"manual copy and media: {result['portable_path']}")
        print("A package is not a publication. Paste it by hand, then record the "
              "real status URL.")
        return
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
