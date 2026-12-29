# ADR-023: Episode compositor policy — HyperFrames full-episode evaluation (Draft)

Status: **Draft — evaluation plan only; no production adoption decision**
Date: 2026-12-27
Issue: [#464](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/464)
Related: [ADR-016](ADR-016-easel-host-adoption.md), [ADR-022](ADR-022-easel-v030-workbench-candidate.md), [MOTION-WORKFLOW-SPEC](../MOTION-WORKFLOW-SPEC.md), [MOTION-AUTHORING-HYPERFRAMES](../MOTION-AUTHORING-HYPERFRAMES.md), archived PR #238 (`origin/refactor/p0-dna-multi-engine` at `0bd3fa61`)

Numbering note: `docs/PRD-EASEL-V030-FOUNDATION.md` §17.1 ("本文需要的决策记录（只提议，不代签）", column "编号（拟）") lists proposed, unsigned ADR-023/024/025 identifiers; its proposed ADR-023 is "采纳 v0.3.0 作为生产引擎：按内容摘要 pin、双引擎并存", and §1.4 says the PRD only proposes new ADRs without signing them. No ADR-023 file existed in `docs/adr/` before this one. This file takes the next existing sequential name after ADR-022; under the repository convention the filename is authoritative, and a later proposed record must not overwrite or implicitly merge with this one.

Collision-check note: the collision is not tracked by `docs/PRD-EASEL-V030-FOUNDATION.md` itself (its open-decisions table still lists "ADR-024 是否独立于 ADR-023" as an undecided Founder item), and no repository script or test enforces ADR identifier uniqueness. It is tracked here as an explicit pre-final-acceptance check: before this Draft is accepted, or before any PRD-proposed ADR is materialized, the numbering must be reconciled and the decision recorded in the PRD or a successor ADR.

## Context

Issue #464 asks whether ContentOps keeps frozen Easel as the sole episode compositor or authorizes HyperFrames as an episode compositor. Archived Draft PR #238 (`refactor/p0-dna-multi-engine` at `0bd3fa618ce999f30e045b08463cff1d23bb68d5`) carried a HyperFrames full-episode path plus templates, a scene-engine contract, a visual QC module and two craft skills. That PR was closed as archived; its artifacts are not on `main`.

The Owner's 2026-12-27 direction on #464 is narrower than an adoption decision: start a standalone HyperFrames full-episode compositor evaluation while the protected production configuration remains on frozen Easel v0.3.0 (`bb3c8ff`). Deliver a Draft ADR and a reproducible local benchmark matrix using rights-clear synthetic or authorized local fixtures. Compare identical short multi-scene inputs, capture versions and exit codes, and label every unexecuted benchmark `NOT_RUN`. Installs, paid or cloud rendering, production routing changes and compositor adoption each need separate approval.

### Binding production authority during the evaluation

`runtime/easel-pins.json` is the pin registry and `runtime/easel.lock.json` is its projection. They currently record:

- `active: v0.3.0`
- commit `bb3c8ff0463f36c202454d74171682ba6e470cb1`
- recorded tree digest `c26fc96a653c0ff25ef3bc7486eee372c81f44e67d5ff2c30f1786c63c7d4ec8`
- v0.2.1 committed as `role: rollback`, not production.

Some older prose is behind that state: `MOTION-WORKFLOW-SPEC.md` §1 still names Easel v0.2.1 as the only compositor, and ADR-016/ADR-022 were written before the v0.3.0 switch. During this evaluation the existing pin registry and the Owner's v0.3.0 statement are authoritative: Easel remains the sole episode compositor. This Draft does not edit the spec, ADRs or engine files. If a later change wants to reconcile those prose statements, that is a separate documentation decision.

### Official sources (DOCUMENTED, retrieved 2026-12-27)

The supplied pages describe HyperFrames itself; none is evidence that this repository ran it:

- Producer README — <https://github.com/heygen-com/hyperframes/blob/main/packages/producer/README.md> (last commit for the file observed at `897faf800bb2ab5a22776838674700229ffc785a`): `@hyperframes/producer` renders a project from Node with `createRenderJob` / `executeRenderJob`; requirements are Node.js 22.19 or newer, FFmpeg and the pinned `chrome-headless-shell` (`npx hyperframes browser ensure` once, or `PRODUCER_HEADLESS_SHELL_PATH`). Formats include `mp4`, `webm`, `mov`, `gif`, `png-sequence` and `hls`; entry defaults to `index.html`. A render server requires a token; the distributed API works on local paths and leaves file movement to the caller; supported formats/fps constraints and `SOURCE_FILE_CHANGED` are documented. The stage order runs compile, probe, video extraction, audio, worker sizing, capture, encode, assemble.
- Rendering guide — <https://github.com/heygen-com/hyperframes/blob/main/docs/guides/rendering.mdx> (file last commit observed at `942ab9a9f42440a5f421928d228e0745ab755577`): the normal local CLI workflow is `npx hyperframes lint`, `npx hyperframes check`, `npx hyperframes render --output final.mp4`. Defaults are MP4, 1920×1080, 30 fps and `looks` quality; MP4 is H.264 4:2:0 by default with an explicit 4:4:4 master option. Docker is optional for a controlled environment; local rendering is the normal path. Render provenance tags (`hyperframes_renderer`, `hyperframes_version`) are explicitly described as unauthenticated diagnostic hints, not proof of origin, and can be stripped. Documented limits/errors include 16 MB per composition HTML, 64 MB total mounted composition HTML, 10,000 mounts, 100,000 copied elements, a default 10-minute compile timeout (`HYPERFRAMES_COMPILE_TIMEOUT_MS`), `COMPOSITION_TOO_LARGE`, `COMPILE_TIMEOUT`, `COMPOSITION_SCRIPT_FAILED`, `COMPOSITION_SETUP_REJECTED`, `RENDER_BLOCKED` and `CAPTURE_PAGE_BUSY`. Cloud rendering is described as a separate path.
- Deploy overview — <https://github.com/heygen-com/hyperframes/blob/main/docs/deploy/overview.mdx> (file last commit observed at `971f1167618f8936ffe77ffdf1a304e24d246787`): every rendering path starts from the same project; the local/CI CLI owns the complete normal pipeline; Producer is for a Node application; Engine is for exact frame capture; HyperFrames Cloud, AWS Lambda, Cloud Run and hosted templates are distinct managed or self-managed paths requiring their own infrastructure/auth. The documented decision order is CLI → Producer → Engine, with cloud/remote chosen explicitly, never inferred.

Repository references that are authoring guidance only, not execution grants: [MOTION-AUTHORING-HYPERFRAMES](../MOTION-AUTHORING-HYPERFRAMES.md) cites HyperFrames `0.10.46`; the motion-handoff contract names `MotionClone 2.0.0 / HyperFrames 0.8.33`; the rendering guide example shows version `0.7.107`. These are different references. None is an evaluation tool revision.

### Observed local state (read-only, 2026-12-27, this worktree)

- Node `v26.15.0`; npm/npx `11.21.3`; FFmpeg and FFprobe `8.1.1`; Python `3.13.15`. Node is above the documented 22.19 minimum; no claim is made about package compatibility.
- `hyperframes` was not found on `PATH`; `chrome-headless-shell` and common Chrome/Edge command names were not found on `PATH`; `PRODUCER_HEADLESS_SHELL_PATH` was unset.
- `runtime/easel-pins.json` and `runtime/easel.lock.json` are tracked here. `.runtime/easel-v030` and `.runtime/easel` are absent from this dedicated worktree.
- Archived #238 paths were enumerated with read-only `git ls-tree` at `0bd3fa61`; no archived file was extracted or executed.

These are host observations only. HyperFrames package revision, pinned browser, local runtime readiness and all render behavior remain `NOT_RUN`.

## Decision (Draft)

### D1 — This record is evaluation-only and makes no compositor decision

This Draft does not decide "Easel-only" versus "HyperFrames compositor", does not conclude parity, does not authorize HyperFrames in production and does not close #464. During the evaluation:

- Easel v0.3.0 at the pin above remains the sole episode compositor.
- No change is made to `engine_registry.json`, `engine_router.py`, `scene_engine.py`, `compositor.py`, `render_hyperframes.py`, templates, skills, production routing, receipt schemas, `production_ready`, `human_review` or publication authority.
- A green evaluation row is evidence about that row only; it is not adoption, production readiness or publication approval.

### D2 — Authorized scope and explicit prohibitions

This change adds only this Draft ADR and its branch-registry entry, after read-only checks. This Draft does not authorize:

- installing or downloading HyperFrames, `@hyperframes/producer`, npm packages, Chrome/headless shell, Docker images, fonts or media;
- `npx` first-run downloads, `hyperframes browser ensure`, telemetry or any online call during a future render;
- HyperFrames Cloud, AWS Lambda, Cloud Run, hosted templates or paid actions;
- real media, real voices/accounts, credentials or provider spend;
- architecture wiring, engine files, templates, skill registrations, registry/runtime changes or edits to the Easel pin;
- executing the benchmark. Any install or actual render requires a separate explicit Owner approval, after which the frozen plan below is executed in an isolated, untracked evaluation workspace.

Any temporary harness or fixture generator needed for an approved evaluation must stay outside tracked repository paths and must not change production code or runtime state. If a future result needs a repository change, it requires its own scoped issue/PR and the repository's tests and gates.

### D3 — Evidence labels and honesty rules

| Label | Meaning | May support a conclusion? |
|---|---|---|
| `DOCUMENTED` | Statement tied to the supplied official source, pinned document commit or repository file, with the claim limited to what that source says | Only as a documented capability/limit, never as observed behavior here |
| `OBSERVED` | Output of a read-only check made in this session, including the git/version checks above | Only for that observed fact at that host/date |
| `NOT_RUN` | No execution, no measurement or no receipt exists | Never; `NOT_RUN` is not a pass and cannot be averaged or inferred |

Every benchmark row starts `NOT_RUN`. A row becomes `PASS` or `FAIL` only with a named command/fixture revision, exit code, raw output digest and measurements produced under the approved run. Unmeasured numbers, the official documentation's example timings and this Draft's thresholds are not results.

### D4 — Fixed inputs, delivery target and tool freeze

The evaluation uses one rights-clear synthetic fixture set, identical for both compositors. It is created only after approval and stored in the untracked evaluation workspace with a manifest recording each file's byte size and SHA-256, the deterministic generator digest and the exact fonts/licenses used.

**Fixture F1 (short multi-scene input):**

- 1080×1920, 30 fps constant frame rate, 12.000 s, 360 frames, three scenes at [0, 4), [4, 8), [8, 12) with hard cuts at 4.000 s and 8.000 s.
- Deterministic synthetic visuals: solid backgrounds, moving geometric shapes and scene markers generated locally; no third-party footage, screenshots, audio, brand assets or real people. Text is rendered with a rights-cleared font recorded in the manifest.
- Deterministic 48 kHz stereo WAV: distinct tone bed per scene plus short click transients at 0.000 s, 4.000 s and 8.000 s; no TTS, provider audio or third-party music.
- Bilingual single-line caption cue table fixed before running: three cues aligned to the scenes, each carrying one Chinese line and one English line. Exact strings, start/end times and language order are identical for both engines.
- All fixture and manifest digests are fixed before the first run; changing a fixture byte requires rerunning every affected row for both engines.

**Fixed delivery target:** MP4, H.264 `yuv420p`, 1080×1920, 30 fps CFR, 360 video frames, 12.000 s ± 1 frame; AAC 48 kHz stereo; bilingual caption cues inside the stated safe rectangle, each line unwrapped; integrated audio loudness −14.0 ± 1.0 LUFS and true peak ≤ −1.0 dBTP at the final deliverable (post-normalization is permitted only when declared and counted in time/resources and applied identically); no clipped samples; no internal filenames, metadata leaks or watermarks. If either engine cannot reach this target with an approved local command, the row is `FAIL`, not silently relaxed.

**Frozen tool and host revisions (must be recorded before any run):**

- Easel: v0.3.0, commit `bb3c8ff0463f36c202454d74171682ba6e470cb1`, tree digest `c26fc96a653c0ff25ef3bc7486eee372c81f44e67d5ff2c30f1786c63c7d4ec8`, runtime path/config, command, and the existing ContentOps receipt identity.
- HyperFrames: exact npm package name/version, tarball integrity/lockfile, resolved CLI/Producer entry, Node/npm/npx versions, FFmpeg/FFprobe builds, pinned `chrome-headless-shell` version/SHA-256 and resolution source. The package revision is **not selected, installed or pinned by this Draft** (`NOT_RUN`); a floating `main`/`latest` or an unpinned browser is not a valid revision. No benchmark starts until the Owner approves the install and all revisions are recorded.
- Same host, OS, power/thermal conditions, clock, display/GPU availability and fonts for both engines; run order recorded and engine order alternated between repeats to reduce order bias. No concurrent heavy jobs.

**Safe rectangle (pre-registered for B2):** caption glyphs remain inside x = 72..1008 px and y = 1152..1730 px, with at least 190 px bottom margin and 72 px horizontal margins; neither the Chinese nor English line may wrap, clip, overlap the other line or overlap scene markers. The same rule is checked on both engines.

### D5 — Checkable local comparison matrix

Each row is executed for both engines with the same fixture F1, same cue table, same measurement procedure and same pre-registered condition. Initial state for every row: `NOT_RUN`.

| ID | Dimension | Repeatable procedure and measurement | Pre-registered PASS condition |
|---|---|---|---|
| B1 | Container, frame count and timing | `ffprobe` streams/format; count decoded/container video frames; verify CFR frame timestamps, PTS monotonicity, duration, scene-cut positions and A/V stream duration delta | MP4 H.264 `yuv420p` 1080×1920, 30 fps CFR, exactly 360 frames, duration 12.000 s ± 1 frame, cuts at 4.000/8.000 s within ± 1 frame, A/V duration delta ≤ 100 ms |
| B2 | Bilingual single-line captions and safe areas | Render/inspect frames at each cue start + 0.2 s, midpoint and end − 0.2 s, plus both cut edges; verify both languages, text correctness, unwrapped single lines, absence outside cues, and pixel geometry against the safe rectangle; retain frame captures/digests and named review | Every cue shows the exact Chinese and English lines in-window, each on one line, inside x 72..1008 and y 1152..1730, no clipping/overlap/wrap; no caption outside its cue; reviewer sign-off recorded |
| B3 | Audio timing and signal | Decode audio; verify stream format, total duration, click onset offsets at 0/4/8 s, gaps/extra audio at cuts, clipping and measured integrated LUFS/true peak; compare final deliverable to target | AAC 48 kHz stereo; click onsets within ± 1 video frame (33.3 ms); no unintended gap/extra audio at cuts; A/V delta ≤ 100 ms; −14.0 ± 1.0 LUFS and true peak ≤ −1.0 dBTP at final; no clipping |
| B4 | Cold/warm runtime and resources | Isolated per-tool work/cache directories; at least 3 cold runs (fresh tool-specific cache/work dir; never delete host caches) and 3 warm runs after warm-up; record exit code, wall time, CPU time, peak process-tree RSS, disk bytes of work/output, GPU usage if observable, command and host load | All runs exit 0 and meet B1–B3; report median and range for cold and warm; no hard speed threshold is invented retroactively; any crash/timeout is `FAIL` |
| B5 | Repeatability on pinned toolchain | Three warm runs of identical fixture/command/tool revision; compute output SHA-256, per-frame decoded hashes and decoded audio sample hashes; compare | All three runs produce identical decoded video frame hashes and identical decoded audio sample hashes; container byte identity is recorded separately and is not silently equated with media determinism |
| B6 | Rights and asset provenance | Fixture manifest (files, hashes, generator, font/licenses); tool/project license and third-party notice inventory; Chrome/FFmpeg license notes; check that no asset is fetched from the network or reused from archived #238 templates | Complete manifest/digest linkage, synthetic or documented authorized rights basis, no network-fetched asset, no unlicensed archived template/skill used; legal clearance itself remains a separate human determination |
| B7 | Receipt lineage | Both runs write an evaluation receipt containing schema id, fixture manifest SHA-256, all tool revisions, exact command, start/end times, exit code, output SHA-256, probe/QC metrics, error code/classification and logical paths only; a fresh reader resolves input → tool/command → output using receipt + manifest alone | Receipt is complete, reproducible, contains no host-absolute path/secret and maps losslessly to the existing ContentOps receipt lineage terms; candidate path must not require changing existing Easel receipts |
| B8 | Digest binding | After a successful output, mutate output bytes and separately mutate a fixture byte in an isolated copy; verify any recorded technical pass/review binding refuses reuse or approval; repeat with unchanged bytes as control | Changed output or fixture digest makes the bound pass/review stale/refused; unchanged bytes remain valid; no path-only or timestamp-only acceptance |
| B9 | Transactional preservation on failure | In an isolated project with a sentinel prior final, receipt and review plus known digests, run deterministic failing cases (missing declared asset; composition/script error or declared failing render input; optional interrupted run where safely reproducible) for both engines; record exit code, error classification, final/receipt/review digests; then fix and retry | Non-zero/classified failure; prior final, receipt and review bytes remain unchanged; no partial output promoted; failure receipt records cause; retry produces a new complete output without inheriting stale review |
| B10 | No online dependencies | With network denied at the host/container/proxy boundary (approved test setup), run the same local command; observe attempted connections/telemetry/auto-download; verify no package/browser/asset fetch | Render completes under denied network with zero successful outbound connections and no download/telemetry requirement; any required online step or cloud fallback is `FAIL`/reported; results are not extrapolated to cloud paths |
| B11 | Rollback and documented limits | Inspect production pins/routing/receipts before/after; confirm no branch code or runtime change; review documented HyperFrames limits (composition 16 MB, mounted HTML 64 MB, 10,000 mounts, 100,000 copied elements, 10-minute default compile timeout, error codes, unsigned provenance tags, cloud/HDR/distributed constraints) against the fixture; write rollback steps | Production pin/routing unchanged; Easel remains sole compositor; rollback is simply keeping/removing the isolated workspace with no production rollback needed; limits/error codes are recorded as documented or measured; no undocumented parity claim |

### D6 — Fair scoring, fallback and stop conditions

- **Scoring is row-wise and pre-registered.** Each engine gets `PASS`, `FAIL` or `NOT_RUN` per row using the same fixture, method and condition; there is no partial credit, weighting, winner-by-average or post-hoc threshold. `NOT_RUN` never counts as a pass. If a row fails for one engine, the other row is still judged only by its own evidence.
- **Gate before any adoption proposal:** B1–B11 must all have executed evidence for the candidate and the baseline; any `FAIL` on a mandatory row blocks an adoption proposal, and missing evidence leaves #464 open. Timing/resource differences are reported descriptively (median/range) unless the Owner pre-registers a threshold before execution. An independent reviewer checks the harness, raw receipts and any exclusion; no failed run is deleted from the record.
- **Fallback:** during evaluation there is no fallback switch and no automatic route to HyperFrames or from HyperFrames to Easel. A candidate failure is recorded as `FAIL`; production remains on Easel v0.3.0. Any future fallback design must be explicit, include requested/actual provider, reason, quality impact and human review, and keep `production_ready: false` until a separate human gate passes; this Draft authorizes none of it.
- **Stop conditions:** stop and report `BLOCKED`/`NOT_RUN` if installation or browser acquisition is unapproved, tool revisions cannot be frozen, network denial cannot be verified, any real credential/paid/cloud asset would be needed, or an attempted run could touch production runtime/templates/registry. Three repeated unresolved failures of the same step stop the evaluation for diagnosis rather than blind retry.

### D7 — Disposition of archived #238 artifacts

All paths below exist only at `0bd3fa61` (archived PR #238), not on `main`. None is restored, modified, copied or used by this evaluation. Sizes/counts were observed read-only from that archived tree.

| Archived path | Observed content | Disposition |
|---|---|---|
| `templates/video/**` (13 files) | `insight-cards/` (index.html, schema.json), `motion-pack/` (index.html, schema.json), `tech-demo-pip/` (index.html, schema.json), `packs/` for `xsp-1024-vertical-capability`, `xsp-fi-doc-chunks`, `xsp-fi-two-column` (pack.json + pack_manifest.json each), and `vendor/gsap.min.js` | **Hold in archive.** Do not port into current templates or use for the evaluation. Any future reuse needs a separate approved design/template task, current-architecture fit review and a rights/license review (notably `vendor/gsap.min.js`). |
| `src/contentops/media/scene_engine.py` | 43,080-byte `BaseSceneEngine`/`BeatSpec`/`RenderedClip` plugin contract importing the archived `engine_router` | **Hold in archive.** No restore or engine abstraction. Any future scene-engine contract needs its own approved ADR/issue; no `engine_registry` or router change now. |
| `src/contentops/media/universal_visual_qc.py` | 25,074-byte engine-agnostic visual/A-V QC gate | **Hold in archive.** Current `qc_video.py`, `qc_visual.py` and existing gates remain authoritative. Any useful checks must be scoped separately with tests and approvals; do not copy silently. |
| `skills/mechanism-choreographer/SKILL.md`, `skills/visual-craft-director/SKILL.md` (the two craft skills) | 4,389-byte and 4,463-byte skills referencing archived engine/template/config/account assets | **Hold in archive.** Do not copy into `skills/`, register or invoke. Future craft guidance needs separate review/rewrite against current main, rights verification and no fabricated evidence. |
| Related archived files: `scripts/render_hyperframes.py`, `tests/test_hyperframes_render.py`, `tests/test_v3a_craft_upgrades.py`, `docs/VISUAL_AUTOPSY_AND_REF_CRAFT.md` | Archived render script, tests and audit/autopsy notes coupled to the archived templates/engine | **Hold in archive.** Not the evaluation harness, not restored, not treated as current facts; any reuse is separate approved work. |

### D8 — Exit, re-review and next action

This Draft stays Draft until the Owner reviews an executed, independently checked matrix or cancels the evaluation. It does not conclude actual parity, does not adopt HyperFrames and leaves #464 open. Re-review is triggered by Owner approval to install/run the benchmark, any completed matrix, any request to reuse a #238 artifact, any proposed pin/route/architecture change, or any failure of the offline/transactional/digest requirements.

After separate approval, the next action is to freeze all revisions in D4, create fixture F1 with its manifest in the untracked evaluation workspace, execute B1–B11 for both engines, attach raw receipts/digests and have an independent reviewer check the evidence. Until then every benchmark row remains `NOT_RUN`.

The #550 Remotion diagnostic provides a worked example of a shared source clock, a fixed-crop frame comparison and a proposed blind viewing task. Its 18-second A/B and two account videos use a different fixture. Use the method to plan the review and record B1–B11 against F1 when approved. [#550 experiment](../../research/animation/2026-12-30-continuous-video-plan.md)

## Consequences

- **Deferred adoption, no runtime change.** This record is evaluation-only: Easel v0.3.0 at `bb3c8ff0463f36c202454d74171682ba6e470cb1` remains the sole episode compositor, and no engine, router, registry, template, skill, receipt or production-routing file changes.
- **Issue #464 stays open.** It stays open pending an Owner-approved execution of all B1–B11 rows for both engines with independent review, followed by an explicit Owner decision; this Draft authorizes neither the run nor adoption.
- **Resource/time cost and `NOT_RUN` boundary.** A future approved benchmark costs an isolated untracked workspace, an approved HyperFrames install with pinned `chrome-headless-shell`, at least 3 cold + 3 warm runs per engine (B4; 3 warm runs in B5), frame/audio inspection (B2/B3) and denied-network testing (B10), with wall time, CPU, RSS and disk recorded but no pre-invented speed threshold. Until that approval, every benchmark row remains `NOT_RUN`; no timing, resource, parity or quality number is claimed, and `NOT_RUN` never counts as a pass.
- **Archived #238 artifact hold.** `templates/video/**`, `src/contentops/media/scene_engine.py`, `src/contentops/media/universal_visual_qc.py` and the two craft skills (`skills/mechanism-choreographer/SKILL.md`, `skills/visual-craft-director/SKILL.md`) remain held in the archive at `0bd3fa61` — not restored, copied, ported or used by this evaluation; any future reuse needs separate approved work.
- **Prose follow-ups (unchanged here).** `MOTION-WORKFLOW-SPEC.md` §1 still names Easel v0.2.1 as the only compositor; reconciling that prose with the v0.3.0 pin is deferred to a separate documentation decision. The PRD-proposed ADR-023 numbering collision is recorded in the header note above as a pre-final-acceptance check.
