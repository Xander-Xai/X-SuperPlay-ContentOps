#!/usr/bin/env python3
"""Admit a captured terminal recording into the project's M5 asset manifest.

A capture written by ``scripts/capture_terminal_evidence.py`` lands as
``work/raw/<capture_id>.mp4`` with its proof at
``receipts/captures/<capture_id>.json``. This is the doorway into
``sources/assets.json``: it checks both artifacts exist, validates the proof
and the raw bytes against each other, requires the project's
``script/claim-map.json`` (never fabricated; the minimal shape is printed when
absent), and then calls ``contentops.media.recording_intake.intake`` with the
account policy, crop, trim and claim bindings.

Exit codes: 0 accepted, 1 blocked/refused (including a missing claim map),
2 usage error. It never marks anything publishable or production-ready.

Examples
--------
    python scripts/admit_capture.py --project projects/my-video \\
        --capture-id terminal-python-version --claim C01 \\
        --crop 0,120,1080,900 --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT / "src", ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from contentops.evidence._common import ContractError, sha256_file  # noqa: E402
from contentops.evidence.capture import CaptureProof  # noqa: E402
from contentops.media.recording_intake import (  # noqa: E402
    ACCEPTED,
    CLAIM_MAP,
    RECEIPT,
    RecordingIntakeError,
    RecordingRequest,
    intake,
)

CAPTURE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
CAPTURE_RAW_DIR = Path("work") / "raw"
CAPTURE_PROOF_DIR = Path("receipts") / "captures"
INTAKE_SCHEMA = "contentops.recording-intake/v1"


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass


def _crop(text: str) -> Dict[str, int]:
    parts = [part.strip() for part in text.replace(" ", ",").split(",") if part.strip()]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("--crop 需要 4 个整数：x,y,width,height")
    try:
        x, y, width, height = (int(part) for part in parts)
    except ValueError:
        raise argparse.ArgumentTypeError("--crop 的四个值都必须是整数") from None
    return {"x": x, "y": y, "width": width, "height": height}


def required_claim_map_example(claim_ids: Sequence[str]) -> Dict[str, Any]:
    """The minimal ``script/claim-map.json`` shape a human must author.

    Derived from ``recording_intake._known_claims`` (``claims[].claim_id``)
    together with ``recording_derivative._claim_binding`` (schema
    ``contentops.claim-map/v1`` and non-empty ``claims[].text``).
    """
    ids = [str(claim).strip() for claim in claim_ids if str(claim).strip()]
    if not ids:
        ids = ["<claim_id>"]
    return {
        "schema": "contentops.claim-map/v1",
        "claims": [
            {"claim_id": claim_id,
             "text": "<the exact claim text this footage supports>"}
            for claim_id in ids
        ],
    }


def _refusal(code: str, reason: str, *, capture_id: str = "",
             extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "verdict": "REFUSED",
        "reason_code": code,
        "reason": reason,
        "capture_id": capture_id,
        "production_ready": False,
        "publish_authorized": False,
    }
    if extra:
        payload.update(extra)
    return payload


def admit(project: Path, capture_id: str, claim_ids: Sequence[str], *,
          crop: Optional[Dict[str, int]] = None,
          in_ms: Optional[int] = None, out_ms: Optional[int] = None,
          dry_run: bool = False,
          repo_root: Path = ROOT,
          probe: Any = None) -> Dict[str, Any]:
    """Verify the capture artifacts, then hand the recording to ``intake``."""
    project = Path(project)
    raw_path = project / CAPTURE_RAW_DIR / f"{capture_id}.mp4"
    proof_path = project / CAPTURE_PROOF_DIR / f"{capture_id}.json"

    if not proof_path.is_file():
        return _refusal(
            "CAPTURE_PROOF_MISSING",
            f"capture proof not found: project://receipts/captures/{capture_id}.json; "
            f"run scripts/capture_terminal_evidence.py with an approved plan first",
            capture_id=capture_id)
    if not raw_path.is_file():
        return _refusal(
            "CAPTURE_RAW_MISSING",
            f"raw capture not found: project://work/raw/{capture_id}.mp4; "
            f"the proof exists but the recording does not",
            capture_id=capture_id)

    try:
        proof_document = json.loads(proof_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return _refusal("CAPTURE_PROOF_INVALID",
                        f"capture proof is not readable JSON: {exc}", capture_id=capture_id)
    if not isinstance(proof_document, dict):
        return _refusal("CAPTURE_PROOF_INVALID",
                        "capture proof must be a JSON object", capture_id=capture_id)
    try:
        proof = CaptureProof.from_dict(proof_document)
    except (ContractError, ValueError, TypeError, KeyError, AttributeError) as exc:
        return _refusal("CAPTURE_PROOF_INVALID",
                        f"capture proof failed validation: {exc}", capture_id=capture_id)
    if proof.capture_id != capture_id:
        return _refusal("CAPTURE_PROOF_INVALID",
                        f"capture proof names {proof.capture_id!r}, not {capture_id!r}",
                        capture_id=capture_id)

    try:
        actual_sha = sha256_file(raw_path)
    except OSError as exc:
        return _refusal("CAPTURE_RAW_MISSING",
                        f"raw capture is unreadable: {exc}", capture_id=capture_id)
    expected_sha = str((proof.recording or {}).get("sha256") or "")
    if actual_sha != expected_sha:
        return _refusal(
            "CAPTURE_SHA_MISMATCH",
            f"raw capture sha256 {actual_sha} does not match the capture proof "
            f"({expected_sha}); the recording changed after capture",
            capture_id=capture_id)

    if not (project / CLAIM_MAP).is_file():
        return _refusal(
            "CLAIM_MAP_MISSING",
            "script/claim-map.json is missing; a human must author it before this "
            "capture can be admitted (admit_capture never fabricates one)",
            capture_id=capture_id,
            extra={
                "claim_map_path": CLAIM_MAP.as_posix(),
                "required_claim_map": required_claim_map_example(claim_ids),
                "claim_map_note": (
                    "intake requires claims[].claim_id; a full contentops.claim-map/v1 "
                    "consumed by ClaimMap also needs map_id, package_id and per-claim "
                    "revision, kind, assertion_about, support_status, permission_scope"),
            })

    request = RecordingRequest(
        path=raw_path,
        claim_ids=list(claim_ids),
        crop=crop,
        source_ref=f"project://receipts/captures/{capture_id}.json",
        in_ms=in_ms,
        out_ms=out_ms,
    )
    return intake(project, request, repo_root=Path(repo_root), probe=probe,
                  apply=not dry_run, write=True)


def _emit(payload: Dict[str, Any], *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    print(f"verdict: {payload.get('verdict')} ({payload.get('reason_code')})")
    if payload.get("capture_id"):
        print(f"capture_id: {payload['capture_id']}")
    print(f"reason: {payload.get('reason', '')}")
    files = payload.get("files")
    if isinstance(files, list):
        for row in files:
            if isinstance(row, dict):
                print(f"asset: {row.get('asset_id')} -> {row.get('repo_path')}")
    bindings = payload.get("bindings")
    if isinstance(bindings, list):
        for row in bindings:
            if isinstance(row, dict):
                print(f"claim: {row.get('claim_id')} resolved={row.get('resolved')}")
    required = payload.get("required_claim_map")
    if required is not None:
        print(f"required_claim_map ({payload.get('claim_map_path')}):")
        print(json.dumps(required, ensure_ascii=False, indent=2))
        if payload.get("claim_map_note"):
            print(f"note: {payload['claim_map_note']}")
    if payload.get("schema") == INTAKE_SCHEMA:
        print(f"receipt: {RECEIPT.as_posix()}")
    if payload.get("does_not_claim"):
        print(f"does_not_claim: {payload['does_not_claim']}")


def main(argv: Optional[List[str]] = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(
        description="Admit a captured terminal recording (work/raw/<capture_id>.mp4) "
                    "into the project's M5 asset manifest via recording_intake.")
    parser.add_argument("--project", required=True, help="项目目录")
    parser.add_argument("--capture-id", required=True,
                        help="capture_id from the approved terminal capture plan")
    parser.add_argument("--claim", action="append", required=True,
                        help="绑定的 claim_id，可重复")
    parser.add_argument("--crop", type=_crop, default=None,
                        help="裁切矩形 x,y,width,height（ALLOWED_CROPPED 账号必填）")
    parser.add_argument("--in-ms", type=int, default=None, help="可用区间起点（毫秒）")
    parser.add_argument("--out-ms", type=int, default=None, help="可用区间终点（毫秒）")
    parser.add_argument("--dry-run", action="store_true",
                        help="只判定不落盘（不复制文件、不写素材清单，仍写回执）")
    parser.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    parser.add_argument("--root", default=str(ROOT),
                        help="repository root (defaults to this checkout)")
    args = parser.parse_args(argv)

    project = Path(args.project).expanduser()
    if not project.is_absolute():
        project = (Path.cwd() / project).resolve()
    if not project.is_dir():
        print(f"项目目录不存在：{project}", file=sys.stderr)
        return 2
    if not CAPTURE_ID_RE.fullmatch(args.capture_id):
        print(f"--capture-id 非法：{args.capture_id!r}", file=sys.stderr)
        return 2
    root = Path(args.root).expanduser()
    if not root.is_dir():
        print(f"仓库根目录不存在：{root}", file=sys.stderr)
        return 2

    try:
        payload = admit(project, args.capture_id, args.claim,
                        crop=args.crop, in_ms=args.in_ms, out_ms=args.out_ms,
                        dry_run=args.dry_run, repo_root=root)
    except RecordingIntakeError as exc:
        print(f"请求无效：{exc}", file=sys.stderr)
        return 2
    _emit(payload, as_json=args.json)
    return 0 if payload.get("verdict") == ACCEPTED else 1


if __name__ == "__main__":
    raise SystemExit(main())
