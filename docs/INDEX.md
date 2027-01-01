# Documentation Index

[English](INDEX.md) | [简体中文](INDEX.zh-CN.md)

> Start with the question you need to answer. [Documentation governance](DOC-SYNC.md#document-ownership-and-lifecycle) defines where each kind of information is maintained. **Active** sections describe what runs today; **Proposals** are not contracts; **Archive** is dated history and never current capability.

## Active — creator quickstart

1. [README.md](../README.md) — What this repo is, why it exists, status, quick start
2. [GETTING-STARTED.md](GETTING-STARTED.md) — Creator guide: 0 → 1 five-step loop, recovery SOP and Owner handoff checklist
3. [CURRENT-STATE.md](CURRENT-STATE.md) — Current capability, acceptance boundaries and evidence
4. [ARCHITECTURE.md](ARCHITECTURE.md) — System boundaries and component diagram
5. [PRD.md](PRD.md) — Product requirements and acceptance criteria
6. [RUNBOOK.md](RUNBOOK.md) — Real executable commands (derived from code)
7. [Open Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues) · [Pull requests](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pulls) — Current work and review status
8. [QUALITY-STANDARD.md](QUALITY-STANDARD.md) — Video/content/fact quality gates
9. [TEST-PLAN.md](TEST-PLAN.md) — Test strategy and coverage
10. [GLOSSARY.md](GLOSSARY.md) — High-frequency terminology, both tracks and operations

## Active — production contracts

- [SOURCE-ARTIFACT-CONTRACT.md](SOURCE-ARTIFACT-CONTRACT.md) — SourceArtifact schema
- [MEDIA-PROVIDER-CONTRACT.md](MEDIA-PROVIDER-CONTRACT.md) — MediaProvider interface
- [PLATFORM-INTEGRATION-STATUS.md](PLATFORM-INTEGRATION-STATUS.md) — Platform capabilities, configured states and integration blockers
- [EASEL-CAPABILITY-INVENTORY.md](EASEL-CAPABILITY-INVENTORY.md) — Upstream-declared vs integrated vs executable vs production-allowed Easel capabilities
- [PLATFORM-ADAPTER-CONTRACT.md](PLATFORM-ADAPTER-CONTRACT.md) — Delivery-layer adapter interface; no second registry, no second production engine
- [STORAGE-DELIVERY.md](STORAGE-DELIVERY.md) — Deliverable storage destinations (local / Feishu / Google Drive / Baidu), sensitivity and overwrite policy, receipts; live cloud transfers NOT_RUN
- [CONTENT-LIFECYCLE-STAGES.md](CONTENT-LIFECYCLE-STAGES.md) — Ordered lifecycle stages, owners, current state and receipts
- [PRECOPY-RESEARCH.md](PRECOPY-RESEARCH.md) — Mandatory research-before-copy gate: the router's bound `ContentIntent`, project read-through, authoritative sources, outline, evidence list, boundary and a signed receipt
- [OSS-CAPABILITY-INTERFACES.md](OSS-CAPABILITY-INTERFACES.md) — Read-only OSS Phase 1 deliverables, seven Phase 2 default-OFF extension interfaces, license boundaries and `contentops.py` subcommands
- [ASR-BACKCHECK.md](ASR-BACKCHECK.md) — The narration ASR gate: a detector that can report a problem, never approve a video
- [MOTION-WORKFLOW-SPEC.md](MOTION-WORKFLOW-SPEC.md) — Dual-account video workflow contracts: sample gate, motion handoff, real-source duration, router → M5
- [HyperFrames timeline authoring](MOTION-AUTHORING-HYPERFRAMES.md) / [Remotion React clip authoring](MOTION-AUTHORING-REMOTION.md) — optional read-only guides, not execution grants.
- [adr/ADR-008-media-use-adapter.md](adr/ADR-008-media-use-adapter.md) — HyperFrames `media-use` integration: pinned adapter, not a fork
- [CROSS-REPO-INTEGRATION.md](CROSS-REPO-INTEGRATION.md) — RepoSourceAdapter, repo registry

## Active — strategy (`strategy/`)

> Consolidated from `X-SuperPlay-Strategy` into this repository (`strategy/`). Enforced by `tests/test_strategy_sync.py` (in `scripts/dev_check.py` and CI).

- [strategy/README.md](../strategy/README.md) — WS-008 Content-to-Startup OS overview and navigation
- [Sustainable Creation & Platform Compliance](../strategy/01-Strategy/Sustainable-Creation-and-Platform-Compliance-20261113.md) — long-term principle and compliance baseline
- [X SOP V2.0-R1](../strategy/01-Strategy/X-Original-Content-Rewards-Growth-V1.md) — single canonical X strategy and §14a Personal Agent mechanism
- [Account Positioning: 1024 (Explore)](../strategy/02-Accounts/X-SuperPlay-1024.md) · [Future Intelligence (Build)](../strategy/02-Accounts/X-SuperPlay-Future-Intelligence.md)
- [Platform Operating Matrix](../strategy/03-Execution/Platform-Operating-Matrix.md) · [Platform Portfolio (20 canonical)](../strategy/03-Execution/Platform-Portfolio-Canonical-20261025.yaml) · [Repository Registry](../strategy/03-Execution/Platform-Repository-Registry.yaml)
- [Legacy Archive](../strategy/00-Governance/legacy-archive/README.md) — preserved Issues `#19`/`#27` and unmerged PR diffs from the retired standalone repo

## Active — X and platform operations

- [X-LOCAL-LEARNING-LOOP.md](X-LOCAL-LEARNING-LOOP.md) — the single X operations manual (V2.0-R1, 2026-12-07): local metrics import, human review, no new quota or publish permission
- [X-DISCUSSION-CANDIDATES.md](X-DISCUSSION-CANDIDATES.md) — local human-scored inspiration/timeline candidates; no X network access
- [X-AGENT-RUNBOOK.md](X-AGENT-RUNBOOK.md) — Personal Agent mechanism for X (triggers mapped to `x_deliver.py` / `x_post.py` / `x_daily.py`; long-form sibling is `x_longform.py`); no instance records
- [Interaction V1](../skills/x-organic-growth-operator/references/interaction-v1.md) — authoritative X interaction triage (REPLY_DRAFT / OBSERVE / SKIP, one-draft default, MANUAL_ONLY); host-loaded Skills live in [skills/x-organic-growth-operator/](../skills/x-organic-growth-operator/SKILL.md) and [skills/x-high-engagement-copywriter/](../skills/x-high-engagement-copywriter/SKILL.md)
- [PLATFORM-LOCAL-LEARNING-LOOP.md](PLATFORM-LOCAL-LEARNING-LOOP.md) — cross-platform local feedback loop (local-only pilot; no real metrics imported)
- [METRICS-REVIEW.md](METRICS-REVIEW.md) — manual post-publication metrics import; no login, scraping or estimation
- [EDITORIAL-OPS.md](EDITORIAL-OPS.md) — local editorial planning and the public learning/building outcome intake convention
- [TOUTIAO-1024-DELIVERY.md](TOUTIAO-1024-DELIVERY.md) — Account-scoped troubleshooting notes; current authorization and acceptance are in the platform delivery spec

## Active — delivery and acceptance

- [SPEC-PLATFORM-DELIVERY-AUTOMATION.md](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) — Spec v1.0 active contract for the seven graphic delivery entries, brief/receipt/account locks, and rule-based GitHub governance
- [SPEC-GRAPHIC-7PLATFORM-REMEDIATION.md](SPEC-GRAPHIC-7PLATFORM-REMEDIATION.md) — Active Spec, acceptance criteria (AC-01~AC-14), and remediation progress ledger for the seven graphic platforms
- [GRAPHIC-WORKFLOW-REMEDIATION-2026-12-24.zh-CN.md](GRAPHIC-WORKFLOW-REMEDIATION-2026-12-24.zh-CN.md) — full graphic workflow review findings and closure status
- [DUAL-LINE-PLATFORM-MATRIX.md](DUAL-LINE-PLATFORM-MATRIX.md) — One-page architecture guide separating shared core vs per-platform customization across graphic (7) and video (6) lines
- [REAL-DELIVERY-ACCEPTANCE.md](REAL-DELIVERY-ACCEPTANCE.md) — Dual-account video acceptance procedure and required evidence for #199
- [PRD-RECORDING-TO-PLATFORM.md](PRD-RECORDING-TO-PLATFORM.md) ([EN](PRD-RECORDING-TO-PLATFORM.en.md)) — recording-first delivery: manual screen recording as evidence, two-account forking, platform variants, publishing tiers — **R1 landed, R2–R4 open**
- [PRD-ANIMATION-SKILLS-INTEGRATION.md](PRD-ANIMATION-SKILLS-INTEGRATION.md) ([EN](PRD-ANIMATION-SKILLS-INTEGRATION.en.md)) — historical multi-backend clip PRD (Remotion is the only remaining clip backend; Manim, Motion Canvas and Huashu retired/removed per ADR-030)
- [Single unified video master chain](adr/ADR-031-single-video-master-chain.md)

## Active — upstream

- [UPSTREAM-EASEL.md](UPSTREAM-EASEL.md) — Easel pin policy, upgrade process, compatibility matrix
- [TrendRadar lock](../runtime/trendradar.lock.json) — Pinned upstream version

## Approved editorial planning

- [Dual-account video production plan (Chinese)](VIDEO-EDITORIAL-PRODUCTION-PLAN.md) — Six columns with benchmarks, proposed first-release formats, filming and editing approaches, and acceptance evidence. Workflow implementation follows its own review.

## Proposals and drafts (not yet contracts)

- [SPEC-KNOWLEDGE-AND-ANALYTICS.md](SPEC-KNOWLEDGE-AND-ANALYTICS.md) — Publication asset capture, portable Markdown and derived analytics
- [PLAN-AI-CONTENT-OPS.md](PLAN-AI-CONTENT-OPS.md) — External benchmarks and staged creation-to-operations acceptance
- [PRD-EASEL-V030-FOUNDATION.md](PRD-EASEL-V030-FOUNDATION.md) ([EN](PRD-EASEL-V030-FOUNDATION.en.md)) — Workbench adoption and approval boundaries
- [OVERSEAS-CHANNEL-CANDIDATES-20261111.md](OVERSEAS-CHANNEL-CANDIDATES-20261111.md) — Overseas-channel research
- [motion-asset-handoff-draft.md](motion-asset-handoff-draft.md) · [Motion source rights ledger](motion-source-rights-ledger-20261102.md) — Draft handoff and pending rights review

## Governance

- [DEVELOPMENT-STANDARD.md](DEVELOPMENT-STANDARD.md) — Development rules
- [FILE-PLACEMENT-POLICY.md](FILE-PLACEMENT-POLICY.md) — Where files belong
- [GLOSSARY.md](GLOSSARY.md) — High-frequency terminology
- [SKILL-REGISTRY.md](SKILL-REGISTRY.md) — Skill discovery, declared capabilities, resolution verdicts and the doctor
- [DEFERRED-WORK.md](DEFERRED-WORK.md) — descoped work, archive locations and reopening conditions
- [DOC-SYNC.md](DOC-SYNC.md) — Documentation freshness: contract, triggers, procedure and the machine check
- [governance/ARCHIVE-SALVAGE-LEDGER.md](governance/ARCHIVE-SALVAGE-LEDGER.md) — archive snapshot vs `main`, path+blob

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
- [adr/ADR-023-compositor-policy.md](adr/ADR-023-compositor-policy.md) — draft compositor evaluation gate (superseded/refined by ADR-026)
- [adr/ADR-024-deliverable-storage-destinations.md](adr/ADR-024-deliverable-storage-destinations.md) — deliverable destinations call the owning tools (local, lark-cli, rclone, bdpan); dry-run default, approval gates, read-back verification, path-free receipts
- [adr/ADR-026-hyperframes-remotion-master-line.md](adr/ADR-026-hyperframes-remotion-master-line.md) — HyperFrames 0.10.84 single episode renderer, Remotion template source, Easel retired from rendering, recipe absorption
- [adr/ADR-027-minimax-subscription-asr.md](adr/ADR-027-minimax-subscription-asr.md) — MiniMax subscription `asr-1.0` behind a human-signed project policy
- [adr/ADR-028-easel-native-workbench.md](adr/ADR-028-easel-native-workbench.md) — native upstream Easel workbench on loopback only (workbench role, never a renderer)
- [adr/ADR-029-video-master-chain-capability-pin.md](adr/ADR-029-video-master-chain-capability-pin.md) — master-chain capability profile pin, off-chain recipe absorption, loudness/container/rhythm gates before atomic promotion
- [adr/ADR-030-only-hyperframes-remotion-engines.md](adr/ADR-030-only-hyperframes-remotion-engines.md) — only HyperFrames 0.10.84 + Remotion engines kept (Easel workbench reference only); Manim, Motion Canvas and Huashu engines uninstalled on host and removed from repo

## Agent Rules

- [../AGENTS.md](../AGENTS.md) — AI agent execution discipline
- [agents/issue-tracker.md](agents/issue-tracker.md) — GitHub Issues via `gh` as the single task authority: conventions, blocking dependencies, triage and wayfinding
- [agents/triage-labels.md](agents/triage-labels.md) — The five canonical triage roles mapped to this repo's label strings
- [agents/domain.md](agents/domain.md) — How engineering skills consume `docs/GLOSSARY.md`, `docs/adr/` and `docs/CURRENT-STATE.md`

## Research

- [../research/README.md](../research/README.md) — Research index and archive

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

## Archive — historical records and audits (not current state)

> Everything below is dated history; do not read it as current capability. For what runs today use [CURRENT-STATE.md](CURRENT-STATE.md) and the Active sections above.

- [Current State snapshot, 2026-12-22](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/dc1620d54c11d3d20770a690f44aa6bc57a43836/docs/CURRENT-STATE.md) · [简体中文](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/dc1620d54c11d3d20770a690f44aa6bc57a43836/docs/CURRENT-STATE.zh-CN.md) — Original reports and receipts, pinned to the verified commit
- [DEVELOPMENT-PLAN.md](DEVELOPMENT-PLAN.md) — Original production milestones and pointers to current acceptance
- [CONVERGENCE-REQUIREMENTS-2026-11-01.md](CONVERGENCE-REQUIREMENTS-2026-11-01.md) · [M4 H3 plan](M4-H3-PLAN.md) · [M4.5 convergence plan](M4.5-MEDIA-CONVERGENCE-PLAN.md) — Earlier delivery plans
- [ENHANCED-GOLDEN-PLAN.md](ENHANCED-GOLDEN-PLAN.md) — October 2026 A/B/C/D experiment plan
- [M5 characterization](m5-baseline/m5-characterization-2026-11-10.md) · [Baseline data](m5-baseline/m5-characterization-2026-11-10.json) — Dated baseline for #140
- [Architecture refactor review, 2026-11-09](CONTENTOPS-ARCHITECTURE-REFACTOR-2026-11-09.zh-CN.md) — Branch-scoped proposal and historical assessment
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
