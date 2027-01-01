# ADR-029: Pin the v2 master-chain capability contract and absorb off-chain best practices without parallel runtimes

Status: **Accepted — Owner directive, 2027-01-01**
Date: 2027-01-01
Issues: [#574](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/574), [#575](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/575), [#576](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/576), [#577](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/577), [#550](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/550), [#561](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/561), [#251](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/251)
Refines: ADR-026 D3 (recipe absorption) and ADR-026 D4 (staged legacy retirement) — adds the machine-readable capability pin and concrete delivery/rhythm gates. Does **not** relax ADR-026 D4's prerequisite for switching `make_content.py` M5 production routing (30 s+ dual-account formal acceptance, currently `NOT_RUN`).

## Context

After ADR-026 made HyperFrames `0.10.84` the sole episode timeline/renderer, two gaps remained:
1. Off-chain engines (Manim, Motion Canvas, Huashu Art Motion, Huashu Motion, Easel rendering) had absorbed ideas on paper, and Pillow + FFmpeg were only partially used for verification. There was no machine-checked capability contract binding which capabilities belong to the master chain or preventing silent version drift.
2. The v2 master chain lacked native math/diagram templates, director camera vocabulary, word-anchor timing, caption keyword highlight and post-render loudness/container/rhythm QC. W2 smoke also proved DOM presence (`data-track-kind="captions"`) is not proof captions render: `.cap` had `visibility:hidden` with only `opacity` tweens, so rendered MP4s had no visible captions.

## Decision

### D1 — Capability profile is the machine-readable pin

`config/media/video-master-chain.json` (schema `contentops.video-master-chain/v1`) is the canonical master-chain capability contract, loaded and validated only through `src/contentops/media/master_chain_profile.py`:
- `load_master_chain_profile()` requires `hyperframes_version` to match both `hyperframes_runtime.VERSION` and `extensions/hyperframes-composer/package.json`; validates numeric/string structure of `audio`, `delivery`, `layout`, `director` and `visual_qc` sections.
- `profile_sha256(profile)` hashes canonical compact sorted UTF-8 JSON and is recorded as `master_chain_profile_sha256` (with `master_chain_schema` and `master_chain_contract_version`) in `receipts/compose-v2.json`.
- `compose_project_v2` validates the profile at start and **re-validates and compares its fingerprint immediately before atomic promotion and receipt write** (`MASTER_CHAIN_PROFILE_STALE` on mid-run drift).

### D2 — Only capabilities absorbed; no parallel runtimes

`assert_master_chain_backend(backend, version=...)` raises `MasterChainProfileError(code="OFF_MAIN_CHAIN_ENGINE")` for every backend other than pinned `hyperframes` (`manim`, `motion-canvas`, `huashu-art-motion`, `huashu-motion`, `remotion`-as-renderer, `easel`, `pillow-ffmpeg`, unknown). Legacy M5 modules are not deleted in this slice (ADR-026 D4 staged cleanup), and nothing in `video_v2_compose.py` / `hf_scene_templates.py` / `master_chain_qc.py` invokes `manim`, Motion Canvas, `om`, `remotion render`, or `assemble_easel`.

Necessity dispositions (full rationale in `research/animation/2027-01-01-offchain-engines-research-and-integration.md` and GitHub #574):
- **HyperFrames `0.10.84`**: sole episode timeline and renderer.
- **Remotion `4.0.551`**: template/component source only; Native HTML+GSAP translation (`title_card`, `annotation_card` vertical stack, `callout_overlay`); `remotion render` never called.
- **Manim `0.22.1`**: runtime/venv/MathTex **not** integrated. Native recipes: `formula_reveal` (`LaggedStart`/staged token reveal + `scaleX` underline highlight) and `derivation` (`Transform` continuity: `shared` anchor stays untweened while steps fade out/in at one focus slot, sequential non-overlapping handoff, final step persists).
- **Motion Canvas `3.17.2`**: runtime/editor/headless-fake **not** integrated. Beat grid (`beat_s`) and word-anchor timing (`anchor_offsets_s` derived from `caption_track` word tokens when passed to `plan_scenes`, `timing_source="word-anchor"` in scene plan), plus caption keyword highlight (`highlight_terms`) on the single HyperFrames captions track.
- **Huashu Art Motion `1.3.2`**: runtime **not** integrated. Director camera moves (`push`/`pull`/`pan`/`hold`, `max_consecutive_push: 2`, invalid explicit move rejected with `V2_CAMERA_MOVE_INVALID`), official safe-area placement, and anti-slideshow rhythm metric concepts (active ratio, blue-purple share) in our own Python implementation.
- **Huashu Motion `0.3.1`**: `om` CLI/runtime **not** integrated. Single-frame pop, static-span, hard-cut/rate and per-second motion curve algorithms implemented from scratch in `master_chain_qc.analyze_frame_series`.
- **Easel `0.3.0`**: render **not** integrated (workbench only per ADR-028). Margin/timeline/focus layout discipline and container/audio checks absorbed into layout and QC rules; no Easel source or AGPL skill code copied.
- **FFmpeg + Pillow**: integrated strictly as delivery/verification/measurement dependencies (not an episode renderer):
  - two-pass `loudnorm` (`linear=true`, filter `TP=-1.9` headroom for AAC overshoot) normalizes audio and re-encodes video with `yuv420p` + frame-level `setparams` BT.709 (`color_space`/`color_primaries`/`color_transfer`) + `+faststart` + AAC 48 kHz;
  - **canonical verification meter is ebur128 via `contentops.media.audio.measure_audio`** (`integrated_lufs` within `−14 ± 1.0 LU` and `true_peak_db ≤ −1.5 dBTP` exact, no silent margin widening); loudnorm JSON is kept only for pass-1 filter parameters and labelled as such;
  - `mp4_atom_offsets` streams top-level ISO BMFF headers to prove `moov < mdat` (never trusts `+faststart` flag alone) and `loudnorm_delivery_args` sets BT.709 tags;
  - Pillow `getbbox` with a 1.0em-per-CJK-glyph floor measures text widths; `plan_scenes` shrinks `font_size_px` into safe budgets and **every template honours `font_size_px`**.

### D3 — Hard gates vs suggested visual rhythm thresholds

Before `final/<slug>.mp4` changes, bytes are copied to `final/.staged-<pid>.mp4` and **all QC runs on those exact staged bytes** (zero copy between QC and rename):
- Hard gates: pre- and post-normalization full-stream decode (`_decode_check_ok`), ffprobe width/height/duration within `duration_tolerance_s` (`0.5 s`), loudness/TP via ebur128, codec/pix_fmt/BT.709/audio sample rate, `moov < mdat` faststart, and `visual_qc` measurability (missing frame series / `NOT_RUN` fails closed, never treated as PASS).
- Atomic promotion is `os.replace(staged_final, final_path)` after a post-QC profile re-check; post-rename `sha256(final)` must equal `sha256(staged_qc)`. On any failure, old `final/` and prior `compose-v2.json` stay byte-identical and `receipts/compose-v2-qc-failed.json` is written with `promoted: false`.
- `visual_qc` thresholds carry `source: "suggested"` and `hard_gate: false` because #561 E10/E11 thresholds are still awaiting Owner ratification and 30 s+ real-content calibration. Under `hard_gate: false`, a measured miss produces `ADVISORY_FAIL` (recorded in receipt, non-blocking); `hard_gate` remains `false` until #561 is decided. When an operator explicitly sets `hard_gate: true`, only `state == "PASS"` is accepted.

### D4 — Official safe area and caption visibility pin

Layout safe area uses the official HyperFrames `0.10.84` three-platform intersection (`tiktok` + `reels` + `shorts` in `safeAreas.js`): `y ∈ [288, 1248]`, left `≥120 px`, right `≤888 px` above `y=840` and `≤780 px` at/below `y=840` (profile `layout.source` cites this official source). `title_card` defaults to a single headline hook without repeating `caption`/`narration` into kicker/subline (explicit `kicker`/`subline` props still supported); `annotation` defaults `note` to empty rather than duplicating narration. Caption cues are revealed exclusively via `opacity` (`visibility:hidden` is forbidden in `.cap` CSS and cue tweens). Every episode render still uses one continuous narration `<audio>`, one paused GSAP timeline (`window.__timelines["episode"]`), and keeps `production_ready: false`, `publish_authorized: false`, `human_review: PENDING_HUMAN_REVIEW`.

## Consequences

- One deterministic master-chain capability set with a receipt-bound fingerprint; a config edit changes `master_chain_profile_sha256` and can never hide behind an old receipt.
- Off-chain engines enrich the master chain as recipes, vocabulary, QC algorithms and verification dependencies — never as competing renderers or clocks.
- Verified offline end-to-end with real HyperFrames `0.10.84` check + Chrome render and real FFmpeg/ebur128 gates without paid API calls; measured evidence and remaining `NOT_RUN` items are recorded in `research/v2-master-chain-capability-smoke-2027-01-01.md`.
- Legacy M5 routing (`make_content.py run` → `assemble_easel.py` and legacy clip backends) remains on its staged-migration track until ADR-026 D4's formal 30 s+ dual-account acceptance passes; `legacy motion_backend.py` preflight contracts are intentionally unchanged in this slice.
