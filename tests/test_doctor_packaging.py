#!/usr/bin/env python3
"""Tests for zero-to-one packaging metadata and doctor.py readiness checks (#536).

Pure offline checks. The only child process is the existing doctor.py CLI
invocation through process_utils, matching the repository subprocess policy.
"""
import contextlib
import importlib.util
import io
import json
import re
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from process_utils import hidden_run, python_executable  # noqa: E402

FAKE_SECRET = "CONTENTOPS_FAKE_SECRET_7f3a9c2e_DO_NOT_ECHO"


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _norm_name(raw):
    return raw.strip().lower().replace("_", "-")


def _req_map(specs):
    out = {}
    for item in specs:
        text = item.strip()
        if not text or text.startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_.-]+)\s*(.*)$", text)
        if not m:
            continue
        out[_norm_name(m.group(1))] = m.group(2).strip()
    return out


def _requirements_lines():
    path = ROOT / "requirements.txt"
    if not path.is_file():
        return []
    return [line for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")]


def _check_by_name(data, name):
    for check in data.get("checks", []):
        if check.get("name") == name:
            return check
    return None


class TestPackagingMetadata(unittest.TestCase):
    def setUp(self):
        self.pyproject_path = ROOT / "pyproject.toml"

    def test_pyproject_parses_and_declares_src_layout(self):
        self.assertTrue(self.pyproject_path.is_file(), "pyproject.toml is missing")
        with self.pyproject_path.open("rb") as fh:
            data = tomllib.load(fh)
        self.assertEqual(data.get("build-system", {}).get("build-backend"),
                         "setuptools.build_meta")
        project = data.get("project", {})
        self.assertEqual(project.get("name"), "x-superplay-contentops")
        self.assertEqual(data.get("tool", {}).get("setuptools", {}).get("package-dir"),
                         {"": "src"})
        req = project.get("requires-python", "")
        m = re.match(r"^>=\s*(\d+)\.(\d+)$", req.strip())
        self.assertIsNotNone(m, f"requires-python must be >=3.10, got {req!r}")
        self.assertGreaterEqual((int(m.group(1)), int(m.group(2))), (3, 10))

    def test_dependency_groups_and_requirements_alignment(self):
        self.assertTrue(self.pyproject_path.is_file(), "pyproject.toml is missing")
        with self.pyproject_path.open("rb") as fh:
            data = tomllib.load(fh)
        project = data.get("project", {})
        core = _req_map(project.get("dependencies", []))
        self.assertEqual(core.get("pillow"), "")
        self.assertEqual(core.get("pyyaml"), "")

        extras = project.get("optional-dependencies", {})
        for group in ("graphic", "video", "metrics", "dev", "all"):
            self.assertIn(group, extras, f"optional dependency group {group} is missing")

        video = _req_map(extras.get("video", []))
        self.assertEqual(video.get("pyjianyingdraft"), "==0.3.1")
        graphic = _req_map(extras.get("graphic", []))
        self.assertIn("wechatpy", graphic)
        self.assertIn("playwright", graphic)
        metrics = _req_map(extras.get("metrics", []))
        self.assertIn("bilibili-api-python", metrics)
        dev = _req_map(extras.get("dev", []))
        self.assertIn("pytest", dev)
        self.assertEqual(dev.get("pyjianyingdraft"), "==0.3.1")
        all_deps = _req_map(extras.get("all", []))
        for group in ("video", "graphic", "metrics", "dev"):
            for name in _req_map(extras.get(group, [])):
                self.assertIn(name, all_deps, f"all extra is missing {name}")

        req_path = ROOT / "requirements.txt"
        self.assertTrue(req_path.is_file(), "requirements.txt is missing")
        requirements = _req_map(_requirements_lines())
        expected = {
            "pillow": "",
            "pyyaml": "",
            "pyjianyingdraft": "==0.3.1",
            "pytest": "",
        }
        for name, version_spec in expected.items():
            self.assertEqual(requirements.get(name), version_spec,
                             f"requirements.txt must carry {name}{version_spec}")

        for name, version_spec in requirements.items():
            declared = [core.get(name), video.get(name), graphic.get(name),
                        metrics.get(name), dev.get(name)]
            self.assertIn(version_spec, [v for v in declared if v is not None],
                          f"requirements.txt pin for {name} differs from pyproject.toml")

        ci_text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        install_lines = "\n".join(
            line for line in ci_text.splitlines() if "pip install" in line)
        for token in ("Pillow", "PyYAML", "pyJianYingDraft==0.3.1", "pytest"):
            self.assertIn(token, install_lines,
                          f"ci.yml install step does not pin {token}")

    def test_root_packaging_files_allowed_by_repo_policy(self):
        policy = load("check_repo_policy")
        for name in ("pyproject.toml", "requirements.txt"):
            self.assertNotIn(name, policy.FORBIDDEN_ROOT)


class TestDoctorReadiness(unittest.TestCase):
    def test_doctor_json_reports_packaging_and_readiness(self):
        result = hidden_run(
            [python_executable(), "scripts/doctor.py", "--json"],
            cwd=str(ROOT), timeout=90,
        )
        self.assertIn(result.returncode, (0, 1), result.stderr)
        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise AssertionError(f"doctor --json output is not valid JSON: {exc}")

        names = [c.get("name") for c in data.get("checks", [])]
        for legacy in ("python", "node", "ffmpeg", "ffprobe", "git",
                       "easel_checkout", "repo_layout"):
            self.assertIn(legacy, names)
        for new_name in ("python_packages", "credential_files", "track_readiness"):
            self.assertIn(new_name, names, f"doctor.py --json missing {new_name}")

        packages = _check_by_name(data, "python_packages")
        self.assertIsNotNone(packages)
        core = packages.get("core", {})
        optional = packages.get("optional", {})
        self.assertTrue({"Pillow", "PyYAML"} <= set(core))
        self.assertTrue({"pyJianYingDraft", "pytest", "playwright",
                         "wechatpy", "bilibili-api-python"} <= set(optional))
        core_missing = [name for name, info in core.items() if not info.get("installed")]
        self.assertEqual(bool(packages.get("ok")), not core_missing,
                         "python_packages ok must depend only on core packages")
        for name, info in optional.items():
            if not info.get("installed"):
                hint = info.get("install_hint", "")
                self.assertIn("pip install", hint,
                              f"missing optional {name} has no actionable install hint")
        for name, info in core.items():
            if not info.get("installed"):
                self.assertIn("pip install", info.get("install_hint", ""))

        cred = _check_by_name(data, "credential_files")
        self.assertIsNotNone(cred)
        self.assertEqual(cred.get("mode"), "existence_only")
        self.assertFalse(cred.get("read_contents", True))
        self.assertEqual([item.get("path") for item in cred.get("files", [])],
                         [".env", ".private/wechat.env"])
        for item in cred.get("files", []):
            self.assertIn("exists", item)
            self.assertNotIn("content", item)
            self.assertNotIn("value", item)

        tracks = _check_by_name(data, "track_readiness")
        self.assertIsNotNone(tracks)
        for key in ("graphic_offline", "video_offline", "dev_test"):
            self.assertIn(key, tracks)
            self.assertIsInstance(tracks[key].get("ready"), bool)

    def test_missing_optional_does_not_fail_core_and_gives_install_command(self):
        doctor = load("doctor")
        present = {
            "Pillow": "12.0.0",
            "PyYAML": "6.0.0",
            "pyJianYingDraft": "0.3.1",
            "pytest": "8.0.0",
            "playwright": "1.0.0",
            "wechatpy": "1.0.0",
            "bilibili-api-python": "1.0.0",
        }
        baseline = doctor.evaluate_python_packages(present)
        self.assertTrue(baseline["ok"])
        self.assertEqual(baseline["core_missing"], [])

        partial = dict(present)
        partial["playwright"] = None
        result = doctor.evaluate_python_packages(partial)
        self.assertTrue(result["ok"], "missing optional package must not fail the core check")
        self.assertIn("playwright", result["optional_missing"])
        hint = result["optional"]["playwright"]["install_hint"]
        self.assertIn("pip install", hint)
        self.assertIn("graphic", hint)

        wrong_pin = dict(present)
        wrong_pin["pyJianYingDraft"] = "0.2.1"
        pinned = doctor.evaluate_python_packages(wrong_pin)
        self.assertTrue(pinned["ok"])
        self.assertFalse(pinned["optional"]["pyJianYingDraft"]["version_ok"])
        self.assertIn("0.3.1", pinned["optional"]["pyJianYingDraft"]["install_hint"])

        no_core = dict(present)
        no_core["Pillow"] = None
        broken = doctor.evaluate_python_packages(no_core)
        self.assertFalse(broken["ok"])
        self.assertIn("Pillow", broken["core_missing"])
        self.assertIn("pip install", broken["core"]["Pillow"]["install_hint"])

        tracks_ok = doctor.evaluate_track_readiness(baseline)
        for key in ("graphic_offline", "video_offline", "dev_test"):
            self.assertTrue(tracks_ok[key]["ready"], key)

        video_missing = dict(present)
        video_missing["pyJianYingDraft"] = None
        tracks_missing = doctor.evaluate_track_readiness(
            doctor.evaluate_python_packages(video_missing))
        self.assertTrue(tracks_missing["graphic_offline"]["ready"])
        self.assertFalse(tracks_missing["video_offline"]["ready"])
        self.assertIn("pyJianYingDraft", tracks_missing["video_offline"]["missing"])
        self.assertFalse(tracks_missing["dev_test"]["ready"])

    def test_credential_check_never_prints_file_contents(self):
        doctor = load("doctor")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".env").write_text(
                f"WECHAT_1_APPSECRET={FAKE_SECRET}\n", encoding="utf-8")
            (root / ".private").mkdir()
            (root / ".private" / "wechat.env").write_text(
                f"WECHAT_2_APPSECRET={FAKE_SECRET}\n", encoding="utf-8")

            buf = io.StringIO()
            with mock.patch.object(doctor, "ROOT", root), \
                    contextlib.redirect_stdout(buf):
                code = doctor.run(json_output=True)
            output = buf.getvalue()
            self.assertIn(code, (0, 1))
            self.assertNotIn(FAKE_SECRET, output,
                             "doctor output leaked credential file contents")
            data = json.loads(output)
            cred = _check_by_name(data, "credential_files")
            self.assertIsNotNone(cred)
            files = {item["path"]: item for item in cred["files"]}
            self.assertTrue(files[".env"]["exists"])
            self.assertTrue(files[".private/wechat.env"]["exists"])
            self.assertFalse(cred.get("read_contents", True))
            # The diagnostic check must not modify or expose the files.
            self.assertIn(FAKE_SECRET,
                          (root / ".env").read_text(encoding="utf-8"))

        with tempfile.TemporaryDirectory() as empty:
            check = doctor._check_credential_files(Path(empty))
            files = {item["path"]: item for item in check["files"]}
            self.assertFalse(files[".env"]["exists"])
            self.assertFalse(files[".private/wechat.env"]["exists"])


class TestRunbookBootstrapInvocation(unittest.TestCase):
    def test_runbooks_use_powershell_invocation(self):
        expected = "powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1"
        for rel in ("docs/RUNBOOK.md", "docs/RUNBOOK.zh-CN.md"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("python scripts/bootstrap.ps1", text, rel)
            self.assertIn(expected, text, rel)


if __name__ == "__main__":
    unittest.main(verbosity=2)
