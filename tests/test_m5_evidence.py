"""Evidence layer: a claim is only as good as the bytes it points at.

These tests cover the two refusals that matter more than the happy path:

- an artifact whose permission does not allow citation cannot back a claim,
  even when the quote is present;
- a claim whose quote no longer occurs in the artifact is an assertion, not
  evidence, and `verify()` says so instead of passing quietly.

They also cover the M5 stage guards (asset hash drift, undeclared asset, unknown
claim, duplicated line) and the SRT→ASS timestamp format, which is what decides
whether a burned subtitle actually appears on the frame it was written for.

Everything here is offline: no ffmpeg, no network, no provider.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import List
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.evidence import (  # noqa: E402
    CLAIM_SCHEMA,
    ClaimLedger,
    ClaimLedgerError,
    SourceArtifact,
    SourceArtifactError,
    build_artifacts,
)
from contentops.media.asset_execution import (  # noqa: E402
    OUTCOME_MISSING_REAL_ASSET,
    OUTCOME_NEEDS_CAPTURE,
    OUTCOME_OK,
    AssetExecutionRouter,
    ExecutionContext,
)
from contentops.media.asset_planner import AssetPlanner, PlanRequest  # noqa: E402
from contentops.media.fingerprint import sha256_file  # noqa: E402
from contentops.media.image_contract import AssetKind, EvidenceUse  # noqa: E402
from contentops.media.media_envelope import (  # noqa: E402
    MediaAssetEnvelope,
    MediaModality,
)
from contentops.media.media_validation import (  # noqa: E402
    IMPORT_SCHEMA,
    validate_media_asset,
)
import assemble_easel  # noqa: E402
import m5_production  # noqa: E402

WORKROOT = ROOT / ".verify-tmp" / "m5-tests"

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
MP4_MAGIC = b"\x00\x00\x00\x18ftypmp42"


def _png_bytes(marker: bytes) -> bytes:
    return PNG_MAGIC + marker


def _write_import_receipt(asset: Path) -> dict:
    receipt = {
        "schema": IMPORT_SCHEMA,
        "record_type": "media_import",
        "output_sha256": hashlib.sha256(asset.read_bytes()).hexdigest(),
        "fingerprint": "f" * 64,
        "generated": False,
        "evidence_capable": False,
        "production_ready": False,
        "human_review": "PENDING_FOUNDER_REVIEW",
    }
    asset.with_name(asset.name + ".receipt.json").write_text(
        json.dumps(receipt), encoding="utf-8")
    return receipt


def test_workbench_composer_requires_a_verified_overlay():
    import resolve_easel

    with tempfile.TemporaryDirectory() as tmp:
        candidate = Path(tmp) / "candidate"
        script = (candidate / "skills" / "builtin" / "auto-short-video"
                  / "scripts" / "assemble.py")
        script.parent.mkdir(parents=True)
        script.write_text("# verified fixture\n", encoding="utf-8")
        with mock.patch.object(resolve_easel, "resolve_easel_workbench", return_value={
                "status": "OK", "easel_dir": str(candidate)}):
            # The resolver returns a resolved path; a Windows runner hands back an 8.3
            # short form of the temp directory, so both sides must be resolved.
            assert assemble_easel._upstream_assemble(
                workbench_runtime=True) == script.resolve()
        with mock.patch.object(resolve_easel, "resolve_easel_workbench", return_value={
                "status": "BLOCKED", "reasons": ["extra file"]}):
            try:
                assemble_easel._upstream_assemble(workbench_runtime=True)
            except RuntimeError as exc:
                assert "not verified" in str(exc)
            else:
                raise AssertionError("mismatched candidate must not reach composer")


def test_default_composer_still_resolves_only_the_production_pin():
    import resolve_easel

    with tempfile.TemporaryDirectory() as tmp:
        easel_root = Path(tmp) / "pinned"
        expected = (easel_root / "skills" / "openclaw" / "auto-short-video"
                    / "scripts" / "assemble.py")
        expected.parent.mkdir(parents=True)
        expected.write_text("# pinned fixture\n", encoding="utf-8")
        with mock.patch.object(resolve_easel, "resolve_easel", return_value={
                "status": "OK", "easel_dir": str(easel_root)}):
            actual = assemble_easel._upstream_assemble()
        assert actual == expected.resolve()


def test_workbench_resolver_requires_generated_profile_overlay_verification():
    import resolve_easel
    import verify_easel_runtime
    from contentops.easel import pins

    declared = pins.workbench()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "runtime").mkdir()
        record = root / "runtime" / "easel-workbench-overlay.json"
        record.write_text(json.dumps({
            "schema": "contentops.easel-workbench-overlay/v1",
            "upstream": {"repo": declared.repo, "commit": declared.commit},
        }), encoding="utf-8")
        (root / "scripts").mkdir()
        (root / "scripts" / "verify_easel_runtime.py").write_text("# verifier fixture")
        candidate = root / "candidate"
        candidate.mkdir()
        with mock.patch.object(verify_easel_runtime, "verify_overlay", return_value={
                "status": "VERIFIED", "workbench_path": str(candidate),
                "expected_commit": declared.commit,
                "expected_tag": declared.tag}) as verifier:
            resolved = resolve_easel.resolve_easel_workbench(root)
        assert resolved["status"] == "OK", resolved
        assert Path(resolved["easel_dir"]) == candidate
        verifier.assert_called_once_with(
            record_path=record.resolve(), profile_mode="generated")

        with mock.patch.object(verify_easel_runtime, "verify_overlay", return_value={
                "status": "MISMATCH", "reason": "extra file"}):
            blocked = resolve_easel.resolve_easel_workbench(root)
        assert blocked["status"] == "BLOCKED"
        assert blocked["reasons"] == ["extra file"]

        # The overlay must name the engine the registry declares. A record that
        # points somewhere else is refused before any verification runs.
        record.write_text(json.dumps({
            "schema": "contentops.easel-workbench-overlay/v1",
            "upstream": {"repo": declared.repo, "commit": "f" * 40},
        }), encoding="utf-8")
        drifted = resolve_easel.resolve_easel_workbench(root)
        assert drifted["status"] == "BLOCKED", drifted
        assert "workbench identity" in drifted["reasons"][0], drifted["reasons"]


def _tmpdir() -> Path:
    WORKROOT.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(dir=WORKROOT))


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _ledger(claims: List[dict]) -> ClaimLedger:
    return ClaimLedger.from_payload({"schema": CLAIM_SCHEMA, "claims": claims})


def _raises(exc, fn, *args, **kwargs) -> str:
    try:
        fn(*args, **kwargs)
    except exc as error:
        return str(error)
    raise AssertionError(f"expected {exc.__name__} from {getattr(fn, '__name__', fn)}")


# --- artifacts ---------------------------------------------------------------


def test_artifact_hashes_bytes_and_records_permission() -> None:
    work = _tmpdir()
    source = _write(work / "note.md", "Easel is pinned at v0.2.1.\n")
    artifact = SourceArtifact.from_path(
        id="note", source_type="repo_doc", title="note", path=source,
        repo_root=ROOT, permission="CREATED_BY_OWNER",
    )
    assert artifact.evidence_capable is True
    assert artifact.bytes == source.stat().st_size
    assert len(artifact.sha256) == 64
    assert artifact.path.endswith("note.md")
    assert artifact.text(ROOT) == "Easel is pinned at v0.2.1.\n"
    print("[ok] 1. an owned artifact is hashed and marked evidence-capable")


def test_permission_none_is_not_evidence_capable() -> None:
    work = _tmpdir()
    source = _write(work / "stock.md", "some footage\n")
    artifact = SourceArtifact.from_path(
        id="stock", source_type="stock", title="stock", path=source,
        repo_root=ROOT, permission="NONE",
    )
    assert artifact.evidence_capable is False, "NONE must never back a claim"
    print("[ok] 2. permission NONE is hashed but cannot back a claim")


def test_artifact_outside_the_repository_is_refused() -> None:
    work = _tmpdir()
    source = _write(work / "outside.md", "x")
    outside = ROOT.parent / "definitely-not-inside-the-repo.md"
    outside.write_text("x", encoding="utf-8")
    try:
        message = _raises(
            SourceArtifactError, SourceArtifact.from_path,
            id="out", source_type="repo_doc", title="out", path=outside,
            repo_root=work, permission="OWNED",
        )
        assert "outside the repository" in message
    finally:
        outside.unlink(missing_ok=True)
    assert source.exists()
    print("[ok] 3. a source outside the repository is refused")


def test_missing_file_and_unknown_permission_are_refused() -> None:
    work = _tmpdir()
    _raises(
        SourceArtifactError, SourceArtifact.from_path,
        id="gone", source_type="repo_doc", title="gone", path=work / "gone.md",
        repo_root=ROOT, permission="OWNED",
    )
    real = _write(work / "real.md", "x")
    _raises(
        SourceArtifactError, SourceArtifact.from_path,
        id="bad", source_type="repo_doc", title="bad", path=real,
        repo_root=ROOT, permission="MAYBE",
    )
    print("[ok] 4. a missing file and an unknown permission are both refused")


def test_verify_bytes_detects_a_single_byte_change() -> None:
    work = _tmpdir()
    source = _write(work / "note.md", "abcdef\n")
    artifact = SourceArtifact.from_path(
        id="note", source_type="repo_doc", title="note", path=source,
        repo_root=ROOT, permission="OWNED",
    )
    assert artifact.verify_bytes(ROOT) is True
    source.write_text("abcdef!\n", encoding="utf-8")
    assert artifact.verify_bytes(ROOT) is False, "one extra byte must invalidate the artifact"
    print("[ok] 5. verify_bytes notices a one-byte change")


def test_build_artifacts_rejects_duplicates_and_incomplete_refs() -> None:
    work = _tmpdir()
    source = _write(work / "a.md", "a\n")
    ref = {"id": "a", "type": "repo_doc", "title": "a",
           "path": str(source.relative_to(ROOT)), "permission": "OWNED"}
    built = build_artifacts([ref], repo_root=ROOT)
    assert set(built) == {"a"}
    message = _raises(SourceArtifactError, build_artifacts, [ref, ref], repo_root=ROOT)
    assert "duplicate" in message
    incomplete = {k: v for k, v in ref.items() if k != "permission"}
    message = _raises(SourceArtifactError, build_artifacts, [incomplete], repo_root=ROOT)
    assert "missing" in message.lower() or "misses" in message.lower()
    print("[ok] 6. duplicate ids and incomplete source refs are refused")


# --- claims ------------------------------------------------------------------


def test_valid_claim_verifies_with_a_verbatim_quote() -> None:
    work = _tmpdir()
    source = _write(work / "rules.md", "**No auto-upgrade.** Upstream upgrades require Founder approval.")
    artifacts = build_artifacts(
        [{"id": "rules", "type": "repo_doc", "title": "rules",
          "path": str(source.relative_to(ROOT)), "permission": "CREATED_BY_OWNER"}],
        repo_root=ROOT,
    )
    ledger = _ledger([{"id": "no_upgrade", "text": "no auto upgrade",
                       "artifacts": ["rules"], "quotes": ["No auto-upgrade."]}])
    assert ledger.verify(artifacts, ROOT) == []
    print("[ok] 7. a claim with a verbatim quote verifies clean")


def test_claim_without_a_matching_quote_is_reported() -> None:
    work = _tmpdir()
    source = _write(work / "rules.md", "nothing about upgrades here")
    artifacts = build_artifacts(
        [{"id": "rules", "type": "repo_doc", "title": "rules",
          "path": str(source.relative_to(ROOT)), "permission": "OWNED"}],
        repo_root=ROOT,
    )
    ledger = _ledger([{"id": "no_upgrade", "text": "no auto upgrade",
                       "artifacts": ["rules"], "quotes": ["No auto-upgrade."]}])
    problems = ledger.verify(artifacts, ROOT)
    assert any("no quote occurs" in p for p in problems), problems
    print("[ok] 8. a claim whose quote is absent is reported, not accepted")


def test_claim_cannot_cite_a_non_evidence_artifact() -> None:
    work = _tmpdir()
    source = _write(work / "stock.md", "No auto-upgrade.")
    artifacts = build_artifacts(
        [{"id": "stock", "type": "stock", "title": "stock",
          "path": str(source.relative_to(ROOT)), "permission": "NONE"}],
        repo_root=ROOT,
    )
    ledger = _ledger([{"id": "c", "text": "t", "artifacts": ["stock"], "quotes": ["No auto-upgrade."]}])
    problems = ledger.verify(artifacts, ROOT)
    assert any("cannot back a claim" in p for p in problems), problems
    print("[ok] 9. permission NONE is refused even when the quote matches")


def test_claim_citing_unknown_or_changed_artifacts_is_reported() -> None:
    work = _tmpdir()
    source = _write(work / "rules.md", "upgrade needs approval")
    artifacts = build_artifacts(
        [{"id": "rules", "type": "repo_doc", "title": "rules",
          "path": str(source.relative_to(ROOT)), "permission": "OWNED"}],
        repo_root=ROOT,
    )
    ledger = _ledger([{"id": "c", "text": "t", "artifacts": ["ghost"], "quotes": ["approval"]}])
    assert any("unknown artifact" in p for p in ledger.verify(artifacts, ROOT))

    source.write_text("changed after the artifact was built", encoding="utf-8")
    ledger = _ledger([{"id": "c", "text": "t", "artifacts": ["rules"], "quotes": ["approval"]}])
    problems = ledger.verify(artifacts, ROOT)
    assert any("bytes changed" in p for p in problems), problems
    print("[ok] 10. unknown artifacts and post-hoc edits are both reported")


def test_malformed_ledgers_are_refused() -> None:
    _raises(ClaimLedgerError, ClaimLedger.from_payload, {"schema": "wrong", "claims": []})
    _raises(ClaimLedgerError, _ledger, [{"id": "a", "text": "", "artifacts": ["x"]}])
    _raises(ClaimLedgerError, _ledger, [{"id": "a", "text": "t", "artifacts": []}])
    _raises(ClaimLedgerError, _ledger, [
        {"id": "a", "text": "t", "artifacts": ["x"]},
        {"id": "a", "text": "u", "artifacts": ["y"]},
    ])
    print("[ok] 11. wrong schema, empty text, no artifact and duplicate ids are refused")


def test_require_used_names_claims_the_script_never_cites() -> None:
    ledger = _ledger([
        {"id": "used", "text": "t", "artifacts": ["x"], "quotes": ["q"]},
        {"id": "forgotten", "text": "t", "artifacts": ["x"], "quotes": ["q"]},
    ])
    assert ledger.require_used({"used"}) == ["forgotten"]
    assert ledger.require_used({"used", "forgotten"}) == []
    print("[ok] 12. a claim the script never cites is named")


# --- M5 stage guards ---------------------------------------------------------


def _project() -> Path:
    work = _tmpdir()
    _write(work / "sources" / "assets.json", json.dumps({"schema": "contentops.m5-assets/v1", "assets": []}))
    return work


def test_stage_assets_refuses_hash_drift() -> None:
    work = _project()
    asset = _write(work / "card.png", "not really a png")
    manifest = {"schema": "contentops.m5-assets/v1", "assets": [{
        "id": "card", "repo_path": str(asset.relative_to(ROOT)),
        "sha256": "0" * 64, "type": "REAL_SCREENSHOT", "permission": "CREATED_BY_OWNER",
    }]}
    _write(work / "sources" / "assets.json", json.dumps(manifest))
    message = _raises(m5_production.M5Blocked, m5_production.stage_assets, work)
    assert "sha256" in message
    print("[ok] 13. an asset whose bytes drifted is refused before it is used")


def test_stage_assets_refuses_a_path_outside_the_repository() -> None:
    work = _project()
    manifest = {"schema": "contentops.m5-assets/v1", "assets": [{
        "id": "card", "repo_path": "../outside.png",
        "sha256": "0" * 64, "type": "REAL_SCREENSHOT", "permission": "CREATED_BY_OWNER",
    }]}
    _write(work / "sources" / "assets.json", json.dumps(manifest))
    message = _raises(m5_production.M5Blocked, m5_production.stage_assets, work)
    assert "escapes the repository" in message
    print("[ok] 14. an asset path outside the repository is refused")


def _script_project(lines: List[dict], claims: List[dict]) -> Path:
    work = _project()
    _write(work / "script" / "script.json",
           json.dumps({"schema": m5_production.SCRIPT_SCHEMA, "lines": lines}))
    _write(work / "script" / "claims.json",
           json.dumps({"schema": "contentops.claim-ledger/v1", "claims": claims}))
    return work


def test_stage_compose_preserves_previous_output_and_writes_engine_receipt() -> None:
    project = _project()
    final = project / "final" / "sample.mp4"
    final.parent.mkdir(parents=True)
    final.write_bytes(b"previous render")
    engine = {
        "engine_id": "easel-v030", "tag": "v0.3.0", "commit": "abc123",
        "tree_sha256": "f" * 64, "layout": "builtin",
    }

    import hashlib
    delivered = b"new synthetic composition fixture"
    storyboard = project / "script" / "storyboard.json"
    storyboard.parent.mkdir(parents=True, exist_ok=True)
    storyboard.write_bytes(b"{}")
    attempt = {
        "run_id": "1" * 32, "returncode": 0,
        "upstream_output_state": "CURRENT_ATTEMPT_FILE", "promotion": "PROMOTED",
        "storyboard_sha256": hashlib.sha256(storyboard.read_bytes()).hexdigest(),
        "render_plan_sha256": "3" * 64,
        "upstream_video_sha256": "4" * 64, "output_sha256": hashlib.sha256(delivered).hexdigest(),
    }

    def compose(current_project: Path, *, out_name: str) -> dict:
        backup = current_project / "final" / "sample-before-avatar-refresh.mp4"
        assert backup.read_bytes() == b"previous render"
        assert out_name == "sample"
        final.write_bytes(delivered)
        return {
            "status": "OK", "video": str(final), "subtitles_burned": True,
            "upstream": "skills/builtin/auto-short-video/scripts/assemble.py",
            "easel": engine, "compose_attempt": attempt,
        }

    with mock.patch.object(assemble_easel, "run", side_effect=compose):
        result = m5_production.stage_compose(project, "sample")

    expected = {
        "status": "OK", "video": "project://final/sample.mp4",
        "subtitles_burned": True,
        "upstream": "easel@v0.3.0:skills/builtin/auto-short-video/scripts/assemble.py",
        "easel": engine, "compose_attempt": attempt,
    }
    assert result == expected
    assert json.loads((project / "receipts" / "compose.json").read_text(
        encoding="utf-8")) == expected


def test_stage_compose_rejects_old_file_and_changed_bytes_even_on_ok() -> None:
    project = _project()
    final = project / "final" / "sample.mp4"
    final.parent.mkdir(parents=True)
    prior = b"previous fixture"
    final.write_bytes(prior)
    fake = {"status": "OK", "video": str(final)}
    for attempt in (None, {
            "run_id": "a" * 32, "returncode": 0,
            "upstream_output_state": "CURRENT_ATTEMPT_FILE", "promotion": "PROMOTED",
            "storyboard_sha256": "b" * 64, "render_plan_sha256": "c" * 64,
            "upstream_video_sha256": "d" * 64, "output_sha256": "e" * 64}):
        with mock.patch.object(assemble_easel, "run", return_value={**fake, "compose_attempt": attempt}):
            message = _raises(m5_production.M5Blocked, m5_production.stage_compose, project, "sample")
        assert "M5_COMPOSE_ATTEMPT_IDENTITY_REQUIRED" in message
        receipt = json.loads((project / "receipts" / "compose.json").read_text(encoding="utf-8"))
        assert receipt["status"] == "BLOCKED" and final.read_bytes() == prior


def test_stage_compose_records_blocked_receipt_before_refusing() -> None:
    project = _project()
    with mock.patch.object(assemble_easel, "run", return_value={
            "status": "BLOCKED", "reason": "storyboard missing", "easel": {
                "engine_id": "easel-v030", "tag": "v0.3.0",
                "commit": "abc123", "tree_sha256": "f" * 64,
                "layout": "builtin",
            }}):
        message = _raises(m5_production.M5Blocked, m5_production.stage_compose,
                          project, "sample")
    assert "compose: storyboard missing" in message
    receipt = json.loads((project / "receipts" / "compose.json").read_text(
        encoding="utf-8"))
    assert receipt["status"] == "BLOCKED"
    assert receipt["reason"] == "storyboard missing"


def test_complete_m5_aborts_required_avatar_failure_and_rejects_later_identity_drift() -> None:
    import hashlib
    from contentops.workflow.m5_transaction import production, VideoTransactionError
    project = _project()
    slug = project.name
    (project / "script").mkdir(exist_ok=True)
    storyboard = project / "script/storyboard.json"
    storyboard.write_text('{"shots":[]}', encoding="utf-8")
    video = project / "final" / f"{slug}.mp4"
    video.parent.mkdir(exist_ok=True)
    receipts = project / "receipts"
    receipts.mkdir(exist_ok=True)
    review_path = receipts / "human-review.json"
    previous, prior_review = b"prior approved fixture", b'{"review":"prior fixture"}'
    current = b"new staged fixture"
    sha = hashlib.sha256(current).hexdigest()
    story_sha = hashlib.sha256(storyboard.read_bytes()).hexdigest()
    for failure, expected, allowed_calls in (
            ("avatar_error", "fixture postprocess failed", ["compose", "_compose_avatar_bookends"]),
            ("avatar_no_output", "VIDEO_AVATAR_POSTPROCESS_NOT_COMPLETE", ["compose", "_compose_avatar_bookends"]),
            ("wrong_qc", "VIDEO_FINAL_QC_IDENTITY_MISMATCH", ["compose", "qc"]),
            ("wrong_visual", "VIDEO_FINAL_VISUAL_IDENTITY_MISMATCH", ["compose", "qc", "visual_qc"]),
            ("wrong_review", "VIDEO_FINAL_REVIEW_IDENTITY_MISMATCH", ["compose", "qc", "visual_qc", "human_review_package"]),
            ("", None, ["compose", "qc", "visual_qc", "human_review_package"])):
        video.write_bytes(previous)
        review_path.write_bytes(prior_review)
        calls = []
        stages = {}
        def run_stage(name, stage, *args, **kwargs):
            calls.append(name)
            if name == "compose":
                # Test the actual final-stage orchestration with a declared
                # successful composer output; no audible media or provider.
                video.write_bytes(current)
                return {"video": f"project://final/{slug}.mp4",
                        "compose_attempt": {
                            "run_id": "a"*32, "returncode": 0,
                            "upstream_output_state": "CURRENT_ATTEMPT_FILE",
                            "promotion": "PROMOTED", "output_sha256": sha,
                            "storyboard_sha256": story_sha}}
            if name == "_compose_avatar_bookends":
                if failure == "avatar_error":
                    raise m5_production.M5Blocked("fixture postprocess failed")
                return {"state": "BLOCKED"}
            if name == "qc":
                return {"report": {"schema": "contentops.qc-canonical/v1", "currency": "CURRENT",
                                   "overall": "PASS", "graded_target": f"project://final/{slug}.mp4",
                                   "graded_video_sha256": "0"*64 if failure=="wrong_qc" else sha,
                                   "checks": [], "m5_checks": {"audio_stream": True}}}
            if name == "visual_qc":
                from test_video_platforms import _quality_receipt_fixture
                _quality_receipt_fixture(project, video)
                return {"state": "PASS", "gate_light": "green",
                        "video_sha256": "0"*64 if failure=="wrong_visual" else sha}
            if name == "human_review_package":
                result = stage(*args, **kwargs)
                return ({**result, "final_identity": {}} if failure=="wrong_review" else result)
            raise AssertionError(name)
        avatar = {"state":"READY"} if failure.startswith("avatar") else None
        try:
            with production(project, slugs=(slug,)), mock.patch.object(m5_production, "_has_audio", return_value=True):
                identity, review = m5_production._complete_video_run(project, slug, run_stage, stages, avatar)
                if failure:
                    raise AssertionError("failed stage reached approval")
        except (m5_production.M5Blocked, VideoTransactionError) as error:
            assert expected and expected in str(error), (failure, error)
            assert video.read_bytes() == previous and review_path.read_bytes() == prior_review
        else:
            assert identity["video_sha256"] == sha
            assert review["video_sha256"] == sha and review["decision"] is None
        assert calls == allowed_calls, (failure, calls)


def test_avatar_declared_horizontal_blocks_before_media_processing():
    from contentops.workflow.m5_avatar_stage import require_portrait_target, compose_avatar_bookends
    import tempfile
    from process_utils import hidden_run

    for config in ({"target": {"native_relayout": True}}, {"target": {"resolution":"1920x1080"}}):
        try:
            require_portrait_target(config, m5_production.M5Blocked)
        except m5_production.M5Blocked as exc:
            assert "AVATAR_NATIVE_HORIZONTAL_UNSUPPORTED" in str(exc)
        else:
            raise AssertionError("horizontal request would use portrait adapter")
    with tempfile.TemporaryDirectory() as td:
        project = Path(td)
        final = project / "final"; final.mkdir()
        video = final / "wide.mp4"
        proc = hidden_run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i",
                           "testsrc2=s=256x144:r=12:d=1","-an","-c:v","libx264","-threads","1",str(video)],timeout=30)
        assert proc.returncode == 0, proc.stderr
        before = video.read_bytes()
        def forbidden(*args, **kwargs):
            raise AssertionError("portrait concat must not execute on horizontal media")
        with mock.patch.object(m5_production, "_has_audio", return_value=False):
            try:
                compose_avatar_bookends(project,"wide",{
                    "state":"READY","intro":{"video":video},"outro":{"video":video}},
                    video,repo_root=ROOT,blocked_error=m5_production.M5Blocked,
                    write_json=forbidden,read_json_or_none=forbidden,
                    sha256=m5_production._sha256,logical_path=m5_production._logical_path,
                    hidden_run=forbidden)
            except m5_production.M5Blocked as exc:
                assert "AVATAR_PORTRAIT_GEOMETRY_REQUIRED" in str(exc)
            else:
                raise AssertionError("horizontal video was admitted")
        assert video.read_bytes() == before


def test_avatar_final_identity_keeps_base_lineage():
    import hashlib
    from contentops.workflow.m5_transaction import final_identity, check_final, VideoTransactionError
    project = _project()
    (project / "final").mkdir(exist_ok=True)
    (project / "script").mkdir(exist_ok=True)
    story = project / "script/storyboard.json"; story.write_bytes(b"{}")
    base = project / "final/base.mp4"; base.write_bytes(b"subject media fixture")
    final = project / "final/sample.mp4"; final.write_bytes(b"combined media fixture")
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    compose = {"compose_attempt":{"promotion":"PROMOTED","upstream_output_state":"CURRENT_ATTEMPT_FILE",
                                "returncode":0,"run_id":"a"*32,"output_sha256":sha(base),
                                "storyboard_sha256":sha(story)}}
    avatar = {"state":"COMPOSED","video":"project://final/sample.mp4",
              "main_only":"project://final/base.mp4","base_sha256":sha(base),
              "video_sha256":sha(final),"intro_sha256":"b"*64,"outro_sha256":"c"*64}
    identity = final_identity(project,"sample",compose,avatar)
    assert check_final(project,identity,identity["target"])
    base.write_bytes(b"changed subject media")
    assert not check_final(project,identity,identity["target"])
    try:
        final_identity(project,"sample",compose,avatar)
    except VideoTransactionError as exc:
        assert "VIDEO_FINAL_AVATAR_IDENTITY_REQUIRED" in str(exc)
    else:
        raise AssertionError("stale avatar main-only body accepted")


def _run_visual_qc_stage(project: Path, *, extraction_failures: int, horizontal: bool = False, stale: bool = False) -> dict:
    video = project / "final" / "sample.mp4"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"fixture video bytes")
    receipts = project / "receipts"
    receipts.mkdir(parents=True, exist_ok=True)
    contact_sheet = receipts / "visual-contact-sheet.png"
    contact_sheet.write_bytes(b"contact sheet fixture")
    if horizontal:
        (project / "project.yaml").write_text("target:\n  platform: bilibili\n  resolution: 1920x1080\n  native_relayout: true\n", encoding="utf-8")
        story = project / "script/storyboard.json"
        story.parent.mkdir(parents=True, exist_ok=True)
        story.write_text('{"size":"1920x1080"}', encoding="utf-8")
    runtime = project / "fake-huashu"
    gate_script = runtime / "scripts" / "film_gate.py"
    gate_script.parent.mkdir(parents=True, exist_ok=True)
    gate_script.write_text("# fixture", encoding="utf-8")

    def grade(*args, **kwargs):
        import hashlib
        payload = {"status": "PASS", "video": str(video),
            "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
            "contact_sheet": str(contact_sheet),
            "contact_sheet_sha256": hashlib.sha256(contact_sheet.read_bytes()).hexdigest(),
            "summary": {"extraction_failures": extraction_failures}}
        (receipts / "visual-qc.json").write_text(json.dumps(payload), encoding="utf-8")
        return {} if stale else payload

    def hidden_run(command, **_kwargs):
        assert command[command.index("--vertical") + 1] == ("no" if horizontal else "yes"), command
        return type("R", (), {
            "returncode": 0,
            "stdout": json.dumps({"gate_light": "green", "verdict": "green"}),
            "stderr": "",
        })()

    import qc_visual
    import contentops.media.huashu_runtime as huashu_runtime
    with mock.patch.object(huashu_runtime, "find_runtime", return_value=runtime):
        with mock.patch.object(qc_visual, "qc_visual", side_effect=grade):
            with mock.patch.object(m5_production, "hidden_run", side_effect=hidden_run):
                return m5_production.stage_visual_qc(project, "sample")


def test_stage_visual_qc_binds_pass_to_video_and_keeps_review_pending() -> None:
    project = _project()
    result = _run_visual_qc_stage(project, extraction_failures=0)
    assert result["state"] == "PASS"
    assert result["production_ready"] is False
    assert result["publish_authorized"] is False
    assert result["human_review"] == "PENDING_FOUNDER_REVIEW"
    assert len(result["video_sha256"]) == 64
    saved = json.loads((project / "receipts" / "visual-gate.json").read_text(
        encoding="utf-8"))
    assert saved == result
    print("[ok] visual PASS is video-bound and never replaces founder review")


def test_visual_gate_uses_native_horizontal_target():
    result = _run_visual_qc_stage(_project(), extraction_failures=0, horizontal=True)
    assert result["target_orientation"] == "horizontal" and result["state"] == "PASS"


def test_visual_gate_rejects_retained_receipt_after_empty_success():
    project = _project()
    message = _raises(m5_production.M5Blocked, _run_visual_qc_stage, project,
                      extraction_failures=0, stale=True)
    assert "visual motion gate BLOCKED" in message


def test_stage_visual_qc_blocks_incomplete_frame_sampling_even_on_gate_pass() -> None:
    project = _project()
    message = _raises(m5_production.M5Blocked, _run_visual_qc_stage,
                      project, extraction_failures=4)
    assert "visual motion gate BLOCKED" in message
    saved = json.loads((project / "receipts" / "visual-gate.json").read_text(
        encoding="utf-8"))
    assert saved["state"] == "BLOCKED"
    assert saved["frame_sampling_failures"] == 4
    print("[ok] incomplete frame sampling blocks an otherwise green visual gate")



def test_stage_script_refuses_unknown_claim_and_undeclared_asset() -> None:
    work = _script_project(
        [{"id": "l1", "claim": "ghost", "narration": "n", "caption": "c", "asset_id": "card"}],
        [{"id": "real", "text": "t", "artifacts": ["a"], "quotes": ["q"]}],
    )
    ledger = _ledger([{"id": "real", "text": "t", "artifacts": ["a"], "quotes": ["q"]}])
    message = _raises(m5_production.M5Blocked, m5_production.stage_script, work, ledger, {})
    assert "unknown claims" in message

    work = _script_project(
        [{"id": "l1", "claim": "real", "narration": "n", "caption": "c", "asset_id": "ghost"}],
        [{"id": "real", "text": "t", "artifacts": ["a"], "quotes": ["q"]}],
    )
    message = _raises(m5_production.M5Blocked, m5_production.stage_script, work, ledger, {})
    assert "not in sources/assets.json" in message
    print("[ok] 15. an unknown claim and an undeclared asset are both refused")


def test_stage_script_writes_the_legacy_check_and_source_bound_master() -> None:
    lines = [{"id": "line-1", "claim": "claim-1", "narration": "A sourced line",
              "caption": "字幕", "asset_id": "card-1"}]
    claim = {"id": "claim-1", "text": "A verified claim",
             "artifacts": ["source-1"], "quotes": ["quoted text"]}
    work = _script_project(lines, [claim])
    _write(work / "sources" / "source-refs.json", json.dumps({
        "schema": m5_production.SOURCE_REFS_SCHEMA,
        "refs": [{"id": "source-1", "path": "docs/INDEX.md",
                  "url": "https://example.invalid/source", "title": "Source ] title"}],
    }))
    result = m5_production.stage_script(
        work, _ledger([claim]), {"card-1": {"repo_path": "scripts/qc_video.py"}})

    assert result["lines"] == 1
    assert result["script"]["lines"] == lines
    assert json.loads((work / "receipts" / "script-check.json").read_text(
        encoding="utf-8")) == {
            "schema": "contentops.m5-script-check/v1", "ok": True,
            "lines": 1, "claims_cited": ["claim-1"], "claims_unused": []}
    master = (work / "script" / "master.md").read_text(encoding="utf-8")
    assert "[Source \\] title](<https://example.invalid/source>)" in master
    assert "| line-1 | A sourced line | 字幕 |" in master
    print("[ok] script success preserves receipt and source-bound reviewer copy")


def test_stage_script_refuses_duplicate_ids_and_empty_narration() -> None:
    ledger = _ledger([{"id": "real", "text": "t", "artifacts": ["a"], "quotes": ["q"]}])
    assets = {"card": {"repo_path": "scripts/qc_video.py", "type": "REAL_SCREENSHOT"}}
    work = _script_project(
        [{"id": "l1", "claim": "real", "narration": "n", "caption": "c", "asset_id": "card"},
         {"id": "l1", "claim": "real", "narration": "n", "caption": "c", "asset_id": "card"}],
        [{"id": "real", "text": "t", "artifacts": ["a"], "quotes": ["q"]}],
    )
    _raises(m5_production.M5Blocked, m5_production.stage_script, work, ledger, assets)

    work = _script_project(
        [{"id": "l1", "claim": "real", "narration": "   ", "caption": "c", "asset_id": "card"}],
        [{"id": "real", "text": "t", "artifacts": ["a"], "quotes": ["q"]}],
    )
    message = _raises(m5_production.M5Blocked, m5_production.stage_script, work, ledger, assets)
    assert "narration is empty" in message
    print("[ok] 16. duplicate line ids and empty narration are refused")


def test_stage_subtitles_writes_legacy_srt_and_receipt() -> None:
    work = _project()
    script = {"lines": [{"id": "l1", "caption": "字幕行"}]}
    narration = {"duration_s": 1.0, "lines": [{"start": 0.0, "duration": 0.9}]}

    result = m5_production.stage_subtitles(work, script, narration)

    assert result == {
        "schema": "contentops.m5-subtitles/v1",
        "path": "assets/captions/default.srt",
        "cues": 1,
        "coverage_ratio": 0.9,
        "audio_duration_s": 1.0,
    }
    assert (work / result["path"]).read_text(encoding="utf-8") == (
        "1\n00:00:00,000 --> 00:00:00,900\n字幕行\n"
    )
    assert json.loads((work / "receipts" / "subtitles.json").read_text(
        encoding="utf-8")) == result
    print("[ok] subtitles success preserves SRT and receipt contracts")


def test_stage_subtitles_refuses_poor_coverage() -> None:
    work = _project()
    script = {"lines": [{"id": "l1", "caption": "一"},
                        {"id": "l2", "caption": "二"}]}
    narration = {"duration_s": 100.0,
                 "lines": [{"start": 0.0, "duration": 1.0},
                           {"start": 1.0, "duration": 1.0}]}
    message = _raises(m5_production.M5Blocked, m5_production.stage_subtitles, work, script, narration)
    assert "coverage" in message
    print("[ok] 17. subtitle coverage below 0.8 blocks the run")


# --- subtitle timing ---------------------------------------------------------

def test_ass_timestamps_are_centiseconds_and_match_the_srt() -> None:
    work = _tmpdir()
    srt = _write(
        work / "default.srt",
        "1\n00:00:00,000 --> 00:00:05,830\n甲\n\n"
        "2\n00:00:06,110 --> 00:00:10,860\n乙\n",
    )
    ass = work / "default.ass"
    assemble_easel._srt_to_ass(srt, ass, 1080, 1920, "Noto Sans CJK SC", 54, 160)
    dialogues = [line for line in ass.read_text(encoding="utf-8").splitlines()
                 if line.startswith("Dialogue:")]
    assert len(dialogues) == 2, dialogues
    # libass reads a 3-digit fraction as centiseconds*10, which stretched every
    # cue and made neighbours overlap. Two digits, always.
    for line in dialogues:
        start, end = line.split(",")[1:3]
        for stamp in (start, end):
            assert len(stamp.rsplit(".", 1)[-1]) == 2, f"not centiseconds: {stamp}"
    assert dialogues[0].split(",")[2] == "0:00:05.83"
    assert dialogues[1].split(",")[1] == "0:00:06.11"
    print("[ok] 18. ASS timestamps are centiseconds and round-trip the SRT times")


def test_storyboard_timeline_covers_the_pauses_between_lines() -> None:
    shots = [{"duration": 4.0, "duration_s": 4.0},
             {"duration": 5.0, "duration_s": 5.0}]
    lines = [{"start": 0.0, "duration": 4.0},
             {"start": 4.5, "duration": 5.0}]
    m5_production._align_shots_to_narration(shots, lines)
    assert sum(shot["duration"] for shot in shots) == 9.5
    assert shots[0]["duration"] == 4.5, "first line owns its following pause"
    assert shots[-1]["duration"] == 5.0, "the final motion clip is not overextended"
    print("[ok] 19. each shot owns only its following inter-line pause")

    unchanged = [{"duration": 4.0, "duration_s": 4.0},
                 {"duration": 5.0, "duration_s": 5.0}]
    m5_production._align_shots_to_narration(
        unchanged, [{"start": 0.0, "duration": 4.0}, {"start": 4.0, "duration": 5.0}])
    assert unchanged[-1]["duration"] == 5.0



def test_m5_source_facade_preserves_duplicate_handling_and_receipt() -> None:
    WORKROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WORKROOT) as temporary:
        project = Path(temporary)
        refs = [{"id": "SRC-1", "url": "https://example.invalid/original",
                 "title": "Original source"}]
        _write(project / "sources" / "source-refs.json", json.dumps({
            "schema": m5_production.SOURCE_REFS_SCHEMA, "refs": refs}))
        class FakeArtifact:
            def as_dict(self):
                return {"id": "SRC-1", "verified": True}

        with mock.patch.object(m5_production, "build_artifacts",
                               return_value={"SRC-1": FakeArtifact()}) as builder:
            result = m5_production.stage_sources(project, {"source_refs": refs})
        assert result["count"] == 1
        builder.assert_called_once()
        assert len(builder.call_args.args[0]) == 1
        receipt = json.loads((project / "receipts" / "source-artifacts.json")
                             .read_text(encoding="utf-8"))
        assert receipt == {"schema": "contentops.m5-sources/v1",
                           "artifacts": [{"id": "SRC-1", "verified": True}]}
        conflict = [{**refs[0], "url": "https://example.invalid/conflict"}]
        _write(project / "sources" / "source-refs.json", json.dumps({
            "schema": m5_production.SOURCE_REFS_SCHEMA, "refs": conflict}))
        reason = _raises(m5_production.M5Blocked, m5_production._declared_source_refs,
                         project, {"source_refs": refs})
        assert "conflicting duplicate source id: SRC-1" in reason


def test_m5_claim_facade_keeps_receipt_and_fail_closed_error() -> None:
    WORKROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WORKROOT) as temporary:
        project = Path(temporary)
        _write(project / "script" / "claims.json", "{}")
        ledger = mock.Mock()
        ledger.claims = {"C-1": object()}
        ledger.verify.return_value = ["source quote mismatch"]
        with mock.patch.object(m5_production.ClaimLedger, "load",
                               return_value=ledger) as load:
            reason = _raises(m5_production.M5Blocked, m5_production.stage_claims,
                             project, {"SRC-1": object()})
            load.assert_called_once_with(project / "script" / "claims.json")
        assert "claims are not supported: source quote mismatch" in reason
        assert json.loads((project / "receipts" / "claim-verification.json")
                          .read_text(encoding="utf-8")) == {
            "schema": "contentops.claim-verification/v1",
            "ok": False, "problems": ["source quote mismatch"], "claims": 1}
        ledger.verify.return_value = []
        with mock.patch.object(m5_production.ClaimLedger, "load", return_value=ledger):
            result = m5_production.stage_claims(project, {})
        assert result == {"ledger": ledger, "count": 1}
        assert json.loads((project / "receipts" / "claim-verification.json")
                          .read_text(encoding="utf-8"))["ok"] is True




def test_stage_assets_rejects_duplicate_ids_and_untrusted_permission() -> None:
    work = _project()
    asset = _write(work / "real-card.png", "bytes for a deterministic fixture")
    row = {
        "id": "card", "repo_path": str(asset.relative_to(ROOT)),
        "sha256": m5_production._sha256(asset), "type": "REAL_SCREENSHOT",
        "permission": "UNKNOWN",
    }
    _write(work / "sources" / "assets.json",
           json.dumps({"schema": "contentops.m5-assets/v1", "assets": [row, row]}))
    msg = _raises(m5_production.M5Blocked, m5_production.stage_assets, work)
    assert "duplicate declared/media-use asset id" in msg
    _write(work / "sources" / "assets.json",
           json.dumps({"schema": "contentops.m5-assets/v1", "assets": [row]}))
    msg = _raises(m5_production.M5Blocked, m5_production.stage_assets, work)
    assert "permission UNKNOWN is not usable" in msg
    receipt = json.loads((work / "receipts" / "asset-manifest.json")
                         .read_text(encoding="utf-8"))
    assert receipt["schema"] == "contentops.m5-assets-check/v1"
    assert receipt["ok"] is False and receipt["assets"] == 0
    assert "permission UNKNOWN" in receipt["problems"][0]


# --- media type identification (V9) -----------------------------------------


def test_a_screen_recording_is_classified_as_video_not_a_still() -> None:
    if not shutil.which("ffmpeg"):
        print("[skip] a screen recording is classified as video (needs ffmpeg)")
        return
    from process_utils import hidden_run

    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        recording = project / "sources" / "recordings" / "demo.mp4"
        recording.parent.mkdir(parents=True)
        hidden_run(
            ["ffmpeg", "-y", "-v", "error", "-nostdin", "-f", "lavfi",
             "-i", "testsrc=size=160x284:rate=12:duration=1", str(recording)],
            timeout=120,
        )
        context = ExecutionContext(project_dir=project, repo_root=project)
        router = AssetExecutionRouter(
            AssetPlanner(options=[AssetKind.SCREEN_RECORDING]))
        planned = router.plan_for(
            PlanRequest(beat_id="b1", role="demo", requires_evidence=True))
        result = router.execute(planned, context)
        assert result.outcome == OUTCOME_OK, result.reasons
        assert result.envelope.modality == MediaModality.VIDEO, (
            "a screen recording must not be classified as a still image; got "
            f"{result.envelope.modality}")
        assert result.envelope.asset_kind == AssetKind.SCREEN_RECORDING
        assert validate_media_asset(result.envelope).approved, (
            validate_media_asset(result.envelope).failures)
    print("[ok] a screen recording is classified as video, not a still image")


def test_a_file_that_is_not_an_image_is_refused_by_the_real_executor() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        # A .png name over MP4 bytes: the suffix lies, the bytes do not.
        lying = project / "sources" / "screenshots" / "capture.png"
        lying.parent.mkdir(parents=True)
        lying.write_bytes(MP4_MAGIC + b"\x00" * 32)
        context = ExecutionContext(project_dir=project, repo_root=project)
        router = AssetExecutionRouter(AssetPlanner(options=[AssetKind.SCREENSHOT]))
        planned = router.plan_for(
            PlanRequest(beat_id="b1", role="screenshot", requires_evidence=True))
        result = router.execute(planned, context)
        assert result.outcome != OUTCOME_OK, result.outcome
        assert result.envelope is None
        assert "image" in " ".join(result.reasons).lower(), result.reasons
    print("[ok] a file whose bytes are not an image is refused, not relabelled")


def test_media_validation_refuses_a_wrong_container_for_its_modality() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        good = work / "good.png"
        good.write_bytes(_png_bytes(b"image"))
        _write_import_receipt(good)
        good_envelope = MediaAssetEnvelope(
            asset_id="good", modality=MediaModality.IMAGE, path=str(good),
            receipt_ref="good.png.receipt.json", fingerprint="f" * 64,
            asset_kind=AssetKind.SCREENSHOT, generated=False,
            evidence_capable=False, evidence_use=EvidenceUse.VISUAL_SUPPORT,
        )
        assert validate_media_asset(good_envelope).approved

        bad = work / "bad.png"
        bad.write_bytes(MP4_MAGIC + b"\x00" * 32)
        _write_import_receipt(bad)
        bad_envelope = MediaAssetEnvelope(
            asset_id="bad", modality=MediaModality.IMAGE, path=str(bad),
            receipt_ref="bad.png.receipt.json", fingerprint="f" * 64,
            asset_kind=AssetKind.SCREENSHOT, generated=False,
            evidence_capable=False, evidence_use=EvidenceUse.VISUAL_SUPPORT,
        )
        result = validate_media_asset(bad_envelope)
        assert not result.approved, "an MP4 was validated as a still image"
        assert any("image" in failure.lower() for failure in result.failures), (
            result.failures)
    print("[ok] media validation refuses a container that is not the declared modality")


# --- per-beat material binding (V10) ----------------------------------------


def test_each_evidence_beat_binds_its_own_material_and_receipt() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        shots = project / "sources" / "screenshots"
        shots.mkdir(parents=True)
        (shots / "a.png").write_bytes(_png_bytes(b"AAA"))
        (shots / "b.png").write_bytes(_png_bytes(b"BBB"))
        context = ExecutionContext(project_dir=project, repo_root=project)
        router = AssetExecutionRouter(AssetPlanner(options=[AssetKind.SCREENSHOT]))
        results = router.execute_all([
            PlanRequest(beat_id="b1", role="screenshot", requires_evidence=True),
            PlanRequest(beat_id="b2", role="screenshot", requires_evidence=True),
        ], context)

        assert all(result.outcome == OUTCOME_OK for result in results), (
            [result.reasons for result in results])
        paths = [result.envelope.path for result in results]
        assert len(set(paths)) == 2, f"beats share one file: {paths}"
        refs = [result.envelope.receipt_ref for result in results]
        assert len(set(refs)) == 2, f"beats share one receipt: {refs}"
        for result in results:
            asset = Path(result.envelope.path)
            receipt = json.loads(
                (asset.parent / result.envelope.receipt_ref).read_text(encoding="utf-8"))
            assert receipt["beat_id"] == result.beat_id, (
                f"{result.beat_id} was overwritten by {receipt['beat_id']}")
            assert receipt["output_sha256"] == sha256_file(asset)
            assert validate_media_asset(result.envelope).approved, (
                validate_media_asset(result.envelope).failures)
    print("[ok] each evidence beat binds its own material and its own receipt")


def test_a_second_evidence_beat_never_reuses_the_only_file() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        shots = project / "sources" / "screenshots"
        shots.mkdir(parents=True)
        (shots / "only.png").write_bytes(_png_bytes(b"only"))
        context = ExecutionContext(project_dir=project, repo_root=project)
        router = AssetExecutionRouter(AssetPlanner(options=[AssetKind.SCREENSHOT]))
        results = router.execute_all([
            PlanRequest(beat_id="b1", role="screenshot", requires_evidence=True),
            PlanRequest(beat_id="b2", role="screenshot", requires_evidence=True),
        ], context)

        assert results[0].outcome == OUTCOME_OK, results[0].reasons
        assert results[1].outcome in {
            OUTCOME_MISSING_REAL_ASSET, OUTCOME_NEEDS_CAPTURE}, results[1].outcome
        assert results[1].envelope is None
        first = Path(results[0].envelope.path)
        receipt = json.loads(
            (first.parent / results[0].envelope.receipt_ref).read_text(encoding="utf-8"))
        assert receipt["beat_id"] == "b1", (
            "the second beat overwrote the first beat's receipt")
    print("[ok] a second evidence beat does not reuse the only available file")


def _cue_script():
    return {"lines": [
        {"id":"l1","narration":"这一行","caption":"这一行 / This row",
         "caption_zh":"这一行","caption_en":"This row",
         "pronunciation":[{"anchor":"这一行","reading":"zhè yì háng","reason":"矩阵的行"}]},
        {"id":"l2","narration":"行走","caption":"行走 / Walking",
         "caption_zh":"行走","caption_en":"Walking",
         "pronunciation":[{"anchor":"行走","reading":"xíng zǒu"}]},
    ]}


def _cue_timings():
    return [{"line_id":"l1","start":0.0,"duration":1.0},
            {"line_id":"l2","start":1.2,"duration":1.0}]


def test_pronunciation_context_and_named_listening_material():
    """Pure metadata fixture, no audio, no claim of real hearing."""
    import copy
    from contentops.workflow import m5_pronunciation as pron
    script, timings = _cue_script(), _cue_timings()
    planned = pron.plan(script, require_all=True)
    assert planned["state"] == "NEEDS_HUMAN_LISTENING"
    assert planned["cues"][0]["rules"][0]["reading"] != planned["cues"][1]["rules"][0]["reading"]
    assert script["lines"][0]["caption"] == "这一行 / This row"
    material = pron.material(script, audio_sha256="a"*64, timings=timings, duration_s=2.2)
    meta = {"sha256":"a"*64, "text_sha256":pron.text_digest(script), "lines":timings,
            "pronunciation_review":{**material,"method":"HUMAN_LISTENING","decision":"ACCEPTED",
                                    "reviewer":"Fixture reviewer (not owner)","reviewed_at":"2026-12-25T00:00:00+08:00"}}
    verified = pron.validate_review(script, meta, actual_audio_sha256="a"*64, actual_duration_s=2.2)
    assert verified == meta["pronunciation_review"]
    for field, value in (("method", "ASR"), ("reviewer", ""), ("reviewed_at", "2026-12-25T00:00:00"),
                         ("reviewed_at","9999-01-01T00:00:00Z")):
        invalid = copy.deepcopy(meta); invalid["pronunciation_review"][field] = value
        _raises(ValueError, pron.validate_review, script, invalid,
                actual_audio_sha256="a"*64, actual_duration_s=2.2)
    for change in ("audio","reading","timing","id"):
        changed, candidate, digest = copy.deepcopy(script), copy.deepcopy(meta), "a"*64
        if change == "audio": digest = "b"*64
        elif change == "reading": changed["lines"][0]["pronunciation"][0]["reading"] = "xíng"
        elif change == "timing": candidate["lines"][0]["duration"] = 0.9
        else: candidate["lines"][0]["line_id"] = "l2"
        _raises(ValueError, pron.validate_review, changed, candidate,
                actual_audio_sha256=digest, actual_duration_s=2.2)
    bad = copy.deepcopy(script); bad["lines"][0]["narration"] = "这一行这一行"
    assert "ANCHOR_NOT_UNIQUE" in _raises(ValueError, pron.plan, bad)
    bad = copy.deepcopy(script)
    bad["lines"][0]["pronunciation"].append({"anchor":"行","reading":"háng"})
    assert "OVERLAP" in _raises(ValueError, pron.plan, bad)
    missing = copy.deepcopy(script); missing["lines"][1].pop("pronunciation")
    assert "PLAN_REQUIRED" in _raises(ValueError, pron.plan, missing, require_all=True)
    for row in missing["lines"]: row["pronunciation"] = []
    assert pron.plan(missing, require_all=True)["state"] == "NO_SPECIAL_READING_DECLARED"


def test_new_platform_cues_block_before_provider_or_media():
    work = _project(); script = _cue_script()
    config = {"video_slot":{}, "target":{"resolution":"1080x1920"}}
    script["visual_shots"] = [{"shot_id":"v-"+line["id"],"segment_id":line["id"],"asset_id":"fixture-"+line["id"],
                               "visual_role":"explain","roll":"A_ROLL","motion_mode":"SOURCE",
                               "visual_focus":"Explain the current phrase"} for line in script["lines"]]
    for provider in ("minimax", "sapi", "existing"):
        with mock.patch.object(m5_production, "_synthesize_windows") as sapi, \
             mock.patch.object(m5_production, "_duration") as probe:
            msg = _raises(m5_production.M5Blocked, m5_production.check_cue_production_inputs,
                          work, config, script, provider, None, None)
            assert "PRONUNCIATION_NEEDS_HUMAN" in msg
            if provider != "existing":
                direct = _raises(m5_production.M5Blocked, m5_production.stage_narration,
                                 work, script, provider=provider)
                assert "PRONUNCIATION_NEEDS_HUMAN" in direct
            sapi.assert_not_called()
            probe.assert_not_called()
    assert not (work / "assets/voice/narration.wav").exists()


def test_bilingual_tracks_and_native_single_line_ass():
    from contentops.workflow.m5_subtitles_stage import (
        caption_rows, validate_caption_width, current_caption_authority)
    script, timings = _cue_script(), _cue_timings()
    work = _project()
    narration = {"duration_s":2.2,"lines":timings}
    result = m5_production.stage_subtitles(work, script, narration)
    assert result["policy"] == "BILINGUAL_SINGLE_LINE"
    assert set(result["tracks"]) == {"default","zh","en"}
    for lane, phrase in (("default","这一行 / This row"),("zh","这一行"),("en","This row")):
        assert phrase in (work / result["tracks"][lane]["path"]).read_text(encoding="utf-8")
    # Deliberately non-media bytes solely to test identity; never decoded or
    # asserted to be speech or an actual recording.
    audio = _write(work/"assets/voice/narration.wav","metadata fixture only; not audio")
    from contentops.workflow.m5_pronunciation import text_digest
    narration.update({"sha256":m5_production._sha256(audio),"text_sha256":text_digest(script)})
    _write(work / "receipts/narration.json", json.dumps(narration))
    authority = current_caption_authority(work, script, m5_production._sha256)
    assert authority["tracks"] == result["tracks"]
    for w,h in ((1080,1920),(1920,1080)):
        validate_caption_width(caption_rows(script),w,h)
        ass = work / f"caption-{w}.ass"
        assemble_easel._srt_to_ass(work / "assets/captions/default.srt", ass,
                                  w,h,"Noto Sans CJK SC",54,160,strict=True,single_line=True)
        lines = [line for line in ass.read_text(encoding="utf-8").splitlines() if line.startswith("Dialogue:")]
        assert len(lines) == 2
        assert all("\\N" not in line and "\\fs" not in line for line in lines)
        assert lines[0].split(",")[2] == "0:00:01.00"
        assert lines[1].split(",")[1] == "0:00:01.20"
    _write(work/"assets/captions/en.srt","changed")
    assert "STALE" in _raises(ValueError,current_caption_authority,work,script,m5_production._sha256)
    # Even if just the delivery metadata were edited to match wrong text,
    # the independently reproduced current script/time content is authoritative.
    result["tracks"]["en"]["sha256"] = m5_production._sha256(work/"assets/captions/en.srt")
    _write(work/"receipts/subtitles.json",json.dumps(result))
    assert "STALE" in _raises(ValueError,current_caption_authority,work,script,m5_production._sha256)


def test_bad_cues_do_not_overwrite_previous_subtitles():
    import copy
    from contentops.workflow.m5_subtitles_stage import caption_rows, validate_caption_width
    work = _project()
    script = _cue_script(); timings = _cue_timings()
    valid = {"duration_s":2.2,"lines":timings}
    m5_production.stage_subtitles(work,script,valid)
    path = work/"assets/captions/default.srt"; previous=path.read_bytes()
    for change in ("missing","wrong_id","no_ids","overlap","outside","nan","centisecond"):
        candidate=copy.deepcopy(valid)
        if change == "missing": candidate["lines"].pop()
        if change == "wrong_id": candidate["lines"][0]["line_id"]="l2"
        if change == "no_ids":
            for row in candidate["lines"]: row.pop("line_id")
        if change == "overlap": candidate["lines"][1]["start"]=0.8
        if change == "outside": candidate["lines"][1]["duration"]=2
        if change == "nan": candidate["lines"][0]["start"]=float("nan")
        if change == "centisecond": candidate["lines"][0]["duration"]=0.001
        _raises(m5_production.M5Blocked,m5_production.stage_subtitles,work,script,candidate)
        assert path.read_bytes()==previous
    long = copy.deepcopy(script)
    long["lines"][0]["caption_en"] = "Too many words " * 10
    long["lines"][0]["caption_en"] = long["lines"][0]["caption_en"].strip()
    long["lines"][0]["caption"] = "这一行 / " + long["lines"][0]["caption_en"]
    assert "TOO_WIDE" in _raises(ValueError,validate_caption_width,caption_rows(long),1080,1920)
    _write(work/"overlap.srt","1\n00:00:00,000 --> 00:00:01,500\nFirst\n\n2\n00:00:01,200 --> 00:00:02,200\nSecond\n")
    _raises(ValueError,assemble_easel._srt_to_ass,work/"overlap.srt",work/"bad.ass",
            1080,1920,"Noto Sans CJK SC",54,160,strict=True,single_line=True)
    assert not (work/"bad.ass").exists()


def test_current_cue_sources_roll_back_with_previous_film():
    from contentops.workflow.m5_transaction import production, STATE_DIR
    with tempfile.TemporaryDirectory() as td:
        project = Path(td)
        old = {relative:_write(project/relative, "previous metadata fixture")
               for relative in ("receipts/narration.json","receipts/subtitles.json",
                                "assets/captions/default.srt","assets/captions/en.srt",
                                "assets/voice/narration.wav")}
        try:
            with production(project, slugs=("old",)):
                for path in old.values(): path.write_text("new partial metadata", encoding="utf-8")
                new = _write(project/"assets/captions/zh.srt","new partial language")
                raise RuntimeError("fixture failed after subtitles")
        except RuntimeError as exc:
            assert str(exc) == "fixture failed after subtitles"
        assert all(p.read_text(encoding="utf-8") == "previous metadata fixture" for p in old.values())
        assert not new.exists()
        pointer=json.loads((project/STATE_DIR/"active.json").read_text(encoding="utf-8"))
        journal=json.loads((project/STATE_DIR/pointer["attempt"]/"journal.json").read_text(encoding="utf-8"))
        assert journal["state"]=="ROLLED_BACK"


def test_cue_visual_order_is_explicit_before_provider():
    work=_project()
    script=_cue_script()
    script["visual_shots"]=[{"segment_id":"l2","asset_id":"a2","duration_weight":1.0},
                           {"segment_id":"l1","asset_id":"a1","duration_weight":1.0}]
    msg=_raises(m5_production.M5Blocked,m5_production.check_cue_production_inputs,
                work,{},script,"sapi",None,None)
    assert "VISUAL_SEGMENT_ORDER_MISMATCH" in msg
    shots=[{"segment_id":"l2","duration":1},{"segment_id":"l1","duration":1}]
    assert "VISUAL_SEGMENT_ORDER_MISMATCH" in _raises(m5_production.M5Blocked,
          m5_production._align_shots_to_narration,shots,_cue_timings())
    script["visual_shots"].reverse()
    from contentops.media.storyboard_adapter import validate_visual_order, StoryboardContractError
    validate_visual_order(script["lines"],script["visual_shots"])
    script["visual_shots"][0]["duration_weight"]=float("nan")
    assert "WEIGHT_INVALID" in _raises(StoryboardContractError,validate_visual_order,
                                       script["lines"],script["visual_shots"])


def test_existing_identified_voice_bytes_cannot_change_during_import():
    # Mock-only duration and explicitly non-audio fixture bytes; do not create or
    # play sound, invoke a provider or pretend this is listening evidence.
    from contentops.workflow.m5_pronunciation import text_digest
    work=_project()
    script=_cue_script()
    for line in script["lines"]: line["pronunciation"]=[]
    source=_write(work/"assets/voice/reviewed-input.wav","fixture bytes only")
    target=_write(work/"assets/voice/narration.wav","old fixture")
    receipt=_write(work/"receipts/reviewed-narration.json",json.dumps({
        "sha256":m5_production._sha256(source),"text_sha256":text_digest(script),"lines":_cue_timings()}))
    def changed(src,dst):
        Path(dst).write_bytes(b"changed fixture")
    with mock.patch.object(m5_production,"_duration",return_value=2.2), \
         mock.patch("contentops.workflow.m5_narration_stage.shutil.copyfile",side_effect=changed):
        assert "LOCAL_NARRATION_SOURCE_CHANGED" in _raises(m5_production.M5Blocked,
            m5_production.stage_narration,work,script,provider="existing",narration_audio=source,narration_receipt=receipt)
    assert target.read_text(encoding="utf-8") == "old fixture"



def test_ab_roll_visual_roles_reject_fake_evidence_and_unbound_stock():
    from contentops.media.storyboard_adapter import (validate_script_visual_assets,
        StoryboardContractError, validate_roll_plan)
    import copy
    script={"lines":[{"id":"cue","claim":"C1","asset_id":"a","narration":"explain"}],
        "visual_shots":[{"shot_id":"primary","segment_id":"cue","asset_id":"a",
                         "visual_role":"proof","evidence_ref":"E1","roll":"A_ROLL",
                         "motion_mode":"SOURCE","visual_focus":"Show the actual result"},
                        {"shot_id":"detail","segment_id":"cue","asset_id":"b",
                         "visual_role":"context","roll":"B_ROLL",
                         "motion_mode":"SOURCE","visual_focus":"Context only, not evidence"}]}
    assets={"a":{"evidence_capable":True,"claim_ids":["C1"],"type":"real_screenshot"},
            "b":{"type":"EXTERNAL_BROLL_VIDEO","origin":"STOCK_PROVIDER","evidence_capable":False,
                 "visual_role_allowlist":["context","transition"]}}
    claim={"C1":{"artifacts":["E1"]}}
    assert validate_script_visual_assets(script,assets,claims=claim)
    for mode in ("stock-proof","stock-main","generated-proof","wrong-claim","wrong-ref","document-only","unknown-evidence","raw-redaction","demo-wrong-claim"):
        s=copy.deepcopy(script); a=copy.deepcopy(assets)
        if mode=="stock-proof":
            s["visual_shots"][0]["asset_id"]="b"
        elif mode=="stock-main":
            s["visual_shots"][1].update(roll="A_ROLL",visual_role="explain")
        elif mode=="generated-proof":
            a["a"].update(generated=True,type="GENERATED_VIDEO")
        elif mode=="wrong-claim":
            a["a"]["claim_ids"]=["C2"]
        elif mode=="wrong-ref":
            s["visual_shots"][0]["evidence_ref"]="E2"
        elif mode=="document-only":
            a["a"]["usage_scope"]="CLAIM_VERIFICATION_ONLY"
        elif mode=="raw-redaction":
            a["a"].update(origin="SELF_CAPTURED",permission="OWNED",crop={"x":0,"width":2})
        elif mode=="demo-wrong-claim":
            s["visual_shots"][0]["visual_role"]="demo";a["a"]["claim_ids"]=["C2"]
        else:
            a["a"].pop("evidence_capable")
        _raises(StoryboardContractError,validate_script_visual_assets,s,a,claims=claim)
    for key,value in (("source_time_range","3-4"),("crop",{"width":24}),("trim_ms",[3000,4000]),
                      ("audio_mode","native"),("motion_asset_id","other")):
        changed=copy.deepcopy(script);changed["visual_shots"][0][key]=value
        assert "UNSUPPORTED_SHOT_FIELDS" in _raises(StoryboardContractError,validate_script_visual_assets,
                                                     changed,assets,claims=claim)
    incomplete={"lines":script["lines"]}
    assert "AB_ROLL_PLAN_REQUIRED" in _raises(StoryboardContractError,validate_roll_plan,
                                              incomplete["lines"],None,required=True)


def test_ab_roll_actual_native_source_windows_and_motion_selection():
    """Actual silent H.264 picture-track evidence; no speech/stock provider or true creator approval."""
    from process_utils import hidden_run
    from contentops.media.storyboard_adapter import current_roll_authority, StoryboardContractError
    from types import SimpleNamespace
    import copy
    for width,height in ((1920,1080),(1080,1920)):
        work=_project()
        assets={}
        for key,color in (("main","blue"),("context","green"),("animated","red")):
            path=work/(key+".mp4")
            proc=hidden_run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i",
                        f"color=c={color}:s={width}x{height}:r=12:d=1",
                        "-an","-c:v","libx264","-threads","1",str(path)],timeout=30)
            assert proc.returncode==0,proc.stderr
            assets[key]={"id":key,"repo_path":path.relative_to(ROOT).as_posix(),
                        "sha256":m5_production._sha256(path),"permission":"CREATED_BY_OWNER",
                        "type":"generated_video" if key=="animated" else "video",
                        "generated":key=="animated","evidence_capable":False}
        script={"lines":[{"id":"cue","narration":"One technical concept","caption":"Concept",
                          "asset_id":"main","claim":None}],
                "visual_shots":[
                    {"shot_id":"s1","segment_id":"cue","asset_id":"main","visual_role":"explain",
                     "roll":"A_ROLL","motion_mode":"SOURCE","visual_focus":"Original main visual","duration_weight":1},
                    {"shot_id":"s2","segment_id":"cue","asset_id":"context","visual_role":"context",
                     "roll":"B_ROLL","motion_mode":"SOURCE","visual_focus":"Support context","duration_weight":1},
                    {"shot_id":"s3","segment_id":"cue","asset_id":"main","visual_role":"explain",
                     "roll":"A_ROLL","motion_mode":"ANIMATE","visual_focus":"Return to explanation","duration_weight":1}]}
        narration={"duration_s":3.0,"lines":[{"line_id":"cue","start":0.0,"duration":3.0}],"voice_provider":"existing"}
        config={"target":{"resolution":f"{width}x{height}"},"motion":{"backend":"remotion","shot_plan":"plan.json"}}
        plan={"shots":[{"placement_id":"s3","source_asset_id":"main","asset_id":"animated",
                        "segment_id":"cue","visual_role":"explain","spec":"spec.json"}]}
        _write(work/"plan.json",json.dumps(plan))
        _write(work/"sources/assets.json",json.dumps({"schema":"contentops.m5-assets/v1","assets":list(assets.values())}))
        _write(work/"script/claims.json",json.dumps({"claims":[]}))
        with mock.patch.object(m5_production,"hidden_run",return_value=SimpleNamespace(
                returncode=0,stdout=json.dumps({"execution":{"state":"EXECUTED"}}),stderr="")) as render:
            result=m5_production.stage_motion(work,config,script,require_copy_review=False,narration=narration)
            assert result["shots"]==1
            assert render.call_count==1 and "s3" in render.call_args.args[0]
        _write(work/"receipts/narration.json",json.dumps({"schema":"contentops.m5-narration/v1",**narration}))
        board=m5_production.stage_storyboard(work,config,script,narration,{},assets)["storyboard"]
        assert [s["asset_id"] for s in board["shots"]]==["main","context","animated"]
        assert [s["roll"] for s in board["shots"]]==["A_ROLL","B_ROLL","A_ROLL"]
        assert all(s["audio_mode"]=="dub" for s in board["shots"])
        assert [(s["start"],s["end"]) for s in board["shots"]]==[(0.0,1.0),(1.0,2.0),(2.0,3.0)]
        assert all(s["source_window"]["decoded_frames"]==12 for s in board["shots"])
        authority=current_roll_authority(work,ROOT,script)
        assert list(authority)==["s1","s2","s3"]
        # A non-stock source cut is also controlled by the measured narration
        # timeline. Internally consistent spans cannot move to another cue.
        altered=copy.deepcopy(board)
        altered["shots"][0].update(duration=.8,duration_s=.8,end=.8)
        altered["shots"][1].update(duration=1.2,duration_s=1.2,start=.8)
        _write(work/"script/storyboard.json",json.dumps(altered))
        assert "CURRENT_CUE_INTERVAL_CHANGED" in _raises(StoryboardContractError,current_roll_authority,work,ROOT,script)
        native=copy.deepcopy(board);native["shots"][0]["audio_mode"]="native"
        _write(work/"script/storyboard.json",json.dumps(native))
        assert "NATIVE_AROLL_UNSUPPORTED" in _raises(StoryboardContractError,current_roll_authority,work,ROOT,script)
        _write(work/"script/storyboard.json",json.dumps(board))
        # A real diagnostic sequence consumes exactly the selected silent clips;
        # this is an FFmpeg timeline check, not an Easel/vocal production.
        output=work/"diagnostic.mp4"
        cmd=["ffmpeg","-nostdin","-v","error"]
        for shot in board["shots"]: cmd.extend(["-i",str(ROOT/shot["video"])])
        cmd.extend(["-filter_complex","[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]",
                    "-map","[v]","-an","-c:v","libx264","-threads","1",str(output)])
        proc=hidden_run(cmd,timeout=60)
        assert proc.returncode==0,proc.stderr
        from contentops.media.transport import ffprobe_json
        from contentops.media.video_qc import video_timeline_check
        actual=video_timeline_check(output,ffprobe_json(output))
        assert actual["ok"] and actual["decoded_frames"]==36
        # Proof of the actual sequence: inspect a pixel in each selected span.
        for at,dominant in (("0.5",2),("1.5",1),("2.5",0)):
            png=work/f"frame-{at}.png"
            proc=hidden_run(["ffmpeg","-nostdin","-v","error","-ss",at,"-i",str(output),
                             "-frames:v","1","-threads","1",str(png)],timeout=30)
            assert proc.returncode==0,proc.stderr
            from PIL import Image
            with Image.open(png) as picture:
                rgb=picture.convert("RGB").getpixel((width//2,height//2))
                assert rgb[dominant]==max(rgb) and rgb[dominant]>90
        # Positional cuts do not magically fill unrepresented silence at head/tail.
        for bad_timing in ({"duration_s":4.0,"lines":[{"line_id":"cue","start":1.0,"duration":3.0}]},
                           {"duration_s":4.0,"lines":[{"line_id":"cue","start":0.0,"duration":3.0}]}):
            assert "HEAD_TAIL_UNCOVERED" in _raises(m5_production.M5Blocked,m5_production.stage_storyboard,
                                                   work,config,script,bad_timing,{},assets)
        # A longer claimed source interval must not be satisfied by padding.
        long=copy.deepcopy(narration); long["duration_s"]=6.;long["lines"][0]["duration"]=6.
        assert "SOURCE_TOO_SHORT" in _raises(m5_production.M5Blocked,m5_production.stage_storyboard,
                                              work,config,script,long,{},assets)
        # Unexpected SOURCE render is rejected before any adapter invocation.
        bad=copy.deepcopy(plan);bad["shots"][0]["placement_id"]="s1"
        _write(work/"plan.json",json.dumps(bad))
        with mock.patch.object(m5_production,"hidden_run") as renderer:
            _raises(m5_production.M5Blocked,m5_production.stage_motion,work,config,script,
                    require_copy_review=False,narration=narration)
            renderer.assert_not_called()
        (ROOT/assets["context"]["repo_path"]).write_bytes(b"changed fixture")
        assert "IDENTITY_CHANGED" in _raises(StoryboardContractError,current_roll_authority,work,ROOT,script)


def test_ab_roll_source_only_never_calls_default_animation():
    work=_project()
    script={"lines":[{"id":"s","asset_id":"a"}],"visual_shots":[{"shot_id":"s1","segment_id":"s",
        "asset_id":"a","visual_role":"explain","roll":"A_ROLL","motion_mode":"SOURCE","visual_focus":"Main"}]}
    config={"account_slug":"x-superplay-future-intelligence","motion":{"backend":"huashu-art-motion"}}
    with mock.patch.object(m5_production,"hidden_run") as renderer:
        result=m5_production.stage_motion(work,config,script,require_copy_review=False)
        assert result["backend"]=="SOURCE_ONLY"
        renderer.assert_not_called()


TESTS = [
    test_ab_roll_visual_roles_reject_fake_evidence_and_unbound_stock,
    test_ab_roll_actual_native_source_windows_and_motion_selection,
    test_ab_roll_source_only_never_calls_default_animation,
    test_existing_identified_voice_bytes_cannot_change_during_import,
    test_cue_visual_order_is_explicit_before_provider,
    test_current_cue_sources_roll_back_with_previous_film,
    test_pronunciation_context_and_named_listening_material,
    test_new_platform_cues_block_before_provider_or_media,
    test_bilingual_tracks_and_native_single_line_ass,
    test_bad_cues_do_not_overwrite_previous_subtitles,
    test_workbench_composer_requires_a_verified_overlay,
    test_default_composer_still_resolves_only_the_production_pin,
    test_workbench_resolver_requires_generated_profile_overlay_verification,
    test_artifact_hashes_bytes_and_records_permission,
    test_permission_none_is_not_evidence_capable,
    test_artifact_outside_the_repository_is_refused,
    test_missing_file_and_unknown_permission_are_refused,
    test_verify_bytes_detects_a_single_byte_change,
    test_build_artifacts_rejects_duplicates_and_incomplete_refs,
    test_valid_claim_verifies_with_a_verbatim_quote,
    test_claim_without_a_matching_quote_is_reported,
    test_claim_cannot_cite_a_non_evidence_artifact,
    test_claim_citing_unknown_or_changed_artifacts_is_reported,
    test_malformed_ledgers_are_refused,
    test_require_used_names_claims_the_script_never_cites,
    test_stage_assets_refuses_hash_drift,
    test_stage_assets_rejects_duplicate_ids_and_untrusted_permission,
    test_m5_source_facade_preserves_duplicate_handling_and_receipt,
    test_m5_claim_facade_keeps_receipt_and_fail_closed_error,
    test_stage_assets_refuses_a_path_outside_the_repository,
    test_stage_visual_qc_binds_pass_to_video_and_keeps_review_pending,
    test_visual_gate_uses_native_horizontal_target,
    test_visual_gate_rejects_retained_receipt_after_empty_success,
    test_stage_visual_qc_blocks_incomplete_frame_sampling_even_on_gate_pass,
    test_stage_compose_preserves_previous_output_and_writes_engine_receipt,
    test_stage_compose_rejects_old_file_and_changed_bytes_even_on_ok,
    test_stage_compose_records_blocked_receipt_before_refusing,
    test_complete_m5_aborts_required_avatar_failure_and_rejects_later_identity_drift,
    test_avatar_declared_horizontal_blocks_before_media_processing,
    test_avatar_final_identity_keeps_base_lineage,
    test_stage_script_refuses_unknown_claim_and_undeclared_asset,
    test_stage_script_writes_the_legacy_check_and_source_bound_master,
    test_stage_script_refuses_duplicate_ids_and_empty_narration,
    test_stage_subtitles_writes_legacy_srt_and_receipt,
    test_stage_subtitles_refuses_poor_coverage,
    test_ass_timestamps_are_centiseconds_and_match_the_srt,
    test_storyboard_timeline_covers_the_pauses_between_lines,
    test_a_screen_recording_is_classified_as_video_not_a_still,
    test_a_file_that_is_not_an_image_is_refused_by_the_real_executor,
    test_media_validation_refuses_a_wrong_container_for_its_modality,
    test_each_evidence_beat_binds_its_own_material_and_receipt,
    test_a_second_evidence_beat_never_reuses_the_only_file,
]


def main() -> int:
    failures = []
    for fn in TESTS:
        try:
            fn()
        except AssertionError as exc:
            failures.append((fn.__name__, str(exc)))
            print(f"[FAIL] {fn.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failures.append((fn.__name__, repr(exc)))
            print(f"[ERR ] {fn.__name__}: {exc!r}")
    print()
    if failures:
        print(f"{len(failures)} of {len(TESTS)} test(s) failed")
        return 1
    print(f"All {len(TESTS)} M5 evidence tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
