"""Offline regression for mixed authored visual placements and auto motion."""
import hashlib
import base64
import shutil
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from contentops.workflow.m5_motion_stage import stage_motion
from contentops.workflow.m5_storyboard_stage import planned_visual_slots, stage_storyboard
from contentops.media.motion_planner import build_auto_plan
from process_utils import hidden_run

def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()

def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj), encoding="utf-8")

def fixture(project, include_legacy=True):
    account = "x-superplay-future-intelligence"
    dna = json.loads((ROOT / "config/accounts" / (account + ".json")).read_text(encoding="utf-8"))
    lines = [{"id": "L", "asset_id": "source", "narration": "RRF 按名次融合候选。"}]
    visuals = [
        {"shot_id":"S", "segment_id":"L", "asset_id":"source", "visual_role":"demo",
         "motion_mode":"SOURCE", "evidence_need":"direct_observation", "roll":"A_ROLL"},
        {"shot_id":"A", "segment_id":"L", "asset_id":"source", "visual_role":"explain",
         "motion_mode":"ANIMATE", "motion_asset_id":"reviewed", "evidence_need":"explanation",
         "roll":"B_ROLL"},
    ]
    if include_legacy:
        visuals.append({"shot_id":"U","segment_id":"L","asset_id":"source","visual_role":"explain"})
    script = {"lines":lines,"visual_shots":visuals}
    voice = {"duration_s":6.0,"lines":[{"line_id":"L","start":0.25,"duration":5.0}]}
    source = [{"id":"source","type":"DIAGRAM"},{"id":"reviewed","type":"GENERATED_VIDEO"}]
    save(project/"sources/assets.json", {"assets":source})
    save(project/"sources/source-refs.json", {"refs":[]})
    save(project/"script/claims.json", {"claims":[]})
    return account, dna, script, voice, source

def run(project, script, voice, cfg, calls, rerender_shots=None):
    def adapter(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({
            "execution":{"state":"EXECUTED", "reused":False}}))
    from contentops.workflow import motion_backend
    decision = motion_backend.resolve_motion_backend(project, ROOT, config=cfg)
    save(project/"receipts/m5-preflight.json", {
        "schema": "contentops.m5-preflight/v1", "state": "READY",
        "checks": {"motion_backend": decision}})
    return stage_motion(project,cfg,script,require_copy_review=False,narration=voice,
        rerender_shots=rerender_shots,repo_root=ROOT,blocked_error=ValueError,write_json=save,
        payload_sha256=digest,declared_motion_none=lambda *_:False,
        select_motion_backend=lambda shot, default:shot.get("backend",default),
        hidden_run=adapter,python_executable=lambda:sys.executable)

def blocked(fn, expected):
    try:
        fn()
    except ValueError as exc:
        assert expected in str(exc), str(exc)
    else:
        raise AssertionError("expected refusal: " + expected)

def test_auto_and_explicit_do_not_replace_authored_assets():
    with tempfile.TemporaryDirectory() as temp:
        p=Path(temp);account,dna,s,v,a=fixture(p)
        generated=build_auto_plan(backend="huashu-art-motion", project=p,account_id=account,account_dna=dna,script=s,
            narration=v,source_assets={x["id"]:x for x in a})
        slots=planned_visual_slots(s,v,blocked_error=ValueError)
        assert [r["placement_id"] for r in generated["plan"]["shots"]] == ["U"]
        row=generated["plan"]["shots"][0]
        assert (row["start_s"],row["end_s"]) == (slots[-1]["start"],slots[-1]["end"])
        save(p/"motion/spec.json",{"duration_s":slots[-1]["duration_s"]})
        plan=[{"placement_id":"U","asset_id":"legacy","spec":"motion/spec.json"}]
        save(p/"motion/plan.json",{"shots":plan})
        cfg={"motion":{"backend":"remotion","shot_plan":"motion/plan.json"}}
        calls=[]
        assert run(p,s,v,cfg,calls)["shots"] == 1
        assert "--asset-id" in calls[0] and calls[0][calls[0].index("--asset-id")+1]=="legacy"
        receipt=json.loads((p/"receipts/motion-stage.json").read_text(encoding="utf-8"))
        assert receipt["narration_timeline_sha256"] == digest({"slots":slots,"narration_lines":v["lines"],"duration_s":v["duration_s"]})
        for protected,out in (("S","source"),("A","reviewed")):
            save(p/"motion/plan.json",{"shots":plan+[{"placement_id":protected,"asset_id":out,"spec":"motion/spec.json"}]})
            calls.clear()
            blocked(lambda:run(p,s,v,cfg,calls),"MOTION_AUTHORED_PLACEMENT_PROTECTED")
            assert calls==[]
        save(p/"motion/plan.json",{"shots":[{"placement_id":"S","spec":"motion/spec.json"}]})
        blocked(lambda:run(p,s,v,cfg,[]),"MOTION_AUTHORED_PLACEMENT_PROTECTED")
        a[1]["repo_path"]="assets/generated/huashu/legacy-filename.mp4"
        save(p/"sources/assets.json",{"assets":a})
        for collision in ("reviewed", "REVIEWED", "legacy-filename"):
            save(p/"motion/plan.json",{"shots":[{"placement_id":"U","asset_id":collision,"spec":"motion/spec.json"}]})
            blocked(lambda:run(p,s,v,cfg,[]),"MOTION_AUTHORED_PLACEMENT_PROTECTED")
        save(p/"motion/plan.json",{"shots":plan})
        blocked(lambda:run(p,s,v,cfg,[],rerender_shots=("A",)),"unknown motion placement")

def test_already_nominated_do_not_need_motion_plan_and_missing_fails_closed():
    with tempfile.TemporaryDirectory() as temp:
        p=Path(temp);account,dna,s,v,a=fixture(p,False)
        cfg={"account_slug":account,"motion":{"backend":"huashu-art-motion"}}
        calls=[]
        assert run(p,s,v,cfg,calls)["state"]=="NOT_CONFIGURED"
        assert calls==[]
        receipt=json.loads((p/"receipts/motion-stage.json").read_text(encoding="utf-8"))
        assert receipt["reason"]=="authored SOURCE/ANIMATE placements are retained as nominated"
        assert receipt["production_ready"] is False
        save(p/"sources/assets.json",{"assets":a[:1]})
        blocked(lambda:run(p,s,v,cfg,calls),"MOTION_AUTHORED_DERIVATIVE_REQUIRED")
        assert not calls

def test_storyboard_rejects_motion_receipt_covering_authored_slot():
    with tempfile.TemporaryDirectory() as temp:
        p=Path(temp);account,dna,s,v,a=fixture(p,False)
        slots=planned_visual_slots(s,v,blocked_error=ValueError)
        for slot in slots:
            save(p/"receipts/motion-stage.json",{"state":"OK","script_sha256":digest(s),
                "narration_timeline_sha256":digest({"slots":slots,"narration_lines":v["lines"],"duration_s":v["duration_s"]}),
                "shots":[{"placement_id":slot["placement_id"],"asset_id":"lookalike"}]})
            blocked(lambda:stage_storyboard(p,{},s,v,{}, {},repo_root=ROOT,blocked_error=ValueError,
                payload_sha256=digest,relative_label=str,write_json=save,align=lambda *a,**k:[]),
                "MOTION_AUTHORED_PLACEMENT_PROTECTED")
def test_final_board_uses_original_and_reviewed_derivative_identity():
    # Test-only originals and support clip; no real review, publishing or
    # supplier rights are implied by fixture manifest records.
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as temp:
        p=Path(temp);account,dna,s,v,a=fixture(p,False)
        s["visual_shots"][0]["evidence_need"]="explanation"
        s["visual_shots"][0]["visual_role"]="explain"
        still=p/"source.png"
        still.write_bytes(base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMB/6X9F1sAAAAASUVORK5CYII="))
        video=p/"reviewed.mp4"
        ffmpeg=shutil.which("ffmpeg")
        if not ffmpeg or not shutil.which("ffprobe"):
            raise AssertionError("This actual storyboard media regression needs local FFmpeg and FFprobe")
        hidden_run([ffmpeg,"-v","error","-f","lavfi","-i",
            "color=c=white:s=64x64:r=30:d=3.3","-an","-c:v","libx264",
            "-pix_fmt","yuv420p",str(video)],check=True)
        assets={}
        for ident,path,typ,generated in (("source",still,"DIAGRAM",False),
                                        ("reviewed",video,"GENERATED_VIDEO",True)):
            assets[ident]={"id":ident,"repo_path":str(path.relative_to(ROOT)),
                "sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"type":typ,
                "permission":"OWNED","generated":generated}
        result=stage_storyboard(p,{},s,v,{},assets,repo_root=ROOT,blocked_error=ValueError,
                payload_sha256=digest,relative_label=str,write_json=save,align=lambda *a,**k:[])
        shots=result["storyboard"]["shots"]
        assert [(r["shot_id"],r["asset_id"],r["start"],r["end"]) for r in shots] == [
            ("S","source",0.0,2.75),("A","reviewed",2.75,6.0)]
        assert "video" not in shots[0] and shots[1]["video"]==assets["reviewed"]["repo_path"]
        assert hashlib.sha256(still.read_bytes()).hexdigest()==assets["source"]["sha256"]
        # The measured slot is 3.25s (raw narration weight would say 2.5s).
        # A genuine 3.233s movie is within the frozen trim 50ms tolerance.
        # It must still be accepted without stretching or moving the timeline.
        def render_clip(duration):
            hidden_run([ffmpeg,"-v","error","-y","-f","lavfi","-i",
                f"color=c=white:s=64x64:r=30:d={duration}","-an","-c:v","libx264",
                "-pix_fmt","yuv420p",str(video)],check=True)
            assets["reviewed"]["sha256"] = hashlib.sha256(video.read_bytes()).hexdigest()
        def run_board():
            return stage_storyboard(p,{},s,v,{},assets,repo_root=ROOT,
                blocked_error=ValueError,payload_sha256=digest,relative_label=str,
                write_json=save,align=lambda *a,**k:[])
        render_clip(3.21)
        accepted=run_board()["storyboard"]
        assert accepted["pad_mode"] == "trim"
        assert accepted["shots"][1]["duration_s"] == 3.25
        previous=(p/"script/storyboard.json").read_bytes()
        # Genuine three-frame video, not a forged duration field or a PNG.
        render_clip(0.10)
        blocked(run_board,"VISUAL_ANIMATION_TOO_SHORT: shot A requires 3.250s; "
                          "actual 0.100s; gap 3.150s")
        assert (p/"script/storyboard.json").read_bytes() == previous
        # A clip longer than the adapter weight (2.5s) but shorter than the
        # measured slot must also fail early.
        render_clip(3.00)
        blocked(run_board,"VISUAL_ANIMATION_TOO_SHORT: shot A requires 3.250s; "
                          "actual 3.000s; gap 0.250s")
        assert (p/"script/storyboard.json").read_bytes() == previous


def test_implicit_animate_requires_physical_video_and_keeps_author_fields():
    # Real local still and clip; no approval or distribution is represented.
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp); p=root/"project"; p.mkdir()
        png=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMB/6X9F1sAAAAASUVORK5CYII=")
        still=p/"source.png"; still.write_bytes(png)
        derivative=p/"support.png"; derivative.write_bytes(png)
        def asset(ident,path,typ,generated):
            return {"id":ident,"repo_path":str(path.relative_to(root)),
                    "sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
                    "type":typ,"permission":"OWNED","generated":generated}
        assets={"source":asset("source",still,"DIAGRAM",False),
                "support":asset("support",derivative,"GENERATED_IMAGE",True)}
        line={"id":"L","asset_id":"source","motion_asset_id":"support",
              "motion_mode":"ANIMATE","roll":"B_ROLL","evidence_need":"explanation",
              "visual_role":"explain","caption":"test","narration":"test"}
        script={"lines":[line]}
        voice={"duration_s":1.0,"lines":[{"line_id":"L","start":0,"duration":1}]}
        def run_board():
            return stage_storyboard(p,{},script,voice,{},assets,repo_root=root,
                blocked_error=ValueError,payload_sha256=digest,relative_label=str,
                write_json=save,align=lambda *a,**k:[])
        blocked(run_board,"VISUAL_ANIMATION_REQUIRED")
        # A type label and a video extension alone still cannot turn a PNG into a clip.
        renamed=p/"support.mp4"; renamed.write_bytes(png)
        assets["support"]=asset("support",renamed,"GENERATED_VIDEO",True)
        blocked(run_board,"VISUAL_ANIMATION_REQUIRED")
        line.pop("motion_asset_id"); line["motion_mode"]="SOURCE"
        shot=run_board()["storyboard"]["shots"][0]
        assert (shot["asset_id"],shot["motion_mode"],shot["roll"],shot["evidence_need"]) == (
            "source","SOURCE","B_ROLL","explanation")
        assert "video" not in shot
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            print("[SKIP] physical ANIMATE positive: ffmpeg/ffprobe unavailable")
            return
        clip=p/"animated.mp4"
        hidden_run([shutil.which("ffmpeg"),"-v","error","-f","lavfi","-i",
            "color=c=white:s=64x64:r=30:d=1","-an","-c:v","libx264",
            "-pix_fmt","yuv420p",str(clip)],check=True)
        assets["support"]=asset("support",clip,"GENERATED_VIDEO",True)
        line.update(motion_mode="ANIMATE",motion_asset_id="support")
        shot=run_board()["storyboard"]["shots"][0]
        assert (shot["asset_id"],shot["motion_mode"],shot["roll"],shot["evidence_need"]) == (
            "support","ANIMATE","B_ROLL","explanation")
        assert shot["video"]==assets["support"]["repo_path"]

def test_preview_origin_never_counts_as_capture_or_overrides_normalized_false():
    from contentops.media.real_source_duration import check, measure
    from contentops.media.rights_gate import RightsError
    from contentops.workflow.m5_asset_stage import stage_assets
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp); p=root/"project"; p.mkdir()
        preview=p/"renamed.png"; preview.write_bytes(b"test bytes only")
        independent=p/"independent.png"; independent.write_bytes(b"independent test bytes")
        def asset(ident,path):
            return {"id":ident,"repo_path":str(path.relative_to(root)),
                   "sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
                   "type":"REAL_SCREENSHOT","permission":"OWNED","evidence_capable":True}
        upgraded=asset("upgraded",preview); original=asset("original",independent)
        assets={"assets":[upgraded,original]}
        save(p/"sources/assets.json",assets)
        # Synthetic provenance fixture, deliberately no human review receipt.
        save(p/"receipts/user-assets-import.json",{"assets":[{"id":"previous",
            "repo_path":"project/assets/imported/user/old.png","sha256":upgraded["sha256"]}]})
        def shot(a,start):
            return {"shot_id":a["id"],"source":a["repo_path"],"image":a["repo_path"],
                "source_type":"real_screenshot","start":start,"duration":1,"visual_role":"explain"}
        board={"shots":[shot(upgraded,0),shot(original,1)]}
        save(p/"script/storyboard.json",board)
        result=check(p,output_duration_s=2,min_ratio=.7)
        assert result["state"]=="FAIL" and result["real_seconds"]==1.0, result
        assert result["intervals"][0]["real"] is False and result["intervals"][1]["real"] is True
        assert check(p,output_duration_s=2,min_ratio=0)["state"]=="PASS"
        marked={**upgraded,"origin":"USER_PROVIDED","permission":"LICENSED"}
        result=measure(board,output_duration_s=2,assets={"assets":[marked,original]},min_ratio=.7)
        assert result["state"]=="FAIL" and result["real_seconds"]==1.0, result
        # The stage consumes the outcome of the injected rights policy;
        # this is a unit-test stub, not a simulated or real human authorization.
        def disposition(a,project):
            return ({"local_preview_origin":True,"evidence_capable":False} if a["id"]=="upgraded"
                    else {"evidence_capable":False})
        verified=stage_assets(p,repo_root=root,blocked_error=ValueError,
            file_sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest(),
            validate_rights=disposition,rights_error_type=RightsError,write_json=save)
        assert verified["upgraded"]["evidence_capable"] is False
        assert verified["upgraded"]["local_preview_origin"] is True
        assert verified["original"]["evidence_capable"] is True


def test_measured_animate_stream_coverage_not_container():
    """Real containers: audio/cover/offset cannot fill the measured visual slot."""
    from contentops.media.transport import ffprobe_json
    with tempfile.TemporaryDirectory(dir=ROOT / "projects") as temp:
        p = Path(temp)
        account, dna, script, voice, _ = fixture(p, False)
        script["visual_shots"][0].update(evidence_need="explanation", visual_role="explain")
        still = p / "source.png"
        still.write_bytes(base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMB/6X9F1sAAAAASUVORK5CYII="))
        ffmpeg = shutil.which("ffmpeg")
        assert ffmpeg and shutil.which("ffprobe")
        def render(args, path):
            hidden_run([ffmpeg, "-v", "error", "-y", *args, str(path)], check=True)
        def clip(duration):
            return ["-f", "lavfi", "-i", f"color=c=white:s=64x64:r=30:d={duration}"]
        def audio(duration=3.3):
            return ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", str(duration)]
        encode = ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
        normal = p / "normal.mp4"
        render([*clip(3.3), "-an", *encode], normal)
        def asset(ident, path, typ):
            return {"id": ident, "repo_path": str(path.relative_to(ROOT)),
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "type": typ, "permission": "OWNED", "generated": ident != "source"}
        assets = {"source": asset("source", still, "DIAGRAM")}
        def run_board(path):
            assets["reviewed"] = asset("reviewed", path, "GENERATED_VIDEO")
            return stage_storyboard(p, {}, script, voice, {}, assets, repo_root=ROOT,
                blocked_error=ValueError, payload_sha256=digest, relative_label=str,
                write_json=save, align=lambda *a, **k: [])
        board_path = p / "script/storyboard.json"
        assert run_board(normal)["storyboard"]["shots"][1]["duration_s"] == 3.25
        previous = board_path.read_bytes()

        mixed = p / "audio-tail.mp4"
        render([*clip(0.10), *audio(), "-map", "0:v:0", "-map", "1:a:0",
                *encode, "-c:a", "aac"], mixed)
        r = ffprobe_json(mixed)
        v = next(s for s in r["streams"] if s["codec_type"] == "video")
        a = next(s for s in r["streams"] if s["codec_type"] == "audio")
        assert abs(float(r["format"]["duration"]) - 3.3) <= 0.001, r
        assert abs(float(v["duration"]) - 0.1) <= 0.001, r
        assert abs(float(a["duration"]) - 3.3) <= 0.001, r
        print("mixed probe: container=3.300s video=0.100s audio=3.300s")

        delayed = p / "delayed.mp4"
        render(["-itsoffset", "0.250", *clip(3.3), *audio(3.8), "-map", "0:v:0",
                "-map", "1:a:0", "-fps_mode:v", "passthrough", *encode, "-c:a", "aac"], delayed)
        r = ffprobe_json(delayed)
        v = next(s for s in r["streams"] if s["codec_type"] == "video")
        assert float(v["start_time"]) - float(r["format"]["start_time"]) >= 0.2, r

        cover = p / "cover.jpg"
        render([*clip(0.1), "-frames:v", "1", "-c:v", "mjpeg"], cover)
        cover_only = p / "cover-only.mp4"
        render(["-i", str(cover), *audio(), "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-disposition:v:0", "attached_pic", "-c:a", "aac"], cover_only)
        r = ffprobe_json(cover_only)
        assert any(s["disposition"]["attached_pic"] for s in r["streams"]
                   if s["codec_type"] == "video"), r
        cover_mixed = p / "movie-with-cover.mp4"
        render(["-i", str(normal), "-i", str(cover), "-map", "0:v:0", "-map", "1:v:0",
                "-c:v", "copy", "-disposition:v:1", "attached_pic"], cover_mixed)
        r = ffprobe_json(cover_mixed)
        assert sum(s["codec_type"] == "video" for s in r["streams"]) == 2, r

        ambiguous = p / "two-movies.mp4"
        render(["-i", str(normal), "-i", str(mixed), "-map", "0:v:0", "-map", "1:v:0",
                "-c:v", "copy"], ambiguous)
        r = ffprobe_json(ambiguous)
        assert sum(s["codec_type"] == "video" for s in r["streams"]) == 2, r

        unknown = p / "unknown-span.mkv"
        render([*clip(3.3), "-an", *encode], unknown)
        r = ffprobe_json(unknown)
        v = next(s for s in r["streams"] if s["codec_type"] == "video")
        assert v.get("duration") in (None, "N/A") and v.get("duration_ts") in (None, "N/A"), r
        assert float(r["format"]["duration"]) >= 3.25, r

        # Prove an ordinary, fully covered video still works with an audio stream.
        good_audio = p / "fully-covered.mp4"
        render([*clip(3.3), *audio(), "-map", "0:v:0", "-map", "1:a:0",
                *encode, "-c:a", "aac"], good_audio)
        assert run_board(good_audio)["storyboard"]["shots"][1]["duration_s"] == 3.25
        previous = board_path.read_bytes()
        failures = []
        for path, expected in (
            (mixed, "VISUAL_ANIMATION_TOO_SHORT: shot A requires 3.250s; actual 0.100s; gap 3.150s"),
            (delayed, "VISUAL_ANIMATION_START_GAP"),
            (cover_only, "VISUAL_ANIMATION_REQUIRED"),
            (cover_mixed, "VISUAL_ANIMATION_STREAM_AMBIGUOUS"),
            (ambiguous, "VISUAL_ANIMATION_STREAM_AMBIGUOUS"),
            (unknown, "VISUAL_ANIMATION_TIMELINE_UNVERIFIED"),
        ):
            try:
                blocked(lambda: run_board(path), expected)
                assert board_path.read_bytes() == previous, "failed shot overwrote previous board"
                print(f"[PASS] {path.name}: {expected}")
            except AssertionError as exc:
                failures.append(f"{path.name}: {exc}")
                print(f"[FAIL] {failures[-1]}")
                board_path.write_bytes(previous)
        assert not failures, failures


def main():
    for test in (test_auto_and_explicit_do_not_replace_authored_assets,
                 test_already_nominated_do_not_need_motion_plan_and_missing_fails_closed,
                 test_storyboard_rejects_motion_receipt_covering_authored_slot,
                 test_final_board_uses_original_and_reviewed_derivative_identity,
                 test_implicit_animate_requires_physical_video_and_keeps_author_fields,
                 test_measured_animate_stream_coverage_not_container,
                 test_preview_origin_never_counts_as_capture_or_overrides_normalized_false):
        test()
    print("7/7 authored motion and preview evidence boundary tests passed")
if __name__ == "__main__":
    main()
