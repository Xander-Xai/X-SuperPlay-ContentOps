# QC Report — e2e-fi-fifo-minimax-r14

**Currency**: `CURRENT`
**Graded target**: `project://final/e2e-fi-fifo-minimax-r14.mp4`
**Overall**: `PASS`
**Checked at**: 2026-12-31T12:18:03Z
**Graded video SHA-256**: `b33226fb4633a10afd3c431081c472c7319f7a79d73b3a7820a4eaedc2d3dd69`

**Paths**: logical references (project://, repo://); no absolute paths

| Check | Status | Severity | Detail |
|---|---|---|---|
| _video | OK | INFO | path=project://final/e2e-fi-fifo-minimax-r14.mp4 |
| file_size | OK | PASS | value_bytes=3801287, min_bytes=102400 |
| ffprobe_parse | OK | PASS |  |
| video_timeline_coverage | OK | PASS | tolerance_s=0.12, code=VIDEO_COVERS_MEDIA, stream_index=0, decoded_frames=2665, media_start_s=0.0, media_end_s=88.833333, video_start_s=0.0, video_end_s=88.833333, uncovered_head_s=0.0, uncovered_tail_s=0.0 |
| resolution | OK | PASS | value=1080x1920, expected=1080x1920 |
| aspect_ratio_9_16 | OK | PASS | value=1080:1920 |
| duration_range | OK | PASS | value_sec=88.83, expected_range_sec=[30.0, 300.0] |
| video_codec_h264 | OK | PASS | value=h264 |
| color_metadata | OK | PASS | code=BT709_LIMITED_COMPLETE, bt709_triad_complete=True, pix_fmt=yuv420p, color_range=tv, color_space=bt709, color_primaries=bt709, color_transfer=bt709 |
| audio_present | OK | PASS |  |
| audio_codec_aac | OK | PASS | value=aac |
| rhythm_active_frame_ratio | OK | PASS | value=1.0, min=0.5, active_comparisons=443, comparisons=443, sample_fps=5.0, active_threshold_mad=0.35, source=founder_adopted, enforced=False, note=Founder-adopted 2026-12-30: >=50% of 5 fps grayscale comparisons active (MAD>=0.35). enforced=false because the existing qc fixture (3 s 2 fps synthetic testsrc2 + tone in tests/test_m5_evidence.py) measures active_ratio 0.357 and its test asserts overall != FAIL; qc_video still reports the violation as WARN with the measured value. |
| rhythm_static_hold | OK | PASS | value=0.0, max=2.0, account=x-superplay-future-intelligence, source=founder_adopted, enforced=True, note=Longest near-static hold must not exceed account DNA retention.max_static_hold_s. Without account_slug the main QC gate reports NOT_RUN; no fallback is applied there. |
| rhythm_pause_uniformity | OK | PASS | pause_count=10, shortest_s=0.36, longest_s=0.8492, duration_spread_s=0.4892, min_count=3, max_duration_spread_s=0.15, uniform_mechanical_pauses=False, noise_db=-40.0, min_duration_s=0.3, source=founder_adopted, enforced=True, note=Flagged when >=3 silences (silencedetect -40 dB, min 0.30 s) have max-min duration <=0.15 s. |
| rhythm_total_silence | OK | PASS | value=0.0765, max=0.15, total_silence_s=6.795, duration_s=88.8333, pause_count=10, noise_db=-40.0, min_duration_s=0.3, source=founder_adopted, enforced=True, note=Total silencedetect (-40 dB, min 0.30 s) seconds divided by video duration must be <=0.15. |
| project_yaml | OK | PASS |  |
| source_refs_recorded | OK | PASS | value_count=1 |
| caption_srt_present | OK | PASS | path=project://assets/captions/default.srt |
| script_exists | OK | PASS | path=project://script/master.md |
| storyboard_exists | OK | PASS | shot_count=10 |
| real_source_ratio | OK | PASS | value=0.0, min=0.0, evidence_mode=EXPLANATORY, content_type=technical_explainer, real_shots=0, generated_shots=0, note=historical shot-count diagnostic, kept for comparison; the gate is real_source_duration_ratio |
| real_source_duration_ratio | OK | PASS | state=PASS, required=True, value=0.0, min=0.0, real_seconds=0.0, required_seconds=0.0, undeclared_tail_s=0.0, note=capture duration is format-specific; verified claims and source provenance remain separately required |
| source_provenance_complete | OK | PASS |  |
| engine_recorded | OK | PASS | value=pillow-ffmpeg |
| voice_not_silence | OK | PASS | state=SIGNAL_OK_LISTEN_REQUIRED, human_listen=PENDING_FOUNDER_REVIEW, window_ms=100, technical_floor_dbfs=-48.0, coverage_ratio=1.0, reference_active_windows=776, matched_windows=776, video_sha256=b33226fb4633a10afd3c431081c472c7319f7a79d73b3a7820a4eaedc2d3dd69, narration_sha256=fb993fa646b5c1ddf980328bf11083696207d48862d0b569420393d724a8ede9 |
| narration_intelligibility | FAIL | INFO | state=NEEDS_HUMAN, note=Listen to the current final export; energy is not speech or sync evidence |
| subtitle_burned_or_track | OK | PASS | method=easel_burn_bound_to_current_bytes, note=composition evidence, not human visual or sync review |
| real_evidence_present | OK | PASS | value_count=10, from_manifest=10 |
| voice_quality_declared | OK | INFO | voice_provider=minimax_temporary_system_voice/Chinese (Mandarin)_News_Anchor, voice_quality=configured_provider, production_quality_warning=False, note=mechanical/fallback voice keeps the render at READY_FOR_HUMAN_REVIEW; only a human can accept it as production (V1 spec §11) |
