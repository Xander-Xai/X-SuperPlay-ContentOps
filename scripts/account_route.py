#!/usr/bin/env python3
"""One command that says which production pipeline this project uses, and why.

Why this exists
---------------
Two accounts share this repository and share the receipt/approval substrate. Per
ADR-031 there is exactly one full-episode production route for both of them:

    python scripts/make_content.py check --project <project>
    python scripts/make_content.py run   --project <project> --mode STRICT
    python scripts/video_deliver.py pack --project <project>

The account DNA still differs (``x-superplay-1024`` is ``EVIDENCE_LED`` with a
45--60 s window and a real-source floor; ``x-superplay-future-intelligence`` is
``EXPLANATORY`` with a 30--300 s window), and it still declares a ``skill_route``
table of creative owners. ``skill_route.py`` routes a deliverable to a *skill*;
this routes a *project* to the one ordered producer sequence its account runs.

It is read-only. It resolves the DNA, prints the sequence, and refuses when the
account cannot be resolved or its evidence mode has no declared pipeline. It does
not run anything, does not spend, and never records approval.

Usage
-----
    python scripts/account_route.py projects/easel-fi-audio-first
    python scripts/account_route.py projects/easel-1024-proof --json

Exit codes: 0 route resolved, 1 route refused, 2 usage.
"""

from __future__ import annotations

import argparse
from datetime import date
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

SCHEMA = "contentops.account-route/v1"

#: The single unified production chain every evidence mode runs (ADR-031).
#:
#: ``{project}`` expands to the project path as it was given on the command
#: line. There is no second full-episode route: ``account_route`` never points
#: at the retired M5/Easel producer, the CutPlan evidence packager or the V1
#: fallback.
UNIFIED_V2_PIPELINE: Tuple[Dict[str, str], ...] = (
    {
        "step": "check",
        "command": "python scripts/make_content.py check --project {project}",
        "produces": "production gate report (production-intent, pre-copy research, "
                    "creator grill, copy review, account DNA, ASR policy, "
                    "HyperFrames runtime)",
        "why": "the one official fail-closed preflight: it refuses before any "
               "TTS/ASR call or final/ write",
    },
    {
        "step": "run",
        "command": "python scripts/make_content.py run --project {project} --mode STRICT",
        "produces": "final/<slug>.mp4 + receipts/produce-video.json "
                    "(contentops.produce-video/v2) + receipts/qc-report-<slug>.json + "
                    "receipts/visual-gate.json + pending receipts/human-review.json",
        "why": "the unified HyperFrames 0.10.84 v2 producer on one timeline with "
               "transaction-locked promotion, canonical QC and visual QC; the "
               "episode is not production-ready until a named human signs",
    },
    {
        "step": "deliver",
        "command": "python scripts/video_deliver.py pack --project {project}",
        "produces": "06_delivery/ + receipts/video-delivery.json",
        "why": "packs the exact QC-bound final bytes per platform account DNA; "
               "external upload still needs an operator grant and a current named "
               "human review",
    },
)

#: Which producers an evidence mode implies. ADR-031: both modes resolve to
#: the same single master chain.
PIPELINES: Dict[str, Tuple[Dict[str, str], ...]] = {
    "EVIDENCE_LED": UNIFIED_V2_PIPELINE,
    "EXPLANATORY": UNIFIED_V2_PIPELINE,
}

#: Legitimate variants of a pipeline, never the default. ADR-031 removed every
#: second full-episode route; there is no alternative pipeline.
ALTERNATIVES: Dict[str, Tuple[Dict[str, str], ...]] = {}


class RouteBlocked(Exception):
    """A route that cannot be resolved. The code is the contract, not the prose."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


# Historical external workspaces remain readable. They are not new article projects.
def is_wechat_workspace(project: Path) -> bool:
    """A 公众号 artifact root is recognised by its registry, not by its name."""
    return (Path(project) / "registry" / "workspace-index.json").is_file()


def wechat_route(project: Path) -> Dict[str, Any]:
    project_text = Path(project).as_posix()
    # Preserve detection of an old workspace, not its missing second producer.
    # A workspace index is not an account choice, brief or owner authorization.
    steps = [
        {
            "step": "plan",
            "command": f"python scripts/graphic_daily.py template --day {date.today().isoformat()}",
            "why": "select the real account and a new local target project in the shared graphic workflow",
        },
        {
            "step": "brief",
            "command": "python scripts/graphic_brief.py --help",
            "why": "prepare a native wechat_article brief in the selected project; keep the archive intact",
        },
        {
            "step": "delivery",
            "command": "python scripts/gzh_deliver.py --help",
            "why": "the only production draft entry is gzh_deliver; --help never writes to WeChat",
        },
    ]
    warnings = [
        "Historical WeChat workspace: read-only reference, not a current project; "
        "choose the actual account before production. No login, draft, or publication authorized."
    ]
    return {
        "schema": SCHEMA,
        "project": project_text,
        "platform": "wechat_article",
        "status": "NEEDS_INPUT",
        "missing_inputs": ["CONTENTOPS_TARGET_PROJECT", "GRAPHIC_ACCOUNT"],
        "account_slug": None,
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
    """Read ``account_slug`` from project.yaml.

    One rule for how a project names its account (the policy previously
    mirrored the retired ``cut_qc`` helper), so a project cannot resolve
    differently in two places.
    """
    path = Path(project) / "project.yaml"
    if not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip().startswith("account_slug:"):
            value = line.split(":", 1)[1].strip().strip("'\"")
            return value or None
    return None


def load_dna(slug: str) -> Dict[str, Any]:
    path = ROOT / "config" / "accounts" / f"{slug}.json"
    if not path.is_file():
        raise RouteBlocked("ACCOUNT_DNA_MISSING", str(path))
    return json.loads(path.read_text(encoding="utf-8"))


def route_for(dna: Dict[str, Any]) -> Dict[str, Any]:
    """The pipeline a parsed DNA implies. Pure: no filesystem, no project path."""
    evidence = dna.get("evidence") or {}
    mode = str(evidence.get("mode") or "")
    if not mode:
        raise RouteBlocked("EVIDENCE_MODE_MISSING",
                           f"{dna.get('slug')!r} declares no evidence.mode")
    pipeline = PIPELINES.get(mode)
    if pipeline is None:
        raise RouteBlocked(
            "EVIDENCE_MODE_UNMAPPED",
            f"{dna.get('slug')!r} is {mode!r}, which has no declared pipeline; "
            f"declared modes: {sorted(PIPELINES)}")
    narrative = dna.get("narrative") or {}
    visual = dna.get("visual") or {}
    return {
        "account_slug": dna.get("slug"),
        "evidence_mode": mode,
        "required_evidence_class": evidence.get("required_evidence_class"),
        "manual_recording": evidence.get("manual_recording"),
        "duration_s": narrative.get("target_duration_s"),
        "composition": (visual.get("composition") or {}).get("segments"),
        "pipeline": [dict(step) for step in pipeline],
        "alternatives": [dict(step) for step in ALTERNATIVES.get(mode, ())],
        "skills": [
            {"step": entry.get("step"), "skill": entry.get("skill"),
             "script": entry.get("script")}
            for entry in dna.get("skill_route") or []
        ],
    }


def resolve(project: Path) -> Dict[str, Any]:
    if is_wechat_workspace(project):
        return wechat_route(project)
    slug = declared_account_slug(project)
    if not slug:
        raise RouteBlocked(
            "ACCOUNT_SLUG_MISSING",
            f"{Path(project) / 'project.yaml'} declares no account_slug, so no "
            "pipeline can be chosen; guessing one would be inventing the account")
    route = route_for(load_dna(slug))
    project_text = str(Path(project).as_posix())
    for group in ("pipeline", "alternatives"):
        for step in route[group]:
            step["command"] = step["command"].replace("{project}", project_text)
    route = {"schema": SCHEMA, "project": project_text, **route}
    route["warnings"] = _warnings(route, Path(project))
    return route


def _warnings(route: Dict[str, Any], project: Path) -> List[str]:
    """Facts a caller would otherwise discover after spending money."""
    warnings: List[str] = []
    span = route.get("duration_s")
    if span:
        warnings.append(
            f"the account owns a {float(span[0]):.0f}-{float(span[1]):.0f}s window; "
            "the unified v2 chain records the duration target check against it")
    if route.get("manual_recording") == "FORBIDDEN":
        warnings.append(
            "manual recording is FORBIDDEN for this account; a capture step is not "
            "part of its pipeline")
    for step in route["pipeline"]:
        executable = step["command"].split()
        if len(executable) > 1 and executable[0].startswith("python"):
            script = ROOT / executable[1]
            if not script.is_file():
                warnings.append(f"route names a missing script: {executable[1]}")
    # The producers need inputs this router does not create. Naming them here keeps
    # "the route is right" from being mistaken for "this project is ready".
    script_dir = project / "script"
    for step in route["pipeline"]:
        if "make_content.py run" in step["command"]:
            if not (script_dir / "script.json").is_file():
                warnings.append(
                    "the unified v2 run reads script/script.json, which this project "
                    "does not have; author and approve the script lines before production")
            if not (script_dir / "master.md").is_file():
                warnings.append(
                    "the unified v2 run requires script/master.md, which this project "
                    "does not have; materialize the approved master copy before copy review")
    return warnings


def _print_route(route: Dict[str, Any]) -> None:
    print(f"account      {route['account_slug']}")
    if route.get("status"):
        print(f"status       {route['status']}")
    missing = route.get("missing_inputs") or []
    if missing:
        print(f"missing      {', '.join(missing)}")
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
