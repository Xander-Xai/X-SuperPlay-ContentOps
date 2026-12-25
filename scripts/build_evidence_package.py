#!/usr/bin/env python3
"""Historical CutPlan producer: retired, not another VIDEO production path.

The old cut/cover/variant producers no longer exist in this checkout. Even
--skip-build cannot establish current M5 selection, approval or delivery.
Old receipts remain untouched. Use account_route and make_content for a new
production. This compatibility entry never modifies files or starts tools.
"""
from __future__ import annotations

import argparse
import json
import sys


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("project")
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--skip-cover", action="store_true")
    parser.add_argument("--variants", action="store_true")
    parser.parse_args(argv)
    print(json.dumps({
        "status": "BLOCKED", "code": "LEGACY_VIDEO_ENTRY_RETIRED",
        "next": "python scripts/account_route.py <project> --json",
        "producer": "python scripts/make_content.py run --project <project> --mode STRICT",
        "production_ready": False, "publish_authorized": False,
        "note": "No historical cut, cover or variant was produced or changed."
    }, ensure_ascii=False))
    return 4


if __name__ == "__main__":
    sys.exit(main())
