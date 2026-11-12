#!/usr/bin/env python3
"""Check that repository references in the platform registry are accessible.

Uses the GitHub REST API and needs network access. Without a token, private
repositories return 404 and are reported as "unverified", never as broken:
404 cannot distinguish "missing" from "private / no access".

Exit code is non-zero only when the API itself is unreachable, because local
documentation cannot prove remote access without credentials.
"""
from concurrent.futures import ThreadPoolExecutor
import argparse
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "03-Execution/Platform-Repository-Registry.yaml"
REPO_LINE = re.compile(r"^\s*repo:\s*([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)\s*$", re.M)
API = "https://api.github.com/repos/"


def registry_repos(path=REGISTRY):
    return sorted(set(REPO_LINE.findall(Path(path).read_text(encoding="utf-8"))))


def fetch_repo(repo, token=None, timeout=15):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "doc-governance-check"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(API + repo, headers=headers)
    try:
        with urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
            return {"repo": repo, "verdict": "exists", "detail": (
                f"private={data.get('private')} default_branch={data.get('default_branch')} "
                f"pushed_at={data.get('pushed_at')}"
            )}
    except HTTPError as exc:
        verdict = "unverified" if exc.code in (401, 403, 404) else "api_error"
        return {"repo": repo, "verdict": verdict, "detail": f"HTTP {exc.code}"}
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        return {"repo": repo, "verdict": "api_error", "detail": str(exc)}


def check(repos=None, token=None, workers=4):
    repos = repos or registry_repos()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda repo: fetch_repo(repo, token), repos))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    results = check(token=token)
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for item in results:
            print(f"{item['verdict'].upper()}\t{item['repo']}\t{item['detail']}")
        print(f"SUMMARY: checked {len(results)} registry repositories")
        if not token:
            print("NOTE: no GITHUB_TOKEN/GH_TOKEN; private repositories appear as unverified")
    return 1 if any(item["verdict"] == "api_error" for item in results) else 0


if __name__ == "__main__":
    sys.exit(main())
