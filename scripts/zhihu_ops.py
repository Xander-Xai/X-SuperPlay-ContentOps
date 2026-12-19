#!/usr/bin/env python3
"""Local-only Zhihu discovery, project resume and native handoff."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from contentops.platforms import zhihu
from contentops.routing.models import RoutingError
from contentops.workflow import preresearch, shared_copy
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
    research = preresearch.check(project)
    package_ready = False
    if research["ok"]:
        try:
            graphic_offline.read_current(root, project)
            package_ready = True
        except (OSError, ValueError, RuntimeError, KeyError):
            pass
    return {"slug": slug, "platform": "zhihu", "native_format": ctx["format"],
            "question_url": ctx["question_url"], "research": research["state"],
            "status": ("READY_FOR_LOCAL_EXPORT" if package_ready else "NEEDS_APPROVED_PACKAGE"
                       if research["ok"] else "NEEDS_SIGNED_RESEARCH"),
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
    return resume(root, args.slug)


def export(root, slug):
    project = location(root, slug)
    current = _project_input(project)
    ctx = zhihu.validate_context(root, current.get("zhihu_native"))
    state = resume(root, slug)
    if state["status"] != "READY_FOR_LOCAL_EXPORT":
        raise ValueError(state["status"] + ": existing research, copy, Bundle and media gates are mandatory")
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
              "ai_assistance": ctx["ai_assistance"], "aigc_provenance": artifact["aigc_provenance"],
              "bundle_sha256": package["bundle_sha256"], "version": package["version"],
              "source_package_sha256": shared_copy.digest(package_path.read_bytes()),
              "portable_media_from_batch": True,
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
    comments = subs.add_parser("comment", help="local advisory only")
    comments.add_argument("--kind", choices=sorted(zhihu.COMMENT_KIND), required=True)
    for key in ("question-unsolved", "added-value", "exchange-ended"):
        comments.add_argument("--" + key, choices=("yes", "no"), required=True)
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
        else:
            out = zhihu.comment_advice(kind=args.kind, question_unsolved=args.question_unsolved == "yes",
                                       added_value=args.added_value == "yes", exchange_ended=args.exchange_ended == "yes")
    except (OSError, ValueError, RuntimeError, KeyError, RoutingError) as error:
        print(json.dumps({"status": "BLOCKED", "reason": (str(error) if isinstance(error, (ValueError, KeyError, RoutingError)) and not isinstance(error, json.JSONDecodeError) else "local artifact unreadable or invalid"), "publish_authorized": False},
                         ensure_ascii=True), file=sys.stderr)
        return 4
    print(json.dumps(out, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
