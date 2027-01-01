# OSS Capability Interfaces

[English](OSS-CAPABILITY-INTERFACES.md) | [简体中文](OSS-CAPABILITY-INTERFACES.zh-CN.md)

> Last verified: 2027-01-01 (re-verified after the unified video master-chain entry switch #586/#587: the six read-only Phase 1 OSS helpers and the seven default-OFF Phase 2 interfaces are unchanged; `scripts/contentops.py` keeps the same read-only OSS subcommands and now navigates the unified v2 video receipts; offline only, remote Actions `NOT_RUN` pending Billing & plans).

This page lists the open-source read-only Phase 1 helpers and the default-OFF
gated Phase 2 hooks delivered under the OSS work (epic #251). It states what is
inspectable offline today and what remains `NOT_RUN`. Everything here is local
and offline; the read-only helpers perform no live platform draft, readback or
publication, no real render and no provider egress; live actions remain
`NOT_RUN`.

## 1. Phase 1 — six read-only deliverables

| Issue / PR | Module | CLI | Read-only boundary | Live status |
| --- | --- | --- | --- | --- |
| #520 / PR #526 | `src/contentops/platforms/unified_matrix.py` | `scripts/platform_matrix.py` (`--json`, `--track`, `--platform`, `--account`, `--grant-scope`) | Combines the platform registry, graphic specs and video specs into one matrix; stdout only; no network, no credential reads, no file writes, no registry status upgrade | Live account outcomes and evidence `NOT_RUN` |
| #522 / PR #527 | `src/contentops/platforms/dual_draft_view.py` | `scripts/dual_draft_view.py` | Local operations and dual-draft-box view from caller-supplied redacted records plus an optional read-only `draft_attempts` state scan; validates raw `publish_backfill` receipts through the publish-backfill authority; claims `platform_readback` only for a validated `PUBLISHED_VERIFIED` receipt with a `VERIFIED` readback; other publication receipts stay `manual_backfill` (caller-supplied `readbacks` remain `platform_readback`, `cache_entries` remain `cache`); no network, no credential reads, no writes | Live draft readback and real publication receipts `NOT_RUN` |
| #523 / PR #528 | `src/contentops/evidence/diagnostic_bundle.py` | `scripts/diagnostic_bundle.py` | Redacted diagnostic bundle over allowlisted health, gate, receipt and observation summaries; secret patterns, URL credentials and host-local paths are redacted or rejected; missing cost/latency stays `unknown` and totals stay `None`; no network, no webhooks, no writes | Live support bundle use `NOT_RUN` |
| #524 / PR #529 | `src/contentops/media/content_breakdown.py` | `scripts/content_breakdown.py` (`--srt`, `--asr-segments`, `--json`) | Offline three-tier breakdown: provided subtitles → local ASR segments → opt-in OCR (disabled by default; requires explicit authorization). `--asr-segments` accepts bounded, non-symlink JSON in real `asr_local` `{start_ms,end_ms}` or legacy `{start,end}` shape. Spoken transcript, on-screen text and advisory interpretation stay separate. No online ASR, no network, no paid API | Online ASR and OCR `NOT_RUN` |
| #521 / PR #531 | `src/contentops/gzh/m1_readiness.py` | `scripts/gzh_m1_readiness.py` (`--account`, `--content-version`, `--json`) | Offline M1 single-account readiness preflight plus redacted evidence binding (`run_id`, `commit_sha`, `action`, `gate_result`, `owner_verdict`, `platform`, `account`). Absent inputs stay `NOT_RUN`/`unknown`; invalid or mismatched supplied bindings are blocked. Single-account only; never authorizes publication or mass send; no network, no credential reads, no writes | Live M1-C/D/E `NOT_RUN` |
| #173 / PR #532 | `src/contentops/easel/handoff_audit.py` | `scripts/easel_handoff_audit.py` | Offline workbench handoff audit that loads the pinned Easel identity dynamically from `runtime/easel-pins.json`; checks dual-account isolation, the narrow authorized actions (`plan_handoff`, `verify_receipt`, `prepare_brief`), request traceability and `gzh-design` AGPL exclusion; `skill_proof` stages never rise above `NOT_RUN`; no network, no live render, no upstream change, no writes | Live workbench handoff and render `NOT_RUN` |

PR #566 (#565) closed the offline acceptance gaps for these deliverables:
GZH M1 evidence binding, the `asr_local` segment adapter and `--asr-segments`
input, validated publication-receipt provenance, honest alert-sender results
and `scripts/contentops.py` delegation for the OSS CLIs.

## 2. Phase 2 — seven default-OFF extension interfaces

All seven interfaces are registered in `src/contentops/extensions/policy.py`
with `default_enabled=False`. Each has a read-only offline helper and a gated
hook that fails closed unless explicitly enabled and approved for the exact
scope. The status CLI is `scripts/extensions_status.py` (schema
`contentops.phase2-extensions-status/v1`).

| Extension id | Module | Purpose | Default | Approval | Risk / rollback | License boundary |
| --- | --- | --- | --- | --- | --- | --- |
| `readonly_mcp_write` | `src/contentops/extensions/readonly_mcp.py` | Read-only allowlisted MCP router (three read-only tools) plus a gated local draft-proposal hook | OFF | Explicit scoped `ExtensionApproval` | Risk: a draft-proposal write path could confuse drafting with approval or change local state if misconfigured. Rollback: disable `readonly_mcp_write` and discard unapproved local proposals; keep routing restricted to the three read-only allowlisted tools | Internal stdlib-only interface; no third-party MCP server bundled |
| `auto_publish` | `src/contentops/extensions/staggered_scheduler.py` | Human-reminder staggered scheduler plus a gated auto-publish hook | OFF | Explicit scoped `ExtensionApproval` | Risk: automated publication bypasses human last-mile review and can publish stale or unapproved content across accounts. Rollback: call `pause_and_cancel_pending()` to cancel pending slots; preserve recorded slots for audit and revert to `remind_human_only` scheduling | Internal stdlib-only interface; no external scheduler code imported |
| `multipost_bridge` | `src/contentops/extensions/browser_bridge.py` | Browser bridge protocol defaulting to WeChatSync draft-only, plus a gated MultiPost hook | OFF | Explicit scoped `ExtensionApproval` | Risk: switching browser bridges mid-write can cause duplicate drafts, account mix-ups or unverified third-party agent execution. Rollback: disable `multipost_bridge` and reconcile pending write attempts; revert to the default WeChatSync draft-only bridge descriptor | Protocol boundary only; proprietary store agents and external MultiPost code are strictly excluded |
| `online_scraper` | `src/contentops/extensions/growth_monitor.py` | Offline sliding-window growth monitor plus a gated online scraper hook | OFF | Explicit scoped `ExtensionApproval` | Risk: online scraping introduces platform ToS risk, rate-limit bans and unverified external data ingestion. Rollback: disable `online_scraper` and revoke approval tokens; fall back to offline `evaluate_sliding_window()` over manually supplied samples | Internal stdlib-only interface; no scraper runtime or crawler code bundled |
| `auto_reply` | `src/contentops/extensions/unified_inbox.py` | Account-isolated unified inbox view and reply-draft helper plus a gated auto-reply hook | OFF | Explicit scoped `ExtensionApproval` | Risk: automated replies risk cross-account leaks, brand damage and violate X `MANUAL_ONLY` policy. Rollback: call `freeze_auto_reply()` to block all outbound reply paths; keep X manual-only and restrict replies to `create_reply_draft()` | Internal stdlib-only interface; no automated social API client included |
| `proxy_fingerprint` | `src/contentops/extensions/account_env_hook.py` | Account-profile identity guard plus a gated proxy/fingerprint hook | OFF | Explicit scoped `ExtensionApproval` | Risk: proxy or browser fingerprint overrides can trigger account locks, identity mismatches or platform compliance violations. Rollback: call `rollback_to_standard_profile()` to restore `standard_isolated` mode; re-run `verify_profile_binding()` before any manual session | Internal stdlib-only hook; no proxy or anti-detect tooling bundled |
| `outbound_alerts` | `src/contentops/extensions/alert_dispatcher.py` | Redacted local alert preview plus a gated allowlisted dispatcher hook (`feishu`, `telegram`, `webhook`) | OFF | Explicit scoped `ExtensionApproval` | Risk: outbound notifications can leak secrets, tokens or host-local paths if sent unredacted or to unapproved recipients. Rollback: disable `outbound_alerts` and clear recipient allowlists; use `build_alert_preview()` in `local_dry_run` mode with diagnostic redaction | Internal stdlib-only interface reusing local `diagnostic_bundle` redaction; no webhook SDK bundled |

### Approval requirements

`ExtensionApproval` (`src/contentops/extensions/policy.py`) requires all of the
following; any missing, invalid, expired or mismatched value raises
`ExtensionDisabledError`:

| Field | Requirement |
| --- | --- |
| `approved` | Strictly boolean `True` |
| `approver` | Non-empty string naming the human approver |
| `platform` | Non-empty string; must exactly match the requested platform |
| `account` | Non-empty string; must exactly match the requested account |
| `action` | Non-empty string; must exactly match the requested action |
| `data_scope` | Non-empty string describing the allowed data scope |
| `expires_at` | ISO-8601 timestamp with an explicit timezone offset; must be in the future relative to the checked `as_of` |

In addition, `ensure_enabled(...)` requires the strict boolean `enabled is True`.
`build_alert_preview` is dry-run only; without an injected sender the dispatch
hook stays `outbound_sent=False` with `status=NOT_RUN`, and a sender result is
reported honestly (a raising sender is reported by exception type only).

## 3. Deferrals and license boundaries

The Phase 2 interfaces borrow design ideas only. No external project code is
vendored, imported or depended on:

| Reference | License / status | Boundary |
| --- | --- | --- |
| CreatorHub | Source-Available | Ideas only; zero code copied or imported |
| Postiz | AGPL-3.0 | Ideas only; zero code copied or imported |
| MultiPost | Proprietary store agent | Excluded; the `multipost_bridge` interface is a protocol boundary only |
| Easel | Pinned v0.3.0 at `bb3c8ff` | Upstream is frozen and unmodified; no upstream following |
| `gzh-design` (vendored in Easel) | AGPL-3.0 | Excluded by the handoff audit (`AGPL_COMPONENT_EXCLUDED`); never distributed from this repository |

Extension interfaces are internal and stdlib-only. The repository adds zero
third-party dependencies for these interfaces.

## 4. `scripts/contentops.py` subcommands

One read-only creator entry point either delegates to an existing script or
inspects local project files and receipts. It never creates files, never writes
receipts, never approves a human gate, never publishes and never calls a paid
provider.

| Subcommand | Target / behavior |
| --- | --- |
| `contentops.py doctor [args...]` | Delegates to `scripts/doctor.py` |
| `contentops.py matrix [args...]` | Delegates to `scripts/platform_matrix.py` |
| `contentops.py extensions [args...]` | Delegates read-only to `scripts/extensions_status.py` |
| `contentops.py diagnostics [args...]` | Delegates read-only to `scripts/diagnostic_bundle.py` |
| `contentops.py breakdown [args...]` | Delegates read-only to `scripts/content_breakdown.py` |
| `contentops.py handoff-audit [args...]` | Delegates read-only to `scripts/easel_handoff_audit.py` |
| `contentops.py gzh-readiness [args...]` | Delegates read-only to `scripts/gzh_m1_readiness.py` |
| `contentops.py status [--json]` | Offline summary of the registry, the seven graphic routes and local health |
| `contentops.py next --project projects/<slug> [--track auto\|graphic\|video] [--json]` | Read-only project stage detector with the next canonical command |
| `contentops.py ops [--view brief\|dual] [args...]` | Delegates read-only to `scripts/ops_brief.py` or `scripts/dual_draft_view.py` |

Delegated subcommands run with the working directory set to the repository root
and forward arguments unchanged.

## 5. Honest evidence boundary

- All live platform draft creation, draft readback, upload and publication
  remain `NOT_RUN`.
- Real Easel/workbench handoffs, real renders and live skill proof remain
  `NOT_RUN`.
- Provider egress and paid calls remain `NOT_RUN`; these interfaces make no
  network call and read no credentials.
- Passing offline suites is not live acceptance. A design or documentation
  approval never enables an interface at runtime; enabling any Phase 2 interface
  requires separate explicit Owner approval, and every use still requires its own
  scoped, unexpired `ExtensionApproval`.
- `production_ready` and `publish_authorized` remain `false` throughout.

## 6. How to inspect

```bash
# Read-only status of all seven Phase 2 default-OFF interfaces:
python scripts/extensions_status.py --json
python scripts/contentops.py extensions --json

# Offline Phase 2 extension suite (asserts default-OFF and offline behavior):
python tests/test_phase2_extensions.py

# Read-only Phase 1 helpers (each accepts --json):
python scripts/platform_matrix.py --json
python scripts/dual_draft_view.py --json
python scripts/diagnostic_bundle.py --json
python scripts/content_breakdown.py --srt <file> --json
python scripts/gzh_m1_readiness.py --account x-superplay-1024 --content-version v1 --json
python scripts/easel_handoff_audit.py --json
```

Related: [CURRENT-STATE](CURRENT-STATE.md), [RUNBOOK](RUNBOOK.md),
[GETTING-STARTED](GETTING-STARTED.md), [ARCHITECTURE](ARCHITECTURE.md),
[TEST-PLAN](TEST-PLAN.md), [INDEX](INDEX.md).
