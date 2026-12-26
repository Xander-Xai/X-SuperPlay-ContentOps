"""The browser bridge rejects stale WeChatSync extensions before startup."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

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


def test_non_x_transport_requires_active_formal_authority_before_child(tmp_path, monkeypatch):
    import pytest
    from contentops.platforms import delivery_gate

    def forbidden(*args, **kwargs):
        raise AssertionError("unapproved transport must not spawn a child")

    monkeypatch.setattr(wcs_bridge, "hidden_run", forbidden)
    for platform in ("zhihu", "csdn", "toutiao", "weibo"):
        with pytest.raises(delivery_gate.DraftAuthorityError):
            wcs_bridge.run_cli(["sync", "unread.md", "-p", platform], token="unused")
        with pytest.raises(delivery_gate.DraftAuthorityError):
            wcs_bridge.preupload_images([tmp_path / "unread.png"], platform=platform, token="unused")
    # A diagnostic is not external draft creation. No affirmative authority
    # field is fabricated for these read-only bridge operations.
    assert wcs_bridge.require_bridge_command(["auth", "csdn"]) is None
    assert wcs_bridge.require_bridge_command(["platforms"]) is None
    assert wcs_bridge.require_bridge_command(
        ["sync", "body.md", "-p", "csdn", "--title", "t", "--cover", "c"]) == "csdn"


def test_internal_upload_transport_uses_reviewed_bytes_not_paths(tmp_path, monkeypatch):
    import base64
    import hashlib
    from types import SimpleNamespace
    from contentops.platforms import delivery_gate

    events = []
    project = tmp_path / "project"
    project.mkdir()
    p = project / "fixture.png"
    image_bytes = b"synthetic-reviewed-image-bytes"

    def authority_fixture(platform, project_arg=None):
        assert platform == "csdn"
        events.append("scope")
        return SimpleNamespace(root=tmp_path, project=project, _attestation_nonce="fixture-nonce")

    def file_fixture(platform, path, *, visual=False):
        assert platform == "csdn" and path == p and visual
        events.append("approved-file")
        return p.resolve(), "assets/fixture.png", image_bytes

    def child(cmd, **kwargs):
        assert events == ["scope", "approved-file"]
        assert cmd[0] == "node"
        assert cmd[1].endswith("wcs_upload_images.cjs")
        assert cmd[2:] == ["--internal-batch-stdin"]
        payload = json.loads(kwargs["input"])
        assert payload["schema"] == "contentops.wcs-upload-batch/v1"
        assert payload["platform"] == "csdn" and payload["scope_platform"] == "csdn"
        assert payload["project"] == "project"
        assert payload["scope_nonce"] == "fixture-nonce"
        assert payload["timeout_ms"] == 45000
        assert payload["images"] == [{
            "ref": "assets/fixture.png",
            "sha256": hashlib.sha256(image_bytes).hexdigest(),
            "data": base64.b64encode(image_bytes).decode("ascii"),
        }]
        assert str(project.resolve()) not in json.dumps(payload)
        events.append("child-fixture")
        return SimpleNamespace(returncode=0, stdout=json.dumps(
            {"ok": True, "uploads": {"assets/fixture.png": "https://img.csdn.net/fixture"}}),
            stderr="")

    def url_fixture(platform, path, url):
        assert platform == "csdn" and path == p.resolve() and url == "https://img.csdn.net/fixture"
        events.append("registered-url")

    monkeypatch.setattr(delivery_gate, "require_formal_draft", authority_fixture)
    monkeypatch.setattr(delivery_gate, "read_transport_file", file_fixture)
    monkeypatch.setattr(delivery_gate, "register_uploaded_url", url_fixture)
    monkeypatch.setattr(wcs_bridge, "hidden_run", child)
    result = wcs_bridge.preupload_images([p], platform="csdn", token="fixture")
    assert result["ok"] and events == ["scope", "approved-file", "child-fixture", "registered-url"]


def test_direct_supported_node_upload_cli_refused_without_runtime(tmp_path):
    import shutil
    from process_utils import hidden_run

    node = shutil.which("node")
    if node is None:
        pytest.skip("Node unavailable")
    for platform in ("zhihu", "csdn", "toutiao", "weibo", "x"):
        result = None
        for _ in range(4):
            result = hidden_run([node, str(ROOT / "scripts" / "wcs_upload_images.cjs"),
                                 "--platform", platform, str(tmp_path / "unread.png")], timeout=10)
            if result.returncode == 2:
                break
        if result.returncode == 3221225786:  # STATUS_CONTROL_C_EXIT: host interrupted the child
            pytest.skip("Node console child was interrupted by the host environment")
        assert result.returncode == 2, result
        doc = json.loads(result.stdout)
        assert doc["error"] == "FORMAL_DRAFT_AUTHORITY_REQUIRED"
        assert doc["uploads"] == {}


def test_internal_node_batch_entry_requires_live_formal_scope_and_no_library_export(tmp_path):
    import shutil
    from process_utils import hidden_run

    node = shutil.which("node")
    if node is None:
        pytest.skip("Node unavailable")
    helper = ROOT / "scripts" / "wcs_upload_images.cjs"
    payload = {
        "schema": "contentops.wcs-upload-batch/v1",
        "platform": "csdn",
        "scope_platform": "csdn",
        "project": "projects/_local/fixture",
        "timeout_ms": 5000,
        "images": [{"ref": "assets/not-reviewed.png", "sha256": "0" * 64, "data": "eA=="}],
    }
    result = hidden_run(
        [node, str(helper), "--internal-batch-stdin"],
        input=json.dumps(payload), cwd=str(ROOT), timeout=15,
    )
    assert result.returncode == 2, result
    doc = json.loads(result.stdout)
    assert doc["error"] == "FORMAL_DRAFT_AUTHORITY_REQUIRED"
    assert doc["uploads"] == {}
    exported = hidden_run(
        [node, "-e",
         "const m = require(process.argv[1]); "
         "if (Object.keys(m).length) process.exit(9);",
         str(helper)],
        cwd=str(ROOT), timeout=15,
    )
    assert exported.returncode == 0, exported


def test_sync_rechecks_exact_body_and_cover_before_transport(tmp_path, monkeypatch):
    import pytest
    from types import SimpleNamespace
    from contentops.platforms import delivery_gate

    events = []
    body, cover = tmp_path / "body.md", tmp_path / "cover.png"

    def require_scope(platform, project=None):
        assert platform == "csdn"
        events.append("scope")

    def require_file(platform, path, *, visual=False):
        assert platform == "csdn"
        if path != (cover if visual else body):
            raise ValueError("fixture unapproved file")
        events.append("cover" if visual else "body")

    def require_cover(platform, value):
        assert platform == "csdn"
        if value == str(cover):
            events.append("cover")
        elif value == "https://img.csdn.net/approved":
            events.append("approved-url")
        else:
            raise ValueError("fixture unapproved cover")

    def require_title(platform, title):
        assert platform == "csdn"
        if title != "Reviewed title":
            raise ValueError("fixture unapproved title")
        events.append("title")

    monkeypatch.setattr(delivery_gate, "require_formal_draft", require_scope)
    monkeypatch.setattr(delivery_gate, "require_transport_file", require_file)
    monkeypatch.setattr(delivery_gate, "require_cover_file", require_cover)
    monkeypatch.setattr(delivery_gate, "require_transport_title", require_title)
    monkeypatch.setattr(wcs_bridge, "hidden_run", lambda *a, **k: (events.append("child-fixture") or
        SimpleNamespace(returncode=0, stdout='{}', stderr='')))
    for args in (["sync", str(tmp_path / "other.md"), "-p", "csdn"],
                 ["sync", str(body), "-p", "csdn", "--cover", str(tmp_path / "other.png")],
                 ["sync", str(body), "-p", "csdn", "--cover", "https://img.csdn.net/unapproved"],
                 ["sync", str(body), "-p", "csdn", "--title", "Unreviewed title"]):
        with pytest.raises(ValueError, match="fixture unapproved"):
            wcs_bridge.run_cli(args)
        assert "child-fixture" not in events
    events.clear()
    wcs_bridge.run_cli(["sync", str(body), "-p", "csdn", "--cover", str(cover), "--title", "Reviewed title"])
    assert events == ["scope", "body", "cover", "title", "child-fixture"]
    events.clear()
    wcs_bridge.run_cli(["sync", str(body), "-p", "csdn", "--cover", "https://img.csdn.net/approved",
                        "--title", "Reviewed title"])
    assert events == ["scope", "body", "approved-url", "title", "child-fixture"]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
