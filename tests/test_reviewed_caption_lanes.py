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

    def test_compact_display_and_full_transcripts_are_separate(self):
        self.script["caption_transcript_source"] = "zh_narration"
        self.script["lines"][0]["caption_transcript_en"] = "Document B earns three points."
        self.materialize()
        self.assertIn("B 三分 / B: 3", (self.project/"assets/captions/default.srt").read_text(encoding="utf-8"))
        self.assertIn("B得到三分。", (self.project/"assets/captions/zh.srt").read_text(encoding="utf-8"))
        self.assertIn("Document B earns three points.", (self.project/"assets/captions/en.srt").read_text(encoding="utf-8"))
        del self.script["lines"][0]["caption_transcript_en"]
        with self.assertRaisesRegex(ValueError, "TRANSCRIPT_REQUIRED"):
            self.run_stage()

    def test_shared_measured_clock_rejects_contradictory_end_and_segment(self):
        self.materialize()
        n = self.project/"receipts/narration.json"
        record = json.loads(n.read_text(encoding="utf-8"))
        for patch in [{"end": 33}, {"segment_id": "another"}]:
            with self.subTest(patch=patch):
                n.write_text(json.dumps({**record, "lines": [{**record["lines"][0], **patch}]}), encoding="utf-8")
                with self.assertRaises(video_deliver.DeliverySelectionError):
                    video_deliver._caption_package_reference(self.project)
        n.write_text("[]", encoding="utf-8")
        with self.assertRaises(video_deliver.DeliverySelectionError):
            video_deliver._caption_package_reference(self.project)

    def test_replaced_language_is_archived_but_mismatched_manual_files_are_not_changed(self):
        ref = self.materialize()
        path = self.project/"assets/captions/en.srt"
        old = path.read_bytes()
        self.script["lines"][0].update(caption_en=None, caption="B 三分", caption_exception="Chinese-only literal")
        path.write_text("manual edit", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "SIDECAR_NOT_OWNED"):
            self.run_stage()
        self.assertEqual(path.read_text(encoding="utf-8"), "manual edit")
        path.write_bytes(old)
        self.run_stage()
        self.assertFalse(path.exists())
        self.assertEqual((self.project/"work/caption-history"/ref["tracks"]["en"]["sha256"]/"en.srt").read_bytes(), old)

    def test_unowned_sidecar_is_not_replaced_on_first_bilingual_render(self):
        path = self.project/"assets/captions/zh.srt"
        path.parent.mkdir(parents=True)
        path.write_text("owner's handwritten track", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "SIDECAR_NOT_OWNED"):
            self.run_stage()
        self.assertEqual(path.read_text(encoding="utf-8"), "owner's handwritten track")

    def test_film_identity_requires_current_sidecar_edition_even_if_video_bytes_are_unchanged(self):
        from contentops.workflow.m5_transaction import final_identity, check_final
        self.materialize()
        story = self.project/"script/storyboard.json"
        story.write_text("{}", encoding="utf-8")
        final = self.project/"final/review.mp4"
        final.parent.mkdir()
        final.write_bytes(b"test-only body; not media evidence")
        sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        compose = {"compose_attempt": {"promotion":"PROMOTED", "upstream_output_state":"CURRENT_ATTEMPT_FILE",
                                       "returncode":0, "run_id":"a"*32, "output_sha256":sha(final),
                                       "storyboard_sha256":sha(story)}}
        identity = final_identity(self.project, "review", compose)
        target = "project://final/review.mp4"
        self.assertTrue(check_final(self.project, identity, target))
        self.assertFalse(check_final(self.project, {k:v for k,v in identity.items() if k != "authored_caption_edition"}, target))
        self.script["lines"][0].update(caption_en="B scores 3", caption="B 三分 / B scores 3")
        (self.project/"script/script.json").write_text(json.dumps(self.script), encoding="utf-8")
        self.run_stage()
        self.assertFalse(check_final(self.project, identity, target))

    def test_mp4_only_or_bookended_review_cannot_approve_external_master_clock_tracks(self):
        ref = self.materialize()
        package = {"video_selection":{"target":"project://final/review.mp4", "sha256":"1"*64},
                   "caption_source":ref,"state":"READY_FOR_HANDOFF","platforms":[]}
        review = {"decision":"APPROVED","reviewer":"TEST_ONLY","reviewed_at":"2026-01-01T00:00:00Z",
                  "video_target":"project://final/review.mp4","video_sha256":"1"*64}
        for identity in ({}, {"avatar_state":"COMPOSED", "authored_caption_edition":{"clock":"MAIN_PROGRAM_ONLY"}}):
            with self.subTest(identity=identity):
                (self.project/"receipts/human-review.json").write_text(json.dumps({**review,"final_identity":identity}), encoding="utf-8")
                got = video_deliver._apply_review_state(self.project, package.copy())
                self.assertEqual(got["video_review"], "AWAITING_VIDEO_REVIEW")
                self.assertEqual(got["state"], "AWAITING_VIDEO_REVIEW")
                self.assertEqual(got["sidecar_review"], "MAIN_PROGRAM_ONLY_NOT_FINAL_CLOCK" if identity else
                                 "AWAITING_BOUND_VIDEO_AND_CAPTION_REVIEW")

    def test_truncated_pcm_is_not_a_measured_full_clock_even_with_updated_hash(self):
        self.materialize()
        wav = self.project/"assets/voice/narration.wav"
        wav.write_bytes(wav.read_bytes()[:-4000])
        receipt = self.project/"receipts/narration.json"
        nr = json.loads(receipt.read_text(encoding="utf-8"))
        nr["sha256"] = hashlib.sha256(wav.read_bytes()).hexdigest()
        receipt.write_text(json.dumps(nr), encoding="utf-8")
        with self.assertRaises(video_deliver.DeliverySelectionError):
            video_deliver._caption_package_reference(self.project)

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

    def test_integrated_readability_uses_default_lane_not_full_transcript(self):
        self.script["caption_transcript_source"] = "zh_narration"
        line = self.script["lines"][0]
        line.update(caption_zh="甲乙丙丁戊己庚辛壬癸abcdefgh",
                    caption_en="Read the very long explanation",
                    caption_transcript_en="This is a complete and separate transcript.")
        line["caption"] = line["caption_zh"] + " / " + line["caption_en"]
        self.materialize()
        receipt_path = self.project / "receipts/subtitles.json"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        default = self.project / receipt["path"]
        self.assertEqual(receipt["srt_sha256"], hashlib.sha256(default.read_bytes()).hexdigest())
        expected = subtitles.caption_pressure(line["caption"], 1.7)
        self.assertEqual(set(expected["issues"]), {"REVIEW_SINGLE_LINE", "REVIEW_READING_PACE"})
        advice = receipt["readability_advice"]
        self.assertEqual(advice["flagged"], [{"cue": 1, "line_id": "r", **expected}])
        self.assertFalse(advice["visual_verified"])
        self.assertFalse(advice["translation_verified"])
        self.assertIn(line["caption"], default.read_text(encoding="utf-8"))
        self.assertIn(line["caption_transcript_en"],
                      (self.project/"assets/captions/en.srt").read_text(encoding="utf-8"))
        self.assertEqual(set(subtitles.current_authored_tracks(self.project, self.script)),
                         {"default", "zh", "en"})
        receipt["readability_advice"]["flagged"] = []
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "BILINGUAL_CAPTION_RECEIPT_STALE"):
            subtitles.current_authored_tracks(self.project, self.script)

    def test_integrated_readability_does_not_invent_visual_approval_or_split_full_lane(self):
        self.script["caption_transcript_source"] = "zh_narration"
        self.script["lines"][0]["caption_transcript_en"] = "Complete transcript " * 20 + "end."
        self.materialize()
        receipt_path = self.project / "receipts/subtitles.json"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt["readability_advice"]["state"], "NO_ESTIMATED_PRESSURE")
        self.assertFalse(receipt["readability_advice"]["visual_verified"])
        self.assertIn(self.script["lines"][0]["caption_transcript_en"],
                      (self.project/"assets/captions/en.srt").read_text(encoding="utf-8"))
        receipt["srt_sha256"] = "0" * 64
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "BILINGUAL_CAPTION_RECEIPT_STALE"):
            subtitles.current_authored_tracks(self.project, self.script)

    def test_legacy_chinese_only_still_works(self):
        self.script["lines"][0] = {"id": "r", "caption": "只用中文。"}
        self.assertNotIn("tracks", self.run_stage())
        self.assertFalse((self.project / "assets/captions/en.srt").exists())


    def test_only_bare_positional_timing_keeps_the_legacy_five_field_receipt(self):
        text = "十五个真实观察值是如何计算的"
        self.script["lines"][0] = {"id": "r", "caption": text}
        self.narration = {"duration_s": 0.5, "lines": [{"start": 0.0, "duration": 0.5}]}
        legacy = self.run_stage()
        self.assertEqual(legacy, {
            "schema": "contentops.m5-subtitles/v1", "path": "assets/captions/default.srt",
            "cues": 1, "coverage_ratio": 1.0, "audio_duration_s": 0.5,
        })
        receipt_path = self.project / "receipts/subtitles.json"
        self.assertEqual(json.loads(receipt_path.read_text(encoding="utf-8")), legacy)
        srt = self.project / legacy["path"]
        old_bytes = srt.read_bytes()
        # A real imported narration can still have positional timings, but its
        # current receipt identity must not downgrade to the compatibility shape.
        self.narration.update(schema="contentops.m5-narration/v1",
                              audio="assets/voice/narration.wav", sha256="a" * 64)
        result = self.run_stage()
        self.assertEqual(result["srt_sha256"], hashlib.sha256(old_bytes).hexdigest())
        risk = result["readability_advice"]
        self.assertEqual(risk["flagged"][0]["line_id"], "r")
        self.assertIn("REVIEW_READING_PACE", risk["flagged"][0]["issues"])
        self.assertFalse(risk["visual_verified"])
        self.assertEqual(srt.read_bytes(), old_bytes)
        self.assertEqual(json.loads(receipt_path.read_text(encoding="utf-8")), result)
        # A tagged (even schema-less) clock is also the current diagnostic path.
        self.narration = {"duration_s": 0.5, "lines": [{"line_id": "r", "start": 0.0, "duration": 0.5}]}
        self.assertEqual(self.run_stage(), result)

    def test_partial_tagged_clock_does_not_downgrade_or_replace_current_receipt(self):
        self.script["lines"] = [{"id": "a", "caption": "一"}, {"id": "b", "caption": "二"}]
        self.narration = {"duration_s": 2.0, "lines": [
            {"line_id": "a", "start": 0.0, "duration": 1.0},
            {"line_id": "b", "start": 1.0, "duration": 1.0},
        ]}
        current = self.run_stage()
        self.assertIn("srt_sha256", current)
        paths = [self.project/current["path"], self.project/"receipts/subtitles.json"]
        before = [path.read_bytes() for path in paths]
        del self.narration["lines"][1]["line_id"]
        with self.assertRaisesRegex(ValueError, "missing or conflicting ID"):
            self.run_stage()
        self.assertEqual([path.read_bytes() for path in paths], before)


if __name__ == "__main__":
    unittest.main()
