"""The X account DNA contract, on its own.

``config/accounts/x-superplay-english.json`` is a text account
(``contentops.x-account/v1``). It is not a video account with keys removed: it
has a 280-character budget, an explicit text/image format (real 1600x900 image when selected), a human review carrying a
proof grade, and a status URL or nothing at all. Validating it on a film
composition or an ``easel.yaml`` would be a lie dressed as a check.

This module is the X half of the repository's account-DNA checker. It depends
on the standard library and the X document only. It does not resolve the
account's ``skill_route`` entries against a skill catalog: that is the Skill
Router's job, and a tree without the router must still be able to validate the
document's own shape. The shape of each entry is checked, not its target.
"""

from __future__ import annotations

import json
import re
from contentops.accounts import X_SCHEMA
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

X_REQUIRED_TOP_LEVEL = (
    "schema", "slug", "account", "language", "platforms", "platform_roles",
    "mission", "promise", "tagline", "decision_question", "audience",
    "core_audience", "content_pillars", "non_negotiable", "evidence",
    "evidence_ladder", "editorial", "visual", "publication", "cadence",
    "business", "acceptance_metrics", "forbidden", "brand", "prompt",
    "skill_route", "pipeline",
)

X_REQUIRED_PROMPT_FIELDS = (
    "audience_job", "theses", "red_team", "proof_grade", "unique_artifact_ref",
    "experiment_variable", "post_copy", "image_brief", "alt_text", "status_url",
)

X_BASELINE_FORBIDDEN = (
    "invented numbers",
    "generated evidence substituted for real screenshots",
    "auto-publish without human approval",
    "published without a status URL",
)

#: The four states a post record may claim. Anything else is a different claim.
X_POST_STATUS = ("draft", "scheduled", "published", "failed")
X_IMAGE_STATUS = ("missing", "failed_qa", "pending_export", "generated",
                  "external_image_pending_archive")
X_FORMATS = ("png", "jpeg")
X_RECOVERY_FIELDS = ("audience_job", "proof_grade", "unique_artifact_ref",
                     "experiment_variable")

#: What a post record may say it is for. The commercial operating default is the
#: rewards mainline; ordinary non-reward writing stays legal but is labelled as a
#: different purpose and can never be read as reward eligibility.
ORIGINALITY_PURPOSES = ("rewards_mainline", "general_writing")

#: What an assistant may do on the rewards mainline. Editing feedback on the
#: owner's own draft is allowed; producing the complete publishable copy without
#: the owner's substantial input is not in this list, and is refused by the gate.
ORIGINALITY_AI_ASSISTANCE = frozenset({
    "research", "fact_check", "topic_suggestion", "structure_suggestion",
    "data_analysis", "edit_feedback", "translation_support", "formatting",
})

#: The kinds of substantial owner input the record can point at.
ORIGINALITY_OWNER_INPUT_KINDS = frozenset({
    "owner_draft", "owner_notes", "owner_outline", "owner_voice_transcript",
})

#: Declarations an assistant may never make on the owner's behalf.
ORIGINALITY_AI_DECLARERS = frozenset({
    "ai", "assistant", "agent", "claude", "gpt", "chatgpt", "automation",
    "script", "bot",
})

#: The only eligibility states a post record may carry. Platform eligibility is
#: observed in Creator Studio and kept in the eligibility snapshot table, never
#: inferred from a review score or a status URL.
ORIGINALITY_ELIGIBILITY = ("NOT_ASSESSED", "PENDING_PLATFORM_REVIEW")

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _hex(value: Any) -> bool:
    return isinstance(value, str) and bool(HEX.match(value))


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def check_prompt(
    dna: Dict[str, Any],
    palette: Dict[str, Any],
    root: Path,
    required_fields: Sequence[str] = X_REQUIRED_PROMPT_FIELDS,
) -> List[str]:
    """The prompt and the DNA must describe the same deliverable, in the same look."""
    failures: List[str] = []
    relative = dna.get("prompt")
    if not relative:
        return ["prompt path is missing"]
    path = Path(root) / str(relative)
    if not path.is_file():
        return [f"prompt file {relative} does not exist"]
    text = path.read_text(encoding="utf-8")
    for field in required_fields:
        if field not in text:
            failures.append(f"prompt {relative} does not name the output field {field!r}")
    for key in ("base", "accent"):
        value = palette.get(key)
        if _hex(value) and value.lower() not in text.lower():
            failures.append(f"prompt {relative} does not carry the {key} colour {value}")
    if dna.get("account") and str(dna["account"]) not in text:
        failures.append(f"prompt {relative} does not name the account {dna['account']}")
    return failures


def _check_pillars(pillars: Any) -> List[str]:
    """Topic pillars, each with a name and a structure. No fixed ratio.

    The historical weighted-sum rule was a quota in disguise. V2.0-R1 keeps the
    pillars as qualitative guidance; an optional ``weight_pct`` may exist for a
    human reader but is never required and never summed into a target.
    """
    failures: List[str] = []
    if not isinstance(pillars, list) or not pillars:
        return ["content_pillars is empty"]
    for pillar in pillars:
        name = pillar.get("name")
        if not name:
            failures.append("a content pillar has no name")
        if not pillar.get("structure"):
            failures.append(f"content pillar {name!r} has no structure")
        weight = pillar.get("weight_pct")
        if weight is not None and (not _is_int(weight) or weight < 0):
            failures.append(f"content pillar {name!r} has an invalid weight_pct {weight!r}")
    return failures


def _check_experiment_targets(targets: Any) -> List[str]:
    """The V2.0-R1 experimental knobs. Optional, legible, Owner-adjustable.

    A missing block is valid: the account may carry no numeric target at all.
    A malformed block is refused, because a target nobody can read is not an
    experiment. What is checked is the *shape* and internal consistency — type,
    non-negativity, lower/upper-bound order and the <=120-minute total human
    budget — never a fixed daily count. The current starting values (2 originals,
    a 0-3 range, a reference cap of 20 interactions) are configuration, not
    permanent ceilings: a future round may set 4 originals or a 30-interaction
    reference, and this checker must accept it when the block is coherent.

    20 interactions is not an official X safety threshold, and no value here is
    enforced as a daily minimum or a send permission.
    """
    failures: List[str] = []
    if targets is None:
        return failures
    if not isinstance(targets, dict):
        return ["experiment_targets must be an object when present"]
    target = span = per_post = None
    originals = targets.get("originals_per_day")
    if originals is not None:
        if not isinstance(originals, dict):
            failures.append("experiment_targets.originals_per_day must be an object")
        else:
            target = originals.get("target")
            span = originals.get("range")
            if not _is_int(target) or target < 0:
                failures.append(
                    f"experiment_targets.originals_per_day.target is {target!r}, "
                    "expected a non-negative integer")
            if not (isinstance(span, list) and len(span) == 2
                    and all(_is_int(value) and value >= 0 for value in span)):
                failures.append(
                    f"experiment_targets.originals_per_day.range is {span!r}, "
                    "expected [low, high] as non-negative integers")
            elif span[0] > span[1]:
                failures.append(
                    f"experiment_targets.originals_per_day.range is {span!r}; "
                    "the lower bound must not exceed the upper bound")
            elif _is_int(target) and target >= 0 and not span[0] <= target <= span[1]:
                failures.append(
                    f"experiment_targets.originals_per_day.target {target} is outside range {span}")
            per_post = originals.get("minutes_per_original_post")
            if per_post is not None and (not _is_int(per_post) or per_post < 0):
                failures.append(
                    f"experiment_targets.originals_per_day.minutes_per_original_post "
                    f"is {per_post!r}, expected a non-negative integer")
            elif per_post is None and _is_int(target) and target > 0:
                failures.append(
                    "experiment_targets.originals_per_day.minutes_per_original_post "
                    "is missing; without it the planned originals cannot be checked "
                    "against the Owner's 120-minute daily ceiling")
    minutes = targets.get("interaction_minutes_per_day")
    if minutes is not None and (not _is_int(minutes) or minutes < 0 or minutes > 120):
        failures.append(
            f"experiment_targets.interaction_minutes_per_day is {minutes!r}, "
            "expected an integer in 0..120")
    reference = targets.get("interaction_count_reference")
    if reference is not None:
        if not isinstance(reference, dict):
            failures.append("experiment_targets.interaction_count_reference must be an object")
        else:
            low = reference.get("expected_low")
            high = reference.get("expected_high")
            cap = reference.get("hard_cap")
            if not all(_is_int(value) and value >= 0 for value in (low, high, cap)):
                failures.append(
                    "experiment_targets.interaction_count_reference needs non-negative integers")
            elif not low <= high <= cap:
                failures.append(
                    "experiment_targets.interaction_count_reference must satisfy "
                    "0 <= expected_low <= expected_high <= hard_cap")
    cap = targets.get("human_minutes_per_day_max")
    if cap is not None and (not _is_int(cap) or not 1 <= cap <= 120):
        failures.append(
            f"experiment_targets.human_minutes_per_day_max is {cap!r}, expected 1..120")
    if (minutes is not None and _is_int(minutes) and _is_int(cap)
            and minutes > cap):
        failures.append(
            "experiment_targets.interaction_minutes_per_day must not exceed "
            "human_minutes_per_day_max")
    # Time-budget consistency, using only declared values: when the account says
    # how long one original takes, the planned originals plus the interaction
    # budget must still fit inside the Owner's hard daily ceiling. A missing
    # interaction budget counts as zero here; it is a separate declaration, not
    # an invented number.
    interaction_budget = minutes if _is_int(minutes) else 0
    if (per_post is not None and _is_int(per_post) and per_post >= 0
            and _is_int(target) and target >= 0
            and _is_int(cap)
            and target * per_post + interaction_budget > cap):
        failures.append(
            "experiment_targets declares "
            f"{target} originals x {per_post} min + {interaction_budget} interaction min = "
            f"{target * per_post + interaction_budget} min, which exceeds "
            f"human_minutes_per_day_max {cap}")
    return failures


def _check_originality_policy(policy: Any) -> List[str]:
    """The account's declared AI/owner boundary. Optional, validated when present.

    The commercial default is the rewards mainline, where the owner supplies the
    substantial original input and an assistant may research, verify, suggest
    structure and give editing feedback. A missing block keeps legacy account
    documents valid; the post gate still defaults to the rewards boundary.
    """
    failures: List[str] = []
    if policy is None:
        return failures
    if not isinstance(policy, dict):
        return ["originality must be an object when present"]
    if policy.get("default_purpose") != "rewards_mainline":
        failures.append(
            f"originality.default_purpose is {policy.get('default_purpose')!r}; "
            "the commercial default must be 'rewards_mainline' so a record that "
            "omits the purpose cannot escape the owner-input requirement")
    rewards = policy.get("rewards_mainline")
    if not isinstance(rewards, dict):
        failures.append("originality.rewards_mainline must be an object")
    else:
        if rewards.get("requires_owner_original_input") is not True:
            failures.append(
                "originality.rewards_mainline.requires_owner_original_input must be true")
        allowed = rewards.get("allowed_ai_assistance")
        if not isinstance(allowed, list) or not allowed:
            failures.append(
                "originality.rewards_mainline.allowed_ai_assistance must be a non-empty list")
        else:
            unknown = sorted({str(item) for item in allowed} - ORIGINALITY_AI_ASSISTANCE)
            if unknown:
                failures.append(
                    f"originality.rewards_mainline.allowed_ai_assistance names "
                    f"unsupported actions {unknown}")
        kinds = rewards.get("owner_input_kinds")
        if not isinstance(kinds, list) or not kinds:
            failures.append(
                "originality.rewards_mainline.owner_input_kinds must be a non-empty list")
        else:
            unknown = sorted({str(item) for item in kinds} - ORIGINALITY_OWNER_INPUT_KINDS)
            if unknown:
                failures.append(
                    f"originality.rewards_mainline.owner_input_kinds names unknown "
                    f"kinds {unknown}")
    if policy.get("human_review_is_not_originality_evidence") is not True:
        failures.append(
            "originality.human_review_is_not_originality_evidence must be true")
    if policy.get("status_url_is_not_originality_evidence") is not True:
        failures.append(
            "originality.status_url_is_not_originality_evidence must be true")
    return failures


def check_x_account(
    dna: Dict[str, Any],
    root: Path,
    warnings: Optional[List[str]] = None,
) -> List[str]:
    """Every failure for one X account document, or an empty list."""
    failures: List[str] = []
    warnings = warnings if warnings is not None else []
    slug = str(dna.get("slug") or "<no slug>")

    for key in X_REQUIRED_TOP_LEVEL:
        if key not in dna:
            failures.append(f"missing required key {key!r}")

    languages = dna.get("allowed_languages")
    if dna.get("language") != "multi":
        failures.append(f"language is {dna.get('language')!r}, expected 'multi' for the single bilingual X account")
    if languages != ["zh", "en"]:
        failures.append(f"allowed_languages is {languages!r}, expected ['zh', 'en']")
    if dna.get("default_post_language") not in (languages if isinstance(languages, list) else []):
        failures.append("default_post_language must be one of allowed_languages")
    failures.extend(_check_experiment_targets(dna.get("experiment_targets")))
    failures.extend(_check_originality_policy(dna.get("originality")))
    if not str(dna.get("account") or "").strip():
        failures.append("account is empty")
    platforms = [str(item) for item in dna.get("platforms") or []]
    if platforms != ["x"]:
        failures.append(f"platforms is {platforms!r}; this account publishes to 'x' only")
    pipeline = dna.get("pipeline")
    if not isinstance(pipeline, str) or not pipeline.strip():
        failures.append(
            "pipeline is not a non-empty string; routing would have to guess an "
            "evidence mode this account does not have")

    brand = dna.get("brand") or {}
    palette = brand.get("palette") or {}
    for key in ("base", "accent", "ink", "muted", "surface"):
        if not _hex(palette.get(key)):
            failures.append(f"brand.palette.{key} is not a #RRGGBB value")
    if _hex(palette.get("base")) and _hex(palette.get("accent")):
        if palette["base"].lower() == palette["accent"].lower():
            failures.append("brand.palette.base and .accent are the same colour")
    if not brand.get("forbidden_effects"):
        failures.append("brand.forbidden_effects is empty")

    failures.extend(_check_pillars(dna.get("content_pillars")))
    note = dna.get("content_pillars_note") or {}
    if note.get("superseded_mix") and not note.get("reason"):
        failures.append(
            "content_pillars_note records a superseded mix without a reason; "
            "a silent revert to the old quota mix would look like an edit")

    rules = dna.get("non_negotiable") or []
    if len(rules) < 5:
        failures.append(f"non_negotiable has {len(rules)} rules, expected at least 5")

    editorial = dna.get("editorial") or {}
    max_chars = editorial.get("max_chars_per_post")
    if max_chars != 280:
        failures.append(f"editorial.max_chars_per_post is {max_chars!r}, expected 280")
    thread = editorial.get("max_thread_posts")
    if not _is_int(thread) or not 1 <= thread <= 3:
        failures.append(f"editorial.max_thread_posts is {thread!r}, expected 1..3")
    theses = editorial.get("theses_required")
    if not _is_int(theses) or theses < 3:
        failures.append(
            f"editorial.theses_required is {theses!r}, expected at least 3; a "
            "lighter mode declares its lower floor in that mode's own profile")
    red_team = editorial.get("red_team_questions")
    if not _is_int(red_team) or red_team < 3:
        failures.append(
            f"editorial.red_team_questions is {red_team!r}, expected at least 3; "
            "a lighter mode declares its lower floor in that mode's own profile")
    hook = editorial.get("hook_chars")
    if not _is_int(hook) or hook <= 0 or (_is_int(max_chars) and hook > max_chars):
        failures.append(f"editorial.hook_chars is {hook!r} against a {max_chars!r}-char post")

    dimensions = editorial.get("review_dimensions") or []
    if not dimensions:
        failures.append("editorial.review_dimensions is empty")
    ids = [str(dimension.get("id")) for dimension in dimensions]
    if len(ids) != len(set(ids)):
        failures.append("editorial.review_dimensions repeats an id")
    total = 0
    for dimension in dimensions:
        maximum = dimension.get("max")
        if not _is_int(maximum) or maximum <= 0:
            failures.append(
                f"review dimension {dimension.get('id')!r} has max {maximum!r}")
        else:
            total += maximum
    floor = editorial.get("score_floor")
    if total and (not isinstance(floor, (int, float)) or isinstance(floor, bool)
                  or not 0 < floor <= total):
        failures.append(f"editorial.score_floor is {floor!r} against a {total}-point rubric")
    dimension_floor = editorial.get("dimension_floor")
    if not _is_int(dimension_floor) or not 1 <= dimension_floor <= 5:
        failures.append(
            f"editorial.dimension_floor is {dimension_floor!r}, expected 1..5")
    enforced = [str(item) for item in editorial.get("dimension_floor_required") or []]
    if not enforced:
        failures.append("editorial.dimension_floor_required is empty")
    unknown = sorted(set(enforced) - set(ids))
    if unknown:
        failures.append(
            f"editorial.dimension_floor_required names dimensions that do not exist: {unknown}")
    profiles = editorial.get("review_profiles")
    pillar_names = [str(p.get("name")) for p in dna.get("content_pillars") or []
                    if isinstance(p, dict)]
    if not isinstance(profiles, dict) or sorted(profiles) != sorted(pillar_names):
        failures.append("editorial.review_profiles must define exactly all content pillar modes")
    else:
        for mode, profile in profiles.items():
            if not isinstance(profile, dict):
                failures.append(f"editorial.review_profiles.{mode} must be an object")
                continue
            score = profile.get("score_floor")
            if not _is_int(score) or not 1 <= score <= total:
                failures.append(f"editorial.review_profiles.{mode}.score_floor invalid")
            min_dim = profile.get("dimension_floor")
            if not _is_int(min_dim) or not 1 <= min_dim <= 5:
                failures.append(f"editorial.review_profiles.{mode}.dimension_floor invalid")
            dimensions_required = profile.get("dimension_floor_required")
            if not isinstance(dimensions_required, list) or not dimensions_required or (
                set(dimensions_required) - set(ids)):
                failures.append(f"editorial.review_profiles.{mode}.dimension_floor_required invalid")
            for count_field in ("theses_required", "red_team_questions"):
                val = profile.get(count_field)
                if not _is_int(val) or val < 1:
                    failures.append(f"editorial.review_profiles.{mode}.{count_field} invalid")
            if mode in ("workflow_artifact", "source_analysis") and (
                not _is_int(score) or score < 24 or not
                {"novelty", "evidence", "mechanism"}.issubset(
                    set(dimensions_required) if isinstance(dimensions_required, list) else set())):
                failures.append(f"editorial.review_profiles.{mode} weakens technical evidence gates")
            if mode == "general_interest":
                if not {"novelty", "evidence"}.issubset(
                    set(dimensions_required) if isinstance(dimensions_required, list) else set()):
                    failures.append("editorial.review_profiles.general_interest must enforce novelty and evidence")
                if profile.get("p0_labels") != ["ORIGINAL_OBSERVATION", "SOURCE_ANALYSIS"]:
                    failures.append("editorial.review_profiles.general_interest.p0_labels mismatch")

    short_review = editorial.get("short_post_review")
    if short_review is not None:
        if not isinstance(short_review, dict):
            failures.append("editorial.short_post_review must be an object")
        else:
            profiles = editorial.get("review_profiles") or {}
            gi = profiles.get("general_interest") if isinstance(profiles, dict) else None
            gi_score = gi.get("score_floor") if isinstance(gi, dict) else 20
            gi_dim = gi.get("dimension_floor") if isinstance(gi, dict) else 4
            gi_required = (set(gi.get("dimension_floor_required") or ["novelty", "evidence"])
                           if isinstance(gi, dict) else {"novelty", "evidence"})
            min_score = gi_score if _is_int(gi_score) else 20
            min_dim = gi_dim if _is_int(gi_dim) else 4
            for count_field in ("theses_required", "red_team_questions"):
                value = short_review.get(count_field)
                if not _is_int(value) or value < 1:
                    failures.append(f"editorial.short_post_review.{count_field} invalid")
            short_score = short_review.get("score_floor")
            if not _is_int(short_score) or not min_score <= short_score <= total:
                failures.append(
                    "editorial.short_post_review.score_floor must not fall below "
                    f"the general_interest floor ({min_score})")
            short_dim = short_review.get("dimension_floor")
            if not _is_int(short_dim) or not min_dim <= short_dim <= 5:
                failures.append(
                    "editorial.short_post_review.dimension_floor must not fall below "
                    f"the general_interest floor ({min_dim})")
            short_required = short_review.get("dimension_floor_required")
            if (not isinstance(short_required, list) or not short_required
                    or set(short_required) - set(ids)
                    or not gi_required.issubset(set(short_required))):
                failures.append(
                    "editorial.short_post_review.dimension_floor_required must keep "
                    f"{sorted(gi_required)} and use known dimension ids")

    recovery = [str(item) for item in editorial.get("recovery_fields") or []]
    missing_recovery = [field for field in X_RECOVERY_FIELDS if field not in recovery]
    if missing_recovery:
        failures.append(f"editorial.recovery_fields is missing {missing_recovery}")
    if not editorial.get("source_analysis_label"):
        failures.append(
            "editorial.source_analysis_label is empty; a post with no firsthand "
            "artifact would have no honest label")

    prompts = editorial.get("prompts") or {}
    if not isinstance(prompts, dict) or not prompts:
        failures.append(
            "editorial.prompts is empty; a record may then name no prompt at all")
    else:
        for name, path in sorted(prompts.items()):
            candidate = Path(root) / str(path)
            if not candidate.is_file():
                failures.append(
                    f"editorial.prompts[{name!r}] points at {str(path)!r}, which is "
                    "not a file in this tree")

    visual = dna.get("visual") or {}
    width, height = visual.get("width"), visual.get("height")
    for name, value in (("width", width), ("height", height)):
        if not _is_int(value) or value <= 0:
            failures.append(f"visual.{name} is {value!r}")
    if _is_int(width) and _is_int(height) and width > 0 and height > 0:
        if width * 9 != height * 16:
            failures.append(f"visual canvas {width}x{height} is not 16:9")
        if visual.get("target") != f"{width}x{height}":
            failures.append(
                f"visual.target is {visual.get('target')!r}, expected '{width}x{height}'")
        if visual.get("aspect") != "16:9":
            failures.append(f"visual.aspect is {visual.get('aspect')!r}, expected '16:9'")
    formats = [str(item).lower() for item in visual.get("formats") or []]
    if not formats:
        failures.append("visual.formats is empty")
    unsupported = sorted(set(formats) - set(X_FORMATS))
    if unsupported:
        failures.append(f"visual.formats names formats X will not accept: {unsupported}")
    if visual.get("svg_alone") is not False:
        failures.append(
            "visual.svg_alone must be false: an SVG on its own is not uploadable to X")
    if visual.get("post_formats") != ["text", "image"]:
        failures.append("visual.post_formats must be ['text', 'image']")
    default_format = str(visual.get("default_post_format") or "")
    accepted_formats = [str(item).lower() for item in visual.get("post_formats") or []]
    if default_format not in ("text", "image"):
        failures.append("visual.default_post_format must be 'text' or 'image'")
    elif accepted_formats and default_format not in accepted_formats:
        failures.append("visual.default_post_format must be one of visual.post_formats")
    if visual.get("alt_required") is not True:
        failures.append("visual.alt_required must be true for image-format posts")
    image_statuses = [str(item) for item in visual.get("image_status_enum") or []]
    expected_image = sorted(X_IMAGE_STATUS)
    if sorted(image_statuses) != expected_image:
        failures.append(
            f"visual.image_status_enum is {sorted(image_statuses)}, expected {expected_image}")

    publication = dna.get("publication") or {}
    if publication.get("mode") != "MANUAL_ONLY":
        failures.append(
            f"publication.mode is {publication.get('mode')!r}; only MANUAL_ONLY is "
            "implemented, and an API publisher needs a capability spike first")
    if publication.get("requires_status_url") is not True:
        failures.append("publication.requires_status_url must be true")
    if publication.get("api") != "not_implemented":
        failures.append(
            f"publication.api is {publication.get('api')!r}; declaring an implemented "
            "API that does not exist is the fabricate-an-adapter failure")
    handle = publication.get("handle")
    handle_status = publication.get("handle_status")
    if handle in (None, ""):
        if handle_status not in ("UNKNOWN", "UNASSIGNED"):
            failures.append(
                f"publication.handle is unset but handle_status is {handle_status!r}; "
                "an unknown handle is UNKNOWN, not a guess")
    elif not isinstance(handle, str) or not handle.strip():
        failures.append(f"publication.handle is {handle!r}")
    elif handle_status in ("UNKNOWN", "UNASSIGNED"):
        failures.append(
            f"publication.handle is {handle!r} but handle_status is "
            f"{handle_status!r}; a handle must be recorded from a real status URL, "
            "and until then it is unknown")
    statuses = sorted(str(item) for item in publication.get("post_status_enum") or [])
    if statuses != sorted(X_POST_STATUS):
        failures.append(
            f"publication.post_status_enum is {statuses}, expected {sorted(X_POST_STATUS)}")

    evidence = dna.get("evidence") or {}
    ladder = evidence.get("proof_ladder") or {}
    if sorted(ladder) != ["P0", "P1", "P2", "P3"]:
        failures.append(
            f"evidence.proof_ladder declares {sorted(ladder)}, expected P0..P3")
    else:
        for rung, description in ladder.items():
            if not str(description).strip():
                failures.append(f"evidence.proof_ladder.{rung} is empty")
    if not evidence.get("required_evidence_class"):
        failures.append("evidence.required_evidence_class is empty")
    if evidence.get("firsthand_required_for_results") is not True:
        failures.append(
            "evidence.firsthand_required_for_results must be true: a results claim "
            "without a firsthand artifact is a SOURCE_ANALYSIS at best")

    engagement = dna.get("evidence_ladder") or {}
    if len(engagement.get("order") or []) < 4:
        failures.append("evidence_ladder.order has fewer than four rungs")
    if not engagement.get("rule"):
        failures.append("evidence_ladder has no rule")

    cadence = dna.get("cadence") or {}
    max_daily = cadence.get("max_original_posts_per_day")
    if not _is_int(max_daily) or max_daily < 0:
        failures.append(
            f"cadence.max_original_posts_per_day is {max_daily!r}, expected a "
            "non-negative integer (0 is a full pause; a ceiling, never a daily "
            "requirement)")
    window = cadence.get("original_posts_per_week")
    weekly_capacity = max_daily * 7 if _is_int(max_daily) and max_daily >= 0 else 0
    if not (isinstance(window, list) and len(window) == 2
            and all(_is_int(item) and item >= 0 for item in window)
            and window[0] <= window[1] <= weekly_capacity):
        failures.append(
            f"cadence.original_posts_per_week is {window!r}, expected "
            f"[low, high] within 0..{weekly_capacity} based on daily max")
    # One numeric authority: when the experiment block declares a daily range,
    # the cadence ceiling is a projection of it. Refusing the drift keeps the
    # Owner from having to remember two places, and keeps an old 24-style value
    # from quietly surviving beside a new experiment.
    targets = dna.get("experiment_targets")
    experiment_range = ((targets or {}).get("originals_per_day") or {}).get("range") \
        if isinstance(targets, dict) else None
    if (isinstance(experiment_range, list) and len(experiment_range) == 2
            and _is_int(experiment_range[1]) and _is_int(max_daily)
            and max_daily != experiment_range[1]):
        failures.append(
            f"cadence.max_original_posts_per_day ({max_daily}) must equal "
            f"experiment_targets.originals_per_day.range high ({experiment_range[1]}); "
            "experiment_targets is the single numeric authority and cadence mirrors it")
    if not cadence.get("rule"):
        failures.append("cadence has no rule")

    business = dna.get("business") or {}
    if not business.get("source_of_truth"):
        failures.append("business.source_of_truth is missing")
    if not business.get("rule"):
        failures.append("business has no rule")

    acceptance = dna.get("acceptance_metrics") or {}
    if len(acceptance.get("metrics") or []) < 5:
        failures.append("acceptance_metrics.metrics has fewer than five entries")
    if not acceptance.get("first_stage_priority"):
        failures.append("acceptance_metrics.first_stage_priority is missing")

    roles = dna.get("platform_roles") or {}
    for platform in platforms:
        if platform not in roles:
            failures.append(f"platform {platform!r} is active but has no platform role")

    forbidden = dna.get("forbidden") or []
    for item in X_BASELINE_FORBIDDEN:
        if item not in forbidden:
            failures.append(f"forbidden is missing the baseline rule {item!r}")

    route = dna.get("skill_route") or []
    if not route:
        failures.append("skill_route is empty")
    for entry in route:
        for key in ("step", "skill", "script", "why"):
            if not entry.get(key):
                failures.append(f"skill_route entry {entry.get('step')!r} is missing {key!r}")

    failures.extend(check_prompt(dna, palette, Path(root), X_REQUIRED_PROMPT_FIELDS))
    return [f"[{slug}] {failure}" for failure in failures]

ROOT = Path(__file__).resolve().parents[3]


class Refusal(Exception):
    """A named refusal that is the caller's to fix."""

    def __init__(self, code: str, detail: str,
                 issues: Optional[List[Any]] = None) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.issues = issues or []


#: An account slug is a file name under ``config/accounts``, never a path.
_SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def declared_account_slug(project: Path) -> Optional[str]:
    """Read ``account_slug`` from project.yaml.

    The manifest is line-oriented YAML on purpose: this gate needs one scalar
    and must not take a dependency on a parser to read it.
    """
    path = Path(project) / "project.yaml"
    if not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip().startswith("account_slug:"):
            value = line.split(":", 1)[1].strip().strip("'\"")
            return value or None
    return None


def _load_dna(slug: str, root: Path) -> Dict[str, Any]:
    if not _SLUG.fullmatch(slug):
        raise Refusal("ACCOUNT_SLUG_INVALID",
                      f"{slug!r} is not a config/accounts file name")
    path = root / "config" / "accounts" / f"{slug}.json"
    if not path.is_file():
        raise Refusal("ACCOUNT_DNA_MISSING", str(path))
    try:
        dna = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise Refusal("ACCOUNT_DNA_MALFORMED", str(exc)) from None
    if not isinstance(dna, dict) or dna.get("slug", slug) != slug:
        raise Refusal("ACCOUNT_NOT_X", slug)
    return dna


def account_for(project: Path, root: Path = ROOT) -> Dict[str, Any]:
    """The X account this project belongs to, or a refusal."""
    project = Path(project)
    if not project.is_dir():
        raise Refusal("PROJECT_MISSING", f"{project} is not a directory")
    slug = declared_account_slug(project)
    if not slug:
        raise Refusal("ACCOUNT_SLUG_MISSING",
                      f"{project / 'project.yaml'} declares no account_slug")
    return resolve_account(_load_dna(slug, root), root)


def resolve_account(dna: Dict[str, Any], root: Path = ROOT, *, identity_only: bool = False) -> Dict[str, Any]:
    slug = dna.get("slug")
    if dna.get("schema") == X_SCHEMA:
        return dna
    x_cfg = dna.get("x_editorial")
    if dna.get("schema") == "contentops.account-dna/v2" and isinstance(x_cfg, dict) and x_cfg.get("enabled") is True:
        # Only the review rubric, visual targets and originality rules are shared.
        base = {} if identity_only else _load_dna("x-superplay-english", root)
        return {
            **dna, "schema": X_SCHEMA, "source_schema": dna["schema"],
            **{key: x_cfg.get(key, base.get(key)) for key in ("editorial", "visual", "originality")},
            **{key: x_cfg.get(key, dna.get(key)) for key in
               ("default_post_language", "allowed_languages", "content_pillars")},
            "publication": x_cfg.get("publication") or {"handle": None, "handle_status": "UNKNOWN"},
        }
    raise Refusal(
        "ACCOUNT_NOT_X",
        f"{slug} is a {dna.get('schema')!r} account; the X gate owns "
        f"{X_SCHEMA!r}, and a film account has a different gate")
