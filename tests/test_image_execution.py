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
import hashlib
from types import SimpleNamespace
import io
import os
import multiprocessing
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch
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
            {"id": "chart", "role": "illustration", "prompt": "an editorial illustration",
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


class Outcome:
    def __init__(self, path, reused: bool = False) -> None:
        from test_image_provider_route import png
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = png(1500, 600)
        path.write_bytes(raw)
        self.receipt = SimpleNamespace(output_sha256=hashlib.sha256(raw).hexdigest(),
                                       canonical_path=str(path))
        self.asset = SimpleNamespace(canonical_path=str(path), technical_qc={})
        self.reused = reused


class SpyProvider:
    def __init__(self, path, behaviour=None, calls: list = None) -> None:
        self.path = path
        self.behaviour = behaviour
        self.calls = calls if calls is not None else []

    def generate_image(self, request):
        self.calls.append(request)
        if self.behaviour is not None:
            raise self.behaviour
        return Outcome(self.path)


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
        record["project_sha256"] = image_execution.project_binding(self.project)
        record["grant_id"] = "fixture-grant"
        if not record.get("content_sha256"):
            record["content_sha256"] = image_execution.task_digest(task_document())
        (self.base / "selection.json").write_text(
            json.dumps(record), encoding="utf-8")

    def spy_factory(self, behaviour=None):
        def factory():
            self.calls.append("constructed")
            return SpyProvider(self.base / "work" / "fixture-minimax.png", behaviour, [])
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

    def test_identical_provider_bytes_cannot_fill_two_slots(self):
        self.write_selection()
        self.execute()
        with self.assertRaises(image_execution.ExecutionStateError):
            self.execute()  # Spy returns the same bytes, just as an in-task cache can.
        self.assertEqual(self.saved_selection()["images_delivered"], 1)
        self.assertEqual(self.saved_selection()["rounds_used"], 2)
        self.assertEqual(self.state()["status"], "UNKNOWN_OUTCOME")

    def test_task_slot_receipt_paths_are_collision_resistant(self):
        a = image_execution.result_receipt_path(self.project, "a-b", "c")
        b = image_execution.result_receipt_path(self.project, "a", "b-c")
        self.assertNotEqual(a, b)
        self.assertTrue(a.is_relative_to(self.project / "receipts"))
        self.assertTrue(b.is_relative_to(self.project / "receipts"))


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
        self.assertEqual(self.state()["status"], "UNKNOWN_OUTCOME")
        self.assertFalse(self.state()["runs"][-1]["refunded"])


class HandoffReservationTest(Base):
    def _interrupt_and_resume(self, boundary):
        self.write_selection(provider=route.CHATGPT_WEB_MANUAL, max_rounds=1)
        state_path = image_execution.state_path(self.project, "t1")
        selection_path = self.base / "selection.json"
        handoff_path = self.base / "handoff.json"
        write = image_execution._write_json
        spy = self.spy_factory()

        def interrupt(path, payload):
            if ((boundary == "selection" and path == selection_path)
                    or (boundary == "handoff" and path == handoff_path)
                    or (boundary == "final-state" and path == state_path
                        and payload["status"] == "CREATE_HANDOFF")):
                raise OSError("interrupted handoff, fixture")
            write(path, payload)

        with patch.object(image_execution, "_write_json", interrupt):
            with self.assertRaisesRegex(OSError, "interrupted handoff"):
                image_execution.execute_task(self.project, "t1", environment={},
                                             provider_factory=spy)
        self.assertEqual(self.state()["status"], "HANDOFF_RESERVING")
        self.assertEqual(self.saved_selection()["rounds_used"], 0 if boundary == "selection" else 1)
        old_pending = self.state()["pending_handoff"]
        actual = image_execution.execute_task(
            self.project, "t1", environment={}, provider_factory=spy)
        self.assertEqual(actual["action"], "CREATE_HANDOFF")
        self.assertEqual(actual["plan"]["handoff"]["grant_id"], "fixture-grant")
        self.assertEqual(actual["plan"]["handoff"]["created_at"], old_pending["at"])
        self.assertEqual(self.saved_selection()["rounds_used"], 1)
        self.assertEqual(self.saved_selection().get("images_delivered", 0), 0)
        self.assertNotIn("pending_handoff", self.state())
        self.assertEqual(len(self.state()["runs"]), 1)
        self.assertEqual(self.calls, [])
        with self.assertRaises((route.ProviderSelectionRequired, image_execution.ExecutionBusy)):
            image_execution.execute_task(self.project, "t1", environment={}, provider_factory=spy)

    def test_handoff_can_resume_after_interruption_before_selection(self):
        self._interrupt_and_resume("selection")

    def test_handoff_can_resume_after_reserved_selection_before_handoff(self):
        self._interrupt_and_resume("handoff")

    def test_handoff_can_resume_when_file_exists_but_state_not_final(self):
        self._interrupt_and_resume("final-state")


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

    def test_advisory_ack_cannot_override_an_unenforceable_cash_cap(self):
        self.write_selection(cash_budget=5.0, currency="USD",
                             acknowledge_unknown_cost=True)
        with self.assertRaises(route.ProviderSelectionRequired):
            self.execute()
        self.assertFalse(self.calls)


class GenerateImageCliTest(Base):
    def test_the_legacy_cli_refuses_a_bare_prompt(self):
        import generate_image

        self.assertEqual(generate_image.main([]), 2)
        self.assertEqual(
            generate_image.main(["--prompt", "a cover", "--out-dir", "x"]), 2)

    def test_the_legacy_cli_health_path_generates_nothing(self):
        import generate_image

        self.assertEqual(generate_image.main(["--health"]), 0)
        self.assertFalse(self.calls)


def _crash_inside_fake_dispatch(project):
    class Crash:
        def generate_image(self, request):
            os._exit(43)
    image_execution.execute_task(Path(project), "t1", environment=PRESENT,
                                 provider_factory=Crash, request_factory=dict)


class AcceptanceTest(Base):
    def cli(self, *args, code=0):
        from image_task import main
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = main([str(self.project), "--task", "t1", *args, "--json"])
        self.assertEqual(result, code, (out.getvalue(), err.getvalue()))
        return json.loads(out.getvalue()) if result == 0 else err.getvalue()

    def choose(self, provider, *extra, at="2026-12-17T12:00:00Z"):
        return self.cli("--select", "--provider", provider, "--images", "2",
                        "--authorized-by", "test owner", "--at", at,
                        *extra)

    def output(self):
        from test_image_provider_route import png
        out = self.project / "assets/image-imports/cover.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(png(1500, 600))
        return str(out)

    def test_probe_plan_execute_declared_native_then_import_without_fallback(self):
        with patch.object(image_execution, "default_provider_factory", side_effect=AssertionError("network")):
            self.choose(route.CODEX_IMAGEGEN)
            tools = ("--host-tool", route.CODEX_IMAGEGEN)
            self.assertEqual(self.cli("--probe", *tools)["providers"][route.CODEX_IMAGEGEN]["state"],
                             "NEEDS_AUTHORIZATION")
            self.cli("--execute", code=1)  # No host tool in this session.
            self.assertEqual(self.saved_selection()["rounds_used"], 0)
            self.assertEqual(self.cli("--plan", *tools)["plan"]["action"], "HOST_NATIVE_CALL")
            run = self.cli("--execute", *tools)
            self.assertFalse(run["plan"]["provider_called_here"])
            self.assertEqual(run["plan"]["handoff"]["provider"], route.CODEX_IMAGEGEN)
            self.cli("--execute", *tools, code=1)
            self.assertEqual(self.cli("--import", "--image", "cover", "--file", self.output())["status"],
                             "PARTIALLY_IMPORTED")
            self.assertEqual(self.cli("--status")["handoff_status"], "PARTIALLY_IMPORTED")
            self.assertEqual(self.saved_selection()["rounds_used"], 1)
            self.assertEqual(self.saved_selection()["images_delivered"], 1)
            receipt = image_execution.returned_asset(self.project, "t1", "cover")
            self.assertFalse(receipt["production_ready"])
            self.assertEqual(receipt["provider"], route.CODEX_IMAGEGEN)
            self.cli("--import", "--image", "cover", "--file", self.output(), code=1)
            self.assertEqual(self.saved_selection()["images_delivered"], 1)

    def test_manual_import_checks_current_content_provider_cancelled_and_slot(self):
        self.choose(route.CHATGPT_WEB_MANUAL)
        self.cli("--handoff")
        file = self.output()
        self.cli("--import", "--image", "ghost", "--file", file, code=1)
        changed = task_document()
        changed["images"][0]["prompt"] += " revised"
        self.write_task(changed)
        self.cli("--import", "--image", "cover", "--file", file, code=1)
        self.write_task(task_document())
        self.cli("--cancel")
        self.cli("--import", "--image", "cover", "--file", file, code=1)
        self.choose(route.CODEX_IMAGEGEN, at="2026-12-17T12:05:00Z")
        self.cli("--import", "--image", "cover", "--file", file, code=1)
        self.assertEqual(self.saved_selection()["images_delivered"], 0)

    def test_graphic_and_video_consume_the_same_current_import_and_reject_revocation(self):
        from hashlib import sha256
        from contentops.graphic.package import GraphicPackageError, _images
        from contentops.media.rights_gate import RightsError, validate_request_rights
        from contentops.workflow.m5_asset_stage import stage_assets

        self.choose(route.CHATGPT_WEB_MANUAL)
        self.cli("--handoff")
        self.cli("--import", "--image", "cover", "--file", self.output())
        imported = image_execution.returned_asset(self.project, "t1", "cover")
        def write(path, doc):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(doc), encoding="utf-8")
        rights = {"license_id": "OWNED-GENERATED-LOCAL", "source_url": "OWNED",
                  "reviewed_by": "Fixture Owner", "reviewed_at": "2026-12-16",
                  "synthetic": True}
        write(self.project / "rights.json", {"schema": "contentops.media-rights-review/v1", **rights})
        rights["review_evidence"] = "rights.json"
        task = {"task_id": "t1", "image_id": "cover"}
        graphic = {"asset_id": "cover", "path": imported["path"], "image_task": task,
                   "rights": rights, "alt": "Fixture colored illustration"}
        video = {"id": "cover", "repo_path": imported["path"], "image_task": task,
                 "rights": rights, "sha256": imported["sha256"], "permission": "CREATED_BY_OWNER"}
        write(self.project / "sources" / "assets.json", {"assets": [video]})
        def read_video():
            return stage_assets(self.project, repo_root=self.project,
                                blocked_error=ValueError, file_sha=lambda p: sha256(p.read_bytes()).hexdigest(),
                                validate_rights=validate_request_rights, rights_error_type=RightsError,
                                write_json=write)
        self.assertEqual(_images(self.project, [graphic])[0]["sha256"],
                         read_video()["cover"]["verified_sha256"])
        self.cli("--cancel")
        with self.assertRaises(GraphicPackageError):
            _images(self.project, [graphic])
        with self.assertRaises(ValueError):
            read_video()

    def test_deterministic_slots_never_trigger_an_existing_choice(self):
        self.write_selection()
        self.write_task({**task_document(), "needs_generative": False})
        self.assertEqual(self.execute()["action"], "DETERMINISTIC_ONLY")
        self.assertEqual(self.calls, [])

    def test_missing_digest_and_copied_project_selection_are_rejected(self):
        self.write_selection()
        for field in ("content_sha256", "project_sha256"):
            self.write_selection()
            grant = self.saved_selection()
            grant[field] = ""
            (self.base / "selection.json").write_text(json.dumps(grant), encoding="utf-8")
            with self.assertRaises(route.ProviderSelectionRequired):
                self.execute()
        self.assertEqual(self.calls, [])

    def test_replaying_the_same_consent_cannot_create_a_second_batch(self):
        self.choose(route.CHATGPT_WEB_MANUAL)
        self.cli("--handoff")
        self.cli("--select", "--provider", route.CHATGPT_WEB_MANUAL, "--images", "2",
                 "--authorized-by", "test owner", "--at", "2026-12-17T12:00:00Z", code=1)
        self.assertEqual(self.saved_selection()["rounds_used"], 1)

    def test_cancel_while_fake_provider_finishes_invalidates_future_use(self):
        self.write_selection()
        case = self
        class Finishing:
            def generate_image(self, req):
                case.cli("--cancel")
                return Outcome(case.base / "work" / "fixture-minimax.png")
        with self.assertRaises(route.ProviderSelectionRequired):
            image_execution.execute_task(self.project, "t1", environment=PRESENT,
                                         provider_factory=Finishing, request_factory=dict)
        self.assertEqual(self.cli("--status")["execution_status"], "CANCELLED")
        with self.assertRaises(route.ProviderSelectionRequired):
            self.execute()
        self.assertFalse(self.calls)

    def test_live_or_unrecognized_lease_cannot_be_broken(self):
        with image_execution.task_lock(self.project, "t1"):
            image_execution.acquire_lease(self.project, "t1", kernel_guarded=True)
            self.cli("--break-lease", "--note", "test", code=1)
            self.assertTrue(image_execution.read_lease(self.project, "t1"))
            image_execution.release_lease(self.project, "t1")
        image_execution.acquire_lease(self.project, "t1")
        self.cli("--break-lease", "--note", "test", code=1)
        self.assertTrue(image_execution.read_lease(self.project, "t1"))

    def test_crash_during_dispatch_cannot_duplicate_an_attempt_or_refund_quota(self):
        self.write_selection()
        process = multiprocessing.get_context("spawn").Process(
            target=_crash_inside_fake_dispatch, args=(str(self.project),))
        process.start()
        process.join(25)
        if process.is_alive():
            process.terminate()
            process.join(5)
            self.fail("fixture process did not exit")
        self.assertEqual(process.exitcode, 43)
        self.assertEqual(self.state()["status"], "UNKNOWN_OUTCOME")
        self.cli("--break-lease", "--note", "fixture process has exited")
        with self.assertRaises(image_execution.ExecutionBusy):
            self.execute()
        self.assertFalse(self.calls)
        args = ("--resolve-unknown", "--decision", "CONFIRM_DELIVERED",
                "--authorized-by", "test owner", "--note", "checked fixture")
        self.cli(*args, code=1)
        self.assertEqual(self.saved_selection()["images_delivered"], 0)
        self.assertEqual(self.state()["status"], "UNKNOWN_OUTCOME")
        work = self.base / "work"
        recovered = work / "restored.png"
        out = Outcome(recovered)
        digest = out.receipt.output_sha256
        self.cli(*args, "--image", "chart", "--file", str(recovered), "--sha256", digest, code=1)
        self.cli(*args, "--image", "cover", "--file", str(recovered), "--sha256", "0" * 64, code=1)
        recovered_off_scope = self.project / "outside.png"
        Outcome(recovered_off_scope)
        self.cli(*args, "--image", "cover", "--file", str(recovered_off_scope), "--sha256", digest, code=1)
        self.cli(*args, "--image", "cover", "--file", str(recovered), "--sha256", digest)
        returned = image_execution.returned_asset(self.project, "t1", "cover")
        self.assertEqual(returned["sha256"], digest)
        self.assertEqual(returned["path"], recovered.relative_to(self.project).as_posix())
        self.assertEqual(self.saved_selection()["images_delivered"], 1)
        self.assertEqual(self.saved_selection()["rounds_used"], 1)
        self.cli(*args, "--image", "cover", "--file", str(recovered), "--sha256", digest, code=1)
        self.assertEqual(self.saved_selection()["images_delivered"], 1)
        self.assertFalse(self.calls)

    def test_interrupted_confirmation_has_one_result_and_one_debit(self):
        self.write_selection()
        with self.assertRaises(TimeoutError):
            self.execute(TimeoutError("test timeout before return"))
        out = Outcome(self.base / "work" / "fixture-restored.png")
        evidence = {"image_id": "cover", "file_path": Path(out.asset.canonical_path),
                    "sha256": out.receipt.output_sha256}
        record = dict(note="checked the named local image", resolved_by="Fixture Owner")
        originals = image_execution._write_json
        def simulate_crash(path, doc):
            if path == image_execution.state_path(self.project, "t1") and doc.get("status") == "RESOLVED":
                raise OSError("fixture interruption before the final atomic state commit")
            return originals(path, doc)
        with patch.object(image_execution, "_write_json", side_effect=simulate_crash):
            with self.assertRaises(OSError):
                image_execution.resolve_unknown(self.project, "t1", decision="CONFIRM_DELIVERED",
                                                **record, **evidence)
        self.assertEqual(self.state()["status"], "UNKNOWN_OUTCOME")
        self.assertEqual(self.saved_selection()["images_delivered"], 1)
        with self.assertRaises(image_execution.ExecutionBusy):
            image_execution.returned_asset(self.project, "t1", "cover")
        with self.assertRaises(image_execution.ExecutionStateError):
            image_execution.resolve_unknown(self.project, "t1", decision="ACCEPT_MISSING", **record)
        answer = image_execution.resolve_unknown(self.project, "t1", decision="CONFIRM_DELIVERED",
                                                 **record, **evidence)
        self.assertEqual(answer["state"]["status"], "RESOLVED")
        self.assertEqual(self.saved_selection()["images_delivered"], 1)
        self.assertEqual(self.saved_selection()["rounds_used"], 1)
        self.assertEqual(image_execution.returned_asset(self.project, "t1", "cover")["sha256"],
                         evidence["sha256"])

    def test_moved_and_copied_outputs_cannot_turn_into_unbound_local_art(self):
        from shutil import copyfile
        from contentops.graphic.package import GraphicPackageError, _images
        from contentops.media.visual_task_input import validate_visual_task_input
        self.write_selection()
        with self.assertRaises(route.TaskFormatError):
            image_execution.execute_task(self.project, "t1", environment=PRESENT,
                                         provider_factory=self.spy_factory(), request_factory=dict,
                                         out_dir=self.project / "assets" / "graphics")
        self.assertFalse(self.calls)
        self.assertEqual(self.saved_selection()["rounds_used"], 0)
        self.execute()
        rec = image_execution.returned_asset(self.project, "t1", "cover")
        src = self.project / rec["path"]
        normal = self.project / "assets" / "graphics"
        normal.mkdir(parents=True)
        copied = normal / "copy.png"
        moved = normal / "renamed.png"
        copyfile(src, copied)
        src.rename(moved)
        self.cli("--cancel")
        for candidate in (copied, moved):
            with self.assertRaisesRegex(GraphicPackageError, "IMAGE_TASK_INVALID"):
                _images(self.project, [{"asset_id": "cover", "path": candidate.relative_to(self.project).as_posix()}])
        # Archive lineage survives slot reuse or rotation of current return receipts.
        image_execution.result_receipt_path(self.project, "t1", "cover").rename(
            self.project / "receipts" / "previous-slot-view.json")
        with self.assertRaisesRegex(ValueError, "needs an image_task"):
            validate_visual_task_input(self.project, moved, {})
        from test_image_provider_route import png
        local = normal / "local-chart.png"
        local.write_bytes(png(400, 240))
        self.assertIsNone(validate_visual_task_input(self.project, local, {}))

    def test_manual_imports_keep_their_origin_when_renamed(self):
        from contentops.media.visual_task_input import validate_visual_task_input
        self.choose(route.CHATGPT_WEB_MANUAL)
        self.cli("--handoff")
        source = Path(self.output())
        self.cli("--import", "--image", "cover", "--file", str(source))
        moved = self.project / "renamed-manual.png"
        source.rename(moved)
        with self.assertRaisesRegex(ValueError, "needs an image_task"):
            validate_visual_task_input(self.project, moved, {})



if __name__ == "__main__":
    unittest.main(verbosity=2)
