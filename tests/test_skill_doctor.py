from __future__ import annotations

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


def _write_skill(root: Path, rel: str, name: str, *, license: str = "",
                 body: str = "", tools: bool = False) -> Path:
    directory = root / rel
    directory.mkdir(parents=True, exist_ok=True)
    front = f"---\nname: {name}\ndescription: demo skill\n"
    if license:
        front += f"license: {license}\n"
    if tools:
        front += "allowed-tools: [read]\n"
    front += "---\n" + body
    path = directory / "SKILL.md"
    path.write_text(front, encoding="utf-8")
    return path


class SkillDoctorTests(unittest.TestCase):
    def test_repo_owned_catalog_is_declared_first(self) -> None:
        self.assertEqual(sr.CATALOG_ROOTS[0], ROOT / "skills")
        self.assertEqual(sr._catalog_label(sr.CATALOG_ROOTS[0]), "repo-owned")
        self.assertEqual(sr.CATALOG_RIGHTS["repo-owned"], "repo-owned-unverified")

    def test_only_the_declared_active_runtime_is_discovered(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pins = json.loads((ROOT / "runtime/easel-pins.json").read_text(encoding="utf-8"))
            registry = root / "runtime/easel-pins.json"
            registry.parent.mkdir()
            registry.write_text(json.dumps(pins), encoding="utf-8")
            active = pins["engines"][pins["active"]]
            layer = root / active["root"] / active["skill_root"]
            _write_skill(layer, "example", "demo", body="active skill")
            # The v0.2.1 rollback engine was retired (#550 Round 10), so the
            # historical layer is a synthetic non-active engine, not a registry entry.
            old = {"root": ".runtime/easel-historical", "skill_root": "skills/openclaw"}
            rollback = root / old["root"] / old["skill_root"]
            _write_skill(rollback, "historical", "retired")
            checkout = root / "Easel/skills/builtin"
            _write_skill(checkout, "example", "demo", body="working copy")
            with mock.patch.object(sr, "ROOT", root), \
                 mock.patch.object(sr, "SHARED_SKILL_ROOT", root / "empty"):
                self.assertEqual(sr.CATALOG_ROOTS[1], layer)
                self.assertNotIn(rollback, sr.CATALOG_ROOTS)
                copies = sr.resolve_skill("demo")
                self.assertEqual([entry["source"] for entry in copies],
                                 ["easel-active", "easel-checkout"])
                self.assertEqual(sr.resolve_skill("retired"), [])
                self.assertEqual(sr.catalog()[0][0]["shadowed"][0]["source"], "easel-checkout")
                self.assertFalse(sr.resolve_capability("demo")["execution_authorized"])
                # A sanctioned engine switch changes discovery without rewriting the route.
                # Only one engine is declared since v0.2.1 was retired (#550
                # Round 10); add a synthetic second engine to exercise a switch.
                old_id = "v0.0.1"
                pins["engines"][old_id] = {
                    "role": "production", "repo": "https://github.com/ZJU-REAL/Easel.git",
                    "tag": old_id, "commit": "b" * 40, "layout": "openclaw",
                    "root": old["root"], "skill_root": old["skill_root"],
                }
                active["role"] = "rollback"
                pins["active"] = old_id
                registry.write_text(json.dumps(pins), encoding="utf-8")
                self.assertEqual(sr.CATALOG_ROOTS[1], rollback)
                self.assertEqual(sr.resolve_skill("retired")[0]["source"], "easel-active")
                # A working copy is still discoverable, but never the active pin.
                registry.write_text("{}", encoding="utf-8")
                self.assertEqual([entry["source"] for entry in sr.resolve_skill("demo")],
                                 ["easel-checkout"])

    def test_local_skill_has_priority_and_active_root_is_not_an_execution_grant(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "runtime").mkdir()
            (root / "runtime/easel-pins.json").write_bytes((ROOT / "runtime/easel-pins.json").read_bytes())
            with mock.patch.object(sr, "ROOT", root), \
                 mock.patch.object(sr, "SHARED_SKILL_ROOT", root / "empty"):
                layer = sr.CATALOG_ROOTS[1]
                _write_skill(layer, "guide", "guide")
                _write_skill(root / "skills", "guide", "guide")
                self.assertEqual(sr.catalog()[0][0]["source"], "repo-owned")
                active = next(row for row in sr.catalog_sources() if row["path"] == sr._display(layer))
                self.assertEqual(active["rights"], "external-declared-unverified")
                self.assertEqual(active["skills"], 1)
                self.assertFalse(sr.resolve_capability("guide")["execution_authorized"])

    def test_active_layer_does_not_read_symlinked_guides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "runtime").mkdir()
            (root / "runtime/easel-pins.json").write_bytes((ROOT / "runtime/easel-pins.json").read_bytes())
            with mock.patch.object(sr, "ROOT", root), \
                 mock.patch.object(sr, "SHARED_SKILL_ROOT", root / "empty"):
                layer = sr.CATALOG_ROOTS[1]
                layer.mkdir(parents=True)
                outside = _write_skill(root / "untrusted", "external", "unsigned")
                try:
                    (layer / "external").symlink_to(outside.parent, target_is_directory=True)
                except (OSError, NotImplementedError):
                    self.skipTest("directory links require host permission")
                self.assertEqual(sr.resolve_skill("unsigned"), [])
                self.assertFalse(any(row["name"] == "unsigned" for row in sr.catalog()[0]))
                self.assertFalse(sr.resolve_capability("unsigned")["execution_authorized"])

    def test_repo_owned_skill_discovery_does_not_authorize_execution(self) -> None:
        name = "x-organic-growth-operator"
        self.assertTrue(any(item["name"] == name and item["source"] == "repo-owned"
                            for item in sr.catalog()[0]))
        verdict = sr.resolve_capability(name)
        self.assertEqual(verdict["verdict"], "BLOCKED")
        self.assertEqual(verdict["reason"], "UNKNOWN_SKILL")
        self.assertFalse(verdict["execution_authorized"])

    def test_doctor_on_this_checkout_is_honest_about_what_exists(self) -> None:
        report = sr.doctor()
        self.assertEqual(report["schema"], "contentops.skill-doctor/v1")
        # A clean CI checkout has no Easel runtime and no shared store. The
        # doctor must report that, not crash and not pretend a catalog exists.
        self.assertEqual(report["unsafe_paths"], [])
        self.assertIn("roots", report)
        self.assertEqual(len(report["roots"]), len(sr.CATALOG_ROOTS))
        if not report["total"]:
            self.assertFalse(report["ok"])
            self.assertIn("no catalog or shared skill was found", report["warnings"])

    def test_duplicates_are_reported_not_hidden(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            r1, r2 = root / "r1", root / "r2"
            _write_skill(r1, "alpha", "alpha")
            _write_skill(r2, "alpha", "alpha")
            with mock.patch.object(sr, "CATALOG_ROOTS", (r1, r2)), \
                 mock.patch.object(sr, "SHARED_SKILL_ROOT", root / "absent"):
                report = sr.doctor()
        self.assertEqual(len(report["duplicates"]), 1)
        self.assertEqual(report["duplicates"][0]["name"], "alpha")
        self.assertEqual({copy["source"] for copy in report["duplicates"][0]["copies"]},
                         {"r1", "r2"})
        self.assertTrue(report["ok"], report)

    def test_resolve_returns_every_copy(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            r1, r2 = root / "r1", root / "r2"
            _write_skill(r1, "alpha", "alpha")
            _write_skill(r2, "alpha", "alpha")
            with mock.patch.object(sr, "CATALOG_ROOTS", (r1, r2)), \
                 mock.patch.object(sr, "SHARED_SKILL_ROOT", root / "absent"):
                found = sr.resolve_skill("alpha")
                self.assertEqual(len(found), 2)
                for item in found:
                    self.assertTrue(Path(item["resolved"]).exists(), item)

    def test_resolve_refuses_an_unknown_name(self) -> None:
        self.assertEqual(sr.resolve_skill("__contentops_missing_skill__"), [])
        self.assertEqual(sr.resolve_skill(""), [])

    def test_shared_entries_are_not_flagged_as_unsafe(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            shared = root / "shared"
            _write_skill(shared, "delta", "delta")
            with mock.patch.object(sr, "CATALOG_ROOTS", ()), \
                 mock.patch.object(sr, "SHARED_SKILL_ROOT", shared):
                report = sr.doctor()
        self.assertEqual(report["unsafe_paths"], [])
        self.assertEqual(report["total"], 1)
        self.assertTrue(report["shared"]["exists"])


class SkillDoctorScopeTests(unittest.TestCase):
    def test_rights_archive_credentials_and_duplicates_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            r1 = root / "r1"
            r2 = root / "r2"
            _write_skill(r1, "alpha", "alpha")
            _write_skill(r2, "alpha", "alpha")
            _write_skill(r1, "beta", "beta", license="AGPL-3.0")
            _write_skill(r1, "_archive/old", "old")
            _write_skill(r1, "gamma", "gamma", tools=True,
                         body="uses api_key and a subscription price\n")
            with mock.patch.object(sr, "CATALOG_ROOTS", (r1, r2)), \
                 mock.patch.object(sr, "SHARED_SKILL_ROOT", root / "absent"):
                report = sr.doctor()
            self.assertIn("alpha", report["rights"]["unknown"])
            self.assertIn("beta", report["rights"]["restricted"])
            self.assertIn("old", report["archived"])
            self.assertIn("gamma", report["credential_hints"])
            self.assertIn("gamma", report["paid_hints"])
            self.assertTrue(any(d["name"] == "alpha" for d in report["duplicates"]))
            self.assertFalse(report["execution"]["authorized"])
            self.assertEqual(report["execution"]["remaining_gate"], "#57")
            self.assertGreater(report["permission_declarations"]["declared"], 0)
            self.assertLess(report["permission_declarations"]["declared"], report["total"],
                            "the missing-permission case must not read as fully declared")

    def test_a_symlink_that_leaves_the_root_is_unsafe(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            r1 = root / "r1"
            outside = root / "outside"
            r1.mkdir()  # The link parent must exist before probing host support.
            _write_skill(outside, "", "escape")
            try:
                os.symlink(outside, r1 / "escape", target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks are not available on this host")
            if not (r1 / "escape" / "SKILL.md").exists():
                self.skipTest("the host does not follow directory symlinks")
            with mock.patch.object(sr, "CATALOG_ROOTS", (r1,)), \
                 mock.patch.object(sr, "SHARED_SKILL_ROOT", root / "absent"):
                report = sr.doctor()
            self.assertTrue(report["unsafe_paths"], report)
            self.assertFalse(report["execution"]["authorized"])

    def test_a_duplicate_name_is_an_ambiguity_for_capability_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            r1, r2 = root / "r1", root / "r2"
            _write_skill(r1, "alpha", "alpha")
            _write_skill(r2, "alpha", "alpha")
            registry = {"schema": sr.REGISTRY_SCHEMA, "skills": [
                {"id": "alpha", "name": "alpha"},
                {"id": "alpha", "name": "alpha"},
            ]}
            with mock.patch.object(sr, "CATALOG_ROOTS", (r1, r2)), \
                 mock.patch.object(sr, "SHARED_SKILL_ROOT", root / "absent"):
                result = sr.resolve_capability("alpha", registry=registry)
        self.assertEqual(result["verdict"], sr.VERDICT_BLOCKED)
        self.assertEqual(result["reason"], sr.REASON_DUPLICATE_AMBIGUITY)


if __name__ == "__main__":
    unittest.main()
