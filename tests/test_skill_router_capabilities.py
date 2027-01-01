from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "scripts", ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import skill_route as sr  # noqa: E402
from process_utils import hidden_run, python_executable  # noqa: E402


def _entry(**overrides):
    entry = {
        "id": "demo",
        "name": "demo",
        "discovery": {"root": "shared", "dir": "demo"},
        "canonical_path": "src/contentops/media/media_use_adapter.py",
        "license": {"status": "declared", "spdx": "Apache-2.0"},
        "rights": {"status": "verified", "verified": True, "evidence": "receipt"},
        "accounts": ["*"],
        "pipelines": ["M5"],
        "stages": ["media_use"],
        "provider": {"path_permitted": True, "network": False, "paid": False,
                     "cross_project_reuse": False},
        "runtime": {},
        "verification": {"status": "VERIFIED"},
        "execution": {"adapter": "src/x.py", "m5_stage": "media_use",
                      "authorizes_execution": False},
    }
    entry.update(overrides)
    return entry


def _registry(*entries):
    return {"schema": sr.REGISTRY_SCHEMA, "skills": list(entries)}


class AuthoringGuideTests(unittest.TestCase):
    def test_the_registry_declares_both_scoped_guides(self):
        data = sr.load_registry()
        authoring = data.get("authoring")
        self.assertIsInstance(authoring, dict)
        expected = {
            "hyperframes": ("timeline", "docs/MOTION-AUTHORING-HYPERFRAMES.md", "0.10.84"),
            "remotion": ("react-clip", "docs/MOTION-AUTHORING-REMOTION.md", "4.0.551"),
        }
        for name, (stage, guide, version) in expected.items():
            row = authoring[name]
            self.assertEqual(row["stage"], stage)
            self.assertEqual(row["guide"], guide)
            self.assertEqual(row["version"], version)
            self.assertTrue(row["upstream"].startswith("https://"))
            self.assertTrue((ROOT / guide).is_file())

    def test_guide_read_reports_sha256_of_loaded_file_bytes(self):
        for name, stage, guide in (
            ("hyperframes", "timeline", "docs/MOTION-AUTHORING-HYPERFRAMES.md"),
            ("remotion", "react-clip", "docs/MOTION-AUTHORING-REMOTION.md"),
        ):
            with self.subTest(name=name):
                out = sr.authoring_guide(name, stage)
                self.assertEqual(out["state"], "GUIDE_READ")
                self.assertEqual(out["source"], guide)
                self.assertEqual(
                    out["source_sha256"],
                    hashlib.sha256((ROOT / guide).read_bytes()).hexdigest(),
                )

    def test_registry_and_guide_read_expose_license_cost_and_fallback(self):
        data = sr.load_registry()
        for name, stage in (("hyperframes", "timeline"), ("remotion", "react-clip")):
            row = data["authoring"][name]
            for field in ("license", "cost_note", "fallback"):
                self.assertIn(field, row, f"{name}.{field}")
                self.assertTrue(row[field], f"{name}.{field}")
            out = sr.authoring_guide(name, stage)
            self.assertEqual(out["state"], "GUIDE_READ")
            for field in ("license", "cost_note", "fallback"):
                self.assertEqual(out[field], row[field], f"{name}.{field}")
        remotion = data["authoring"]["remotion"]
        self.assertEqual(remotion["license"]["spdx"], "NOASSERTION")
        self.assertIn("remotion-dev/remotion", remotion["upstream"])

    def test_chooses_only_one_local_guide_without_execution_probe(self):
        with mock.patch.object(sr, "resolve_capability") as adapter:
            for name, stage in (("hyperframes", "timeline"), ("remotion", "react-clip")):
                out = sr.authoring_guide(name, stage)
                self.assertEqual(out["state"], "GUIDE_READ")
                self.assertIn(f"Contract: {name}/{stage}", out["guide"])
                self.assertFalse(out["execution_authorized"])
                self.assertEqual(out["host_discovery"], "NOT_CHECKED")
        adapter.assert_not_called()

    def test_disabled_does_not_read_registry_and_wrong_scope_does_not_read_guide(self):
        with mock.patch.object(sr, "load_registry") as registry:
            self.assertEqual(sr.authoring_guide("hyperframes", "timeline", disabled=True)["state"], "SKIPPED")
        registry.assert_not_called()
        registry_data = sr.load_registry()
        with mock.patch.object(sr, "load_registry", return_value=registry_data), \
                mock.patch.object(Path, "read_text", side_effect=AssertionError("unexpected guide read")):
            out = sr.authoring_guide("hyperframes", "react-clip")
        self.assertEqual(out["reason"], "OUT_OF_SCOPE")
        self.assertNotIn("guide", out)

    def test_unrelated_or_undeclared_request_loads_no_guide(self):
        registry_data = sr.load_registry()
        with mock.patch.object(sr, "load_registry", return_value=registry_data), \
                mock.patch.object(Path, "read_text", side_effect=AssertionError("unexpected guide read")):
            out = sr.authoring_guide("unrelated-engine", "timeline")
        self.assertEqual(out["state"], "BLOCKED")
        self.assertEqual(out["reason"], "AUTHORING_NOT_DECLARED")
        self.assertNotIn("guide", out)

    def test_missing_empty_and_outside_guides_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs").mkdir()
            (root / "docs" / "empty.md").write_text("# Pointer only", encoding="utf-8")
            outside = root / "outside.md"
            outside.write_text("not a guide", encoding="utf-8")
            for path in ("docs/missing.md", "docs/empty.md", str(outside)):
                data = {"authoring": {"hyperframes": {"stage": "timeline", "guide": path,
                        "version": "0.10.84", "upstream": "https://example.com"}}}
                with self.subTest(path=path), mock.patch.object(sr, "ROOT", root), \
                        mock.patch.object(sr, "load_registry", return_value=data):
                    out = sr.authoring_guide("hyperframes", "timeline")
                    self.assertEqual(out["reason"], "AUTHORING_GUIDE_UNAVAILABLE")
                    self.assertNotIn("guide", out)


class MediaUseRegistrationTests(unittest.TestCase):
    def test_media_use_is_declared_in_the_committed_registry(self) -> None:
        data = sr.load_registry()
        self.assertTrue(data["readable"], data)
        entries = sr.registry_entries(data)
        self.assertEqual([entry["id"] for entry in entries],
                         ["media-use", "contentops-production-gates",
                          "contentops-remotion-clips"])

    def test_the_declaration_records_every_required_field(self) -> None:
        entry = sr.registry_entries()[0]
        for field in ("id", "name", "discovery", "source", "canonical_path",
                      "license", "rights", "accounts", "pipelines", "stages",
                      "contract", "provider", "runtime", "verification", "execution"):
            self.assertIn(field, entry, field)
        self.assertEqual(entry["source"]["version"], "0.10.84")
        self.assertTrue(entry["source"]["source_commit"])
        self.assertEqual(entry["canonical_path"],
                         "src/contentops/media/media_use_adapter.py")
        self.assertFalse(entry["execution"]["authorizes_execution"])
        self.assertFalse(entry["provider"]["network"])
        self.assertFalse(entry["provider"]["paid"])
        self.assertTrue(entry["provider"]["path_permitted"])
        self.assertNotIn("authorized", entry["provider"],
                         "the field must not read as an execution authorization")

    def test_the_declaration_points_at_code_that_exists(self) -> None:
        entry = sr.registry_entries()[0]
        self.assertTrue((ROOT / entry["canonical_path"]).is_file())
        self.assertTrue((ROOT / entry["runtime"]["baseline"]).is_file())
        self.assertTrue((ROOT / entry["rights"]["evidence"]).is_file())


class ResolutionVerdictTests(unittest.TestCase):
    def test_unknown_skill_is_blocked(self) -> None:
        result = sr.resolve_capability("__missing__", registry=_registry())
        self.assertEqual(result["verdict"], sr.VERDICT_BLOCKED)
        self.assertEqual(result["reason"], sr.REASON_UNKNOWN_SKILL)
        self.assertFalse(result["execution_authorized"])

    def test_duplicate_declaration_is_blocked(self) -> None:
        registry = _registry(_entry(), _entry())
        result = sr.resolve_capability("demo", registry=registry)
        self.assertEqual(result["reason"], sr.REASON_DUPLICATE_AMBIGUITY)

    def test_unverified_rights_are_blocked(self) -> None:
        registry = _registry(_entry(rights={"status": "unverified", "verified": False}))
        result = sr.resolve_capability("demo", registry=registry,
                                       discovery_ready=True, runtime_ready=True)
        self.assertEqual(result["reason"], sr.REASON_UNVERIFIED_RIGHTS)

    def test_a_restricted_licence_is_blocked_even_when_rights_claim_verified(self) -> None:
        registry = _registry(_entry(license={"status": "restricted", "spdx": "AGPL-3.0"}))
        result = sr.resolve_capability("demo", registry=registry,
                                       discovery_ready=True, runtime_ready=True)
        self.assertEqual(result["reason"], sr.REASON_UNVERIFIED_RIGHTS)

    def test_an_unpermitted_provider_path_is_blocked(self) -> None:
        registry = _registry(_entry(provider={"path_permitted": False, "network": False,
                                              "paid": False, "cross_project_reuse": False}))
        result = sr.resolve_capability("demo", registry=registry,
                                       discovery_ready=True, runtime_ready=True)
        self.assertEqual(result["reason"], sr.REASON_UNAUTHORIZED_PROVIDER)

    def test_a_declared_network_or_paid_path_is_blocked(self) -> None:
        for flag in ("network", "paid", "cross_project_reuse"):
            provider = {"path_permitted": True, "network": False, "paid": False,
                        "cross_project_reuse": False}
            provider[flag] = True
            result = sr.resolve_capability("demo", registry=_registry(_entry(provider=provider)),
                                           discovery_ready=True, runtime_ready=True)
            self.assertEqual(result["reason"], sr.REASON_UNAUTHORIZED_PROVIDER, flag)

    def test_a_missing_skill_directory_is_blocked(self) -> None:
        result = sr.resolve_capability("demo", registry=_registry(_entry()),
                                       discovery_ready=False, runtime_ready=True)
        self.assertEqual(result["reason"], sr.REASON_SKILL_NOT_INSTALLED)

    def test_a_missing_runtime_is_blocked(self) -> None:
        registry = _registry(_entry(runtime={
            "dependency": "hyperframes@0.10.84",
            "baseline": "runtime/media-use-runtime-baseline.json",
            "lock_env": "CONTENTOPS_MEDIA_USE_RUNTIME_LOCK",
        }))
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CONTENTOPS_MEDIA_USE_RUNTIME_LOCK", None)
            result = sr.resolve_capability("demo", registry=registry, discovery_ready=True)
        self.assertEqual(result["reason"], sr.REASON_MISSING_RUNTIME)
        self.assertEqual(result["runtime"]["state"], "MISSING")

    def test_a_verified_local_capability_is_resolvable(self) -> None:
        result = sr.resolve_capability("demo", registry=_registry(_entry()),
                                       discovery_ready=True, runtime_ready=True)
        self.assertEqual(result["verdict"], sr.VERDICT_RESOLVABLE)
        self.assertEqual(result["reason"], sr.REASON_RESOLVABLE)
        self.assertFalse(result["execution_authorized"],
                         "resolution is a pointer, never an execution grant")


class ScopeIsolationTests(unittest.TestCase):
    def test_an_undeclared_pipeline_is_out_of_scope(self) -> None:
        result = sr.resolve_capability("demo", pipeline="M4",
                                       registry=_registry(_entry()),
                                       discovery_ready=True, runtime_ready=True)
        self.assertEqual(result["reason"], sr.REASON_OUT_OF_SCOPE)

    def test_an_undeclared_stage_is_out_of_scope(self) -> None:
        result = sr.resolve_capability("demo", stage="compose",
                                       registry=_registry(_entry()),
                                       discovery_ready=True, runtime_ready=True)
        self.assertEqual(result["reason"], sr.REASON_OUT_OF_SCOPE)

    def test_media_use_is_scoped_to_the_m5_media_stage(self) -> None:
        entry = sr.registry_entries()[0]
        self.assertEqual(entry["pipelines"], ["M5"])
        self.assertEqual(entry["stages"], ["media_use"])
        self.assertIn("*", entry["accounts"])

    def test_media_use_resolution_follows_its_declared_scope(self) -> None:
        allowed = sr.resolve_capability("media-use", pipeline="M5", stage="media_use",
                                        discovery_ready=True, runtime_ready=True)
        self.assertEqual(allowed["verdict"], sr.VERDICT_RESOLVABLE)
        blocked = sr.resolve_capability("media-use", pipeline="M4", stage="media_use",
                                        discovery_ready=True, runtime_ready=True)
        self.assertEqual(blocked["reason"], sr.REASON_OUT_OF_SCOPE)

    def test_a_wildcard_account_matches_scope_but_never_authorizes_execution(self) -> None:
        for account in ("douyin-1024", "future-intelligence", "anything-else"):
            result = sr.resolve_capability("demo", account=account,
                                           registry=_registry(_entry()),
                                           discovery_ready=True, runtime_ready=True)
            self.assertEqual(result["verdict"], sr.VERDICT_RESOLVABLE, account)
            self.assertFalse(result["execution_authorized"], account)
            self.assertEqual(result["capability"]["accounts"], ["*"])

    def test_an_explicit_account_list_blocks_the_accounts_it_does_not_name(self) -> None:
        registry = _registry(_entry(accounts=["douyin-1024"]))
        allowed = sr.resolve_capability("demo", account="douyin-1024", registry=registry,
                                        discovery_ready=True, runtime_ready=True)
        self.assertEqual(allowed["verdict"], sr.VERDICT_RESOLVABLE)
        blocked = sr.resolve_capability("demo", account="future-intelligence",
                                        registry=registry,
                                        discovery_ready=True, runtime_ready=True)
        self.assertEqual(blocked["reason"], sr.REASON_OUT_OF_SCOPE)


class DiscoveryTests(unittest.TestCase):
    def test_media_use_is_discovered_in_the_shared_store(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            shared = Path(raw)
            skill = shared / "media-use"
            skill.mkdir()
            (skill / "SKILL.md").write_text(
                "---\nname: media-use\ndescription: demo\n---\n", encoding="utf-8")
            with mock.patch.object(sr, "SHARED_SKILL_ROOT", shared):
                names = [item["name"] for item in sr.shared_catalog()]
                state = sr._discovery_state(sr.registry_entries()[0])
        self.assertIn("media-use", names)
        self.assertTrue(state["installed"])
        self.assertEqual(state["root"], "shared")

    def test_an_absent_shared_store_is_reported_not_hidden(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            with mock.patch.object(sr, "SHARED_SKILL_ROOT", Path(raw) / "absent"):
                self.assertEqual(sr.shared_catalog(), [])

    def test_windows_and_posix_paths_resolve_to_the_same_display(self) -> None:
        repo_relative = ROOT / "scripts" / "skill_route.py"
        self.assertEqual(sr._display(repo_relative), "scripts/skill_route.py")
        self.assertEqual(sr._display(repo_relative).count("\\"), 0)

    def test_a_skill_directory_with_spaces_and_unicode_is_found(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            shared = Path(raw) / "shared store"
            directory = shared / "未来 智能"
            directory.mkdir(parents=True)
            (directory / "SKILL.md").write_text(
                "---\nname: unicode-skill\ndescription: demo\n---\n", encoding="utf-8")
            with mock.patch.object(sr, "SHARED_SKILL_ROOT", shared):
                names = [item["name"] for item in sr.shared_catalog()]
        self.assertEqual(names, ["unicode-skill"])


class LegacyIndependenceTests(unittest.TestCase):
    def test_the_m5_entry_does_not_import_the_router(self) -> None:
        for rel in ("scripts/make_content.py", "scripts/render_video_v2.py",
                    "src/contentops/workflow/video_production.py"):
            source = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("skill_route", source,
                             "the unified entry must keep running without the router")
            self.assertNotIn("skill-registry", source)

    def test_the_router_does_not_import_the_m5_entry(self) -> None:
        source = (ROOT / "scripts" / "skill_route.py").read_text(encoding="utf-8")
        self.assertNotIn("import m5_production", source)
        self.assertNotIn("from m5_production", source)

    def test_the_router_is_importable_without_contentops(self) -> None:
        code = (
            "import sys; sys.path.insert(0, 'scripts');"
            "import skill_route as sr;"
            "assert 'contentops' not in [m for m in sys.modules if m == 'contentops'];"
            "print(sr.REGISTRY_SCHEMA)"
        )
        completed = hidden_run([python_executable(), "-c", code], cwd=str(ROOT))
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn(sr.REGISTRY_SCHEMA, completed.stdout)


class CliTests(unittest.TestCase):
    def _run(self, *args: str):
        return hidden_run([python_executable(), "scripts/skill_route.py", *args],
                          cwd=str(ROOT))

    def test_list_and_sources_exit_zero(self) -> None:
        self.assertEqual(self._run("--sources").returncode, 0)
        self.assertEqual(self._run("--capabilities").returncode, 0)

    def test_resolve_media_use_reports_a_verdict(self) -> None:
        completed = self._run("--resolve", "media-use", "--pipeline", "M5",
                              "--stage", "media_use", "--json")
        # Exit 2 is correct when the runtime lock is absent or the skill is not
        # installed; the verdict must still be a machine-readable record.
        payload = json.loads(completed.stdout)
        self.assertIn(payload["verdict"], {sr.VERDICT_RESOLVABLE, sr.VERDICT_BLOCKED})
        self.assertFalse(payload["execution_authorized"])

    def test_resolve_unknown_name_blocks_and_exits_two(self) -> None:
        completed = self._run("--resolve", "__missing__", "--json")
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(json.loads(completed.stdout)["copies"], [])

    def test_authoring_cli_reads_only_matching_phase_and_honors_no_authoring(self) -> None:
        read = self._run("--authoring", "hyperframes", "--stage", "timeline")
        payload = json.loads(read.stdout)
        self.assertEqual(read.returncode, 0)
        self.assertEqual(payload["state"], "GUIDE_READ")
        self.assertFalse(payload["execution_authorized"])
        off_phase = self._run("--authoring", "hyperframes", "--stage", "react-clip")
        self.assertEqual(off_phase.returncode, 2)
        self.assertEqual(json.loads(off_phase.stdout)["reason"], "OUT_OF_SCOPE")
        self.assertNotIn("guide", json.loads(off_phase.stdout))
        disabled = self._run("--no-authoring")
        self.assertEqual(disabled.returncode, 0)
        self.assertEqual(json.loads(disabled.stdout)["state"], "SKIPPED")

    def test_authoring_rejects_conflicting_operations(self) -> None:
        for flag in ("--doctor", "--capabilities", "--list"):
            with self.subTest(flag=flag):
                completed = self._run("--authoring", "hyperframes", "--stage", "timeline", flag)
                self.assertEqual(completed.returncode, 2)
                self.assertIn("separate operations", completed.stderr)

    def test_doctor_is_machine_readable(self) -> None:
        report = sr.doctor()
        # Three declarations: media-use, production gates, and the
        # Remotion clip pointer. Counting them is the point -- a capability
        # that exists but is not declared is invisible to the router.
        self.assertEqual(report["capabilities"]["total"], 3)
        # Doctor aggregates distinct capabilities; runtime-specific lock behavior
        # is covered by the focused media-use resolver tests above.
        self.assertLessEqual(report["capabilities"]["resolvable"],
                             report["capabilities"]["total"])


if __name__ == "__main__":
    unittest.main()
