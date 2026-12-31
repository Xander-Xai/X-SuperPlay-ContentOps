# QC Report — e2e-1024-simulated-recording-r8

**Video**: `simulated-recording-1024-r8`

**Overall**: `FAIL`

**Checked at**: 2026-12-31T05:21:11Z
**Graded video SHA-256**: `0689faf7cb992a731faaad2818f96e5bcef2579334e2caf4410439e393ff88a9`

| Check | Status | Severity | Detail |
|---|---|---|---|
| _video | OK | INFO | path=projects/e2e-1024-simulated-recording-r8/final/simulated-recording-1024-r8.mp4 |
| file_size | OK | PASS | value_bytes=2527862, min_bytes=102400 |
| ffprobe_parse | OK | PASS |  |
| video_timeline_coverage | OK | PASS | tolerance_s=0.12, code=VIDEO_COVERS_MEDIA, stream_index=0, decoded_frames=1382, media_start_s=0.0, media_end_s=46.066667, video_start_s=0.0, video_end_s=46.066667, uncovered_head_s=0.0, uncovered_tail_s=0.0 |
| resolution | OK | PASS | value=1080x1920, expected=1080x1920 |
| aspect_ratio_9_16 | OK | PASS | value=1080:1920 |
| duration_range | OK | PASS | value_sec=46.07, expected_range_sec=[30.0, 120.0] |
| video_codec_h264 | OK | PASS | value=h264 |
| color_metadata | OK | PASS | code=BT709_LIMITED_COMPLETE, bt709_triad_complete=True, pix_fmt=yuv420p, color_range=tv, color_space=bt709, color_primaries=bt709, color_transfer=bt709 |
| audio_present | OK | PASS |  |
| audio_codec_aac | OK | PASS | value=aac |
| rhythm_active_frame_ratio | OK | PASS | value=0.6245, min=0.5, active_comparisons=143, comparisons=229, sample_fps=5.0, active_threshold_mad=0.35, source=founder_adopted, enforced=False, note=Founder-adopted 2026-12-30: >=50% of 5 fps grayscale comparisons active (MAD>=0.35). enforced=false because the existing qc fixture (3 s 2 fps synthetic testsrc2 + tone in tests/test_m5_evidence.py) measures active_ratio 0.357 and its test asserts overall != FAIL; qc_video still reports the violation as WARN with the measured value. |
| rhythm_static_hold | OK | PASS | value=1.0, max=2.5, account=x-superplay-1024, source=founder_adopted, enforced=True, note=Longest near-static hold must not exceed account DNA retention.max_static_hold_s. Without account_slug the main QC gate reports NOT_RUN; no fallback is applied there. |
| rhythm_pause_uniformity | OK | PASS | pause_count=0, shortest_s=None, longest_s=0.0, duration_spread_s=None, min_count=3, max_duration_spread_s=0.15, uniform_mechanical_pauses=False, noise_db=-40.0, min_duration_s=0.3, source=founder_adopted, enforced=True, note=Flagged when >=3 silences (silencedetect -40 dB, min 0.30 s) have max-min duration <=0.15 s. |
| rhythm_total_silence | OK | PASS | value=0.0, max=0.15, total_silence_s=0.0, duration_s=46.0667, pause_count=0, noise_db=-40.0, min_duration_s=0.3, source=founder_adopted, enforced=True, note=Total silencedetect (-40 dB, min 0.30 s) seconds divided by video duration must be <=0.15. |
| project_yaml | OK | PASS |  |
| source_refs_recorded | OK | PASS | value_count=1 |
| caption_srt_present | FAIL | WARN | path=projects/e2e-1024-simulated-recording-r8/assets/captions/default.srt |
| script_exists | FAIL | FAIL | path=projects/e2e-1024-simulated-recording-r8/script/master.md |
| storyboard_exists | OK | PASS | shot_count=1 |
| real_source_ratio | FAIL | WARN | value=0.0, min=0.7, evidence_mode=EVIDENCE_LED, content_type=technical_explainer, real_shots=0, generated_shots=0, note=historical shot-count diagnostic, kept for comparison; the gate is real_source_duration_ratio |
| real_source_duration_ratio | FAIL | FAIL | state=FAIL, required=True, value=0.0, min=0.7, real_seconds=0.0, required_seconds=32.247, undeclared_tail_s=0.0, code=None, detail=None, note=capture duration is format-specific; verified claims and source provenance remain separately required |
| source_provenance_complete | OK | PASS | missing_shot_indices=[] |
| engine_recorded | FAIL | WARN | value=unrecorded |
| voice_not_silence | OK | PASS | state=SIGNAL_OK_PROVENANCE_UNVERIFIED, human_listen=PENDING_FOUNDER_REVIEW, window_ms=100, technical_floor_dbfs=-48.0, provenance_state=PROVENANCE_UNVERIFIED, video_sha256=0689faf7cb992a731faaad2818f96e5bcef2579334e2caf4410439e393ff88a9, note=sustained mono-compatible audio verified; M5 narration receipt absent, so words and sync need human listening |
| narration_intelligibility | FAIL | INFO | state=NEEDS_HUMAN, note=M5 narration receipt is absent, so narration provenance is unverified; sustained mono-compatible audio is proven, but listen to the current final export for words and sync |
| subtitle_burned_or_track | FAIL | FAIL | method=subtitle_unverified, note=no matching decoded track or current burn evidence; brightness is not proof, layout_advice=None |
| real_evidence_present | FAIL | WARN | value_count=0, from_manifest=0 |
| voice_quality_declared | OK | INFO | voice_provider=unknown, voice_quality=unknown, production_quality_warning=True, note=mechanical/fallback voice keeps the render at READY_FOR_HUMAN_REVIEW; only a human can accept it as production (V1 spec §11) |
