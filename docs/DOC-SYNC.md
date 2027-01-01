# Documentation Sync

[English](DOC-SYNC.md) | [简体中文](DOC-SYNC.zh-CN.md)

> Last verified: 2027-01-01 (the tracked-doc table below now lists all 19 tracked docs; `config/docs/doc-freshness.json` dropped `scripts/assemble_easel.py` from the PRD-EASEL track after that adapter was deleted in #587 under ADR-031; the freshness contract and rules on this page are unchanged).
> Last verified: 2026-12-30 (`config/docs/doc-freshness.json` now explicitly exempts `strategy/`: the consolidated strategy tree is governed by `strategy/scripts/check_docs.py`, `strategy/scripts/check_platform_coverage.py`, `strategy/tests/` and `tests/test_strategy_sync.py` instead of a date-based track on this page; the freshness contract and rules on this page are unchanged).
> Last verified: 2026-12-29 (Issue #539 registered `docs/GETTING-STARTED.md` as a Tier-1 doc in `scripts/check_i18n.py` and added its track in `config/docs/doc-freshness.json`; the freshness contract and rules on this page are unchanged).
> Last verified: 2026-12-26. `docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md` is a tracked non-Tier-1 contract. A code move under its globs after this date fails `check_doc_freshness.py`. Git execution failures now fail closed with a bounded diagnostic, including under `--report-only`. The Chinese mirror of this page carries the same date.

> How this repository keeps its documents from lying. The rule is mechanical, not
> aspirational: a tracked doc carries the date it was verified against, and CI
> fails when the code it describes moved after that date.

## Why this exists

Documents rot silently. Nothing crashes when a status table keeps describing last
month's architecture, so the stale page survives every test and every review. The
2026-11-12 sync found the README still describing 公众号 and 小红书 as
"verify-only, no delivery layer" while `video_deliver.py` and
`platform_delivery.py` had been on `main` for days. No check failed. A reader
would simply have believed the old page.

A policy that says "keep the docs current" is not a mechanism. A date plus a
failing check is.

## Document ownership and lifecycle

| Information | Maintained source | What changes there |
| --- | --- | --- |
| Navigation and onboarding | [README](../README.md) and [INDEX](INDEX.md) | First steps, document links and lifecycle labels |
| Open work and review state | [GitHub Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues) and [PRs](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pulls) | Current status, blockers and disposition. Task snapshots are regenerated outside Git. |
| Current capability and runtime state | [CURRENT-STATE](CURRENT-STATE.md), platform status and recorded evidence | Concise capability and acceptance summary. Platform-specific states live in the status page and registry; actual outcomes point to receipts. |
| Requirements and execution | The applicable PRD/Spec, [RUNBOOK](RUNBOOK.md) and [TEST-PLAN](TEST-PLAN.md) | Spec defines scope and acceptance; runbook carries commands; test plan identifies verification. |
| Decisions, research and history | [ADRs, research and historical records](INDEX.md#historical-records-and-audits) | Preserve accepted decisions and date-bound observations. Link replacements and pin past states to a Git commit where available. |

Use the index to distinguish active procedures, proposals and historical records. When a proposal is accepted, update the active contract or decision and its index entry in the same PR. Link from dependent pages to the maintained source. When a current claim becomes historical, move the navigation to its dated source and keep the evidence link stable.

## The contract

Every tracked doc carries one verification line near the top:

```markdown
> Last verified: 2026-11-12 on `main` at `c1da6dd`.
```

Accepted forms (the checker matches these, in either language):

| Form | Example |
|---|---|
| `Last verified:` / `最后验证：` | `> Last verified: 2026-11-12 …` |
| `Status verified:` / `状态验证：` | `> Status verified: 2026-11-12 on main` |
| `Last updated:` / `最后更新：` | `> Last updated: 2026-11-12` |
| `Last reviewed:` / `最后复核：` | `> Last reviewed: 2026-11-12` |
| `Last regenerated …:` | `> Last regenerated from the registry: 2026-11-12` |

The line means: **the facts in this file were checked against the code at this
commit on this date.** It is not a build stamp and not a touch counter. Bumping
it without reading the diff is the one thing that makes the mechanism worthless.

## What is tracked

The authority is [`config/docs/doc-freshness.json`](../config/docs/doc-freshness.json);
this section explains the shape, it does not duplicate the globs.

| Doc | Covers |
|---|---|
| `README.md` / `README.en.md` | Repository status table, entry points |
| `docs/GETTING-STARTED.md` | Creator onboarding and the shortest correct path |
| `docs/CURRENT-STATE.md` | What runs today, current acceptance boundaries and historical references |
| `docs/OSS-CAPABILITY-INTERFACES.md` | Read-only OSS helpers and default-OFF Phase 2 extensions |
| `docs/PLATFORM-INTEGRATION-STATUS.md` | Registry rows, per-platform blockers |
| `docs/DEVELOPMENT-PLAN.md` | Original production milestones and current acceptance references |
| `docs/TEST-PLAN.md` | Suite inventory and CI wiring |
| `docs/RUNBOOK.md` | Executable commands |
| `docs/ARCHITECTURE.md` | Boundaries, component map, rules |
| `docs/PRD.md` | Functional requirement states |
| `docs/PRD-EASEL-V030-FOUNDATION.md` | Engine pin, workbench host, gate mounting, publishing tiers |
| `docs/PRD-RECORDING-TO-PLATFORM.md` | Recording intake, the two-account fork, platform delivery |
| `docs/PRD-ANIMATION-SKILLS-INTEGRATION.md` | Historical animation integration PRD (supersession notice) |
| `docs/QUALITY-STANDARD.md` | Gate definitions |
| `docs/ASR-BACKCHECK.md` | The narration ASR gate |
| `docs/CONTENT-LIFECYCLE-STAGES.md` | Content lifecycle stages (non-Tier-1) |
| `docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md` | Platform delivery contract (non-Tier-1) |
| `docs/DUAL-LINE-PLATFORM-MATRIX.md` | Graphic + video dual-line matrix (non-Tier-1) |
| `docs/DOC-SYNC.md` | This mechanism |

Exempt, with a reason recorded in the config: ADRs (immutable decisions — a change
is a new ADR), dated audit snapshots, the glossary, `docs/INDEX.md` (navigation
only; index coverage is enforced by `check_repo_policy.check_index_tracking`), and
`strategy/` (the consolidated strategy tree; it is governed by
`strategy/scripts/check_docs.py`, `strategy/scripts/check_platform_coverage.py`,
`strategy/tests/` and `tests/test_strategy_sync.py`, so it carries no date-based
track here).

Adding a Tier-1 doc means classifying it in the config in the same change. The
checker refuses an unclassified Tier-1 doc.

## Triggers

Run the sync when any of these happen:

1. A merge to `main` touches a path mapped to a tracked doc.
2. A capability, platform row, gate or receipt changes state.
3. A Tier-1 doc is added, renamed or removed.
4. An ADR is accepted, superseded or contradicted by the code.
5. A provider fact changes (model id, endpoint, quota, pin).

## Procedure

1. **Read the diff, not the conclusion.**
   `git log --oneline <doc-date>..HEAD -- <mapped paths>`, then `git show --stat`
   on the interesting commits.
2. **Verify remote claims against the live remote.** Branch, PR, issue, tag and
   protection facts come from `gh`, never from a local lock or a previous
   snapshot. A local check proves internal consistency only.
3. **Change the facts.** Delete rows that no longer apply instead of explaining
   them away; a shorter truthful table beats a long hedged one.
4. **Bump the date in the primary and the mirror in the same change.** The checker
   fails when a pair disagrees, so a half-updated pair cannot ship.
5. **Run the gates:**
   ```bash
   python scripts/check_doc_freshness.py
   python scripts/check_i18n.py
   python scripts/check_docs.py
   python scripts/check_governance_ledger.py
   ```
6. **Cite the evidence** you used (PR number, receipt path, commit, URL). A claim
   without a pointer is the next stale row.
7. **Land it through a PR.** `main` is protected; there is no direct push.

## Honesty rules

- **Runtime reality beats documentation.** Receipt > current code > machine-readable
  lock/config > current ADR > CURRENT-STATE > RUNBOOK > old plan.
- **A status rises only with a receipt.** Code that exists raises nothing: no
  registry row moves, no `production_ready` flips, no publication is implied.
- **Say "not verified" instead of guessing.** An untested path is described as
  untested, even when the code looks finished.
- **Degradation is recorded, not smoothed.** Fallbacks and skips (`SKIPPED`,
  `HOST_BLOCKED`, `NOT_RUN`) appear in the doc as they appear in the receipt.
- **Dates are claims too.** A verification date older than the code it describes
  is a failed claim, whether or not anyone reads it.

## Machine checks

| Command | Catches |
|---|---|
| `python scripts/check_doc_freshness.py` | mapped code changed after the doc's date; pair dates disagree; a date more than one day ahead of the UTC runner (one day is allowed because authors date in local time); unclassified Tier-1 doc; a non-zero Git execution failure |
| `python scripts/check_i18n.py` | missing mirror, missing front matter, broken or one-way language switch, duplicate Chinese README |
| `python scripts/check_docs.py` | broken internal links, canonical files missing, stale pin references, secrets |
| `python scripts/check_governance_ledger.py` | CURRENT-STATE EN/ZH/registry date-and-SHA drift (offline) |

`check_doc_freshness.py` runs in `dev_check.py` and in the CI `Repo policy checks`
job. It needs git history, so CI checks out with `fetch-depth: 0`.

Report-only mode exists for local exploration:

```bash
python scripts/check_doc_freshness.py --report-only
python scripts/check_doc_freshness.py --json
```

Report-only suppresses findings-driven exit codes only. If Git itself cannot run
(for example `git log` exits non-zero or Git is missing), the checker reports an
`ERROR` finding and exits 1 even with `--report-only`, because an unreadable
history is not a healthy report. A successful empty Git result (for example no
commits touching a mapped path) remains a normal pass.

Report-only never replaces the gate in CI. A stale doc that nobody fixes is the
default outcome otherwise.

## When the check fails

A `STALE` row is not noise and the date is not the fix. Choose one, explicitly:

- **Update the doc.** The normal case: read the diff and correct the facts.
- **Retire the claim.** If the section no longer describes the system, delete it.
- **Re-scope the track.** If the doc genuinely does not depend on that path, edit
  `config/docs/doc-freshness.json` and say why in the PR.

Never bump the date to silence the check. A green gate over an unread diff is
worse than a red one, because it moves the lie into the machine-checked column.

## Cadence

- **Per change:** the gate above, as part of the PR.
- **Monthly:** a full re-read of the Tier-1 set against the live GitHub state —
  the 2026-11-12 pass (issues, PRs, branches, tags, protection, CI, suite count)
  is the template.
- **Quarterly:** delete documents that no longer earn their place. Delete before
  Expand.
