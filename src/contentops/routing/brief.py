"""Turn a chosen topic into the brief package the pipeline reads.

Why this exists
---------------
Two routes produce a topic, and the pipeline downstream must not care which.
So the convergence happens here, once, and everything after this point reads
one shape.

The package has three documents, and two of them are the repository's
existing contracts rather than new dialects:

``intent``
    The unified input contract, ``contentops.content-intent/v1``. This is the
    object the pipeline consumes. It carries the account, the profile version
    it was built against, the topic, the evidence and approval status, and a
    ``route_context`` block whose keys are identical in both routes.

``candidate``
    The topic candidate, in the repository's own
    ``contentops.content-candidate/v1`` shape. Its scores are derived from
    the account-weighted components, so the document that a person reviews is
    the document the ranker produced. It is validated with the existing
    validator, so a brief that would not survive that contract is refused
    before it is written.

``forecast``
    The evidence feasibility forecast, in the existing
    ``contentops.evidence-feasibility/v1`` shape: which captures the topic
    needs, who produces them, whether they are available, and what to do if
    they are not.

What a brief does not say
-------------------------
It does not say the topic is true, that the evidence exists, or that the
video is good. The forecast says the evidence *path* is declared; the copy
review, downstream and unchanged, still decides whether the copy may be
rendered.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from ..routing.models import ContentIntent, digest
from .account_profile import AccountProfile
from ..hotspots.adapters import RawItem
from ..hotspots.ranking import score_item

#: The brief package's own schema.
BRIEF_SCHEMA = "contentops.content-brief/v1"

#: The directory the package occupies inside a project or a run.
BRIEF_DIR = "00_brief"

#: The filename the package occupies.
BRIEF_FILE = "brief.json"

#: Which of the seven ranking components feeds which topic-contract score.
#: The mapping is one-to-one where it can be and stated where it cannot be, so
#: a reviewer comparing the two documents can follow it.
NEED_SCORE_SOURCES: Dict[str, str] = {
    "problem_frequency": "audience_value",
    "problem_severity": "originality_potential",
    "decision_value": "evidence_availability",
    "information_gap": "profile_relevance",
    "existing_solution_quality": "cross_source_signal",
    "audience_relevance": "audience_value",
}

VALUE_SCORE_SOURCES: Dict[str, str] = {
    "demand": "audience_value",
    "audience_relevance": "audience_value",
    "problem_severity": "profile_relevance",
    "trust_evidence_strength": "evidence_availability",
    "business_fit": "originality_potential",
    "production_cost": "freshness",
}

CATEGORY_LABELS: Dict[str, str] = {
    "open_source_project": "开源项目",
    "ai_tool": "AI 工具",
    "ai_model": "AI 模型",
    "engineering_technique": "工程技巧",
    "industry_news": "行业动态",
    "business_opportunity": "商业机会",
    "hardware": "AI 硬件",
    "community_discussion": "社区讨论",
    "unclassified": "未分类",
}


def _to_band(value: float) -> int:
    """A 0-10 component as the topic contract's 1-5 band."""
    try:
        scaled = float(value)
    except (TypeError, ValueError):
        return 1
    band = 1 + round(max(0.0, min(10.0, scaled)) / 10.0 * 4)
    return max(1, min(5, band))


def candidate_document(candidate_id: str, *, title: str, thesis: str,
                       audience_segment: str, decision: str,
                       positioning_alignment: str, trust_level: str,
                       components: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """A topic candidate in the repository's existing contract shape."""
    def band(source: str) -> int:
        return _to_band((components.get(source) or {}).get("value", 0.0))

    return {
        "schema": "contentops.content-candidate/v1",
        "candidate_id": candidate_id,
        "title": title,
        "thesis": thesis,
        "audience_segment": audience_segment,
        "decision": decision,
        "positioning_alignment": positioning_alignment,
        "trust_level": trust_level,
        "need_scores": {key: band(source) for key, source in NEED_SCORE_SOURCES.items()},
        "value_scores": {key: band(source) for key, source in VALUE_SCORE_SOURCES.items()},
    }


def forecast_document(*, topic_id: str, profile: AccountProfile,
                      verification_status: str, has_primary_source: bool,
                      assessment_basis: str) -> Dict[str, Any]:
    """The evidence feasibility forecast for a topic.

    The forecast is written before production, which is its whole purpose: it
    says what evidence the topic will need and what happens when it cannot be
    got. A required capture that has not happened yet is recorded as not
    available, with a declared failure plan — that is what makes the verdict
    ``DEGRADED`` rather than ``FEASIBLE``, and it is the honest answer at this
    point in the pipeline.
    """
    evidence: List[Dict[str, Any]] = []
    evidence_led = profile.evidence_mode == "EVIDENCE_LED"
    recording_allowed = profile.manual_recording == "ALLOWED_CROPPED"

    if verification_status == "primary_artifact" and has_primary_source:
        evidence.append({
            "kind": "authoritative_source",
            "required": True,
            "owner": "automated",
            "available": True,
        })
    else:
        evidence.append({
            "kind": "authoritative_source",
            "required": True,
            "owner": "human",
            "available": False,
        })

    if evidence_led and recording_allowed:
        evidence.append({
            "kind": "screen_recording",
            "required": True,
            "owner": "human",
            "available": False,
        })
        evidence.append({
            "kind": "terminal_capture",
            "required": False,
            "owner": "human",
            "available": False,
        })
    elif not evidence_led:
        evidence.append({
            "kind": "real_document",
            "required": False,
            "owner": "human",
            "available": False,
        })

    failure_plan = "degrade_and_declare" if recording_allowed else "change_claim"
    document: Dict[str, Any] = {
        "schema": "contentops.evidence-feasibility/v1",
        "topic_id": topic_id,
        "assessment_basis": assessment_basis,
        "evidence": evidence,
        "failure_plan": failure_plan,
    }
    if failure_plan == "degrade_and_declare":
        document["degrade_note"] = (
            "The account's evidence mode needs a recording this topic has not "
            "produced yet. The cut may proceed only with the recording actually "
            "captured, or with the affected claims narrowed and declared in the "
            "script. A generated illustration may not stand in for the capture.")
    return document


def alignment_for(profile: AccountProfile, text: str) -> Dict[str, Any]:
    """How a piece of text sits against the account's declared positioning.

    ``ALIGNED`` — the text names the account's own terms.
    ``ADJACENT`` — it names a related term but not a declared one.
    ``OFF_POSITIONING`` — it names an excluded term, or nothing the account
    covers. This is a *review* state, never an automatic rejection: the
    account owner may know a reason the declaration does not.
    """
    lowered = text.casefold()
    positive = [keyword.term for keyword in profile.keywords_positive
                if keyword.term.casefold() in lowered]
    negative = [keyword.term for keyword in profile.keywords_negative
                if keyword.term.casefold() in lowered]
    pillars = [name for name in profile.pillar_names() if name.casefold() in lowered]
    include_text = " ".join(profile.topics_include).casefold()

    if negative:
        return {
            "alignment": "OFF_POSITIONING",
            "reason": "EXCLUDED_TERM",
            "detail": f"the topic names the account's excluded term(s): "
                      f"{', '.join(negative)}",
            "matched_terms": positive,
            "matched_excluded": negative,
            "matched_pillars": pillars,
        }
    if positive:
        return {
            "alignment": "ALIGNED",
            "reason": "MATCHED_ACCOUNT_TERM",
            "detail": f"the topic names {len(positive)} of the account's declared "
                      f"terms: {', '.join(positive[:4])}",
            "matched_terms": positive,
            "matched_excluded": [],
            "matched_pillars": pillars,
        }
    if include_text and any(token and token in lowered for token in _scope_tokens(profile)):
        return {
            "alignment": "ADJACENT",
            "reason": "PILLAR_SCOPE_TERM",
            "detail": "the topic names a term from the account's pillar scopes "
                      "without naming a declared keyword",
            "matched_terms": [],
            "matched_excluded": [],
            "matched_pillars": pillars,
        }
    return {
        "alignment": "OFF_POSITIONING",
        "reason": "NO_ACCOUNT_TERM",
        "detail": "the topic names none of the account's declared terms or pillar "
                  "scopes; it may still be on-strategy, but the account's own "
                  "declaration does not say so",
        "matched_terms": [],
        "matched_excluded": [],
        "matched_pillars": pillars,
    }


def _scope_tokens(profile: AccountProfile) -> List[str]:
    """Meaningful tokens from the account's pillar scopes."""
    tokens: List[str] = []
    for pillar in profile.content_pillars:
        scope = str(pillar.get("scope") or "")
        for part in scope.replace("/", " ").replace("，", " ").split():
            cleaned = part.strip()
            if len(cleaned) >= 2:
                tokens.append(cleaned)
    return tokens


def topic_components(profile: AccountProfile, *, topic: str, snippet: str = "",
                      url: str = "", published_at: Optional[str] = None,
                      distinct_sources: int = 1, prior_appearances: int = 0
                      ) -> Dict[str, Any]:
    """The seven components for a topic, whichever route produced it.

    A user-specified topic is scored the same way a hot-list candidate is, so
    the two briefs are comparable and the same downstream validators accept
    both. The only difference is freshness: a topic the user chose has no
    publication time, so recency is not scored against it rather than being
    scored as zero.
    """
    item = RawItem(source_id="user-topic", title=topic, url=url,
                   published_at=published_at, snippet=snippet)
    scored = score_item(item, profile, distinct_sources=distinct_sources,
                        prior_appearances=prior_appearances, window_hours=0.0)
    components = scored["components"]
    components["freshness"] = {
        "value": 5.0,
        "why": "a user-specified topic carries no publication time, so recency is "
               "not scored against it",
    }
    return scored


def build_brief_package(*, intent: ContentIntent, profile: AccountProfile,
                        candidate: Dict[str, Any],
                        forecast: Dict[str, Any],
                        extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The package written to disk and handed to the pipeline."""
    from ..workflow.human_forecast import forecast_verdict
    document = {
        "schema": BRIEF_SCHEMA,
        "intent": intent.to_dict(),
        "candidate": candidate,
        "forecast": forecast,
        "forecast_verdict": forecast_verdict(forecast),
        "profile": profile.summary(),
        "route": intent.route_context.to_dict(),
        "created_at": intent.created_at,
    }
    if extra:
        document.update(extra)
    document["brief_id"] = "BRIEF-" + digest(document)[:16].upper()
    return document


def content_digest(package: Dict[str, Any]) -> str:
    """A digest of what a reviewer actually approved.

    It covers the topic, the candidate, the forecast and the profile version —
    the parts a person reads to decide — and deliberately not the approval
    bookkeeping, so recording an approval does not change the thing approved.
    A later edit to any of those parts changes the digest, which is how an
    approval stops applying to content it was not given for.
    """
    intent = package.get("intent") or {}
    context = intent.get("route_context") or {}
    return digest({
        "topic": intent.get("topic"),
        "route_mode": intent.get("route_mode"),
        "profile_version": intent.get("account_profile_version"),
        "candidate_id": context.get("candidate_id"),
        "topic_origin": context.get("topic_origin"),
        "candidate": package.get("candidate"),
        "forecast": package.get("forecast"),
        "source_scope": package.get("source_scope"),
        "selected_research_source": package.get("selected_research_source"),
        "source_pack_sha256": package.get("source_pack_sha256"),
    })


def record_approval(package: Dict[str, Any], intent: ContentIntent) -> Dict[str, Any]:
    """The same brief, with the approval it received written into it.

    The brief is what the pipeline reads, so it has to say what happened to
    it. A brief frozen at ``pending`` while the run moved to
    ``APPROVED_FOR_PRODUCTION`` would tell a producer to stop — correctly, but
    about a decision that had already been made. The content is unchanged
    apart from the intent, so the id is recomputed over the new document.
    """
    updated = dict(package)
    updated["intent"] = intent.to_dict()
    updated.pop("brief_id", None)
    updated["brief_id"] = "BRIEF-" + digest(updated)[:16].upper()
    return updated


def write_brief_package(directory: Path, package: Dict[str, Any]) -> Path:
    """Write the package, creating its directory. Returns the file written."""
    directory = Path(directory)
    target = directory / BRIEF_DIR
    target.mkdir(parents=True, exist_ok=True)
    path = target / BRIEF_FILE
    path.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return path


def read_brief_package(path: Path) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate_brief_package(package: Any) -> List[str]:
    """The failures that would make this brief unusable downstream."""
    from ..routing.models import validate_intent
    from ..workflow.human_forecast import validate_forecast
    from ..workflow.topics import validate_candidate

    if not isinstance(package, dict):
        return ["a brief package must be a JSON object"]
    if package.get("schema") != BRIEF_SCHEMA:
        return [f"brief package schema must be {BRIEF_SCHEMA!r}"]
    failures: List[str] = []
    failures.extend(f"intent: {message}" for message in validate_intent(package.get("intent")))
    failures.extend(f"candidate: {message}" for message in validate_candidate(package.get("candidate")))
    failures.extend(f"forecast: {message}" for message in validate_forecast(package.get("forecast")))
    return failures


def validate_brief_materials(
    brief_doc: Any,
    *,
    project: Optional[Path] = None,
    verify_asset_paths: bool = False,
) -> Dict[str, Any]:
    """Validate mandatory raw-material contract fields on `brief.json`.

    Required fields:
    - `core_thesis`: 1 concise, counter-intuitive / concrete conclusion (>= 6 chars)
    - `real_evidence`: >= 2 real data points, pitfall logs, metrics, or code snippets
    - `local_assets`: >= 1 real local screenshot / screen recording / chart paths
    - `target_pain`: concrete target audience pain point (>= 4 chars)
    """
    if not isinstance(brief_doc, dict):
        return {
            "ok": False,
            "missing": ["core_thesis", "real_evidence", "local_assets", "target_pain"],
            "problems": ["brief.json must be a JSON object"],
        }

    problems: List[str] = []
    missing: List[str] = []

    thesis = str(brief_doc.get("core_thesis") or "").strip()
    if len(thesis) < 6:
        missing.append("core_thesis")
        problems.append("missing or too short `core_thesis` (need 1 concrete/counter-intuitive conclusion >= 6 chars)")

    pain = str(brief_doc.get("target_pain") or "").strip()
    if len(pain) < 4:
        missing.append("target_pain")
        problems.append("missing or too short `target_pain` (need concrete audience pain point)")

    raw_evidence = brief_doc.get("real_evidence")
    valid_evidence: List[Any] = []
    if isinstance(raw_evidence, list):
        for item in raw_evidence:
            if isinstance(item, str) and len(item.strip()) >= 4:
                valid_evidence.append(item.strip())
            elif isinstance(item, dict):
                body = str(
                    item.get("summary")
                    or item.get("metric")
                    or item.get("quote")
                    or item.get("code")
                    or item.get("detail")
                    or item.get("value")
                    or ""
                ).strip()
                if len(body) >= 4:
                    valid_evidence.append(item)
    if len(valid_evidence) < 2:
        missing.append("real_evidence")
        problems.append(
            f"`real_evidence` requires >= 2 real metrics/pitfall logs/code snippets (got {len(valid_evidence)})"
        )

    raw_assets = brief_doc.get("local_assets")
    valid_assets: List[str] = []
    if isinstance(raw_assets, list):
        for item in raw_assets:
            path_str = ""
            if isinstance(item, str):
                path_str = item.strip()
            elif isinstance(item, dict):
                path_str = str(item.get("path") or item.get("file") or item.get("repo_path") or "").strip()
            if not path_str:
                continue
            if verify_asset_paths and project is not None:
                cand = Path(path_str)
                if not cand.is_absolute():
                    cand_proj = (project / path_str).resolve()
                    cand_root = (Path(__file__).resolve().parents[3] / path_str).resolve()
                    if not cand_proj.is_file() and not cand_root.is_file():
                        problems.append(f"local_assets path not found on disk: {path_str}")
                        continue
                elif not cand.is_file():
                    problems.append(f"local_assets path not found on disk: {path_str}")
                    continue
            valid_assets.append(path_str)
    if not valid_assets:
        missing.append("local_assets")
        problems.append("`local_assets` requires >= 1 real screenshot/recording/chart path")

    for opt_key in ("reference_video", "style_preset", "template_pack"):
        opt_val = brief_doc.get(opt_key)
        if opt_val is not None and not isinstance(opt_val, str):
            problems.append(f"`{opt_key}` in brief.json must be a string")
        elif isinstance(opt_val, str) and opt_val.strip():
            if opt_key == "template_pack" and not re.fullmatch(r"^[a-z0-9][a-z0-9_-]{0,63}$", opt_val.strip()):
                problems.append(f"`template_pack` {opt_val!r} is not a valid pack identifier")
            elif opt_key == "style_preset" and ".." in Path(opt_val.strip()).parts:
                problems.append(f"`style_preset` {opt_val!r} may not traverse parent directories")

    return {
        "ok": len(problems) == 0,
        "missing": missing,
        "problems": problems,
        "summary": {
            "core_thesis_chars": len(thesis),
            "real_evidence_count": len(valid_evidence),
            "local_assets_count": len(valid_assets),
            "target_pain_chars": len(pain),
        },
    }


def _read_brief_override_doc(project: Path, explicit_brief: Optional[Path] = None) -> tuple[Optional[Path], Dict[str, Any]]:
    candidates: List[Path] = []
    if explicit_brief is not None:
        candidates.append(Path(explicit_brief))
    candidates.extend([
        project / BRIEF_DIR / BRIEF_FILE,
        project / BRIEF_FILE,
    ])
    for cand in candidates:
        if cand.is_file():
            try:
                loaded = json.loads(cand.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    return cand, loaded
            except (OSError, ValueError):
                pass
    return (explicit_brief if explicit_brief is not None else None), {}


def _resolve_repo_or_project_path(raw: str, *, project: Path, root: Path) -> Path:
    cand = Path(raw)
    if cand.is_absolute():
        return cand
    proj_cand = (project / cand).resolve()
    if proj_cand.is_file():
        return proj_cand
    return (root / cand).resolve()


def _to_logical_or_posix(path: Path, *, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def resolve_reference_routing(
    project: Path,
    *,
    account_slug: Optional[str] = None,
    account_dna: Optional[Mapping[str, Any]] = None,
    intent: Optional[Mapping[str, Any]] = None,
    project_config: Optional[Mapping[str, Any]] = None,
    brief_path: Optional[Path] = None,
    cli_reference_video: Optional[str] = None,
    cli_style_preset: Optional[str] = None,
    cli_template_pack: Optional[str] = None,
    root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Resolve reference_video, style_preset, and template_pack with strict precedence:
    CLI explicit flag > project brief.json override > (intent/project_yaml) > account DNA reference_profile.
    """
    repo_root = Path(root or Path(__file__).resolve().parents[3]).resolve()
    project = Path(project).resolve()

    slug = str(
        account_slug
        or (intent or {}).get("account_slug")
        or (project_config or {}).get("account_slug")
        or ""
    ).strip()

    dna: Dict[str, Any] = dict(account_dna or {})
    if not dna and slug:
        dna_path = repo_root / "config" / "accounts" / f"{slug}.json"
        if dna_path.is_file():
            try:
                dna = json.loads(dna_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                dna = {}

    ref_profile = dict(dna.get("reference_profile") or {})
    resolved_brief_path, brief_doc = _read_brief_override_doc(project, explicit_brief=brief_path)
    brief_overrides = dict(brief_doc.get("overrides") or {}) if isinstance(brief_doc.get("overrides"), dict) else {}

    def _pick(
        *,
        cli_val: Optional[str],
        brief_key: str,
        intent_key: str,
        dna_val: Optional[str],
    ) -> Dict[str, Any]:
        c = str(cli_val or "").strip()
        b = str(brief_doc.get(brief_key) or brief_overrides.get(brief_key) or "").strip()
        i = str((intent or {}).get(intent_key) or (project_config or {}).get(intent_key) or "").strip()
        d = str(dna_val or "").strip()
        if c:
            effective, tier = c, "cli"
        elif b:
            effective, tier = b, "brief"
        elif i:
            effective, tier = i, "intent"
        elif d:
            effective, tier = d, "account_dna"
        else:
            effective, tier = "", "none"
        return {
            "cli": c or None,
            "brief": b or None,
            "intent": i or None,
            "account_dna": d or None,
            "effective": effective or None,
            "tier": tier,
        }

    default_packs = [
        str(p).strip()
        for p in (ref_profile.get("default_template_packs") or [])
        if str(p).strip()
    ]
    ref_trace = _pick(
        cli_val=cli_reference_video,
        brief_key="reference_video",
        intent_key="reference_video",
        dna_val=ref_profile.get("reference_dir"),
    )
    preset_trace = _pick(
        cli_val=cli_style_preset,
        brief_key="style_preset",
        intent_key="style_preset",
        dna_val=ref_profile.get("default_style_preset"),
    )
    pack_trace = _pick(
        cli_val=cli_template_pack,
        brief_key="template_pack",
        intent_key="template_pack",
        dna_val=(default_packs[0] if default_packs else None),
    )

    style_preset_path: Optional[Path] = None
    style_preset_logical: Optional[str] = None
    if preset_trace["effective"]:
        from ..media.style_preset import StylePresetError, load_style_preset

        cand = _resolve_repo_or_project_path(preset_trace["effective"], project=project, root=repo_root)
        try:
            load_style_preset(cand)
        except StylePresetError as exc:
            raise ValueError(f"STYLE_PRESET_INVALID: {exc}") from None
        style_preset_path = cand
        style_preset_logical = _to_logical_or_posix(cand, root=repo_root)

    effective_pack: Optional[str] = pack_trace["effective"]
    pack_dir: Optional[Path] = None
    if effective_pack:
        if not re.fullmatch(r"^[a-z0-9][a-z0-9_-]{0,63}$", effective_pack):
            raise ValueError(f"TEMPLATE_PACK_INVALID: invalid pack_id {effective_pack!r}")
        pack_dir = repo_root / "templates" / "video" / "packs" / effective_pack
        if not (pack_dir / "pack.json").is_file() or not (pack_dir / "pack_manifest.json").is_file():
            raise ValueError(
                f"TEMPLATE_PACK_MISSING: pack {effective_pack!r} missing pack.json/pack_manifest.json under {pack_dir}"
            )

    return {
        "account_slug": slug or None,
        "brief_path": _to_logical_or_posix(resolved_brief_path, root=repo_root) if resolved_brief_path else None,
        "reference_source": ref_trace["effective"],
        "reference_source_tier": ref_trace["tier"],
        "style_preset": style_preset_logical,
        "style_preset_path": style_preset_path,
        "style_preset_tier": preset_trace["tier"],
        "template_pack": effective_pack,
        "template_pack_dir": _to_logical_or_posix(pack_dir, root=repo_root) if pack_dir else None,
        "template_pack_tier": pack_trace["tier"],
        "default_template_packs": default_packs,
        "override_hierarchy": "cli > brief.json > account_dna.reference_profile",
        "override_tiers": {
            "reference_video": ref_trace["tier"],
            "style_preset": preset_trace["tier"],
            "template_pack": pack_trace["tier"],
        },
        "resolution_trace": {
            "reference_video": ref_trace,
            "style_preset": preset_trace,
            "template_pack": pack_trace,
        },
    }
