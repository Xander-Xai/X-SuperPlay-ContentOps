#!/usr/bin/env python3
"""Offline tests for the thin loopback launcher of upstream Easel native workbench."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import easel_workbench as wb  # noqa: E402


class EaselWorkbenchLauncherTests(unittest.TestCase):
    def test_status_reports_missing_runtime_without_host_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            info = wb.inspect_environment(Path(tmp))
            self.assertFalse(info["ready"])
            self.assertFalse(info["web_app_present"])
            self.assertFalse(info["frontend_dist_present"])
            self.assertNotIn(str(Path(tmp)), str(info))

    def test_non_loopback_host_is_refused_before_loading_app(self):
        with mock.patch.object(wb, "_load_upstream_app") as load:
            with self.assertRaises(wb.WorkbenchConfigError):
                wb.serve(host="0.0.0.0", runtime="auto")
            load.assert_not_called()

    def test_invalid_runtime_and_port_are_refused(self):
        for kwargs in ({"runtime": "unknown"}, {"port": 80}, {"port": 99999}):
            with self.assertRaises(wb.WorkbenchConfigError):
                wb.serve(**kwargs)

    def test_auto_runtime_leaves_env_unlocked_and_binds_loopback(self):
        fake_app = object()
        captured = {}

        def fake_launch(app, host, port):
            captured["app"] = app
            captured["host"] = host
            captured["port"] = port
            captured["runtime_env_during_serve"] = os.environ.get("EASEL_AGENT_RUNTIME")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "easel-v030"
            (root / "web").mkdir(parents=True)
            (root / "web" / "app.py").write_text("# stub", encoding="utf-8")
            with mock.patch.dict(os.environ, {"EASEL_AGENT_RUNTIME": "sentinel"}), \
                 mock.patch.object(wb, "_load_upstream_app", return_value=fake_app), \
                 mock.patch.object(wb, "_launch_uvicorn", side_effect=fake_launch):
                wb.serve(port=7864, host="localhost", runtime="auto", easel_root=root)
                self.assertEqual(os.environ.get("EASEL_AGENT_RUNTIME"), "sentinel")

        self.assertIs(captured["app"], fake_app)
        self.assertEqual(captured["host"], "127.0.0.1")
        self.assertEqual(captured["port"], 7864)
        self.assertIsNone(captured["runtime_env_during_serve"])

    def test_explicit_runtime_sets_env_only_during_serve(self):
        captured = {}

        def fake_launch(app, host, port):
            captured["runtime_env"] = os.environ.get("EASEL_AGENT_RUNTIME")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "web").mkdir()
            (root / "web" / "app.py").write_text("# stub", encoding="utf-8")
            with mock.patch.dict(os.environ, {}, clear=False), \
                 mock.patch.object(wb, "_load_upstream_app", return_value=object()), \
                 mock.patch.object(wb, "_launch_uvicorn", side_effect=fake_launch):
                os.environ.pop("EASEL_AGENT_RUNTIME", None)
                wb.serve(port=7890, runtime="opencode", easel_root=root)
                self.assertNotIn("EASEL_AGENT_RUNTIME", os.environ)
        self.assertEqual(captured["runtime_env"], "opencode")

    def test_cli_rejects_non_loopback_with_nonzero_exit(self):
        rc = wb.main(["serve", "--host", "0.0.0.0", "--port", "7864"])
        self.assertEqual(rc, 2)


class WorkbenchCwdRegressionTests(unittest.TestCase):
    def test_cwd_restored_after_serve_returns(self):
        orig_cwd = os.getcwd()

        def fake_load(root):
            os.chdir(root)
            return object()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "web").mkdir()
            (root / "web" / "app.py").write_text("# stub", encoding="utf-8")
            with mock.patch.object(wb, "_load_upstream_app", side_effect=fake_load), \
                 mock.patch.object(wb, "_launch_uvicorn", return_value=None):
                wb.serve(port=7864, runtime="auto", easel_root=root)
        self.assertEqual(os.getcwd(), orig_cwd)


if __name__ == "__main__":
    unittest.main()
