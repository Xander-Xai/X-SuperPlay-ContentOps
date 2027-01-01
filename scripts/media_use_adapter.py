#!/usr/bin/env python
"""Operator CLI for the pinned HyperFrames ``media-use`` integration.

This is the only command-line surface the integration adds. It exists so that
every adapter decision can be exercised from a terminal and recorded as a
receipt, rather than living only inside a test. It is deliberately a thin shell:
all policy lives in :mod:`contentops.media.media_use_adapter`.

Exit codes are stable and are part of the contract:

===== =======================================================================
0     the requested operation completed
1     an unexpected failure (I/O, invalid project state, unreadable record)
2     usage error (argparse)
5     BLOCKED: a decision a human must make, or a fail-closed refusal
===== =======================================================================

``5`` is not a bug. A missing network authorization, an unlicensed candidate or
an uninstalled skill are all *expected* outcomes of a fail-closed system, and a
caller needs to tell them apart from a crash.

Safety defaults: no network, no paid provider, no cross-project reuse, and no
provider forced. Each requires its own explicit flag.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.media.media_use_adapter import (  # noqa: E402
    CODE_CLI_FAILED,
    CODE_CROSS_PROJECT_NOT_AUTHORIZED,
    CODE_GENERATED_NOT_IMPORTABLE,
    CODE_HASH_MISMATCH,
    CODE_LICENSE_MISSING,
    CODE_NEEDS_HUMAN_ACTION,
    CODE_NETWORK_NOT_AUTHORIZED,
    CODE_NODE_UNAVAILABLE,
    CODE_PAID_NOT_AUTHORIZED,
    CODE_PATH_ESCAPE,
    CODE_PROVIDER_NOT_AUTHORIZED,
    CODE_SKILL_UNAVAILABLE,
    CODE_TIMEOUT,
    CODE_UNSUPPORTED_TYPE,
    MediaUseAdapter,
    MediaUseAuthorization,
    MediaUseError,
    redact_text,
)
from contentops.media.rights_gate import (  # noqa: E402
    RightsError,
    license_policy,
    validate_declared_asset,
)

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_BLOCKED = 5

CODE_RIGHTS_REVIEW_REQUIRED = "RIGHTS_REVIEW_REQUIRED"

#: Refusals that are policy outcomes rather than defects.
BLOCKED_CODES = {
    CODE_RIGHTS_REVIEW_REQUIRED,
    CODE_NEEDS_HUMAN_ACTION,
    CODE_NETWORK_NOT_AUTHORIZED,
    CODE_PAID_NOT_AUTHORIZED,
    CODE_CROSS_PROJECT_NOT_AUTHORIZED,
    CODE_PROVIDER_NOT_AUTHORIZED,
    CODE_UNSUPPORTED_TYPE,
    CODE_LICENSE_MISSING,
    CODE_GENERATED_NOT_IMPORTABLE,
    CODE_PATH_ESCAPE,
    CODE_HASH_MISMATCH,
    CODE_SKILL_UNAVAILABLE,
    CODE_NODE_UNAVAILABLE,
}

#: The bundled SFX files ship under the Pixabay Content License, not the Apache-2.0
#: licence of the skill's code. The skill's own CREDITS.md is the authority.
SFX_LICENSE = "Pixabay-Content-License"
SFX_ATTRIBUTION = (
    "HyperFrames media-use bundled SFX (Pixabay Content License; "
    "see skills/media-use/audio/assets/sfx/CREDITS.md)"
)


# ---------------------------------------------------------------------------
# output helpers
# ---------------------------------------------------------------------------


def _emit(payload: Mapping[str, Any], code: int) -> int:
    print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
    return code


def _fail(exc: Exception) -> int:
    if isinstance(exc, MediaUseError):
        code = EXIT_BLOCKED if exc.code in BLOCKED_CODES else EXIT_FAILURE
        return _emit(exc.as_dict(), code)
    return _emit(
        {
            "ok": False,
            "code": "UNEXPECTED_FAILURE",
            "message": redact_text(f"{type(exc).__name__}: {exc}"),
        },
        EXIT_FAILURE,
    )


def _ok(payload: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    body: Dict[str, Any] = {"ok": True}
    if payload:
        body.update(payload)
    return body


# ---------------------------------------------------------------------------
# argument plumbing
# ---------------------------------------------------------------------------


def _adapter(args: argparse.Namespace) -> MediaUseAdapter:
    return MediaUseAdapter(
        skill_dir=Path(args.skill_dir) if args.skill_dir else None,
        node=args.node,
        timeout=float(args.timeout),
    )


def _authorization(args: argparse.Namespace) -> MediaUseAuthorization:
    return MediaUseAuthorization(
        allow_network=bool(getattr(args, "allow_network", False)),
        allow_paid=bool(getattr(args, "allow_paid", False)),
        paid_budget=getattr(args, "budget", None),
        allow_cross_project_reuse=bool(getattr(args, "allow_cross_project", False)),
        allowed_providers=tuple(getattr(args, "allowed_provider", None) or ()),
    )


def _project(args: argparse.Namespace) -> Path:
    path = Path(args.project).expanduser()
    return path if path.is_absolute() else (ROOT / path)


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    """Read media-use's own inventory. Never a second asset list of our making."""
    if not path.is_file():
        return []
    records: List[Dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            records.append(item)
    return records


def _find_record(project_dir: Path, record_id: str) -> Dict[str, Any]:
    records = _read_jsonl(project_dir / ".media" / "manifest.jsonl")
    for record in reversed(records):
        if str(record.get("id")) == record_id:
            return record
    raise MediaUseError(
        CODE_CLI_FAILED,
        f"no media-use record with id {record_id!r} in {project_dir / '.media' / 'manifest.jsonl'}. "
        f"Run `adopt` or `resolve` first; this command never invents a record.",
        details={"record_id": record_id},
    )


def _read_json(path: str) -> Dict[str, Any]:
    payload = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise MediaUseError(
            CODE_CLI_FAILED, f"{path} does not contain a JSON object"
        )
    return payload


# ---------------------------------------------------------------------------
# subcommands
# ---------------------------------------------------------------------------


def cmd_status(args: argparse.Namespace) -> int:
    return _emit(_ok({"status": _adapter(args).status().as_dict()}), EXIT_OK)


def cmd_doctor(args: argparse.Namespace) -> int:
    doctor = _adapter(args).doctor()
    payload = _ok({"doctor": doctor.as_dict()})
    # A failed dependency check is a diagnosis, not a crash. It still means a
    # human must act before the affected provider can run.
    return _emit(payload, EXIT_OK if doctor.ok else EXIT_BLOCKED)


def cmd_candidates(args: argparse.Namespace) -> int:
    rows = _adapter(args).candidates(
        args.type,
        project_dir=_project(args),
        intent=args.intent or "",
        consult_global_cache=bool(args.global_cache),
    )
    if args.global_cache and not args.allow_cross_project:
        raise MediaUseError(
            CODE_CROSS_PROJECT_NOT_AUTHORIZED,
            "--global-cache lists another project's material; pass "
            "--allow-cross-project to acknowledge that this is cross-project reuse.",
        )
    return _emit(_ok({"type": args.type, "candidates": [r.as_dict() for r in rows]}), EXIT_OK)


def cmd_resolve(args: argparse.Namespace) -> int:
    resolution = _adapter(args).resolve(
        args.type,
        args.intent or "",
        project_dir=_project(args),
        authorization=_authorization(args),
        provider=args.provider,
    )
    payload = _ok({"resolution": resolution.as_dict()})
    return _emit(payload, EXIT_OK if resolution.importable else EXIT_BLOCKED)


def cmd_adopt(args: argparse.Namespace) -> int:
    rows = _adapter(args).adopt(project_dir=_project(args))
    return _emit(_ok({"adopted": rows, "count": len(rows)}), EXIT_OK)


def cmd_ingest(args: argparse.Namespace) -> int:
    project_dir = _project(args)
    # Same policy as ``import``: copying a file into the project is a direct
    # material import, so choosing this verb must not be a way around the gate.
    _import_rights(project_dir, args.license or "",
                   getattr(args, "rights_review", "") or "",
                   args.attribution or "", False)
    record = _adapter(args).ingest(
        args.type,
        Path(args.source).expanduser(),
        project_dir=project_dir,
        license=args.license,
        attribution=args.attribution or "",
    )
    return _emit(_ok({"record": record}), EXIT_OK)


def _import_rights(project_dir: Path, license_name: str, review: str,
                   attribution: str, synthetic: bool) -> Optional[Dict[str, Any]]:
    """Return the rights block a third-party import must carry.

    Owned licences keep their existing semantics and need no sidecar. A
    third-party licence must point at a review record inside the project, and
    that record is validated by the same rights gate the production chain uses.
    """
    try:
        policy = license_policy(license_name)
    except RightsError as exc:
        raise MediaUseError(CODE_RIGHTS_REVIEW_REQUIRED, str(exc)) from exc
    if not policy["third_party"]:
        return None
    if not review:
        raise MediaUseError(
            CODE_RIGHTS_REVIEW_REQUIRED,
            "a third-party import needs --rights-review pointing at "
            "assets/<id>.rights.json")
    path = Path(review)
    if not path.is_absolute():
        path = project_dir / path
    try:
        relative = path.resolve().relative_to(project_dir.resolve()).as_posix()
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise MediaUseError(
            CODE_RIGHTS_REVIEW_REQUIRED,
            f"the rights review cannot be read inside the project: {exc}") from exc
    block = {
        "schema": "contentops.media-rights/v1",
        "license_id": str(record.get("license_id") or license_name),
        "source_url": str(record.get("source_url") or ""),
        "reviewed_by": str(record.get("reviewed_by") or ""),
        "reviewed_at": str(record.get("reviewed_at") or ""),
        "review_evidence": relative,
        "attribution": attribution or str(record.get("attribution") or ""),
        "synthetic": bool(record.get("synthetic", synthetic)),
    }
    try:
        validate_declared_asset(
            {"permission": "LICENSED", "license": license_name, "rights": block},
            project_dir,
        )
    except RightsError as exc:
        raise MediaUseError(CODE_RIGHTS_REVIEW_REQUIRED, str(exc)) from exc
    return block


def cmd_import(args: argparse.Namespace) -> int:
    project_dir = _project(args)
    _import_rights(project_dir, args.license or "", args.rights_review or "",
                   args.attribution or "", bool(args.synthetic))
    record = (
        _find_record(project_dir, args.record_id)
        if args.record_id
        else _read_json(args.record_file)
    )
    imported = _adapter(args).import_record(
        record,
        project_dir=project_dir,
        kind=args.type,
        license=args.license or "",
        attribution=args.attribution or "",
        role=args.role,
        placement_id=args.placement,
        asset_id_prefix=args.asset_prefix,
        cross_project=bool(args.cross_project),
    )
    return _emit(_ok({"imported": imported.as_dict()}), EXIT_OK)


def cmd_verify(args: argparse.Namespace) -> int:
    result = _adapter(args).verify(
        project_dir=_project(args),
        relative_path=args.path,
        expected_sha256=args.sha256,
    )
    return _emit(_ok({"verification": result.as_dict()}), EXIT_OK if result.ok else EXIT_BLOCKED)


# ---------------------------------------------------------------------------
# parser
# ---------------------------------------------------------------------------


def _common(parser: argparse.ArgumentParser, *, project: bool = True) -> None:
    parser.add_argument("--skill-dir", default=None, help="override the media-use skill directory")
    parser.add_argument("--node", default=None, help="node executable to use")
    parser.add_argument("--timeout", type=float, default=120.0, help="per-invocation timeout, 1..600s")
    if project:
        parser.add_argument("--project", default="projects/media-use-demo", help="project root")


def _auth_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--allow-network", action="store_true", help="authorize network providers")
    parser.add_argument("--allow-paid", action="store_true", help="authorize a paid provider call")
    parser.add_argument("--budget", default=None, help="required with --allow-paid")
    parser.add_argument(
        "--allow-cross-project", action="store_true", help="authorize reuse from another project"
    )
    parser.add_argument(
        "--allowed-provider", action="append", default=[], help="provider permitted this run"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="media_use_adapter",
        description="Pinned HyperFrames media-use integration (fail-closed by default).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("status", help="report skill/node availability")
    _common(p)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("doctor", help="probe local dependencies")
    _common(p)
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("candidates", help="list reusable assets without mutating anything")
    _common(p)
    p.add_argument("--type", required=True)
    p.add_argument("--intent", default="")
    p.add_argument("--global-cache", action="store_true")
    p.add_argument("--allow-cross-project", action="store_true")
    p.set_defaults(func=cmd_candidates)

    p = sub.add_parser("resolve", help="resolve one need, reusing local material first")
    _common(p)
    p.add_argument("--type", required=True)
    p.add_argument("--intent", default="")
    p.add_argument("--provider", default=None)
    _auth_flags(p)
    p.set_defaults(func=cmd_resolve)

    p = sub.add_parser("adopt", help="register files already under <project>/assets")
    _common(p)
    p.set_defaults(func=cmd_adopt)

    p = sub.add_parser("ingest", help="freeze a local file into the project inventory")
    _common(p)
    p.add_argument("--type", required=True)
    p.add_argument("--source", required=True)
    p.add_argument("--license", required=True)
    p.add_argument("--attribution", default="")
    p.add_argument("--rights-review", default="",
                   help="project-relative assets/<id>.rights.json for third-party ingest")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("import", help="turn a media-use record into a ContentOps asset")
    _common(p)
    p.add_argument("--type", required=True)
    p.add_argument("--record-id", default=None)
    p.add_argument("--record-file", default=None)
    p.add_argument("--license", default="")
    p.add_argument("--attribution", default="")
    p.add_argument("--rights-review", default="",
                   help="project-relative assets/<id>.rights.json for third-party imports")
    p.add_argument("--synthetic", action="store_true",
                   help="mark this import as generated/synthetic")
    p.add_argument("--role", default="visual_support")
    p.add_argument("--placement", default=None)
    p.add_argument("--asset-prefix", default="media-use")
    p.add_argument("--cross-project", action="store_true")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("verify", help="check an imported file and its receipt")
    _common(p)
    p.add_argument("--path", required=True, help="project-relative path")
    p.add_argument("--sha256", default=None)
    p.set_defaults(func=cmd_verify)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "import" and not (args.record_id or args.record_file):
        parser.error("import requires --record-id or --record-file")
    try:
        return int(args.func(args))
    except MediaUseError as exc:
        return _fail(exc)
    except FileNotFoundError as exc:
        return _fail(MediaUseError(CODE_CLI_FAILED, str(exc)))
    except Exception as exc:  # noqa: BLE001 - the CLI must report, not traceback
        return _fail(exc)


if __name__ == "__main__":
    sys.exit(main())
