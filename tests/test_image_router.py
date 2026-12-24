"""Tests for unified 3-tier image fallback routing & experiment ledger."""

from __future__ import annotations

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


def test_diagram_defaults_to_html_directly(tmp_path: Path) -> None:
    cfg = _copy_config(tmp_path)
    out = tmp_path / "arch.png"
    called: list[str] = []

    def _ok_html(**kw):
        called.append("html")
        _write_fake_png(kw["out_path"], (kw["width"], kw["height"]))
        return {"ok": True, "dimensions": [kw["width"], kw["height"]], "billing": "local_zero_cost"}

    def _unexpected(**_kw):
        raise AssertionError("diagrams must not hit AI image generators in auto mode")

    receipt = image_router.generate_graphic_image(
        platform="csdn",
        asset_kind="diagram",
        prompt="StateGraph with GovernedChatOpenAI",
        out_path=out,
        config_path=cfg,
        runners={"codex": _unexpected, "minimax": _unexpected, "html": _ok_html},
    )
    assert called == ["html"]
    assert receipt["provider_used"] == "html"
    assert receipt["fallback_triggered"] is False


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

    image_router.generate_graphic_image(
        platform="zhihu",
        asset_kind="cover",
        prompt="Clean cover",
        out_path=out,
        config_path=cfg,
        mode="html",
        runners={"html": _ok_html},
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
