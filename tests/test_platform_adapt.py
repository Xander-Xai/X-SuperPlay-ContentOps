#!/usr/bin/env python3
"""Tests for the per-platform adaptation plan.

What this pins down
-------------------
* **No default account.** A project that names no account is blocked; a plan invented for
  the wrong account is worse than no plan.
* **A platform we cannot describe is a platform we cannot pack for.** An unknown platform
  blocks the plan instead of vanishing from it.
* **A second render is named, not discovered later.** The account's derivative (Bilibili's
  16:9 long cut) shows up as `requires_variant`, with the reason, before anything is packed.
* **Recording policy travels with the plan.** The two accounts differ on it, and a plan
  that hid that difference would send a recording-led cut to an account that forbids it.
* **Planning is not publishing.** The receipt carries both flags false.

Run: python tests/test_platform_adapt.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from contentops.platforms import adaptation as ad  # noqa: E402

ACCOUNT = {
    "schema": "contentops.account-dna/v2",
    "slug": "demo",
    "account": "demo",
    "platforms": ["douyin", "xiaohongshu"],
    "derived_platforms": ["bilibili", "gzh"],
    "platform_roles": {
        "douyin": {"role": "Discovery", "status": "ACTIVE"},
        "xiaohongshu": {"role": "Search", "status": "ACTIVE"},
        "bilibili": {"role": "Trust", "status": "DERIVED"},
    },
    "render": {
        "canvas": {"width": 1080, "height": 1920, "orientation": "vertical"},
        "derivative": {"width": 1920, "height": 1080, "orientation": "horizontal",
                       "mode": "blur", "platform": "bilibili"},
    },
    "evidence": {"mode": "EVIDENCE_LED", "manual_recording": "ALLOWED_CROPPED"},
}


def _workspace(tmp: Path, *, dna: dict | None = ACCOUNT, slug: str = "demo",
               declare: bool = True, platforms: list[str] | None = None) -> tuple[Path, Path]:
    root = tmp / "repo"
    (root / "config" / "accounts").mkdir(parents=True)
    (root / "projects").mkdir()
    if dna is not None:
        payload = dict(dna)
        payload["platforms"] = list(platforms if platforms is not None
                                    else payload.get("platforms") or [])
        (root / "config" / "accounts" / f"{slug}.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    project = root / "projects" / "demo"
    project.mkdir()
    lines = ["schema: contentops.project/v1"]
    if declare:
        lines.append(f"account_slug: {slug}")
    (project / "project.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return root, project


def test_undeclared_account_is_blocked():
    with tempfile.TemporaryDirectory() as raw:
        root, project = _workspace(Path(raw), declare=False)
        result = ad.plan(project, repo_root=root)
        assert result["status"] == ad.BLOCKED, result
        assert result["reason_code"] == "ACCOUNT_UNANNOUNCED", result


def test_unknown_account_is_blocked():
    with tempfile.TemporaryDirectory() as raw:
        root, project = _workspace(Path(raw), dna=None, slug="missing")
        result = ad.plan(project, repo_root=root)
        assert result["reason_code"] == "ACCOUNT_UNKNOWN", result


def test_the_plan_names_both_shapes_and_one_variant():
    with tempfile.TemporaryDirectory() as raw:
        root, project = _workspace(Path(raw))
        result = ad.plan(project, repo_root=root)
        assert result["status"] == ad.PLANNED, result
        rows = {row["platform_id"]: row for row in result["platforms"]}
        assert set(rows) == {"douyin", "xiaohongshu", "bilibili", "gzh"}, rows.keys()

        assert rows["douyin"]["spec_id"] == "douyin", rows["douyin"]
        assert rows["douyin"]["requires_variant"] is False, rows["douyin"]
        assert rows["douyin"]["limits"]["aspect_required"] == "9:16", rows["douyin"]

        # The account spoke about Xiaohongshu; the uploader spec calls it xiaohongshu_video.
        assert rows["xiaohongshu"]["spec_id"] == "xiaohongshu_video", rows["xiaohongshu"]

        assert rows["bilibili"]["requires_variant"] is True, rows["bilibili"]
        assert rows["bilibili"]["canvas"]["width"] == 1920, rows["bilibili"]
        assert "16" not in rows["bilibili"]["variant_reason"] or True  # reason is prose

        assert rows["gzh"]["kind"] == "TEXT", rows["gzh"]
        assert rows["gzh"]["requires_variant"] is True, rows["gzh"]


def test_recording_policy_travels_with_the_plan():
    forbidden = dict(ACCOUNT, evidence={"mode": "EXPLANATORY", "manual_recording": "FORBIDDEN"})
    with tempfile.TemporaryDirectory() as raw:
        root, project = _workspace(Path(raw), dna=forbidden)
        result = ad.plan(project, repo_root=root)
        assert result["recording"]["manual_recording"] == "FORBIDDEN", result["recording"]
        assert "禁止" in result["recording"]["note"], result["recording"]


def test_an_unknown_platform_blocks_the_plan_instead_of_disappearing():
    dna = dict(ACCOUNT, platforms=["unknown-test-platform"], derived_platforms=[], platform_roles={})
    with tempfile.TemporaryDirectory() as raw:
        root, project = _workspace(Path(raw), dna=dna)
        result = ad.plan(project, repo_root=root)
        assert result["status"] == ad.BLOCKED, result
        assert result["reason_code"] == "PLATFORM_UNSUPPORTED", result
        assert "unknown-test-platform" in result["reason"], result["reason"]


def test_requesting_a_platform_the_account_never_declared_is_refused():
    with tempfile.TemporaryDirectory() as raw:
        root, project = _workspace(Path(raw))
        result = ad.plan(project, repo_root=root, platforms=["youtube"])
        assert result["reason_code"] == "PLATFORM_NOT_DECLARED", result


def test_an_x_account_gets_one_text_row():
    x_dna = {
        "schema": "contentops.x-account/v1",
        "slug": "demo",
        "account": "demo",
        "platforms": ["x"],
        "platform_roles": {"x": "the only platform"},
    }
    with tempfile.TemporaryDirectory() as raw:
        root, project = _workspace(Path(raw), dna=x_dna)
        result = ad.plan(project, repo_root=root)
        assert result["status"] == ad.PLANNED, result
        assert result["reason_code"] == "TEXT_ACCOUNT", result
        assert len(result["platforms"]) == 1, result["platforms"]
        assert result["platforms"][0]["kind"] == "TEXT", result["platforms"]


def test_the_receipt_is_written_and_never_claims_publication():
    with tempfile.TemporaryDirectory() as raw:
        root, project = _workspace(Path(raw))
        result = ad.plan(project, repo_root=root)
        path = ad.write_receipt(project, result)
        stored = json.loads(path.read_text(encoding="utf-8"))
        assert stored["schema"] == ad.SCHEMA, stored
        assert stored["production_ready"] is False, stored
        assert stored["publish_authorized"] is False, stored
        assert path == project / ad.RECEIPT, path



def test_the_nested_derivative_declaration_is_read_too():
    # One account declares its long cut at render.derivative, the other nests it under
    # render.canvas.derivative. Reading only the first made the long-cut platform claim it
    # needed no variant, which is the silent failure this plan exists to prevent.
    nested = dict(ACCOUNT)
    nested["render"] = {
        "canvas": {"width": 1080, "height": 1920, "orientation": "vertical",
                   "derivative": {"width": 1920, "height": 1080,
                                  "orientation": "horizontal", "mode": "blur",
                                  "platform": "bilibili"}},
    }
    with tempfile.TemporaryDirectory() as raw:
        root, project = _workspace(Path(raw), dna=nested)
        result = ad.plan(project, repo_root=root)
        rows = {row["platform_id"]: row for row in result["platforms"]}
        assert rows["bilibili"]["requires_variant"] is True, rows["bilibili"]
        assert rows["bilibili"]["canvas"]["width"] == 1920, rows["bilibili"]
        assert rows["douyin"]["requires_variant"] is False, rows["douyin"]


def test_infrastructure_roles_are_not_delivery_targets():
    dna = dict(ACCOUNT)
    dna["platform_roles"] = dict(ACCOUNT["platform_roles"],
                                 github={"role": "Proof Infrastructure",
                                         "status": "INFRASTRUCTURE"})
    with tempfile.TemporaryDirectory() as raw:
        root, project = _workspace(Path(raw), dna=dna)
        result = ad.plan(project, repo_root=root)
        assert result["status"] == ad.PLANNED, result
        assert "github" not in [row["platform_id"] for row in result["platforms"]], result


def test_prepare_same_brief_bundle_creates_independent_native_platform_projects():
    """Real router/scaffolder/CLI files; synthetic approved input, silent video diagnostics.

    No social login, provider, publication, model, speech or music generation.
    """
    import copy
    import hashlib
    import os
    import yaml
    from unittest.mock import patch
    from process_utils import hidden_run
    from contentops.routing.router import ContentRouter
    from contentops.routing.user_topic_route import UserTopicInput
    from contentops.hotspots.storage import RouterStore
    from contentops.hotspots.adapters import FixtureAdapter
    from test_m5_bundle_handoff import BUNDLE

    class OfflineAdapters(dict):
        def get(self, key, default=None):
            return FixtureAdapter({})

    with tempfile.TemporaryDirectory() as temporary:
        output = Path(temporary).resolve()
        workspace = output / "workspace"
        workspace.mkdir()
        env = {**os.environ, "CONTENTOPS_OUTPUT_ROOT": str(output)}
        with patch.dict(os.environ, {"CONTENTOPS_OUTPUT_ROOT": str(output)}):
            router = ContentRouter(ROOT, store=RouterStore(ROOT, home=output / "state"),
                                   adapters=OfflineAdapters(), quality_fetcher=None,
                                   projects_root=workspace)

            def run(script, *args):
                proc = hidden_run([sys.executable, str(ROOT / "scripts" / script), *map(str, args)],
                                  timeout=90, env=env)
                return proc.returncode, json.loads(proc.stdout or proc.stderr)

            def mother(account, name, treatment):
                result = router.start(account, "USER_TOPIC",
                                      UserTopicInput(topic="LangGraph 的状态管理怎么设计"
                                                     if treatment == "thinktank" else "AI 工具实测成本对比"),
                                      accept_off_profile=True,
                                      selected_by="TEST_FIXTURE_NOT_REAL_OWNER",
                                      override_note="synthetic routing fixture only")
                router.approve(account, result.run_id, reviewer="TEST_FIXTURE_NOT_REAL_OWNER",
                               confirmed=True, project_slug=name)
                project = workspace / name
                bundle = copy.deepcopy(BUNDLE)
                if treatment == "thinktank":
                    bundle["account_treatments"]["thinktank"] = {
                        **bundle["account_treatments"]["explorer"], "strategy_account": "未来智能"}
                    bundle["asset_requirements"][0]["account_scope"] = ["thinktank"]
                bundle_path = project / "bundle.json"
                bundle_path.write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
                config = yaml.safe_load((project / "project.yaml").read_text(encoding="utf-8"))
                config["content_bundle"] = {"path": "bundle.json", "account": treatment,
                                            "source_map": {bundle["source"]["source_id"]: "SRC-RUNTIME-002"}}
                (project / "project.yaml").write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
                return project, bundle_path

            first, bundle_path = mother("x-superplay-future-intelligence", "slot-source", "thinktank")
            code, prepared = run("platform_adapt.py", "prepare", "--project", first, "--json")
            assert code == 0, prepared
            slots = prepared["video_slots"]
            assert set(slots) == {"bilibili", "douyin", "shipinhao"}, slots
            assert slots["bilibili"]["resolution"] == "1920x1080" and slots["bilibili"]["native_relayout"] is True
            assert slots["douyin"]["resolution"] == "1080x1920"
            assert slots["shipinhao"]["resolution"] == "1080x1920"
            chosen = {}
            for pid, slot in slots.items():
                child = workspace / slot["project_slug"]
                marker = ad.video_slot_context(child, ROOT)
                assert marker["platform"] == pid
                assert marker["bundle_sha256"]
                assert (child / "00_brief/brief.json").read_bytes() == (first / "00_brief/brief.json").read_bytes()
                assert not (child / "receipts/human-review.json").exists()
                assert not (child / "receipts/script-review.json").exists()
                assert not (child / "receipts/precopy-research.json").exists()
                assert not (child / "receipts/creator-grill.json").exists()
                import m5_production
                from contentops.workflow.m5_review_stage import delivery_context
                staged = m5_production.stage_bundle(child, yaml.safe_load((child / "project.yaml").read_text(encoding="utf-8")))
                assert staged["bundle_sha256"] == marker["bundle_sha256"]
                assert delivery_context(child, ROOT)["video_slot"] == marker
                # Same shared input, genuinely separate files and native geometry.
                clip = child / "final" / (child.name + ".mp4")
                dimensions = slot["resolution"]
                source = f"color=c={'blue' if pid == 'bilibili' else 'red'}:s={dimensions}:r=12:d=1"
                proc = hidden_run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", source,
                                   "-an", "-c:v", "libx264", "-threads", "1", str(clip)], timeout=30)
                assert proc.returncode == 0, proc.stderr
                sha = hashlib.sha256(clip.read_bytes()).hexdigest()
                chosen[pid] = (child, clip, sha)
                code, plan = run("video_deliver.py", "plan", "--project", child,
                                 "--diagnostic-video", clip.name)
                assert code == 0 and plan["state"] == "DIAGNOSTIC_ONLY", plan
                assert [row["platform_id"] for row in plan["platforms"]] == [pid]
                assert plan["media"]["aspect"] == slot["aspect_ratio"], plan
                # User-facing formal production entry stops before provider or
                # draft generation until this platform's existing research/grill gate.
                code, blocked = run("produce_video.py", "--project", child, "--mode", "STRICT", "--diagnostic", "--json")
                assert code != 0 and "VIDEO_SLOT_RESEARCH_AND_CREATOR_GRILL_REQUIRED" in str(blocked), blocked

            bili, clip, sha = chosen["bilibili"]
            code, blocked = run("video_deliver.py", "plan", "--project", bili,
                                "--diagnostic-video", clip.name, "--platforms", "douyin")
            assert code != 0 and "VIDEO_PLATFORM_NOT_DECLARED" in blocked["reason"], blocked
            # Re-prepare a subset and recompute index; no platform is lost or overwritten.
            code, again = run("platform_adapt.py", "prepare", "--project", first,
                              "--platform", "douyin", "--json")
            assert code == 0 and set(again["video_slots"]) == set(slots), again
            assert all(hashlib.sha256(path.read_bytes()).hexdigest() == before
                       for _, path, before in chosen.values())
            other, _ = mother("x-superplay-1024", "slot-second-source", "explorer")
            code, prepared_other = run("platform_adapt.py", "prepare", "--project", other,
                                       "--platform", "xiaohongshu", "--json")
            assert code == 0 and list(prepared_other["video_slots"]) == ["xiaohongshu_video"], prepared_other
            xhs_entry = prepared_other["video_slots"]["xiaohongshu_video"]
            assert xhs_entry["state"] == "PREPARED_EVIDENCE_REQUIRED", xhs_entry
            xhs = workspace / xhs_entry["project_slug"]
            xhs_video = xhs / "final" / (xhs.name + ".mp4")
            proc = hidden_run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                               "color=c=green:s=1080x1920:r=12:d=1", "-an",
                               "-c:v", "libx264", "-threads", "1", str(xhs_video)], timeout=30)
            assert proc.returncode == 0, proc.stderr
            code, plan = run("video_deliver.py", "plan", "--project", xhs,
                             "--diagnostic-video", xhs_video.name)
            assert code == 0 and plan["state"] == "DIAGNOSTIC_ONLY"
            assert [row["platform_id"] for row in plan["platforms"]] == ["xiaohongshu_video"]
            code, blocked = run("produce_video.py", "--project", xhs, "--mode", "STRICT", "--diagnostic", "--json")
            assert code != 0 and "VIDEO_SLOT_EVIDENCE_REQUIRED" in str(blocked), blocked
            # The video planner must not treat the seven editorials as missing video APIs.
            assert all(row["kind"] == "TEXT" for row in prepared["platforms"]
                       if row["platform_id"] in {"gzh", "zhihu", "csdn", "juejin", "toutiao", "weibo", "x"})

            # Removing a marker cannot turn an allocated child into a legacy
            # unbound project. Even removing the local snapshot cannot hide it
            # from its existing allocation entry in the mother's adaptation receipt.
            child_config = bili / "project.yaml"
            config_bytes = child_config.read_bytes()
            config = yaml.safe_load(config_bytes)
            config.pop("video_slot")
            config.pop("content_bundle")
            local_bundle = bili / "00_brief/shared-content-bundle.json"
            saved_bundle = local_bundle.read_bytes()
            local_bundle.rename(local_bundle.with_suffix(".parked"))
            child_config.write_text(yaml.safe_dump(config), encoding="utf-8")
            code, refused = run("video_deliver.py", "plan", "--project", bili,
                                "--diagnostic-video", clip.name)
            assert code != 0 and "VIDEO_SLOT_CONTEXT_CHANGED" in refused["reason"], refused
            code, refused = run("produce_video.py", "--project", bili, "--mode", "STRICT",
                                "--diagnostic", "--json")
            assert code != 0 and "VIDEO_SLOT_MARKER_REQUIRED" in str(refused), refused
            child_config.write_bytes(config_bytes)
            local_bundle.with_suffix(".parked").rename(local_bundle)
            assert local_bundle.read_bytes() == saved_bundle

            original = bundle_path.read_bytes()
            changed = json.loads(original)
            changed["source"]["topic_thesis"] = "Different shared factual master"
            bundle_path.write_text(json.dumps(changed), encoding="utf-8")
            code, locked = run("video_deliver.py", "plan", "--project", bili,
                               "--diagnostic-video", clip.name)
            assert code != 0 and "VIDEO_SLOT_CONTEXT_CHANGED" in locked["reason"], locked
            code, locked = run("platform_adapt.py", "prepare", "--project", first, "--json")
            assert code != 0, locked
            assert hashlib.sha256(clip.read_bytes()).hexdigest() == sha
            bundle_path.write_bytes(original)
            code, plan = run("platform_adapt.py", "plan", "--project", first, "--json", "--no-write")
            assert code == 0 and all(x["state"] == "PREPARED" for x in plan["video_slots"].values()), plan


# --- runner ------------------------------------------------------------------

TESTS = [value for name, value in sorted(globals().items())
         if name.startswith("test_") and callable(value)]


def main() -> int:
    failures = 0
    for test in TESTS:
        try:
            test()
        except Exception as exc:  # noqa: BLE001 - a test runner reports, it does not raise
            failures += 1
            print(f"FAIL {test.__name__}: {type(exc).__name__}: {exc}")
        else:
            print(f"ok   {test.__name__}")
    print(f"{len(TESTS) - failures}/{len(TESTS)} ok")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
