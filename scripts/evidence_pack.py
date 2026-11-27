#!/usr/bin/env python3
"""Collect the material a technical episode is made of, and freeze it.

Given URLs — official documentation, a repository page, a release note — this
saves what was actually read, hashes it, and writes the pack the script stage
consumes. It does not summarise, interpret or generate: the text it saves is the
page's own text, so a claim quoting it is quoting the source.

Usage:
    python scripts/evidence_pack.py --topic "LangGraph 状态管理" \
        --out projects/my-episode \
        https://langchain-ai.github.io/langgraph/concepts/persistence/

Exit codes: 0 the pack was written; 4 nothing usable was collected.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.hotspots.adapters import FetchError, _http_get  # noqa: E402
from contentops.script.evidence import PACK_FILE, PACK_SCHEMA  # noqa: E402

#: Enough text for several beats without dragging a whole manual into a video.
EXCERPT_CHARS = 1800


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _title_of(markup: str) -> str:
    match = re.search(r"<title[^>]*>(.*?)</title>", markup, re.IGNORECASE | re.DOTALL)
    if not match:
        return ""
    return html.unescape(" ".join(match.group(1).split()))[:160]


def _text_of(markup: str) -> str:
    """Readable main-body text from an HTML/Markdown page without pulling navbars.

    Prefers ``<main>`` or ``<article>`` when present in HTML documents, strips
    navigation/header/footer/sidebar chrome before stripping remaining tags, and
    keeps Markdown/plain text clean so menus never pollute ``evidence-pack.json``.
    """
    raw = str(markup or "")
    is_html = bool(re.search(r"<(?:html|body|main|article|div|section|p|h1)\b", raw, re.IGNORECASE))
    if not is_html:
        text = re.sub(r"[ \t\r\f\v]+", " ", raw)
        text = re.sub(r"\n\s*\n+", "\n", text)
        return text.strip()

    # Strip non-prose chrome first
    cleaned = re.sub(
        r"<(script|style|noscript|svg|template|nav|header|footer|aside)[^>]*>.*?</\1>",
        " ",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    # Focus on <main> or <article> body if present with meaningful prose
    main_match = re.search(r"<(main|article)\b[^>]*>(.*?)</\1>", cleaned, re.IGNORECASE | re.DOTALL)
    focused = main_match.group(2) if main_match else cleaned
    stripped = re.sub(r"<[^>]+>", " ", focused)
    text = html.unescape(stripped)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def collect(urls, out: Path, topic: str, *, docs: list[str] | None = None) -> dict:
    documents = out / "script" / "evidence"
    documents.mkdir(parents=True, exist_ok=True)
    items = []
    sources: list[tuple[str, str]] = [("url", u) for u in urls] + [("doc", d) for d in (docs or [])]
    for index, (src_kind, ref) in enumerate(sources, start=1):
        evidence_id = f"EV-{index:02d}"
        if src_kind == "doc":
            doc_path = Path(ref)
            if not doc_path.is_absolute():
                doc_path = (ROOT / doc_path).resolve()
            if not doc_path.is_file():
                items.append({"evidence_id": evidence_id, "kind": "local_document",
                              "title": doc_path.name, "url": str(ref), "excerpt": "",
                              "error": f"LOCAL_FILE_MISSING: {doc_path}"})
                continue
            markup = doc_path.read_text(encoding="utf-8", errors="replace")
            src_label = doc_path.as_posix()
            title = _title_of(markup) or doc_path.name
            item_kind = "local_document"
        else:
            try:
                body = _http_get(ref, timeout=20.0, source_id="evidence-pack")
            except FetchError as exc:
                items.append({"evidence_id": evidence_id, "kind": "documentation",
                              "title": "", "url": ref, "excerpt": "",
                              "error": f"{exc.code}: {exc.detail}"})
                continue
            markup = body.decode("utf-8", "replace")
            src_label = ref
            title = _title_of(markup)
            item_kind = "documentation"

        text = _text_of(markup)
        excerpt = " ".join(text.split())[:EXCERPT_CHARS]
        if len(excerpt) < 80 or ("Skip to main content" in excerpt[:80] and "Skip to search" in excerpt[:120]):
            items.append({"evidence_id": evidence_id, "kind": item_kind,
                          "title": title, "url": src_label, "excerpt": "",
                          "error": "页面没有可引用的正文（疑似仅导航栏或内容过短）"})
            continue
        payload = (f"source: {src_label}\ntitle: {title}\n"
                   f"retrieved_at: {_now()}\n"
                   f"note: the page's own text as fetched; not summarised, not verified\n\n"
                   f"{text}\n").encode("utf-8")
        path = documents / f"{evidence_id}.txt"
        path.write_bytes(payload)
        items.append({
            "evidence_id": evidence_id, "kind": item_kind,
            "title": title, "url": src_label, "excerpt": excerpt,
            "document": f"script/evidence/{evidence_id}.txt",
            "sha256": hashlib.sha256(payload).hexdigest(),
            "retrieved_at": _now(),
        })
    pack = {"schema": PACK_SCHEMA, "topic": topic, "items": items}
    target = out / PACK_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")
    return pack


def build_evidence_pack(
    out: Path,
    *,
    urls: list[str] | tuple[str, ...] = (),
    docs: list[Path] | tuple[Path, ...] = (),
    topic: str = "",
) -> dict:
    """Programmatic entry used by ``make_content.py prepare``."""
    return collect(list(urls), Path(out), topic, docs=[str(d) for d in docs])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("urls", nargs="*")
    parser.add_argument("--doc", action="append", default=[], help="local verified document/file path")
    parser.add_argument("--topic", default="")
    parser.add_argument("--out", required=True, help="project directory")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.urls and not args.doc:
        parser.error("provide at least one URL or --doc local file")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    out = Path(args.out)
    if not out.is_absolute():
        out = (ROOT / out).resolve()
    pack = collect(args.urls, out, args.topic, docs=args.doc)
    usable = [item for item in pack["items"] if item.get("excerpt")]
    if args.json:
        print(json.dumps(pack, ensure_ascii=False, indent=2))
    else:
        print(f"pack       {out / PACK_FILE}")
        print(f"items      {len(usable)} usable of {len(pack['items'])}")
        for item in pack["items"]:
            status = "ok" if item.get("excerpt") else f"failed: {item.get('error')}"
            print(f"  {item['evidence_id']} {status} · {item['url']}")
    return 0 if usable else 4


if __name__ == "__main__":
    sys.exit(main())
