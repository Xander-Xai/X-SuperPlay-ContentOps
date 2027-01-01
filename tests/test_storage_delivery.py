#!/usr/bin/env python3
"""Tests for the deliverable storage module (contentops.storage).

Offline only: no network, no real cloud transfer. Adapter behaviour is covered
through injected runners that simulate the subset of ``rclone``, ``lark-cli``
and ``bdpan`` the adapters use.

Standalone: ``python tests/test_storage_delivery.py``.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops import paths  # noqa: E402
from contentops.storage import (  # noqa: E402
    StorageError,
    build_manifest,
    deliver,
    destination_statuses,
    load_registry,
    verify_delivery,
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _result(returncode: int = 0, stdout: str = "", stderr: str = ""):
    return types.SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


class _IsolatedOutputRoot(unittest.TestCase):
    """Point CONTENTOPS_OUTPUT_ROOT at a temp dir and clear storage env."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.out_root = self.root / "out"
        self.out_root.mkdir()
        env_patch = mock.patch.dict(os.environ, {paths.OUTPUT_ROOT_ENV: str(self.out_root)}, clear=False)
        env_patch.start()
        self.addCleanup(env_patch.stop)
        for name in ("CONTENTOPS_STORAGE_CONFIG", "CONTENTOPS_FEISHU_DRIVE_FOLDER",
                     "CONTENTOPS_RCLONE", "CONTENTOPS_BDPAN_BIN", "CONTENTOPS_LARK_CLI"):
            os.environ.pop(name, None)
        previous = paths._env_loaded
        paths._env_loaded = True
        self.addCleanup(setattr, paths, "_env_loaded", previous)
        self.source = self.root / "source"
        self.source.mkdir()

    def write_source(self, name: str, data: bytes) -> Path:
        path = self.source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def write_registry(self, destinations, default="local") -> Path:
        path = self.root / "destinations-test.json"
        path.write_text(
            json.dumps(
                {
                    "schema": "contentops.storage-destinations/v1",
                    "default_destination": default,
                    "destinations": destinations,
                }
            ),
            encoding="utf-8",
        )
        return path


class RegistryTests(_IsolatedOutputRoot):
    def test_shipped_registry_lists_the_four_destinations(self):
        registry = load_registry()
        self.assertEqual(registry["default_destination"], "local")
        self.assertEqual(set(registry["destinations"]), {"local", "baidu", "google_drive", "feishu"})
        self.assertTrue(registry["destinations"]["google_drive"].cross_border)
        self.assertEqual(registry["destinations"]["baidu"].backend, "bdpan")
        self.assertEqual(registry["destinations"]["feishu"].backend, "lark_cli")
        self.assertEqual(registry["destinations"]["google_drive"].backend, "rclone")

    def test_registry_report_has_probe_and_default(self):
        report = destination_statuses()
        rows = {row["id"]: row for row in report["destinations"]}
        self.assertTrue(rows["local"]["default"])
        self.assertEqual(rows["local"]["probe"]["status"], "READY")
        self.assertEqual(report["schema"], "contentops.storage-destinations-report/v1")

    def test_bad_schema_is_rejected(self):
        bad = self.root / "bad.json"
        bad.write_text(json.dumps({"schema": "nope", "destinations": []}), encoding="utf-8")
        with self.assertRaises(StorageError) as ctx:
            load_registry(bad)
        self.assertEqual(ctx.exception.code, "INVALID_REGISTRY")

    def test_unknown_destination_blocks(self):
        src = self.write_source("a.txt", b"hello")
        receipt = deliver(src, destination="nope")
        self.assertEqual(receipt["status"], "BLOCKED")
        self.assertEqual(receipt["blockers"][0]["code"], "UNKNOWN_DESTINATION")

    def test_env_config_override(self):
        config = self.write_registry(
            [
                {
                    "id": "local",
                    "name": "Local",
                    "provider": "local",
                    "backend": "local",
                    "root": "@deliverables",
                    "accepts_sensitivity": ["L0", "L1", "L2"],
                }
            ]
        )
        with mock.patch.dict(os.environ, {"CONTENTOPS_STORAGE_CONFIG": str(config)}):
            registry = load_registry()
        self.assertEqual(list(registry["destinations"]), ["local"])


class ManifestTests(_IsolatedOutputRoot):
    def test_file_manifest_hashes_the_bytes(self):
        src = self.write_source("one.bin", b"abc")
        manifest = build_manifest(src)
        self.assertEqual(manifest["kind"], "file")
        self.assertEqual(manifest["sha256"], _sha256(b"abc"))
        self.assertEqual(manifest["digest"], manifest["sha256"])
        self.assertEqual(manifest["file_count"], 1)
        self.assertEqual(manifest["bytes"], 3)

    def test_directory_manifest_is_deterministic(self):
        src = self.source / "pack"
        (src / "b").mkdir(parents=True)
        (src / "a.txt").write_bytes(b"a")
        (src / "b" / "c.txt").write_bytes(b"c")
        manifest = build_manifest(src)
        self.assertEqual(manifest["kind"], "directory")
        self.assertEqual([item["path"] for item in manifest["files"]], ["a.txt", "b/c.txt"])
        self.assertEqual(manifest["bytes"], 2)
        self.assertEqual(len(manifest["tree_sha256"]), 64)
        self.assertEqual(build_manifest(src)["tree_sha256"], manifest["tree_sha256"])

    def test_empty_directory_is_refused(self):
        empty = self.source / "empty"
        empty.mkdir()
        with self.assertRaises(StorageError) as ctx:
            build_manifest(empty)
        self.assertEqual(ctx.exception.code, "EMPTY_SOURCE")

    def test_missing_source_is_refused(self):
        with self.assertRaises(StorageError) as ctx:
            build_manifest(self.source / "missing")
        self.assertEqual(ctx.exception.code, "SOURCE_NOT_FOUND")


class LocalDeliveryTests(_IsolatedOutputRoot):
    def test_dry_run_writes_nothing_and_reports_plan(self):
        src = self.write_source("deliverable.txt", b"payload")
        receipt = deliver(src, target="2026-12-31/deliverable.txt")
        self.assertEqual(receipt["schema"], "contentops.storage-delivery/v1")
        self.assertEqual(receipt["status"], "DRY_RUN")
        self.assertFalse(receipt["transfer"]["performed"])
        self.assertFalse(receipt["verification"]["verified"])
        self.assertFalse(receipt["production_ready"])
        self.assertFalse(receipt["publish_authorized"])
        self.assertEqual(receipt["target"]["uri"], "local://deliverables/2026-12-31/deliverable.txt")
        self.assertFalse((self.out_root / "deliverables").exists())
        self.assertTrue(receipt["asset"]["asset_id"].startswith("XSP-ASSET-"))
        self.assertNotIn(str(self.root), json.dumps(receipt, ensure_ascii=False))

    def test_apply_copies_and_verifies(self):
        src = self.write_source("deliverable.txt", b"payload")
        receipt = deliver(src, target="2026-12-31/deliverable.txt", dry_run=False)
        self.assertEqual(receipt["status"], "DELIVERED")
        self.assertTrue(receipt["transfer"]["performed"])
        self.assertTrue(receipt["verification"]["verified"])
        self.assertEqual(receipt["verification"]["method"], "sha256")
        target = self.out_root / "deliverables" / "2026-12-31" / "deliverable.txt"
        self.assertEqual(target.read_bytes(), b"payload")

    def test_second_delivery_refuses_overwrite_until_approved(self):
        src = self.write_source("deliverable.txt", b"v1")
        first = deliver(src, target="same/name.txt", dry_run=False)
        self.assertEqual(first["status"], "DELIVERED")
        src.write_bytes(b"v2")
        second = deliver(src, target="same/name.txt", dry_run=False)
        self.assertEqual(second["status"], "BLOCKED")
        self.assertEqual(second["blockers"][0]["code"], "TARGET_EXISTS")
        third = deliver(src, target="same/name.txt", dry_run=False, approve_overwrite=True)
        self.assertEqual(third["status"], "DELIVERED")
        self.assertTrue(third["transfer"]["overwrite"])
        target = self.out_root / "deliverables" / "same" / "name.txt"
        self.assertEqual(target.read_bytes(), b"v2")

    def test_directory_delivery_and_verify(self):
        pack = self.source / "pack"
        (pack / "sub").mkdir(parents=True)
        (pack / "index.html").write_bytes(b"<h1>x</h1>")
        (pack / "sub" / "poster.png").write_bytes(b"png-bytes")
        receipt = deliver(pack, target="2026-12-31/pack", dry_run=False)
        self.assertEqual(receipt["status"], "DELIVERED")
        self.assertTrue(receipt["verification"]["verified"])
        self.assertEqual(receipt["asset"]["hash_kind"], "tree_sha256")
        target = self.out_root / "deliverables" / "2026-12-31" / "pack"
        self.assertEqual((target / "sub" / "poster.png").read_bytes(), b"png-bytes")
        verified = verify_delivery(pack, target="2026-12-31/pack")
        self.assertEqual(verified["status"], "VERIFIED")
        (target / "index.html").write_bytes(b"tampered")
        mismatch = verify_delivery(pack, target="2026-12-31/pack")
        self.assertEqual(mismatch["status"], "MISMATCH")

    def test_path_traversal_is_refused(self):
        src = self.write_source("a.txt", b"x")
        receipt = deliver(src, target="../escape.txt", dry_run=False)
        self.assertEqual(receipt["status"], "BLOCKED")
        self.assertEqual(receipt["blockers"][0]["code"], "INVALID_TARGET")

    def test_l3_never_leaves_through_delivery(self):
        src = self.write_source("secret.txt", b"secret")
        receipt = deliver(src, destination="local", sensitivity="L3", dry_run=False)
        self.assertEqual(receipt["status"], "BLOCKED")
        self.assertIn("SENSITIVITY_L3_LOCAL_ONLY", [item["code"] for item in receipt["blockers"]])

    def test_cloud_rejects_l2(self):
        src = self.write_source("a.txt", b"x")
        receipt = deliver(src, destination="baidu", sensitivity="L2")
        self.assertEqual(receipt["status"], "BLOCKED")
        self.assertIn("SENSITIVITY_NOT_ACCEPTED", [item["code"] for item in receipt["blockers"]])

    def test_cross_border_requires_explicit_authorisation(self):
        src = self.write_source("a.txt", b"x")
        config = self.write_registry(
            [
                {
                    "id": "drive",
                    "name": "Drive",
                    "provider": "google_drive",
                    "backend": "rclone",
                    "remote": "gdrive",
                    "binary": str(self.root / "missing-rclone"),
                    "cross_border": True,
                    "accepts_sensitivity": ["L0", "L1", "L2"],
                }
            ],
            default="drive",
        )
        blocked = deliver(src, destination="drive", sensitivity="L2", registry_path=config)
        self.assertIn("CROSS_BORDER_NOT_AUTHORIZED", [item["code"] for item in blocked["blockers"]])
        allowed = deliver(
            src,
            destination="drive",
            sensitivity="L2",
            registry_path=config,
            authorize_cross_border=True,
        )
        codes = [item["code"] for item in allowed["blockers"]]
        self.assertNotIn("CROSS_BORDER_NOT_AUTHORIZED", codes)
        self.assertIn("TOOL_NOT_INSTALLED", codes)

    def test_missing_source_blocks(self):
        receipt = deliver(self.source / "nope.txt")
        self.assertEqual(receipt["status"], "BLOCKED")
        self.assertEqual(receipt["blockers"][0]["code"], "SOURCE_NOT_FOUND")

    def test_invalid_sensitivity_blocks(self):
        src = self.write_source("a.txt", b"x")
        receipt = deliver(src, sensitivity="L9")
        self.assertEqual(receipt["status"], "BLOCKED")
        self.assertEqual(receipt["blockers"][0]["code"], "INVALID_SENSITIVITY")

    def test_disabled_destination_blocks(self):
        src = self.write_source("a.txt", b"x")
        config = self.write_registry(
            [
                {
                    "id": "local",
                    "name": "Local",
                    "provider": "local",
                    "backend": "local",
                    "root": "@deliverables",
                    "enabled": False,
                    "accepts_sensitivity": ["L0", "L1", "L2"],
                }
            ]
        )
        receipt = deliver(src, registry_path=config)
        self.assertEqual(receipt["status"], "BLOCKED")
        self.assertEqual(receipt["blockers"][0]["code"], "DESTINATION_DISABLED")

    def test_default_target_is_date_partitioned(self):
        src = self.write_source("clip.mp4", b"video")
        receipt = deliver(src, dry_run=False)
        self.assertEqual(receipt["status"], "DELIVERED")
        self.assertRegex(receipt["target"]["path"], r"^\d{4}-\d{2}-\d{2}/clip\.mp4$")


class _FakeRclone:
    """Simulate the rclone subset the adapter uses, backed by a temp dir."""

    def __init__(self, remote_root: Path):
        self.remote_root = remote_root
        self.calls: list[list[str]] = []
        self.fail_transfer = False
        self.size_override = None
        self.hash_override = None

    def _resolve(self, spec: str) -> Path:
        _, _, path = spec.partition(":")
        return self.remote_root / path if path else self.remote_root

    def __call__(self, cmd, *, cwd=None, timeout=600):
        self.calls.append(list(cmd))
        sub = cmd[1]
        if sub == "lsf":
            recursive = "-R" in cmd
            target = self._resolve(cmd[-1])
            if not target.exists():
                return _result(3, "", "directory not found")
            if recursive:
                if target.is_file():
                    return _result(0, target.name + "\n")
                names = [p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()]
                return _result(0, "\n".join(names))
            if target.is_file():
                return _result(0, target.name + "\n")
            return _result(0, "\n".join(sorted(p.name for p in target.iterdir())))
        if sub == "copyto":
            if self.fail_transfer:
                return _result(1, "", "boom")
            target = self._resolve(cmd[3])
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cmd[2], target)
            return _result(0)
        if sub == "copy":
            if self.fail_transfer:
                return _result(1, "", "boom")
            shutil.copytree(cmd[2], self._resolve(cmd[3]), dirs_exist_ok=True)
            return _result(0)
        if sub == "size":
            target = self._resolve(cmd[-1])
            if not target.exists():
                return _result(3, "", "not found")
            if target.is_file():
                count, total = 1, target.stat().st_size
            else:
                files = [p for p in target.rglob("*") if p.is_file()]
                count, total = len(files), sum(p.stat().st_size for p in files)
            if self.size_override is not None:
                count, total = self.size_override
            return _result(0, json.dumps({"count": count, "bytes": total}))
        if sub == "hashsum":
            target = self._resolve(cmd[-1])
            if not target.is_file():
                return _result(0, "")
            digest = self.hash_override or _sha256(target.read_bytes())
            return _result(0, f"{digest}  {target.name}")
        return _result(1, "", f"unsupported fake subcommand {sub}")


class RcloneAdapterTests(_IsolatedOutputRoot):
    def setUp(self):
        super().setUp()
        self.bin = self.root / "rclone-fake"
        self.bin.write_text("#!/bin/sh\n", encoding="utf-8")
        self.config = self.write_registry(
            [
                {
                    "id": "google_drive",
                    "name": "Google Drive",
                    "provider": "google_drive",
                    "backend": "rclone",
                    "remote": "gdrive",
                    "remote_path": "X-SuperPlay-ContentOps/deliverables",
                    "binary": str(self.bin),
                    "accepts_sensitivity": ["L0", "L1"],
                }
            ],
            default="google_drive",
        )
        self.fake = _FakeRclone(self.root / "remote")
        self.source_file = self.write_source("report.pdf", b"pdf-bytes")

    def test_dry_run_issues_no_transfer(self):
        receipt = deliver(self.source_file, registry_path=self.config, runner=self.fake, today="2026-12-31")
        self.assertEqual(receipt["status"], "DRY_RUN")
        self.assertEqual(
            receipt["target"]["uri"],
            "rclone://gdrive/X-SuperPlay-ContentOps/deliverables/2026-12-31/report.pdf",
        )
        self.assertFalse(any(call[1] in {"copyto", "copy"} for call in self.fake.calls))

    def test_file_upload_and_sha256_verification(self):
        receipt = deliver(self.source_file, registry_path=self.config, dry_run=False, runner=self.fake, today="2026-12-31")
        self.assertEqual(receipt["status"], "DELIVERED")
        self.assertEqual(receipt["verification"]["method"], "sha256")
        self.assertTrue(receipt["verification"]["verified"])
        subcommands = [call[1] for call in self.fake.calls]
        self.assertIn("copyto", subcommands)
        self.assertNotIn("sync", subcommands)
        remote_file = self.root / "remote" / "X-SuperPlay-ContentOps" / "deliverables" / "2026-12-31" / "report.pdf"
        self.assertEqual(remote_file.read_bytes(), b"pdf-bytes")

    def test_existing_remote_target_is_refused_without_approval(self):
        deliver(self.source_file, registry_path=self.config, dry_run=False, runner=self.fake)
        second = deliver(self.source_file, registry_path=self.config, dry_run=False, runner=self.fake)
        self.assertEqual(second["status"], "BLOCKED")
        self.assertEqual(second["blockers"][0]["code"], "TARGET_EXISTS")
        third = deliver(self.source_file, registry_path=self.config, dry_run=False, approve_overwrite=True, runner=self.fake)
        self.assertEqual(third["status"], "DELIVERED")
        self.assertTrue(third["transfer"]["overwrite"])
        self.assertTrue(third["transfer"]["approved_overwrite"])

    def test_reported_sha256_mismatch_fails_even_when_size_matches(self):
        self.fake.hash_override = "0" * 64
        receipt = deliver(self.source_file, registry_path=self.config, dry_run=False, runner=self.fake)
        self.assertEqual(receipt["status"], "FAILED")
        self.assertEqual(receipt["blockers"][0]["code"], "VERIFICATION_FAILED")
        self.assertFalse(receipt["verification"]["verified"])
        self.assertEqual(receipt["verification"]["method"], "sha256")

    def test_directory_upload_uses_size_count_verification(self):
        pack = self.source / "pack"
        pack.mkdir()
        (pack / "a.txt").write_bytes(b"aaa")
        (pack / "b.txt").write_bytes(b"bbbb")
        receipt = deliver(pack, registry_path=self.config, dry_run=False, runner=self.fake)
        self.assertEqual(receipt["status"], "DELIVERED")
        self.assertEqual(receipt["verification"]["method"], "size+count")
        self.assertTrue(receipt["verification"]["verified"])

    def test_transfer_failure_is_reported_not_claimed(self):
        self.fake.fail_transfer = True
        receipt = deliver(self.source_file, registry_path=self.config, dry_run=False, runner=self.fake)
        self.assertEqual(receipt["status"], "FAILED")
        self.assertEqual(receipt["blockers"][0]["code"], "TRANSFER_FAILED")
        self.assertTrue(receipt["transfer"]["attempted"])
        self.assertFalse(receipt["verification"]["verified"])

    def test_size_mismatch_fails_verification(self):
        self.fake.size_override = (1, 999)
        receipt = deliver(self.source_file, registry_path=self.config, dry_run=False, runner=self.fake)
        self.assertEqual(receipt["status"], "FAILED")
        self.assertEqual(receipt["blockers"][0]["code"], "VERIFICATION_FAILED")

    def test_missing_binary_blocks_before_any_call(self):
        config = self.write_registry(
            [
                {
                    "id": "google_drive",
                    "name": "Google Drive",
                    "provider": "google_drive",
                    "backend": "rclone",
                    "remote": "gdrive",
                    "binary": "definitely-not-an-rclone-binary-xyz",
                    "accepts_sensitivity": ["L0", "L1"],
                }
            ],
            default="google_drive",
        )
        receipt = deliver(self.source_file, registry_path=config, dry_run=False, runner=self.fake)
        self.assertEqual(receipt["status"], "BLOCKED")
        self.assertEqual(receipt["blockers"][0]["code"], "TOOL_NOT_INSTALLED")
        self.assertEqual(self.fake.calls, [])

    def test_verify_delivery_remote(self):
        deliver(self.source_file, target="x/report.pdf", registry_path=self.config, dry_run=False, runner=self.fake)
        result = verify_delivery(self.source_file, target="x/report.pdf", registry_path=self.config, runner=self.fake)
        self.assertEqual(result["status"], "VERIFIED")
        self.assertFalse(result["production_ready"])
        self.assertFalse(result["publish_authorized"])
        missing = verify_delivery(self.source_file, target="x/missing.pdf", registry_path=self.config, runner=self.fake)
        self.assertEqual(missing["status"], "BLOCKED")
        self.assertEqual(missing["blockers"][0]["code"], "TARGET_NOT_FOUND")


class _FakeLark:
    """Simulate the lark-cli drive subset the adapter uses."""

    def __init__(self, base_token: str):
        self.counter = 0
        self.calls: list[list[str]] = []
        self.omit_token = False
        self.corrupt_download = False
        self.folders: dict[str, list[dict]] = {base_token: []}
        self.files: dict[str, dict] = {}
        self.base_token = base_token

    def _new_token(self, prefix: str) -> str:
        self.counter += 1
        return f"{prefix}_{self.counter}"

    def _add(self, folder: str, entry: dict) -> None:
        self.folders.setdefault(folder, []).append(entry)

    def _ensure_path(self, folder: str, segments: list[str]) -> str:
        current = folder
        for segment in segments:
            for entry in self.folders.get(current, []):
                if entry["name"] == segment and entry["type"] == "folder":
                    current = entry["token"]
                    break
            else:
                token = self._new_token("fld")
                self.folders[token] = []
                self._add(current, {"name": segment, "type": "folder", "token": token})
                current = token
        return current

    def _push_dir(self, local: Path, folder: str, if_exists: str) -> None:
        for path in sorted(local.rglob("*")):
            rel = path.relative_to(local)
            if path.is_dir():
                self._ensure_path(folder, list(rel.parts))
            else:
                parent = self._ensure_path(folder, list(rel.parts[:-1]))
                name = rel.name
                existing = next((e for e in self.folders[parent] if e["name"] == name and e["type"] == "file"), None)
                if existing and if_exists != "overwrite":
                    continue
                data = path.read_bytes()
                if existing:
                    self.files[existing["token"]]["bytes"] = data
                else:
                    token = self._new_token("tok")
                    self.files[token] = {"name": name, "bytes": data}
                    self._add(parent, {"name": name, "type": "file", "token": token})

    def __call__(self, cmd, *, cwd=None, timeout=600):
        self.calls.append(list(cmd))
        if cmd[1:4] == ["drive", "files", "list"]:
            params = json.loads(cmd[cmd.index("--params") + 1])
            token = params.get("folder_token")
            if token not in self.folders:
                return _result(1, "", "bad folder")
            return _result(0, json.dumps({"code": 0, "data": {"files": self.folders[token], "has_more": False}}))
        if cmd[1:3] == ["drive", "+create-folder"]:
            name = cmd[cmd.index("--name") + 1]
            parent = cmd[cmd.index("--folder-token") + 1]
            token = self._new_token("fld")
            self.folders[token] = []
            self._add(parent, {"name": name, "type": "folder", "token": token})
            return _result(0, json.dumps({"code": 0, "data": {"token": token}}))
        if cmd[1:3] == ["drive", "+upload"]:
            source = Path(cmd[cmd.index("--file") + 1])
            folder = cmd[cmd.index("--folder-token") + 1]
            name = cmd[cmd.index("--name") + 1]
            if "--file-token" in cmd:
                token = cmd[cmd.index("--file-token") + 1]
                self.files[token]["bytes"] = source.read_bytes()
                self.files[token]["name"] = name
            else:
                token = self._new_token("tok")
                self.files[token] = {"name": name, "bytes": source.read_bytes()}
                self._add(folder, {"name": name, "type": "file", "token": token})
            if self.omit_token:
                return _result(0, json.dumps({"code": 0, "data": {}}))
            return _result(0, json.dumps({"code": 0, "data": {"file_token": token}}))
        if cmd[1:3] == ["drive", "+push"]:
            local = Path(cmd[cmd.index("--local-dir") + 1])
            folder = cmd[cmd.index("--folder-token") + 1]
            if_exists = cmd[cmd.index("--if-exists") + 1] if "--if-exists" in cmd else "skip"
            self._push_dir(local, folder, if_exists)
            return _result(0, json.dumps({"code": 0, "data": {"summary": {"failed": 0}}}))
        if cmd[1:3] == ["drive", "+download"]:
            token = cmd[cmd.index("--file-token") + 1]
            output = Path(cmd[cmd.index("--output") + 1])
            item = self.files.get(token)
            if item is None:
                return _result(1, "", "not found")
            data = b"tampered" if self.corrupt_download else item["bytes"]
            output.write_bytes(data)
            return _result(0, json.dumps({"code": 0}))
        return _result(1, "", f"unsupported fake lark command {cmd[1:]}")


class LarkAdapterTests(_IsolatedOutputRoot):
    def setUp(self):
        super().setUp()
        self.bin = self.root / "lark-cli-fake"
        self.bin.write_text("#!/bin/sh\n", encoding="utf-8")
        self.config = self.write_registry(
            [
                {
                    "id": "feishu",
                    "name": "Feishu",
                    "provider": "feishu_drive",
                    "backend": "lark_cli",
                    "folder_token_env": "CONTENTOPS_FEISHU_DRIVE_FOLDER",
                    "binary": str(self.bin),
                    "accepts_sensitivity": ["L0", "L1"],
                }
            ],
            default="feishu",
        )
        self.fake = _FakeLark("fld_base")
        self.source_file = self.write_source("article.md", b"# title\n")

    def _env(self):
        return mock.patch.dict(os.environ, {"CONTENTOPS_FEISHU_DRIVE_FOLDER": "fld_base"})

    def test_missing_folder_token_blocks(self):
        receipt = deliver(self.source_file, registry_path=self.config, dry_run=False, runner=self.fake)
        self.assertEqual(receipt["status"], "BLOCKED")
        self.assertEqual(receipt["blockers"][0]["code"], "NOT_CONFIGURED")
        self.assertEqual(self.fake.calls, [])

    def test_dry_run_writes_nothing(self):
        with self._env():
            receipt = deliver(self.source_file, registry_path=self.config, runner=self.fake, today="2026-12-31")
        self.assertEqual(receipt["status"], "DRY_RUN")
        self.assertEqual(receipt["target"]["uri"], "feishu://drive/fld_base/2026-12-31/article.md")
        self.assertEqual(self.fake.calls, [])

    def test_file_upload_nested_target_and_readback_verification(self):
        with self._env():
            receipt = deliver(
                self.source_file,
                target="2026-12-31/article.md",
                registry_path=self.config,
                dry_run=False,
                runner=self.fake,
            )
        self.assertEqual(receipt["status"], "DELIVERED")
        self.assertTrue(receipt["verification"]["verified"])
        uploads = [c for c in self.fake.calls if c[1:3] == ["drive", "+upload"]]
        self.assertEqual(len(uploads), 1)
        self.assertEqual(uploads[0][uploads[0].index("--name") + 1], "article.md")
        self.assertTrue(any(c[1:3] == ["drive", "+download"] for c in self.fake.calls))
        self.assertTrue(any(c[1:3] == ["drive", "+create-folder"] for c in self.fake.calls))

    def test_existing_file_requires_overwrite_approval(self):
        with self._env():
            deliver(self.source_file, target="article.md", registry_path=self.config, dry_run=False, runner=self.fake)
            blocked = deliver(self.source_file, target="article.md", registry_path=self.config, dry_run=False, runner=self.fake)
            self.assertEqual(blocked["status"], "BLOCKED")
            self.assertEqual(blocked["blockers"][0]["code"], "TARGET_EXISTS")
            replaced = deliver(
                self.source_file,
                target="article.md",
                registry_path=self.config,
                dry_run=False,
                approve_overwrite=True,
                runner=self.fake,
            )
            self.assertEqual(replaced["status"], "DELIVERED")
            uploads = [c for c in self.fake.calls if c[1:3] == ["drive", "+upload"]]
            self.assertEqual(len(uploads), 2)
            self.assertIn("--file-token", uploads[-1])

    def test_directory_upload_uses_push_and_readback(self):
        pack = self.source / "pack"
        (pack / "sub").mkdir(parents=True)
        (pack / "index.html").write_bytes(b"<h1>x</h1>")
        (pack / "sub" / "poster.png").write_bytes(b"png-bytes")
        with self._env():
            receipt = deliver(pack, target="2026-12-31/pack", registry_path=self.config, dry_run=False, runner=self.fake)
        self.assertEqual(receipt["status"], "DELIVERED")
        self.assertTrue(receipt["verification"]["verified"])
        pushes = [c for c in self.fake.calls if c[1:3] == ["drive", "+push"]]
        self.assertEqual(len(pushes), 1)
        self.assertNotIn("--delete-remote", pushes[0])
        with self._env():
            ok = verify_delivery(pack, target="2026-12-31/pack", registry_path=self.config, runner=self.fake)
        self.assertEqual(ok["status"], "VERIFIED")

    def test_existing_directory_requires_overwrite_approval(self):
        pack = self.source / "pack"
        pack.mkdir()
        (pack / "a.txt").write_bytes(b"a")
        with self._env():
            deliver(pack, target="pack", registry_path=self.config, dry_run=False, runner=self.fake)
            blocked = deliver(pack, target="pack", registry_path=self.config, dry_run=False, runner=self.fake)
            self.assertEqual(blocked["status"], "BLOCKED")
            self.assertEqual(blocked["blockers"][0]["code"], "TARGET_EXISTS")
            replaced = deliver(
                pack,
                target="pack",
                registry_path=self.config,
                dry_run=False,
                approve_overwrite=True,
                runner=self.fake,
            )
            self.assertEqual(replaced["status"], "DELIVERED")
            pushes = [c for c in self.fake.calls if c[1:3] == ["drive", "+push"]]
            self.assertEqual(pushes[-1][pushes[-1].index("--if-exists") + 1], "overwrite")

    def test_missing_token_in_upload_response_fails_closed(self):
        self.fake.omit_token = True
        with self._env():
            receipt = deliver(self.source_file, target="article.md", registry_path=self.config, dry_run=False, runner=self.fake)
        self.assertEqual(receipt["status"], "FAILED")
        self.assertEqual(receipt["blockers"][0]["code"], "VERIFICATION_FAILED")

    def test_verify_detects_mismatch(self):
        with self._env():
            deliver(self.source_file, target="article.md", registry_path=self.config, dry_run=False, runner=self.fake)
            self.fake.corrupt_download = True
            bad = verify_delivery(self.source_file, target="article.md", registry_path=self.config, runner=self.fake)
        self.assertEqual(bad["status"], "MISMATCH")
        self.assertFalse(bad["verified"])


class _FakeBdpan:
    """Simulate the bdpan CLI subset the adapter uses, backed by a temp dir."""

    def __init__(self, remote_root: Path):
        self.remote_root = remote_root
        self.calls: list[list[str]] = []
        self.force_rename = False
        self.corrupt_readback = False

    def _path(self, remote: str) -> Path:
        return self.remote_root / remote.strip("/")

    def _names(self, directory: Path) -> list[dict]:
        if not directory.exists() or not directory.is_dir():
            return []
        return [{"name": p.name, "path": str(p.name), "type": "folder" if p.is_dir() else "file"} for p in directory.iterdir()]

    def __call__(self, cmd, *, cwd=None, timeout=600):
        self.calls.append(list(cmd))
        args = cmd[1:]
        if not args:
            return _result(1, "", "missing command")
        sub = args[0]
        if sub == "ls":
            positional = []
            skip_next = False
            for item in args[1:]:
                if skip_next:
                    skip_next = False
                    continue
                if item in ("--agentname", "--session-input", "--session-id"):
                    skip_next = True
                    continue
                if item.startswith("--"):
                    continue
                positional.append(item)
            target = self._path(positional[0]) if positional else self.remote_root
            if not target.exists():
                return _result(1, json.dumps({"code": 1, "error": "path not found"}))
            return _result(0, json.dumps({"code": 0, "data": {"list": self._names(target)}}))
        if sub == "upload":
            local = Path(args[1])
            remote = args[2].rstrip("/")
            overwrite = "--overwrite" in args
            target = self._path(remote)
            if local.is_dir():
                shutil.copytree(local, target, dirs_exist_ok=True)
                return _result(0, json.dumps({"code": 0, "data": {"action": "created", "saved_path": remote, "remote_path": remote}}))
            data = local.read_bytes()
            action = "created"
            if target.exists():
                if overwrite:
                    action = "overwritten"
                elif target.read_bytes() == data:
                    action = "unchanged"
                else:
                    action = "renamed"
                    target = target.with_name(target.name + "_1")
                    remote = remote + "_1"
            if self.force_rename and action == "created":
                action = "renamed"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            return _result(0, json.dumps({"code": 0, "data": {"action": action, "saved_path": remote, "remote_path": remote}}))
        if sub == "download":
            remote = args[1].rstrip("/")
            local = Path(args[2])
            source = self._path(remote)
            if not source.exists():
                return _result(1, json.dumps({"code": 1, "error": "not found"}))
            if source.is_dir():
                shutil.copytree(source, local, dirs_exist_ok=True)
            else:
                local.parent.mkdir(parents=True, exist_ok=True)
                data = b"corrupted" if self.corrupt_readback else source.read_bytes()
                local.write_bytes(data)
            return _result(0, json.dumps({"code": 0}))
        return _result(1, "", f"unsupported fake bdpan command {sub}")


class BdpanAdapterTests(_IsolatedOutputRoot):
    def setUp(self):
        super().setUp()
        self.bin = self.root / "bdpan-fake"
        self.bin.write_text("#!/bin/sh\n", encoding="utf-8")
        self.config = self.write_registry(
            [
                {
                    "id": "baidu",
                    "name": "Baidu",
                    "provider": "baidu_netdisk",
                    "backend": "bdpan",
                    "remote_path": "X-SuperPlay-ContentOps/deliverables",
                    "binary": str(self.bin),
                    "accepts_sensitivity": ["L0", "L1"],
                }
            ],
            default="baidu",
        )
        self.fake = _FakeBdpan(self.root / "bdpan-remote")
        self.source_file = self.write_source("report.pdf", b"pdf-bytes")

    def test_dry_run_issues_no_upload(self):
        receipt = deliver(self.source_file, registry_path=self.config, runner=self.fake, today="2026-12-31")
        self.assertEqual(receipt["status"], "DRY_RUN")
        self.assertEqual(
            receipt["target"]["uri"],
            "bdpan://apps/bdpan/X-SuperPlay-ContentOps/deliverables/2026-12-31/report.pdf",
        )
        self.assertFalse(any("upload" in call for call in self.fake.calls))

    def test_file_upload_and_readback_verification(self):
        receipt = deliver(self.source_file, registry_path=self.config, dry_run=False, runner=self.fake, today="2026-12-31")
        self.assertEqual(receipt["status"], "DELIVERED")
        self.assertTrue(receipt["verification"]["verified"])
        self.assertEqual(receipt["verification"]["method"], "readback_sha256")
        uploads = [c for c in self.fake.calls if "upload" in c]
        self.assertEqual(len(uploads), 1)
        self.assertIn("--agentname", uploads[0])
        self.assertIn("--session-input", uploads[0])
        self.assertIn("--session-id", uploads[0])
        remote_file = self.root / "bdpan-remote" / "X-SuperPlay-ContentOps" / "deliverables" / "2026-12-31" / "report.pdf"
        self.assertEqual(remote_file.read_bytes(), b"pdf-bytes")

    def test_existing_file_requires_overwrite_approval(self):
        deliver(self.source_file, target="same/report.pdf", registry_path=self.config, dry_run=False, runner=self.fake)
        blocked = deliver(self.source_file, target="same/report.pdf", registry_path=self.config, dry_run=False, runner=self.fake)
        self.assertEqual(blocked["status"], "BLOCKED")
        self.assertEqual(blocked["blockers"][0]["code"], "TARGET_EXISTS")
        replaced = deliver(
            self.source_file,
            target="same/report.pdf",
            registry_path=self.config,
            dry_run=False,
            approve_overwrite=True,
            runner=self.fake,
        )
        self.assertEqual(replaced["status"], "DELIVERED")
        uploads = [c for c in self.fake.calls if "upload" in c]
        self.assertEqual(len(uploads), 2)
        self.assertIn("--overwrite", uploads[-1])

    def test_directory_upload_and_readback(self):
        pack = self.source / "pack"
        (pack / "sub").mkdir(parents=True)
        (pack / "a.txt").write_bytes(b"aaa")
        (pack / "sub" / "b.txt").write_bytes(b"bbb")
        receipt = deliver(pack, registry_path=self.config, dry_run=False, runner=self.fake)
        self.assertEqual(receipt["status"], "DELIVERED")
        self.assertTrue(receipt["verification"]["verified"])
        self.assertEqual(receipt["verification"]["method"], "readback_sha256")
        self.assertTrue(any("download" in c for c in self.fake.calls))

    def test_existing_directory_overwrite_is_unsupported(self):
        pack = self.source / "pack"
        pack.mkdir()
        (pack / "a.txt").write_bytes(b"aaa")
        deliver(pack, target="pack", registry_path=self.config, dry_run=False, runner=self.fake)
        blocked = deliver(pack, target="pack", registry_path=self.config, dry_run=False, runner=self.fake)
        self.assertEqual(blocked["status"], "BLOCKED")
        self.assertEqual(blocked["blockers"][0]["code"], "TARGET_EXISTS")
        overwrite = deliver(
            pack,
            target="pack",
            registry_path=self.config,
            dry_run=False,
            approve_overwrite=True,
            runner=self.fake,
        )
        self.assertEqual(overwrite["status"], "BLOCKED")
        self.assertEqual(overwrite["blockers"][0]["code"], "UNSUPPORTED_OPERATION")

    def test_readback_mismatch_fails(self):
        self.fake.corrupt_readback = True
        receipt = deliver(self.source_file, registry_path=self.config, dry_run=False, runner=self.fake)
        self.assertEqual(receipt["status"], "FAILED")
        self.assertEqual(receipt["blockers"][0]["code"], "VERIFICATION_FAILED")

    def test_unapproved_rename_is_reported_as_failure(self):
        self.fake.force_rename = True
        receipt = deliver(self.source_file, registry_path=self.config, dry_run=False, runner=self.fake)
        self.assertEqual(receipt["status"], "FAILED")
        self.assertFalse(receipt["verification"]["verified"])

    def test_missing_binary_blocks(self):
        config = self.write_registry(
            [
                {
                    "id": "baidu",
                    "name": "Baidu",
                    "provider": "baidu_netdisk",
                    "backend": "bdpan",
                    "binary": "definitely-not-a-bdpan-binary-xyz",
                    "accepts_sensitivity": ["L0", "L1"],
                }
            ],
            default="baidu",
        )
        receipt = deliver(self.source_file, registry_path=config, dry_run=False, runner=self.fake)
        self.assertEqual(receipt["status"], "BLOCKED")
        self.assertEqual(receipt["blockers"][0]["code"], "TOOL_NOT_INSTALLED")
        self.assertEqual(self.fake.calls, [])

    def test_verify_delivery(self):
        deliver(self.source_file, target="x/report.pdf", registry_path=self.config, dry_run=False, runner=self.fake)
        result = verify_delivery(self.source_file, target="x/report.pdf", registry_path=self.config, runner=self.fake)
        self.assertEqual(result["status"], "VERIFIED")
        missing = verify_delivery(self.source_file, target="x/missing.pdf", registry_path=self.config, runner=self.fake)
        self.assertEqual(missing["status"], "BLOCKED")
        self.assertEqual(missing["blockers"][0]["code"], "TARGET_NOT_FOUND")


def _load_cli():
    spec = importlib.util.spec_from_file_location("storage_deliver_cli", ROOT / "scripts" / "storage_deliver.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["storage_deliver_cli"] = module
    spec.loader.exec_module(module)
    return module


class CliTests(_IsolatedOutputRoot):
    def setUp(self):
        super().setUp()
        self.cli = _load_cli()

    def _run(self, argv):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = self.cli.main(argv)
        return code, json.loads(buffer.getvalue())

    def test_destinations_command(self):
        code, payload = self._run(["destinations"])
        self.assertEqual(code, 0)
        ids = {row["id"] for row in payload["destinations"]}
        self.assertIn("local", ids)

    def test_deliver_dry_run_then_apply_then_verify(self):
        src = self.write_source("clip.mp4", b"video-bytes")
        receipt_path = self.root / "receipts" / "delivery.json"
        code, payload = self._run(
            ["deliver", "--source", str(src), "--target", "cli/clip.mp4", "--receipt", str(receipt_path)]
        )
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "DRY_RUN")
        self.assertFalse((self.out_root / "deliverables").exists())
        self.assertTrue(receipt_path.is_file())

        code, payload = self._run(["deliver", "--source", str(src), "--target", "cli/clip.mp4", "--apply"])
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "DELIVERED")
        self.assertTrue((self.out_root / "deliverables" / "cli" / "clip.mp4").is_file())

        code, payload = self._run(["verify", "--source", str(src), "--target", "cli/clip.mp4"])
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "VERIFIED")

    def test_blocked_exit_code(self):
        src = self.write_source("secret.txt", b"secret")
        code, payload = self._run(["deliver", "--source", str(src), "--sensitivity", "L3", "--apply"])
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "BLOCKED")

    def test_verify_mismatch_exit_code(self):
        src = self.write_source("clip.mp4", b"video-bytes")
        self._run(["deliver", "--source", str(src), "--target", "cli/clip.mp4", "--apply"])
        target = self.out_root / "deliverables" / "cli" / "clip.mp4"
        target.write_bytes(b"tampered")
        code, payload = self._run(["verify", "--source", str(src), "--target", "cli/clip.mp4"])
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "MISMATCH")


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
