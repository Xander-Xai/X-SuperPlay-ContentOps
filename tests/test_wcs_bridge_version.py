"""The browser bridge rejects stale WeChatSync extensions before startup."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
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


def test_internal_upload_transport_requires_scope_and_uses_private_library(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from contentops.platforms import delivery_gate

    events = []

    def authority_fixture(platform, project=None):
        assert platform == "csdn"
        events.append("scope")

    p = tmp_path / "fixture.png"
    p.write_bytes(b"synthetic fixture image bytes")

    def child(cmd, **kwargs):
        assert events == ["scope", "approved-file"]
        assert cmd[0] == "node"
        assert cmd[1].endswith("wcs_upload_images.cjs")
        assert cmd[-1] == "--internal-stdin"
        args = json.loads(kwargs["input"])
        assert args[:2] == ["--platform", "csdn"] and args[-1] == str(p)
        events.append("child-fixture")
        return SimpleNamespace(returncode=0, stdout=json.dumps(
            {"uploads": {str(p): "https://img.csdn.net/fixture"}}), stderr="")

    def file_fixture(platform, path, *, visual=False):
        assert platform == "csdn" and path == p and visual
        events.append("approved-file")

    def url_fixture(platform, path, url):
        assert platform == "csdn" and path == p and url == "https://img.csdn.net/fixture"
        events.append("registered-url")

    monkeypatch.setattr(delivery_gate, "require_formal_draft", authority_fixture)
    monkeypatch.setattr(delivery_gate, "require_transport_file", file_fixture)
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


def _run_node_upload(args, env_extra):
    import shutil
    from process_utils import hidden_run

    node = shutil.which("node")
    if node is None:
        pytest.skip("Node unavailable")
    helper = ROOT / "scripts" / "wcs_upload_images.cjs"
    env = {k: v for k, v in os.environ.items() if not k.startswith("WCS_UPLOAD")}
    env.update(env_extra)
    result = hidden_run(
        [node, str(helper), "--internal-stdin"],
        input=json.dumps(args), text=True, encoding="utf-8", errors="replace",
        env=env, timeout=15,
    )
    if result.returncode == 3221225786:  # STATUS_CONTROL_C_EXIT: host interrupted child
        pytest.skip("Node console child was interrupted by the host environment")
    return result


def test_node_helper_exposes_no_upload_export_and_no_self_keyed_mac():
    import shutil
    from process_utils import hidden_run

    helper = ROOT / "scripts" / "wcs_upload_images.cjs"
    source = helper.read_text(encoding="utf-8")
    assert "createHmac" not in source
    assert '"mac"' not in source
    assert "nonce" not in source
    bridge_source = (ROOT / "src" / "contentops" / "platforms" / "wcs_bridge.py").read_text(
        encoding="utf-8")
    assert "import hmac" not in bridge_source
    assert "hmac.new" not in bridge_source
    assert "secrets.token" not in bridge_source
    assert '"nonce"' not in bridge_source
    assert not hasattr(wcs_bridge, "_issue_upload_capability")
    assert not hasattr(wcs_bridge, "UPLOAD_CAPABILITY_SCHEMA")
    assert wcs_bridge.UPLOAD_MANIFEST_SCHEMA == "contentops.wcs-upload-manifest/v1"
    assert wcs_bridge.UPLOAD_MANIFEST_ENV == "WCS_UPLOAD_MANIFEST"
    assert wcs_bridge.UPLOAD_MANIFEST_TTL_SECONDS == 300

    node = shutil.which("node")
    if node is None:
        pytest.skip("Node unavailable")
    probe = hidden_run(
        [node, "-e", "const m=require(process.argv[1]);"
                     "process.stdout.write(typeof m._uploadFromStdin)", str(helper)],
        timeout=15, text=True, encoding="utf-8", errors="replace",
    )
    if probe.returncode == 3221225786:  # STATUS_CONTROL_C_EXIT: host interrupted child
        pytest.skip("Node console child was interrupted by the host environment")
    assert probe.returncode == 0, probe
    assert probe.stdout.strip() == "undefined"


def test_node_upload_manifest_is_required_and_structurally_bound(tmp_path):
    image = tmp_path / "fixture.png"
    image.write_bytes(b"reviewed bytes")
    other = tmp_path / "other.png"
    other.write_bytes(b"reviewed bytes")
    manifest_raw = wcs_bridge._issue_upload_manifest("csdn", [image])
    manifest = json.loads(manifest_raw)
    # Structural envelope only: no self-minted MAC, no caller-chosen nonce.
    assert set(manifest) == {"schema", "platform", "issued_at", "expires_at", "files"}
    assert manifest["schema"] == wcs_bridge.UPLOAD_MANIFEST_SCHEMA
    assert manifest["platform"] == "csdn"
    assert manifest["files"] == [{
        "path": str(image.resolve()),
        "sha256": hashlib.sha256(b"reviewed bytes").hexdigest(),
    }]
    assert manifest["expires_at"] - manifest["issued_at"] == wcs_bridge.UPLOAD_MANIFEST_TTL_SECONDS
    env = {"WCS_UPLOAD_MANIFEST": manifest_raw, "WECHATSYNC_TOKEN": "fixture-token-secret"}

    # Missing manifest: a token and stdin JSON alone authorize nothing.
    result = _run_node_upload(
        ["--platform", "csdn", str(image)],
        {"WECHATSYNC_TOKEN": "fixture-token-secret"},
    )
    assert result.returncode != 0, result
    doc = json.loads(result.stdout)
    assert doc["ok"] is False
    assert doc["error"] == "FORMAL_DRAFT_AUTHORITY_REQUIRED"
    assert doc["uploads"] == {}
    assert "fixture-token-secret" not in (result.stdout or "") + (result.stderr or "")

    # Malformed JSON and wrong schema fail closed.
    for bad in ("{not json", json.dumps({**manifest, "schema": "contentops.other/v1"})):
        result = _run_node_upload(
            ["--platform", "csdn", str(image)], {**env, "WCS_UPLOAD_MANIFEST": bad})
        assert result.returncode != 0
        doc = json.loads(result.stdout)
        assert doc["error"] == "UPLOAD_MANIFEST_INVALID" and doc["uploads"] == {}

    # Wrong platform.
    other_platform = wcs_bridge._issue_upload_manifest("zhihu", [image])
    result = _run_node_upload(
        ["--platform", "csdn", str(image)], {**env, "WCS_UPLOAD_MANIFEST": other_platform})
    assert result.returncode != 0
    assert json.loads(result.stdout)["error"] == "UPLOAD_MANIFEST_PLATFORM_MISMATCH"

    # Expired manifest.
    expired = wcs_bridge._issue_upload_manifest(
        "csdn", [image], ttl_seconds=60, now=int(time.time()) - 3600)
    result = _run_node_upload(
        ["--platform", "csdn", str(image)], {**env, "WCS_UPLOAD_MANIFEST": expired})
    assert result.returncode != 0
    assert json.loads(result.stdout)["error"] == "UPLOAD_MANIFEST_EXPIRED"

    # A different path with identical bytes is not in the manifest.
    result = _run_node_upload(["--platform", "csdn", str(other)], env)
    assert result.returncode != 0
    doc = json.loads(result.stdout)
    assert doc["error"] == "UPLOAD_MANIFEST_MISMATCH" and doc["uploads"] == {}

    # Bytes changed after the manifest was issued fail closed before upload.
    image.write_bytes(b"tampered bytes")
    result = _run_node_upload(["--platform", "csdn", str(image)], env)
    assert result.returncode != 0
    doc = json.loads(result.stdout)
    assert doc["error"] == "UPLOAD_MANIFEST_SHA_MISMATCH" and doc["uploads"] == {}
    assert "fixture-token-secret" not in (result.stdout or "") + (result.stderr or "")

    # File removed after the manifest was issued.
    image.unlink()
    result = _run_node_upload(["--platform", "csdn", str(image)], env)
    assert result.returncode != 0
    doc = json.loads(result.stdout)
    assert doc["error"] == "UPLOAD_MANIFEST_FILE_MISSING" and doc["uploads"] == {}


def test_node_upload_accepts_python_manifest_past_authority_gate(tmp_path):
    image = tmp_path / "fixture.png"
    image.write_bytes(b"reviewed bytes")
    manifest = wcs_bridge._issue_upload_manifest("csdn", [image])
    result = _run_node_upload(
        ["--platform", "csdn", "--retries", "1", "--timeout", "5000", str(image)],
        {"WCS_UPLOAD_MANIFEST": manifest, "SYNC_WS_PORT": "19527"},
    )
    assert result.returncode != 0, result
    doc = json.loads(result.stdout)
    assert doc["error"] not in {
        "FORMAL_DRAFT_AUTHORITY_REQUIRED", "UPLOAD_MANIFEST_INVALID",
        "UPLOAD_MANIFEST_EXPIRED", "UPLOAD_MANIFEST_PLATFORM_MISMATCH",
        "UPLOAD_MANIFEST_MISMATCH", "UPLOAD_MANIFEST_SHA_MISMATCH",
        "UPLOAD_MANIFEST_FILE_MISSING",
    }


def test_preupload_images_attaches_exact_bound_upload_manifest(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from contentops.platforms import delivery_gate

    image = tmp_path / "fixture.png"
    image.write_bytes(b"reviewed image bytes")
    seen = {}

    def child(cmd, **kwargs):
        seen["env"] = dict(kwargs.get("env") or {})
        return SimpleNamespace(returncode=0, stdout=json.dumps(
            {"uploads": {str(image.resolve()): "https://img.csdn.net/fixture"}}), stderr="")

    monkeypatch.setattr(delivery_gate, "require_formal_draft", lambda *a, **k: None)
    monkeypatch.setattr(delivery_gate, "require_transport_file",
                        lambda platform, path, *, visual=False: image.resolve())
    monkeypatch.setattr(delivery_gate, "register_uploaded_url", lambda *a, **k: None)
    monkeypatch.setattr(wcs_bridge, "hidden_run", child)
    result = wcs_bridge.preupload_images([image], platform="csdn", token="fixture-token-secret")
    assert result["ok"] is True, result
    manifest_raw = seen["env"].get(wcs_bridge.UPLOAD_MANIFEST_ENV)
    assert manifest_raw and "fixture-token-secret" not in manifest_raw
    manifest = json.loads(manifest_raw)
    assert set(manifest) == {"schema", "platform", "issued_at", "expires_at", "files"}
    assert "mac" not in manifest and "nonce" not in manifest
    assert manifest["schema"] == wcs_bridge.UPLOAD_MANIFEST_SCHEMA
    assert manifest["platform"] == "csdn"
    assert manifest["files"] == [{
        "path": str(image.resolve()),
        "sha256": hashlib.sha256(b"reviewed image bytes").hexdigest(),
    }]
    assert manifest["expires_at"] - manifest["issued_at"] == wcs_bridge.UPLOAD_MANIFEST_TTL_SECONDS


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
