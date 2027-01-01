"""Offline regressions for authored visual placements and preview evidence boundaries.

The legacy M5 motion stage and storyboard builder were deleted as dead code
(ADR-031 final review). These cases keep the retained guarantees they used to
exercise through the surviving APIs: ``storyboard_adapter.build_shots``,
``m5_storyboard_stage.planned_visual_slots`` and
``visual_route.require_authored_shots``.
"""
import base64
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from contentops.media.storyboard_adapter import build_shots
from contentops.workflow.m5_storyboard_stage import planned_visual_slots
from contentops.workflow.visual_route import require_authored_shots
from process_utils import hidden_run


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


def build_board(project, script, voice, assets, *, repo_root=ROOT):
    """Run the retained measured-storyboard sequence for one script."""
    slots = planned_visual_slots(script, voice, blocked_error=ValueError)
    lines = []
    for original in script["lines"]:
        line = dict(original)
        motion_id = str(line.get("motion_asset_id") or "")
        if motion_id:
            if not isinstance(assets.get(motion_id), dict):
                raise ValueError(
                    f"{line.get('id')}: motion asset {motion_id!r} is not registered")
            if not (assets[motion_id].get("generated")
                    or str(assets[motion_id].get("type") or "").lower().startswith("generated_")):
                raise ValueError(
                    f"{line.get('id')}: motion asset {motion_id!r} is not generated visual support")
            line["asset_id"] = motion_id
        lines.append(line)
    visuals = script.get("visual_shots")
    prepared_visuals = None
    if visuals is not None:
        prepared_visuals = []
        for original in visuals:
            row = dict(original)
            placement_id = str(row.get("shot_id") or row.get("placement_id") or "")
            row["shot_id"] = placement_id
            motion_id = str(row.get("motion_asset_id") or row.get("asset_id") or "")
            if motion_id:
                if not isinstance(assets.get(motion_id), dict):
                    raise ValueError(
                        f"{placement_id}: visual asset {motion_id!r} is not registered")
                row["asset_id"] = motion_id
            prepared_visuals.append(row)
    shots = build_shots(lines=lines, narration_lines=voice["lines"], assets=assets,
                        repo_root=repo_root, visual_shots=prepared_visuals)
    if len(shots) != len(slots):
        raise ValueError("NARRATION_ALIGNMENT_INVALID: rendered placements differ from measured visual slots")
    for shot, slot in zip(shots, slots):
        if shot.get("segment_id") != slot["segment_id"]:
            raise ValueError("NARRATION_ALIGNMENT_INVALID: rendered placement ID/order differs from measured visual slots")
        if prepared_visuals is not None and shot.get("shot_id") != slot["placement_id"]:
            raise ValueError("NARRATION_ALIGNMENT_INVALID: rendered placement ID/order differs from measured visual slots")
        shot.update(slot)
    require_authored_shots(script, assets, project, repo_root, final_shots=shots)
    return shots


def blocked(fn, expected):
    try:
        fn()
    except ValueError as exc:
        assert expected in str(exc), str(exc)
    else:
        raise AssertionError("expected refusal: " + expected)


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
        shots=build_board(p,s,v,assets)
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
            return build_board(p,s,v,assets)
        render_clip(3.21)
        accepted=run_board()
        assert accepted[1]["duration_s"] == 3.25
        # Genuine three-frame video, not a forged duration field or a PNG.
        render_clip(0.10)
        blocked(run_board,"[VISUAL_ANIMATION_TOO_SHORT] shot A requires 3.250s; "
                          "actual 0.100s; gap 3.150s")
        # A clip longer than the adapter weight (2.5s) but shorter than the
        # measured slot must also fail early.
        render_clip(3.00)
        blocked(run_board,"[VISUAL_ANIMATION_TOO_SHORT] shot A requires 3.250s; "
                          "actual 3.000s; gap 0.250s")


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
            return build_board(p,script,voice,assets,repo_root=root)
        blocked(run_board,"VISUAL_ANIMATION_REQUIRED")
        # A type label and a video extension alone still cannot turn a PNG into a clip.
        renamed=p/"support.mp4"; renamed.write_bytes(png)
        assets["support"]=asset("support",renamed,"GENERATED_VIDEO",True)
        blocked(run_board,"VISUAL_ANIMATION_REQUIRED")
        line.pop("motion_asset_id"); line["motion_mode"]="SOURCE"
        shot=run_board()[0]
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
        shot=run_board()[0]
        assert (shot["asset_id"],shot["motion_mode"],shot["roll"],shot["evidence_need"]) == (
            "support","ANIMATE","B_ROLL","explanation")
        assert shot["video"]==assets["support"]["repo_path"]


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
            return build_board(p, script, voice, assets)
        assert run_board(normal)[1]["duration_s"] == 3.25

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
        assert run_board(good_audio)[1]["duration_s"] == 3.25
        failures = []
        for path, expected in (
            (mixed, "[VISUAL_ANIMATION_TOO_SHORT] shot A requires 3.250s; actual 0.100s; gap 3.150s"),
            (delayed, "VISUAL_ANIMATION_START_GAP"),
            (cover_only, "VISUAL_ANIMATION_REQUIRED"),
            (cover_mixed, "VISUAL_ANIMATION_STREAM_AMBIGUOUS"),
            (ambiguous, "VISUAL_ANIMATION_STREAM_AMBIGUOUS"),
            (unknown, "VISUAL_ANIMATION_TIMELINE_UNVERIFIED"),
        ):
            try:
                blocked(lambda: run_board(path), expected)
                print(f"[PASS] {path.name}: {expected}")
            except AssertionError as exc:
                failures.append(f"{path.name}: {exc}")
                print(f"[FAIL] {failures[-1]}")
        assert not failures, failures


def test_preview_origin_never_counts_as_capture_or_overrides_normalized_false():
    from contentops.media.real_source_duration import check, measure
    from contentops.media.rights_gate import RightsError
    from contentops.media.rights_gate import is_local_preview_origin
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
        # Retained rights policy: the import receipt binds preview origin to the
        # exact recorded identity; unrelated bytes keep their owned path.
        assert is_local_preview_origin(upgraded, p) is True
        assert is_local_preview_origin(original, p) is False


def main():
    tests = (test_final_board_uses_original_and_reviewed_derivative_identity,
             test_implicit_animate_requires_physical_video_and_keeps_author_fields,
             test_measured_animate_stream_coverage_not_container,
             test_preview_origin_never_counts_as_capture_or_overrides_normalized_false)
    for test in tests:
        test()
    print(f"{len(tests)}/{len(tests)} authored motion and preview evidence boundary tests passed")


if __name__ == "__main__":
    main()
