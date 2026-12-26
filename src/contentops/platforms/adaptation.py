"""One account, several platforms: what each one needs before it will accept the cut.

Why this module exists
----------------------
The repository already knew two things separately. `video_specs` knows what shape a
platform accepts (aspect, duration ceiling, title length, tag count, uploader). The
account DNA knows which platforms an account actually runs, what each one is for, and —
the part that matters most here — whether the account may use manual screen recording at
all.

Nothing joined them. So "adapt this film to the platform" was a human reading two
documents and remembering which account they were in, and the failure mode was silent:
the 16:9 long cut that Bilibili wants was never requested, or a recording-led account's
film was packed against a no-recording account's rules.

This module produces one plan per project: one row per platform, each stating the shape
required, whether the master can satisfy it or a second render is needed, why, and which
recording policy governs it. It plans; it does not render, upload or authorise anything.

Fail-closed rules, in order:

* no `account_slug` → the plan is `BLOCKED`, because there is no default account;
* an account platform with no spec row → `BLOCKED`, not skipped: a platform we cannot
  describe is a platform we cannot pack for;
* a platform the account never declared → refused before it is planned.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from contentops.accounts import (
    account_kind, load_named_account, project_scalar as _project_scalar, read_project_config,
)
from contentops.paths import trusted_project_root
from contentops.platforms import video_specs, video_package

__all__ = [
    "BLOCKED",
    "PLANNED",
    "RECEIPT",
    "SCHEMA",
    "AdaptationError",
    "plan",
    "write_receipt",
    "prepare_video_slots",
    "video_slot_context",
    "is_video_slot_project",
]

SCHEMA = "contentops.platform-adaptation/v1"
RECEIPT = Path("receipts") / "platform-adaptation.json"

PLANNED = "PLANNED"
BLOCKED = "BLOCKED"

#: Account DNA names a platform the way the operator says it; the delivery specs name it
#: the way the uploader does. One place to translate, so a rename cannot silently drop a
#: platform from a plan.
PLATFORM_ALIASES = {
    "xiaohongshu": "xiaohongshu_video",
    "xhs": "xiaohongshu_video",
    "b站": "bilibili",
    "公众号": "gzh",
    "gzh": "gzh",
}

#: Platforms whose delivery is a written piece, not a video. They appear in the plan as
#: `requires_variant` with a text reason, so nobody packs a nine-by-sixteen film for a
#: platform that wants an article.
TEXT_PLATFORMS = {"gzh", "zhihu", "csdn", "juejin", "toutiao", "weibo", "x"}


class AdaptationError(ValueError):
    """The request is malformed (not a verdict about the account or platform)."""


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _canvas(dna: Mapping[str, Any]) -> Dict[str, Any]:
    render = dna.get("render") if isinstance(dna.get("render"), dict) else {}
    canvas = render.get("canvas") if isinstance(render.get("canvas"), dict) else {}
    width = canvas.get("width")
    height = canvas.get("height")
    if isinstance(width, int) and isinstance(height, int):
        orientation = "vertical" if height > width else "horizontal"
        return {"width": width, "height": height, "orientation": orientation}
    # An account that declares no canvas is not given one here: the master's shape is a
    # fact about the account, and inventing 1080x1920 would hide the declaration gap.
    return {}


def _derivative(dna: Mapping[str, Any], platform_id: str) -> Optional[Dict[str, Any]]:
    """The account's own second cut for this platform, wherever the DNA declares it.

    Two accounts in this repository put it in two places — one at ``render.derivative``,
    the other nested under ``render.canvas.derivative``. Reading only one of them made
    the long-cut platform claim it needed no variant, which is the exact silent failure
    this module exists to prevent.
    """
    render = dna.get("render") if isinstance(dna.get("render"), dict) else {}
    canvas = render.get("canvas") if isinstance(render.get("canvas"), dict) else {}
    candidates = [render.get("derivative"), canvas.get("derivative")]
    derivative = next((item for item in candidates if isinstance(item, dict) and item), {})
    if not derivative:
        return None
    if str(derivative.get("platform") or "") != platform_id:
        return None
    width, height = derivative.get("width"), derivative.get("height")
    if not (isinstance(width, int) and isinstance(height, int)):
        return None
    return {"width": width, "height": height,
            "orientation": str(derivative.get("orientation") or
                               ("vertical" if height > width else "horizontal")),
            "mode": str(derivative.get("mode") or "")}


def _aspect(width: int, height: int) -> str:
    from math import gcd

    divisor = gcd(width, height) or 1
    return f"{width // divisor}:{height // divisor}"


def _recording_policy(dna: Mapping[str, Any]) -> Dict[str, str]:
    evidence = dna.get("evidence") if isinstance(dna.get("evidence"), dict) else {}
    permission = str(evidence.get("manual_recording") or "")
    note = ""
    if permission == "FORBIDDEN":
        note = ("本账号禁止手动录屏：该平台的成片必须由矢量/代码画面构成，"
                "录屏素材入场会在 intake 阶段被拒绝。")
    elif permission == "ALLOWED_CROPPED":
        note = ("本账号允许裁切后的录屏作证据：每个录屏片段在 intake 阶段必须给裁切矩形，"
                "并在人审时确认桌面/弹窗/凭据已移除。")
    elif permission:
        note = f"manual_recording={permission} 不在已知取值内，入场阶段会 BLOCKED。"
    else:
        note = "账号未声明 manual_recording，录屏入场会被 BLOCKED。"
    return {"manual_recording": permission or "UNDECLARED", "note": note}


def _row(platform_id: str, *, dna: Mapping[str, Any], master: Mapping[str, Any],
         declared: bool, role: Any, role_status: str) -> Dict[str, Any]:
    """One platform's requirements, or a refusal that says why there is none."""
    spec_id = PLATFORM_ALIASES.get(platform_id, platform_id)
    if spec_id in TEXT_PLATFORMS:
        return {
            "platform_id": platform_id,
            "spec_id": None,
            "declared": declared,
            "role": role,
            "role_status": role_status,
            "kind": "TEXT",
            "requires_variant": True,
            "variant_reason": "该平台收图文，不收这条竖版成片；需要按同一叙事骨架改写。",
            "requirements": ["article-or-graphic"],
            "limits": {},
            "uploader": None,
        }
    if spec_id not in video_specs.platform_ids():
        return {
            "platform_id": platform_id,
            "spec_id": spec_id,
            "declared": declared,
            "role": role,
            "role_status": role_status,
            "kind": "VIDEO",
            "requires_variant": True,
            "variant_reason": f"没有 {spec_id} 的交付规格：无法描述形状就不能打包。",
            "requirements": [],
            "limits": {},
            "uploader": None,
            "blocked": "NO_SPEC",
        }

    rules = video_specs.rules(spec_id)
    requirements = video_specs.requirements(spec_id)
    uploader = video_specs.uploader(spec_id)
    derivative = _derivative(dna, spec_id)
    master_aspect = _aspect(master["width"], master["height"]) if master else ""
    required_aspect = str(rules.get("aspect_required") or "")

    requires_variant = False
    reason = ""
    if derivative:
        requires_variant = True
        if spec_id == "bilibili" and derivative["orientation"] == "horizontal":
            # A blurred-pad carrier is diagnostic, not a native Bilibili cut.
            derivative = {**derivative, "mode": "native_relayout"}
        reason = (f"账号声明该平台用 {derivative['width']}×{derivative['height']} "
                  f"{derivative['orientation']} 派生版（{derivative['mode'] or 'reshaped'}）；"
                  f"主成片 {master_aspect} 不是这一版。")
    elif master_aspect and required_aspect and master_aspect != required_aspect:
        requires_variant = True
        reason = f"主成片 {master_aspect} 与平台要求的 {required_aspect} 不一致。"

    return {
        "platform_id": platform_id,
        "spec_id": spec_id,
        "declared": declared,
        "role": role,
        "role_status": role_status,
        "kind": "VIDEO",
        "requires_variant": requires_variant,
        "variant_reason": reason,
        "canvas": derivative or dict(master),
        "requirements": requirements,
        "limits": {
            "aspect_required": (_aspect(derivative["width"], derivative["height"])
                                if derivative and derivative.get("mode") == "native_relayout" else required_aspect),
            "platform_baseline_aspect": required_aspect,
            "max_duration_s": rules.get("max_duration_s"),
            "max_file_mb": rules.get("max_file_mb"),
            "title_max_hard": rules.get("title_max_hard"),
            "title_max_soft": rules.get("title_max_soft"),
            "desc_max_hard": rules.get("desc_max_hard"),
            "tags_min": rules.get("tags_min"),
            "tags_max": rules.get("tags_max"),
            "hook_max_s": rules.get("hook_max_s"),
            "supports_draft": rules.get("supports_draft"),
        },
        "uploader": {
            "tool": uploader.get("tool"),
            "draft_support": "NONE_VERIFIED",
            "adapter_draft_flag": bool(rules.get("supports_draft")),
            "native_draft_verified": False,
        },
    }


def _platforms_for(dna: Mapping[str, Any]) -> List[str]:
    """Every platform this account delivers to, declared first.

    Roles marked INFRASTRUCTURE are excluded deliberately: GitHub is where the proof
    lives, not somewhere a film is published, and a delivery plan that listed it would
    block on a spec that should not exist.
    """
    roles = dna.get("platform_roles") if isinstance(dna.get("platform_roles"), dict) else {}
    infrastructure = {
        str(name) for name, role in roles.items()
        if isinstance(role, dict) and str(role.get("status") or "") == "INFRASTRUCTURE"
    }
    seen: List[str] = []
    for name in list(dna.get("platforms") or []) + list(dna.get("derived_platforms") or []) \
            + list(roles.keys()):
        text = str(name or "").strip()
        if text and text not in seen and text not in infrastructure:
            seen.append(text)
    return seen


def unknown_video_declarations(dna: Mapping[str, Any]) -> list[str]:
    return sorted({str(p) for p in list(dna.get("platforms") or []) + list(dna.get("derived_platforms") or [])
                   if str(p) and p not in TEXT_PLATFORMS and PLATFORM_ALIASES.get(p, p) not in TEXT_PLATFORMS
                   and video_package.canonical_platform(p) is None})


def plan(project_dir: Path, *, repo_root: Optional[Path] = None,
         platforms: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """Build the per-platform adaptation plan for one project.

    The result is always a receipt payload: a refusal is `BLOCKED` with a reason code,
    never an exception, so a caller cannot mistake "no plan" for "nothing to do".
    """
    project = Path(project_dir).expanduser().resolve()
    root = Path(repo_root).resolve() if repo_root else Path(__file__).resolve().parents[3]
    if trusted_project_root(project, root) is None:
        raise AdaptationError(
            "project directory must stay inside the repository or the configured output root")

    try:
        current_config = read_project_config(project)
        slug = current_config.get("account_slug") or ""
        config_invalid = False
    except (OSError, ValueError, TypeError):
        slug, config_invalid = "", (project / "project.yaml").exists() or (project / "project.yaml").is_symlink()
    base: Dict[str, Any] = {
        "schema": SCHEMA,
        "generated_at": _now(),
        "project": project.name,
        "account": {"slug": slug, "kind": ""},
        "status": BLOCKED,
        "reason_code": "",
        "reason": "",
        "master_canvas": {},
        "recording": {},
        "platforms": [],
        # Planning is never production readiness and never distribution authority.
        "production_ready": False,
        "publish_authorized": False,
        "does_not_claim": "This plan describes what each platform requires. It does not "
                          "render, upload, approve a cut, or authorise publication.",
    }
    if config_invalid:
        base.update(reason_code="ACCOUNT_CONFIG_INVALID", reason="项目配置不可读或账号声明有歧义。")
        return base
    if not slug:
        base.update(reason_code="ACCOUNT_UNANNOUNCED",
                    reason="project.yaml 未声明 account_slug；没有账号 DNA 就没有平台清单。")
        return base

    try:
        dna = load_named_account(root, slug)
    except (OSError, ValueError, TypeError):
        base.update(reason_code="ACCOUNT_UNKNOWN", reason="账号 DNA 不存在或身份不匹配。")
        return base
    kind = account_kind(dna)
    base["account"] = {"slug": slug, "kind": kind}
    master = _canvas(dna)
    base["master_canvas"] = master
    base["recording"] = _recording_policy(dna)

    if kind == "x":
        base.update(status=PLANNED, reason_code="TEXT_ACCOUNT",
                    reason="该账号只发 X：一条英文帖 + 一张 16:9 真图，不走视频线。",
                    platforms=[_row("x", dna=dna, master=master, declared=True,
                                    role=(dna.get("platform_roles") or {}).get("x"),
                                    role_status="ACTIVE")])
        return base

    # A child is already a native platform project. It must never advertise
    # the rest of its account's platforms as if the child were a mother.
    config = _yaml(project)
    if is_video_slot_project(project, config):
        try:
            context = video_slot_context(project, root)
            pid = context["platform"]
            if platforms and any(video_package.canonical_platform(name) != pid for name in platforms):
                raise AdaptationError("VIDEO_SLOT_PLATFORM_NOT_DECLARED")
            row = _row(pid, dna=dna, master=master, declared=True, role=None, role_status="DECLARED")
            row.update(requires_variant=False, variant_reason="现有原生平台独立项目",
                       canvas={k:context[k] for k in ("orientation", "resolution", "native_relayout")},
                       account_video_assignment="DECLARED", native_slot_support="LOCAL_ONLY",
                       live_platform_verification="NOT_RUN", native_draft_verified=False)
            from contentops.platforms.video_delivery_ops.inspect import inspect_video_status
            current = inspect_video_status(project, platforms=pid)
            base.update(status=PLANNED, reason_code="NATIVE_SLOT", platforms=[row],
                        current_video=_current_slot_projection(current))
            return base
        except (AdaptationError, OSError, ValueError, TypeError) as exc:
            base.update(status=BLOCKED, reason_code="VIDEO_SLOT_CONTEXT_CHANGED",
                        reason=str(exc))
            return base

    named = _platforms_for(dna)
    requested = [str(item).strip() for item in (platforms or named) if str(item).strip()]
    # The registry names the delivery surface; account DNA can use a natural alias.
    # A role-only video platform is not an assignment to make content there.
    if platforms:
        authoring = set(video_package.targets(dna))
        aliases = {video_package.canonical_platform(n): n for n in named
                   if video_package.canonical_platform(n) in authoring}
        requested = [aliases.get(video_package.canonical_platform(n), n) for n in requested]
    undeclared = [item for item in requested if item not in named or
                  (platforms and video_package.canonical_platform(item) is not None
                   and video_package.canonical_platform(item) not in authoring)]
    if undeclared:
        base.update(reason_code="PLATFORM_NOT_DECLARED",
                    reason=f"这些平台不在账号 {slug} 的声明里：{undeclared}")
        return base

    roles = dna.get("platform_roles") if isinstance(dna.get("platform_roles"), dict) else {}
    rows: List[Dict[str, Any]] = []
    blocked: List[str] = []
    for platform_id in requested:
        role = roles.get(platform_id)
        status = ""
        if isinstance(role, dict):
            status = str(role.get("status") or "")
            role = role.get("role")
        elif isinstance(role, str):
            status = "DECLARED"
        row = _row(platform_id, dna=dna, master=master,
                   declared=platform_id in (dna.get("platforms") or []),
                   role=role, role_status=status)
        if row["kind"] == "VIDEO":
            row["account_video_assignment"] = (
                "DECLARED" if row.get("spec_id") in video_package.targets(dna)
                else "ROLE_ONLY_NOT_ASSIGNED"
            )
            row["native_slot_support"] = (
                "LOCAL_ONLY" if row["account_video_assignment"] == "DECLARED" and row.get("spec_id") in CORE_VIDEO
                else "UNSUPPORTED" if row["account_video_assignment"] == "DECLARED"
                else "NEEDS_OWNER_ACTION"
            )
            row["live_platform_verification"] = "NOT_RUN"
            row["native_draft_verified"] = False
        if row.get("blocked"):
            blocked.append(f"{platform_id}: {row['blocked']}")
        rows.append(row)

    base["platforms"] = rows
    base["video_slots"] = _existing_video_slots(project, root, dna)
    if blocked:
        base.update(reason_code="PLATFORM_UNSUPPORTED", reason="；".join(blocked),
                    status=BLOCKED)
        return base
    base.update(status=PLANNED, reason_code="PLANNED",
                reason=f"账号 {slug} 的 {len(rows)} 个平台各有规格；"
                       f"{sum(1 for r in rows if r['requires_variant'])} 个需要与主成片不同的版本。")
    return base


def write_receipt(project_dir: Path, payload: Mapping[str, Any]) -> Path:
    """Write the plan where a reviewer will look for it. Overwrites the previous plan."""
    project = Path(project_dir).resolve(strict=True)
    from contentops.workflow.m5_transaction import _atomic_json, _dir, _safe
    _dir(project, RECEIPT.parent)
    target = _safe(project, RECEIPT)
    _atomic_json(target, dict(payload))
    return target


# Supported LOCAL native video projects. Kuaishou is specification-only
# (not a registry row); a slot is not an account or a platform API grant.
# YouTube remains unassigned and unsupported for local slot creation.
CORE_VIDEO = {"douyin", "bilibili", "shipinhao", "xiaohongshu_video", "kuaishou"}
SLOT_SCHEMA = "contentops.video-platform-slot/v1"


def _yaml(project: Path) -> dict:
    try:
        return read_project_config(project)
    except (OSError, ValueError, TypeError) as exc:
        raise AdaptationError("VIDEO_SLOT_PROJECT_CONFIG_REQUIRED") from None


def _file(project: Path, relative: str) -> Path:
    """Refuse symlink/junction components of slot-local authorities."""
    from contentops.easel.path_safety import is_linklike

    path = Path(relative)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        raise AdaptationError("VIDEO_SLOT_UNSAFE_SOURCE")
    result = project
    for part in path.parts:
        result = result / part
        if is_linklike(result):
            raise AdaptationError("VIDEO_SLOT_UNSAFE_SOURCE")
    if not result.is_file():
        raise AdaptationError("VIDEO_SLOT_SOURCE_REQUIRED")
    return result


def _source_authority(project: Path, root: Path, config: dict) -> tuple[dict, dict]:
    """Read the same approved router brief and neutral Strategy Bundle gates."""
    import hashlib
    from contentops.routing import handoff as brief_handoff, brief as brief_module
    from contentops.content_kernel.handoff import (
        HandoffError, VIDEO, build_handoff, load_bundle_for_handoff,
    )

    if is_video_slot_project(project, config):
        raise AdaptationError("VIDEO_SLOT_SOURCE_MUST_BE_MOTHER")
    if str(config.get("id") or project.name) != project.name:
        raise AdaptationError("VIDEO_SLOT_MOTHER_ID_CHANGED")
    brief_file = _file(project, "00_brief/brief.json")
    try:
        brief = json.loads(brief_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise AdaptationError("VIDEO_SLOT_APPROVED_BRIEF_REQUIRED") from None
    if brief_module.validate_brief_package(brief):
        raise AdaptationError("VIDEO_SLOT_APPROVED_BRIEF_REQUIRED")
    verdict = brief_handoff.check(brief)
    if ((not verdict.get("ok") and verdict.get("reason") != "EVIDENCE_REQUIRED")
            or (brief.get("intent") or {}).get("account_id") != config.get("account_slug")
            or (brief.get("intent") or {}).get("target_pipeline") != "VIDEO"):
        raise AdaptationError("VIDEO_SLOT_APPROVED_BRIEF_REQUIRED")
    # The existing handoff validates the actual named/digest-bound approval
    # before returning EVIDENCE_REQUIRED. Scaffolding may preserve that
    # pending capture state; production below will still refuse it.
    declared = config.get("content_bundle")
    if (not isinstance(declared, dict) or not declared.get("path")
            or declared.get("platform") or not isinstance(declared.get("source_map"), dict)
            or declared.get("host_capability", "UNVERIFIED") != "UNVERIFIED"):
        # Never erase a blocked formal platform handoff to create a local slot.
        raise AdaptationError("VIDEO_SLOT_NEUTRAL_APPROVED_BUNDLE_REQUIRED")
    raw = Path(str(declared["path"]))
    if raw.is_absolute():
        raise AdaptationError("VIDEO_SLOT_PORTABLE_BUNDLE_REQUIRED")
    from contentops.easel.path_safety import is_linklike
    local = project / raw
    bundle_file = (_file(project, str(raw)) if local.exists() or is_linklike(local)
                   else _file(root, str(raw)))
    try:
        bundle = load_bundle_for_handoff(bundle_file)
        authority = build_handoff(
            bundle, declared.get("account"), VIDEO, project_slug=project.name,
            source_map=declared["source_map"], bundle_path=bundle_file,
            repo_root=root, project_dir=project,
            host_capability=declared.get("host_capability", "UNVERIFIED"),
        )
    except HandoffError as err:
        raise AdaptationError("VIDEO_SLOT_BUNDLE_" + err.code) from None
    if authority["blockers"]:
        raise AdaptationError("VIDEO_SLOT_BUNDLE_BLOCKED")
    return {"account": config.get("account_slug"), "source_project": project.name,
            "brief_sha256": hashlib.sha256(brief_file.read_bytes()).hexdigest(),
            "brief_evidence_state": "READY" if verdict.get("ok") else "EVIDENCE_REQUIRED",
            "bundle_id": authority["bundle_id"], "bundle_sha256": authority["bundle_sha256"],
            "bundle_account": authority["account"], "source_map": authority["source_map"]}, bundle


def _slot_spec(dna: dict, platform: str) -> dict:
    allowed = set(video_package.targets(dna))
    if platform not in allowed:
        raise AdaptationError("VIDEO_SLOT_PLATFORM_NOT_DECLARED")
    if platform not in CORE_VIDEO:
        raise AdaptationError("VIDEO_SLOT_PLATFORM_UNSUPPORTED")
    row = _row(platform, dna=dna, master=_canvas(dna), declared=True,
               role=None, role_status="")
    canvas = row.get("canvas") or {}
    width, height = canvas.get("width"), canvas.get("height")
    orientation = canvas.get("orientation")
    if platform == "bilibili" and (width, height, orientation) == (1920, 1080, "horizontal"):
        native = True
    elif (width, height, orientation) == (1080, 1920, "vertical"):
        native = False
    else:
        raise AdaptationError("VIDEO_SLOT_CANVAS_NOT_SUPPORTED")
    return {"platform": platform, "orientation": orientation,
            "resolution": f"{width}x{height}", "aspect_ratio": _aspect(width, height),
            "native_relayout": native}


def _slot_name(source: str, spec: dict) -> str:
    from new_project import SLUG_RE
    slug = f"{source}-{spec['platform'].replace('_', '-')}-{spec['orientation']}"
    if not SLUG_RE.fullmatch(source) or not SLUG_RE.fullmatch(slug):
        raise AdaptationError("VIDEO_SLOT_SLUG_INVALID")
    return slug


def is_video_slot_project(project: Path, config: dict) -> bool:
    """Recognize an allocated slot even if its local marker was removed.

    The deterministic existing adaptation index and reserved Bundle snapshot
    are independent allocation evidence, not substitutes for the required
    current marker. Unrelated legacy projects remain on their old gates.
    """
    if "video_slot" in config:
        return True
    declaration = config.get("content_bundle") or {}
    if ((project / "00_brief/shared-content-bundle.json").exists()
            or (isinstance(declaration, dict)
                and declaration.get("path") == "00_brief/shared-content-bundle.json")):
        return True
    from contentops.easel.path_safety import is_linklike
    for pid in CORE_VIDEO:
        for orientation in ("vertical", "horizontal"):
            suffix = f"-{pid.replace('_', '-')}-{orientation}"
            if not project.name.endswith(suffix):
                continue
            source_name = project.name[:-len(suffix)]
            if not source_name:
                continue
            source = project.parent / source_name
            if is_linklike(source):
                continue
            try:
                data = json.loads(_file(source, RECEIPT.as_posix()).read_text(encoding="utf-8"))
                row = (data.get("video_slots") or {}).get(pid) or {}
                if row.get("project_slug") == project.name:
                    return True
            except (AdaptationError, OSError, ValueError, TypeError, AttributeError):
                continue
    return False


def video_slot_context(project: Path, root: Path) -> Optional[dict]:
    """The current same-account/episode/Bundle authority of a normal child.

    Missing or changed mother/child input blocks production and handoff;
    a previously signed final never makes the slot authoritative.
    """
    import hashlib
    from contentops.easel.path_safety import is_linklike
    from contentops.content_kernel.handoff import bundle_digest, load_bundle_for_handoff, HandoffError

    config = _yaml(project)
    marker = config.get("video_slot")
    if marker is None:
        if is_video_slot_project(project, config):
            raise AdaptationError("VIDEO_SLOT_MARKER_REQUIRED")
        return None
    from new_project import SLUG_RE
    source_name = marker.get("source_project") if isinstance(marker, dict) else None
    if not isinstance(source_name, str) or not SLUG_RE.fullmatch(source_name) or source_name == project.name:
        raise AdaptationError("VIDEO_SLOT_MOTHER_INVALID")
    source = project.parent / source_name
    if (is_linklike(source) or not source.is_dir()
            or trusted_project_root(source, root) is None
            or trusted_project_root(project, root) is None):
        raise AdaptationError("VIDEO_SLOT_MOTHER_REQUIRED")
    mother = _yaml(source)
    authority, _ = _source_authority(source, root, mother)
    account = authority["account"]
    if not isinstance(account, str) or not SLUG_RE.fullmatch(account):
        raise AdaptationError("VIDEO_SLOT_ACCOUNT_INVALID")
    dna = load_named_account(root, account)
    spec = _slot_spec(dna, marker.get("platform"))
    expected = {"schema": SLOT_SCHEMA, **authority, **spec}
    if (marker != expected or config.get("account_slug") != account
            or config.get("id") != project.name or project.name != _slot_name(source_name, spec)
            or (config.get("target") or {}).get("platform_primary") != spec["platform"]
            or any((config.get("target") or {}).get(key) != value for key, value in spec.items()
                   if key != "orientation")):
        raise AdaptationError("VIDEO_SLOT_CONTEXT_CHANGED")
    if hashlib.sha256(_file(project, "00_brief/brief.json").read_bytes()).hexdigest() != authority["brief_sha256"]:
        raise AdaptationError("VIDEO_SLOT_BRIEF_CHANGED")
    declaration = config.get("content_bundle")
    expected_declaration = {"path": "00_brief/shared-content-bundle.json",
                            "account": authority["bundle_account"], "source_map": authority["source_map"]}
    if declaration != expected_declaration:
        raise AdaptationError("VIDEO_SLOT_BUNDLE_DECLARATION_CHANGED")
    try:
        local_bundle = load_bundle_for_handoff(_file(project, expected_declaration["path"]))
    except HandoffError:
        raise AdaptationError("VIDEO_SLOT_BUNDLE_INVALID") from None
    if bundle_digest(local_bundle) != authority["bundle_sha256"]:
        raise AdaptationError("VIDEO_SLOT_BUNDLE_CHANGED")
    return expected


def _current_slot_projection(current: dict) -> dict:
    """Safe local index of current authority, not a second package or ledger."""
    selection = current.get("video_selection") or {}
    targets = current.get("targets") or []
    return {
        "state": current.get("workflow_stage", "BLOCKED"),
        "next": current.get("next", "核查当前项目阻断"),
        "next_action": current.get("next_action"),
        "reason": current.get("reason"),
        "local_handoff_ready": current.get("local_handoff_ready") is True,
        "video_target": selection.get("target"),
        "video_sha256": current.get("video_sha256"),
        "video_review": current.get("video_review"),
        "quality_evidence": selection.get("quality_evidence"),
        "package_sha256": current.get("package_sha256"),
        "publication_state": (targets[0].get("publication") or {}).get("state", "UNKNOWN") if len(targets)==1 else "UNKNOWN",
        "metrics_state": (targets[0].get("metrics") or {}).get("state", "UNKNOWN") if len(targets)==1 else "UNKNOWN",
        "production_ready": False, "publish_authorized": False,
    }


def _existing_video_slots(project: Path, root: Path, dna: dict) -> dict:
    from contentops.easel.path_safety import is_linklike
    from contentops.platforms.video_delivery_ops.inspect import inspect_video_status
    slots = {}
    for platform in video_package.targets(dna):
        try:
            spec = _slot_spec(dna, platform)
            slug = _slot_name(project.name, spec)
        except AdaptationError as exc:
            slots[platform] = {"platform": platform, "state": "UNSUPPORTED",
                               "reason": str(exc), "production_ready": False,
                               "publish_authorized": False,
                               "next": "当前目标没有受支持的原生分槽；不得静默忽略或自动投递"}
            continue
        child = project.parent / slug
        if not child.exists() and not is_linklike(child):
            continue
        entry = {"project_slug": slug, "platform": platform, **spec,
                 "state": "BLOCKED", "production_ready": False, "publish_authorized": False,
                 "next": "核查当前独立视频项目",
                 "delivery_receipt": "receipts/video-delivery.json"}
        try:
            context = video_slot_context(child, root)
            if context is None:
                raise AdaptationError("VIDEO_SLOT_UNBOUND")
            current = inspect_video_status(child, platforms=platform)
            entry.update(_current_slot_projection(current))
        except (AdaptationError, OSError, ValueError, TypeError):
            entry.update(state="BLOCKED", next="核对已有槽；母源变化则创建新版本")
        slots[platform] = entry
    return slots


def prepare_video_slots(project: Path, *, root: Path, platforms: Optional[Sequence[str]] = None) -> dict:
    """Scaffold one independent native cutting project per selected video target.

    The approved brief and approved neutral Bundle are the shared input, not
    a platform/film approval. No rights, copy, render, provider, QC or human
    review receipt is copied. Existing slot projects are never overwritten.
    """
    import tempfile
    import yaml
    from new_project import create_project
    from contentops.easel.path_safety import is_linklike
    from contentops.workflow.m5_transaction import packaging
    from contentops.media.checkout_guard import ensure_writable_checkout

    project = Path(project).resolve(strict=True)
    root = Path(root).resolve()
    if trusted_project_root(project, root) is None:
        raise AdaptationError("VIDEO_SLOT_UNTRUSTED_PROJECT")
    ensure_writable_checkout(project, repo_root=root)
    with packaging(project, write=True):
        config = _yaml(project)
        authority, bundle = _source_authority(project, root, config)
        account = authority["account"]
        from new_project import SLUG_RE
        if not isinstance(account, str) or not SLUG_RE.fullmatch(account):
            raise AdaptationError("VIDEO_SLOT_ACCOUNT_INVALID")
        dna = load_named_account(root, account)
        if not platforms:
            unknown = unknown_video_declarations(dna)
            if unknown:
                raise AdaptationError("VIDEO_SLOT_PLATFORM_UNSUPPORTED: " + ",".join(unknown))
        requested = list(dict.fromkeys(video_package.canonical_platform(p) for p in platforms)) if platforms else list(video_package.targets(dna))
        if not requested:
            raise AdaptationError("VIDEO_SLOT_NO_CORE_TARGETS")
        # Validate the entire requested group before writing any new slot.
        specifications = []
        for platform in requested:
            spec = _slot_spec(dna, platform)
            child = project.parent / _slot_name(project.name, spec)
            marker = {"schema": SLOT_SCHEMA, **authority, **spec}
            if is_linklike(child):
                raise AdaptationError("VIDEO_SLOT_EXISTING_PROJECT_UNSAFE")
            if child.exists() and video_slot_context(child, root) != marker:
                raise AdaptationError("VIDEO_SLOT_EXISTING_PROJECT_CONFLICT")
            specifications.append((child, marker, spec))

        for child, marker, spec in specifications:
            if child.exists():
                continue
            (project / "work").mkdir(exist_ok=True)
            # Publish the completed scaffolding as a directory, rather than
            # expose the legacy default target to a concurrent producer.
            with tempfile.TemporaryDirectory(prefix="slot-", dir=project / "work") as temporary:
                staged = create_project(root, child.name, title=str(config.get("title") or project.name),
                                        account_slug=account, projects_dir=Path(temporary))
                cfg = _yaml(staged)
                cfg["target"] = {**cfg["target"], **{k: v for k, v in spec.items() if k != "orientation"},
                                 "platform_primary": spec["platform"]}
                cfg["video_slot"] = marker
                cfg["content_bundle"] = {
                    "path": "00_brief/shared-content-bundle.json",
                    "account": authority["bundle_account"], "source_map": authority["source_map"]}
                (staged / "project.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False),
                                                      encoding="utf-8")
                brief_dir = staged / "00_brief"
                brief_dir.mkdir()
                (brief_dir / "brief.json").write_bytes(_file(project, "00_brief/brief.json").read_bytes())
                (brief_dir / "shared-content-bundle.json").write_text(
                    json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
                if _source_authority(project, root, _yaml(project))[0] != authority:
                    raise AdaptationError("VIDEO_SLOT_MOTHER_CHANGED_DURING_PREPARATION")
                if child.exists() or is_linklike(child):
                    raise AdaptationError("VIDEO_SLOT_EXISTING_PROJECT_CONFLICT")
                staged.rename(child)
        result = plan(project, repo_root=root)
        write_receipt(project, result)
        return result


def require_video_slot_inputs(project: Path, root: Path) -> Optional[dict]:
    """New slot projects must not silently enter the historical ungated path."""
    marker = video_slot_context(project, root)
    if marker is None:
        return None
    if marker["brief_evidence_state"] != "READY":
        raise AdaptationError("VIDEO_SLOT_EVIDENCE_REQUIRED")
    from contentops.workflow import creator_grill, preresearch
    try:
        preresearch.require(project)
        creator_grill.require_creator_grill(project, research_project=project)
    except (preresearch.PreresearchError, creator_grill.CreatorGrillError):
        raise AdaptationError("VIDEO_SLOT_RESEARCH_AND_CREATOR_GRILL_REQUIRED") from None
    return marker
