#!/usr/bin/env python3
"""Create a standalone GRAPHIC_TEXT (图文) project from a topic.

The graphic line used to begin only as a projection of an already-reviewed
VIDEO project: `shared_copy` refuses a non-VIDEO source, so an operator who just
wanted to write an article had to invent a video project first. This scaffolds
the independent path and stops at the human gates.

    python scripts/graphic_project.py new --slug workflow-vs-agent \\
        --title "Workflow 与 Deep Agent：什么时候用固定流程，什么时候用动态 Agent" \\
        --topic "Workflow 与 Deep Agent 的适用边界" --account explorer \\
        --thesis "..." --source https://... --source https://...

What it writes (and does not):
    project.yaml                      GRAPHIC_TEXT target, no douyin/9:16 leftovers
    bundle.json                       a valid Strategy Content Bundle holding the sources
    bundle-review.md                  unapproved review packet; no handoff
    00_brief/brief.json               the router brief dialect, carrying the intent
    00_preresearch/content-intent.json          the same intent, for the research gate
    graphic-input.json                the mother-copy input skeleton
    draft.md                          an empty body the operator writes

It never writes a research approval, a copy review, an image, or a rights
receipt. Those stay human, and `make_content.py check` stays red until they
exist. Nothing here publishes or spends.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.content_kernel.handoff import GRAPHIC_TEXT  # noqa: E402
from contentops.content_kernel.draft import build_bundle_draft, draft_review_markdown  # noqa: E402
from contentops.platforms import graphic_specs  # noqa: E402

BLOCKED_EXIT = 4
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _resolve_account(alias: str, root: Path) -> tuple[str, str]:
    """Map explorer/thinktank to a DNA slug, and read its profile version."""
    from contentops.routing import account_profile

    slugs = account_profile.list_account_slugs(root)
    candidates = [alias] if alias in slugs else []
    code = {"explorer": "x-superplay-1024",
            "thinktank": "x-superplay-future-intelligence"}.get(alias)
    if code:
        candidates.append(code)
    for slug in candidates:
        if slug in slugs:
            profile = account_profile.load_profile(root, slug)
            return slug, profile.profile_version
    raise SystemExit(f"unknown account {alias!r}; known: {', '.join(slugs)}")


def _bundle(slug: str, account: str, topic: str, thesis: str,
            sources: list[str], title: str, strategy_account: str) -> dict:
    # This is a scaffold, not source or copyright approval. Preserve that in
    # the Bundle itself rather than laundering a reference into direct proof.
    created = _now()
    day = created[:10].replace("-", "")
    token = int(hashlib.sha256(slug.encode()).hexdigest()[:10], 16) % 999 + 1
    refs = list(dict.fromkeys(sources))
    return build_bundle_draft({
        "topic": topic, "thesis": thesis, "account": account,
        "strategy_account": strategy_account, "narrative_angle": title,
        "bundle_id": f"CB-{day}-{token:03d}",
        "source_id": f"SRC-{day}-{token:03d}",
        "sources": [{"ref": source, "permission": "review-required",
                     "proof_level": "documented"} for source in refs],
        "claims": [{"claim_id": f"C{idx}", "source_ref": source}
                   for idx, source in enumerate(refs, start=1)],
        "platforms": list(graphic_specs.GRAPHIC_PLATFORM_IDS),
    }, created_at=created)


def _intent(account_slug: str, version: str, topic: str, sources: list[str]) -> dict:
    return {
        "schema": "contentops.content-intent/v1",
        "route_mode": "USER_TOPIC",
        "topic": topic,
        "account_id": account_slug,
        "account_profile_version": version,
        "target_pipeline": GRAPHIC_TEXT,
        "source_artifact_refs": list(dict.fromkeys(sources)),
        "evidence_status": "verification_required",
        "created_at": _now(),
        "route_context": {
            "mode": "USER_TOPIC",
            "topic_origin": "USER_INPUT",
            "user_input": topic,
            "candidate_id": None,
            "search_plan_id": None,
        },
    }


def new(args, *, editorial_profile=None, native_context=None, emit=True) -> int:
    if not SLUG_RE.match(args.slug):
        raise SystemExit(f"invalid slug {args.slug!r}")
    platform = args.platform
    account_slug, version = (editorial_profile or _resolve_account(args.account, ROOT))
    if native_context is not None and (platform != "zhihu" or not editorial_profile):
        raise ValueError("native project data requires the explicit Zhihu profile")
    from contentops.paths import workspace_root
    projects_dir = Path(args.projects_dir) if args.projects_dir else workspace_root(ROOT)
    projects_dir = projects_dir if projects_dir.is_absolute() else ROOT / projects_dir
    projects_dir = projects_dir.resolve()
    project = projects_dir / args.slug
    if project.is_symlink():
        raise SystemExit("project slug must not resolve through a symlink")
    sources = list(args.source or [])
    if not sources:
        raise SystemExit("at least one --source (a real URL or repo:// path) is required")
    thesis = args.thesis or args.topic
    bundle = _bundle(args.slug, args.account, args.topic, thesis, sources, args.title, account_slug)
    if project.exists():
        raise SystemExit("project already exists; resume it without overwriting prior evidence")

    project.mkdir(parents=True, exist_ok=False)
    (project / "receipts").mkdir()
    # JSON string scalars are valid YAML; do not let titles inject YAML fields.
    quote = lambda value: json.dumps(value, ensure_ascii=False)
    (project / "project.yaml").write_text(
        f"""id: {args.slug}
title: {quote(args.title)}
account_slug: {account_slug}
status: draft
content_type: article
source_topic: {quote(args.topic)}
target:
  platform_primary: {platform}
  format: {GRAPHIC_TEXT}
evidence_policy:
  factual_claims_require_source_links: true
  generated_visuals_are_support_only: true
  fabricated_claims: forbidden
""", encoding="utf-8")

    bundle_path = project / "bundle.json"
    _write_json(bundle_path, bundle)
    (project / "bundle-review.md").write_text(
        draft_review_markdown(bundle, topic=args.topic), encoding="utf-8")

    intent = _intent(account_slug, version, args.topic, sources)
    if native_context is not None:
        intent["route_context"]["native_platform"] = "zhihu"
        intent["route_context"]["native_format"] = native_context["format"]
        intent["route_context"]["question_url"] = native_context["question_url"]
        intent["route_context"]["account_rules_sha256"] = native_context["profile_sha256"]
        intent["route_context"]["native_observation_sha256"] = native_context["attention"]
    _write_json(project / "00_brief" / "brief.json",
                {"schema": "contentops.content-brief/v1", "intent": intent,
                 "created_from": "graphic_project.new"})
    _write_json(project / "00_preresearch" / "content-intent.json", intent)

    # The evidence pack starts empty-of-quotes on purpose: one item per source
    # URL, with an excerpt the operator must fill from the source itself. The
    # evidence gate refuses an item with no excerpt, so this scaffold cannot
    # pass the gate by existing.
    _write_json(project / "00_brief" / "evidence-pack.json", {
        "schema": "contentops.evidence-pack/v1",
        "project": args.slug,
        "items": [
            {"evidence_id": f"E{index}",
             "kind": "primary",
             "title": "",
             "url": url,
             "excerpt": "",
             "verification_status": "required",
             "note": "paste a verbatim quote from the source, then re-check the URL"}
            for index, url in enumerate(list(dict.fromkeys(sources)), start=1)
        ],
    })

    _write_json(project / "graphic-input.json", {
        "schema": "contentops.graphic-input/v1",
        "title": args.title,
        "title_alternates": [],
        "summary": "",
        "topic": args.topic,
        "core_thesis": thesis,
        "audience": "",
        "content_value": "",
        "platform_id": platform,
        "suitable_platforms": (["zhihu"] if native_context is not None else list(graphic_specs.GRAPHIC_PLATFORM_IDS)),
        "image_channel": args.image_channel,
        "account": args.account,
        "draft": "draft.md",
        "cover": None,
        "images": [],
        "aigc_disclosure": "",
        "version": "0.1",
        **({"zhihu_native": native_context} if native_context is not None else {}),
    })

    draft = project / "draft.md"
    if not draft.exists():
        draft.write_text(
            f"# {args.title}\n\n"
            "> 母稿还没写。这里只放经事实核查的正文；每个事实主张都要带可见来源链接（至少 3 个）。\n"
            "> 作者判断与外部事实要分开写，不要把推断写成事实，不要编造实验、收益或项目经历。\n\n"
            "## 问题\n\n（读者真正要解决的问题）\n\n"
            "## 证据\n\n（引用来源，例如 https://example.com/source ）\n\n"
            "## 结论与边界\n\n（什么成立、什么不成立、适用范围）\n", encoding="utf-8")

    result = {
        "state": "GRAPHIC_PROJECT_SCAFFOLDED",
        "project": str(project.relative_to(ROOT)) if Path(ROOT) in project.parents else str(project),
        "account_slug": account_slug,
        "platform": platform,
        "handoff": None,
        "bundle_status": "draft",
        "next": [
            "Fill a verbatim excerpt for every item in 00_brief/evidence-pack.json",
            "Write 00_preresearch/{project-reading,outline,evidence-list,boundary}, then "
            "python scripts/preresearch.py status --project <slug> and approve with a named reviewer",
            "Write the mother copy in draft.md, with >=3 visible source links",
            "Add reviewed cover/body images to graphic-input.json (ALT, rights, AIGC; provider outputs use image_task provenance)",
            "python scripts/make_content.py answer --project <slug> --account explorer "
            "--asset-policy supplement --reviewer <name> --opinion <reason>",
            "Bind existing ClaimLedger and pinned SourceArtifacts, then inspect: python scripts/bundle_draft.py review --project <slug>",
            "Owner: python scripts/copy_review.py <slug> --approve-graphic-bundle --reviewer <name> "
            "--opinion <reason> --confirm",
            "Create the approved GRAPHIC_TEXT handoff with scripts/bundle_handoff.py",
            "python scripts/make_content.py check --project <slug>",
        ],
        "production_ready": False,
        "publish_authorized": False,
    }
    if emit:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("new", help="scaffold a standalone GRAPHIC_TEXT project")
    p.add_argument("--slug", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--topic", required=True)
    p.add_argument("--thesis", default="")
    p.add_argument("--account", required=True, choices=("explorer", "thinktank"))
    p.add_argument("--platform", default="wechat_article",
                   choices=graphic_specs.GRAPHIC_PLATFORM_IDS)
    p.add_argument("--source", action="append", default=[],
                   help="a real source URL or repo:// path (repeatable, at least one)")
    p.add_argument("--image-channel", default="undecided",
                   choices=("undecided", "minimax", "codex", "chatgpt_manual",
                            "programmatic", "existing"))
    p.add_argument("--projects-dir", help="default: the gitignored local workspace")
    p.set_defaults(func=new)
    return parser


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
