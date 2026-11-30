#!/usr/bin/env python3
"""P3 regression tests: 3-tier reference routing, 6-gate MotionClone pack importer, and motion-pack HyperFrames player.

All tests are hermetic and use synthetic fixtures so they pass cleanly on CI without
accessing external disks, Chrome, or network providers.
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
for cand in (ROOT / "src", ROOT / "scripts"):
    if str(cand) not in sys.path:
        sys.path.insert(0, str(cand))

import import_motionclone_pack as imp  # noqa: E402
import make_content  # noqa: E402
import production_gates as gates  # noqa: E402
import render_hyperframes as rh  # noqa: E402
from contentops.media.motion_pack import (  # noqa: E402
    MotionPackError,
    assert_pack_css_safe,
    expand_pack_for_beat,
    load_motion_pack,
    pack_supports_beat_type,
)
from contentops.media.scene_engine import BeatSpec, HyperFramesEngine  # noqa: E402
from contentops.routing.brief import resolve_reference_routing  # noqa: E402


def _write_synthetic_project_json(
    dest_dir: Path,
    *,
    width: int = 1280,
    height: int = 566,
    duration: float = 6.0,
    include_text: bool = True,
    include_forbidden: bool = True,
    layer_count_override: int = 0,
) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    layers = [
        {
            "id": "s0___background",
            "parent": "",
            "kind": "rect",
            "text": "",
            "path": "",
            "style": {"background": "#101923"},
            "start": 0.0,
            "end": duration,
            "frames": [{"t": 0.0, "x": 0.0, "y": 0.0, "w": float(width), "h": float(height), "opacity": 1.0, "rotation": 0.0, "reveal": 1.0}],
        },
        {
            "id": "s0_groupCard",
            "parent": "",
            "kind": "group",
            "text": "",
            "path": "",
            "style": {},
            "start": 0.0,
            "end": duration,
            "frames": [
                {"t": 0.0, "x": 120.0, "y": 80.0, "w": 600.0, "h": 300.0, "opacity": 0.0, "rotation": 12.0 if include_forbidden else 0.0, "reveal": 1.0},
                {"t": 0.6, "x": 120.0, "y": 80.0, "w": 600.0, "h": 300.0, "opacity": 1.0, "rotation": 0.0, "reveal": 1.0},
            ],
        },
        {
            "id": "s0_cardRect",
            "parent": "s0_groupCard",
            "kind": "rect",
            "text": "",
            "path": "",
            "style": (
                {
                    "background": "linear-gradient(135deg,#1d2e3d,#14202b)",
                    "boxShadow": "0px 8px 18px #00000055",
                    "filter": "blur(4px)",
                    "borderRadius": "16px",
                }
                if include_forbidden
                else {"background": "#1d2e3d", "borderRadius": "16px"}
            ),
            "start": 0.0,
            "end": duration,
            "frames": [{"t": 0.0, "x": 0.0, "y": 0.0, "w": 600.0, "h": 300.0, "opacity": 1.0, "rotation": 0.0, "reveal": 1.0}],
        },
        {
            "id": "s0_accentBar",
            "parent": "s0_groupCard",
            "kind": "path",
            "text": "",
            "path": "M 0 50 L 100 50",
            "style": {"stroke": "#16D4C2", "strokeWidth": "4px", "fill": "none"},
            "start": 1.2,
            "end": duration,
            "frames": [{"t": 1.2, "x": 30.0, "y": 220.0, "w": 540.0, "h": 20.0, "opacity": 1.0, "rotation": 0.0, "reveal": 1.0}],
        },
    ]
    if include_text:
        layers.append({
            "id": "s0_title",
            "parent": "s0_groupCard",
            "kind": "text",
            "text": "Source Metric 99%",
            "path": "",
            "style": {
                "fontFamily": "Arial",
                "fontSize": "42px",
                "fontWeight": "700",
                "lineHeight": "50px",
                "color": "#F4F6FA",
                **({"textShadow": "0 2px 6px #000000"} if include_forbidden else {}),
            },
            "start": 0.2,
            "end": duration,
            "frames": [{"t": 0.2, "x": 30.0, "y": 40.0, "w": 520.0, "h": 60.0, "opacity": 1.0, "rotation": 0.0, "reveal": 1.0}],
        })
        layers.append({
            "id": "s0_monoCode",
            "parent": "s0_groupCard",
            "kind": "text",
            "text": "token=v1",
            "path": "",
            "style": {"fontFamily": "Consolas", "fontSize": "24px", "lineHeight": "32px", "color": "#8EA0AE"},
            "start": 2.4,
            "end": duration,
            "frames": [{"t": 2.4, "x": 30.0, "y": 130.0, "w": 400.0, "h": 40.0, "opacity": 1.0, "rotation": 0.0, "reveal": 1.0}],
        })

    for extra_i in range(max(0, layer_count_override - len(layers))):
        layers.append({
            "id": f"s0_extra_{extra_i}",
            "parent": "",
            "kind": "rect",
            "text": "",
            "path": "",
            "style": {"background": "#233442"},
            "start": 0.0,
            "end": duration,
            "frames": [{"t": 0.0, "x": 10.0, "y": 10.0, "w": 40.0, "h": 40.0, "opacity": 1.0, "rotation": 0.0, "reveal": 1.0}],
        })

    doc = {
        "title": "Synthetic rebuild",
        "background": "#101923",
        "width": width,
        "height": height,
        "duration": duration,
        "notes": [],
        "layers": layers,
    }
    p = dest_dir / "project.json"
    p.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    (dest_dir / "index.html").write_text(
        f'<div id="root" data-composition-id="rebuilt" data-width="{width}" data-height="{height}"></div>',
        encoding="utf-8",
    )
    return dest_dir


class P3MotionClonePackTests(unittest.TestCase):
    def test_six_gate_importer_sanitizes_maps_palette_and_preserves_group_relative_coords(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = _write_synthetic_project_json(root / "src_rebuild", width=1280, height=566, duration=6.0, include_text=True, include_forbidden=True)
            packs_root = root / "packs"
            res = imp.import_motionclone_pack(
                source_dir=src,
                account_slug="x-superplay-1024",
                pack_id="synth-pack",
                beat_type="HOOK_FULL",
                packs_root=packs_root,
            )
            self.assertTrue(res["ok"])
            rep = res["sanitization_report"]
            self.assertEqual(rep["background_layers_stripped"], 1)
            self.assertEqual(rep["gradients_downgraded"], 1)
            self.assertEqual(rep["box_shadows_downgraded"], 1)
            self.assertEqual(rep["text_shadows_stripped"], 1)
            self.assertEqual(rep["filters_stripped"], 1)
            self.assertEqual(rep["rotations_zeroed"], 1)
            self.assertEqual(rep["fonts_mapped"], 2)
            self.assertEqual(rep["slots_extracted"], 2)
            self.assertEqual(rep["forbidden_css_hits_remaining"], 0)

            pack_doc, manifest = load_motion_pack("synth-pack", packs_root=packs_root)
            self.assertEqual(manifest["source_type"], "motionclone_sanitized_pack")
            self.assertTrue(manifest["generated"])
            self.assertFalse(manifest["evidence_capable"])
            self.assertEqual(manifest["use"], "VISUAL_SUPPORT")

            # Verify group child coordinates did NOT receive canvas offset_x/offset_y
            layers_by_id = {l["id"]: l for l in pack_doc["layers"]}
            grp_f0 = layers_by_id["s0_groupCard"]["frames"][0]
            child_f0 = layers_by_id["s0_cardRect"]["frames"][0]
            scale = manifest["safe_zone_transform"]["scale"]
            self.assertAlmostEqual(scale, 904.0 / 1280.0, places=4)
            self.assertGreaterEqual(grp_f0["x"], 56.0)
            self.assertGreaterEqual(grp_f0["y"], 120.0)
            self.assertAlmostEqual(child_f0["x"], 0.0, places=2)
            self.assertAlmostEqual(child_f0["y"], 0.0, places=2)
            self.assertEqual(layers_by_id["s0_title"]["text"], "{{slot.text_01}}")
            self.assertEqual(layers_by_id["s0_monoCode"]["style"]["fontFamily"], '"ContentOpsMono", "Consolas", monospace')

    def test_gate1_blocks_pseudo_rebuild_and_complex_module_without_flag(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # 1. Video tag pseudo-rebuild rejected
            bad_video = _write_synthetic_project_json(root / "bad_video")
            (bad_video / "index.html").write_text('<video src="source.mp4"></video>', encoding="utf-8")
            with self.assertRaises(imp.ImportGateError):
                imp.import_motionclone_pack(
                    source_dir=bad_video, account_slug="x-superplay-1024",
                    pack_id="bad-vid", beat_type="HOOK_FULL", packs_root=root / "packs",
                )

            # 2. Large raster (>12% area) rejected
            bad_img = _write_synthetic_project_json(root / "bad_img", width=400, height=400)
            (bad_img / "assets").mkdir(exist_ok=True)
            Image.new("RGB", (300, 300), (255, 0, 0)).save(bad_img / "assets" / "plate.png")
            with self.assertRaises(imp.ImportGateError):
                imp.import_motionclone_pack(
                    source_dir=bad_img, account_slug="x-superplay-1024",
                    pack_id="bad-img", beat_type="HOOK_FULL", packs_root=root / "packs",
                )

            # 3. Over-duration / over-layer micro-module blocked unless --allow-complex
            too_big = _write_synthetic_project_json(root / "too_big", duration=20.0, layer_count_override=130)
            with self.assertRaises(imp.ImportGateError) as ctx:
                imp.import_motionclone_pack(
                    source_dir=too_big, account_slug="x-superplay-1024",
                    pack_id="too-big", beat_type="HOOK_FULL", packs_root=root / "packs",
                )
            self.assertIn("--allow-complex", str(ctx.exception))

            ok = imp.import_motionclone_pack(
                source_dir=too_big, account_slug="x-superplay-1024",
                pack_id="too-big", beat_type="HOOK_FULL", allow_complex=True, packs_root=root / "packs",
            )
            self.assertTrue(ok["ok"])

    def test_zero_text_vector_pack_and_dynamic_word_timestamp_retiming(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = _write_synthetic_project_json(root / "vec_src", width=670, height=740, duration=7.0, include_text=False, include_forbidden=False)
            packs_root = root / "packs"
            res = imp.import_motionclone_pack(
                source_dir=src,
                account_slug="x-superplay-future-intelligence",
                pack_id="vec-pack",
                beat_type="CONCEPT_CARD",
                packs_root=packs_root,
            )
            self.assertEqual(res["slots_count"], 0)
            pack_doc, manifest = load_motion_pack("vec-pack", packs_root=packs_root)
            self.assertTrue(pack_supports_beat_type(manifest, "INSIGHT_CARDS"))

            wt_5s = {
                "words": [
                    {"word": "开场", "start_ms": 0, "end_ms": 500},
                    {"word": "核心", "start_ms": 1400, "end_ms": 2000},
                    {"word": "结尾。", "start_ms": 4200, "end_ms": 4900},
                ]
            }
            wt_8s = {
                "words": [
                    {"word": "开场", "start_ms": 0, "end_ms": 500},
                    {"word": "核心", "start_ms": 3100, "end_ms": 3800},
                    {"word": "结尾。", "start_ms": 7600, "end_ms": 8400},
                ]
            }
            pal = {"base": "#E9EDEF", "surface": "#F9FBFA", "ink": "#18181B", "muted": "#65747A", "accent": "#157F8B", "problem": "#BD5149"}
            exp_5s = expand_pack_for_beat(
                pack_doc=pack_doc, manifest=manifest, beat_start_ms=0, beat_end_ms=5000,
                palette=pal, beat_slots={"anchor_keywords": {"kw_02": "核心"}},
                words=wt_5s["words"], align_keyword_fn=rh.align_keyword_ms,
            )
            exp_8s = expand_pack_for_beat(
                pack_doc=pack_doc, manifest=manifest, beat_start_ms=0, beat_end_ms=8500,
                palette=pal, beat_slots={"anchor_keywords": {"kw_02": "核心"}},
                words=wt_8s["words"], align_keyword_fn=rh.align_keyword_ms,
            )
            self.assertEqual(exp_5s["beat_end_s"], 5.0)
            self.assertEqual(exp_8s["beat_end_s"], 8.5)
            self.assertAlmostEqual(exp_5s["anchors_s"][1]["abs_s"], 1.4, places=2)
            self.assertAlmostEqual(exp_8s["anchors_s"][1]["abs_s"], 3.1, places=2)

    def test_three_tier_override_resolution_for_both_accounts(self) -> None:
        for slug, alias in (("x-superplay-1024", "explorer"), ("x-superplay-future-intelligence", "thinktank")):
            with tempfile.TemporaryDirectory() as td:
                proj = Path(td) / "projects" / f"p3-{slug}"
                for folder in ("receipts", "sources", "script", "00_brief", "00_preresearch", "final"):
                    (proj / folder).mkdir(parents=True, exist_ok=True)
                (proj / "project.yaml").write_text(f"id: p3-{slug}\naccount_slug: {slug}\n", encoding="utf-8")
                (proj / "sources" / "assets.json").write_text(
                    json.dumps({"assets": [{"id": "a1", "sha256": "a" * 64, "type": "REAL_DOCUMENT", "repo_path": "docs/RUNBOOK.md"}]}),
                    encoding="utf-8",
                )
                (proj / "sources" / "source-refs.json").write_text(json.dumps({"schema": "contentops.m5-source-refs/v1", "refs": []}), encoding="utf-8")
                (proj / "script" / "claims.json").write_text(json.dumps({"schema": "contentops.claim-ledger/v1", "claims": []}), encoding="utf-8")
                (proj / "script" / "script.json").write_text(
                    json.dumps({"lines": [{"id": "b1", "narration": "实测双引擎路由生效。", "caption": "双引擎路由", "asset_id": "a1"}]}),
                    encoding="utf-8",
                )
                (proj / "00_brief" / "evidence-pack.json").write_text(
                    json.dumps({"items": [{"evidence_id": "E-1", "url": "https://example.org", "sha256": "b" * 64, "excerpt": "ok"}]}),
                    encoding="utf-8",
                )

                # Tier 3: Account DNA default (no brief overrides, no CLI flags)
                brief_path = proj / "00_brief" / "brief.json"
                brief_path.write_text(json.dumps({
                    "core_thesis": "实测结论优先于猜测",
                    "target_pain": "音画不同步",
                    "real_evidence": ["metric_a=1.2s", "metric_b=0.9s"],
                    "local_assets": ["docs/RUNBOOK.md"],
                }), encoding="utf-8")
                r_dna = resolve_reference_routing(proj, account_slug=slug, root=ROOT)
                self.assertEqual(r_dna["reference_source_tier"], "account_dna")
                self.assertEqual(r_dna["style_preset_tier"], "account_dna")
                self.assertEqual(r_dna["template_pack_tier"], "account_dna")

                # Tier 2: brief.json overrides account DNA
                brief_path.write_text(json.dumps({
                    "core_thesis": "实测结论优先于猜测",
                    "target_pain": "音画不同步",
                    "real_evidence": ["metric_a=1.2s", "metric_b=0.9s"],
                    "local_assets": ["docs/RUNBOOK.md"],
                    "reference_video": "references/custom-brief.mp4",
                    "style_preset": "presets/styles/p1b-dual-engine.json",
                    "template_pack": "xsp-fi-doc-chunks",
                }), encoding="utf-8")
                r_brief = resolve_reference_routing(proj, account_slug=slug, root=ROOT)
                self.assertEqual(r_brief["reference_source"], "references/custom-brief.mp4")
                self.assertEqual(r_brief["reference_source_tier"], "brief")
                self.assertEqual(r_brief["style_preset"], "presets/styles/p1b-dual-engine.json")
                self.assertEqual(r_brief["style_preset_tier"], "brief")
                self.assertEqual(r_brief["template_pack"], "xsp-fi-doc-chunks")
                self.assertEqual(r_brief["template_pack_tier"], "brief")

                # Tier 1: CLI overrides brief.json and writes receipts/style-plan.json
                with mock.patch.object(gates, "_env_has", return_value=True), \
                     mock.patch.object(gates, "_copy_review_state", return_value={"ok": True, "state": "APPROVED", "detail": "ok"}), \
                     mock.patch.object(gates, "_preresearch_state", return_value={"ok": True, "state": "APPROVED", "detail": "ok", "remedy": ""}):
                    gates.write_intent(
                        proj, account=alias, asset_policy="supplement",
                        avatar_intro="no", avatar_outro="no", avatar_quota_budget=None,
                        narration="minimax_native", motion_backend="hyperframes",
                        reviewer="Tester", opinion="verify 3-tier", root=ROOT,
                    )
                    gates.apply_project_config(proj, gates.load_intent(proj))
                    buf = io.StringIO()
                    with redirect_stdout(buf):
                        rc = make_content.cmd_run(SimpleNamespace(
                            project=str(proj),
                            mode="STRICT",
                            dry_run=True,
                            style_preset=f"presets/styles/{slug}.json",
                            reference_video="references/cli-override.mp4",
                            template_pack="xsp-fi-two-column",
                            brief="",
                            with_cards=False,
                        ))
                    self.assertEqual(rc, 0, buf.getvalue())
                    sp = json.loads((proj / "receipts" / "style-plan.json").read_text(encoding="utf-8"))
                    self.assertEqual(sp["reference_source"], "references/cli-override.mp4")
                    self.assertEqual(sp["reference_source_tier"], "cli")
                    self.assertEqual(sp["style_preset_tier"], "cli")
                    self.assertEqual(sp["template_pack"], "xsp-fi-two-column")
                    self.assertEqual(sp["template_pack_tier"], "cli")

    def test_motion_pack_template_passes_css_guard_and_engine_fallback(self) -> None:
        tpl_html = (ROOT / "templates" / "video" / "motion-pack" / "index.html").read_text(encoding="utf-8")
        rh.validate_composition_html(tpl_html)

        # Shipped packs pass validation & CSS checks
        for pack_id in ("xsp-fi-two-column", "xsp-1024-vertical-capability", "xsp-fi-doc-chunks"):
            p_doc, p_man = load_motion_pack(pack_id)
            assert_pack_css_safe(p_doc)
            self.assertEqual(p_man["use"], "VISUAL_SUPPORT")
            self.assertFalse(p_man["evidence_capable"])

        # HyperFramesEngine picks motion-pack when beat_type matches, and falls back when uncovered
        eng = HyperFramesEngine()
        dt = json.loads((ROOT / "config" / "design_tokens.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            clip_hit = eng.render_beat(
                BeatSpec("b-hit", 0, 5000, 5000, "CONCEPT_CARD", payload={"headline": "图解测试"}),
                dt, work_dir=root / "w1", out_path=root / "o1.mp4",
                context={"account_slug": "x-superplay-future-intelligence", "template_pack": "xsp-fi-two-column", "skip_render": True},
            )
            self.assertEqual(clip_hit.metadata["template"], "motion-pack")
            self.assertEqual(clip_hit.metadata["template_pack"], "xsp-fi-two-column")

            clip_miss = eng.render_beat(
                BeatSpec("b-miss", 0, 4000, 4000, "PIP_OVERLAY", payload={"headline": "标准组件回退"}),
                dt, work_dir=root / "w2", out_path=root / "o2.mp4",
                context={"account_slug": "x-superplay-future-intelligence", "template_pack": "xsp-fi-two-column", "skip_render": True},
            )
            self.assertEqual(clip_miss.metadata["template"], "tech-demo-pip")
            self.assertNotIn("template_pack", clip_miss.metadata)

    def test_evidence_boundary_rejects_forged_evidence_capable_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = _write_synthetic_project_json(root / "src", include_text=False, include_forbidden=False)
            packs_root = root / "packs"
            imp.import_motionclone_pack(
                source_dir=src, account_slug="x-superplay-1024",
                pack_id="forged-test", beat_type="HOOK_FULL", packs_root=packs_root,
            )
            man_path = packs_root / "forged-test" / "pack_manifest.json"
            man = json.loads(man_path.read_text(encoding="utf-8"))
            man["evidence_capable"] = True
            man_path.write_text(json.dumps(man), encoding="utf-8")
            with self.assertRaises(MotionPackError):
                load_motion_pack("forged-test", packs_root=packs_root)

    def test_motion_pack_does_not_duplicate_headline_or_fallback_to_sample_text(self) -> None:
        from contentops.media.motion_pack import expand_pack_for_beat

        manifest = {
            "source_fps": 30,
            "total_frames": 90,
            "slots": [
                {"slot_id": "text_01", "role_guess": "headline"},
                {"slot_id": "text_02", "role_guess": "headline"},
            ],
            "phases": {"intro_end_frame": 18, "outro_start_frame": 72},
        }
        pack_doc = {
            "fps": 30,
            "duration_frames": 90,
            "layers": [
                {
                    "id": "l_head1",
                    "type": "text",
                    "text": "{{slot.text_01}}",
                    "role_guess": "headline",
                    "original_text": "样本旧标题残留",
                    "frames": [{"f": 0, "x": 100, "y": 100, "opacity": 0.15}],
                },
                {
                    "id": "l_head2",
                    "type": "text",
                    "text": "{{slot.text_02}}",
                    "role_guess": "headline",
                    "original_text": "起草内容 -> 检查规则 -> 生成结果",
                    "frames": [{"f": 0, "x": 100, "y": 240, "opacity": 1.0}],
                },
            ],
        }
        expanded = expand_pack_for_beat(
            pack_doc=pack_doc,
            manifest=manifest,
            beat_start_ms=0,
            beat_end_ms=3000,
            palette={"base": "#0E1117", "ink": "#F4F6FA", "accent": "#22D3EE"},
            beat_slots={"headline": "新项目真实标题"},
        )
        by_id = {layer["id"]: layer for layer in expanded["layers"]}
        self.assertEqual(by_id["l_head1"]["text"], "新项目真实标题")
        self.assertNotIn("l_head2", by_id)


if __name__ == "__main__":
    unittest.main()
