#!/usr/bin/env python3
"""Read-only CLI for WeChat GZH M1 single-account readiness preflight (#521).

Usage:
    python scripts/gzh_m1_readiness.py --account x-superplay-1024 --content-version v1 --json
    python scripts/gzh_m1_readiness.py --account x-superplay-1024 --content-version v1 --input redacted.json --state-root attempts/

Strictly read-only: zero network calls, zero credential reads, zero file writes.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.gzh.m1_readiness import evaluate_m1_readiness, format_readiness  # noqa: E402

MAX_INPUT_BYTES = 10 * 1024 * 1024
ALLOWED_INPUT_KEYS = frozenset({
    "content_rights_source",
    "precopy_research",
    "creator_grill",
    "media_rights_review",
    "execute_grant",
    "draft_attempt_state",
    "live_readback",
    "replay_check",
    "owner_verdict",
    "run_id",
    "commit_sha",
})


def _reject_non_finite(token: str) -> None:
    raise ValueError(f"Non-finite JSON constant rejected: {token}")


def _unique_object_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    data: dict[str, object] = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("input JSON contains duplicate keys")
        data[key] = value
    return data


def _load_redacted_input(path_str: str) -> dict:
    try:
        st = os.lstat(path_str)
    except OSError:
        raise ValueError("input file is missing or unreadable") from None
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        raise ValueError("input file must be a regular non-symlink file")
    if st.st_size > MAX_INPUT_BYTES:
        raise ValueError("input file exceeds 10 MB limit")

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(path_str, flags)
    except OSError:
        raise ValueError("input file cannot be opened safely") from None
    try:
        fst = os.fstat(fd)
        if not stat.S_ISREG(fst.st_mode) or fst.st_size > MAX_INPUT_BYTES:
            raise ValueError("input file failed safety validation")
        if fst.st_ino != st.st_ino or fst.st_dev != st.st_dev:
            raise ValueError("input file changed while opening")
        with os.fdopen(fd, "rb") as handle:
            fd = -1
            raw = handle.read(MAX_INPUT_BYTES + 1)
    except OSError:
        raise ValueError("input file could not be read") from None
    finally:
        if fd >= 0:
            os.close(fd)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("input file exceeds 10 MB limit")

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("input file must be valid UTF-8") from None

    try:
        data = json.loads(
            text,
            object_pairs_hook=_unique_object_pairs,
            parse_constant=_reject_non_finite,
        )
    except ValueError as exc:
        message = str(exc)
        if message.startswith("input JSON ") or message.startswith("Non-finite "):
            raise ValueError(message) from None
        raise ValueError("input file must be valid strict JSON") from None

    if not isinstance(data, dict):
        raise ValueError("input JSON root must be an object")

    unknown = set(data.keys()) - ALLOWED_INPUT_KEYS
    if unknown:
        raise ValueError("input JSON contains unsupported top-level keys")

    return data


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--account", required=True, help="single GZH account slug")
    parser.add_argument("--content-version", required=True, help="exact content version identifier")
    parser.add_argument(
        "--content-rights-source",
        default=None,
        help="rights source label (overrides input JSON field when supplied)",
    )
    parser.add_argument(
        "--input",
        default=None,
        help="path to redacted readiness input JSON (max 10 MB, no symlink)",
    )
    parser.add_argument(
        "--state-root",
        default=None,
        help="optional attempt ledger directory checked read-only",
    )
    parser.add_argument(
        "--run-id",
        default=None,
        help="optional redacted preflight run identifier (overrides input JSON field)",
    )
    parser.add_argument(
        "--commit-sha",
        default=None,
        help="optional 40-hex commit SHA binding (overrides input JSON field)",
    )
    parser.add_argument("--json", action="store_true", help="emit strict JSON report to stdout")
    args = parser.parse_args(argv)

    payload: dict = {}
    if args.input is not None:
        try:
            payload = _load_redacted_input(args.input)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2

    rights_source = (
        args.content_rights_source
        if args.content_rights_source is not None
        else payload.get("content_rights_source")
    )
    run_id = args.run_id if args.run_id is not None else payload.get("run_id")
    commit_sha = (
        args.commit_sha if args.commit_sha is not None else payload.get("commit_sha")
    )
    report = evaluate_m1_readiness(
        account=args.account,
        content_version=args.content_version,
        content_rights_source=rights_source,
        precopy_research=payload.get("precopy_research"),
        creator_grill=payload.get("creator_grill"),
        media_rights_review=payload.get("media_rights_review"),
        execute_grant=payload.get("execute_grant"),
        draft_attempt_state=payload.get("draft_attempt_state"),
        state_root=args.state_root,
        live_readback=payload.get("live_readback"),
        replay_check=payload.get("replay_check"),
        owner_verdict=payload.get("owner_verdict"),
        run_id=run_id,
        commit_sha=commit_sha,
    )

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    else:
        print(format_readiness(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
