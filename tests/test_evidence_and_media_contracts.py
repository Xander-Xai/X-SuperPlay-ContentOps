"""Evidence and media contracts kept after the legacy M5 producer was retired.

These tests cover the two refusals that matter more than the happy path:

- an artifact whose permission does not allow citation cannot back a claim,
  even when the quote is present;
- a claim whose quote no longer occurs in the artifact is an assertion, not
  evidence, and `verify()` says so instead of passing quietly.

They also cover the retained stage helpers (SRT subtitle contract, narration
alignment, source/claim receipts, account-DNA profile helpers), per-beat media
binding, container validation and the local-preview rights policy.

Everything here is offline: no network, no provider (local ffmpeg/ffprobe are used only for synthetic video container fixtures).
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
    OUTCOME_UNSUPPORTED,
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

WORKROOT = ROOT / ".verify-tmp" / "m5-tests"

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
MP4_MAGIC = b"\x00\x00\x00\x18ftypmp42"


class Blocked(RuntimeError):
    """Local refusal type passed as the stage blocked_error seam."""


def _srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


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



def _project() -> Path:
    work = _tmpdir()
    _write(work / "sources" / "assets.json", json.dumps({"schema": "contentops.m5-assets/v1", "assets": []}))
    return work


def _legacy_narration_project() -> Path:
    """An Easel-era storyboard that declares narration but has no M5 receipt."""
    work = _project()
    _write(work / "script" / "master.md", "# Legacy narration\n\nOne spoken line.\n")
    _write(work / "script" / "storyboard.json", json.dumps({
        "narration": "assets/voice/narration.mp3",
        "shots": [{"source": "sources/screenshots/01.png",
                   "source_type": "real_screenshot",
                   "narration": "legacy line", "duration": 3.0}],
    }))
    return work


def _render_audio_video(path: Path, audio: str, *, full_canvas: bool) -> None:
    from process_utils import hidden_run

    path.parent.mkdir(parents=True, exist_ok=True)
    if full_canvas:
        video_in = ["-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=2:d=3"]
        video_codec = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    else:
        video_in = ["-f", "lavfi", "-i", "color=black:s=160x96:d=3"]
        video_codec = ["-c:v", "mpeg4"]
    result = hidden_run(["ffmpeg", "-nostdin", "-y", "-v", "error", *video_in,
                         "-f", "lavfi", "-i", audio, *video_codec,
                         "-c:a", "aac", str(path)], timeout=120)
    assert result.returncode == 0, result.stderr


def _video_fixture(path: Path, *, container: str = "mp4") -> None:
    """Generate a real, tiny H.264 video locally; no network or provider."""
    from process_utils import hidden_run

    path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg", "-y", "-v", "error", "-nostdin", "-f", "lavfi",
        "-i", "testsrc=size=160x120:rate=12:duration=1", "-c:v", "libx264",
    ]
    if container == "mov":
        command += ["-f", "mov"]
    command.append(str(path))
    hidden_run(command, timeout=120)


def _video_tools_available() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))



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


def test_every_supplied_quote_is_verified_independently() -> None:
    work = _tmpdir()
    first = _write(work / "first.md", "The first fixture sentence is present.")
    second = _write(work / "second.md", "The second fixture sentence is also present.")
    artifacts = build_artifacts(
        [{"id": "first", "type": "repo_doc", "title": "first",
          "path": str(first.relative_to(ROOT)), "permission": "OWNED"},
         {"id": "second", "type": "repo_doc", "title": "second",
          "path": str(second.relative_to(ROOT)), "permission": "CREATED_BY_OWNER"}],
        repo_root=ROOT,
    )
    mixed = _ledger([{
        "id": "mixed", "text": "two quotes, one unsupported",
        "artifacts": ["first", "second"],
        "quotes": ["The first fixture sentence is present.",
                   "Synthetic quote absent from both cited sources."],
    }])
    problems = mixed.verify(artifacts, ROOT)
    assert any("no quote occurs" in p and "quote 2" in p for p in problems), problems
    assert all("Synthetic" not in p and "absent from both cited sources" not in p
               for p in problems), problems
    supported = _ledger([{
        "id": "supported", "text": "two quotes, both supported",
        "artifacts": ["first", "second"],
        "quotes": ["The first fixture sentence is present.",
                   "The second fixture sentence is also present."],
    }])
    assert supported.verify(artifacts, ROOT) == []
    print("[ok] 7b. every supplied quote must verify, not just one of them")


def test_empty_or_whitespace_quote_is_rejected() -> None:
    work = _tmpdir()
    source = _write(work / "rules.md", "**No auto-upgrade.**   Upstream upgrades require Founder approval.")
    artifacts = build_artifacts(
        [{"id": "rules", "type": "repo_doc", "title": "rules",
          "path": str(source.relative_to(ROOT)), "permission": "OWNED"}],
        repo_root=ROOT,
    )
    for quotes in ([""], ["   "], ["No auto-upgrade.", ""]):
        ledger = _ledger([{"id": "c", "text": "t", "artifacts": ["rules"],
                           "quotes": quotes}])
        problems = ledger.verify(artifacts, ROOT)
        assert any("empty" in p for p in problems), (quotes, problems)
    print("[ok] 7c. empty and whitespace-only quotes fail closed")


def test_changed_artifact_quote_does_not_satisfy_verification() -> None:
    work = _tmpdir()
    source = _write(work / "rules.md", "No auto-upgrade.")
    artifacts = build_artifacts(
        [{"id": "rules", "type": "repo_doc", "title": "rules",
          "path": str(source.relative_to(ROOT)), "permission": "OWNED"}],
        repo_root=ROOT,
    )
    source.write_text("No auto-upgrade. Edited after hashing.", encoding="utf-8")
    ledger = _ledger([{"id": "c", "text": "t", "artifacts": ["rules"],
                       "quotes": ["No auto-upgrade."]}])
    problems = ledger.verify(artifacts, ROOT)
    assert any("bytes changed" in p for p in problems), problems
    assert any("no quote occurs" in p for p in problems), problems
    print("[ok] 7d. a bytes-changed artifact cannot satisfy a quote match")


def test_non_evidence_artifact_quote_does_not_satisfy_verification() -> None:
    work = _tmpdir()
    stock = _write(work / "stock.md", "No auto-upgrade.")
    owned = _write(work / "owned.md", "Unrelated owned fixture text.")
    artifacts = build_artifacts(
        [{"id": "stock", "type": "stock", "title": "stock",
          "path": str(stock.relative_to(ROOT)), "permission": "NONE"},
         {"id": "owned", "type": "repo_doc", "title": "owned",
          "path": str(owned.relative_to(ROOT)), "permission": "OWNED"}],
        repo_root=ROOT,
    )
    ledger = _ledger([{"id": "c", "text": "t",
                       "artifacts": ["stock", "owned"],
                       "quotes": ["No auto-upgrade."]}])
    problems = ledger.verify(artifacts, ROOT)
    assert any("cannot back a claim" in p for p in problems), problems
    assert any("no quote occurs" in p for p in problems), problems
    print("[ok] 7e. a non-evidence artifact cannot satisfy a quote match")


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



def test_stage_subtitles_writes_legacy_srt_and_receipt() -> None:
    from contentops.workflow.m5_subtitles_stage import stage_subtitles
    work = _project()
    script = {"lines": [{"id": "l1", "caption": "字幕行"}]}
    narration = {"duration_s": 1.0, "lines": [{"start": 0.0, "duration": 0.9}]}

    result = stage_subtitles(work, script, narration, format_time=_srt_time,
                             blocked_error=Blocked, write_json=_write_json)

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
    from contentops.workflow.m5_subtitles_stage import stage_subtitles
    work = _project()
    script = {"lines": [{"id": "l1", "caption": "一"},
                        {"id": "l2", "caption": "二"}]}
    narration = {"duration_s": 100.0,
                 "lines": [{"start": 0.0, "duration": 1.0},
                           {"start": 1.0, "duration": 1.0}]}
    message = _raises(Blocked, stage_subtitles, work, script, narration,
                      format_time=_srt_time, blocked_error=Blocked,
                      write_json=_write_json)
    assert "coverage" in message
    print("[ok] 17. subtitle coverage below 0.8 blocks the run")


def test_subtitle_malformed_revision_preserves_prior_srt_and_receipt() -> None:
    from contentops.workflow.m5_subtitles_stage import stage_subtitles
    work = _project()
    script = {"lines": [{"id": "l1", "caption": "One"}, {"id": "l2", "caption": "Two"}]}
    a = {"line_id": "l1", "start": 0, "duration": 4}
    b = {"line_id": "l2", "start": 4, "duration": 5}
    valid = {"duration_s": 10, "lines": [a, b]}
    result = stage_subtitles(work, script, valid, format_time=_srt_time,
                             blocked_error=Blocked, write_json=_write_json)
    assert result["coverage_ratio"] == 0.9
    paths = [work / result["path"], work / "receipts/subtitles.json"]
    previous = [p.read_bytes() for p in paths]
    variants = [
        (script, {"duration_s": 10, "lines": [a, {**b, "duration": 7}]}),
        (script, {"duration_s": 10, "lines": [b, a]}),
        (script, {"duration_s": 10, "lines": [a, {**b, "start": 3}]}),
        (script, {"duration_s": 10, "lines": [a, {**b, "line_id": "l1"}]}),
        (script, {"duration_s": 10, "lines": [a, {**b, "duration": float("nan")}]}),
        ({"lines": script["lines"][:1]}, valid),
        ({"lines": [script["lines"][0], {"id": "l2", "caption": "  "}]}, valid),
        ({"lines": script["lines"][:1]},
         {"duration_s": 10, "lines": [{"line_id": "l1", "start": 0, "duration": 1}]}),
    ]
    for text, timing in variants:
        _raises(Blocked, stage_subtitles, work, text, timing,
                format_time=_srt_time, blocked_error=Blocked, write_json=_write_json)
        assert [p.read_bytes() for p in paths] == previous


def test_storyboard_timeline_covers_the_pauses_between_lines() -> None:
    from contentops.workflow.m5_storyboard_stage import align_shots_to_narration
    shots = [{"duration": 4.0, "duration_s": 4.0},
             {"duration": 5.0, "duration_s": 5.0}]
    lines = [{"start": 0.0, "duration": 4.0},
             {"start": 4.5, "duration": 5.0}]
    align_shots_to_narration(shots, lines, blocked_error=Blocked)
    assert sum(shot["duration"] for shot in shots) == 9.5
    assert shots[0]["duration"] == 4.5, "first line owns its following pause"
    assert shots[-1]["duration"] == 5.0, "the final motion clip is not overextended"
    print("[ok] 19. each shot owns only its following inter-line pause")

    unchanged = [{"duration": 4.0, "duration_s": 4.0},
                 {"duration": 5.0, "duration_s": 5.0}]
    align_shots_to_narration(
        unchanged, [{"start": 0.0, "duration": 4.0}, {"start": 4.0, "duration": 5.0}],
        blocked_error=Blocked)
    assert unchanged[-1]["duration"] == 5.0


def test_m5_source_facade_preserves_duplicate_handling_and_receipt() -> None:
    from contentops.workflow import m5_source_stages
    WORKROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WORKROOT) as temporary:
        project = Path(temporary)
        refs = [{"id": "SRC-1", "url": "https://example.invalid/original",
                 "title": "Original source"}]
        _write(project / "sources" / "source-refs.json", json.dumps({
            "schema": m5_source_stages.SOURCE_REFS_SCHEMA, "refs": refs}))
        class FakeArtifact:
            def as_dict(self):
                return {"id": "SRC-1", "verified": True}

        built = {}

        def fake_builder(items, *, repo_root):
            built["items"] = list(items)
            built["repo_root"] = repo_root
            return {"SRC-1": FakeArtifact()}

        result = m5_source_stages.stage_sources(
            project, {"source_refs": refs}, repo_root=ROOT,
            source_ref_resolver=lambda p, c: m5_source_stages.declared_source_refs(
                p, c, blocked_error=Blocked),
            artifact_builder=fake_builder, write_json=_write_json)
        assert result["count"] == 1
        assert len(built["items"]) == 1 and built["repo_root"] == ROOT
        receipt = json.loads((project / "receipts" / "source-artifacts.json")
                             .read_text(encoding="utf-8"))
        assert receipt == {"schema": "contentops.m5-sources/v1",
                           "artifacts": [{"id": "SRC-1", "verified": True}]}
        conflict = [{**refs[0], "url": "https://example.invalid/conflict"}]
        _write(project / "sources" / "source-refs.json", json.dumps({
            "schema": m5_source_stages.SOURCE_REFS_SCHEMA, "refs": conflict}))
        reason = _raises(Blocked, m5_source_stages.declared_source_refs,
                         project, {"source_refs": refs}, blocked_error=Blocked)
        assert "conflicting duplicate source id: SRC-1" in reason


def test_m5_claim_facade_keeps_receipt_and_fail_closed_error() -> None:
    from contentops.workflow import m5_source_stages
    WORKROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WORKROOT) as temporary:
        project = Path(temporary)
        _write(project / "script" / "claims.json", "{}")
        ledger = mock.Mock()
        ledger.claims = {"C-1": object()}
        ledger.verify.return_value = ["source quote mismatch"]
        with mock.patch.object(ClaimLedger, "load", return_value=ledger) as load:
            reason = _raises(
                Blocked, m5_source_stages.stage_claims, project, {"SRC-1": object()},
                repo_root=ROOT, blocked_error=Blocked, ledger_type=ClaimLedger,
                write_json=_write_json)
            load.assert_called_once_with(project / "script" / "claims.json")
        assert "claims are not supported: source quote mismatch" in reason
        assert json.loads((project / "receipts" / "claim-verification.json")
                          .read_text(encoding="utf-8")) == {
            "schema": "contentops.claim-verification/v1",
            "ok": False, "problems": ["source quote mismatch"], "claims": 1}
        ledger.verify.return_value = []
        with mock.patch.object(ClaimLedger, "load", return_value=ledger):
            result = m5_source_stages.stage_claims(
                project, {}, repo_root=ROOT, blocked_error=Blocked,
                ledger_type=ClaimLedger, write_json=_write_json)
        assert result == {"ledger": ledger, "count": 1}
        assert json.loads((project / "receipts" / "claim-verification.json")
                          .read_text(encoding="utf-8"))["ok"] is True


def test_qc_matches_actual_subtitle_track_and_never_plain_bright_pixels() -> None:
    import qc_video
    from process_utils import hidden_run
    from shutil import which

    if not which("ffmpeg") or not which("ffprobe"):
        print("SKIP subtitle media fixtures: ffmpeg/ffprobe unavailable")
        return
    work = _project()
    expected = work / "expected.srt"
    expected.write_text("1\n00:00:00,200 --> 00:00:01,700\nExpected words\n", encoding="utf-8")
    other = work / "other.srt"
    other.write_text(expected.read_text(encoding="utf-8").replace("Expected", "Unrelated"),
                     encoding="utf-8")
    late = work / "late.srt"
    late.write_text(expected.read_text(encoding="utf-8").replace("00:00:00,200", "00:00:00,600"),
                    encoding="utf-8")
    for name, source, match in (("bright", None, False), ("wrong", other, False),
                                ("late", late, False), ("right", expected, True)):
        out = work / f"{name}.mp4"
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=white:s=160x96:d=2"]
        if source is not None:
            cmd += ["-i", str(source), "-map", "0:v", "-map", "1:s", "-c:s", "mov_text"]
        result = hidden_run([*cmd, "-c:v", "mpeg4", str(out)], timeout=30)
        assert result.returncode == 0, result.stderr
        check = qc_video._subtitles_burned(out, {"subtitle": expected.name}, work)
        assert check["ok"] is match, check
        if match:
            assert check["method"] == "decoded_matching_subtitle_track"


def test_final_audio_rejects_click_cancellation_and_missing_narration_windows() -> None:
    import qc_video
    from process_utils import hidden_run
    from shutil import which

    if not which("ffmpeg") or not which("ffprobe"):
        print("SKIP audio media fixtures: ffmpeg/ffprobe unavailable")
        return
    project = _project()
    source = project / "voice.wav"
    tone = "0.3*sin(2*PI*375*t)"
    active = f"if(lt(t,1),{tone},if(gte(t,2),{tone},0))"
    positive = f"aevalsrc={active.replace(',', chr(92) + ',')}:s=16000:d=3"

    def run(*arguments):
        result = hidden_run(["ffmpeg", "-nostdin", "-y", "-v", "error", *arguments], timeout=30)
        assert result.returncode == 0, result.stderr

    run("-f", "lavfi", "-i", positive, str(source))
    receipt = project / "receipts/narration.json"
    receipt.parent.mkdir(exist_ok=True)
    receipt.write_text(json.dumps({
        "schema": "contentops.m5-narration/v1", "audio": source.name,
        "sha256": qc_video._file_sha256(source),
        "lines": [{"start": 0, "duration": 1}, {"start": 2, "duration": 1}],
    }), encoding="utf-8")
    click = "if(lt(t\\,0.001)\\,0.9\\,0)"
    for key, fixture, state in (
        ("ok", positive, "SIGNAL_OK_LISTEN_REQUIRED"),
        ("silent", "anullsrc=r=16000:d=3", "NO_SUSTAINED_AUDIO"),
        ("click", f"aevalsrc={click}:s=16000:d=3", "NO_SUSTAINED_AUDIO"),
        ("cancel", f"aevalsrc={tone}|-{tone}:s=16000:d=3", "MONO_CANCELLATION_OR_SILENCE"),
        ("missing", f"aevalsrc=if(lt(t\\,1)\\,{tone}\\,0):s=16000:d=3",
         "NARRATION_WINDOWS_MISSING"),
    ):
        final = project / f"{key}.mp4"
        run("-f", "lavfi", "-i", "color=black:s=160x96:d=3", "-f", "lavfi", "-i", fixture,
            "-c:v", "mpeg4", "-c:a", "aac", str(final))
        result = qc_video.audio_is_not_silence(final, project)
        assert result["state"] == state, result
        assert result["human_listen"] == "PENDING_FOUNDER_REVIEW"
        if key == "ok":
            assert result["coverage_ratio"] == 1.0 and result["ok"], result
            good_video = final
    # An unrelated continuous tone can retain every technical energy window,
    # but the official QC path must not grade it as intelligible narration.
    deliverable = project / "final" / "easel.mp4"
    deliverable.parent.mkdir(exist_ok=True)
    run("-f", "lavfi", "-i", "color=black:s=160x96:d=3", "-f", "lavfi", "-i",
        "sine=frequency=880:sample_rate=16000:duration=3", "-c:v", "mpeg4", "-c:a", "aac",
        str(deliverable))
    qc = qc_video.qc(project)
    checked = {row["id"]: row for row in qc["checks"]}
    assert checked["voice_not_silence"]["state"] == "SIGNAL_OK_LISTEN_REQUIRED"
    assert checked["narration_intelligibility"]["state"] == "NEEDS_HUMAN"
    assert not checked["narration_intelligibility"]["ok"]
    source.write_bytes(b"changed source")
    assert qc_video.audio_is_not_silence(good_video, project)["state"] == "NARRATION_UNVERIFIED"


def test_legacy_narration_without_receipt_is_signal_pass_not_technical_fail() -> None:
    """A non-M5 storyboard must not become a hard QC FAIL for a missing receipt."""
    import qc_video
    import qc_visual
    from shutil import which

    if not which("ffmpeg") or not which("ffprobe"):
        print("SKIP audio media fixtures: ffmpeg/ffprobe unavailable")
        return
    project = _legacy_narration_project()
    final = project / "final" / "easel.mp4"
    _render_audio_video(final, "aevalsrc=0.3*sin(2*PI*375*t):s=16000:d=3",
                        full_canvas=True)
    assert not (project / "receipts" / "narration.json").exists()

    signal = qc_video.audio_is_not_silence(final, project)
    assert signal["ok"] is True, signal
    assert signal["state"] == "SIGNAL_OK_PROVENANCE_UNVERIFIED", signal
    assert signal["provenance_state"] == "PROVENANCE_UNVERIFIED", signal
    assert signal["human_listen"] == "PENDING_FOUNDER_REVIEW"
    # Without any project context there is likewise no receipt to verify, but
    # the physical signal check still describes the audio it actually measured.
    contextless = qc_video.audio_is_not_silence(final)
    assert contextless["ok"] is True, contextless
    assert contextless["provenance_state"] == "PROVENANCE_UNVERIFIED", contextless

    report = qc_video.qc(project)
    checked = {row["id"]: row for row in report["checks"]}
    assert checked["voice_not_silence"]["ok"] is True, checked["voice_not_silence"]
    assert checked["voice_not_silence"]["severity"] == "PASS"
    assert checked["voice_not_silence"]["state"] == "SIGNAL_OK_PROVENANCE_UNVERIFIED"
    # Energy is still not speech: listening stays a human INFO item, never a pass.
    assert checked["narration_intelligibility"]["severity"] == "INFO"
    assert checked["narration_intelligibility"]["state"] == "NEEDS_HUMAN"
    assert checked["narration_intelligibility"]["ok"] is False
    assert report["overall"] != "FAIL", report["overall"]
    assert qc_visual.technical_state(report) == "TECHNICAL_PASS"


def test_present_but_corrupt_narration_receipt_still_fails_closed() -> None:
    """Only an ABSENT receipt is legacy; a present broken one is a hard failure."""
    import qc_video
    import qc_visual
    from shutil import which

    if not which("ffmpeg") or not which("ffprobe"):
        print("SKIP audio media fixtures: ffmpeg/ffprobe unavailable")
        return
    project = _legacy_narration_project()
    final = project / "final" / "easel.mp4"
    _render_audio_video(final, "aevalsrc=0.3*sin(2*PI*375*t):s=16000:d=3",
                        full_canvas=True)
    receipt = project / "receipts" / "narration.json"
    receipt.parent.mkdir(parents=True, exist_ok=True)
    for payload in (
        "{not valid json",
        json.dumps({"schema": "other/v1", "audio": "assets/voice/narration.mp3",
                    "sha256": "0" * 64, "lines": [{"start": 0, "duration": 1}]}),
        json.dumps({"schema": "contentops.m5-narration/v1", "audio": "missing.wav",
                    "sha256": "0" * 64, "lines": [{"start": 0, "duration": 1}]}),
        json.dumps({"schema": "contentops.m5-narration/v1", "audio": "final/easel.mp4",
                    "sha256": "0" * 64, "lines": [{"start": 0, "duration": 1}]}),
    ):
        receipt.write_text(payload, encoding="utf-8")
        result = qc_video.audio_is_not_silence(final, project)
        assert result["ok"] is False, result
        assert result["state"] == "NARRATION_UNVERIFIED", result

    receipt.write_text("{not valid json", encoding="utf-8")
    report = qc_video.qc(project)
    checked = {row["id"]: row for row in report["checks"]}
    assert checked["voice_not_silence"]["ok"] is False
    assert checked["voice_not_silence"]["severity"] == "FAIL"
    assert checked["narration_intelligibility"]["severity"] == "INFO"
    assert report["overall"] == "FAIL"
    assert qc_visual.technical_state(report) == "TECHNICAL_FAIL"


def test_absent_receipt_never_waives_cancelled_or_click_only_audio() -> None:
    """Without the M5 receipt the physical signal gate must still fail closed."""
    import qc_video
    import qc_visual
    from shutil import which

    if not which("ffmpeg") or not which("ffprobe"):
        print("SKIP audio media fixtures: ffmpeg/ffprobe unavailable")
        return
    tone = "0.3*sin(2*PI*375*t)"
    click = "if(lt(t\\,0.001)\\,0.9\\,0)"
    for audio, state in (
        (f"aevalsrc={tone}|-{tone}:s=16000:d=3", "MONO_CANCELLATION_OR_SILENCE"),
        (f"aevalsrc={click}:s=16000:d=3", "NO_SUSTAINED_AUDIO"),
    ):
        project = _legacy_narration_project()
        final = project / "final" / "easel.mp4"
        _render_audio_video(final, audio, full_canvas=False)
        assert not (project / "receipts" / "narration.json").exists()
        result = qc_video.audio_is_not_silence(final, project)
        assert result["ok"] is False, result
        assert result["state"] == state, result
        report = qc_video.qc(project)
        checked = {row["id"]: row for row in report["checks"]}
        assert checked["voice_not_silence"]["ok"] is False
        assert checked["voice_not_silence"]["severity"] == "FAIL"
        assert report["overall"] == "FAIL"
        assert qc_visual.technical_state(report) == "TECHNICAL_FAIL"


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


def test_ac1_mp4_and_mov_import_as_container_verified_video() -> None:
    assert _video_tools_available(), (
        "ffmpeg and ffprobe are required for AC1/AC2 video container tests")
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        mp4 = project / "sources" / "recordings" / "demo.mp4"
        mov = project / "sources" / "recordings" / "capture.mov"
        _video_fixture(mp4, container="mp4")
        _video_fixture(mov, container="mov")

        context = ExecutionContext(project_dir=project, repo_root=project)
        router = AssetExecutionRouter(AssetPlanner(options=[AssetKind.REAL]))
        results = router.execute_all([
            PlanRequest(beat_id="b1", role="demo", requires_evidence=True),
            PlanRequest(beat_id="b2", role="demo", requires_evidence=True),
        ], context)

        assert all(result.outcome == OUTCOME_OK for result in results), (
            [result.reasons for result in results])
        assert len(context.registry.all()) >= 1
        assert [result.envelope.modality for result in results] == [
            MediaModality.VIDEO, MediaModality.VIDEO]
        assert [result.envelope.asset_kind for result in results] == [
            AssetKind.REAL, AssetKind.REAL]
        for result in results:
            assert validate_media_asset(result.envelope).approved, (
                validate_media_asset(result.envelope).failures)
            asset = Path(result.envelope.path)
            receipt = json.loads(
                (asset.parent / result.envelope.receipt_ref).read_text(encoding="utf-8"))
            assert receipt["modality"] == "VIDEO", receipt
            assert receipt["output_sha256"] == sha256_file(asset)
    print("[ok] AC1: MP4 and MOV import as container-verified VIDEO")


def test_ac1_pdf_is_refused_without_an_import_receipt_or_registered_asset() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        pdf = project / "sources" / "documents" / "spec.pdf"
        pdf.parent.mkdir(parents=True)
        pdf.write_bytes(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n")

        context = ExecutionContext(project_dir=project, repo_root=project)
        router = AssetExecutionRouter(AssetPlanner(options=[AssetKind.REAL]))
        result = router.execute_request(
            PlanRequest(beat_id="b1", role="evidence", requires_evidence=True), context)

        assert result.outcome == OUTCOME_UNSUPPORTED, result.outcome
        assert result.envelope is None
        assert context.registry.all() == []
        assert not list(project.rglob("*.receipt.json")), (
            "a refused PDF must not leave an import receipt")
    print("[ok] AC1: PDF is refused with no asset or import receipt")


def test_ac1_a_still_image_named_mov_is_refused_as_video() -> None:
    assert _video_tools_available(), (
        "ffmpeg and ffprobe are required for AC1/AC2 video container tests")
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        lying = project / "sources" / "screenshots" / "capture.mov"
        lying.parent.mkdir(parents=True)
        lying.write_bytes(_png_bytes(b"still-image"))

        context = ExecutionContext(project_dir=project, repo_root=project)
        router = AssetExecutionRouter(AssetPlanner(options=[AssetKind.REAL]))
        result = router.execute_request(
            PlanRequest(beat_id="b1", role="evidence", requires_evidence=True), context)

        assert result.outcome == OUTCOME_UNSUPPORTED, result.outcome
        assert result.envelope is None
        assert context.registry.all() == []
        assert not list(project.rglob("*.receipt.json"))
    print("[ok] AC1: a still image under a MOV name is refused by container check")


def test_ac1_a_rejected_derived_asset_cannot_be_placed() -> None:
    from contentops.media.media_envelope import HUMAN_REVIEW_REJECTED
    from contentops.media.media_transform import TRANSFORM_SCHEMA
    from contentops.media.quality_gate import (
        GATE_REJECTED,
        AssetQualityGate,
        build_manifest,
    )

    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        asset = work / "derived.png"
        asset.write_bytes(_png_bytes(b"derived"))
        receipt = {
            "schema": TRANSFORM_SCHEMA,
            "transform_type": "test_audio_policy",
            "source_asset_sha256": "a" * 64,
            "source_fingerprint": "b" * 64,
            "output_sha256": hashlib.sha256(asset.read_bytes()).hexdigest(),
            "derived": True,
            "generated": False,
            "production_ready": False,
            "human_review": HUMAN_REVIEW_REJECTED,
        }
        receipt_path = asset.with_name(asset.name + ".transform.json")
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        envelope = MediaAssetEnvelope(
            asset_id="derived",
            modality=MediaModality.IMAGE,
            path=str(asset),
            placement_id="beat-01",
            fingerprint="b" * 64,
            asset_kind=AssetKind.GENERATED_IMAGE,
            generated=True,
            evidence_capable=False,
            evidence_use=EvidenceUse.VISUAL_SUPPORT,
            derived_from="source",
            transform_receipt_ref=receipt_path.name,
            human_review=HUMAN_REVIEW_REJECTED,
        )
        decision = AssetQualityGate().evaluate(envelope)
        assert decision.state == GATE_REJECTED, decision.state
        manifest = build_manifest([envelope], [decision])
        assert manifest.timeline == []
        assert [item.asset_id for item in manifest.blocked_assets()] == ["derived"]
    print("[ok] AC1: a rejected derived asset cannot be placed on the timeline")


def test_ac2_each_beat_binds_its_own_video_and_per_beat_receipt() -> None:
    assert _video_tools_available(), (
        "ffmpeg and ffprobe are required for AC1/AC2 video container tests")
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        mp4 = project / "sources" / "recordings" / "demo.mp4"
        mov = project / "sources" / "recordings" / "capture.mov"
        _video_fixture(mp4, container="mp4")
        _video_fixture(mov, container="mov")

        context = ExecutionContext(project_dir=project, repo_root=project)
        router = AssetExecutionRouter(AssetPlanner(options=[AssetKind.SCREEN_RECORDING]))
        results = router.execute_all([
            PlanRequest(beat_id="b1", role="demo", requires_evidence=True),
            PlanRequest(beat_id="b2", role="demo", requires_evidence=True),
        ], context)

        assert all(result.outcome == OUTCOME_OK for result in results), (
            [result.reasons for result in results])
        paths = [result.envelope.path for result in results]
        assert len(set(paths)) == 2, f"beats collapsed onto one asset: {paths}"
        refs = [result.envelope.receipt_ref for result in results]
        assert refs == ["demo.mp4.b1.receipt.json", "capture.mov.b2.receipt.json"]
        for result in results:
            asset = Path(result.envelope.path)
            assert not (asset.parent / (asset.name + ".receipt.json")).exists(), (
                "the legacy shared receipt must not be used")
            receipt = json.loads(
                (asset.parent / result.envelope.receipt_ref).read_text(encoding="utf-8"))
            assert receipt["beat_id"] == result.beat_id
            assert receipt["canonical_path"] == str(asset)
            assert receipt["output_sha256"] == sha256_file(asset)
            assert validate_media_asset(result.envelope).approved, (
                validate_media_asset(result.envelope).failures)
    print("[ok] AC2: each beat binds its own video and per-beat receipt")


def test_ac2_one_recording_never_feeds_two_recording_beats() -> None:
    assert _video_tools_available(), (
        "ffmpeg and ffprobe are required for AC1/AC2 video container tests")
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        mp4 = project / "sources" / "recordings" / "only.mp4"
        _video_fixture(mp4, container="mp4")

        context = ExecutionContext(project_dir=project, repo_root=project)
        router = AssetExecutionRouter(AssetPlanner(options=[AssetKind.SCREEN_RECORDING]))
        results = router.execute_all([
            PlanRequest(beat_id="b1", role="demo", requires_evidence=True),
            PlanRequest(beat_id="b2", role="demo", requires_evidence=True),
        ], context)

        assert results[0].outcome == OUTCOME_OK, results[0].reasons
        assert results[1].outcome == OUTCOME_NEEDS_CAPTURE, results[1].outcome
        assert results[1].envelope is None
        receipt = mp4.parent / "only.mp4.b1.receipt.json"
        assert json.loads(receipt.read_text(encoding="utf-8"))["beat_id"] == "b1"
        assert not (mp4.parent / "only.mp4.b2.receipt.json").exists()
    print("[ok] AC2: a second evidence beat never reuses the only recording")


def test_ac2_real_asset_locator_hint_contract() -> None:
    """Characterizes RealAssetLocator.locate(hint=...) directly.

    PlanRequest/PlannedAsset carry the hint and _execute_real forwards it to
    the locator; this test locks down the locator contract itself.
    """
    from contentops.media.asset_execution import RealAssetLocator

    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        shots = project / "sources" / "screenshots"
        shots.mkdir(parents=True)
        first = shots / "a-alpha.png"
        target = shots / "z-target.png"
        first.write_bytes(_png_bytes(b"alpha"))
        target.write_bytes(_png_bytes(b"target"))

        locator = RealAssetLocator(project_dir=project, repo_root=project)
        chosen = locator.locate(AssetKind.SCREENSHOT, hint="sources/screenshots/z-target.png")
        assert chosen is not None and chosen.name == "z-target.png", chosen
        missing = locator.locate(AssetKind.SCREENSHOT, hint="sources/screenshots/missing.png")
        assert missing is None, missing
    print("[ok] AC2: RealAssetLocator hint selects the hinted asset and refuses missing hints")


def test_ac2_execute_request_honors_explicit_hint() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        shots = project / "sources" / "screenshots"
        shots.mkdir(parents=True)
        alpha = shots / "a-alpha.png"
        target = shots / "z-target.png"
        alpha.write_bytes(_png_bytes(b"alpha"))
        target.write_bytes(_png_bytes(b"target"))

        context = ExecutionContext(project_dir=project, repo_root=project)
        router = AssetExecutionRouter(AssetPlanner(options=[AssetKind.SCREENSHOT]))
        result = router.execute_request(
            PlanRequest(
                beat_id="b1",
                role="screenshot",
                requires_evidence=True,
                hint="sources/screenshots/z-target.png",
            ),
            context,
        )

        assert result.outcome == OUTCOME_OK, result.reasons
        assert result.envelope is not None
        assert Path(result.envelope.path) == target, result.envelope.path
        assert result.envelope.sha256 == sha256_file(target)
        assert result.envelope.sha256 != sha256_file(alpha)
    print("[ok] AC2: execute_request honors an explicit hint end-to-end")


def test_ac2_execute_request_missing_hint_fails_closed() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        shots = project / "sources" / "screenshots"
        shots.mkdir(parents=True)
        alpha = shots / "a-alpha.png"
        alpha.write_bytes(_png_bytes(b"alpha"))

        context = ExecutionContext(project_dir=project, repo_root=project)
        router = AssetExecutionRouter(AssetPlanner(options=[AssetKind.SCREENSHOT]))
        result = router.execute_request(
            PlanRequest(
                beat_id="b1",
                role="screenshot",
                requires_evidence=True,
                hint="sources/screenshots/missing.png",
            ),
            context,
        )

        assert result.outcome == OUTCOME_MISSING_REAL_ASSET, result.outcome
        assert result.envelope is None
        reasons = " ".join(result.reasons)
        assert "missing.png" in reasons, reasons
        assert context.registry.all() == []
        assert not (shots / "a-alpha.png.b1.receipt.json").exists()
    print("[ok] AC2: a missing hint fails closed and never falls back to another file")


def test_ac2_whitespace_hint_fails_closed_without_scan_fallback() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        shots = project / "sources" / "screenshots"
        shots.mkdir(parents=True)
        (shots / "a-alpha.png").write_bytes(_png_bytes(b"alpha"))

        context = ExecutionContext(project_dir=project, repo_root=project)
        router = AssetExecutionRouter(AssetPlanner(options=[AssetKind.SCREENSHOT]))
        result = router.execute_request(
            PlanRequest(
                beat_id="b1",
                role="screenshot",
                requires_evidence=True,
                hint="   ",
            ),
            context,
        )

        assert result.outcome == OUTCOME_MISSING_REAL_ASSET, result.outcome
        assert result.envelope is None
        assert context.registry.all() == []
    print("[ok] AC2: a whitespace-only hint never silently falls back to directory scan")


def test_ac2_empty_hint_fails_closed_without_scan_fallback() -> None:
    from contentops.media.asset_execution import RealAssetLocator

    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        shots = project / "sources" / "screenshots"
        shots.mkdir(parents=True)
        (shots / "a-alpha.png").write_bytes(_png_bytes(b"alpha"))

        context = ExecutionContext(project_dir=project, repo_root=project)
        locator = RealAssetLocator(project_dir=project, repo_root=project)
        assert locator.locate(AssetKind.SCREENSHOT, hint="") is None

        router = AssetExecutionRouter(AssetPlanner(options=[AssetKind.SCREENSHOT]))
        result = router.execute_request(
            PlanRequest(
                beat_id="b1",
                role="screenshot",
                requires_evidence=True,
                hint="",
            ),
            context,
        )

        assert result.outcome == OUTCOME_MISSING_REAL_ASSET, result.outcome
        assert result.envelope is None
        assert context.registry.all() == []
        reasons = " ".join(result.reasons)
        assert "''" in reasons, reasons
    print("[ok] AC2: an empty hint fails closed and never falls back to directory scan")


def test_ac2_plan_preserves_hint_without_changing_evidence_use() -> None:
    router = AssetExecutionRouter(AssetPlanner(options=[AssetKind.SCREENSHOT]))

    support = router.plan_for(
        PlanRequest(beat_id="s1", role="hook", hint="sources/screenshots/hook.png")
    )
    assert support.hint == "sources/screenshots/hook.png"
    assert support.evidence_use == EvidenceUse.VISUAL_SUPPORT
    assert support.requires_evidence is False

    evidence = router.plan_for(
        PlanRequest(
            beat_id="b1",
            role="screenshot",
            requires_evidence=True,
            hint="sources/screenshots/proof.png",
        )
    )
    assert evidence.hint == "sources/screenshots/proof.png"
    assert evidence.evidence_use == EvidenceUse.EVIDENCE
    assert evidence.requires_evidence is True
    print("[ok] AC2: plan() preserves hint without changing evidence_use")


def test_ac5_a_historical_receipt_is_never_mutated_to_fake_evidence() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        shots = project / "sources" / "screenshots"
        shots.mkdir(parents=True)
        asset = shots / "a.png"
        asset.write_bytes(_png_bytes(b"AAA"))
        receipt = shots / "a.png.b1.receipt.json"
        historical = {
            "schema": IMPORT_SCHEMA,
            "beat_id": "b1",
            "human_review": "APPROVED",
            "output_sha256": "0" * 64,
        }
        receipt.write_text(json.dumps(historical), encoding="utf-8")
        before = receipt.read_bytes()

        context = ExecutionContext(project_dir=project, repo_root=project)
        router = AssetExecutionRouter(AssetPlanner(options=[AssetKind.SCREENSHOT]))
        result = router.execute_request(
            PlanRequest(beat_id="b1", role="screenshot", requires_evidence=True), context)

        assert result.outcome == OUTCOME_UNSUPPORTED, result.outcome
        assert result.envelope is None
        assert context.registry.all() == []
        assert receipt.read_bytes() == before, "a historical receipt was mutated"
        assert sorted(path.name for path in shots.iterdir()) == ["a.png", "a.png.b1.receipt.json"]
    print("[ok] AC5: a historical receipt is never mutated to fake evidence")


def test_ac5_a_changed_asset_cannot_reuse_a_stale_receipt() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        shots = project / "sources" / "screenshots"
        shots.mkdir(parents=True)
        asset = shots / "a.png"
        asset.write_bytes(_png_bytes(b"AAA"))
        request = PlanRequest(beat_id="b1", role="screenshot", requires_evidence=True)
        first = AssetExecutionRouter(AssetPlanner(options=[AssetKind.SCREENSHOT])) \
            .execute_request(request, ExecutionContext(project_dir=project, repo_root=project))
        assert first.outcome == OUTCOME_OK, first.reasons
        receipt = shots / first.envelope.receipt_ref
        before = receipt.read_bytes()

        asset.write_bytes(_png_bytes(b"BBB"))
        second = AssetExecutionRouter(AssetPlanner(options=[AssetKind.SCREENSHOT])) \
            .execute_request(request, ExecutionContext(project_dir=project, repo_root=project))

        assert second.outcome == OUTCOME_UNSUPPORTED, second.outcome
        assert second.envelope is None
        assert receipt.read_bytes() == before, "the stale receipt was rewritten"
        assert not validate_media_asset(first.envelope).approved, (
            "changed bytes must invalidate the previously recorded receipt")
    print("[ok] AC5: changed bytes cannot reuse a stale receipt")


def test_ac5_idempotent_reimport_leaves_the_receipt_byte_identical() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary) / "proj"
        shots = project / "sources" / "screenshots"
        shots.mkdir(parents=True)
        (shots / "a.png").write_bytes(_png_bytes(b"AAA"))
        request = PlanRequest(beat_id="b1", role="screenshot", requires_evidence=True)
        router = AssetExecutionRouter(AssetPlanner(options=[AssetKind.SCREENSHOT]))
        first = router.execute_request(
            request, ExecutionContext(project_dir=project, repo_root=project))
        assert first.outcome == OUTCOME_OK, first.reasons
        receipt = shots / first.envelope.receipt_ref
        before = receipt.read_bytes()

        second = router.execute_request(
            request, ExecutionContext(project_dir=project, repo_root=project))
        assert second.outcome == OUTCOME_OK, second.reasons
        assert receipt.read_bytes() == before
        assert second.envelope.receipt_ref == first.envelope.receipt_ref
    print("[ok] AC5: an identical reimport is idempotent and does not mutate the receipt")



def test_m5_account_dna_uses_explicit_repo_root() -> None:
    from contentops.workflow import m5_account_dna

    with tempfile.TemporaryDirectory() as temporary:
        repo = Path(temporary)
        accounts = repo / "config" / "accounts"
        accounts.mkdir(parents=True)
        (accounts / "dna-account.json").write_text(json.dumps({
            "audio": {
                "digital_presenter": {"enabled": True, "provider": "minimax-h3"},
                "voice": {"provider_hint": "minimax_m_plan/speech-2.8-hd",
                          "voice_alias": "founder_primary_v1"},
            },
        }), encoding="utf-8")
        config = {"account_slug": "dna-account"}
        try:
            m5_account_dna._load_digital_presenter_profile(config)
        except TypeError:
            pass
        else:
            raise AssertionError("profile loader must require explicit repo_root")
        assert m5_account_dna._load_digital_presenter_profile(
            config, repo_root=repo) == {"enabled": True, "provider": "minimax-h3"}
        assert m5_account_dna._load_narration_profile(
            config, repo_root=repo)["voice_alias"] == "founder_primary_v1"
        assert m5_account_dna._resolve_narration_defaults(
            config, repo_root=repo) == {
                "provider": "minimax", "voice": "founder_primary_v1",
                "model": "speech-2.8-hd"}
        assert m5_account_dna._motion_backend_token(
            {"backend": " ART-MOTION "}) == "art-motion"
        assert m5_account_dna._motion_backend_token("") is None
        assert m5_account_dna.MOTION_DISABLED_TOKENS == frozenset(
            {"none", "off", "disabled", "static"})
        project = repo / "project"
        (project / "receipts").mkdir(parents=True)
        (project / "receipts" / "production-intent.json").write_text(
            json.dumps({"motion_backend": "none"}), encoding="utf-8")
        assert m5_account_dna._declared_motion_none(project, "art-motion") is True
        try:
            m5_account_dna.require_bookend_decision(
                {"enabled": True}, blocked_error=Blocked)
        except Blocked as exc:
            assert "UNDECIDED" in str(exc)
        else:
            raise AssertionError("unresolved bookend must fail closed")
    print("[ok] account-DNA helpers take an explicit repo_root and keep policy")


def test_m5_account_dna_facades_delegate_with_root_and_blocked_error() -> None:
    from contentops.workflow import m5_account_dna

    sentinel = {"provider": "minimax", "voice": "v", "model": "m"}
    with mock.patch.object(m5_account_dna, "_resolve_narration_defaults",
                           return_value=sentinel) as resolve:
        assert m5_account_dna._resolve_narration_defaults(
            {"account_slug": "x"}, repo_root=ROOT) is sentinel
        resolve.assert_called_once_with({"account_slug": "x"}, repo_root=ROOT)
    with mock.patch.object(m5_account_dna, "_load_digital_presenter_profile",
                           return_value={}) as load_presenter:
        assert m5_account_dna._load_digital_presenter_profile(
            {"account_slug": "x"}, repo_root=ROOT) == {}
        load_presenter.assert_called_once_with({"account_slug": "x"}, repo_root=ROOT)
    with mock.patch.object(m5_account_dna, "_load_narration_profile",
                           return_value={}) as load_voice:
        assert m5_account_dna._load_narration_profile(
            {"account_slug": "x"}, repo_root=ROOT) == {}
        load_voice.assert_called_once_with({"account_slug": "x"}, repo_root=ROOT)
    assert m5_account_dna._motion_backend_token({"backend": "art-motion"}) == "art-motion"
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary)
        (project / "receipts").mkdir()
        (project / "receipts" / "production-intent.json").write_text(
            json.dumps({"motion_backend": "off"}), encoding="utf-8")
        assert m5_account_dna._declared_motion_none(project, None) is True
    try:
        m5_account_dna._select_motion_backend({"backend": "other"}, None,
                                              blocked_error=Blocked)
    except Blocked as exc:
        assert "unsupported motion backend 'other'" in str(exc)
    else:
        raise AssertionError("kept selector must refuse an unsupported backend")
    try:
        m5_account_dna.require_bookend_decision({}, provider="minimax-h3",
                                                blocked_error=Blocked)
    except Blocked as exc:
        assert "UNDECIDED" in str(exc)
    else:
        raise AssertionError("bookend policy must refuse an undecided bookend")
    print("[ok] account-DNA helpers keep explicit seams and fail closed")


def test_malformed_preview_import_receipt_fails_closed() -> None:
    from contentops.media.rights_gate import RightsError, is_local_preview_origin
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary)
        receipt = project / "receipts" / "user-assets-import.json"
        receipt.parent.mkdir(parents=True)
        assert is_local_preview_origin({"id": "unrelated"}, project) is False
        receipt.write_text("{", encoding="utf-8")
        _raises(RightsError, is_local_preview_origin, {"id": "unrelated"}, project)
        receipt.unlink()
        receipt.mkdir()
        _raises(RightsError, is_local_preview_origin, {"id": "unrelated"}, project)
    print("[ok] malformed preview import receipts fail closed")


def test_preview_clearance_rejects_malformed_review_inputs() -> None:
    from contentops.media.rights_gate import RightsError, _require_preview_clearance
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary)
        for reviewed in (None, [], {}):
            _raises(RightsError, _require_preview_clearance,
                    {"rights": {}}, reviewed, project)
        _raises(RightsError, _require_preview_clearance, {"rights": ["not-a-dict"]},
                {"review_evidence": "x", "review_evidence_sha256": "y"}, project)
    print("[ok] preview clearance rejects malformed review inputs")


TESTS = (
    test_workbench_resolver_requires_generated_profile_overlay_verification,
    test_artifact_hashes_bytes_and_records_permission,
    test_permission_none_is_not_evidence_capable,
    test_artifact_outside_the_repository_is_refused,
    test_missing_file_and_unknown_permission_are_refused,
    test_verify_bytes_detects_a_single_byte_change,
    test_build_artifacts_rejects_duplicates_and_incomplete_refs,
    test_valid_claim_verifies_with_a_verbatim_quote,
    test_claim_without_a_matching_quote_is_reported,
    test_every_supplied_quote_is_verified_independently,
    test_empty_or_whitespace_quote_is_rejected,
    test_changed_artifact_quote_does_not_satisfy_verification,
    test_non_evidence_artifact_quote_does_not_satisfy_verification,
    test_claim_cannot_cite_a_non_evidence_artifact,
    test_claim_citing_unknown_or_changed_artifacts_is_reported,
    test_malformed_ledgers_are_refused,
    test_require_used_names_claims_the_script_never_cites,
    test_qc_matches_actual_subtitle_track_and_never_plain_bright_pixels,
    test_final_audio_rejects_click_cancellation_and_missing_narration_windows,
    test_legacy_narration_without_receipt_is_signal_pass_not_technical_fail,
    test_present_but_corrupt_narration_receipt_still_fails_closed,
    test_absent_receipt_never_waives_cancelled_or_click_only_audio,
    test_a_screen_recording_is_classified_as_video_not_a_still,
    test_a_file_that_is_not_an_image_is_refused_by_the_real_executor,
    test_media_validation_refuses_a_wrong_container_for_its_modality,
    test_each_evidence_beat_binds_its_own_material_and_receipt,
    test_a_second_evidence_beat_never_reuses_the_only_file,
    test_ac1_mp4_and_mov_import_as_container_verified_video,
    test_ac1_pdf_is_refused_without_an_import_receipt_or_registered_asset,
    test_ac1_a_still_image_named_mov_is_refused_as_video,
    test_ac1_a_rejected_derived_asset_cannot_be_placed,
    test_ac2_each_beat_binds_its_own_video_and_per_beat_receipt,
    test_ac2_one_recording_never_feeds_two_recording_beats,
    test_ac2_real_asset_locator_hint_contract,
    test_ac2_execute_request_honors_explicit_hint,
    test_ac2_execute_request_missing_hint_fails_closed,
    test_ac2_whitespace_hint_fails_closed_without_scan_fallback,
    test_ac2_empty_hint_fails_closed_without_scan_fallback,
    test_ac2_plan_preserves_hint_without_changing_evidence_use,
    test_ac5_a_historical_receipt_is_never_mutated_to_fake_evidence,
    test_ac5_a_changed_asset_cannot_reuse_a_stale_receipt,
    test_ac5_idempotent_reimport_leaves_the_receipt_byte_identical,
    test_stage_subtitles_writes_legacy_srt_and_receipt,
    test_stage_subtitles_refuses_poor_coverage,
    test_subtitle_malformed_revision_preserves_prior_srt_and_receipt,
    test_storyboard_timeline_covers_the_pauses_between_lines,
    test_m5_source_facade_preserves_duplicate_handling_and_receipt,
    test_m5_claim_facade_keeps_receipt_and_fail_closed_error,
    test_m5_account_dna_uses_explicit_repo_root,
    test_m5_account_dna_facades_delegate_with_root_and_blocked_error,
    test_malformed_preview_import_receipt_fails_closed,
    test_preview_clearance_rejects_malformed_review_inputs,
)


def main() -> int:
    from test_harness import run_suite
    return run_suite(TESTS, "evidence and media contracts")


if __name__ == "__main__":
    sys.exit(main())
