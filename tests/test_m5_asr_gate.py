"""The ASR gate in M5: evidence, or a block — never a silent pass.

Three outcomes are pinned because they are easy to conflate:

* clean transcript      -> review proceeds, nothing is approved;
* detected problem      -> review proceeds *with the finding on the record*,
                           because deciding what a misread word means is a human
                           judgement, not a detector's;
* no transcript at all  -> an account-bound project stops before compose.

The last one is the whole reason this gate exists. Before it, a missing ASR
runtime meant "no semantic QC", which looked identical to "semantic QC found
nothing wrong" in every receipt that followed.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for item in (ROOT / "src", ROOT / "scripts"):
    if str(item) not in sys.path:
        sys.path.insert(0, str(item))

import m5_production as m5  # noqa: E402
from contentops.media.asr_siliconflow import AsrTransportError  # noqa: E402


class _Transcript:
    def __init__(self, text, model="XingChenAGI/XingChenASR-V3.2"):
        self.text = text
        self.model = model
        self.capabilities = {"text": True, "timestamps": False, "language": False}


def _raise_missing_key(_path):
    raise AsrTransportError("MISSING_CREDENTIAL", "SILICONFLOW_API_KEY is not set")


SCRIPT = {"lines": [{"id": "l1", "narration": "这一集我们讲清楚混合专家模型的训练成本"}]}


def _project(tmp: str, *, account: str | None) -> Path:
    project = Path(tmp) / "sample"
    (project / "assets" / "voice").mkdir(parents=True)
    (project / "receipts").mkdir(parents=True)
    (project / "assets" / "voice" / "narration.wav").write_bytes(b"RIFF" + b"\0" * 4096)
    lines = ["id: sample"]
    if account:
        lines.append(f"account_slug: {account}")
    (project / "project.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return project


def _config(account: str | None) -> dict:
    return {"account_slug": account} if account else {}


class MissingEvidenceTests(unittest.TestCase):
    def test_account_project_is_blocked_and_receipt_still_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp, account="x-superplay-future-intelligence")
            with self.assertRaises(m5.M5Blocked) as ctx:
                m5.stage_asr_backcheck(project, _config("x-superplay-future-intelligence"),
                                       SCRIPT, {"audio": "assets/voice/narration.wav"},
                                       transcriber=_raise_missing_key)
            self.assertIn("manual listening", str(ctx.exception))
            receipt = json.loads((project / "receipts" / "asr-backcheck.json")
                                 .read_text(encoding="utf-8"))
        self.assertEqual(receipt["status"], "SKIPPED")
        self.assertTrue(receipt["blocks_human_review"])
        self.assertFalse(receipt["production_ready"])

    def test_default_uses_manual_path_without_provider(self):
        from unittest.mock import patch
        from contentops.media import asr_siliconflow as sf
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp, account=None)
            with patch.object(sf, "transcribe") as online:
                receipt = m5.stage_asr_backcheck(project, _config(None), SCRIPT,
                                                  {"audio": "assets/voice/narration.wav"})
            online.assert_not_called()
        self.assertEqual(receipt["status"], "SKIPPED")
        self.assertFalse(receipt["network_called"])
        self.assertTrue(receipt["manual_listening_required"])

    def test_unbound_project_records_skip_without_blocking(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp, account=None)
            receipt = m5.stage_asr_backcheck(
                project, _config(None), SCRIPT,
                {"audio": "assets/voice/narration.wav"},
                transcriber=_raise_missing_key)
        self.assertEqual(receipt["status"], "SKIPPED")
        self.assertFalse(receipt["account_bound"])
        self.assertFalse(receipt["blocks_human_review"])


class EvidenceTests(unittest.TestCase):
    def test_clean_transcript_proceeds_without_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp, account="acct")
            receipt = m5.stage_asr_backcheck(
                project, _config("acct"), SCRIPT,
                {"audio": "assets/voice/narration.wav"},
                transcriber=lambda _: _Transcript("这一集我们讲清楚混合专家模型的训练成本"))
        self.assertEqual(receipt["status"], "NO_PROBLEM_DETECTED")
        self.assertFalse(receipt["blocks_human_review"])
        self.assertFalse(receipt["production_ready"])
        self.assertFalse(receipt["publish_authorized"])
        self.assertEqual(receipt["role"], "DETECTOR_ONLY")

    def test_detected_problem_reaches_review_rather_than_blocking(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp, account="acct")
            receipt = m5.stage_asr_backcheck(
                project, _config("acct"), SCRIPT,
                {"audio": "assets/voice/narration.wav"},
                transcriber=lambda _: _Transcript("完全听不清的一段东西"))
        self.assertEqual(receipt["status"], "DETECTED_PROBLEM")
        self.assertFalse(receipt["blocks_human_review"])
        self.assertTrue(receipt["issues"])

    def test_receipt_uses_logical_paths_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp, account="acct")
            receipt = m5.stage_asr_backcheck(
                project, _config("acct"), SCRIPT,
                {"audio": "assets/voice/narration.wav"},
                transcriber=lambda _: _Transcript("这一集我们讲清楚混合专家模型的训练成本"))
            payload = json.dumps(receipt, ensure_ascii=False)
        self.assertEqual(receipt["audio"], "project://assets/voice/narration.wav")
        self.assertNotIn(str(project), payload)
        self.assertNotIn(":\\", payload)

    def test_comparison_target_is_spoken_narration_not_subtitle_text(self):
        """A subtitle-shaped expectation would report a false problem.

        The lexicon rewrites how a token is pronounced, so the gate must compare
        against ``narration``. Here the on-screen text is a different string; a
        transcript that matches the *narration* must come back clean.
        """
        script = {"lines": [{
            "id": "l1",
            "narration": "这一集我们讲清楚混合专家模型的训练成本",
            "display_text": "MoE 训练成本",
        }]}
        with tempfile.TemporaryDirectory() as tmp:
            project = _project(tmp, account="acct")
            receipt = m5.stage_asr_backcheck(
                project, _config("acct"), script,
                {"audio": "assets/voice/narration.wav"},
                transcriber=lambda _: _Transcript("这一集我们讲清楚混合专家模型的训练成本"))
        self.assertEqual(receipt["status"], "NO_PROBLEM_DETECTED")



class OfflineWhisperContractTests(unittest.TestCase):
    """Metadata/process-injection tests. No real audio or model is generated or opened."""
    def setUp(self):
        import hashlib
        from datetime import datetime, timezone
        from unittest.mock import patch
        from contentops.media import asr_local as local
        self.local, self.patch = local, patch
        self.real_wave_info = local._wave_info
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.project = self.root / "project"
        for directory in (self.project / "assets/voice", self.project / "receipts", self.root / ".runtime/local-asr/bin"):
            directory.mkdir(parents=True)
        self.script = {"lines": [{"id":"one", "narration":"先检查这一行"}, {"id":"two", "narration":"再运行命令"}]}
        self.lines = [{"line_id":"one", "start":0, "duration":1}, {"line_id":"two", "start":1, "duration":1}]
        self.account = "x-superplay-future-intelligence"
        self.original = self.project / local.INPUT
        self.original.write_bytes(b"fixture-not-audio")
        self.track = self.project / local.NARRATION
        self.track.write_bytes(self.original.read_bytes())
        stamp = datetime.now(timezone.utc).isoformat()
        self.narration = {"voice_provider":"existing", "sha256":local.sha(self.original),
                          "text_sha256":local.text_digest(self.script), "lines":self.lines, "duration_s":2.0}
        self.reviewed = {**self.narration, "local_asr_authorization": {
            "scope":local.SCOPE, "account_slug":self.account, "language":"zh", "track_role":"DUB_NARRATION",
            "source_type":"OWNER_ORIGINAL_NARRATION", "rights_basis":"TEST ONLY; no real voice rights claimed",
            "local_analysis":True, "work_use":True, "reviewer":"TEST_ONLY", "reviewed_at":stamp,
            "audio_sha256":self.narration["sha256"], "text_sha256":self.narration["text_sha256"],
            "timings_sha256":local.digest(self.lines)}}
        self.write(self.project / local.INPUT_RECEIPT, self.reviewed)
        self.write(self.project / local.NARRATION_RECEIPT, self.narration)
        home = self.root / ".runtime/local-asr"
        import os
        name = "whisper-cli.exe" if os.name == "nt" else "whisper-cli"
        self.binary = home / "bin" / name
        self.binary.write_bytes(b"fixture-not-executable")
        self.model = home / local.MODEL_NAME
        self.model.write_bytes(b"fixture-not-a-model")
        self.ffmpeg = self.root / "ffmpeg-fixture"
        self.ffmpeg.write_bytes(b"fixture-not-ffmpeg")
        self.meta = {"schema":local.SCHEMA, "version":local.VERSION, "source_revision":local.SOURCE_REVISION,
            "license":"MIT", "offline_only":True, "reviewed_by":"TEST_ONLY", "reviewed_at":stamp,
            "model_sha256":local.sha(self.model), "bin_sha256":{name:local.sha(self.binary)},
            "ffmpeg_sha256":local.sha(self.ffmpeg)}
        self.write(self.root / local.MANIFEST, self.meta)
        for patcher in (patch.object(local,"MODEL_SHA256",local.sha(self.model)),
                        patch.object(local.shutil,"which",return_value=str(self.ffmpeg)),
                        patch.object(local,"_wave_info",return_value={"duration_s":2.0, "frames":32000})):
            patcher.start(); self.addCleanup(patcher.stop)

    @staticmethod
    def write(path, item):
        path.write_text(json.dumps(item, ensure_ascii=False), encoding="utf-8")

    def output(self):
        return {"model":{"type":"small","multilingual":True},
                "params":{"model":str(self.model),"language":"zh","translate":False}, "result":{"language":"zh"},
                "transcription":[{"offsets":{"from":0,"to":1000},"text":"先检查这一行"},
                                 {"offsets":{"from":1000,"to":2000},"text":"再运行命令"}]}

    def test_runtime_inventory_source_and_consent_fail_closed(self):
        local = self.local
        current = local.require_preflight(self.project,self.root,self.script,self.account,"existing",self.original,self.project/local.INPUT_RECEIPT)
        self.assertEqual(current["source"]["audio_sha256"],self.narration["sha256"])
        with self.assertRaisesRegex(ValueError,"EXISTING_NARRATION_REQUIRED"):
            local.require_preflight(self.project,self.root,self.script,self.account,"minimax",None,None)
        surprise=self.binary.parent/"unreviewed.dll"; surprise.write_bytes(b"fixture")
        with self.assertRaisesRegex(ValueError,"INVENTORY_CHANGED"): local.load_runtime(self.root)
        surprise.unlink()
        self.model.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"MODEL_CHANGED"): local.load_runtime(self.root)
        self.model.write_bytes(b"fixture-not-a-model")
        self.reviewed["local_asr_authorization"]["track_role"]="NATIVE_A_ROLL"
        self.write(self.project/local.INPUT_RECEIPT,self.reviewed)
        with self.assertRaisesRegex(ValueError,"SOURCE_RIGHTS_REQUIRED"):
            local.source_authority(self.project,self.script,self.account)

    def test_unsigned_material_and_external_authorization_exact_local_evidence(self):
        local=self.local
        template=local.source_review_material(self.project,self.script,self.account,audio=self.original,receipt=self.project/local.INPUT_RECEIPT)
        self.assertFalse(template["local_analysis"]); self.assertFalse(template["work_use"])
        self.assertIsNone(template["reviewer"]); self.assertEqual(template["audio_sha256"],self.narration["sha256"])
        approval=self.reviewed["local_asr_authorization"]
        approval["source_type"]="AUTHORIZED_NARRATOR"
        self.write(self.project/local.INPUT_RECEIPT,self.reviewed)
        with self.assertRaisesRegex(ValueError,"NARRATOR_RIGHTS_EVIDENCE_REQUIRED"):
            local.source_authority(self.project,self.script,self.account)
        evidence=self.project/"receipts/permission-fixture.txt"; evidence.write_text("synthetic test permission, not an actual licence")
        approval.update(rights_evidence="project://receipts/permission-fixture.txt",rights_evidence_sha256=local.sha(evidence))
        self.write(self.project/local.INPUT_RECEIPT,self.reviewed)
        self.assertEqual(local.source_authority(self.project,self.script,self.account)["rights_evidence_sha256"],local.sha(evidence))
        evidence.write_text("changed synthetic test")
        with self.assertRaisesRegex(ValueError,"NARRATOR_RIGHTS_EVIDENCE_CHANGED"):
            local.source_authority(self.project,self.script,self.account)

    def test_pinned_json_no_translation_no_missing_timing(self):
        import copy
        local=self.local; valid=self.output()
        text,segments=local.parse_output(valid,language="zh",duration_s=2,model=self.model)
        self.assertIn("这一行",text); self.assertEqual(len(segments),2)
        mutations=[lambda x:x["params"].update(translate=True),lambda x:x["result"].update(language="en"),
                   lambda x:x["model"].update(multilingual=False),lambda x:x["transcription"][0].pop("offsets"),
                   lambda x:x["transcription"][1]["offsets"].update({'from':900}),
                   lambda x:x["transcription"][1]["offsets"].update({'to':4000}),
                   lambda x:x.update(transcription=[])]
        for mutate in mutations:
            bad=copy.deepcopy(valid); mutate(bad)
            with self.subTest(bad=mutate), self.assertRaises(ValueError):
                local.parse_output(bad,language="zh",duration_s=2,model=self.model)

    def test_independent_cue_windows_and_order_not_phonemes(self):
        from contentops.media.asr_backcheck import compare_cue_windows, ordered_token_similarity
        _,segments=self.local.parse_output(self.output(),language="zh",duration_s=2,model=self.model)
        self.assertEqual([x["status"] for x in compare_cue_windows(self.script,self.lines,segments)], ["TEXT_TIMING_PLAUSIBLE"]*2)
        swapped=[{**segments[0],"text":segments[1]["text"]},{**segments[1],"text":segments[0]["text"]}]
        self.assertTrue(all(x["status"]=="POSSIBLE_CUE_WORD_OR_ORDER_MISMATCH" for x in compare_cue_windows(self.script,self.lines,swapped)))
        self.assertLess(ordered_token_similarity("先检查这一行 再运行命令","再运行命令 先检查这一行"),.85)
        cross=[{"start_ms":0,"end_ms":2000,"text":"先检查这一行再运行命令"}]
        self.assertTrue(all(x["status"]=="AMBIGUOUS_CROSS_CUE" for x in compare_cue_windows(self.script,self.lines,cross)))
        # Same characters still cannot distinguish háng from xíng.
        self.assertEqual(ordered_token_similarity("这一行","这一行"),1.0)

    def test_mock_process_never_sees_script_or_passes_real_receipt(self):
        from types import SimpleNamespace
        local=self.local; calls=[]
        def run(args, **kwargs):
            calls.append(args)
            self.assertNotIn("先检查这一行", " ".join(args))
            self.assertNotIn("--prompt",args); self.assertNotIn("--translate",args)
            self.assertNotIn("SILICONFLOW_API_KEY",kwargs["env"])
            if "--version" in args:
                return SimpleNamespace(returncode=0,stdout=f"whisper.cpp version: {local.VERSION}\n")
            if str(self.ffmpeg)==args[0]:
                # Not audio; mocked waveform inspector tests orchestration only.
                Path(args[-1]).write_bytes(b"normalization-fixture-not-audio")
            else:
                self.write(Path(args[args.index("-of")+1]+".json"),self.output())
            return SimpleNamespace(returncode=0,stdout="")
        result=local.transcribe(self.project,self.root,self.script,self.account,narration_audio=self.track,narration=self.narration,run=run)
        self.assertEqual(result.evidence["execution"],"TEST_ONLY")
        self.assertEqual(len(calls),3)
        self.assertFalse(result.capabilities["phoneme_detection"])
        self.assertFalse(list((self.project/"work/local-asr").iterdir()))
        with self.patch.object(local,"transcribe",return_value=result):
            with self.assertRaises(m5.M5Blocked):
                m5.stage_asr_backcheck(self.project,{"account_slug":self.account},self.script,
                    {**self.narration,"audio":local.NARRATION})
        detector=json.loads((self.project/local.BACKCHECK_RECEIPT).read_text(encoding="utf-8"))
        self.assertEqual(detector["status"],"SKIPPED")
        with self.assertRaisesRegex(ValueError,"CURRENT_LOCAL_ASR_REQUIRED"):
            local.current_authority(self.project,self.script,self.account)
        original=self.track.read_bytes()
        self.track.write_bytes(b"different fixture")
        with self.assertRaisesRegex(ValueError,"NARRATION_CHANGED"):
            local.transcribe(self.project,self.root,self.script,self.account,narration_audio=self.track,narration=self.narration,run=run)
        self.track.write_bytes(original)

    def test_actual_missing_or_invalid_input_cannot_be_used(self):
        # Bypass the mock header inspector only to prove that a non-audio
        # fixture cannot pass its real parser. No audio is created.
        with self.assertRaisesRegex(ValueError,"AUDIO_FORMAT_UNSUPPORTED"):
            self.real_wave_info(self.original)
        self.original.unlink()
        with self.assertRaisesRegex(ValueError,"INPUT_MISSING_OR_UNSAFE"):
            self.local.source_authority(self.project,self.script,self.account)

    def test_current_authority_rejects_mixed_execution_and_invalid_cue_structure(self):
        import copy
        local=self.local; source=local.source_authority(self.project,self.script,self.account)
        runtime=local.load_runtime(self.root).authority
        fake="a"*64  # synthetic hash fields are not actual evidence
        evidence={"execution":"LOCAL_DETECTOR_EXECUTED","network_called":False,"duration_s":2.0,
                  "source":source,"runtime":runtime,**{key:fake for key in ("normalized_sha256","output_sha256","transcript_sha256","segments_sha256")}}
        findings=[{"line_id":row["line_id"],"start_ms":int(row["start"]*1000),"end_ms":int((row["start"]+row["duration"])*1000),
                   "status":"TEXT_TIMING_PLAUSIBLE","coverage":1.,"ordered_similarity":1.} for row in self.lines]
        base={"schema":"contentops.asr-backcheck/v1","provider":"whisper.cpp-local","model":local.MODEL_NAME,
              "role":"DETECTOR_ONLY","audio":"project://"+local.NARRATION,"audio_bytes":self.track.stat().st_size,
              "audio_sha256":source["audio_sha256"],"expected_sha256":source["expected_sha256"],
              "narration_receipt_sha256":local.sha(self.project/local.NARRATION_RECEIPT),"coverage":1.,"issues":[],
              "network_called":False,"blocks_human_review":False,"account_bound":True,
              "can_approve_quality":False,"manual_listening_required":True,"production_ready":False,"publish_authorized":False,
              "detector_execution":"LOCAL_DETECTOR_EXECUTED","status":"NO_PROBLEM_DETECTED","cue_findings":findings,
              "capabilities":{"text":True,"timestamps":True,"language":True,"phoneme_detection":False,"voice_quality":False},
              "local_detector":evidence}
        # Pure predicate positive fixture; no obtained detector evidence or real work is claimed.
        self.write(self.project/local.BACKCHECK_RECEIPT,base)
        self.assertEqual(local.current_authority(self.project,self.script,self.account)["state"],"CURRENT")
        mutations=[lambda x:x.update(schema="fake"),lambda x:x.update(detector_execution="TEST_ONLY"),lambda x:x.update(can_approve_quality=True),
                   lambda x:x.update(manual_listening_required=False),lambda x:x["local_detector"].update(network_called=True),
                   lambda x:x["cue_findings"][0].update(line_id="wrong"),lambda x:x["cue_findings"][0].update(start_ms=9),
                   lambda x:x["cue_findings"][0].update(coverage=float('nan')),lambda x:x["cue_findings"][0].update(status="NO_CUE_TRANSCRIPT"),
                   lambda x:x["capabilities"].update(phoneme_detection=True),lambda x:x.update(status="DETECTED_PROBLEM")]
        for mutate in mutations:
            bad=copy.deepcopy(base); mutate(bad); self.write(self.project/local.BACKCHECK_RECEIPT,bad)
            with self.subTest(mutate=mutate),self.assertRaisesRegex(ValueError,"CURRENT_LOCAL_ASR_REQUIRED"):
                local.current_authority(self.project,self.script,self.account)

    def test_named_human_audio_review_requires_current_hash_and_notes(self):
        from contentops.workflow.m5_review_stage import local_audio_review_ready
        gate={"state":"CURRENT","receipt_sha256":"asr","source":{"audio_sha256":"source"},"status":"DETECTED_PROBLEM"}
        context={"source_authority":{"local_asr_gate":gate}}
        review={"reviewer":"TEST ONLY"}
        self.assertFalse(local_audio_review_ready(review,context,"video"))
        review["local_audio_review"]={"method":"HUMAN_LISTENING","decision":"ACCEPTED","reviewer":"TEST ONLY",
            "asr_receipt_sha256":"asr","audio_sha256":"source","video_sha256":"video","notes":"synthetic policy example, not actual listening"}
        self.assertTrue(local_audio_review_ready(review,context,"video"))
        self.assertFalse(local_audio_review_ready(review,context,"new-video"))
        review["local_audio_review"]["notes"]=""
        self.assertFalse(local_audio_review_ready(review,context,"video"))

if __name__ == "__main__":
    unittest.main(verbosity=2)
