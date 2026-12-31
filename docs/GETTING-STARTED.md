# Getting Started — Creator Guide

[English](GETTING-STARTED.md) | [简体中文](GETTING-STARTED.zh-CN.md)

> Last verified: 2026-12-31 — #550 Round 10 cleanup: the #464 row states the engine-neutral video main chain (HyperFrames 0.10.75 shot-spec render + FFmpeg compose; Pillow 12.3.0 + FFmpeg cross-check/offline fallback) and the retirement of the Easel v0.2.1 rollback engine.
> Last verified: 2026-12-29 (Issue #539: `scripts/contentops.py` stage detector, offline status summary, and this bilingual creator guide). Offline and read-only facts only; every live platform step below is `NOT_RUN`.

This guide is for a self-media creator going from an empty checkout to a weekly
operations loop. It does not replace the [RUNBOOK](RUNBOOK.md); it names the
shortest correct path and tells you what to run next through
`scripts/contentops.py`.

The one rule behind every command: **the CLI never approves, publishes, spends
or invents a status.** A person signs each human gate, publishes on the
platform by hand, and records what actually happened.

```bash
# Ask "where am I and what is the one next command?" at any time:
python scripts/contentops.py next --project projects/<slug>
python scripts/contentops.py next --project projects/<slug> --json
```

`next` reads project files and receipts only. It creates no files, modifies
no files, never auto-approves a gate, and always reports
`production_ready: false` and `publish_authorized: false`.

## 1. The 0 → 1 five-step loop

### Step 1 — Install and check the environment

```bash
python -m pip install -r requirements.txt
python scripts/doctor.py
python scripts/contentops.py doctor          # same doctor, forwarded
python scripts/contentops.py status          # offline registry + routes + local health
python scripts/contentops.py status --json
```

`contentops.py status` is offline: it reads the platform registry
(`1 INTEGRATED / 8 PLANNED`), the seven graphic delivery routes and local
readiness, and makes no network call and no credential read. Optional track
extras (`.[video]`, `.[graphic]`, `.[metrics]`) are declared in
`pyproject.toml`.

### Step 2 — Pick an account, create the project, research and grill

Tracked account slugs are `x-superplay-1024` and
`x-superplay-future-intelligence` (graphic + video DNA) and
`x-superplay-english` (X). Pick one; the account DNA is what chooses the
pipeline.

```bash
python scripts/new_project.py --slug my-video --title "My video" \
    --account-slug x-superplay-1024
python scripts/contentops.py next --project projects/my-video
```

Every new project starts at `precopy-research`. Copy never precedes research:

```bash
python scripts/preresearch.py init --project projects/my-video
python scripts/preresearch.py intent --project projects/my-video  # copies the router's ContentIntent
# fill 00_preresearch/{project-reading.md,outline.md,evidence-list.json,boundary.md}
python scripts/preresearch.py check --project projects/my-video
python scripts/preresearch.py approve --project projects/my-video \
    --reviewer "<name>" --opinion "<what you verified>" --confirm
```

Then record your own creator viewpoint. AI may ask questions and transcribe
your answers verbatim; it must never invent your experience:

```bash
python scripts/creator_grill.py init --project projects/my-video
# answer Q1–Q4 yourself in 00_preresearch/creator-grill.md
python scripts/creator_grill.py check --project projects/my-video
python scripts/creator_grill.py confirm --project projects/my-video \
    --reviewer "<name>" --opinion "<your own answers>" --confirm
```

Then sign the copy review (a human decision bound to the copy fingerprint):

```bash
# Video / graphic package (script/ or draft.md):
python scripts/copy_review.py projects/my-video --check
python scripts/copy_review.py projects/my-video --approve \
    --reviewer "<name>" --opinion "<what you decided>" --confirm

# Graphic delivery project (brief.json + article.md):
python scripts/copy_review.py projects/my-article --delivery --check
python scripts/copy_review.py projects/my-article --delivery --approve \
    --reviewer "<name>" --opinion "<what you decided>" --confirm
```

### Step 3 — Produce: 7-platform graphic packaging or the video M5 chain

**Graphic line (7 platforms).** Build a delivery brief, then run the matching
delivery entry:

```bash
python scripts/graphic_brief.py --platform zhihu --account x-superplay-1024 \
    --out projects/my-article/brief.json
# Offline preflight per platform (no external write, no draft created):
python scripts/gzh_deliver.py --project projects/my-article       # wechat_article
python scripts/zhihu_deliver.py --project projects/my-article
python scripts/juejin_deliver.py --project projects/my-article
python scripts/csdn_deliver.py --project projects/my-article
python scripts/toutiao_deliver.py --project projects/my-article
python scripts/weibo_deliver.py --project projects/my-article
python scripts/x_deliver.py --project projects/my-x --id <content-id>
# Offline batch dry-run across several platforms:
python scripts/batch_deliver.py --manifest <manifest>
```

**Command boundary.** The commands above are offline preflights: they validate
the brief, upstream reviews and local artifacts and write only local preview
files. Creating a platform draft or handoff package (`--execute`) is an
external write. It requires **explicit prior authorization** and, for formal
batch execution, a reviewed manifest plus named confirmation. `contentops.py
next` prints only the offline preflight; it never prints or runs the execution
flag for you. A delivery receipt is valid only when it is a current verified
handoff bound to the approved copy (for example a `DRAFT_READBACK` receipt with
`published: false` and a passing readback, or an `x` `MANUAL_PACKAGE`). Missing,
empty, failed, stale or scope-mismatched delivery evidence never advances the
project; if a receipt cannot be verified, run the authoritative platform
preflight (or `graphic_daily.py` checker) instead of editing receipts by hand.
A delivery receipt (for example `zhihu-delivery-receipt.json`) records a
draft/handoff package with `published: false`. It is **not** a publication.

**Video line (evidence-first M5 chain).** `scripts/make_content.py run` is the
single production entry. It verifies the eight production gates (`account`,
`copy_review`, `evidence_links`, `asset_sufficiency`, `avatar_bookends`,
`style_audio`, `runtime_readiness`, `precopy_research`) before producing.
`scripts/m5_production.py` and `scripts/produce_video.py` are debug/internal
diagnostics only: they skip those gates and must not be used for production.

```bash
# Single production entry:
python scripts/make_content.py answer --project projects/my-video --interactive
python scripts/make_content.py check --project projects/my-video
python scripts/make_content.py run --project projects/my-video --mode STRICT
# QC and human review inputs:
python scripts/qc_video.py projects/my-video           # technical QC receipt
python scripts/qc_visual.py projects/my-video          # contact sheet for the human review
# Debug/internal diagnostics only (not production):
python scripts/m5_production.py projects/my-video
python scripts/produce_video.py --project projects/my-video --diagnostic
```

A video is not reviewed until a human watches it and fills
`receipts/human-review.json` for the exact `video_target` and `video_sha256`
(`decision: APPROVE/APPROVED`, `reviewer`, `reviewed_at`, `scores`). No script
auto-approves this gate. Handoff packaging uses
`python scripts/video_deliver.py pack --project projects/my-video`.

`python scripts/contentops.py next --project projects/my-video` walks these
stages for you: `precopy-research` → `creator-grill` → `copy-review` →
`produce` / `delivery` → `qc` → `human-review` → `publish-backfill` →
`ops-review`.

### Materials and acceptance (2026-12-30 new wiring)

These are illustrative examples for the material and acceptance CLIs. Replace
`<...>` and the example paths with your own values. None of these commands
approves publication or renders a film.

```bash
# 1) Storyboard -> recording brief. Reads the account DNA manual_recording
#    policy and writes projects/<project>/script/capture-plan.json (a brief,
#    never a capture).
python scripts/recording_plan.py projects/my-video

# 2) Brief + human-authored capture spec -> executable plan. --environment is
#    required; without --approve the plan is DRAFT with no captures, and
#    --approve also requires --approved-by and --approved-at (UTC ISO-8601).
#    Writes projects/<project>/script/terminal-capture-plan.json by default.
python scripts/build_terminal_capture_plan.py --project projects/my-video \
    --capture-spec work/capture-spec.json --plan-id cap-001 \
    --environment local-windows \
    --approve --approved-by "Your Name" --approved-at 2026-12-30T00:00:00Z

# 3) Run an APPROVED plan (--dry-run only previews). Pass --project explicitly:
#    its default is projects/easel-evidence-capture. A capture writes
#    work/raw/<capture_id>.mp4 and receipts/captures/<capture_id>.json.
python scripts/capture_terminal_evidence.py \
    projects/my-video/script/terminal-capture-plan.json \
    --project projects/my-video --only <capture_id> --dry-run

# 4) Admit one captured recording into the M5 manifest. Needs the raw capture,
#    its proof and a human-authored script/claim-map.json. Writes
#    sources/assets.json and receipts/recording-intake.json.
python scripts/admit_capture.py --project projects/my-video \
    --capture-id <capture_id> --claim C01 --crop 0,120,1080,900 --json

# 5) Prepare a cropped/trimmed derivative from an admitted raw recording.
#    Writes assets/recordings/derived/<asset-id>.mp4 and
#    receipts/recording-derivatives/<asset-id>.json; a named privacy/rights
#    review is still required. --register records that reviewed derivative.
python scripts/prepare_recording_derivative.py --project projects/my-video \
    --raw-id rec-0123456789abcdef --crop 0,120,1080,1200 \
    --in-ms 0 --out-ms 4000 --redaction 40,40,120,60 --claim C01
python scripts/prepare_recording_derivative.py --project projects/my-video \
    --register --asset-id rec-cut-0123456789abcdef01234567 \
    --review-ref receipts/recording-derivatives/rec-cut-0123456789abcdef01234567.review.json

# 6) Authorized stock search (Pexels/Pixabay). Needs --authorize --granted-by
#    and PEXELS_API_KEY or PIXABAY_API_KEY in the environment; writes the
#    candidate shortlist JSON to --out and never downloads. Download is a
#    separate subcommand.
python scripts/stock_fetch.py search --query "server rack" --kind image \
    --provider pexels --authorize --granted-by "Your Name" \
    --out work/candidates.json

# 7) Objective rhythm evaluation for one local MP4: prints a markdown summary
#    by default, --json prints JSON, and --out also writes the JSON file.
python scripts/video_eval.py projects/my-video/final/my-video.mp4 \
    --account x-superplay-1024 --json
```

### Step 4 — Publish by hand, then backfill the real URL

Nothing in this repository publishes for you. Upload or post through the
platform's own creator UI, then record the real post URL:

```bash
python scripts/publish_backfill.py --record --project projects/my-video \
    --platform zhihu --id <content-id> --url "https://example.org/post/real-url" \
    --published-at "<ISO-8601>" --confirmed-by "<name>" --artifact-sha256 "<sha256>"
python scripts/publish_backfill.py --verify --project projects/my-video \
    --receipt receipts/publish_backfill/backfill-zhihu-<id>.json \
    --method MANUAL_INSPECT --evidence "<screenshot-or-export>"
python scripts/publish_backfill.py --list --project projects/my-video --json
```

A hand-entered URL is `PUBLISHED_RECORDED` (reported by a person), not
`PUBLISHED_VERIFIED`; only an independent readback moves it to verified. The
canonical receipt lives under `receipts/publish_backfill/backfill-<platform>-<id>.json`
and is validated with the same rules as the writer. An empty, failed-readback,
future-dated or scope-mismatched receipt does not advance the project; run
`publish_backfill.py --list --project <dir> --json` as the authoritative
checker when the boundary cannot be verified. Video publications can also be
recorded with `video_deliver.py record`.

### Step 5 — Weekly operations review

Once a validated publication receipt exists, `contentops.py next` moves to
`ops-review`:

```bash
python scripts/ops_brief.py                     # read-only daily briefing
python scripts/ops_brief.py --json
python scripts/dual_draft_view.py --json        # local vs remote draft reconciliation
python scripts/x_learning_loop.py init          # local X metrics templates
python scripts/x_learning_loop.py analyze --window T+24H
python scripts/x_learning_loop.py route --decision ADJUST --reviewer "<name>" \
    --topic "<approved topic>" --evidence-url "<https source>" --confirm
```

Both `ops_brief.py` and `dual_draft_view.py` are strictly read-only. The X
learning loop reads local CSVs only; it never logs in, scrapes or publishes.

## 2. Troubleshooting & Recovery SOP

Every recovery step is explicit and audited. None of them is an automatic retry.

| Symptom | What it means | Recovery procedure |
|---|---|---|
| Draft attempt is `UNKNOWN` | A browser/bridge draft call was interrupted; a draft may or may not exist. | Inspect with `python scripts/dual_draft_view.py --state-root <attempt-dir> --json`. If the draft exists, record it: `python scripts/draft_attempts.py reconcile --attempt <64-hex> --reviewer "<name>" --url "<draft-url>"` (or `--store wechat --media-id "<media-id>"`). Only after confirming no draft exists: `python scripts/draft_attempts.py supersede --attempt <64-hex> --reviewer "<name>" --reason "<why>" --confirm-no-draft`. Never blind-retry. |
| Paid lease is `AMBIGUOUS` | A billable MiniMax request was reserved but its outcome is unknown. | `python scripts/paid_lease.py list` and `python scripts/paid_lease.py orphans`. Resolve with `paid_lease.py orphan --key <key> --operator "<name>" --reason "<why>" --confirm`, `claim --key <key> --artifact <path> --operator "<name>" --reason "<why>" --confirm`, or `reconcile --key <key> --operator "<name>" --reason "<why>" --evidence "<what you checked>" --evidence-source "<where>" --confirm`. Never create a second paid request automatically. |
| Research or creator grill is `STALE` | A fingerprinted artifact changed after approval. | Re-read the diff, run `python scripts/preresearch.py check --project <dir>`, then `approve --reviewer "<name>" --opinion "<what you re-verified>" --confirm`. If research changed, re-confirm `creator_grill.py confirm --reviewer "<name>" --confirm`. There is no `--force`. |
| Copy review is `STALE` / `CHANGES_REQUESTED` | The copy changed after review, or the reviewer asked for edits. | Edit the copy, run `python scripts/copy_review.py <project> --check` (add `--delivery` for graphic delivery projects), then re-approve with `--approve --reviewer "<name>" --opinion "<why>" --confirm`. |
| QC is `STALE` or `FAIL` | The QC receipt was bound to different media bytes. | Re-run `python scripts/qc_video.py <project>` on the current `final/*.mp4`. A byte replacement, same-path swap or failed run cannot inherit an old PASS. |
| Browser profile / account mismatch | The logged-in browser profile belongs to a different account (`ACCOUNT_MISMATCH` / `ACCOUNT_IDENTITY_MISMATCH`). | Check read-only login state: `python scripts/platform_delivery.py auth --account <slug> --platforms <ids>` and `python scripts/platform_delivery.py health`. Use the account's isolated profile or re-login; pass `--expect-account <alias>` so the deliver script refuses the wrong account. Never publish to another account. |
| ASR backcheck is `SKIPPED` | The local ASR detector is unavailable or produced no evidence; `manual_listening_required: true`. | `SKIPPED` is not `PASS`. Listen to the narration yourself and record the manual review; fix the local ASR tooling if you need the automatic check. Never promote `SKIPPED` to a pass. |
| Something is broken and you need a redacted snapshot | You need support evidence without secrets or host paths. | `python scripts/diagnostic_bundle.py --json` (read-only, zero network, zero file writes; redacted by contract). |

## 3. Owner live acceptance handoff checklist (1 page)

Offline code and synthetic tests are done. The live platform steps below are
**NOT_RUN** and require the Owner on a real machine. Run the offline preflight
first; do not upgrade any status because the offline preflight passes.

| Gate | Offline state | Owner live step | Live evidence |
|---|---|---|---|
| **#521** WeChat Official Account single-account M1-A..E pilot | Preflight and readiness checks exist; offline tests only | Run `python scripts/gzh_m1_readiness.py --account x-superplay-1024 --content-version v1 --json` (read-only, no network, no credential read), then perform the real M1-A..E pilot with the Owner's account | **NOT_RUN** — no live draft readback, no publish |
| **#464** Episode compositor policy (Easel-only vs HyperFrames compositor) | Video main chain is the engine-neutral shot spec: HyperFrames 0.10.75 shot-spec render + FFmpeg compose, with Pillow 12.3.0 + FFmpeg as the cross-check/offline fallback; Easel v0.3.0 stays a registered specialty engine (v0.2.1 retired 2026-12-31) | Owner records the policy decision in #464 | **NOT_RUN** |
| **#314** Credential-shape divergence | Static repo secret gate and receipt gate exist; offline tests pass | Reconcile the Workbench credential-shape scan against the repository CI coverage and record the result | **NOT_RUN** |
| **#51** / **#56** Rights boundaries (XHS / GZH) | Rights boundaries stay closed; no public redistribution | Rights review and any clearance decision by the Owner | **NOT_RUN** |

Owner checklist:

1. Read issues **#521**, **#464**, **#314**, **#51** and **#56**; none is
   resolved by offline code.
2. Run the offline preflight commands above and paste their `--json` output
   into the issue as evidence of what was checked locally.
3. Perform each live check on the real account and record the real URLs,
   readbacks or verdicts as receipts.
4. Keep every unexecuted live item marked `NOT_RUN` until the evidence exists.

Still `NOT_RUN` after this guide: real account login probes, real platform
draft readback, real publication, real metrics import, and live render
acceptance.

Related: [INDEX](INDEX.md), [RUNBOOK](RUNBOOK.md),
[CONTENT-LIFECYCLE-STAGES](CONTENT-LIFECYCLE-STAGES.md),
[PRECOPY-RESEARCH](PRECOPY-RESEARCH.md),
[DUAL-LINE-PLATFORM-MATRIX](DUAL-LINE-PLATFORM-MATRIX.md),
[SPEC-PLATFORM-DELIVERY-AUTOMATION](SPEC-PLATFORM-DELIVERY-AUTOMATION.md).
