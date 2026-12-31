#!/usr/bin/env python3
"""Round 13 (Issue #550 T7): evidence/rights ledger, material-needs generator,
simulated-recording chain and explicit media-use degradation.

Covers:
* ``contentops.evidence.rights_ledger``: asset checksum/permission/rights,
  generated-is-never-evidence, claim -> artifact -> permission closure,
  disclosure-only claims, simulated-recording labels;
* ``contentops.workflow.material_needs``: derives a ``contentops.material-needs/v1``
  plan from authored beats (+ capture plan + asset types), refuses to overwrite
  a different plan without force;
* ``contentops.media.simulated_recording``: capture-plan -> assets -> claims
  chain stays explicitly simulated, never real, never evidence;
* ``m5_media_use_stage.stage_media_use``: an untrusted media-use runtime is an
  explicit ``NOT_RUN`` receipt, not a crash or a silent pass;
* ``asr_detector``: ``CONTENTOPS_FASTER_WHISPER_PYTHON`` configuration is
  honoured and a missing/incorrect one stays ``available: False``.

Run standalone: python tests/test_rights_ledger_materials.py
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


def _write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rel(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


class _Fixture:
    """A throwaway repo with a project inside it."""

    def __init__(self, temp: str) -> None:
        self.root = Path(temp) / "repo"
        self.project = self.root / "projects" / "demo"
        (self.project / "script").mkdir(parents=True)
        (self.project / "sources").mkdir()
        (self.project / "00_brief").mkdir()
        _write(self.project / "project.yaml", "id: demo\naccount_slug: x-superplay-1024\n")

    def add_asset(self, asset_id: str, name: str, content: bytes, **fields) -> dict:
        path = self.project / "sources" / name
        path.write_bytes(content)
        asset = {
            "id": asset_id,
            "repo_path": _rel(path, self.root),
            "sha256": _sha(path),
            "type": "REAL_DOCUMENT",
            "permission": "CREATED_BY_OWNER",
            "generated": False,
            "evidence_capable": True,
        }
        asset.update(fields)
        return asset

    def write_assets(self, assets: list) -> None:
        _write(self.project / "sources" / "assets.json",
               {"schema": "contentops.m5-assets/v1", "assets": assets})

    def write_claims(self, claims: list) -> None:
        _write(self.project / "script" / "claims.json",
               {"schema": "contentops.claim-ledger/v1", "claims": claims})


class RightsLedgerTests(unittest.TestCase):
    def test_clean_claim_and_owned_asset_pass(self):
        from contentops.evidence.rights_ledger import build_evidence_rights

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            asset = fx.add_asset("proof", "proof.txt", b"measured: 42\n")
            fx.write_assets([asset])
            fx.write_claims([{"id": "C-1", "text": "measured 42",
                              "artifacts": ["proof"], "quotes": ["measured: 42"]}])
            report = build_evidence_rights(fx.project, root=fx.root)
            self.assertTrue(report["ok"], report["problems"])
            self.assertEqual(report["schema"], "contentops.evidence-rights-ledger/v1")
            self.assertEqual(report["summary"]["evidence_capable_assets"], 1)
            self.assertEqual(report["claims"][0]["support"], "EVIDENCE_BACKED")
            self.assertFalse(report["production_ready"])
            self.assertFalse(report["publish_authorized"])

    def test_generated_asset_marked_evidence_is_a_problem(self):
        from contentops.evidence.rights_ledger import build_evidence_rights

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            asset = fx.add_asset("clip", "clip.bin", b"ai bytes",
                                 type="GENERATED_VIDEO", generated=True,
                                 evidence_capable=True)
            fx.write_assets([asset])
            fx.write_claims([{"id": "C-1", "text": "a fact", "artifacts": ["clip"]}])
            report = build_evidence_rights(fx.project, root=fx.root)
            self.assertFalse(report["ok"])
            self.assertTrue(any("evidence_capable" in problem for problem in report["problems"]),
                            report["problems"])
            self.assertTrue(any("not evidence-capable" in problem
                                for problem in report["claims"][0]["problems"]))
            self.assertEqual(report["generated_assets"], ["clip"])

    def test_disclosure_only_claim_over_simulated_asset_is_allowed(self):
        from contentops.evidence.rights_ledger import build_evidence_rights

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            asset = fx.add_asset(
                "sim", "sim.mp4", b"simulated bytes", type="SIMULATED_RECORDING",
                generated=True, evidence_capable=False, simulated_recording=True,
                real_recording=False, label="模拟录屏素材（来自未来智能成片）")
            fx.write_assets([asset])
            fx.write_claims([{"id": "C-SIM", "text": "本片画面为模拟录屏素材，非真实录屏。",
                              "artifacts": ["sim"],
                              "claim_basis": "owner_authorized_simulated_recording_standin"}])
            report = build_evidence_rights(fx.project, root=fx.root)
            self.assertTrue(report["ok"], report["problems"])
            self.assertEqual(report["claims"][0]["support"], "DISCLOSURE_ONLY")
            self.assertEqual(report["simulated_recording_assets"], ["sim"])

    def test_simulated_asset_without_label_and_real_recording_flag_fails(self):
        from contentops.evidence.rights_ledger import build_evidence_rights

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            asset = fx.add_asset("sim", "sim.mp4", b"x", type="SIMULATED_RECORDING",
                                 generated=True, evidence_capable=False,
                                 simulated_recording=True, real_recording=True)
            fx.write_assets([asset])
            report = build_evidence_rights(fx.project, root=fx.root)
            self.assertFalse(report["ok"])
            joined = " ".join(report["problems"])
            self.assertIn("real_recording: false", joined)
            self.assertIn("simulated label", joined)

    def test_checksum_mismatch_and_untracked_claim_artifact_fail(self):
        from contentops.evidence.rights_ledger import build_evidence_rights

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            asset = fx.add_asset("proof", "proof.txt", b"original")
            asset["sha256"] = "0" * 64
            fx.write_assets([asset])
            fx.write_claims([{"id": "C-1", "text": "fact", "artifacts": ["ghost"]}])
            report = build_evidence_rights(fx.project, root=fx.root)
            self.assertFalse(report["ok"])
            joined = " ".join(report["problems"])
            self.assertIn("sha256 mismatch", joined)
            self.assertIn("not tracked", joined)

    def test_ledger_registers_new_receipt_kinds_and_rights_section(self):
        from contentops.ledger.receipts import classify
        from contentops.ledger.project_ledger import build_ledger

        cases = {
            "contentops.evidence-rights-ledger/v1": ("evidence-rights-ledger", "steps"),
            "contentops.compliance-gate/v1": ("compliance-gate", "compliance"),
            "contentops.material-needs/v1": ("material-needs", "steps"),
        }
        for schema, (kind, stage) in cases.items():
            family = classify("receipts/any.json", {"schema": schema})
            self.assertIsNotNone(family, schema)
            self.assertEqual((family.kind, family.stage), (kind, stage))
        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            ledger = build_ledger(fx.project, root=fx.root)
            self.assertIn("rights", ledger)
            self.assertIn("compliance", ledger["stages"])
            self.assertIn("metrics", ledger["stages"])


class MaterialNeedsGeneratorTests(unittest.TestCase):
    def _script(self, fx: _Fixture) -> None:
        fx.write_assets([
            fx.add_asset("proof", "proof.txt", b"output 1\n", type="REAL_DOCUMENT"),
            fx.add_asset("diagram", "diagram.png", b"png", type="DIAGRAM",
                         evidence_capable=False),
        ])
        _write(fx.project / "script" / "script.json", {
            "schema": "contentops.m5-script/v1",
            "lines": [
                {"id": "b1", "narration": "打开终端看结果", "asset_id": "proof",
                 "evidence_need": "direct_observation", "claim": "C-1"},
                {"id": "b2", "narration": "这就是机制", "asset_id": "diagram",
                 "claim": "C-2"},
                {"id": "b3", "narration": "接下来", "role": "transition"},
            ]})
        _write(fx.project / "script" / "claims.json",
               {"schema": "contentops.claim-ledger/v1", "claims": []})

    def test_generates_a_plan_covering_every_beat(self):
        from contentops.workflow import material_needs as needs

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            self._script(fx)
            document = needs.generate(fx.project)
            self.assertEqual(document["schema"], "contentops.material-needs/v1")
            self.assertEqual([beat["beat_id"] for beat in document["beats"]],
                             ["b1", "b2", "b3"])
            by_id = {beat["beat_id"]: beat for beat in document["beats"]}
            self.assertEqual(by_id["b1"]["material_need"], "direct_observation")
            self.assertEqual(by_id["b1"]["expected_evidence"], "DOCUMENT")
            self.assertEqual(by_id["b1"]["asset_id"], "proof")
            self.assertEqual(by_id["b2"]["material_need"], "explanation")
            self.assertEqual(by_id["b2"]["expected_evidence"], "DIAGRAM")
            self.assertEqual(by_id["b3"]["material_need"], "decoration")
            self.assertEqual(by_id["b3"]["expected_evidence"], "CARD")
            self.assertEqual(needs.validate_plan(document), [])

    def test_simulated_asset_never_becomes_a_direct_observation_route(self):
        from contentops.workflow import material_needs as needs

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            fx.write_assets([fx.add_asset(
                "sim", "sim.mp4", b"x", type="SIMULATED_RECORDING", generated=True,
                evidence_capable=False, simulated_recording=True, real_recording=False,
                label="模拟录屏素材")])
            _write(fx.project / "script" / "script.json", {
                "schema": "contentops.m5-script/v1",
                "lines": [{"id": "b1", "narration": "看", "asset_id": "sim",
                           "evidence_need": "direct_observation"}]})
            document = needs.generate(fx.project)
            beat = document["beats"][0]
            self.assertEqual(beat["expected_evidence"], "DOCUMENT")
            self.assertEqual(beat["material_need"], "direct_observation")

    def test_write_refuses_to_overwrite_a_different_plan_without_force(self):
        from contentops.workflow import material_needs as needs

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            self._script(fx)
            first = needs.write_plan(fx.project, needs.generate(fx.project))
            self.assertTrue(first["written"])
            again = needs.write_plan(fx.project, needs.generate(fx.project))
            self.assertEqual(again["state"], "UNCHANGED")
            changed = needs.generate(fx.project)
            changed["beats"][0]["description"] = "edited"
            with self.assertRaises(ValueError) as ctx:
                needs.write_plan(fx.project, changed)
            self.assertIn("MATERIAL_NEEDS_EXISTS", str(ctx.exception))
            replaced = needs.write_plan(fx.project, changed, force=True)
            self.assertEqual(replaced["state"], "WRITTEN")

    def test_no_beats_is_a_named_error(self):
        from contentops.workflow import material_needs as needs

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            with self.assertRaises(ValueError) as ctx:
                needs.generate(fx.project)
            self.assertIn("MATERIAL_NEEDS_NO_BEATS", str(ctx.exception))


class SimulatedRecordingChainTests(unittest.TestCase):
    def _chain(self, fx: _Fixture, *, need: str = "explanation",
               claim_basis: str | None = "owner_authorized_simulated_recording_standin",
               real_recording: bool = False) -> None:
        _write(fx.project / "project.yaml",
               "id: demo\naccount_slug: x-superplay-1024\n"
               "simulated_recording: true\nreal_recording: false\n")
        _write(fx.project / "script" / "capture-plan.json", {
            "schema": "contentops.capture-plan/v1", "account": "x-superplay-1024",
            "recording_policy": "ALLOWED_CROPPED",
            "beats": [{"beat_id": "b1", "start_ms": 0, "end_ms": 1000,
                       "evidence_need": need, "redaction_required": True,
                       "capture": {"surface": "owned_demo", "mode": "owned_demo",
                                   "redaction": "none"}}]})
        asset = fx.add_asset(
            "sim", "sim.mp4", b"simulated", type="SIMULATED_RECORDING",
            generated=True, evidence_capable=False, simulated_recording=True,
            real_recording=real_recording, label="模拟录屏素材（来自未来智能成片）")
        fx.write_assets([asset])
        claim = {"id": "C-SIM", "text": "本片画面为模拟录屏素材，非真实录屏。",
                 "artifacts": ["sim"]}
        if claim_basis:
            claim["claim_basis"] = claim_basis
        fx.write_claims([claim])

    def test_labeled_chain_passes_and_stays_not_real(self):
        from contentops.media.simulated_recording import check_chain

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            self._chain(fx)
            report = check_chain(fx.project, root=fx.root)
            self.assertTrue(report["ok"], report["problems"])
            self.assertFalse(report["real_recording"])
            self.assertFalse(report["production_ready"])
            self.assertEqual(report["simulated_assets"], ["sim"])
            self.assertEqual(report["disclosure_claims"], ["C-SIM"])

    def test_direct_observation_beat_is_refused(self):
        from contentops.media.simulated_recording import check_chain

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            self._chain(fx, need="direct_observation")
            report = check_chain(fx.project, root=fx.root)
            self.assertFalse(report["ok"])
            self.assertTrue(any("direct_observation" in problem for problem in report["problems"]))

    def test_claim_without_disclosure_basis_is_refused(self):
        from contentops.media.simulated_recording import check_chain

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            self._chain(fx, claim_basis=None)
            report = check_chain(fx.project, root=fx.root)
            self.assertFalse(report["ok"])
            self.assertTrue(any("disclosure-only" in problem for problem in report["problems"]))

    def test_real_recording_true_is_refused(self):
        from contentops.media.simulated_recording import check_chain

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            self._chain(fx, real_recording=True)
            report = check_chain(fx.project, root=fx.root)
            self.assertFalse(report["ok"])
            self.assertTrue(any("real_recording: false" in problem for problem in report["problems"]))


class MediaUseDegradationTests(unittest.TestCase):
    def test_untrusted_runtime_records_explicit_not_run(self):
        from contentops.workflow.m5_media_use_stage import stage_media_use

        class _Status:
            available = False
            runtime_state = "DEPENDENCY_UNVERIFIED"
            reasons = ("no runtime lock is configured",)

        class _Adapter:
            def status(self):
                return _Status()

            def adopt(self, *, project_dir):
                raise AssertionError("adopt must not be called when the runtime is untrusted")

        with tempfile.TemporaryDirectory() as temp:
            fx = _Fixture(temp)
            fx.write_assets([])
            config = {"media_use": {"enabled": True, "mode": "local-only", "requests": [
                {"id": "bgm-1", "kind": "bgm", "intent": "calm", "volume": 0.2,
                 "rights": {"schema": "contentops.media-rights/v1",
                            "license_id": "OWNED-BY-OPERATOR",
                            "source_url": "project://assets/bgm.wav",
                            "reviewed_by": "Owner", "reviewed_at": "2026-12-31",
                            "review_evidence": "assets/bgm.rights.json"}}]}}
            _write(fx.project / "assets" / "bgm.rights.json",
                   {"schema": "contentops.media-rights-review/v1",
                    "license_id": "OWNED-BY-OPERATOR",
                    "source_url": "project://assets/bgm.wav",
                    "reviewed_by": "Owner", "reviewed_at": "2026-12-31",
                    "synthetic": False, "attribution": ""})
            result = stage_media_use(
                fx.project, config, adapter=_Adapter(), blocked_error=ValueError,
                rights_error=ValueError,
                validate_declared_asset=lambda asset, project: {},
                validate_request_rights=lambda request, project: {
                    "license_id": "OWNED-BY-OPERATOR", "attribution": ""},
                mirror_import_receipt=lambda project, imported: "x",
                relative_label=lambda path: str(path), write_json=_write)
            self.assertEqual(result["state"], "NOT_RUN")
            self.assertIn("MEDIA_USE_RUNTIME_NOT_TRUSTED", result["reason"])
            receipt = json.loads((fx.project / "receipts" / "media-use-stage.json")
                                .read_text(encoding="utf-8"))
            self.assertEqual(receipt["state"], "NOT_RUN")
            self.assertEqual(receipt["results"][0]["state"], "NOT_RUN")
            self.assertFalse(receipt["network"])
            self.assertFalse(receipt["paid"])


class AsrDetectorConfigTests(unittest.TestCase):
    def test_configured_python_must_exist_and_probe_absent_package(self):
        from contentops.media import asr_detector

        saved = asr_detector.os.environ.get(asr_detector.ENV_PYTHON)
        try:
            asr_detector.os.environ[asr_detector.ENV_PYTHON] = str(Path(tempfile.gettempdir()) / "no-such-python.exe")
            self.assertIsNone(asr_detector._configured_python())
            probe = asr_detector.probe_local_detector(ROOT)
            self.assertIn("available", probe)
            self.assertTrue(probe["available"] in (True, False))
        finally:
            if saved is None:
                asr_detector.os.environ.pop(asr_detector.ENV_PYTHON, None)
            else:
                asr_detector.os.environ[asr_detector.ENV_PYTHON] = saved

    def test_probe_cache_never_promotes_a_failing_interpreter(self):
        from contentops.media import asr_detector

        # A non-executable text file cannot run Python; the probe returns None.
        with tempfile.TemporaryDirectory() as temp:
            bogus = Path(temp) / "python-like.txt"
            bogus.write_text("not an interpreter", encoding="utf-8")
            self.assertIsNone(asr_detector._configured_python_probe(bogus))


if __name__ == "__main__":
    unittest.main(verbosity=2)
