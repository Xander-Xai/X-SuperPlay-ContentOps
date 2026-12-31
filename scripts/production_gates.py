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
BGM_POLICIES = ("none", "local-asset", "library")
BGM_OFF_POLICIES = ("none", "local-asset")
NARRATION_CHOICES = ("minimax-clone", "sapi", "existing")
# Issue #550: the selectable engines are the engine registry's names. Any
# registered engine (built-in or declared in config/engines/*.json) can be
# chosen; "none" disables motion. Account DNA is not consulted here.
from contentops.media.engine_registry import registered_names as _registered_engine_names

def motion_choices() -> tuple:
    """Engine names currently registered, plus ``none`` (read at call time)."""
    return tuple(_registered_engine_names()) + ("none",)


# Kept for import-time callers (argparse choices); gate checks call
# motion_choices() so an engine registered after import is selectable too.
MOTION_CHOICES = motion_choices()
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
    dna = root / "config" / "accounts" / f"{slug}.json"
    payload = _read_json(dna)
    if payload is None:
        raise GateError("ACCOUNT_DNA_MISSING", f"no account DNA at {dna}")
    if payload.get("schema") != "contentops.account-dna/v2":
        raise GateError("ACCOUNT_DNA_MALFORMED",
                        f"{dna} is not contentops.account-dna/v2")
    return slug


def _yaml_top_level(text: str, key: str) -> Optional[str]:
    match = re.search(rf"^{re.escape(key)}\s*:\s*(\S.*)?$", text, re.MULTILINE)
    return match.group(1).strip() if match and match.group(1) else (match.group(0) if match else None)


_BGM_LIBRARY_BLOCK = re.compile(
    r"^bgm_library[ \t]*:[^\n]*(?:\n[ \t]+[^\n]*)*\n?", re.MULTILINE)


def _bgm_library_block(intent: Dict[str, Any]) -> str:
    """The single authoritative project.yaml block for the current BGM answer."""
    if intent.get("bgm_policy") == "library":
        track = str(intent.get("bgm_track") or "auto").strip() or "auto"
        return f"bgm_library:\n  enabled: true\n  track: {track}\n"
    return "bgm_library:\n  enabled: false\n"


def _project_yaml_value(project: Path, key: str) -> Optional[str]:
    text = (project / "project.yaml").read_text(encoding="utf-8")
    match = re.search(rf"^{re.escape(key)}\s*:\s*(.+)$", text, re.MULTILINE)
    return match.group(1).strip().strip('"\'') if match else None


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
    """The backend the run will actually use, from the single motion resolver."""
    from contentops.workflow import motion_backend

    decision = motion_backend.resolve_motion_backend(project, root, intent=intent)
    return "none" if decision["disabled"] else decision["effective_backend"]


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
    base_original = original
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
        # Issue #550: an explicit engine is an operator decision. Account DNA
        # no longer refuses or overrides it; only the registry decides whether
        # the name is known (an unknown name fails as ENGINE_UNKNOWN).
        from contentops.media.engine_registry import is_registered, normalize_engine

        normalized = normalize_engine(motion)
        if normalized and not is_registered(normalized):
            raise GateError("ENGINE_UNKNOWN",
                            f"unsupported motion backend {motion!r}; choose one of "
                            f"{motion_choices()}")
    if not re.search(r"^motion\s*:", original, re.MULTILINE):
        # Persist the decision even when it is "none"; otherwise M5 would fall
        # back to account DNA and silently re-enable motion.
        additions.append(f"motion:\n  backend: {motion}")

    # Re-answering must reconcile the existing block: a new library track
    # refreshes it, while none/local-asset disables an older library choice so
    # manual and media_use runs cannot silently keep playing the library track.
    bgm_changed = False
    existing_bgm = _BGM_LIBRARY_BLOCK.search(original)
    policy = intent.get("bgm_policy")
    desired_bgm = None
    if policy == "library" or (policy in BGM_OFF_POLICIES and existing_bgm):
        desired_bgm = _bgm_library_block(intent)
    if desired_bgm is not None:
        if existing_bgm:
            if existing_bgm.group(0) != desired_bgm:
                original = _BGM_LIBRARY_BLOCK.sub(desired_bgm, original, count=1)
                bgm_changed = True
        elif policy == "library":
            additions.append(desired_bgm.rstrip("\n"))

    if not additions and not bgm_changed:
        return {"changed": False, "added": [], "backup": None}

    backup = project / BACKUP_FILE
    backup.parent.mkdir(parents=True, exist_ok=True)
    if not backup.exists():
        backup.write_text(base_original, encoding="utf-8")
    updated = original
    if additions:
        updated = (updated.rstrip() + "\n\n# Added by production_gates.apply_project_config\n"
                   + "\n".join(additions) + "\n")
    path.write_text(updated, encoding="utf-8")
    return {"changed": True, "added": additions,
            "backup": backup.relative_to(project).as_posix()}


def load_intent(project: Path) -> Optional[Dict[str, Any]]:
    payload = _read_json(project / INTENT_FILE)
    if payload is None or payload.get("schema") != SCHEMA:
        return None
    return payload


def recorded_narration_kwargs(project: Path, intent: Optional[Dict[str, Any]],
                              *, root: Path = ROOT) -> Dict[str, Any]:
    """Translate the recorded intent's narration choice into produce kwargs.

    The intent written by ``make_content.py answer`` is the signed record of the
    gate answers. ``make_content.py run`` forwards its narration choice to the
    producer; a direct ``produce_video.py --mode STRICT`` call (the Host
    driver's produce-video step) is handed the same intent, so it must resolve
    the same choice instead of falling back to the account narration profile
    (which would silently pick MiniMax for a project whose intent recorded
    ``existing`` narration). Round 15, Issue #550.
    """
    narration = intent.get("narration") if isinstance(intent, dict) else None
    if narration == "minimax-clone":
        kwargs: Dict[str, Any] = {
            "narration_provider": "minimax",
            "narration_voice": (intent.get("narration_voice")
                                or "founder_primary_v1"),
            "temporary_narration_voice": bool(intent.get("temporary_narration_voice")),
            "cost_budget_cny": float(intent.get("cost_budget_cny") or 0.0),
        }
        if intent.get("narration_model"):
            kwargs["narration_model"] = intent["narration_model"]
        return kwargs
    if narration == "sapi":
        require_narration_provider(intent, project, root=root)
        return {"narration_provider": "sapi"}
    if narration == "existing":
        audio_value = intent.get("narration_audio")
        receipt_value = intent.get("narration_receipt")
        if not (isinstance(audio_value, str) and audio_value.strip()
                and isinstance(receipt_value, str) and receipt_value.strip()):
            raise GateError(
                "NARRATION_EXISTING_INPUT_REQUIRED",
                "narration=existing needs narration_audio and narration_receipt "
                "in the production intent; re-run answer with both")
        audio_path = Path(audio_value).expanduser()
        receipt_path = Path(receipt_value).expanduser()
        if not audio_path.is_absolute():
            audio_path = Path(project) / audio_path
        if not receipt_path.is_absolute():
            receipt_path = Path(project) / receipt_path
        if not audio_path.is_file() or not receipt_path.is_file():
            raise GateError(
                "NARRATION_EXISTING_INPUT_MISSING",
                "narration=existing audio or receipt is missing; the run "
                "cannot prove which script was spoken")
        return {"narration_provider": "existing", "narration_audio": audio_path,
                "narration_receipt": receipt_path}
    raise GateError("NARRATION_INVALID", "no substitute voice will be used")


def write_intent(project: Path, *, account: str, asset_policy: str,
                 avatar_intro: str, avatar_outro: str,
                 avatar_quota_budget: Optional[str], narration: str,
                 motion_backend: str, reviewer: str, opinion: str,
                 bgm_policy: str = "none", bgm_track: Optional[str] = None,
                 narration_audio: Optional[str] = None,
                 narration_receipt: Optional[str] = None,
                 asr_detector: Optional[str] = None,
                 narration_voice: Optional[str] = None,
                 narration_model: Optional[str] = None,
                 temporary_narration_voice: bool = False,
                 cost_budget_cny: Optional[float] = None,
                 root: Path = ROOT) -> Dict[str, Any]:
    """Record the human decisions. This never signs copy review on their behalf."""
    slug = resolve_account(account, root)
    if asset_policy not in ASSET_POLICIES:
        raise GateError("ASSET_POLICY_INVALID", f"choose one of {ASSET_POLICIES}")
    if bgm_policy not in BGM_POLICIES:
        raise GateError("BGM_POLICY_INVALID", f"choose one of {BGM_POLICIES}")
    if bgm_track is not None:
        if not isinstance(bgm_track, str) or not bgm_track.strip():
            raise GateError("BGM_TRACK_INVALID", "name a BGM track id or 'auto'")
        bgm_track = bgm_track.strip()
        if bgm_policy != "library":
            raise GateError("BGM_TRACK_POLICY_CONFLICT",
                            "--bgm-track requires --bgm library")
        if bgm_track != "auto":
            from contentops.media.bgm_library import BgmLibraryError, load_library

            try:
                library = load_library(root / "config" / "media" / "bgm-library.json")
            except BgmLibraryError as exc:
                raise GateError("BGM_LIBRARY_INVALID", str(exc)) from None
            if bgm_track not in {row["id"] for row in library["tracks"]}:
                raise GateError(
                    "BGM_TRACK_UNKNOWN",
                    f"unknown BGM track {bgm_track!r}; choose one of "
                    + ", ".join(row["id"] for row in library["tracks"]))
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
    if narration == "existing":
        # Audio-first / already-recorded narration: the audio and its receipt
        # that binds the text and per-line timings must be named now, or the
        # run cannot prove which script was spoken.
        if not (isinstance(narration_audio, str) and narration_audio.strip()
                and isinstance(narration_receipt, str) and narration_receipt.strip()):
            raise GateError(
                "NARRATION_EXISTING_INPUT_REQUIRED",
                "narration=existing needs --narration-audio and --narration-receipt "
                "(the receipt binds the audio hash, spoken text and line timings)")
        narration_audio = narration_audio.strip()
        narration_receipt = narration_receipt.strip()
    else:
        narration_audio = None
        narration_receipt = None
    # MiniMax clone-voice options (Issue #550 Round 14). A recorded voice is
    # either the verified account clone (``founder_primary_v1``, the default
    # when no voice is named) or an explicitly labelled temporary system voice
    # audition. The two can never be confused, and no other narration choice
    # silently accepts MiniMax-only options.
    if narration_voice is not None:
        if not isinstance(narration_voice, str) or not narration_voice.strip():
            raise GateError("NARRATION_VOICE_INVALID",
                            "--narration-voice needs a non-empty MiniMax voice ID")
        narration_voice = narration_voice.strip()
    if narration_model is not None:
        if not isinstance(narration_model, str) or not narration_model.strip():
            raise GateError("NARRATION_MODEL_INVALID",
                            "--narration-model needs a non-empty model name")
        narration_model = narration_model.strip()
    if not isinstance(temporary_narration_voice, bool):
        raise GateError("NARRATION_TEMPORARY_VOICE_INVALID",
                        "--temporary-narration-voice is a boolean flag")
    if cost_budget_cny is None:
        cost_budget_cny = 0.0
    if (isinstance(cost_budget_cny, bool)
            or not isinstance(cost_budget_cny, (int, float))
            or cost_budget_cny != cost_budget_cny or cost_budget_cny < 0):
        raise GateError("NARRATION_COST_BUDGET_INVALID",
                        "--cost-budget-cny must be a non-negative CNY amount")
    cost_budget_cny = float(cost_budget_cny)
    if narration == "minimax-clone":
        if temporary_narration_voice:
            if not narration_voice or narration_voice == "founder_primary_v1":
                raise GateError(
                    "NARRATION_TEMPORARY_VOICE_REQUIRED",
                    "a temporary system voice needs --narration-voice naming a MiniMax "
                    "system voice; founder_primary_v1 is a clone and can never be "
                    "labelled temporary")
        elif narration_voice and narration_voice != "founder_primary_v1":
            raise GateError(
                "NARRATION_VOICE_NEEDS_TEMPORARY_FLAG",
                "a non-clone MiniMax voice requires --temporary-narration-voice; "
                "ordinary voices are auditions, not production clones")
    elif narration_voice or narration_model or temporary_narration_voice or cost_budget_cny:
        raise GateError(
            "NARRATION_CLONE_OPTIONS_ONLY_FOR_MINIMAX",
            "--narration-voice/--narration-model/--temporary-narration-voice/"
            "--cost-budget-cny only apply to narration=minimax-clone")
    if asr_detector is not None:
        from contentops.media.asr_detector import POLICIES as ASR_DETECTOR_POLICIES
        from contentops.media.asr_detector import DetectorPolicyError, normalize_policy

        try:
            asr_detector = normalize_policy(asr_detector, "--asr-detector")
        except DetectorPolicyError as exc:
            raise GateError(
                "ASR_DETECTOR_POLICY_INVALID",
                f"{exc}; choose one of {', '.join(ASR_DETECTOR_POLICIES)}") from None
    if motion_backend not in motion_choices():
        raise GateError("ENGINE_UNKNOWN", f"choose one of {motion_choices()}")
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
        "bgm_track": bgm_track,
        "avatar_intro": avatar_intro,
        "avatar_outro": avatar_outro,
        "avatar_quota_budget": avatar_quota_budget,
        "narration": narration,
        "narration_audio": narration_audio,
        "narration_receipt": narration_receipt,
        "narration_voice": narration_voice if narration == "minimax-clone" else None,
        "narration_model": narration_model if narration == "minimax-clone" else None,
        "temporary_narration_voice": bool(temporary_narration_voice)
        if narration == "minimax-clone" else False,
        "cost_budget_cny": cost_budget_cny if narration == "minimax-clone" else 0.0,
        "asr_detector": asr_detector,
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


def asset_sufficiency(project: Path) -> Dict[str, Any]:
    """Compare declared visuals with narration beats; never invent assets."""
    assets = _read_json(project / "sources" / "assets.json") or {}
    script = _read_json(project / "script" / "script.json") or {}
    rows = assets.get("assets") if isinstance(assets.get("assets"), list) else []
    lines = script.get("lines") if isinstance(script.get("lines"), list) else []
    missing_ids = sorted({str(line.get("asset_id")) for line in lines
                          if isinstance(line, dict) and line.get("asset_id")}
                         - {str(row.get("id")) for row in rows if isinstance(row, dict)})
    ok = bool(rows) and not missing_ids
    return {"ok": ok, "asset_count": len(rows), "line_count": len(lines),
            "undeclared_asset_ids": missing_ids,
            "detail": "every narration beat has a declared asset" if ok
                      else f"{len(missing_ids)} beat(s) have no declared asset"}


def _citation_links(text: str) -> Dict[str, str]:
    """Inline Markdown source destinations, excluding image links and code blocks."""
    text = re.sub(r"(?ms)^ {0,3}(`{3,}|~{3,}).*?^ {0,3}\1[ \t]*$", "", text)
    text = re.sub(r"(?s)`[^`]*`|<!--.*?-->", "", text)
    return {(match.group(2) or match.group(3)): match.group(1)
            for match in re.finditer(r"(?<!!)\[([^\]\n]+)\]\((?:<([^>\n]+)>|([^)\s>]+))\)", text)}


def _video_source_bytes(
    project: Path, items: List[Dict[str, Any]], root: Path,
) -> Optional[Dict[str, Any]]:
    """Verify current bytes of locally authorized factual VIDEO source IDs only."""
    from contentops.evidence import ClaimLedger, build_artifacts
    from contentops.workflow.m5_source_stages import declared_source_refs
    import yaml

    def reject(state: str, detail: str) -> Dict[str, Any]:
        return {"ok": False, "state": state, "detail": detail}

    try:
        claims_path = project / "script" / "claims.json"
        script = _read_json(project / "script" / "script.json") or {}
        lines = script.get("lines") or []
        bound = {line["claim"] for line in lines if isinstance(line, dict) and line.get("claim")}
        ledger = ClaimLedger.load(claims_path) if claims_path.is_file() else None
        # A historical/no-factual-claim pack remains readable; it does not
        # certify any local source bytes.
        if ledger is None or not ledger.claims:
            if bound:
                return reject("EVIDENCE_LEDGER_MISSING", "claimed VIDEO sources require a current ledger")
            return None
        if bound - ledger.by_id().keys():
            return reject("EVIDENCE_LEDGER_INVALID", "a VIDEO line refers to an unknown claim")
        if any(not claim.artifacts for claim in ledger.claims):
            return reject("EVIDENCE_SOURCE_MISSING", "a VIDEO claim has no local source binding")
        used = {key for claim in ledger.claims for key in claim.artifacts}
        refs = {str(row["id"]): row for row in declared_source_refs(
            project, {"source_refs": _project_refs(project)}, blocked_error=ValueError)}
        for key in sorted(used):
            rows = [item for item in items if item.get("evidence_id") == key]
            if key not in refs or len(rows) != 1:
                return reject("EVIDENCE_SOURCE_MISSING", "a VIDEO source lacks a unique pack and declaration binding")
            digest = rows[0].get("sha256")
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
                return reject("EVIDENCE_SOURCE_INVALID", "a VIDEO source lacks a valid recorded digest")
            digest = digest.lower()
            ref = refs[key]
            # A missing source file is distinct from a malformed ref; check
            # existence before the builder so both states stay separate.
            if all(name in ref for name in ("id", "type", "title", "path", "permission")):
                target = (root / str(ref["path"])).resolve()
                if target.is_relative_to(root.resolve()) and not target.is_file():
                    return reject("EVIDENCE_SOURCE_MISSING", "a declared VIDEO source file is missing")
            # Keep the SourceArtifact builder's permission and repository
            # containment checks; strip the byte/digest pins here so pinned
            # drift on an existing file reports STALE, not INVALID.
            unpinned = {name: value for name, value in ref.items()
                        if name not in ("sha256", "bytes")}
            artifact = build_artifacts([unpinned], repo_root=root)[key]
            if not artifact.evidence_capable:
                return reject("EVIDENCE_SOURCE_INVALID", "a referenced VIDEO source cannot back a claim")
            declared_sha = ref.get("sha256")
            if declared_sha is not None:
                if (not isinstance(declared_sha, str)
                        or not re.fullmatch(r"[0-9a-fA-F]{64}", declared_sha)):
                    return reject("EVIDENCE_SOURCE_INVALID", "a VIDEO source ref has an invalid declared sha256")
                if declared_sha.lower() != artifact.sha256:
                    return reject("EVIDENCE_SOURCE_STALE", "a reviewed VIDEO source differs from the declared sha256")
            declared_bytes = ref.get("bytes")
            if declared_bytes is not None:
                try:
                    expected_bytes = int(declared_bytes)
                except (TypeError, ValueError):
                    return reject("EVIDENCE_SOURCE_INVALID", "a VIDEO source ref has an invalid declared byte count")
                if expected_bytes != artifact.bytes:
                    return reject("EVIDENCE_SOURCE_STALE", "a reviewed VIDEO source differs from the declared byte count")
            if artifact.sha256 != digest:
                return reject("EVIDENCE_SOURCE_STALE", "a reviewed VIDEO source differs from the recorded bytes")
    except (OSError, ValueError, TypeError, AttributeError, KeyError, RuntimeError, yaml.YAMLError):
        return reject("EVIDENCE_SOURCE_INVALID", "the current VIDEO source binding is malformed, unreadable or unresolved")
    return None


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
        # #365: certify the current bytes of locally authorized VIDEO sources
        # before the review/quote checks below; state codes stay distinct.
        source_failure = _video_source_bytes(project, items, root)
        if source_failure is not None:
            return source_failure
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
            if str(item.get("sha256") or "").lower() != artifact.sha256:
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


def _minimax_transport_present(root: Path = ROOT) -> bool:
    """Whether the official MiniMax CLI (``mmx``) resolves on this host.

    Windows npm installs a ``.cmd`` shim, so resolution goes through the one
    sanctioned ``resolve_cli`` (an argv prefix there, a path on POSIX). A gate
    that only checks the key would pass here and then fail after the expensive
    script/assets stages.
    """
    try:
        from contentops.media.transport import resolve_cli

        return bool(resolve_cli())
    except Exception:  # noqa: BLE001 - any discovery failure means "absent"
        return False


def _minimax_credential_class(root: Path = ROOT) -> str:
    """The credential class the provider would actually use; never the value."""
    try:
        from contentops.media.credentials import resolve_credential

        return resolve_credential().credential_class
    except Exception:  # noqa: BLE001 - an unknown class is reported as UNKNOWN
        return "UNKNOWN"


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


def _project_bgm_library(project: Path) -> Optional[Dict[str, Any]]:
    """Read the optional ``bgm_library`` block from project.yaml."""
    try:
        import yaml

        data = yaml.safe_load((project / "project.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return None
    settings = data.get("bgm_library") if isinstance(data, dict) else None
    return settings if isinstance(settings, dict) else None


def runtime_readiness(project: Path, intent: Dict[str, Any],
                      root: Path = ROOT) -> Dict[str, Any]:
    """Can this machine actually execute the capabilities the gates just approved?

    A green decision gate is not an executable run. The 2026-11-12 acceptance run
    passed all six gates and then spent 89 seconds before M5 blocked on a missing
    ASR prerequisite. This gate moves failures forward, before rendering.
    """
    problems: List[str] = []

    for rel in ("script/script.json", "sources/assets.json", "script/claims.json"):
        if not (project / rel).is_file():
            problems.append(f"{rel} is missing")

    minimax_narration: Optional[Dict[str, Any]] = None
    if intent.get("narration") == "minimax-clone":
        if not (_env_has("MINIMAX_SUBSCRIPTION_KEY", root)
                or _env_has("MINIMAX_API_KEY", root)):
            problems.append("narration=minimax-clone requires MINIMAX_SUBSCRIPTION_KEY "
                            "or MINIMAX_API_KEY (neither is configured)")
        else:
            # A configured key is not yet an executable run: the provider needs
            # the official CLI transport and a Subscription-class credential
            # (billing_guard refuses PAYG before any request is made).
            transport_ok = _minimax_transport_present(root)
            credential_class = _minimax_credential_class(root)
            minimax_narration = {
                "transport": "official_cli",
                "transport_resolvable": bool(transport_ok),
                "credential_class": credential_class,
                "temporary_voice": bool(intent.get("temporary_narration_voice")),
                "voice": intent.get("narration_voice") or "founder_primary_v1",
            }
            if not transport_ok:
                problems.append(
                    "MINIMAX_CLI_MISSING: the official MiniMax CLI (mmx) is not "
                    "resolvable on this host; install it with npm install -g mmx-cli")
            if credential_class != "SUBSCRIPTION":
                problems.append(
                    "MINIMAX_CREDENTIAL_NOT_SUBSCRIPTION: the resolved MiniMax "
                    f"credential class is {credential_class}; only a Subscription Key "
                    "(sk-cp-) may narrate, pay-as-you-go is never authorized")
            if intent.get("temporary_narration_voice") and not intent.get("narration_voice"):
                problems.append(
                    "MINIMAX_TEMPORARY_VOICE_UNNAMED: record --narration-voice with "
                    "--temporary-narration-voice")
            if intent.get("narration_voice") == "founder_primary_v1" \
                    and intent.get("temporary_narration_voice"):
                problems.append(
                    "MINIMAX_CLONE_CANNOT_BE_TEMPORARY: founder_primary_v1 is a clone")

    if intent.get("narration") == "existing":
        for key in ("narration_audio", "narration_receipt"):
            value = intent.get(key)
            if not isinstance(value, str) or not value.strip():
                problems.append(
                    f"narration=existing requires {key} in the production intent; "
                    "re-run answer with --narration-audio and --narration-receipt")
                continue
            candidate = Path(value).expanduser()
            if not candidate.is_absolute():
                candidate = project / candidate
            if not candidate.is_file():
                problems.append(f"narration=existing {key} is missing: {value}")

    # Issue #550 / T1: the ASR backcheck is a detector with an explicit policy.
    # An installed local detector (pinned whisper.cpp runtime, faster-whisper or
    # whisper) satisfies the gate; otherwise policy ``auto``/``not-run`` records
    # a NOT_RUN backcheck receipt that requires manual listening, and only
    # policy ``local`` refuses outright. No blanket ONLINE_ASR_BLOCKED.
    asr_state: Optional[Dict[str, Any]] = None
    if intent.get("account_slug"):
        from contentops.media import asr_detector

        try:
            detector_policy = asr_detector.detector_policy(project, intent)
        except ValueError as exc:
            problems.append(f"ASR_DETECTOR_POLICY_INVALID: {exc}")
            detector_policy = None
        if detector_policy is not None:
            detector = asr_detector.probe_local_detector(root)
            asr_state = {
                "policy": detector_policy,
                "detector_available": bool(detector.get("available")),
                "detector": detector.get("kind"),
                "state": ("NOT_RUN" if detector_policy == "not-run"
                          or (not detector.get("available") and detector_policy == "auto")
                          else "DETECTOR_AVAILABLE" if detector.get("available")
                          else "MISSING_REQUIRED"),
            }
            if detector_policy == "local" and not detector.get("available"):
                problems.append(
                    "LOCAL_ASR_DETECTOR_REQUIRED: asr_detector=local but no local ASR "
                    f"detector is installed ({detector.get('detail')})")
            elif not detector.get("available") and detector_policy == "auto":
                asr_state["detail"] = (
                    "no local ASR detector installed; the ASR backcheck will record "
                    "NOT_RUN and manual listening at human review is required")

    from contentops.workflow import motion_backend as resolver
    from contentops.media.animation_backend import HUASHU_BACKENDS

    try:
        decision = resolver.resolve_motion_backend(project, root, intent=intent)
    except ValueError as exc:
        decision = {"effective_backend": None, "disabled": False}
        problems.append("MOTION_BACKEND_BLOCKED:" + str(exc))
    effective_backend = ("none" if decision["disabled"]
                         else decision["effective_backend"])
    if effective_backend and effective_backend.strip().lower() not in MOTION_DISABLED:
        if not (project / "sources" / "source-refs.json").is_file():
            problems.append("a motion backend needs sources/source-refs.json "
                            "(written by brief_to_m5; absent here)")
        if effective_backend in HUASHU_BACKENDS and not _motion_runtime_present(root):
            problems.append("the Huashu motion runtime is not discoverable on this host")
        # Issue #550: a registered shot-spec engine is probed before any spend,
        # through the same registry probe its renderer uses. A missing runtime
        # fails here instead of after narration or other expensive stages.
        from contentops.media import engine_registry as _engines
        engine_spec = _engines.get_engine(effective_backend, root)
        if engine_spec is not None and engine_spec.contract == "shot-spec":
            probe = _engines.probe(engine_spec.name, root)
            if not probe.get("available"):
                problems.append(
                    f"the {engine_spec.name} engine runtime is unavailable: {probe.get('note')}")

    if intent.get("bgm_policy") == "local-asset":
        import os

        lock = os.environ.get("CONTENTOPS_MEDIA_USE_RUNTIME_LOCK") or ""
        if not lock or not Path(lock).is_file():
            problems.append("bgm=local-asset needs CONTENTOPS_MEDIA_USE_RUNTIME_LOCK "
                            "pointing at a verified media-use runtime (RUNBOOK §10)")

    if intent.get("bgm_policy") in BGM_OFF_POLICIES:
        settings = _project_bgm_library(project)
        if settings and settings.get("enabled") is True:
            problems.append(
                f"bgm={intent.get('bgm_policy')} but project.yaml bgm_library is enabled; "
                "re-answer to disable the library or select --bgm library")

    if intent.get("bgm_policy") == "library":
        from contentops.media.bgm_library import (
            BgmLibraryError,
            load_library,
            resolve_library,
            select_track,
        )

        settings = _project_bgm_library(project)
        track_setting = intent.get("bgm_track") or "auto"
        if settings is None:
            problems.append(
                "bgm=library but project.yaml has no bgm_library block; re-run answer")
            track_setting = None
        elif settings.get("enabled") is not True:
            problems.append("bgm=library but project.yaml bgm_library is disabled")
            track_setting = None
        else:
            track_setting = settings.get("track", track_setting) or "auto"
        if track_setting is not None:
            if not isinstance(track_setting, str):
                problems.append("bgm_library.track must be 'auto' or a catalog track id")
            else:
                try:
                    library = load_library(root / "config" / "media" / "bgm-library.json")
                    resolved = resolve_library(library, root)
                    select_track(resolved, track_id=track_setting)
                except BgmLibraryError as exc:
                    problems.append(
                        f"bgm=library cannot use the local BGM library: {exc.code}: {exc}")

    return {"ok": not problems,
            "state": "OK" if not problems else "RUNTIME_NOT_READY",
            "effective_backend": effective_backend,
            "asr_detector": asr_state,
            **({"minimax_narration": minimax_narration}
               if minimax_narration is not None else {}),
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
    except GateError as exc:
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
    if intent.get("narration") not in NARRATION_CHOICES:
        problems.append("NARRATION_INVALID: this checkout cannot use the recorded narration choice; "
                        "do not substitute another voice")
    if intent.get("narration") == "minimax-clone" and not hints["voice_provider_hint"]:
        problems.append("account DNA has no narration provider_hint for voice clone")
    # Issue #550: account DNA carries visual constraints only (palette, safe
    # area, type size, caption semantics). It no longer has to declare a motion
    # backend and cannot refuse one. An unknown engine name is reported by the
    # resolver as ENGINE_UNKNOWN, not here.
    return {"ok": not problems, "hints": hints, "problems": problems}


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
        ok = slug == intent.get("account_slug") and configured == slug
        add("account", ok,
            f"DNA {slug}; project.yaml account_slug={configured!r}" if ok
            else f"DNA resolves to {slug} but project.yaml has {configured!r}; re-run answer")
    except GateError as exc:
        add("account", False, str(exc))

    # 2. Copy review: hard human gate, independent of the brief-driven exemption.
    review = _copy_review_state(project)
    add("copy_review", review["ok"],
        f"{review['state']}: {review['detail']}" if not review["ok"]
        else "copy review APPROVED and fingerprint current")

    # 2b. Compliance gate (Issue #550 T8): an independent pre-publication
    # checklist (script / narration / visuals / subtitles / comments / publish
    # settings + platform wordlist + AI-content label) that runs after copy
    # review and before delivery. Only brief-driven projects (00_brief/brief.json)
    # or a project carrying compliance/checklist.json are scoped; legacy
    # non-brief fixtures keep their historical gate set.
    try:
        from contentops.compliance import gate as compliance_gate
        if compliance_gate.compliance_scope(project):
            compliance = compliance_gate.evaluate(project, root=root)
            add("compliance", compliance["ok"],
                "compliance gate PASS (6 steps)" if compliance["ok"]
                else f"{compliance['state']}: " + "; ".join(compliance["blockers"][:4]))
    except Exception as exc:  # noqa: BLE001 - a broken gate must fail closed
        add("compliance", False, f"COMPLIANCE_ERROR: {type(exc).__name__}: {str(exc)[:200]}")

    # 3. Evidence links: copy must cite a real link and pinned content.
    evidence = evidence_links(project, root)
    add("evidence_links", evidence["ok"], f"{evidence['state']}: {evidence['detail']}")

    # 4. Asset sufficiency, including the explicit MiniMax consent gate.
    suff = asset_sufficiency(project)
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

    ok = all(row["ok"] for row in results)
    report = {
        "schema": CHECK_SCHEMA, "ok": ok, "project": project.name,
        "checked_at": _now(), "gates": results,
        "checked_narration": intent.get("narration"),
        "intent_sha256": hashlib.sha256(
            (project / INTENT_FILE).read_bytes()).hexdigest() if (
                project / INTENT_FILE).is_file() else None,
        "production_ready": False, "publish_authorized": False,
        "note": "A green preflight is not a production approval or a spend authorization.",
    }
    return report


def require_narration_provider(intent: Optional[Dict[str, Any]],
                               project: Optional[Path] = None,
                               *, root: Path = ROOT) -> None:
    """Refuse the diagnostic SAPI voice for an account-bound production run.

    Non-account projects and explicit offline diagnostics keep SAPI. An
    account-bound project must name a real/authorised provider.
    """
    if not isinstance(intent, dict) or intent.get("narration") != "sapi":
        return
    bound = str(intent.get("account_slug") or intent.get("account") or "").strip()
    if not bound and project is not None:
        path = Path(project) / "project.yaml"
        try:
            if path.is_file():
                bound = str(_project_yaml_value(Path(project), "account_slug") or "").strip()
        except OSError:
            bound = ""
    if not bound:
        return
    raise GateError(
        "NARRATION_SAPI_DIAGNOSTIC_ONLY",
        "SAPI is diagnostic only and cannot narrate an account-bound project; "
        "record a real voice with the answer command: "
        "`python scripts/make_content.py answer --project <project> "
        "--narration minimax-clone ... --confirm` (or re-run `make_content.py "
        "answer --narration minimax-clone`), so the run uses an authorised "
        "narration provider")


def require(project: Path, *, root: Path = ROOT) -> Dict[str, Any]:
    """Fail-closed wrapper used by the stable entry point."""
    report = check(project, root=root)
    if not report["ok"]:
        failed = [row["gate"] for row in report["gates"] if not row["ok"]]
        raise GateError("PRODUCTION_GATES_BLOCKED", ", ".join(failed), report)
    return report
