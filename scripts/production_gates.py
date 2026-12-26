#!/usr/bin/env python3
"""One preflight contract for every content production run.

The repository already implements account DNA, copy review, evidence links,
MiniMax voice clone, H3 bookends and Huashu motion. All of them are *conditional*:
they fire only when ``project.yaml`` names ``account_slug`` and the operator
remembers to pass the right flags. A run that skips those steps still produces
media, silently degraded. This module turns the conditions into a fail-closed
contract:

    answer  -> receipts/production-intent.json (+ idempotent project.yaml blocks)
    check   -> eight VIDEO / six GRAPHIC_TEXT gates, all must pass
    run     -> check, then delegate to the existing produce_video.produce()

It calls no provider, starts no host, spends no quota and publishes nothing.
A green check is not a production approval: the receipt keeps
``production_ready: false`` / ``publish_authorized: false``.

Usage:
    python scripts/make_content.py answer --project projects/my-video \
        --account explorer --asset-policy supplement \
        --avatar-intro no --avatar-outro no \
        --narration minimax-clone --motion huashu-art-motion --confirm
    python scripts/make_content.py check --project projects/my-video
    python scripts/make_content.py run --project projects/my-video --mode STRICT
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

SCHEMA = "contentops.production-intent/v1"
CHECK_SCHEMA = "contentops.production-gate-check/v1"
INTENT_FILE = Path("receipts") / "production-intent.json"
BACKUP_FILE = Path("receipts") / "project-yaml-before-preflight.yaml"

# Bundle account_treatments use role names; account DNA uses slugs. The two
# vocabularies were never mapped, which is why a handoff could name "thinktank"
# and still leave account_slug unset downstream.
ACCOUNT_ALIASES = {
    "explorer": "x-superplay-1024",
    "thinktank": "x-superplay-future-intelligence",
}

GATES = (
    "account",
    "copy_review",
    "evidence_links",
    "asset_sufficiency",
    "avatar_bookends",
    "style_audio",
    "runtime_readiness",
    "precopy_research",
)

ASSET_POLICIES = ("supplement", "local-free", "minimax-authorized")
BGM_POLICIES = ("none", "local-asset")
NARRATION_CHOICES = ("minimax-clone", "sapi", "existing")
MOTION_CHOICES = ("huashu-art-motion", "huashu-motion", "hyperframes", "none")
YES_NO = ("yes", "no")


class GateError(RuntimeError):
    """A production gate refused the run; nothing was produced."""

    def __init__(self, code: str, detail: str, report: Optional[Dict[str, Any]] = None):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.report = report


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def resolve_account(value: str, root: Path = ROOT) -> str:
    """Resolve a Bundle role name or a DNA slug into a verified DNA slug."""
    if not value or not isinstance(value, str):
        raise GateError("ACCOUNT_REQUIRED", "no account was named for this run")
    slug = ACCOUNT_ALIASES.get(value.strip(), value.strip())
    from contentops.accounts import load_named_account, account_kind, VIDEO
    try:
        payload = load_named_account(root, slug)
    except (OSError, ValueError, TypeError):
        raise GateError("ACCOUNT_DNA_MISSING", "no matching trusted account DNA") from None
    if account_kind(payload) != VIDEO:
        raise GateError("ACCOUNT_DNA_MALFORMED", "account has no VIDEO DNA profile")
    return slug


def _yaml_top_level(text: str, key: str) -> Optional[str]:
    match = re.search(rf"^{re.escape(key)}\s*:\s*(\S.*)?$", text, re.MULTILINE)
    return match.group(1).strip() if match and match.group(1) else (match.group(0) if match else None)


def _project_yaml_value(project: Path, key: str) -> Optional[str]:
    from contentops.accounts import read_project_config
    try:
        value = read_project_config(project).get(key)
    except (OSError, ValueError, TypeError, RuntimeError):
        raise GateError("PROJECT_CONFIG_INVALID", "project.yaml is unreadable, linked or ambiguous") from None
    if value is not None and not isinstance(value, str):
        raise GateError("PROJECT_CONFIG_INVALID", f"{key} must be an explicit string")
    return value


#: Tokens that explicitly disable motion. Shared by the gate and M5.
MOTION_DISABLED = frozenset({"none", "off", "disabled", "static"})


def _project_motion_backend(project: Path) -> Optional[str]:
    """The motion backend written in project.yaml, or None when unset."""
    try:
        import yaml

        data = yaml.safe_load((project / "project.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return None
    motion = data.get("motion") if isinstance(data, dict) else None
    if isinstance(motion, str):
        return motion.strip() or None
    if isinstance(motion, dict):
        return str(motion.get("backend") or "").strip() or None
    return None


def _account_motion_backend(slug: Optional[str], root: Path = ROOT) -> Optional[str]:
    if not slug:
        return None
    payload = _read_json(root / "config" / "accounts" / f"{slug}.json") or {}
    visual = payload.get("visual") if isinstance(payload, dict) else None
    motion = visual.get("motion") if isinstance(visual, dict) else None
    profile = motion.get("motion_profile") if isinstance(motion, dict) else None
    if isinstance(profile, dict):
        return str(profile.get("backend") or "").strip() or None
    return None


def _effective_motion_backend(project: Path, intent: Dict[str, Any],
                              root: Path = ROOT) -> Optional[str]:
    """The backend the run will actually use, resolving explicit none first.

    project.yaml is the materialised form of the signed intent; either saying
    ``none`` disables motion. Otherwise an explicit project backend wins, then
    account DNA, then the intent. This is what preflight must inspect.
    """
    project_backend = _project_motion_backend(project)
    if project_backend and project_backend.lower() in MOTION_DISABLED:
        return "none"
    intent_backend = str(intent.get("motion_backend") or "").strip().lower()
    if intent_backend in MOTION_DISABLED:
        return "none"
    if project_backend:
        return project_backend
    dna_backend = _account_motion_backend(intent.get("account_slug"), root)
    if dna_backend:
        return dna_backend
    return intent_backend or None


def apply_project_config(project: Path, intent: Dict[str, Any]) -> Dict[str, Any]:
    """Idempotently write the blocks that silently default to degraded paths.

    ``account_slug`` is the load-bearing one: m5_production._resolve_narration_defaults,
    _load_digital_presenter_profile and stage_motion all read account DNA through it.
    Without it the run silently uses Windows SAPI, no avatar and NOT_CONFIGURED motion.
    ``media_use`` is deliberately NOT written here: enabling it requires reviewed
    rights sidecars, and inventing one would fail the real rights gate.
    """
    path = project / "project.yaml"
    if path.is_file():
        original = path.read_text(encoding="utf-8")
    else:
        # A GRAPHIC_TEXT project may have no project.yaml at all; create the
        # minimum so the same account contract applies to both lines.
        original = f"id: {project.name}\ntitle: {project.name}\nstatus: initialized\n"
        path.write_text(original, encoding="utf-8")
    additions: List[str] = []
    slug = intent["account_slug"]

    current = _project_yaml_value(project, "account_slug")
    if current and current != slug:
        raise GateError("ACCOUNT_CONFLICT",
                        f"project.yaml already names {current!r}, intent names {slug!r}")
    if not current:
        additions.append(f"account_slug: {slug}")

    motion = str(intent.get("motion_backend") or "none").strip()
    if motion != "none":
        dna_backend = _account_motion_backend(intent.get("account_slug"))
        if dna_backend:
            from contentops.media.animation_backend import (
                HUASHU_BACKENDS,
                normalize_backend,
            )

            requested = normalize_backend(motion)
            declared = normalize_backend(dna_backend)
            if (requested in HUASHU_BACKENDS and declared in HUASHU_BACKENDS
                    and requested != declared):
                raise GateError(
                    "MOTION_DNA_CONFLICT",
                    f"intent motion backend {motion!r} does not match account DNA "
                    f"{dna_backend!r}; account DNA is the authority")
    if not re.search(r"^motion\s*:", original, re.MULTILINE):
        # Persist the decision even when it is "none"; otherwise M5 would fall
        # back to account DNA and silently re-enable motion.
        additions.append(f"motion:\n  backend: {motion}")

    if not additions:
        return {"changed": False, "added": [], "backup": None}

    backup = project / BACKUP_FILE
    backup.parent.mkdir(parents=True, exist_ok=True)
    if not backup.exists():
        backup.write_text(original, encoding="utf-8")
    path.write_text(original.rstrip() + "\n\n# Added by production_gates.apply_project_config\n"
                    + "\n".join(additions) + "\n", encoding="utf-8")
    return {"changed": True, "added": additions,
            "backup": backup.relative_to(project).as_posix()}


def load_intent(project: Path) -> Optional[Dict[str, Any]]:
    payload = _read_json(project / INTENT_FILE)
    if payload is None or payload.get("schema") != SCHEMA:
        return None
    return payload


def write_intent(project: Path, *, account: str, asset_policy: str,
                 avatar_intro: str, avatar_outro: str,
                 avatar_quota_budget: Optional[str], narration: str,
                 motion_backend: str, reviewer: str, opinion: str,
                 bgm_policy: str = "none",
                 root: Path = ROOT) -> Dict[str, Any]:
    """Record the human decisions. This never signs copy review on their behalf."""
    slug = resolve_account(account, root)
    if (project / "project.yaml").exists() or (project / "project.yaml").is_symlink():
        current = _project_yaml_value(project, "account_slug")
        if current and current != slug:
            raise GateError("ACCOUNT_CONFLICT", "the project's declared account differs from the answered intent")
    from contentops.accounts import validate_video_identity
    from contentops.workflow import preresearch
    current_direction = preresearch._read_json(project / preresearch.INTENT_FILE) or {}
    # This shared answer entry also serves graphics. Do not replace its
    # established directional/rights gates with VIDEO-only approvals.
    if delivery_format(current_direction.get("target_pipeline")) != "GRAPHIC_TEXT" and not (
            not current_direction and (project / "draft.md").is_file() and not (project / "script/script.json").is_file()):
        try:
            validate_video_identity(project, slug)
        except (OSError, ValueError, TypeError) as exc:
            raise GateError("ACCOUNT_CONFLICT", str(exc)) from None
    if asset_policy not in ASSET_POLICIES:
        raise GateError("ASSET_POLICY_INVALID", f"choose one of {ASSET_POLICIES}")
    if bgm_policy not in BGM_POLICIES:
        raise GateError("BGM_POLICY_INVALID", f"choose one of {BGM_POLICIES}")
    if asset_policy == "minimax-authorized":
        # Recording an option that can never pass is a dead end, not a gate.
        # Refuse it here and name the two ways to make it real.
        boundary = minimax_policy(root)
        has_key = (_env_has("MINIMAX_SUBSCRIPTION_KEY", root)
                   or _env_has("MINIMAX_API_KEY", root))
        if boundary["state"] != "OK" or not has_key:
            raise GateError(
                "MINIMAX_NOT_AVAILABLE",
                f"cannot record MiniMax asset generation: {boundary['detail']}; "
                f"subscription key configured: {has_key}. Configure the key and lift "
                "ADR-014, or answer supplement/local-free.")
    if avatar_intro not in YES_NO or avatar_outro not in YES_NO:
        raise GateError("AVATAR_DECISION_REQUIRED",
                        "both --avatar-intro and --avatar-outro need an explicit yes/no")
    if (avatar_intro == "yes" or avatar_outro == "yes") and not avatar_quota_budget:
        raise GateError("AVATAR_QUOTA_REQUIRED",
                        "H3 bookends need --avatar-quota-budget (7pp per clip)")
    if narration not in NARRATION_CHOICES:
        raise GateError("NARRATION_INVALID", f"choose one of {NARRATION_CHOICES}")
    if motion_backend not in MOTION_CHOICES:
        raise GateError("MOTION_INVALID", f"choose one of {MOTION_CHOICES}")
    if not reviewer.strip() or not opinion.strip():
        raise GateError("REVIEWER_REQUIRED",
                        "name the person who answers these gates and record an opinion")

    intent = {
        "schema": SCHEMA,
        "project": project.name,
        "created_at": _now(),
        "answered_by": reviewer.strip(),
        "opinion": opinion.strip(),
        "account": account.strip(),
        "account_slug": slug,
        "asset_policy": asset_policy,
        "bgm_policy": bgm_policy,
        "avatar_intro": avatar_intro,
        "avatar_outro": avatar_outro,
        "avatar_quota_budget": avatar_quota_budget,
        "narration": narration,
        "motion_backend": motion_backend,
        "minimax_extra_assets_authorized": asset_policy == "minimax-authorized",
        "requested_provider": "minimax-image/video" if asset_policy == "minimax-authorized" else None,
        "fallback_reason": None,
        "requires_human_review": True,
        "production_ready": False,
        "publish_authorized": False,
        "note": ("A recorded intent is not an approval to spend quota. MiniMax generation "
                 "remains subject to ADR-014, BillingGuard and an interactive H3 confirmation."),
    }
    _write_json(project / INTENT_FILE, intent)
    return intent


def asset_sufficiency(project: Path,root: Path=ROOT) -> Dict[str, Any]:
    """Compare declared visuals with narration beats; never invent assets."""
    assets = _read_json(project / "sources" / "assets.json") or {}
    script = _read_json(project / "script" / "script.json") or {}
    rows = assets.get("assets") if isinstance(assets.get("assets"), list) else []
    lines = script.get("lines") if isinstance(script.get("lines"), list) else []
    from contentops.media.stock_media import is_stock, is_pending_stock
    from contentops.media.recording_derivative import raw_recording
    from contentops.media.stock_selection import validate_plan
    chosen=lines+(script.get("visual_shots") or [])
    ids={str(line["asset_id"]) for line in chosen if isinstance(line,dict) and line.get("asset_id")}
    usable=[row for row in rows if isinstance(row,dict) and not is_pending_stock(row)
            and not raw_recording(row) and (not is_stock(row) or row.get("id") in ids)]
    missing_ids=sorted(ids-{str(row.get("id")) for row in usable})
    detail="every narration beat and selected visual has a declared usable asset"
    try:
        validate_plan(project,root,script) if lines else None
    except (ValueError,OSError,RuntimeError,KeyError,TypeError) as exc:
        return {"ok":False,"asset_count":len(usable),"line_count":len(lines),
                "undeclared_asset_ids":missing_ids,"detail":str(exc).split(":")[0]}
    ok=bool(usable) and not missing_ids
    return {"ok":ok,"asset_count":len(usable),"line_count":len(lines),
            "undeclared_asset_ids":missing_ids,"detail":detail if ok else f"{len(missing_ids)} beat(s)/visuals have no usable asset"}


def _citation_links(text: str) -> Dict[str, str]:
    """Inline Markdown source destinations, excluding image links and code blocks."""
    text = re.sub(r"(?ms)^ {0,3}(`{3,}|~{3,}).*?^ {0,3}\1[ \t]*$", "", text)
    text = re.sub(r"(?s)`[^`]*`|<!--.*?-->", "", text)
    return {(match.group(2) or match.group(3)): match.group(1)
            for match in re.finditer(r"(?<!!)\[([^\]\n]+)\]\((?:<([^>\n]+)>|([^)\s>]+))\)", text)}


def evidence_links(project: Path, root: Path = ROOT, *, graphic: bool = False) -> Dict[str, Any]:
    """Check current source identity; human review still determines relevance."""
    from contentops.evidence import ClaimLedger, build_artifacts
    from contentops.workflow import copy_review, m5_source_stages

    def refuse(state: str, detail: str) -> Dict[str, Any]:
        return {"ok": False, "state": state, "detail": detail}

    def accepted(detail: str) -> Dict[str, Any]:
        return {"ok": True, "state": "OK", "detail": detail}

    pack_path = project / "00_brief" / "evidence-pack.json"
    pack = _read_json(pack_path)
    if pack is None:
        return refuse("EVIDENCE_PACK_MISSING", "evidence pack is absent or unreadable")
    items = pack.get("items")
    if not isinstance(items, list) or not items:
        return refuse("EVIDENCE_EMPTY", "evidence pack has no items")
    by_id = {}
    for item in items:
        if (not isinstance(item, dict) or not isinstance(item.get("evidence_id"), str)
                or not item["evidence_id"].strip() or not isinstance(item.get("url"), str)
                or not item["url"].strip()
                or not str(item.get("sha256") or item.get("excerpt") or "").strip()):
            return refuse("EVIDENCE_INCOMPLETE", "an evidence item has no ID, link, or pinned content")
        if item["evidence_id"] in by_id:
            return refuse("EVIDENCE_DUPLICATE_ID", "evidence IDs must be unique")
        by_id[item["evidence_id"]] = item

    if graphic:
        from contentops.graphic.package import GraphicPackageError, check_source_snapshots
        try:
            check_source_snapshots(project, root)
        except GraphicPackageError as exc:
            return refuse(exc.code, exc.detail)
        draft = project / "draft.md"
        if not draft.is_file():
            return refuse("COPY_MISSING", "draft.md is missing")
        links = _citation_links(draft.read_text(encoding="utf-8"))
        registered = {item["url"] for item in items if item.get("kind") != "image_rights"}
        if len({url for url in links if url.startswith(("https://", "http://", "repo://"))
                and url in registered}) < 3 or registered - links.keys():
            return refuse("EVIDENCE_SOURCE_MISMATCH",
                          "draft.md needs at least 3 distinct registered sources and must cite every text evidence item")
    else:
        claims_path = project / "script" / "claims.json"
        if not claims_path.is_file():
            return refuse("EVIDENCE_LEDGER_MISSING", "script/claims.json is missing")
        try:
            ledger = ClaimLedger.load(claims_path)
        except (OSError, ValueError, TypeError, AttributeError):
            return refuse("EVIDENCE_LEDGER_INVALID", "script/claims.json is not a valid ClaimLedger")
        script = _read_json(project / "script" / "script.json")
        lines = script.get("lines") if script else None
        if not isinstance(lines, list) or any(not isinstance(line, dict) for line in lines):
            return refuse("EVIDENCE_SCRIPT_INVALID", "script/script.json lines are missing or invalid")
        claims = ledger.by_id()
        if {str(line["claim"]) for line in lines if line.get("claim")} != claims.keys():
            return refuse("EVIDENCE_CLAIM_MISMATCH", "script lines and ClaimLedger claim IDs differ")
        if not claims:
            return accepted("no factual claims declared; registered pack entries are structurally valid")
        try:
            refs = m5_source_stages.declared_source_refs(
                project, {"source_refs": _project_refs(project)}, blocked_error=ValueError)
            refs_by_id = {str(ref["id"]): ref for ref in refs}
            used = {artifact_id for claim in ledger.claims for artifact_id in claim.artifacts}
            if used - by_id.keys() or used - refs_by_id.keys():
                return refuse("EVIDENCE_SOURCE_MISMATCH", "a claimed source ID is absent from the evidence pack or source refs")
            artifacts = build_artifacts((refs_by_id[key] for key in sorted(used)), repo_root=root)
            if ledger.verify(artifacts, root):
                return refuse("EVIDENCE_QUOTE_MISMATCH", "a ClaimLedger quote, source permission, or source file did not verify")
        except (OSError, ValueError, TypeError, AttributeError):
            return refuse("EVIDENCE_SOURCE_INVALID", "the declared ClaimLedger sources could not be verified")
        master = project / "script" / "master.md"
        links = _citation_links(master.read_text(encoding="utf-8")) if master.is_file() else {}
        for key, artifact in artifacts.items():
            ref, item = refs_by_id[key], by_id[key]
            aliases = {str(ref["path"]), f"repo://{ref['path']}"}
            if ref.get("url"):
                aliases = {str(ref["url"])}
            if item["url"] not in aliases or not aliases.intersection(links):
                return refuse("EVIDENCE_SOURCE_MISMATCH", f"script/master.md does not cite the registered source for {key}")
            if item.get("sha256") != artifact.sha256:
                return refuse("EVIDENCE_SOURCE_STALE", f"registered bytes have changed for source {key}")

    review = copy_review.status(project)
    record = copy_review.load(project) or {}
    if (review["state"] != "APPROVED"
            or record.get("evidence_pack_sha256") != copy_review.evidence_pack_sha256(project)):
        return refuse("EVIDENCE_REVIEW_STALE", "review the current copy and evidence pack together with copy_review.py")
    return accepted("current copy and registered evidence match the reviewed version")



def minimax_policy(root: Path = ROOT) -> Dict[str, Any]:
    """Read-only statement of the current MiniMax boundary; no credentials read."""
    adr = root / "docs" / "adr" / "ADR-014-delivery-validation-hold.md"
    present = adr.is_file()
    return {
        "state": "BLOCKED_BY_POLICY" if present else "UNKNOWN_POLICY",
        "policy_ref": "docs/adr/ADR-014-delivery-validation-hold.md" if present else None,
        "detail": ("ADR-014 does not authorize new MiniMax generation requests or paid "
                   "digital-human experiments; recording consent does not lift it."
                   if present else "the hold decision could not be found"),
        "payg_allowed": False,
    }


def _env_has(key: str, root: Path) -> bool:
    """Whether a provider key is configured. Never reads or prints its value."""
    import os

    if os.environ.get(key):
        return True
    try:
        text = (root / ".env").read_text(encoding="utf-8")
    except OSError:
        return False
    return re.search(rf"^{re.escape(key)}\s*=\s*\S", text, re.MULTILINE) is not None


def _motion_runtime_present(root: Path = ROOT) -> bool:
    """True when the pinned Huashu motion runtime is discoverable on this host.

    A seam, not a shortcut: CI runners never install the runtime, so the gate
    logic is exercised with this stubbed while the probe itself is tested
    directly (``HostProbeTests``).
    """
    try:
        from contentops.media.huashu_runtime import find_runtime

        find_runtime(root)
        return True
    except Exception:  # noqa: BLE001 - any discovery failure means "absent"
        return False


def _graphic_validator_present(root: Path = ROOT) -> bool:
    """Use the existing article producer's complete pinned-runtime resolver."""
    from contentops.easel import pins
    from contentops.graphic.articles import ArticleError, ArticleTools

    try:
        ArticleTools.resolve(pins.active_root(root, fallback=True))
        return True
    except ArticleError:
        return False


def existing_narration_paths(project: Path) -> tuple[Path, Path]:
    """Explicit project-local, user-provided recording plus the existing receipt format."""
    from contentops.workflow.m5_transaction import _safe, VideoTransactionError
    try:
        return (_safe(project, "assets/voice/reviewed-input.wav"),
                _safe(project, "receipts/reviewed-narration.json"))
    except VideoTransactionError as exc:
        raise GateError("NARRATION_SOURCE_UNSAFE", str(exc)) from None


def runtime_readiness(project: Path, intent: Dict[str, Any],
                      root: Path = ROOT) -> Dict[str, Any]:
    """Can this machine actually execute the capabilities the gates just approved?

    A green decision gate is not an executable run. Account-specific detector
    evidence requires the exact reviewed local source and verified offline runtime.
    Credentials alone never enable online ASR or voice generation.
    """
    problems: List[str] = []

    for rel in ("script/script.json", "sources/assets.json", "script/claims.json"):
        if not (project / rel).is_file():
            problems.append(f"{rel} is missing")

    if intent.get("narration") == "minimax-clone":
        if not (_env_has("MINIMAX_SUBSCRIPTION_KEY", root)
                or _env_has("MINIMAX_API_KEY", root)):
            problems.append("narration=minimax-clone requires MINIMAX_SUBSCRIPTION_KEY "
                            "or MINIMAX_API_KEY (neither is configured)")

    if intent.get("account_slug"):
        from contentops.media.asr_local import load_runtime
        try:
            load_runtime(root)
        except (OSError, ValueError, TypeError) as exc:
            problems.append(str(exc))
        if intent.get("narration") != "existing":
            problems.append("ONLINE_ASR_BLOCKED: LOCAL_ASR_EXISTING_NARRATION_REQUIRED; no new provider invocation")
    script = _read_json(project / "script/script.json")
    source_only_roll = False
    if isinstance(script, dict) and isinstance(script.get("lines"), list):
        import yaml
        import hashlib
        from contentops.workflow.m5_pronunciation import plan, require_review
        from contentops.workflow.m5_subtitles_stage import caption_rows, validate_caption_width, validate_timings
        from contentops.platforms.adaptation import is_video_slot_project
        try:
            from contentops.accounts import read_project_config
            config = read_project_config(project)
            required = is_video_slot_project(project, config)
            from contentops.media.storyboard_adapter import validate_roll_plan, StoryboardContractError, validate_dub_audio_strategy
            try:
                validate_dub_audio_strategy(config)
                active_roll = validate_roll_plan(script["lines"], script.get("visual_shots"), required="video_slot" in config)
                source_only_roll = active_roll and all(row["motion_mode"] == "SOURCE" for row in script["visual_shots"])
                from contentops.media.stock_selection import validate_plan as validate_stock_plan
                validate_stock_plan(project,root,script)
            except StoryboardContractError as exc:
                raise ValueError(str(exc)) from None
            plan(script, require_all=required)
            rows = caption_rows(script, require_bilingual=required)
            if rows is not None:
                width, height = (int(part) for part in str((config.get("target") or {}).get("resolution")
                                                            or "1080x1920").lower().split("x"))
                validate_caption_width(rows, width, height)
            provider = {"minimax-clone": "minimax", "sapi": "sapi",
                        "existing": "existing"}.get(intent.get("narration"))
            # No provider invocation. Only inspect the exact explicitly named local audio.
            audio = receipt = None
            if provider == "existing":
                audio, receipt = existing_narration_paths(project)
                import m5_production as m5
                from contentops.workflow.m5_pronunciation import source_metadata, text_digest
                meta, actual_sha, actual_duration = source_metadata(
                    audio, receipt, sha256=m5._sha256, duration=m5._duration)
                if meta.get("sha256") != actual_sha or meta.get("text_sha256") != text_digest(script):
                    raise ValueError("LOCAL_NARRATION_SOURCE_STALE")
                validate_timings(script, {"lines": meta.get("lines"),
                                          "duration_s": actual_duration}, blocked_error=ValueError, require_ids=required or rows is not None)
            else:
                # A declared override refuses unverified provider paths prior to any provider.
                import m5_production as m5
            require_review(script, provider, audio, receipt,
                           sha256=m5._sha256, duration=m5._duration, require_all=required)
            if intent.get("account_slug"):
                from contentops.media.asr_local import source_authority
                if provider == "existing":
                    source_authority(project, script, intent["account_slug"], source=audio, receipt=receipt)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError) as exc:
            problems.append("current narration/captions need attention: " + str(exc))
    elif intent.get("narration") == "existing":
        problems.append("existing narration requires the current script and reviewed input receipt")
    if intent.get("account_slug") and not (isinstance(script, dict) and isinstance(script.get("lines"), list)):
        problems.append("LOCAL_ASR_CURRENT_SCRIPT_REQUIRED; no automatic voice/provider work")

    motion_backend = None if source_only_roll else _effective_motion_backend(project, intent, root)
    if motion_backend and motion_backend.strip().lower() not in MOTION_DISABLED:
        if not (project / "sources" / "source-refs.json").is_file():
            problems.append("a motion backend needs sources/source-refs.json "
                            "(written by brief_to_m5; absent here)")
        from contentops.media.animation_backend import HUASHU_BACKENDS, normalize_backend

        if (normalize_backend(motion_backend) in HUASHU_BACKENDS
                and not _motion_runtime_present(root)):
            problems.append("the Huashu motion runtime is not discoverable on this host")
        # Read only the explicit shot plan and validate every imported shot
        # before narration, avatar or any provider may execute. No HTML runs.
        try:
            import yaml
            from contentops.media import hyperframes_import
            from process_utils import hidden_run as motion_probe
            config = yaml.safe_load((project / "project.yaml").read_text(encoding="utf-8")) or {}
            if isinstance(config, dict):
                motion_config = config.get("motion") or {}
                if normalize_backend(motion_backend) == "hyperframes" or motion_config.get("shot_plan"):
                    rows = hyperframes_import.planned_rows(project, config)
                    if normalize_backend(motion_backend) == "hyperframes" and not rows:
                        raise ValueError("HYPERFRAMES_EXPLICIT_SHOT_PLAN_REQUIRED")
                    for row in rows:
                        placement = str(row.get("placement_id") or row.get("id") or "")
                        asset = str(row.get("asset_id") or placement)
                        hyperframes_import.validate(
                            project, root, str(row.get("spec") or ""), placement_id=placement,
                            asset_id=asset, account_id=str(intent.get("account_slug") or ""),
                            run=motion_probe)
                        if intent.get("account_slug") == "x-superplay-1024":
                            from animation_render import _has_other_recording
                            if not _has_other_recording(project, asset):
                                raise ValueError("HYPERFRAMES_MISSING_REAL_RECORDING")
        except (OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError) as exc:
            problems.append("explicit local motion plan needs repair: " + str(exc))

    if intent.get("bgm_policy") == "local-asset":
        import os

        lock = os.environ.get("CONTENTOPS_MEDIA_USE_RUNTIME_LOCK") or ""
        if not lock or not Path(lock).is_file():
            problems.append("bgm=local-asset needs CONTENTOPS_MEDIA_USE_RUNTIME_LOCK "
                            "pointing at a verified media-use runtime (RUNBOOK §10)")

    return {"ok": not problems,
            "state": "OK" if not problems else "RUNTIME_NOT_READY",
            "problems": problems,
            "detail": ("runtime prerequisites present" if not problems
                       else "cannot execute: " + "; ".join(problems))}


def delivery_format(target: Any) -> Optional[str]:
    """Translate the canonical router's intent into the production vocabulary."""
    if target == "TEXT_ARTICLE":
        return "GRAPHIC_TEXT"
    if target == "VIDEO":
        return "VIDEO"
    return None


def _is_graphic_line(project: Path) -> bool:
    from contentops.workflow import preresearch

    video_inputs = (project / "script/script.json").is_file()
    graphic_inputs = any((project / name).is_file() for name in ("draft.md", "graphic-input.json"))
    if (project / preresearch.INTENT_FILE).exists():
        plan = preresearch.check(project)
        if not plan.get('ok'):
            raise GateError("PRECOPY_RESEARCH_REQUIRED", "Resolve the current signed content direction.")
        intent = preresearch._read_json(project / preresearch.INTENT_FILE) or {}
        target = delivery_format(intent.get("target_pipeline"))
        if target is None:
            raise GateError("CONTENT_ROUTE_UNKNOWN", "Bind a supported router intent.")
        if (target == "GRAPHIC_TEXT" and video_inputs) or (target == "VIDEO" and graphic_inputs):
            raise GateError("CONTENT_ROUTE_CONFLICT", "Resolve inputs from the other production line.")
        return target == "GRAPHIC_TEXT"
    # Existing records predating author-direction retain their historical behavior.
    return not video_inputs and graphic_inputs


def _project_refs(project: Path) -> List[Dict[str, Any]]:
    """Read ``source_refs`` from project.yaml without needing a second parser."""
    import yaml

    try:
        data = yaml.safe_load((project / "project.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return []
    refs = data.get("source_refs") if isinstance(data.get("source_refs"), list) else []
    return [row for row in refs
            if isinstance(row, dict) and row.get("id") and row.get("path")]


def _citation_index_sha(payload: Dict[str, Any]) -> str:
    fields = {key: value for key, value in payload.items() if key != "generated_sha256"}
    return hashlib.sha256(json.dumps(fields, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def ensure_evidence_pack(project: Path, root: Path = ROOT) -> Dict[str, Any]:
    """Build ``00_brief/evidence-pack.json`` from project.yaml's source_refs.

    The pack is what makes "copy cites a link" checkable. Requiring a human to
    hand-write it was the reason the old gate could pass while the copy carried
    no citation at all.
    """
    target = project / "00_brief" / "evidence-pack.json"
    existing = _read_json(target)
    if target.exists() and existing is None:
        return {"changed": False, "state": "EVIDENCE_PACK_INVALID"}
    managed_graphic = bool(existing
                           and existing.get("generated_by") == "contentops.draft-citation-index/v1"
                           and existing.get("generated_sha256") == _citation_index_sha(existing))
    if existing and not managed_graphic:
        return {"changed": False, "items": len(existing.get("items") or []),
                "state": "PRESERVED_EXTERNAL_PACK"}
    items = []
    from contentops.workflow import m5_source_stages
    try:
        refs = m5_source_stages.declared_source_refs(
            project, {"source_refs": _project_refs(project)}, blocked_error=ValueError)
    except (OSError, ValueError, TypeError, AttributeError):
        return {"changed": False, "state": "EVIDENCE_SOURCE_INVALID"}
    for ref in refs:
        relative = str(ref.get("path") or "")
        source = (root / relative).resolve()
        if not source.is_relative_to(root.resolve()) or not source.is_file():
            continue
        items.append({
            "evidence_id": str(ref["id"]),
            "kind": str(ref.get("type") or "document"),
            "title": str(ref.get("title") or ref["id"]),
            "url": str(ref.get("url") or f"repo://{relative}"),
            "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "document": relative,
            "excerpt": "pinned by project.yaml source_refs",
        })
    generated_by = None
    if not items or managed_graphic:
        draft = project / "draft.md"
        if draft.is_file():
            generated_by = "contentops.draft-citation-index/v1"
            items = [{
                "evidence_id": f"E-{index:02d}", "kind": "link", "title": title.strip()[:120],
                "url": url, "sha256": "", "document": "", "excerpt": "draft citation; not collected source content",
            } for index, (url, title) in enumerate(
                _citation_links(draft.read_text(encoding="utf-8")).items(), start=1)]
    if not items:
        # Last resort for a graphic package: every declared image carries its
        # own rights source, which is the evidence a reviewer can actually open.
        graphic = _read_json(project / "graphic-input.json") or {}
        for index, image in enumerate(graphic.get("images") or [], start=1):
            if not isinstance(image, dict):
                continue
            rights = image.get("rights") or {}
            url = str(rights.get("source_url") or "")
            if not url:
                continue
            items.append({
                "evidence_id": f"IMG-{index:02d}",
                "kind": "image_rights",
                "title": str(image.get("alt") or image.get("asset_id")
                             or f"image {index}")[:120],
                "url": url,
                "sha256": "",
                "document": str(image.get("path") or ""),
                "excerpt": str(rights.get("license_id") or "")[:200],
            })
    if not items:
        # Not fatal here: the check gate reports it as EVIDENCE_PACK_MISSING with
        # the remedy. Bootstrap must not crash before the operator can answer.
        return {"changed": False, "skipped": "no project.yaml source_refs resolve to a file"}
    payload = {"schema": "contentops.evidence-pack/v1", "items": items}
    if generated_by:
        payload["generated_by"] = generated_by
        payload["generated_sha256"] = _citation_index_sha(payload)
    if payload == existing:
        return {"changed": False, "items": len(items)}
    _write_json(target, payload)
    return {"changed": True, "items": len(items), "path": "00_brief/evidence-pack.json"}


def ensure_source_refs(project: Path, root: Path = ROOT) -> Dict[str, Any]:
    """Build ``sources/source-refs.json``, the file ``stage_motion`` needs.

    Without it the Huashu auto shot plan calls json.loads on a missing file and
    the whole motion stage blocks — the reason a correctly configured account
    still produced a static-card film.
    """
    target = project / "sources" / "source-refs.json"
    existing = _read_json(target)
    if existing and existing.get("refs"):
        return {"changed": False, "refs": len(existing["refs"])}
    refs = []
    for ref in _project_refs(project):
        relative = str(ref["path"])
        if not (root / relative).is_file():
            continue
        # Mirror the project.yaml row byte-for-byte. M5 merges the two
        # declarations and refuses a duplicate id whose payload differs, so
        # adding a derived field here would block every run.
        refs.append(dict(ref))
    if not refs:
        return {"changed": False, "skipped": "no project.yaml source_refs resolve to a file"}
    _write_json(target, {"schema": "contentops.m5-source-refs/v1", "refs": refs})
    return {"changed": True, "refs": len(refs)}


def ensure_inputs(project: Path, root: Path = ROOT) -> Dict[str, Any]:
    """Idempotently materialise both derived contracts, with one receipt."""
    result = {
        "evidence_pack": ensure_evidence_pack(project, root),
        "source_refs": ensure_source_refs(project, root),
    }
    _write_json(project / "receipts" / "inputs-bootstrap.json", {
        "schema": "contentops.inputs-bootstrap/v1", "created_at": _now(), **result,
    })
    return result


def _graphic_asset_rights(project: Path) -> Dict[str, Any]:
    data = _read_json(project / "graphic-input.json") or {}
    images = data.get("images") if isinstance(data.get("images"), list) else []
    problems: List[str] = []
    for image in images:
        if not isinstance(image, dict):
            continue
        asset_id = str(image.get("asset_id") or "(no id)")
        if not str(image.get("alt") or "").strip():
            problems.append(f"{asset_id}: missing ALT text")
        rights = image.get("rights") or {}
        if not rights.get("license_id"):
            problems.append(f"{asset_id}: missing license_id")
        evidence = str(rights.get("review_evidence") or "")
        if evidence and not (project / evidence).is_file():
            problems.append(f"{asset_id}: review_evidence {evidence} is missing")
        path = str(image.get("path") or "")
        if path and not path.startswith("repo://") and not (project / path).is_file():
            problems.append(f"{asset_id}: image file {path} is missing")
    return {"ok": bool(images) and not problems, "images": len(images),
            "problems": problems}


def check_graphic(project: Path, intent: Dict[str, Any],
                  root: Path = ROOT) -> Dict[str, Any]:
    """The GRAPHIC_TEXT line gets its own gate set, not a fake video pass."""
    rows: List[Dict[str, Any]] = []

    def add(gate: str, ok: bool, detail: str, **extra):
        rows.append({"gate": gate, "ok": bool(ok), "detail": detail, **extra})

    try:
        slug = resolve_account(intent.get("account", ""), root)
        add("account", slug == intent.get("account_slug"),
            f"DNA {slug}" if slug == intent.get("account_slug")
            else f"DNA resolves to {slug} but intent names {intent.get('account_slug')!r}")
    except (GateError, OSError, ValueError, TypeError) as exc:
        add("account", False, str(exc))

    review = _copy_review_state(project)
    add("copy_review", review["ok"],
        "draft review APPROVED and fingerprint current" if review["ok"]
        else f"{review['state']}: {review['detail']}")

    evidence = evidence_links(project, root, graphic=True)
    add("evidence_links", evidence["ok"], f"{evidence['state']}: {evidence['detail']}")

    rights = _graphic_asset_rights(project)
    add("asset_rights", rights["ok"],
        f"{rights['images']} image(s) with ALT, licence and file" if rights["ok"]
        else "; ".join(rights["problems"][:4]) or "no images declared")

    from contentops.platforms import graphic_brief
    image_review = graphic_brief.image_review_evidence(project, root=root)
    add("image_visual_review", image_review["ok"],
        "generated images have current digest-bound human visual reviews"
        if image_review["ok"] else "; ".join(image_review["blockers"]))

    from contentops.graphic.package import GraphicPackageError, plan_delivery

    delivery = None
    problems: List[str] = []
    blocked_code = None
    try:
        delivery = plan_delivery(project, root)
        if delivery["format"] == "gzh-html" and not _graphic_validator_present(root):
            blocked_code = "ARTICLE_UPSTREAM_TOOL_MISSING"
            problems.append("selected GZH HTML requires the pinned gzh-design toolchain")
    except GraphicPackageError as exc:
        blocked_code = exc.code
        problems.append(exc.detail)
    add("runtime_readiness", not problems,
        "selected local output prerequisites present" if not problems else "; ".join(problems),
        code=blocked_code)

    research = _preresearch_state(project)
    add("precopy_research", research["ok"],
        "research approved and fingerprint current" if research["ok"]
        else f"{research['state']}: {research['detail']} | {research['remedy']}")

    if graphic_brief.requires_creator_grill(project, root=root):
        from contentops.workflow import creator_grill

        try:
            grill = creator_grill.check_creator_grill(project, research_project=project)
        except Exception as exc:  # noqa: BLE001 - an unreadable signature blocks production
            grill = {"ok": False, "status": "UNREADABLE", "blockers": [str(exc)]}
        add("creator_grill", grill.get("ok") is True,
            "creator POV grill signed and current" if grill.get("ok") is True
            else f"{grill.get('status') or 'BLOCKED'}: "
                 + "; ".join(str(item) for item in grill.get("blockers") or []))

    ok = all(row["ok"] for row in rows)
    return {"schema": CHECK_SCHEMA, "ok": ok, "project": project.name,
            "checked_at": _now(), "format": "GRAPHIC_TEXT", "gates": rows,
            "graphic_delivery": delivery,
            "production_ready": False, "publish_authorized": False,
            "note": "A green preflight is not a publication approval."}


def _copy_review_state(project: Path) -> Dict[str, Any]:
    from contentops.workflow import copy_review

    gate = copy_review.status(project)
    return {"ok": bool(gate.get("ok")), "state": gate.get("state"),
            "detail": gate.get("detail") or gate.get("remedy") or ""}


def _preresearch_state(project: Path) -> Dict[str, Any]:
    """The gate that must pass before any copy is authored or approved."""
    from contentops.workflow import preresearch

    gate = preresearch.check(project)
    return {"ok": bool(gate.get("ok")), "state": gate.get("state"),
            "detail": gate.get("detail") or "",
            "remedy": gate.get("remedy") or ""}


def _dna_has(project: Path, intent: Dict[str, Any], root: Path) -> Dict[str, Any]:
    dna = _read_json(root / "config" / "accounts" / f"{intent['account_slug']}.json") or {}
    audio = dna.get("audio") if isinstance(dna.get("audio"), dict) else {}
    voice = audio.get("voice") if isinstance(audio.get("voice"), dict) else {}
    visual = dna.get("visual") if isinstance(dna.get("visual"), dict) else {}
    profile = (visual.get("motion") or {}).get("motion_profile") if isinstance(
        visual.get("motion"), dict) else None
    hints = {
        "voice_provider_hint": voice.get("provider_hint"),
        "voice_alias": voice.get("voice_alias"),
        "motion_backend": profile.get("backend") if isinstance(profile, dict) else None,
        "digital_presenter_enabled": bool(
            (audio.get("digital_presenter") or {}).get("enabled")),
    }
    problems = []
    if intent.get("narration") == "minimax-clone" and not hints["voice_provider_hint"]:
        problems.append("account DNA has no narration provider_hint for voice clone")
    if intent.get("motion_backend") != "none" and not hints["motion_backend"]:
        problems.append("account DNA has no motion_profile.backend")
    # No ad-hoc engine swap: a Huashu backend written by hand must be the one
    # the account DNA declares. Clip backends are a separate renderer family
    # and are not constrained here.
    project_backend = _project_motion_backend(project)
    if project_backend and hints["motion_backend"]:
        from contentops.media.animation_backend import HUASHU_BACKENDS, normalize_backend

        requested = normalize_backend(project_backend)
        declared = normalize_backend(hints["motion_backend"])
        if (requested in HUASHU_BACKENDS and declared in HUASHU_BACKENDS
                and requested != declared):
            problems.append(
                f"project.yaml motion backend {project_backend!r} does not match "
                f"account DNA {hints['motion_backend']!r}")
    return {"ok": not problems, "hints": hints, "problems": problems}


def _creator_grill_marker(document: Any) -> bool:
    """Whether a brief/manifest/declaration explicitly requires creator grill."""
    if not isinstance(document, dict):
        return False
    if document.get("creator_grill_required") is True:
        return True
    required = document.get("required_gates")
    return isinstance(required, list) and "creator_grill" in required


def _requires_creator_grill_video(project: Path, root: Path = ROOT) -> bool:
    """VIDEO creator grill applies only when the current workflow declares it.

    AGENTS.md rule #13: new workflows mark the requirement explicitly; legacy
    signed packages without the marker keep their historical gate set. The
    marker may live in the router brief, project.yaml, a routed handoff/manifest
    or an ancestor daily manifest.
    """
    from contentops.accounts import read_project_config

    for path in (
        project / "00_brief" / "brief.json",
        project / "daily-manifest.json",
        project / "receipts" / "bundle-handoff-video.json",
    ):
        if _creator_grill_marker(_read_json(path)):
            return True
    try:
        config = read_project_config(project)
    except (OSError, ValueError, TypeError, RuntimeError):
        config = None
    if _creator_grill_marker(config):
        return True
    base = Path(root).resolve()
    for ancestor in project.resolve().parents:
        current = ancestor.resolve()
        if current != base and base not in current.parents:
            continue
        if _creator_grill_marker(_read_json(ancestor / "daily-manifest.json")):
            return True
        if current == base:
            break
    return False


def check(project: Path, *, root: Path = ROOT,
          intent: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Return a fail-closed gate report. Never raises for an ordinary missing answer."""
    project = Path(project).resolve()
    intent = intent if intent is not None else load_intent(project)
    results: List[Dict[str, Any]] = []

    def add(gate: str, ok: bool, detail: str, **extra):
        results.append({"gate": gate, "ok": bool(ok), "detail": detail, **extra})

    if intent is None:
        add("intent", False, "no production intent; run make_content.py answer first")
        return {"schema": CHECK_SCHEMA, "ok": False, "project": project.name,
                "checked_at": _now(), "gates": results,
                "production_ready": False, "publish_authorized": False}

    # GRAPHIC_TEXT has no M5 script; it gets its own gate set rather than a
    # misleading video result or a blanket refusal.
    try:
        graphic = _is_graphic_line(project)
    except GateError as exc:
        add("content_route", False, exc.detail, state=exc.code)
        return {"schema": CHECK_SCHEMA, "ok": False, "project": project.name,
                "checked_at": _now(), "gates": results,
                "production_ready": False, "publish_authorized": False}
    if graphic:
        return check_graphic(project, intent, root)

    # 1. Account: the single field that makes DNA-driven capabilities fire.
    try:
        slug = resolve_account(intent.get("account", ""), root)
        configured = _project_yaml_value(project, "account_slug") if (
            project / "project.yaml").is_file() else None
        from contentops.accounts import validate_video_identity
        validate_video_identity(project, slug, formal=True)
        ok = slug == intent.get("account_slug") and configured == slug
        add("account", ok,
            f"DNA {slug}; project.yaml account_slug={configured!r}" if ok
            else f"DNA resolves to {slug} but project.yaml has {configured!r}; re-run answer")
    except (GateError, OSError, ValueError, TypeError) as exc:
        add("account", False, str(exc))

    # 2. Copy review: hard human gate, independent of the brief-driven exemption.
    review = _copy_review_state(project)
    add("copy_review", review["ok"],
        f"{review['state']}: {review['detail']}" if not review["ok"]
        else "copy review APPROVED and fingerprint current")

    # 3. Evidence links: copy must cite a real link and pinned content.
    evidence = evidence_links(project, root)
    add("evidence_links", evidence["ok"], f"{evidence['state']}: {evidence['detail']}")

    # 4. Asset sufficiency, including the explicit MiniMax consent gate.
    suff = asset_sufficiency(project,root)
    policy = intent.get("asset_policy")
    if suff["ok"]:
        add("asset_sufficiency", True, suff["detail"])
    elif policy in ("supplement", "local-free"):
        add("asset_sufficiency", False,
            f"assets still insufficient ({suff['detail']}); policy={policy} requires "
            "the missing material to be collected before production",
            asset_state=suff)
    elif policy == "minimax-authorized":
        boundary = minimax_policy(root)
        add("asset_sufficiency", False,
            f"consent recorded, but {boundary['state']}: {boundary['detail']}",
            asset_state=suff, minimax=boundary)
    else:
        add("asset_sufficiency", False,
            f"assets insufficient ({suff['detail']}) and no --asset-policy answered",
            asset_state=suff)

    # 5. Digital-human bookends: an explicit yes/no for each end of the film.
    intro, outro = intent.get("avatar_intro"), intent.get("avatar_outro")
    if intro in YES_NO and outro in YES_NO:
        needs_quota = intro == "yes" or outro == "yes"
        ok = not needs_quota or bool(intent.get("avatar_quota_budget"))
        add("avatar_bookends", ok,
            f"intro={intro}, outro={outro}, quota_budget={intent.get('avatar_quota_budget')!r}")
    else:
        add("avatar_bookends", False,
            "both bookend decisions must be an explicit yes/no")

    # 6. Style and narration: DNA must actually declare the chosen capabilities.
    dna = _dna_has(project, intent, root)
    add("style_audio", dna["ok"],
        "DNA declares the requested voice and motion backends" if dna["ok"]
        else "; ".join(dna["problems"]), hints=dna["hints"])

    # 7. Runtime readiness: an approved decision is not an executable run.
    runtime = runtime_readiness(project, intent, root)
    add("runtime_readiness", runtime["ok"], runtime["detail"],
        problems=runtime["problems"])

    # 8. Pre-copy research: reading the project, verifying authoritative
    # sources, an outline, an evidence list and a signed boundary statement
    # must all exist before copy is authored. No force switch.
    research = _preresearch_state(project)
    add("precopy_research", research["ok"],
        "research approved and fingerprint current" if research["ok"]
        else f"{research['state']}: {research['detail']} | {research['remedy']}")

    # 9. Creator POV grill (AGENTS.md rule #13), mandatory for VIDEO only when
    # the workflow declares it. Missing or stale owner answers block copy.
    if _requires_creator_grill_video(project, root):
        from contentops.workflow import creator_grill

        try:
            grill = creator_grill.check_creator_grill(project, research_project=project)
        except Exception as exc:  # noqa: BLE001 - unreadable signature blocks production
            grill = {"ok": False, "status": "UNREADABLE", "blockers": [str(exc)]}
        add("creator_grill", grill.get("ok") is True,
            "creator POV grill signed and current" if grill.get("ok") is True
            else f"{grill.get('status') or 'BLOCKED'}: "
                 + "; ".join(str(item) for item in grill.get("blockers") or []),
            grill_status=grill.get("status"))

    ok = all(row["ok"] for row in results)
    report = {
        "schema": CHECK_SCHEMA, "ok": ok, "project": project.name,
        "checked_at": _now(), "gates": results,
        "intent_sha256": hashlib.sha256(
            (project / INTENT_FILE).read_bytes()).hexdigest() if (
                project / INTENT_FILE).is_file() else None,
        "production_ready": False, "publish_authorized": False,
        "note": "A green preflight is not a production approval or a spend authorization.",
    }
    return report


def require(project: Path, *, root: Path = ROOT) -> Dict[str, Any]:
    """Fail-closed wrapper used by the stable entry point."""
    report = check(project, root=root)
    if not report["ok"]:
        failed = [row["gate"] for row in report["gates"] if not row["ok"]]
        raise GateError("PRODUCTION_GATES_BLOCKED", ", ".join(failed), report)
    return report
