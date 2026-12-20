"""Build a draft Strategy Content Bundle from an operator-supplied research spec.

Strategy owns the Bundle template and its meaning
(``90-Templates/content-bundle.yaml``). ContentOps consumes an *approved*
Bundle. Between "a topic" and "an approved Bundle" there was no ContentOps step:
a person had to hand-assemble the template and then hand-edit it until
:func:`contentops.content_kernel.bundle.validate_bundle` accepted it. This module
is that missing step.

What it does: it turns a small, explicit spec — a topic, a thesis, one account
treatment, public sources each carrying a stated permission, and the claims the
piece will make — into a record that has the Strategy template's exact shape but
``status: "draft"``. It never approves, never fills a reviewer, and never
publishes. A draft is not consumable: ``validate_bundle`` still refuses it by
default and the handoff still refuses anything that is not ``approved``.

What it deliberately does not do: it does not fetch sources, invent a thesis, or
decide rights. The operator supplies the sources and their permissions; the
builder only refuses a spec that leaves a source unlicensed or a claim unsourced.
"""

from __future__ import annotations

from typing import Any, Dict, List

from contentops.evidence.source_artifact import EVIDENCE_CAPABLE_PERMISSIONS
from contentops.media.rights_gate import LICENCES, SOFTWARE_LICENCES, NONCOMMERCIAL_PREFIXES
from contentops.evidence.claim_ledger import Claim, ClaimLedger
from contentops.evidence.source_artifact import SourceArtifact
from contentops.evidence.text_matching import quote_occurs

from .bundle import (
    ACCOUNT_TREATMENTS,
    BUNDLE_ID,
    CAPABILITIES,
    EVIDENCE_ROLES,
    EXECUTION_PROFILES,
    PRODUCTION_LANES,
    RECORD_TYPE,
    SOURCE_ID,
    validate_bundle,
)

DRAFT_STATUS = "draft"
PROOF_LEVELS = ("direct", "documented", "inferred")
STRATEGY_TEMPLATE_SHA256 = "73fbf748d4cbc6bd2a72b74d95326a1bdd41fa3f"

#: The Strategy template's top-level keys, in order. A draft that omits one is
#: not the template, and a consumer that widened to accept the omission would be
#: accepting a shape the template does not have.
TEMPLATE_KEYS = (
    "schema_version", "record_type", "bundle_id", "created_at", "status",
    "source", "account_treatments", "asset_requirements", "assets",
    "aigc_provenance", "content_experiments", "platform_adapters",
    "execution_pointers", "metric_and_signal_pointers", "invariants",
)

INVARIANTS_TEMPLATE = {
    "production_lane_is_strategy_capacity_routing": True,
    "execution_profile_hint_is_not_child_runtime_contract": True,
    "asset_requirement_precedes_provider_resolution": True,
    "asset_requirement_claim_binding_required_for_direct_evidence": True,
    "downstream_records_should_preserve_bundle_id": True,
    "source_is_not_validated_demand": True,
    "bundle_is_not_published_content": True,
    "generated_media_is_not_direct_evidence": True,
    "platform_adaptation_must_not_change_facts": True,
    "credentials_must_not_cross_repository_boundaries": True,
    "business_source_of_truth": "Xander-Xai/X-SuperPlay-OPC-Blueprint",
    "implementation_source_of_truth": "Xander-Xai/X-SuperPlay-Strategy",
}


class DraftError(ValueError):
    """A research spec cannot become a draft, with a stable reason code."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"[{code}] {detail}")
        self.code = code
        self.detail = detail


def _text(value: Any, where: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise DraftError("DRAFT_FIELD_MISSING", f"{where} must be a non-empty string")
    return text


def _date_token(created_at: str) -> str:
    token = str(created_at or "").strip()[:10].replace("-", "")
    if len(token) != 8 or not token.isdigit():
        raise DraftError("DRAFT_CREATED_AT_INVALID",
                         f"created_at must start with YYYY-MM-DD, got {created_at!r}")
    return token


def _sources(spec: Dict[str, Any]) -> List[Dict[str, str]]:
    raw = spec.get("sources")
    if not isinstance(raw, list) or not raw:
        raise DraftError("DRAFT_SOURCES_REQUIRED",
                         "at least one source with an explicit permission is required")
    sources: List[Dict[str, str]] = []
    for index, item in enumerate(raw):
        where = f"sources[{index}]"
        if not isinstance(item, dict):
            raise DraftError("DRAFT_SOURCE_INVALID", f"{where} must be a mapping")
        ref = _text(item.get("ref"), f"{where}.ref")
        permission = _text(item.get("permission"), f"{where}.permission")
        if permission not in EVIDENCE_CAPABLE_PERMISSIONS:
            raise DraftError("DRAFT_PERMISSION_INVALID",
                             f"{where}.permission={permission!r} cannot support a factual claim")
        if permission == "LICENSED":
            license_id = _text(item.get("license_id"), f"{where}.license_id")
            lowered = license_id.lower()
            if lowered in SOFTWARE_LICENCES or lowered.upper().startswith(NONCOMMERCIAL_PREFIXES) \
                    or license_id not in LICENCES:
                raise DraftError("DRAFT_LICENSE_INVALID",
                                 f"{where}.license_id={license_id!r} is not an accepted media licence")
        proof = str(item.get("proof_level") or "documented").strip()
        if proof not in PROOF_LEVELS:
            raise DraftError("DRAFT_SOURCE_INVALID",
                             f"{where}.proof_level={proof!r} is not one of {list(PROOF_LEVELS)}")
        sources.append({"ref": ref, "permission": permission, "proof_level": proof,
                        "license_id": str(item.get("license_id") or ""),
                        "rights_review": str(item.get("rights_review") or "PENDING")})
    return sources


def _claims(spec: Dict[str, Any], sources: List[Dict[str, str]]) -> List[Dict[str, str]]:
    raw = spec.get("claims")
    if not isinstance(raw, list) or not raw:
        raise DraftError("DRAFT_CLAIMS_REQUIRED", "at least one evidence-backed claim is required")
    source_map = {source["ref"]: source for source in sources}
    claims: List[Dict[str, str]] = []
    ids = set()
    for index, item in enumerate(raw):
        where = f"claims[{index}]"
        if not isinstance(item, dict):
            raise DraftError("DRAFT_CLAIM_INVALID", f"{where} must be a mapping with text and evidence")
        claim_id = _text(item.get("claim_id"), f"{where}.claim_id")
        text = _text(item.get("text"), f"{where}.text")
        source_ref = _text(item.get("source_ref"), f"{where}.source_ref")
        quote = _text(item.get("quote") or item.get("evidence"), f"{where}.quote")
        boundary = _text(item.get("boundary"), f"{where}.boundary")
        source = source_map.get(source_ref)
        if source is None:
            raise DraftError("DRAFT_CLAIM_UNSOURCED", f"{where} cites unknown source {source_ref!r}")
        if source["permission"] not in EVIDENCE_CAPABLE_PERMISSIONS:
            raise DraftError("DRAFT_PERMISSION_INVALID", f"{where} source is not evidence-capable")
        path = source_ref.removeprefix("repo://")
        if path.startswith("/") or ".." in path.replace("\\", "/").split("/"):
            raise DraftError("DRAFT_SOURCE_INVALID", f"{where} source path is unsafe")
        target = Path(__file__).resolve().parents[4] / path
        try:
            resolved = target.resolve(strict=True)
            resolved.relative_to(Path(__file__).resolve().parents[4])
            source_text = resolved.read_text(encoding="utf-8")
        except (OSError, UnicodeError, ValueError):
            raise DraftError("DRAFT_SOURCE_INVALID", f"{where} source is missing or outside repository")
        if not quote_occurs(quote, source_text, resolved.name):
            raise DraftError("DRAFT_CLAIM_EVIDENCE_INVALID", f"{where} quote does not occur in source")
        if claim_id in ids:
            raise DraftError("DRAFT_CLAIM_DUPLICATE", f"claim id {claim_id!r} is repeated")
        ids.add(claim_id)
        claims.append({"claim_id": claim_id, "text": text, "source_ref": source_ref,
                       "quote": quote, "boundary": boundary})
    return claims


def _asset_requirements(spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    raw = spec.get("asset_requirements") or []
    if not isinstance(raw, list):
        raise DraftError("DRAFT_ASSET_REQUIREMENTS_INVALID", "asset_requirements must be a list")
    requirements: List[Dict[str, Any]] = []
    for index, item in enumerate(raw):
        where = f"asset_requirements[{index}]"
        if not isinstance(item, dict):
            raise DraftError("DRAFT_ASSET_REQUIREMENTS_INVALID", f"{where} must be a mapping")
        capability = item.get("capability")
        if capability not in CAPABILITIES:
            raise DraftError("DRAFT_ASSET_REQUIREMENTS_INVALID",
                             f"{where}.capability={capability!r} is not one of {list(CAPABILITIES)}")
        role = item.get("evidence_role")
        if role not in EVIDENCE_ROLES:
            raise DraftError("DRAFT_ASSET_REQUIREMENTS_INVALID",
                             f"{where}.evidence_role={role!r} is not one of {list(EVIDENCE_ROLES)}")
        requirements.append({
            "requirement_id": str(item.get("requirement_id") or f"AR-{index + 1:03d}"),
            "claim_refs": list(item.get("claim_refs") or []),
            "capability": capability,
            "evidence_role": role,
            "required": bool(item.get("required", True)),
            "account_scope": list(item.get("account_scope") or []),
            "platform_scope": list(item.get("platform_scope") or []),
            "acceptance": str(item.get("acceptance") or ""),
            "fallback_capabilities": list(item.get("fallback_capabilities") or []),
        })
    return requirements


def _account_treatments(spec: Dict[str, Any], claim_ids: List[str]) -> Dict[str, Any]:
    account = str(spec.get("account") or "").strip()
    if account not in ACCOUNT_TREATMENTS:
        raise DraftError("DRAFT_ACCOUNT_INVALID",
                         f"account must be one of {list(ACCOUNT_TREATMENTS)}, got {account!r}")
    lane = str(spec.get("production_lane") or "baseline").strip()
    if lane not in PRODUCTION_LANES:
        raise DraftError("DRAFT_LANE_INVALID",
                         f"production_lane={lane!r} is not one of {list(PRODUCTION_LANES)}")
    hint = str(spec.get("execution_profile_hint") or "default").strip()
    if hint not in EXECUTION_PROFILES:
        raise DraftError("DRAFT_PROFILE_INVALID",
                         f"execution_profile_hint={hint!r} is not one of {list(EXECUTION_PROFILES)}")
    return {
        account: {
            "strategy_account": str(spec.get("strategy_account") or "").strip(),
            "role": str(spec.get("role") or ("Explore" if account == "explorer" else "Build")),
            "narrative_angle": str(spec.get("narrative_angle") or "").strip(),
            "key_claims": list(spec.get("key_claims") or claim_ids),
            "cta_intent": str(spec.get("cta_intent") or "").strip(),
            "production_lane": lane,
            "execution_profile_hint": hint,
        }
    }


def _existing_ids(project_dir: Any) -> set:
    if not project_dir:
        return set()
    root = Path(project_dir).resolve()
    if not root.exists():
        return set()
    if root.is_symlink():
        raise DraftError("DRAFT_PROJECT_LINK", "project directory must not be a symlink")
    found = set()
    for path in root.glob("**/*.json"):
        if path.is_symlink():
            continue
        try:
            data = path.read_text(encoding="utf-8")
            if len(data) > 2_000_000:
                continue
            import json
            record = json.loads(data)
        except (OSError, UnicodeError, ValueError):
            continue
        if isinstance(record, dict):
            for key in ("bundle_id", "source_id", "claim_id", "id"):
                value = record.get(key)
                if isinstance(value, str):
                    found.add(value)
            source = record.get("source")
            if isinstance(source, dict) and isinstance(source.get("source_id"), str):
                found.add(source["source_id"])
            for claim in record.get("claims", []):
                if isinstance(claim, dict) and isinstance(claim.get("claim_id"), str):
                    found.add(claim["claim_id"])
    return found


def build_bundle_draft(spec: Dict[str, Any], *, created_at: str) -> Dict[str, Any]:
    """Turn a research spec into a draft Bundle of the Strategy template shape.

    Raises :class:`DraftError` when the spec is incomplete, a source is
    unlicensed, a claim is unsourced, or the assembled record is not structurally
    a Bundle. The result is always ``status: "draft"``.
    """
    if not isinstance(spec, dict):
        raise DraftError("DRAFT_SPEC_INVALID", "the research spec must be a JSON object")
    if str(spec.get("status") or "").strip() not in ("", DRAFT_STATUS):
        raise DraftError("DRAFT_STATUS_FORBIDDEN",
                         "a draft builder may only produce status 'draft'; approval is a human action")

    created_at = str(created_at or "").strip()
    token = _date_token(created_at)
    topic = _text(spec.get("topic"), "topic")
    thesis = _text(spec.get("thesis"), "thesis")

    sources = _sources(spec)
    source_refs = [source["ref"] for source in sources]
    claim_records = _claims(spec, sources)
    claims = [claim["claim_id"] for claim in claim_records]

    bundle_id = str(spec.get("bundle_id") or f"CB-{token}-001").strip()
    if not BUNDLE_ID.match(bundle_id):
        raise DraftError("DRAFT_BUNDLE_ID_INVALID",
                         f"bundle_id must match CB-YYYYMMDD-NNN, got {bundle_id!r}")
    source_id = str(spec.get("source_id") or f"SRC-{token}-001").strip()
    if not SOURCE_ID.match(source_id):
        raise DraftError("DRAFT_SOURCE_ID_INVALID",
                         f"source_id must match SRC-YYYYMMDD-NNN, got {source_id!r}")

    existing_ids = _existing_ids(spec.get("project_dir"))
    if bundle_id in existing_ids or source_id in existing_ids:
        raise DraftError("DRAFT_ID_CONFLICT",
                         f"bundle/source id conflicts with an existing record: {bundle_id}/{source_id}")
    requested_ids = [claim["claim_id"] for claim in claim_records]
    if len(requested_ids) != len(set(requested_ids)):
        raise DraftError("DRAFT_CLAIM_DUPLICATE", "claim ids must be unique")

    document: Dict[str, Any] = {
        "schema_version": 1,
        "record_type": RECORD_TYPE,
        "bundle_id": bundle_id,
        "created_at": created_at,
        "status": DRAFT_STATUS,
        "source": {
            "source_id": source_id,
            "source_refs": source_refs,
            "topic_thesis": thesis,
            "claim_refs": claims,
            "claims": claim_records,
            "permission_refs": [f"{source['ref']}#{source['permission']}"
                                for source in sources],
            "rights_declarations": [
                {"source_ref": source["ref"], "permission": source["permission"],
                 "license_id": source["license_id"],
                 "rights_review": source["rights_review"]}
                for source in sources
            ],
            "proof_level": sources[0]["proof_level"],
        },
        "account_treatments": _account_treatments(spec, claims),
        "asset_requirements": _asset_requirements(spec),
        "assets": {
            "real_evidence_refs": [],
            "reusable_asset_refs": [],
            "generated_asset_refs": [],
            "manual_premium_asset_refs": [],
            "canonical_master_refs": [],
        },
        "aigc_provenance": {
            "required": True,
            "asset_manifest_refs": [],
            "disclosure_review_status": "pending",
        },
        "content_experiments": {"refs": []},
        "platform_adapters": {"refs": list(spec.get("platforms") or [])},
        "execution_pointers": [{
            "platform": None, "repo": None, "production_id": None,
            "production_status": None, "publication_receipt_ref": None,
        }],
        "metric_and_signal_pointers": {
            "metric_snapshot_refs": [], "market_signal_refs": [], "review_refs": [],
        },
        "invariants": dict(INVARIANTS_TEMPLATE),
    }

    if tuple(document) != TEMPLATE_KEYS:  # internal drift guard
        raise DraftError("DRAFT_TEMPLATE_DRIFT",
                         f"built keys {tuple(document)} do not match the template {TEMPLATE_KEYS}")
    if document["status"] != DRAFT_STATUS:  # paranoia: never emit an approval
        raise DraftError("DRAFT_STATUS_FORBIDDEN", "a draft builder must emit status 'draft'")

    failures = validate_bundle(document, require_approved=False)
    if failures:
        raise DraftError("DRAFT_INVALID", "; ".join(failures))
    return document


def _bullet(items: List[str]) -> str:
    return "\n".join(f"- {item}" for item in items) if items else "- (none)"


def draft_review_markdown(bundle: Dict[str, Any], *, topic: str) -> str:
    """A human-readable packet that presents the whole draft for review."""
    if bundle.get("status") != DRAFT_STATUS:
        raise DraftError("DRAFT_STATUS_FORBIDDEN", "only a draft can be presented for review")
    source = bundle.get("source") or {}
    treatments = bundle.get("account_treatments") or {}
    lines: List[str] = [
        f"# Bundle draft review — {bundle.get('bundle_id')}",
        "",
        "**Status: draft — NOT approved, NOT consumable.** "
        "This packet exists so a person can approve it; this tool never does.",
        "",
        "## Topic",
        "",
        topic if topic else "_(not recorded)_",
        "",
        "## Thesis",
        "",
        str(source.get("topic_thesis") or "_(none)_"),
        "",
        f"## Source id / claim ids",
        "",
        f"- source_id: `{source.get('source_id')}`",
        f"- claims: {', '.join(source.get('claim_refs') or []) or '(none)'}",
        "",
        "## Sources (a permission is stated for each)",
        "",
        _bullet(list(source.get("permission_refs") or [])),
        "",
        "## Account treatments",
        "",
    ]
    for name, treatment in treatments.items():
        lines.append(f"- **{name}** — role {treatment.get('role')}, lane "
                     f"{treatment.get('production_lane')}, hint "
                     f"{treatment.get('execution_profile_hint')}")
        if treatment.get("narrative_angle"):
            lines.append(f"  - angle: {treatment['narrative_angle']}")
    requirements = bundle.get("asset_requirements") or []
    lines += ["", "## Asset requirements", ""]
    if requirements:
        for req in requirements:
            lines.append(f"- {req.get('requirement_id')}: {req.get('capability')} / "
                         f"{req.get('evidence_role')} (claims: "
                         f"{', '.join(req.get('claim_refs') or []) or 'none'})")
    else:
        lines.append("- (none)")
    lines += [
        "",
        "## To approve (a human action — this tool will not do it)",
        "",
        "1. Read the full content above and open every cited source.",
        "2. Only if it is truthful and rights-clear, change `status` to `approved` "
        "and record who approved it and when in the Strategy review record.",
        "3. Approving a Bundle publishes nothing; production stays behind the "
        "handoff, copy-review and delivery gates.",
        "",
        "A handoff and the Studio both refuse this record until it is approved.",
        "",
    ]
    return "\n".join(lines)
