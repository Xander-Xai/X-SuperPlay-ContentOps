# This is a V1 video ContentOps runtime for the X-SuperPlay accounts.
#
# Pipeline:
#   Source -> Script -> Storyboard -> Voice -> Subtitle -> Compose -> QC -> final.mp4
#
# Easel is the pinned upstream runtime. Do not edit it. Do not commit .runtime/.
#
# See AGENTS.md for the full operating rules.

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from datetime import datetime, timezone

from process_utils import hidden_run

ROOT = Path(__file__).resolve().parents[1]
GIT_MIN_VERSION = (2, 30)


def _red(msg: str) -> str:
    return f"\033[31m{msg}\033[0m"


def _green(msg: str) -> str:
    return f"\033[32m{msg}\033[0m"


def _yellow(msg: str) -> str:
    return f"\033[33m{msg}\033[0m"


def _cyan(msg: str) -> str:
    return f"\033[36m{msg}\033[0m"


def _check_tool(name: str, version_args: list[str], min_version: tuple = None) -> dict:
    path = shutil.which(name)
    if not path:
        return {"name": name, "ok": False, "reason": "not found in PATH"}
    try:
        out = hidden_run(
            [name, *version_args],
            timeout=15,
        )
        version_str = (out.stdout or out.stderr).strip().splitlines()[0] if (out.stdout or out.stderr) else "?"
    except Exception as e:
        return {"name": name, "ok": False, "path": path, "reason": str(e)}

    ok = True
    if min_version:
        try:
            tokens = version_str.replace(",", " ").split()
            ver = None
            for tok in tokens:
                if tok[0].isdigit():
                    ver = tuple(int(x) for x in tok.split(".") if x.isdigit())
                    break
            if ver and ver < min_version:
                ok = False
        except Exception:
            pass

    return {
        "name": name,
        "ok": ok,
        "path": path,
        "version": version_str,
    }


def _check_python() -> dict:
    import sys as _s
    return {
        "name": "python",
        "ok": _s.version_info >= (3, 10),
        "path": _s.executable,
        "version": f"{_s.version_info.major}.{_s.version_info.minor}.{_s.version_info.micro}",
        "required": ">=3.10",
    }


def _check_node() -> dict:
    path = shutil.which("node")
    if not path:
        return {"name": "node", "ok": False, "path": None,
                "reason": "not found in PATH"}
    try:
        out = hidden_run(["node", "--version"], timeout=10)
    except Exception as e:
        return {"name": "node", "ok": False, "path": path, "reason": str(e)}
    ver_str = (out.stdout or out.stderr).strip().lstrip("v")
    try:
        major = int(ver_str.split(".")[0])
        ok = major >= 22
    except Exception:
        ok = False
    return {
        "name": "node",
        "ok": ok,
        "path": path,
        "version": ver_str,
        "required": ">=22.19",
    }


def _check_ffmpeg() -> dict:
    return _check_tool("ffmpeg", ["-version"])


def _check_ffprobe() -> dict:
    return _check_tool("ffprobe", ["-version"])


def _check_engine_registry() -> tuple[list[dict], dict]:
    """Probe every active engine declared in config/engine_registry.json."""
    if str(ROOT / "src") not in sys.path:
        sys.path.insert(0, str(ROOT / "src"))
    from contentops.media.engine_router import EngineRouteError, probe_active_engines

    try:
        report = probe_active_engines(root=ROOT, runner=hidden_run)
    except EngineRouteError as exc:
        return ([{"name": "engine_registry", "ok": False, "reason": exc.detail}],
                {"name": "deprecated_engines", "ok": True, "engines": []})

    engine_checks: list[dict] = []
    for row in report["active"]:
        entry = {
            "name": f"engine:{row['id']}",
            "ok": bool(row.get("ok")),
            "status": "active",
            "role": row.get("role"),
            "capability_tags": row.get("capability_tags"),
            "adapter": row.get("adapter_script"),
        }
        if row.get("path"):
            entry["path"] = row["path"]
        if row.get("version"):
            entry["version"] = row["version"]
        if row.get("source"):
            entry["source"] = row["source"]
        for extra_k in (
            "text_vector_ready",
            "mathtex_latex_available",
            "latex_required",
            "render_capabilities",
            "tex_bin_dir",
            "tex_source",
            "tex_binaries",
        ):
            if extra_k in row:
                entry[extra_k] = row[extra_k]
        if not entry["ok"] and row.get("reason"):
            entry["reason"] = row["reason"]
        engine_checks.append(entry)

    dep_entry = {
        "name": "deprecated_engines",
        "ok": True,
        "count": len(report["deprecated"]),
        "engines": report["deprecated"],
    }
    return engine_checks, dep_entry


def _check_minimax() -> dict:
    """Verify MiniMax API connectivity and configured cloned voice_id availability (fail-fast)."""
    if str(ROOT / "src") not in sys.path:
        sys.path.insert(0, str(ROOT / "src"))
    from contentops.media.credentials import load_local_env_file, resolve_credential
    from contentops.media.minimax_voice_clone import MiniMaxVoiceCloneProvider

    load_local_env_file(ROOT / ".env")
    try:
        resolved = resolve_credential()
    except Exception as exc:  # noqa: BLE001
        return {
            "name": "minimax_tts",
            "ok": False,
            "reason": f"credential unavailable: {type(exc).__name__}: {exc}",
            "sapi_fallback": False,
        }

    base_url = (
        os.environ.get("CONTENTOPS_MINIMAX_BASE_URL")
        or os.environ.get("MINIMAX_API_HOST")
        or os.environ.get("MINIMAX_BASE_URL")
        or "https://api.minimax.cn"
    ).strip().rstrip("/")

    expected_voices: dict[str, str] = {}
    account_voice_status: dict[str, dict[str, str | None]] = {}
    undeclared_accounts: list[str] = []
    accounts_dir = ROOT / "config" / "accounts"
    if accounts_dir.is_dir():
        for path in sorted(accounts_dir.glob("*.json")):
            try:
                dna = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            slug = str(dna.get("slug") or path.stem)
            vid = str((((dna.get("audio") or {}).get("voice") or {}).get("voice_id")) or "").strip()
            if vid:
                expected_voices[slug] = vid
                account_voice_status[slug] = {"status": "BOUND", "voice_id": vid}
                continue
            vb = dna.get("voice_binding")
            if isinstance(vb, dict) and str(vb.get("status") or "").strip():
                vb_status = str(vb.get("status")).strip()
                vb_vid = str(vb.get("voice_id") or "").strip() or None
                account_voice_status[slug] = {"status": vb_status, "voice_id": vb_vid}
                if vb_status == "BOUND" and vb_vid:
                    expected_voices[slug] = vb_vid
            else:
                account_voice_status[slug] = {"status": "UNDECLARED", "voice_id": None}
                undeclared_accounts.append(slug)

    try:
        provider = MiniMaxVoiceCloneProvider(credential=resolved, base_url=base_url)
        entries = provider.list_cloned_voices()
    except Exception as exc:  # noqa: BLE001
        return {
            "name": "minimax_tts",
            "ok": False,
            "base_url": base_url,
            "credential_source": resolved.source,
            "credential_class": resolved.credential_class,
            "reason": f"{type(exc).__name__}: {str(exc)[:260]}",
            "sapi_fallback": False,
        }

    available_ids = [
        str(item.get("voice_id") or item.get("id") or "")
        for item in entries
        if str(item.get("voice_id") or item.get("id") or "")
    ]
    missing = {slug: vid for slug, vid in expected_voices.items() if vid not in available_ids}
    ok = not missing and not undeclared_accounts and bool(available_ids)
    out = {
        "name": "minimax_tts",
        "ok": ok,
        "base_url": base_url,
        "credential_source": resolved.source,
        "credential_class": resolved.credential_class,
        "available_voice_ids": available_ids,
        "account_voice_bindings": expected_voices,
        "account_voice_status": account_voice_status,
        "sapi_fallback": False,
    }
    if missing:
        out["reason"] = f"declared account voice_id(s) absent from MiniMax inventory: {missing}"
    elif undeclared_accounts:
        out["reason"] = f"account(s) lack voice_id or explicit voice_binding status: {undeclared_accounts}"
    elif not available_ids:
        out["reason"] = "MiniMax inventory returned 0 cloned voices"
    return out


def _check_easel_checkout() -> dict:
    """Verify the pinned Easel runtime via the shared resolver.

    Accepts either a git checkout whose HEAD is the pinned commit, or a
    release archive whose content matches the upstream tree (verified live
    here; run with --offline elsewhere to use recorded provenance). A
    directory whose remote is not ZJU-REAL/Easel is rejected, never treated
    as Easel (AGENTS.md §1.6 / V1 spec §3).
    """
    import resolve_easel as rez
    pin = rez.load_pin()
    res = rez.resolve_easel(live=True)
    if res["status"] == "OK":
        out = {
            "name": "easel_checkout", "ok": True,
            "path": res["easel_dir"], "release": pin["tag"],
            "expected_commit": pin["commit"],
            "acquisition": res["acquisition"],
            "verification": res["verification"],
        }
        for k in ("verified_blobs", "verified_at", "note"):
            if k in res:
                out[k] = res[k]
        return out
    return {
        "name": "easel_checkout", "ok": False,
        "release": pin["tag"], "expected_commit": pin["commit"],
        "reason": "; ".join(res.get("reasons", ["unresolved"])),
        "remedy": res.get("remedy"),
    }


def _check_repo_layout() -> dict:
    # The products live outside the checkout when an output root is
    # configured, so ``outputs/`` is then expected under that root rather
    # than inside the repository.
    import sys

    if str(ROOT / "src") not in sys.path:
        sys.path.insert(0, str(ROOT / "src"))
    from contentops.paths import (deliverables_root, output_root, tmp_root,
                                  workspace_root)

    root = output_root()
    required = [
        ROOT / "scripts",
        ROOT / "templates",
        ROOT / "projects",
        ROOT / "runtime",
        ROOT / "docs",
    ]
    if root is not None:
        # A configured output root must exist: a mistyped path would send
        # every product somewhere nobody looks for it, and this check is
        # where that is caught. With no root configured there is nothing to
        # require -- the in-repository products/ is gitignored and a clean
        # checkout legitimately has no outputs/ directory at all.
        required.append(root)
    missing = []
    for path in required:
        if path.exists():
            continue
        try:
            missing.append(str(path.relative_to(ROOT)))
        except ValueError:
            missing.append(str(path))
    return {
        "name": "repo_layout",
        "ok": not missing,
        "missing": missing,
        "output_root": str(root) if root else "in-repository",
        "product_roots": {
            "workspace": str(workspace_root()),
            "deliverables": str(deliverables_root()),
            "tmp": str(tmp_root()),
        },
    }


def run(json_output: bool = False) -> int:
    engine_checks, deprecated_summary = _check_engine_registry()
    checks = [
        _check_python(),
        _check_node(),
        _check_ffmpeg(),
        _check_ffprobe(),
        *engine_checks,
        _check_minimax(),
        deprecated_summary,
        _check_tool("git", ["--version"]),
        _check_easel_checkout(),
        _check_repo_layout(),
    ]

    overall_ok = all(c.get("ok") for c in checks)

    if json_output:
        print(json.dumps({"ok": overall_ok, "checks": checks}, indent=2))
    else:
        print(_cyan("=== X-SuperPlay-ContentOps doctor ==="))
        for c in checks:
            mark = _green("OK ") if c.get("ok") else _red("FAIL")
            print(f"[{mark}] {c.get('name')}")
            for k, v in c.items():
                if k in ("name", "ok"):
                    continue
                print(f"        {k}: {v}")
        print()
        if overall_ok:
            print(_green("All checks passed."))
        else:
            print(_red("Some checks failed. See above."))

    return 0 if overall_ok else 1


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    sys.exit(run(json_output=args.json))


if __name__ == "__main__":
    main()