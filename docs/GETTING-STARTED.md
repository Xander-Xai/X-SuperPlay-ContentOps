# Getting Started — Creator Guide

[English](GETTING-STARTED.md) | [简体中文](GETTING-STARTED.zh-CN.md)

> Last verified: 2027-01-01 (ADR-031 unified video master chain, Spec #582, T4 #586 / T5 #587: the video path below now runs the single HyperFrames 0.10.84 v2 producer via `make_content.py check` → `make_content.py run --mode STRICT` → `video_deliver.py pack`; the legacy M5/V1/evidence-package commands were deleted; `contentops.py next` navigates the same unified receipts; the OSS subcommands and the Phase 2 default-OFF boundary are unchanged). Offline and read-only facts only; every live platform step below is `NOT_RUN`.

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
python scripts/contentops.py extensions --json    # 7 Phase 2 default-OFF interfaces, read-only
python scripts/contentops.py diagnostics --json   # redacted diagnostic bundle, read-only
python scripts/contentops.py breakdown --json     # offline 3-tier breakdown (--srt / --asr-segments)
python scripts/contentops.py handoff-audit --json # Easel handoff / AGPL audit, read-only
python scripts/contentops.py gzh-readiness --account x-superplay-1024 --content-version v1 --json
```

`contentops.py status` is offline: it reads the platform registry
(`1 INTEGRATED / 8 PLANNED`), the seven graphic delivery routes and local
readiness, and makes no network call and no credential read. Optional track
extras (`.[video]`, `.[graphic]`, `.[metrics]`) are declared in
`pyproject.toml`.

The same entry point delegates read-only to the OSS helpers (`extensions_status.py`, `diagnostic_bundle.py`, `content_breakdown.py`, `easel_handoff_audit.py`, `gzh_m1_readiness.py`) via `extensions`, `diagnostics`, `breakdown`, `handoff-audit`, and `gzh-readiness`; arguments forward unchanged, live steps stay `NOT_RUN`, and the Phase 2 interfaces stay default OFF.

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

### Step 3 — Produce: 7-platform graphic packaging or the unified HyperFrames v2 video chain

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

**Video line (unified HyperFrames 0.10.84 v2 master chain).** The governed
production entry is `make_content.py`; it and the direct `render_video_v2.py`
CLI call the same `src/contentops/workflow/video_production.py` producer and
write `receipts/produce-video.json` (`contentops.produce-video/v2`),
`qc-report-<slug>.json`, `visual-gate.json`, a pending `human-review.json` and
the reference sidecar `assets/captions/default.srt` (the final captions remain
the native HyperFrames captions track). The legacy M5/V1/evidence-package
routes were deleted per ADR-031. `--preview` writes only under `work/`:

```bash
python scripts/make_content.py answer --project projects/my-video --interactive
python scripts/make_content.py check --project projects/my-video
python scripts/make_content.py run --project projects/my-video --mode STRICT
python scripts/render_video_v2.py --project projects/my-video --preview   # diagnostic preview only, never final/
python scripts/qc_video.py projects/my-video           # technical QC receipt
python scripts/qc_visual.py projects/my-video          # contact sheet for the human review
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

### Operations & diagnostics toolbox (read-only)

The OSS helpers are local, read-only and offline: no network, no credential
reads, no file writes, stdout only. Use them directly or through the
`scripts/contentops.py` subcommands (`matrix`, `extensions`, `diagnostics`,
`breakdown`, `handoff-audit`, `gzh-readiness`; args are forwarded unchanged):

```bash
python scripts/contentops.py matrix --json          # platform capability/limit/risk/evidence matrix
python scripts/contentops.py extensions --json      # 7 Phase 2 default-OFF extension interfaces
python scripts/contentops.py diagnostics --json     # redacted diagnostic bundle
python scripts/contentops.py breakdown --srt <file> --json   # or --asr-segments <file>
python scripts/contentops.py handoff-audit --json   # Easel handoff / AGPL audit
python scripts/contentops.py gzh-readiness --account x-superplay-1024 --content-version v1 --json
```

**Phase 2 default-OFF rule.** The seven extension interfaces
`readonly_mcp_write`, `auto_publish`, `multipost_bridge`, `online_scraper`,
`auto_reply`, `proxy_fingerprint` and `outbound_alerts` are all registered with
`default_enabled=false`. Any use requires an explicit, scoped, unexpired
`ExtensionApproval` carrying `approved` (strictly `True`), `approver`,
`platform`, `account`, `action`, `data_scope` and `expires_at` (ISO-8601 with an
explicit timezone offset); platform, account and action must match exactly.
Each interface publishes a risk summary and rollback steps (inspect them with
`python scripts/extensions_status.py --json`); license boundaries exclude
CreatorHub, Postiz, MultiPost external code and the vendored `gzh-design` AGPL
component. Design approval never enables an interface: enabling any interface
requires separate explicit Owner approval, and live actions remain `NOT_RUN`.
See [OSS capability interfaces](OSS-CAPABILITY-INTERFACES.md).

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
| **#173** Easel workbench handoff (offline audit) | Offline read-only handoff / AGPL exclusion audit exists; no upstream modification; offline tests pass | Run `python scripts/easel_handoff_audit.py --json` and record the output; perform a live workbench handoff only after Owner authorization | **NOT_RUN** — no live handoff, no live render |
| **#525** OSS Phase 2 default-OFF extension interfaces | Seven interfaces delivered offline with `default_enabled=false`; contract tests only | Inspect read-only with `python scripts/extensions_status.py --json`; separately and explicitly approve any specific interface/action before it is ever enabled | **NOT_RUN** — no interface enabled, no outbound action |
| **#464** Episode compositor policy (Easel-only vs HyperFrames compositor) | ADR decision open; pinned Easel v0.3.0 remains the production compositor | Owner decides the policy in #464 and records the decision | **NOT_RUN** |
| **#314** Credential-shape divergence | Static repo secret gate and receipt gate exist; offline tests pass | Reconcile the Workbench credential-shape scan against the repository CI coverage and record the result | **NOT_RUN** |
| **#51** / **#56** Rights boundaries (XHS / GZH) | Rights boundaries stay closed; no public redistribution | Rights review and any clearance decision by the Owner | **NOT_RUN** |

Owner checklist:

1. Read issues **#521**, **#173**, **#525**, **#464**, **#314**, **#51** and
   **#56**; none is resolved by offline code.
2. Run the offline preflight commands above and paste their `--json` output
   into the issue as evidence of what was checked locally.
3. Perform each live check on the real account and record the real URLs,
   readbacks or verdicts as receipts.
4. Keep every unexecuted live item marked `NOT_RUN` until the evidence exists.

Still `NOT_RUN` after this guide: real account login probes, real platform
draft readback, real publication, real metrics import, live workbench handoff,
Phase 2 extension enablement, and live render acceptance.

Related: [INDEX](INDEX.md), [RUNBOOK](RUNBOOK.md),
[CONTENT-LIFECYCLE-STAGES](CONTENT-LIFECYCLE-STAGES.md),
[PRECOPY-RESEARCH](PRECOPY-RESEARCH.md),
[DUAL-LINE-PLATFORM-MATRIX](DUAL-LINE-PLATFORM-MATRIX.md),
[SPEC-PLATFORM-DELIVERY-AUTOMATION](SPEC-PLATFORM-DELIVERY-AUTOMATION.md).
