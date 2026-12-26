"""Bundle draft builder: a topic + sources become a well-shaped, non-consumable draft.

The point of these tests is the gap between "a plan" and "an approval": the
builder must produce a record with the Strategy template's exact shape, and that
record must still be refused by the consumer until a person approves it. A
builder that could emit something consumable would be an approval bot.

Run: python tests/test_bundle_draft.py
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import bundle_draft  # noqa: E402

from contentops.content_kernel import (  # noqa: E402
    DraftError,
    build_bundle_draft,
    draft_review_markdown,
    load_bundle,
    validate_bundle,
)
from contentops.content_kernel.draft import TEMPLATE_KEYS  # noqa: E402
from contentops.content_kernel.handoff import HandoffError, build_handoff  # noqa: E402

CREATED_AT = "2026-12-13T09:00:00+08:00"


def _spec() -> dict:
    return {
        "topic": "Squash merges silently break documentation-freshness gates",
        "thesis": "A doc-freshness gate compares commit dates, so a squash merge can turn "
                  "three green required checks red overnight unless the mapped docs are re-read.",
        "account": "thinktank",
        "strategy_account": "X超玩•未来智能",
        "narrative_angle": "the gate that checks dates, not intentions",
        "sources": [
            {"ref": "repo://scripts/check_doc_freshness.py", "permission": "CREATED_BY_OWNER"},
            {"ref": "repo://config/docs/doc-freshness.json", "permission": "CREATED_BY_OWNER"},
        ],
        "claims": [
            {"claim_id": "CLM-20261213-001", "source_ref": "repo://config/docs/doc-freshness.json",
             "text": "The config declares v1", "quote": "contentops.doc-freshness/v1",
             "boundary": "Schema only"},
        ],
        "asset_requirements": [
            {"requirement_id": "AR-001", "capability": "real_capture",
             "evidence_role": "direct_evidence", "claim_refs": ["CLM-20261213-001"],
             "acceptance": "a red main run beside the fix PR"},
        ],
    }


def _write(tmp: Path, document: dict) -> Path:
    path = tmp / "bundle.json"
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def test_build_produces_the_template_shape():
    document = build_bundle_draft(_spec(), created_at=CREATED_AT)
    assert tuple(document) == TEMPLATE_KEYS, tuple(document)
    assert document["status"] == "draft"
    assert document["bundle_id"] == "CB-20261213-001"
    assert document["source"]["source_id"] == "SRC-20261213-001"
    assert document["source"]["topic_thesis"].startswith("A doc-freshness gate")


def test_default_validation_refuses_the_draft():
    document = build_bundle_draft(_spec(), created_at=CREATED_AT)
    failures = validate_bundle(document)
    assert any("not approved" in failure for failure in failures), failures
    assert validate_bundle(document, require_approved=False) == []


def test_draft_is_not_consumable_by_the_handoff():
    document = build_bundle_draft(_spec(), created_at=CREATED_AT)
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(Path(tmp), document)
        try:
            build_handoff(document, "thinktank", "GRAPHIC_TEXT", project_slug="draft-demo",
                          source_map={document["source"]["source_id"]: "SRC-RUNTIME-001"},
                          bundle_path=path, repo_root=Path(tmp), project_dir=Path(tmp))
        except HandoffError as exc:
            assert exc.code == "BUNDLE_NOT_APPROVED", exc.code
        else:  # pragma: no cover
            raise AssertionError("a draft Bundle must never pass the handoff")


def test_a_human_approved_copy_is_consumable():
    """The draft is a complete template: flipping only the status makes it consumable."""
    document = build_bundle_draft(_spec(), created_at=CREATED_AT)
    document["status"] = "approved"
    assert validate_bundle(document) == []
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(Path(tmp), document)
        handoff = build_handoff(document, "thinktank", "GRAPHIC_TEXT", project_slug="draft-demo",
                                source_map={document["source"]["source_id"]: "SRC-RUNTIME-001"},
                                bundle_path=path, repo_root=Path(tmp), project_dir=Path(tmp))
        assert handoff["bundle_id"] == "CB-20261213-001"
        assert handoff["publish_authorized"] is False


def test_source_permission_must_be_known_and_evidence_capable():
    for permission in ("MYSTERY", "NONE"):
        spec = _spec()
        spec["sources"][0]["permission"] = permission
        try:
            build_bundle_draft(spec, created_at=CREATED_AT)
        except DraftError as exc:
            assert exc.code == "DRAFT_PERMISSION_INVALID", (permission, exc.code)
        else:  # pragma: no cover
            raise AssertionError(f"{permission} must not be accepted as a claim source")


def test_an_unlicensed_source_is_refused():
    spec = _spec()
    spec["sources"] = [{"ref": "https://example.com/x"}]
    try:
        build_bundle_draft(spec, created_at=CREATED_AT)
    except DraftError as exc:
        assert exc.code == "DRAFT_FIELD_MISSING", exc.code
    else:  # pragma: no cover
        raise AssertionError("a source with no stated permission must be refused")


def test_claims_require_text_and_a_verified_source_binding():
    invalid_claims = [
        [{"claim_id": "CLM-20261213-001", "source_ref": "repo://docs/DOC-SYNC.md"}],
        [{"claim_id": "CLM-20261213-001", "text": "A factual statement"}],
        [{"claim_id": "CLM-20261213-001", "text": "A factual statement", "source_ref": "repo://missing"}],
        [{"claim_id": "CLM-20261213-001", "text": "A factual statement", "source_ref": ""}],
    ]
    for claims in invalid_claims:
        spec = _spec()
        spec["claims"] = claims
        try:
            build_bundle_draft(spec, created_at=CREATED_AT)
        except DraftError as exc:
            assert exc.code in {"DRAFT_FIELD_MISSING", "DRAFT_CLAIM_INVALID", "DRAFT_CLAIM_UNSOURCED"}, exc.code
        else:  # pragma: no cover
            raise AssertionError(f"invalid claim accepted: {claims!r}")

    valid = _spec()
    valid["claims"] = [{"claim_id": "CLM-20261213-001", "text": "The gate compares dates.",
                        "source_ref": valid["sources"][0]["ref"],
                        "evidence": "Documents rot silently",
                        "boundary": "This is specific to this repository's check."}]
    assert build_bundle_draft(valid, created_at=CREATED_AT)["source"]["claim_refs"] == ["CLM-20261213-001"]


def test_review_packet_includes_claim_text_evidence_and_boundary():
    spec = _spec()
    spec["claims"] = [{"claim_id": "CLM-20261213-001", "text": "The gate compares dates.",
                       "source_ref": spec["sources"][0]["ref"],
                       "evidence": "Documents rot silently",
                       "boundary": "This is specific to this repository's check."}]
    document = build_bundle_draft(spec, created_at=CREATED_AT)
    packet = draft_review_markdown(document, topic=spec["topic"])
    for expected in ("The gate compares dates.", "check_doc_freshness.py",
                     "Documents rot silently",
                     "specific to this repository"):
        assert expected in packet, expected


def test_a_claim_citing_an_unknown_source_is_refused():
    spec = _spec()
    spec["claims"][0]["source_ref"] = "repo://nope"
    try:
        build_bundle_draft(spec, created_at=CREATED_AT)
    except DraftError as exc:
        assert exc.code == "DRAFT_CLAIM_UNSOURCED", exc.code
    else:  # pragma: no cover
        raise AssertionError("a claim citing a source that is not in the list must be refused")


def test_direct_evidence_must_be_claim_bound():
    spec = _spec()
    spec["asset_requirements"] = [{"requirement_id": "AR-9", "capability": "real_capture",
                                   "evidence_role": "direct_evidence", "claim_refs": []}]
    try:
        build_bundle_draft(spec, created_at=CREATED_AT)
    except DraftError as exc:
        assert exc.code == "DRAFT_INVALID", exc.code
        assert "claim_refs" in exc.detail, exc.detail
    else:  # pragma: no cover
        raise AssertionError("direct evidence with no claim must be refused")


def test_builder_never_emits_approved():
    spec = _spec()
    spec["status"] = "approved"
    try:
        build_bundle_draft(spec, created_at=CREATED_AT)
    except DraftError as exc:
        assert exc.code == "DRAFT_STATUS_FORBIDDEN", exc.code
    else:  # pragma: no cover
        raise AssertionError("a draft builder must refuse to emit an approved Bundle")


def test_review_packet_is_honest():
    document = build_bundle_draft(_spec(), created_at=CREATED_AT)
    packet = draft_review_markdown(document, topic="Squash merges")
    assert "NOT approved" in packet
    assert "NOT consumable" in packet
    assert "never does it" in packet.lower() or "never does" in packet.lower()


def test_cli_create_then_check_then_refuse_overwrite():
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "projects" / "graphic-demo"
        spec_path = Path(tmp) / "research.json"
        spec_path.write_text(json.dumps(_spec(), ensure_ascii=False), encoding="utf-8")
        command = ["create", "--project", str(project), "--spec", str(spec_path),
                   "--created-at", CREATED_AT]
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            assert bundle_draft.main(command) == 0
        assert (project / "bundle.json").is_file()
        assert (project / "bundle-review.md").is_file()
        written = load_bundle(project / "bundle.json")
        assert written["status"] == "draft"
        assert validate_bundle(written, require_approved=False) == []
        assert validate_bundle(written)  # still refused for consumption

        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            assert bundle_draft.main(["check", "--project", str(project)]) == 0

        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            assert bundle_draft.main(command) == 4  # refuse to overwrite an existing draft


        written["status"] = "approved"
        _write(project, written)
        assert bundle_draft.main(command) == 4
        assert load_bundle(project / "bundle.json") == written


def test_invalid_license_and_quote():
    for key, value in (("license_id", "MIT"), ("license_id", "CC-BY-NC-4.0"), ("quote", "invented evidence")):
        spec = _spec()
        if key == "quote":
            spec["claims"][0][key] = value
        else:
            spec["sources"][1].update(permission="LICENSED", license_id=value)
        try:
            build_bundle_draft(spec, created_at=CREATED_AT)
        except DraftError as exc:
            assert exc.code == ("DRAFT_LICENSE_INVALID" if key == "license_id" else "DRAFT_CLAIM_EVIDENCE_INVALID")
        else:
            raise AssertionError(value)


def main() -> int:
    tests = (
        test_invalid_license_and_quote,
        test_build_produces_the_template_shape,
        test_default_validation_refuses_the_draft,
        test_draft_is_not_consumable_by_the_handoff,
        test_a_human_approved_copy_is_consumable,
        test_source_permission_must_be_known_and_evidence_capable,
        test_claims_require_text_and_a_verified_source_binding,
        test_review_packet_includes_claim_text_evidence_and_boundary,
        test_an_unlicensed_source_is_refused,
        test_a_claim_citing_an_unknown_source_is_refused,
        test_direct_evidence_must_be_claim_bound,
        test_builder_never_emits_approved,
        test_review_packet_is_honest,
        test_cli_create_then_check_then_refuse_overwrite,
    )
    failures = []
    for fn in tests:
        try:
            fn()
            print(f"[ok] {fn.__name__}")
        except AssertionError as exc:
            failures.append((fn.__name__, str(exc)))
            print(f"[FAIL] {fn.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failures.append((fn.__name__, repr(exc)))
            print(f"[ERR ] {fn.__name__}: {exc!r}")
    if failures:
        print(f"\n{len(failures)} test(s) failed")
        return 1
    print("\nAll bundle draft tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
