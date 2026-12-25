"""Pure metadata/policy tests: no generated, downloaded or heard audio."""
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from contentops.media.storyboard_adapter import StoryboardContractError, validate_dub_audio_strategy
from contentops.workflow.m5_media_use_stage import current_project_audio_path, current_support_audio


def _write(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data),encoding="utf-8")


def test_native_strategy_rejected_consistently():
    for settings in ({"audio_strategy":"NATIVE"},{"audio_strategy":"KEEP"},
                     {"audio_strategy":None},{"target":{"audio_strategy":"mix"}},
                     {"narration":{"audio_strategy":"NATIVE"}},{"audio":{"audio_strategy":False}}):
        with pytest.raises(StoryboardContractError,match="NATIVE_AROLL_UNSUPPORTED"):
            validate_dub_audio_strategy(settings)
    for settings in ({},{"audio_strategy":"DUB_NARRATION"},{"target":{"audio_strategy":"DUB_NARRATION"}}):
        validate_dub_audio_strategy(settings)


def test_audio_labels_cannot_select_another_file(tmp_path):
    project=tmp_path/"project";target=project/"assets/voice/narration.wav"
    target.parent.mkdir(parents=True);target.write_bytes(b"NOT AUDIO - test bytes")
    other=target.with_name("other.wav");other.write_bytes(b"NOT AUDIO - test bytes")
    assert current_project_audio_path(project,tmp_path,"project://assets/voice/narration.wav",
                                      "assets/voice/narration.wav")==target
    for label in ("project://assets/voice/other.wav",str(other),"project://assets/voice/../voice/other.wav"):
        with pytest.raises(ValueError,match="CURRENT_PROJECT_AUDIO_PATH_REQUIRED"):
            current_project_audio_path(project,tmp_path,label,"assets/voice/narration.wav")


def test_support_audio_current_metadata_and_scope(tmp_path):
    # Intentionally non-audio bytes and a synthetic rights predicate. Tests
    # exact handoff binding only, not decoding, musical rights or hearing.
    project=tmp_path/"project";asset=project/"assets/fixture.wav"
    asset.parent.mkdir(parents=True);asset.write_bytes(b"NOT AUDIO - contract fixture")
    digest=hashlib.sha256(asset.read_bytes()).hexdigest()
    rights={"license_id":"TEST_LICENSE","attribution":"TEST_ONLY","review_evidence_sha256":"a"*64}
    receipt={"schema":"contentops.media-import/v1","project_relative_path":"assets/fixture.wav",
             "output_sha256":digest,"imported_kind":"sfx","license":"TEST_LICENSE",
             "attribution":"TEST_ONLY","bytes":asset.stat().st_size,"provider_call":False,
             "cross_project_reuse":False}
    _write(asset.with_name("fixture.wav.receipt.json"),receipt)
    _write(project/"receipts/media-use/fixture.json",receipt)
    row={"id":"x","kind":"sfx","state":"IMPORTED","provider_call":False,"evidence_capable":False,
         "path":"project://assets/fixture.wav","receipt_ref":"receipts/media-use/fixture.json",
         "license":"TEST_LICENSE","attribution":"TEST_ONLY","rights":rights,"sha256":digest,
         "volume":.5,"at":2.}
    stage={"schema":"contentops.m5-media-use/v1","mode":"local-only","network":False,
           "paid":False,"cross_project":False,"results":[row]}
    stage_path=project/"receipts/media-use-stage.json";_write(stage_path,stage)
    config={"media_use":{"enabled":True,"requests":[{"id":"x","kind":"sfx","license":"TEST_LICENSE",
                                                    "volume":.5,"at":2.}]}}
    board={"sfx":[{"file":"project://assets/fixture.wav","volume":.5,"at":2.}]}
    with patch("contentops.media.rights_gate.validate_request_rights",return_value=rights):
        assert current_support_audio(project,tmp_path,config,board)["tracks"][0]["sha256"]==digest
        for changed in ({"sfx":[]},{"sfx":[{**board["sfx"][0],"at":3.}]},
                        {"sfx":[{**board["sfx"][0],"file":"project://assets/other.wav"}]},
                        {"sfx":[{**board["sfx"][0],"volume":.9}]}):
            with pytest.raises(ValueError):
                current_support_audio(project,tmp_path,config,changed)
        with pytest.raises(ValueError):
            current_support_audio(project,tmp_path,{},board)
        _write(stage_path,{**stage,"network":True})
        with pytest.raises(ValueError):
            current_support_audio(project,tmp_path,config,board)
        _write(stage_path,stage)
        _write(asset.with_name("fixture.wav.receipt.json"),{**receipt,"license":"OTHER"})
        with pytest.raises(ValueError):
            current_support_audio(project,tmp_path,config,board)
        _write(asset.with_name("fixture.wav.receipt.json"),receipt)
        asset.write_bytes(b"CHANGED NON-AUDIO FIXTURE")
        with pytest.raises(ValueError):
            current_support_audio(project,tmp_path,config,board)


def test_candidate_cannot_add_unreviewed_preferred_video(tmp_path):
    import assemble_easel
    project=tmp_path/"project";source=project/"assets/fixture.png"
    source.parent.mkdir(parents=True);source.write_bytes(b"NON MEDIA METADATA FIXTURE")
    other=project/"assets/unreviewed.mp4";other.write_bytes(b"NON MEDIA METADATA FIXTURE")
    board={"size":"640x360","shots":[{"image":"project://assets/fixture.png","duration":1.,
                                    "shot_id":"s1","audio_mode":"dub"}]}
    _write(project/"script/storyboard.json",board)
    candidate={**board,"shots":[{**board["shots"][0],"image":str(source),"video":str(other)}]}
    upstream=tmp_path/"runtime/a/b/c/d/assemble.py"
    with patch.object(assemble_easel,"ROOT",tmp_path),patch.object(
            assemble_easel,"_upstream_assemble",return_value=upstream),patch.object(
            assemble_easel,"_current_audio_and_rolls",return_value={"scope":"SILENT_DIAGNOSTIC_ONLY"}),patch.object(
            assemble_easel,"hidden_run") as run:
        result=assemble_easel._run_impl(project,"diagnostic",candidate_storyboard=candidate)
        assert result["status"]=="BLOCKED" and result["stage"]=="visual_source_review"
        run.assert_not_called()
