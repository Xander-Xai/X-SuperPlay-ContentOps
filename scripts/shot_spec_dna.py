#!/usr/bin/env python3
"""Export or verify account-DNA style fields in a shot spec (#550).

The account DNA (``config/accounts/<slug>.json``, schema
``contentops.account-dna/v2``) owns the caption style, the motion-profile
palette and the caption safe zone. Round 3 hand-copied those numbers into the
shot specs; this command lets a builder export them instead, and lets a review
check that a finished spec still matches the DNA it claims.

    python scripts/shot_spec_dna.py export --account x-superplay-1024 \\
        --spec raw-spec.json --out styled-spec.json
    python scripts/shot_spec_dna.py check --account x-superplay-1024 \\
        --spec styled-spec.json [--json]

``export`` writes palette, ``safe_area.bottom_pct`` / ``left_pct`` /
``right_pct`` (plus ``top_pct`` when the DNA carries ``top_margin_px``) and
``typography.caption_px`` from the DNA, keeps every other field of the input
spec, and records a ``dna`` provenance block. ``check`` exits 1 when any
DNA-owned field disagrees. A DNA-styled spec is additionally validated against
the platform-overlay floor in ``config/platforms/video-safe-zone.json``
(bottom >= 25% of a vertical canvas by default, T8). Read-only apart from
``--out``.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
for _candidate in (ROOT / "src", ROOT / "scripts"):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from contentops import accounts  # noqa: E402
from contentops.media.engine_registry import EngineError  # noqa: E402
from contentops.media import shot_engine  # noqa: E402


def _load_dna(account: str, root: Path) -> Dict[str, Any]:
    path = accounts.accounts_dir(root) / f"{account}.json"
    if not path.is_file():
        raise ValueError(f"ACCOUNT_DNA_MISSING: config/accounts/{account}.json does not exist")
    dna = accounts.load_account(path)
    if accounts.account_kind(dna) != accounts.VIDEO:
        raise ValueError(f"ACCOUNT_DNA_INVALID: {account} is not a video account DNA")
    return dna


def _read_spec(path: Path) -> Dict[str, Any]:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"SHOT_SPEC_UNREADABLE: {exc}") from None
    if not isinstance(payload, dict):
        raise ValueError("SHOT_SPEC_INVALID: shot spec must be a JSON object")
    return payload


def main(argv: Optional[Sequence[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("export", "check"))
    parser.add_argument("--account", required=True, help="video account slug under config/accounts/")
    parser.add_argument("--spec", required=True, help="input shot spec JSON")
    parser.add_argument("--out", help="export: output spec JSON (default: print to stdout)")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    args = parser.parse_args(argv)

    try:
        dna = _load_dna(args.account, ROOT)
        spec = _read_spec(Path(args.spec))
        if args.command == "export":
            styled = shot_engine.apply_account_dna(spec, dna, account=args.account)
            shot_engine.validate_shot_spec(styled)
            text = json.dumps(styled, ensure_ascii=False, indent=2) + "\n"
            if args.out:
                Path(args.out).write_bytes(text.encode("utf-8"))
                result = {"command": "export", "account": args.account, "out": str(args.out),
                          "palette": styled["palette"], "safe_area": styled["safe_area"],
                          "typography": styled["typography"], "ok": True}
            else:
                sys.stdout.write(text)
                return 0
        else:
            result = shot_engine.check_account_dna_style(spec, dna)
            result.update({"command": "check", "account": args.account, "spec": str(args.spec)})
            if not result["ok"]:
                result["state"] = "DNA_STYLE_MISMATCH"
            else:
                result["state"] = "OK"
    except (OSError, ValueError, EngineError) as exc:
        payload = {"command": args.command, "account": args.account, "ok": False,
                   "error": str(exc)}
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else str(exc))
        return 1

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result.get("ok"):
        print(f"{args.command}: OK ({args.account})")
    else:
        print(f"{args.command}: DNA_STYLE_MISMATCH ({args.account})")
        for row in result.get("mismatches", []):
            print(f"  {row['field']}: spec {row['actual']!r} != DNA {row['expected']!r}")
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
