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
import json
import sys
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import production_gates as gates  # noqa: E402
import console_io  # noqa: E402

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
    # A blank reply or a non-TTY is not a choice of voice or clone.
    narration = args.narration or (_ask("旁白音色（existing=使用已有配音音频）",
                                        gates.NARRATION_CHOICES)
                                   if interactive else "")
    narration_audio = getattr(args, "narration_audio", None)
    narration_receipt = getattr(args, "narration_receipt", None)
    if narration == "existing" and interactive:
        narration_audio = narration_audio or _ask(
            "已有旁白音频路径（相对项目目录或绝对路径）", (), "") or None
        narration_receipt = narration_receipt or _ask(
            "旁白回执路径（绑定文本、逐行时间与音频哈希）", (), "") or None
    # Issue #550: no default engine is offered. The operator names one (or
    # passes "none"); a blank or non-interactive answer cannot pick for them.
    motion = args.motion or (_ask("动效后端", gates.motion_choices()) if interactive else "")
    bgm = args.bgm or (_ask(
        "是否加入 BGM（none=不加，library=运营者曲库，local-asset=media-use 运行时）",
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
        "narration_audio": narration_audio, "narration_receipt": narration_receipt,
        "narration_voice": getattr(args, "narration_voice", None),
        "narration_model": getattr(args, "narration_model", None),
        "temporary_narration_voice": bool(
            getattr(args, "temporary_narration_voice", False)),
        "cost_budget_cny": getattr(args, "cost_budget_cny", None),
        "asr_detector": getattr(args, "asr_detector", None),
        "bgm_policy": bgm,
        "bgm_track": getattr(args, "bgm_track", None),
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
        narration_audio=answers.get("narration_audio"),
        narration_receipt=answers.get("narration_receipt"),
        narration_voice=answers.get("narration_voice"),
        narration_model=answers.get("narration_model"),
        temporary_narration_voice=answers.get("temporary_narration_voice", False),
        cost_budget_cny=answers.get("cost_budget_cny"),
        asr_detector=answers.get("asr_detector"),
        motion_backend=answers["motion_backend"],
        reviewer=answers["reviewer"],
        opinion=answers["opinion"],
        bgm_policy=answers["bgm_policy"],
        bgm_track=answers["bgm_track"],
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
    console_io.emit_json(payload, indent=2)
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


def cmd_check(args) -> int:
    project = _project(args.project)
    lane = require_editorial_lane(project, getattr(args, "lane", None))
    report = gates.check(project, root=ROOT)
    if lane is not None:
        report["editorial_lane"] = lane
    if getattr(args, "visual_advice", False):
        from contentops.workflow.visual_route import storyboard_advice

        if gates._is_graphic_line(project):
            advice = {"state": "NOT_APPLICABLE", "production_ready": False, "publish_authorized": False}
        else:
            advice = storyboard_advice(project, ROOT)
        report["visual_advice"] = advice
        report["production_gates_ok"] = report["ok"]
        report["ok"] = report["production_gates_ok"] and advice["state"] != "BLOCKED"
    console_io.emit_json(report, indent=2)
    return 0 if report["ok"] else BLOCKED_EXIT


def cmd_status(args) -> int:
    project = _project(args.project)
    intent = gates.load_intent(project)
    report = gates.check(project, root=ROOT, intent=intent)
    console_io.emit_json({"intent": intent, "check": report}, indent=2)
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
        from contentops.easel import pins
        runtime_root = pins.active_root(ROOT, fallback=True)
        p = plan(project, html_path=html, runtime_root=runtime_root)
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


def _avatar_confirmation_receipt(project: Path, *, provider: str,
                                 quota_budget: str | None) -> Path | None:
    """Resolve the explicit non-interactive H3 confirmation for this intent.

    No receipt file keeps the historical interactive ``ask`` default. A receipt
    file that exists must verify against this project, the current intent
    digest, provider, quota and expiry (Issue #254 AC1); otherwise the run is
    refused instead of silently falling back to ``ask``.
    """
    from contentops.workflow import avatar_confirmation

    report = avatar_confirmation.check_confirmation(
        project, provider=provider, quota=quota_budget, repo_root=ROOT)
    if report["status"] == "ABSENT":
        return None
    if not report["ok"]:
        raise gates.GateError(
            report.get("kind") or avatar_confirmation.AVATAR_CONFIRMATION_MALFORMED,
            report["detail"], report=report)
    return project / avatar_confirmation.RECEIPT


def cmd_run(args) -> int:
    project = _project(args.project)
    try:
        lane = require_editorial_lane(project, getattr(args, "lane", None))
        gates.ensure_inputs(project, ROOT)
        report = gates.require(project, root=ROOT)
        intent = gates.load_intent(project)
        if lane is not None:
            # Recheck after input materialization; no lane-specific producer bypass.
            report["editorial_lane"] = require_editorial_lane(project, lane["lane"])
        graphic = gates._is_graphic_line(project)
        narration = intent.get("narration") if isinstance(intent, dict) else None
        if not graphic and narration != report.get("checked_narration"):
            raise gates.GateError("NARRATION_CHOICE_STALE",
                                  "narration changed after preflight; run the check again")
        if args.dry_run:
            console_io.emit_json({"state": "PREFLIGHT_PASS_DRY_RUN", "check": report}, indent=2)
            return 0
        if graphic:
            result = _produce_graphic(project, report["graphic_delivery"])
        else:
            import produce_video

            kwargs: Dict[str, Any] = {"mode": args.mode.upper()}
            if narration == "minimax-clone":
                # Forward the recorded voice options verbatim. A recorded
                # temporary system voice keeps its audition label; a recorded
                # clone voice stays founder_primary_v1; a budget never becomes
                # spend authorization (billing_guard still decides).
                kwargs["narration_provider"] = "minimax"
                kwargs["narration_voice"] = (
                    intent.get("narration_voice") or "founder_primary_v1")
                if intent.get("narration_model"):
                    kwargs["narration_model"] = intent["narration_model"]
                kwargs["temporary_narration_voice"] = bool(
                    intent.get("temporary_narration_voice"))
                kwargs["cost_budget_cny"] = float(intent.get("cost_budget_cny") or 0.0)
            elif narration == "sapi":
                gates.require_narration_provider(intent, project, root=ROOT)
                kwargs["narration_provider"] = "sapi"
            elif narration == "existing":
                # Audio-first / already-recorded narration: the intent names
                # the audio and its binding receipt (text hash + line timings).
                audio_value = intent.get("narration_audio") if isinstance(intent, dict) else None
                receipt_value = intent.get("narration_receipt") if isinstance(intent, dict) else None
                if not (isinstance(audio_value, str) and audio_value.strip()
                        and isinstance(receipt_value, str) and receipt_value.strip()):
                    raise gates.GateError(
                        "NARRATION_EXISTING_INPUT_REQUIRED",
                        "narration=existing needs narration_audio and narration_receipt "
                        "in the production intent; re-run answer with both")
                audio_path = Path(audio_value).expanduser()
                receipt_path = Path(receipt_value).expanduser()
                if not audio_path.is_absolute():
                    audio_path = project / audio_path
                if not receipt_path.is_absolute():
                    receipt_path = project / receipt_path
                if not audio_path.is_file() or not receipt_path.is_file():
                    raise gates.GateError(
                        "NARRATION_EXISTING_INPUT_MISSING",
                        "narration=existing audio or receipt is missing; the run "
                        "cannot prove which script was spoken")
                kwargs["narration_provider"] = "existing"
                kwargs["narration_audio"] = audio_path
                kwargs["narration_receipt"] = receipt_path
            else:
                # A project may have been prepared by a different checkout, or
                # the recorded choice may have changed after preflight.
                raise gates.GateError("NARRATION_INVALID", "no substitute voice will be used")
            if intent["avatar_intro"] == "yes" or intent["avatar_outro"] == "yes":
                kwargs["avatar_provider"] = "minimax-h3"
                kwargs["avatar_quota_budget"] = intent.get("avatar_quota_budget")
                confirmation_receipt = _avatar_confirmation_receipt(
                    project, provider="minimax-h3",
                    quota_budget=intent.get("avatar_quota_budget"))
                if confirmation_receipt is not None:
                    # Explicit non-interactive confirmation verified against the
                    # current intent; never rely on the hardcoded "ask" here.
                    kwargs["avatar_generation_choice"] = None
                    kwargs["avatar_confirmation_receipt"] = confirmation_receipt
                else:
                    # No receipt: an interactive terminal keeps the fail-closed
                    # "ask" default; a non-interactive caller has no terminal to
                    # answer it, so refuse before invoking the producer.
                    declined = (str(getattr(args, "avatar_generation_choice", "")
                                    or "").strip().casefold() in {"no", "n"})
                    if declined:
                        kwargs["avatar_generation_choice"] = "no"
                    elif not sys.stdin.isatty():
                        raise gates.GateError(
                            "AVATAR_CONFIRMATION_REQUIRED",
                            "non-interactive MiniMax H3 avatar bookends require a signed "
                            "receipts/avatar-confirmation.json; sign one with "
                            "scripts/avatar_confirm.py sign ... --confirm or pass an "
                            "explicit decline",
                            report=report)
                    else:
                        kwargs["avatar_generation_choice"] = "ask"
            result = produce_video.produce(project, **kwargs)
    except gates.GateError as exc:
        console_io.emit_json({"state": "BLOCKED", "code": exc.code,
                              "reason": exc.detail,
                              "check": exc.report}, indent=2)
        return BLOCKED_EXIT
    except Exception as exc:
        # M5Blocked and DirtyCheckoutError both mean "stop, do not degrade".
        console_io.emit_json({"state": "BLOCKED", "failure_type": type(exc).__name__,
                              "reason": str(exc)[:1000]}, indent=2)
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
    console_io.emit_json(receipt, indent=2)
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
    answer.add_argument("--narration-audio",
                        help="narration=existing: audio file (relative to the project or absolute)")
    answer.add_argument("--narration-receipt",
                        help="narration=existing: narration.json receipt binding text, timings and audio sha256")
    answer.add_argument("--narration-voice",
                        help="narration=minimax-clone: MiniMax voice ID (default founder_primary_v1 "
                             "when omitted; a system voice needs --temporary-narration-voice)")
    answer.add_argument("--narration-model",
                        help="narration=minimax-clone: MiniMax speech model (default from account DNA)")
    answer.add_argument("--temporary-narration-voice", action="store_true",
                        help="narration=minimax-clone: the named --narration-voice is a temporary "
                             "system voice audition, not the production clone")
    answer.add_argument("--cost-budget-cny", type=float, default=None,
                        help="narration=minimax-clone: recorded budget ceiling in CNY (0 = no "
                             "external cost expected; billing_guard still authorizes each call)")
    answer.add_argument("--asr-detector", choices=("auto", "local", "not-run"),
                        help="ASR backcheck detector policy: auto (use local detector if installed, "
                             "else record NOT_RUN), local (require a local detector), not-run")
    answer.add_argument("--motion", choices=gates.motion_choices())
    answer.add_argument("--bgm", choices=gates.BGM_POLICIES)
    answer.add_argument("--bgm-track",
                        help="BGM library track id or 'auto' (requires --bgm library)")
    answer.add_argument("--reviewer", help="named person answering the gates")
    answer.add_argument("--opinion", help="written rationale")
    answer.set_defaults(func=cmd_answer)

    check = sub.add_parser("check", help="verify all production gates")
    common(check)
    check.add_argument("--lane", choices=("L1", "L2", "L3"), help="optional editorial cost scope")
    check.add_argument("--visual-advice", action="store_true", help="also review M5 beat/asset choices locally; no rendering or grants")
    check.set_defaults(func=cmd_check)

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
    console_io.configure_stdio()
    # The repository has no dotenv dependency, but it does have this loader:
    # it injects .env values into os.environ, returns names only, never
    # overrides an existing variable and refuses a Git-tracked file.
    from contentops.media.credentials import load_local_env_file

    load_local_env_file(ROOT / ".env")
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except gates.GateError as exc:
        console_io.emit_json({"state": "BLOCKED", "code": exc.code, "reason": exc.detail}, indent=2)
        return BLOCKED_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
