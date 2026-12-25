#!/usr/bin/env python3
"""Tests for the recording intake gate.

What this pins down
-------------------
* **Policy before pixels.** A ``FORBIDDEN`` account is refused before the file is looked at,
  so a banned format cannot reach a render. An account that never declared itself is blocked
  rather than defaulted to something permissive.
* **The crop is a contract, not a comment.** ``ALLOWED_CROPPED`` without a rectangle is
  blocked, and a rectangle that leaves the frame is blocked too.
* **Evidence is not distribution.** An admitted recording is written with
  ``evidence_capable: true`` *and* ``distribution_authorized: false`` /
  ``requires_human_review: true``, and the receipt always carries both false flags.
* **A refusal leaves a trace.** Every verdict writes ``receipts/recording-intake.json``;
  a refusal nobody can audit is a refusal nobody can review.

Run: python tests/test_recording_intake.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from contentops.media import recording_intake as ri  # noqa: E402

PROBE = {"format": {"duration": "12.5"},
         "streams": [{"codec_type": "video", "codec_name": "h264",
                      "width": 1920, "height": 1080, "duration": "12.5"}]}


def _probe(_path):
    return PROBE


def _write_account(root: Path, slug: str, manual_recording: str) -> None:
    (root / "config" / "accounts" / f"{slug}.json").write_text(json.dumps({
        "schema": "contentops.account-dna/v1",
        "slug": slug,
        "account": slug,
        "evidence": {"mode": "EVIDENCE_LED", "manual_recording": manual_recording},
    }, ensure_ascii=False), encoding="utf-8")


def _workspace(tmp: Path, *, manual_recording: str = "ALLOWED_CROPPED",
               slug: str = "demo-account", declare_slug: bool = True,
               claim_ids: list[str] | None = None) -> tuple[Path, Path]:
    root = tmp / "repo"
    (root / "config" / "accounts").mkdir(parents=True, exist_ok=True)
    (root / "projects").mkdir(exist_ok=True)
    _write_account(root, slug, manual_recording)
    project = root / "projects" / "demo"
    (project / "script").mkdir(parents=True, exist_ok=True)
    lines = ["schema: contentops.project/v1"]
    if declare_slug:
        lines.append(f"account_slug: {slug}")
    (project / "project.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if claim_ids is not None:
        (project / "script" / "claim-map.json").write_text(json.dumps({
            "schema": "contentops.claim-map/v1",
            "claims": [{"claim_id": item, "text": f"claim {item}"} for item in claim_ids],
        }, ensure_ascii=False), encoding="utf-8")
    return root, project


def _clip(tmp: Path, name: str = "terminal.mp4") -> Path:
    path = tmp / "captures" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"payload" * 8)
    return path


def _request(path: Path, **kwargs):
    kwargs.setdefault("claim_ids", ["C01"])
    return ri.RecordingRequest(path=path, **kwargs)


def test_forbidden_account_is_refused_before_the_file_is_read():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, project = _workspace(tmp_path, manual_recording="FORBIDDEN", slug="fi")
        result = ri.intake(project, _request(tmp_path / "missing.mp4"), repo_root=root,
                           probe=_probe)
        assert result["verdict"] == ri.REFUSED, result
        assert result["reason_code"] == "RECORDING_FORBIDDEN_BY_DNA", result
        assert "FORBIDDEN" in result["reason"], result["reason"]


def test_refusal_still_writes_a_receipt():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, project = _workspace(tmp_path, manual_recording="FORBIDDEN", slug="fi")
        ri.intake(project, _request(_clip(tmp_path)), repo_root=root, probe=_probe)
        receipt = json.loads((project / ri.RECEIPT).read_text(encoding="utf-8"))
        assert receipt["verdict"] == ri.REFUSED, receipt
        assert receipt["production_ready"] is False, receipt
        assert receipt["publish_authorized"] is False, receipt
        assert not (project / ri.MANIFEST).exists()


def test_undeclared_account_is_blocked_not_defaulted():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, project = _workspace(tmp_path, declare_slug=False)
        result = ri.intake(project, _request(_clip(tmp_path)), repo_root=root, probe=_probe)
        assert result["verdict"] == ri.BLOCKED, result
        assert result["reason_code"] == "ACCOUNT_UNANNOUNCED", result


def test_cropped_account_without_a_rectangle_is_blocked():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, project = _workspace(tmp_path, manual_recording="ALLOWED_CROPPED")
        result = ri.intake(project, _request(_clip(tmp_path)), repo_root=root, probe=_probe)
        assert result["verdict"] == ri.BLOCKED, result
        assert result["reason_code"] == "CROP_REQUIRED", result


def test_crop_outside_the_frame_is_blocked():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, project = _workspace(tmp_path, manual_recording="ALLOWED_CROPPED")
        request = _request(_clip(tmp_path), crop={"x": 1500, "y": 0,
                                                 "width": 800, "height": 600})
        result = ri.intake(project, request, repo_root=root, probe=_probe)
        assert result["verdict"] == ri.BLOCKED, result
        assert result["reason_code"] == "CROP_OUT_OF_BOUNDS", result


def test_unknown_claim_is_blocked():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, project = _workspace(tmp_path, claim_ids=["C01"])
        request = _request(_clip(tmp_path), claim_ids=["C99"],
                           crop={"x": 0, "y": 100, "width": 1080, "height": 900})
        result = ri.intake(project, request, repo_root=root, probe=_probe)
        assert result["verdict"] == ri.BLOCKED, result
        assert result["reason_code"] == "CLAIM_UNKNOWN", result
        assert result["bindings"][0]["resolved"] is False, result["bindings"]


def test_accepted_recording_is_evidence_capable_but_not_publishable():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, project = _workspace(tmp_path, claim_ids=["C01"])
        request = _request(_clip(tmp_path), claim_ids=["C01"],
                           crop={"x": 0, "y": 100, "width": 1080, "height": 900},
                           source_ref="repo://src/contentops/media")
        result = ri.intake(project, request, repo_root=root, probe=_probe)
        assert result["verdict"] == ri.ACCEPTED, result
        assert result["production_ready"] is False, result
        assert result["publish_authorized"] is False, result
        row = json.loads((project / ri.MANIFEST).read_text(encoding="utf-8"))["assets"][0]
        assert row["type"] == "recording", row
        assert row["origin"] == "SELF_CAPTURED", row
        assert row["evidence_capable"] is True, row
        assert row["distribution_authorized"] is False, row
        assert row["requires_human_review"] is True, row
        assert row["claim_ids"] == ["C01"], row
        assert row["frame_size"] == {"width": 1920, "height": 1080}, row
        copied = project / row["repo_path"].replace("project://", "")
        assert copied.is_file(), row["repo_path"]


def test_second_intake_of_the_same_bytes_is_idempotent():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, project = _workspace(tmp_path, claim_ids=["C01"])
        request = _request(_clip(tmp_path), claim_ids=["C01"],
                           crop={"x": 0, "y": 100, "width": 1080, "height": 900})
        ri.intake(project, request, repo_root=root, probe=_probe)
        again = ri.intake(project, request, repo_root=root, probe=_probe)
        assert again["verdict"] == ri.ACCEPTED, again
        assert again["idempotent"] is True, again
        assets = json.loads((project / ri.MANIFEST).read_text(encoding="utf-8"))["assets"]
        assert len(assets) == 1, assets


def test_dry_run_decides_without_writing_the_manifest():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, project = _workspace(tmp_path, claim_ids=["C01"])
        request = _request(_clip(tmp_path), claim_ids=["C01"],
                           crop={"x": 0, "y": 100, "width": 1080, "height": 900})
        result = ri.intake(project, request, repo_root=root, probe=_probe, apply=False)
        assert result["verdict"] == ri.ACCEPTED, result
        assert result["applied"] is False, result
        assert not (project / ri.MANIFEST).exists()
        assert not (project / "assets").exists()


def test_unknown_policy_value_blocks():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, project = _workspace(tmp_path, manual_recording="SOMETIMES")
        result = ri.intake(project, _request(_clip(tmp_path)), repo_root=root, probe=_probe)
        assert result["verdict"] == ri.BLOCKED, result
        assert result["reason_code"] == "POLICY_UNKNOWN", result


def test_probe_failure_blocks_rather_than_admitting():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root, project = _workspace(tmp_path)
        def boom(_path):
            raise RuntimeError("ffprobe missing")
        result = ri.intake(project, _request(_clip(tmp_path)), repo_root=root, probe=boom)
        assert result["verdict"] == ri.BLOCKED, result
        assert result["reason_code"] == "PROBE_FAILED", result



def _synthetic_color_clip(path: Path) -> None:
    """A self-created SILENT diagnostic, not a real screen recording."""
    from process_utils import hidden_run
    path.parent.mkdir(parents=True,exist_ok=True)
    # Red outside the future crop; blue then green then yellow inside.
    recipe = ("drawbox=x=32:y=24:w=64:h=48:color=blue:t=fill:enable='lt(t,1)',"
              "drawbox=x=32:y=24:w=64:h=48:color=lime:t=fill:enable='gte(t,1)*lt(t,2.5)',"
              "drawbox=x=32:y=24:w=64:h=48:color=yellow:t=fill:enable='gte(t,2.5)'")
    result=hidden_run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i","color=c=red:s=128x96:r=12:d=3",
                       "-vf",recipe,"-an","-c:v","libx264","-pix_fmt","yuv420p","-threads","1",
                       "-metadata","title=PRIVATE_FIXTURE_METADATA","-metadata:s:v","comment=PRIVATE_FIXTURE_STREAM",
                       str(path)],timeout=30)
    assert result.returncode==0,result.stderr


def _review_fixture(project: Path, result: dict, *, source_ref: str) -> str:
    """Only a test stand-in for the separate named human action."""
    from contentops.media.recording_derivative import REVIEW_FLAGS
    record=json.loads((project/result["transform_receipt"]).read_text(encoding="utf-8"))
    review={"schema":"contentops.media-rights-review/v1","license_id":"OWNED-BY-OPERATOR",
            "source_url":source_ref,"reviewed_by":"TEST_FIXTURE_NOT_OWNER","reviewed_at":"2026-12-24",
            "synthetic":False,"attribution":"","recording_clip":{
                "asset_id":result["asset_id"],"transform_receipt_sha256":result["transform_receipt_sha256"],
                "source_sha256":record["source_asset_sha256"],"output_sha256":result["output_sha256"],
                "claim_binding_sha256":record["parameters"]["claim_binding"]["sha256"],
                **{key:True for key in REVIEW_FLAGS}}}
    path=f"receipts/recording-derivatives/{result['asset_id']}.review-fixture.json"
    (project/path).write_text(json.dumps(review),encoding="utf-8")
    return path


def _blocked_call(code,fn,*args,**kwargs):
    try:
        fn(*args,**kwargs)
    except (ValueError,RuntimeError,OSError,KeyError) as exc:
        assert code in str(exc),str(exc)
    else:
        raise AssertionError("expected "+code)


def test_recording_redaction_coordinates_are_crop_relative_at_nonzero_origin():
    from contentops.media import recording_derivative as rd, media_paths
    from process_utils import hidden_run
    from PIL import Image
    with tempfile.TemporaryDirectory() as tmp:
        root,project=_workspace(Path(tmp),claim_ids=["C01"])
        raw=Path(tmp)/"crop-origin-fixture.mp4"
        _synthetic_color_clip(raw)
        intake=ri.intake(project,_request(raw,crop={"x":40,"y":20,"width":64,"height":48},
                            source_ref="repo://test-fixtures/recording-visual-only",
                            in_ms=1000,out_ms=2500),repo_root=root)
        assert intake["verdict"]==ri.ACCEPTED,intake
        result=rd.prepare(project,root,intake["files"][0]["asset_id"],
                          redactions=[{"x":20,"y":10,"width":16,"height":16}])
        output=media_paths.checked_asset_path(result["output_path"],repo_root=root,project_root=project)
        png=Path(tmp)/"crop-relative.png"
        proc=hidden_run(["ffmpeg","-nostdin","-v","error","-i",str(output),
                         "-frames:v","1","-threads","1",str(png)],timeout=30)
        assert proc.returncode==0,proc.stderr
        with Image.open(png) as frame:
            img=frame.convert("RGB")
            assert img.size==(64,48)
            assert max(img.getpixel((20,10)))<20
            assert max(img.getpixel((35,25)))<20
            # Source (60,30) means output (20,10); the unshifted false
            # target (60,30) must remain the original red picture.
            r,g,b=img.getpixel((60,30))
            assert r>200 and g<30 and b<30,(r,g,b)
            r,g,b=img.getpixel((18,10))
            assert g>200 and r<30 and b<30,(r,g,b)


def test_physical_recording_derivative_is_silent_trimmed_redacted_and_review_bound():
    from contentops.media import recording_derivative as rd
    from contentops.media import media_paths
    from contentops.media.transport import ffprobe_json
    from contentops.media.rights_gate import validate_declared_asset, RightsError
    from contentops.workflow.m5_asset_stage import stage_assets
    from process_utils import hidden_run
    from PIL import Image
    with tempfile.TemporaryDirectory() as tmp:
        root,project=_workspace(Path(tmp),claim_ids=["C01","C02"])
        raw=Path(tmp)/"safe-fixture.mp4"
        _synthetic_color_clip(raw)
        original=ri._sha(raw)
        source_ref="repo://test-fixtures/recording-visual-only"
        crop={"x":32,"y":24,"width":64,"height":48}
        intake=ri.intake(project,_request(raw,crop=crop,source_ref=source_ref,
                                         in_ms=500,out_ms=2500),repo_root=root)
        assert intake["verdict"]==ri.ACCEPTED,intake
        rawid=intake["files"][0]["asset_id"]
        raw_row=json.loads((project/ri.MANIFEST).read_text(encoding="utf-8"))["assets"][0]
        copied=media_paths.checked_asset_path(raw_row["repo_path"],repo_root=root,project_root=project)
        assert ri._sha(copied)==original
        changed=ri.intake(project,_request(raw,crop=crop,source_ref=source_ref,
                                           in_ms=1000,out_ms=2500),repo_root=root)
        assert changed["reason_code"]=="RECORDING_INTAKE_SCOPE_CHANGED"
        _blocked_call("RECT_EVEN",rd.prepare,project,root,rawid,
                      crop={"x":33,"y":24,"width":62,"height":48})
        _blocked_call("CROP_EXCEEDS_INTAKE_SCOPE",rd.prepare,project,root,rawid,
                      crop={"x":30,"y":24,"width":64,"height":48})
        _blocked_call("TRIM_EXCEEDS_INTAKE_SCOPE",rd.prepare,project,root,rawid,in_ms=0)
        _blocked_call("CLAIM_OUTSIDE_INTAKE_SCOPE",rd.prepare,project,root,rawid,claim_ids=["C02"])
        redaction={"x":16,"y":12,"width":16,"height":16}
        result=rd.prepare(project,root,rawid,in_ms=1000,out_ms=2500,redactions=[redaction])
        assert result["state"]=="NEEDS_HUMAN_VISUAL_AND_RIGHTS_REVIEW",result
        assert all(value is False for key,value in result["unapproved_review_template"]["recording_clip"].items()
                   if key in rd.REVIEW_FLAGS)
        assert result["measured_display"]["frames"]==18,result
        assert result["measured_display"]["duration_s"]==1.5,result
        assert len(json.loads((project/ri.MANIFEST).read_text(encoding="utf-8"))["assets"])==1
        output=media_paths.checked_asset_path(result["output_path"],repo_root=root,project_root=project)
        probe=ffprobe_json(output)
        assert len(probe["streams"])==1 and probe["streams"][0]["codec_type"]=="video"
        assert "PRIVATE_FIXTURE" not in json.dumps(probe)
        for at in ("0.0","0.7","1.4"):
            png=Path(tmp)/("frame"+at+".png")
            proc=hidden_run(["ffmpeg","-nostdin","-v","error","-ss",at,"-i",str(output),
                             "-frames:v","1","-threads","1",str(png)],timeout=30)
            assert proc.returncode==0,proc.stderr
            with Image.open(png) as picture:
                img=picture.convert("RGB")
                assert img.size==(64,48)
                for x,y in ((0,0),(63,47),(8,8),(56,40)):
                    r,g,b=img.getpixel((x,y)); assert g>200 and r<30 and b<30,(at,x,y,r,g,b)
                assert max(img.getpixel((20,16)))<20
        again=rd.prepare(project,root,rawid,in_ms=1000,out_ms=2500,redactions=[redaction])
        assert again["reused"] and again["asset_id"]==result["asset_id"]
        other=rd.prepare(project,root,rawid,in_ms=1500,out_ms=2500,redactions=[redaction])
        assert other["asset_id"]!=result["asset_id"] and other["output_sha256"]!=result["output_sha256"]
        assert ri._sha(copied)==original==ri._sha(raw)
        # The raw record is private provenance, not selectable in production.
        def stage():
            return stage_assets(project,repo_root=root,blocked_error=ValueError,file_sha=ri._sha,
                                validate_rights=validate_declared_asset,rights_error_type=RightsError,
                                write_json=lambda p,v:(p.parent.mkdir(parents=True,exist_ok=True),p.write_text(json.dumps(v))))
        assert stage()=={}
        review_ref=_review_fixture(project,result,source_ref=source_ref)
        review_path=project/review_ref
        valid=review_path.read_bytes()
        review=json.loads(valid); review["recording_clip"]["private_and_sensitive_content_cleared"]=False
        review_path.write_text(json.dumps(review))
        _blocked_call("PRIVACY_AND_RIGHTS",rd.register_reviewed,project,root,result["asset_id"],review_ref)
        review_path.write_bytes(valid)
        assert rd.register_reviewed(project,root,result["asset_id"],review_ref)["state"]=="REVIEWED_VISUAL_ASSET_REGISTERED"
        assets=stage(); assert list(assets)==[result["asset_id"]]
        row=assets[result["asset_id"]]
        assert row["distribution_authorized"] is False
        rd.verify_registered(project,root,row)
        # No generic OWNED relabelling of raw media or stale human review.
        manifest=project/ri.MANIFEST; previous=manifest.read_bytes()
        alias=project/"assets/alias.mp4";alias.write_bytes(copied.read_bytes())
        doc=json.loads(previous); doc["assets"].append({"id":"raw-alias","repo_path":"project://assets/alias.mp4",
              "sha256":original,"permission":"OWNED","type":"recording"})
        manifest.write_text(json.dumps(doc))
        _blocked_call("RAW_ALIAS_FORBIDDEN",stage)
        _blocked_call("RAW_ALIAS_FORBIDDEN",rd.verify_selected_shot,project,root,
                      {"asset_id":"raw-alias","video":"project://assets/alias.mp4","source":"project://assets/alias.mp4",
                       "roll":"A_ROLL","motion_mode":"SOURCE"})
        manifest.write_bytes(previous)
        for label in (str(alias),"repo://a/../b.mp4","/fixture/Assets/Recordings/raw.mp4"):
            _blocked_call("SELECTED_PATH_INVALID",rd.verify_selected_shot,project,root,
                          {"asset_id":rawid,"video":label,"roll":"A_ROLL","motion_mode":"SOURCE"})
        doc=json.loads(previous); doc["assets"][0].update(permission="OWNED",usage_scope="REVIEWED",requires_human_review=False)
        manifest.write_text(json.dumps(doc))
        _blocked_call("DERIVATIVE_REVIEW_REQUIRED",stage)
        manifest.write_bytes(previous)
        review=json.loads(valid); review["recording_clip"]["source_sha256"]="0"*64
        review_path.write_text(json.dumps(review))
        _blocked_call("PRIVACY_AND_RIGHTS",stage)
        review_path.write_bytes(valid)
        claim_file=project/"script/claim-map.json"; before=claim_file.read_bytes()
        claims=json.loads(before);claims["claims"][0]["text"]="a different claim"
        claim_file.write_text(json.dumps(claims))
        _blocked_call("TRANSFORM_STALE",stage)
        claim_file.write_bytes(before)
        cfg=project/"project.yaml"; old=cfg.read_bytes(); _write_account(root,"demo-account","FORBIDDEN")
        _blocked_call("FORBIDDEN",stage)
        _write_account(root,"demo-account","ALLOWED_CROPPED")
        assert cfg.read_bytes()==old
        # Post-review chosen output bytes are authoritative.
        payload=output.read_bytes(); output.write_bytes(b"changed")
        _blocked_call("TRANSFORM_STALE",stage)
        output.write_bytes(payload)
        assert list(stage())==[result["asset_id"]]
        # An unrelated lossless clip with the correct dimensions, length and
        # even correct black mask is not the declared physical transform.
        receipt=project/result["transform_receipt"]; old_receipt=receipt.read_bytes()
        pending=Path(tmp)/"different.mp4"
        job=hidden_run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i","color=c=yellow:s=64x48:r=12:d=1.5",
                        "-vf","drawbox=x=16:y=12:w=16:h=16:color=black:t=fill",
                        "-an","-c:v","libx264","-crf","0","-threads","1",str(pending)],timeout=30)
        assert job.returncode==0,job.stderr
        output.write_bytes(pending.read_bytes())
        false_record=json.loads(old_receipt);false_record["output_sha256"]=ri._sha(output)
        receipt.write_text(json.dumps(false_record))
        _blocked_call("PIXELS_DO_NOT_MATCH",rd.register_reviewed,project,root,result["asset_id"],review_ref)
        receipt.write_bytes(old_receipt);output.write_bytes(payload)


def test_duplicate_account_or_non_video_admission_blocks_before_later_use():
    with tempfile.TemporaryDirectory() as temp:
        root,project=_workspace(Path(temp),claim_ids=["C01"])
        cfg=project/"project.yaml";valid=cfg.read_bytes()
        _write_account(root,"forbidden-account","FORBIDDEN")
        cfg.write_bytes(valid+b"account_slug: forbidden-account\n")
        result=ri.intake(project,_request(Path(temp)/"missing.mp4"),repo_root=root)
        assert result["reason_code"]=="ACCOUNT_UNANNOUNCED"
        cfg.write_bytes(valid)
        fake=_clip(Path(temp))
        result=ri.intake(project,_request(fake,crop={"x":0,"y":0,"width":16,"height":16}),
                         repo_root=root,probe=lambda _:{"format":{"duration":"9"},"streams":[{"codec_type":"audio"}]})
        assert result["reason_code"]=="PROBE_FAILED"
        # A text playlist disguised as a media suffix must not be fetched or
        # parsed as network input; the real local video demuxer rejects it.
        fake.write_text("#EXTM3U\n#EXTINF:10,\nhttps://example.invalid/never-fetch.mp4\n")
        result=ri.intake(project,_request(fake,crop={"x":0,"y":0,"width":16,"height":16}),repo_root=root)
        assert result["reason_code"]=="PROBE_FAILED"


def test_recording_cli_then_compose_adapter_consumes_actual_reviewed_clip_only():
    import shutil
    from unittest.mock import patch
    from process_utils import hidden_run
    from contentops.media.media_paths import checked_asset_path
    from contentops.media.transport import ffprobe_json
    import assemble_easel
    local=ROOT/"projects/_local"
    local.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=local) as temp:
        project=Path(temp)
        (project/"script").mkdir();(project/"final").mkdir()
        (project/"project.yaml").write_text("schema: contentops.project/v1\naccount_slug: x-superplay-1024\n",encoding="utf-8")
        (project/"script/claims.json").write_text(json.dumps({"schema":"contentops.claim-ledger/v1",
             "claims":[{"id":"C01","text":"Synthetic visible frame", "artifacts":["E01"],"quotes":["Synthetic visible frame"]}]}))
        src=project/"fixture-input.mp4";_synthetic_color_clip(src)
        ref="repo://test-fixtures/local-recording"
        def cli(*args):
            out=hidden_run([sys.executable,str(ROOT/"scripts/ingest_recording.py"),"--project",str(project),*map(str,args)],timeout=90)
            assert out.returncode==0,(out.stdout,out.stderr)
            return json.loads(out.stdout)
        raw=cli("--file",src,"--claim","C01","--crop","32,24,64,48","--source-ref",ref,
                "--in-ms","1000","--out-ms","2500")
        cut=cli("--derive-from",raw["files"][0]["asset_id"],"--redact","16,12,16,16")
        anmeld=_review_fixture(project,cut,source_ref=ref)
        accepted=cli("--register-cut",cut["asset_id"],"--review-evidence",anmeld)
        assert accepted["state"]=="REVIEWED_VISUAL_ASSET_REGISTERED"
        chosen=checked_asset_path(cut["output_path"],repo_root=ROOT,project_root=project)
        board={"size":"64x48","shots":[{"shot_id":"S1","segment_id":"C1",
                "asset_id":cut["asset_id"],"video":cut["output_path"],"image":cut["output_path"],
                "source":cut["output_path"],"duration":1.5,"duration_s":1.5,
                "audio_mode":"dub","claim":"C01","roll":"A_ROLL","motion_mode":"SOURCE",
                "visual_role":"demo"}]}
        story=project/"script/storyboard.json";story.write_text(json.dumps(board))
        # Actual adapter validates selected rights/paths and promotes real silent
        # H.264. The upstream invocation is a deliberately isolated stand-in
        # copy of the actual approved derivative, not an Easel runtime claim.
        fake_runtime=project/"fixture-runtime/a/b/c/d/assemble.py"
        called=[]
        def local_upstream(argv,**kwargs):
            if "assemble" in argv:
                planned=json.loads(Path(argv[argv.index("--storyboard")+1]).read_text())
                assert Path(planned["shots"][0]["video"]).samefile(chosen)
                called.append(True)
                return hidden_run(["ffmpeg","-nostdin","-v","error","-i",str(chosen),
                                   "-map","0:v:0","-c:v","copy","-an",str(argv[-1])],timeout=30)
            return hidden_run(argv,**kwargs)
        with patch.object(assemble_easel,"_upstream_assemble",return_value=fake_runtime),patch.object(
                assemble_easel,"hidden_run",side_effect=local_upstream):
            result=assemble_easel.run(project,"diagnostic")
            assert result["status"]=="OK",result
            final=project/"final/diagnostic.mp4";digest=ri._sha(final)
            assert len(ffprobe_json(final)["streams"])==1
            assert result["compose_attempt"]["input_media"][1]["sha256"]==cut["output_sha256"]
            raw_label=raw["files"][0]["repo_path"]
            board["shots"][0].update(video=raw_label,image=raw_label,source=raw_label)
            story.write_text(json.dumps(board))
            bad=assemble_easel.run(project,"diagnostic")
            assert bad["status"]=="BLOCKED",bad
            assert len(called)==1 and ri._sha(final)==digest
        assert ri._sha(src)==raw["files"][0]["sha256"]


# --- runner ------------------------------------------------------------------

TESTS = [value for name, value in sorted(globals().items())
         if name.startswith("test_") and callable(value)]


def main() -> int:
    failures = 0
    for test in TESTS:
        try:
            test()
        except Exception as exc:  # noqa: BLE001 - a test runner reports, it does not raise
            failures += 1
            print(f"FAIL {test.__name__}: {type(exc).__name__}: {exc}")
        else:
            print(f"ok   {test.__name__}")
    print(f"{len(TESTS) - failures}/{len(TESTS)} ok")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
