"""The copy fingerprint must cover what the film shows and claims, not only what
it narrates.

The failure this prevents: a review is approved, then the clip behind a shot is
swapped, or the caption is rewritten, or a claim is rebound to different
evidence — and the fingerprint does not move, so a stale ``APPROVED`` still
passes. That was possible while ``video``, ``caption``, ``claim`` and ``source``
were absent from ``COPY_FIELDS``.
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.workflow import copy_review, preresearch  # noqa: E402


def _seed_intent(project: Path) -> dict:
    """The router-shaped intent this fixture's research is done against."""
    intent = {
        "schema": preresearch.INTENT_SCHEMA,
        "account_id": "x-superplay-1024",
        "account_profile_version": "acc-x-superplay-1024@v3",
        "route_mode": "USER_TOPIC",
        "topic": "Regression fixture topic",
        "evidence_status": "verification_required",
        "approval_status": "pending",
        "target_pipeline": "VIDEO",
        "brief_status": "draft",
        "route_context": {"mode": "USER_TOPIC", "topic_origin": "USER_INPUT"},
        "created_at": "2026-11-12T09:00:00Z",
    }
    folder = project / preresearch.RESEARCH_DIR
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "content-intent.json").write_text(
        json.dumps(intent, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    return intent


def _seed_preresearch(project: Path) -> None:
    """CLI fixtures need a signed research gate before a copy decision."""
    _seed_intent(project)
    folder = project / preresearch.RESEARCH_DIR
    (folder / "project-reading.md").write_text(
        "# Project read-through\n\n## Files read\n\n"
        "- `docs/RUNBOOK.md` records the stable entry commands.\n"
        "- `scripts/copy_review.py` records the copy decision.\n"
        "- `src/contentops/workflow/copy_review.py` computes the fingerprint.\n\n"
        "## Findings\n\n- A copy decision is bound to a fingerprint.\n",
        encoding="utf-8")
    (folder / "outline.md").write_text(
        "# Outline\n\n## Topic\n\n- Fingerprint regression fixture.\n\n"
        "## Video\n\n- One shot.\n\n## Graphic\n\n- One draft.\n\n"
        "## Evidence\n\n- Three sources.\n", encoding="utf-8")
    (folder / "evidence-list.json").write_text(json.dumps({
        "schema": "contentops.precopy-research-evidence/v1",
        "items": [
            {"id": "S1", "kind": "primary", "title": "LoRA paper",
             "url": "https://arxiv.org/abs/2106.09685"},
            {"id": "S2", "kind": "primary", "title": "QLoRA paper",
             "url": "https://arxiv.org/abs/2305.14314"},
            {"id": "S3", "kind": "official", "title": "Runbook",
             "url": "repo://docs/RUNBOOK.md"},
        ]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (folder / "boundary.md").write_text(
        "# Boundary\n\nThis phase does not render or publish.\n"
        "- `production_ready: false`\n- `publish_authorized: false`\n"
        "- Research approval is not copy approval.\n", encoding="utf-8")
    (project / preresearch.AUTHOR_DIRECTION).write_text(json.dumps({
        "schema": preresearch.AUTHOR_SCHEMA, "audience": "Synthetic fixture audience",
        "thesis": "Synthetic statement for a test", "basis": "Fixture inputs only",
        "boundary": "No real operating claims", "confirmed_by_author": True,
        "intent_sha256": hashlib.sha256((project / preresearch.INTENT_FILE).read_bytes()).hexdigest(),
    }), encoding="utf-8")
    preresearch.approve(project, reviewer="Fixture Reviewer",
                        opinion="research reviewed for the CLI fixture")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _project(temp: Path) -> Path:
    """A minimal but realistic project: script, captions, asset map, media."""
    script = temp / "script"
    script.mkdir()
    (script / "master.md").write_text("# script\nhook line\n", encoding="utf-8")
    (script / "cut.srt").write_text(
        "1\n00:00:00,000 --> 00:00:05,000\n第一句\n", encoding="utf-8")
    (script / "lines.json").write_text(
        json.dumps({"lines": [{"line": 0, "text": "第一句"}]}, ensure_ascii=False),
        encoding="utf-8")
    (script / "claim-map.json").write_text(
        json.dumps({"claims": [{"id": "C1", "source": "A-ONE"}]}, ensure_ascii=False),
        encoding="utf-8")
    (script / "cut-plan.json").write_text(
        json.dumps({"schema": "contentops.cut-plan/v1",
                    "placements": [{"id": "P-01", "asset_id": "A-ONE"}]},
                   ensure_ascii=False), encoding="utf-8")
    (script / "script.json").write_text(
        json.dumps({"schema": "contentops.m5-script/v1",
                    "lines": [{"id": "s1", "narration": "第一句"}]},
                   ensure_ascii=False), encoding="utf-8")
    # Generated text: the pipeline writes it, so it must not be bound.
    (script / "narration.txt").write_text("第一句\n", encoding="utf-8")
    (temp / "motion").mkdir()
    (temp / "motion" / "timeline.json").write_text(
        json.dumps({"segments": [{"clip": "p00", "duration": 5.0}]}, ensure_ascii=False),
        encoding="utf-8")
    (temp / "receipts").mkdir()
    # Generated per-line timings: derived from the narration, never hashed.
    (temp / "receipts" / "voice-lines.json").write_text(
        json.dumps({"lines": [{"line": 0, "duration_s": 5.0}]}, ensure_ascii=False),
        encoding="utf-8")
    media = temp / "work" / "motion"
    media.mkdir(parents=True)
    clip = media / "beat-00.mp4"
    clip.write_bytes(b"clip bytes v1")
    (script / "assets.json").write_text(json.dumps({
        "schema": "contentops.asset-map/v1",
        "assets": {
            "A-ONE": {"kind": "motion", "path": "project://work/motion/beat-00.mp4",
                      "sha256": _sha(clip.read_bytes()), "evidence_capable": False},
        },
    }, ensure_ascii=False), encoding="utf-8")
    shot = {"unit": "u1", "narration": "第一句", "caption": "第一句",
            "claim": "C1", "image": None, "video": "project://work/motion/beat-00.mp4",
            "source": "project://work/motion/beat-00.mp4", "source_type": "motion",
            "duration": 5.0, "function": "proof", "dna_role": "support"}
    (script / "storyboard.json").write_text(json.dumps({
        "size": "1080x1920", "narration": "project://work/narration.wav",
        "subtitle": "project://assets/captions/cut.srt", "runtime": {"release": "v0.2.1"},
        "shots": [shot],
    }, ensure_ascii=False), encoding="utf-8")
    return temp


def _board(project: Path) -> dict:
    return json.loads((project / "script" / "storyboard.json").read_text(encoding="utf-8"))


def _write_board(project: Path, document: dict) -> None:
    (project / "script" / "storyboard.json").write_text(
        json.dumps(document, ensure_ascii=False), encoding="utf-8")


def _approve(project: Path) -> dict:
    return copy_review.decide(project, status_value="APPROVED", reviewer="test-reviewer",
                              opinion="fixture approval for a fingerprint test",
                              reviewed_at="2026-11-01T00:00:00Z")


def test_swapping_the_video_invalidates_the_review():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        _approve(project)
        assert copy_review.status(project)["state"] == "APPROVED"
        document = _board(project)
        document["shots"][0]["video"] = "project://work/motion/beat-01.mp4"
        _write_board(project, document)
        gate = copy_review.status(project)
        assert gate["state"] == "STALE", gate
        assert gate["ok"] is False


def test_changing_the_caption_invalidates_the_review():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        _approve(project)
        (project / "script" / "cut.srt").write_text(
            "1\n00:00:00,000 --> 00:00:05,000\n换了一句\n", encoding="utf-8")
        assert copy_review.status(project)["state"] == "STALE"


def test_changing_the_claim_binding_invalidates_the_review():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        _approve(project)
        document = _board(project)
        document["shots"][0]["claim"] = "C2"
        _write_board(project, document)
        assert copy_review.status(project)["state"] == "STALE"


def test_changing_the_source_invalidates_the_review():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        _approve(project)
        document = _board(project)
        document["shots"][0]["source"] = "project://sources/other.png"
        _write_board(project, document)
        assert copy_review.status(project)["state"] == "STALE"


def test_replacing_the_bytes_behind_an_unchanged_path_is_asset_drift():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        _approve(project)
        assert copy_review.status(project)["ok"] is True
        (project / "work" / "motion" / "beat-00.mp4").write_bytes(b"clip bytes v2")
        gate = copy_review.status(project)
        assert gate["state"] == "ASSET_DRIFT", gate
        assert gate["ok"] is False
        assert gate["asset_drift"][0]["asset_id"] == "A-ONE"


def test_missing_review_blocks():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        gate = copy_review.status(project)
        assert gate["state"] == "NOT_REVIEWED"
        assert gate["ok"] is False
        assert "--confirm" in gate["remedy"]
        try:
            copy_review.require_approved(project)
        except copy_review.CopyReviewRequired:
            pass
        else:
            raise AssertionError("a missing review must raise")


def test_a_stale_sha_blocks():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        record = _approve(project)
        record["copy_sha256"] = "0" * 64
        (project / "receipts" / "script-review.json").write_text(
            json.dumps(record), encoding="utf-8")
        gate = copy_review.status(project)
        assert gate["state"] == "STALE"
        assert gate["ok"] is False


# ---------------------------------------------------------------------------
# approval identity, input version and valid-record binding
# ---------------------------------------------------------------------------


def _bound_record(project: Path, **overrides) -> dict:
    record = {
        "schema": copy_review.SCHEMA,
        "status": "APPROVED",
        "reviewer": "test-reviewer",
        "opinion": "fixture approval bound to this copy",
        "reviewed_at": "2026-11-01T00:00:00Z",
        "copy_sha256": copy_review.copy_fingerprint(project),
    }
    record.update(overrides)
    return record


def _write_record(project: Path, record: dict) -> None:
    path = project / copy_review.RECORD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record), encoding="utf-8")


def test_decide_binds_identity_version_and_the_exact_input_hash():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        record = _approve(project)
        assert record["schema"] == copy_review.SCHEMA
        assert record["reviewer"] == "test-reviewer"
        assert record["opinion"].strip()
        assert record["reviewed_at"].strip()
        assert record["copy_sha256"] == copy_review.copy_fingerprint(project)
        gate = copy_review.status(project)
        assert gate["ok"] is True
        assert gate["reviewer"] == "test-reviewer"


def test_an_approval_without_a_named_human_is_refused():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        record = _bound_record(project)
        record.pop("reviewer")
        _write_record(project, record)
        gate = copy_review.status(project)
        assert gate["ok"] is False, gate
        assert gate["state"] == "INVALID_RECORD", gate
        try:
            copy_review.require_approved(project)
        except copy_review.CopyReviewRequired:
            pass
        else:
            raise AssertionError("an approval with no named human must be refused")


def test_a_blank_reviewer_is_not_a_named_human():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        _write_record(project, _bound_record(project, reviewer="   "))
        gate = copy_review.status(project)
        assert gate["ok"] is False, gate
        assert gate["state"] == "INVALID_RECORD", gate


def test_an_approval_without_a_written_opinion_is_refused():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        _write_record(project, _bound_record(project, opinion="  "))
        gate = copy_review.status(project)
        assert gate["ok"] is False, gate
        assert gate["state"] == "INVALID_RECORD", gate


def test_a_record_of_another_schema_is_refused():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        _write_record(project, _bound_record(project, schema="contentops.human-review/v1"))
        gate = copy_review.status(project)
        assert gate["ok"] is False, gate
        assert gate["state"] == "INVALID_RECORD", gate


def test_a_record_without_an_input_hash_is_refused():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        record = _bound_record(project)
        record.pop("copy_sha256")
        _write_record(project, record)
        gate = copy_review.status(project)
        assert gate["ok"] is False, gate
        assert gate["state"] == "STALE", gate


def test_build_metadata_does_not_invalidate_the_review():
    """Rewriting paths the pipeline owns must not force a new review."""
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        _approve(project)
        document = _board(project)
        document["narration"] = "project://work/narration-110x.wav"
        document["subtitle"] = "project://assets/captions/cut-110x.srt"
        document["runtime"] = {"release": "v0.2.1", "commit": "deadbeef"}
        document["engine"] = "easel"
        _write_board(project, document)
        gate = copy_review.status(project)
        assert gate["state"] == "APPROVED", gate


def test_declared_assets_are_part_of_the_fingerprint():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        before = copy_review.copy_fingerprint(project)
        assets = json.loads((project / "script" / "assets.json").read_text(encoding="utf-8"))
        assets["assets"]["A-ONE"]["sha256"] = "1" * 64
        (project / "script" / "assets.json").write_text(
            json.dumps(assets, ensure_ascii=False), encoding="utf-8")
        assert copy_review.copy_fingerprint(project) != before


def test_editing_the_cut_plan_invalidates_the_review():
    """The cut plan decides shot order and placement; it is source, not output."""
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        _approve(project)
        (project / "script" / "cut-plan.json").write_text(
            json.dumps({"schema": "contentops.cut-plan/v1",
                        "placements": [{"id": "P-01", "asset_id": "A-ONE"},
                                       {"id": "P-02", "asset_id": "A-ONE"}]},
                       ensure_ascii=False), encoding="utf-8")
        assert copy_review.status(project)["state"] == "STALE"


def test_editing_the_m5_script_invalidates_the_review():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        _approve(project)
        (project / "script" / "script.json").write_text(
            json.dumps({"schema": "contentops.m5-script/v1",
                        "lines": [{"id": "s1", "narration": "换了台词"}]},
                       ensure_ascii=False), encoding="utf-8")
        assert copy_review.status(project)["state"] == "STALE"


def test_editing_the_motion_timeline_invalidates_the_review():
    """Segment order and duration live outside script/, but change the film."""
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        _approve(project)
        (project / "motion" / "timeline.json").write_text(
            json.dumps({"segments": [{"clip": "p00", "duration": 7.5}]},
                       ensure_ascii=False), encoding="utf-8")
        assert copy_review.status(project)["state"] == "STALE"


def test_generated_narration_text_does_not_invalidate_the_review():
    """The pipeline writes narration.txt; rewriting it must not expire a review."""
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        _approve(project)
        (project / "script" / "narration.txt").write_text("第一句\n（重写）\n", encoding="utf-8")
        gate = copy_review.status(project)
        assert gate["state"] == "APPROVED", gate


def test_generated_voice_timings_do_not_invalidate_the_review():
    """Per-line timings are derived from the narration, not an authored input."""
    with tempfile.TemporaryDirectory() as temp:
        project = _project(Path(temp))
        _approve(project)
        (project / "receipts" / "voice-lines.json").write_text(
            json.dumps({"lines": [{"line": 0, "duration_s": 4.2}]},
                       ensure_ascii=False), encoding="utf-8")
        gate = copy_review.status(project)
        assert gate["state"] == "APPROVED", gate


def _copy_review_cli():
    path = ROOT / "scripts" / "copy_review.py"
    spec = importlib.util.spec_from_file_location("copy_review_cli", path)
    if spec is None or spec.loader is None:
        raise AssertionError(f"could not load CLI from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _cli_project(root: Path) -> Path:
    project = root / "projects" / "copy-review-cli-test"
    project.mkdir(parents=True)
    (project / "script").mkdir()
    (project / "script" / "master.md").write_text("# Reviewed copy\n", encoding="utf-8")
    _seed_preresearch(project)
    return project


def test_copy_review_cli_check_is_read_only_and_fails_closed():
    cli = _copy_review_cli()
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        project = _cli_project(root)
        cli.ROOT = root
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = cli.main([str(project), "--check", "--json"])
        payload = json.loads(out.getvalue())
        assert result == 1
        assert payload["state"] == "NOT_REVIEWED"
        assert not (project / "receipts" / "script-review.json").exists()


def test_copy_review_cli_requires_explicit_confirmation_for_decisions():
    cli = _copy_review_cli()
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        project = _cli_project(root)
        cli.ROOT = root
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                cli.main([str(project), "--approve", "--reviewer", "Founder",
                          "--opinion", "Reviewed copy"])
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError("a decision without --confirm must be refused")
        assert not (project / "receipts" / "script-review.json").exists()


def test_copy_review_cli_records_a_confirmed_approval_bound_to_current_copy():
    cli = _copy_review_cli()
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        project = _cli_project(root)
        cli.ROOT = root
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = cli.main([str(project), "--approve", "--reviewer", "Founder",
                               "--opinion", "Reviewed final narration", "--confirm", "--json"])
        payload = json.loads(out.getvalue())
        record = json.loads((project / "receipts" / "script-review.json").read_text(
            encoding="utf-8"))
        assert result == 0
        assert payload["gate"]["state"] == "APPROVED"
        assert record["reviewer"] == "Founder"
        assert record["opinion"] == "Reviewed final narration"
        assert record["copy_sha256"] == copy_review.copy_fingerprint(project)


def test_copy_review_cli_approves_external_workspace_without_path_leak():
    cli = _copy_review_cli()
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "repo"
        root.mkdir()
        output = Path(temp) / "private-output"
        project = output / "workspace" / "copy-review-test"
        (project / "script").mkdir(parents=True)
        (project / "script" / "master.md").write_text("Test fixture copy.", encoding="utf-8")
        _seed_preresearch(project)
        cli.ROOT = root
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"CONTENTOPS_OUTPUT_ROOT": str(output)}),                 contextlib.redirect_stdout(out):
            result = cli.main([str(project), "--approve", "--reviewer", "Fixture",
                               "--opinion", "Synthetic input", "--confirm", "--json"])
        payload = json.loads(out.getvalue())
        assert result == 0 and payload["state"] == "APPROVED", payload
        assert payload["project"] == "workspace/copy-review-test", payload
        assert str(output) not in out.getvalue()
        assert (project / "receipts" / "script-review.json").is_file()
        receipt = project / "receipts" / "script-review.json"
        old = receipt.read_bytes()
        author = project / preresearch.AUTHOR_DIRECTION
        changed = json.loads(author.read_text(encoding="utf-8"))
        changed["thesis"] = "New evidence changes the statement"
        author.write_text(json.dumps(changed), encoding="utf-8")
        blocked = io.StringIO()
        with mock.patch.dict(os.environ, {"CONTENTOPS_OUTPUT_ROOT": str(output)}), contextlib.redirect_stdout(blocked):
            result = cli.main([str(project), "--approve", "--reviewer", "Fixture",
                               "--opinion", "Needs a new signature", "--confirm", "--json"])
        payload = json.loads(blocked.getvalue())
        assert result == 1 and payload["state"] == "BLOCKED", payload
        assert payload["project"] == "workspace/copy-review-test", payload
        assert str(output) not in blocked.getvalue()
        assert receipt.read_bytes() == old
        checked = io.StringIO()
        with mock.patch.dict(os.environ, {"CONTENTOPS_OUTPUT_ROOT": str(output)}), contextlib.redirect_stdout(checked):
            result = cli.main([str(project), "--check", "--json"])
        assert result == 1 and json.loads(checked.getvalue())["state"] == "STALE"
        assert str(output) not in checked.getvalue()
        assert receipt.read_bytes() == old


def test_copy_review_cli_records_changes_requested_without_approving():
    cli = _copy_review_cli()
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        project = _cli_project(root)
        cli.ROOT = root
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = cli.main([str(project), "--request-changes", "--reviewer", "Founder",
                               "--opinion", "Add a source citation", "--confirm", "--json"])
        payload = json.loads(out.getvalue())
        record = json.loads((project / "receipts" / "script-review.json").read_text(
            encoding="utf-8"))
        assert result == 0
        assert record["status"] == "CHANGES_REQUESTED"
        assert payload["gate"]["state"] == "CHANGES_REQUESTED"
        assert payload["gate"]["ok"] is False


def test_copy_review_cli_refuses_projects_outside_the_repository_projects_root():
    cli = _copy_review_cli()
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "repo"
        root.mkdir()
        project = Path(temp) / "outside"
        project.mkdir()
        cli.ROOT = root
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            result = cli.main([str(project), "--json"])
        payload = json.loads(out.getvalue())
        assert result == 1
        assert payload["state"] == "BLOCKED"
        assert payload["code"] == "PROJECT_OUTSIDE_REPO"


def test_copy_review_cli_refuses_nested_paths_inside_a_project():
    cli = _copy_review_cli()
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "repo"
        nested = root / "projects" / "group" / "nested"
        nested.mkdir(parents=True)
        cli.ROOT = root
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            result = cli.main([str(nested), "--json"])
        payload = json.loads(out.getvalue())
        assert result == 1
        assert payload["state"] == "BLOCKED"
        assert payload["code"] == "PROJECT_INVALID"


def main() -> int:
    tests = (test_swapping_the_video_invalidates_the_review,
             test_changing_the_caption_invalidates_the_review,
             test_changing_the_claim_binding_invalidates_the_review,
             test_changing_the_source_invalidates_the_review,
             test_replacing_the_bytes_behind_an_unchanged_path_is_asset_drift,
             test_missing_review_blocks,
             test_a_stale_sha_blocks,
             test_decide_binds_identity_version_and_the_exact_input_hash,
             test_an_approval_without_a_named_human_is_refused,
             test_a_blank_reviewer_is_not_a_named_human,
             test_an_approval_without_a_written_opinion_is_refused,
             test_a_record_of_another_schema_is_refused,
             test_a_record_without_an_input_hash_is_refused,
             test_build_metadata_does_not_invalidate_the_review,
             test_declared_assets_are_part_of_the_fingerprint,
             test_editing_the_cut_plan_invalidates_the_review,
             test_editing_the_m5_script_invalidates_the_review,
             test_editing_the_motion_timeline_invalidates_the_review,
             test_generated_narration_text_does_not_invalidate_the_review,
             test_generated_voice_timings_do_not_invalidate_the_review,
             test_copy_review_cli_check_is_read_only_and_fails_closed,
             test_copy_review_cli_requires_explicit_confirmation_for_decisions,
             test_copy_review_cli_records_a_confirmed_approval_bound_to_current_copy,
             test_copy_review_cli_approves_external_workspace_without_path_leak,
             test_copy_review_cli_records_changes_requested_without_approving,
             test_copy_review_cli_refuses_projects_outside_the_repository_projects_root,
             test_copy_review_cli_refuses_nested_paths_inside_a_project)
    for test in tests:
        test()
        print(f"[ok] {test.__name__}")
    print(f"All {len(tests)} copy-review integrity tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
