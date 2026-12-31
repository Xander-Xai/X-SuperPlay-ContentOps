"""Simulated-recording material chain: capture plan -> assets -> claims (#550 T7).

The founder authorized using the future-intelligence Round 3 film as a
*simulated* screen-recording stand-in for the 1024 account. That material may
travel the formal chain (capture plan, asset manifest, claims) only while it is
labelled as simulated at every hop and never claims to be a real capture:

* the project declares ``simulated_recording: true`` and ``real_recording: false``;
* the capture plan never marks a beat as ``direct_observation`` (a simulated
  stand-in cannot show an observed result);
* every simulated asset is ``generated: true``, ``evidence_capable: false``,
  ``simulated_recording: true``, ``real_recording: false`` and carries an
  explicit simulated label (模拟 / simulated);
* every claim that cites simulated material is a disclosure-only note
  (``claim_basis`` / ``disclosure_only`` / ``non_evidence``), never a factual
  claim;
* each recorded sha256 matches the actual bytes.

This module reports; it never upgrades the material to evidence, never sets
``production_ready`` and never publishes.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA = "contentops.simulated-recording-chain/v1"
CAPTURE_PLAN_REL = Path("script") / "capture-plan.json"
ASSETS_REL = Path("sources") / "assets.json"
CLAIMS_REL = Path("script") / "claims.json"
SOURCE_RECORD_REL = Path("sources") / "simulated-recording-source.json"
PROJECT_REL = Path("project.yaml")


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _sha256(path: Path) -> Optional[str]:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
        return digest.hexdigest()
    except OSError:
        return None


def _looks_like_simulated(asset: Dict[str, Any]) -> bool:
    return (asset.get("simulated_recording") is True
            or str(asset.get("type") or "").upper().startswith("SIMULATED_RECORDING"))


def _labelled(value: Any) -> bool:
    text = str(value or "")
    return "模拟" in text or "simulated" in text.casefold()


def check_chain(project: "str | Path", *, root: Optional["str | Path"] = None) -> Dict[str, Any]:
    """Validate the simulated-recording chain. Read-only; returns a report."""
    project = Path(project).resolve()
    repo_root = Path(root).resolve() if root is not None else Path(__file__).resolve().parents[3]
    problems: List[str] = []

    config: Dict[str, Any] = {}
    if (project / PROJECT_REL).is_file():
        try:
            import yaml
            loaded = yaml.safe_load((project / PROJECT_REL).read_text(encoding="utf-8"))
            config = loaded if isinstance(loaded, dict) else {}
        except Exception:  # noqa: BLE001
            problems.append("project.yaml is unreadable")
    if config.get("simulated_recording") is not True:
        problems.append("PROJECT_NOT_MARKED_SIMULATED: project.yaml needs simulated_recording: true")
    if config.get("real_recording") is not False:
        problems.append("PROJECT_MUST_DECLARE_REAL_RECORDING_FALSE: project.yaml needs real_recording: false")

    capture = _read_json(project / CAPTURE_PLAN_REL)
    capture_beats = capture.get("beats") if isinstance(capture, dict) else None
    if not isinstance(capture_beats, list) or not capture_beats:
        problems.append("CAPTURE_PLAN_MISSING: script/capture-plan.json has no beats")
        capture_beats = []
    for index, beat in enumerate(capture_beats, 1):
        if not isinstance(beat, dict):
            continue
        if beat.get("evidence_need") == "direct_observation":
            problems.append(
                f"capture-plan beat {index} ({beat.get('beat_id')}) says direct_observation; "
                "simulated recording material cannot show an observed result")

    assets_doc = _read_json(project / ASSETS_REL) or {}
    simulated_assets: List[str] = []
    for asset in assets_doc.get("assets") or []:
        if not isinstance(asset, dict) or not _looks_like_simulated(asset):
            continue
        asset_id = str(asset.get("id") or "")
        simulated_assets.append(asset_id)
        if asset.get("simulated_recording") is not True:
            problems.append(f"{asset_id}: simulated asset must declare simulated_recording: true")
        if asset.get("real_recording") is not False:
            problems.append(f"{asset_id}: simulated asset must declare real_recording: false")
        if asset.get("generated") is not True:
            problems.append(f"{asset_id}: simulated asset must declare generated: true")
        if asset.get("evidence_capable") is not False:
            problems.append(f"{asset_id}: simulated asset must declare evidence_capable: false")
        if not _labelled(asset.get("label") or asset.get("notes")):
            problems.append(f"{asset_id}: simulated asset needs an explicit simulated label")
        label = str(asset.get("repo_path") or "")
        path = (repo_root / label) if label and not Path(label).is_absolute() else Path(label)
        if not path.is_file():
            problems.append(f"{asset_id}: asset file missing: {label}")
        else:
            actual = _sha256(path)
            if actual != asset.get("sha256"):
                problems.append(f"{asset_id}: sha256 mismatch (recorded {str(asset.get('sha256'))[:12]}, actual {str(actual)[:12]})")
    if not simulated_assets:
        problems.append("NO_SIMULATED_ASSET: sources/assets.json declares no simulated recording asset")

    claims_doc = _read_json(project / CLAIMS_REL) or {}
    disclosure_claims: List[str] = []
    for claim in claims_doc.get("claims") or []:
        if not isinstance(claim, dict):
            continue
        claim_id = str(claim.get("id") or claim.get("claim_id") or "")
        refs = [str(item) for item in claim.get("artifacts") or [] if isinstance(item, str)]
        text = str(claim.get("text") or "")
        uses_simulated = (any(ref in simulated_assets for ref in refs)
                          or claim.get("simulated_recording") is True
                          or "模拟录屏" in text
                          or "simulated" in text.casefold())
        if not uses_simulated:
            continue
        disclosure = bool(
            (isinstance(claim.get("claim_basis"), str) and claim["claim_basis"].strip())
            or claim.get("disclosure_only") is True
            or claim.get("non_evidence") is True)
        if not disclosure:
            problems.append(
                f"{claim_id}: cites simulated material without a disclosure-only claim_basis; "
                "it would read as a factual claim")
        else:
            disclosure_claims.append(claim_id)

    source_record = _read_json(project / SOURCE_RECORD_REL)
    source_ok = None
    if source_record is not None:
        source_ok = (source_record.get("simulated_recording") is True
                     and source_record.get("real_recording") is False
                     and _labelled(source_record.get("label")))
        if not source_ok:
            problems.append("sources/simulated-recording-source.json is not marked simulated / not real")

    return {
        "schema": SCHEMA,
        "project": project.name,
        "simulated_assets": simulated_assets,
        "disclosure_claims": disclosure_claims,
        "capture_beats": len(capture_beats),
        "source_record_ok": source_ok,
        "real_recording": False,
        "simulated": True,
        "problems": problems,
        "ok": not problems,
        "production_ready": False,
        "publish_authorized": False,
        "note": ("模拟录屏素材（来自未来智能成片），非真实线上操作录屏。Never evidence, "
                 "never a real capture, never production ready."),
    }


def write_receipt(project: "str | Path", report: Dict[str, Any]) -> Path:
    project = Path(project)
    target = project / "receipts" / "simulated-recording-chain.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8", newline="\n")
    return target


__all__ = ["SCHEMA", "check_chain", "write_receipt"]
