#!/usr/bin/env python3
"""Offline tests for the VIDEO delivery line and the graphic delivery gate.

Nothing here touches the network, a browser or an uploader. Completion tests\nuse FFmpeg offline on synthetic fixtures. The point is
that shaping rules, blockers and authorization answers are decisions made in
code, so they can be asserted instead of eyeballed in a browser form.

Run: python tests/test_video_platforms.py
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Callable, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.accounts import load_account  # noqa: E402
from contentops.platforms import video_delivery  # noqa: E402
from contentops.platforms import video_package  # noqa: E402
from contentops.platforms import video_specs  # noqa: E402
import video_deliver  # noqa: E402

ACCOUNT_1024 = ROOT / "config" / "accounts" / "x-superplay-1024.json"
ACCOUNT_FI = ROOT / "config" / "accounts" / "x-superplay-future-intelligence.json"

DNA_1024 = load_account(ACCOUNT_1024)
DNA_FI = load_account(ACCOUNT_FI)

MEDIA = {
    "duration_s": 65.91,
    "width": 1080,
    "height": 1920,
    "size_bytes": 4_700_000,
    "sha256": "0" * 64,
}


# ---------------------------------------------------------------- spec table


def test_six_video_platforms_and_registry_link() -> None:
    assert video_specs.platform_ids() == (
        "douyin", "shipinhao", "xiaohongshu_video", "bilibili", "kuaishou", "youtube",
    ), video_specs.platform_ids()
    assert video_specs.platform_ids(registry_rows_only=True) == (
        "douyin", "shipinhao", "xiaohongshu_video", "bilibili", "youtube",
    )
    assert video_specs.is_registry_row("kuaishou") is False


def test_every_limit_carries_a_basis() -> None:
    """A number without provenance is a guess wearing a spec's clothes."""
    pairs = {
        "title_max_hard": "title_max_hard_basis",
        "title_max_soft": "title_max_soft_basis",
        "desc_max_hard": "desc_max_hard_basis",
        "max_duration_s": "max_duration_basis",
        "max_file_mb": "max_file_mb_basis",
        "tags_max": "tags_basis",
        "tag_style": "tag_style_basis",
        "aspect_required": "aspect_basis",
        "hook_max_s": "hook_basis",
    }
    for pid in video_specs.platform_ids():
        row = video_specs.spec(pid)
        for value_key, basis_key in pairs.items():
            if value_key in row:
                assert row.get(basis_key), f"{pid}.{value_key} 缺少 {basis_key}"
        assert row.get("note"), f"{pid} 没有说明自己为什么这么写"


def test_tag_rendering_matches_each_uploader() -> None:
    """The pinned uploader splits --tags on ',' and strips a leading '#'.

    A space-separated '#a #b' string therefore arrives as ONE tag named 'a #b',
    which is why every row uses the comma form for the argv and keeps the '#'
    form only for the human to paste into the app.
    """
    assert video_specs.tag_tokens("douyin", ["#AI实测", "开源项目"]) == "AI实测,开源项目"
    assert video_specs.tag_tokens("bilibili", ["#AI实测", "开源项目"]) == "AI实测,开源项目"
    assert video_specs.tag_tokens("youtube", ["a", "a", " b "]) == "a,b"
    assert video_specs.tag_display("douyin", ["#AI实测", "开源项目"]) == "#AI实测 #开源项目"


# ------------------------------------------------------------------ checks


def test_hard_limit_is_a_blocker_and_soft_limit_is_a_warning() -> None:
    hard = video_specs.check(
        "xiaohongshu_video", title="超" * 25, desc="d", tags=["a", "b", "c"], aspect="9:16",
    )
    assert [i["code"] for i in hard] == ["TITLE_OVER_HARD_LIMIT"], hard
    assert hard[0]["severity"] == video_specs.ISSUE_BLOCKER

    soft = video_specs.check(
        "douyin", title="正" * 40, desc="d", tags=["a", "b", "c"], aspect="9:16",
    )
    codes = {i["code"]: i["severity"] for i in soft}
    assert codes["TITLE_OVER_SOFT_LIMIT"] == video_specs.ISSUE_WARNING, codes


def test_horizontal_cut_is_refused_not_silently_accepted() -> None:
    issues = video_specs.check(
        "bilibili", title="t", desc="d", tags=["a", "b", "c"], aspect="16:9",
    )
    assert "ASPECT_MISMATCH" in [i["code"] for i in issues], issues
    assert all(i["severity"] == video_specs.ISSUE_BLOCKER for i in issues)


def test_required_uploader_argument_blocks_instead_of_defaulting() -> None:
    without = video_specs.check(
        "bilibili", title="t", desc="d", tags=["a", "b", "c"], aspect="9:16",
    )
    assert "REQUIRED_ARG_MISSING" in [i["code"] for i in without]
    with_tid = video_specs.check(
        "bilibili", title="t", desc="d", tags=["a", "b", "c"], aspect="9:16",
        supplied_args={"category": "231"},
    )
    assert "REQUIRED_ARG_MISSING" not in [i["code"] for i in with_tid]


def test_hook_deadline_is_measured_not_assumed() -> None:
    late = video_specs.check(
        "douyin", title="t", desc="d", tags=["a", "b", "c"], aspect="9:16", hook_s=9.0,
    )
    assert "HOOK_MISSES_DEADLINE" in [i["code"] for i in late]
    early = video_specs.check(
        "douyin", title="t", desc="d", tags=["a", "b", "c"], aspect="9:16", hook_s=2.5,
    )
    assert "HOOK_MISSES_DEADLINE" not in [i["code"] for i in early]


# ----------------------------------------------------------------- packaging


def test_account_dna_decides_which_platforms_are_packaged() -> None:
    # 2026-11-11: the operator put kuaishou on the same Chinese video line as
    # douyin/xiaohongshu, so the DNA now declares five VIDEO targets. The order
    # is DNA order -- primary ``platforms`` first, then ``derived_platforms``.
    assert video_package.targets(DNA_1024) == [
        "douyin", "xiaohongshu_video", "kuaishou", "bilibili", "shipinhao",
    ], video_package.targets(DNA_1024)


def test_other_account_gets_its_own_platform_set() -> None:
    assert video_package.targets(DNA_FI) == ["bilibili", "douyin", "shipinhao"]


def test_text_platforms_never_leak_into_a_video_package() -> None:
    package = video_package.build(project_id="p", account=DNA_1024, media=MEDIA)
    ids = [e["platform_id"] for e in package["platforms"]]
    assert "gzh" not in ids and "zhihu" not in ids, ids


def test_title_shortening_keeps_the_original() -> None:
    entry = video_package.shape_metadata("xiaohongshu_video", DNA_1024)
    assert len(entry["title"]) <= 20, entry["title"]
    assert entry["title_original"] == DNA_1024["title"]
    assert "TITLE_TRUNCATED" in [i["code"] for i in entry["issues"]]


def test_cta_from_platform_role_is_appended_once() -> None:
    role_cta = DNA_1024["platform_roles"]["douyin"]["cta"]
    entry = video_package.shape_metadata("douyin", DNA_1024)
    assert role_cta in entry["desc"], entry["desc"]
    assert entry["desc"].count(role_cta) == 1


def test_package_state_is_blocked_when_any_platform_blocks() -> None:
    package = video_package.build(
        project_id="p", account=DNA_1024, media=MEDIA,
        platforms=["douyin", "bilibili"],
        project_copy={p: {"title": "本期样例", "description": "本期内容", "hashtags": []} for p in ("douyin", "bilibili")},
        supplied_args={"category": "231"},
    )
    states = {e["platform_id"]: e["state"] for e in package["platforms"]}
    assert states["douyin"] == video_package.STATE_BLOCKED, states  # 3:4 thumbnail missing
    assert states["bilibili"] == video_package.STATE_READY, states
    assert package["state"] == video_package.STATE_BLOCKED
    assert package["publish_authorized"] is False
    assert package["production_ready"] is False


def test_package_never_claims_authorization_even_when_clean() -> None:
    package = video_package.build(
        project_id="p", account=DNA_1024, media=MEDIA,
        project_copy={"xiaohongshu_video": {"title": "本期样例", "description": "本期内容", "hashtags": []}},
        platforms=["xiaohongshu_video"], thumbnails={"3:4": "x.png"},
    )
    assert package["state"] == video_package.STATE_READY, package["blockers"]
    assert package["publish_authorized"] is False
    assert package["production_ready"] is False


def test_no_video_platform_declared_is_a_recorded_blocker() -> None:
    package = video_package.build(project_id="p", account={"slug": "empty"}, media=MEDIA)
    assert package["state"] == video_package.STATE_BLOCKED
    assert "NO_VIDEO_PLATFORM_DECLARED" in package["blockers"][0]


# ------------------------------------------------------------------- argv


def test_douyin_argv_carries_the_three_thumbnail_flags() -> None:
    argv = video_delivery.build_command(
        "douyin", executable="sau", account="acct", video="v.mp4",
        metadata={"title": "t", "desc": "d", "tags_rendered": "#a #b"},
        thumbnails={"3:4": "p.png", "4:3": "l.png"},
    )
    assert argv[:3] == ["sau", "douyin", "upload-video"], argv
    assert argv.count("--thumbnail") == 1, argv
    assert "--thumbnail-landscape" in argv
    assert "--thumbnail-portrait" in argv
    assert "l.png" in argv


def test_bilibili_argv_includes_the_category_only_when_supplied() -> None:
    base = dict(executable="sau", account="a", video="v.mp4",
                metadata={"title": "t", "desc": "d", "tags_rendered": "a,b"})
    without = video_delivery.build_command("bilibili", **base)
    assert "--tid" not in without, without
    with_tid = video_delivery.build_command("bilibili", supplied_args={"category": "231"}, **base)
    assert with_tid[with_tid.index("--tid") + 1] == "231"


def test_argv_is_a_list_so_a_hashtag_cannot_become_a_comment() -> None:
    argv = video_delivery.build_command(
        "xiaohongshu_video", executable="sau", account="a", video="v.mp4",
        metadata={"title": "t", "desc": "d", "tags_rendered": "#a #b"},
    )
    assert isinstance(argv, list)
    assert all(isinstance(item, str) for item in argv)


def test_headed_flag_is_reachable_without_a_headless_shell() -> None:
    base = dict(executable="sau", account="a", video="v.mp4",
                metadata={"title": "t", "desc": "d", "tags_rendered": "a,b"})
    assert "--headed" not in video_delivery.build_command("douyin", **base)
    assert video_delivery.build_command("douyin", headed=True, **base)[-1] == "--headed"


# -------------------------------------------------------------- authorization


def test_package_only_without_an_execution_request() -> None:
    decision = video_delivery.authorize("douyin", package_state="READY_FOR_HANDOFF")
    assert decision.outcome == video_delivery.PACKAGE_ONLY, decision.outcome
    assert decision.allowed and not decision.executable


def test_blocked_package_is_refused_before_any_grant_is_considered() -> None:
    decision = video_delivery.authorize(
        "bilibili", package_state="BLOCKED", execute_requested=True,
        grant={"platforms": {"bilibili": {"execute": True}}}, cookie_ready=True,
    )
    assert decision.outcome == video_delivery.REFUSED
    assert "PACKAGE_BLOCKED" in decision.reasons[0]


def test_execute_needs_a_grant() -> None:
    decision = video_delivery.authorize(
        "bilibili", package_state="READY_FOR_HANDOFF", execute_requested=True,
        grant={}, cookie_ready=True,
    )
    assert decision.outcome == video_delivery.REFUSED
    assert "NO_EXECUTION_GRANT" in " ".join(decision.reasons)


def test_douyin_needs_a_policy_acknowledgement_on_top_of_the_grant() -> None:
    grant = {"platforms": {"douyin": {"execute": True}}}
    refused = video_delivery.authorize(
        "douyin", package_state="READY_FOR_HANDOFF", execute_requested=True,
        grant=grant, cookie_ready=True,
    )
    assert refused.outcome == video_delivery.REFUSED
    assert "POLICY_ACK_MISSING" in " ".join(refused.reasons)

    grant["platforms"]["douyin"]["douyin_policy_ack"] = True
    allowed = video_delivery.authorize(
        "douyin", package_state="READY_FOR_HANDOFF", execute_requested=True,
        grant=grant, cookie_ready=True,
    )
    assert allowed.outcome == video_delivery.REFUSED, allowed.reasons
    assert any("DRAFT_ONLY_BOUNDARY" in r for r in allowed.reasons)


def test_missing_login_is_refused_with_the_expected_path() -> None:
    decision = video_delivery.authorize(
        "bilibili", package_state="READY_FOR_HANDOFF", execute_requested=True,
        grant={"platforms": {"bilibili": {"execute": True}}},
        cookie_ready=False, cookie_expected="cookies/bilibili_acct.json",
    )
    assert decision.outcome == video_delivery.REFUSED
    assert "cookies/bilibili_acct.json" in " ".join(decision.required_conditions)


def test_package_may_not_assert_its_own_authorization() -> None:
    decision = video_delivery.authorize(
        "bilibili", package_state="READY_FOR_HANDOFF", publish_authorized_claim=True,
        execute_requested=True, grant={"platforms": {"bilibili": {"execute": True}}},
    )
    assert decision.outcome == video_delivery.REFUSED
    assert "PACKAGE_ASSERTS_AUTHORIZATION" in decision.reasons[0]


def test_cookie_glob_resolves_to_a_platform_specific_file() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        path = video_delivery.cookie_path(root, "xiaohongshu_video", "acct1")
        assert path == root / "cookies" / "xiaohongshu_acct1.json", path
        assert video_delivery.cookie_present(root, "xiaohongshu_video", "acct1")[0] is False


# ------------------------------------------------- category + published URL


def test_category_precedence_is_most_specific_first() -> None:
    """A category id files the work under a section; guessing is worse than blocking."""
    assert video_delivery.resolve_category(
        "bilibili", cli_value="231", project_value="17", dna_value="9",
    ) == ("231", "cli")
    assert video_delivery.resolve_category(
        "bilibili", project_value="17", dna_value="9",
    ) == ("17", "project.yaml")
    assert video_delivery.resolve_category("bilibili", dna_value="9") == ("9", "account_dna")
    assert video_delivery.resolve_category("bilibili") == ("", "unresolved")


def test_published_url_must_belong_to_the_platform() -> None:
    bad = video_delivery.record_publication("bilibili", "https://example.com/v/1")
    assert bad["accepted"] is False
    assert "URL_HOST_MISMATCH" in bad["reasons"][0]

    good = video_delivery.record_publication("bilibili", "https://www.bilibili.com/video/BV1ab411W7xQ")
    assert good["accepted"] is True
    assert good["state"] == video_delivery.URL_RECORDED
    assert good["host"] == "www.bilibili.com"


def test_published_url_must_be_absolute() -> None:
    assert video_delivery.record_publication("douyin", "final/out.mp4")["accepted"] is False


def test_metrics_are_kept_only_as_numbers_and_labelled_as_manual() -> None:
    receipt = video_delivery.record_publication(
        "youtube", "https://youtu.be/abc123def45", metrics={"views": 12, "note": "x", "liked": True},
    )
    assert receipt["accepted"] is True
    assert receipt["metrics"] == {"views": 12}, receipt["metrics"]
    assert "人工" in receipt["metrics_note"]
    assert receipt["state"] != "PUBLISHED"


# ---------------------------------------------------------- dispatch exit code


def test_dispatch_dry_run_is_a_success() -> None:
    payload = {"results": [{"platform_id": "bilibili", "outcome": "PACKAGE_ONLY"}]}
    assert video_deliver.dispatch_exit_code(payload, execute_requested=False) == 0


def test_dispatch_execute_fails_closed_on_refusal_or_failure() -> None:
    refused = {"results": [{"platform_id": "bilibili", "outcome": "REFUSED"}]}
    assert video_deliver.dispatch_exit_code(refused, execute_requested=True) != 0
    failed = {"results": [{"platform_id": "bilibili", "outcome": "UPLOADER_FAILED"}]}
    assert video_deliver.dispatch_exit_code(failed, execute_requested=True) != 0
    partial = {"results": [
        {"platform_id": "bilibili", "outcome": "UPLOADER_EXIT_0"},
        {"platform_id": "douyin", "outcome": "UPLOADER_FAILED"},
    ]}
    assert video_deliver.dispatch_exit_code(partial, execute_requested=True) != 0


def test_dispatch_execute_with_no_selected_platform_is_not_success() -> None:
    assert video_deliver.dispatch_exit_code({"results": []}, execute_requested=True) != 0


def test_dispatch_execute_succeeds_only_when_every_platform_exited_zero() -> None:
    payload = {"results": [
        {"platform_id": "bilibili", "outcome": "UPLOADER_EXIT_0"},
        {"platform_id": "douyin", "outcome": "UPLOADER_EXIT_0"},
    ]}
    assert video_deliver.dispatch_exit_code(payload, execute_requested=True) == 0


def test_a_refused_dispatch_never_runs_the_uploader() -> None:
    """A refusal must not cross into the external uploader (no network write)."""
    import argparse

    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        package = {
            "project": "p",
            "account": "acct",
            "path_contract": "project-relative/v1",
            "video": "project://final/v.mp4",
            "platforms": [{
                "platform_id": "bilibili",
                "state": video_package.STATE_READY,
                "metadata": {"title": "t", "desc": "d", "tags_rendered": "a,b"},
            }],
        }
        args = argparse.Namespace(
            grant="", platforms="", account="", variant=None, tid="",
            draft=False, headed=False, execute=True, sau_cmd="sau", timeout=5,
        )
        (project / "final").mkdir(exist_ok=True)
        (project / "final/v.mp4").touch()
        ran: List[str] = []

        def _forbidden(*_a: object, **_k: object) -> object:
            ran.append("ran")
            raise AssertionError("the uploader must not run for a refused platform")

        saved = (video_deliver._resolve_uploader, video_deliver.hidden_run,
                 video_delivery.cookie_present, video_delivery.load_grant)
        try:
            video_deliver._resolve_uploader = lambda name: ("sau", "on_path")
            video_delivery.cookie_present = lambda *a, **k: (True, "cookie.json")
            video_delivery.load_grant = lambda *a, **k: {}
            video_deliver.hidden_run = _forbidden
            payload = video_deliver.dispatch(project, package, args)
        finally:
            (video_deliver._resolve_uploader, video_deliver.hidden_run,
             video_delivery.cookie_present, video_delivery.load_grant) = saved

        assert ran == [], ran
        assert payload["results"][0]["outcome"] == video_delivery.REFUSED
        assert video_deliver.dispatch_exit_code(payload, execute_requested=True) != 0


# ---------------------------------------------------- consumer-side authority


def _dispatch_with_grant(grant, *, execute=True):
    import argparse

    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        package = {
            "project": "p",
            "account": "acct",
            "path_contract": "project-relative/v1",
            "video": "project://final/v.mp4",
            "video_sha256": "sha-abc",
            "platforms": [{
                "platform_id": "bilibili",
                "state": "READY_FOR_HANDOFF",
                "metadata": {"title": "t", "desc": "d", "tags_rendered": "a,b"},
            }],
        }
        args = argparse.Namespace(
            grant="grant.json", platforms="", account="", variant=None, tid="",
            draft=False, headed=False, execute=execute, sau_cmd="sau", timeout=5,
        )
        (project / "final").mkdir(exist_ok=True)
        (project / "final/v.mp4").touch()
        ran: List[object] = []

        class _Done:
            returncode = 0
            stdout = "ok"
            stderr = ""

        saved = (video_deliver._resolve_uploader, video_deliver.hidden_run,
                 video_delivery.cookie_present, video_delivery.load_grant)
        try:
            video_deliver._resolve_uploader = lambda name: ("sau", "on_path")
            video_delivery.cookie_present = lambda *a, **k: (True, "cookie.json")
            video_delivery.load_grant = lambda *a, **k: dict(grant)
            video_deliver.hidden_run = lambda *a, **k: ran.append(a) or _Done()
            payload = video_deliver.dispatch(project, package, args)
        finally:
            (video_deliver._resolve_uploader, video_deliver.hidden_run,
             video_delivery.cookie_present, video_delivery.load_grant) = saved
    return payload, ran


def test_forged_expired_or_unbound_grant_cannot_run_the_uploader() -> None:
    """A grant the consumer cannot verify is not authority: no upload, refused."""
    future, expired = "2099-01-01T00:00:00Z", "2000-01-01T00:00:00Z"
    base = {"platforms": {"bilibili": {"execute": True}}}
    bad = [
        dict(base),                                            # no issuer/expiry/digest
        dict(base, issuer="r", expires_at=expired, video_sha256="sha-abc"),
        dict(base, issuer="r", expires_at=future, video_sha256="different"),
        dict(base, issuer="r", expires_at="not-a-date", video_sha256="sha-abc"),
    ]
    for grant in bad:
        payload, ran = _dispatch_with_grant(grant)
        assert ran == [], (grant, ran)
        assert payload["grant_verified"] is False, payload
        assert payload["results"][0]["outcome"] == video_delivery.REFUSED, payload


def test_a_bound_unexpired_grant_does_not_authorize_a_public_post() -> None:
    grant = {
        "issuer": "founder",
        "expires_at": "2099-01-01T00:00:00Z",
        "video_sha256": "sha-abc",
        "scope": "draft_only",
        "platforms": {"bilibili": {"execute": True}},
    }
    payload, ran = _dispatch_with_grant(grant)
    assert ran == [], ran
    assert payload["grant_verified"] is True, payload
    assert payload["results"][0]["outcome"] == video_delivery.REFUSED, payload


def test_authorization_rejects_expired_and_wider_scope() -> None:
    from types import SimpleNamespace

    from contentops.platforms import multichannel

    draft = SimpleNamespace(platform_id="x", package_id="p", bundle_sha256="abc")
    base = {
        "platform_id": "x", "account": "a", "package_id": "p", "bundle_sha256": "abc",
        "reviewer": "r", "expires_at": "2099-01-01T00:00:00Z", "scope": "draft_only",
        "publish_mode": "MANUAL_ONLY", "fresh": True,
    }
    verify = multichannel.MultiChannelAdapter.verify_authorization
    ok, errors = verify(base, draft)
    assert ok, errors
    ok, errors = verify(dict(base, expires_at="2000-01-01T00:00:00Z"), draft)
    assert not ok and "AUTHORIZATION_EXPIRED" in errors, errors
    ok, errors = verify(dict(base, scope="publish"), draft)
    assert not ok and "AUTHORIZATION_SCOPE_NOT_DRAFT" in errors, errors


def _test_media(path: Path, color: str, duration: int, size: str = "144x256") -> None:
    from process_utils import hidden_run

    result = hidden_run(
        ["ffmpeg", "-hide_banner", "-v", "error", "-f", "lavfi", "-i",
         f"color=c={color}:s={size}:r=12:d={duration}", "-c:v", "libx264",
         "-threads", "1", "-pix_fmt", "yuv420p", str(path)],
        timeout=30,
    )
    assert result.returncode == 0
    result = hidden_run(
        ["ffmpeg", "-hide_banner", "-v", "error", "-xerror", "-i", str(path),
         "-f", "null", "-"], timeout=30,
    )
    assert result.returncode == 0


def _quality_receipt_fixture(project: Path, video: Path, report: dict | None = None) -> dict:
    """Synthetic QC records for identity tests, not an assertion of real audio/visual PASS."""
    from contentops.workflow.m5_review_stage import current_quality_evidence
    receipts = project / "receipts"
    receipts.mkdir(exist_ok=True)
    digest = hashlib.sha256(video.read_bytes()).hexdigest()
    qc_path = receipts / f"qc-report-{video.stem}.json"
    qc = {**(report or {}), "schema": "contentops.qc-canonical/v1", "currency": "CURRENT",
          "overall": "PASS", "graded_target": f"project://final/{video.name}",
          "graded_video_sha256": digest, "m5_checks": {"blocked": False, "audio_stream": True},
          "checks": (report or {}).get("checks", [])}
    qc_path.write_text(json.dumps(qc), encoding="utf-8")
    contact = receipts / "visual-contact-sheet.png"
    contact.write_bytes(bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000b49444154789c636000020000050001a5f645400000000049454e44ae426082"))
    image_sha = hashlib.sha256(contact.read_bytes()).hexdigest()
    sample_path = receipts / "visual-qc.json"
    sample_path.write_text(json.dumps({"status":"PASS", "video_sha256":digest,
        "contact_sheet":"project://receipts/visual-contact-sheet.png",
        "contact_sheet_sha256":image_sha, "summary":{"extraction_failures":0}}),encoding="utf-8")
    (receipts / "visual-gate.json").write_text(json.dumps({
        "schema":"contentops.visual-gate/v1","state":"PASS","video_sha256":digest,
        "frame_sampling":"PASS","frame_sampling_failures":0,
        "contact_sheet":"project://receipts/visual-contact-sheet.png",
        "contact_sheet_sha256":image_sha,
        "visual_qc_sha256":hashlib.sha256(sample_path.read_bytes()).hexdigest()}), encoding="utf-8")
    result = current_quality_evidence(project, qc["graded_target"], digest)
    assert result is not None
    return result


def _fixture_binding(project: Path) -> dict:
    # Synthetic evidence only. The production writer and approval template own this in a real run.
    from contentops.workflow.m5_review_stage import delivery_context, platform_text_digest, VIDEO_REVIEW_WEIGHTS
    receipt = project / "receipts/produce-video.json"
    previous = json.loads(receipt.read_text(encoding="utf-8")) if receipt.is_file() else {}
    context = delivery_context(project, ROOT)
    return {"delivery_context": context,
            "bundle_id": (context.get("bundle") or {}).get("id"),
            "bundle_sha256": (context.get("bundle") or {}).get("sha256"),
            "platform_text_sha256": platform_text_digest(project),
            "final_identity": previous.get("final_identity"),
            "quality_evidence": previous.get("quality_evidence"),
            "state": "APPROVED", "production_ready": True,
            "scores": dict(VIDEO_REVIEW_WEIGHTS), "total": 100, "hard_fail": False}


def _select_media(project: Path, video: Path) -> str:
    target = f"project://final/{video.name}"
    digest = hashlib.sha256(video.read_bytes()).hexdigest()
    import uuid
    storyboard = project / "script/storyboard.json"
    storyboard.parent.mkdir(parents=True, exist_ok=True)
    if not storyboard.exists():
        storyboard.write_text('{"shots":[]}', encoding="utf-8")
    identity = {"schema": "contentops.video-final-identity/v1",
                "compose_attempt": uuid.uuid4().hex, "base_sha256": digest,
                "video_sha256": digest, "avatar_state": "NOT_REQUESTED", "target": target,
                "storyboard_sha256": hashlib.sha256(storyboard.read_bytes()).hexdigest()}
    qc = f"qc-report-{video.stem}.json"
    receipts = project / "receipts"
    receipts.mkdir(exist_ok=True)
    (receipts / qc).write_text(json.dumps({
        "schema": "contentops.qc-canonical/v1", "currency": "CURRENT", "overall": "PASS",
        "graded_target": target, "graded_video_sha256": digest,
    }), encoding="utf-8")
    quality = _quality_receipt_fixture(project, video)
    (receipts / "produce-video.json").write_text(json.dumps({
        **_fixture_binding(project),
        "schema": "contentops.produce-video/v1", "state": "QC_PASSED", "mode": "STRICT",
        "video": target, "video_sha256": digest, "qc_receipt": qc,
        "final_identity": identity, "quality_evidence": quality,
    }), encoding="utf-8")
    return digest


def _cli(project: Path, verb: str, *options: str) -> tuple[int, dict]:
    from process_utils import hidden_run

    run = hidden_run(
        [sys.executable, str(ROOT / "scripts/video_deliver.py"), verb, "--project",
         str(project), *options], capture_output=True, text=True, encoding="utf-8",
        timeout=60,
    )
    return run.returncode, json.loads(run.stdout)


def test_video_cli_binds_real_media_and_refuses_stale_selection() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text("account_slug: x-superplay-1024\n", encoding="utf-8")
        final = project / "final"
        final.mkdir()
        approved = final / "z-reviewed.mp4"
        backup = final / "a-backup.mp4"
        _test_media(backup, "red", 2)
        _test_media(approved, "blue", 1)
        code, info = _cli(project, "plan")
        assert code == 2 and info["reason"].startswith("VIDEO_SELECTION_REQUIRED"), info
        code, info = _cli(project, "plan", "--diagnostic-video", backup.name)
        assert code == 0 and info["state"] == "DIAGNOSTIC_ONLY", info
        assert not (project / "06_delivery").exists()
        digest = _select_media(project, approved)
        _, info = _cli(project, "pack")
        assert info["video_selection"]["sha256"] == digest
        assert info["video_selection"]["target"].endswith(approved.name)
        assert info["media"]["duration_s"] == 1.0
        assert info["video_review"] == "AWAITING_VIDEO_REVIEW"
        review = project / "receipts" / "human-review.json"
        approve = {**_fixture_binding(project), "decision": "APPROVE", "reviewer": "synthetic fixture",
                   "reviewed_at": "2026-12-19T00:00:00Z", "video_target": info["video_selection"]["target"]}
        review.write_text(json.dumps(approve), encoding="utf-8")
        assert _cli(project, "status")[1]["video_review"] == "AWAITING_VIDEO_REVIEW"
        review.write_text(json.dumps({**approve, "video_sha256": digest}), encoding="utf-8")
        assert _cli(project, "status")[1]["video_review"] == "APPROVED_CURRENT_VIDEO"
        # Reverse filename and creation order. The recorded output still wins.
        selected_bytes, backup_bytes = approved.read_bytes(), backup.read_bytes()
        approved.unlink()
        backup.unlink()
        approved, backup = final / "a-reviewed.mp4", final / "z-backup.mp4"
        approved.write_bytes(selected_bytes)
        backup.write_bytes(backup_bytes)
        code, info = _cli(project, "plan")
        assert code == 2 and info["reason"].startswith("SELECTED_VIDEO_MISSING"), info
        assert _select_media(project, approved) == digest
        code, info = _cli(project, "status")
        assert code == 2 and info["reason"].startswith("STALE_VIDEO_PACKAGE"), info
        _, info = _cli(project, "pack")
        assert info["video_selection"]["target"].endswith(approved.name)
        assert info["video_sha256"] == digest
        assert info["video_review"] == "AWAITING_VIDEO_REVIEW"
        code, info = _cli(project, "plan", "--variant", "horizontal")
        assert code == 2 and info["reason"].startswith("VARIANT_SELECTION_REQUIRED"), info
        shutil.copyfile(backup, approved)
        for verb in ("plan", "pack", "status"):
            code, info = _cli(project, verb)
            assert code == 2 and info["reason"].startswith("SELECTED_VIDEO_CHANGED"), info
            assert not info["production_ready"] and not info["publish_authorized"]
        approved.unlink()
        code, info = _cli(project, "plan")
        assert code == 2 and info["reason"].startswith("SELECTED_VIDEO_MISSING"), info
        assert backup.is_file()


def test_explicit_orientation_uses_one_current_approved_native_mp4() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        config = project / "project.yaml"
        config.write_text("account_slug: x-superplay-1024\n", encoding="utf-8")
        (project / "final").mkdir()
        (project / "script").mkdir()
        portrait = project / "final/portrait.mp4"
        landscape = project / "final/landscape.mp4"
        _test_media(portrait, "green", 1)
        _test_media(landscape, "blue", 1, size="1920x1080")
        _select_media(project, portrait)
        for verb in ("plan", "pack", "status", "dispatch"):
            code, refusal = _cli(project, verb, "--variant", "horizontal")
            assert code == 2 and refusal["reason"].startswith("VARIANT_SELECTION_REQUIRED"), refusal
            assert "platforms" not in refusal and "results" not in refusal
        _, diag = _cli(project, "plan", "--diagnostic-video", landscape.name, "--variant", "horizontal")
        assert diag["state"] == "DIAGNOSTIC_ONLY" and diag["variant_selection"]["actual"] == "horizontal"

        config.write_text("account_slug: x-superplay-1024\ntarget:\n  platform: bilibili\n"
                          "  resolution: 1920x1080\n  native_relayout: true\n", encoding="utf-8")
        (project / "script/storyboard.json").write_text('{"size":"1920x1080"}', encoding="utf-8")
        digest = _select_media(project, landscape)
        qc = project / "receipts/qc-report-landscape.json"
        loaded = json.loads(qc.read_text(encoding="utf-8"))
        _, info = _cli(project, "plan", "--variant", "horizontal")
        assert info["reason"].startswith("VARIANT_NATIVE_QC_REQUIRED"), info
        loaded["checks"] = [{"id": "native_storyboard_source_geometry", "ok": True}]
        refreshed = _quality_receipt_fixture(project, landscape, loaded)
        prod = project / "receipts/produce-video.json"
        data = json.loads(prod.read_text(encoding="utf-8"))
        data["quality_evidence"] = refreshed
        prod.write_text(json.dumps(data), encoding="utf-8")
        _, info = _cli(project, "plan", "--variant", "horizontal")
        assert info["reason"].startswith("VIDEO_REVIEW_REQUIRED"), info
        approval = project / "receipts/human-review.json"
        approval.write_text(json.dumps({**_fixture_binding(project),
            "decision": "APPROVE", "reviewer": "synthetic fixture", "reviewed_at": "2026-12-19T00:00:00Z",
            "video_target": "project://final/landscape.mp4", "video_sha256": digest,
        }), encoding="utf-8")
        code, info = _cli(project, "plan", "--variant", "horizontal")
        assert code == 0 and info["variant_selection"]["width"] == 1920, info
        assert info["video_selection"]["sha256"] == digest
        bili = next(row for row in info["platforms"] if row["platform_id"] == "bilibili")
        assert "ASPECT_MISMATCH" not in bili["issues"]
        assert _cli(project, "plan", "--variant", "vertical")[1]["reason"].startswith("VARIANT_SELECTION_REQUIRED")
        landscape.write_bytes(b"unreadable synthetic MP4")
        _, invalid = _cli(project, "plan", "--diagnostic-video", landscape.name, "--variant", "horizontal")
        assert invalid["reason"].startswith("SELECTED_VIDEO_UNREADABLE")
        assert _cli(project, "plan", "--variant", "horizontal")[1]["reason"].startswith("SELECTED_VIDEO_CHANGED")


def test_explicit_orientation_measures_sar_before_rotation() -> None:
    from process_utils import hidden_run

    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text("account_slug: x-superplay-1024\n", encoding="utf-8")
        final = project / "final"
        final.mkdir()
        coded = final / "anamorphic.mp4"
        rotated = final / "rotate90.mp4"
        result = hidden_run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i",
                             "color=green:s=160x96:d=1", "-vf", "setsar=2/1",
                             "-c:v", "mpeg4", str(coded)], timeout=30)
        assert result.returncode == 0, result.stderr
        result = hidden_run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-display_rotation:v:0",
                             "90", "-i", str(coded), "-c", "copy", str(rotated)], timeout=30)
        if result.returncode != 0 and "Unrecognized option" in result.stderr:
            print("SKIP media display-matrix mux: FFmpeg lacks -display_rotation")
            return
        assert result.returncode == 0, result.stderr
        code, diagnostic = _cli(project, "plan", "--diagnostic-video", rotated.name,
                                "--variant", "vertical")
        assert code == 0 and diagnostic["variant_selection"] == {
            "requested": "vertical", "actual": "vertical", "width": 96, "height": 320,
        }, diagnostic


def test_current_cover_does_not_reuse_older_video_or_seek_past_end() -> None:
    from PIL import Image
    from unittest.mock import patch
    import os

    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "项目 cover"
        project.mkdir()
        (project / "final").mkdir()
        (project / "project.yaml").write_text("account_slug: x-superplay-1024\n", encoding="utf-8")
        video = project / "final/easel.mp4"
        cue = project / "assets/captions/default.srt"
        cue.parent.mkdir(parents=True)

        def anchor(end):
            cue.write_text(f"1\n00:00:00,000 --> 00:00:{end}\nHook\n", encoding="utf-8")

        def pngs(info, fingerprint, expected):
            assert info["thumbnail_evidence"]["state"] == "CURRENT", info
            assert info["thumbnail_evidence"]["video_sha256"] == fingerprint
            assert set(info["thumbnails"]) == {"3:4", "4:3", "16:9"}
            for ratio, url in info["thumbnails"].items():
                photo = project / url.removeprefix("project://")
                assert fingerprint in photo.parts
                trace = info["thumbnail_evidence"]["images"][ratio]
                assert hashlib.sha256(photo.read_bytes()).hexdigest() == trace["sha256"]
                with Image.open(photo) as image:
                    assert image.size == (trace["width"], trace["height"])
                    r, _, b = image.convert("RGB").getpixel((image.width // 2, image.height // 2))
                    assert (b > 200 and r < 30) if expected == "blue" else (r > 200 and b < 30)
            return {project / url.removeprefix("project://"): (project / url.removeprefix("project://")).read_bytes()
                    for url in info["thumbnails"].values()}

        with patch.dict(os.environ, {"PYTHONIOENCODING": "cp1252"}):
            _test_media(video, "blue", 2)
            previous_sha = _select_media(project, video)
            anchor("01,700")
            _, previous = _cli(project, "pack", "--thumbnails")
            previous_bytes = pngs(previous, previous_sha, "blue")

            video.unlink()
            _test_media(video, "red", 1)
            current_sha = _select_media(project, video)
            _, refused = _cli(project, "pack", "--thumbnails")
            assert refused["thumbnails"] == {}
            assert refused["thumbnail_evidence"]["reason"] == "FRAME_OUTSIDE_VIDEO"
            assert refused["thumbnail_evidence"]["video_sha256"] == current_sha
            assert {item: item.read_bytes() for item in previous_bytes} == previous_bytes

            anchor("00,400")
            _, current = _cli(project, "pack", "--thumbnails")
            current_bytes = pngs(current, current_sha, "red")
            assert current_bytes.keys().isdisjoint(previous_bytes)
            _, status = _cli(project, "status")
            assert set(status["thumbnails"]) == set(current["thumbnails"])
            # An unchanged video with a revised anchor cannot reuse stills.
            anchor("00,990")
            code, stale_time = _cli(project, "status")
            assert code == 2 and "STALE_VIDEO_CAPTION_SOURCE" in stale_time["reason"]
            _, no_frame = _cli(project, "pack", "--thumbnails")
            assert no_frame["thumbnails"] == {}, no_frame
            assert no_frame["thumbnail_evidence"]["reason"] == "NO_CURRENT_FRAME", no_frame
            anchor("00,400")
            _, packed = _cli(project, "pack", "--thumbnails")
            assert packed["thumbnails"] == current["thumbnails"]
            thumbnail = next(iter(current_bytes))
            thumbnail.write_bytes(next(iter(previous_bytes.values())))
            for verb in ("status", "dispatch"):
                code, stale = _cli(project, verb)
                assert code == 2 and stale["reason"].startswith("STALE_VIDEO_THUMBNAILS"), stale
                assert "results" not in stale


def test_video_package_moves_with_selected_file_and_thumbnails():
    import os
    import argparse
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"PYTHONIOENCODING": "cp1252"}):
        home = Path(tmp).resolve()
        former, moved = home / "旧 项目", home / "新 位置"
        (former / "final").mkdir(parents=True)
        (former / "project.yaml").write_text("account_slug: x-superplay-1024\n", encoding="utf-8")
        video = former / "final/clip.mp4"
        _test_media(video, "blue", 1)
        digest = _select_media(former, video)
        review = former / "receipts/human-review.json"
        review.write_text(json.dumps({**_fixture_binding(former), "decision": "APPROVE", "reviewer": "fixture",
            "reviewed_at": "2026-12-19T00:00:00Z", "video_target": "project://final/clip.mp4",
            "video_sha256": digest}), encoding="utf-8")
        caption = former / "assets/captions/default.srt"
        caption.parent.mkdir(parents=True)
        subtitle_text = "1\n00:00:00,000 --> 00:00:00,400\nFixture\n"
        caption.write_text(subtitle_text, encoding="utf-8")
        _, initial = _cli(former, "pack", "--thumbnails")
        assert initial["thumbnails"] and initial["path_contract"] == "project-relative/v1"
        shutil.copytree(former, moved)
        (former / "final/clip.mp4").write_bytes(b"old root now unrelated")
        caption.write_text("old root caption changed", encoding="utf-8")
        file = moved / "06_delivery/video-package.json"
        package = json.loads(file.read_text(encoding="utf-8"))
        assert former.as_posix() not in json.dumps(package, ensure_ascii=False).replace("\\\\", "/")
        assert package["video"] == "project://final/clip.mp4"
        assert all(ref.startswith("project://06_delivery/") for ref in initial["thumbnails"].values())
        _, status = _cli(moved, "status")
        assert status["video_review"] == "APPROVED_CURRENT_VIDEO" and status["video_sha256"] == digest
        assert status["caption_source"]["path"] == "project://assets/captions/default.srt"
        moved_caption = moved / "assets/captions/default.srt"
        moved_caption.write_text(subtitle_text.replace("Fixture", "Changed"), encoding="utf-8")
        assert "STALE_VIDEO_CAPTION_SOURCE" in _cli(moved, "status")[1]["reason"]
        moved_caption.write_text(subtitle_text, encoding="utf-8")
        _, plan = _cli(moved, "plan")
        assert plan["media"]["path"] == "project://final/clip.mp4"
        args = argparse.Namespace(grant="", platforms="bilibili", account="", variant=None,
            tid="", draft=False, headed=False, execute=False, sau_cmd="sau", timeout=5)
        with patch.object(video_delivery, "cookie_present", return_value=(False, "fixture.json")), \
             patch.object(video_deliver, "_resolve_uploader", return_value=("sau", "on_path")), \
             patch.object(video_delivery, "build_command", wraps=video_delivery.build_command) as build:
            outbound = video_deliver.dispatch(moved, package, args)
            assert not outbound["execute"]
            assert build.call_args.kwargs["video"] == str(moved / "final/clip.mp4")
            assert all(Path(value).is_relative_to(moved) for value
                       in build.call_args.kwargs["thumbnails"].values())
        legacy = {**package, "video": str(former / "final/clip.mp4")}
        legacy.pop("path_contract")
        file.write_text(json.dumps(legacy), encoding="utf-8")
        assert "VIDEO_PACKAGE_REPACK_REQUIRED" in _cli(moved, "status")[1]["reason"]
        file.write_text(json.dumps(package), encoding="utf-8")
        video = moved / "final/clip.mp4"
        video.write_bytes(b"changed synthetic file")
        assert "SELECTED_VIDEO_CHANGED" in _cli(moved, "status")[1]["reason"]
        video.unlink()
        assert "SELECTED_VIDEO_MISSING" in _cli(moved, "status")[1]["reason"]


def test_video_package_distinguishes_real_display_ratios_and_invalid_geometry():
    import os
    from unittest.mock import patch

    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"PYTHONIOENCODING": "cp1252"}):
        project = Path(tmp) / "画幅 test"
        final = project / "final"
        final.mkdir(parents=True)
        (project / "project.yaml").write_text("account_slug: x-superplay-1024\n", encoding="utf-8")
        for size, aspect in (("144x192", "3:4"), ("144x256", "9:16"),
                             ("144x144", "1:1"), ("256x144", "16:9")):
            path = final / f"{size}.mp4"
            _test_media(path, "green", 1, size=size)
            _select_media(project, path)
            code, plan = _cli(project, "plan")
            assert code == 0 and plan["media"]["aspect"] == aspect, plan
            portrait_mismatches = [row for row in plan["platforms"]
                                   if "ASPECT_MISMATCH" in row["issues"]]
            if aspect == "3:4":
                assert portrait_mismatches, plan

    for stream in ({"width": 1080, "height": 0},
                   {"width": 100, "height": 100, "sample_aspect_ratio": "0:1"},
                   {"width": 100, "height": 100, "sample_aspect_ratio": "x"},
                   {"width": 100, "height": 100, "side_data_list": [{"rotation": 45}]}):
        try:
            video_deliver._strict_display_geometry(stream)
        except (ValueError, ZeroDivisionError):
            pass
        else:
            raise AssertionError(f"{stream} must not claim known geometry")
    assert video_deliver._strict_display_geometry({"width": 144, "height": 192,
            "sample_aspect_ratio": "2:3", "side_data_list": [{"rotation": 90}]}) == (192, 96, "2:1")
    package = video_package.build(project_id="unknown", account={}, platforms=["bilibili"],
                                  media={"width": 1080, "height": 0, "duration_s": 1})
    assert package["media"]["aspect"] == "UNKNOWN"
    assert "ASPECT_UNVERIFIED" in [issue["code"] for issue in package["platforms"][0]["issues"]]


def test_topic_specific_five_platform_handoff_and_stale_copy():
    from contentops.workflow import copy_review
    pids = ["kuaishou", "douyin", "bilibili", "shipinhao", "xiaohongshu_video"]
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text("account_slug: x-superplay-1024\n", encoding="utf-8")
        (project / "final").mkdir()
        (project / "script").mkdir()
        path = project / "final/timing-test.mp4"
        _test_media(path, "blue", 1)
        digest = _select_media(project, path)
        approval = project / "receipts/human-review.json"
        def sign_fixture():
            approval.write_text(json.dumps({**_fixture_binding(project),
                "decision": "APPROVE", "reviewer": "test fixture, not a human acceptance",
                "reviewed_at": "2026-12-24T00:00:00Z", "video_target": "project://final/timing-test.mp4",
                "video_sha256": digest}), encoding="utf-8")
        textfile = project / "script/platform-copy.json"
        docs = {p: {"title": "Git " + p[:8], "description": "Fixture: two parent commits.", "hashtags": ["git"]} for p in pids}
        textfile.write_text(json.dumps(docs), encoding="utf-8")
        sign_fixture()
        # A signed video alone cannot substitute for this episode's signed platform texts.
        _, missing = _cli(project, "plan", "--platforms", "bilibili", "--tid", "231")
        assert "PROJECT_PLATFORM_COPY_REQUIRED" in missing["platforms"][0]["issues"]
        copy_review.decide(project, status_value="APPROVED", reviewer="fixture reviewer", opinion="synthetic only",
                           reviewed_at="2026-12-24T00:00:00Z")
        for pid in pids:
            if pid == "kuaishou":
                sign_fixture()
            code, plan = _cli(project, "plan", "--platforms", pid, "--thumbnails")
            assert code == 0 and [r["platform_id"] for r in plan["platforms"]] == [pid]
            code, packed = _cli(project, "pack", "--platforms", pid, "--thumbnails", "--tid", "231")
            assert code == 0, packed
            rows = json.loads((project / "06_delivery/video-package.json").read_text(encoding="utf-8"))["platforms"]
            assert len(rows) == 1 and rows[0]["metadata"]["title"] == "Git " + pid[:8]
            assert not packed["publish_authorized"] and not packed["production_ready"]
            if pid=="kuaishou":
                from datetime import datetime, timezone
                # Real local silent bits, synthetic named review and a fictional
                # URL only. Never contacted the platform or represented its rights.
                assert packed["video_review"]=="APPROVED_CURRENT_VIDEO"
                assert packed["state"]=="READY_FOR_HANDOFF"
                code,status=_cli(project,"status","--platforms","kuaishou")
                assert code==0 and status["workflow_stage"]=="LOCAL_HANDOFF_READY"
                url="https://www.kuaishou.com/short-video/fixture0000001"
                common=("--platform","kuaishou","--confirmed-by","TEST_FIXTURE_NOT_OWNER",
                        "--published-at",datetime.now(timezone.utc).isoformat(),
                        "--artifact-sha256",digest)
                assert _cli(project,"record",*common,"--url",url)[0]!=0
                assert _cli(project,"record",*common,"--url","https://www.kuaishou.com/","--confirm")[0]!=0
                assert _cli(project,"record",*common,"--url","https://v.kuaishou.com/fake","--confirm")[0]!=0
                code,recorded=_cli(project,"record",*common,"--url",url,"--confirm")
                assert code==0 and recorded["state"]=="PUBLISHED_OPERATOR_RECORDED",recorded
                _,status=_cli(project,"status","--platforms","kuaishou")
                assert status["targets"][0]["publication"]["live_verified"] is False
                assert status["targets"][0]["metrics"]["state"]=="UNKNOWN"
                receipt_path=project/recorded["receipt"]
                original_receipt=receipt_path.read_bytes()
                naive=json.loads(original_receipt);naive["published_at"]="2026-12-24T05:12:00"
                receipt_path.write_text(json.dumps(naive),encoding="utf-8")
                _,stale=_cli(project,"status","--platforms","kuaishou")
                assert stale["targets"][0]["publication"]["state"]=="UNBOUND_OR_STALE"
                assert stale["targets"][0]["metrics"]["state"]=="UNKNOWN"
                receipt_path.write_bytes(original_receipt)
                assert _cli(project,"dispatch","--platforms","kuaishou","--execute")[0]!=0
        # Compatibility entry must call the same packer, not a global platform list or uploader.
        from process_utils import hidden_run
        run = hidden_run([sys.executable, str(ROOT / "scripts/graphic_workflow.py"), "status",
                          "--workflow", "video", "--handoff", "--project", str(project),
                          "--platform", "bilibili", "--tid", "231", "--json"],
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
        packet = json.loads(run.stdout)
        assert run.returncode == 0 and packet["state"] == "LOCAL_HANDOFF_READY", packet
        assert packet["handoff"]["platform_ids"] == ["bilibili"] and not packet["handoff"]["execute"]
        assert not (project / "06_delivery/dispatch-plan.json").exists()
        docs["bilibili"]["title"] = "Attention: a different episode"
        textfile.write_text(json.dumps(docs), encoding="utf-8")
        code, stale = _cli(project, "status")
        assert code == 2 and "STALE_VIDEO_PLATFORM_COPY" in stale["reason"]
        _, stale_copy = _cli(project, "plan", "--platforms", "bilibili")
        assert "PROJECT_PLATFORM_COPY_REQUIRED" in stale_copy["platforms"][0]["issues"]
        copy_review.decide(project, status_value="APPROVED", reviewer="fixture", opinion="second topic fixture",
                           reviewed_at="2026-12-24T00:10:00Z")
        _, ready = _cli(project, "pack", "--platforms", "bilibili", "--tid", "231")
        assert ready["video_review"] == "AWAITING_VIDEO_REVIEW"
        sign_fixture()
        _, ready = _cli(project, "pack", "--platforms", "bilibili", "--tid", "231")
        row = json.loads((project / "06_delivery/bilibili.json").read_text(encoding="utf-8"))
        assert row["metadata"]["title"] == docs["bilibili"]["title"] and ready["video_sha256"] == digest
        assert ready["video_review"] == "APPROVED_CURRENT_VIDEO"
        (project / "project.yaml").write_text("account_slug: x-superplay-future-intelligence\n", encoding="utf-8")
        for verb in ("plan", "pack", "status", "dispatch"):
            code, refused = _cli(project, verb, "--platforms", "bilibili")
            assert code == 2 and "PRODUCTION_CONTEXT_CHANGED" in refused["reason"], refused
        # Even a fresh production for this account does not convert a portrait into native B站.
        _select_media(project, path)
        code, refused = _cli(project, "pack", "--platforms", "bilibili", "--tid", "231")
        assert code == 2 and "VARIANT_SELECTION_REQUIRED" in refused["reason"], refused
        assert _cli(project, "pack", "--platforms", "douyin")[1]["video_review"] != "APPROVED_CURRENT_VIDEO"
        code, refused = _cli(project, "plan", "--platforms", "xhs")
        assert code == 2 and "VIDEO_PLATFORM_NOT_DECLARED" in refused["reason"]


def test_selection_context_matches_the_episode_and_bundle_authority():
    from contentops.workflow.m5_review_stage import delivery_context
    from contentops.content_kernel.handoff import bundle_digest
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        (project / "script").mkdir()
        (project / "receipts").mkdir()
        cfg = project / "project.yaml"
        cfg.write_text("account_slug: x-superplay-1024\n", encoding="utf-8")
        context = delivery_context(project, ROOT)
        assert context and context["bundle"] is None and context["account_dna_sha256"]
        master = project / "script/master.md"
        master.write_text("first episode", encoding="utf-8")
        assert delivery_context(project, ROOT) != context
        missing = project / "receipts/bundle-handoff-video.json"
        cfg.write_text("account_slug: x-superplay-1024\ncontent_bundle: {path: bundle.json}\n", encoding="utf-8")
        assert delivery_context(project, ROOT) is None
        doc = {"bundle_id": "fixture", "document": "version 1"}
        bp = project / "bundle.json"
        bp.write_text(json.dumps(doc), encoding="utf-8")
        missing.write_text(json.dumps({"bundle_id": "fixture", "bundle_sha256": bundle_digest(doc),
                           "bundle_path": "bundle.json", "bundle_scope": "project"}), encoding="utf-8")
        with patch("contentops.content_kernel.handoff.load_bundle", side_effect=lambda p: json.loads(p.read_text())):
            assert delivery_context(project, ROOT)["bundle"]["sha256"] == bundle_digest(doc)
            bp.write_text(json.dumps({**doc, "document": "version 2"}), encoding="utf-8")
            assert delivery_context(project, ROOT) is None


def test_delivery_remeasures_existing_declared_audio_span():
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text("account_slug: x-superplay-1024\n", encoding="utf-8")
        (project / "final").mkdir()
        (project / "script").mkdir()
        source = project / "final/clip.mp4"
        _test_media(source, "green", 1)
        storyboard = project / "script/storyboard.json"
        storyboard.write_text(json.dumps({"shots": []}), encoding="utf-8")
        _select_media(project, source)
        _, first = _cli(project, "pack", "--platforms", "douyin")
        assert first["media"]["video_timeline"]["ok"] and first["media"]["audio_timeline"] is None
        package = project / "06_delivery/video-package.json"
        before = package.read_bytes()
        storyboard.write_text(json.dumps({"shots": [], "bgm": "existing-material-not-in-fixture",
                                         "bgm_volume": 0.25}), encoding="utf-8")
        # Emulate an older STRICT receipt that records the current film but has
        # no new audio-timeline evidence. The real selected MP4 remains silent.
        _select_media(project, source)
        for verb in ("plan", "pack", "status", "dispatch"):
            code, decision = _cli(project, verb, "--platforms", "douyin")
            reason = ("BGM_AUDIO_STREAM_MISSING" if verb in ("plan", "pack")
                      else "STALE_VIDEO_PACKAGE")
            assert code == 2 and reason in decision["reason"], decision
            assert package.read_bytes() == before
        # Emulate an old transport-only package with the current binding but
        # without a real timeline check. Neither resume entry may trust it.
        cached = json.loads(before)
        cached["video_selection"] = video_deliver._production_selection(project)[1]
        package.write_text(json.dumps(cached), encoding="utf-8")
        older = package.read_bytes()
        for verb in ("status", "dispatch"):
            code, refusal = _cli(project, verb, "--platforms", "douyin")
            assert code == 2 and "BGM_AUDIO_STREAM_MISSING" in refusal["reason"], refusal
            assert package.read_bytes() == older
        storyboard.write_text(json.dumps({"shots": [], "bgm": "intentionally-unused",
                                         "bgm_volume": 0}), encoding="utf-8")
        _select_media(project, source)
        _, result = _cli(project, "pack", "--platforms", "douyin")
        assert result["media"]["video_timeline"]["ok"] and result["media"]["audio_timeline"] is None


def test_final_identity_mandatory_for_new_handoff():
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text("account_slug: x-superplay-1024\n", encoding="utf-8")
        (project / "final").mkdir()
        clip = project / "final/clip.mp4"
        _test_media(clip, "blue", 1)
        _select_media(project, clip)
        receipt = project / "receipts/produce-video.json"
        original = json.loads(receipt.read_text())
        for altered in (None, {**original["final_identity"], "video_sha256": "0"*64}):
            receipt.write_text(json.dumps({**original, "final_identity": altered}), encoding="utf-8")
            for command in ("plan", "pack", "status", "dispatch"):
                code, data = _cli(project, command)
                assert code == 2 and "VIDEO_FINAL_IDENTITY_REQUIRED" in data["reason"], data
        receipt.write_text(json.dumps(original), encoding="utf-8")
        assert _cli(project, "plan")[0] == 0


def test_video_draft_flags_cannot_promote_unverified_accounts():
    for pid in video_specs.platform_ids():
        for requested in (True, False):
            result = video_delivery.authorize(pid, package_state="READY_FOR_HANDOFF", execute_requested=True,
                draft_requested=requested, grant={"scope":"draft_only", "platforms": {
                    pid: {"execute": True, "douyin_policy_ack": True}}}, cookie_ready=True)
            assert not result.executable and any("PLATFORM_DRAFT_NOT_VERIFIED" in r for r in result.reasons)


def test_current_metric_index_accepts_zero_rejects_wrong_identity_and_duplicates():
    import csv
    from datetime import datetime, timedelta, timezone
    import platform_learning_loop as learning
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        observation = datetime.now(timezone.utc) - timedelta(minutes=1)
        published = observation - timedelta(hours=24)
        pub = {"content_id":"fixture", "platform":"douyin", "account":"fixture-account",
               "url":"https://www.douyin.com/video/1234567890123456789",
               "published_at":published.isoformat()}
        learning.initialize(directory)
        index = {key:"" for key in learning.INDEX_COLUMNS}
        index.update(content_id=pub["content_id"], platform=pub["platform"], account_alias=pub["account"],
                     content_format="video", post_url=pub["url"], published_at=pub["published_at"],
                     publish_status="reported_published", experiment_id="fixture")
        snapshot = {key:"" for key in learning.SNAPSHOT_COLUMNS}
        snapshot.update(content_id=pub["content_id"], platform=pub["platform"], account_alias=pub["account"],
                        content_format="video", post_url=pub["url"], published_at=pub["published_at"],
                        experiment_id="fixture",window="T+24H",observed_at=observation.isoformat(),
                        data_access="partial",metric_source="native_manual",metric_definition_version="fixture-v1",
                        views_or_reads="0")
        def write(name, fields, entries):
            with (directory/name).open("w", newline="", encoding="utf-8") as f:
                writer=csv.DictWriter(f,fieldnames=fields)
                writer.writeheader()
                writer.writerows(entries)
        write("content-index.csv", learning.INDEX_COLUMNS, [index])
        write("metric-snapshots.csv", learning.SNAPSHOT_COLUMNS, [snapshot])
        state=video_deliver._metric_windows(directory,pub,directory)
        assert state["state"]=="OBSERVED" and state["windows"]["T+24H"]=="OBSERVED",state
        assert state["windows"]["T+72H"]=="NOT_DUE"
        write("metric-snapshots.csv", learning.SNAPSHOT_COLUMNS, [snapshot, snapshot])
        assert video_deliver._metric_windows(directory,pub,directory)["state"]=="RECONCILE"
        write("metric-snapshots.csv", learning.SNAPSHOT_COLUMNS, [{**snapshot,"views_or_reads":""}])
        assert video_deliver._metric_windows(directory,pub,directory)["state"]=="RECONCILE"
        write("content-index.csv", learning.INDEX_COLUMNS, [{**index,"account_alias":"wrong"}])
        assert video_deliver._metric_windows(directory,pub,directory)["state"]=="UNKNOWN"


def test_publication_legacy_url_helper_does_not_accept_homepage_or_invalid_counts():
    for url in ("https://www.douyin.com/","https://v.douyin.com/short"):
        assert not video_delivery.record_publication("douyin",url)["accepted"]
    for value in (-1,float("NaN"),float("inf")):
        result=video_delivery.record_publication("douyin","https://www.douyin.com/video/1234567890123456789",
                                                  metrics={"views":value})
        assert not result["accepted"] or "views" not in result["metrics"]


def _verified_draft_registry(platform_id: str = "shipinhao"):
    """A future/mocked platform registry where draft execution is permitted."""
    from types import SimpleNamespace
    from unittest import mock
    from contentops.platforms import registry as platform_registry

    entries = {platform_id: SimpleNamespace(
        publish_mode="DRAFT_ONLY", draft_support="WEIGHT_PLATFORM_DRAFT")}
    return mock.patch.object(platform_registry, "load_platforms", return_value=entries)


def test_draft_only_grant_requires_the_built_draft_argv() -> None:
    """A draft_only grant must match the actual argv, even on a verified platform."""
    grant = {"scope": "draft_only", "platforms": {"shipinhao": {"execute": True}}}
    with _verified_draft_registry():
        omitted = video_delivery.authorize(
            "shipinhao", package_state="READY_FOR_HANDOFF", execute_requested=True,
            draft_requested=True, grant=grant, cookie_ready=True,
            command=["sau", "tencent", "upload-video", "--file", "v.mp4"])
        assert not omitted.executable, omitted
        assert any("DRAFT_ONLY_COMMAND_UNVERIFIED" in reason for reason in omitted.reasons), omitted.reasons

        with_draft = video_delivery.authorize(
            "shipinhao", package_state="READY_FOR_HANDOFF", execute_requested=True,
            draft_requested=True, grant=grant, cookie_ready=True,
            command=video_delivery.build_command(
                "shipinhao", executable="sau", account="acct", video="v.mp4",
                metadata={"title": "t", "desc": "d", "tags_rendered": "a,b"}, draft=True))
        assert "--draft" in with_draft.command
        assert with_draft.executable, with_draft.reasons

        # An immediate-submit platform never gets --draft from the builder; a
        # draft_only grant must not be allowed to promote it to immediate submit.
        immediate_command = video_delivery.build_command(
            "douyin", executable="sau", account="acct", video="v.mp4",
            metadata={"title": "t", "desc": "d", "tags_rendered": "a,b"}, draft=True)
        assert "--draft" not in immediate_command
        immediate = video_delivery.authorize(
            "douyin", package_state="READY_FOR_HANDOFF", execute_requested=True,
            draft_requested=True,
            grant={"scope": "draft_only",
                   "platforms": {"douyin": {"execute": True, "douyin_policy_ack": True}}},
            cookie_ready=True, command=immediate_command)
        assert not immediate.executable, immediate
        assert any("DRAFT_ONLY_BOUNDARY" in reason for reason in immediate.reasons), immediate.reasons


def test_variant_horizontal_grant_binds_to_resolved_horizontal_bytes() -> None:
    """--variant horizontal verifies the grant against the horizontal file bytes."""
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        (project / "project.yaml").write_text(
            "account_slug: x-superplay-1024\ntarget:\n  platform: bilibili\n"
            "  resolution: 1920x1080\n  native_relayout: true\n", encoding="utf-8")
        (project / "final").mkdir()
        (project / "script").mkdir()
        (project / "script/storyboard.json").write_text('{"size":"1920x1080"}', encoding="utf-8")
        portrait = project / "final/portrait.mp4"
        landscape = project / "final/landscape.mp4"
        _test_media(portrait, "green", 1)
        _test_media(landscape, "blue", 1, size="1920x1080")
        portrait_sha = hashlib.sha256(portrait.read_bytes()).hexdigest()
        horizontal_sha = _select_media(project, landscape)
        assert portrait_sha != horizontal_sha
        qc_path = project / "receipts/qc-report-landscape.json"
        loaded = json.loads(qc_path.read_text(encoding="utf-8"))
        loaded["checks"] = [{"id": "native_storyboard_source_geometry", "ok": True}]
        refreshed = _quality_receipt_fixture(project, landscape, loaded)
        prod = project / "receipts/produce-video.json"
        data = json.loads(prod.read_text(encoding="utf-8"))
        data["quality_evidence"] = refreshed
        prod.write_text(json.dumps(data), encoding="utf-8")
        approval = project / "receipts/human-review.json"
        approval.write_text(json.dumps({**_fixture_binding(project),
            "decision": "APPROVE", "reviewer": "synthetic fixture",
            "reviewed_at": "2026-12-19T00:00:00Z",
            "video_target": "project://final/landscape.mp4",
            "video_sha256": horizontal_sha}), encoding="utf-8")
        code, packed = _cli(project, "pack", "--variant", "horizontal", "--platforms", "bilibili")
        assert code in (0, 2), packed
        assert packed["video_sha256"] == horizontal_sha, packed
        assert packed["variant_selection"]["requested"] == "horizontal", packed
        payloads = []
        for bound_sha, expect_verified in ((portrait_sha, False), (horizontal_sha, True)):
            grant = project / "grant.json"
            grant.write_text(json.dumps({
                "issuer": "founder", "expires_at": "2099-01-01T00:00:00Z",
                "video_sha256": bound_sha, "scope": "draft_only",
                "platforms": {"bilibili": {"execute": True}},
            }), encoding="utf-8")
            code, payload = _cli(project, "dispatch", "--variant", "horizontal",
                                 "--platforms", "bilibili", "--grant", str(grant), "--execute")
            assert code != 0, payload
            assert payload["grant_verified"] is expect_verified, payload
            assert payload["results"][0]["variant"] == "horizontal", payload
            assert payload["results"][0]["outcome"] == video_delivery.REFUSED
            payloads.append(payload)
        assert "GRANT_DIGEST_MISMATCH" in payloads[0]["grant_reasons"], payloads[0]
        assert payloads[1]["grant_reasons"] == [], payloads[1]
        assert payloads[1]["results"][0]["reasons"], payloads[1]


TESTS: List[Tuple[str, Callable[[], None]]] = [
    (name, obj) for name, obj in sorted(globals().items())
    if name.startswith("test_") and callable(obj)
]


def main() -> int:
    failures: List[Tuple[str, str]] = []
    for name, fn in TESTS:
        try:
            fn()
            print(f"[ OK ] {name}")
        except Exception as exc:  # noqa: BLE001
            failures.append((name, repr(exc)))
            print(f"[FAIL] {name}: {exc!r}")
    if failures:
        print(f"\n{len(failures)} test(s) failed")
        return 1
    print(f"\nAll {len(TESTS)} video platform tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
