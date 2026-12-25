#!/usr/bin/env python3
"""Read-only account and project route to the single VIDEO production entry.

Both video accounts share make_content -> produce_video -> M5. Their real
evidence, recording permission, duration, composition and skill ownership
remain distinct. A route is preparation, not a production/approval receipt.
Legacy cut builders are historical diagnostics, never alternate producers.

Usage: python scripts/account_route.py <project> --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

SCHEMA = "contentops.account-route/v1"

# Separate account-owned editorial/evidence obligations from executable
# orchestration. No shell/provider command is run by this router.
PREPARATION = {
    "EVIDENCE_LED": [
        "real executed evidence and the account's measured 70% source-time floor",
        "recording only after consented capture preparation, physical crop/redaction and a named rights review",
        "use ingest_recording.py for the reviewed visual derivative, not the raw capture or an old CutPlan",
    ],
    "EXPLANATORY": [
        "documented, claim-bound source facts with original explanatory visuals",
        "manual recording is forbidden; permitted cropped static evidence, code and explanatory motion only",
        "retention, original analysis, display timing and evidence remain independently graded",
    ],
}


def _step(step: str, *args: str, why: str, produces: str = "") -> dict:
    argv = ["python", *args]
    return {"step": step, "argv": argv, "command": " ".join(argv),
            "produces": produces, "why": why}


COMMON_PIPELINE = (
    _step("research-check", "scripts/preresearch.py", "check", "--project", "{project}",
          why="signed current source-first research must be complete before authoring"),
    _step("creator-grill-check", "scripts/creator_grill.py", "check", "--project", "{project}",
          why="the creator's own answers and human confirmation; never invent them"),
    _step("intent", "scripts/make_content.py", "answer", "--project", "{project}",
          "--account", "{account}", "--interactive",
          why="record the current named production choices, separately from copy and media approval",
          produces="receipts/production-intent.json"),
    _step("preflight", "scripts/make_content.py", "check", "--project", "{project}",
          why="all current source/copy/asset/voice/avatar/runtime gates; a blocker stays a blocker"),
    _step("build", "scripts/make_content.py", "run", "--project", "{project}", "--mode", "STRICT",
          why="the only formal VIDEO entry delegates to produce_video/M5 and actual technical/visual QC",
          produces="selected final MP4 + current QC and pending human review"),
    _step("delivery-status", "scripts/video_deliver.py", "status", "--project", "{project}", "--json",
          why="only the current approved version may be packed; never uploads or authorises publication"),
)
MOTHER_PIPELINE = (
    _step("native-target-plan", "scripts/platform_adapt.py", "plan", "--project", "{project}",
          "--json", "--no-write", why="show each declared local target and explicitly unsupported/owner targets"),
    _step("native-target-prepare", "scripts/platform_adapt.py", "prepare", "--project", "{project}", "--json",
          why="after approved source/neutral Bundle, allocate independent platform projects; re-route each child",
          produces="independent native video slots, no copied production approval"),
)
HISTORICAL_ENTRIES = {
    "audio_first_plan.py": "RETIRED_PRODUCER; canonical M5 measures approved narration and cue windows",
    "build_evidence_package.py": "RETIRED_PRODUCER; historical cut/cover/variant builders absent",
    "build_motion_film.py": "RETIRED_PRODUCER; use the current selected motion and SOURCE/ANIMATE M5 chain",
    "recording_plan.py": "historical read-only planning reference; current intake requires a reviewed physical derivative",
    "cut_qc": "historical diagnostic; the current QC owns the technical verdict",
}


class RouteBlocked(Exception):
    """A route that cannot be resolved. The code is the contract, not the prose."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


#: The vendored WeChat workflow. It has no ContentOps account DNA, so its chain is
#: read from the workflow itself rather than derived from `evidence.mode`.
WECHAT_HOME = ROOT / "vendor" / "gzh-thinktank" / "gzh_未来智能"

WECHAT_STEPS: Tuple[Dict[str, str], ...] = (
    {
        "step": "workspace",
        "command": "python {home}/scripts/route_content.py --interactive",
        "why": "writes a confirmed route; the workflow refuses a hand-made article "
               "directory and allocates the workspace itself",
    },
    {
        "step": "init",
        "command": "python {home}/scripts/matrix_init.py --route <route> --title \"<title>\"",
        "why": "allocates THK-YYYYMMDD-NNN-<slug> under the artifact root and seeds "
               "the stage artifacts, all of them deliberately failing",
    },
    {
        "step": "gate",
        "command": "python {home}/scripts/workflow_gate.py --article <dir> --stage <stage> --advance",
        "why": "ten ordered stages; each refuses until its own artifacts and evidence "
               "exist, and publishing stops at a WeChat draft",
    },
    {
        "step": "audit",
        "command": "python {home}/scripts/workspace_audit.py --check",
        "why": "proves the artifact root fits the workspace contract before the "
               "next article is started",
    },
)


def is_wechat_workspace(project: Path) -> bool:
    """A 公众号 artifact root is recognised by its registry, not by its name."""
    return (Path(project) / "registry" / "workspace-index.json").is_file()


def wechat_route(project: Path) -> Dict[str, Any]:
    project_text = Path(project).as_posix()
    steps = []
    home = WECHAT_HOME.relative_to(ROOT).as_posix() if WECHAT_HOME.is_dir() \
        else WECHAT_HOME.as_posix()
    for step in WECHAT_STEPS:
        steps.append({**step, "command": step["command"].replace("{home}", home)})
    warnings = [
        "this is the 公众号 track: its workspace is the artifact root, not a "
        "ContentOps project",
        "set GZH_ARTIFACT_ROOT to the artifact root before running anything",
        "the environment stage needs a local .aws-article/config.yaml; it was never "
        "versioned, and credentials must stay outside the repository",
    ]
    if not WECHAT_HOME.is_dir():
        warnings.append(f"the vendored workflow is missing: {WECHAT_HOME}")
    return {
        "schema": SCHEMA,
        "project": project_text,
        "platform": "wechat_article",
        "account_slug": "x-superplay-future-intelligence",
        "evidence_mode": "WECHAT_ARTICLE",
        "required_evidence_class": "DOCUMENTED",
        "manual_recording": "n/a",
        "duration_s": None,
        "composition": None,
        "pipeline": steps,
        "alternatives": [],
        "skills": [],
        "warnings": warnings,
    }


def declared_account_slug(project: Path) -> Optional[str]:
    from contentops.accounts import project_scalar
    return project_scalar(project, "account_slug") or None


def load_dna(slug: str) -> Dict[str, Any]:
    from contentops.accounts import load_named_account
    try:
        return load_named_account(ROOT, slug)
    except (OSError, ValueError, TypeError) as exc:
        raise RouteBlocked("ACCOUNT_DNA_MISSING", f"no matching trusted DNA for {slug!r}") from None


def route_for(dna: Dict[str, Any]) -> Dict[str, Any]:
    """Pure plan; same canonical driver, distinct account obligations."""
    evidence = dna.get("evidence") or {}
    mode = str(evidence.get("mode") or "")
    if not mode:
        raise RouteBlocked("EVIDENCE_MODE_MISSING",
                           "account declares no VIDEO evidence.mode")
    if mode not in PREPARATION:
        raise RouteBlocked("EVIDENCE_MODE_UNMAPPED",
                           f"{mode!r} has no supported VIDEO route; choose {sorted(PREPARATION)}")
    from contentops.accounts import account_kind, VIDEO, video_duration_range
    from contentops.platforms.video_package import targets, canonical_platform
    from contentops.platforms.adaptation import CORE_VIDEO, unknown_video_declarations
    if account_kind(dna) != VIDEO:
        raise RouteBlocked("VIDEO_ACCOUNT_REQUIRED", "this is not a VIDEO account")
    try:
        span = video_duration_range(dna)
    except ValueError as exc:
        raise RouteBlocked("ACCOUNT_DURATION_REQUIRED", str(exc)) from None
    if evidence.get("manual_recording") != (
            "ALLOWED_CROPPED" if mode == "EVIDENCE_LED" else "FORBIDDEN"):
        raise RouteBlocked("ACCOUNT_RECORDING_POLICY_INVALID", "account evidence and recording policy disagree")
    unknown = unknown_video_declarations(dna)
    if unknown:
        raise RouteBlocked("VIDEO_TARGET_UNSUPPORTED", ",".join(unknown))
    visual = dna.get("visual") or {}
    return {
        "account_slug": dna.get("slug"),
        "evidence_mode": mode,
        "required_evidence_class": evidence.get("required_evidence_class"),
        "manual_recording": evidence.get("manual_recording"),
        "duration_s": list(span),
        "composition": (visual.get("composition") or {}).get("segments"),
        "account_preparation": list(PREPARATION[mode]),
        "pipeline": [dict(step) for step in COMMON_PIPELINE],
        "alternatives": [],
        "historical_reference": dict(HISTORICAL_ENTRIES),
        "video_targets": [{"platform_id": pid,
                           "native_slot_support": "LOCAL_ONLY" if pid in CORE_VIDEO else "UNSUPPORTED",
                           "native_draft_verified": False, "live_platform_verification": "NOT_RUN"}
                          for pid in targets(dna)],
        "role_only_video_targets": [
            {"platform_id": pid, "state": "NEEDS_OWNER_ACTION", "live_platform_verification": "NOT_RUN"}
            for name in (dna.get("platform_roles") or {})
            if (pid := canonical_platform(name))
            and pid not in targets(dna)
        ],
        "skills": [{"step": entry.get("step"), "skill": entry.get("skill"),
                    "script": entry.get("script"), "scope": "editorial_or_stage_reference_not_an_entrypoint"}
                   for entry in dna.get("skill_route") or []],
        "production_ready": False, "publish_authorized": False,
    }


def resolve(project: Path) -> Dict[str, Any]:
    if is_wechat_workspace(project):
        return wechat_route(project)
    from contentops.accounts import read_project_config
    try:
        config = read_project_config(project)
    except (OSError, ValueError, RuntimeError, TypeError):
        if not (project / "project.yaml").is_file():
            raise RouteBlocked("ACCOUNT_SLUG_MISSING", "project.yaml has no declared VIDEO account") from None
        raise RouteBlocked("ACCOUNT_CONFIG_INVALID", "project.yaml is unreadable, linked or ambiguous") from None
    slug = config.get("account_slug")
    if not isinstance(slug, str) or not slug:
        raise RouteBlocked("ACCOUNT_SLUG_MISSING", "project.yaml declares no account_slug")
    brief_path = project / "00_brief/brief.json"
    if brief_path.is_file():
        from contentops.routing.handoff import read_brief
        brief = read_brief(project) or {}
        intent = brief.get("intent") or {}
        if (intent.get("target_pipeline") not in (None, "VIDEO")
                or intent.get("account_id") not in (None, slug)):
            raise RouteBlocked("BRIEF_ACCOUNT_OR_LINE_MISMATCH", "current brief does not belong to this VIDEO account")
    route = route_for(load_dna(slug))
    from contentops.platforms.adaptation import is_video_slot_project, video_slot_context, AdaptationError
    is_slot = is_video_slot_project(project, config)
    if is_slot:
        try:
            context = video_slot_context(project, ROOT)
            if context is None:
                raise AdaptationError("VIDEO_SLOT_UNBOUND")
        except (OSError, ValueError, RuntimeError, TypeError):
            raise RouteBlocked("VIDEO_SLOT_CONTEXT_CHANGED", "current independent slot/mother/Bundle must match") from None
        route["scope"] = "NATIVE_PLATFORM_SLOT"
        route["role_only_video_targets"] = []
        route["video_targets"] = [row for row in route["video_targets"]
                                  if row["platform_id"] == context["platform"]]
    elif config.get("content_bundle") and (project / "00_brief/brief.json").is_file():
        route["scope"] = "MOTHER_PREPARE_NATIVE_SLOTS"
        route["pipeline"] = [dict(step) for step in MOTHER_PIPELINE]
    else:
        route["scope"] = "EXISTING_LOCAL_PROJECT"
    project_text = Path(project).as_posix()
    # Structured argv is the executable contract; quote display paths correctly.
    import subprocess
    for step in route["pipeline"]:
        step["argv"] = [arg.replace("{project}", project_text).replace("{account}", slug)
                        for arg in step["argv"]]
        step["command"] = subprocess.list2cmdline(step["argv"])
        if not (ROOT / step["argv"][1]).is_file():
            raise RouteBlocked("CANONICAL_ROUTE_SCRIPT_MISSING", step["argv"][1])
    route = {"schema": SCHEMA, "project": project_text, **route}
    route["warnings"] = _warnings(route, Path(project))
    return route


def _warnings(route: Dict[str, Any], project: Path) -> List[str]:
    warnings = [
        "This is an account/target plan, not readiness or an instruction to invoke a provider.",
        "Copy, rights, lawful voice inputs, actual QC and named current review remain separate gates.",
        "No current video platform draft/upload/publication is authorized here.",
    ]
    span = route["duration_s"]
    warnings.append(f"account measured duration window {span[0]:.0f}-{span[1]:.0f}s; actual QC must fit it")
    if route["manual_recording"] == "FORBIDDEN":
        warnings.append("manual recording is FORBIDDEN for this account")
    if route["scope"] == "MOTHER_PREPARE_NATIVE_SLOTS":
        warnings.append("prepare each native child, then route that child; do not grade the mother as a platform film")
    elif not (project / "script/lines.json").is_file() and not (project / "script/script.json").is_file():
        warnings.append("script/lines.json or current script/script.json is missing: research and creator review first")
    if not (project / "script/asset-map.json").is_file() and not (project / "sources/assets.json").is_file():
        warnings.append("script/asset-map.json or current sources/assets.json is missing; choose lawful assets and A/B placements")
    return warnings


def _print_route(route: Dict[str, Any]) -> None:
    print(f"account      {route['account_slug']}")
    print(f"evidence     {route['evidence_mode']} "
          f"(required class {route['required_evidence_class']})")
    print(f"recording    {route['manual_recording']}")
    span = route.get("duration_s") or []
    if span:
        print(f"duration     {span[0]}-{span[1]} s")
    segments = route.get("composition") or []
    if segments:
        print("composition  " + ", ".join(
            f"{segment.get('role')} {segment.get('pct')}%" for segment in segments))
    print()
    if route.get("scope"):
        print(f"scope       {route['scope']}")
    for requirement in route.get("account_preparation") or []:
        print(f"  requirement: {requirement}")
    print("pipeline (in order):")
    for index, step in enumerate(route["pipeline"], start=1):
        print(f"  {index}. {step['step']:<13} {step['command']}")
        print(f"     {step['why']}")
    if route["alternatives"]:
        print()
        print("alternatives (not the default):")
        for step in route["alternatives"]:
            print(f"  - {step['step']:<13} {step['command']}")
            print(f"     {step['why']}")
    if route["skills"]:
        print()
        print("creative owners (from the account DNA's skill_route):")
        for entry in route["skills"]:
            print(f"  {str(entry['step']):<22} {entry['skill']}")
    if route["warnings"]:
        print()
        print("warnings:")
        for warning in route["warnings"]:
            print(f"  - {warning}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Resolve a project's account DNA into its production pipeline.")
    parser.add_argument("project", help="project directory, e.g. projects/easel-fi-audio-first")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args()

    try:
        route = resolve(Path(args.project))
    except RouteBlocked as blocked:
        if args.json:
            print(json.dumps({"status": "BLOCKED", "code": blocked.code,
                              "reason": blocked.detail}, ensure_ascii=False, indent=2))
        else:
            print(f"BLOCKED {blocked.code}: {blocked.detail}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(route, ensure_ascii=False, indent=2))
    else:
        _print_route(route)
    return 0


if __name__ == "__main__":
    sys.exit(main())
