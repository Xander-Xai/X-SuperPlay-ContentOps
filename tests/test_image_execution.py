"""Offline tests for the one image-execution path.

CI runs this file directly: ``python tests/test_image_execution.py``. No network,
no provider, no credential and no quota: every case substitutes a spy factory so
a refused task can be shown never to reach the thing that spends money.

What these tests are actually protecting
----------------------------------------
The gate's four promises — no selection means no call, a round is consumed at
dispatch, one task has one runner, and an unknown outcome stays unknown — are
only real if a *refusal* happens before the provider is constructed. Asserting
that the spy was never built is the whole point of the suite.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from contentops.media import image_execution, image_provider_route as route  # noqa: E402


PRESENT = {"MINIMAX_SUBSCRIPTION_KEY": "present"}


def task_document() -> dict:
    return {
        "schema": "contentops.image-task/v1",
        "task_id": "t1",
        "import_dir": "assets/image-imports",
        "images": [
            {"id": "cover", "role": "cover", "prompt": "two servos and a price tag",
             "width": 1500, "height": 600},
            {"id": "chart", "role": "data", "prompt": "a bar chart of prices",
             "width": 1600, "height": 900},
        ],
    }


def selection(**overrides) -> dict:
    values = dict(task_id="t1", provider=route.MINIMAX, image_count=2,
                  authorized_by="Xander", authorized_at="2026-12-13T09:00:00Z",
                  max_rounds=2)
    rounds = overrides.pop("rounds_used", None)
    record = route.new_selection(**values)
    if rounds is not None:
        record["rounds_used"] = rounds
    record.update(overrides)
    return record


class Receipt:
    output_sha256 = "a" * 64
    canonical_path = "assets/generated.png"


class Outcome:
    def __init__(self, reused: bool = False) -> None:
        self.receipt = Receipt()
        self.reused = reused


class SpyProvider:
    def __init__(self, behaviour=None, calls: list = None) -> None:
        self.behaviour = behaviour
        self.calls = calls if calls is not None else []

    def generate_image(self, request):
        self.calls.append(request)
        if self.behaviour is not None:
            raise self.behaviour
        return Outcome()


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.project = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.base = image_execution.task_dir(self.project, "t1")
        self.base.mkdir(parents=True)
        self.write_task(task_document())
        self.calls: list = []

    def write_task(self, document: dict) -> None:
        (self.base / "task.json").write_text(json.dumps(document), encoding="utf-8")

    def write_selection(self, **overrides) -> None:
        record = selection(**overrides)
        if not record.get("content_sha256"):
            record["content_sha256"] = image_execution.task_digest(task_document())
        (self.base / "selection.json").write_text(
            json.dumps(record), encoding="utf-8")

    def spy_factory(self, behaviour=None):
        def factory():
            self.calls.append("constructed")
            return SpyProvider(behaviour, [])
        return factory

    def execute(self, behaviour=None):
        return image_execution.execute_task(
            self.project, "t1",
            environment=PRESENT,
            provider_factory=self.spy_factory(behaviour),
            request_factory=lambda entry: dict(entry),
        )

    def state(self) -> dict:
        return image_execution.load_state(self.project, "t1")

    def saved_selection(self) -> dict:
        return json.loads((self.base / "selection.json").read_text(encoding="utf-8"))


class NoSelectionTest(Base):
    def test_no_selection_never_constructs_the_provider(self):
        with self.assertRaises(route.ProviderSelectionRequired):
            self.execute()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.state()["status"], "NOT_STARTED")

    def test_a_deterministic_task_needs_no_selection_and_no_call(self):
        document = task_document()
        document["needs_generative"] = False
        document["images"] = []
        self.write_task(document)
        result = image_execution.execute_task(
            self.project, "t1", environment=PRESENT,
            provider_factory=self.spy_factory())
        self.assertEqual(result["action"], "DETERMINISTIC_ONLY")
        self.assertEqual(self.calls, [])


class BudgetTest(Base):
    def test_more_pictures_than_approved_never_reach_the_provider(self):
        self.write_selection(image_count=1)
        with self.assertRaises(route.ProviderSelectionRequired):
            self.execute()
        self.assertEqual(self.calls, [])

    def test_an_exhausted_round_budget_never_reaches_the_provider(self):
        self.write_selection(max_rounds=1, rounds_used=1)
        with self.assertRaises(route.ProviderSelectionRequired):
            self.execute()
        self.assertEqual(self.calls, [])

    def test_a_round_is_consumed_and_a_picture_counted_on_success(self):
        self.write_selection()
        self.execute()
        saved = self.saved_selection()
        self.assertEqual(saved["rounds_used"], 1)
        self.assertEqual(saved["images_delivered"], 1)
        self.assertEqual(self.state()["status"], "SUCCEEDED")

    def test_a_failure_before_dispatch_refunds_the_round(self):
        self.write_selection()
        with self.assertRaises(RuntimeError):
            image_execution.execute_task(
                self.project, "t1", environment=PRESENT,
                provider_factory=lambda: (_ for _ in ()).throw(
                    RuntimeError("credential binding failed")),
                request_factory=lambda entry: dict(entry))
        saved = self.saved_selection()
        self.assertEqual(saved["rounds_used"], 0)
        self.assertEqual(self.state()["status"], "FAILED")
        self.assertTrue(self.state()["runs"][-1]["refunded"])

    def test_a_failure_after_dispatch_keeps_the_round(self):
        self.write_selection()
        with self.assertRaises(RuntimeError):
            self.execute(RuntimeError("provider exited 1"))
        saved = self.saved_selection()
        self.assertEqual(saved["rounds_used"], 1)
        self.assertEqual(self.state()["status"], "FAILED")
        self.assertFalse(self.state()["runs"][-1]["refunded"])


class UnknownOutcomeTest(Base):
    def test_a_timeout_after_dispatch_is_unknown_and_blocks_a_rerun(self):
        self.write_selection()
        with self.assertRaises(TimeoutError):
            self.execute(TimeoutError("no response"))
        self.assertEqual(self.state()["status"], "UNKNOWN_OUTCOME")
        calls_before = list(self.calls)
        with self.assertRaises(image_execution.ExecutionBusy):
            self.execute()
        self.assertEqual(self.calls, calls_before)

    def test_only_a_person_can_resolve_an_unknown_outcome(self):
        self.write_selection()
        with self.assertRaises(TimeoutError):
            self.execute(TimeoutError("no response"))
        with self.assertRaises(route.ProviderSelectionRequired):
            image_execution.resolve_unknown(
                self.project, "t1", decision="ACCEPT_MISSING",
                note="nothing arrived", resolved_by="assistant")
        result = image_execution.resolve_unknown(
            self.project, "t1", decision="ACCEPT_MISSING",
            note="no file arrived; the round is written off", resolved_by="Xander")
        self.assertEqual(result["receipt"]["decision"], "ACCEPT_MISSING")
        self.assertEqual(self.state()["status"], "RESOLVED")


class LeaseTest(Base):
    def test_a_second_run_cannot_start_while_the_lease_is_held(self):
        self.write_selection()
        image_execution.acquire_lease(self.project, "t1")
        with self.assertRaises(image_execution.ExecutionBusy):
            self.execute()
        self.assertEqual(self.calls, [])
        image_execution.release_lease(self.project, "t1")

    def test_a_new_selection_is_refused_while_a_run_holds_the_lease(self):
        from image_task import action_select, task_dir

        image_execution.acquire_lease(self.project, "t1")
        args = type("Args", (), {
            "project": str(self.project), "task": "t1", "provider": route.MINIMAX,
            "images": 2, "authorized_by": "Xander", "at": "2026-12-13T09:00:00Z",
            "max_rounds": 2, "cash_budget": None, "currency": None,
            "acknowledge_unknown_cost": False, "scope": "", "host_tool": [],
        })()
        with self.assertRaises(image_execution.ExecutionBusy):
            action_select(args)
        self.assertFalse((task_dir(self.project, "t1") / "selection.json").exists())


class ContentBindingTest(Base):
    def test_editing_the_task_cancels_the_choice(self):
        self.write_selection()
        document = task_document()
        document["images"][0]["prompt"] = "a different cover nobody approved"
        self.write_task(document)
        with self.assertRaises(route.ProviderSelectionRequired):
            self.execute()
        self.assertEqual(self.calls, [])


class CashBudgetTest(Base):
    def test_an_unmeasurable_budget_needs_an_explicit_acknowledgement(self):
        self.write_selection(cash_budget=5.0, currency="USD")
        with self.assertRaises(route.ProviderSelectionRequired):
            self.execute()
        self.assertEqual(self.calls, [])

    def test_an_acknowledged_unmeasurable_budget_is_allowed(self):
        self.write_selection(cash_budget=5.0, currency="USD",
                             acknowledge_unknown_cost=True)
        self.execute()
        self.assertEqual(self.saved_selection()["rounds_used"], 1)


class GenerateImageCliTest(Base):
    def test_the_legacy_cli_refuses_a_bare_prompt(self):
        import generate_image

        self.assertEqual(generate_image.main([]), 2)
        with self.assertRaises(SystemExit):
            generate_image.main(["--prompt", "a cover", "--out-dir", "x"])

    def test_the_legacy_cli_health_path_generates_nothing(self):
        import generate_image

        self.assertEqual(generate_image.main(["--health"]), 0)
        self.assertFalse(self.calls)


if __name__ == "__main__":
    unittest.main(verbosity=2)
