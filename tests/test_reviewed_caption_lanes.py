"""Black-box regression for authored bilingual cue propagation; no synthesis or platform IO."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib, json, unittest, wave
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import video_deliver
from contentops.workflow.m5_pronunciation import text_digest
from contentops.workflow import m5_subtitles_stage as subtitles


class CaptionLanes(unittest.TestCase):
    @staticmethod
    def stamp(seconds):
        ms = round(seconds * 1000)
        return f"00:00:{ms // 1000:02d},{ms % 1000:03d}"

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name)
        self.script = {"lines": [{"id": "r", "caption_zh": "B 三分", "caption_en": "B: 3",
                                  "caption": "B 三分 / B: 3", "narration": "B得到三分。"}]}
        self.narration = {"duration_s": 2, "lines": [{"line_id": "r", "start": .20,
                                                      "duration": 1.7, "end": 1.9}]}

    def run_stage(self):
        def write(path, value):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return subtitles.stage_subtitles(self.project, self.script, self.narration,
                                         format_time=self.stamp, blocked_error=ValueError, write_json=write)

    def materialize(self):
        audio = self.project / "assets/voice/narration.wav"
        audio.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(audio), "wb") as wav:
            wav.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            wav.writeframes(bytes(32000))
        self.narration.update(schema="contentops.m5-narration/v1", audio="assets/voice/narration.wav",
                              sha256=hashlib.sha256(audio.read_bytes()).hexdigest(),
                              text_sha256=text_digest(self.script))
        for name, val in [("script/script.json", self.script), ("receipts/narration.json", self.narration)]:
            target = self.project / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(val), encoding="utf-8")
        self.run_stage()
        return video_deliver._caption_package_reference(self.project)

    def test_delivery_context_binds_all_tracks_without_local_paths(self):
        ref = self.materialize()
        self.assertEqual(set(ref["tracks"]), {"zh", "en", "default"})
        self.assertEqual(ref["tracks"]["en"]["path"], "project://assets/captions/en.srt")
        video_deliver._verify_package_captions(self.project, {"caption_source": ref})
        (self.project / "assets/captions/en.srt").write_text("stale", encoding="utf-8")
        with self.assertRaisesRegex(video_deliver.DeliverySelectionError, "STALE_VIDEO_CAPTION_SOURCE"):
            video_deliver._verify_package_captions(self.project, {"caption_source": ref})

    def test_unilateral_receipt_rehash_cannot_change_authored_text(self):
        self.materialize()
        lane = self.project / "assets/captions/en.srt"
        lane.write_text(lane.read_text(encoding="utf-8").replace("B: 3", "B: 4"), encoding="utf-8")
        meta = self.project / "receipts/subtitles.json"
        data = json.loads(meta.read_text(encoding="utf-8"))
        data["tracks"]["en"]["sha256"] = hashlib.sha256(lane.read_bytes()).hexdigest()
        meta.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(video_deliver.DeliverySelectionError, "STALE_VIDEO_CAPTION_SOURCE"):
            video_deliver._caption_package_reference(self.project)

    def test_commentary_language_exception_requires_a_current_authored_reason(self):
        self.script["lines"][0].update(caption_en=None, caption="B 三分", caption_exception="Chinese-only literal")
        ref = self.materialize()
        self.assertNotIn("en", ref["tracks"])
        meta = self.project / "receipts/subtitles.json"
        data = json.loads(meta.read_text(encoding="utf-8"))
        self.assertEqual(data["exceptions"], [{"cue_id": "r", "reason": "Chinese-only literal"}])
        data["exceptions"] = []
        meta.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(video_deliver.DeliverySelectionError):
            video_deliver._caption_package_reference(self.project)

    def test_narration_and_physical_clock_are_current(self):
        self.materialize()
        n = self.project / "receipts/narration.json"
        copy = json.loads(n.read_text(encoding="utf-8"))
        for field, value in [("audio", "assets/voice/other.wav"), ("text_sha256", "0"*64), ("duration_s", 2.1)]:
            with self.subTest(field=field):
                n.write_text(json.dumps({**copy, field: value}), encoding="utf-8")
                with self.assertRaises(video_deliver.DeliverySelectionError):
                    video_deliver._caption_package_reference(self.project)

    def test_bilingual_cues_cannot_silently_rebind_by_position(self):
        del self.narration["lines"][0]["line_id"]
        with self.assertRaisesRegex(ValueError, "TIMING_IDS_REQUIRED"):
            self.run_stage()

    def test_authored_languages_are_real_files_on_the_measured_clock(self):
        receipt = self.run_stage()
        for lane, caption in [("default", "B 三分 / B: 3"), ("zh", "B 三分"), ("en", "B: 3")]:
            path = self.project / "assets" / "captions" / f"{lane}.srt"
            self.assertEqual(path.read_text(encoding="utf-8"), f"1\n00:00:00,200 --> 00:00:01,900\n{caption}\n")
            self.assertEqual(receipt["tracks"][lane]["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())

    def test_english_declaration_cannot_disappear_silently(self):
        self.script["lines"][0].pop("caption_zh")
        with self.assertRaisesRegex(ValueError, "BILINGUAL_CAPTION_REQUIRED"):
            self.run_stage()
        self.assertFalse((self.project / "assets/captions/default.srt").exists())

    def test_legacy_chinese_only_still_works(self):
        self.script["lines"][0] = {"id": "r", "caption": "只用中文。"}
        self.assertNotIn("tracks", self.run_stage())
        self.assertFalse((self.project / "assets/captions/en.srt").exists())


if __name__ == "__main__":
    unittest.main()
