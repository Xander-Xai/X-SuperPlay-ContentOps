#!/usr/bin/env python3
"""Operator CLI for authorized Pexels/Pixabay stock B-roll search and download.

Examples::

    python scripts/stock_fetch.py search --query "server rack" --kind image \
        --provider pexels --limit 5 --out work/candidates.json \
        --authorize --granted-by owner

    python scripts/stock_fetch.py download --candidates work/candidates.json \
        --candidate 101 --project projects/my-video \
        --authorize --granted-by owner

No network happens without a valid explicit authorization record and a provider
API key in the environment (``PEXELS_API_KEY`` / ``PIXABAY_API_KEY``).  Keys
are never printed or written to disk.  Downloaded stock B-roll is illustrative
only: ``evidence_capable=false`` and pending human rights review.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any, Callable, Mapping, Optional

ROOT = Path(__file__).resolve().parents[1]
for _path in (ROOT / "src", ROOT / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from console_io import configure_stdio, emit_json  # noqa: E402
from contentops.paths import load_repo_env  # noqa: E402
from contentops.media import stock_fetch  # noqa: E402
from contentops.media import stock_media as sm  # noqa: E402


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Authorized Pexels/Pixabay stock B-roll search and single-candidate download.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    search = sub.add_parser("search", help="Search and write a candidate shortlist JSON (never downloads).")
    search.add_argument("--query", required=True, help="Search keywords")
    search.add_argument("--kind", choices=("image", "video"), required=True)
    search.add_argument("--provider", choices=("pexels", "pixabay"), required=True)
    search.add_argument("--limit", type=int, default=10, help="Maximum shortlist candidates (1-30)")
    search.add_argument("--out", required=True, help="Path for the candidate shortlist JSON")
    search.add_argument("--orientation", choices=("portrait", "landscape", "square", "any"),
                        default="portrait")
    search.add_argument("--authorize", action="store_true",
                        help="Explicit authorization for this network operation")
    search.add_argument("--granted-by", default=None, help="Name of the person granting authorization")
    search.add_argument("--allow-network", action="store_true",
                        help="Explicit network acknowledgement; a valid authorization record is still required")

    download = sub.add_parser("download", help="Download one shortlist candidate into a project and register it.")
    download.add_argument("--candidates", required=True, help="Candidate shortlist JSON from search")
    download.add_argument("--candidate", required=True, help="Candidate provider id (or provider:id)")
    download.add_argument("--project", required=True, help="Project directory")
    download.add_argument("--authorize", action="store_true",
                          help="Explicit authorization for this download")
    download.add_argument("--granted-by", default=None, help="Name of the person granting authorization")
    download.add_argument("--allow-network", action="store_true",
                          help="Explicit network acknowledgement; a valid authorization record is still required")
    return parser


def _emit(payload: Mapping[str, Any], code: int) -> int:
    emit_json(payload, indent=2)
    return code


def main(argv: Optional[list[str]] = None, *,
         env: Optional[Mapping[str, str]] = None,
         transport: Optional[sm.Transport] = None,
         resolver: Optional[Callable[..., Any]] = None,
         cache_root: Optional[Path] = None,
         clock: Optional[Callable[..., Any]] = None) -> int:
    configure_stdio()
    args = _parser().parse_args(argv)
    if env is None:
        load_repo_env()
        effective_env: Mapping[str, str] = os.environ
    else:
        effective_env = env

    if args.command == "search":
        try:
            payload = stock_fetch.search_candidates(
                query=args.query, kind=args.kind, provider=args.provider,
                limit=args.limit, out_path=args.out, orientation=args.orientation,
                authorize=args.authorize, granted_by=args.granted_by,
                allow_network=args.allow_network, env=effective_env,
                transport=transport, cache_root=cache_root, clock=clock,
            )
        except (ValueError, OSError, TypeError) as exc:
            payload = {"schema": stock_fetch.SCHEMA, "operation": "search",
                       "state": "ERROR", "reason": type(exc).__name__}
        code = 0 if payload.get("state") in stock_fetch.SEARCH_SUCCESS_STATES else 1
        return _emit(payload, code)

    try:
        payload = stock_fetch.download_candidate(
            candidates_path=args.candidates, candidate_id=args.candidate,
            project_dir=args.project, authorize=args.authorize,
            granted_by=args.granted_by, allow_network=args.allow_network,
            env=effective_env, transport=transport, resolver=resolver,
        )
    except (ValueError, OSError, TypeError) as exc:
        payload = {"schema": stock_fetch.SCHEMA, "operation": "download",
                   "state": "ERROR", "reason": type(exc).__name__}
    code = 0 if payload.get("state") in stock_fetch.DOWNLOAD_SUCCESS_STATES else 1
    return _emit(payload, code)


if __name__ == "__main__":
    sys.exit(main())
