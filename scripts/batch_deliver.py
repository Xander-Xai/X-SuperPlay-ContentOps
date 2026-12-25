#!/usr/bin/env python3
"""Four-stage batch delivery orchestrator for all 7 graphic/text platforms.

Runs a project root laid out as ``<root>/<platform_id>/`` with a single
WeChatSync browser lifetime per batch (zero background daemon, zero CDP port,
zero profile lock conflict with Juejin):

  Stage 1: Offline gate/dry-run across selected platforms (no browser booted).
  Stage 2: Non-extension channels (``wechat_article`` API, ``x`` manual card).
  Stage 3: One shared ``bridge_session()`` for ``zhihu -> csdn -> toutiao -> weibo``,
           then immediately closes Chromium to release memory and profile lock.
  Stage 4: Direct Playwright ``juejin`` (runs only after Stage 3 closes).
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import hashlib
from io import StringIO
import json
import os
import tempfile
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import csdn_deliver  # noqa: E402
import gzh_deliver  # noqa: E402
import juejin_deliver  # noqa: E402
import toutiao_deliver  # noqa: E402
import weibo_deliver  # noqa: E402
import x_deliver  # noqa: E402
import zhihu_deliver  # noqa: E402
from contentops.platforms import graphic_specs, graphic_brief, wcs_bridge
from contentops.graphic import visual_evidence  # noqa: E402

SCHEMA = "contentops.batch-deliver/v1"

NO_EXT_PLATFORMS = ("wechat_article", "x")
WECHATSYNC_PLATFORMS = ("zhihu", "csdn", "toutiao", "weibo")
DIRECT_PW_PLATFORMS = ("juejin",)
ALL_PLATFORMS = (*NO_EXT_PLATFORMS, *WECHATSYNC_PLATFORMS, *DIRECT_PW_PLATFORMS)

MODULES = {
    "wechat_article": gzh_deliver,
    "x": x_deliver,
    "zhihu": zhihu_deliver,
    "csdn": csdn_deliver,
    "toutiao": toutiao_deliver,
    "weibo": weibo_deliver,
    "juejin": juejin_deliver,
}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _manual_fallback_hint(platform_id: str, project_dir: Path | None, x_id: str = "") -> dict[str, Any]:
    """Return a safe, logical-path manual handoff fallback when automated sync fails."""
    files: list[str] = []
    if project_dir is not None:
        if platform_id == "x":
            for rel in (
                f"deliveries/{x_id}/x-article-manual.md" if x_id else "",
                f"deliveries/{x_id}/x-longer-post-manual.txt" if x_id else "",
                f"deliveries/{x_id}/x-delivery-card.md" if x_id else "",
                f"deliveries/{x_id}/preview-x.html" if x_id else "",
                "article.md",
            ):
                if rel and (project_dir / rel).is_file():
                    files.append(f"project://{rel}")
        else:
            for rel in ("preview.html", "article.md", "brief.json", "weibo-post.json"):
                if (project_dir / rel).is_file():
                    files.append(f"project://{rel}")
    comp = graphic_specs.compliance(platform_id)
    return {
        "mode": "MANUAL_FALLBACK",
        "platform_id": platform_id,
        "files": files,
        "checklist": {
            "ai_disclosure": comp.get("ai_disclosure", ""),
            "originality_claim": comp.get("originality_claim", ""),
            "outbound_link_policy": comp.get("outbound_link_policy", ""),
        },
        "note": "先核实实际登录账号和平台草稿。若已有草稿，核对原草稿，禁止重复新建；未知结果先对账，不重投或公开。确认当前审定产物后才可人工编辑，公开发布另需本人决定。",
    }


def _clean_card_error(error: str, project_dir: Path) -> str:
    text = _safe_diagnostic(str(error or ""), project_dir)
    text = re.sub(r"(?i)[a-z]:[\\/][^\s'\",;)\]}]+", "<REDACTED_PATH>", text)
    text = re.sub(r"(?i)/(?:Users|home|tmp|var|mnt)[^\s'\",;)\]}]+", "<REDACTED_PATH>", text)
    first = next((line.strip() for line in text.splitlines() if line.strip()), "")
    return first[:200] if first else "UNKNOWN_ERROR"


def _backfill_command(platform_id: str, x_id: str = "") -> str:
    if platform_id == "x":
        content_id = x_id if re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", x_id, re.I) else "<content_id>"
        return (
            "python scripts/x_post.py <project> --mark-published "
            f"--id {content_id} --url https://x.com/<handle>/status/<id> "
            '--reviewer "<name>"'
        )
    return (
        "python scripts/publish_backfill.py --record --project <project> "
        f"--platform {platform_id} --id <content_id> "
        '--url "<real_url>" --published-at "<ISO-8601>" '
        '--confirmed-by "<name>" --artifact-sha256 <64 hex> '
        "--package-receipt <receipt>"
    )


def _manual_fallback_card(
    platform_id: str,
    project_dir: Path,
    *,
    error: str = "",
    account: str = "",
    x_id: str = "",
    fallback: dict[str, Any] | None = None,
) -> Path:
    """Write a logical-path-only manual handoff card for one failed target."""
    fb = fallback if isinstance(fallback, dict) else _manual_fallback_hint(platform_id, project_dir, x_id)
    comp = graphic_specs.compliance(platform_id)
    checklist = fb.get("checklist") if isinstance(fb.get("checklist"), dict) else {}
    rel = f"receipts/manual-fallback-{platform_id}.md"
    lines = [
        f"# 人工降级交付卡片 — {platform_id}",
        "",
        "- 状态: MANUAL_FALLBACK（未投递 / publish_authorized: false / production_ready: false）",
        f"- 平台: {platform_id}",
        f"- 账号: {account or '未指定'}",
        f"- 失败代码: `{_clean_card_error(error, project_dir)}`",
        f"- 卡片位置: `project://{rel}`",
        "",
        "## 本地审定产物（仅 project:// 逻辑路径）",
    ]
    files = [str(item) for item in (fb.get("files") or []) if str(item).startswith("project://")]
    if files:
        lines.extend(f"- {item}" for item in files)
    else:
        lines.append("- 无可用本地文件；请先从审定项目复制稿件与素材")
    lines.extend(["", "## 合规清单（按平台规则核对）"])
    for key in ("ai_disclosure", "originality_claim", "outbound_link_policy"):
        value = str(comp.get(key) or checklist.get(key) or "见项目规则").strip()
        lines.append(f"- {key}: {value}")
    if platform_id == "toutiao":
        lines.extend([
            "",
            "## 头条交付专项核查（TOUTIAO-1024-DELIVERY.md）",
            "- 正文外链一律转为文末 [1] 编号参考资料，禁止可点击站外 `<a>` 跳转。",
            "- 标题禁用标题党词（震惊/惊爆/吓死/传疯了/99%的人不知道/不看后悔/全网疯传/彻底沸腾）。",
            "- 封面须为 16:9 实图且宽度 >= 800；内文图片宽度 >= 600。",
            "- 单图封面需手工确认，避免误设封面类型导致读回失败。",
        ])
    lines.extend([
        "",
        "## 人工发布后回填命令（仅由本人执行）",
        f"- `{_backfill_command(platform_id, x_id)}`",
        "",
        "> 本卡片不自动投递、不重试未知草稿、不写入 published_url；仅记录人工降级交接。",
    ])
    target = project_dir / rel
    if target.resolve() != target.absolute() or target.is_symlink():
        raise BatchRefusal("FALLBACK_CARD_PATH_REFUSED")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def _x_uses_wechatsync(platform_dir: Path, x_id: str) -> bool:
    """Compatibility predicate: all X formats use the manual stage, never a bridge."""
    return False


def _stage_of(platform_id: str, *, x_article_sync: bool = False) -> str:
    if platform_id in NO_EXT_PLATFORMS:
        return "stage2_no_extension"
    if platform_id in WECHATSYNC_PLATFORMS:
        return "stage3_shared_wechatsync"
    return "stage4_direct_playwright"


def _receipt_path(platform_id: str, project_dir: Path, x_id: str = "") -> Path:
    names = {
        "wechat_article": "gzh-delivery-receipt.json",
        "zhihu": "zhihu-delivery-receipt.json",
        "csdn": "csdn-delivery-receipt.json",
        "juejin": "juejin-delivery-receipt.json",
        "toutiao": "toutiao-delivery-receipt.json",
        "weibo": "receipts/weibo-delivery-receipt.json",
    }
    if platform_id == "x":
        return project_dir / "deliveries" / x_id / "x-delivery-receipt.json"
    return project_dir / names[platform_id]


def _safe_diagnostic(raw: str, project_dir: Path) -> str:
    text = raw or ""
    for value in (str(ROOT), ROOT.as_posix(), str(project_dir), project_dir.as_posix()):
        if value:
            text = text.replace(value, "<PROJECT>")
    text = re.sub(r"(?i)(token from cache\s+)[^\s]+", r"\1<redacted>", text)
    text = re.sub(
        r"(?i)(appid|secret|token|authorization|cookie|password|credential)([\"']?\s*[:=]\s*[\"']?)([^,\s\"'}]+)",
        r"\1\2<redacted>", text,
    )
    text = re.sub(r"(https?://[^\s?]+)\?[^\s]+", r"\1?<redacted>", text)
    text = re.sub(r"(?i)[a-z]:[\\/][^\s'\",;)\]}]+", "<REDACTED_PATH>", text)
    text = re.sub(r"(?i)/(?:Users|home|tmp|var|mnt)[^\s'\",;)\]}]+", "<REDACTED_PATH>", text)
    return text[-2400:]


class BatchRefusal(ValueError):
    """An actual execution boundary refusal, not a transport error."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@contextmanager
def _execution_lock(root: Path):
    """One external batch per checkout, including preparation and browser use.

    The empty local lock is an execution mutex, not authorization or a ledger.
    An abandoned lock after a crash requires operator reconciliation, never
    automatic stealing based on an assumed timeout.
    """
    runtime = Path(root).resolve() / ".runtime"
    if runtime.is_symlink() or (runtime.exists() and not runtime.is_dir()):
        raise BatchRefusal("BATCH_LOCK_PATH_INVALID")
    runtime.mkdir(parents=True, exist_ok=True)
    lock = runtime / "graphic-batch-execution.lock"
    try:
        lock.mkdir(mode=0o700)
    except FileExistsError:
        raise BatchRefusal("BATCH_EXTERNAL_EXECUTION_BUSY") from None
    try:
        yield
    finally:
        lock.rmdir()


def _manifest_file(raw: str) -> Path:
    import graphic_daily
    root = ROOT.resolve()
    path = Path(raw).expanduser().absolute()
    try:
        rel = path.relative_to(root).as_posix()
        resolved = graphic_daily.private_path(root, rel)
    except (ValueError, OSError):
        raise BatchRefusal("MANIFEST_OUTSIDE_REPO") from None
    if resolved.name != "daily-manifest.json" or not resolved.is_file():
        raise BatchRefusal("MANIFEST_INVALID")
    return resolved


def _output_path(raw: str, default: Path, root: Path, *, execute: bool) -> Path:
    base = root.resolve()
    path = Path(raw).expanduser().absolute() if raw else default.absolute()
    try:
        rel = path.relative_to(base)
    except ValueError:
        raise BatchRefusal("BATCH_OUTPUT_PATH_REFUSED") from None
    if ".." in rel.parts or path != base / rel:
        raise BatchRefusal("BATCH_OUTPUT_PATH_REFUSED")
    cursor = base
    for part in rel.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise BatchRefusal("BATCH_OUTPUT_PATH_REFUSED")
    if execute and path != default.absolute():
        raise BatchRefusal("BATCH_EXECUTE_OUTPUT_MUST_BE_CANONICAL")
    if path.parent != base or not re.fullmatch(r"batch-[A-Za-z0-9_-]+\.json", path.name):
        raise BatchRefusal("BATCH_OUTPUT_PATH_REFUSED")
    if path.exists():
        try:
            prev = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(prev, dict) or prev.get("schema") != SCHEMA:
                raise ValueError
        except (ValueError, OSError):
            raise BatchRefusal("BATCH_OUTPUT_NOT_A_PRIOR_RECEIPT") from None
    return path


def _write_batch_receipt(path: Path, payload: dict[str, Any]) -> None:
    """Preserve prior execution evidence and atomically replace only batch receipts."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise BatchRefusal("BATCH_OUTPUT_PATH_REFUSED")
    if path.is_file():
        prior = path.read_bytes()
        old = json.loads(prior.decode("utf-8"))
        if not isinstance(old, dict) or old.get("schema") != SCHEMA:
            raise BatchRefusal("BATCH_OUTPUT_NOT_A_PRIOR_RECEIPT")
        if old.get("mode") == "execute":
            history = path.with_name(f"{path.stem}.history-{hashlib.sha256(prior).hexdigest()[:24]}.json")
            if history.is_symlink():
                raise BatchRefusal("BATCH_HISTORY_PATH_REFUSED")
            try:
                with history.open("xb") as handle:
                    handle.write(prior)
            except FileExistsError:
                if history.read_bytes() != prior:
                    raise BatchRefusal("BATCH_HISTORY_COLLISION") from None
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".batch-receipt-", delete=False) as handle:
            temp_path = Path(handle.name)
            handle.write((json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def _prior_batch_results(canonical: Path, output: Path) -> dict[str, list[dict[str, Any]]]:
    """Read retained execution evidence, not merely the last selected subset.

    A different target selection or alternate preview output must never hide
    an unresolved prior attempt. Archive filenames are content-addressed by
    the existing batch writer, not an additional authorization database.
    """
    candidates = [canonical]
    if output != canonical:
        candidates.append(output)
    for path in sorted(canonical.parent.glob(f"{canonical.stem}.history-*.json")):
        if path.is_symlink() or not path.is_file():
            raise BatchRefusal("BATCH_HISTORY_PATH_REFUSED")
        expected = path.name.removeprefix(f"{canonical.stem}.history-").removesuffix(".json")
        if not re.fullmatch(r"[0-9a-f]{24}", expected) or _sha(path)[:24] != expected:
            raise BatchRefusal("BATCH_HISTORY_CORRUPT_RECONCILE")
        candidates.append(path)
    results: dict[str, list[dict[str, Any]]] = {}
    for path in candidates:
        doc = _receipt_document(path)
        if doc is None:
            continue
        if doc.get("schema") != SCHEMA or not isinstance(doc.get("results", []), list):
            raise BatchRefusal("BATCH_OUTPUT_NOT_A_PRIOR_RECEIPT")
        for item in doc.get("results", []):
            if not isinstance(item, dict) or not isinstance(item.get("target"), str):
                raise BatchRefusal("BATCH_HISTORY_CORRUPT_RECONCILE")
            results.setdefault(item["target"], []).append(item)
    return results


def _current_metadata(entry: dict[str, Any]) -> dict[str, Any]:
    import graphic_daily
    from contentops.workflow import shared_copy
    project = Path(entry["project_dir"])
    content_id = str(entry.get("content_id") or entry.get("x_id") or "")
    row = {"platform": entry["platform_id"], "account": entry.get("account", ""), "content_id": content_id}
    try:
        path = graphic_daily.target_metadata(project, row)
        return shared_copy.document(path)
    except (ValueError, OSError, KeyError, TypeError):
        raise BatchRefusal("TARGET_COPY_UNREADABLE") from None


def _formal_authority(entry: dict[str, Any], context: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Current named manifest target, actual review/rights, and exact source bytes."""
    import graphic_daily
    from contentops.workflow import copy_review
    manifest_path = context["path"]
    if manifest_path.is_symlink() or _sha(manifest_path) != context["manifest_sha256"]:
        raise BatchRefusal("BATCH_MANIFEST_CHANGED")
    project = Path(entry["project_dir"])
    # A nested daily manifest must not silently replace the explicitly selected
    # authority used by platform-specific research/copy review resolution.
    for ancestor in (project, *project.parents):
        if ancestor == manifest_path.parent:
            break
        if (ancestor / "daily-manifest.json").exists() or (ancestor / "daily-manifest.json").is_symlink():
            raise BatchRefusal("TARGET_MANIFEST_AMBIGUOUS")
    if not {"creator_grill", "visual_evidence"}.issubset(context["required_gates"]):
        raise BatchRefusal("CURRENT_MANIFEST_GATES_REQUIRED")
    metadata = _current_metadata(entry)
    if (metadata.get("account_slug") != entry["account"]
            or metadata.get("content_id") != entry["content_id"]
            or metadata.get("platform") not in {None, entry["platform_id"]}):
        raise BatchRefusal("TARGET_IDENTITY_MISMATCH")
    if metadata.get("visual_evidence_required") is not True:
        raise BatchRefusal("CURRENT_VISUAL_CONTRACT_REQUIRED")
    research = graphic_daily.private_path(ROOT, entry["research_project"])
    if graphic_brief.resolve_research_project(project, metadata, root=ROOT) != research:
        raise BatchRefusal("TARGET_RESEARCH_MANIFEST_MISMATCH")
    upstream = graphic_brief.upstream_review_state(
        project, metadata, require=True, research_project=research, root=ROOT,
    )
    if not upstream.get("ok") or upstream.get("status") != "APPROVED":
        raise BatchRefusal("CURRENT_UPSTREAM_COPY_REVIEW_REQUIRED")
    review = upstream.get("copy_review") or {}
    grill = upstream.get("creator_grill") or {}
    research_state = upstream.get("research") or {}
    if not review.get("reviewer") or not review.get("copy_sha256") or not grill.get("ok"):
        raise BatchRefusal("CURRENT_NAMED_REVIEW_REQUIRED")
    writing = graphic_brief.writing_context_state(
        project, {**metadata, "platform": entry["platform_id"]}, root=ROOT, required_override=True,
    )
    if not writing.get("ok") or not writing.get("context_sha256"):
        raise BatchRefusal("CURRENT_WRITING_CONTEXT_REQUIRED")
    if not graphic_brief.image_review_evidence(project, metadata, root=ROOT).get("ok"):
        raise BatchRefusal("CURRENT_VISUAL_RIGHTS_REVIEW_REQUIRED")
    stamp = {
        "manifest_sha256": context["manifest_sha256"], "account": entry["account"],
        "platform_id": entry["platform_id"], "content_id": entry["content_id"],
        "reviewed_copy_sha256": review["copy_sha256"],
        "semantic_sha256": copy_review.delivery_semantic_fingerprint(project, metadata),
        "research_sha256": research_state.get("artifacts_sha256"),
        "creator_grill_sha256": grill.get("grill_sha256"),
        "writing_context_sha256": writing["context_sha256"],
        "confirmed_by": context["confirmed_by"], "observed_handle": context["observed"][entry["platform_id"]],
        "machine_verified_account": False,
    }
    return stamp, metadata


def _receipt_document(path: Path) -> dict[str, Any] | None:
    if path.is_symlink() or path.resolve() != path.absolute():
        raise BatchRefusal("TARGET_RECEIPT_PATH_REFUSED")
    if not path.exists():
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        raise BatchRefusal("EXISTING_RECEIPT_UNREADABLE_RECONCILE") from None
    if not isinstance(doc, dict):
        raise BatchRefusal("EXISTING_RECEIPT_UNREADABLE_RECONCILE")
    return doc


def _external_history(receipt: dict[str, Any] | None) -> bool:
    if not receipt:
        return False
    return bool(
        receipt.get("draft_url") or receipt.get("draft_id") or receipt.get("media_id")
        or receipt.get("attempt") or receipt.get("publish_receipt")
        or receipt.get("status") in {"DRAFT_CREATED", "DRAFT_VERIFIED", "DRAFT_UNVERIFIED",
                                     "RECONCILIATION_REQUIRED", "EXISTING_DRAFT_ID"}
        or receipt.get("failed_stage") in {"draft_attempt", "draft_readback", "readback_verify",
                                           "sync_push", "publish", "readback"}
    )


def _native_readback_locator(pid: str, receipt: dict[str, Any]) -> bool:
    if pid == "wechat_article":
        return bool(isinstance(receipt.get("media_id"), str) and receipt["media_id"].strip())
    try:
        parsed = urlsplit(str(receipt.get("draft_url") or ""))
    except ValueError:
        return False
    domain = {"zhihu":"zhihu.com", "csdn":"csdn.net", "juejin":"juejin.cn",
              "toutiao":"toutiao.com", "weibo":"weibo.com"}.get(pid, "")
    host = (parsed.hostname or "").casefold()
    return bool(domain and parsed.scheme == "https" and not parsed.username and not parsed.password
                and parsed.path not in {"", "/"} and (host == domain or host.endswith("." + domain)))


def _execution_receipt_kind(entry: dict[str, Any], metadata: dict[str, Any], receipt: dict[str, Any]) -> str | None:
    pid = entry["platform_id"]
    row = {"platform": pid, "account": metadata.get("account_slug"),
           "content_id": entry.get("content_id") or entry.get("x_id")}
    if (receipt.get("platform") != pid or receipt.get("account_slug") != row["account"]
            or receipt.get("content_id") != row["content_id"]):
        return None
    kind = (visual_evidence.current_receipt_kind(Path(entry["project_dir"]), metadata, receipt, row)
            if visual_evidence.required(metadata) else None)
    if pid == "x" and not visual_evidence.required(metadata):
        kind = visual_evidence.receipt_kind(receipt) if visual_evidence._renditions(Path(entry["project_dir"]), receipt) else None
    if pid == "x":
        return kind if kind == "MANUAL_PACKAGE" else None
    return kind if kind == "DRAFT_READBACK" and _native_readback_locator(pid, receipt) else None


def _failure_result(entry: dict[str, Any], code: str, *, stage: str) -> dict[str, Any]:
    return {"target": entry["key"], "platform_id": entry["platform_id"], "stage": stage,
            "ok": False, "returncode": 2, "duration_s": 0.0, "error": code}


def _build_argv(
    platform_id: str,
    platform_dir: Path,
    *,
    execute: bool,
    x_id: str,
    require_upstream_review: bool,
    require_ready: bool = False,
    x_article_sync: bool = False,
) -> list[str]:
    argv = ["--project", str(platform_dir)]
    if platform_id == "x":
        argv.extend(["--id", x_id])
    if require_upstream_review:
        argv.append("--require-upstream-review")
    if platform_id == "x" and require_ready:
        argv.append("--require-ready")
    if execute:
        argv.append("--execute")
    return argv


def _invoke_platform(
    platform_id: str,
    platform_dir: Path,
    *,
    execute: bool,
    x_id: str,
    require_upstream_review: bool,
    require_ready: bool = False,
    session: dict[str, Any] | None = None,
    authority: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if execute and platform_id != "x" and not authority:
        raise BatchRefusal("CURRENT_MANIFEST_AUTHORITY_REQUIRED")
    mod = MODULES[platform_id]
    use_x_sync = platform_id == "x" and _x_uses_wechatsync(platform_dir, x_id)
    argv = _build_argv(
        platform_id,
        platform_dir,
        execute=execute,
        x_id=x_id,
        require_upstream_review=require_upstream_review,
        require_ready=require_ready,
        x_article_sync=use_x_sync,
    )
    t0 = time.monotonic()
    stdout_buffer, stderr_buffer = StringIO(), StringIO()
    try:
        # Platform CLIs print full receipts and diagnostics. Keep that chatter
        # inside the sub-run so batch stdout remains one parseable JSON object.
        with redirect_stdout(stdout_buffer), redirect_stderr(stderr_buffer):
            if session is not None and (platform_id in WECHATSYNC_PLATFORMS or use_x_sync):
                rc = int(mod.main(argv, session=session))
            else:
                rc = int(mod.main(argv))
        receipt_file = _receipt_path(platform_id, Path(platform_dir), x_id)
        diagnostics: dict[str, Any] = {
            "receipt_ref": receipt_file.relative_to(Path(platform_dir)).as_posix(),
            "receipt_sha256": hashlib.sha256(receipt_file.read_bytes()).hexdigest()
            if receipt_file.is_file() else None,
        }
        if rc != 0:
            diagnostics["stdout_tail"] = _safe_diagnostic(stdout_buffer.getvalue(), Path(platform_dir))
            diagnostics["stderr_tail"] = _safe_diagnostic(stderr_buffer.getvalue(), Path(platform_dir))
            if not diagnostics["stderr_tail"] and not diagnostics["stdout_tail"]:
                diagnostics["message"] = f"platform returned {rc} without a diagnostic"
        receipt = {
            "platform_id": platform_id,
            "stage": _stage_of(platform_id, x_article_sync=use_x_sync),
            "ok": rc == 0,
            "returncode": rc,
            "duration_s": round(time.monotonic() - t0, 2),
            "error": "" if rc == 0 else f"EXIT_{rc}",
            "diagnostics": diagnostics,
        }
        return receipt
    except Exception as exc:  # noqa: BLE001 - isolate platform errors within a batch
        return {
            "platform_id": platform_id,
            "stage": _stage_of(platform_id, x_article_sync=use_x_sync),
            "ok": False,
            "returncode": 2,
            "duration_s": round(time.monotonic() - t0, 2),
            "error": _safe_diagnostic(f"{type(exc).__name__}: {exc}", Path(platform_dir)),
        "diagnostics": {
            "stdout_tail": _safe_diagnostic(stdout_buffer.getvalue(), Path(platform_dir)),
            "stderr_tail": _safe_diagnostic(stderr_buffer.getvalue(), Path(platform_dir)),
        },
        }


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--root", help="Batch project root containing <platform_id>/ subdirs")
    source.add_argument("--manifest", help="daily-manifest.json created by graphic_daily.py")
    parser.add_argument("--platforms", default="", help="Comma-separated platform ids (default: all 7)")
    parser.add_argument("--account", action="append", default=[],
                        help="Manifest account slug to include; repeatable for dry-run")
    parser.add_argument("--confirm-account", action="append", default=[],
                        help="Record the observed login handle as platform:actual_handle; it must match the manifest alias")
    parser.add_argument("--confirmed-by", default="",
                        help="Named human attesting the current selected non-X draft targets and channel permission")
    parser.add_argument("--x-id", default="", help="Required to include platform 'x' (passed to x_deliver --id)")
    parser.add_argument("--require-upstream-review", action="store_true",
                        help="Forward --require-upstream-review to every platform deliverer")
    parser.add_argument("--refresh-token", action="store_true",
                        help="Force refreshing the WeChatSync bridge token from extension popup")
    parser.add_argument("--execute", action="store_true",
                        help="Formal current manifest draft handoff or X manual-only package; omit for preview")
    parser.add_argument("--output", default="", help="Optional preview-only sibling batch-*.json; execute always uses canonical receipt")
    args = parser.parse_args(argv)

    try:
        requested = [p.strip() for p in args.platforms.split(",") if p.strip()]
        external = args.execute and any(pid != "x" for pid in (requested or ALL_PLATFORMS))
        if external and args.root:
            raise BatchRefusal("LEGACY_ROOT_EXTERNAL_EXECUTION_REFUSED")
        # Preview also writes native receipts: serialize it with active batch sends.
        with _execution_lock(ROOT):
            return _run(args)
    except BatchRefusal as exc:
        print(json.dumps({"schema": SCHEMA, "status": "BLOCKED", "reason": exc.code,
                          "remedy": "Use the current daily manifest, current reviews and named account confirmation; reconcile existing receipts without retry."},
                         ensure_ascii=False, indent=2))
        return 2


def _run(args) -> int:
    requested = [p.strip() for p in args.platforms.split(",") if p.strip()] if args.platforms.strip() else []
    unknown = [p for p in requested if p not in MODULES]
    if unknown:
        print(json.dumps({"schema": SCHEMA, "status": "BLOCKED", "reason": "UNKNOWN_PLATFORM", "unknown": unknown},
                         ensure_ascii=False, indent=2))
        return 2

    target_entries: list[dict[str, Any]] = []
    distribution_plan: dict[str, Any] | None = None
    if args.manifest:
        import graphic_daily
        manifest_path = _manifest_file(args.manifest)
        try:
            manifest_bytes = manifest_path.read_bytes()
            manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
            manifest = json.loads(manifest_bytes.decode("utf-8"))
            rows = graphic_daily.validate(ROOT, manifest)
            graphic_daily.validate_batch_layout(ROOT, manifest_path, rows)
            planned = graphic_daily.plan(ROOT, manifest)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(json.dumps({"schema": SCHEMA, "status": "BLOCKED", "reason": "MANIFEST_INVALID",
                              "detail": _safe_diagnostic(str(exc), manifest_path.parent)}, ensure_ascii=False, indent=2))
            return 2
        plan_by_key = {
            (str(item.get("platform") or ""), str(item.get("account") or "")): item
            for item in planned.get("targets") or []
        }
        distribution_plan = planned.get("distribution") if isinstance(planned.get("distribution"), dict) else None
        selected_accounts = set(args.account)
        for row in rows:
            pid = str(row["platform"])
            if requested and pid not in requested:
                continue
            account = str(row["account"])
            if selected_accounts and account not in selected_accounts:
                continue
            key = f"{pid}:{account}"
            plan_row = plan_by_key.get((pid, account), {})
            if not row.get("skip_reason"):
                state = str(plan_row.get("status") or "BLOCKED")
                blockers = list(plan_row.get("blockers") or [])
                if state == "BLOCKED" or state == "SKIPPED":
                    print(json.dumps({
                        "schema": SCHEMA, "status": "BLOCKED", "reason": "DAILY_PLAN_BLOCKED",
                        "target": key, "blockers": blockers or [state],
                    }, ensure_ascii=False, indent=2))
                    return 2
                if state == "READY_FOR_COPY_REVIEW":
                    print(json.dumps({
                        "schema": SCHEMA, "status": "BLOCKED", "reason": "COPY_REVIEW_REQUIRED",
                        "target": key, "blockers": blockers,
                    }, ensure_ascii=False, indent=2))
                    return 2
            project_dir = graphic_daily.private_path(ROOT, str(row["project"])) if row.get("project") else None
            target_entries.append({
                "key": key,
                "platform_id": pid,
                "project_dir": project_dir,
                "x_id": str(row.get("content_id") or "") if pid == "x" else "",
                "content_id": str(row.get("content_id") or ""),
                "account": account,
                "platform_account": str(row.get("platform_account") or ""),
                "plan_status": str(plan_row.get("status") or "SKIPPED"),
                "research_project": str((manifest.get("editorial", {}).get(account) or {}).get("research_project") or ""),
                "skip_reason": str(row.get("skip_reason") or ""),
            })
        root_dir = manifest_path.parent
        output_default = manifest_path.parent / "batch-delivery-receipt.json"
    else:
        root_dir = Path(args.root).expanduser().resolve()
        selected_platforms = requested or list(ALL_PLATFORMS)
        target_entries = [{
            "key": pid,
            "platform_id": pid,
            "project_dir": root_dir / pid,
            "x_id": args.x_id.strip() if pid == "x" else "",
            "content_id": args.x_id.strip() if pid == "x" else "",
            "account": "",
            "skip_reason": "",
        } for pid in selected_platforms]
        output_default = root_dir / "batch-delivery-receipt.json"

    if not target_entries:
        print(json.dumps({"schema": SCHEMA, "status": "BLOCKED", "reason": "NO_TARGETS_SELECTED"},
                         ensure_ascii=False, indent=2))
        return 2
    if len(requested) != len(set(requested)):
        raise BatchRefusal("DUPLICATE_PLATFORM_TARGET")
    out_path = _output_path(args.output, output_default, root_dir, execute=args.execute)
    previous_by_target = _prior_batch_results(output_default, out_path)
    account_slugs = {str(entry.get("account") or "") for entry in target_entries
                     if not entry.get("skip_reason") and entry.get("account")}
    if args.execute and args.manifest and len(account_slugs) != 1:
        print(json.dumps({
            "schema": SCHEMA, "status": "BLOCKED", "reason": "MULTIPLE_ACCOUNTS_PER_EXECUTION",
            "detail": "执行批次必须只选一个 account；同一浏览器会话不得交付多个账号。",
            "accounts": sorted(account_slugs),
            "remedy": "按账号分别运行 --account <slug>，并为每个平台传入 --confirm-account platform:actual_handle。",
        }, ensure_ascii=False, indent=2))
        return 2
    observed_by_platform: dict[str, str] = {}
    if args.execute and args.manifest:
        expected_by_platform = {
            str(entry["platform_id"]): str(entry.get("platform_account") or "").strip()
            for entry in target_entries if not entry.get("skip_reason")
        }
        malformed_confirmations = []
        for value in args.confirm_account:
            raw = str(value).strip()
            platform_id, separator, handle = raw.partition(":")
            if not separator or not platform_id.strip() or not handle.strip():
                malformed_confirmations.append(raw or "<empty>")
                continue
            if platform_id.strip() in observed_by_platform or platform_id.strip() not in expected_by_platform:
                malformed_confirmations.append(platform_id.strip())
                continue
            observed_by_platform[platform_id.strip()] = handle.strip()
        mismatches = [
            {"platform": platform_id, "expected": expected, "observed": observed_by_platform.get(platform_id)}
            for platform_id, expected in expected_by_platform.items()
            if not expected or observed_by_platform.get(platform_id, "").casefold() != expected.casefold()
        ]
        if mismatches or malformed_confirmations:
            print(json.dumps({
                "schema": SCHEMA, "status": "BLOCKED", "reason": "PLATFORM_ACCOUNT_IDENTITY_MISMATCH",
                "mismatches": mismatches, "malformed_confirmations": malformed_confirmations,
                "detail": "执行前人工读取各平台当前登录 handle；仅当与 manifest.platform_account 完全一致时传入 --confirm-account platform:actual_handle。",
            }, ensure_ascii=False, indent=2))
            return 2
    formal_targets = [entry for entry in target_entries if args.execute and entry["platform_id"] != "x"
                      and not entry.get("skip_reason")]
    name = str(args.confirmed_by).strip()
    if formal_targets and (not name or len(name) > 120 or re.search(r"[\x00-\x1f]", name)
                           or name.casefold() in {"ai", "agent", "assistant", "codex", "chatgpt", "system", "bot"}):
        raise BatchRefusal("NAMED_HUMAN_DRAFT_CONFIRMATION_REQUIRED")
    context = ({"path": manifest_path, "manifest_sha256": manifest_sha,
                "required_gates": manifest.get("required_gates") or [],
                "confirmed_by": name, "observed": observed_by_platform} if args.manifest else None)
    authority_by_key = {}
    metadata_by_key = {}
    reused = {}
    selected = [entry["key"] for entry in target_entries]

    # Stage 1: offline gate / dry-run across every selected platform.
    stage1_results: dict[str, dict[str, Any]] = {}
    ready: list[str] = []
    entry_by_key = {entry["key"]: entry for entry in target_entries}
    require_upstream_review = bool(args.require_upstream_review or args.manifest or args.execute)
    for key in selected:
        entry = entry_by_key[key]
        pid = str(entry["platform_id"])
        pdir = entry.get("project_dir")
        if entry.get("skip_reason"):
            stage1_results[key] = {
                "target": key, "platform_id": pid, "stage": "stage1_offline_gate", "ok": False,
                "skipped": True, "returncode": 0, "duration_s": 0.0,
                "error": str(entry["skip_reason"]),
            }
            continue
        if pdir is None or not Path(pdir).is_dir():
            stage1_results[key] = {
                "target": key, "platform_id": pid, "stage": "stage1_offline_gate", "ok": False,
                "returncode": 2, "duration_s": 0.0, "error": "PLATFORM_DIR_MISSING",
            }
            continue
        x_id = str(entry.get("x_id") or args.x_id or "").strip() if pid == "x" else ""
        if pid == "x" and not x_id:
            stage1_results[key] = {
                "target": key, "platform_id": pid, "stage": "stage1_offline_gate", "ok": False,
                "skipped": True, "returncode": 0, "duration_s": 0.0,
                "error": "X_CONTENT_ID_NOT_PROVIDED",
            }
            continue
        pdir = Path(pdir)
        stage = "stage1_offline_gate"
        prior_unknown = False
        try:
            if pdir.is_symlink() or (not args.manifest and root_dir not in pdir.resolve().parents):
                raise BatchRefusal("TARGET_PROJECT_PATH_REFUSED")
            receipt_path = _receipt_path(pid, pdir, x_id)
            prior = _receipt_document(receipt_path)
            if args.execute and pid != "x":
                stamp, metadata = _formal_authority(entry, context)
                authority_by_key[key], metadata_by_key[key] = stamp, metadata
            elif args.execute:
                metadata_by_key[key] = _current_metadata(entry)
            # The native dry-run writers replace their canonical receipt. Do not
            # erase an external locator or an unknown attempt even for a preview.
            previous = previous_by_target.get(key, [])
            old_attempts = [(item.get("execute") or {}) for item in previous]
            prior_unknown = any((item.get("stage1") or {}).get("requires_reconciliation") or
                                (ex.get("external_attempted") and not ex.get("ok"))
                                for item, ex in zip(previous, old_attempts))
            prior_send = any(ex.get("external_attempted") for ex in old_attempts)
            if pid != "x" and (_external_history(prior) or prior_send or prior_unknown):
                match = None
                if args.execute and key in authority_by_key and prior and not prior_unknown:
                    for ex in old_attempts:
                        if (ex.get("ok") is True and ex.get("authority") == authority_by_key[key]
                                and (ex.get("diagnostics") or {}).get("receipt_sha256") == _sha(receipt_path)
                                and _execution_receipt_kind(entry, metadata_by_key[key], prior) == "DRAFT_READBACK"):
                            match = ex
                            break
                if match:
                    reused[key] = {**match, "reused_existing": True}
                    stage1_results[key] = {"target": key, "platform_id": pid,
                                          "stage": stage, "ok": True, "returncode": 0,
                                          "duration_s": 0.0, "error": "", "reused_existing": True}
                    continue
                raise BatchRefusal("EXISTING_EXTERNAL_DRAFT_OR_ATTEMPT_RECONCILE")
            res = _invoke_platform(
                pid, pdir, execute=False, x_id=x_id,
                require_upstream_review=require_upstream_review,
                require_ready=bool(args.manifest or args.execute),
            )
            res["stage"], res["target"] = stage, key
            if res["ok"] and key in authority_by_key:
                current = _receipt_document(receipt_path)
                row = {"platform": pid, "account": entry["account"], "content_id": entry["content_id"]}
                if not current or visual_evidence.current_receipt_kind(
                        pdir, metadata_by_key[key], current, row) != "LOCAL_PREVIEW":
                    res = _failure_result(entry, "CURRENT_LOCAL_PREVIEW_REQUIRED", stage=stage)
        except (BatchRefusal, ValueError, OSError, KeyError, TypeError) as exc:
            res = _failure_result(entry, exc.code if isinstance(exc, BatchRefusal)
                                  else "CURRENT_TARGET_AUTHORITY_UNREADABLE", stage=stage)
            if res["error"] == "EXISTING_EXTERNAL_DRAFT_OR_ATTEMPT_RECONCILE" and prior_unknown:
                res["requires_reconciliation"] = True
        stage1_results[key] = res
        if res["ok"]:
            ready.append(key)

    exec_results: dict[str, dict[str, Any]] = dict(reused)
    bridge_sessions_opened = 0

    def _eligible(key):
        entry = entry_by_key[key]
        pid = entry["platform_id"]
        if pid == "x":
            if context and _sha(context["path"]) != context["manifest_sha256"]:
                exec_results[key] = _failure_result(entry, "BATCH_MANIFEST_CHANGED", stage=_stage_of(pid))
                return False
            return True
        try:
            stamp, _ = _formal_authority(entry, context)
            if stamp != authority_by_key.get(key):
                raise BatchRefusal("CURRENT_AUTHORITY_CHANGED")
            return True
        except (BatchRefusal, ValueError, OSError, KeyError, TypeError) as exc:
            exec_results[key] = _failure_result(entry, exc.code if isinstance(exc, BatchRefusal)
                                                else "CURRENT_TARGET_AUTHORITY_UNREADABLE", stage=_stage_of(pid))
            return False

    def _perform(key, session=None):
        entry = entry_by_key[key]
        pid = entry["platform_id"]
        stage = _stage_of(pid)
        pdir = Path(entry["project_dir"])
        x_id = str(entry.get("x_id") or args.x_id or "").strip()
        receipt_path = _receipt_path(pid, pdir, x_id)
        if not _eligible(key):
            return exec_results[key]
        try:
            prior = _receipt_document(receipt_path)
            if pid != "x" and _external_history(prior):
                raise BatchRefusal("EXISTING_EXTERNAL_DRAFT_OR_ATTEMPT_RECONCILE")
            previous_digest = _sha(receipt_path) if prior else None
            res = _invoke_platform(pid, pdir, execute=True, x_id=x_id,
                                   require_upstream_review=True, require_ready=True, session=session,
                                   authority=authority_by_key.get(key))
            if pid != "x":
                if not _eligible(key):
                    return {**_failure_result(entry, "RECONCILIATION_REQUIRED_AUTHORITY_CHANGED", stage=stage), "external_attempted": True}
            new_doc = _receipt_document(receipt_path)
            if res["ok"]:
                meta = _current_metadata(entry)
                kind = _execution_receipt_kind(entry, meta, new_doc or {})
                if (kind is None or not new_doc
                        or (pid != "x" and previous_digest == _sha(receipt_path))):
                    return {**_failure_result(entry, "CURRENT_HANDOFF_RECEIPT_REQUIRED", stage=stage), "external_attempted": pid != "x"}
                res["evidence_kind"] = kind
            if pid != "x":
                res["external_attempted"] = True
                res["authority"] = authority_by_key[key]
            return res
        except (BatchRefusal, ValueError, OSError, KeyError, TypeError) as exc:
            return _failure_result(entry, exc.code if isinstance(exc, BatchRefusal)
                                   else "CURRENT_HANDOFF_RECEIPT_UNREADABLE", stage=stage)

    if args.execute:
        def _release_rank(key: str) -> int:
            pid = str(entry_by_key[key]["platform_id"])
            order = (distribution_plan or {}).get("effective_release_order") or list(ALL_PLATFORMS)
            return order.index(pid) if pid in order else len(order)

        ordered_ready = sorted(ready, key=_release_rank)

        def _uses_wcs(key: str) -> bool:
            entry = entry_by_key[key]
            pid = str(entry["platform_id"])
            if pid in WECHATSYNC_PLATFORMS:
                return True
            return False

        # Stage 2: non-extension channels (official API / manual X short-post card).
        for key in ordered_ready:
            entry = entry_by_key[key]
            pid = str(entry["platform_id"])
            if pid in NO_EXT_PLATFORMS and not _uses_wcs(key):
                exec_results[key] = _perform(key)

        # Stage 3: single shared WeChatSync Chromium session for bridge platforms (never X).
        wcs_ready = [key for key in ordered_ready if _uses_wcs(key) and _eligible(key)]
        if wcs_ready:
            try:
                from playwright.sync_api import sync_playwright

                wcs_bridge.ensure_playwright_browsers_path()
                with sync_playwright() as pw:
                    bridge_sessions_opened += 1
                    with wcs_bridge.bridge_session(
                        pw, open_url="about:blank", refresh_token=args.refresh_token
                    ) as session:
                        for key in wcs_ready:
                            entry = entry_by_key[key]
                            pid = str(entry["platform_id"])
                            exec_results[key] = _perform(key, session=session)
            except Exception as exc:  # noqa: BLE001 - report bridge failure cleanly
                for key in wcs_ready:
                    if key not in exec_results:
                        exec_results[key] = {
                            "target": key,
                            "platform_id": entry_by_key[key]["platform_id"],
                            "stage": "stage3_shared_wechatsync",
                            "ok": False,
                            "returncode": 2,
                            "duration_s": 0.0,
                            "error": _safe_diagnostic(f"BRIDGE_SESSION_ERROR: {type(exc).__name__}: {exc}", root_dir),
                        }

        # Stage 4: direct Playwright channel (profile lock already released by Stage 3).
        for key in ordered_ready:
            entry = entry_by_key[key]
            pid = str(entry["platform_id"])
            if pid in DIRECT_PW_PLATFORMS:
                exec_results[key] = _perform(key)

    final_results = []
    for key in selected:
        s1 = stage1_results[key]
        ex = exec_results.get(key)
        entry = entry_by_key[key]
        is_ok = bool(ex and ex["ok"]) if args.execute else bool(s1["ok"] and not s1.get("skipped"))
        is_skipped = bool(s1.get("skipped") or entry.get("skip_reason"))
        fallback = (
            _manual_fallback_hint(
                str(entry["platform_id"]),
                Path(entry["project_dir"]) if entry.get("project_dir") else None,
                str(entry.get("x_id") or args.x_id or "").strip(),
            )
            if (args.execute and ex is not None and not ex.get("ok") and not is_skipped
                and not ex.get("error", "").startswith(("CURRENT_", "RECONCILIATION_", "EXISTING_"))
                and key in authority_by_key)
            else None
        )
        if fallback is not None and entry.get("project_dir"):
            project_dir = Path(entry["project_dir"])
            if project_dir.is_dir():
                try:
                    _manual_fallback_card(
                        str(entry["platform_id"]),
                        project_dir,
                        error=str((ex or {}).get("error") or ""),
                        account=str(entry.get("account") or entry.get("platform_account") or ""),
                        x_id=str(entry.get("x_id") or args.x_id or "").strip(),
                        fallback=fallback,
                    )
                    fallback["fallback_card"] = (
                        f"project://receipts/manual-fallback-{entry['platform_id']}.md"
                    )
                except (OSError, BatchRefusal):
                    pass
        final_results.append({
            "target": key,
            "platform_id": entry["platform_id"],
            "project": ("batch://" + Path(entry["project_dir"]).relative_to(root_dir).as_posix()
                        if entry.get("project_dir") else ""),
            "account": entry.get("account", ""),
            "platform_account": entry.get("platform_account", ""),
            "account_confirmation": ({
                "expected_handle": entry.get("platform_account") or "",
                "observed_handle": observed_by_platform.get(str(entry["platform_id"])),
                "method": "operator_attestation",
                "machine_verified": False,
                "confirmed_by": name or None,
            } if args.execute and args.manifest else None),
            "account_confirmed": bool(
                args.execute and args.manifest
                and observed_by_platform.get(str(entry["platform_id"]), "").casefold()
                == str(entry.get("platform_account") or "").casefold()
            ),
            "stage1": s1,
            "execute": ex,
            "manual_fallback": fallback,
            "ok": is_ok,
            "skipped": is_skipped,
        })

    non_skipped = [r for r in final_results if not r["skipped"]]
    succeeded = sum(1 for r in non_skipped if r["ok"])
    all_ok = bool(non_skipped) and succeeded == len(non_skipped)

    payload = {
        "schema": SCHEMA,
        "generated_at": _now(),
        "root": "batch://.",
        "manifest_sha256": context["manifest_sha256"] if context else None,
        "manual_packages": sum(1 for r in final_results if (r["execute"] or {}).get("evidence_kind") == "MANUAL_PACKAGE"),
        "verified_draft_readbacks": sum(1 for r in final_results if (r["execute"] or {}).get("evidence_kind") == "DRAFT_READBACK"),
        "reused_existing": len(reused),
        "published": False,
        "publish_authorized": False,
        "mode": "execute" if args.execute else "dry_run",
        "required_gates": {"upstream_review": require_upstream_review, "x_ready": bool(args.manifest)},
        "distribution": distribution_plan,
        "selected": selected,
        "ready_after_stage1": ready,
        "bridge_sessions_opened": bridge_sessions_opened,
        "succeeded": succeeded,
        "failed": len(non_skipped) - succeeded,
        "skipped": sum(1 for r in final_results if r["skipped"]),
        "status": (
            ("BATCH_VERIFIED" if all_ok else "BATCH_PARTIAL_OR_FAILED")
            if args.execute
            else ("DRY_RUN_READY" if all_ok else "DRY_RUN_BLOCKED")
        ),
        "results": final_results,
    }

    _write_batch_receipt(out_path, payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2), flush=True)
    return 0 if all_ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
