"""Offline tests for the unified image-provider gate and the manual handoff.

CI runs this file directly: ``python tests/test_image_provider_route.py``. No
network, no provider, no credential value is read — only whether a variable name
is present. Every fixture image is a few bytes of a real PNG header.
"""

from __future__ import annotations

import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.media import image_provider_route as route  # noqa: E402


def png(width: int, height: int) -> bytes:
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    row = b"\0" + b"\x14\x20\x38" * (width // 2) + b"\xee\xee\xee" * (width - width // 2)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(row * height)) + chunk(b"IEND", b""))


def selection(**overrides) -> dict:
    base = route.new_selection(
        task_id="cover-01", provider=route.CHATGPT_WEB_MANUAL, image_count=3,
        authorized_by="Xander", authorized_at="2026-12-12T09:00:00Z",
        scope="article 20261212-001 cover and two inline pictures")
    base.update(overrides)
    return base


def task(**overrides) -> dict:
    base = {
        "task_id": "cover-01",
        "needs_generative": True,
        "import_dir": "assets/image-imports",
        "images": [
            {"id": "cover", "role": "cover",
             "prompt": "Two servos facing a price tag, editorial photo",
             "negative_constraints": ["no green neon", "no glowing borders"],
             "aspect": "5:2", "width": 1500, "height": 600},
            {"id": "inline-1", "role": "cover",
             "prompt": "A single price column, muted navy",
             "negative_constraints": ["no stock robot", "no gradient text"],
             "aspect": "16:9", "width": 1600, "height": 900},
        ],
    }
    base.update(overrides)
    return base


class ProbeTest(unittest.TestCase):
    def test_nothing_is_reported_as_available_that_is_not(self):
        report = route.probe(environment={}, host_tools={})
        self.assertEqual(report[route.MINIMAX]["state"], "NOT_CONFIGURED")
        self.assertEqual(report[route.CODEX_IMAGEGEN]["state"], "UNAVAILABLE")
        self.assertEqual(report[route.CHATGPT_WEB_MANUAL]["state"], "MANUAL_ONLY")
        self.assertEqual(report[route.NO_GENERATIVE]["state"], "IMPLEMENTED")

    def test_a_present_key_makes_minimax_authorisable_not_authorised(self):
        report = route.probe(environment={"MINIMAX_SUBSCRIPTION_KEY": "present"},
                             host_tools={})
        self.assertEqual(report[route.MINIMAX]["state"], "NEEDS_AUTHORIZATION")
        self.assertFalse(report[route.MINIMAX]["payg_allowed"])

    def test_cost_is_unknown_rather_than_zero(self):
        report = route.probe(environment={}, host_tools={})
        self.assertEqual(report[route.MINIMAX]["cost"], "UNKNOWN")
        self.assertEqual(report[route.CODEX_IMAGEGEN]["cost"], "UNKNOWN")
        self.assertEqual(report[route.NO_GENERATIVE]["cost"], "ZERO_BY_CONSTRUCTION")

    def test_a_declared_host_tool_is_the_only_reason_codex_is_usable(self):
        report = route.probe(environment={},
                             host_tools={route.CODEX_IMAGEGEN: "declared"})
        self.assertEqual(report[route.CODEX_IMAGEGEN]["state"], "NEEDS_AUTHORIZATION")
        self.assertFalse(report[route.CODEX_IMAGEGEN]["api_fallback_allowed"])


class SelectionValidationTest(unittest.TestCase):
    def test_a_well_formed_selection_passes(self):
        self.assertEqual(route.validate_selection(selection()), [])

    def test_a_selection_must_name_its_task(self):
        problems = route.validate_selection(selection(task_id=""))
        self.assertTrue(any("SELECTION_TASK_MISSING" in item for item in problems))

    def test_an_unknown_provider_is_refused(self):
        problems = route.validate_selection(selection(provider="sora"))
        self.assertTrue(any("SELECTION_PROVIDER_UNKNOWN" in item for item in problems))

    def test_an_assistant_cannot_authorise_its_own_task(self):
        for name in ("Claude Code", "codex", "AI assistant", "模型"):
            problems = route.validate_selection(selection(authorized_by=name))
            self.assertTrue(any("SELECTION_SELF_AUTHORIZED" in item for item in problems),
                            f"{name!r} should not be able to authorise")

    def test_a_person_can_authorise(self):
        problems = route.validate_selection(selection(authorized_by="Xander-Xai"))
        self.assertFalse(any("SELECTION_SELF_AUTHORIZED" in item for item in problems))

    def test_a_cash_budget_needs_a_currency(self):
        problems = route.validate_selection(selection(cash_budget=5.0, currency=None))
        self.assertTrue(any("SELECTION_BUDGET_INVALID" in item for item in problems))

    def test_rounds_must_be_sane(self):
        problems = route.validate_selection(selection(max_rounds=0))
        self.assertTrue(any("SELECTION_ROUNDS_INVALID" in item for item in problems))


class RequireSelectionTest(unittest.TestCase):
    def test_no_selection_means_no_generation(self):
        with self.assertRaises(route.ProviderSelectionRequired) as caught:
            route.require_selection(None, task_id="cover-01")
        self.assertIn("no recorded provider choice", str(caught.exception))

    def test_an_approval_never_carries_to_another_task(self):
        with self.assertRaises(route.ProviderSelectionRequired) as caught:
            route.require_selection(selection(), task_id="other-task")
        self.assertIn("SELECTION_TASK_MISMATCH", str(caught.exception))

    def test_changing_provider_needs_a_new_answer(self):
        with self.assertRaises(route.ProviderSelectionRequired) as caught:
            route.require_selection(selection(), task_id="cover-01",
                                    provider=route.MINIMAX)
        self.assertIn("SELECTION_PROVIDER_MISMATCH", str(caught.exception))

    def test_more_pictures_than_approved_is_refused(self):
        with self.assertRaises(route.ProviderSelectionRequired) as caught:
            route.require_selection(selection(), task_id="cover-01", image_count=4)
        self.assertIn("SELECTION_COUNT_EXCEEDED", str(caught.exception))

    def test_an_exhausted_round_budget_is_refused(self):
        with self.assertRaises(route.ProviderSelectionRequired) as caught:
            route.require_selection(selection(rounds_used=2, max_rounds=2),
                                    task_id="cover-01")
        self.assertIn("SELECTION_ROUNDS_EXHAUSTED", str(caught.exception))

    def test_a_valid_selection_passes_through(self):
        record = selection()
        self.assertIs(route.require_selection(record, task_id="cover-01"), record)


class PlanTest(unittest.TestCase):
    def test_without_a_choice_the_only_action_is_to_ask(self):
        plan = route.plan_execution(task(), None, route.probe(environment={}))
        self.assertEqual(plan["action"], "ASK_OWNER")
        self.assertEqual({choice["provider"] for choice in plan["choices"]},
                         set(route.PROVIDERS))

    def test_a_deterministic_task_costs_nothing(self):
        plan = route.plan_execution(
            task(), selection(provider=route.NO_GENERATIVE),
            route.probe(environment={}))
        self.assertEqual(plan["action"], "DETERMINISTIC_ONLY")

    def test_a_deterministic_choice_cannot_stand_for_a_required_generation(self):
        with self.assertRaises(route.ProviderUnavailable):
            route.plan_execution(task(generative_required=True),
                                 selection(provider=route.NO_GENERATIVE),
                                 route.probe(environment={}))

    def test_an_unavailable_chosen_provider_is_not_swapped_for_another(self):
        with self.assertRaises(route.ProviderUnavailable) as caught:
            route.plan_execution(task(), selection(provider=route.MINIMAX),
                                 route.probe(environment={}))
        message = str(caught.exception)
        self.assertIn("MINIMAX", message.upper())
        self.assertIn("Do not switch", message)

    def test_a_manual_choice_creates_a_handoff(self):
        plan = route.plan_execution(task(), selection(), route.probe(environment={}))
        self.assertEqual(plan["action"], "CREATE_HANDOFF")

    def test_minimax_plans_through_the_gated_execution_entry(self):
        plan = route.plan_execution(
            task(), selection(provider=route.MINIMAX),
            route.probe(environment={"MINIMAX_SUBSCRIPTION_KEY": "present"}))
        self.assertEqual(plan["action"], "PROVIDER_CALL")
        self.assertIn("--execute", plan["entry"])
        self.assertIn("image_task.py", plan["entry"])
        self.assertIn("--task", plan["legacy_entry"])
        self.assertEqual(plan["cost"], "UNKNOWN")

    def test_codex_without_a_host_tool_is_unavailable(self):
        with self.assertRaises(route.ProviderUnavailable):
            route.plan_execution(task(), selection(provider=route.CODEX_IMAGEGEN),
                                 route.probe(environment={}))

    def test_codex_never_falls_back_to_the_paid_api(self):
        plan = route.plan_execution(
            task(), selection(provider=route.CODEX_IMAGEGEN),
            route.probe(environment={},
                        host_tools={route.CODEX_IMAGEGEN: "declared"}))
        self.assertEqual(plan["action"], "HOST_NATIVE_CALL")
        self.assertFalse(plan["api_fallback_allowed"])

    def test_a_task_without_an_id_cannot_be_planned(self):
        with self.assertRaises(route.TaskFormatError):
            route.plan_execution({"images": []}, None)


class HandoffTest(unittest.TestCase):
    def test_a_handoff_carries_everything_a_person_needs(self):
        handoff = route.new_handoff(task(), selection(), created_at="2026-12-12T09:00:00Z")
        self.assertEqual(handoff["status"], "AWAITING_HUMAN_GENERATION")
        self.assertEqual(handoff["provider"], route.CHATGPT_WEB_MANUAL)
        first = handoff["images"][0]
        self.assertTrue(first["prompt"])
        self.assertEqual(first["negative_constraints"],
                         ["no green neon", "no glowing borders"])
        self.assertEqual(first["aspect"], "5:2")
        self.assertEqual(handoff["import_dir"], "assets/image-imports")
        self.assertIn("--import", handoff["resume"])

    def test_a_handoff_cannot_smuggle_in_another_provider(self):
        with self.assertRaises(route.ProviderSelectionRequired):
            route.new_handoff(task(), selection(provider=route.MINIMAX),
                              created_at="2026-12-12T09:00:00Z")


class ImportTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.project = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.imports = self.project / "assets" / "image-imports"
        self.imports.mkdir(parents=True)
        self.handoff = route.new_handoff(task(), selection(),
                                         created_at="2026-12-12T09:00:00Z")

    def _file(self, name: str, width: int = 1500, height: int = 600) -> Path:
        path = self.imports / name
        path.write_bytes(png(width, height))
        return path

    def test_a_returned_file_resumes_the_task(self):
        path = self._file("cover.png")
        receipt = route.import_result(self.handoff, image_id="cover",
                                      file_path=path, project=self.project)
        self.assertEqual(receipt["provider_kind"], "human_handoff")
        self.assertTrue(receipt["generated"])
        self.assertFalse(receipt["evidence_capable"])
        self.assertFalse(receipt["production_ready"])
        self.assertEqual(receipt["human_review"], "PENDING_FOUNDER_REVIEW")
        self.assertEqual(receipt["handoff_status"], "PARTIALLY_IMPORTED")
        self.assertEqual(receipt["remaining_images"], ["inline-1"])

    def test_the_same_slot_cannot_be_filled_twice(self):
        path = self._file("cover.png")
        route.import_result(self.handoff, image_id="cover", file_path=path,
                            project=self.project)
        with self.assertRaises(route.TaskFormatError) as caught:
            route.import_result(self.handoff, image_id="cover", file_path=path,
                                project=self.project)
        self.assertIn("already imported", str(caught.exception))

    def test_identical_bytes_cannot_claim_two_slots(self):
        path = self._file("cover.png")
        route.import_result(self.handoff, image_id="cover", file_path=path,
                            project=self.project)
        with self.assertRaises(route.TaskFormatError) as caught:
            route.import_result(self.handoff, image_id="inline-1", file_path=path,
                                project=self.project)
        self.assertIn("already imported as", str(caught.exception))

    def test_a_file_outside_the_task_directory_is_refused(self):
        outside = self.project / "elsewhere.png"
        outside.write_bytes(png(1500, 600))
        with self.assertRaises(route.TaskFormatError) as caught:
            route.import_result(self.handoff, image_id="cover",
                                file_path=outside, project=self.project)
        self.assertIn("outside the task import directory", str(caught.exception))

    def test_an_unknown_slot_is_refused(self):
        path = self._file("cover.png")
        with self.assertRaises(route.TaskFormatError):
            route.import_result(self.handoff, image_id="nope", file_path=path,
                                project=self.project)

    def test_a_non_image_is_refused(self):
        path = self.imports / "notes.txt"
        path.write_text("not an image", encoding="utf-8")
        with self.assertRaises(route.TaskFormatError) as caught:
            route.import_result(self.handoff, image_id="cover", file_path=path,
                                project=self.project)
        self.assertIn("not a readable image", str(caught.exception))

    def test_importing_every_slot_finishes_the_handoff(self):
        route.import_result(self.handoff, image_id="cover",
                            file_path=self._file("cover.png"), project=self.project)
        receipt = route.import_result(
            self.handoff, image_id="inline-1",
            file_path=self._file("inline-1.png", 1600, 900), project=self.project)
        self.assertEqual(receipt["handoff_status"], "IMPORTED_AWAITING_QC")
        self.assertEqual(receipt["remaining_images"], [])

    def test_a_handoff_round_trips_through_disk(self):
        path = route.write_handoff(self.project, self.handoff)
        self.assertTrue(path.is_file())
        again = route.read_handoff(path)
        self.assertEqual(again["task_id"], "cover-01")
        self.assertEqual(len(again["images"]), 2)

    def test_a_wrong_schema_file_is_refused(self):
        path = self.project / "receipts"
        path.mkdir(parents=True, exist_ok=True)
        target = path / "bad.json"
        target.write_text(json.dumps({"schema": "contentops.x-post/v2"}),
                          encoding="utf-8")
        with self.assertRaises(route.TaskFormatError):
            route.read_handoff(target)


if __name__ == "__main__":
    unittest.main(verbosity=2)
