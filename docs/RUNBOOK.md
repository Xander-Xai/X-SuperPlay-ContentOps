# Runbook

[English](RUNBOOK.md) | [简体中文](RUNBOOK.zh-CN.md)

> Real executable commands. Derived from actual script behavior, not assumptions.

> Last verified: 2026-12-26. `qc_video.py` and `video_deliver.py` calculate display geometry from sample aspect ratio and rotation. Unavailable dimensions or conflicting rotation metadata block the check.
> Last verified: 2026-12-25. Use platforms.py route, project adaptation, STRICT production, then video_deliver.py plan/pack for just the selected platform. Supply this episode’s signed script/platform-copy.json. See [the platform matrix §4](DUAL-LINE-PLATFORM-MATRIX.md). Local packaging is not account access.
> Last verified: 2026-12-24 (graphic-workflow remediation branch, based on `main` @ `63b46a20`). Adds `scripts/batch_deliver.py --manifest`, `scripts/creator_grill.py`, `scripts/graphic_image.py`, and audited retry `scripts/draft_attempts.py supersede --attempt <sha> --reviewer <name> --reason <text> --confirm-no-draft`. `copy_review.py --batch` includes `x` and co-signs eligible research.
> Updated: 2026-12-24. Graphic batch review/execute now consume the shared plan, image checks and writing-context receipt; `scaffold`, `handoff-review` and `metrics-review` have explicit preview/confirm flows. Code changes were not runtime-tested in this pass; live platform identity/readback remain unverified.
> Last verified: 2026-12-22, `main` @ `b23c3870`. Canonical graphic commands are `graphic_brief.py` and the seven `*_deliver.py` entries plus `x_longform.py`. `graphic_deliver.py` and `dispatch` are fail-closed. `graphic_daily.py plan` is read-only.
>
> Last verified: 2026-12-21 (PR #387, `wechat_article` slice). New WeChat entries: `scripts/gzh_brief.py`, `scripts/gzh_deliver.py` (stops at draft, never mass-sends), and `scripts/codex_imagegen.py` (uses `process_utils.hidden_run`); `wechat_draft.py` now routes dual credential slots (`WECHAT_1_*` / `WECHAT_2_*`).
> Last verified: 2026-12-17 (X local candidate). The supported X learning entries are `x_learning_loop.py analyze` for offline post metrics and `x_experience_ledger.py` for the private ledger; see [supported inputs and permissions](X-LOCAL-LEARNING-LOOP.md).
> Last verified: 2026-12-13 (post-merge #259). Re-ran `scripts/paid_lease.py list`
> and `scripts/x_daily.py status` on `main`; the commands, exit codes and the
> machine-wide billing state directory below are unchanged. This entry records the
> squash commit's 2026-12-13 date, not a new change in behaviour.
> Last verified: 2026-12-12 (paid-request recovery). Re-read `paid_lease.py`, the
> native T2A success ordering and the H3 task-reference writes; §8.1 now documents
> the real machine-wide state directory, the `scripts/paid_lease.py` console and
> what each provider can actually recover.
> Last verified: 2026-12-12. X daily-ops M1: `status` now returns a `queue`/`candidates` summary and `missing_inputs`; `discover` runs the offline hotspot router; drafts bind to `ContentIntent`; reply advisories and long-form `NOT_SUPPORTED`; the workbench renders the read-only X panel.
> Last verified: 2026-12-11 (P0 security branch). Documented the paid-request lease commands and the approved-Bundle consumption rule; re-read the P0-01..P0-07 diffs; unrelated commands unchanged.
> Last verified: 2026-12-09 — behavioural diff reviewed for this change; unrelated facts in this document unchanged.
> Last verified: 2026-12-08. Re-read the X V2.0-R1 diff (experimental cadence, text-first default, short-post review scoping, status compatibility); no unrelated facts in this document changed.
> Last verified: 2026-11-26. #219 shared copy and offline graphic paths reviewed; #219 merged on `main` (12f9065d).
> Last verified: 2026-11-26 (editorial planning slice; previous checkpoints remain historical).
> Last verified: 2026-11-21. The M5 diagnostic CLI and receipt paths are unchanged by #204/#205 ASR/subtitle module extraction. No external transcription or rendering is asserted by these offline regression checks.
> Last verified: 2026-11-14: X CLI now accepts `--post-format text|image` on `--new` (image is legacy default). A text package has no image/ALT upload step; image-format posts still require genuine PNG/JPEG+ALT. `--package` never posts, and only a human-confirmed X status URL can be recorded by `--mark-published`.
> X policy: Strategy canonical SOP and registered account DNA; source metrics and publishing still require human verification.

## 0. Environment check

```powershell
python scripts/doctor.py
```

Checks: Python ≥3.10, Node ≥22, FFmpeg, ffprobe, git, Easel checkout (v0.3.0 active; v0.2.1 rollback), repo layout.

Expected: all OK. If Easel checkout fails, run bootstrap (§1).

## 1. Bootstrap (first time or after cleanup)

```powershell
python scripts/bootstrap.ps1    # Windows
bash scripts/bootstrap.sh       # WSL/Linux
```

If Easel runtime is missing/broken:

```powershell
python scripts/resolve_easel.py --bootstrap
```

Acquisition ladder: git clone (Strategy A) → release archive (Strategy B) → BLOCKED.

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
`runtime/easel-engine-switch.json`. A target that is not installed, or that fails
verification, is refused and nothing changes. Then re-render a golden project and
compare its sha256 — the 2026-11-15 switch left `projects/m5-easel-pin` byte-identical.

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
refuses to record a copy decision without it. Formal production is only `make_content.py run --mode STRICT`; direct M5 CLI is pronunciation-check only, and the direct producer accepts explicit local diagnostic mode only.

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

`make_content.py run --mode STRICT` is the sole formal entry. Direct `produce_video.py` accepts only explicitly local `--diagnostic --mode AUTO/REVIEW`, without credentials, online narration/avatar generation or overwriting approved production. Direct M5 CLI is read-only pronunciation checking. The old audio-first, evidence-package and motion-film producers are retired; their records remain.

Use the single stable entry. It asks seven gates, records the answers, and writes
the load-bearing `account_slug` block that makes account DNA drive the cloned
voice, the avatar defaults and the Huashu motion backend:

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

- `answer` also materialises `00_brief/evidence-pack.json` and
  `sources/source-refs.json` from `project.yaml`'s `source_refs` (or, for a
  GRAPHIC_TEXT project, from the draft's citation links). Without the latter
  `stage_motion` blocked and the film fell back to static cards.
- `stage_script` now writes one markdown citation (a title plus a followable
  url) per claim into
  `script/master.md`, and `evidence_links` counts them.
- `runtime_readiness` fails when a chosen capability cannot execute on this
  host: `MINIMAX_SUBSCRIPTION_KEY` / `MINIMAX_API_KEY` for the cloned voice,
  independently authorized ASR detector evidence for account-bound production
  (explicit owner-reviewed pinned local Whisper runtime plus existing authorized narration; missing inputs block, no key authorizes audio upload), the Huashu runtime
  and `sources/source-refs.json` for motion, and
  `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK` for a local BGM track.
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

Narration is the offline Windows SAPI voice; no network TTS is called. The run
always ends at `PENDING_FOUNDER_REVIEW` with `production_ready: false` — a green
QC is not publishing permission (ADR-005).

The default `asr_backcheck` stage reports `SKIPPED`, with no network request,
even when a provider key exists. Account-bound production blocks before new
voice/provider work; the required detector still needs an independently
accepted local or authorized route. A transcript never approves pronunciation
or production. See [ASR-BACKCHECK.md](ASR-BACKCHECK.md).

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
python scripts\video_deliver.py record --project projects\my-video --platform douyin --url <real-url> --confirmed-by <name> --published-at <ISO-time> --artifact-sha256 <sha256> --confirm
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
  the manifest's `platform_account`; the receipt records both values and `machine_verified: false`.
  Platform preview mode rejects `--regen-cover` / `--regen-images`; generate with
  `graphic_image.py generate`, complete digest-bound visual review, then run delivery without
  regeneration flags. An explicit regen flag during execute may create an image, after which the
  image review gate blocks draft creation until that image is reviewed. Do not use
  `graphic_deliver.py --all`. That entry and `platform_delivery.py dispatch` are fail-closed
  (`DEPRECATED_ENTRY_POINT`) before Playwright or the bridge. `login --then-deliver` is refused.
- `graphic_daily.py plan` is read-only. Preview `graphic_daily.py scaffold --manifest <path>` before
  adding `--confirm`; it creates only missing target files, never overwrites existing work, and
  stages shared assets under each target's `assets/shared/`. Use `handoff-review` to preview or
  confirm a receipt/copy-fingerprint record, and `metrics-review --windows-json <json>` to preview
  or confirm the three metrics windows. Both commands write the manifest only with `--confirm`.
  `graphic_operations.py` records a human publication; a draft receipt is not a publish.
  `bundle_draft.py` and `graphic_studio.py` do not publish.
- `gzh_workflow_run.py` is a read-only diagnostic, not the WeChat delivery path. Use `gzh_deliver.py`.
- For a WeChat attempt stuck at reconciliation, inspect the full 64-character `attempt_sha256`;
  after confirming no draft exists in the official backend, use
  `draft_attempts.py supersede --store wechat --attempt <sha256> --reviewer <name> --reason <text> --confirm-no-draft`.
- X Articles long-form drafts can sync via `wechatsync:x` to `https://x.com/compose/articles/edit/<id>` (draft-only, never publishes; requires an X Articles-enabled account signed in inside `.runtime/wechatsync-browser`): use `python scripts/x_longform.py <project> --id <id> --sync-draft` or `python scripts/x_deliver.py --project <dir> --id <id> --sync-article-draft --execute`. `batch_deliver.py` automatically schedules X Article targets in Stage 3 (`stage3_shared_wechatsync`); 280-char short posts and threads remain manual handoff cards.
- The uploaders and the `wechatsync` bridge live in the gitignored `.runtime/`
  tree and are invoked across a process boundary; they are never imported.

## 5.8 GZH workflow status

```powershell
python scripts\gzh_deliver.py --help
python scripts\gzh_runtime.py status
```

`gzh_workflow_run.py` is diagnostic-only and is not the delivery step. `gzh_runtime.py` stays `VERIFY_ONLY`: `execution_authorized` and `publish_authorized` remain false.

`gzh_workflow_run.py` runs the read-only chain (runtime deps → identity → matrix
validation → clean-room hygiene → SDK adapter self-test → the 10 gate checks)
and writes a status receipt. It never advances a gate and reports a blocked gate
with its real error count. `gzh_runtime.py` stays `VERIFY_ONLY`:
`execution_authorized` and `publish_authorized` are always false.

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
`final/<slug>.mp4`. For each independently prepared account/platform slot, review the exact current
video, contact sheet and platform copy. Complete the existing human-review scorecard
with a named reviewer/time, all eight scores, total >= 80, no hard fail,
decision and state APPROVED, and production_ready true. Never copy old approval
or fill digests by hand. The program checks the selected current STRICT output,
technical/visual evidence and source/Bundle/copy identities; old or changed receipts
need renewed review.

Use `video_deliver.py pack --thumbnails` for the local package, then the native editor
yourself. `video_deliver.py status`, the mother adaptation index and `ops_brief.py`
read the same authority and show the next action, not a separate stage counter.
After genuine manual publication, use `record` with all arguments shown above;
it records named operator evidence only, not network readback. An unrecognized
share link or unsupported work URL form requires manual reconciliation. Existing
unknown or stale delivery/publication evidence must be checked before any retry.
The optional `status --metrics-dir` reads the existing authorized same-age index;
missing observations stay UNKNOWN. Never infer publication from a tool exit.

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
python scripts\dev_check.py          # the gate: repo policy, subprocess policy,
                                    # skill references, docs, i18n, smoke tests, whitespace
python scripts\test_basic.py        # script-level smoke suite on its own
python tests\test_m5_evidence.py    # one suite
```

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

**Inspect media coverage before handoff.** `qc_video.py --video <name>.mp4` and `video_deliver.py plan/pack/status` re-read actual picture timestamps; `VIDEO_TIMELINE_INCOMPLETE` requires a new render, not a longer container header. For a declared music/native-bed mix, incomplete or missing timed audio blocks before replacing the existing final, also after subtitle burn. An intentionally mute storyboard remains mute. The native-bed mixer takes existing declared source files only; its listening and permission checks are separate.

For `UPSTREAM_CURRENT_RUN_OUTPUT_REQUIRED`, do not reuse the old runtime `outputs/<topic>/final.mp4`: the renderer returned but did not create this attempt's file. Restore only missing declared inputs or rerun normally; the adapter keeps the prior project final and previously existing historical intermediate. For `COMPOSE_INPUT_CHANGED` or `M5_COMPOSE_ATTEMPT_IDENTITY_REQUIRED`, reopen the current storyboard/selected material and start a new run; no old review is transferred. `compose.json` includes the successful attempt ID, exact used-input digests and promoted output digest. Only this attempt's temporary intermediates are cleaned.

When VIDEO_PROJECT_BUSY, another cooperating local writer or packer owns this project; do not start duplicates or delete its lock. VIDEO_PRODUCTION_RECOVERY_REQUIRED means an interrupted producer was detected: rerun the original producer after reviewing intended inputs; it restores the previous canonical edition before any new work. Old/advisory receipt versions lacking the final-identity binding require a current complete run. An avatar-native-horizontal refusal requires a separately approved portrait/no-bookend choice or genuinely implemented native landscape bookends, never turning a requested feature silently off. Independent QC now uses the same project lock; preserve the separate diagnostic/approved-edition boundary.

### Evidence-led visual design (video, before a formal render)

After the existing pre-copy research and creator-Grill Me approval, decide
what each beat teaches or proves. A concept explanation can use an original
mathematical diagram with trusted definitions and reproducible values; a tool
experiment uses its actual source/command output or a rights-cleared recording,
not an invented UI. Keep the account DNA and the same visual objects across
related steps. Use a separate native horizontal/vertical layout only where
declared; never stretch or blur a portrait slide into native landscape.

For an internal visual-treatment diagnostic, an explicitly provisioned pinned
HyperFrames 0.8.222 can use its own `init --skip-skills --skip-transcribe`,
local fonts and GSAP, `check` with key times, and `render --format png-sequence`
with no audio inputs. Encode only those actual frames with `-an` if a silent
review file is needed. Draft #423 connects the explicit, independently supplied
short export to the existing M5 motion/asset/storyboard chain: choose
`motion.backend: hyperframes`, an explicit `motion.shot_plan` and the import
contract in [Animation specification](PRD-ANIMATION-SKILLS-INTEGRATION.en.md).
The adapter verifies bytes, sources, rights declarations, native dimensions
and silent 30fps frames; it does not execute HTML or attest to the export's
renderer. The current media-use pin supplies no general video execution grant. Do not create an unreviewed competing production path, call
TTS/music/effects, or run arbitrary downloaded compositions; keep the project
local and separate from publication. Check actual decoded phone-width frames,
math glyphs, transitions, evidence overlays and visual dwell time before
asking a human to judge. A missing installed runtime is BLOCKED.

When `AUTO_MOTION_SEMANTIC_TOO_DENSE` occurs, use the already supported
`visual_shots` arrangement to give each named operation its own timed beat,
or an explicitly planned trusted-definition math clip. Auto motion no longer
maps attention/Transformer text to unrelated LoRA, quantization or VRAM labels;
it cannot infer an attention matrix or a Q→K→V process from a list of names.
The current Manim/Remotion clip paths still require real native-landscape
capability verification before being selected for a Bilibili native slot.


### Draft #423: cue preparation and exact listening

For a newly allocated video platform slot or shared-Bundle video, after Grill Me,
research and copy review, inspect every cue in the existing reviewed
`script/lines.json` (or the legacy direct `script/script.json`). Record
`pronunciation: []` if no exception was identified, otherwise e.g.
`[{"anchor":"这一行","reading":"zhè yì háng","reason":"matrix row"}]`.
“行走 / xíng” has its own cue, never a global replacement. Anchors must occur
once in the spoken string and cannot overlap; the narration and written caption
are not rewritten. Technical names and versions may use the same scoped rule.

For subtitles, record `caption_zh` and `caption_en` in the reviewed beat;
the bridge builds the single-line combined caption as `中文 / English`.
A specifically reviewed single-language exception is `caption_exception`
plus the one available language. Drafts must not be truncated or rendered in
a tiny font; shorten/split the beat and re-review if the target native layout
cannot fit. Both supplementary language SRTs use the same measured timeline.
Every cue has exactly one positive, ordered, nonoverlapping interval, and the
strict combined ASS burn refuses overlap/collapse/line wraps. No claim of
translation accuracy or mobile legibility is made by these mechanical checks.

`make_content.py answer --narration existing` selects an explicit local recording
at `assets/voice/reviewed-input.wav` and related metadata at
`receipts/reviewed-narration.json` (project-local, do not commit). Its existing
receipt format requires `sha256`, `text_sha256` and measured `lines` with
matching `line_id`, `start`, `duration`. For a declared special reading,
`m5_production.py <project> --check-pronunciation --narration-audio <file> --narration-receipt <file>`
prints the exact review material (not an approval); a real listener must supply
`pronunciation_review` containing the returned review material, method
`HUMAN_LISTENING`, decision `ACCEPTED`, name and timezone-aware `reviewed_at`.
Never invent reviewer identity, audio or listen time. SAPI/MiniMax have no
verified cue override in this candidate; declared special readings block both
providers rather than silently guessing. Changing cue, timing, actual audio
or current subtitle tracks invalidates the prior applicable proof. This is the
binding/checking mechanism, not an acoustic correction or approval of a real
voice.

Until the independently authorized detector path is supplied, account production
remains blocked even with a valid named listening receipt; these are distinct
gates. Existing historical scenes without this opt-in remain readable as
historical evidence, not newly verified work.


### Draft #423 A/B-roll placement contract (SPEC)

See [SPEC-VIDEO-AROLL-BROLL.md](SPEC-VIDEO-AROLL-BROLL.md). The reviewed
`script/lines.json` may carry an ordered `visual_shots` alongside narration
beats. For a new native video platform slot, declare each placement's unique
shot ID, cue ID, primary/supplementary role (`roll: A_ROLL | B_ROLL`),
`visual_role: proof | demo | explain | context | transition`,
`motion_mode: SOURCE | ANIMATE` and why it matters (`visual_focus`). Keep
the asset mapping in the existing `script/asset-map.json`; the bridge must
carry the exact authored shots. A faceless technical explanation can have a
continuous A-roll diagram; B-roll is optional when it would add no value.
A stock clip may supply context or transition only, never act as the primary
visual or claim evidence. Proof requires current factual evidence support,
an actual asset permitted for display, and matching claims. The old intake
crop declaration does not prove the real source is redacted. In this batch,
SOURCE is kept unchanged and ANIMATE is the only requested rendering subset;
only actual current selected media can populate the final storyboard. Actual
video source windows are checked from decoded frames before assembly; a
short clip must not be padded as a longer demonstration. Explicit visual
clips use the reviewed narration spine (dub), not accidental source audio.
An asset, current source window or reviewed shot change invalidates handoff.
This is a local engineering contract. Physical silent recording derivatives
are now connected in this Draft; authentic recordings, actual rights and
human review, stock downloads, voiced works and platform acceptance remain
separate owner-controlled checks.

#### AB05 recording → reviewed visual (Draft #423)

Use the existing private/local project for the target platform. The 1024
account permits cropped recordings; Future Intelligence still forbids manual
recordings. First admit the actual owner-supplied recording, with a verified
current claim and what it shows; next materialize the selected crop and
range, e.g.:

```sh
python scripts/ingest_recording.py --project <local-project> --file <owner-recording> --claim C-01 --source-ref <recorded-source> --crop 32,24,64,48 --in-ms 500 --out-ms 2500
python scripts/ingest_recording.py --project <local-project> --derive-from <raw-id> --in-ms 1000 --out-ms 2500 --redact 16,12,16,16
```

Coordinates are even pixels (redactions relative to the cropped frame).
Use an explicitly prepared non-rotated, square-pixel, zero-origin CFR
recording; unknown/variable timing is blocked in this contract. The
derivative is silent; the project narration remains the separate spine.
Preview the exact complete clip and inspect the returned `unapproved_review_template`;
the creator fills the existing rights-review record at the suggested local path:
real reviewer/date, actual media license and complete privacy, semantic
context and inclusion-rights confirmations. Never auto-fill true. Then:

```sh
python scripts/ingest_recording.py --project <local-project> --register-cut <derived-id> --review-evidence receipts/recording-derivatives/<derived-id>.review.json
```

Use the admitted derived ID in the existing asset map and a SOURCE
placement for its reviewed claim. No raw image, no original recording audio,
no alternate filename pretending to be reviewed. Changed source/claim,
privacy review, recipe or rendered bytes invalidates the existing authority.
Real footage and complete author review are still required; this does not
authorize publishing.


#### AB06 offline stock B-roll selection (Draft #423)

Author a current B_ROLL context/transition SOURCE shot before seeking a
supplement. Plan without external requests, then provide an independently
lawfully obtained local silent clip/image and its exact public source identity:

```sh
python scripts/make_content.py broll --project <local-project> --action plan --shot-id <shot> --seconds 1 --kind video --keyword "<visual purpose>"
python scripts/make_content.py broll --project <local-project> --action import --file <local-silent.mp4> --provider pexels_videos --provider-id <source-id> --source-url <official-page> --author "<credited creator>" --license Pexels-License --shot-id <shot> --seconds 1
python scripts/make_content.py broll --project <local-project> --action review --asset-id <asset-id> --shot-id <shot> --seconds 1
python scripts/make_content.py broll --project <local-project> --action select --asset-id <asset-id> --shot-id <shot> --seconds 1 --review-evidence <project-local-review>
```

The reviewer fills the returned unapproved rights template only after
watching the whole actual clip, confirming third-party rights, relevant
placement and absence of misleading endorsement/standalone distribution.
No auto-signing, source audio, padding, repeated stock video or proof/demo
substitution; actual layout, bytes and window must match. The canonical
asset-map and authored shot are updated together; pending unused inventory
does not change the current film. A changed clip, cue, rights or selection
revokes the handoff. Real provider API access and downloading are blocked in
this release; offline tests and manually supplied material are not a live
provider or platform acceptance.

#### AB08 — 唯一正式视频入口 / Canonical video entry (Draft #423)

`account_route.py` → `make_content.py answer/check/run --mode STRICT` (internal produce_video/M5) → `video_deliver.py` local manual handoff. An approved shared Bundle + brief is a mother, not a platform film: `platform_adapt.py plan/prepare` gives independent native children. 1024 has five declared local targets including Kuaishou; Future Intelligence has three (Bilibili native horizontal). Kuaishou remains spec-only; YouTube is unassigned. No verified video draft or external posting; actual audio/listening, production quality, owner and platform validation remain blocked/NOT_RUN. See [SPEC](SPEC-VIDEO-AROLL-BROLL.md).

#### AB07 local ASR / 本地口播检测 (Draft #423)

For current accounts, prepare the one reviewed local runtime and the exact permitted `reviewed-input.wav` plus `reviewed-narration.json` using [ASR-BACKCHECK](ASR-BACKCHECK.md). `make_content check` enforces both; the current cue helper can provide unsigned local-ASR source material. No online TTS/ASR or native-shot sound is enabled. Actual complete-video listening remains independently signed. The current A/B plan includes account `dna_role`; actual verified recording share and measured static holds are hard gates, and the creator reviews any default composition drift. Do not call a silent clip or typed receipt a publishable work.

Final A/B-roll handoff: see [SPEC §9–10](SPEC-VIDEO-AROLL-BROLL.md). Use the existing project-local reviewed narration and exact offline detector before formal composition; arbitrary/natively mixed source audio cannot replace it. Native speaking-camera audio requires an authorized continuous original plus real synchronization acceptance. Five platform types / eight account targets have local/manual workflow contracts only; verified native drafts 0/5 and live targets 0/8. Owner performs the native editing/publish, then supplies actual identifiable URL/time and same-age observations. No automatic website, upload, publication, paid or interaction action is enabled.
