#!/usr/bin/env python3
"""Check or record a human review of a project's final copy.

Examples:
    python scripts/copy_review.py projects/my-episode --check
    python scripts/copy_review.py projects/my-episode --approve \
        --reviewer "Founder" --opinion "Reviewed the final narration" --confirm
    python scripts/copy_review.py projects/my-episode --request-changes \
        --reviewer "Founder" --opinion "Add a source citation" --confirm

A decision is bound to the current copy fingerprint. This command never edits
copy, approves an unchanged or stale fingerprint on behalf of another caller,
or runs production or publication steps.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.workflow import copy_review  # noqa: E402
from contentops.paths import resolve_project, trusted_project_root  # noqa: E402


def _project_path(value: str, *, allow_nested_local: bool = False) -> Path:
    project = resolve_project(value)
    root = trusted_project_root(project, ROOT)
    if root is None:
        raise ValueError(
            "PROJECT_OUTSIDE_REPO: project must be under projects/<slug>") from None
    relative_project = project.relative_to(root)
    # checkout_guard exempts projects/_local/ on a dirty main checkout. Delivery
    # batches nest targets as projects/_local/<batch>/targets/<platform>; allow
    # that layout when --delivery is explicit, while keeping top-level strict.
    local_sandbox = (
        len(relative_project.parts) >= 2
        and relative_project.parts[0] == "_local"
        and (allow_nested_local or len(relative_project.parts) == 2)
    )
    if not local_sandbox and len(relative_project.parts) != 1:
        raise ValueError(
            "PROJECT_INVALID: name projects/<slug> or projects/_local/<slug>")
    if not project.is_dir():
        raise ValueError("PROJECT_MISSING: project directory does not exist")
    return project


def _emit(payload: Dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    print(f"project  {payload.get('project', '-')}")
    print(f"action   {payload.get('action', '-')}")
    print(f"state    {(payload.get('gate') or {}).get('state', payload.get('state', '-'))}")
    gate = payload.get("gate") or {}
    if gate.get("detail"):
        print(f"detail   {gate['detail']}")
    if gate.get("remedy"):
        print(f"next     {gate['remedy']}")


def _read_style_audit(
    project: Path,
    *,
    track: str,
    account_slug: str = "",
    platform: str = "",
    content_id: str = "",
    master_article: Optional[Path] = None,
    shared_master_configured: bool = False,
) -> Dict[str, Any]:
    """Read-only style audit with stable deterministic blockers."""
    from contentops.platforms import platform_audit

    text = ""
    title = ""
    brief_metadata: Optional[Dict[str, Any]] = None
    target_keywords: Optional[list[str]] = None
    longform_data: Optional[Dict[str, Any]] = None
    if track == "graphic":
        brief_file = project / "brief.json"
        if brief_file.is_file():
            try:
                parsed_brief = json.loads(brief_file.read_text(encoding="utf-8"))
                if isinstance(parsed_brief, dict):
                    nested_meta = parsed_brief.get("metadata") if isinstance(parsed_brief.get("metadata"), dict) else {}
                    brief_metadata = {**nested_meta, **parsed_brief}
                    title = str(parsed_brief.get("title") or "").strip()
                    if not platform:
                        platform = str(parsed_brief.get("platform") or "").strip()
                    raw_keywords = parsed_brief.get("target_keywords")
                    if raw_keywords is None:
                        raw_keywords = nested_meta.get("target_keywords")
                    if raw_keywords is None:
                        raw_keywords = parsed_brief.get("keywords")
                    if raw_keywords is None:
                        raw_keywords = nested_meta.get("keywords")
                    if isinstance(raw_keywords, str) and raw_keywords.strip():
                        target_keywords = [
                            part.strip()
                            for part in re.split(r"[,，、;；\s]+", raw_keywords)
                            if part.strip()
                        ]
                    elif isinstance(raw_keywords, list):
                        target_keywords = [str(part).strip() for part in raw_keywords if str(part).strip()]
            except (OSError, ValueError):
                pass
        article = project / "article.md"
        if article.is_file():
            text = article.read_text(encoding="utf-8", errors="replace")
        if not platform and (project / "posts").is_dir():
            platform = "x"
        copy_format = "article" if platform != "x" else "text"
        if platform == "x":
            preferred = project / "posts" / f"{content_id}.json" if content_id else None
            posts = [preferred] if preferred is not None and preferred.is_file() else []
            if not posts:
                posts = sorted((project / "posts").glob("*.json")) if (project / "posts").is_dir() else []
            if posts:
                try:
                    data = json.loads(posts[-1].read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        account_slug = account_slug or str(data.get("account_slug") or "")
                        title = title or str(data.get("title") or "").strip()
                        if target_keywords is None:
                            raw_kw = data.get("target_keywords") or data.get("keywords")
                            if isinstance(raw_kw, list):
                                target_keywords = [str(k).strip() for k in raw_kw if str(k).strip()]
                    parts = (data.get("post_copy") or {}).get("parts") if isinstance(data, dict) else None
                    text = "\n".join(str(part) for part in parts) if isinstance(parts, list) else str(
                        (data.get("text") or data.get("body") or "") if isinstance(data, dict) else "")
                except (OSError, ValueError):
                    pass
            else:
                lf_preferred = project / "longform" / f"{content_id}.json" if content_id else None
                longforms = [lf_preferred] if lf_preferred is not None and lf_preferred.is_file() else []
                if not longforms:
                    longforms = sorted((project / "longform").glob("*.json")) if (project / "longform").is_dir() else []
                if longforms:
                    try:
                        data = json.loads(longforms[-1].read_text(encoding="utf-8"))
                        if isinstance(data, dict):
                            longform_data = data
                            account_slug = account_slug or str(data.get("account_slug") or "")
                            title = title or str(data.get("title") or "").strip()
                            if target_keywords is None:
                                raw_kw = data.get("target_keywords") or data.get("keywords")
                                if isinstance(raw_kw, list):
                                    target_keywords = [str(k).strip() for k in raw_kw if str(k).strip()]
                            title_line = str(data.get("title") or "").strip()
                            sections = ((data.get("body") or {}).get("sections") or [])
                            blocks = [title_line] if title_line else []
                            for sec in sections:
                                if isinstance(sec, dict):
                                    blocks.append(f"{sec.get('heading') or ''}\n{sec.get('body') or sec.get('text') or ''}".strip())
                            text = "\n\n".join(b for b in blocks if b)
                            copy_format = "article"
                    except (OSError, ValueError):
                        pass
                elif text:
                    copy_format = "article"
        if not title and text:
            for line in text.splitlines():
                if line.startswith("# "):
                    title = line[2:].strip()
                    break
    else:
        script_json = project / "script" / "script.json"
        master_md = project / "script" / "master.md"
        if script_json.is_file():
            try:
                data = json.loads(script_json.read_text(encoding="utf-8"))
                lines = [str(row.get("narration") or "") for row in (data.get("lines") or []) if isinstance(row, dict)]
                text = "\n".join(line for line in lines if line.strip())
            except (OSError, ValueError):
                text = ""
        elif master_md.is_file():
            text = master_md.read_text(encoding="utf-8", errors="replace")
        copy_format = "video"

    audit = platform_audit.audit_copy_style(text, account_slug=account_slug, copy_format=copy_format, root=ROOT)
    audit["track"] = track
    if track == "graphic":
        compliance_metadata = brief_metadata if brief_metadata is not None else longform_data
        audit["platform_compliance"] = platform_audit.audit_platform_compliance(
            platform, title, text, metadata=compliance_metadata,
        )
        audit["search_readiness"] = platform_audit.audit_search_readiness(
            platform, title, text, keywords=target_keywords,
        )
    if track == "graphic" and platform != "x":
        if master_article and master_article.is_file():
            parity = platform_audit.audit_reference_link_parity(
                master_article.read_text(encoding="utf-8", errors="replace"), text,
            ) if text else {"ok": True, "missing_urls": []}
            parity["state"] = "CHECKED"
            audit["reference_link_parity"] = parity
        elif shared_master_configured:
            audit["reference_link_parity"] = {
                "state": "MISSING", "ok": False, "missing_urls": [],
            }
        else:
            audit["reference_link_parity"] = {
                "state": "NOT_CONFIGURED", "ok": True, "missing_urls": [],
            }
    gate_blockers = list(audit.get("internal_leak_blockers") or [])
    compliance = audit.get("platform_compliance")
    if isinstance(compliance, dict):
        for blocker in compliance.get("blockers") or []:
            if blocker in {"TOUTIAO_AI_ORIGINAL_CONFLICT", "OUTBOUND_CONTACT_SOLICITATION"}:
                if blocker not in gate_blockers:
                    gate_blockers.append(blocker)
    parity = audit.get("reference_link_parity")
    if isinstance(parity, dict) and parity.get("state") == "MISSING":
        gate_blockers.append("SHARED_MASTER_ARTICLE_MISSING")
    elif isinstance(parity, dict) and not parity.get("ok"):
        gate_blockers.append(f"REFERENCE_LINKS_MISSING:{len(parity.get('missing_urls') or [])}")
    audit["gate_blockers"] = gate_blockers
    return audit


def _handle_batch(args: argparse.Namespace) -> int:
    from contentops.platforms import graphic_brief
    from contentops.workflow import creator_grill, preresearch, shared_copy
    import graphic_daily

    manifest_path = Path(args.batch)
    if not manifest_path.is_absolute():
        manifest_path = (ROOT / manifest_path).resolve()
    else:
        manifest_path = manifest_path.resolve()
    if not manifest_path.is_file():
        payload = {"project": args.batch, "action": "BLOCKED", "state": "BLOCKED",
                   "code": "MANIFEST_MISSING", "detail": f"missing manifest: {manifest_path}"}
        _emit(payload, args.json)
        return 1
    try:
        manifest_rel = manifest_path.relative_to(ROOT.resolve()).as_posix()
        graphic_daily.private_path(ROOT, manifest_rel)
        if manifest_path.name != "daily-manifest.json":
            raise ValueError("manifest must be named daily-manifest.json")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        rows = graphic_daily.validate(ROOT, manifest)
        graphic_daily.validate_batch_layout(ROOT, manifest_path, rows)
        planned = graphic_daily.plan(
            ROOT, manifest, require_image_review=False, require_assets=False,
        )
    except (OSError, ValueError, TypeError, KeyError) as exc:
        payload = {"project": args.batch, "action": "BLOCKED", "state": "BLOCKED",
                   "code": "MANIFEST_INVALID", "detail": str(exc)}
        _emit(payload, args.json)
        return 1
    batch_dir = manifest_path.parent
    missing_targets = [
        f"{t['platform']}:{t['account']}" for t in rows
        if not t.get("skip_reason") and not str(t.get("project") or "").strip()
    ]
    if missing_targets:
        payload = {"project": args.batch, "action": "BLOCKED", "state": "BLOCKED",
                   "code": "DAILY_PLAN_BLOCKED", "targets": missing_targets,
                   "detail": "非跳过目标必须先绑定独立 target project。"}
        _emit(payload, args.json)
        return 1
    active_targets = [
        t for t in rows
        if isinstance(t, dict) and not t.get("skip_reason") and str(t.get("project") or "").strip()
    ]
    exclude = {p.strip() for p in (args.exclude or "").split(",") if p.strip()}
    if exclude:
        active_targets = [t for t in active_targets if t.get("platform") not in exclude]

    plan_by_key = {
        (str(item.get("platform") or ""), str(item.get("account") or "")): item
        for item in planned.get("targets") or []
    }
    for target in active_targets:
        plan_row = plan_by_key.get((str(target["platform"]), str(target["account"])), {})
        plan_state = str(plan_row.get("status") or "BLOCKED")
        if plan_state not in {"READY_TO_BUILD", "READY_FOR_COPY_REVIEW"}:
            payload = {
                "project": args.batch, "action": "BLOCKED", "state": "BLOCKED",
                "code": "DAILY_PLAN_BLOCKED",
                "target": f"{target['platform']}:{target['account']}",
                "blockers": list(plan_row.get("blockers") or [plan_state]),
            }
            _emit(payload, args.json)
            return 1

    # Validate every active account's research_project.
    # For already-selected topics (USER_TOPIC / HOTSPOT_SELECTION) whose 5
    # artifacts are complete & valid (AWAITING_APPROVAL), do NOT force a
    # separate pre-copy signature — co-sign research together with copy approval!
    has_decision = args.approve or args.request_changes
    research_shas: Dict[str, str] = {}
    research_reports: Dict[str, Any] = {}
    grill_reports: Dict[str, Any] = {}
    research_paths: Dict[str, Path] = {}
    require_grill = "creator_grill" in (manifest.get("required_gates") or [])
    if not require_grill:
        for candidate in active_targets:
            candidate_project = graphic_daily.private_path(ROOT, str(candidate["project"]))
            candidate_brief_path = candidate_project / "brief.json"
            candidate_brief = None
            if candidate_brief_path.is_file():
                try:
                    parsed_brief = json.loads(candidate_brief_path.read_text(encoding="utf-8"))
                    candidate_brief = parsed_brief if isinstance(parsed_brief, dict) else None
                except (OSError, ValueError):
                    candidate_brief = None
            if graphic_brief.requires_creator_grill(candidate_project, candidate_brief, root=ROOT):
                require_grill = True
                break
    accounts = {str(t.get("account") or "") for t in active_targets if t.get("account")}
    if not require_grill:
        for account in sorted(accounts):
            rp_rel = str(((manifest.get("editorial") or {}).get(account) or {}).get("research_project") or "").strip()
            if rp_rel and graphic_brief.requires_creator_grill(
                graphic_daily.private_path(ROOT, rp_rel), None, root=ROOT
            ):
                require_grill = True
                break
    co_signed_accounts: list[str] = []
    for account in sorted(accounts):
        rp_rel = str(((manifest.get("editorial") or {}).get(account) or {}).get("research_project") or "").strip()
        if not rp_rel:
            payload = {"project": args.batch, "action": "BLOCKED", "state": "BLOCKED",
                       "code": "PRECOPY_RESEARCH_REQUIRED",
                       "detail": f"account {account} has no research_project"}
            _emit(payload, args.json)
            return 1
        rp_path = graphic_daily.private_path(ROOT, rp_rel)
        res = preresearch.check(rp_path)
        research_reports[account] = res
        research_paths[account] = rp_path
        if not res.get("ok") and not preresearch.can_co_sign_with_copy(res):
            payload = {"project": args.batch, "action": "BLOCKED", "state": "BLOCKED",
                       "code": "PRECOPY_RESEARCH_REQUIRED",
                       "detail": f"{account}: {res.get('state')} — {res.get('detail')}"}
            _emit(payload, args.json)
            return 1
        grill = (creator_grill.check_creator_grill(rp_path, research_project=rp_path)
                 if require_grill else {"status": "NOT_REQUIRED", "ok": True, "blockers": []})
        grill_reports[account] = grill
        if require_grill and not grill.get("ok"):
            payload = {"project": args.batch, "action": "BLOCKED", "state": "BLOCKED",
                       "code": "CREATOR_GRILL_REQUIRED",
                       "detail": f"{account}: {grill.get('status')} — {'; '.join(grill.get('blockers') or [])}"}
            _emit(payload, args.json)
            return 1
        research_shas[account] = str(res.get("artifacts_sha256") or "")

    style_audits: Dict[str, Any] = {}
    for target in active_targets:
        target_project = graphic_daily.private_path(ROOT, str(target["project"]))
        key = f"{target['platform']}:{target['account']}"
        metadata = shared_copy.document(graphic_daily.target_metadata(target_project, target))
        master_article = graphic_brief.resolve_shared_master_article(
            target_project, metadata, root=ROOT,
        )
        shared_master_configured = graphic_brief.shared_master_article_configured(
            target_project, metadata, root=ROOT,
        )
        audit = _read_style_audit(
            target_project,
            track="graphic",
            account_slug=str(target.get("account") or ""),
            platform=str(target.get("platform") or ""),
            content_id=str(target.get("content_id") or ""),
            master_article=master_article,
            shared_master_configured=shared_master_configured,
        )
        style_audits[key] = audit
        if audit.get("gate_blockers"):
            payload = {"project": args.batch, "action": "BLOCKED", "state": "BLOCKED",
                       "code": "COPY_AUDIT_BLOCKED", "target": key,
                       "detail": "; ".join(audit["gate_blockers"])}
            _emit(payload, args.json)
            return 1

    if has_decision:
        status_value = "APPROVED" if args.approve else "CHANGES_REQUESTED"
        reviewed_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        if args.approve:
            for account in sorted(accounts):
                res = research_reports[account]
                if not res.get("ok") and preresearch.can_co_sign_with_copy(res):
                    preresearch.approve(
                        research_paths[account],
                        reviewer=args.reviewer,
                        opinion=args.opinion,
                        reviewed_at=reviewed_at,
                        co_signed_with="batch_review",
                    )
                    co_signed_accounts.append(account)
        record = copy_review.decide_batch(
            batch_dir,
            active_targets,
            status_value=status_value,
            reviewer=args.reviewer,
            opinion=args.opinion,
            reviewed_at=reviewed_at,
            research_sha256=json.dumps(research_shas, sort_keys=True) if len(research_shas) > 1
            else next(iter(research_shas.values()), None),
            root=ROOT,
        )
        payload = {
            "project": manifest_path.relative_to(ROOT.resolve()).as_posix(),
            "action": "BATCH_APPROVAL_RECORDED" if args.approve else "BATCH_CHANGES_REQUESTED",
            "state": record["status"],
            "ok": record["status"] == "APPROVED",
            "co_signed_research": co_signed_accounts,
            "creator_grill_status": {account: report.get("status") for account, report in grill_reports.items()},
            "targets_covered": list(record["targets"].keys()),
            "receipt": (batch_dir / copy_review.BATCH_REVIEW_RECORD).relative_to(ROOT.resolve()).as_posix(),
        }
        _emit(payload, args.json)
        return 0

    statuses = {}
    all_ok = True
    for t in active_targets:
        tp = graphic_daily.private_path(ROOT, str(t["project"]))
        st = copy_review.delivery_review_status(tp, root=ROOT)
        st = dict(st)
        key = f"{t['platform']}:{t['account']}"
        st["style_audit"] = style_audits.get(key) or _read_style_audit(
            tp,
            track="graphic",
            account_slug=str(t.get("account") or ""),
            platform=str(t.get("platform") or ""),
            content_id=str(t.get("content_id") or ""),
        )
        if st["style_audit"].get("gate_blockers"):
            st["ok"] = False
            st["state"] = "COPY_AUDIT_BLOCKED"
            st["blockers"] = list(st["style_audit"]["gate_blockers"])
        statuses[f"{t['platform']}:{t['account']}"] = st
        if not st.get("ok"):
            all_ok = False
    research_states = {acc: str(rep.get("state") or "") for acc, rep in research_reports.items()}
    payload = {
        "project": manifest_path.relative_to(ROOT.resolve()).as_posix(),
        "action": "BATCH_CHECK",
        "track": "graphic",
        "state": "APPROVED" if all_ok else "AWAITING_COPY_REVIEW",
        "ok": all_ok,
        "research_ready": all(
            (rep.get("ok") or preresearch.can_co_sign_with_copy(rep))
            and grill_reports[account].get("ok")
            for account, rep in research_reports.items()
        ),
        "research_states": research_states,
        "targets": statuses,
    }
    _emit(payload, args.json)
    return 0 if all_ok else 1


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("project", nargs="?", default="", help="project directory under projects/<slug>")
    parser.add_argument("--delivery", action="store_true",
                        help="check or sign receipts/delivery-copy-review.json (supports nested projects/_local/<batch>/targets/<platform>)")
    parser.add_argument("--batch", default="",
                        help="daily-manifest.json path to check or sign one batch-review.json across active Chinese graphic targets")
    parser.add_argument("--exclude", default="",
                        help="comma-separated platforms to exclude from --batch signing")
    parser.add_argument("--check", action="store_true",
                        help="check the current fingerprint and review receipt (default)")
    decision = parser.add_mutually_exclusive_group()
    decision.add_argument("--approve", action="store_true",
                          help="record approval of the current copy fingerprint")
    decision.add_argument("--request-changes", action="store_true",
                          help="record that the copy needs changes")
    parser.add_argument("--reviewer", help="name of the human reviewer")
    parser.add_argument("--opinion", help="written review rationale")
    parser.add_argument("--confirm", action="store_true",
                        help="confirm this human review decision")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)

    has_decision = args.approve or args.request_changes
    if args.check and has_decision:
        parser.error("--check cannot be combined with a review decision")
    if has_decision and not args.confirm:
        parser.error("--approve/--request-changes requires explicit --confirm")
    if has_decision and (not args.reviewer or not args.reviewer.strip()):
        parser.error("a review decision requires --reviewer with a non-empty name")
    if has_decision and (not args.opinion or not args.opinion.strip()):
        parser.error("a review decision requires --opinion with a written rationale")
    if not has_decision and (args.reviewer or args.opinion or args.confirm):
        parser.error("--reviewer, --opinion and --confirm require a decision flag")

    if args.batch:
        return _handle_batch(args)
    if not args.project:
        parser.error("project path is required unless --batch is passed")

    style_audit: Optional[Dict[str, Any]] = None
    try:
        project = _project_path(args.project, allow_nested_local=args.delivery)
        action = "CHECK"
        if args.delivery:
            from contentops.platforms import graphic_brief
            from contentops.workflow import creator_grill, preresearch

            brief_doc = None
            brief_file = project / "brief.json"
            if brief_file.is_file():
                try:
                    brief_doc = json.loads(brief_file.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    brief_doc = None
            account_slug = str((brief_doc or {}).get("account_slug") or "")
            platform = str((brief_doc or {}).get("platform") or "")
            style_audit = _read_style_audit(
                project,
                track="graphic",
                account_slug=account_slug,
                platform=platform,
                content_id=str((brief_doc or {}).get("content_id") or ""),
                master_article=graphic_brief.resolve_shared_master_article(project, brief_doc, root=ROOT),
            )
            if has_decision:
                if args.approve and style_audit.get("gate_blockers"):
                    raise ValueError("COPY_AUDIT_BLOCKED: " + "; ".join(style_audit["gate_blockers"]))
                research_base = graphic_brief.resolve_research_project(project, brief_doc, root=ROOT)
                research = preresearch.check(research_base)
                if not research["ok"] and not preresearch.can_co_sign_with_copy(research):
                    raise ValueError(
                        f"PRECOPY_RESEARCH_REQUIRED: {research['state']}: {research['detail']}")
                if args.approve and graphic_brief.requires_creator_grill(project, brief_doc, root=ROOT):
                    grill = creator_grill.check_creator_grill(research_base, research_project=research_base)
                    if not grill.get("ok"):
                        raise ValueError(
                            f"CREATOR_GRILL_REQUIRED: {grill.get('status')}: {'; '.join(grill.get('blockers') or [])}")
                status_value = "APPROVED" if args.approve else "CHANGES_REQUESTED"
                reviewed_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
                if args.approve and not research["ok"] and preresearch.can_co_sign_with_copy(research):
                    preresearch.approve(
                        research_base,
                        reviewer=args.reviewer,
                        opinion=args.opinion,
                        reviewed_at=reviewed_at,
                        co_signed_with="delivery_copy_review",
                    )
                copy_review.decide_delivery(
                    project,
                    status_value=status_value,
                    reviewer=args.reviewer,
                    opinion=args.opinion,
                    reviewed_at=reviewed_at,
                )
                action = "APPROVAL_RECORDED" if args.approve else "CHANGES_REQUESTED_RECORDED"
            gate = copy_review.delivery_review_status(project, brief=brief_doc, root=ROOT)
        else:
            style_audit = _read_style_audit(project, track="video")
            if has_decision:
                if args.approve and style_audit.get("gate_blockers"):
                    raise ValueError("COPY_AUDIT_BLOCKED: " + "; ".join(style_audit["gate_blockers"]))
                research = None
                if args.approve:
                    from contentops.workflow import creator_grill, preresearch

                    # Research-then-copy: a signed pre-copy research gate must be
                    # current before any copy decision can be recorded.
                    research = preresearch.check(project)
                    if not research["ok"] and not preresearch.can_co_sign_with_copy(research):
                        raise ValueError(
                            f"PRECOPY_RESEARCH_REQUIRED: {research['state']}: {research['detail']}")
                    if copy_review.is_brief_driven(project):
                        grill = creator_grill.check_creator_grill(project, research_project=project)
                        if not grill.get("ok"):
                            raise ValueError(
                                f"CREATOR_GRILL_REQUIRED: {grill.get('status')}: {'; '.join(grill.get('blockers') or [])}")
                status_value = "APPROVED" if args.approve else "CHANGES_REQUESTED"
                reviewed_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace(
                    "+00:00", "Z")
                if (research is not None and not research["ok"]
                        and preresearch.can_co_sign_with_copy(research)):
                    preresearch.approve(
                        project,
                        reviewer=args.reviewer,
                        opinion=args.opinion,
                        reviewed_at=reviewed_at,
                        co_signed_with="copy_review",
                    )
                copy_review.decide(
                    project,
                    status_value=status_value,
                    reviewer=args.reviewer,
                    opinion=args.opinion,
                    reviewed_at=reviewed_at,
                )
                action = "APPROVAL_RECORDED" if args.approve else "CHANGES_REQUESTED_RECORDED"
            gate = copy_review.status(project)
    except (OSError, ValueError) as exc:
        message = str(exc)
        code = message.split(":", 1)[0] if ":" in message else "COPY_REVIEW_BLOCKED"
        payload = {"project": args.project, "action": "BLOCKED", "state": "BLOCKED",
                   "code": code, "detail": message}
        _emit(payload, args.json)
        return 1

    if style_audit and style_audit.get("gate_blockers"):
        gate = {**gate, "ok": False, "state": "COPY_AUDIT_BLOCKED",
                "blockers": list(style_audit["gate_blockers"]),
                "detail": "; ".join(style_audit["gate_blockers"])}

    # Resolve ROOT too: Windows may return a long-name project path while the
    # caller supplied the same temp directory through its 8.3 short alias.
    track = "graphic" if args.delivery else "video"
    acct_slug = ""
    plat_id = ""
    for meta_file in (project / "brief.json", project / "project.yaml"):
        if meta_file.suffix == ".json" and meta_file.is_file():
            try:
                m = json.loads(meta_file.read_text(encoding="utf-8"))
                acct_slug = str(m.get("account_slug") or m.get("account_id") or "")
                plat_id = str(m.get("platform") or "")
                break
            except (OSError, ValueError):
                pass
    payload = {
        "project": project.relative_to(ROOT.resolve()).as_posix(),
        "action": action,
        "track": track,
        "state": gate["state"],
        "ok": gate["ok"],
        "gate": gate,
        "style_audit": style_audit or _read_style_audit(
            project, track=track, account_slug=acct_slug, platform=plat_id),
    }
    _emit(payload, args.json)
    if has_decision:
        return 0
    return 0 if gate["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
