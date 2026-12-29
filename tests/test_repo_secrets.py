"""Offline regression tests for Issue #535 repo-wide secret/path hygiene gate.

Synthetic fixtures only: every key-shaped or host-path-shaped literal below is
generated for the test and is not a real credential or a real machine path.
The scanner must catch them, report only file/line/rule, and never echo the
matched value in stdout or stderr.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "scripts", ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import check_repo_secrets as checker  # noqa: E402
from process_utils import hidden_run, python_executable  # noqa: E402


def _git(root: Path, *args: str) -> None:
    result = hidden_run(["git", *args], cwd=str(root), text=True, timeout=60)
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)


def _write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _commit(root: Path) -> None:
    _git(root, "init")
    _git(root, "add", "-A")
    _git(
        root,
        "-c", "user.name=test",
        "-c", "user.email=test@example.com",
        "commit", "-m", "fixture",
    )


def _run_cli(root: Path, *args: str):
    return hidden_run(
        [python_executable(), str(ROOT / "scripts" / "check_repo_secrets.py"),
         "--root", str(root), *args],
        cwd=str(ROOT),
        timeout=120,
    )


# Synthetic fixtures (not real credentials). Built at runtime so no static
# constant in the repository equals the full secret-shaped value.
SYNTHETIC_SK = "sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2"
SYNTHETIC_GHP = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
SYNTHETIC_PAT = "github_pat_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
SYNTHETIC_AWS = "AKIA" + "IOSFODNN7EXAMPLX"
SYNTHETIC_PRIVATE_KEY_HEADER = "-----BEGIN " + "PRIVATE KEY-----"
SYNTHETIC_URL = "https://demo:" + "S3cr3tPassw0rd" + "@example.com/repo.git"
SYNTHETIC_APPSECRET = "WECHAT_1_APPSECRET=" + "deadbeefcafebabe1234"
SYNTHETIC_BARE_APPSECRET = "APPSECRET = " + '"hardcodedsecret123"'

SYNTHETIC_SECRETS = (
    SYNTHETIC_SK,
    SYNTHETIC_GHP,
    SYNTHETIC_PAT,
    SYNTHETIC_AWS,
    SYNTHETIC_PRIVATE_KEY_HEADER,
    SYNTHETIC_URL,
    "deadbeefcafebabe1234",
    "hardcodedsecret123",
)


class RepoSecretDetectionTests(unittest.TestCase):
    def test_synthetic_secret_shapes_are_detected_with_line_and_rule(self) -> None:
        lines = [
            "plain line",
            f"openai = {SYNTHETIC_SK}",
            f"github = {SYNTHETIC_GHP}",
            f"fine_grained = {SYNTHETIC_PAT}",
            f"aws = {SYNTHETIC_AWS}",
            SYNTHETIC_PRIVATE_KEY_HEADER,
            f"remote = {SYNTHETIC_URL}",
            SYNTHETIC_APPSECRET,
            SYNTHETIC_BARE_APPSECRET,
        ]
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _write(root, "src/config.py", "\n".join(lines) + "\n")
            _commit(root)
            found = checker.scan(root)

        by_line = {(item["file"], item["line"], item["rule"]) for item in found}
        expected = {
            ("src/config.py", 2, "openai_sk_key"),
            ("src/config.py", 3, "github_ghp_token"),
            ("src/config.py", 4, "github_pat_token"),
            ("src/config.py", 5, "aws_access_key_id"),
            ("src/config.py", 6, "private_key_block"),
            ("src/config.py", 7, "credential_url"),
            ("src/config.py", 8, "hardcoded_appsecret"),
            ("src/config.py", 9, "hardcoded_appsecret"),
        }
        self.assertTrue(expected <= by_line, by_line)

    def test_host_absolute_paths_are_detected(self) -> None:
        lines = [
            r"win_user = C:\Users\RealName\Documents\project",
            r"win_proj = D:\Projects\secret-plan\notes.md",
            "unix_user = /Users/realname/work/notes.md",
        ]
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _write(root, "docs/notes.md", "\n".join(lines) + "\n")
            _commit(root)
            found = checker.scan(root)

        by_line = {(item["line"], item["rule"]) for item in found}
        self.assertIn((1, "windows_user_path"), by_line)
        self.assertIn((2, "windows_project_path"), by_line)
        self.assertIn((3, "unix_home_path"), by_line)

    def test_cli_output_never_echoes_matched_values(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _write(
                root,
                "src/leak.py",
                f"key = {SYNTHETIC_SK}\nurl = {SYNTHETIC_URL}\n"
                f"app = {SYNTHETIC_APPSECRET}\n",
            )
            _write(root, "docs/notes.md", "path = C:\\Users\\RealName\\secret\n")
            _commit(root)

            result = _run_cli(root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            combined = (result.stdout or "") + "\n" + (result.stderr or "")
            for secret in SYNTHETIC_SECRETS:
                self.assertNotIn(secret, combined, "secret value echoed in output")
            self.assertNotIn("RealName", combined)
            self.assertIn("src/leak.py:1: openai_sk_key", combined)
            self.assertIn("docs/notes.md:1: windows_user_path", combined)

    def test_json_output_structure_and_redaction(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _write(root, "src/leak.py", f"key = {SYNTHETIC_SK}\n")
            _commit(root)

            result = _run_cli(root, "--json")
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            data = json.loads(result.stdout)
            self.assertEqual(data["schema"], checker.SCHEMA)
            self.assertFalse(data["ok"])
            self.assertEqual(
                data["violations"],
                [{"file": "src/leak.py", "line": 1, "rule": "openai_sk_key"}],
            )
            for secret in SYNTHETIC_SECRETS:
                self.assertNotIn(secret, result.stdout)
                self.assertNotIn(secret, result.stderr)

    def test_binary_files_are_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            path = root / "assets" / "blob.bin"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"\x00\x01" + SYNTHETIC_SK.encode("ascii") + b"\x00")
            _commit(root)
            self.assertEqual(checker.scan(root), [])


class RepoSecretAllowlistTests(unittest.TestCase):
    def test_placeholder_examples_and_empty_env_values_pass(self) -> None:
        placeholder_text = "\n".join([
            "WECHAT_1_APPID=",
            "WECHAT_1_APPSECRET=",
            "WECHAT_2_APPID=",
            "WECHAT_2_APPSECRET=",
            "PEXELS_API_KEY=",
            "PIXABAY_API_KEY=",
            "# sk-<your-key-goes-here>",
            "# https://example.com/plain/path",
            "# https://user:<password>@example.com/repo.git",
            r"# C:\Users\<user>\project",
            "# /Users/<user>/project",
        ]) + "\n"
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _write(root, ".env.example", placeholder_text)
            _commit(root)
            self.assertEqual(checker.scan(root), [])
            result = _run_cli(root)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("repo-secrets PASS", result.stdout)

    def test_explicit_allowlist_fixture_passes_only_on_the_named_line(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _write(
                root,
                "docs/fixture.md",
                f"line one\nsynthetic = {SYNTHETIC_SK}\nline three\n",
            )
            _commit(root)
            entry = checker.AllowlistEntry(
                path="docs/fixture.md",
                rule="openai_sk_key",
                line=2,
                reason="synthetic fixture in test",
            )
            with patch.object(checker, "ALLOWLIST", (entry,)):
                self.assertEqual(checker.scan(root), [])
            wrong_line = checker.AllowlistEntry(
                path="docs/fixture.md",
                rule="openai_sk_key",
                line=3,
                reason="does not cover line 2",
            )
            with patch.object(checker, "ALLOWLIST", (wrong_line,)):
                found = checker.scan(root)
            self.assertEqual(
                found,
                [{"file": "docs/fixture.md", "line": 2, "rule": "openai_sk_key"}],
            )

    def test_clean_repository_passes_json_ok_true(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _write(root, "README.md", "A clean project with plain documentation.\n")
            _commit(root)
            result = _run_cli(root, "--json")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            data = json.loads(result.stdout)
            self.assertTrue(data["ok"])
            self.assertEqual(data["violations"], [])
            self.assertGreaterEqual(data["tracked_files"], 1)

    def test_git_list_failure_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            _write(root, "README.md", "not a git repository\n")
            result = _run_cli(root)
            self.assertEqual(result.returncode, 1)
            self.assertIn("REFUSED", result.stdout + result.stderr)

    def test_real_repository_scan_exits_zero(self) -> None:
        result = _run_cli(ROOT)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("repo-secrets PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
