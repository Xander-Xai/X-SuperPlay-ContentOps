#!/usr/bin/env python3
"""Plan and build local editorial previews for the daily graphic account matrix."""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import re
import shutil
from subprocess import TimeoutExpired
import sys
import tempfile
from collections import Counter

from process_utils import hidden_run, python_executable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.platforms import graphic_specs  # noqa: E402
from contentops.workflow import preresearch, shared_copy  # noqa: E402

SCHEMA = "contentops.graphic-daily/v1"
ACCOUNTS = ("x-superplay-1024", "x-superplay-future-intelligence")
ALIASES = dict(zip(ACCOUNTS, ("1024", "未来智能")))
PLATFORMS = {
    "wechat_article": ("gzh_deliver.py", "articles"),
    "zhihu": ("zhihu_deliver.py", "articles"),
    "csdn": ("csdn_deliver.py", "articles"),
    "juejin": ("juejin_deliver.py", "articles"),
    "toutiao": ("toutiao_deliver.py", "articles"),
    "weibo": ("weibo_deliver.py", "short-form"),
    "x": ("x_deliver.py", "short-form"),
}
ACCOUNT_LOCKED = {"csdn", "weibo"}
COMMON_FILES = ("article.md", "brief.json", "project.yaml", "weibo-post.json", "evidence/evidence-lock.json")
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
CONTENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")


def template(day):
    return {
        "schema": SCHEMA, "day": date.fromisoformat(day).isoformat(),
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
        if row["platform"] == "x" and row["content_id"] and not CONTENT_ID.fullmatch(row["content_id"]):
            raise ValueError("invalid X content ID")
    return rows


def research_for(root, record, account, source):
    path = record["research_project"]
    if not source["reference"].strip() or not record["topic"].strip() or not record["angle"].strip() or not path:
        return {"status": "AWAITING_TOPIC_OR_RESEARCH"}
    project = private_path(root, path)
    report = preresearch.check(project)
    if not report["ok"]:
        return {"status": report["state"]}
    intent = shared_copy.document(project / preresearch.INTENT_FILE)
    if (report["intent_bound_to_brief"] is not True or intent.get("account_id") != account
            or intent.get("topic") != record["topic"] or intent.get("route_mode") != source["mode"]):
        return {"status": "RESEARCH_SCOPE_MISMATCH"}
    evidence = project / preresearch.EVIDENCE_FILE
    return {"status": "APPROVED", "research_sha256": report["artifacts_sha256"],
            "evidence_sha256": shared_copy.digest(shared_copy.read(evidence))}


def target_metadata(project, row):
    platform = row["platform"]
    if platform == "x":
        if not row["content_id"]:
            raise ValueError("set the X content ID")
        return shared_copy.inside(project, f'posts/{row["content_id"]}.json')
    return shared_copy.inside(project, "weibo-post.json" if platform == "weibo" else "brief.json")


def copy_digest(project, row, metadata):
    if row["platform"] == "x":
        copy = metadata["post_copy"]["parts"]
        if not isinstance(copy, list) or not all(isinstance(part, str) for part in copy):
            raise ValueError("invalid X draft text")
        text = "\n".join(copy)
    else:
        if row["platform"] == "weibo":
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
    for account in ACCOUNTS:
        record = manifest["editorial"][account]
        dna_path = f"config/accounts/{account}.json"
        dna = shared_copy.document(shared_copy.inside(root, dna_path))
        if dna.get("slug") != account:
            raise ValueError("editorial account DNA does not match the matrix")
        editorial[account] = {
            **research_for(root, record, account, manifest["source"]),
            "topic": record["topic"], "angle": record["angle"], "dna": dna_path,
            "dna_sha256": shared_copy.digest(shared_copy.read(root / dna_path)), "promise": dna.get("promise"),
        }
    angles = {record["angle"].strip().casefold() for record in editorial.values() if record["angle"].strip()}
    same_angle = len(angles) == 1 and all(record["angle"].strip() for record in editorial.values())
    planned = []
    for row in rows:
        platform, account = row["platform"], row["account"]
        script, role = PLATFORMS[platform]
        blockers = []
        if not (root / "scripts" / script).is_file():
            blockers.append("ADAPTER_UNAVAILABLE")
        elif platform in ACCOUNT_LOCKED and account != ACCOUNTS[0]:
            blockers.append("ADAPTER_LOCKED_TO_1024")
        if editorial[account]["status"] != "APPROVED":
            blockers.append(editorial[account]["status"])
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
                        "status": "BLOCKED" if blockers else "READY_TO_BUILD",
                        "binding": "NAMED" if row["platform_account"].strip() else "UNCONFIRMED"})
    duplicate = Counter((row["platform"], row["copy_sha256"]) for row in planned if row["copy_sha256"])
    for row in planned:
        if duplicate[row["platform"], row["copy_sha256"]] > 1:
            row["blockers"].append("DUPLICATE_ACCOUNT_COPY")
            row["status"] = "BLOCKED"
    return {"schema": SCHEMA, "day": manifest["day"], "source": manifest["source"], "editorial": editorial,
            "targets": planned, "counts": dict(Counter(row["status"] for row in planned)),
            "external_action": "none", "production_ready": False, "publish_authorized": False}


def stage(project, dest, row, common_assets):
    filenames = list(COMMON_FILES) + [target_metadata(project, row).relative_to(project).as_posix()]
    assets = project / "assets"
    if assets.is_dir():
        filenames.extend(path.relative_to(project).as_posix() for path in assets.rglob("*")
                         if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES)
    for name in set(filenames):
        path = shared_copy.inside(project, name)
        if path.is_file():
            target = shared_copy.inside(dest, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
    if common_assets:
        for path in sorted(common_assets.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in IMAGE_SUFFIXES:
                continue
            source = shared_copy.inside(common_assets, path.relative_to(common_assets))
            target = shared_copy.inside(dest, Path("assets/shared") / path.relative_to(common_assets))
            if target.exists():
                raise ValueError("target assets overlap the shared asset namespace")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)


def build_target(root, output, row, common_assets):
    project = private_path(root, row["project"])
    dest = shared_copy.inside(output, f'{row["platform"]}/{row["account"]}')
    dest.mkdir(parents=True)
    stage(project, dest, row, common_assets)
    command = [python_executable(), str(root / "scripts" / row["adapter"])]
    platform = row["platform"]
    if platform == "weibo":
        command.append("pack")
    command += ["--project", str(dest)]
    if platform == "x":
        # x_deliver's execute flag writes the local preview and delivery card.
        command += ["--id", row["content_id"], "--execute"]
    elif platform == "toutiao":
        command.append("--skip-preview-png")
    child = hidden_run(command, cwd=str(root), timeout=120)
    payload = json.loads(child.stdout)
    if not isinstance(payload, dict):
        raise ValueError("adapter returned an invalid receipt")
    status = payload.get("status") or payload.get("verdict")
    if platform == "weibo" and payload.get("ok") is True:
        status = "PACKED"
    previews = sorted(path.relative_to(output).as_posix() for path in dest.rglob("preview*.html") if path.is_file())
    passed = child.returncode == 0 and status in {"DRY_RUN_READY", "PACKED", "DRAFT", "READY", "MANUAL_PACKAGE"} and bool(previews)
    result = dict(row, status="AWAITING_CONTENT_REVIEW" if passed else "BLOCKED",
                  adapter_status=status, adapter_exit=child.returncode, previews=previews,
                  blockers=[] if passed else ["ADAPTER_OR_PREVIEW_FAILED"])
    result["adapter_issues"] = (payload.get("issues") or payload.get("blockers")
                                or (payload.get("audit") or payload.get("validation") or {}).get("blockers") or [])
    return result


def build(root, manifest, role=None):
    report = plan(root, manifest)
    selected = [row for row in report["targets"] if role is None or row["role"] == role]
    if not any(row["status"] == "READY_TO_BUILD" for row in selected):
        return report
    base = shared_copy.inside(root, "projects/_local/daily-graphic")
    base.mkdir(parents=True, exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix=report["day"] + "-", dir=base))
    common = manifest.get("shared_assets_project")
    common_assets = shared_copy.inside(private_path(root, common), "assets") if common else None
    for index, row in enumerate(report["targets"]):
        if row not in selected or row["status"] != "READY_TO_BUILD":
            continue
        try:
            result = build_target(root, output, row, common_assets)
        except (OSError, ValueError, RuntimeError, TimeoutExpired) as exc:
            result = dict(row, status="BLOCKED", blockers=["ADAPTER_EXECUTION_FAILED"], error_type=type(exc).__name__)
        report["targets"][index] = result
    report["output"] = output.relative_to(root).as_posix()
    report["counts"] = dict(Counter(row["status"] for row in report["targets"]))
    shared_copy.write_once(output / "daily-receipt.json", shared_copy.json_bytes(report))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("template").add_argument("--day", required=True)
    sub.add_parser("plan").add_argument("--manifest", required=True)
    run = sub.add_parser("build")
    run.add_argument("--manifest", required=True)
    run.add_argument("--role", choices=("articles", "short-form"))
    args = parser.parse_args()
    try:
        if args.command == "template":
            result = template(args.day)
        else:
            manifest = shared_copy.document(private_path(ROOT, args.manifest))
            result = plan(ROOT, manifest) if args.command == "plan" else build(ROOT, manifest, args.role)
        sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (KeyError, ValueError, OSError) as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
