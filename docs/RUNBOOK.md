# Runbook

> Last verified: 2027-01-01 on branch `feat/video-chain-v2-consolidation` (ADR-030, Issue #579): retired engines (Manim, Motion Canvas, Huashu Art Motion, Huashu Motion) removed from host and repo; M5 motion is Remotion-only (or `none`), M5 preflight checks `qc_visual.py` + motion decision (no Huashu `film_gate`), visual gate uses native `evaluate_visual_report`; 204 suites enumerated.
> Last verified: 2027-01-01 on branch `feat/574-master-chain-capability` (Spec #574, ADR-029; Refs #550 #556 #561 #251): added `config/media/video-master-chain.json` + `master_chain_profile.py` (`profile_sha256` bound into `compose-v2.json`, `OFF_MAIN_CHAIN_ENGINE` guard, pin checks against `hyperframes_runtime.VERSION` and npm `package.json`); `hf_scene_templates.py` adds `formula_reveal`/`derivation` (Manim recipe semantics, shared anchor untweened, non-overlapping Transform handoff), official safe-area layout and `font_size_px` budgets measured via Pillow `getbbox` + 1.0em CJK floor; `plan_scenes` adds camera moves (max 2 consecutive `push`), optional `caption_track` word anchors (`timing_source=word-anchor`) and per-scene `highlight_terms` on the single captions track (W2 `visibility:hidden` caption bug fixed); `master_chain_qc.py` adds two-pass `linear=true` loudnorm with canonical ebur128 verification (`measure_audio`, target −14±1 LUFS, TP ≤ −1.5 dBTP exact), `yuv420p`/BT.709/`+faststart` (`moov<mdat`) checks, pre/post full decode and duration checks on the exact staged `final/` bytes, and self-written rhythm metrics (`source: suggested`, `hard_gate: false`, `ADVISORY_FAIL` never sets `production_ready`). Local zero-paid 15.1s five-template real render smoke passed (`hyperframes check` `state=OK` with 0 errors in all 7 domains; ebur128 −19.9→−14.0 LUFS, TP −1.8 dBTP; `moov=32 < mdat=17140`; SHA match; captions pixel-verified). Details in `research/v2-master-chain-capability-smoke-2027-01-01.md` and ADR-029. Legacy M5/`make_content.py run` cutover stays staged per ADR-026 D4; 30 s+ dual-account formal run and human review remain `NOT_RUN`. See the v2 section note on `master_chain_profile_sha256` and `audio_qc`/`delivery_qc`/`visual_qc` receipts.
> Last verified: 2026-12-31 on branch `feat/video-chain-v2-consolidation` (base `main` @ `f229bd4b`): ADR-026/027/028 recorded — HyperFrames 0.10.84 is the single episode render line (`src/contentops/workflow/video_v2_compose.py` + `scripts/render_video_v2.py`; Remotion templates are component source only, no `remotion render`; Easel retired from rendering and kept as the native loopback workbench via `scripts/easel_workbench.py`); MiniMax subscription `asr-1.0` with a human-signed policy (`scripts/asr_authorize.py`, `asr_policy.py`) replaces the unconditional `ONLINE_ASR_BLOCKED` and `produce-video` routes through `make_content.py run --mode STRICT`; QUALITY-STANDARD corrected (evidence floor by DNA/content type) plus the `contentops.media.aigc_disclosure` manifest; legacy render entries removed (`render_film.py`, `animation_preview.py`, `build_motion_film.py`, code-animation sample driver/packager/split, `huashu_motion.py` CLI and `media/huashu_motion.py`); 207/207 suites enumerated in `config/ci/test-suites.json`. Offline verification only: the 30 s+ live account run, live renders, platform delivery and provider egress remain `NOT_RUN`. New entries: `render_video_v2.py` (HyperFrames v2 master chain), `asr_authorize.py` (human-signed MiniMax ASR project policy), `easel_workbench.py` (native loopback workbench launcher); `render_film.py`, `build_motion_film.py` and `animation_preview.py` retired.
> Last verified: 2026-12-30 — `scripts/check_platform_status_sync.py` now defaults `--strategy-root` to `<repo-root>/strategy` after consolidating `X-SuperPlay-Strategy` into `strategy/` (PR #553); read-only OSS capability/diagnostics commands and the Phase 2 default-OFF boundary are documented below (PR #566).
> Last verified: 2027-01-01 — `scripts/check_platform_status_sync.py` now defaults `--strategy-root` to `<repo-root>/strategy` after consolidating `X-SuperPlay-Strategy` into `strategy/` (PR #553); read-only OSS capability/diagnostics commands and the Phase 2 default-OFF boundary are documented below (PR #566).

[English](RUNBOOK.md) | [简体中文](RUNBOOK.zh-CN.md)

**When authoring motion:** choose one local [timeline guide](MOTION-AUTHORING-HYPERFRAMES.md) via `python scripts/skill_route.py --authoring hyperframes --stage timeline`, or one [React clip guide](MOTION-AUTHORING-REMOTION.md) via `python scripts/skill_route.py --authoring remotion --stage react-clip`. `--no-authoring` skips reading; `GUIDE_READ` does not check host discovery, certify runtime readiness or permit execution. Still `NOT_RUN`: real-host skill discovery, a consumed artifact from two live hosts, and visual review.

> Real executable commands. Derived from actual script behavior, not assumptions.

## Current operating boundaries (condensed)

These active rules replace the former stacked verification log; the numbered sections below remain the authoritative commands.

- **Packaging and environment.** `pyproject.toml` and `requirements.txt` declare the core dependencies (Pillow, PyYAML, `pyJianYingDraft==0.3.1`, pytest; optional track extras live in `pyproject.toml`). `doctor.py` checks Python, Node, FFmpeg/ffprobe, git, the Easel checkout, repo layout, the Python package, track readiness and credential-file existence (existence only). On Windows run `powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1` (§0–§1).
- **M5 motion preflight.** Preflight resolves the motion backend once into `receipts/m5-preflight.json`; `stage_motion` consumes that record and fails closed with `MOTION_PREFLIGHT_REQUIRED` / `MOTION_PREFLIGHT_STALE` when it is missing or stale. `skip_compose` with an effectively unset backend stays compatible, the Huashu probe is skipped when motion is disabled, unset or non-Huashu, and the CLI is unchanged (offline only).
- **Authoring bridge (Draft #423).** In a fresh router video project, nominate registered local files by shot ID through `script/lines.json` `visual_shots` and `script/asset-map.json`, keeping every narration cue and ordered placement. Explicit A/B plans declare roll, visual purpose, `SOURCE` plus `evidence_need`, or an `ANIMATE` explanation derivative with `motion_asset_id`; a proof must match the cue's current claim/source and a real visual — generated or known stock media is never proof. Unimplemented trims, native audio and the unintegrated stock-selection path stay blocked. Check both authored and actually mounted visuals, including raw intake and known byte/path aliases. Changing an authored list or bilingual caption after conversion makes the projection stale (even without a bridge receipt): reconvert in a new reviewed run and never overwrite an approval. Raw refresh cannot rewrite explicit visual/caption authorship; `ANIMATE` cannot rename its still source or mount a static picture. A missing nominated derivative is a stop, not permission to create or overwrite one; prepare and review the actual derivative. If every placement uses registered authored material, the existing explicit `motion=none` mode may be chosen; the legacy auto renderer consumes only untyped placements. A transferred or renamed preview asset keeps its known origin by receipt and digest: distribution requires an existing named rights review carrying the current `asset_sha256`, `distribution_authorized: true` and the exact review file digest in `rights.review_evidence_sha256`. These checks acquire no rights, call no provider and verify no platform production.
- **Caption and readability authority.** Old bilingual sidecar receipts must be regenerated against the unified measured-caption and readability authority, not treated as current; review the actual material with `make_content.py check --visual-advice`.
- **Audio, rights and intent.** Existing audio is not a newly enabled public provider; a real owner/source/voice review is still required. Official HyperFrames opt-outs are set, which is not network isolation. A recorded no/no bookend decision conflicts with any explicit provider, clip or affirmative avatar flag; the effective decision and the current intent bytes bind the cache, and unsafe intent paths refuse before reading. Legacy no-intent diagnostics are unchanged. ASR egress/cost authorization (#441), compose project lock/crash recovery (#442) and the operator BGM library (#438) commands coexist; authoring-guide metadata records license/cost/fallback and the loaded guide SHA-256.
- **H3 avatar and pronunciation.** A non-TTY H3 enable without a valid receipt fails closed with `AVATAR_CONFIRMATION_REQUIRED`; `--avatar-confirmation-receipt` relative paths resolve against the project. `--check-pronunciation` synthesizes nothing and reports `real_voice_synthesis: "NOT_RUN"` and `real_audio_acceptance: "NOT_RUN"`; a pronunciation plan is refused before asset import, preflight, brief preparation or any stage until a current named `HUMAN_LISTENING` local review exists (offline contract tests only).
- **Visual evidence advice.** Opt-in `python scripts/make_content.py check --project <dir> --visual-advice` is read-only, never approves or renders, exits 4 on a blocked advisory, and `production_gates_ok` preserves the original preflight. Annotate each reviewed `visual_shots` entry (or `lines` when none exist) in `script/script.json` with `evidence_need` = `direct_observation` or `explanation`, plus registered `candidate_asset_ids` or the authored `motion_asset_id` / `asset_id`. Git behaviour can use a current screenshot and a mechanism a diagram; bad explicit choices block rather than switch, unmarked placements keep their prior behaviour, and suggestions never grant use. During M5, a shot with this need and a nominated asset is checked before narration; the emitted storyboard must retain that exact asset and its current local evidence/rights, and an explicitly named future motion derivative for an explanation is checked at storyboard time. The local report compares registered files, hashes and rights records; it cannot authenticate what a picture shows or license publication. An intact preview-only file shows `VISUAL_LOCAL_PREVIEW_ONLY`, not a prompt to promote it by changing its type. No approval, render or file update.
- **Graphic visual evidence.** A current brief that declares `visual_evidence_required` enforces the per-image role/origin/ALT/AIGC/rights/placement contract and binds image and rights-document bytes into copy approval and receipts (`visual_binding`); handoff requires a bound receipt, and an unbound local receipt is `RECONCILE_DELIVERY`, never promoted. The Studio preview check normalises Windows newlines. Live platform delivery remains `NOT_RUN`.
- **QC and subtitle evidence.** Technical QC receipts bind the measured video SHA-256; unchanged bytes stay current, same-path replacement or legacy path-only receipts are stale, a mutable input or a failed QC process cannot promote an old PASS, and fresh QC on current bytes restores validity (assembler atomicity is separate, #319). If composition is interrupted, reuse the last intact output instead of trusting a partial file; if the named video differs from `graded_video_sha256` (or the receipt predates it), run QC on the current file before resuming. If `BGM_AUDIO_SPAN_INCOMPLETE` blocks compose, inspect voice/native/BGM input timing and rerender; never fill the end with silence. A legacy or non-M5 storyboard without `receipts/narration.json` keeps a passing `voice_not_silence` signal check marked `PROVENANCE_UNVERIFIED`; a present corrupt, missing-source or SHA-mismatched receipt still fails closed. M5 validates per-line subtitle intervals in one lane with 80% coverage; final QC accepts only a matching decoded subtitle track or version-bound Easel burn evidence bound to current SRT/ASS and MP4 bytes, from `compose.json` or an output-bound sidecar.
- **X delivery and learning.** `--new` accepts `--post-format text|image` (image is the legacy default); a text package has no image/ALT step, image posts still require genuine PNG/JPEG plus ALT. `--package` never posts, and only a human-confirmed X status URL can be recorded by `--mark-published`. `x_deliver.py` dry-run keeps `x-article-sync.md` ephemeral and execute refuses an orphan source without a receipt. Supported X learning entries are `x_learning_loop.py analyze` for offline post metrics and `x_experience_ledger.py` for the private ledger. X policy: the Strategy canonical SOP and registered account DNA apply; source metrics and publishing still require human verification.
- **ASR boundary.** Account-bound automation does not proceed using missing ASR evidence, and a configured credential is not permission to transmit narration.
- **Graphic canonical entries.** Canonical commands are `graphic_brief.py`, the seven `*_deliver.py` entries and `x_longform.py`; `graphic_deliver.py` and `platform_delivery.py dispatch` are fail-closed, and `graphic_daily.py plan` is read-only. WeChat entries are `gzh_brief.py`, `gzh_deliver.py` (stops at draft, never mass-sends) and `codex_imagegen.py` (hidden subprocesses); `wechat_draft.py` routes dual credential slots (`WECHAT_1_*` / `WECHAT_2_*`). Also provided: `batch_deliver.py --manifest`, `creator_grill.py`, `graphic_image.py`, the `scaffold` / `handoff-review` / `metrics-review` preview/confirm flows, `copy_review.py --batch` (includes `x` and co-signs eligible research) and the audited retry `draft_attempts.py supersede`. `--account` / `--expect-account` identity checks, `platform_delivery.py auth`, `juejin_deliver.py --reconcile-draft` and the `gzh_workflow_run.py` / `x_longform.py --sync-draft` forwarding entries are described in §5.7. The 2026-12-24 batch code changes were not runtime-tested; live platform identity and readback remain unverified.
- **Dev gate and runtime safety.** `dev_check.py` labels each check `repo` or `host_specific`, prints skipped host/environment-blocked parts as SKIP (never a pass), accepts `--json`, and ends a clean run with explicit passed/failed/skipped and executed counts. Standalone skip-capable suites use `scripts/test_harness.py`: skips print `K passed, S skipped, 0 failed (E of N executed)` and zero executed prints `NOT_RUN`, never `All N passed`. `check_skill_references.py` reads a worktree-local `.agents/skills` store before `~/.agents/skills`, both read-only, and reports `[SKIP] host skill store scan` when no store exists. `easel_engine switch` keeps active/role coherent and refuses alias/overlap roots; `easel_host` defaults to the active engine tree (`.runtime/easel-v030`) and blocks lock mismatch or alias/overlap roots; M5 preflight blocks before high-cost stages when required runtimes are missing (synthetic fixtures only).
- **Platform route.** Use `platforms.py route`, project adaptation, STRICT production, then `video_deliver.py plan/pack` for just the selected platform, with this episode's signed `script/platform-copy.json`; see [the platform matrix §4](DUAL-LINE-PLATFORM-MATRIX.md). Local packaging is not account access.
- **OSS read-only interfaces and default-OFF extensions.** `platform_matrix.py`, `dual_draft_view.py`, `diagnostic_bundle.py`, `content_breakdown.py`, `gzh_m1_readiness.py`, `easel_handoff_audit.py` and `extensions_status.py` (also via `contentops.py matrix|diagnostics|breakdown|handoff-audit|gzh-readiness|extensions|ops`) are read-only, with no network, no credential reads and no writes (§0.1). The 7 Phase 2 extension interfaces are `default_enabled=false`; enabling needs separate explicit Owner approval plus a scoped, unexpired `ExtensionApproval`; each publishes risk/rollback steps and stdlib-only license boundaries; design approval never enables anything and live actions remain `NOT_RUN`.

**Pick a source for what the viewer needs to see.** If several nominated, checked files fit the beat, the read-only advice includes their IDs and routes under `other_eligible_materials`. A mechanism may default to a diagram; for a demonstration, nominate the actual recording, screenshot or document and show the observed result before the narration moves on. For a comparison, keep both sources at the same scale and their values visible. Mark one explicit `asset_id` to choose a different eligible file; it is never silently replaced. A generated illustration explains but is not proof; separately authorized stock is context only. The advice does not search, download, generate, license or approve media. If the material is missing, collect the first-party source or use the existing rights-reviewed intake rather than running an image provider implicitly. Keep one emphasis for the actual turning point, then show the viewer what to do for each outcome. See [the PDF/OCR comparison](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/290#issuecomment-8119028911). An intact preview-only file shows VISUAL_LOCAL_PREVIEW_ONLY, not a prompt to promote it by changing its type.

For the shortlisted material, read the [motion workflow specification](MOTION-WORKFLOW-SPEC.md) alongside the actual rendered cut. Treat its shot-level review questions as things to check, not a completed review. Make the audience’s question visible, show the real source when it supports a claim, and test whether a viewer can explain the counterexample on a phone. Reflow a vertical edition instead of cropping the landscape evidence; change monitoring level without changing the approved pace. The command still does not render, grant rights or authorize publication.

## 0. Environment check

```powershell
python scripts/doctor.py
```

Checks: Python ≥3.10, Node ≥22, FFmpeg, ffprobe, git, Easel checkout (v0.3.0 active; v0.2.1 rollback), repo layout.

Expected: all OK. If Easel checkout fails, run bootstrap (§1).

## 0.1 Read-only OSS capability and diagnostics commands

All commands below are local, read-only and offline: no network, no credential
reads, no file writes; output goes to stdout. `scripts/contentops.py` exposes
equivalent delegated subcommands (arguments forwarded unchanged; working
directory is the repository root):

```powershell
python scripts/platform_matrix.py --json                     # contentops.py matrix --json
python scripts/dual_draft_view.py --json                     # contentops.py ops --view dual --json
python scripts/diagnostic_bundle.py --json                   # contentops.py diagnostics --json
python scripts/content_breakdown.py --srt <file> --json      # contentops.py breakdown --srt <file> --json
python scripts/content_breakdown.py --asr-segments <file> --json
python scripts/gzh_m1_readiness.py --account x-superplay-1024 --content-version v1 --json
python scripts/easel_handoff_audit.py --json                 # contentops.py handoff-audit --json
python scripts/extensions_status.py --json                   # contentops.py extensions --json
```

`content_breakdown.py` accepts a local SRT file (`--srt`) or a bounded,
non-symlink local ASR segments JSON file (`--asr-segments`, real `asr_local`
`{start_ms,end_ms}` or legacy `{start,end}`); online ASR and OCR are not used
(OCR stays disabled by default and requires explicit authorization).
`gzh_m1_readiness.py` answers only for one account and never authorizes
publication or mass send. `easel_handoff_audit.py` reads the pinned identity
dynamically from `runtime/easel-pins.json` and refuses `gzh-design` (AGPL).

`extensions_status.py --json` lists all seven Phase 2 default-OFF interfaces
(`readonly_mcp_write`, `auto_publish`, `multipost_bridge`, `online_scraper`,
`auto_reply`, `proxy_fingerprint`, `outbound_alerts`) with their
`risk_summary`, `rollback_steps` and `license_boundary`. All are
`default_enabled=false`. Enabling any interface requires separate explicit Owner
approval, and every use still requires a scoped, unexpired `ExtensionApproval`
(`approved` strictly `True`; `approver`, `platform`, `account`, `action` and
`data_scope` non-empty strings; `expires_at` an ISO-8601 timestamp with an
explicit timezone offset; platform, account and action must match the request
exactly). Approving a design never enables an interface; live actions
remain `NOT_RUN`. See [OSS capability interfaces](OSS-CAPABILITY-INTERFACES.md).

## 1. Bootstrap (first time or after cleanup)

```powershell
powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1    # Windows
bash scripts/bootstrap.sh       # WSL/Linux
```

If Easel runtime is missing/broken:

```powershell
python scripts/resolve_easel.py --bootstrap
```

Acquisition ladder: git clone (Strategy A) → release archive (Strategy B) → BLOCKED.
Bootstrap targets the active engine's declared pin root (v0.3.0: `.runtime/easel-v030`)
and fails closed before moving anything if that root collides with another declared
engine such as the v0.2.1 rollback at `.runtime/easel`, or traverses a symlink/junction
alias. `bootstrap.ps1` and `bootstrap.sh` run their toolchain and lock-file checks
first, then delegate to `resolve_easel.py --bootstrap` and propagate its exit code,
so both entrypoints share the same guard.

## 2. Verify Easel runtime

Which engine is production is a registry fact, so start there:

```text
python scripts/easel_engine.py show
```

Expected (2026-11-15): `active: v0.3.0`, with `v0.2.1` listed as the rollback tree.

Verify the active engine. This compares the tree against the pinned upstream tree
and, for an instance that carries declared tuning, against the overlay record
instead — the strongest proof available, and the method used is reported:

```text
python scripts/easel_engine.py verify v0.3.0
```

Expected: `VERIFIED · matched: 1071 · recorded_at: runtime/easel-runtime-v0.3.0.json`

Offline resolution (no network), with per-engine provenance:

```text
python scripts/resolve_easel.py --offline
python scripts/resolve_easel.py --offline --engine v0.2.1
```

### 2.1 Install another declared engine (never downloads)

```text
python scripts/easel_engine.py install v0.3.0 --from <prepared-tree>
```

Every file is compared with `runtime/easel-workbench-upstream-tree.json` (or the
overlay record, for tuning) before anything is copied, and an existing non-empty
target is refused. A refusal leaves no partial tree.

### 2.2 Move the production engine, and undo it

```text
python scripts/easel_engine.py switch v0.3.0 --dry-run   # report only
python scripts/easel_engine.py switch v0.3.0             # verify, then write
python scripts/easel_engine.py switch v0.2.1             # rollback
```

`switch` verifies the target *before* it writes, then updates
`runtime/easel-pins.json`, re-derives `runtime/easel.lock.json` and appends to
`runtime/easel-engine-switch.json`. The target engine becomes `production` and
the previous production engine becomes `rollback`, so `active` and `role` stay
coherent. A target that is not installed, that fails verification, or whose
install root traverses a symlink/junction alias, resolves outside the repository
or overlaps another declared engine root (including `.runtime/easel`) is refused
and nothing changes. Then re-render a golden project and
compare its sha256 — the 2026-11-15 switch left `projects/m5-easel-pin` byte-identical.

### Local subtitle size

Use `python scripts/assemble_easel.py <project> --workbench-runtime --sub-size 42` for a per-render SRT/shot-caption base size in canvas pixels (42 is an example, not a universal recommendation). Omitting it keeps 5% of the short edge; explicit values range from 1 to one quarter of that edge, with existing long-cue fitting unchanged. Edit authored ASS directly; combining it with the override is refused. Inspect the longest cue and any baked-in lower-third text at the target width: font size alone cannot establish readability or clearance.

## 3. Create a new project

```powershell
python scripts\new_project.py --slug my-video --title "My Video Title"
```

Creates: `projects/my-video/` with `project.yaml` and standard subdirs.
Refuses to overwrite existing project.

## 3.1 Pre-copy research gate (required before any copy)

Every piece needs a signed research package before `script/master.md` or
`02_draft/draft.md` exists. Contract `contentops.precopy-research/v1`; see
[PRECOPY-RESEARCH.md](PRECOPY-RESEARCH.md).

```powershell
python scripts\preresearch.py init --project projects\my-video
python scripts\preresearch.py intent --project projects\my-video
# Read the project, verify authoritative sources, fill the four written artifacts.
python scripts\preresearch.py check --project projects\my-video
python scripts\preresearch.py approve --project projects\my-video `
  --reviewer "Your Name" --opinion "Read the diff and verified the sources" --confirm
```

`check` exits 4 while blocked. `approve` requires a named reviewer, a written
opinion and `--confirm`; there is no `--force`. Editing any research artifact
after signing makes the receipt `STALE`. This is the 8th VIDEO / 6th
GRAPHIC_TEXT gate in `production_gates.py`, and `copy_review.py --approve`
refuses to record a copy decision without it. Direct `m5_production.py` /
`produce_video.py` runs remain diagnostic and outside the gate, as before.

## 4. Prepare source assets

Place real evidence in:

```
projects/my-video/
  sources/
    screenshots/    ← PNG/JPG of GitHub, UI, results
    diagrams/       ← architecture/comparison diagrams
    recordings/     ← screen recordings (optional for V1)
    documents/      ← text excerpts, release notes
```

Author the script:

```
projects/my-video/
  script/
    master.md        ← master script (human-authored or LLM-drafted + corrected)
    storyboard.json  ← per-shot structure with provenance
```

## 4.1 Stable production entry (required for real production)

`produce_video.py` and `m5_production.py` are low-level/diagnostic paths. They
do not require an account, an approved copy, an asset shortfall decision or a
bookend decision. A run that skips those steps still renders, but silently
degrades to Windows SAPI, no digital human and
`receipts/motion-stage.json: NOT_CONFIGURED`.

Use the single stable entry. It asks seven gates, records the answers, and writes
the load-bearing `account_slug` block that makes account DNA drive the cloned
voice, the avatar defaults and the Remotion motion backend (or `none`):

```powershell
# 1. Answer the gates. --interactive asks: account, what to do when assets are
#    insufficient (including MiniMax consent), H3 intro/outro, narration voice,
#    motion backend, and the named reviewer.
python scripts\make_content.py answer --project projects\my-video --interactive

# 2. Sign copy review separately; the wrapper never signs on a human's behalf.
python scripts\copy_review.py projects\my-video --approve `
  --reviewer "Your Name" --opinion "Reviewed the narration" --confirm

# 3. Verify all eight VIDEO / six GRAPHIC_TEXT gates (exit 4 when any is open).
python scripts\make_content.py check --project projects\my-video

# 4. Produce only after check is green; run refuses to call the producer otherwise.
python scripts\make_content.py run --project projects\my-video --mode STRICT
```

Gates: `account`, `copy_review`, `evidence_links`, `asset_sufficiency`,
`avatar_bookends`, `style_audio`, `runtime_readiness`, `precopy_research`.
Receipts: `receipts/production-intent.json`, `receipts/inputs-bootstrap.json`
and `receipts/make-content.json`.

### HyperFrames v2 master chain, ASR policy and native workbench (ADR-026/027/028)

```powershell
# HyperFrames v2 master chain: no Easel render, no ASS/SRT burn.
python scripts\render_video_v2.py --project projects\my-video --slug my-video --workers 2 --quality draft

# Sign the project MiniMax ASR egress policy (named human, required expiry).
python scripts\asr_authorize.py --project projects\my-video --reviewer "Your Name" --expires-at 2027-01-31T00:00:00Z --confirm
python scripts\asr_authorize.py --project projects\my-video --check

# Native Easel workbench on loopback only (workbench role, never a renderer).
python scripts\easel_workbench.py status
python scripts\easel_workbench.py serve --port 7864 --runtime auto
```

`render_video_v2.py` writes `receipts/render-v2-cli.json` and keeps
`production_ready: false` / `publish_authorized: false`. `asr_authorize.py --check`
re-validates the signed policy offline; expiry is always compared with current UTC
time. The workbench binds `127.0.0.1`/`localhost` only. `render_film.py`,
`build_motion_film.py` and `animation_preview.py` were retired with the old render
entries.

Master-chain capability pin and delivery QC (ADR-029): the chain loads
`config/media/video-master-chain.json` (HyperFrames `0.10.84` pinned against both
`hyperframes_runtime.VERSION` and npm `package.json`) and records
`master_chain_profile_sha256` in `receipts/compose-v2.json`; editing the profile
mid-run blocks promotion. Candidate MP4 is staged at `final/.staged-<pid>.mp4` and
verified before `os.replace` into `final/<slug>.mp4`: two-pass `loudnorm` + AAC
re-encode followed by ebur128 `measure_audio` checks (`−14±1 LUFS`, `TP ≤ −1.5 dBTP`),
`yuv420p` + BT.709 three tags, `moov < mdat` (`+faststart`), full decode and duration
checks. `visual_qc` thresholds are `suggested` (`hard_gate: false`): a measured miss
writes `state: ADVISORY_FAIL` without setting `production_ready: true`. Any failure
leaves prior `final/` bytes and `compose-v2.json` untouched and writes
`receipts/compose-v2-qc-failed.json`. Local mechanism smoke (no MiniMax egress) was
verified on 2027-01-01 (`research/v2-master-chain-capability-smoke-2027-01-01.md`);
30 s+ dual-account live acceptance remains `NOT_RUN`.

- `answer` also materialises `00_brief/evidence-pack.json` and
  `sources/source-refs.json` from `project.yaml`'s `source_refs` (or, for a
  GRAPHIC_TEXT project, from the draft's citation links). Without the latter
  `stage_motion` blocked and the film fell back to static cards.
- `stage_script` now writes one markdown citation (a title plus a followable
  url) per claim into
  `script/master.md`, and `evidence_links` counts them.
- `runtime_readiness` fails when a chosen capability cannot execute on this
  host: `MINIMAX_SUBSCRIPTION_KEY` / `MINIMAX_API_KEY` for the cloned voice,
  for account-bound ASR a valid, unexpired project MiniMax ASR policy
  (`receipts/asr-egress-authorization.json`) plus `MINIMAX_API_KEY` —
  `MINIMAX_ASR_AUTHORIZATION_REQUIRED` when either is missing, checked offline
  with no network call (ADR-027), native visual QC script presence and
  `sources/source-refs.json` for motion, and `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK`
  for a local BGM track.
- `--asset-policy minimax-authorized` is refused at `answer` time while ADR-014
  holds or no subscription key exists, instead of recording an option that can
  never pass.
- GRAPHIC_TEXT gets its own six gates (`account`, `copy_review`,
  `evidence_links`, `asset_rights`, `runtime_readiness`, `precopy_research`);
  its copy review binds to `draft.md` and `graphic-input.json`.
- `produce_video.py` refuses to run without `receipts/production-intent.json`
  (`PRODUCTION_INTENT_MISSING`, exit 4). `--diagnostic` is the explicit escape
  hatch for an ungated render. `agent_drive.py plan` lists `preflight-gates`.
- `qc_video.py --video` requires an `.mp4` filename (or `easel` / `fallback`)
  and refuses to overwrite a CURRENT PASS receipt with a degraded FAIL.

### Non-interactive H3 avatar confirmation receipt (VIDEO)

When a recorded intent asks for MiniMax H3 bookends (`avatar_intro` /
`avatar_outro` `yes` with `avatar_quota_budget`), a non-interactive
`make_content.py run` has no terminal to answer the H3 prompt. Sign the explicit
bounded receipt instead of relying on `ask`:

~~~powershell
python scripts\avatar_confirm.py check --project projects\my-video
python scripts\avatar_confirm.py sign --project projects\my-video `
  --reviewer "Your Name" --expires-at 2026-12-28T00:00:00Z --confirm
python scripts\make_content.py run --project projects\my-video --mode STRICT
~~~

`sign` writes `receipts/avatar-confirmation.json`
(`contentops.avatar-confirmation/v1`) bound to `project`, the current
`receipts/production-intent.json` SHA-256 (`intent_digest`), `reviewer`,
`provider` (`minimax-h3` only), `quota` (the exact answered
`avatar_quota_budget`) and `expires_at` (aware ISO-8601). `make_content.py`
consumes it only when every binding matches and passes it to
`produce_video.py`, which re-verifies it before asset import, brief preparation,
any receipt write or H3 consent; the direct diagnostic CLI accepts the same
file via `--avatar-confirmation-receipt`. A malformed, expired or mismatched
receipt fails closed (exit 4); when no receipt file exists, the interactive
`ask` default and its non-TTY `NOT_CONFIRMED` block are unchanged. The receipt
is not copy approval, production readiness or publication authority, and
signing it never calls a provider.

### Operator BGM library (VIDEO)

Video production can use the operator's BGM library through the existing
`make_content.py` gate path. The tracked catalog is
`config/media/bgm-library.json`; it names five tracks and stores no audio bytes:

| Track id | Title |
|---|---|
| `the-king` | The king |
| `winning-game` | Winning game |
| `among-the-stars` | Among the stars |
| `lifetime` | Lifetime |
| `coming-days` | Coming days |

Put the downloaded audio files under `assert/bgm/` (or the directory named by
`CONTENTOPS_BGM_LIBRARY`). A file matches a track by its id or title ignoring
case and punctuation, so `The king.mp3`, `the-king.wav` and `The King.m4a` all
match `the-king`; keep exactly one audio file per track. Each track also needs
a sibling review record `<id>.rights.json` with the existing
`contentops.media-rights-review/v1` schema, for example:

```json
{
  "schema": "contentops.media-rights-review/v1",
  "license_id": "OWNED-BY-OPERATOR",
  "source_url": "OWNED",
  "reviewed_by": "Your Name",
  "reviewed_at": "2026-12-26",
  "attribution": "The king — Your Name",
  "synthetic": false,
  "audio_sha256": "<sha256 of the reviewed audio bytes>"
}
```

`audio_sha256` must equal the current audio file, computed with the existing
`contentops.media.fingerprint.sha256_file` primitive (for example
`python -c "import sys; sys.path.insert(0, 'src'); from contentops.media.fingerprint import sha256_file; print(sha256_file(r'assert/bgm/The king.mp3'))"`). The shared
`contentops.media-rights-review/v1` schema does not itself carry an asset digest,
so the library requires this field and fails closed when it is missing or names
different bytes: replacing an audio file cannot reuse an older approval.
Promoting the digest into the shared sidecar contract is a separate owner/schema
decision. `license_id` must be supported by the media rights policy in
`src/contentops/media/rights_gate.py` (for example a third-party licence such
as `Pixabay-Content-License` requires its real `https://` source URL). The
catalog never clears rights, and a missing, refused or unbound record stays
`RIGHTS_PENDING`.

```powershell
# Report every track: file found/missing, rights state and reasons. Read-only.
python scripts\bgm_library.py status

# Record the BGM decision for a video project, then check and produce as usual.
python scripts\make_content.py answer --project projects\my-video `
  --account explorer --asset-policy supplement --avatar-intro no --avatar-outro no `
  --narration sapi --motion none --bgm library --bgm-track lifetime `
  --reviewer "Your Name" --opinion "BGM library track selected"
python scripts\make_content.py check --project projects\my-video
python scripts\make_content.py run --project projects\my-video --mode STRICT
```

`--bgm-track` is optional: `auto` (the default) chooses deterministically from
the usable tracks using the project id, so one project keeps its track across
reruns while different projects rotate through the library. `answer` writes a
`bgm_library` block (`enabled: true`, `track: ...`) into `project.yaml`.
Re-answering refreshes that block to the selected track; answering
`--bgm none` or `--bgm local-asset` rewrites an existing block to
`enabled: false` so manual and media-use runs never keep the old library track.
The interactive BGM prompt keeps its original default `none`.

During the M5 chain, `stage_bgm_library` selects one usable track, copies the
audio and its rights record into `projects/<slug>/assets/bgm/`, registers the
row as `bgm-<id>` in `sources/assets.json` and writes
`receipts/bgm-library-stage.json`. A fixed `bgm_library.volume` is refused:
after narration exists, `stage_bgm_library_mix` derives the program window from
the measured narration record (last line end, or the narration duration when
lines are absent) and measures the staged narration and the imported track over
that window with `contentops.media.audio.measure_audio`: the track is looped at
the input when shorter and truncated at the window end, matching the pinned
Easel BGM placement (looped source, output bounded by the project video
duration). It applies the existing `bgm_planner.build_mix_plan` gain math so
the track's measured integrated loudness is the narration's minus the catalog's
`max_db_below_voice` (at least `18 dB`), and writes
`receipts/bgm-library-mix.json` with the measured values, the program window,
gain and linear `bgm_volume`. Missing, silent or invalid measurements, an
unknown window or an unbound/tampered narration or BGM digest fail closed. The
storyboard stage writes that computed `bgm_volume`, and the pinned Easel
assembler preserves it as a static `bgm` gain under narration. This is a
measured source-track target over the narration window, not a render/auditory
acceptance; final-mix loudness and paths beyond that window (native dialogue,
post-processed H3 avatar bookends) remain unverified and stay an explicit owner
decision. `runtime_readiness`
fails closed (exit 4) when `bgm=library` has no usable local track or enabled
block, and when `project.yaml` still enables the library for a `none` or
`local-asset` answer. The library cannot be combined with a `media_use` BGM
request or another BGM asset, and it never downloads, calls a provider, spends
or approves publication. Local library audio and `<id>.rights.json` sidecars
stay ignored under `assert/bgm/` and `projects/*/assets/bgm/` for every
supported suffix.

## 5. Run V1 pipeline

### Production engine (Easel)

```powershell
python scripts\run_v1.py projects\my-video
```

What it does:
1. Reads `script/storyboard.json` (requires authored storyboard, not built-in lines)
2. Reads `script/master.md` (requires authored script)
3. Resolves pinned Easel runtime via `resolve_easel.py`
4. Generates narration via Easel `tts.py` (edge-tts, zh-CN-YunxiNeural)
5. Runs Easel `auto-short-video/assemble.py` (upstream, unmodified)
6. Burns subtitles via `assemble_easel.py` (Windows path workaround)
7. Outputs `final/easel.mp4`
8. Writes `receipts/build-easel.json`

Voice: **edge-tts** (free, no-key, no emotion engine). Marked `edge_tts_fallback`.

### Diagnostic engine (fallback)

```powershell
python scripts\run_v1.py projects\my-video --engine fallback
```

What it does:
1. Uses built-in `DEFAULT_SCRIPT_LINES` (test fixture only)
2. Renders voice via Windows SAPI → espeak → silence
3. Composes 6 shots with ffmpeg
4. Outputs `final/fallback.mp4` (NOT `final.mp4`)
5. Writes `receipts/build-fallback.json`

Voice: Windows SAPI (or silence). Marked `voice_quality: fallback`.
This engine is **diagnostic only** — never reports `production_ready: true`.

### Evidence-first chain (M5)

```powershell
python scripts\m5_production.py projects\m5-easel-pin
```

Runs sources → assets → claims → script → narration → subtitles → storyboard →
compose → QC → review, writing a receipt per stage. It refuses (`exit 4`,
`state: BLOCKED`) at the first stage that cannot be backed: a source outside the
repo, an asset whose SHA-256 drifted, a claim whose quote is not verbatim in its
source, an undeclared asset, or subtitle coverage below 0.8.

`--skip-compose` stops after the storyboard (no ffmpeg, no Easel) and is what CI
and a fast edit loop use.

### Cue-level pronunciation review (`--check-pronunciation`)

A script line may opt in to a cue-level reading rule with
`"pronunciation": [{"anchor": ..., "reading": ...}]`. `--check-pronunciation`
inspects that plan without synthesizing audio or recording an approval:

~~~powershell
python scripts\m5_production.py projects\my-video --check-pronunciation
python scripts\m5_production.py projects\my-video --check-pronunciation `
  --narration-audio D:\voice\narration.wav --narration-receipt projects\my-video\receipts\narration.json
~~~

It prints one JSON object with `state`, `plan_sha256`, `cues` and
`review_material` (the plan/audio/text/cue-timing fingerprints when a current
audio file and receipt are supplied), plus `production_ready: false`,
`publish_authorized: false` and the explicit unobserved checks
`real_voice_synthesis: "NOT_RUN"` and `real_audio_acceptance: "NOT_RUN"`:
nothing was synthesized, rendered or heard. An invalid plan or unreadable
input exits 4 as `PRONUNCIATION_INPUT_BLOCKED`.

A plan with any reading rule is refused (`PRONUNCIATION_NEEDS_HUMAN`) before
asset import, preflight, brief preparation or any stage in `m5_production.py`
and `produce_video.py`, until the run uses `--narration-provider existing`
local audio whose receipt carries a current named `HUMAN_LISTENING` `ACCEPTED`
review bound to the plan, audio bytes, script text and per-cue timings. ASR is
not listening.

Narration is the offline Windows SAPI voice; no network TTS is called. The run
always ends at `PENDING_FOUNDER_REVIEW` with `production_ready: false` — a green
QC is not publishing permission (ADR-005).

The `asr_backcheck` stage compares detector evidence with the spoken script.
Without a detector it records `SKIPPED` and asks for manual listening; it does
not send narration to an online provider or silently choose an online CLI.
Account-bound automation still stops when detector evidence is absent.
Listening in the diagnostic path is not a way to clear that gate, and no
detector can approve the result. See [the ASR boundary](ASR-BACKCHECK.md).

To explicitly import a local folder of images or videos for a preview, pass
`--assets`:

~~~powershell
python scripts\m5_production.py projects\my-video --assets D:\media\selected-for-preview
~~~

M5 copies supported files into `assets/imported/user/`, records their hashes in
`sources/assets.json`, and writes `receipts/user-assets-import.json`. Video
imports retain the source clip, record its codec, duration, dimensions, frame
rate and audio presence, and extract start, middle and end review frames. The
receipt also points to `receipts/user-assets-contact-sheet.jpg`. These assets
are `USER_PROVIDED_LOCAL` with `LOCAL_PREVIEW_ONLY` scope: selection does not
grant distribution rights or make an asset factual evidence. Use a separate
rights review before distribution, and keep factual claims bound to their
independent source artifacts. The option imports media; it does not rewrite
script asset IDs or approve publication.


### Automatic media-use materials in M5 (offline only)

When the approved PR #64 adapter is installed and a machine runtime lock is
configured, the normal M5 command automatically invokes media-use between the
sources and assets stages. Configure per-project material needs in project.yaml:

~~~yaml
media_use:
  enabled: true
  mode: local-only
  requests:
    - id: support_visual
      kind: image
      intent: local support image
      rights:
        license_id: OWNED-BY-OPERATOR
        source_url: OWNED
        reviewed_by: <reviewer>
        reviewed_at: "2026-10-31"
        review_evidence: assets/support.rights.json
        attribution: project owner
        synthetic: false
~~~

A bare `rights_reviewed: true` is refused. Each request needs a review sidecar
(`assets/<id>.rights.json`, schema `contentops.media-rights-review/v1`) whose
licence, source URL, reviewer, date and attribution match the request exactly.
Software licences and non-commercial licences cannot license media; synthetic
assets are never evidence.

Place a rights-cleared candidate in the project's assets/ directory and refer
to support_visual in script/script.json as the asset_id. Then run the normal
command:

~~~powershell
python scripts\m5_production.py projects\my-video
~~~

No separate media_use_adapter.py command is needed. M5 automatically adopts
project-local assets, resolves them offline via the approved adapter, imports
them with provenance sidecars and verifies SHA-256 before passing them to
existing M5 asset validation, storyboard, compose and QC. Already declared
assets in sources/assets.json take precedence; unfulfilled needs block rather
than silently accessing a network or paid provider.

The stage creates receipts/media-use-stage.json plus the adapter's per-file
import receipt. Licensed external visuals are visual support only and may
not become factual evidence. This version supports image/icon/logo placement and
BGM/SFX support tracks; audio never becomes evidence.
Projects without media_use.enabled=true behave as before.

Integration PR: stacked on M5 PR #68; actual external execution also requires
PR #64. Hosted tests use synthetic fixtures and make no provider calls.

## 5.1 Bundle handoff and dual lines

Optional: bind a project to a Strategy Content Bundle in `project.yaml`:

```yaml
content_bundle:
  path: bundle.json          # relative to the project, or to the repo root
  account: explorer          # explorer | thinktank
  platform: x                # optional delivery placeholder
  source_map:
    SRC-20261102-001: SRC-RUNTIME-001
```

The M5 run writes `receipts/bundle-handoff-video.json` before the sources stage.
A missing/mismatched source map blocks the run. A handoff that records any
blocker (for example a `PLANNED` platform -> `PLATFORM_PLACEHOLDER`) also blocks
the run with `M5Blocked` before any media work, instead of producing video that
cannot be handed off.

Every handoff records the Bundle's logical path, scope and SHA-256, and both
line builders re-check it: a handoff whose Bundle changed is refused with
`BUNDLE_CHANGED`, and a handoff that names no Bundle is refused with
`HANDOFF_UNBOUND`. Rebuild the handoff after editing a Bundle. The Bundle must
live inside the project or the repository, so a file copied from a Strategy
checkout is recorded by a relative path, never an absolute one.

Standalone handoff (no production, no publication):

```powershell
python scripts\bundle_handoff.py projects\my-video\bundle.json `
  --account explorer --format VIDEO --project-slug my-video `
  --source-map SRC-20261102-001=SRC-RUNTIME-001 --out-project projects\my-video

python scripts\bundle_handoff.py projects\my-video\bundle.json `
  --account explorer --format GRAPHIC_TEXT --project-slug my-article `
  --platform wechat_article --out-project projects\my-article
```

## 5.2 Graphic manual package

The graphic line produces a reviewable package, not a platform draft:

```powershell
python scripts\graphic_package.py `
  --project projects\my-article `
  --handoff projects\my-article\receipts\bundle-handoff-graphic_text.json `
  --input projects\my-article\graphic-input.json
```

It writes `receipts/graphic-package.json` and `receipts/graphic-preview.md`
with `status: AWAITING_MANUAL_REVIEW` and `publish_authorized: false`. Every
image needs ALT text and a reviewed rights block; a missing right, a path
escape or an undecodable image blocks the package.

## 5.3 Guarded Easel host

Status only; it does not start a server or install dependencies:

```powershell
python scripts\easel_host.py status
python scripts\easel_host.py status --verify-bytes
```

`--verify-bytes` adds the content comparison: it hashes the runtime tree the way
git does and compares it with the pinned commit through `gh`. It needs network
and `gh`; without them the result is `HOST_BYTES_UNVERIFIED`, which is not a
pass. `serve` always performs this comparison, so an offline or modified tree
cannot start.

`HOST_BLOCKED` is the expected result until FastAPI/uvicorn are present and a
host-security review is recorded. `serve` binds `127.0.0.1`, denies every
mutation, and closes websocket scopes before upstream; do **not** run upstream
`easel web` or `web/app.py` directly. See ADR-016.

## 5.4 Coding-agent driver

A coding agent (Claude Code, Codex CLI, OpenCode) can drive the pipeline without
the web host. It asks for a plan, runs one step, and reads the receipt:

```powershell
python scripts\agent_drive.py status
python scripts\agent_drive.py plan --project projects\my-video --json
python scripts\agent_drive.py run --project projects\my-video --step produce-video --execute
```

The plan fixes the argv; the agent picks a step id, never a command. `run`
without `--execute` only prints what it would run. Every execution writes
`receipts/agent-driver-<step>.json` with the return code, bounded output and
`publish_authorized: false`.

`human-review` is listed with `authority: HUMAN_ONLY` and is refused if a driver
tries to run it. There is no publish, credential or install step at all. The
driver does not need FastAPI, uvicorn or a running host; `host-status` is a read
step only so the agent can report the host state.

## 5.5 Brief-driven copy review

After the Brief-to-M5 bridge has written the final script and storyboard, check
or record the human copy review before running M5:

```powershell
python scripts\copy_review.py projects\my-episode --check
python scripts\copy_review.py projects\my-episode --approve `
  --reviewer "Your Name" --opinion "Reviewed the final narration" --confirm
python scripts\copy_review.py projects\my-episode --request-changes `
  --reviewer "Your Name" --opinion "Add the missing source citation" --confirm
```

A decision requires a named reviewer, written rationale and `--confirm`. The
receipt is bound to the current copy fingerprint; editing the script, captions,
claims, storyboard or declared assets makes an earlier approval stale. This
command records a decision only: it does not edit copy, run M5 or publish.

## 5.6 Render cards and the GZH article

Both renderers call a pinned Easel skill and write a receipt. Neither is an
approval.

```powershell
python scripts\render_cards.py   projects\my-note
python scripts\render_article.py projects\my-article
```

- `render_cards.py` renders HTML → PNG and runs the card density audit. Exit 4
  means blocked or the audit failed. It needs a Playwright build whose Chromium
  is actually installed; set `CONTENTOPS_CARD_PYTHON` and
  `PLAYWRIGHT_BROWSERS_PATH`.
- `render_article.py` validates the article HTML and wraps a browser preview.
  Exit 4 means blocked or validation failed. It uses `CONTENTOPS_PYTHON` or the
  current interpreter and never scans for one.
- Receipts: `receipts/card-render.json` and `receipts/gzh-article.json`. Both
  keep `production_ready: false` and `publish_authorized: false`.
- Neither command starts a host, calls an agent or touches the network.

## 5.7 Delivery packs (video and graphic)

Packaging is offline. Nothing here publishes: an uploader exit 0 is recorded as
`UPLOADER_EXIT_0`, and only a URL a person actually saw is recorded as a URL.

Before packing, ask what each platform the account declares actually wants. The plan names
the shape, the limits, and which platforms need a second cut; a platform the account never
declared is refused rather than skipped.

```powershell
python scripts\platform_adapt.py plan --project projects\my-video
python scripts\platform_adapt.py plan --project projects\my-video --platform bilibili --json
```

```powershell
python scripts\video_deliver.py plan   --project projects\my-video
python scripts\video_deliver.py pack   --project projects\my-video --thumbnails
python scripts\video_deliver.py status --project projects\my-video
python scripts\video_deliver.py record --project projects\my-video --platform douyin --url <real-url>
python scripts\platform_delivery.py list
python scripts\graphic_brief.py --help
python scripts\gzh_deliver.py --help
python scripts\zhihu_deliver.py --help
python scripts\juejin_deliver.py --help
python scripts\toutiao_deliver.py --help
python scripts\csdn_deliver.py --help
python scripts\weibo_deliver.py --help
python scripts\x_deliver.py --help
python scripts\x_longform.py --help
python scripts\graphic_daily.py --help
python scripts\graphic_operations.py --help
python scripts\bundle_draft.py --help
python scripts\graphic_studio.py --help
```

- `video_deliver.py dispatch` runs an external uploader and requires `--execute` **and** an
  operator grant (`--grant`); without both it prints the argv it would run.
- Graphic handoff uses `graphic_brief.py` then one `scripts/*_deliver.py`. A brief made with
  `--from-upstream` stores a repository-relative source-project reference, so the delivery
  target may live in a separate directory. Batch manifests must be named `daily-manifest.json`
  and live under `projects/_local`; review and delivery both consume `graphic_daily.py plan`.
  Execute one account per batch and provide `--confirm-account platform:actual_handle` for
  every selected platform after checking the actual platform login. The observed handle must match
  the manifest's `platform_account` or its owner-confirmed identity. Each account has its own browser profile: `wcs_bridge` and
  `wechatsync_browser.py --account <slug>` use `.runtime/wechatsync-browser-1024` for 1024 and the
  legacy `.runtime/wechatsync-browser` for future-intelligence; Juejin uses
  `.runtime/juejin-browser-1024` and `.runtime/juejin-browser` respectively. During `--execute`,
  the batch probes the logged-in accounts (WeChatSync popup 账号 tab for Zhihu/CSDN/Toutiao/Weibo/X Articles,
  Juejin API probe) and fails closed with `ACCOUNT_IDENTITY_MISMATCH` without sending when the
  session belongs to another account. The receipt records `machine_verified: true` with the
  observed account name for probed platforms, and `machine_verified: false` for operator-attested
  channels (WeChat API / X manual).
  Platform preview mode rejects `--regen-cover` / `--regen-images`; generate with
  `graphic_image.py generate`, complete digest-bound visual review, then run delivery without
  regeneration flags. Direct non-X `scripts/*_deliver.py --execute` is refused before any file or
  credential is read (`FORMAL_DRAFT_AUTHORITY_REQUIRED`); the native CLIs prepare local previews
  only. A formal non-X draft enters only through the current manifest batch: open the rendered
  local preview (`*-delivery-receipt-preview.json` and its rendition files), confirm the exact
  target with
  `graphic_daily.py handoff-review --manifest <path> --platform <id> --account <slug> --reviewer <name> --confirm`,
  record the separate named-human batch confirmation with
  `graphic_daily.py draft-confirm --manifest <path> --platform <id> --account <slug> --confirmed-by <name> --observed-handle <handle> --confirm`,
  then run
  `batch_deliver.py --manifest <path> --account <slug> --platforms <ids> --confirm-account platform:actual_handle --confirmed-by <name> --execute`.
  `--confirmed-by` / `--confirm-account` are only assertions that must equal that pre-recorded confirmation: a
  name supplied at execute time alone is refused (`FORMAL_DRAFT_CONFIRMATION_REQUIRED`), a changed
  reviewer, observed handle, copy digest or handoff receipt is `CURRENT_DRAFT_CONFIRMATION_MISMATCH`, and
  re-signing the handoff review drops the old confirmation. Execute consumes that reviewed preview, rechecks the current manifest, source, selected images
  and exact title/cover in the same-process scope, and refuses `--regen-cover` / `--regen-images`
  (`CURRENT_REVIEWED_ASSET_REGENERATION_REFUSED`); report a mutated rendition as
  `CURRENT_REVIEWED_ARTIFACT_CHANGED`. An attempt whose outcome is UNKNOWN is never resent by a later
  run: the local attempt ledger refuses any new attempt for the same platform + account
  (`reconciliation_required`) even after the reviewed bytes change, until a named human reconciles it
  (`draft_attempts.py supersede ... --confirm-no-draft` for no draft, or `draft_attempts.py reconcile --attempt <sha256> --reviewer <name> --url <url>` / `--store wechat --media-id <id>` when a draft exists). WeChat bridge
  attempts key on the reviewed `article.html`, not the per-run CDN upload HTML. Standalone `wechat_draft.py publish`, `probe` without
  `--execute`, and direct `node scripts/wcs_upload_images.cjs` are refused before transport: the
  Node uploader runs only as the bridge's internal stdin library. Do not use
  `graphic_deliver.py --all`. That entry and `platform_delivery.py dispatch` are fail-closed
  (`DEPRECATED_ENTRY_POINT`) before Playwright or the bridge. `login --then-deliver` is refused.
- `graphic_daily.py plan` is read-only. Preview `graphic_daily.py scaffold --manifest <path>` before
  adding `--confirm`; it creates only missing target files, never overwrites existing work, and
  stages shared assets under each target's `assets/shared/`. After draft readback or a completed
  manual package, run `handoff-review` for the current copy and delivery receipt. After manual
  publication, use `publish_backfill.py --record` with the real URL, public handle and observed
  publication time. Use `metrics-review --windows-json <json> --metrics-dir <dir>` with the same
  data directory as `graphic_operations.py`. The three windows can include `WINDOW_MISSED`.
  Handoff and metrics reviews update the manifest only with `--confirm`.
  Verified delivery receipts have their own path. Dry-run writes `*-receipt-preview.json`,
  and incomplete attempts write `*-receipt-attempt.json`. A manifest dry-run writes
  `batch-delivery-preview.json`. Use `bundle_draft.py` for drafting and `graphic_studio.py` for inspection.
- `gzh_workflow_run.py` is a read-only diagnostic, not the WeChat delivery path. Use `gzh_deliver.py`.
- For a WeChat attempt stuck at reconciliation, inspect the full 64-character `attempt_sha256`;
  after confirming no draft exists in the official backend, use
  `draft_attempts.py supersede --store wechat --attempt <sha256> --reviewer <name> --reason <text> --confirm-no-draft`.
- X Articles draft sync uses `python scripts/x_deliver.py --project <dir> --id <id> --sync-article-draft --execute`.
  The selected account needs X Articles and a matching login in its own bridge profile.
  Batch delivery schedules Articles in the shared bridge stage. Short posts and threads use manual
  handoff packages. `x_longform.py --sync-draft` delegates to the same delivery gate and receipt.
- Run `platform_delivery.py auth --account <slug>` for a read-only WeChatSync login check.
  Bridge pairing caches are profile-specific. Use the seven platform delivery commands for drafts.
- The uploaders and the `wechatsync` bridge live in the gitignored `.runtime/`
  tree and are invoked across a process boundary; they are never imported.

## 5.8 GZH workflow status

```powershell
python scripts\gzh_deliver.py --help
python scripts\gzh_runtime.py status
```

The legacy `gzh_workflow_run.py` command forwards to the lock-verified runtime status.
Use `gzh_deliver.py` for the official-account draft and readback.


## 6. Run QC

```powershell
python scripts\qc_video.py projects\my-video
```

Checks: file existence, size, ffprobe parse, resolution (1080×1920), aspect ratio (9:16),
duration (30–120s), video codec (H.264), audio codec (AAC), audio presence,
script/storyboard existence, real-source ratio (≥70%), source provenance,
voice audibility (volumedetect), subtitle burn detection (multi-frame pixel scan).

Emits: `receipts/qc-report.json` + `qc-report.md`. Status: PASS / WARN / FAIL.

Grade a specific render:

```powershell
python scripts\qc_video.py projects\my-video --video easel
python scripts\qc_video.py projects\my-video --video fallback
```

## 7. Manual publish

V1 does **not** auto-publish, and neither does the delivery layer. Open the
render in `final/` — the V1 engine writes `final/easel.mp4` (plus
`final/fallback.mp4` when the diagnostic engine ran), and the gated production
path (`make_content.py` → `produce_video.py` / `m5_production.py`) writes
`final/<slug>.mp4`. Review it, then either upload through each platform's
creator UI yourself and run
`video_deliver.py record --platform <id> --url <real-url>`, or run
`video_deliver.py dispatch` with an operator grant and record the URL afterwards.
`video_deliver.py pack` uses the target and SHA-256 from STRICT production and
the matching CURRENT PASS QC receipt. It never guesses from other MP4s in
final/. A byte replacement, a missing selected file, or stale cached package
blocks selection rather than picking a backup. A local, technically verified
package may still await human review. Record the named decision on the existing
human-review.json for the exact video_target and video_sha256 before handoff;
old path-only reviews cannot authorize it. A blurred horizontal carrier is only
a diagnostic, not a differently reviewed delivery. For a local-only comparison
use video_deliver.py plan --project <project> --diagnostic-video <filename.mp4>;
it writes no derivatives and cannot be handed over. A tool exit is not a
publication; the URL is.

## 7.1 X daily operations

`scripts/x_daily.py` answers "where does today stand, and what is the one next
action" over the same gate the X track already uses. It never publishes and never
calls the X API.

```bash
# The day's state: budget, draft verdicts, rows claiming publication without a
# URL, owed T+24H/T+72H/T+7D windows, and one next action.
python scripts/x_daily.py status --project projects/x-growth-en

# Grade one record; package a READY one for a person to paste and attach.
python scripts/x_daily.py review --id 20261030-001
python scripts/x_daily.py package --id 20261030-001

# Record the real status URL after a person published it (delegates to
# scripts/x_post.py --mark-published; a non-x.com status URL is refused first).
python scripts/x_daily.py publish --id 20261030-001 \
    --url https://x.com/<handle>/status/<digits> --reviewer <name>

# Append an observed snapshot. Omit a metric if unobserved; a blank needs
# --missing-reason, and 0 means an observed zero.
python scripts/x_daily.py metrics --id 20261030-001 --age-window T+24H \
    --source x_analytics --impressions 1200 --likes 12
```

`--json` prints the full receipt for any command. `status` also returns a
`queue` summary (pending drafts, pending publish URLs, pending metrics,
candidates) and `missing_inputs` naming exactly what is absent. `discover`
composes the local editorial planner when `--editorial-dir` is given, and
otherwise runs the account-scoped hotspot router offline: it builds the plan and
reads only a local cache, never the network, returning an honest empty list plus
`missing_inputs` when no source is available.

The same service functions back the local workbench:
`python scripts/editorial_workspace.py --x-project projects/x-growth-en` renders
the read-only X daily panel (add `--x-review-id <id>` for one review). The UI
shows a service refusal by its code and never a fake success. The service layer
also binds a draft to a `ContentIntent` (`start_topic`/`draft_post`; a changed
topic cannot reuse an old approval) and returns a reply advisory (`draft_reply`)
that is never written to `posts/` or `posts.csv`; long-form returns
`NOT_SUPPORTED` when the account DNA declares no such format.

## 8. Failure handling

If `run_v1.py` returns `BLOCKED`:
- Read the `reason` field
- Fix the underlying cause (missing script, missing storyboard, Easel unresolvable)
- Re-run

If `qc_video.py` returns `FAIL`:
- Video is not production-ready
- Common causes: duration out of range, aspect ratio wrong, audio missing,
  script/storyboard missing, real-source ratio < 70%

### 8.1 Paid request state and recovery (MiniMax)

Every billable MiniMax request stores one durable reservation in the machine-wide state directory: `D:/Data/ContentOps/billing` on Windows, or `$XDG_STATE_HOME/contentops/billing` (default `~/.local/state/contentops/billing`) on POSIX. `CONTENTOPS_BILLING_STATE_DIR` can override it, but every process/worktree for the same account must use the same directory. The request key includes a SHA-256 of the non-secret account scope and request fingerprint. The lock is an OS advisory lock and coordinates one machine/OS user only; it is not a cross-machine or cross-user distributed lock. Do not copy state between machines or delete a state file to unblock a request.

The lock is released when the process exits; the reservation remains:

| State | Meaning | Safe action |
|---|---|---|
| `RESERVED` | Local reservation exists; the transport has not been entered | The same request may re-enter if no attempt evidence contradicts it. |
| `RUNNING` | Request may have been sent; the outcome is unknown | Check `python scripts/paid_lease.py status --key <key>`. If `active: yes`, do not take over. If orphaned, use `orphans`; keep it blocked until task recovery or evidence-backed reconciliation. |
| `DEFINITELY_NOT_SUBMITTED` | Positive local evidence proves this attempt was not sent, or an operator reconciled an unknown request with recorded evidence | A deliberate request may proceed. A CLI non-zero exit is **not** proof of non-submission. |
| `AMBIGUOUS` | Request may have reached the provider or been charged | Never re-create automatically. H3 resume is only available while the lease is `RUNNING` with a verified private task record; an `AMBIGUOUS` H3 record is cleared by `claim` when the artifact is on disk, or by evidence-backed reconciliation after a provider check. |
| `SUCCEEDED` | Result digest is recorded; for native T2A the raw audio file name and digest are bound | Verify/reuse the exact artifact. State is machine-wide while artifacts are per output root, so a record written by another worktree reports a missing bound file instead of reusing it. Missing or mismatched output is blocked, not silently regenerated. `--force` is an explicit second paid generation only for supported providers. |

Recovery console (read-only unless `--confirm` is supplied):

```powershell
python scripts\paid_lease.py list
python scripts\paid_lease.py orphans
python scripts\paid_lease.py status --key <64-hex-request-key>
python scripts\paid_lease.py orphan --key <key> --operator <name> --reason "process exited" --confirm
python scripts\paid_lease.py claim --key <key> --artifact <persisted-audio.wav> --operator <name> --reason "verified paid artifact" --confirm
python scripts\paid_lease.py reconcile --key <key> --operator <name> --reason "provider task lookup" --evidence "no matching request listed; balance snapshot unchanged" --evidence-source "provider console, 2026-12-12" --confirm
# only for an unlocked RUNNING record with no task reference and no usable recovery record:
python scripts\paid_lease.py reconcile --key <key> --operator <name> --reason "task not recoverable" --evidence "..." --evidence-source "..." --running-without-task-ref --confirm
```

`orphan` only changes an unlocked `RUNNING` record with no task reference to `AMBIGUOUS`; it never authorizes a new create. A live process owns the lock and cannot be taken over. A RUNNING request with a task reference must be resumed by the provider integration (H3 resumes the same task; it never creates a replacement). `claim` binds an existing local file's actual SHA-256 to a RUNNING/AMBIGUOUS request; inspect the file and its provenance first, and a task-linked RUNNING must be resumed rather than claimed. `reconcile` requires a named operator, a reason, the evidence itself, and where that evidence came from; a bare assertion is rejected. It records the outcome as `DEFINITELY_NOT_SUBMITTED`, but this is an operator judgment, not protocol-level exactly-once proof. If the provider cannot provide trustworthy evidence, leave the request blocked.

Speech, Image and Native TTS have no provider task id to resume. A hard process kill can leave them RUNNING; a caught `KeyboardInterrupt` becomes AMBIGUOUS. Native TTS persists its paid WAV before recording SUCCEEDED. A crash after the atomic rename but before success is recovered with `claim` on `activation-raw.wav`; an existing SUCCEEDED WAV is reused only when its digest matches. A crash between the file write and the rename leaves `activation-raw.wav.partial`, which the script refuses to ignore: confirm it is a complete RIFF/WAVE file, rename it to `activation-raw.wav`, record its SHA-256 (there is no earlier digest to compare against), and only then run `paid_lease.py claim` on it. If it is truncated, check the provider account before any new request. No recovery command calls a provider. H3 writes the recovery marker before the private task record and the task reference after it; a restart resumes the same task, and a RUNNING record that names either cannot be discarded with `orphan`. All providers remain at-most-one automatic create per request identity, not a claim of exactly-once provider execution.

Machine-wide state still depends on one OS user and consistent `CONTENTOPS_BILLING_STATE_DIR` configuration. Separate machines/users are not coordinated and must not run the same account/request concurrently.
## 9. Test suite

```powershell
python scripts\dev_check.py          # the full gate: repo policy, repo secrets,
                                    # untracked projects, subprocess policy, skill
                                    # references, docs, i18n, doc freshness, branch
                                    # registry, governance ledger, smoke tests, whitespace
python scripts\test_basic.py        # script-level smoke suite on its own
python tests\test_m5_evidence.py    # one suite
```

`--quick` skips only the repo policy check; every other check above still runs. A clean run ends with explicit passed/failed/skipped and executed counts, and host-specific skips are never counted as passes.

The smoke suite covers: doctor execution, project creation idempotency, QC FAIL
on missing video, blob SHA-1 verification, path exclusion symmetry, foreign
remote rejection, archive provenance acceptance/rejection.

## 10. Skill reference integrity

```powershell
python scripts\check_skill_references.py
python scripts\check_skill_references.py --json
```

Five installed content skills name code that lives on an unmerged branch.
`runtime/content-skill-status.json` records every such path, and this check
fails when the record stops matching this checkout: an unrecorded dangling
reference, a recorded reference that has landed, or a skill marked merged whose
code is missing. On a host without the shared skill store (CI) the reference
scan is skipped and only the record-versus-branch checks run.

A failure here means the record needs updating — and, when a layer has landed,
that the capability may now be declared in `runtime/skill-registry.json`.

## 10. media-use assets (optional)

Requires the pinned skill at `~/.agents/skills/media-use` and Node ≥ 22 (the
official HyperFrames CLI floor). **No network, paid provider, cross-project
reuse or automatic publication is authorized by default.** A trusted runtime
proves what executed; it does not grant a licence for any discovered media.

```powershell
python scripts\media_use_adapter.py status
python scripts\media_use_adapter.py doctor

# Look, then resolve. A project candidate is reused before any provider.
python scripts\media_use_adapter.py candidates --type image --project projects\<slug>
python scripts\media_use_adapter.py resolve --type sfx --intent "soft transition" --project projects\<slug>

# Register files already under <project>\assets, then import one by id.
python scripts\media_use_adapter.py adopt --project projects\<slug>
python scripts\media_use_adapter.py import --type image --record-id img_001 `
  --license "CC-BY-4.0" --attribution "..." --project projects\<slug>

python scripts\media_use_adapter.py verify --project projects\<slug> --path assets\pic.png

# Offline end-to-end sample: fixtures + real screenshots + bundled SFX.
python scripts\media_use_adapter.py demo --project projects\media-use-demo
```

Exit codes: `0` completed, `2` usage, `5` BLOCKED / a human decision is needed,
`1` unexpected failure. Authorization flags (`--allow-network`,
`--allow-paid --budget`, `--allow-cross-project`, `--allowed-provider`) are
explicit and off by default.

`import` refuses an empty `--license`. media-use records carry no licence field,
so the licence is a human decision and is never defaulted.

### Runtime trust (required before any external call)

Two layers are required, and neither replaces the other:

- `runtime/media-use-runtime-baseline.json` — committed and owner-approved
  (2026-10-31, offline-only scope). Approval is a human decision recorded in the
  file; it does not install a runtime.
- a machine lock produced here — host-specific paths, node hash, per-file hashes
  and the approved baseline's digest — pointed at by
  `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK`. Never committed.

A fresh checkout still refuses execution until a machine lock exists. When the
baseline's approval record changes, the baseline file digest changes too, so a
previously generated lock no longer matches: regenerate the lock after any
approval change. Do not edit a lock to make it match a new baseline.

Prepare a host once:

```powershell
# 1. a human approves the committed baseline after reviewing its evidence
python scripts\media_use_runtime.py approve --approved-by "Your Name"

# 2. install the approved release (the only step that needs the network)
python scripts\media_use_runtime.py install --runtime-dir D:\Data\contentops-media-use --node D:\Toolchains\node\node.exe

# 3. hash the tree into a machine lock and verify it against the baseline
python scripts\media_use_runtime.py lock --runtime-dir D:\Data\contentops-media-use --node D:\Toolchains\node\node.exe --out D:\Data\contentops-media-use\runtime-lock.json

# 4. run local, offline operations through the production adapter
python scripts\media_use_runtime.py selfcheck --lock D:\Data\contentops-media-use\runtime-lock.json --project projects\demo
```

```powershell
$env:CONTENTOPS_MEDIA_USE_RUNTIME_LOCK = "D:\Data\contentops-media-use\runtime-lock.json"
python scripts\media_use_adapter.py status
```

`install` copies the committed `runtime/media-use-package-lock.json` and runs
`npm ci --ignore-scripts`; its SHA-256 must equal the baseline's
`dependency_lock_sha256`, so a different dependency tree is refused.

`status` re-hashes the tree on every call and reports one of `TRUSTED_RUNTIME`,
`RUNTIME_MISSING`, `INTEGRITY_MISMATCH`, `VERSION_MISMATCH`,
`BASELINE_MISMATCH` or `DEPENDENCY_UNVERIFIED`. Regenerating a lock never
approves a release. Without a trusted lock, local project imports still work and
every external call is refused.

### Upgrade or roll back HyperFrames

Upgrading is an explicit, reviewed change; the adapter never auto-updates.

1. Update `runtime/media-use-runtime-baseline.json` with the new version,
   published SRI, dependency-lock digest and package-tree digest.
2. A human reviews the evidence and runs
   `python scripts\media_use_runtime.py approve --approved-by "<name>"`.
3. Install into a **new** runtime directory (do not overwrite the trusted one),
   then `lock` and `verify` it.
4. Run `selfcheck` offline, then `tests/test_media_use_adapter.py` and
   `tests/test_media_convergence.py`.
5. Point `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK` at the new lock.

Rollback: keep the previous runtime directory and its lock. Point the environment
variable back and verify it reports `TRUSTED_RUNTIME` against the baseline it was
produced from. Never hand-edit a lock or the per-file hashes.

### Automatic media sourcing in M5

Declare the needs once in `projects/<slug>/project.yaml`; the main entry then
resolves them with no separate media-use invocation:

```yaml
media_use:
  enabled: true
  mode: local-only
  requests:
    - {id: hero, kind: image, intent: "...", rights: {license_id: OWNED-BY-OPERATOR, source_url: OWNED, reviewed_by: me, reviewed_at: "2026-10-31", review_evidence: assets/hero.rights.json, attribution: "owner capture", synthetic: false}}
    - {id: bed, kind: bgm, intent: "...", volume: 0.18, rights: {license_id: OWNED-GENERATED-LOCAL, source_url: GENERATED, reviewed_by: me, reviewed_at: "2026-10-31", review_evidence: assets/bed.rights.json, attribution: "generated tone", synthetic: true}}
    - {id: click, kind: sfx, intent: "...", at: 6.15, volume: 0.55, rights: {license_id: Pixabay-Content-License, source_url: "https://pixabay.com/sound-effects/", reviewed_by: me, reviewed_at: "2026-10-31", review_evidence: assets/click.rights.json, attribution: "Pixabay", synthetic: false}}
```

```powershell
$env:CONTENTOPS_MEDIA_USE_RUNTIME_LOCK = "<verified lock for this host>"
python scripts\m5_production.py projects\m5-media-use
```

`stage_media_use` runs `adopt → resolve → import_record → verify` before the
asset gate. Visual imports are checked against `sources/assets.json`; BGM and SFX
are written to `script/storyboard.json` (`bgm`, `bgm_volume`, `sfx[].at`,
`sfx[].volume`) and mixed under the narration by the pinned Easel assembler.
`at` must fall inside the narration timeline, and a duplicate placement is
refused. No provider is called. A missing or mismatched runtime lock stops the
run with exit code `4` / `BLOCKED`. A project whose `project.yaml` has no
`media_use` block keeps its previous behaviour exactly.

### Isolated Easel demo is not the original runtime

The media-use demo composes through a separate, verified Easel runtime. A
successful demo and QC `WARN` do **not** mean the original `.runtime/easel`
checkout is healthy or restored; that remains a separate integrity question.

Editorial planning V1 (#216): local evidence/peer ledgers, advisory topic scores, cost lanes, native variants, calendar and series plans; research, rights and publication gates unchanged. See [EDITORIAL-OPS.md](EDITORIAL-OPS.md).

#211/#208 candidate: project the existing reviewed VIDEO copy verbatim into GRAPHIC_TEXT; bind one shared copy identity to research/copy digests, Bundle, and claim/evidence references. Assets and review remain independent. Six non-X platform offline exports only, no external drafts, status upgrades or publication; X and Xiaohongshu image excluded. Initial scope is same-repository projects/, identical Bundle, treatment and topic, exact-copy only; merged on `main` via PR #219 (12f9065d); #211/#208 stay open for real dual-format acceptance. Commands: `python scripts/shared_copy.py --source projects/<video> --project projects/<graphic>`, then existing graphic_package.py with `shared-copy.md` and exact reviewed title; `python scripts/graphic_offline.py --project projects/<graphic> --platform wechat_article --platform zhihu`.

### Local video growth diagnostics

Use `python scripts/editorial_diagnostics.py --help` and the scope example in [EDITORIAL-OPS.md](EDITORIAL-OPS.md). Read existing platform-learning CSVs; output is descriptive JSON only, not an approval, native data fetch or publication.

Use `python scripts/editorial_daily.py plan --day YYYY-MM-DD --minutes 90` for a local capacity plan; `rubric` and `review` subcommands provide an advisory, draft-bound human checklist. See [EDITORIAL-OPS.md](EDITORIAL-OPS.md). No automatic routing or approval.

Use `python scripts/editorial_issue_signals.py search --help` and the example in [EDITORIAL-OPS.md](EDITORIAL-OPS.md) to preview public issue signals, then explicitly ingest selected observations. No account login, automatic collection or publishing.

Video metric coverage: `python scripts/video_metric_coverage.py --help` audits existing local index/snapshot scope without relabeling cumulative/unknown traffic. See EDITORIAL-OPS.md.

Preregister optional experiment guardrails via editorial_experiments.py plan --min-primary-ratio and --min-quality-per-hour-ratio; review cannot select them retrospectively. See EDITORIAL-OPS.md.

Native editorial rewrite pilot: `python scripts/native_editorial_draft.py --help`; use a verified shared graphic package and the workflow in [EDITORIAL-OPS.md](EDITORIAL-OPS.md). Reviewed preview is not a production input.

Peer creative pattern review: `python scripts/editorial_peer_patterns.py init` then `review` after human annotation. See [EDITORIAL-OPS.md](EDITORIAL-OPS.md); no automated scraping.

Optional editorial scope: `python scripts/make_content.py run --project projects/<project> --mode STRICT --lane L2 --dry-run`. See [EDITORIAL-OPS.md](EDITORIAL-OPS.md). L1 graphic only; L1/L2 refuse extra media generation and H3; L3 existing gates. No time or spend guarantee; no silent downgrade.

Daily workbench: `python scripts/editorial_workspace.py --day YYYY-MM-DD --minutes 90`; optional read-only capacity panel over existing editable planner. See EDITORIAL-OPS.md.

Series planning: `python scripts/editorial_series.py schedule --help` and the example in EDITORIAL-OPS.md; reports weekly gaps and source-overlap hints from the existing queue, not actual publication counts.

Manual native copy export: native_editorial_draft.py approve then export (see EDITORIAL-OPS.md); exact-preview human attestation and current evidence/assets required; no publishing.

Local lifecycle: editorial_lifecycle.py init/status; optional editorial_workspace.py --metrics-dir .local/platform-learning shows the same view. See EDITORIAL-OPS.md.

### Verify subtitles on the final video (#301)

M5 keeps a single narration-caption lane. Each script line needs a nonempty cue and an ordered, nonoverlapping timing inside the actual narration. Older receipts with no line IDs can be matched positionally only with equal counts; current receipts carry IDs. Coverage is the duration of written cue intervals divided by total narration duration (including pauses), with the existing 80% minimum. Failed validation leaves the previous SRT and its receipt intact.

Final QC requires declared subtitles to have a matching decoded text/timing track or Easel burn evidence bound to the current subtitle bytes (SRT or authored ASS) and final MP4 bytes. That evidence is accepted from the M5 composition receipt or an output-bound sidecar written beside the MP4, and the sidecar must name the exact graded MP4 path. A plain bright band, a different track, an old receipt, or a mismatched sidecar never proves subtitles. If editing or concatenation changes the MP4 or subtitle bytes, the old burn evidence cannot approve it. Findings do not replace human review of readability or sync to speech.

### Listen to the current narration export (#326)

Technical QC uses offline FFmpeg decode of the first audio stream. It tests sustained energy and whether an ordinary stereo-to-mono mix loses it. The local signal floor is −48 dBFS RMS in 100 ms windows, with at least three consecutive windows and no more than 15 dB stereo-to-mono loss. It compares the current narration asset and line timing receipt to the current MP4 by SHA; at least 80% of active source windows must retain signal. It does not count intentional quiet gaps between narrated passages. Bookend offsets are only read from a composite receipt bound to the same MP4. These thresholds are conservative local screening heuristics, not EBU or platform loudness targets.

A technically audible mix is still not verified speech. A music bed or sound effect can pass energy checks, and neither word accuracy nor playback on an actual phone was tested. The named owner still listens to the current final export and confirms clarity, words, sync, and music balance using the existing review step. No ASR or online service is invoked.

An absent `receipts/narration.json` means a legacy or non-M5 storyboard, not a broken mix. When the sustained, mono-compatible signal check passes but that receipt does not exist, `voice_not_silence` stays `ok=true` / PASS and reports `SIGNAL_OK_PROVENANCE_UNVERIFIED` with `provenance_state=PROVENANCE_UNVERIFIED`; `narration_intelligibility` stays INFO `NEEDS_HUMAN` and its note says the M5 narration receipt is absent. A receipt that IS present must verify: malformed JSON, an unexpected schema, a missing or out-of-project audio asset, or a SHA-256 mismatch fails closed as `NARRATION_UNVERIFIED` (`ok=false`, FAIL when narration is required). An absent receipt never excuses silent, click-only or mono-phase-cancelled audio, which still fail `voice_not_silence`.

### Force rerender of a motion placement (#311)

Use `produce_video.py --rerender-shot <placement-id>` with the usual project and mode. Only the requested placement bypasses its cache; other valid clips reuse their cache. The M5 result is `RENDERED` only after the adapter reports actual non-reused execution and the named clip's project receipt matches current output bytes. Remotion and the two existing Huashu lanes understand the request; Manim and Motion Canvas do not, and stop before starting a render. The new clip may have the same SHA if rendering is deterministic.

A routine forced render or registration error restores the existing target and local indexes in the unified M5 path and aborts this run; old output is historical, not current success. This is a single-writer recovery scope, not a process-crash or concurrent-writer transaction. The Remotion adapter stages fresh output and rejects exit without a new file. Run local preflight first; absent pinned node_modules is a runtime blocker, not a render result.

### Validate the narration-to-shot schedule (#318)

M5 validates the ordered narration lane before storyboard or motion work. Each written line has a unique ID; a timed receipt with any IDs must match every line in its authored order, without duplicates, omissions, or mixed ID/position fallback. Unlabeled historical receipts may be read positionally only with exactly one valid time row per written line. Reused local audio is checked before replacing the current narration asset or receipt.

Give each visual placement its own ID and keep placements grouped in script order. Multiple visual placements may support the same line in that group. Times must be finite and stay within measured audio; independently rounded times may differ by one millisecond at a boundary. Normal pauses between lines remain on the previous visual segment. The final visual ends with the last measured narration interval, not with unrelated tail silence. An invalid input stops rather than sorting, dropping or inventing an interval. Valid timings are not proof that the audio says the correct words, and still do not authorize a render, platform operation or approval.

### Restricted security triage (#314)

| Evidence | What it proves | Who follows up |
|---|---|---|
| ContentOps repository-policy CI | Repository governance on that revision, not security closure | CI maintainer |
| Separately authorized Workbench review or hosted alert | A signal within the declared check scope, not confirmation or equivalence to CI | Repository security maintainer |

Record the exact revision, approved check/version, scope and restricted evidence reference in the existing private security case or role-restricted alert interface. Unknown scope or status stays UNKNOWN. Correlate only by an opaque case ID explicitly confirmed by the maintainer. Preserve distinct observations in the restricted case; do not merge by category, count or wording. For example, observations A and B can share one confirmed case ID; C with the same category but a different ID and D without a confirmed ID remain separate. This is a synthetic example, not a scan result.

The security maintainer assigns and rechecks open cases. Confirmed fixture exceptions require scoped authorization and a reevaluation date, not lower thresholds. Confirmed incidents go through the existing authorized response process. Public reports show only aggregate dispositions (fixture, restricted investigation, handled, unknown); do not expose IDs, locations, values or raw output. No scan, disposition, exception or hosted setting is changed here. See [GitHub alerts](https://docs.github.com/en/code-security/concepts/secret-security/about-alerts), [GitLab security detection workflow](https://docs.gitlab.com/user/application_security/secret_detection/pipeline/), and [Huawei Cloud alert handling](https://support.huaweicloud.com/intl/zh-cn/usermanual-dsc/dsc_01_4394.html).

### Require a specific video orientation (#324)

`video_deliver.py plan --project <project> --variant horizontal` requires the already selected output to be a current, named-review-approved native 1920×1080 edit with native-source QC. This slice adds no renderer or actual 16:9 media: native horizontal must be supplied as an independently reviewed external selection, and its end-to-end rendering remains unverified here; no gate is relaxed. It measures the actual display dimensions and checks that the file decodes; it never searches for an alternative. Likewise, an explicit `--variant vertical` refuses a selected landscape. For preview only, `plan --diagnostic-video <file.mp4> --variant horizontal` can inspect an unreviewed landscape and labels it diagnostic. With no variant flag, the existing exact-primary selection still applies. A blurred-pad carrier remains diagnostic; to deliver a different edit, produce and review that edit first. No publish authorization is implied.

The orientation probe applies pixel aspect to coded width before display rotation. An explicit dispatch may decode again immediately before command planning; this intentionally does not rely on the cached package to prove current file readability.

### Extract a frame from the current video revision (#325)

Use `video_deliver.py pack --project <project> --thumbnails` to crop three mechanical, not designed, cover candidates from the current first-caption endpoint (or the start if none is recorded). If the time is outside the actual video track or FFmpeg produces no image, the package contains no cover from that attempt. The previous output remains historical. The package records source video SHA, requested time, and image SHA and dimensions. Status and dispatch reject stale or legacy thumbnail mappings without matching provenance; re-pack rather than reusing old cover paths. Changing the caption anchor requires re-packing even if the video bytes did not change. This offline operation does not prove that a platform accepted the cover.

### Move a video delivery package (#323)

Move or copy the complete project directory. The package stores project-relative video, thumbnail, caption source and diagnostic carrier references. Status and dispatch resolve them against the project supplied now, not the original workspace. Unchanged reviewed bytes keep their identity; stale/missing media still blocks, and a changed caption or cover requires repacking. Older absolute-path packages must be replaced with `video_deliver.py pack`; they are not guessed or migrated automatically. Dispatch command receipts describe one invocation and may show then-current absolute arguments. They are not portable or replayable plans.

### Check the actual display aspect (#312)

The video plan measures exact display aspect from decoded stream metadata: coded width/height times sample aspect ratio, then rotation. The probe considers only the primary display video stream; attached cover artwork and timed thumbnails are not measured as the film, and a file with only attached artwork blocks. Display dimensions shown as integer pixels are for readability only; exact ratio checks never round 3:4 into 9:16. An absent/unspecified sample aspect uses the standard square-pixel default; invalid metadata, unsupported rotation or zero dimensions block. This does not change platform settings or the orientation you requested. Repack an older package if its aspect evidence is missing or disagrees with the current file.

### Reopen a video project without changing its voice

`make_content.py check` and `run --dry-run` validate the saved narration choice for this checkout. `NARRATION_INVALID` means the choice is missing or unsupported here; no replacement voice is selected. Keep the original inputs and return to the workflow that supports the reviewed recording, or explicitly record a different choice. `NARRATION_CHOICE_STALE` means the choice changed after preflight: recheck it before execution. Neither state authorizes synthesis, audio transfer or publication.

## 11. Deliverable storage destinations

See [STORAGE-DELIVERY](STORAGE-DELIVERY.md) for the full contract (registry, adapters, receipt, policy).

```bash
python scripts/storage_deliver.py destinations
python scripts/storage_deliver.py deliver --source projects/<slug>/06_delivery --destination local --target 2026-12-31/<slug>-delivery
python scripts/storage_deliver.py deliver --source projects/<slug>/06_delivery --destination local --target 2026-12-31/<slug>-delivery --apply --receipt .verify-tmp/storage-delivery.json
python scripts/storage_deliver.py verify --source projects/<slug>/06_delivery --destination local --target 2026-12-31/<slug>-delivery
```

Destinations are declared in `config/storage/destinations.json` (`local` default; `feishu` via official `lark-cli`; `google_drive` via `rclone`; `baidu` via official `bdpan` CLI in WSL/Linux/macOS). Without `--apply` nothing is copied. Overwrite requires `--approve-overwrite`; L2+ to a cross-border destination requires `--authorize-cross-border`; L3 is refused everywhere. Live cloud transfers remain `NOT_RUN`; offline adapter tests use injected runners. `video_deliver.py pack --storage-destination <id>` runs the same optional post-pack step.
