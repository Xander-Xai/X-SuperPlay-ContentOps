"""The X account is a different kind of document, and must fail as one.

The risk this suite covers is not "does the X file parse" -- it is that an X
account silently inherits video rules it can never satisfy, or that a video-only
producer tries to read it and invents facts. So it asserts the boundaries in
both directions:

- the schema dispatch names the two known schemas and refuses a third;
- the X checker passes on the shipped document and names the blockers when they
  are present (no image enum, an API publisher, an SVG-only image, a score floor
  above the rubric);
- the video readers never see the X account;
- the one prompt this slice ships is real and names every X field.

Skill-catalog resolution is deliberately absent: that is the Skill Router's job
and it is BLOCKED_UPSTREAM for this branch.

Run: python tests/test_x_account.py
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "scripts", ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.accounts import (  # noqa: E402
    VIDEO_SCHEMA,
    X_SCHEMA,
    account_kind,
    iter_accounts,
    video_accounts,
)
from contentops.publish.x_account import (  # noqa: E402
    X_REQUIRED_PROMPT_FIELDS,
    check_prompt,
    check_x_account,
)

ACCOUNTS = ROOT / "config" / "accounts"
X_PATH = ACCOUNTS / "x-superplay-english.json"

TESTS: list = []


def test(fn):
    TESTS.append(fn)
    return fn


def _x() -> dict:
    return json.loads(X_PATH.read_text(encoding="utf-8"))


def _mutated(**changes) -> dict:
    dna = copy.deepcopy(_x())
    for dotted, value in changes.items():
        node = dna
        parts = dotted.split("__")
        for part in parts[:-1]:
            node = node[part]
        node[parts[-1]] = value
    return dna


def _failures(dna: dict) -> list:
    return check_x_account(dna, ROOT)


def _assert_fails(dna: dict, needle: str) -> None:
    failures = _failures(dna)
    assert any(needle in failure for failure in failures), (needle, failures)


@test
def test_every_account_declares_exactly_one_known_schema():
    kinds = {}
    for path, dna in iter_accounts(root=ROOT):
        kind = account_kind(dna)
        assert kind != "unknown", f"{path.name} declares an unowned schema {dna.get('schema')!r}"
        kinds[path.name] = kind
    # The X account is the only one this suite owns. The two video accounts
    # (the router's account DNA) are classified here, not validated; their own
    # suite is tests/test_account_dna.py.
    assert kinds == {
        "x-superplay-1024.json": "video",
        "x-superplay-english.json": "x",
        "x-superplay-future-intelligence.json": "video",
    }, kinds
    print("[ok] 1. every account declares exactly one known schema")


@test
def test_an_unowned_schema_is_unknown_not_guessed():
    assert account_kind({"schema": VIDEO_SCHEMA}) == "video"
    assert account_kind({"schema": X_SCHEMA}) == "x"
    assert account_kind({"schema": "contentops.account-dna/v1"}) == "unknown"
    assert account_kind({}) == "unknown"
    print("[ok] 2. an unowned schema is reported as unknown, never guessed")


@test
def test_the_video_readers_never_see_the_x_account():
    seen = {path.name for path, _ in video_accounts(root=ROOT)}
    assert "x-superplay-english.json" not in seen, seen
    assert seen == {"x-superplay-1024.json", "x-superplay-future-intelligence.json"}, seen
    print("[ok] 3. no video reader sees the X account")


@test
def test_the_x_account_carries_no_video_keys():
    dna = _x()
    for key in ("narrative", "render", "qc_rules", "audio", "retention"):
        assert key not in dna, f"the X account declares the video key {key!r}"
    print("[ok] 4. the X account declares no video-only key")


@test
def test_the_shipped_x_account_passes_its_own_checker():
    warnings: list = []
    failures = check_x_account(_x(), ROOT, warnings)
    assert failures == [], failures
    assert warnings == [], warnings
    print("[ok] 5. the shipped X account passes the X checker")


@test
def test_single_bilingual_account_uses_experimental_not_fixed_quotas():
    dna = _x()
    assert dna["language"] == "multi"
    assert dna["allowed_languages"] == ["zh", "en"]
    targets = dna["experiment_targets"]
    originals = targets["originals_per_day"]
    low, high = originals["range"]
    # Relational, not equality: the starting values may be adjusted by the
    # Owner between rounds. What must hold is internal consistency.
    assert 0 <= low <= originals["target"] <= high
    assert targets["interaction_count_reference"]["expected_low"] <= \
        targets["interaction_count_reference"]["expected_high"] <= \
        targets["interaction_count_reference"]["hard_cap"]
    assert dna["cadence"]["max_original_posts_per_day"] == high
    assert dna["cadence"]["original_posts_per_week"][1] <= high * 7
    assert targets["interaction_minutes_per_day"] <= targets["human_minutes_per_day_max"] <= 120
    assert originals["minutes_per_original_post"] * originals["target"] + \
        targets["interaction_minutes_per_day"] <= targets["human_minutes_per_day_max"]
    assert "daily_original_targets" not in dna
    assert "daily_reply_targets" not in dna
    assert check_x_account(dna, ROOT, []) == []
    print("[ok] single bilingual X account has internally consistent, adjustable params")


@test
def test_cadence_refuses_out_of_range_or_inconsistent_targets():
    _assert_fails(_mutated(cadence__original_posts_per_week=[169, 169]),
                  "based on daily max")
    # A zero ceiling is a full pause, legal when the whole block agrees with it.
    paused = _mutated(experiment_targets={
        "originals_per_day": {"target": 0, "range": [0, 0]},
        "interaction_minutes_per_day": 0,
        "human_minutes_per_day_max": 120,
    }, cadence__max_original_posts_per_day=0,
        cadence__original_posts_per_week=[0, 0])
    assert _failures(paused) == [], _failures(paused)
    # But a zero ceiling beside an unchanged 0-3 experiment is drift, not a pause.
    _assert_fails(_mutated(cadence__max_original_posts_per_day=0),
                  "must equal")
    # A ceiling that drifts away from the experiment block is refused: the
    # experiment block is the single numeric authority.
    _assert_fails(_mutated(cadence__max_original_posts_per_day=25),
                  "must equal")
    print("[ok] cadence refuses out-of-range or internally inconsistent values")


@test
def test_owner_can_raise_the_next_round_to_four_consistent_originals():
    account = _mutated(
        experiment_targets={
            "originals_per_day": {"target": 4, "range": [0, 4],
                                  "minutes_per_original_post": 20},
            "interaction_minutes_per_day": 25,
            "interaction_count_reference": {"expected_low": 5, "expected_high": 15,
                                            "hard_cap": 20},
            "human_minutes_per_day_max": 120,
        },
        cadence__max_original_posts_per_day=4,
        cadence__original_posts_per_week=[0, 28],
    )
    assert _failures(account) == [], _failures(account)
    print("[ok] an Owner-adjusted 4/day round passes when the config is coherent")


@test
def test_experimental_bounds_reject_negative_and_inverted_values():
    _assert_fails(
        _mutated(experiment_targets={"originals_per_day": {"target": -1, "range": [0, 3]}}),
        "non-negative integer")
    _assert_fails(
        _mutated(experiment_targets={"originals_per_day": {"target": 2, "range": [3, 1]}}),
        "lower bound must not exceed")
    _assert_fails(
        _mutated(experiment_targets={"originals_per_day": {"target": 2, "range": [-1, 3]}}),
        "non-negative integers")
    _assert_fails(
        _mutated(experiment_targets={"originals_per_day": {
            "target": 2, "range": [0, 3], "minutes_per_original_post": -5}}),
        "minutes_per_original_post")
    _assert_fails(
        _mutated(experiment_targets={"interaction_count_reference": {
            "expected_low": 10, "expected_high": 5, "hard_cap": 20}}),
        "expected_low <= expected_high <= hard_cap")
    print("[ok] negative and inverted experiment values remain refused")


@test
def test_time_budget_consistency_uses_only_declared_values():
    over = _mutated(experiment_targets={
        "originals_per_day": {"target": 4, "range": [0, 4],
                              "minutes_per_original_post": 30},
        "interaction_minutes_per_day": 25,
        "human_minutes_per_day_max": 120,
    }, cadence__max_original_posts_per_day=4,
        cadence__original_posts_per_week=[0, 28])
    _assert_fails(over, "exceeds")
    # Without a declared per-post estimate the 120-minute ceiling cannot be
    # computed at all, so the block is refused rather than waved through.
    unstated = _mutated(experiment_targets={
        "originals_per_day": {"target": 4, "range": [0, 4]},
        "interaction_minutes_per_day": 25,
        "human_minutes_per_day_max": 120,
    }, cadence__max_original_posts_per_day=4,
        cadence__original_posts_per_week=[0, 28])
    _assert_fails(unstated, "120-minute daily ceiling")
    print("[ok] the declared work must fit the 120-minute budget; no estimate is invented")


@test
def test_the_interaction_reference_is_never_a_send_permission():
    adjusted = _mutated(experiment_targets={
        "originals_per_day": {"target": 2, "range": [0, 3],
                              "minutes_per_original_post": 30},
        "interaction_minutes_per_day": 25,
        "interaction_count_reference": {"expected_low": 10, "expected_high": 25,
                                        "hard_cap": 30},
        "human_minutes_per_day_max": 120,
    })
    assert _failures(adjusted) == [], _failures(adjusted)
    assert adjusted["publication"]["mode"] == "MANUAL_ONLY"
    assert "never automate" in adjusted["cadence"]["rule"]
    print("[ok] raising the interaction reference never grants automated sending")


@test
def test_bilingual_identity_and_experiment_targets_fail_closed():
    _assert_fails(_mutated(language="en"), "expected 'multi'")
    _assert_fails(_mutated(allowed_languages=["en"]), "allowed_languages")
    _assert_fails(
        _mutated(experiment_targets={"originals_per_day": {"target": 9, "range": [0, 3]}}),
        "outside range")
    _assert_fails(
        _mutated(experiment_targets={"interaction_minutes_per_day": 999}),
        "expected an integer in 0..120")
    _assert_fails(
        _mutated(experiment_targets={"human_minutes_per_day_max": 0}),
        "expected 1..120")
    _assert_fails(
        _mutated(experiment_targets={"human_minutes_per_day_max": 121}),
        "expected 1..120")
    _assert_fails(
        _mutated(experiment_targets={"interaction_minutes_per_day": 90,
                                     "human_minutes_per_day_max": 60}),
        "must not exceed")
    print("[ok] invalid single-account identity and experiment targets fail closed")


@test
def test_a_zero_original_day_is_valid_and_not_a_failure():
    account = _mutated(experiment_targets={
        "originals_per_day": {"target": 0, "range": [0, 3]},
        "interaction_minutes_per_day": 0,
        "human_minutes_per_day_max": 120,
    })
    assert _failures(account) == []
    print("[ok] a zero-original, zero-interaction day is valid")


@test
def test_v2_entrypoints_point_to_the_experimental_plan():
    paths = (
        ROOT / "skills/x-high-engagement-copywriter/SKILL.md",
        ROOT / "skills/x-organic-growth-operator/SKILL.md",
        ROOT / "docs/X-DISCUSSION-CANDIDATES.md",
        ROOT / "docs/X-LOCAL-LEARNING-LOOP.md",
        ROOT / "projects/x-growth-en/README.md",
        ROOT / "projects/x-growth-en/original-content-rewards-90d.md",
        ROOT / "config/accounts/prompts/x-superplay-english.prompt.md",
        ROOT / "projects/x-growth-en/project.yaml",
    )
    for path in paths:
        body = path.read_text(encoding="utf-8")
        assert ("V2.0" in body) or ("V2.0-R1" in body), path
        assert "experimental" in body.lower() or "实验" in body, path
    print("[ok] X entrypoints point to the V2.0-R1 experimental plan")


@test
def test_current_entrypoints_keep_old_quotas_only_as_history():
    tokens = ("24/168", "160 replies", "160 回复", "A40/B40/C80", "zh20/en4",
              "24 originals/day", "24 条/日", "20 zh + 4 en",
              "160+24", "中文20+英文4", "每日24条", "24 条原创", "24条原创",
              "160 条目标")
    markers = ("历史", "旧", "history", "historical", "HISTORY", "superseded",
               "SUPERSEDED", "removed", "restore", "retired", "取消", "不再",
               "不设", "只作", "仅作", "不恢复")
    paths = (
        ROOT / "config/accounts/x-superplay-english.json",
        ROOT / "config/accounts/prompts/x-superplay-english.prompt.md",
        ROOT / "skills/x-high-engagement-copywriter/SKILL.md",
        ROOT / "skills/x-organic-growth-operator/SKILL.md",
        ROOT / "docs/X-DISCUSSION-CANDIDATES.md",
        ROOT / "docs/X-LOCAL-LEARNING-LOOP.md",
        ROOT / "projects/x-growth-en/README.md",
        ROOT / "projects/x-growth-en/original-content-rewards-90d.md",
        ROOT / "projects/x-growth-en/templates/x-rewards-weekly-review.md",
        ROOT / "projects/x-growth-en/project.yaml",
    )
    for path in paths:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if any(token in line for token in tokens) and not any(
                    marker in line for marker in markers):
                raise AssertionError(f"{path.name}:{number}: unlabelled old quota: {line.strip()}")
    dna = _x()
    assert "daily_original_targets" not in dna
    assert "daily_reply_targets" not in dna
    assert dna["cadence"]["max_original_posts_per_day"] != 24
    assert dna["cadence"]["original_posts_per_week"] != [168, 168]
    print("[ok] current entrypoints keep old quotas only behind a history marker")


@test
def test_v2_manual_only_and_history_are_preserved():
    account = _x()
    assert account["language"] == "multi"
    assert account["publication"]["mode"] == "MANUAL_ONLY"
    assert "V2.0-R1" in account["business"]["source_of_truth"]
    assert "daily_original_targets" not in account
    assert "daily_reply_targets" not in account
    weekly = (ROOT / "projects/x-growth-en/templates/x-rewards-weekly-review.md").read_text(encoding="utf-8")
    assert "不推导通用算法配额" in weekly
    print("[ok] V2.0-R1 manual-only boundary and historical discipline preserved")


@test
def test_the_originality_policy_fails_closed():
    policy = json.loads(json.dumps(_x()["originality"]))
    policy["default_purpose"] = "anything_goes"
    _assert_fails(_mutated(originality=policy), "default_purpose")
    policy = json.loads(json.dumps(_x()["originality"]))
    policy["rewards_mainline"]["requires_owner_original_input"] = False
    _assert_fails(_mutated(originality=policy), "requires_owner_original_input")
    policy = json.loads(json.dumps(_x()["originality"]))
    policy["rewards_mainline"]["allowed_ai_assistance"] = ["full_copy_generation"]
    _assert_fails(_mutated(originality=policy), "unsupported actions")
    policy = json.loads(json.dumps(_x()["originality"]))
    policy["rewards_mainline"]["owner_input_kinds"] = ["pasted_link"]
    _assert_fails(_mutated(originality=policy), "unknown kinds")
    policy = json.loads(json.dumps(_x()["originality"]))
    policy["human_review_is_not_originality_evidence"] = False
    _assert_fails(_mutated(originality=policy), "human_review_is_not_originality_evidence")
    policy = json.loads(json.dumps(_x()["originality"]))
    policy["status_url_is_not_originality_evidence"] = False
    _assert_fails(_mutated(originality=policy), "status_url_is_not_originality_evidence")
    # The commercial default must be the reward mainline: a general-writing
    # default would let a record that omits its purpose escape the owner input.
    policy = json.loads(json.dumps(_x()["originality"]))
    policy["default_purpose"] = "general_writing"
    _assert_fails(_mutated(originality=policy), "must be 'rewards_mainline'")
    # The account-level thesis floor is not a per-mode knob: a lighter mode
    # lowers it in that mode's own profile, not for every mode at once.
    _assert_fails(_mutated(editorial__theses_required=1), "expected at least 3")
    _assert_fails(_mutated(editorial__red_team_questions=1), "expected at least 3")
    assert _failures(_x()) == []
    print("[ok] the rewards-mainline originality policy is a contract, not prose")


@test
def test_a_manual_only_account_may_not_declare_an_api_publisher():
    dna = _mutated(publication__mode="API", publication__api="implemented")
    _assert_fails(dna, "only MANUAL_ONLY is implemented")
    _assert_fails(dna, "declaring an implemented API")
    print("[ok] 6. a claimed API publisher fails until a capability spike exists")


@test
def test_an_svg_alone_or_an_off_ratio_canvas_is_refused():
    _assert_fails(_mutated(visual__svg_alone=True), "not uploadable to X")
    _assert_fails(_mutated(visual__width=1080), "is not 16:9")
    _assert_fails(_mutated(visual__formats=["png", "svg"]), "will not accept")
    print("[ok] 7. an SVG-only or non-16:9 image is refused")


@test
def test_the_score_floor_must_fit_the_rubric():
    _assert_fails(_mutated(editorial__score_floor=31), "against a 30-point rubric")
    _assert_fails(_mutated(editorial__score_floor=0), "against a 30-point rubric")
    print("[ok] 8. the score floor must sit inside the rubric it scores")


@test
def test_general_interest_profile_and_text_media_cannot_be_deleted_or_weakened():
    dna = _x()
    assert dna["visual"]["post_formats"] == ["text", "image"]
    assert dna["editorial"]["review_profiles"]["general_interest"]["score_floor"] == 20
    assert dna["editorial"]["review_profiles"]["workflow_artifact"]["score_floor"] == 24
    _assert_fails(_mutated(visual__post_formats=["image"]), "visual.post_formats")
    _assert_fails(_mutated(editorial__review_profiles={}),
                  "review_profiles must define")
    profiles = json.loads(json.dumps(dna["editorial"]["review_profiles"]))
    profiles["workflow_artifact"]["score_floor"] = 10
    _assert_fails(_mutated(editorial__review_profiles=profiles),
                  "weakens technical evidence gates")
    profiles["workflow_artifact"]["score_floor"] = 24
    profiles["general_interest"]["dimension_floor_required"] = ["tension"]
    _assert_fails(_mutated(editorial__review_profiles=profiles),
                  "must enforce novelty and evidence")
    print("[ok] image/text modes and mode-appropriate scoring cannot drift")


@test
def test_the_published_enum_and_the_recovery_fields_are_the_contracts():
    _assert_fails(_mutated(publication__post_status_enum=["draft", "live"]),
                  "post_status_enum")
    _assert_fails(_mutated(editorial__recovery_fields=["audience_job"]),
                  "recovery_fields is missing")
    _assert_fails(_mutated(editorial__source_analysis_label=""),
                  "source_analysis_label is empty")
    print("[ok] 9. the status enum and the recovery fields are the contract, not a paraphrase")


@test
def test_an_unknown_handle_is_unknown_and_not_a_guess():
    _assert_fails(_mutated(publication__handle="superplay",
                           publication__handle_status="UNKNOWN"),
                  "recorded from a real status URL")
    assert check_x_account(_mutated(publication__handle="superplay",
                                    publication__handle_status="RECORDED_FROM_URL"),
                           ROOT, []) == []
    print("[ok] 10. an unset handle must be UNKNOWN; a recorded one is allowed")


@test
def test_the_prompt_must_name_every_x_field_and_the_brand_colours():
    dna = _x()
    palette = dna["brand"]["palette"]
    failures = check_prompt(dna, palette, ROOT, X_REQUIRED_PROMPT_FIELDS)
    assert failures == [], failures

    original = (ROOT / dna["prompt"]).read_text(encoding="utf-8")
    assert "status_url" in original
    assert "#38BDF8" in original
    print("[ok] 11. the X prompt names every X field, the account and the brand colours")


@test
def test_a_prompt_that_is_not_in_this_tree_is_refused():
    _assert_fails(_mutated(prompt="config/accounts/prompts/absent.md"),
                  "does not exist")
    _assert_fails(_mutated(editorial__prompts={"post_brief": "vendor/absent.md"}),
                  "not a file in this tree")
    print("[ok] 12. a missing prompt file is refused by both checks")


@test
def test_the_vendor_prompts_are_declared_unavailable_not_copied():
    dna = _x()
    assert set(dna["editorial"]["prompts"]) == {"post_brief"}
    missing = dna["editorial"]["unavailable_prompts"]
    assert set(missing) == {"daily_post", "github_url", "x_signal", "tutorial",
                            "visual_brief"}
    for path in missing.values():
        assert not (ROOT / path).exists(), \
            f"{path} must not be copied into this slice"
    print("[ok] 13. the vendor prompts are recorded as unavailable, not copied")


@test
def test_independent_x_accounts():
    from contentops.publish.x_account import resolve_account
    for slug in ("x-superplay-1024", "x-superplay-future-intelligence"):
        dna = json.loads((ROOT / "config" / "accounts" / (slug + ".json")).read_text(encoding="utf8"))
        del dna["x_editorial"]["publication"]
        resolved = resolve_account(dna)
        assert resolved["publication"] == {"handle": None, "handle_status": "UNKNOWN"}
        assert resolved["content_pillars"] == dna["x_editorial"]["content_pillars"]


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
    print(f"All {len(TESTS)} X account tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
