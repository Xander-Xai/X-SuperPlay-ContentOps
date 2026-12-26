"""Shared media facts and evidence reuse, runnable without pytest."""

import hashlib
import os
import shutil
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import m5_production
import process_utils
from contentops.evidence import text_matching
from contentops.evidence.claim_ledger import CLAIM_SCHEMA, ClaimLedger
from contentops.evidence.source_artifact import build_artifacts
from contentops.media.probe import HashCache, display_geometry, probe_media, sha256_file
from contentops.workflow.m5_transaction import production


class MediaProbeCacheTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.audio = self.root / "voice.wav"
        with wave.open(str(self.audio), "wb") as writer:
            writer.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            writer.writeframes(bytes(12000))

    def test_hash_cache_reuses_reads_and_invalidates(self):
        path = self.root / "media.bin"
        path.write_bytes(b"abc")
        cache = HashCache()
        original = Path.open
        reads = []

        def counted_open(target, *args, **kwargs):
            if target == path and args == ("rb",):
                reads.append(target)
            return original(target, *args, **kwargs)

        with patch.object(Path, "open", counted_open):
            self.assertEqual(sha256_file(path, cache), hashlib.sha256(b"abc").hexdigest())
            self.assertEqual(sha256_file(path, cache), hashlib.sha256(b"abc").hexdigest())
            self.assertEqual(len(reads), 1)
            old = path.stat()
            path.write_bytes(b"abcd")
            os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns))
            self.assertEqual(sha256_file(path, cache), hashlib.sha256(b"abcd").hexdigest())
            path.write_bytes(b"abce")
            os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns + 2_000_000_000))
            self.assertEqual(sha256_file(path, cache), hashlib.sha256(b"abce").hexdigest())
            self.assertEqual(len(reads), 3)

    def test_persistence_round_trip_and_invalid_json(self):
        path = self.root / "media.bin"
        path.write_bytes(b"abc")
        location = self.root / "work" / "hash-cache.json"
        cache = HashCache(location)
        expected = sha256_file(path, cache)
        cache.save()
        restored = HashCache(location)
        with patch.object(Path, "open", side_effect=AssertionError("unexpected byte read")):
            self.assertEqual(sha256_file(path, restored), expected)
        location.write_text("{truncated", encoding="utf-8")
        self.assertEqual(sha256_file(path, HashCache(location)), expected)

    def test_ffprobe_launches_once_for_ten_reads_and_reprobes_on_change(self):
        with patch.object(process_utils, "hidden_run",
                          wraps=process_utils.hidden_run) as run:
            for _ in range(10):
                facts = probe_media(self.audio)
                self.assertEqual(facts.streams[0]["codec_name"], "pcm_s16le")
                self.assertAlmostEqual(float(facts.format["duration"]), 0.375, places=6)
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0][:-1], [
                "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json",
            ])
            stat = self.audio.stat()
            os.utime(self.audio, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))
            probe_media(self.audio)
            self.assertEqual(run.call_count, 2)

    def test_display_geometry_preserves_exact_ratio_and_refuses_conflicts(self):
        base = {"width": 1920, "height": 1080}
        self.assertEqual(display_geometry(base), (1920, 1080, "16:9"))
        self.assertEqual(display_geometry({**base, "side_data_list": [{"rotation": 90}]}),
                         (1080, 1920, "9:16"))
        self.assertEqual(display_geometry({**base, "tags": {"rotate": "270"}}),
                         (1080, 1920, "9:16"))
        self.assertEqual(display_geometry({"width": 720, "height": 480,
                                           "sample_aspect_ratio": "8:9"}),
                         (640, 480, "4:3"))
        self.assertEqual(display_geometry({"width": 720, "height": 480,
                                           "sample_aspect_ratio": "8:9",
                                           "side_data_list": [{"rotation": -90}],
                                           "tags": {"rotate": "270"}}),
                         (480, 640, "3:4"))
        for bad in ({"height": 1080}, {**base, "width": 0},
                    {**base, "width": "N/A"}, {**base, "sample_aspect_ratio": "0:1"},
                    {**base, "tags": {"rotate": "45"}},
                    {**base, "tags": {"rotate": "90"},
                     "side_data_list": [{"rotation": 0}]},
                    {**base, "side_data_list": [{"rotation": 90}, {"rotation": 270}]}):
            with self.subTest(stream=bad), self.assertRaises(ValueError):
                display_geometry(bad)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                         "ffmpeg/ffprobe unavailable")
    def test_display_geometry_reads_real_ffmpeg_rotation_metadata(self):
        rotated = self.root / "rotated.mp4"
        result = process_utils.hidden_run([
            "ffmpeg", "-nostdin", "-v", "error", "-y",
            "-display_rotation:v:0", "90",
            "-f", "lavfi", "-i", "color=c=black:s=320x180:r=10:d=0.5",
            "-c:v", "libx264", "-threads", "1", "-pix_fmt", "yuv420p",
            str(rotated),
        ], timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        facts = probe_media(rotated)
        video = next(s for s in facts.streams if s.get("codec_type") == "video")
        self.assertEqual(display_geometry(video), (180, 320, "9:16"))

    def test_narration_reads_pcm_header_without_launching_ffprobe(self):
        facts = probe_media(self.audio)
        stat = self.audio.stat()
        os.utime(self.audio, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))
        with (patch.object(process_utils, "hidden_run") as run,
              patch.object(m5_production, "hidden_run") as facade_run):
            self.assertAlmostEqual(m5_production._duration(self.audio),
                                   float(facts.format["duration"]), places=6)
            self.assertEqual(m5_production._audio_sample_rate(self.audio),
                             int(facts.streams[0]["sample_rate"]))
            run.assert_not_called()
            facade_run.assert_not_called()

    def test_claim_verdicts_keep_order_and_normalize_each_document_once(self):
        document = "# Evidence\n\n- **Verified source** exists.\n"
        source = self.root / "evidence.md"
        source.write_text(document, encoding="utf-8", newline="\n")
        refs = [{"id": key, "type": "repo_doc", "title": key,
                 "path": source.name, "permission": permission}
                for key, permission in (("evidence", "OWNED"), ("blocked", "NONE"))]
        artifacts = build_artifacts(refs, repo_root=self.root)
        ledger = ClaimLedger.from_payload({"schema": CLAIM_SCHEMA, "claims": [
            {"id": key, "text": key, "artifacts": [artifact], "quotes": [quote]}
            for key, artifact, quote in (
                ("good", "evidence", "Verified source exists."),
                ("alsoGood", "evidence", "Evidence Verified source"),
                ("missing", "evidence", "A missing quote"),
                ("denied", "blocked", "Verified source exists."),
            )
        ]})
        no_quote = ("missing: no quote occurs in any cited text artifact; "
                    "a claim without a verifiable quote is an assertion, not evidence")
        denied = "denied: artifact blocked has permission NONE and cannot back a claim"
        with patch.object(text_matching, "markdown_quote_key",
                          wraps=text_matching.markdown_quote_key) as normalize:
            self.assertEqual(ledger.verify(artifacts, self.root), [no_quote, denied])
            self.assertEqual(sum(call.args == (document,) for call in normalize.call_args_list), 1)
        source.write_text("Different text", encoding="utf-8")
        self.assertIn("good: artifact evidence bytes changed", ledger.verify(artifacts, self.root))

    def test_transaction_restores_large_file_after_in_place_candidate_write(self):
        video = self.root / "final" / "easel.mp4"
        video.parent.mkdir()
        original = b"p" * (2 ** 20 + 1)
        candidate = b"c" * len(original)
        video.write_bytes(original)
        with self.assertRaisesRegex(RuntimeError, "abort candidate"):
            with production(self.root, slugs=["easel"]):
                video.write_bytes(candidate)
                raise RuntimeError("abort candidate")
        self.assertEqual(video.read_bytes(), original)
        archived = list((self.root / "work" / "video-transactions").glob("*/failed/*/final/easel.mp4"))
        self.assertEqual([path.read_bytes() for path in archived], [candidate])


if __name__ == "__main__":
    unittest.main(verbosity=2)
