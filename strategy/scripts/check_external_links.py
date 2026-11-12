#!/usr/bin/env python3
"""Check external HTTP(S) links referenced from repository Markdown.

Network access is required, so this is opt-in: run it manually or from the
scheduled workflow, never as a PR gate. Results are point-in-time: a 403, 405
or 429 means "could not verify" from this environment, not that the link is dead.
Broken links (404/410, DNS/connection failures) exit non-zero.
"""
from concurrent.futures import ThreadPoolExecutor
import argparse
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_docs import ROOT, local_targets  # noqa: E402

USER_AGENT = "X-SuperPlay-Strategy-doc-link-check/1.0"
BLOCKED_STATUS = {401, 403, 405, 429}


def external_targets(root):
    targets = set()
    for source in sorted(Path(root).rglob("*.md")):
        try:
            text = source.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        for target in local_targets(text):
            target = target.strip()
            parsed = urlsplit(target)
            if parsed.scheme in {"http", "https"} and parsed.netloc:
                targets.add(target)
    return sorted(targets)


def http_status(url, timeout):
    """Return (status, detail); status is an int or None on transport failure."""
    for method in ("HEAD", "GET"):
        request = Request(url, method=method, headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(request, timeout=timeout) as response:
                return response.status, method
        except HTTPError as exc:
            if method == "HEAD" and exc.code in BLOCKED_STATUS | {404, 410}:
                continue
            return exc.code, method
        except (URLError, TimeoutError, OSError) as exc:
            if method == "GET":
                return None, str(exc)
    return None, "no response"


def classify(url, status, detail):
    """Classify a result. GitHub 404s are treated as unverified because private
    repositories are indistinguishable from missing ones without credentials."""
    if status is None:
        return "unreachable"
    if 200 <= status < 400:
        return "ok"
    if status in BLOCKED_STATUS or status >= 500:
        return "unverified"
    if status in (404, 410) and urlsplit(url).netloc.lower() in {"github.com", "www.github.com"}:
        return "unverified"
    return "broken"


def check(root=None, timeout=15, workers=8):
    urls = external_targets(root or ROOT)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda url: (url, *http_status(url, timeout)), urls))
    report = [
        (url, status, detail, classify(url, status, detail)) for url, status, detail in results
    ]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=int, default=15)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--json", action="store_true", help="print machine-readable output")
    args = parser.parse_args()

    report = check(timeout=args.timeout, workers=args.workers)
    buckets = {"ok": [], "unverified": [], "broken": [], "unreachable": []}
    for url, status, detail, verdict in report:
        buckets[verdict].append((url, status, detail))

    if args.json:
        import json

        print(json.dumps([{"url": u, "status": s, "detail": d, "verdict": v} for u, s, d, v in report], ensure_ascii=False, indent=2))
    else:
        for verdict in ("broken", "unreachable", "unverified"):
            for url, status, detail in buckets[verdict]:
                print(f"{verdict.upper()}\t{status}\t{url}\t{detail}")
        print(
            f"SUMMARY: {len(buckets['ok'])} ok, {len(buckets['unverified'])} unverified, "
            f"{len(buckets['broken'])} broken, {len(buckets['unreachable'])} unreachable "
            f"of {len(report)} external links"
        )
        print("NOTE: 401/403/405/429 mean this environment could not verify, not a dead link")

    return 1 if buckets["broken"] or buckets["unreachable"] else 0


if __name__ == "__main__":
    sys.exit(main())
