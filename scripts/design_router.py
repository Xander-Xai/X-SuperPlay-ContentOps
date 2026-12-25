"""Turn an approved brief into a design plan (audience, duration, strategy, route).

This is the missing S4 seam between a brief and the script/renderer. It reads
only local JSON, refuses an unapproved brief, and writes one plan document. It
never contacts a source, a provider or a platform.

Usage:
    python scripts/design_router.py --brief <brief.json> --account <account.json> \
        --platform douyin --target-sec 40 --line-count 7 [--out plan.json]

What is not claimed
-------------------
A design plan is not a script and not an approval. The copy review and the
human gate remain after it.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.workflow.audience import plan_audience, validate_audience  # noqa: E402
from contentops.workflow.contract import WorkflowError  # noqa: E402
from contentops.workflow.copy_strategy import choose_strategy, validate_strategy  # noqa: E402
from contentops.workflow.duration import plan_duration, validate_duration  # noqa: E402
from contentops.workflow.platform import constraints_for, validate_target  # noqa: E402
from contentops.routing import handoff  # noqa: E402

SCHEMA = "contentops.design-plan/v1"

#: Markers a legacy brief may use to declare that its approval was automated.
_AUTOMATION_MARKERS = ("automation", "acceptance", "router-e2e")


def _require_human_approval(brief: Dict[str, Any], intent: Dict[str, Any]) -> None:
    """Refuse a brief that no person has approved for production.

    A router brief carries its approval in ``route_context.detail.approval``;
    :func:`contentops.routing.handoff.check` is the authority for the named
    reviewer, the exact content digest and the automation exclusion. Legacy
    briefs that predate that block keep the historical ``approved_by`` guard.
    """
    approval = ((intent.get("route_context") or {}).get("detail") or {}).get("approval")
    if brief.get("schema") == "contentops.content-brief/v1" or isinstance(approval, dict):
        verdict = handoff.check(brief)
        if not verdict["ok"]:
            code = ("BRIEF_AUTOMATION_APPROVAL"
                    if verdict.get("reason") == "AUTOMATION_APPROVAL"
                    else "BRIEF_NOT_APPROVED")
            raise WorkflowError(code, verdict.get("detail", "the brief is not approved"))
        return
    if intent.get("approval_status") not in ("approved", "human_approved"):
        raise WorkflowError(
            "BRIEF_NOT_APPROVED",
            "the brief is not human-approved; an automation approval cannot be designed for production",
        )
    approved_by = str(intent.get("approved_by") or "").strip().lower()
    if approved_by in _AUTOMATION_MARKERS:
        raise WorkflowError("BRIEF_AUTOMATION_APPROVAL",
                            "an automation approval is not a human approval")


def _load(path: Path) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise WorkflowError("DESIGN_READ", f"{path}: {exc}")
    if not isinstance(data, dict):
        raise WorkflowError("DESIGN_READ", f"{path}: expected a JSON object")
    return data


def build_design(*, brief: Dict[str, Any], account: Dict[str, Any], platform: str,
                 target_sec: float, line_count: int) -> Dict[str, Any]:
    intent = brief.get("intent") if isinstance(brief.get("intent"), dict) else {}
    _require_human_approval(brief, intent)

    authority = None
    current_account = intent.get("account_id")
    if brief.get("schema") == "contentops.content-brief/v1" or current_account:
        supplied = account.get("slug") or account.get("account_id")
        if supplied != current_account or intent.get("target_pipeline") != "VIDEO":
            raise WorkflowError("DESIGN_ACCOUNT_OR_LINE_MISMATCH", "approved brief and selected VIDEO account must agree")
        from contentops.accounts import load_named_account, account_kind, VIDEO
        try:
            authority = load_named_account(ROOT, current_account)
            if account_kind(authority) != VIDEO:
                raise ValueError("VIDEO_ACCOUNT_REQUIRED")
        except (OSError, ValueError, TypeError) as exc:
            raise WorkflowError("DESIGN_ACCOUNT_OR_LINE_MISMATCH", str(exc)) from None
    if authority is not None:
        requested_profile = account.get("profile") or {}
        if not isinstance(requested_profile, dict) or requested_profile.get("account_id", current_account) != current_account:
            raise WorkflowError("DESIGN_ACCOUNT_OR_LINE_MISMATCH", "supplied profile belongs to another account")
        # The profile passed by a caller is not an editable authority for a signed brief.
        profile = authority.get("profile") or {}
        account = {**authority, "profile": {**profile, "account_id": current_account}}
    audience = validate_audience(plan_audience(account, brief))
    route = brief.get("route") if isinstance(brief.get("route"), dict) else {}
    strategy = validate_strategy(choose_strategy(
        route.get("mode") or intent.get("route_mode") or "USER_TOPIC",
        intent.get("evidence_status") or "verification_required",
        has_real_material=bool(intent.get("source_artifact_refs")),
    ))
    constraints = constraints_for(platform, ROOT / "config" / "registry" / "platforms.json", account=authority)
    target = validate_target(
        {"aspect_ratio": constraints["aspect_ratio"], "duration_target_sec": target_sec},
        constraints,
    )
    duration = validate_duration(plan_duration(target_sec, line_count))
    return {
        "schema": SCHEMA,
        "brief_id": brief.get("brief_id"),
        "audience": audience,
        "copy_strategy": strategy,
        "platform": constraints,
        "target": target,
        "duration": duration,
        "production_ready": False, "publish_authorized": False,
        "note": "design plan only; actual cue timings, script, native slots and human gate follow",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Design an approved brief into audience/duration/strategy.")
    parser.add_argument("--brief", required=True)
    parser.add_argument("--account", required=True)
    parser.add_argument("--platform", default="douyin")
    parser.add_argument("--target-sec", type=float, default=40.0)
    parser.add_argument("--line-count", type=int, default=7)
    parser.add_argument("--out", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        plan = build_design(
            brief=_load(Path(args.brief)),
            account=_load(Path(args.account)),
            platform=args.platform,
            target_sec=args.target_sec,
            line_count=args.line_count,
        )
    except WorkflowError as exc:
        print(json.dumps({"ok": False, "state": "BLOCKED", "reason": f"{exc.code}: {exc.detail}"},
                         ensure_ascii=False, indent=2))
        return 2
    text = json.dumps(plan, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8")
        print(json.dumps({"ok": True, "out": args.out}, ensure_ascii=False))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
