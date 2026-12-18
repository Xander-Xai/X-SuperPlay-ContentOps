#!/usr/bin/env python3
"""Deliver one reviewed graphic package to every platform, through one bridge.

This is the runner that finally closes the loop the whole line was missing:

    pack (offline)  ->  boot bridge once  ->  sync per platform  ->  receipts

Why one process: the browser must stay alive for the entire batch. Spawning the
CLI from separate shells cannot reuse the same bridge, because each spawn finds no bridge
and reports ``EXTENSION_NOT_CONNECTED`` even when the extension is installed.

Honesty rules baked in here
---------------------------
* A CLI receipt, success code or URL is not a verified delivery. The owner
  must actually open the corresponding platform draft. Unknown never resends.
* ``wechatsync auth`` is *not* trusted as the source of truth. The first real run
  showed ``auth`` claiming WeChat was logged in while the actual sync returned
  "登录态超时，请重新登录". Only a real sync decides.
* Nothing is published. Every call is a platform **draft**.

Usage
-----
    python scripts/graphic_deliver.py --package <project-package> --platforms zhihu,csdn \
        --confirm-draft-delivery --draft-operator <owner> --confirm-login-session
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from graphic_offline import read_current  # noqa: E402
from contentops.workflow import shared_copy  # noqa: E402
from contentops.platforms import delivery_gate  # noqa: E402
from contentops.platforms import graphic_specs  # noqa: E402
from contentops.platforms import multichannel as mc  # noqa: E402
from contentops.platforms.wcs_bridge import OUT_DIR, TOKEN_FILE, bridge_session, parse_sync_result, run_cli  # noqa: E402

DEFAULT_PACKAGE = ROOT / "projects" / "bundle-dual-line-graphic" / "receipts" / "graphic-package.json"


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _bridge_adapter(platform_id: str) -> str:
    for ch in graphic_specs.channels(platform_id):
        if ch["kind"] == "browser_bridge":
            return str(ch["id"]).split(":", 1)[1]
    return ""


def _resolve_cover(package: dict) -> Path | None:
    project = Path(package["_package_root"])
    cover = package.get("cover")
    if not cover:
        return None
    ref = str(cover["path"])
    return (shared_copy.inside(ROOT, ref[len("repo://"):]) if ref.startswith("repo://")
            else shared_copy.inside(project, ref))


def _attempt_path(package: dict, platform: str) -> Path:
    project = Path(package["_package_root"])
    # One current draft attempt per project version and target, even if a copy
    # re-edit changes the adapter digest. Existing legacy packages key by Bundle.
    version = package.get("version") or package["bundle_sha256"]
    key = hashlib.sha256(str(version).encode("utf-8")).hexdigest()
    return shared_copy.inside(project, f"receipts/graphic-delivery/{key}/{platform}.json")


def _reserve(attempt: Path, digest: str, operator: str) -> bool:
    """Persist UNKNOWN before dispatch; crash and concurrent callers never replay."""
    attempt.parent.mkdir(parents=True, exist_ok=True)
    try:
        with attempt.open("x", encoding="utf-8") as stream:
            json.dump({"state": "UNKNOWN", "draft_sha256": digest, "operator": operator,
                       "created_at": _stamp(), "published": False}, stream, ensure_ascii=False)
    except FileExistsError:
        return False
    return True


def _record_result(attempt: Path, entry: dict) -> None:
    temporary = attempt.with_suffix(".partial")
    with temporary.open("x", encoding="utf-8") as stream:
        json.dump(entry, stream, ensure_ascii=False)
    temporary.replace(attempt)


def _prepare_article(draft, work_dir: Path) -> Path:
    work_dir.mkdir(parents=True, exist_ok=True)
    path = work_dir / f"{draft.platform_id}-{draft.draft_sha256[:16]}.md"
    title = draft.title or draft.title_hint
    if draft.title:
        path.write_text(f"# {draft.title}\n\n{draft.body}", encoding="utf-8")
    else:
        path.write_text(draft.body, encoding="utf-8")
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
        "delivered": len(ok),
        "failed": len(results) - len(ok),
        "published": False,
        "note": "仅尝试草稿交付；CLI 回执不是人工验收，未发布",
        "results": results,
    }
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"attempted": len(results), "delivered": len(ok),
                      "failed": len(results) - len(ok), "output": str(out_path)},
                     ensure_ascii=False, indent=2), flush=True)
    return 0 if ok else 1


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] in {"login", "bridge"}:
        command = sys.argv.pop(1)
        if command == "login":
            from contentops.platforms.wcs_login import main as login_main
            return login_main()
        from contentops.platforms.wcs_bridge_run import main as bridge_main
        return bridge_main()

    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--package", default=str(DEFAULT_PACKAGE))
    parser.add_argument("--platforms", default="",
                        help="逗号分隔；默认六站桥接平台（X 走原生人工路径）")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--output", default=str(ROOT / ".runtime" / "graphic-deliver.json"))
    parser.add_argument("--timeout", default="60000", help="每平台 CLI 超时（毫秒）")
    parser.add_argument("--login-hold", type=int, default=0,
                        help="投递结束后保持浏览器 N 秒，方便人工登录后再复跑")
    parser.add_argument("--attach", action="store_true",
                        help="不启动浏览器，直接复用已运行窗口里的桥接（登录窗口开着时用）")
    parser.add_argument("--no-cover", action="store_true", help="完全不传封面")
    parser.add_argument("--draft-operator", default="", help="具名的人工投递授权者")
    parser.add_argument("--confirm-draft-delivery", action="store_true",
                        help="仅授权本次选择的平台草稿写入；不授权登录或发帖")
    parser.add_argument("--confirm-login-session", action="store_true",
                        help="认可在本人已授权的浏览器会话中运行；不会替本人登录")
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
    if package.get("suitable_platforms") == ["zhihu"]:
        print("BLOCKED: NATIVE_ZHIHU_MANUAL_ONLY; use zhihu_ops.py export for the reviewed project")
        return 1

    if args.platforms:
        ids = [p.strip() for p in args.platforms.split(",") if p.strip()]
    else:
        # X belongs to graphics but is not a bridge target; Xiaohongshu is VIDEO.
        ids = list(mc.delivery_platform_ids())

    unknown = [p for p in ids if p not in mc.delivery_platform_ids()]
    if len(ids) != len(set(ids)):
        print("BLOCKED: duplicate platform selection")
        return 1
    if unknown:
        print(json.dumps({"status": "blocked", "reason": "UNKNOWN_PLATFORM_ID",
                          "unknown": unknown,
                          "allowed": list(mc.delivery_platform_ids())},
                         ensure_ascii=False, indent=2))
        return 1

    # Offline pass first: shape + audit + receipts. A platform that cannot even be
    # packed is not worth a network attempt.
    drafts = {}
    for draft, validation, receipt in mc.build_all(package, account, ids):
        drafts[draft.platform_id] = (draft, validation, receipt)

    blockers = {
        pid: list(dict.fromkeys([*v[0].blockers, *package_blockers,
                                   *getattr(v[1], "errors", ())]))
        for pid, v in drafts.items()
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
    if not any(gate_decisions[pid].allowed and _bridge_adapter(pid) for pid in ids):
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
                "status": "refused_by_gate",
                "ok": False,
                "reason": "; ".join(gate.reasons) or "DELIVERY_GATE_REFUSED",
            })
        return _finish(args, package, refused)

    if not (args.confirm_draft_delivery and args.draft_operator.strip()
            and args.confirm_login_session):
        print("BLOCKED: name the human operator and confirm draft delivery and the browser session separately")
        return 1
    try:
        verified_file, verified, _ = read_current(ROOT, package_file.parent.parent)
        if verified_file != package_file or verified != {k: v for k, v in package.items() if k != "_package_root"}:
            raise ValueError("only the current reviewed project package may be delivered")
        selected = [pid for pid in ids if gate_decisions[pid].allowed and _bridge_adapter(pid)]
        if all(_attempt_path(package, pid).exists() for pid in selected):
            return _finish(args, package, [{"platform_id": pid, "status": "existing_attempt_preserved",
                                            "ok": False, "reason": "OWNER_VERIFY_EXISTING_DRAFT"} for pid in selected])
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"BLOCKED: {exc}")
        return 1

    cover = _resolve_cover(package)
    print(f"COVER {cover.name if cover else 'none'}", flush=True)

    results: list[dict] = []
    try:
        from playwright.sync_api import sync_playwright
    except ModuleNotFoundError:
        print("BLOCKED: Playwright 未安装", file=sys.stderr)
        return 1

    import contextlib as _ctx

    @_ctx.contextmanager
    def _session(pw):
        if args.attach:
            cached = TOKEN_FILE.read_text(encoding="utf-8").strip() if TOKEN_FILE.is_file() else ""
            print("ATTACH: 复用已运行窗口的桥接，不启动新浏览器", flush=True)
            yield {"token": cached, "ext_id": "", "context": None}
        else:
            with bridge_session(pw) as session:
                yield session

    with sync_playwright() as pw:
        with _session(pw) as session:
            token = session["token"]
            for pid in ids:
                draft, _validation, _receipt = drafts[pid]
                adapter = _bridge_adapter(pid)
                entry: dict = {
                    "platform_id": pid,
                    "bridge_adapter": adapter,
                    "registry_row": draft.registry_row,
                    "native_format": draft.native_format,
                    "body_len_weighted": graphic_specs.weighted_len(draft.body, pid),
                    "suggested_tags": list(draft.suggested_tags),
                    "digest_len": len(draft.digest),
                    "blockers": list(draft.blockers),
                    "warnings": list(draft.warnings),
                }
                if not adapter:
                    entry.update({"status": "no_bridge_channel", "ok": False,
                                  "reason": "该平台没有 wechatsync 桥接适配器"})
                    results.append(entry)
                    print(f"[SKIP] {pid}: no bridge channel", flush=True)
                    continue

                gate = gate_decisions[pid]
                entry["gate"] = gate.to_dict()
                if not gate.allowed:
                    entry.update({"status": "refused_by_gate", "ok": False,
                                  "reason": "; ".join(gate.reasons)})
                    results.append(entry)
                    print(f"[GATE] {pid}: {entry['reason']}", flush=True)
                    continue

                article = _prepare_article(draft, OUT_DIR)
                argv = ["sync", str(article.resolve()), "-p", adapter,
                        "--title", draft.title or draft.title_hint]
                if cover and not args.no_cover:
                    argv += ["--cover", str(cover.resolve())]

                attempt = _attempt_path(package, pid)
                if not _reserve(attempt, draft.draft_sha256, args.draft_operator.strip()):
                    entry.update({"status": "existing_attempt_preserved", "ok": False,
                                  "reason": "OWNER_VERIFY_EXISTING_DRAFT"})
                    results.append(entry)
                    continue
                out = run_cli(argv, timeout_ms=int(args.timeout), token=token)
                parsed = parse_sync_result(out["stdout"])
                candidate_url = parsed.get("url") if parsed.get("ok") else None
                entry.update({
                    "status": "owner_verification_pending" if candidate_url else "unconfirmed",
                    "ok": False,
                    "submission_state": "REPORTED_NOT_VERIFIED" if candidate_url else "UNKNOWN",
                    "url": candidate_url,
                    "reason": "Open the real platform draft to verify; this attempt will not be resent.",
                    "draft_sha256": draft.draft_sha256,
                    "operator": args.draft_operator.strip(),
                    "cover_sent": bool(cover) and not args.no_cover,
                    "cli_returncode": out["returncode"],
                    "published": False,
                })
                _record_result(attempt, entry)
                results.append(entry)
                mark = "OK  " if entry["ok"] else "FAIL"
                print(f"[{mark}] {pid}: {entry['url'] or entry['reason'] or 'no detail'}", flush=True)

            if args.login_hold:
                print(f"HOLDING {args.login_hold}s — 在这个窗口里登录需要的平台，然后复跑", flush=True)
                time.sleep(args.login_hold)

    return _finish(args, package, results)


if __name__ == "__main__":
    raise SystemExit(main())
