# Motion workflow specification

> Last verified: 2026-12-31 — #550 Round 10 cleanup: video main chain and declared Easel engines. The video main chain is the engine-neutral shot spec (HyperFrames 0.10.75 shot-spec render plus FFmpeg compose, with Pillow 12.3.0 + FFmpeg as the independent cross-check and explicit offline fallback); the v0.2.1 Easel rollback engine is retired and only v0.3.0 is declared.
>
> Last verified: 2026-12-27 — The convergence Draft retains one physical narration/visual-slot clock. Explicit `SOURCE` placements and registered, named `ANIMATE` material are not implicit requests to animate again. Legacy auto-planning uses only untyped placements while preserving the original full slot digest; an explicit or retained motion plan cannot overwrite authored placement IDs, registered asset IDs or associated filenames. A missing author-nominated derivative blocks; first make and review the actual local derivative through existing tools. Neither stage names nor read-only edit advice grant rendering/payment rights. Select `motion=none` explicitly where appropriate; no change to preflight defaults. The output stays a derived explanatory visual, not a new fact. Offline test fixtures exercise the actual storyboard and the retained plan; they are not owner-approved production.

[English](MOTION-WORKFLOW-SPEC.md) | [简体中文](MOTION-WORKFLOW-SPEC.zh-CN.md)

> Executable contract for the dual-account video workflow. It records what the
> code actually enforces on `main`, not an aspiration. The root-level
> `VIDEO-WORKFLOW-OPTIMIZATION-PLAN.md` is the Owner's draft; this file is the
> canonical version that code and CI point at. Candidate-only review advice below is not a claim that main enforces a new gate.

> Last verified: 2026-12-27 — Frozen pin and measured source floor checked against the current repository; the candidate
> editorial advice is read-only. Its new checks are NOT_RUN until a final cut can actually be inspected.

## 1. Boundary

- **The video main chain is the engine-neutral shot spec.** HyperFrames 0.10.75
  renders it (`scripts/engine_render.py --engine hyperframes`) and FFmpeg composes
  picture and audio (`scripts/engine_render.py --compose`); Pillow 12.3.0 + FFmpeg
  is the independent cross-check and explicit offline fallback
  (`--engine pillow-ffmpeg`). `engine_registry.py` and `shot_engine.py` stay
  engine-neutral: no default engine is hard-bound and account DNA never selects a
  backend. Remotion 4.0.551 (`remotion-film` + clip templates), Manim 0.22.1,
  Motion Canvas 3.17.2, Huashu Art Motion, Huashu Motion and the pinned Easel
  v0.3.0 in `runtime/easel-pins.json` (the only declared engine since the v0.2.1
  rollback engine was retired on 2026-12-31) remain registered specialty /
  paused-pending-retest engines. The lock is authoritative for the Easel pin, not
  an old installed-runtime receipt. MotionClone and other approved local engines
  can supply authorized shot assets; they do not replace the compositor, merge
  runtimes or grant source rights.
- VIDEO and GRAPHIC_TEXT are separate lines; this spec covers VIDEO.
- No provider spend, credential use, dependency install, upgrade or
  publication is authorized by this spec.

## 2. Delivered contracts

| Contract | Code | What it enforces |
|---|---|---|
| Motion sample gate | `src/contentops/media/motion_sample.py`, `scripts/check_motion_sample.py` | 4–8 s, silent, 1080×1920, H.264/yuv420p, CFR 30 verified from frame timestamps, digest-bound; `TECHNICALLY_CHECKED` still `PENDING_FOUNDER_REVIEW` |
| Motion handoff | `src/contentops/media/motion_handoff.py` | `project://` only, digest-bound MP4, MotionClone 2.0.0 / HyperFrames 0.8.33, project hashes, ≤8 s source window, internal-only rights, all authority flags false |
| Real-source duration | `src/contentops/media/real_source_duration.py`, `scripts/qc_video.py` | Capture-heavy formats and evidence-led account DNA retain the existing ≥70% visible-second floor; explanatory formats may resolve to 0 under the existing `_real_source_floor(project)` policy. That does not waive proof/rights; exclude diagrams, cards, generated and motion renders from capture seconds; overlaps count once |
| Driver QC binding | `src/contentops/easel/driver.py` | `receipts/qc-report*.json` is resolved at plan time via `_step_receipts_ok`; a matching but ungraded or `FAIL` report is not completion |
| Router → brief → M5 | `src/contentops/routing/`, `src/contentops/script/`, `scripts/content_route.py`, `scripts/brief_to_m5.py`, `scripts/m5_production.py` | account DNA → candidate → approved brief → `script/script.json` + claims + source refs; `copy_review.require_if_brief_driven` blocks an unreviewed brief |
| S4 stage policies | `src/contentops/workflow/{audience,duration,copy_strategy,platform,delivery,visual_route}.py` | audience/duration/strategy/platform limits, manual delivery manifest and visual routing; no publication authority |

### Editorial handoff and final-cut review (advisory, VIDEO)

Use the existing opt-in `python scripts/make_content.py check --project <dir> --visual-advice`.
The candidate adds per-selected-shot `edit_review` and a whole-cut `edit_review`
marked `NOT_RUN`. It returns advice only for checked nominations, without
selecting alternatives in production, reading pixels, measuring audio, approving
rights, or changing the existing production gates. An unresolved proof link gets only a
claim/source verification reminder, not effects advice. The new per-shot checks
require one unique, nonblank current cue; missing or ambiguous cues leave the
established material selection unchanged but omit that shot's checks and the
whole-cut advice. If the advisory blocks,
previous shot identities remain but the added editorial checks are withheld.
No need to memorize a stage name:
a host that correctly loads the workflow can translate a natural-language request
to this entry; actual fresh host-session discovery remains a separate acceptance.

- Plan the viewer question and intended conclusion with the existing research,
  creator input and copy approval. Choose each shot for what it needs to show:
  show a real source and the key action/result for a direct observation; use a
  verified source/close-up where it explains a mechanism, and accurate diagrams
  or clearly labeled generated illustrations only as support. A generated diagram,
  recreated interface or abstract example is not an actual run. Do not put one
  visual style, engine, or 3D effect behind every topic.
- For a deliberately linked comparison, preserve the same input, object identity,
  units, scale and conditions, show the changed factor and the actual counterexample
  or result. A conditional comparison hint requires separately nominated, distinct
  source bytes linked to the same claim in the current ledger; passing that link
  check does not establish that the footage actually makes a valid comparison.
  Merely having alternatives is not a comparison.
- Add a cut, close-up, motion or emphasis only when a real declared focus/variation
  or observed event needs it. Keep the source context and evidence readable when
  the spoken/action cue happens. Remove ornamental effects instead of replacing
  missing evidence; at normal speed give the viewer time to read a result. Ask
  whether a viewer can explain what changed, why, and what to do.
- On the eventual rendered artifact, inspect the actual intended horizontal or
  vertical mobile layout, captions and safe areas (including controls and evidence
  under overlays). Inspect normal-speed action/caption sync and the actual speech,
  technical pronunciation, and language meaning. Keep the approved voice/pacing;
  measure loudness and true peak using the existing QC, handle unintelligible
  speech and music ducking where applicable, and do not claim a listening review
  from instruments alone. Use authorized source audio only; silence/no music is
  preferable to an unauthorized asset or unnecessary background layer.
- Preserve independent source/media/approval lineage on one timeline. For a
  failure, keep the last intact output and change only the affected source or shot;
  retry through the existing pinned compositor/recovery path. Re-render the
  affected dependency, re-run current-file QC and obtain any approval invalidated
  by changed artifact/source/voice/subtitle bytes. An advisory, local draw, rendered
  file or playback-success code is never a platform artifact or human PASS.

### Graphic workflow reference

Use `scripts/platform_delivery.py status --output <file>` to inspect the seven
graphic delivery routes. `scripts/graphic_workflow.py status --workflow gzh`
checks the operator's installed GZH contracts against the trusted lock.
`--workflow x` describes the local manual short-post gate. Both commands are
diagnostics. For production steps, follow the [graphic delivery spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md).
Xiaohongshu is part of the video line; there is no `--workflow xhs` image workflow.

## 3. Commands

```bash
python scripts/check_motion_sample.py <sample.mp4> [--sha256 <hex>]
python tests/test_motion_sample.py
python tests/test_motion_handoff.py
python tests/test_real_source_duration.py
python tests/test_s4_stages.py

python scripts/content_route.py accounts
python scripts/brief_to_m5.py --check projects/<slug>
python scripts/m5_production.py projects/<slug>
python scripts/qc_video.py projects/<slug> --video <slug>.mp4
python scripts/qc_visual.py projects/<slug> --video <slug>.mp4
```

A motion handoff has no CLI by design: it is a contract that a caller validates
before placing the asset on the one active timeline. A validated record does not
enter M5 by itself.

## 4. Always / Ask / Never

**Always**

- Keep one manifest and one active asset per placement.
- Bind approval to the artifact and upstream digests; a changed Bundle revokes it.
- Record `production_ready: false` and `human_review: PENDING_FOUNDER_REVIEW`
  until a person signs.
- Keep receipts logical (`project://`, `repo://`), never absolute host paths.
- Register every new `tests/test_*.py` in `.github/workflows/ci.yml`.

**Ask the Owner**

- Any real A/B source clip or third-party derivative.
- Any provider call, spend or credential use.
- Any change to the MotionClone / Easel / media-use pins.
- Any publication or external delivery.

**Never**

- Treat a handoff record as a public-reuse licence.
- Count generated, diagram, card or motion material as real-source seconds.
- Let a technical PASS become a G6 or publication approval.
- Rewrite public history, close an unresolved issue, or delete an archive
  without an explicit decision.

## 5. Blocked work

| Item | Blocker |
|---|---|
| Two real A/B samples | real task recording / reproducible RAG project and rights-cleared source windows |
| Module expansion and full cut | per-account G6 decisions after the samples |
| Publication | separate manual authorization and a real platform URL |
| GZH/XHS integration | rights, not architecture: XHS excludes one AGPL skill; GZH has 45 unlicensed skills |

## 6. Verification

The offline gate is:

```bash
python tests/test_motion_sample.py
python tests/test_motion_handoff.py
python tests/test_real_source_duration.py
python tests/test_s4_stages.py
python scripts/dev_check.py
```

A green run proves the contracts, not that a real sample exists or is usable.
