"""Tests for unified 3-tier image fallback routing & experiment ledger."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import graphic_image  # noqa: E402
from contentops.graphic import image_router  # noqa: E402


def _write_fake_png(path: Path, size: tuple[int, int] = (1600, 900)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (255, 255, 255)).save(path, format="PNG")


def _copy_config(tmp_path: Path) -> Path:
    cfg = tmp_path / "image-strategies.yaml"
    cfg.write_text(image_router.CONFIG_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    return cfg


def test_fallback_order_codex_then_minimax_then_html(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path)
    out = tmp_path / "cover.png"
    called: list[str] = []

    def _fail_codex(**_kw):
        called.append("codex")
        return {"ok": False, "code": "CODEX_FAILED", "detail": "quota"}

    def _fail_minimax(**_kw):
        called.append("minimax")
        return {"ok": False, "code": "MINIMAX_KEY_MISSING", "detail": "no key"}

    def _ok_html(**kw):
        called.append("html")
        _write_fake_png(kw["out_path"], (kw["width"], kw["height"]))
        return {"ok": True, "dimensions": [kw["width"], kw["height"]], "billing": "local_zero_cost"}

    receipt = image_router.generate_graphic_image(
        platform="zhihu",
        asset_kind="cover",
        prompt="Bright editorial cover",
        title="三层分工",
        out_path=out,
        config_path=cfg,
        runners={"codex": _fail_codex, "minimax": _fail_minimax, "html": _ok_html},
    )
    assert called == ["codex", "minimax", "html"]
    assert receipt["ok"] is True
    assert receipt["provider_used"] == "html"
    assert receipt["fallback_triggered"] is True
    assert receipt["dimensions"] == [1600, 900]
    assert receipt["production_ready"] is False
    sidecar = out.with_suffix(".png.receipt.json")
    assert sidecar.is_file()
    assert json.loads(sidecar.read_text(encoding="utf-8"))["provider_used"] == "html"


def test_codex_wins_without_hitting_minimax_or_html(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path)
    out = tmp_path / "illus.png"
    called: list[str] = []

    def _ok_codex(**kw):
        called.append("codex")
        _write_fake_png(kw["out_path"], (kw["width"], kw["height"]))
        return {"ok": True, "dimensions": [kw["width"], kw["height"]], "billing": "subscription_included"}

    def _unexpected(**_kw):
        raise AssertionError("should not fall back when codex succeeds")

    receipt = image_router.generate_graphic_image(
        platform="wechat_article",
        asset_kind="illustration",
        prompt="Clean minimal editorial illustration",
        out_path=out,
        config_path=cfg,
        runners={"codex": _ok_codex, "minimax": _unexpected, "html": _unexpected},
    )
    assert called == ["codex"]
    assert receipt["provider_used"] == "codex"
    assert receipt["fallback_triggered"] is False
    assert receipt["dimensions"] == [1600, 900]


def test_diagram_walks_same_codex_minimax_html_chain(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path)
    out = tmp_path / "arch.png"
    called: list[str] = []

    def _fail(provider):
        def _run(**kw):
            called.append(provider)
            return {"ok": False, "code": f"{provider.upper()}_FAILED", "detail": "test"}
        return _run

    def _ok_html(**kw):
        called.append("html")
        _write_fake_png(kw["out_path"], (kw["width"], kw["height"]))
        return {"ok": True, "dimensions": [kw["width"], kw["height"]], "billing": "local_zero_cost"}

    receipt = image_router.generate_graphic_image(
        platform="csdn",
        asset_kind="diagram",
        prompt="StateGraph with GovernedChatOpenAI",
        out_path=out,
        config_path=cfg,
        runners={"codex": _fail("codex"), "minimax": _fail("minimax"), "html": _ok_html},
    )
    assert called == ["codex", "minimax", "html"]
    assert receipt["requested_order"] == ["codex", "minimax", "html"]
    assert receipt["provider_used"] == "html"
    assert receipt["fallback_triggered"] is True


def test_rejected_strategy_is_skipped_and_record_outcome_persists(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path)
    out = tmp_path / "cover.png"

    # Reject the codex cover strategy; router must skip codex entirely -> try minimax.
    for sid in ("codex-editorial-light-v1",):
        updated = image_router.record_experiment_outcome(
            sid,
            status="TRIED_REJECTED",
            reason="Test rejection: typography drifted",
            config_path=cfg,
        )
        assert updated["status"] == "TRIED_REJECTED"

    called: list[str] = []

    def _unexpected_codex(**_kw):
        raise AssertionError("all codex strategies are rejected and must not run")

    def _ok_minimax(**kw):
        called.append("minimax")
        _write_fake_png(kw["out_path"], (kw["width"], kw["height"]))
        return {"ok": True, "dimensions": [kw["width"], kw["height"]], "billing": "minimax_mplan_included_only"}

    receipt = image_router.generate_graphic_image(
        platform="zhihu",
        asset_kind="cover",
        prompt="Clean cover",
        out_path=out,
        config_path=cfg,
        runners={"codex": _unexpected_codex, "minimax": _ok_minimax},
    )
    assert called == ["minimax"]
    assert receipt["provider_used"] == "minimax"
    assert receipt["attempts"][0]["skipped"] is True
    assert receipt["attempts"][0]["code"] == "ALL_STRATEGIES_REJECTED"


def test_minimax_dimensions_respect_constraints() -> None:
    w, h = image_router._minimax_dimensions(1800, 766)
    assert 512 <= w <= 2048 and 512 <= h <= 2048
    assert w % 8 == 0 and h % 8 == 0


def test_cli_health_and_strategies() -> None:
    assert graphic_image.main(["health"]) == 0
    assert graphic_image.main(["strategies"]) == 0
    assert graphic_image.main(["audit-ledger"]) == 0


def test_visual_review_binds_to_image_digest_and_invalidates_on_edit(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path)
    out = tmp_path / "cover.png"

    def _ok_html(**kw):
        _write_fake_png(kw["out_path"], (kw["width"], kw["height"]))
        return {"ok": True, "dimensions": [kw["width"], kw["height"]], "billing": "local_zero_cost"}

    def _fail(**kw):
        return {"ok": False, "code": "TEST_FAIL", "detail": "test"}

    image_router.generate_graphic_image(
        platform="zhihu",
        asset_kind="diagram",
        prompt="Clean diagram card",
        out_path=out,
        config_path=cfg,
        runners={"codex": _fail, "minimax": _fail, "html": _ok_html},
    )
    before = image_router.visual_review_state(out)
    assert before is not None and not before["ok"] and before["status"] == "NOT_REVIEWED"

    image_router.record_visual_review(out, reviewer="Owner", opinion="Clean layout", status="APPROVED")
    approved = image_router.visual_review_state(out)
    assert approved is not None and approved["ok"] is True
    assert approved["provider_used"] == "html"
    assert approved["strategy_id"] == "editorial-light-swiss-html"

    # Mutating image bytes invalidates both generation sidecar and visual review.
    _write_fake_png(out, (1600, 900))
    out.write_bytes(out.read_bytes() + b"\x00")
    stale = image_router.visual_review_state(out)
    assert stale is not None and not stale["ok"]
    assert stale["status"] == "GENERATION_RECEIPT_STALE"


def test_html_fallback_absorbs_wide_cover_1x1_safe_zone() -> None:
    cfg = image_router.load_strategy_config()
    visual = cfg.get("visual_defaults") or {}
    skill_hint = image_router._load_skill_hint("editorial-light-cover", cfg)
    wide = image_router._render_editorial_light_html(
        title="别把 Prompt 当流水线",
        subtitle="多平台门禁实录",
        kicker="AI 工程拆解 · NO.01",
        prompt="bright light cover",
        width=1800,
        height=766,
        visual=visual,
        asset_kind="cover",
        skill_hint=skill_hint,
        skill_id="editorial-light-cover",
    )
    assert "max-width: 766px" in wide
    assert "#0F1117" not in wide
    assert 'class="stack"' in wide
    # Workflow-level gate rejects internal debug/engineering text before screenshot.
    assert image_router.find_forbidden_image_labels(wide) == []
    assert wide.count("AI 工程拆解 · NO.01") == 1
    assert image_router.find_forbidden_image_labels("<div>1 : 1 SAFE Fallback 1800×766</div>") == [
        "safe_zone_debug",
        "fallback_label",
        "resolution_watermark",
    ]
    standard = image_router._render_editorial_light_html(
        title="三层 Agent 架构工程拆解",
        subtitle="运行时 / 治理 / 沙箱",
        kicker="知乎 · 工程实测",
        prompt="bright light cover",
        width=1600,
        height=900,
        visual=visual,
        asset_kind="cover",
        skill_hint=skill_hint,
        skill_id="editorial-light-cover",
    )
    assert "max-width: 1460px" in standard
    assert image_router.find_forbidden_image_labels(standard) == []
    assert image_router._skill_for_html_asset("cover", "tech-diagram-card", cfg) == "editorial-light-cover"
    assert image_router._skill_for_html_asset("diagram", "tech-diagram-card", cfg) == "tech-diagram-card"


def test_ai_first_cover_cannot_be_shortcut_to_html(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path)
    out = tmp_path / "cover.png"
    called: list[str] = []

    def _ok(provider: str):
        def _run(**kw):
            called.append(provider)
            _write_fake_png(kw["out_path"], (kw["width"], kw["height"]))
            return {"ok": True, "dimensions": [kw["width"], kw["height"]], "billing": "test"}
        return _run

    receipt = image_router.generate_graphic_image(
        platform="wechat_article",
        asset_kind="cover",
        prompt="Cover",
        out_path=out,
        mode="html",
        config_path=cfg,
        runners={"codex": _ok("codex"), "minimax": _ok("minimax"), "html": _ok("html")},
    )
    assert called == ["codex"]
    assert receipt["provider_used"] == "codex"
    assert receipt["requested_order"] == ["codex", "minimax", "html"]
    assert receipt["expected_order"] == ["codex", "minimax", "html"]
    assert receipt["override_requested"] is True
    assert receipt["override_applied"] is False


def test_provider_order_override_ignored_for_cover(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path)
    out = tmp_path / "cover.png"
    called: list[str] = []

    def _fail(**kw):
        called.append("codex")
        return {"ok": False, "code": "CODEX_FAILED", "detail": "test"}

    def _ok_minimax(**kw):
        called.append("minimax")
        _write_fake_png(kw["out_path"], (kw["width"], kw["height"]))
        return {"ok": True, "dimensions": [kw["width"], kw["height"]], "billing": "test"}

    receipt = image_router.generate_graphic_image(
        platform="wechat_article",
        asset_kind="cover",
        prompt="Cover",
        out_path=out,
        provider_order=["html"],
        config_path=cfg,
        runners={"codex": _fail, "minimax": _ok_minimax, "html": _fail},
    )
    assert called == ["codex", "minimax"]
    assert receipt["provider_used"] == "minimax"
    assert receipt["requested_order"] == ["codex", "minimax", "html"]
    assert receipt["fallback_triggered"] is True


def test_legacy_html_bypass_receipt_is_rejected_by_gate(tmp_path: Path) -> None:
    import hashlib

    out = tmp_path / "cover.png"
    _write_fake_png(out)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    receipt = {
        "schema": image_router.RECEIPT_SCHEMA,
        "ok": True,
        "platform": "wechat_article",
        "asset_kind": "cover",
        "mode": "html",
        "requested_order": ["html"],
        "provider_used": "html",
        "strategy_id": "editorial-light-swiss-html",
        "sha256": digest,
        "dimensions": [1600, 900],
    }
    out.with_suffix(".png.receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
    review = {
        "schema": image_router.VISUAL_REVIEW_SCHEMA,
        "status": "APPROVED",
        "image_sha256": digest,
        "reviewer": "Owner",
        "opinion": "looks fine",
        "reviewed_at": "2026-12-25T00:00:00Z",
    }
    out.with_suffix(f".png.review-{digest}.json").write_text(json.dumps(review), encoding="utf-8")
    state = image_router.visual_review_state(out)
    assert state is not None
    assert state["ok"] is False
    assert state["status"] == "PROVIDER_CHAIN_BYPASSED"
    assert state["chain_policy"]["status"] == "PROVIDER_CHAIN_BYPASSED"
    try:
        image_router.record_visual_review(out, reviewer="Owner", opinion="x", status="APPROVED")
    except ValueError as exc:
        assert "PROVIDER_CHAIN_BYPASSED" in str(exc)
    else:
        raise AssertionError("bypassed receipt must not be reviewable")


def test_legit_auto_fallback_passes_chain_policy(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path)
    out = tmp_path / "cover.png"

    def _fail(**kw):
        return {"ok": False, "code": "X", "detail": "fail"}

    def _ok_html(**kw):
        _write_fake_png(kw["out_path"], (kw["width"], kw["height"]))
        return {"ok": True, "dimensions": [kw["width"], kw["height"]], "billing": "local_zero_cost"}

    image_router.generate_graphic_image(
        platform="zhihu",
        asset_kind="cover",
        prompt="Cover",
        out_path=out,
        config_path=cfg,
        runners={"codex": _fail, "minimax": _fail, "html": _ok_html},
    )
    image_router.record_visual_review(out, reviewer="Owner", opinion="ok", status="APPROVED")
    state = image_router.visual_review_state(out)
    assert state["ok"] is True
    assert state["status"] == "APPROVED"
    assert state["chain_policy"]["status"] == "SATISFIED"


def test_windows_cmd_shim_resolves_to_direct_node_entry(tmp_path: Path) -> None:
    from contentops.media import transport

    root = tmp_path / "npm-global"
    dist = root / "node_modules" / "mmx-cli" / "dist"
    dist.mkdir(parents=True)
    entry = dist / "mmx.mjs"
    entry.write_text("// stub", encoding="utf-8")
    node = root / "node.exe"
    node.write_bytes(b"")
    shim = root / "mmx.cmd"
    shim.write_text("@echo off\n", encoding="utf-8")

    direct = transport._direct_launcher_after_cmd_shim(str(shim))
    assert direct == [str(node), str(entry)]
    assert transport._direct_launcher_after_cmd_shim(str(root / "mmx")) is None


def test_minimax_provider_uses_out_dir_and_reads_canonical_path(tmp_path: Path, monkeypatch) -> None:
    import process_utils

    out = tmp_path / "cover.png"

    def fake_hidden_run(cmd, **kw):
        assert "--out" not in cmd
        assert "--out-dir" in cmd
        work = Path(cmd[cmd.index("--out-dir") + 1])
        src = work / "image-deadbeef00000000.jpg"
        _write_fake_png(src, (800, 400))

        class _Proc:
            returncode = 0
            stdout = json.dumps({"canonical_path": str(src)})
            stderr = ""

        return _Proc()

    monkeypatch.setattr(process_utils, "hidden_run", fake_hidden_run)
    monkeypatch.setattr(image_router.shutil, "which", lambda name: "mmx" if name == "mmx" else None)
    monkeypatch.setenv("MINIMAX_API_KEY", "test-only-not-a-credential")

    res = image_router._run_minimax_provider(
        prompt="p", out_path=out, width=1600, height=900, skill_hint="",
    )
    assert res["ok"] is True
    assert res["billing"] == "minimax_mplan_included_only"
    assert out.is_file()
    assert not list(tmp_path.glob(".mmx-tmp-*"))


def test_cover_overlay_html_carries_exact_title_text() -> None:
    cfg = image_router.load_strategy_config()
    html_doc = image_router._render_cover_overlay_html(
        image_data_uri="data:image/png;base64,AAAA",
        title="Orca 值不值得装？",
        subtitle="15 篇一线记录的 5 个真坑与一笔 Token 账",
        kicker="AI 新物种 · Orca",
        width=1800,
        height=766,
        visual=cfg.get("visual_defaults") or {},
        skill_hint=image_router._load_skill_hint("editorial-light-cover", cfg),
    )
    assert "Orca 值不值得装？" in html_doc
    assert "15 篇一线记录的 5 个真坑与一笔 Token 账" in html_doc
    assert "AI 新物种 · Orca" in html_doc
    assert "data:image/png;base64,AAAA" in html_doc
    assert image_router.find_forbidden_image_labels(html_doc) == []


def test_diagram_overlay_html_carries_exact_title_and_subtitle() -> None:
    cfg = image_router.load_strategy_config()
    html_doc = image_router._render_cover_overlay_html(
        image_data_uri="data:image/png;base64,AAAA",
        title="别人踩过的 5 个真坑",
        subtitle="活动中心吞回复 · 默认完全访问 · 卸载残留 Hook",
        kicker="图 1 · 翻车点",
        width=1600,
        height=900,
        visual=cfg.get("visual_defaults") or {},
        skill_hint=image_router._load_skill_hint("tech-diagram-card", cfg),
        asset_kind="diagram",
    )
    assert "别人踩过的 5 个真坑" in html_doc
    assert "活动中心吞回复" in html_doc
    assert "图 1 · 翻车点" in html_doc
    assert "data:image/png;base64,AAAA" in html_doc
    assert image_router.find_forbidden_image_labels(html_doc) == []
    # Every asset kind now expects the AI-first chain.
    for kind in ("cover", "diagram", "table", "code_card", "illustration", "scene", "comic"):
        assert image_router.expected_provider_order(kind, cfg) == ["codex", "minimax", "html"]


def test_comic_skill_wired_and_all_skill_directives_fit_minimax_budget() -> None:
    cfg = image_router.load_strategy_config()
    comic_template = image_router._skill_prompt_template("knowledge-comic", cfg)
    comic_refs = image_router._skill_references("knowledge-comic", cfg)
    assert comic_template
    assert comic_refs["files"]
    assert "four beats" in comic_refs["directives"]
    filled = image_router._apply_skill_template(comic_template, "test story")
    assert "test story" in filled
    for skill, prompt in (
        ("editorial-light-cover", "test cover"),
        ("article-illustrator-rules", "test illustration"),
        ("tech-diagram-card", "test diagram"),
        ("knowledge-comic", "test story"),
    ):
        template = image_router._skill_prompt_template(skill, cfg)
        refs = image_router._skill_references(skill, cfg)
        assert template, skill
        assert refs["files"], skill
        composed = image_router._compose_skill_prompt(
            template=template, prompt=prompt, directives=refs["directives"], limit=1450,
        )
        assert refs["directives"][:40] in composed, skill
        assert len(composed) <= 1450, skill


def test_skill_card_full_text_and_prompt_template_reach_ai_prompt() -> None:
    cfg = image_router.load_strategy_config()
    skill_id = image_router._skill_for_html_asset("cover", "article-illustrator-rules", cfg)
    assert skill_id == "editorial-light-cover"
    hint = image_router._load_skill_hint(skill_id, cfg)
    assert "AI 无字底图 Prompt 模板" in hint
    prompt_template = image_router._skill_prompt_template(skill_id, cfg)
    assert "no text" in prompt_template.lower()
    assert ("negative space" in prompt_template.lower() or "{{LAYOUT}}" in prompt_template or "{{STYLE}}" in prompt_template)
    filled = image_router._apply_skill_template(prompt_template, "Orca 值不值得装？")
    assert "Orca 值不值得装？" in filled
    assert "<主题视觉隐喻>" not in filled
    # Skill provenance is recorded for audit.
    assert image_router._skill_rel_path(skill_id, cfg) == "config/graphic/skills/editorial-light-cover.md"
    assert len(image_router._skill_sha256(skill_id, cfg) or "") == 64


def test_vendored_skill_references_are_injected_into_ai_prompt_and_match_manifest() -> None:
    cfg = image_router.load_strategy_config()
    refs = image_router._skill_references("editorial-light-cover", cfg)
    assert len(refs["files"]) >= 8
    assert all(len(f["sha256"]) == 64 for f in refs["files"])
    assert "Reference rules" in refs["directives"]
    assert refs["rules_file"] == "config/graphic/skills/references/compiled/cover-directives.md"
    template = image_router._skill_prompt_template("editorial-light-cover", cfg)
    composed = image_router._compose_skill_prompt(
        template=template, prompt="主题隐喻", directives=refs["directives"],
        extra="Keep left 40% clean for headline overlay.", limit=1450,
    )
    assert "Reference rules" in composed
    assert "主题隐喻" in composed
    assert len(composed) <= 1450
    # Real cover call shape: filled template + directives + canvas line stays in budget.
    real = image_router._compose_skill_prompt(
        template=template,
        prompt="一个人面对五条并行的机器臂工作台，其中一条机器臂被卷曲变长的 Token 账单缠住，桌上只留下一把钥匙",
        directives=refs["directives"],
        extra="Canvas target: 1800x766 (cover).",
        limit=1450,
    )
    assert refs["directives"][:40] in real
    assert len(real) <= 1450

    manifest_path = image_router.ROOT / "config/graphic/skills/references/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["files"]
    for item in manifest["files"]:
        path = image_router.ROOT / "config/graphic/skills/references" / item["local_path"]
        assert path.is_file(), item["local_path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]


def test_style_and_layout_override_are_substituted_recorded_and_validated(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path)
    out = tmp_path / "cover.png"
    seen: list[str] = []

    def _ok_codex(**kw):
        _write_fake_png(kw["out_path"], (kw["width"], kw["height"]))
        return {"ok": True, "dimensions": [kw["width"], kw["height"]], "billing": "test",
                "prompt_used": kw.get("skill_hint") or "", "reference_directives_applied": True}

    template = image_router._skill_prompt_template("editorial-light-cover", image_router.load_strategy_config(cfg))
    composed = image_router._compose_skill_prompt(
        template=template, prompt="主题", style_text="Visual style — X: STYLE_TOKEN",
        layout_text="Layout — Y: LAYOUT_TOKEN",
    )
    assert "STYLE_TOKEN" in composed and "LAYOUT_TOKEN" in composed
    assert "{{" not in composed

    receipt = image_router.generate_graphic_image(
        platform="wechat_article", asset_kind="cover", prompt="主题", out_path=out,
        config_path=cfg, style="bold-graphic", layout="split-left",
        runners={"codex": _ok_codex},
    )
    assert receipt["ok"] is True
    assert receipt["style"] == "bold-graphic"
    assert receipt["layout"] == "split-left"
    assert receipt["style_explicit"] is True and receipt["layout_explicit"] is True

    # Defaults come from asset_routing when no override is given.
    out2 = tmp_path / "diagram.png"
    diagram = image_router.generate_graphic_image(
        platform="zhihu", asset_kind="diagram", prompt="主题", out_path=out2,
        config_path=cfg, runners={"codex": _ok_codex},
    )
    assert diagram["style"] == "hand-drawn-edu"
    assert diagram["layout"] == "center-band"
    assert diagram["style_explicit"] is False

    # Unknown ids fail closed before any provider call.
    bad_style = image_router.generate_graphic_image(
        platform="wechat_article", asset_kind="cover", prompt="主题", out_path=out,
        config_path=cfg, style="does-not-exist", runners={"codex": _ok_codex},
    )
    assert bad_style["ok"] is False and bad_style["code"] == "UNKNOWN_STYLE"
    bad_layout = image_router.generate_graphic_image(
        platform="wechat_article", asset_kind="cover", prompt="主题", out_path=out,
        config_path=cfg, layout="does-not-exist", runners={"codex": _ok_codex},
    )
    assert bad_layout["ok"] is False and bad_layout["code"] == "UNKNOWN_LAYOUT"


def test_image_capability_is_shared_by_1024_and_future_intelligence() -> None:
    from contentops.platforms import account_profiles, graphic_brief

    cfg = image_router.load_strategy_config()
    accounts = ("x-superplay-1024", "x-superplay-future-intelligence")
    platforms = ("wechat_article", "zhihu", "csdn", "juejin", "toutiao", "weibo", "x")
    for platform in platforms:
        allowed = set(graphic_brief.allowed_accounts(platform) or [])
        for account in accounts:
            assert account in allowed, (platform, account, allowed)
    for account in accounts:
        assert account in account_profiles.PROFILE_KEYS, account
        dna = json.loads((image_router.ROOT / "config" / "accounts" / f"{account}.json").read_text(encoding="utf-8"))
        assert dna.get("slug") == account
        role = (dna.get("platform_roles") or {}).get("gzh") or {}
        assert role.get("status") in graphic_brief.ROLE_STATUSES
    # Image routing, skills, style/layout catalogs are global (not account-scoped):
    # every kind resolves to a skill card + default style + default layout for both accounts.
    for kind, row in cfg["asset_routing"].items():
        assert row["default_skill"] in cfg["skills"], kind
        assert row["default_style"] in cfg["style_catalog"], kind
        assert row["default_layout"] in cfg["layout_catalog"], kind
    for account in accounts:
        script = image_router.ROOT / "scripts" / "graphic_image.py"
        assert script.is_file()  # single CLI entry serves both accounts


def test_strategy_config_is_cached_until_the_file_changes(tmp_path: Path, monkeypatch) -> None:
    cfg = _copy_config(tmp_path)
    loads: list[int] = []
    original_load = image_router.yaml.load

    def counting_load(*args, **kwargs):
        loads.append(1)
        return original_load(*args, **kwargs)

    monkeypatch.setattr(image_router.yaml, "load", counting_load)

    first = image_router.load_strategy_config(cfg)
    second = image_router.load_strategy_config(cfg)
    assert len(loads) == 1, "an unchanged config must be parsed once, not on every call"
    assert first == second

    # A caller mutating its own copy must not poison the cached document.
    first["platforms"].clear()
    fresh = image_router.load_strategy_config(cfg)
    assert fresh["platforms"], "load_strategy_config must return an independent copy"

    # Saving an outcome rewrites the file and invalidates the cached parse.
    image_router.record_experiment_outcome(
        "codex-editorial-light-v1",
        status="TRIED_REJECTED",
        reason="cache invalidation test",
        config_path=cfg,
    )
    reloaded = image_router.load_strategy_config(cfg)
    assert reloaded["strategies"]["codex-editorial-light-v1"]["status"] == "TRIED_REJECTED"
    assert len(loads) == 2


def _install_fake_playwright(monkeypatch):
    import types
    from contentops.graphic import browser_runtime

    stats = {
        "launches": 0,
        "browser_closes": 0,
        "pw_enters": 0,
        "pw_exits": 0,
        "pages": [],
    }

    class _FakePage:
        def __init__(self, viewport):
            self.viewport = dict(viewport or {})
            self.html = ""
            self.closed = False
            stats["pages"].append(self)

        def set_content(self, html_doc: str, wait_until: str = "load"):
            self.html = html_doc

        def evaluate(self, _script: str):
            return []

        def screenshot(self, path: str):
            w = int(self.viewport.get("width") or 1600)
            h = int(self.viewport.get("height") or 900)
            _write_fake_png(Path(path), (w, h))

        def close(self):
            self.closed = True

    class _FakeBrowser:
        def new_page(self, viewport=None, device_scale_factor=1):
            return _FakePage(viewport)

        def close(self):
            stats["browser_closes"] += 1

    class _FakeSyncPlaywright:
        def __enter__(self):
            stats["pw_enters"] += 1
            return object()

        def __exit__(self, *_exc):
            stats["pw_exits"] += 1
            return False

    fake_pkg = types.ModuleType("playwright")
    fake_api = types.ModuleType("playwright.sync_api")
    fake_api.sync_playwright = lambda: _FakeSyncPlaywright()
    monkeypatch.setitem(sys.modules, "playwright", fake_pkg)
    monkeypatch.setitem(sys.modules, "playwright.sync_api", fake_api)

    def _fake_launch(_pw, headless: bool = True):
        assert headless is True
        stats["launches"] += 1
        return _FakeBrowser()

    monkeypatch.setattr(browser_runtime, "launch_chromium", _fake_launch)
    return stats


def test_ensure_inline_images_reuses_single_chromium_session_with_isolated_pages(
    tmp_path: Path, monkeypatch
) -> None:
    cfg = _copy_config(tmp_path)
    stats = _install_fake_playwright(monkeypatch)
    monkeypatch.setattr(
        image_router,
        "_run_codex_provider",
        lambda **_kw: {"ok": False, "code": "CODEX_OFFLINE", "detail": "test"},
    )
    monkeypatch.setattr(
        image_router,
        "_run_minimax_provider",
        lambda **_kw: {"ok": False, "code": "MINIMAX_OFFLINE", "detail": "test"},
    )

    md_text = (
        "![图1：系统架构流程](assets/fig1.png)\n\n"
        "![图2：能力对比表](assets/fig2.png)\n\n"
        "![图3：实操插图场景](assets/fig3.png)\n"
    )
    receipts = image_router.ensure_inline_images(
        "zhihu",
        project_dir=tmp_path,
        brief={"title": "多图测试", "digest": "单浏览器会话复用"},
        md_text=md_text,
        config_path=cfg,
    )
    assert len(receipts) == 3
    assert all(r["ok"] is True and r["provider_used"] == "html" for r in receipts)
    for name in ("fig1.png", "fig2.png", "fig3.png"):
        assert (tmp_path / "assets" / name).is_file()

    assert stats["launches"] == 1, f"expected 1 Chromium launch for 3 inline HTML images, got {stats}"
    assert stats["browser_closes"] == 1, f"expected 1 Chromium close on context exit, got {stats}"
    assert stats["pw_enters"] == 1 and stats["pw_exits"] == 1, stats
    assert len(stats["pages"]) == 3, stats
    assert all(page.closed is True for page in stats["pages"]), "every isolated page must be closed"
    assert len({id(page) for page in stats["pages"]}) == 3


def test_standalone_generate_and_lazy_html_render_session(tmp_path: Path, monkeypatch) -> None:
    cfg = _copy_config(tmp_path)
    stats = _install_fake_playwright(monkeypatch)
    monkeypatch.setattr(
        image_router,
        "_run_codex_provider",
        lambda **_kw: {"ok": False, "code": "CODEX_OFFLINE", "detail": "test"},
    )
    monkeypatch.setattr(
        image_router,
        "_run_minimax_provider",
        lambda **_kw: {"ok": False, "code": "MINIMAX_OFFLINE", "detail": "test"},
    )

    # Unused HtmlRenderSession must not boot Chromium at all (lazy init).
    with image_router.HtmlRenderSession():
        pass
    assert stats["launches"] == 0
    assert stats["browser_closes"] == 0

    # Standalone generate_graphic_image falls back cleanly to single-shot launch.
    out = tmp_path / "standalone.png"
    receipt = image_router.generate_graphic_image(
        platform="zhihu",
        asset_kind="diagram",
        prompt="Standalone diagram",
        title="独立调用",
        out_path=out,
        config_path=cfg,
    )
    assert receipt["ok"] is True
    assert receipt["provider_used"] == "html"
    assert out.is_file()
    assert stats["launches"] == 1
    assert stats["browser_closes"] == 1
    assert len(stats["pages"]) == 1
    assert stats["pages"][0].closed is True


def test_record_visual_review_reuses_verified_digest(tmp_path: Path, monkeypatch) -> None:
    cfg = _copy_config(tmp_path)
    out = tmp_path / "reviewed.png"

    def _fail(**_kw):
        return {"ok": False, "code": "OFFLINE", "detail": "test"}

    def _ok_html(**kw):
        _write_fake_png(kw["out_path"], (kw["width"], kw["height"]))
        return {"ok": True, "dimensions": [kw["width"], kw["height"]], "billing": "local_zero_cost"}

    image_router.generate_graphic_image(
        platform="zhihu",
        asset_kind="diagram",
        prompt="Diagram",
        out_path=out,
        config_path=cfg,
        runners={"codex": _fail, "minimax": _fail, "html": _ok_html},
    )

    sha_calls: list[Path] = []
    orig_sha = image_router._sha256

    def counting_sha(path: Path) -> str:
        sha_calls.append(Path(path).resolve())
        return orig_sha(path)

    monkeypatch.setattr(image_router, "_sha256", counting_sha)
    rec = image_router.record_visual_review(out, reviewer="Owner", opinion="Looks crisp", status="APPROVED")
    assert rec["status"] == "APPROVED"
    assert len(sha_calls) == 1, f"expected 1 _sha256 call in record_visual_review, got {len(sha_calls)}"
