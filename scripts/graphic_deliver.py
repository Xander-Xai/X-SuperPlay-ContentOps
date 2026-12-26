#!/usr/bin/env python3
"""Deprecated offline gate diagnostics. Use scripts/<platform>_deliver.py for delivery."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.platforms import delivery_gate  # noqa: E402
from contentops.platforms import graphic_specs  # noqa: E402
from contentops.platforms import multichannel as mc  # noqa: E402

DEFAULT_PACKAGE = ROOT / "projects" / "bundle-dual-line-graphic" / "receipts" / "graphic-package.json"


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _bridge_adapter(platform_id: str) -> str:
    for ch in graphic_specs.channels(platform_id):
        if ch["kind"] == "browser_bridge":
            return str(ch["id"]).split(":", 1)[1]
    return ""


def _resolve_cover(package: dict) -> Path | None:
    for image in package.get("images") or []:
        ref = str(image.get("path") or "")
        for prefix in ("repo://", "project://"):
            if ref.startswith(prefix):
                candidate = ROOT / ref[len(prefix):]
                if candidate.is_file():
                    return candidate
    return None


def _prepare_article(draft, work_dir: Path) -> Path:
    work_dir.mkdir(parents=True, exist_ok=True)
    path = work_dir / f"{draft.platform_id}.md"
    body = draft.body or ""
    stripped = body.lstrip()
    if draft.title and not stripped.startswith(f"# {draft.title}"):
        path.write_text(f"# {draft.title}\n\n{body}", encoding="utf-8")
    else:
        path.write_text(body, encoding="utf-8")
    return path


def _finish(args, package: dict, results: list) -> int:
    """Write the delivery receipt and return 0 only if at least one draft was made."""
    ok = [r for r in results if r["ok"]]
    payload = {
        "schema": "contentops.graphic-deliver/v1",
        "generated_at": _stamp(),
        "package_id": package.get("bundle_id"),
        "bundle_sha256": package.get("bundle_sha256"),
        "attempted": len(results),
        "delivered": len(ok),  # legacy alias: bridge reports, not platform verification
        "bridge_reported": len(ok),
        "platform_verified": False,
        "failed": len(results) - len(ok),
        "published": False,
        "note": "旧入口仅校验本地包；交付请使用对应平台入口。",
        "results": results,
    }
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"attempted": len(results), "delivered": len(ok),
                      "failed": len(results) - len(ok), "bridge_reported": len(ok),
                      "platform_verified": False, "output": str(out_path)},
                     ensure_ascii=False, indent=2), flush=True)
    return 0 if ok else 1


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] in {"login", "bridge"}:
        replacement = (
            "scripts/wechatsync_browser.py --account <account>" if sys.argv[1] == "login"
            else "scripts/platform_delivery.py auth --account <account>"
        )
        print(f"DEPRECATED_ENTRY_POINT: use {replacement}", file=sys.stderr)
        return 2

    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--package", default=str(DEFAULT_PACKAGE))
    parser.add_argument("--platforms", default="",
                        help="逗号分隔；默认全部图文平台（或 --all）")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--output", default=str(ROOT / ".runtime" / "graphic-deliver.json"))
    parser.add_argument("--timeout", default="60000", help="每平台 CLI 超时（毫秒）")
    parser.add_argument("--login-hold", type=int, default=0,
                        help="已停用")
    parser.add_argument("--attach", action="store_true",
                        help="已停用")
    parser.add_argument("--no-cover", action="store_true", help="完全不传封面")
    args = parser.parse_args()

    package_file = Path(args.package).expanduser().resolve()
    if not package_file.is_file():
        print(json.dumps({"status": "blocked", "reason": f"PACKAGE_NOT_FOUND: {package_file}"},
                         ensure_ascii=False, indent=2))
        return 1
    package = json.loads(package_file.read_text(encoding="utf-8"))
    # draft.path is relative to the project directory, not to the receipts dir
    # that holds the package file. Same rule as scripts/platform_delivery.py.
    package["_package_root"] = str(package_file.parent.parent)
    # The package records the handoff blockers (e.g. PLATFORM_PLACEHOLDER).
    # MultiChannelAdapter.pack only copies them when a shared-copy lineage
    # exists, so the runner must merge them or a recorded blocker is ignored.
    package_blockers = [str(b) for b in (package.get("blockers") or [])]
    account = {"account_slug": str(package.get("account") or "explorer")}

    if args.platforms:
        ids = [p.strip() for p in args.platforms.split(",") if p.strip()]
    else:
        ids = list(mc.delivery_platform_ids())

    unknown = [p for p in ids if p not in mc.delivery_platform_ids()]
    if unknown:
        print(json.dumps({"status": "blocked", "reason": "UNKNOWN_PLATFORM_ID", "unknown": unknown},
                         ensure_ascii=False, indent=2))
        return 1

    # Offline pass first: shape + audit + receipts. A platform that cannot even be
    # packed is not worth a network attempt.
    drafts = {}
    for draft, validation, receipt in mc.build_all(package, account, ids):
        drafts[draft.platform_id] = (draft, validation, receipt)

    blockers = {
        pid: list(dict.fromkeys([*v[0].blockers, *package_blockers]))
        for pid, v in drafts.items()
        if v[0].blockers or package_blockers
    }
    if blockers:
        # Delivery consumes validation; it does not replace it. A platform with a
        # hard blocker is recorded below as refused_by_gate instead of being sent
        # to the bridge on the theory that the platform might accept it anyway.
        print(f"BLOCKERS present, those platforms will be refused: {blockers}", flush=True)

    # Decide the gate for every selected platform BEFORE importing Playwright or
    # booting the bridge. A run whose every platform is refused must not open a
    # browser at all, and the decisions computed here are reused in the loop.
    gate_decisions = {
        pid: delivery_gate.authorize_delivery(
            pid,
            blockers=blockers.get(pid, []),
            publish_authorized_claim=bool(package.get("publish_authorized")),
            mode="draft",
        )
        for pid in ids
    }
    refused = []
    for pid in ids:
        draft = drafts[pid][0]
        gate = gate_decisions[pid]
        refused.append({
            "platform_id": pid,
            "bridge_adapter": _bridge_adapter(pid),
            "registry_row": draft.registry_row,
            "native_format": draft.native_format,
            "blockers": list(draft.blockers),
            "warnings": list(draft.warnings),
            "gate": gate.to_dict(),
            "status": "deprecated_entry_point" if gate.allowed else "refused_by_gate",
            "ok": False,
            "reason": "DEPRECATED_ENTRY_POINT: use scripts/<platform>_deliver.py"
                      if gate.allowed else "; ".join(gate.reasons) or "DELIVERY_GATE_REFUSED",
        })
    rc = _finish(args, package, refused)
    return 2 if any(gate.allowed for gate in gate_decisions.values()) else rc


if __name__ == "__main__":
    raise SystemExit(main())
