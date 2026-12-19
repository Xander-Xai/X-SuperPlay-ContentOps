#!/usr/bin/env python3
"""The single stable entry point for content production.

Every conditional capability in this repository (account DNA, voice clone,
digital-human bookends, Huashu motion, evidence-bound copy, copy review) is
already implemented, but each one fires only when the operator remembers the
right flag or ``project.yaml`` block. This CLI makes the gate decisions explicit,
records them, writes the load-bearing ``account_slug`` block, and refuses to
invoke a producer until every gate passes.

    python scripts/make_content.py answer --project projects/my-video --interactive
    python scripts/make_content.py check --project projects/my-video
    python scripts/make_content.py run   --project projects/my-video --mode STRICT

Directly running ``produce_video.py`` or ``m5_production.py`` remains a
diagnostic path; it is not gate-checked. Use this entry for real production.

Exit codes: 0 requested step finished (a graphic package still needs human
review), 2 usage, 4 blocked by a gate or the producer, 1 incomplete/unexpected.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import production_gates as gates  # noqa: E402

BLOCKED_EXIT = 4
RUN_RECEIPT = Path("receipts") / "make-content.json"


def _project(value: str) -> Path:
    # ``resolve_project`` keeps the historical ``projects/_local/<slug>`` form
    # working while the products live outside the checkout: it redirects that
    # short form to the configured output root when the slug is there.
    from contentops.paths import resolve_project

    resolved = resolve_project(value)
    if not resolved.is_dir():
        raise gates.GateError("PROJECT_MISSING", f"project directory not found: {resolved}")
    return resolved


def _ask(prompt: str, choices, default: str = "") -> str:
    suffix = "/".join(choices)
    hint = f" [{default}]" if default else ""
    if not sys.stdin.isatty():
        if not default:
            raise gates.GateError("NON_INTERACTIVE_GATE",
                                  f"no TTY to ask {prompt!r}; pass the flag explicitly")
        return default
    answer = input(f"{prompt} ({suffix}){hint}: ").strip().casefold()
    return answer or default


def _answers_from_args(args, project: Path) -> Dict[str, Any]:
    interactive = bool(args.interactive)
    account = args.account or (_ask("为哪个账号制作内容",
                                    ("explorer", "thinktank"), "") if interactive else "")
    policy = args.asset_policy or (_ask(
        "本次素材不足，是否采用 MiniMax 生成额外图片/视频？"
        "（supplement=补采证据 / local-free=本地免费素材 / minimax-authorized=授权生成）",
        gates.ASSET_POLICIES, "supplement") if interactive else "")
    intro = args.avatar_intro or (_ask("是否加入数字人片头", gates.YES_NO, "no")
                                  if interactive else "")
    outro = args.avatar_outro or (_ask("是否加入数字人片尾", gates.YES_NO, "no")
                                  if interactive else "")
    narration = args.narration or (_ask("旁白音色", gates.NARRATION_CHOICES,
                                        "minimax-clone") if interactive else "")
    motion = args.motion or (_ask("动效后端", gates.MOTION_CHOICES,
                                  "huashu-art-motion") if interactive else "")
    bgm = args.bgm or (_ask("是否加入本地 BGM（需 media-use runtime lock）",
                            gates.BGM_POLICIES, "none") if interactive else "none")
    reviewer = args.reviewer or (_ask("本次 gate 由谁确认（具名）", (), "")
                                 if interactive else "")
    opinion = args.opinion or (_ask("确认理由（书面）", (), "") if interactive else "")
    quota = args.avatar_quota_budget
    if not quota and (intro == "yes" or outro == "yes"):
        quota = _ask("H3 配额预算（每片 7pp，两片 14pp）", (), "14") if interactive else ""
    return {
        "account": account, "asset_policy": policy,
        "avatar_intro": intro, "avatar_outro": outro,
        "avatar_quota_budget": quota or None,
        "narration": narration, "motion_backend": motion,
        "bgm_policy": bgm,
        "reviewer": reviewer, "opinion": opinion,
    }


def cmd_answer(args) -> int:
    project = _project(args.project)
    answers = _answers_from_args(args, project)
    intent = gates.write_intent(
        project,
        account=answers["account"],
        asset_policy=answers["asset_policy"],
        avatar_intro=answers["avatar_intro"],
        avatar_outro=answers["avatar_outro"],
        avatar_quota_budget=answers["avatar_quota_budget"],
        narration=answers["narration"],
        motion_backend=answers["motion_backend"],
        reviewer=answers["reviewer"],
        opinion=answers["opinion"],
        bgm_policy=answers["bgm_policy"],
        root=ROOT,
    )
    config = gates.apply_project_config(project, intent)
    # Materialise the two derived contracts a human should not have to hand-write:
    # the evidence pack (what the copy cites) and source-refs (what motion needs).
    inputs = gates.ensure_inputs(project, ROOT)
    payload = {"state": "INTENT_RECORDED", "project": project.name,
               "intent": str(gates.INTENT_FILE), "config": config, "inputs": inputs,
               "production_ready": False, "publish_authorized": False,
               "note": "Copy review is signed separately with scripts/copy_review.py --approve."}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def require_editorial_lane(project: Path, lane: str | None):
    """Optional cost-scope guard; existing production/rights/billing gates still apply.

    Lane is not a time guarantee or spend authorization. Never modify intent to
    fit a lane, nor silently replace an avatar, a voice, or a missing asset.
    """
    if lane is None:
        return None
    if lane not in {"L1", "L2", "L3"}:
        raise gates.GateError("EDITORIAL_LANE_INVALID", "select L1, L2 or L3")
    intent = gates.load_intent(project)
    if not isinstance(intent, dict):
        raise gates.GateError("EDITORIAL_LANE_INTENT_REQUIRED", "record production intent first")
    is_graphic = gates._is_graphic_line(project)
    if lane == "L1" and not is_graphic:
        raise gates.GateError("EDITORIAL_LANE_FORMAT", "L1 production is existing GRAPHIC_TEXT only; use L2/L3 for VIDEO")
    if lane in {"L1", "L2"}:
        if (intent.get("asset_policy") not in {"supplement", "local-free"}
                or intent.get("minimax_extra_assets_authorized") is not False
                or intent.get("avatar_intro") != "no" or intent.get("avatar_outro") != "no"
                or intent.get("avatar_quota_budget")):
            raise gates.GateError("EDITORIAL_LANE_MEDIA_SCOPE",
                                  "L1/L2 forbid extra provider-generated assets and H3 bookends; "
                                  "record a new explicit intent or select L3")
    return {"lane": lane, "format": "GRAPHIC_TEXT" if is_graphic else "VIDEO",
            "extra_media_policy": "existing_gates" if lane == "L3" else "no_extra_assets_or_h3",
            "voice_policy": "existing_billing_and_DNA_gates",
            "production_ready": False, "publish_authorized": False}


def cmd_content_check(args) -> int:
    project = _project(args.project)
    report = gates.check_content(project)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else BLOCKED_EXIT


def cmd_rehearse(args) -> int:
    """Read one local excerpt; attach feedback to the exact researched copy."""
    from contentops.paths import trusted_project_root
    from contentops.workflow import copy_review, preresearch

    project = _project(args.project)
    root = trusted_project_root(project, ROOT)
    parts = project.relative_to(root).parts if root is not None else ()
    if not (len(parts) == 1 and parts != ("_local",)
            or len(parts) == 2 and parts[0] == "_local"):
        raise gates.GateError("REHEARSAL_PROJECT_REQUIRED", "Choose a trusted content project.")

    def stay_in_project(paths):
        try:
            local = all((project / path).resolve().is_relative_to(project) for path in paths)
        except (OSError, RuntimeError):
            local = False
        if not local:
            raise gates.GateError("REHEARSAL_LOCAL_FILES_ONLY",
                                  "Rehearsal inputs must stay inside the selected project.")

    def current_state():
        # Guard every path read by the existing research and copy helpers.
        stay_in_project((preresearch.RESEARCH_DIR, "00_brief", "receipts", "script", "motion"))
        stay_in_project([path for _, path in preresearch.ARTIFACTS]
                        + [preresearch.BRIEF_FILE, preresearch.RECEIPT,
                           Path("script/storyboard.json")]
                        + [Path("script") / name for name in copy_review.SOURCE_FILES]
                        + list(copy_review.GRAPHIC_COPY_FILES) + list(copy_review.SOURCE_PATHS)
                        + list((project / "script").glob("*.srt")))
        research = preresearch.check(project)
        if not research["ok"]:
            raise gates.GateError("REHEARSAL_RESEARCH_REQUIRED",
                                  f"Pre-copy research: {research['state']}. Recheck and approve it first.")
        return research["artifacts_sha256"], copy_review.copy_fingerprint(project)

    try:
        research_sha, copy_sha = current_state()
        graphic = gates._is_graphic_line(project)
        relative = Path("draft.md" if graphic else "script/master.md")
        path = project / relative
        if not path.is_file():
            raise gates.GateError("REHEARSAL_COPY_REQUIRED",
                                  f"Prepare a text draft in {relative.as_posix()} first.")
        excerpt = path.read_text(encoding="utf-8-sig").strip()
        if not any(row.strip() and not row.lstrip().startswith("#")
                   for row in excerpt.splitlines()):
            raise gates.GateError("REHEARSAL_COPY_REQUIRED", "Add actual copy, not just a heading.")
        # A local session ID; bind the project too without printing its path.
        token = hashlib.sha256(f"{project}\0{research_sha}\0{copy_sha}".encode("utf-8")).hexdigest()
        feedback = None
        if args.for_preview is not None:
            if args.for_preview != token:
                raise gates.GateError("REHEARSAL_STALE",
                                      "Project, research or copy changed. Read the current version first.")
            raw = sys.stdin.read(602)
            feedback = raw.strip()
            if len(raw) == 602 or not 1 <= len(feedback) <= 600:
                raise gates.GateError("REHEARSAL_FEEDBACK_REQUIRED",
                                      "Give one short observation (1–600 characters) on standard input.")
        # The operator may have modified the project while reading or typing.
        if current_state() != (research_sha, copy_sha):
            raise gates.GateError("REHEARSAL_STALE", "The research or copy changed. Try the current draft.")
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        raise gates.GateError("REHEARSAL_INPUT_INVALID",
                              "Check that the local draft and research files can be read.") from exc

    print(json.dumps({
        "state": "REHEARSAL_FEEDBACK_LOCAL" if feedback is not None else "REHEARSAL_LOCAL_ONLY",
        "project": project.name, "format": "GRAPHIC_TEXT" if graphic else "VIDEO",
        "preview_id": token, "source": relative.as_posix(), "copy_sha256": copy_sha,
        "excerpt": excerpt[:1200], "excerpt_truncated": len(excerpt) > 1200,
        "feedback": feedback,
        "production_ready": False, "publish_authorized": False,
        "next_step": (
            "Revise the source manually. Re-check research if claims or sources change. "
            "Then have the owner sign the current copy; feedback is not review."
            if feedback is not None else
            "Read this excerpt aloud or sketch it offline. Check the promise, clarity and evidence. "
            "For feedback on this version, pass --for-preview with its ID and give one note on stdin."
        ),
    }, ensure_ascii=False, indent=2))
    return 0


def cmd_check(args) -> int:
    project = _project(args.project)
    lane = require_editorial_lane(project, getattr(args, "lane", None))
    report = gates.check(project, root=ROOT)
    if lane is not None:
        report["editorial_lane"] = lane
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else BLOCKED_EXIT


def cmd_x_longform_review(args) -> int:
    """Read one already reviewed text-only X draft; never stage or post it."""
    import re
    from contentops.paths import trusted_project_root
    from contentops.workflow import copy_review, preresearch

    project = _project(args.project)
    def blocked(code):
        print(json.dumps({"state": "BLOCKED", "code": code, "publish_authorized": False}))
        return BLOCKED_EXIT

    trusted = trusted_project_root(project, ROOT)
    if trusted is None or not project.is_relative_to(trusted):
        return blocked("X_TRUSTED_PROJECT_REQUIRED")
    project_parts = project.relative_to(trusted).parts
    if not (len(project_parts) == 1 and project_parts != ("_local",)
            or len(project_parts) == 2 and project_parts[0] == "_local"):
        return blocked("X_TRUSTED_PROJECT_REQUIRED")
    local_paths = [preresearch.RESEARCH_DIR, preresearch.RECEIPT, preresearch.BRIEF_FILE,
                   preresearch.AUTHOR_DIRECTION, copy_review.RECORD, "00_brief", "receipts",
                   "script", "motion", "script/storyboard.json", "00_brief/evidence-pack.json"]
    local_paths += ([path for _, path in preresearch.ARTIFACTS] + list(copy_review.GRAPHIC_COPY_FILES)
                    + list(copy_review.SOURCE_PATHS) + [Path("script") / n for n in copy_review.SOURCE_FILES])
    try:
        if any(not (project / path).resolve().is_relative_to(project) for path in local_paths):
            return blocked("X_LOCAL_FILES_ONLY")
        if any(not path.resolve().is_relative_to(project) for path in (project / "script").glob("*.srt")):
            return blocked("X_LOCAL_FILES_ONLY")
    except (OSError, RuntimeError):
        return blocked("X_LOCAL_FILES_ONLY")
    assets = project / copy_review.ASSET_MAP
    if assets.exists():
        try:
            asset_record = json.loads(assets.read_bytes())
            if not isinstance(asset_record, dict) or asset_record.get("assets") != {}:
                return blocked("X_ONLY_TEXT_SUPPORTED")
        except (OSError, ValueError):
            return blocked("X_ONLY_TEXT_SUPPORTED")
    draft, manifest = (project / rel for rel in copy_review.GRAPHIC_COPY_FILES)
    if any(not f.is_file() or not f.resolve().is_relative_to(project.resolve()) for f in (draft, manifest)):
        return blocked("X_SIGNED_INPUTS_REQUIRED")
    try:
        inputs = manifest.read_bytes()
        body_bytes = draft.read_bytes()
        if len(inputs) > 204800 or len(body_bytes) > 204800:
            return blocked("X_LOCAL_INPUT_LIMIT")
        request = json.loads(inputs)
        body = body_bytes.decode("utf-8")
    except (ValueError, OSError):
        return blocked("X_SIGNED_INPUTS_UNREADABLE")
    fields = {"platform_id", "x_format", "draft", "title", "images"}
    if (not isinstance(request, dict) or request.get("platform_id") != "x"
            or request.get("draft") != "draft.md"):
        return blocked("X_SIGNED_INPUTS_REQUIRED")
    if set(request) - fields or request.get("images") not in (None, []):
        return blocked("X_ONLY_TEXT_SUPPORTED")
    if (not any(line.strip() and not line.lstrip().startswith("#") for line in body.splitlines()) or re.search(r"!\[[^\n]*\]|<[!/?A-Za-z]", body)
            or any(ord(c) < 32 and c not in "\n\r\t" for c in body)):
        return blocked("X_ONLY_TEXT_SUPPORTED")
    kind = request.get("x_format")
    title = request.get("title")
    if kind == "longer_post":
        # #283's operating budget, not an X hard limit or eligibility test.
        from contentops.publish import x_text
        if title not in (None, "") or not 280 < x_text.parts_lengths([body])[0] <= 4000:
            return blocked("X_LONGER_POST_LOCAL_BOUNDARY")
        editor = "STANDARD_POST_COMPOSER"
    elif kind == "article":
        if (not isinstance(title, str) or not title.strip() or len(title) > 200
                or any(ord(c) < 32 or ord(c) == 127 for c in title)):
            return blocked("X_ARTICLE_TITLE_REQUIRED")
        editor = "X_ARTICLES_EDITOR"
    else:
        return blocked("X_FORMAT_UNSUPPORTED")
    research = preresearch.check(project)
    review = gates.check_content(project)
    if (not review["ok"] or review["format"] != "GRAPHIC_TEXT"
            or research.get("intent_bound_to_brief") is not True
            or not preresearch.author_signed(project, research)):
        return blocked("X_CURRENT_CONTENT_REVIEW_REQUIRED")
    if inputs != manifest.read_bytes() or body_bytes != draft.read_bytes():
        return blocked("X_SIGNED_INPUTS_CHANGED")
    print(json.dumps({
        "state": "LOCAL_AUTHOR_REVIEW", "x_format": kind, "editor": editor,
        "title": title if kind == "article" else None, "body": body,
        "body_sha256": hashlib.sha256(body_bytes).hexdigest(),
        "editor_eligibility": "UNKNOWN", "native_editor": "NOT_RUN",
        "native_handoff_ready": False, "production_ready": False,
        "publish_authorized": False, "external_action": "none",
    }, ensure_ascii=True, indent=2))
    return 0


def cmd_status(args) -> int:
    project = _project(args.project)
    intent = gates.load_intent(project)
    report = gates.check(project, root=ROOT, intent=intent)
    print(json.dumps({"intent": intent, "check": report}, ensure_ascii=False, indent=2))
    return 0


def _render_article(project: Path, html: Path) -> str:
    """Validate the WeChat article through the pinned runtime; never publishes."""
    import os

    from contentops.graphic.articles import (ArticleError, plan, run,
                                             write_receipt)
    from process_utils import hidden_run

    def runner(argv, *, timeout: int = 120):
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        return hidden_run(argv, timeout=timeout, check=False, env=env)

    try:
        p = plan(project, html_path=html, runtime_root=ROOT / ".runtime" / "easel")
        receipt = run(p, runner=runner, article_python=sys.executable)
        write_receipt(receipt, project)
        return str(receipt.get("status"))
    except ArticleError as exc:
        return f"BLOCKED:{exc.code}"


def _produce_graphic(project: Path, delivery: Dict[str, Any]) -> Dict[str, Any]:
    """The gated producer for a GRAPHIC_TEXT project.

    Calling produce_video here (the 2026-11-12 acceptance bug) blocked the run
    at M5's brief gate even though all five graphic gates were green.
    """
    handoff = project / "receipts" / "bundle-handoff-graphic_text.json"
    if not handoff.is_file():
        raise gates.GateError(
            "HANDOFF_MISSING",
            "no receipts/bundle-handoff-graphic_text.json; create it with "
            "scripts/bundle_handoff.py ... --format GRAPHIC_TEXT first")
    from contentops.graphic import (GraphicPackageError, build_package,
                                    write_package)

    from contentops.graphic.package import plan_delivery

    try:
        if plan_delivery(project, ROOT) != delivery:
            raise gates.GateError("GRAPHIC_DELIVERY_STALE", "local graphic output selection changed after preflight")
        package = build_package(project, handoff,
                                project / "graphic-input.json", ROOT, ROOT,
                                bundle_root=ROOT)
        if package["platform"]["platform_id"] != delivery["platform_id"]:
            raise gates.GateError("GRAPHIC_DELIVERY_STALE", "packaged platform differs from preflight")
        artifacts = write_package(project, package, ROOT)
    except GraphicPackageError as exc:
        raise gates.GateError("GRAPHIC_PACKAGE_BLOCKED", f"{exc.code}: {exc.detail}") from None
    except (OSError, ValueError):
        raise gates.GateError("GRAPHIC_PACKAGE_WRITE_FAILED",
                              "Could not write the local graphic package.") from None

    # An in-memory status is not evidence that the requested output opens.
    # Inspect the existing writer's paired JSON package and text preview.
    package_rel = Path("receipts/graphic-package.json")
    preview_rel = Path("receipts/graphic-preview.md")
    try:
        current = json.loads((project / package_rel).read_text(encoding="utf-8"))
        preview = (project / preview_rel).read_text(encoding="utf-8")
        complete = (artifacts.get("package") == project.resolve() / package_rel
                    and artifacts.get("preview") == project.resolve() / preview_rel
                    and current == package and bool(preview.strip()))
    except (OSError, ValueError, AttributeError):
        complete = False
    if not complete or package.get("status") != "AWAITING_MANUAL_REVIEW":
        raise gates.GateError("GRAPHIC_PACKAGE_INCOMPLETE",
                              "The package and its review preview could not both be verified.")

    result: Dict[str, Any] = {"state": package["status"],
                              "package": package_rel.as_posix(),
                              "preview": preview_rel.as_posix()}
    if delivery["format"] == "gzh-html":
        result["article"] = _render_article(project, project / delivery["article"])
        if result["article"] != "AWAITING_MANUAL_REVIEW":
            raise gates.GateError(
                "GRAPHIC_ARTICLE_BLOCKED",
                "The base package is local, but the requested article preview failed. "
                "Open the local article receipt or rerun the article validator.",
                report={"article": result["article"],
                        "package": result["package"], "preview": result["preview"]})
    return result


def cmd_run(args) -> int:
    project = _project(args.project)
    try:
        lane = require_editorial_lane(project, getattr(args, "lane", None))
        content = gates.check_content(project, before_bootstrap=True)
        if not content["ok"] and not content["bootstrap_allowed"]:
            print(json.dumps({**content, "code": "CONTENT_PREFLIGHT_BLOCKED"},
                             ensure_ascii=False, indent=2))
            return BLOCKED_EXIT
        gates.ensure_inputs(project, ROOT)
        report = gates.require(project, root=ROOT)
        intent = gates.load_intent(project)
        if lane is not None:
            # Recheck after input materialization; no lane-specific producer bypass.
            report["editorial_lane"] = require_editorial_lane(project, lane["lane"])
        if args.dry_run:
            print(json.dumps({"state": "PREFLIGHT_PASS_DRY_RUN", "check": report},
                             ensure_ascii=False, indent=2))
            return 0
        graphic = gates._is_graphic_line(project)
        if graphic:
            result = _produce_graphic(project, report["graphic_delivery"])
        else:
            import produce_video

            kwargs: Dict[str, Any] = {"mode": args.mode.upper()}
            if intent["narration"] == "minimax-clone":
                kwargs["narration_provider"] = "minimax"
                kwargs["narration_voice"] = "founder_primary_v1"
            else:
                kwargs["narration_provider"] = "sapi"
            if intent["avatar_intro"] == "yes" or intent["avatar_outro"] == "yes":
                kwargs["avatar_provider"] = "minimax-h3"
                kwargs["avatar_quota_budget"] = intent.get("avatar_quota_budget")
                kwargs["avatar_generation_choice"] = "ask"
            result = produce_video.produce(project, **kwargs)
    except gates.GateError as exc:
        print(json.dumps({"state": "BLOCKED", "code": exc.code,
                          "reason": exc.detail,
                          "check": exc.report}, ensure_ascii=False, indent=2))
        return BLOCKED_EXIT
    except Exception as exc:
        # M5Blocked and DirtyCheckoutError both mean "stop, do not degrade".
        print(json.dumps({"state": "BLOCKED", "failure_type": type(exc).__name__,
                          "reason": str(exc)[:1000]}, ensure_ascii=False, indent=2))
        return BLOCKED_EXIT

    receipt = {
        "schema": "contentops.make-content-run/v1",
        "project": project.name,
        "mode": args.mode.upper(),
        "intent_sha256": report.get("intent_sha256"),
        "gates": report["gates"],
        "producer_state": result.get("state"),
        "article": result.get("article"),
        "human_review": result.get("human_review", "PENDING_FOUNDER_REVIEW"),
        "production_ready": False,
        "publish_authorized": False,
        "note": "Producer completion is not publication or founder approval.",
    }
    if lane is not None:
        receipt["editorial_lane"] = report["editorial_lane"]
    if graphic:
        receipt.update({key: result.get(key) for key in ("package", "preview")})
        receipt["graphic_delivery"] = report["graphic_delivery"]
    gates._write_json(project / RUN_RECEIPT, receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    expected_state = "AWAITING_MANUAL_REVIEW" if graphic else "QC_PASSED"
    return 0 if result.get("state") == expected_state else 1


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--project", required=True)

    answer = sub.add_parser("answer", help="record the six human gate decisions")
    common(answer)
    answer.add_argument("--interactive", action="store_true",
                        help="ask each gate on the terminal")
    answer.add_argument("--account", help="explorer | thinktank | DNA slug")
    answer.add_argument("--asset-policy", choices=gates.ASSET_POLICIES)
    answer.add_argument("--avatar-intro", choices=gates.YES_NO)
    answer.add_argument("--avatar-outro", choices=gates.YES_NO)
    answer.add_argument("--avatar-quota-budget")
    answer.add_argument("--narration", choices=gates.NARRATION_CHOICES)
    answer.add_argument("--motion", choices=gates.MOTION_CHOICES)
    answer.add_argument("--bgm", choices=gates.BGM_POLICIES)
    answer.add_argument("--reviewer", help="named person answering the gates")
    answer.add_argument("--opinion", help="written rationale")
    answer.set_defaults(func=cmd_answer)

    content_check = sub.add_parser(
        "content-check", help="read-only research, copy and citation check before production")
    common(content_check)
    content_check.set_defaults(func=cmd_content_check)

    rehearse = sub.add_parser("rehearse", help="local read-through before copy review; no render or approval")
    common(rehearse)
    rehearse.add_argument("--for-preview", metavar="ID", help="bind a short stdin note to the exact preview")
    rehearse.set_defaults(func=cmd_rehearse)

    check = sub.add_parser("check", help="verify all production gates")
    common(check)
    check.add_argument("--lane", choices=("L1", "L2", "L3"), help="optional editorial cost scope")
    check.set_defaults(func=cmd_check)

    xlong = sub.add_parser("x-longform-review", help="read an approved text-only X long draft locally")
    common(xlong)
    xlong.set_defaults(func=cmd_x_longform_review)

    status = sub.add_parser("status", help="show intent and gate state")
    common(status)
    status.set_defaults(func=cmd_status)

    run = sub.add_parser("run", help="check gates, then produce")
    common(run)
    run.add_argument("--mode", default="STRICT", choices=("AUTO", "REVIEW", "STRICT"))
    run.add_argument("--dry-run", action="store_true", help="check only, do not produce")
    run.add_argument("--lane", choices=("L1", "L2", "L3"), help="enforce optional editorial cost scope before production")
    run.set_defaults(func=cmd_run)
    return parser


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    # The repository has no dotenv dependency, but it does have this loader:
    # it injects .env values into os.environ, returns names only, never
    # overrides an existing variable and refuses a Git-tracked file.
    from contentops.media.credentials import load_local_env_file

    load_local_env_file(ROOT / ".env")
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except gates.GateError as exc:
        print(json.dumps({"state": "BLOCKED", "code": exc.code, "reason": exc.detail},
                         ensure_ascii=False, indent=2))
        return BLOCKED_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
