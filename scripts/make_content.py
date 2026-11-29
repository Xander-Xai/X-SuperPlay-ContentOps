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

Exit codes: 0 ok, 2 usage, 4 blocked by a gate or the producer, 1 unexpected.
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

BLOCKED_EXIT = 4
RUN_RECEIPT = Path("receipts") / "make-content.json"
# Default narration for both interactive and scripted runs: MiniMax native cloned voice.
# SAPI and edge-tts are removed from production choices.
DEFAULT_NARRATION = "minimax_native"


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


def _graphic_account(project: Path) -> str:
    configured = gates._project_yaml_value(project, "account_slug") if (
        project / "project.yaml").is_file() else None
    if configured:
        return configured
    handoff = gates._read_json(
        project / "receipts" / "bundle-handoff-graphic_text.json") or {}
    if handoff.get("account"):
        return str(handoff["account"])
    graphic = gates._read_json(project / "graphic-input.json") or {}
    return str(graphic.get("account") or "")


def _answers_from_args(args, project: Path) -> Dict[str, Any]:
    interactive = bool(args.interactive)
    if gates._is_graphic_line(project):
        # Graphic setup has no video narration, motion, avatar or asset-shortfall
        # decisions. Reuse the account already bound to the project/handoff.
        account = args.account or _graphic_account(project)
        if not account and interactive:
            account = _ask("为哪个账号制作图文", ("explorer", "thinktank"), "")
        if not account:
            raise gates.GateError(
                "ACCOUNT_REQUIRED",
                "graphic setup needs an account; bind one in the project/handoff or pass --account",
            )
        return {
            "account": account, "asset_policy": "supplement",
            "avatar_intro": "no", "avatar_outro": "no",
            "avatar_quota_budget": None, "narration": "none",
            "motion_backend": "none", "bgm_policy": "none",
            "reviewer": "", "opinion": "",
        }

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
    # The default voice is the founder clone in both the interactive prompt and
    # the non-interactive path, matching the account DNA provider_hint. A plain
    # `make_content answer` therefore means "minimax-clone" rather than an empty
    # provider that fails NARRATION_INVALID. SAPI remains an explicit opt-in for
    # offline diagnostics, never a silent substitute after a clone failure.
    narration = args.narration or (
        _ask("旁白音色", gates.NARRATION_CHOICES, DEFAULT_NARRATION)
        if interactive else DEFAULT_NARRATION)
    motion = args.motion or (_ask("动效后端", gates.MOTION_CHOICES,
                                  "hyperframes") if interactive else "")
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
        style_preset=getattr(args, "style_preset", None),
        reference_video=getattr(args, "reference_video", None),
        template_pack=getattr(args, "template_pack", None),
        root=ROOT,
    )
    config = gates.apply_project_config(project, intent)
    # Materialise the two derived contracts a human should not have to hand-write:
    # the evidence pack (what the copy cites) and source-refs (what motion needs).
    inputs = gates.ensure_inputs(project, ROOT)
    graphic_line = gates._is_graphic_line(project)
    payload = {"state": "INTENT_RECORDED", "project": project.name,
               "intent": str(gates.INTENT_FILE), "config": config, "inputs": inputs,
               "production_ready": False, "publish_authorized": False,
               "note": ("Graphic setup derives the account from the project/handoff; "
                        "rights review and publication remain separate."
                        if graphic_line else
                        "Copy review is signed separately with scripts/copy_review.py --approve.")}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def cmd_check(args) -> int:
    project = _project(args.project)
    brief_arg = getattr(args, "brief", None)
    brief_p = Path(brief_arg).resolve() if brief_arg else None
    report = gates.check(
        project,
        root=ROOT,
        mode=getattr(args, "mode", "STRICT"),
        brief_path=brief_p,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else BLOCKED_EXIT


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
        return f"BLOCKED: {exc}"


def _build_companion_cards_from_project(project: Path, account_slug: str) -> Dict[str, Any]:
    """Build a 5-card (3:4) deterministic carousel deck from an approved topic project."""
    script_doc = gates._read_json(project / "script" / "script.json") or {}
    brief_doc = gates._read_json(project / "00_brief" / "brief.json") or {}
    lines = list(script_doc.get("lines") or [])
    topic = str(
        brief_doc.get("topic")
        or brief_doc.get("title")
        or script_doc.get("title")
        or project.name
    )
    first_narration = str((lines[0].get("narration") if lines else "") or topic)
    second_narration = str((lines[1].get("narration") if len(lines) > 1 else "") or "证据链逐帧同步，告别静态摆拍。")

    flow_steps = []
    for idx, line in enumerate(lines[:4]):
        flow_steps.append({
            "badge": f"STEP 0{idx + 1}",
            "title": str(line.get("caption") or line.get("headline") or f"阶段 {idx + 1}")[:22],
            "desc": str(line.get("narration") or "")[:48],
        })
    if not flow_steps:
        flow_steps = [
            {"badge": "STEP 01", "title": "MiniMax 原声合成", "desc": "输出逐词毫秒时间戳"},
            {"badge": "STEP 02", "title": "EngineRouter 路由", "desc": "按账号 DNA 分配确定性引擎"},
            {"badge": "STEP 03", "title": "FFmpeg 统一母带", "desc": "-14 LUFS 与 BGM 自动闪避"},
        ]

    checklist_items = []
    for idx, line in enumerate(lines[:4]):
        is_pit = (idx == 0) or str(line.get("status_tone") or "") == "problem"
        checklist_items.append({
            "pitfall": is_pit,
            "title": str(line.get("headline") or line.get("caption") or f"要点 {idx + 1}")[:24],
            "body": str(line.get("narration") or "")[:54],
        })
    if len(checklist_items) < 2:
        checklist_items = [
            {"pitfall": True, "title": "避免硬编码时长", "body": "PiP 与高亮严格绑定 word_timestamps 区间。"},
            {"pitfall": False, "title": "安全区锁死字幕", "body": "底部 >=360px、右侧 >=160px，避开平台遮挡。"},
            {"pitfall": False, "title": "先过通用视觉门禁", "body": "校验音画误差 <=100ms 且无 >4s 静态帧。"},
        ]

    return {
        "schema": "contentops.carousel-cards/v1",
        "account_slug": account_slug,
        "skin": "editorial-warm",
        "aspect": "3:4",
        "kicker": "X超玩 · 1024",
        "footer_note": "同源选题 · 一键生成",
        "pages": [
            {
                "type": "cover",
                "tag": "封面钩子",
                "title": topic[:26],
                "subtitle": first_narration[:54],
                "conflict": "不拼手工剪辑，只用可验证工程流水线。",
            },
            {
                "type": "compare",
                "tag": "痛点对比",
                "title": "旧手工拼接 vs P1 统一流水线",
                "left_tone": "problem",
                "left_title": "旧痛点",
                "left_points": [
                    "硬编码 3200ms 画中画与口播脱节",
                    "字幕飘进抖音右侧/底部遮挡区",
                    "多引擎混杂且缺少通用 QC 门禁",
                ],
                "right_title": "新标准",
                "right_points": [
                    "MiniMax 词级时间戳驱动 PiP 与高亮",
                    "design_tokens 锁死克制配色与安全区",
                    "BaseSceneEngine + FFmpeg -14 LUFS 合成",
                ],
            },
            {
                "type": "flow",
                "tag": "流程架构",
                "title": "Audio-First 多引擎执行链",
                "summary": second_narration[:50],
                "steps": flow_steps,
            },
            {
                "type": "checklist",
                "tag": "实操避坑清单",
                "title": "上线前 3 条硬指标核对",
                "items": checklist_items,
            },
            {
                "type": "ending",
                "tag": "总结互动",
                "quote": "确定性模板 + 真实源码证据，让实操视频与图文一次同源落地。",
                "summary": "同一份词级口播与证据清单，自动派生 9:16 实操视频与 3:4 五卡组图。",
                "interaction_prompt": "评论区留言你最常卡住的音画同步环节。",
            },
        ],
    }


def _render_project_carousel(
    project: Path,
    account_slug: str,
    *,
    auto_from_script: bool = False,
) -> Optional[Dict[str, Any]]:
    import render_cards as rc

    cards_json = next(
        (cand for cand in (project / "cards.json", project / "graphic" / "cards.json") if cand.is_file()),
        None,
    )
    if cards_json is None:
        if not auto_from_script:
            return None
        cards_json = project / "cards.json"
        doc = _build_companion_cards_from_project(project, account_slug)
        cards_json.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    out_dir = project / "assets" / "cards"
    receipt_out = project / "receipts" / "card-render.json"
    try:
        receipt = rc.render_cards_json(
            cards_json_path=cards_json,
            out_dir=out_dir,
            account_slug=account_slug,
            receipt_out=receipt_out,
        )
    except rc.CardRenderError as exc:
        raise gates.GateError("CAROUSEL_RENDER_BLOCKED", f"{exc.code}: {exc.detail}") from None
    return {
        "status": receipt.get("status"),
        "card_count": receipt.get("card_count"),
        "receipt": "receipts/card-render.json",
        "cards": [c.get("path") for c in (receipt.get("cards") or [])],
    }


def _produce_graphic(project: Path, intent: Dict[str, Any]) -> Dict[str, Any]:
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
    expected_account = gates.verify_graphic_handoff_account(project, intent, ROOT)
    from contentops.graphic import (GraphicPackageError, build_package,
                                    write_package)

    try:
        package = build_package(project, handoff,
                                project / "graphic-input.json", ROOT, ROOT,
                                bundle_root=ROOT, require_copy_review=True)
        package_account = gates.resolve_account(package.get("account", ""), ROOT)
        if package_account != expected_account:
            raise gates.GateError(
                "GRAPHIC_PACKAGE_ACCOUNT_MISMATCH",
                f"built package account resolves to {package_account}, expected {expected_account}",
            )
        write_package(project, package, ROOT)
    except GraphicPackageError as exc:
        raise gates.GateError("GRAPHIC_PACKAGE_BLOCKED", f"{exc.code}: {exc.detail}")

    result: Dict[str, Any] = {"state": package.get("status"),
                              "package": "receipts/graphic-package.json"}
    article = project / "assets" / "article" / "article-gzh.html"
    if article.is_file():
        result["article"] = _render_article(project, article)
    cards_res = _render_project_carousel(project, expected_account, auto_from_script=False)
    if cards_res is not None:
        result["cards"] = cards_res
    return result


def _materialize_style_plan(
    project: Path,
    preset_path: Optional[Path],
    account_slug: str,
    routing_info: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    routing = dict(routing_info or {})
    if preset_path is not None:
        from contentops.media.style_preset import build_style_plan, load_style_preset

        preset_doc = load_style_preset(preset_path)
        script_doc = gates._read_json(project / "script" / "script.json") or {"lines": []}
        dna_doc = gates._read_json(ROOT / "config" / "accounts" / f"{account_slug}.json") or {}
        plan = build_style_plan(script_doc, preset_doc, account_dna=dna_doc)
        plan["preset_path"] = routing.get("style_preset") or preset_path.as_posix()
    else:
        plan = {
            "schema": "contentops.style-plan/v1",
            "preset_name": None,
            "preset_path": None,
            "beats": [],
        }
    plan["account_slug"] = account_slug
    plan["reference_source"] = routing.get("reference_source")
    plan["reference_source_tier"] = routing.get("reference_source_tier")
    plan["style_preset_tier"] = routing.get("style_preset_tier")
    plan["template_pack"] = routing.get("template_pack")
    plan["template_pack_tier"] = routing.get("template_pack_tier")
    plan["override_hierarchy"] = routing.get("override_hierarchy") or "cli > brief.json > account_dna.reference_profile"
    plan["override_tiers"] = routing.get("override_tiers") or {}
    if routing.get("resolution_trace"):
        plan["resolution_trace"] = routing["resolution_trace"]
    gates._write_json(project / "receipts" / "style-plan.json", plan)
    return plan


def cmd_run(args) -> int:
    project = _project(args.project)
    try:
        gates.ensure_inputs(project, ROOT)
        brief_arg = getattr(args, "brief", None)
        brief_p = Path(brief_arg).resolve() if brief_arg else None
        report = gates.require(project, root=ROOT, mode=args.mode.upper(), brief_path=brief_p)
        intent = gates.load_intent(project)
        routing_info = gates.resolve_project_reference_routing(
            project,
            intent,
            explicit_reference_video=getattr(args, "reference_video", None),
            explicit_style_preset=getattr(args, "style_preset", None),
            explicit_template_pack=getattr(args, "template_pack", None),
            brief_path=brief_p,
            root=ROOT,
        )
        preset_path = routing_info.get("style_preset_path")
        acc_slug = str((intent or {}).get("account_slug") or "x-superplay-1024")
        style_plan: Optional[Dict[str, Any]] = None
        if (
            preset_path is not None
            or routing_info.get("reference_source")
            or routing_info.get("template_pack")
        ):
            style_plan = _materialize_style_plan(project, preset_path, acc_slug, routing_info)
        if args.dry_run:
            payload: Dict[str, Any] = {"state": "PREFLIGHT_PASS_DRY_RUN", "check": report}
            if style_plan is not None:
                if preset_path is not None:
                    payload["style_preset"] = str(preset_path)
                payload["style_plan"] = style_plan
                payload["reference_routing"] = {
                    k: v for k, v in routing_info.items() if k != "style_preset_path"
                }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0
        graphic_line = gates._is_graphic_line(project)
        if graphic_line:
            result = _produce_graphic(project, intent)
        else:
            import produce_video

            kwargs: Dict[str, Any] = {"mode": args.mode.upper()}
            if preset_path is not None:
                kwargs["style_preset"] = preset_path
            if routing_info.get("reference_source"):
                kwargs["reference_video"] = routing_info["reference_source"]
            if routing_info.get("template_pack"):
                kwargs["template_pack"] = routing_info["template_pack"]
            if brief_p is not None:
                kwargs["brief_path"] = brief_p
            if intent["narration"] == "minimax_native":
                import os
                kwargs["narration_provider"] = "minimax_native"
                resolved_voice = os.environ.get("MINIMAX_VOICE_ID", "").strip()
                if not resolved_voice and intent.get("account_slug"):
                    dna = gates._read_json(ROOT / "config" / "accounts" / f"{intent['account_slug']}.json") or {}
                    v_cfg = ((dna.get("audio") or {}).get("voice") or {})
                    resolved_voice = str(v_cfg.get("voice_id") or v_cfg.get("voice_alias") or "").strip()
                if resolved_voice:
                    kwargs["narration_voice"] = resolved_voice
            else:
                raise gates.GateError(
                    "NARRATION_DISABLED",
                    "Windows SAPI and edge-tts narration are disabled in video production; use minimax_native",
                )
            if intent["avatar_intro"] == "yes" or intent["avatar_outro"] == "yes":
                kwargs["avatar_provider"] = "minimax-h3"
                kwargs["avatar_quota_budget"] = intent.get("avatar_quota_budget")
                kwargs["avatar_generation_choice"] = "ask"
            result = produce_video.produce(project, **kwargs)
            want_cards = bool(getattr(args, "with_cards", False)) or bool(intent.get("with_cards")) or (project / "cards.json").is_file()
            if want_cards:
                acc_slug = str(intent.get("account_slug") or "x-superplay-1024")
                result["cards"] = _render_project_carousel(project, acc_slug, auto_from_script=bool(getattr(args, "with_cards", False)))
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
        "cards": result.get("cards"),
        "human_review": result.get("human_review", "PENDING_FOUNDER_REVIEW"),
        "production_ready": False,
        "publish_authorized": False,
        "note": "Producer completion is not publication or founder approval.",
    }
    gates._write_json(project / RUN_RECEIPT, receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    if result.get("state") == "QC_PASSED":
        return 0
    if graphic_line and result.get("state") == "AWAITING_MANUAL_REVIEW":
        article = str(result.get("article") or "")
        return 1 if article.startswith(("BLOCKED:", "FAILED:")) else 0
    return 1


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--project", required=True)

    answer = sub.add_parser("answer", help="set video decisions or bind a graphic project to its account")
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
    answer.add_argument("--style-preset", default="", help="Optional StylePreset JSON (presets/styles/<name>.json)")
    answer.add_argument("--reference-video", default="", help="Optional reference video/dir override")
    answer.add_argument("--template-pack", default="", help="Optional template pack ID (templates/video/packs/<pack_id>)")
    answer.add_argument("--reviewer", help="named person answering the gates")
    answer.add_argument("--opinion", help="written rationale")
    answer.set_defaults(func=cmd_answer)

    check = sub.add_parser("check", help="verify all production gates")
    common(check)
    check.add_argument("--mode", default="STRICT", choices=("AUTO", "REVIEW", "STRICT"))
    check.add_argument("--brief", default="", help="Optional brief.json path to validate")
    check.set_defaults(func=cmd_check)

    status = sub.add_parser("status", help="show intent and gate state")
    common(status)
    status.set_defaults(func=cmd_status)

    run = sub.add_parser("run", help="check gates, then produce")
    common(run)
    run.add_argument("--mode", default="STRICT", choices=("AUTO", "REVIEW", "STRICT"))
    run.add_argument("--style-preset", default="", help="Inherit pacing, shot_mix, and sync_triggers from presets/styles/<name>.json")
    run.add_argument("--reference-video", default="", help="Optional reference video/dir override (CLI > brief.json > account DNA)")
    run.add_argument("--template-pack", default="", help="Optional template pack ID (CLI > brief.json > account DNA)")
    run.add_argument("--brief", default="", help="Optional brief.json path to validate")
    run.add_argument("--with-cards", action="store_true", help="also render 5-card 3:4 companion deck via render_cards.py")
    run.add_argument("--dry-run", action="store_true", help="check only, do not produce")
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
