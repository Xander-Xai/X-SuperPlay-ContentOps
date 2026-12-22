# Documentation Index

[English](INDEX.md) | [简体中文](INDEX.zh-CN.md)

> Single navigation hub. One fact, one owner. Other docs link, never duplicate.

## Quick Start

1. [README.md](../README.md) — What this repo is, why it exists, status, quick start
2. [CURRENT-STATE.md](CURRENT-STATE.md) — What runs today (verified facts only)
3. [ARCHITECTURE.md](ARCHITECTURE.md) — System boundaries and component diagram
4. [PRD.md](PRD.md) — Product requirements and acceptance criteria
5. [RUNBOOK.md](RUNBOOK.md) — Real executable commands (derived from code)
6. [DEVELOPMENT-PLAN.md](DEVELOPMENT-PLAN.md) — M0–M6 milestones
7. [QUALITY-STANDARD.md](QUALITY-STANDARD.md) — Video/content/fact quality gates
8. [TEST-PLAN.md](TEST-PLAN.md) — Test strategy and coverage

## Contracts

- [SOURCE-ARTIFACT-CONTRACT.md](SOURCE-ARTIFACT-CONTRACT.md) — SourceArtifact schema
- [MEDIA-PROVIDER-CONTRACT.md](MEDIA-PROVIDER-CONTRACT.md) — MediaProvider interface
- [PLATFORM-INTEGRATION-STATUS.md](PLATFORM-INTEGRATION-STATUS.md) — What this branch can do per platform; GitHub as proof infrastructure; Easel coverage
- [EASEL-CAPABILITY-INVENTORY.md](EASEL-CAPABILITY-INVENTORY.md) — Upstream-declared vs integrated vs executable vs production-allowed Easel capabilities
- [PLATFORM-ADAPTER-CONTRACT.md](PLATFORM-ADAPTER-CONTRACT.md) — Delivery-layer adapter interface; no second registry, no second production engine
- [CONTENT-LIFECYCLE-STAGES.md](CONTENT-LIFECYCLE-STAGES.md) — Ordered lifecycle stages, owners, current state and receipts
- [PRECOPY-RESEARCH.md](PRECOPY-RESEARCH.md) — Mandatory research-before-copy gate: the router's bound `ContentIntent`, project read-through, authoritative sources, outline, evidence list, boundary and a signed receipt
- [ASR-BACKCHECK.md](ASR-BACKCHECK.md) — The narration ASR gate: a detector that can report a problem, never approve a video
- [MOTION-WORKFLOW-SPEC.md](MOTION-WORKFLOW-SPEC.md) — Dual-account video workflow contracts: sample gate, motion handoff, real-source duration, router → M5
- [adr/ADR-008-media-use-adapter.md](adr/ADR-008-media-use-adapter.md) — HyperFrames `media-use` integration: pinned adapter, not a fork
- [CROSS-REPO-INTEGRATION.md](CROSS-REPO-INTEGRATION.md) — RepoSourceAdapter, repo registry

## X and platform operations

- [X-LOCAL-LEARNING-LOOP.md](X-LOCAL-LEARNING-LOOP.md) — the single X operations manual (V2.0-R1, 2026-12-07): local metrics import, human review, no new quota or publish permission
- [X-DISCUSSION-CANDIDATES.md](X-DISCUSSION-CANDIDATES.md) — local human-scored inspiration/timeline candidates; no X network access
- [X-AGENT-RUNBOOK.md](X-AGENT-RUNBOOK.md) — Personal Agent mechanism for X (triggers mapped to `x_deliver.py` / `x_post.py` / `x_daily.py`; long-form sibling is `x_longform.py`); no instance records
- [Interaction V1](../skills/x-organic-growth-operator/references/interaction-v1.md) — authoritative X interaction triage (REPLY_DRAFT / OBSERVE / SKIP, one-draft default, MANUAL_ONLY); host-loaded Skills live in [skills/x-organic-growth-operator/](../skills/x-organic-growth-operator/SKILL.md) and [skills/x-high-engagement-copywriter/](../skills/x-high-engagement-copywriter/SKILL.md)
- [PLATFORM-LOCAL-LEARNING-LOOP.md](PLATFORM-LOCAL-LEARNING-LOOP.md) — cross-platform local feedback loop (local-only pilot; no real metrics imported)
- [METRICS-REVIEW.md](METRICS-REVIEW.md) — manual post-publication metrics import; no login, scraping or estimation
- [OVERSEAS-CHANNEL-CANDIDATES-20261111.md](OVERSEAS-CHANNEL-CANDIDATES-20261111.md) — **proposed / not executable** overseas channel research catalog
- [EDITORIAL-OPS.md](EDITORIAL-OPS.md) — local editorial planning and the public learning/building outcome intake convention

## Motion assets (draft)

- [motion-asset-handoff-draft.md](motion-asset-handoff-draft.md) — **DRAFT, not implemented or authorized**: external motion asset handoff contract
- [motion-source-rights-ledger-20261102.md](motion-source-rights-ledger-20261102.md) — **DRAFT / not rights-cleared**: motion source rights ledger


## Upstream

- [UPSTREAM-EASEL.md](UPSTREAM-EASEL.md) — Easel pin policy, upgrade process, compatibility matrix
- TrendRadar pin: `runtime/trendradar.lock.json` (v6.11.0, commit `ceabb027`), vendored at `.runtime/trendradar/v6.11.0/`, recorded in `docs/CURRENT-STATE.md` — no dedicated policy doc yet

## Milestone plans

- [SPEC-PLATFORM-DELIVERY-AUTOMATION.md](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) — Spec v1.0 active contract for the seven graphic delivery entries, brief/receipt/account locks, and rule-based GitHub governance
- [SPEC-KNOWLEDGE-AND-ANALYTICS.md](SPEC-KNOWLEDGE-AND-ANALYTICS.md) — **PROPOSED**: first-publication asset capture, Markdown for Obsidian and an optional Wiki, derived SQLite analytics, and AI feedback acceptance criteria
- [PLAN-AI-CONTENT-OPS.md](PLAN-AI-CONTENT-OPS.md) — **PROPOSED**: repository assessment, GitHub and platform references, and acceptance criteria from evidence-led creation to operating review
- [DUAL-LINE-PLATFORM-MATRIX.md](DUAL-LINE-PLATFORM-MATRIX.md) — One-page architecture guide separating shared core vs per-platform customization across graphic (7) and video (6) lines

- [PRD-EASEL-V030-FOUNDATION.md](PRD-EASEL-V030-FOUNDATION.md) ([EN](PRD-EASEL-V030-FOUNDATION.en.md)) — Easel v0.3.0 foundation adoption: two-step engine-then-cockpit migration, M0–M4, publishing tiers — **Proposed, awaiting Founder approval**
- [PRD-RECORDING-TO-PLATFORM.md](PRD-RECORDING-TO-PLATFORM.md) ([EN](PRD-RECORDING-TO-PLATFORM.en.md)) — recording-first delivery: manual screen recording as evidence, two-account forking, platform variants, publishing tiers — **R1 landed, R2–R4 open**
- [PRD-ANIMATION-SKILLS-INTEGRATION.md](PRD-ANIMATION-SKILLS-INTEGRATION.md) ([EN](PRD-ANIMATION-SKILLS-INTEGRATION.en.md)) — clip backends on the Easel timeline: pinned Remotion P0, Motion Canvas and Manim blocked, account evidence rules unchanged
- [CONVERGENCE-REQUIREMENTS-2026-11-01.md](CONVERGENCE-REQUIREMENTS-2026-11-01.md) — docs / skills / branch / upstream-pin convergence — **accepted 2026-11-01; steps 3–5 landed later**
- [M4-H3-PLAN.md](M4-H3-PLAN.md) — M4 MiniMax H3 video (Issue #22) — **implemented**
- [M4.5-MEDIA-CONVERGENCE-PLAN.md](M4.5-MEDIA-CONVERGENCE-PLAN.md) — M4.5 media convergence (Issue #27) — **implemented**
- [ENHANCED-GOLDEN-PLAN.md](ENHANCED-GOLDEN-PLAN.md) — Enhanced Golden A/B/C/D — **next executable phase after convergence**
- [m5-baseline/m5-characterization-2026-11-10.md](m5-baseline/m5-characterization-2026-11-10.md) — pass counts a structural M5 refactor must preserve (slice 1 of #140)

## Governance

- [DEVELOPMENT-STANDARD.md](DEVELOPMENT-STANDARD.md) — Development rules
- [FILE-PLACEMENT-POLICY.md](FILE-PLACEMENT-POLICY.md) — Where files belong
- [GLOSSARY.md](GLOSSARY.md) — High-frequency terminology
- [SKILL-REGISTRY.md](SKILL-REGISTRY.md) — Skill discovery, declared capabilities, resolution verdicts and the doctor
- [DEFERRED-WORK.md](DEFERRED-WORK.md) — descoped work, archive locations and reopening conditions
- [DOC-SYNC.md](DOC-SYNC.md) — Documentation freshness: contract, triggers, procedure and the machine check
- [governance/ARCHIVE-SALVAGE-LEDGER.md](governance/ARCHIVE-SALVAGE-LEDGER.md) — archive snapshot vs `main`, path+blob

## Bilingual Policy

Tier-1 docs have zh-CN mirrors with `.zh-CN.md` suffix. **README is the exception
(2026-11-12):** `README.md` is the Chinese original and `README.en.md` is the
English mirror, because the repository's primary readers are Chinese-speaking.
**The Easel v0.3.0 foundation PRD follows the same direction (2026-11-15):**
`docs/PRD-EASEL-V030-FOUNDATION.md` is the Chinese original and
`docs/PRD-EASEL-V030-FOUNDATION.en.md` is the English mirror, because it is written
for the Founder to act on. Both exceptions are declared in
`scripts/check_i18n.py::ZH_PRIMARY_DOCS`. Every other Tier-1 doc stays
English-primary.

Run `python scripts/check_i18n.py` to verify structural consistency in either
direction, and `python scripts/check_doc_freshness.py` to verify that each
tracked doc was checked against the code it describes (see [DOC-SYNC.md](DOC-SYNC.md)).

## Decisions

- [adr/ADR-001-easel-runtime.md](adr/ADR-001-easel-runtime.md)
- [adr/ADR-002-contentops-boundaries.md](adr/ADR-002-contentops-boundaries.md)
- [adr/ADR-003-minimax-plan-provider.md](adr/ADR-003-minimax-plan-provider.md)
- [adr/ADR-004-cross-repo-source-contract.md](adr/ADR-004-cross-repo-source-contract.md)
- [adr/ADR-005-human-approval.md](adr/ADR-005-human-approval.md)
- [adr/ADR-006-upstream-upgrade-policy.md](adr/ADR-006-upstream-upgrade-policy.md)
- [adr/ADR-007-m5-evidence-production-chain.md](adr/ADR-007-m5-evidence-production-chain.md) — ADR-007, "Evidence layer in front of the existing pipeline"
- [adr/ADR-007-minimax-speech-transport.md](adr/ADR-007-minimax-speech-transport.md) — ADR-007, "MiniMax M Plan speech transport". The number is shared by two historical records; the filenames are authoritative and neither is renumbered, so existing links keep resolving
- [adr/ADR-008-media-use-adapter.md](adr/ADR-008-media-use-adapter.md)
- [adr/ADR-009-skill-execution-authorization.md](adr/ADR-009-skill-execution-authorization.md)
- [adr/ADR-010-trusted-grant-execution-gate.md](adr/ADR-010-trusted-grant-execution-gate.md)
- [adr/ADR-012-convergence-decisions.md](adr/ADR-012-convergence-decisions.md) — convergence decisions D1–D6 (2026-11-01). ADR-011 is reserved by the unmerged `feat/content-router` branch
- [adr/ADR-013-media-use-mutating-authorization-proposal.md](adr/ADR-013-media-use-mutating-authorization-proposal.md) — **Proposed only**: write-verb authorization and idempotency (no execution change)
- [adr/ADR-014-delivery-validation-hold.md](adr/ADR-014-delivery-validation-hold.md) — seven-day hold on P2 expansion (2026-11-01 → 2026-11-07) so a first real delivery lands
- [adr/ADR-015-platform-placeholders-and-content-bundle.md](adr/ADR-015-platform-placeholders-and-content-bundle.md) — nine-platform placeholders, one reused registry, Content Bundle consumption and the Easel capability boundary; D1 superseded by ADR-016
- [adr/ADR-016-easel-host-adoption.md](adr/ADR-016-easel-host-adoption.md) — Owner adopts the pinned Easel host, guarded loopback/read-only, and the two-line handoff
- [adr/ADR-017-coding-agent-driver.md](adr/ADR-017-coding-agent-driver.md) — a coding agent is a supported driver through a fixed step plan, with no new publication or approval authority
- [adr/ADR-018-governance-closeout-scope.md](adr/ADR-018-governance-closeout-scope.md) — Apache-2.0 license, descoped unfinished tracks, manual X authority, artifact-based upstream watch and the zero-backlog target
- [adr/ADR-019-receipt-history-exposure.md](adr/ADR-019-receipt-history-exposure.md) — rotate the PAYG key, accept the already-public balances/voice IDs/fingerprints, and keep guarding new receipts
- [adr/ADR-020-read-only-scene-analysis-adapter.md](adr/ADR-020-read-only-scene-analysis-adapter.md) — read-only scene analysis adapter: pilot boundary, no mutation authority
- [adr/ADR-021-stable-production-gates.md](adr/ADR-021-stable-production-gates.md) — one stable production entry with fail-closed VIDEO and GRAPHIC_TEXT gate sets
- [adr/ADR-022-easel-v030-workbench-candidate.md](adr/ADR-022-easel-v030-workbench-candidate.md) — v0.3.0 workbench remains a separate candidate; frontend provenance, read-only host and system-isolation gates

## Agent Rules

- [../AGENTS.md](../AGENTS.md) — AI agent execution discipline

## Research

- [../research/README.md](../research/README.md) — Research index and archive

## Audit

- [AUDIT-REPORT.md](AUDIT-REPORT.md) — **historical snapshot**: repository audit (2026-10-03); not the current state
- [ARCHITECTURE-AUDIT-2026-11-10.md](ARCHITECTURE-AUDIT-2026-11-10.md) — **historical snapshot** (2026-11-10): start-to-finish subsystem map as of that date
- [governance/PR-ISSUE-BRANCH-AUDIT-2026-10-31.md](governance/PR-ISSUE-BRANCH-AUDIT-2026-10-31.md) — **SUPERSEDED / HISTORICAL**: remote snapshot of PRs, issues and branches at 2026-10-31
- [governance/ARCHIVE-SALVAGE-LEDGER.md](governance/ARCHIVE-SALVAGE-LEDGER.md) — Three-state path+blob comparison of the archive snapshot against `main` (2026-11-11)
- [audits/windows-subprocess-audit.md](audits/windows-subprocess-audit.md) — Windows console popup audit, classification of every subprocess callsite, and the unified process layer (Issue #16)
- [../reports/audits/github-governance-2026-10-31.md](../reports/audits/github-governance-2026-10-31.md) — GitHub governance execution: PR/Issue/Branch/CI/security review and the merge of PR #48 (2026-10-31)
- [../reports/audits/contentops-phase2-security-and-unblock-2026-10-31.md](../reports/audits/contentops-phase2-security-and-unblock-2026-10-31.md) — Phase-2 security, third-party rights and PR-unblock audit (2026-10-31)
- [../reports/audits/contentops-phase3-p0-convergence-2026-10-31.md](../reports/audits/contentops-phase3-p0-convergence-2026-10-31.md) — Phase-3 P0 convergence and stack unlock (2026-10-31)
- [../reports/audits/contentops-pr71-media-use-final-audit-2026-10-31.md](../reports/audits/contentops-pr71-media-use-final-audit-2026-10-31.md) — PR #71 media-use integration: security, licence, code, E2E and merge-gate audit (2026-10-31)
- [../reports/audits/media-use-premerge-convergence-2026-11-01.md](../reports/audits/media-use-premerge-convergence-2026-11-01.md) — Current PR #86/#89 pre-merge facts, integration gates and release boundaries
- [../reports/audits/contentops-phase4-delivery-unlock-2026-10-31.md](../reports/audits/contentops-phase4-delivery-unlock-2026-10-31.md) — Phase-4 delivery unlock: #62 merge prep, combined M5 acceptance, #49 order, Owner decisions (2026-10-31)
- [../reports/audits/contentops-phase5-integration-convergence-2026-10-31.md](../reports/audits/contentops-phase5-integration-convergence-2026-10-31.md) — Phase-5 integration convergence: #71 overlap, recommended route, rights gate, #62 re-review (2026-10-31)
- [../reports/audits/worktree-and-branch-audit-2026-11-01.md](../reports/audits/worktree-and-branch-audit-2026-11-01.md) — worktree and branch inventory, classification and cleanup order (2026-11-01)
- [../reports/audits/github-governance-2026-11-03.md](../reports/audits/github-governance-2026-11-03.md) — PR, issue and branch governance pass; delete candidates awaiting named Owner approval (2026-11-03)
- [../reports/audits/github-governance-closeout-2026-11-04.md](../reports/audits/github-governance-closeout-2026-11-04.md) — zero-backlog closeout: license, descoped tracks, archived branches and final verification (2026-11-04)
- [../reports/audits/rights-audit-2026-11-04.md](../reports/audits/rights-audit-2026-11-04.md) — GZH/XHS license matrices and public receipt exposure; decisions still required (2026-11-04)
- [../reports/audits/workbench-usage-feedback-2026-12-13.md](../reports/audits/workbench-usage-feedback-2026-12-13.md) — Dev-Workbench consumer feedback (WB-F07–WB-F11): merge gate held, review-evidence linkage, approval-layer UX, crash/persistence review cells, recovery-path AC (2026-12-13)

## Fact Priority

```
REAL EXECUTION RECEIPT
> CURRENT CODE
> MACHINE-READABLE LOCK / CONFIG
> CURRENT ADR
> CURRENT-STATE
> RUNBOOK
> RESEARCH
> OLD PLAN
```

- [EDITORIAL-OPS.md](EDITORIAL-OPS.md) — Local editorial planning / 本地运营策划
