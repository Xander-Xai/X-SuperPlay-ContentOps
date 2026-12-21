#!/usr/bin/env python3
"""Bind a user-given topic to an Account DNA and emit a governed brief.json.

Prevents free-styling by locking the target account's promise, core audience,
selected pillar, and forbidden constraints into ``brief.json`` before writing.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentops.accounts import load_account  # noqa: E402


def build_brief(
    *,
    account_slug: str,
    topic: str,
    pillar: str,
    title: str = "",
    digest: str = "",
    cover_hook: str = "",
    cover_subtitle: str = "",
    cover_art: str = "",
    highlights: list[str] | None = None,
) -> dict[str, Any]:
    dna_path = ROOT / "config" / "accounts" / f"{account_slug}.json"
    if not dna_path.is_file():
        raise SystemExit(f"BLOCKED: 账号 DNA 不存在 {dna_path}")
    dna = load_account(dna_path)
    declared_pillars = [
        str(p.get("name")).strip()
        for p in (dna.get("content_pillars") or [])
        if isinstance(p, dict) and str(p.get("name") or "").strip()
    ]
    resolved_pillar = pillar.strip()
    if not resolved_pillar and declared_pillars:
        resolved_pillar = declared_pillars[0]
    if declared_pillars and resolved_pillar not in declared_pillars:
        raise SystemExit(
            f"BLOCKED: pillar {resolved_pillar!r} 不在账号 {account_slug} 的 content_pillars {declared_pillars} 中"
        )
    return {
        "schema": "contentops.gzh-brief/v1",
        "account_slug": account_slug,
        "account_name": dna.get("account", account_slug),
        "role": dna.get("role", ""),
        "promise": dna.get("promise", ""),
        "pillar": resolved_pillar,
        "topic": topic.strip(),
        "audience": list(dna.get("audience") or [])[:4],
        "forbidden": list((dna.get("brand") or {}).get("forbidden_effects") or []),
        "title": (title or topic).strip(),
        "digest": digest.strip(),
        "cover_title": (cover_hook or title or topic).strip(),
        "cover_kicker": f"{resolved_pillar} · NO.01",
        "cover_subtitle": cover_subtitle.strip(),
        "cover_art": cover_art.strip(),
        "highlights": highlights or [],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--account", default="x-superplay-future-intelligence")
    parser.add_argument("--topic", required=True, help="Explicit topic or hotspot requested by the operator")
    parser.add_argument("--pillar", default="", help="Account content pillar (defaults to account DNA's first pillar)")
    parser.add_argument("--title", default="", help="Article title (defaults to topic)")
    parser.add_argument("--digest", default="", help="Article summary (<=120 chars)")
    parser.add_argument("--cover-hook", default="", help="Short 4-8 char cover conflict hook (distinct from title)")
    parser.add_argument("--cover-subtitle", default="", help="1-line cover sub-hook")
    parser.add_argument("--cover-art", default="", help="Project-relative PNG for multiply-blended cover art")
    parser.add_argument("--highlight", action="append", default=[], help="Up to 3 key takeaways")
    parser.add_argument("--out", required=True, help="Output brief.json path")
    args = parser.parse_args(argv)

    brief = build_brief(
        account_slug=args.account,
        topic=args.topic,
        pillar=args.pillar,
        title=args.title,
        digest=args.digest,
        cover_hook=args.cover_hook,
        cover_subtitle=args.cover_subtitle,
        cover_art=args.cover_art,
        highlights=args.highlight[:3],
    )
    out_path = Path(args.out).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(brief, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "out": str(out_path), "account_slug": args.account, "pillar": brief["pillar"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
