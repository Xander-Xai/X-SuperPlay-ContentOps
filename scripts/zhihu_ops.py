#!/usr/bin/env python3
"""Local-only Zhihu discovery, project resume and native handoff."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from contentops.platforms import zhihu, zhihu_review, zhihu_x_assets
from contentops.routing.models import RoutingError
from contentops.workflow import claim_evidence, preresearch, shared_copy
import graphic_offline
import graphic_project

LOCAL_ROOT = Path("projects/_local")


def location(root, slug):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", slug):
        raise ValueError("use a simple lowercase local project slug")
    root = Path(root).resolve()
    path = shared_copy.inside(root, LOCAL_ROOT / slug)
    if path != root / LOCAL_ROOT / slug:
        raise ValueError("Zhihu workspace may not resolve through a symlink")
    return path


def _project_input(project):
    return shared_copy.document(shared_copy.inside(project, "graphic-input.json"))


def _read_input(path):
    if not path:
        return []
    file = Path(path)
    if not file.is_file() or file.stat().st_size > 2_000_000:
        raise ValueError("missing or oversized candidate input")
    return json.loads(file.read_text(encoding="utf-8-sig"))


def resume(root, slug):
    project = location(root, slug)
    item = _project_input(project)
    ctx = zhihu.validate_context(root, item.get("zhihu_native"))
    if item.get("platform_id") != "zhihu" or item.get("suitable_platforms") != ["zhihu"]:
        raise ValueError("scope does not match the native Zhihu project")
    brief = shared_copy.document(shared_copy.inside(project, "00_brief/brief.json"))
    intent = brief.get("intent") or {}
    route = intent.get("route_context") or {}
    if (intent.get("account_id") != zhihu.PROFILE
            or intent.get("target_pipeline") != "GRAPHIC_TEXT"
            or route.get("native_platform") != "zhihu"
            or route.get("native_format") != ctx["format"]
            or route.get("question_url") != ctx["question_url"]
            or route.get("account_rules_sha256") != ctx["profile_sha256"]
            or route.get("native_observation_sha256") != ctx["attention"]):
        raise ValueError("native format, question or source evidence changed; rebind research")
    if ctx["format"] == "answer":
        question_path = project / "00_brief" / "zhihu-question.json"
        if (not question_path.is_file() or question_path.is_symlink()
                or zhihu.digest(question_path.read_bytes()) != ctx["attention"]):
            raise ValueError("selected question observation is missing or changed; rebind research")
    research = preresearch.check(project)
    claims = claim_evidence.check(project)
    try:
        review = zhihu_review.review_project(project)
    except (OSError, ValueError) as error:
        review = {"ok": False, "status": "NEEDS_REVISION",
                  "blocking": [{"code": "REVIEW_UNREADABLE", "severity": "blocking",
                                "message": str(error)}],
                  "review_required": [], "human_review_required": True,
                  "content_quality_passed": False}
    package_ready = False
    if research["ok"]:
        try:
            graphic_offline.read_current(root, project, validate_claims=False)
            package_ready = True
        except (OSError, ValueError, RuntimeError, KeyError):
            pass
    if package_ready and claims["ok"] and review["ok"]:
        status = "READY_FOR_LOCAL_EXPORT"
    elif package_ready and claims["ok"]:
        status = "NEEDS_DRAFT_REVIEW"
    elif package_ready:
        status = "NEEDS_CLAIM_EVIDENCE"
    elif research["ok"]:
        status = "NEEDS_APPROVED_PACKAGE"
    else:
        status = "NEEDS_SIGNED_RESEARCH"
    return {"slug": slug, "platform": "zhihu", "native_format": ctx["format"],
            "question_url": ctx["question_url"], "research": research["state"],
            "claims": claims["state"], "claims_checked": claims["claims"],
            "claims_detail": "" if claims["ok"] else claims["detail"],
            "draft_review": {"ok": review["ok"], "status": review["status"],
                             "blocking": [item["code"] for item in review.get("blocking", [])],
                             "review_required": [item["code"] for item in review.get("review_required", [])],
                             "heuristic_only": True, "human_review_required": True,
                             "content_quality_passed": False},
            "status": status,
            "external_action": "none", "publish_authorized": False}


def start(root, args):
    path = location(root, args.slug)
    profile, _ = zhihu.current_profile(root)
    fmt = args.format
    if fmt == "answer" and (not args.select or not args.input or not args.question):
        raise ValueError("select a real observed question, using --input, --question and --select")
    if fmt != "answer" and (args.question or args.input or args.select):
        raise ValueError("article and pin start from an explicitly chosen title and public sources")
    if not args.topic or not args.thesis:
        raise ValueError("a chosen topic and the author's own thesis are required")
    refs = [zhihu.https(ref)._replace(query="", fragment="").geturl() for ref in args.source]
    found = None
    title = args.title
    target = ""
    if fmt == "answer":
        target = zhihu.question_url(args.question)
        report = zhihu.candidates(root, _read_input(args.input))
        found = next((row for row in report["candidates"] if row["url"] == target), None)
        if not found or found["decision"] != "ANSWER":
            raise ValueError("this observed question is not ready to answer")
        title = found["title"]
        refs.extend([target, *found["evidence_urls"]])
    if not title or not refs:
        raise ValueError("the chosen title and public source URLs are required")
    ctx = zhihu.native_context(root, fmt, question=target,
                               selection=zhihu.digest(zhihu.encode(found)) if found else None)
    if path.exists():
        original = _project_input(path).get("zhihu_native")
        identity = ("schema", "format", "question_url", "profile_sha256", "attention")
        if (not original or any(ctx[k] != original.get(k) for k in identity)
                or _project_input(path).get("core_thesis") != args.thesis):
            raise ValueError("conflicting scope on existing slug; use resume or choose another slug")
        return resume(root, args.slug)
    graphic_project.new(SimpleNamespace(
        slug=args.slug, title=title, topic=args.topic, thesis=args.thesis, account="explorer",
        platform="zhihu", source=refs,
        image_channel=getattr(args, "image_channel", "existing"), projects_dir=str(path.parent),
    ), editorial_profile=(profile.slug, profile.profile_version), native_context=ctx, emit=False)
    claim_evidence.initialize(path)
    if fmt == "answer":
        question_path = shared_copy.inside(path, "00_brief/zhihu-question.json")
        shared_copy.write_once(question_path, zhihu.encode(found))
    return resume(root, args.slug)


def export(root, slug):
    project = location(root, slug)
    current = _project_input(project)
    ctx = zhihu.validate_context(root, current.get("zhihu_native"))
    state = resume(root, slug)
    if state["status"] != "READY_FOR_LOCAL_EXPORT":
        raise ValueError(state["status"] + ": existing research, copy, Bundle and media gates are mandatory")
    claims = claim_evidence.require(project)
    review = zhihu_review.require(project)
    package_path, package, _ = graphic_offline.read_current(root, project)
    if (package.get("platform") or {}).get("platform_id") != "zhihu":
        raise ValueError("expected a reviewed Zhihu package")
    draft = package["draft"]["path"]
    source = (shared_copy.inside(root, draft[len("repo://"):]) if draft.startswith("repo://")
              else shared_copy.inside(project, draft))
    body = zhihu.native_body(ctx, package, source.read_text(encoding="utf-8"))
    batch = graphic_offline.build(root, project, ["zhihu"])
    directory = shared_copy.inside(project, batch["native_dir"])
    manifest = shared_copy.document(shared_copy.inside(directory, "manifest.json"))
    artifact = next((row for row in manifest["artifacts"] if row["platform"] == "zhihu"), None)
    if not artifact or not artifact.get("file") or artifact.get("blockers"):
        raise ValueError("shared platform format validation blocked local export")
    fmt = ctx["format"]
    body_file = {"answer": "zhihu-answer.md", "article": "zhihu-article.md",
                 "pin": "zhihu-pin.txt"}[fmt]
    raw = (body + "\n").encode("utf-8")
    target = "已有问题的「写回答」" if fmt == "answer" else "创作中心「写文章」" if fmt == "article" else "手工「发想法」"
    images = artifact["images"]
    cover = artifact["cover"] if fmt == "article" else None
    result = {"schema": zhihu.NATIVE, "platform": "zhihu", "format": fmt,
              "state": "AWAITING_NATIVE_HUMAN_REVIEW", "native_editor": target,
              "official_remote_draft": "UNSUPPORTED", "external_action": "none",
              "publish_authorized": False, "production_ready": False,
              "question_url": ctx["question_url"],
              "title": package["title"] if fmt == "article" else None,
              "summary": package["summary"] if fmt == "article" else None,
              "body": body_file, "body_sha256": zhihu.digest(raw), "preview": "local-preview.html",
              "images": images, "cover": cover,
              "ai_assistance": ctx["ai_assistance"],
              "creation_statement_local_only": True,
              "platform_declaration": "OWNER_MUST_SET_IN_EDITOR",
              "account_eligibility": "UNKNOWN",
              "draft_review": {"status": review["status"],
                               "blocking": [item["code"] for item in review["blocking"]],
                               "review_required": [item["code"] for item in review["review_required"]],
                               "heuristic_only": True, "human_review_required": True,
                               "content_quality_passed": False},
              "aigc_provenance": artifact["aigc_provenance"],
              "bundle_sha256": package["bundle_sha256"], "version": package["version"],
              "source_package_sha256": shared_copy.digest(package_path.read_bytes()),
              "portable_media_from_batch": True,
              "claim_evidence": {"state": claims["state"], "claims": claims["claims"],
                                 "artifact_ids": claims["artifact_ids"],
                                 "ledger_sha256": claims["ledger_sha256"]},
              "native_qc": "NOT_RUN", "release": "NOT_RUN", "metrics": "UNKNOWN"}
    # Immutable under a binding that includes both the approved source and actual native bytes.
    key = zhihu.digest(zhihu.encode(result))[:24]
    out = shared_copy.inside(directory, "zhihu-" + fmt + "-" + key)
    out.mkdir(exist_ok=True)
    gallery = []
    copied = set()
    for image in [*([cover] if cover else []), *images]:
        rel = image["preview_file"]
        if rel in copied:
            continue
        media = shared_copy.inside(directory, rel).read_bytes()
        if zhihu.digest(media) != image["sha256"]:
            raise ValueError("native delivery media drift")
        destination = shared_copy.inside(out, rel)
        destination.parent.mkdir(exist_ok=True)
        shared_copy.write_once(destination, media)
        copied.add(rel)
        gallery.append('<figure><img src="' + html.escape(rel, quote=True) + '" alt="' +
                       html.escape(image["alt"], quote=True) + '"></figure>')
    title = html.escape(result["title"] or target)
    item_link = (f'<p>问题：{html.escape(ctx["question_url"])}</p>'
                 if ctx["question_url"] else "")
    preview = (
        '<!doctype html><html lang="zh"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
        'img-src \'self\' file:; style-src \'unsafe-inline\'">'
        '<style>body{max-width:48rem;margin:1rem auto;padding:0 1rem;}pre{white-space:pre-wrap;'
        'overflow-wrap:anywhere;}img{max-width:100%;height:auto;}</style>'
        '</head><body><h1>' + title + '</h1>' + item_link
        + '<p>本地源稿预览；不模拟知乎渲染。代码、公式、表格和链接请在原生编辑器核验。</p>'
        + '<pre>' + html.escape(body) + '</pre>' + "".join(gallery) + '</body></html>\n'
    )
    shared_copy.write_once(out / body_file, raw)
    shared_copy.write_once(out / "local-preview.html", preview.encode("utf-8"))
    shared_copy.write_once(out / "handoff.json", zhihu.encode(result))
    return {**result, "artifact_dir": out.relative_to(project).as_posix()}


def hotspots(root, *, input_path=None, collect=False, limit=30, timeout=12.0,
             trendradar_db=None):
    """Reuse the existing account-scoped hotspot mechanism for Zhihu observations."""
    profile, _ = zhihu.current_profile(root)
    from contentops.routing import hotspot_route

    plan = hotspot_route.make_plan(profile, freshness_hours=72, per_source_limit=limit)
    summary = {
        "plan_id": plan.get("plan_id"),
        "summary": plan.get("summary"),
        "estimated_cost": plan.get("estimated_cost"),
        "sources": [{key: entry.get(key) for key in
                     ("source_id", "name", "query_mode", "max_items", "capability_note", "why")}
                    for entry in (plan.get("sources") or [])],
        "rejected_sources": plan.get("rejected_sources") or [],
    }
    if not collect and input_path is None:
        return {"schema": "contentops.zhihu-hotspot-plan/v1", "platform": "zhihu",
                "source_state": "PLAN_ONLY", "source_plan": summary,
                "network_used": False, "external_action": "none",
                "publish_authorized": False}
    skipped = {}
    collection = None
    if input_path is not None:
        raw = _read_input(input_path)
        if isinstance(raw, dict):
            raw = (raw.get("hotspot_candidates") if "hotspot_candidates" in raw
                   else raw.get("candidates") if "candidates" in raw
                   else raw.get("items"))
        if not isinstance(raw, list) or len(raw) > 200:
            raise ValueError("hotspot input must be a candidates JSON array")
        candidates = []
        for row in raw:
            if not isinstance(row, dict):
                skipped["malformed_candidate"] = skipped.get("malformed_candidate", 0) + 1
                continue
            if not isinstance(row.get("relevance"), dict) or row["relevance"].get("accepted") is not True:
                skipped["off_profile_candidate"] = skipped.get("off_profile_candidate", 0) + 1
                continue
            if isinstance(row.get("quality"), dict) and row["quality"].get("verdict") == "REJECT":
                skipped["rejected_quality_candidate"] = skipped.get("rejected_quality_candidate", 0) + 1
                continue
            expected = hotspot_route.candidate_id_for(profile, row)
            if row.get("candidate_id") and row.get("candidate_id") != expected:
                skipped["wrong_account_candidate"] = skipped.get("wrong_account_candidate", 0) + 1
                continue
            candidates.append(row)
    else:
        result = hotspot_route.collect(
            profile, plan, trendradar_db=trendradar_db,
            trendradar_platforms=("zhihu",), timeout=timeout)
        candidates = result.candidates
        collection = result.to_dict()
    now = datetime.now(timezone.utc)
    observations, provenance, hotspot_candidates = [], [], []
    for row in candidates:
        url = row.get("url")
        try:
            question = zhihu.question_url(url)
        except ValueError:
            skipped["not_question_url"] = skipped.get("not_question_url", 0) + 1
            continue
        try:
            title = zhihu.text(row.get("title"), "title", 300)
        except ValueError:
            skipped["malformed_title"] = skipped.get("malformed_title", 0) + 1
            continue
        observation = {"url": question, "title": title,
                       "observed_at": now.isoformat(), "origin": "public_hotspot_export",
                       "risk": "unknown", "existing_answers": [], "unanswered": "",
                       "owner_contribution": "", "evidence_urls": []}
        observations.append(observation)
        hotspot_candidates.append(row)
        provenance.append({"url": question, "title": title,
                           "candidate_id": row.get("candidate_id"),
                           "source_id": row.get("source_id"),
                           "published_at": row.get("published_at"),
                           "collected_at": row.get("collected_at"),
                           "sources": row.get("sources") or []})
    report = zhihu.candidates(root, observations)
    return {"schema": "contentops.zhihu-hotspot-discovery/v1", "platform": "zhihu",
            "source_state": report["source_state"], "source_plan": summary,
            "collection": collection, "observations": observations,
            "hotspot_candidates": hotspot_candidates,
            "provenance": provenance, "report": report, "skipped": skipped,
            "network_used": bool(collect),
            "external_action": "read_only_public_fetch" if collect else "none",
            "publish_authorized": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("profile", help="show proposed Zhihu account DNA; does not bind an account")
    listing = subs.add_parser("discover", help="score locally supplied Zhihu question observations")
    listing.add_argument("--input", type=Path, help="approved manual or official-export observations")
    starter = subs.add_parser("start", help="start a native format in existing GRAPHIC_TEXT")
    starter.add_argument("--slug", required=True)
    starter.add_argument("--format", choices=zhihu.FORMATS, required=True)
    starter.add_argument("--image-channel", default="existing",
                         choices=("existing", "undecided", "minimax", "codex",
                                  "chatgpt_manual", "programmatic"),
                         help="record the existing image entry for the shared review/rights gate; does not generate or spend")
    starter.add_argument("--topic", required=True)
    starter.add_argument("--thesis", required=True)
    starter.add_argument("--title")
    starter.add_argument("--source", action="append", default=[])
    starter.add_argument("--question")
    starter.add_argument("--input", type=Path)
    starter.add_argument("--select", action="store_true", help="person has selected this exact observed real question, not a review")
    for cmd in ("resume", "export"):
        subs.add_parser(cmd).add_argument("--slug", required=True)
    source = subs.add_parser("hotspots", help="reuse the existing hot-list plan/collector; no login")
    source.add_argument("--plan-only", action="store_true", help="show the source plan without fetching")
    source.add_argument("--collect", action="store_true", help="read the allowlisted public list; no write")
    source.add_argument("--trendradar-db", default=None,
                        help="read-only TrendRadar SQLite database or its directory; only zhihu rows are read")
    source.add_argument("--input", type=Path, help="offline candidates JSON exported from an approved local run")
    source.add_argument("--limit", type=int, default=30)
    source.add_argument("--timeout", type=float, default=12.0)
    comments = subs.add_parser("comment", help="local advisory only; never sends")
    comments.add_argument("--kind", choices=sorted(zhihu.COMMENT_KIND) + ["auto"], default="auto")
    for key in ("question-unsolved", "added-value", "exchange-ended"):
        comments.add_argument("--" + key, choices=("yes", "no"), default=None)
    comments.add_argument("--text", default="", help="operator-supplied comment text; sanitized, not stored")
    comments.add_argument("--comment-id", default="")
    comments.add_argument("--input", type=Path, help="JSON array of comment rows for advisory batch review")
    comments.add_argument("--answer-file", type=Path, help="original answer markdown for context matching")
    comments.add_argument("--slug", help="local project slug whose draft.md is the original answer")
    claims = subs.add_parser("claims", help="graphic claim evidence backed by ClaimLedger/SourceArtifact")
    claims.add_argument("action", choices=("init", "check", "pin", "recheck"))
    claims.add_argument("--slug", required=True)
    review_cmd = subs.add_parser("review", help="advisory draft review against question/sources/claims")
    review_cmd.add_argument("--slug", required=True)
    assets = subs.add_parser("x-assets", help="read-only search over an operator-named local X project")
    assets.add_argument("--x-project", type=Path, required=True)
    assets.add_argument("--query", default="")
    assets.add_argument("--limit", type=int, default=100)
    importer = subs.add_parser("x-import", help="copy one authorized X record into a draft Zhihu project")
    importer.add_argument("--slug", required=True)
    importer.add_argument("--x-project", type=Path, required=True)
    importer.add_argument("--asset-id", required=True)
    importer.add_argument("--confirm", action="store_true")
    importer.add_argument("--owner-attested", action="store_true")
    topic = subs.add_parser("x-topic", help="write a portable X topic candidate from a Zhihu project")
    topic.add_argument("--slug", required=True)
    topic.add_argument("--source-url", default="")
    topic.add_argument("--observed-at", default="")
    topic.add_argument("--insight", default="")
    args = parser.parse_args(argv)
    try:
        if args.command == "profile":
            policy, sha = zhihu.current_profile(ROOT)
            out = {"platform": "zhihu", "profile_sha256": sha, "policy": policy.summary(),
                   "identity_status": policy.dna["identity_status"], "pilot": policy.dna["pilot"]}
        elif args.command == "discover":
            out = zhihu.candidates(ROOT, _read_input(args.input))
        elif args.command == "start":
            out = start(ROOT, args)
        elif args.command == "resume":
            out = resume(ROOT, args.slug)
        elif args.command == "export":
            out = export(ROOT, args.slug)
        elif args.command == "hotspots":
            if args.plan_only and (args.collect or args.input):
                raise ValueError("--plan-only cannot be combined with --collect or --input")
            if args.collect and args.input:
                raise ValueError("--collect and --input are mutually exclusive")
            if args.trendradar_db and not args.collect:
                raise ValueError("--trendradar-db applies only with --collect")
            out = hotspots(ROOT, input_path=args.input, collect=args.collect,
                           limit=args.limit, timeout=args.timeout,
                           trendradar_db=args.trendradar_db)
        elif args.command == "claims":
            project = location(ROOT, args.slug)
            if args.action == "init":
                out = claim_evidence.initialize(project)
            elif args.action == "pin":
                out = claim_evidence.pin(project)
            elif args.action == "recheck":
                out = claim_evidence.recheck(project)
            else:
                out = claim_evidence.check(project)
            print(json.dumps(out, ensure_ascii=True, indent=2))
            if args.action == "recheck":
                return 0 if out.get("state") == "UNCHANGED" else 4
            return 0 if args.action in ("init", "pin") or out.get("ok") else 4
        elif args.command == "review":
            project = location(ROOT, args.slug)
            report = zhihu_review.review_project(project)
            receipt = shared_copy.inside(project, "receipts/zhihu-draft-review.json")
            receipt.parent.mkdir(parents=True, exist_ok=True)
            receipt.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                encoding="utf-8")
            print(json.dumps(report, ensure_ascii=True, indent=2))
            return 0 if report["ok"] else 4
        elif args.command == "x-assets":
            out = zhihu_x_assets.index_x_assets(args.x_project, query=args.query, limit=args.limit)
        elif args.command == "x-import":
            out = zhihu_x_assets.import_x_asset(
                location(ROOT, args.slug), ROOT, args.x_project, args.asset_id,
                confirmed=args.confirm, owner_attested=args.owner_attested)
        elif args.command == "x-topic":
            out = zhihu_x_assets.zhihu_to_x_topic(
                ROOT, location(ROOT, args.slug), source_url=args.source_url,
                observed_at=args.observed_at, insight=args.insight)
        elif args.command == "comment":
            if args.answer_file and args.slug:
                raise ValueError("use either --answer-file or --slug for context, not both")
            answer_text = ""
            if args.answer_file:
                file = Path(args.answer_file)
                if not file.is_file() or file.stat().st_size > 200_000:
                    raise ValueError("missing or oversized answer context file")
                answer_text = file.read_text(encoding="utf-8-sig")
            elif args.slug:
                project = location(ROOT, args.slug)
                answer_text = shared_copy.inside(project, "draft.md").read_text(encoding="utf-8")
            if args.input is not None:
                if args.text or any(value is not None for value in
                                    (args.question_unsolved, args.added_value, args.exchange_ended)):
                    raise ValueError("batch --input carries its own rows; omit single-comment flags")
                rows = _read_input(args.input)
                if isinstance(rows, dict):
                    rows = rows.get("comments")
                out = zhihu.comment_batch(ROOT, rows, answer_text=answer_text)
            else:
                if any(value is None for value in
                       (args.question_unsolved, args.added_value, args.exchange_ended)):
                    raise ValueError("single comment needs explicit question-unsolved, added-value and exchange-ended")
                out = zhihu.comment_advice(
                    kind=args.kind, question_unsolved=args.question_unsolved == "yes",
                    added_value=args.added_value == "yes", exchange_ended=args.exchange_ended == "yes",
                    text=args.text, comment_id=args.comment_id, answer_text=answer_text)
        else:
            raise ValueError("unknown command")
    except (OSError, ValueError, RuntimeError, KeyError, RoutingError) as error:
        print(json.dumps({"status": "BLOCKED", "reason": (str(error) if isinstance(error, (ValueError, KeyError, RoutingError)) and not isinstance(error, json.JSONDecodeError) else "local artifact unreadable or invalid"), "publish_authorized": False},
                         ensure_ascii=True), file=sys.stderr)
        return 4
    print(json.dumps(out, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
