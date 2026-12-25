"""FI duration planning and measured QC; no rendering or publishing."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
import qc_video
from contentops.routing.account_profile import load_profile
from contentops.script.draft import _duration_targets, ScriptBlocked


class DurationTests(unittest.TestCase):
    def test_profile_and_explicit_target(self):
        fi = load_profile(ROOT, "x-superplay-future-intelligence")
        other = load_profile(ROOT, "x-superplay-1024")
        self.assertEqual(fi.target_duration_s, (30, 300))
        self.assertEqual(fi.manual_recording, "FORBIDDEN")
        self.assertEqual(_duration_targets(fi), (30, 300, 90))
        for seconds in (30, 60, 150, 300):
            self.assertEqual(_duration_targets(fi, seconds), (30, 300, seconds))
        for seconds in (29, 301, float("nan")):
            with self.assertRaises(ScriptBlocked):
                _duration_targets(fi, seconds)
        self.assertEqual(_duration_targets(other), (45, 60, 45))
        with self.assertRaises(ScriptBlocked):
            _duration_targets(other, 150)

    def test_measured_qc(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "project.yaml").write_text("account_slug: x-superplay-future-intelligence\n", encoding="utf-8")
            for seconds in (30, 60, 150, 300):
                self.assertEqual(qc_video.duration_check(p, seconds)["severity"], "PASS")
            self.assertEqual(qc_video.duration_check(p, 300.001)["severity"], "FAIL")
            self.assertEqual(qc_video.duration_check(p, 15)["severity"], "FAIL")
            (p / "project.yaml").write_text("account_slug: x-superplay-1024\n", encoding="utf-8")
            for seconds in (44.999, 61, 80, 119, float("nan")):
                self.assertEqual(qc_video.duration_check(p, seconds)["severity"], "FAIL")
            for seconds in (45, 52, 60):
                self.assertEqual(qc_video.duration_check(p, seconds)["severity"], "PASS")
            (p/"project.yaml").write_text("account_slug: x-superplay-1024\naccount_slug: x-superplay-future-intelligence\n")
            self.assertEqual(qc_video.duration_check(p, 50)["severity"], "FAIL")
            (p/"project.yaml").write_text("id: historical\n")
            self.assertEqual(qc_video.duration_check(p, 20)["severity"], "WARN")



class VisualQualityTests(unittest.TestCase):
    """Source role classification and actual *silent* visual diagnostics, never publishable works."""
    def test_verified_recording_floor_cannot_be_satisfied_by_screenshot_or_stock(self):
        from contentops.accounts import load_named_account
        profile = load_named_account(ROOT,"x-superplay-1024")
        rows = [{"shot_id":"rec", "dna_role":"screen_recording_evidence","motion_mode":"SOURCE",
                 "audio_mode":"dub","video":"capture", "source_window":{"kind":"VIDEO"},"visual_role":"proof"},
                {"shot_id":"anim","dna_role":"vector_animation","motion_mode":"ANIMATE","video":"animation",
                 "source_window":{"kind":"VIDEO"},"visual_role":"explain","generated":True},
                {"shot_id":"card","dna_role":"comparison_card","image":"card","visual_role":"explain"}]
        measured = {"intervals":[{"shot_id":"rec","start":0,"end":35,"kind":"real_recording","real":True},
                                  {"shot_id":"anim","start":35,"end":47.5,"kind":"generated_video","real":False},
                                  {"shot_id":"card","start":47.5,"end":50,"kind":"diagram","real":False}],
                    "reviewed_recording_shots":["rec"]}
        board={"ab_roll_policy":"CURRENT_EXPLICIT","shots":rows}
        real={c["id"]:c for c in qc_video.account_composition_checks(Path('.'),board,measured,50,profile=profile)}
        self.assertTrue(real["account_dna_roles"]["ok"]); self.assertTrue(real["account_verified_recording_duration"]["ok"])
        self.assertTrue(real["account_composition_mix"]["ok"])
        measured["reviewed_recording_shots"]=[]
        measured["intervals"][0]["kind"]="real_screenshot"
        false={c["id"]:c for c in qc_video.account_composition_checks(Path('.'),board,measured,50,profile=profile)}
        self.assertFalse(false["account_verified_recording_duration"]["ok"])
        self.assertFalse(false["account_dna_roles"]["ok"])
        # A declared label cannot magically supply proof or composition time.
        self.assertEqual(false["account_verified_recording_duration"]["measured_seconds"],0)

    def test_actual_static_picture_hold_uses_account_limit_not_generic_stall(self):
        import shutil
        from process_utils import hidden_run
        from contentops.accounts import load_named_account
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("actual silent visual diagnostic needs FFmpeg")
        profile=load_named_account(ROOT,"x-superplay-1024")
        with tempfile.TemporaryDirectory() as temp:
            for duration,expected in ((4,True),(12,False)):
                film=Path(temp)/f"hold-{duration}.mp4"
                proc=hidden_run(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i",f"color=c=blue:s=320x180:r=10:d={duration}",
                                 "-an","-c:v","libx264","-threads","1",str(film)],timeout=30)
                self.assertEqual(proc.returncode,0)
                result=qc_video.account_static_hold(film,profile=profile,picture_s=duration)
                self.assertEqual(result["ok"],expected,result)
                self.assertGreaterEqual(result["sampled_frames"],2)
                # The actual no-audio file cannot satisfy final audible track gate.
                self.assertFalse(qc_video.audio_is_not_silence(film)["ok"])

if __name__ == "__main__":
    unittest.main()
