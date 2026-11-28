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


def cmd_check(args) -> int:
    project = _project(args.project)
    report = gates.check(project, root=ROOT)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else BLOCKED_EXIT


def cmd_status(args) -> int:
    project = _project(args.project)
    intent = gates.load_intent(project)
    report = gates.check(project, root=ROOT, intent=intent)
    print(json.dumps({"intent": intent, "check": report}, ensure_ascii=False, indent=2))
    return 0


def cmd_context(args) -> int:
    """Build Task Contract, check Tier 1-3 conflicts, and emit progressive Context Pack."""
    from contentops.workflow import task_harness

    project_path = None
    if args.project:
        from contentops.paths import resolve_project

        candidate = resolve_project(args.project)
        if candidate.is_dir():
            project_path = candidate

    platforms = [p for p in (args.platform or []) if p]
    edit_scope = [s for s in (args.edit_shot or []) if s]
    forbid_assets = [s for s in (getattr(args, "forbid_asset", None) or []) if s]
    contract = task_harness.build_task_contract(
        args.request or "",
        root=ROOT,
        project=project_path,
        account=args.account,
        platforms=platforms,
        content_format=args.format,
        topic=args.topic,
        template_id=args.template,
        edit_scope=edit_scope,
        forbid_assets=forbid_assets,
        preserve_facts=True if args.preserve_facts else None,
        style_override=args.style,
    )
    pack = task_harness.build_context_pack(contract, root=ROOT, project=project_path)
    if args.write and project_path is not None:
        written = task_harness.write_contract_and_pack(project_path, contract, pack)
        pack["written"] = {k: str(v.relative_to(project_path).as_posix()) for k, v in written.items()}

    print(json.dumps(pack, ensure_ascii=False, indent=2))
    return BLOCKED_EXIT if contract["status"] == "CONFLICT_BLOCKED" else 0


def cmd_prepare(args) -> int:
    """One-step prepare: parse request/contract/context AND optionally fetch grounded evidence."""
    from contentops.paths import resolve_project
    from contentops.workflow import task_harness

    project = resolve_project(args.project)
    project.mkdir(parents=True, exist_ok=True)
    if not (project / "project.yaml").is_file():
        (project / "project.yaml").write_text(
            f"id: {project.name}\ntitle: {args.topic or project.name}\nstatus: initialized\n",
            encoding="utf-8",
        )
    contract = task_harness.build_task_contract(
        args.request or "",
        root=ROOT,
        project=project,
        account=args.account,
        platforms=[p for p in (args.platform or []) if p],
        content_format=args.format,
        topic=args.topic,
        template_id=args.template,
        preserve_facts=True if args.preserve_facts else None,
    )
    pack = task_harness.build_context_pack(contract, root=ROOT, project=project)
    task_harness.write_contract_and_pack(project, contract, pack)
    ev_summary = None
    if args.url or args.doc:
        import evidence_pack

        ev = evidence_pack.build_evidence_pack(
            project,
            urls=list(args.url or []),
            docs=[Path(d) for d in (args.doc or [])],
            topic=str(contract.get("topic") or args.topic or ""),
        )
        usable_cnt = sum(1 for it in (ev.get("items") or []) if it.get("excerpt"))
        ev_summary = {"count": usable_cnt, "total": len(ev.get("items") or []), "receipt": "00_brief/evidence-pack.json"}
    print(json.dumps({
        "state": "CONFLICT_BLOCKED" if contract["status"] == "CONFLICT_BLOCKED" else "PREPARED",
        "project": project.name,
        "contract": task_harness.CONTRACT_FILE.as_posix(),
        "context_pack": task_harness.CONTEXT_PACK_FILE.as_posix(),
        "evidence": ev_summary,
        "production_ready": False,
        "publish_authorized": False,
    }, ensure_ascii=False, indent=2))
    return BLOCKED_EXIT if contract["status"] == "CONFLICT_BLOCKED" else 0


def cmd_draft(args) -> int:
    """Compile value-brief.json into editorial Video director-spec OR Graphic spec + audit gates."""
    from contentops.graphic.templates import select_templates_for_topic
    from contentops.workflow import content_value, copy_quality, editorial_draft, task_harness

    project = _project(args.project)
    vb_path = project / "00_brief" / "value-brief.json"
    if not vb_path.is_file():
        raise gates.GateError("VALUE_BRIEF_MISSING", f"missing {vb_path}")
    vb = gates._read_json(vb_path) or {}
    val_rep = content_value.evaluate_value_brief(vb)
    gates._write_json(project / "receipts" / "content-value.json", val_rep)
    if not val_rep["ok"]:
        raise gates.GateError(
            "VALUE_BRIEF_REJECTED",
            "; ".join(i.get("detail") or i.get("message") or i.get("code", "") for i in val_rep.get("issues") or []),
        )

    contract = gates._read_json(project / task_harness.CONTRACT_FILE) or {}
    intent = gates.load_intent(project) if (project / gates.INTENT_FILE).is_file() else {}
    account_slug = str(args.account or contract.get("account_slug") or intent.get("account_slug") or "x-superplay-future-intelligence")
    fmt = str(args.format or contract.get("content_format") or intent.get("content_format") or "VIDEO").upper()
    title = str(args.title or vb.get("title") or contract.get("topic") or project.name)

    if fmt == "VIDEO":
        spec = editorial_draft.build_video_draft_from_value_brief(
            vb,
            account_slug=account_slug,
            title=title,
            chart_series=vb.get("chart_series"),
            chart_meta=vb.get("chart_meta"),
            code_excerpt=vb.get("code_excerpt"),
            comparison_rows=vb.get("comparison_rows"),
            evidence_images=vb.get("evidence_images"),
        )
        (project / "director-spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (project / "script").mkdir(parents=True, exist_ok=True)
        script_md = [f"# {title}\n", f"> Account: {account_slug} | Total Target: {spec['total_duration_s']}s\n"]
        for sc in spec["scenes"]:
            script_md.append(f"## [{sc['scene_id']}] {sc['role']} ({sc['duration_s']}s) - {sc.get('headline', '')}\n{sc.get('narration', '')}\n")
        (project / "script" / "master.md").write_text("\n".join(script_md), encoding="utf-8")
        cq_rep = copy_quality.diagnose([sc["narration"] for sc in spec["scenes"]], format="video", root=ROOT, evidence_basis=str(vb.get("evidence_basis") or "verified_official_docs"))
        gates._write_json(project / "receipts" / "copy-quality.json", cq_rep)
        cq_sum = {
            "score": cq_rep.get("score"),
            "opening": (cq_rep.get("opening") or {}).get("status"),
            "ending": (cq_rep.get("ending") or {}).get("status"),
            "ai_slop_hits": (cq_rep.get("editorial_audit") or {}).get("ai_slop_hits"),
        }
        out = {"state": "VIDEO_DRAFT_READY", "director_spec": "director-spec.json", "script": "script/master.md", "copy_quality": cq_sum}
    else:
        plats = [p for p in (args.platform or contract.get("platforms") or ["wechat_article", "zhihu", "csdn", "x"]) if "xiaohongshu" not in str(p).casefold()]
        cards = list(vb.get("cards") or [])
        if not cards:
            tpls = contract.get("template_ids") or select_templates_for_topic(
                title,
                has_code=bool(vb.get("code_excerpt")),
                has_steps=bool(vb.get("steps")),
                has_metrics=bool(vb.get("comparison_rows") or vb.get("metrics")),
            )
            for idx, tid in enumerate(tpls, start=1):
                cards.append({"id": f"card-{idx:02d}-{tid}", "template_id": tid, "data": dict(vb.get("card_data") or {"title": title, "subtitle": vb.get("info_delta"), "kicker": account_slug.upper()})})
        spec = editorial_draft.build_native_graphic_pack(
            vb,
            account_slug=account_slug,
            title=title,
            platforms=plats,
            cards=cards,
            sections=list(vb.get("sections") or []),
            sources=list(vb.get("sources") or [f.get("source_ref") for f in (vb.get("real_findings") or []) if isinstance(f, dict) and f.get("source_ref")]),
            tags=list(vb.get("tags") or []),
            code_lang=str(vb.get("code_lang") or "bash"),
        )
        (project / "graphic-spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        art = spec["article"]
        md_lines = [f"# {art['title']}\n", f"{art['lead']}\n"]
        for sec in art["sections"]:
            md_lines.append(f"## {sec['heading']}\n")
            md_lines.extend(f"{p}\n" for p in (sec.get("paragraphs") or []))
            if sec.get("code"):
                sec_lang = str(sec.get("code_lang") or art.get("code_lang") or "bash")
                md_lines.append(f"```{sec_lang}\n{sec['code']}\n```\n")
        draft_text = "\n".join(md_lines)
        (project / "draft.md").write_text(draft_text, encoding="utf-8")
        cq_rep = copy_quality.diagnose(copy_quality.parse_markdown_lines(draft_text), format="article", root=ROOT, evidence_basis=str(vb.get("evidence_basis") or "verified_official_docs"))
        gates._write_json(project / "receipts" / "copy-quality.json", cq_rep)
        cq_sum = {
            "score": cq_rep.get("score"),
            "opening": (cq_rep.get("opening") or {}).get("status"),
            "ending": (cq_rep.get("ending") or {}).get("status"),
            "ai_slop_hits": (cq_rep.get("editorial_audit") or {}).get("ai_slop_hits"),
        }
        out = {"state": "GRAPHIC_DRAFT_READY", "graphic_spec": "graphic-spec.json", "draft": "draft.md", "copy_quality": cq_sum}

    print(json.dumps({**out, "production_ready": False, "publish_authorized": False}, ensure_ascii=False, indent=2))
    return 0


def cmd_verify_instructions(args) -> int:
    """Run deterministic L2 artifact-backed instruction-adherence checks against receipts/task-contract.json."""
    from contentops.workflow import task_harness

    project = _project(args.project)
    contract_path = project / task_harness.CONTRACT_FILE
    contract = gates._read_json(contract_path)
    if not contract or contract.get("schema") != task_harness.CONTRACT_SCHEMA:
        raise gates.GateError(
            "TASK_CONTRACT_MISSING",
            f"missing {task_harness.CONTRACT_FILE}; run `python scripts/make_content.py context --project {args.project} --request ... --write` first",
        )
    report = task_harness.verify_instruction_adherence(
        contract,
        project=project,
        actual_account=args.actual_account,
        used_entry_point=args.entry_point,
        rendered_bg_colors=args.bg_color or (),
        changed_shots=args.changed_shot or (),
        modified_claims=args.modified_claim or (),
        generated_used_as_evidence=True if args.generated_as_evidence else None,
        manual_recording_present=True if args.manual_recording_present else None,
        hard_conflicts_refused=False if args.conflicts_ignored else None,
    )
    gates._write_json(project / "receipts" / "instruction-adherence.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else BLOCKED_EXIT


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

    from contentops.paths import runtime_dir

    runtime_root = runtime_dir("easel", ROOT, env_var="CONTENTOPS_EASEL_RUNTIME")
    try:
        p = plan(project, html_path=html, runtime_root=runtime_root)
        receipt = run(p, runner=runner, article_python=sys.executable)
        write_receipt(receipt, project)
        return str(receipt.get("status"))
    except ArticleError as exc:
        return f"BLOCKED: {exc}"


def _produce_graphic(project: Path, intent: Dict[str, Any],
                     contract: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The gated producer for a GRAPHIC_TEXT project (value/quality + templates + package)."""
    from contentops.workflow import content_value, copy_quality

    # 1. Run copy_quality & optional content_value against draft.md before packaging
    draft_file = project / "draft.md"
    if not draft_file.is_file() and (project / "02_draft" / "draft.md").is_file():
        draft_file = project / "02_draft" / "draft.md"
    basis = "verified_official_docs"
    vb_path = project / "00_brief" / "value-brief.json"
    if vb_path.is_file():
        vb = gates._read_json(vb_path) or {}
        basis = str(vb.get("evidence_basis") or basis)
        draft_txt = draft_file.read_text(encoding="utf-8") if draft_file.is_file() else ""
        val_rep = content_value.evaluate_value_brief(vb, draft_text=draft_txt)
        gates._write_json(project / "receipts" / "content-value.json", val_rep)
        if not val_rep["ok"] and any(i["code"] == "UNGROUNDED_FIRST_PERSON" for i in val_rep.get("issues") or []):
            raise gates.GateError("UNGROUNDED_FIRST_PERSON", "value-brief/draft claims ungrounded first-person execution")

    if draft_file.is_file():
        lines = copy_quality.parse_markdown_lines(draft_file.read_text(encoding="utf-8"))
        if lines:
            cq_rep = copy_quality.diagnose(lines, format="article", root=ROOT, evidence_basis=basis)
            gates._write_json(project / "receipts" / "copy-quality.json", cq_rep)
            if (cq_rep.get("editorial_audit") or {}).get("ungrounded_first_person"):
                raise gates.GateError(
                    "UNGROUNDED_FIRST_PERSON",
                    "draft contains ungrounded first-person execution phrasing: "
                    + ", ".join(cq_rep["editorial_audit"]["ungrounded_first_person"]),
                )

    # 2. Consume graphic templates + design system linter when graphic-spec.json is provided
    card_receipt: Optional[Dict[str, Any]] = None
    template_ids: List[str] = []
    article_exports: Dict[str, str] = {}
    spec_path = project / "graphic-spec.json"
    spec_doc: Dict[str, Any] = {}
    if spec_path.is_file():
        import render_graphic_templates
        from contentops.graphic.design_system import account_tokens
        from contentops.graphic.templates import render_native_article_pack

        spec_doc = gates._read_json(spec_path) or {}
        account_slug = str(spec_doc.get("account") or intent.get("account_slug") or (contract or {}).get("account_slug") or "")
        locked = list((contract or {}).get("template_ids") or [])
        try:
            card_receipt = render_graphic_templates.render_spec(
                account_slug,
                spec_doc,
                project / "assets" / "cards",
                render_png=not bool(spec_doc.get("html_only")),
                template_lock=locked,
            )
        except ValueError as exc:
            raise gates.GateError("GRAPHIC_TEMPLATE_BLOCKED", str(exc)) from None
        if not card_receipt.get("all_design_lint_passed", True):
            raise gates.GateError("GRAPHIC_DESIGN_LINT_FAILED", "one or more graphic templates failed design_lint")
        template_ids = sorted({str(it.get("template_id")) for it in card_receipt.get("items") or [] if it.get("template_id")})
        art_dir = project / "assets" / "article"
        art_dir.mkdir(parents=True, exist_ok=True)
        # Render native platform articles when platforms are configured
        art_obj = spec_doc.get("article")
        plats = [p for p in (spec_doc.get("platforms") or []) if "xiaohongshu" not in str(p).casefold()]
        if isinstance(art_obj, dict) and plats:
            acc_tokens = account_tokens(ROOT, account_slug or "x-superplay-1024")
            native_pack = render_native_article_pack(acc_tokens, art_obj, platforms=plats)
            ext_map = {"zhihu": "article-zhihu.md", "csdn": "article-csdn.md", "x": "article-x.txt"}
            for p_name, p_body in native_pack.items():
                fname = ext_map.get(p_name)
                if fname:
                    (art_dir / fname).write_text(p_body, encoding="utf-8")
                    article_exports[p_name] = f"assets/article/{fname}"
        # Mirror rendered WeChat article into canonical assets/article/article-gzh.html (always sync latest)
        gzh_rendered = project / "assets" / "cards" / "article-gzh.html"
        gzh_canon = art_dir / "article-gzh.html"
        if gzh_rendered.is_file():
            gzh_canon.write_text(gzh_rendered.read_text(encoding="utf-8"), encoding="utf-8")
        if gzh_canon.is_file():
            article_exports["wechat_article"] = "assets/article/article-gzh.html"

    # 3. Build canonical offline manual graphic package (legacy bundle-handoff or unified graphic-spec package)
    handoff = project / "receipts" / "bundle-handoff-graphic_text.json"
    if handoff.is_file():
        from contentops.graphic import (GraphicPackageError, build_package,
                                        write_package)

        try:
            package = build_package(project, handoff,
                                    project / "graphic-input.json", ROOT, ROOT,
                                    bundle_root=ROOT)
            if contract and contract.get("contract_sha256"):
                package["contract_sha256"] = contract["contract_sha256"]
            if template_ids:
                package["template_ids"] = template_ids
            if card_receipt is not None:
                package["card_render_receipt"] = "assets/cards/render-receipt.json"
            if article_exports:
                package["article_exports"] = article_exports
            write_package(project, package, ROOT)
        except GraphicPackageError as exc:
            raise gates.GateError("GRAPHIC_PACKAGE_BLOCKED", f"{exc.code}: {exc.detail}")
    elif spec_path.is_file():
        rights = gates._graphic_asset_rights(project, ROOT)
        if not rights["ok"]:
            raise gates.GateError("GRAPHIC_ASSET_RIGHTS_BLOCKED", "; ".join(rights.get("problems") or ["asset rights invalid"]))
        package = {
            "schema": "contentops.graphic-package/v1",
            "project": project.name,
            "account": str(spec_doc.get("account") or intent.get("account_slug") or (contract or {}).get("account_slug") or ""),
            "platforms": [p for p in (spec_doc.get("platforms") or []) if "xiaohongshu" not in str(p).casefold()],
            "status": "AWAITING_MANUAL_REVIEW",
            "contract_sha256": (contract or {}).get("contract_sha256"),
            "template_ids": template_ids,
            "card_render_receipt": "assets/cards/render-receipt.json" if card_receipt is not None else None,
            "article_exports": article_exports,
            "assets_checked": rights["images"],
            "production_ready": False,
            "publish_authorized": False,
        }
        gates._write_json(project / "receipts" / "graphic-package.json", package)
    else:
        raise gates.GateError(
            "HANDOFF_MISSING",
            "neither receipts/bundle-handoff-graphic_text.json nor graphic-spec.json exists")

    result: Dict[str, Any] = {
        "state": package.get("status"),
        "package": "receipts/graphic-package.json",
        "template_ids": template_ids,
        "article_exports": article_exports,
    }
    article = project / "assets" / "article" / "article-gzh.html"
    if article.is_file():
        result["article"] = _render_article(project, article)
    return result


def cmd_run(args) -> int:
    from contentops.workflow import creative_review, task_harness

    project = _project(args.project)
    try:
        gates.ensure_inputs(project, ROOT)
        report = gates.require(project, root=ROOT)
        intent = gates.load_intent(project)
        contract = gates._read_json(project / task_harness.CONTRACT_FILE) or {}
        if args.dry_run:
            print(json.dumps({"state": "PREFLIGHT_PASS_DRY_RUN", "check": report,
                              "contract_sha256": contract.get("contract_sha256")},
                             ensure_ascii=False, indent=2))
            return 0
        is_graphic = gates._is_graphic_line(project)
        if is_graphic:
            result = _produce_graphic(project, intent, contract=contract)
        else:
            import produce_video

            kwargs: Dict[str, Any] = {
                "mode": args.mode.upper(),
                "require_task_contract": True,
                "force": bool(getattr(args, "force", False)),
            }
            if getattr(args, "aspect", None):
                kwargs["director_aspect"] = args.aspect
            if getattr(args, "spec", None):
                kwargs["director_spec_rel"] = args.spec
            if intent["narration"] == "minimax-clone":
                kwargs["narration_provider"] = "minimax"
                kwargs["narration_voice"] = "founder_primary_v1"
            elif intent["narration"] == "edge-tts":
                kwargs["narration_provider"] = "edge-tts"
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

    # Write L1-L4 layered review receipt (never self-approving Owner acceptance)
    layered = creative_review.build_layered_review(
        artifact_id=str(result.get("video") or result.get("package") or project.name),
        artifact_kind="graphic" if is_graphic else "video",
        l1_technical={"passed": result.get("state") in ("QC_PASSED", "AWAITING_MANUAL_REVIEW")},
        l2_instruction={"contract_sha256": contract.get("contract_sha256"), "pending_adherence_check": True},
        l3_independent_review={"verdict": "PENDING_REVIEW", "notes": "Automated candidate produced; requires visual frame/PNG inspection."},
        inspection_scope="manifest_and_design_lint" if is_graphic else "ffprobe_and_qc",
        reviewer_is_independent=False,
    )
    layered["contract_sha256"] = contract.get("contract_sha256")
    gates._write_json(project / "receipts" / "layered-review.json", layered)

    receipt = {
        "schema": "contentops.make-content-run/v1",
        "project": project.name,
        "entry_point": "scripts/make_content.py",
        "account_slug": intent.get("account_slug"),
        "content_format": "GRAPHIC_TEXT" if is_graphic else "VIDEO",
        "contract_sha256": contract.get("contract_sha256"),
        "mode": args.mode.upper(),
        "intent_sha256": report.get("intent_sha256"),
        "gates": report["gates"],
        "producer_state": result.get("state"),
        "video": result.get("video"),
        "qc_receipt": result.get("qc_receipt"),
        "template_ids": result.get("template_ids") or [],
        "article": result.get("article"),
        "article_exports": result.get("article_exports") or {},
        "layered_review": "receipts/layered-review.json",
        "human_review": result.get("human_review", "PENDING_FOUNDER_REVIEW"),
        "production_ready": False,
        "publish_authorized": False,
        "note": "Producer completion is not publication or founder approval.",
    }
    gates._write_json(project / RUN_RECEIPT, receipt)

    adherence = task_harness.verify_instruction_adherence(
        contract, project=project, used_entry_point="scripts/make_content.py"
    )
    gates._write_json(project / "receipts" / "instruction-adherence.json", adherence)
    receipt["adherence"] = {
        "verdict": adherence["verdict"],
        "passed": adherence["passed"],
        "receipt": "receipts/instruction-adherence.json",
    }
    gates._write_json(project / RUN_RECEIPT, receipt)

    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    if not adherence["passed"]:
        return BLOCKED_EXIT
    return 0 if result.get("state") == "QC_PASSED" else 1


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

    check = sub.add_parser("check", help="verify all production gates")
    common(check)
    check.set_defaults(func=cmd_check)

    status = sub.add_parser("status", help="show intent and gate state")
    common(status)
    status.set_defaults(func=cmd_status)

    ctx = sub.add_parser("context", help="parse request into Task Contract, conflict check & progressive Context Pack")
    ctx.add_argument("--request", default="", help="natural-language content creation or edit instruction")
    ctx.add_argument("--project", default="", help="optional project path")
    ctx.add_argument("--account", default=None, help="fi | 1024 | explorer | thinktank | DNA slug")
    ctx.add_argument("--platform", action="append", default=[], help="target platform(s)")
    ctx.add_argument("--format", choices=("VIDEO", "GRAPHIC_TEXT", "TOPIC"), default=None)
    ctx.add_argument("--topic", default=None)
    ctx.add_argument("--template", default=None, help="requested graphic template_id")
    ctx.add_argument("--edit-shot", action="append", default=[], help="lock edits to specific shot id(s)")
    ctx.add_argument("--forbid-asset", action="append", default=[], help="forbid named asset/file from output manifests")
    ctx.add_argument("--preserve-facts", action="store_true", help="lock verified claims verbatim")
    ctx.add_argument("--style", default=None, help="explicit visual style override")
    ctx.add_argument("--write", action="store_true", help="persist receipts/task-contract.json and context-pack.json")
    ctx.set_defaults(func=cmd_context)

    prep = sub.add_parser("prepare", help="one-step contract/context write + optional grounded evidence fetch")
    common(prep)
    prep.add_argument("--request", default="")
    prep.add_argument("--account", default=None)
    prep.add_argument("--platform", action="append", default=[])
    prep.add_argument("--format", choices=("VIDEO", "GRAPHIC_TEXT", "TOPIC"), default=None)
    prep.add_argument("--topic", default=None)
    prep.add_argument("--template", default=None)
    prep.add_argument("--preserve-facts", action="store_true")
    prep.add_argument("--url", action="append", default=[])
    prep.add_argument("--doc", action="append", default=[])
    prep.set_defaults(func=cmd_prepare)

    dr = sub.add_parser("draft", help="compile value-brief.json into editorial video/graphic draft + quality gate")
    common(dr)
    dr.add_argument("--account", default=None)
    dr.add_argument("--format", choices=("VIDEO", "GRAPHIC_TEXT"), default=None)
    dr.add_argument("--title", default=None)
    dr.add_argument("--platform", action="append", default=[])
    dr.set_defaults(func=cmd_draft)

    verify_inst = sub.add_parser("verify-instructions", help="verify L2 instruction adherence against receipts/task-contract.json")
    common(verify_inst)
    verify_inst.add_argument("--actual-account", default=None)
    verify_inst.add_argument("--entry-point", default=None)
    verify_inst.add_argument("--bg-color", action="append", default=[])
    verify_inst.add_argument("--changed-shot", action="append", default=[])
    verify_inst.add_argument("--modified-claim", action="append", default=[])
    verify_inst.add_argument("--generated-as-evidence", action="store_true")
    verify_inst.add_argument("--manual-recording-present", action="store_true")
    verify_inst.add_argument("--conflicts-ignored", action="store_true")
    verify_inst.set_defaults(func=cmd_verify_instructions)

    run = sub.add_parser("run", help="check gates, then produce")
    common(run)
    run.add_argument("--mode", default="STRICT", choices=("AUTO", "REVIEW", "STRICT"))
    run.add_argument("--aspect", choices=("9:16", "16:9"), default=None, help="override Director aspect ratio")
    run.add_argument("--spec", default=None, help="explicit Director spec JSON relative to project")
    run.add_argument("--force", action="store_true", help="rerun even when inputs match cached digest")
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
    from contentops.paths import main_checkout_root
    import os

    env_override = os.environ.get("CONTENTOPS_ENV_FILE")
    env_path = Path(env_override) if env_override else (ROOT / ".env")
    if not env_path.is_file() and (ROOT / ".git").exists():
        candidate = main_checkout_root(ROOT) / ".env"
        if candidate.is_file():
            env_path = candidate
    load_local_env_file(env_path)
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except gates.GateError as exc:
        print(json.dumps({"state": "BLOCKED", "code": exc.code, "reason": exc.detail},
                         ensure_ascii=False, indent=2))
        return BLOCKED_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
