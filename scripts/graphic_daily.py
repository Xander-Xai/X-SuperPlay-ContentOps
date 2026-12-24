#!/usr/bin/env python3
"""Read-only editorial planning for the daily graphic account matrix."""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import re
import sys
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.platforms import graphic_brief, graphic_specs  # noqa: E402
import console_io  # noqa: E402
from contentops.workflow import creator_grill, preresearch, shared_copy  # noqa: E402

SCHEMA = "contentops.graphic-daily/v1"
ACCOUNTS = ("x-superplay-1024", "x-superplay-future-intelligence")
ALIASES = dict(zip(ACCOUNTS, ("1024", "未来智能")))
PLATFORMS = {
    "wechat_article": ("gzh_deliver.py", "articles"),
    "zhihu": ("zhihu_deliver.py", "articles"),
    "csdn": ("csdn_deliver.py", "articles"),
    "juejin": ("juejin_deliver.py", "articles"),
    "toutiao": ("toutiao_deliver.py", "articles"),
    "weibo": ("weibo_deliver.py", "headline-article+feed"),
    "x": ("x_deliver.py", "short-form"),
}

CONTENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")


def template(day):
    return {
        "schema": SCHEMA, "day": date.fromisoformat(day).isoformat(),
        "required_gates": ["creator_grill"],
        "source": {"mode": "USER_TOPIC", "reference": ""}, "shared_assets_project": "",
        "editorial": {account: {"topic": "", "angle": "", "research_project": ""} for account in ACCOUNTS},
        "targets": [
            {"platform": platform, "account": account, "platform_account": ALIASES[account], "project": "", "content_id": ""}
            for platform in PLATFORMS for account in ACCOUNTS
        ],
    }


def private_path(root, relative):
    if not isinstance(relative, str):
        raise ValueError("local project path must be a string")
    local = shared_copy.inside(root, "projects/_local")
    path = shared_copy.inside(root, relative)
    if local not in path.parents:
        raise ValueError("daily inputs must be in projects/_local")
    return path


def validate(root, manifest):
    if manifest.get("schema") != SCHEMA:
        raise ValueError("incorrect daily graphic manifest schema")
    required_gates = manifest.get("required_gates", [])
    if (not isinstance(required_gates, list)
            or any(not isinstance(item, str) for item in required_gates)):
        raise ValueError("required_gates must be a list of gate names")
    date.fromisoformat(manifest["day"])
    source = manifest.get("source")
    if (not isinstance(source, dict) or source.get("mode") not in {"USER_TOPIC", "HOTSPOT_DISCOVERY"}
            or not isinstance(source.get("reference"), str)):
        raise ValueError("source requires USER_TOPIC or HOTSPOT_DISCOVERY and a reference")
    shared = manifest.get("shared_assets_project", "")
    if not isinstance(shared, str) or (shared and not (private_path(root, shared) / "assets").is_dir()):
        raise ValueError("shared_assets_project must identify a local project with an assets directory")
    editorial = manifest.get("editorial")
    if not isinstance(editorial, dict) or set(editorial) != set(ACCOUNTS):
        raise ValueError("the manifest needs both editorial accounts")
    for record in editorial.values():
        if not isinstance(record, dict) or any(not isinstance(record.get(k), str) for k in ("topic", "angle", "research_project")):
            raise ValueError("each account needs a separate topic, angle and research_project")
    if not set(PLATFORMS).issubset(graphic_specs.platform_ids()):
        raise ValueError("the daily matrix and platform specifications disagree")
    rows = manifest.get("targets")
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("expected a list of target objects")
    rows = [{"platform_account": "", **row} for row in rows]
    if any(any(not isinstance(row.get(k), str) for k in ("platform", "account", "platform_account", "project", "content_id")) for row in rows):
        raise ValueError("target platform, account, alias, project and content ID must be strings")
    expected = {(platform, account) for platform in PLATFORMS for account in ACCOUNTS}
    positions = {(row["platform"], row["account"]) for row in rows}
    if positions != expected or len(rows) != len(expected):
        raise ValueError("each of the seven platforms needs exactly one target for each editorial account")
    projects, accounts = set(), set()
    for row in rows:
        if row["project"]:
            project = private_path(root, row["project"])
            if any(project == used or project in used.parents or used in project.parents for used in projects):
                raise ValueError("each platform account needs its own target project")
            projects.add(project)
        alias = row["platform_account"].strip()
        if alias:
            key = row["platform"], alias.casefold()
            if key in accounts:
                raise ValueError("distinct platform accounts need distinct aliases")
            accounts.add(key)
        if row["content_id"] and not CONTENT_ID.fullmatch(row["content_id"]):
            raise ValueError("invalid target content ID")
        if "skip_reason" in row and (not isinstance(row["skip_reason"], str)
                                     or not row["skip_reason"].strip()):
            raise ValueError("skip_reason must be a non-empty string")
        for field, required in (("handoff_review", ("reviewer", "copy_sha256", "receipt_sha256")),
                                ("metrics_review", ("reviewer", "post_url"))):
            if field in row:
                review = row[field]
                if not isinstance(review, dict) or any(
                    not isinstance(review.get(name), str) or not review[name].strip() for name in required
                ):
                    raise ValueError(f"{field} is missing required fields")
        if "metrics_review" in row and not isinstance(row["metrics_review"].get("windows"), dict):
            raise ValueError("metrics_review requires window states")
    return rows


def research_for(root, record, account, source, *, require_creator_grill=True):
    path = record["research_project"]
    if not source["reference"].strip() or not record["topic"].strip() or not record["angle"].strip() or not path:
        return {"status": "AWAITING_TOPIC_OR_RESEARCH"}
    project = private_path(root, path)
    report = preresearch.check(project)
    if not (report["ok"] or preresearch.can_co_sign_with_copy(report)):
        return {"status": report["state"]}
    grill = None
    if require_creator_grill:
        grill = creator_grill.check_creator_grill(project, research_project=project)
        if not grill.get("ok"):
            return {
                "status": f"CREATOR_GRILL_{str(grill.get('status') or 'BLOCKED')}",
                "research_state": report.get("state"),
                "creator_grill_state": grill.get("status"),
            }
    intent = shared_copy.document(project / preresearch.INTENT_FILE)
    if (report["intent_bound_to_brief"] is not True or intent.get("account_id") != account
            or intent.get("topic") != record["topic"] or intent.get("route_mode") != source["mode"]):
        return {"status": "RESEARCH_SCOPE_MISMATCH"}
    evidence = project / preresearch.EVIDENCE_FILE
    if report["ok"]:
        return {"status": "APPROVED", "research_sha256": report["artifacts_sha256"],
                "evidence_sha256": shared_copy.digest(shared_copy.read(evidence)),
                "creator_grill_sha256": grill.get("grill_sha256") if grill else None}
    return {"status": "CO_SIGN_WITH_COPY", "research_state": report["state"],
            "research_sha256": report["artifacts_sha256"],
            "evidence_sha256": shared_copy.digest(shared_copy.read(evidence)),
            "creator_grill_sha256": grill.get("grill_sha256") if grill else None}


def target_metadata(project, row):
    platform = row["platform"]
    if platform == "x":
        if not row["content_id"]:
            raise ValueError("set the X content ID")
        return shared_copy.inside(project, f'posts/{row["content_id"]}.json')
    if platform == "weibo":
        brief_path = project / "brief.json"
        post_path = project / "weibo-post.json"
        if brief_path.is_file() and post_path.is_file():
            # Raises AMBIGUOUS_PROJECT_INPUT when the two disagree; the plan
            # records TARGET_COPY_UNREADABLE instead of picking arbitrarily.
            graphic_brief.load_delivery_brief(project, "weibo")
        if brief_path.is_file():
            return shared_copy.inside(project, "brief.json")
        return shared_copy.inside(project, "weibo-post.json")
    return shared_copy.inside(project, "brief.json")


def copy_digest(project, row, metadata):
    if row["platform"] == "x":
        copy = metadata["post_copy"]["parts"]
        if not isinstance(copy, list) or not all(isinstance(part, str) for part in copy):
            raise ValueError("invalid X draft text")
        text = "\n".join(copy)
    else:
        if row["platform"] == "weibo":
            metadata = graphic_brief.brief_to_weibo_post(metadata)
            content_id = metadata.get("content_id") or "weibo-001"
            if not isinstance(content_id, str) or not CONTENT_ID.fullmatch(content_id):
                raise ValueError("invalid Weibo content ID")
            if metadata.get("article_path", "article.md") != "article.md":
                raise ValueError("daily Weibo drafts must use article.md")
            for asset in metadata.get("images") or []:
                shared_copy.inside(project, asset["path"])
            if metadata.get("cover"):
                shared_copy.inside(project, metadata["cover"])
        if metadata.get("cover_art"):
            shared_copy.inside(project, metadata["cover_art"])
        text = shared_copy.read(shared_copy.inside(project, "article.md")).decode("utf-8")
        # A changed Markdown heading or image caption does not make the body distinct.
        text = re.sub(r"(?m)^#{1,6}\s+.*$|!\[[^\]]*\]\([^)]*\)", "", text)
    if not text.strip():
        raise ValueError("empty editorial body")
    normalized = " ".join(text.casefold().split())
    return shared_copy.digest(normalized.encode("utf-8"))


def plan(root, manifest):
    rows = validate(root, manifest)
    editorial = {}
    permissions = {}
    for account in ACCOUNTS:
        record = manifest["editorial"][account]
        dna_path = f"config/accounts/{account}.json"
        try:
            raw = shared_copy.read(shared_copy.inside(root, dna_path))
            dna = json.loads(raw)
            if not isinstance(dna, dict) or dna.get("slug") != account:
                raise ValueError("account mismatch")
        except (OSError, ValueError):
            editorial[account] = {"status": "ACCOUNT_UNAVAILABLE", "angle": record["angle"]}
            permissions[account] = set()
            continue
        roles = dna.get("platform_roles")
        permissions[account] = {
            key for key, role in (roles.items() if isinstance(roles, dict) else ())
            if isinstance(role, dict) and isinstance(role.get("role"), str) and role["role"].strip()
            and role.get("status") in ("ACTIVE", "DERIVED", "EXPERIMENT")
        }
        editorial[account] = {
            **research_for(
                root, record, account, manifest["source"],
                require_creator_grill="creator_grill" in (manifest.get("required_gates") or []),
            ),
            "topic": record["topic"], "angle": record["angle"], "dna": dna_path,
            "dna_sha256": shared_copy.digest(raw), "promise": dna.get("promise"),
        }
    angles = {record["angle"].strip().casefold() for record in editorial.values() if record["angle"].strip()}
    same_angle = len(angles) == 1 and all(record["angle"].strip() for record in editorial.values())
    planned = []
    for row in rows:
        platform, account = row["platform"], row["account"]
        script, role = PLATFORMS[platform]
        blockers = []
        allowed = graphic_brief.allowed_accounts(platform)
        account_allowed = (not allowed) or account in allowed
        if not (root / "scripts" / script).is_file():
            blockers.append("ADAPTER_UNAVAILABLE")
        elif not account_allowed:
            blockers.append("ADAPTER_LOCKED_TO_1024" if tuple(allowed) == (ACCOUNTS[0],)
                            else "ACCOUNT_NOT_ALLOWED")
        if ("gzh" if platform == "wechat_article" else platform) not in permissions[account]:
            blockers.append("PLATFORM_NOT_AUTHORIZED")
        if not row["platform_account"].strip():
            blockers.append("ACCOUNT_BINDING_MISSING")
        ed_status = editorial[account]["status"]
        co_sign_pending = ed_status == "CO_SIGN_WITH_COPY"
        if ed_status not in {"APPROVED", "CO_SIGN_WITH_COPY"}:
            blockers.append(ed_status)
        if same_angle:
            blockers.append("ACCOUNT_ANGLES_IDENTICAL")
        fingerprint = None
        if not row["project"]:
            blockers.append("AWAITING_TARGET_COPY")
        else:
            project = private_path(root, row["project"])
            try:
                metadata = shared_copy.document(target_metadata(project, row))
                fingerprint = copy_digest(project, row, metadata)
            except (KeyError, TypeError, ValueError, OSError):
                blockers.append("TARGET_COPY_UNREADABLE")
            else:
                if metadata.get("account_slug") != account:
                    blockers.append("TARGET_ACCOUNT_MISMATCH")
        planned.append({**row, "role": role, "adapter": script, "blockers": blockers,
                        "copy_sha256": fingerprint,
                        "allowed_accounts": list(allowed),
                        "account_allowed": bool(account_allowed),
                        "status": "SKIPPED" if row.get("skip_reason") else
                        "BLOCKED" if blockers else
                        "READY_FOR_COPY_REVIEW" if co_sign_pending else "READY_TO_BUILD",
                        "binding": "NAMED" if row["platform_account"].strip() else "UNCONFIRMED"})
    duplicate = Counter((row["platform"], row["copy_sha256"]) for row in planned
                        if row["copy_sha256"] and row["status"] != "SKIPPED")
    for row in planned:
        if row["status"] != "SKIPPED" and duplicate[row["platform"], row["copy_sha256"]] > 1:
            row["blockers"].append("DUPLICATE_ACCOUNT_COPY")
            row["status"] = "BLOCKED"
    return {"schema": SCHEMA, "day": manifest["day"], "source": manifest["source"], "editorial": editorial,
            "targets": planned, "counts": dict(Counter(row["status"] for row in planned)),
            "external_action": "none", "production_ready": False, "publish_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("template").add_argument("--day", required=True)
    sub.add_parser("plan").add_argument("--manifest", required=True)
    args = parser.parse_args()
    try:
        if args.command == "template":
            result = template(args.day)
        else:
            manifest = shared_copy.document(private_path(ROOT, args.manifest))
            result = plan(ROOT, manifest)
        console_io.configure_stdio()
        console_io.emit_json(result, indent=2)
        return 0
    except (KeyError, ValueError, OSError, TypeError) as exc:
        console_io.emit_text(f"BLOCKED: {exc}", sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
