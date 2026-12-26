"""The X post gate: every refusal named, and no path that publishes.

The vendored workflow states its delivery and editorial rules in prose. These
tests are the enforcement: they drive one record through each way it can be
wrong, and prove that the four statuses mean what they say — a draft is a draft,
a post with no card stops at IMAGE_MISSING, a package stops at
AWAITING_MANUAL_PUBLISH, and nothing here can call an API.

Two tests defend absences rather than behaviours: the publish package imports no
network module, and the API publisher raises. An absence that is not tested is a
plan, not a property.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import struct
import sys
import tempfile
import zlib
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.publish import (  # noqa: E402
    AWAITING,
    SCHEMA,
    PackageBlocked,
    PublishMode,
    PublisherUnavailable,
    build_package,
    post_format_for,
    post_verdict,
    publish,
    valid_status_url,
    validate_post,
)
from contentops.publish.x_image import UndecodableImage, image_facts  # noqa: E402
from contentops.publish.x_post import load_post  # noqa: E402
from contentops.publish.x_editorial import editorial_rules  # noqa: E402
from contentops.publish.x_text import (  # noqa: E402
    foreign_scripts,
    parts_lengths,
    x_weighted_length,
)
from process_utils import hidden_run  # noqa: E402

TESTS: List[Any] = []

ACCOUNT_PATH = ROOT / "config" / "accounts" / "x-superplay-english.json"
PACKAGE_DIR = ROOT / "src" / "contentops" / "publish"

#: Host-local warnings are not this gate's to fix; they belong to the account checker.
HOST_LOCAL = ("prompt", "skill_route")


def test(fn):
    TESTS.append(fn)
    return fn


def _codes(issues) -> set:
    return {issue.code for issue in issues}


def _account() -> Dict[str, Any]:
    return json.loads(ACCOUNT_PATH.read_text(encoding="utf-8"))


def _png(width: int, height: int) -> bytes:
    """A real PNG, generated with the stdlib, so no fixture binary is committed."""
    row = b"\x00" + b"\x00" * (width * 3)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * height))
            + chunk(b"IEND", b""))


def _jpeg(width: int, height: int) -> bytes:
    """SOI + APP0 + SOF0 + EOI: the smallest file the frame reader can measure."""
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof = (b"\xff\xc0" + struct.pack(">H", 17) + bytes([8])
           + struct.pack(">HH", height, width)
           + bytes([3, 1, 0x22, 0, 2, 0x11, 1, 3, 0x11, 1]))
    return b"\xff\xd8" + app0 + sof + b"\xff\xd9"


def _project(temp: str, image: bool = True) -> Path:
    project = Path(temp) / "x-growth-en"
    (project / "posts").mkdir(parents=True)
    (project / "assets").mkdir()
    (project / "sources").mkdir()
    (project / "sources" / "owner-draft.md").write_text(
        "Owner's own notes: a fix claim needs a reproducer, a fresh run and an "
        "exit code; green CI that never ran the failing test burned me before.\n",
        encoding="utf-8")
    (project / "project.yaml").write_text(
        "slug: x-growth-en\naccount_slug: x-superplay-english\nplatform: x\n"
        "language: en\nformat: 1600x900\n", encoding="utf-8")
    if image:
        (project / "assets" / "20261030-001.png").write_bytes(_png(1600, 900))
    return project


def _post(**overrides: Any) -> Dict[str, Any]:
    post: Dict[str, Any] = {
        "schema": SCHEMA,
        "content_id": "20261030-001",
        "account_slug": "x-superplay-english",
        "mode": "workflow_artifact",
        "topic": "verification before completion",
        "sources": ["https://github.com/obra/superpowers"],
        "audience_job": "decide whether an agent's fix claim can be trusted before merging",
        "proof_grade": "P1",
        "unique_artifact_ref": "receipt 2026-10-30 x_post gate run",
        "experiment_variable": "opening hook",
        "label": "WORKFLOW_ARTIFACT",
        "theses": [
            {"thesis": "A fix claim is unverified until a fresh command output and "
                       "exit code exist",
             "evidence": "the upstream skill requires the exact command and its exit status",
             "counterexample": "a passing suite that never reproduced the original "
                               "failure proves nothing about the bug",
             "reader_action": "paste the command and the exit code into the pull "
                              "request before merging"},
            {"thesis": "Agent summaries compress away the failures that make them wrong",
             "evidence": "the same summary dropped stack traces and retries in the trial",
             "counterexample": "a short diff plus a log can be complete when nothing failed",
             "reader_action": "require the raw log next to any prose summary"},
            {"thesis": "Reviewing one fix costs less than re-debugging a false one",
             "evidence": "each false claim reopened the same ticket a second time",
             "counterexample": "a trivial typo correction does not justify a full re-run",
             "reader_action": "budget one verification pass for every merged fix"},
        ],
        "red_team": [
            "This is obvious: reviewers already ask for output.",
            "A screenshot of the run is enough for most teams.",
            "The advice fails when the test suite is flaky, so it is unusable there.",
        ],
        "post_copy": {"parts": [
            'Agent: "Fixed."\nProof?\n\nBefore merging, check:\n'
            "1) exact command\n2) fresh output + exit code\n"
            "3) the original failure now passes\n\nNo run = unverified fix.\n\n"
            "Artifact: https://example.com/receipt",
        ]},
        "image_brief": "dark card, FIXED IS NOT PROOF, two rules",
        "post_format": "image",
        "image": {"path": "assets/20261030-001.png"},
        "image_status": "generated",
        "alt_text": "A dark card titled FIXED IS NOT PROOF. Two lines: fresh output, "
                    "exit code.",
        "prompt_ref": "",
        "provenance": None,
        "originality": {
            "purpose": "rewards_mainline",
            "author_input": {
                "state": "provided",
                "kind": "owner_draft",
                "ref": "sources/owner-draft.md",
                "declared_by": "OWNER",
                "declared_at": "2026-10-30",
            },
            "ai_assistance": ["research", "fact_check", "edit_feedback"],
            "platform_eligibility": "NOT_ASSESSED",
        },
        "review": {
            "reviewer": "Xander",
            "reviewed_at": "2026-10-30",
            "dimensions": {"novelty": 4, "evidence": 4, "mechanism": 5,
                           "audience_decision": 4, "falsifiable": 4, "tension": 5},
            "score": 26,
            "opinion": "the third thesis is weaker than the first two; keep it as "
                       "the counterweight",
        },
        "status": "draft",
        "status_url": None,
        "metrics": None,
        "notes": "",
    }
    post.update(overrides)
    return post


def _mutated(**paths: Any) -> Dict[str, Any]:
    """A valid record with dotted paths replaced."""
    post = _post()
    for path, value in paths.items():
        keys = path.split("__")
        target = post
        for key in keys[:-1]:
            target = target[key]
        target[keys[-1]] = value
    return post


def _vendored_valid_x_url():
    """The vendored validator, when this checkout carries the vendor bundle.

    The parity test is evidence about agreement with that bundle, not a
    dependency of the gate. A tree without it skips the comparison explicitly.
    """
    path = ROOT / "vendor" / "x-growth-os" / "scripts" / "x_growth_report.py"
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("x_growth_report_vendored", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.valid_x_url


# ------------------------------------------------------------------ the numbers


@test
def test_the_weighted_count_weighs_urls_and_wide_code_points():
    assert x_weighted_length("hello") == 5
    assert x_weighted_length("https://example.com/a/very/long/path?with=query") == 23
    # A URL is 23 whatever its real length, so an over-long part is refused on what
    # X will actually count, not on the raw string.
    assert x_weighted_length("a https://example.com/x") == 25
    assert x_weighted_length("中文") == 4
    assert parts_lengths(["ab", "cd"]) == [2, 2]
    print("[ok] 1. the weighted count weighs URLs at 23 and wide code points at 2")


@test
def test_bilingual_copy_is_checked_against_declared_post_language():
    assert foreign_scripts("plain english") == []
    assert foreign_scripts("中文") == ["U+4E2D", "U+6587"]
    issues = validate_post(_mutated(post_copy__parts=["This account writes in English only"]),
                           _account())
    assert "LANGUAGE_NOT_EN" not in _codes(issues)
    zh_issues = validate_post(_mutated(language="zh", post_copy__parts=["今天用真实数据来评估这款工具。"]), _account())
    assert "LANGUAGE_NOT_EN" not in _codes(zh_issues)
    assert "LANGUAGE_NOT_ZH" not in _codes(zh_issues)
    en_issues = validate_post(_mutated(language="en", post_copy__parts=["今天用真实数据来评估这款工具。"]), _account())
    assert "LANGUAGE_NOT_EN" in _codes(en_issues)
    bad_issues = validate_post(_mutated(language="fr", post_copy__parts=["Un texte français"]), _account())
    assert "LANGUAGE_UNSUPPORTED" in _codes(bad_issues)
    print("[ok] 2. Chinese and English use one account with explicit post language")


# ------------------------------------------------------------------- the picture


@test
def test_the_image_probe_reads_real_png_and_jpeg_headers():
    with tempfile.TemporaryDirectory() as temp:
        png = Path(temp) / "a.png"
        png.write_bytes(_png(1600, 900))
        facts = image_facts(png)
        assert (facts.format, facts.width, facts.height) == ("png", 1600, 900), facts

        jpeg = Path(temp) / "b.jpeg"
        jpeg.write_bytes(_jpeg(1200, 675))
        facts = image_facts(jpeg)
        assert (facts.format, facts.width, facts.height) == ("jpeg", 1200, 675), facts

        fake = Path(temp) / "c.png"
        fake.write_bytes(b"<svg xmlns='http://www.w3.org/2000/svg'></svg>")
        try:
            image_facts(fake)
        except UndecodableImage:
            pass
        else:
            raise AssertionError("a file named .png with SVG content was accepted")
    print("[ok] 3. the probe reads PNG IHDR and JPEG SOF, and refuses a mislabelled file")


@test
def test_an_svg_or_a_wrong_canvas_never_counts_as_the_card():
    account = _account()
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp, image=False)
        (project / "assets" / "card.svg").write_text("<svg/>", encoding="utf-8")
        (project / "assets" / "small.png").write_bytes(_png(800, 600))

        svg = validate_post(_mutated(image={"path": "assets/card.svg"}), account, root=project)
        assert "IMAGE_NOT_RASTER" in _codes(svg), _codes(svg)

        small = validate_post(_mutated(image={"path": "assets/small.png"}), account,
                              root=project)
        assert "IMAGE_WRONG_ASPECT" in _codes(small), _codes(small)
        assert "800x600" in " ".join(issue.detail for issue in small)

        absent = validate_post(_mutated(image=None), account, root=project)
        assert "IMAGE_ABSENT" in _codes(absent), _codes(absent)
    print("[ok] 4. an SVG, a wrong canvas and a missing file are three different refusals")


@test
def test_alt_text_is_required_short_and_free_of_links():
    account = _account()
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        assert "ALT_MISSING" in _codes(validate_post(_mutated(alt_text=""), account,
                                                     root=project))
        too_long = _mutated(alt_text="One. Two. Three. Four.")
        assert "ALT_TOO_LONG" in _codes(validate_post(too_long, account, root=project))
        linked = _mutated(alt_text="A card linking https://example.com for details.")
        assert "ALT_CONTAINS_URL" in _codes(validate_post(linked, account, root=project))
    print("[ok] 5. ALT is required, at most two sentences, and carries no URL")


# ---------------------------------------------------------------------- editorial


@test
def test_three_theses_must_be_three_judgments_not_one_written_twice():
    account = _account()
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        two = _post()
        two["theses"] = two["theses"][:2]
        assert "THESES_INSUFFICIENT" in _codes(validate_post(two, account, root=project))

        for field in ("thesis", "evidence", "counterexample", "reader_action"):
            missing = _post()
            missing["theses"][0][field] = ""
            assert "THESES_INSUFFICIENT" in _codes(
                validate_post(missing, account, root=project)), field

        same = _post()
        same["theses"][1]["thesis"] = same["theses"][0]["thesis"]
        issues = validate_post(same, account, root=project)
        assert "THESES_INSUFFICIENT" in _codes(issues)
        assert "written twice" in " ".join(issue.detail for issue in issues)
    print("[ok] 6. two theses, an incomplete thesis and a duplicate are all refused")


@test
def test_the_four_recovery_fields_and_one_experiment_variable():
    account = _account()
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        for field in ("audience_job", "proof_grade", "unique_artifact_ref",
                      "experiment_variable"):
            issues = validate_post(_mutated(**{field: ""}), account, root=project)
            assert "RECOVERY_FIELD_MISSING" in _codes(issues), field
        two_variables = _mutated(experiment_variable="hook and image")
        issues = validate_post(two_variables, account, root=project)
        assert "RECOVERY_FIELD_MISSING" in _codes(issues)
        assert "one variable" in " ".join(issue.detail for issue in issues)
        bad_grade = _mutated(proof_grade="P9")
        assert "RECOVERY_FIELD_MISSING" in _codes(
            validate_post(bad_grade, account, root=project))
    print("[ok] 7. the four recovery fields are required and the variable stays single")


@test
def test_the_review_is_a_persons_and_is_scored_against_the_account_floor():
    account = _account()
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        assert "REVIEW_MISSING" in _codes(validate_post(_mutated(review=None), account,
                                                        root=project))

        low = _post()
        low["review"]["dimensions"]["novelty"] = 2
        low["review"]["score"] = 24
        issues = validate_post(low, account, root=project)
        assert "REVIEW_DIMENSION_LOW" in _codes(issues), _codes(issues)

        below = _post()
        below["review"]["dimensions"] = {"novelty": 3, "evidence": 4, "mechanism": 4,
                                         "audience_decision": 4, "falsifiable": 4,
                                         "tension": 4}
        below["review"]["score"] = 23
        issues = validate_post(below, account, root=project)
        assert "REVIEW_SCORE_LOW" in _codes(issues), _codes(issues)

        # A total that does not equal its six parts is a guessed number, not a review.
        inconsistent = _post()
        inconsistent["review"]["score"] = 30
        issues = validate_post(inconsistent, account, root=project)
        assert "REVIEW_SCORE_INCONSISTENT" in _codes(issues), _codes(issues)
    print("[ok] 8. a missing, low, or arithmetically impossible review is refused")


@test
def test_a_source_only_post_may_not_claim_a_run():
    account = _account()
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        unlabelled = _mutated(proof_grade="P0", label="WORKFLOW_ARTIFACT")
        issues = validate_post(unlabelled, account, root=project)
        assert "RECOVERY_FIELD_MISSING" in _codes(issues), _codes(issues)
        assert "SOURCE_ANALYSIS" in " ".join(issue.detail for issue in issues)

        claimed = _mutated(proof_grade="P0", label="SOURCE_ANALYSIS",
                           post_copy={"parts": [
                               "I tested this on three repos and the gate caught a "
                               "false fix every time, which is the whole claim here."]})
        issues = validate_post(claimed, account, root=project)
        assert "FIRSTHAND_CLAIM_UNSUPPORTED" in _codes(issues), _codes(issues)
    print("[ok] 9. P0 must say SOURCE_ANALYSIS and may not describe a run")


@test
def test_the_red_team_answers_are_the_third_of_the_gate():
    account = _account()
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        short = _mutated(red_team=["only one objection"])
        issues = validate_post(short, account, root=project)
        assert "THESES_INSUFFICIENT" in _codes(issues)
        assert "red-team" in " ".join(issue.detail for issue in issues)
    print("[ok] 10. the red-team answers are counted, not assumed")


# ------------------------------------------------------------------------- copy


@test
def test_copy_is_bounded_by_the_accounts_own_budget():
    account = _account()
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        assert "COPY_EMPTY" in _codes(validate_post(_mutated(post_copy={"parts": []}),
                                                    account, root=project))
        long_part = "x" * 281
        issues = validate_post(_mutated(post_copy={"parts": [long_part]}), account,
                               root=project)
        assert "COPY_TOO_LONG" in _codes(issues), _codes(issues)

        parts = {"parts": ["first part is fine", "second too", "third", "fourth"]}
        issues = validate_post(_mutated(post_copy=parts), account, root=project)
        assert "TOO_MANY_PARTS" in _codes(issues), _codes(issues)

        # Exactly at the budget is allowed; the composer is the final authority.
        at_limit = _mutated(post_copy={"parts": ["y" * 280]})
        assert "COPY_TOO_LONG" not in _codes(validate_post(at_limit, account, root=project))
    print("[ok] 11. copy is refused empty, over-budget and past the thread limit")


# ----------------------------------------------------------------------- status


@test
def test_a_post_is_published_only_when_a_real_status_url_exists():
    account = _account()
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        liar = _mutated(status="published")
        issues = validate_post(liar, account, root=project)
        assert "PUBLISHED_WITHOUT_URL" in _codes(issues), _codes(issues)
        assert post_verdict(liar, account, root=project) == "BLOCKED"

        bad = _mutated(status="published", status_url="https://x.com/someone/status/")
        assert "PUBLISHED_URL_INVALID" in _codes(validate_post(bad, account, root=project))

        unknown = _mutated(status="publishd")
        assert "STATUS_INVALID" in _codes(validate_post(unknown, account, root=project))
    print("[ok] 12. published without a real link is a refusal, not a correction")


@test
def test_a_status_url_agrees_with_the_vendored_validator():
    vendored = _vendored_valid_x_url()
    if vendored is None:
        print("[skip] 13. vendor/x-growth-os is not in this checkout")
        return
    fixtures = [
        "https://x.com/handle/status/123",
        "https://twitter.com/handle/status/123",
        "https://www.x.com/handle/status/123",
        "https://x.com/handle/status/123/photo/1",
        "https://x.com/handle/status/123?s=20",
        "https://x.com/handle/status/12a3",
        "http://x.com/handle/status/123",
        "https://example.com/handle/status/123",
        "https://x.com/handle",
        "https://x.com/handle/status/",
        "",
    ]
    disagreements = [(url, vendored(url), valid_status_url(url))
                     for url in fixtures if vendored(url) != valid_status_url(url)]
    assert not disagreements, disagreements
    assert valid_status_url("https://x.com/handle/status/123", handle="handle")
    assert not valid_status_url("https://x.com/handle/status/123", handle="other")
    print("[ok] 13. the gate's URL rule and the vendored one agree on every fixture")


@test
def test_a_handle_mismatch_is_refused_once_the_account_knows_its_handle():
    account = json.loads(ACCOUNT_PATH.read_text(encoding="utf-8"))
    confirmed = json.loads(json.dumps(account))
    confirmed["publication"]["handle"] = "superplay_en"
    confirmed["publication"]["handle_status"] = "CONFIRMED"
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        wrong = _mutated(status="published",
                         status_url="https://x.com/somebody/status/123")
        issues = validate_post(wrong, confirmed, root=project)
        assert "HANDLE_MISMATCH" in _codes(issues), _codes(issues)
        right = _mutated(status="published",
                         status_url="https://x.com/superplay_en/status/123")
        assert "HANDLE_MISMATCH" not in _codes(
            validate_post(right, confirmed, root=project))
    print("[ok] 14. a link posted by somebody else is not this account's evidence")


@test
def test_an_unobserved_metric_is_null_and_never_a_blank():
    account = _account()
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        observed_zero = _mutated(metrics={"impressions": 0, "likes": None})
        assert "METRIC_NOT_OBSERVED" not in _codes(
            validate_post(observed_zero, account, root=project))

        blank = _mutated(metrics={"impressions": ""})
        assert "METRIC_NOT_OBSERVED" in _codes(validate_post(blank, account, root=project))
        text = _mutated(metrics={"impressions": "0"})
        assert "METRIC_NOT_OBSERVED" in _codes(validate_post(text, account, root=project))
    print("[ok] 15. 0 is an observed zero; a blank or a string is not a measurement")


# ---------------------------------------------------------------------- verdicts


@test
def test_the_four_verdicts_are_derived_from_the_same_issues():
    account = _account()
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        draft = _mutated(review=None, image=None)
        assert post_verdict(draft, account, root=project) == "DRAFT"

        no_image = _mutated(image=None)
        assert post_verdict(no_image, account, root=project) == "IMAGE_MISSING"

        ready = _post()
        assert post_verdict(ready, account, root=project) == "READY", _codes(
            validate_post(ready, account, root=project))

        published = _mutated(status="published",
                             status_url="https://x.com/XanderShi_/status/123")
        assert post_verdict(published, account, root=project) == "PUBLISHED"
    print("[ok] 16. DRAFT, IMAGE_MISSING, READY and PUBLISHED each mean one thing")


@test
def test_a_text_only_draft_stops_at_the_image_and_not_before():
    """The dry run the plan promises: good copy, no card, one named refusal."""
    account = _account()
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp, image=False)
        post = _post()
        issues = validate_post(post, account, root=project)
        assert _codes(issues) == {"IMAGE_ABSENT"}, _codes(issues)
        assert post_verdict(post, account, root=project) == "IMAGE_MISSING"
    print("[ok] 17. a reviewed post with no card is refused by exactly one code")


# --------------------------------------------------------------------- packaging


@test
def test_text_only_general_interest_can_be_reviewed_and_packaged_without_media():
    account = _account()
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp, image=False)
        post = _mutated(
            mode="general_interest", post_format="text", image=None,
            image_status="missing", image_brief="", alt_text="",
            proof_grade="P0", label="ORIGINAL_OBSERVATION",
            theses=[_post()["theses"][0]], red_team=["A reader may not share this view."],
            review={
                "reviewer": "human-operator", "reviewed_at": "2026-11-14",
                "dimensions": {
                    "novelty": 4, "evidence": 4, "mechanism": 1,
                    "audience_decision": 4, "falsifiable": 3, "tension": 4,
                },
                "score": 20,
            },
        )
        assert validate_post(post, account, root=project) == [], _codes(
            validate_post(post, account, root=project))
        assert post_verdict(post, account, root=project) == "READY"
        package = build_package(post, account, project)
        assert package["post_format"] == "text"
        assert package["image"] is None and package["alt_text"] == ""
        assert all(not step.startswith("Attach the image")
                   for step in package["manual_steps"])
        assert package["status"] == AWAITING

        technical = dict(post, mode="workflow_artifact",
                         proof_grade="P1", label="WORKFLOW_ARTIFACT")
        tech_codes = _codes(validate_post(technical, account, root=project))
        assert "REVIEW_SCORE_LOW" in tech_codes
        assert "REVIEW_DIMENSION_LOW" in tech_codes
        assert "THESES_INSUFFICIENT" in tech_codes
        # The light gate is general-interest only: a short technical text post
        # still needs 24/30, mechanism >= 4 and three theses.
        assert post_verdict(technical, account, root=project) != "READY"

        no_label = dict(post, label="UNVERIFIED")
        assert "RECOVERY_FIELD_MISSING" in _codes(
            validate_post(no_label, account, root=project))
        fake_run = dict(post, post_copy={"parts": ["I tested six tools and doubled revenue."]})
        assert "FIRSTHAND_CLAIM_UNSUPPORTED" in _codes(
            validate_post(fake_run, account, root=project))

        mislabeled_media = dict(post, image={"path": "assets/fake.png"})
        assert "TEXT_HAS_MEDIA" in _codes(
            validate_post(mislabeled_media, account, root=project))
        mislabeled_alt = dict(post, alt_text="A visual that was never attached.")
        assert "TEXT_HAS_MEDIA" in _codes(
            validate_post(mislabeled_alt, account, root=project))
        invalid_format = dict(post, post_format="video")
        assert "POST_FORMAT_UNKNOWN" in _codes(
            validate_post(invalid_format, account, root=project))
    print("[ok] text posts package without media; general interest keeps honesty & review gates")


@test
def test_the_package_stops_at_awaiting_and_carries_the_real_digest():
    account = _account()
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        post = _post()
        package = build_package(post, account, project)
        assert package["status"] == AWAITING, package["status"]
        assert package["publication_mode"] == "MANUAL_ONLY"
        assert package["image"]["width"] == 1600
        assert len(package["image"]["sha256"]) == 64
        assert package["copy"]["budget"] == 280
        assert package["copy"]["parts"][0]["weighted_length"] > 0
        assert package["alt_text"].startswith("A dark card")
        assert any("x.com/compose/post" in step for step in package["manual_steps"])
        receipt = project / package["receipt"]
        assert receipt.is_file(), package["receipt"]
        stored = json.loads(receipt.read_text(encoding="utf-8"))
        assert stored["status"] == AWAITING
        assert "PUBLISHED" not in json.dumps(stored["status"])
    print("[ok] 18. the package is AWAITING_MANUAL_PUBLISH, with the image digest")


@test
def test_packaging_an_unready_post_is_refused_rather_than_packaged():
    account = _account()
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp, image=False)
        try:
            build_package(_post(), account, project)
        except PackageBlocked as blocked:
            assert "IMAGE_MISSING" in str(blocked), str(blocked)
        else:
            raise AssertionError("an image-less post produced a package")
    print("[ok] 19. a package cannot be built from a post the gate refused")


@test
def test_the_api_mode_raises_and_the_package_imports_no_network_module():
    account = _account()
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        try:
            publish(_post(), account, project, mode=PublishMode.API)
        except PublisherUnavailable as unavailable:
            assert "capability spike" in str(unavailable), str(unavailable)
        else:
            raise AssertionError("the API publisher did not refuse")

    banned = {"socket", "ssl", "http", "urllib", "requests", "ftplib", "smtplib"}
    found = []
    for source in sorted(PACKAGE_DIR.glob("*.py")):
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [(node.module or "").split(".")[0]]
            else:
                continue
            for name in names:
                if name in banned:
                    found.append((source.name, name))
    assert not found, found
    print("[ok] 20. API publication raises, and the package imports no network module")


# --------------------------------------------------------------------- the CLI


def _run(args: List[str]):
    return hidden_run([sys.executable, str(ROOT / "scripts" / "x_post.py")] + args,
                      cwd=str(ROOT), timeout=180)


@test
def test_cli_creates_bilingual_drafts_for_same_account_slug():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        for lang, cid in (("zh", "20261113-zh"), ("en", "20261113-en")):
            created = _run([str(project), "--new", "--id", cid,
                            "--topic", "one X account", "--language", lang, "--json"])
            assert created.returncode == 0, created.stdout + created.stderr
            draft = json.loads((project / "posts" / (cid + ".json")).read_text(encoding="utf-8"))
            assert draft["account_slug"] == "x-superplay-english"
            assert draft["language"] == lang
            assert draft["status"] == "draft"
    print("[ok] both language drafts retain the same actual X account")


@test
def test_cli_packages_and_records_explicit_text_posts_without_fabricated_image():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp, image=False)
        pid = "20261114-text"
        created = _run([str(project), "--new", "--id", pid,
                        "--topic", "A grounded observation", "--mode", "general_interest",
                        "--post-format", "text", "--language", "zh", "--json"])
        assert created.returncode == 0, created.stdout + created.stderr
        draft_path = project / "posts" / (pid + ".json")
        draft = json.loads(draft_path.read_text(encoding="utf-8"))
        assert draft["post_format"] == "text" and draft["language"] == "zh"
        reviewed = _mutated(post_format="text", image=None, image_brief="",
                            image_status="missing", alt_text="", content_id=pid,
                            language="zh",
                            post_copy={"parts": ["今天发现一件小事：比起别人追着热点跑，我更愿意记录真实观察，慢慢建立有价值的讨论。"]})
        draft_path.write_text(json.dumps(reviewed, ensure_ascii=False), encoding="utf-8")

        packaged = _run([str(project), "--package", "--id", pid, "--json"])
        assert packaged.returncode == 0, packaged.stdout + packaged.stderr
        payload = json.loads(packaged.stdout)["package"]
        assert payload["post_format"] == "text"
        assert payload["image"] is None and payload["alt_text"] == ""
        assert payload["publication_mode"] == "MANUAL_ONLY"

        marked = _run([str(project), "--mark-published", "--id", pid,
                       "--url", "https://x.com/XanderShi_/status/123456",
                       "--reviewer", "fixture-human", "--json"])
        assert marked.returncode == 0, marked.stdout + marked.stderr
        saved = json.loads(draft_path.read_text(encoding="utf-8"))
        assert saved["image_status"] == "missing"
        assert saved["status"] == "published"
        assert saved["post_format"] == "text"
    print("[ok] CLI text path scaffolds, packages and records URL without invented media")


@test
def test_the_cli_walks_a_record_from_draft_to_a_recorded_url():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        project_arg = str(project)

        created = _run([project_arg, "--new", "--id", "20261030-002",
                        "--topic", "verification before completion", "--json"])
        assert created.returncode == 0, (created.stdout or "") + (created.stderr or "")
        record = json.loads(created.stdout)
        assert record["verdict"] != "READY"
        draft_path = project / "posts" / "20261030-002.json"
        assert draft_path.is_file()
        assert (project / "templates" / "posts.csv").is_file()

        checked = _run([project_arg, "--check", "--id", "20261030-002"])
        assert checked.returncode == 1, checked.stdout
        assert "COPY_EMPTY" in (checked.stdout + checked.stderr)

        # The text-only draft is refused at the image, by name.
        (project / "posts" / "20261030-001.json").write_text(
            json.dumps(_post(), indent=2), encoding="utf-8")
        (project / "assets" / "20261030-001.png").unlink()
        missing = _run([project_arg, "--check", "--id", "20261030-001", "--json"])
        assert missing.returncode == 1, missing.stdout
        payload = json.loads(missing.stdout)
        assert payload["verdict"] == "IMAGE_MISSING", payload
        assert {item["code"] for item in payload["issues"]} == {"IMAGE_ABSENT"}

        blocked = _run([project_arg, "--package", "--id", "20261030-001"])
        assert blocked.returncode == 1, blocked.stdout

        # With the card in place the same record packages, then records a URL.
        (project / "assets" / "20261030-001.png").write_bytes(_png(1600, 900))
        ready = _run([project_arg, "--check", "--id", "20261030-001"])
        assert ready.returncode == 0, (ready.stdout or "") + (ready.stderr or "")
        assert "READY" in ready.stdout

        packaged = _run([project_arg, "--package", "--id", "20261030-001", "--json"])
        assert packaged.returncode == 0, (packaged.stdout or "") + (packaged.stderr or "")
        package = json.loads(packaged.stdout)["package"]
        assert package["status"] == AWAITING
        assert (project / "receipts" / "x-package-20261030-001.json").is_file()

        fake = _run([project_arg, "--mark-published", "--id", "20261030-001",
                     "--url", "https://example.com/nope/status/1"])
        assert fake.returncode == 1, fake.stdout

        marked = _run([project_arg, "--mark-published", "--id", "20261030-001",
                       "--url", "https://x.com/XanderShi_/status/1799",
                       "--reviewer", "Xander", "--json"])
        assert marked.returncode == 0, (marked.stdout or "") + (marked.stderr or "")
        assert (project / "receipts" / "x-publish-20261030-001.json").is_file()

        final = _run([project_arg, "--check", "--id", "20261030-001", "--json"])
        assert final.returncode == 0, (final.stdout or "") + (final.stderr or "")
        assert json.loads(final.stdout)["verdict"] == "PUBLISHED"

        log = _run([project_arg, "--verify-log", "--json"])
        assert log.returncode == 0, (log.stdout or "") + (log.stderr or "")
        assert json.loads(log.stdout)["drift"] == []
    print("[ok] 21. the CLI carries a record from draft through IMAGE_MISSING to a URL")


@test
def test_the_cli_refuses_to_record_a_publication_the_log_would_disagree_with():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        (project / "posts" / "20261030-001.json").write_text(
            json.dumps(_post(), indent=2), encoding="utf-8")
        marked = _run([str(project), "--mark-published", "--id", "20261030-001",
                       "--url", "https://x.com/XanderShi_/status/1799"])
        assert marked.returncode == 0, (marked.stdout or "") + (marked.stderr or "")

        csv_path = project / "templates" / "posts.csv"
        csv_path.write_text(csv_path.read_text(encoding="utf-8").replace(
            "1799", "1800"), encoding="utf-8")
        log = _run([str(project), "--verify-log"])
        assert log.returncode == 1, log.stdout
        assert "CSV_URL_DRIFT" in (log.stdout + log.stderr)
    print("[ok] 22. a drifted CSV row is reported, not silently reconciled")


@test
def test_the_cli_refuses_an_unknown_account_and_a_missing_one():
    with tempfile.TemporaryDirectory() as temp:
        unknown = Path(temp) / "unknown"
        unknown.mkdir()
        (unknown / "project.yaml").write_text(
            "slug: u\naccount_slug: x-superplay-no-such-account\n", encoding="utf-8")
        refused = _run([str(unknown), "--check", "--id", "x"])
        assert refused.returncode == 1, refused.stdout
        assert "ACCOUNT_DNA_MISSING" in (refused.stdout + refused.stderr)

        nameless = Path(temp) / "nameless"
        nameless.mkdir()
        (nameless / "project.yaml").write_text("slug: n\n", encoding="utf-8")
        refused = _run([str(nameless), "--check", "--id", "x"])
        assert refused.returncode == 1, refused.stdout
        assert "ACCOUNT_SLUG_MISSING" in (refused.stdout + refused.stderr)
    print("[ok] 23. the X gate refuses an unknown account and a project with no account")


@test
def test_unconfirmed_handle_refuses_publication():
    import x_post as gate
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(tmp)
        slug = "x-superplay-future-intelligence"
        (project / "project.yaml").write_text("account_slug: " + slug)
        post = _post(account_slug=slug, mode="engineering_breakdown", language="en")
        path = gate.post_path(project, post["content_id"])
        path.write_text(json.dumps(post))
        from unittest.mock import patch
        account = gate.account_for(project)
        for expected in ("URL_FOREIGN", "HANDLE_UNCONFIRMED"):
            if expected == "HANDLE_UNCONFIRMED":
                account["publication"] = {"handle": None, "handle_status": "UNKNOWN"}
            with patch.object(gate, "account_for", return_value=account):
                try:
                    gate.action_mark_published(project, post["content_id"],
                                               "https://x.com/XanderShi_/status/123", None, None)
                except gate.Refusal as exc:
                    assert exc.code == expected, (exc.code, exc.issues)
                    assert json.loads(path.read_text()) == post
                else:
                    raise AssertionError("foreign or unknown handle accepted")


@test
def test_a_video_account_is_refused_as_not_x():
    # The video DNA is not copied into this slice; the dispatch rule still has to
    # refuse one if the file is ever present.
    import x_post as gate
    from contentops.publish import x_account
    original = x_account._load_dna
    x_account._load_dna = lambda slug, root: {"schema": "contentops.account-dna/v2", "slug": slug}
    try:
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "video"
            project.mkdir()
            (project / "project.yaml").write_text(
                "slug: v\naccount_slug: x-superplay-1024\n", encoding="utf-8")
            try:
                gate.account_for(project)
            except gate.Refusal as refusal:
                assert refusal.code == "ACCOUNT_NOT_X", refusal.code
            else:
                raise AssertionError("a film account resolved through the X gate")
    finally:
        x_account._load_dna = original
    print("[ok] 25. a film account is refused by schema, not half-validated")


@test
def test_the_shipped_account_is_the_only_one_this_gate_accepts():
    account = _account()
    assert account["schema"] == "contentops.x-account/v1"
    assert account["publication"]["mode"] == "MANUAL_ONLY"
    assert account["publication"]["api"] == "not_implemented"
    assert account["visual"]["target"] == "1600x900"
    assert account["editorial"]["max_chars_per_post"] == 280
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        assert post_verdict(_post(), account, root=project) == "READY"
    print("[ok] 24. the shipped bilingual account accepts a valid record")


@test
def test_a_legacy_image_record_without_post_format_is_inferred_as_image():
    """A real 2026-11-09 record predates post_format and still carries a card."""
    path = ROOT / "projects" / "x-growth-en" / "posts" / "20261109-001.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    account = _account()
    assert "post_format" not in record
    assert post_format_for(record, account) == "image"
    codes = {issue.code for issue in
             validate_post(record, account, root=ROOT / "projects" / "x-growth-en")}
    assert "TEXT_HAS_MEDIA" not in codes, codes
    print("[ok] 25. a legacy image record is read as image, not blocked as text")


@test
def test_the_short_gate_requires_an_actual_text_post():
    """A legacy image record is not a short text post, even without post_format."""
    path = ROOT / "projects" / "x-growth-en" / "posts" / "20261109-001.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["mode"] = "general_interest"
    account = _account()
    profile = account["editorial"]["review_profiles"]["general_interest"]
    profile["theses_required"] = 3
    profile["red_team_questions"] = 3
    assert "post_format" not in record
    assert editorial_rules(account, record).get("theses_required") == 3
    text_record = {key: value for key, value in record.items()
                   if key not in {"image", "alt_text", "image_status"}}
    text_record["post_format"] = "text"
    assert editorial_rules(account, text_record).get("theses_required") == 1
    print("[ok] 26. the short gate requires an actual text post")


@test
def test_a_rewards_mainline_post_needs_the_owners_original_input():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        record = _post()
        record["originality"]["author_input"] = {
            "state": "none", "kind": None, "ref": None,
            "declared_by": None, "declared_at": None,
        }
        # A human review and a plausible URL are present in the fixture. They
        # are different claims and must not stand in for the owner's input.
        record["status_url"] = "https://x.com/superplay_en/status/1799"
        codes = _codes(validate_post(record, _account(), root=project))
        assert "ORIGINALITY_INPUT_MISSING" in codes, codes
        assert post_verdict(record, _account(), root=project) == "BLOCKED"
        try:
            build_package(record, _account(), project)
        except PackageBlocked:
            pass
        else:
            raise AssertionError("a rewards-mainline record without owner input was packaged")
    print("[ok] a trending link, review score and URL cannot replace owner input")


@test
def test_editorial_feedback_on_the_owners_draft_can_pass():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        record = _post()
        record["originality"]["ai_assistance"] = [
            "research", "fact_check", "structure_suggestion", "edit_feedback"]
        assert validate_post(record, _account(), root=project) == []
        package = build_package(record, _account(), project)
        assert package["originality"]["purpose"] == "rewards_mainline"
        assert package["originality"]["author_input"]["state"] == "provided"
        assert package["status"] == AWAITING
    print("[ok] the owner's draft plus verification/editing feedback passes")


@test
def test_general_writing_keeps_draft_assistance_but_not_eligibility():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        record = _post()
        record["originality"] = {
            "purpose": "general_writing",
            "author_input": {"state": "none"},
            "ai_assistance": ["research", "structure_suggestion"],
            "platform_eligibility": "NOT_ASSESSED",
        }
        assert validate_post(record, _account(), root=project) == []
        assert post_verdict(record, _account(), root=project) == "READY"
        confused = _post()
        confused["originality"] = {
            "purpose": "general_writing",
            "author_input": {"state": "none"},
            "platform_eligibility": "PENDING_PLATFORM_REVIEW",
        }
        codes = _codes(validate_post(confused, _account(), root=project))
        assert "ORIGINALITY_SCOPE_CONFUSED" in codes, codes
    print("[ok] ordinary writing keeps its drafts but cannot claim reward eligibility")


@test
def test_an_assistant_cannot_declare_the_owners_originality():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        record = _post()
        for declarer in ("assistant", "AI assistant", "Claude Code", "ChatGPT-4",
                         "AI agent", "由 AI 生成"):
            record["originality"]["author_input"]["declared_by"] = declarer
            codes = _codes(validate_post(record, _account(), root=project))
            assert "ORIGINALITY_DECLARATION_MISSING" in codes, (declarer, codes)
        record["originality"]["author_input"]["declared_by"] = "OWNER"
        record["originality"]["author_input"]["declared_at"] = None
        codes = _codes(validate_post(record, _account(), root=project))
        assert "ORIGINALITY_DECLARATION_MISSING" in codes, codes
    print("[ok] an assistant or an undated claim cannot certify originality")


@test
def test_the_owner_input_artifact_must_exist_and_stay_inside():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        missing = _post()
        missing["originality"]["author_input"]["ref"] = "sources/absent.md"
        codes = _codes(validate_post(missing, _account(), root=project))
        assert "ORIGINALITY_INPUT_ABSENT" in codes, codes
        escaping = _post()
        escaping["originality"]["author_input"]["ref"] = "../../outside.md"
        codes = _codes(validate_post(escaping, _account(), root=project))
        assert "ORIGINALITY_INPUT_ABSENT" in codes, codes
        url = _post()
        url["originality"]["author_input"]["ref"] = "https://example.com/draft"
        codes = _codes(validate_post(url, _account(), root=project))
        assert "ORIGINALITY_INPUT_ABSENT" in codes, codes
        scaffold = _post()
        scaffold["originality"]["author_input"]["ref"] = "project.yaml"
        codes = _codes(validate_post(scaffold, _account(), root=project))
        assert "ORIGINALITY_INPUT_ABSENT" in codes, codes
        (project / "sources" / "blank.md").write_text("", encoding="utf-8")
        blank = _post()
        blank["originality"]["author_input"]["ref"] = "sources/blank.md"
        codes = _codes(validate_post(blank, _account(), root=project))
        assert "ORIGINALITY_INPUT_ABSENT" in codes, codes
    print("[ok] the owner input must be a real, local artifact")


@test
def test_eligibility_is_a_platform_observation_not_a_local_flag():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        record = _post()
        record["originality"]["platform_eligibility"] = "PLATFORM_CONFIRMED"
        codes = _codes(validate_post(record, _account(), root=project))
        assert "ORIGINALITY_ELIGIBILITY_UNSUPPORTED" in codes, codes
        record = _post()
        record["rewards_eligible"] = True
        codes = _codes(validate_post(record, _account(), root=project))
        assert "ORIGINALITY_SCOPE_CONFUSED" in codes, codes
    print("[ok] reward eligibility is never self-awarded on a draft record")


@test
def test_a_legacy_record_without_the_block_stays_readable():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp)
        for schema in ("contentops.x-post/v1", "contentops.x-post/v2"):
            record = {key: value for key, value in _post().items() if key != "originality"}
            record["schema"] = schema
            # Loadable as evidence, never publishable: a schema string the author
            # controls cannot restore the old unrestricted draft path.
            path = project / "posts" / f"legacy-{schema.rsplit('/', 1)[-1]}.json"
            path.write_text(json.dumps(record), encoding="utf-8")
            assert load_post(path)["schema"] == schema
            codes = _codes(validate_post(record, _account(), root=project))
            assert "ORIGINALITY_INPUT_MISSING" in codes, (schema, codes)
            assert post_verdict(record, _account(), root=project) == "BLOCKED"
            try:
                build_package(record, _account(), project)
            except PackageBlocked:
                pass
            else:
                raise AssertionError(f"a {schema} record without the block was packaged")
    print("[ok] a record without the block loads as evidence but is never publishable")


@test
def test_new_records_scaffold_the_rewards_boundary_by_default():
    with tempfile.TemporaryDirectory() as temp:
        project = _project(temp, image=False)
        created = _run([str(project), "--new", "--id", "20261208-001",
                        "--topic", "a small honest observation",
                        "--mode", "general_interest", "--json"])
        assert created.returncode == 0, created.stdout + created.stderr
        payload = json.loads(created.stdout)
        assert payload["originality"] == {"purpose": "rewards_mainline",
                                          "author_input_state": "none"}
        draft = json.loads((project / "posts" / "20261208-001.json")
                           .read_text(encoding="utf-8"))
        assert draft["originality"]["purpose"] == "rewards_mainline"
        assert draft["originality"]["author_input"]["state"] == "none"
        codes = {item["code"] for item in payload["issues"]}
        assert "ORIGINALITY_INPUT_MISSING" in codes, codes
        general = _run([str(project), "--new", "--id", "20261208-002",
                        "--topic", "a joke I actually made",
                        "--mode", "general_interest", "--purpose", "general_writing",
                        "--json"])
        assert general.returncode == 0, general.stdout + general.stderr
        made = json.loads((project / "posts" / "20261208-002.json")
                          .read_text(encoding="utf-8"))
        assert made["originality"]["purpose"] == "general_writing"
    print("[ok] new records default to the rewards mainline and its missing input")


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
    print(f"All {len(TESTS)} X post gate tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
