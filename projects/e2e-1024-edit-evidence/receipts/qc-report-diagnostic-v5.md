# QC Report — e2e-1024-edit-evidence

**Video**: `diagnostic-v5`

**Overall**: `FAIL`

**Checked at**: 2026-12-30T09:41:06Z
**Graded video SHA-256**: `d67be0346264fee989ece452492d40fd6c7be1172a6cda81ffec3ee654c79418`

| Check | Status | Severity | Detail |
|---|---|---|---|
| _video | OK | INFO | path=projects/e2e-1024-edit-evidence/final/diagnostic-v5.mp4 |
| file_size | OK | PASS | value_bytes=2616283, min_bytes=102400 |
| ffprobe_parse | OK | PASS |  |
| video_timeline_coverage | OK | PASS | tolerance_s=0.12, code=VIDEO_COVERS_MEDIA, stream_index=0, decoded_frames=1279, media_start_s=0.0, media_end_s=42.633333, video_start_s=0.0, video_end_s=42.633333, uncovered_head_s=0.0, uncovered_tail_s=0.0 |
| resolution | OK | PASS | value=1080x1920, expected=1080x1920 |
| aspect_ratio_9_16 | OK | PASS | value=1080:1920 |
| duration_range | OK | PASS | value_sec=42.63, expected_range_sec=[30.0, 120.0] |
| video_codec_h264 | OK | PASS | value=h264 |
| color_metadata | OK | PASS | code=BT709_LIMITED_COMPLETE, bt709_triad_complete=True, pix_fmt=yuv420p, color_range=tv, color_space=bt709, color_primaries=bt709, color_transfer=bt709 |
| audio_present | OK | PASS |  |
| audio_codec_aac | OK | PASS | value=aac |
| project_yaml | OK | PASS |  |
| source_refs_recorded | OK | PASS | value_count=1 |
| caption_srt_present | FAIL | WARN | path=projects/e2e-1024-edit-evidence/assets/captions/default.srt |
| script_exists | FAIL | FAIL | path=projects/e2e-1024-edit-evidence/script/master.md |
| storyboard_exists | FAIL | FAIL | shot_count=0 |
| real_source_ratio | FAIL | WARN | value=0.0, min=0.7, evidence_mode=EVIDENCE_LED, content_type=technical_explainer, real_shots=0, generated_shots=0, note=historical shot-count diagnostic, kept for comparison; the gate is real_source_duration_ratio |
| real_source_duration_ratio | FAIL | FAIL | state=BLOCKED, required=True, value=None, min=None, real_seconds=None, required_seconds=None, undeclared_tail_s=None, code=STORYBOARD_MISSING, detail=C:/Users/Administrator/orca/workspaces/X-SuperPlay-ContentOps/Video-550-round-2/projects/e2e-1024-edit-evidence/script/storyboard.json is missing, note=capture duration is format-specific; verified claims and source provenance remain separately required |
| source_provenance_complete | OK | PASS | missing_shot_indices=[] |
| engine_recorded | FAIL | WARN | value=unrecorded |
| voice_not_silence | OK | PASS | state=SIGNAL_OK_PROVENANCE_UNVERIFIED, human_listen=PENDING_FOUNDER_REVIEW, window_ms=100, technical_floor_dbfs=-48.0, provenance_state=PROVENANCE_UNVERIFIED, video_sha256=d67be0346264fee989ece452492d40fd6c7be1172a6cda81ffec3ee654c79418, note=sustained mono-compatible audio verified; M5 narration receipt absent, so words and sync need human listening |
| subtitle_burned_or_track | FAIL | INFO | method=subtitle_unverified, note=current subtitle source not declared, layout_advice=None |
| real_evidence_present | OK | PASS | value_count=1, from_manifest=1 |
| voice_quality_declared | OK | INFO | voice_provider=unknown, voice_quality=unknown, production_quality_warning=True, note=mechanical/fallback voice keeps the render at READY_FOR_HUMAN_REVIEW; only a human can accept it as production (V1 spec §11) |
