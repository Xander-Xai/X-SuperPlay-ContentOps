"""Tests for the skill reference integrity check.

The check exists because five installed content skills describe commands and
modules that live on an unmerged branch. A skill that names code this checkout
does not have is a false capability, and the only honest way to keep that
visible is to make it a test failure when the record stops matching reality.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "scripts", ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import check_skill_references as csr  # noqa: E402

STATUS_FILE = ROOT / "runtime" / "content-skill-status.json"


def _status(**overrides):
    record = {
        "schema": "contentops.content-skill-status/v1",
        "skills": [
            {
                "id": "demo-skill",
                "file": "demo-skill/SKILL.md",
                "state": "UNMERGED",
                "references": [],
            }
        ],
    }
    record.update(overrides)
    return record


class SkillReferenceStatusTests(unittest.TestCase):
    def test_status_file_is_valid_and_declares_the_installed_skills(self) -> None:
        data = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], "contentops.content-skill-status/v1")
        ids = {skill["id"] for skill in data["skills"]}
        self.assertIn("x-superplay-broll-production", ids)
        self.assertIn("x-superplay-capture-plan", ids)
        self.assertIn("x-superplay-source-research", ids)
        self.assertIn("x-superplay-design-direction", ids)
        self.assertIn("x-superplay-copy-orchestrator", ids)
        for skill in data["skills"]:
            self.assertIn(skill["state"], ("UNMERGED", "MERGED", "DECLARED"))
            for ref in skill["references"]:
                self.assertTrue(ref["path"].startswith(tuple(csr.REPO_ROOTS)))
                self.assertIn("note", ref)

    def test_baseline_metadata_is_current_not_the_stale_s4_branch(self) -> None:
        data = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        self.assertEqual(data.get("verified_on"), "2026-12-26")
        self.assertEqual(data.get("verified_branch"), "main")
        self.assertNotEqual(data.get("verified_on"), "2026-11-04")
        self.assertNotEqual(data.get("verified_branch"), "feat/94-s4-stages")

    def test_recorded_paths_are_absent_on_this_branch(self) -> None:
        """A recorded reference must not exist here, or the record is stale."""
        data = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        for skill in data["skills"]:
            for ref in skill["references"]:
                self.assertFalse(
                    (ROOT / ref["path"]).exists(),
                    f"{ref['path']} exists on this branch; update the status record",
                )


class SkillReferenceParsingTests(unittest.TestCase):
    def test_a_windows_command_line_yields_the_whole_path(self) -> None:
        """Regression: capturing only the root made every scan a vacuous pass.

        With the root as the capture group, findall() returned "scripts", and
        `(ROOT / "scripts").exists()` is always true, so every reference was
        skipped and the check could never fail.
        """
        named = csr.referenced_paths(
            "python scripts\\workflow_gate.py check --project <package> --stage assets\n"
        )
        self.assertEqual(named, {"scripts/workflow_gate.py"})

    def test_trailing_sentence_punctuation_is_not_part_of_the_path(self) -> None:
        named = csr.referenced_paths("See src/contentops/workflow/sources.py, which validates it.")
        self.assertIn("src/contentops/workflow/sources.py", named)

    def test_package_layout_paths_are_ignored(self) -> None:
        """01_research/ and 04_video/ belong to a content package, not this repo."""
        named = csr.referenced_paths(
            "Read 01_research/claims.json and 04_video/storyboard.csv before sourcing.\n"
        )
        self.assertEqual(named, set())

    def test_an_existing_path_is_not_a_failure(self) -> None:
        """asset_planner.py exists here, so naming it is honest, not a defect."""
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            (repo / "src" / "contentops" / "media").mkdir(parents=True)
            (repo / "src" / "contentops" / "media" / "asset_planner.py").write_text(
                "# real\n", encoding="utf-8"
            )
            store = Path(raw) / "store"
            (store / "demo-skill").mkdir(parents=True)
            (store / "demo-skill" / "SKILL.md").write_text(
                "Use `src/contentops/media/asset_planner.py` today.\n", encoding="utf-8"
            )
            status = _status(skills=[
                {
                    "id": "demo-skill",
                    "file": "demo-skill/SKILL.md",
                    "state": "UNMERGED",
                    "references": [],
                }
            ])
            with mock.patch.object(csr, "ROOT", repo):
                failures, _ = csr.check(status, store)
        self.assertEqual(failures, [])


class SkillReferenceCheckTests(unittest.TestCase):
    def test_undocumented_reference_is_a_failure(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            repo = base / "repo"
            repo.mkdir()
            store = base / "store"
            skill_dir = store / "demo-skill"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "Run `python scripts/ghost_command.py` to continue.\n",
                encoding="utf-8",
            )
            with mock.patch.object(csr, "ROOT", repo):
                failures, _ = csr.check(_status(), store)
        codes = {failure["code"] for failure in failures}
        self.assertIn("UNDOCUMENTED_REFERENCE", codes)

    def test_recorded_reference_that_now_exists_is_a_failure(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            repo = base / "repo"
            (repo / "scripts").mkdir(parents=True)
            (repo / "scripts" / "now_here.py").write_text("# landed\n", encoding="utf-8")
            status = _status(skills=[
                {
                    "id": "demo-skill",
                    "file": "demo-skill/SKILL.md",
                    "state": "UNMERGED",
                    "references": [{"path": "scripts/now_here.py", "note": "merged"}],
                }
            ])
            with mock.patch.object(csr, "ROOT", repo):
                failures, _ = csr.check(status, None)
        codes = {failure["code"] for failure in failures}
        self.assertIn("RECORD_STALE", codes)

    def test_merged_state_without_the_code_is_a_failure(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            repo = base / "repo"
            repo.mkdir()
            status = _status(skills=[
                {
                    "id": "demo-skill",
                    "file": "demo-skill/SKILL.md",
                    "state": "MERGED",
                    "references": [{"path": "scripts/absent.py", "note": "claimed"}],
                }
            ])
            with mock.patch.object(csr, "ROOT", repo):
                failures, _ = csr.check(status, None)
        codes = {failure["code"] for failure in failures}
        self.assertIn("STATE_MISMATCH", codes)

    def test_absent_store_skips_the_reference_scan(self) -> None:
        """A CI checkout has no shared store. That is a skip, not a failure."""
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            with mock.patch.object(csr, "ROOT", repo):
                failures, _ = csr.check(_status(), None)
        self.assertEqual(failures, [])


class WorktreeLocalStoreIsolationTests(unittest.TestCase):
    """AC1/AC2: a worktree-local skill store wins without touching the host store."""

    def _tree(self, base: Path):
        repo = base / "worktree"
        repo.mkdir()
        home = base / "home"
        local = repo / ".agents" / "skills"
        shared = home / ".agents" / "skills"
        return repo, home, local, shared

    def _write_skill(self, root: Path, body: str) -> None:
        target = root / "demo-skill" / "SKILL.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")

    def test_store_roots_prefers_worktree_local_then_shared(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            repo, home, local, shared = self._tree(Path(raw))
            local.mkdir(parents=True)
            shared.mkdir(parents=True)
            with mock.patch.object(csr, "ROOT", repo):
                roots = csr.store_roots(home=home)
        self.assertEqual([root["source"] for root in roots], ["local", "shared"])
        self.assertEqual(Path(roots[0]["path"]), local)
        self.assertEqual(Path(roots[1]["path"]), shared)

    def test_env_override_is_used_alone_when_it_exists(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            repo, home, local, shared = self._tree(Path(raw))
            local.mkdir(parents=True)
            shared.mkdir(parents=True)
            override = Path(raw) / "override"
            override.mkdir()
            with mock.patch.object(csr, "ROOT", repo), \
                    mock.patch.dict("os.environ", {"CONTENTOPS_SKILL_STORE": str(override)}):
                roots = csr.store_roots(home=home)
        self.assertEqual([root["source"] for root in roots], ["env"])
        self.assertEqual(Path(roots[0]["path"]), override)

    def test_worktree_local_store_takes_priority_over_the_shared_store(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            repo, home, local, shared = self._tree(Path(raw))
            (repo / "scripts").mkdir(parents=True)
            (repo / "scripts" / "real.py").write_text("# real\n", encoding="utf-8")
            self._write_skill(local, "Run `python scripts/real.py`.\n")
            self._write_skill(shared, "Run `python scripts/ghost.py`.\n")
            with mock.patch.object(csr, "ROOT", repo):
                failures, _ = csr.check(_status(), shared, local_store=local)
        self.assertEqual(failures, [])

    def test_missing_reference_still_fails_with_a_local_store(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            repo, home, local, shared = self._tree(Path(raw))
            local.mkdir(parents=True)
            self._write_skill(local, "Run `python scripts/ghost.py`.\n")
            with mock.patch.object(csr, "ROOT", repo):
                failures, _ = csr.check(_status(), shared, local_store=local)
        codes = {failure["code"] for failure in failures}
        self.assertIn("UNDOCUMENTED_REFERENCE", codes)

    def test_local_scan_never_modifies_the_shared_host_store(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            repo, home, local, shared = self._tree(Path(raw))
            (repo / "scripts").mkdir(parents=True)
            (repo / "scripts" / "real.py").write_text("# real\n", encoding="utf-8")
            self._write_skill(local, "Run `python scripts/real.py`.\n")
            self._write_skill(shared, "Run `python scripts/ghost.py`.\n")
            before = {
                str(path.relative_to(shared)): (path.stat().st_mtime_ns, path.read_bytes())
                for path in shared.rglob("*") if path.is_file()
            }
            with mock.patch.object(csr, "ROOT", repo):
                csr.store_roots(home=home)
                csr.check(_status(), shared, local_store=local)
            after = {
                str(path.relative_to(shared)): (path.stat().st_mtime_ns, path.read_bytes())
                for path in shared.rglob("*") if path.is_file()
            }
        self.assertEqual(before, after)

    def test_host_scan_state_is_explicit_when_no_store_exists(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            repo, home, local, shared = self._tree(Path(raw))
            with mock.patch.object(csr, "ROOT", repo):
                roots = csr.store_roots(home=home)
        state = csr.host_scan_state(roots)
        self.assertEqual(state["status"], "SKIPPED")
        self.assertEqual(state["reason"], "store_absent")
        self.assertTrue(csr.host_scan_state([
            {"source": "shared", "path": shared}
        ])["status"] == "RUN")

    def test_json_record_reports_store_source_and_skipped_host_scan(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            repo, home, local, shared = self._tree(Path(raw))
            (repo / "runtime").mkdir(parents=True)
            status = _status()
            (repo / "runtime" / "content-skill-status.json").write_text(
                json.dumps(status), encoding="utf-8")
            with mock.patch.object(csr, "ROOT", repo), \
                    mock.patch.object(csr, "STATUS_FILE", repo / "runtime" / "content-skill-status.json"), \
                    mock.patch.object(csr, "store_roots", lambda: []):
                record = csr.build_record(status)
        self.assertFalse(record["store_present"])
        self.assertEqual(record["host_scan"]["status"], "SKIPPED")
        self.assertEqual(record["host_scan"]["reason"], "store_absent")

    def test_env_override_store_is_labelled_env_not_shared(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            repo, home, local, shared = self._tree(Path(raw))
            env_store = Path(raw) / "env-store"
            env_store.mkdir()
            self._write_skill(env_store, "Run `python scripts/ghost.py`.\n")
            with mock.patch.object(csr, "ROOT", repo), \
                    mock.patch.dict("os.environ", {"CONTENTOPS_SKILL_STORE": str(env_store)}):
                roots = csr.store_roots(home=home)
                record = csr.build_record(_status(), roots=roots)
        failures = record["failures"]
        codes = {failure["code"] for failure in failures}
        self.assertIn("UNDOCUMENTED_REFERENCE", codes)
        detail = next(f["detail"] for f in failures if f["code"] == "UNDOCUMENTED_REFERENCE")
        self.assertIn("(env store)", detail)
        self.assertNotIn("(shared store)", detail)

    def test_json_record_reports_both_roots_when_present(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            repo, home, local, shared = self._tree(Path(raw))
            local.mkdir(parents=True)
            shared.mkdir(parents=True)
            (repo / "scripts").mkdir(parents=True)
            (repo / "scripts" / "real.py").write_text("# real\n", encoding="utf-8")
            self._write_skill(local, "Run `python scripts/real.py`.\n")
            with mock.patch.object(csr, "ROOT", repo):
                roots = csr.store_roots(home=home)
                record = csr.build_record(_status(), roots=roots)
        self.assertTrue(record["store_present"])
        self.assertEqual(record["host_scan"]["status"], "RUN")
        self.assertEqual(record["store_source"], "local")
        self.assertEqual([row["source"] for row in record["stores"]], ["local", "shared"])


if __name__ == "__main__":
    unittest.main()
