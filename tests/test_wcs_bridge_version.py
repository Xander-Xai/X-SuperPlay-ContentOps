"""The browser bridge rejects stale WeChatSync extensions before startup."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.platforms import wcs_bridge  # noqa: E402


def _manifest(root: Path, version: str) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "manifest.json").write_text(
        json.dumps({"manifest_version": 3, "version": version}), encoding="utf-8")
    return root


def test_accepts_supported_extension_and_future_patch(tmp_path: Path) -> None:
    assert wcs_bridge.ensure_supported_extension(_manifest(tmp_path / "minimum", "2.0.11")) == "2.0.11"
    assert wcs_bridge.ensure_supported_extension(_manifest(tmp_path / "newer", "2.0.13")) == "2.0.13"


def test_blocks_old_or_unreadable_extension(tmp_path: Path) -> None:
    for index, version in enumerate(("2.0.9", "not-a-version")):
        try:
            wcs_bridge.ensure_supported_extension(_manifest(tmp_path / str(index), version))
        except wcs_bridge.BridgeError as exc:
            assert "2.0.11" in str(exc) or "无法识别" in str(exc)
        else:
            raise AssertionError(f"expected extension {version} to be refused")
