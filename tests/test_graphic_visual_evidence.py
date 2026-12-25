"""Offline main-copy/visual-evidence contracts, no provider or platform calls."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from contentops.graphic import visual_evidence, image_router
from contentops.platforms import graphic_brief
from contentops.workflow import copy_review
import graphic_daily


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def raster(project, name, color):
    p = project / "assets" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    canvas = Image.new("RGB", (1600, 900), "white")
    ImageDraw.Draw(canvas).rectangle((60, 60, 850, 420), fill=color)
    canvas.save(p)
    return p


def rights(project, identifier, *, synthetic):
    record = {"schema": "contentops.media-rights-review/v1",
              "license_id": "OWNED-GENERATED-LOCAL" if synthetic else "OWNED-BY-OPERATOR",
              "source_url": "repo://fixture", "reviewed_by": "SyntheticFixture",
              "reviewed_at": "2026-12-01", "attribution": "", "synthetic": synthetic}
    p = project / (identifier + "-rights.json")
    p.write_text(json.dumps(record), encoding="utf-8")
    return {**record, "schema": "contentops.media-rights/v1",
            "review_evidence": p.name, "review_evidence_sha256": sha(p)}


def signed_asset(project, path, *, role, origin, alt, synthetic=False):
    result = subprocess.run([sys.executable, str(ROOT / "scripts/graphic_image.py"), "review",
                             "--image", str(path), "--reviewer", "SyntheticFixture",
                             "--opinion", "Offline test pixels, not real owner evidence", "--confirm"],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return {"asset_id": path.stem, "path": path.relative_to(project).as_posix(), "role": role,
            "origin": origin, "alt": alt, "sha256": sha(path), "aigc": False,
            "rights": rights(project, path.stem, synthetic=synthetic)}


@pytest.fixture
def graphic(tmp_path):
    cover = raster(tmp_path, "cover-16x9.png", "navy")
    diagram = raster(tmp_path, "logic.png", "teal")
    doc = {"schema": graphic_brief.DELIVERY_BRIEF_SCHEMA, "platform": "csdn",
           "account_slug": "x-superplay-future-intelligence", "content_id": "fixture-visual-01",
           "title": "Agent tool recovery", "article_path": "article.md", "visual_evidence_required": True,
           "cover": "assets/cover-16x9.png", "images": []}
    doc["cover_evidence"] = signed_asset(tmp_path, cover, role="cover", origin="deterministic_raster",
                                         alt="Recovery mechanism", synthetic=True)
    row = signed_asset(tmp_path, diagram, role="diagram", origin="deterministic_raster", alt="Flow of retry",
                       synthetic=True)
    row["placement_anchor"] = "The confirmed result is independent from the next retry."
    doc["images"] = [row]
    article = tmp_path / "article.md"
    article.write_text("The confirmed result is independent from the next retry.\n\n![Flow of retry](assets/logic.png)\n\n"
                       "Literal example: `![example](not-a-file.png)`.\n", encoding="utf-8")
    (tmp_path / "brief.json").write_text(json.dumps(doc), encoding="utf-8")
    return tmp_path, doc, article, diagram


def check(project, doc):
    return graphic_brief.image_review_evidence(project, doc, root=ROOT)


def test_actual_human_review_and_inline_count(graphic):
    project, doc, article, diagram = graphic
    result = check(project, doc)
    assert result["ok"], result
    assert result["inline_images"] == 1
    assert {v["where"] for v in result["images"]} == {"cover", "inline"}
    report = graphic_daily.target_shape(project, {"platform": "csdn"}, doc, require_assets=True)
    assert report["inline_images"] == 1
    article.write_text("Only a declaration without its corresponding image.\n", encoding="utf-8")
    result = check(project, doc)
    assert "VISUAL_UNUSED_DECLARED_ASSET" in result["blockers"]
    assert result["inline_images"] == 0


def test_nested_math_alt_is_a_real_visible_asset_not_a_literal(graphic):
    project, doc, article, diagram = graphic
    alt = "Q=[1,2], K=[[1,0],[0,1]]"
    doc["images"][0]["alt"] = alt
    article.write_text("The confirmed result is independent from the next retry.\n\n"
                       f"![{alt}](assets/logic.png)\n\n"
                       "`![literal [a,b]](not-a-file.png)`", encoding="utf-8")
    result = check(project, doc)
    assert result["ok"], result
    assert result["inline_images"] == 1
    assert graphic_daily.target_shape(project, {"platform": "csdn"}, doc)["inline_images"] == 1
    article.write_text(article.read_text().replace("assets/logic.png", "assets/missing.png"), encoding="utf-8")
    result = check(project, doc)
    assert not result["ok"], result
    assert any("VISUAL" in b for b in result["blockers"]), result


def test_proof_role_requires_matching_actual_source_and_is_not_generated(graphic):
    project, doc, article, diagram = graphic
    doc["images"][0]["role"] = "evidence"
    result = check(project, doc)
    assert "VISUAL_GENERATED_IS_NOT_EVIDENCE" in result["blockers"]
    assert "VISUAL_CLAIM_SOURCE_UNBOUND" in result["blockers"]
    doc["images"][0].update(origin="real_capture", rights=rights(project, "proof", synthetic=False),
                            claim_ref="C1", source_ref="https://example.org/fixture-source")
    doc["images"][0]["aigc"] = False
    evidence = project / "00_preresearch" / "evidence-list.json"
    evidence.parent.mkdir()
    evidence.write_text(json.dumps({"items": [{"title": "Fixture source", "url": "https://example.org/fixture-source",
                                               "kind": "primary", "note": "Fixture only"}]}), encoding="utf-8")
    assert check(project, doc)["ok"]
    doc["images"][0]["source_ref"] = "https://example.org/wrong"
    assert "VISUAL_CLAIM_SOURCE_UNBOUND" in check(project, doc)["blockers"]


def test_wrong_placement_and_wrong_cover_fail(graphic):
    project, doc, article, diagram = graphic
    article.write_text("![Flow of retry](assets/logic.png)\n\nThe confirmed result is independent from the next retry.",
                       encoding="utf-8")
    assert "VISUAL_PLACEMENT_ANCHOR_MISSING" in check(project, doc)["blockers"]
    other = raster(project, "not-the-review.png", "orange")
    result = graphic_brief.image_review_evidence(project, doc, root=ROOT, actual_cover=other)
    assert "VISUAL_COVER_SELECTION_CHANGED" in result["blockers"]


def test_image_and_rights_byte_change_invalidates_copy_approval(graphic):
    project, doc, article, diagram = graphic
    copy_review.decide_delivery(project, status_value="APPROVED", reviewer="Fixture",
                                opinion="Offline fixture", reviewed_at="2026-12-24T00:00:00Z")
    assert copy_review.delivery_review_status(project)["ok"]
    original = diagram.read_bytes()
    Image.new("RGB", (1600, 900), "red").save(diagram)
    assert "VISUAL_BYTES_CHANGED" in check(project, doc)["blockers"]
    assert not copy_review.delivery_review_status(project)["ok"]
    diagram.write_bytes(original)
    assert copy_review.delivery_review_status(project)["ok"]
    r = project / doc["images"][0]["rights"]["review_evidence"]
    r.write_text(r.read_text(encoding="utf-8") + "   ", encoding="utf-8")
    assert "VISUAL_RIGHTS_VERSION_CHANGED" in check(project, doc)["blockers"]
    assert not copy_review.delivery_review_status(project)["ok"]


@pytest.mark.parametrize("markup", ["![Flow of retry](https://example.org/img.png)",
                                    "![Flow of retry][m]\n\n[m]: assets/logic.png",
                                    '<img src="assets/logic.png" alt="Flow of retry">'])
def test_unknown_or_unsupported_rendering_does_not_get_preview_pass(graphic, markup):
    project, doc, article, diagram = graphic
    article.write_text(doc["images"][0]["placement_anchor"] + "\n\n" + markup, encoding="utf-8")
    assert not check(project, doc)["ok"]


def test_deleted_generation_receipt_is_not_imported_proof(graphic):
    project, doc, article, diagram = graphic
    doc["images"][0]["origin"] = "image_router"
    assert "VISUAL_GENERATION_RECEIPT_REQUIRED" in check(project, doc)["blockers"]


def test_new_plain_text_x_does_not_force_decoration(tmp_path):
    doc = {"platform": "x", "visual_evidence_required": True, "post_format": "text",
           "post_copy": {"parts": ["One verified conclusion."]}}
    assert check(tmp_path, doc)["status"] == "NO_VISUALS"


def test_current_daily_template_cannot_omit_visual_contract():
    assert "visual_evidence" in graphic_daily.template("2026-12-25")["required_gates"]


def test_rendition_receipt_is_version_bound(graphic):
    project, doc, article, diagram = graphic
    preview = project / "deliveries" / "preview.html"
    preview.parent.mkdir()
    preview.write_text("<p>Actual fixture preview</p>", encoding="utf-8")
    p = project / "sync.md"
    p.write_text(article.read_text(encoding="utf-8"), encoding="utf-8")
    receipt = {"schema":"contentops.csdn-deliver/v1", "platform":"csdn", "account_slug":doc["account_slug"],
               "content_id":doc["content_id"], "status":"DRY_RUN_READY", "published":False,
               "sync_markdown":"project://sync.md", "preview_html":"project://deliveries/preview.html"}
    receipt = graphic_brief.sanitize_receipt(receipt, project)
    assert receipt.get("visual_binding"), receipt
    row = {"platform":"csdn", "account":doc["account_slug"], "content_id":doc["content_id"]}
    assert visual_evidence.current_receipt_kind(project, doc, receipt, row) == "LOCAL_PREVIEW"
    preview.write_text("<p>Stale or replaced preview.</p>", encoding="utf-8")
    assert visual_evidence.current_receipt_kind(project, doc, receipt, row) is None

def test_actual_native_csdn_cli_binds_reviewed_local_rendition(graphic):
    from test_unified_graphic_gates import _seed_research
    project, doc, article, diagram = graphic
    _seed_research(project, approve=True)
    doc.update(title="三层 Agent 工具调用失败后如何恢复", digest="离线恢复机制示例，非真实发布。", category="人工智能",
               tags=["Agent", "Python"], creator_grill_required=True, upstream_review_required=True)
    article.write_text("## 状态与失败恢复\n\n" + doc["images"][0]["placement_anchor"] +
                       "\n\n![Flow of retry](assets/logic.png)\n\n" +
                       "## 回执、未知状态与人工重放\n\n这是合成技术测试素材，以下仅用于验证渲染字段和恢复路径，不代表真实业务结果。\n\n" +
                       "状态不隐式提交，先判断回执再尝试恢复。\n\n" * 34 +
                       "~~~python\nprint('fixture')\n~~~\n", encoding="utf-8")
    (project / "brief.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    copy_review.decide_delivery(project, status_value="APPROVED", reviewer="SyntheticFixture",
                                opinion="Fixture rendering fields only", reviewed_at="2026-12-24T02:00:00Z")
    cmd = [sys.executable, str(ROOT / "scripts/csdn_deliver.py"), "--project", str(project), "--require-upstream-review"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr
    receipt = json.loads((project / "csdn-delivery-receipt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "DRY_RUN_READY" and receipt["published"] is False
    row = {"platform":"csdn", "account":doc["account_slug"], "content_id":doc["content_id"]}
    assert visual_evidence.current_receipt_kind(project, doc, receipt, row) == "LOCAL_PREVIEW"
    changed = project / "assets" / "logic.png"
    Image.new("RGB", (1600, 900), "purple").save(changed)
    assert visual_evidence.current_receipt_kind(project, doc, receipt, row) is None
    blocked = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    assert blocked.returncode != 0
    assert "VISUAL_BYTES_CHANGED" in blocked.stdout or "VISUAL_BYTES_CHANGED" in blocked.stderr
