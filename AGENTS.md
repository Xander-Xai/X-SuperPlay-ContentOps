# AGENTS.md — Project rules for AI agents (Codex / Claude Code)

> This file constrains AI agents working in `X-SuperPlay-ContentOps`.
> For full architecture, PRD, or quality standards, follow the canonical docs.

## North Star

> Real Business Source → Traceable Content → Platform-ready deliverable (video / graphic / X) → Quality, rights & human gates → Founder-authorized publication

Any work must answer: does this help produce a truthful, gate-passing deliverable on one of the tracks faster and more reliably?

If not → don't do it now.

## 1. Core Rules (by priority)

1. **Production output > pretty architecture.** A working, gate-passing deliverable on any track (video, graphic deck, X package) beats ten design docs.
2. **Real evidence > generated visuals.** Screenshots, recordings, real data. AI visuals are auxiliary.
3. **Evidence before Claim.** LLM drafts, evidence verifies. Never: LLM says it → therefore true.
4. **No secrets in Git.** API keys, cookies, tokens, `.env` — never committed. `.verify-tmp/` and `docs/ai-provider-selection.md` stay gitignored.
   - **Single canonical WeChat credential path (gitignored):** `.private/wechat.env` (slots: `WECHAT_1_APPID` / `WECHAT_1_APPSECRET` for `x-superplay-future-intelligence`; `WECHAT_2_APPID` / `WECHAT_2_APPSECRET` for `x-superplay-1024`). Both `scripts/gzh_deliver.py` and `scripts/wechat_draft.py` default to `.private/wechat.env` when `--env` is omitted; never scatter or hunt across multiple archive paths, and never print secret values.
5. **No upstream modification.** The retained Easel v0.3.0 workbench reference runtime is
   pinned at v0.3.0 / commit `bb3c8ff` and **frozen** (Founder decision, 2026-11-16; ADR-028).
   See `runtime/easel-pins.json`; `runtime/easel.lock.json` is its projection. It is not the
   episode renderer: HyperFrames 0.10.84 is the sole master-chain episode renderer (ADR-031).
6. **Frozen engine, no upstream following.** New upstream Easel releases, tags and `main`
   commits are information only. A change to the pinned Easel workbench runtime happens when
   the Founder asks for that specific change, and then through the process in
   `docs/UPSTREAM-EASEL.md`. The HyperFrames 0.10.84 pin is likewise changed only by a
   Founder-directed pin update with tests (`config/media/video-master-chain.json`,
   `runtime/hyperframes.lock.json`).
7. **FAIL is FAIL.** Never silently degrade to pass QC. Fallback marks `production_ready: false`.
8. **Keep review and execution separate.** Local, non-paid HyperFrames main-chain and Remotion template draft rendering may run in `AUTO` and `REVIEW` without per-project execution grants or copy approval. It must stay project-local, use the pinned installed HyperFrames/Remotion runtime and authorized assets, and keep `production_ready: false` / `publish_authorized: false` until required human review. Retired engines (Huashu Art Motion, Huashu Motion, Manim, Motion Canvas) are uninstalled and must not be reinstalled or invoked. Paid/network actions, unclear asset rights, and external publication retain their own gates; never bypass them.
9. **No direct push to main.** All changes via PR. `main` is **PROTECTED** (enabled 2026-10-31): required checks `Tests (ubuntu-latest)`, `Tests (windows-latest)`, `Repo policy checks`; PR required; no force push; no deletion; linear history. Required approval count is 0 while the owner works solo; raise it to 1 when a second reviewer exists.
10. **Documentation freshness is gate-checked, not aspirational.** Every tracked
    doc in `config/docs/doc-freshness.json` carries the date it was verified
    against (`> Last verified: YYYY-MM-DD`). If a commit touches that doc's mapped
    code after that date, `scripts/check_doc_freshness.py` fails locally and in CI.
    Read the diff, correct the facts, then bump the date — in the primary and the
    mirror in the same change. Never bump the date to silence the check. Adding a
    Tier-1 doc means classifying it in the config in the same PR. Procedure:
    [docs/DOC-SYNC.md](docs/DOC-SYNC.md).
11. **Each change carries risk-appropriate verification.** Use the L0–L3 policy in `docs/TEST-PLAN.md`; do not run unrelated checks. `doctor.py` is for environment/runtime/install/deployment changes, and `qc_video.py` is for actual video artifacts or video-QC behavior. Run `python scripts/dev_check.py` once as the complete local gate when preparing a PR, not after every small edit. `--quick` only skips the repository policy check; it is not a targeted test mode.
12. **Research before copy.** Every content piece must pass the signed pre-copy research gate (`contentops.precopy-research/v1`) before `script/master.md`, `02_draft/draft.md` or any copy approval: bind the router's `ContentIntent`, read the relevant project files, verify authoritative sources, write an outline, an evidence list and a boundary statement, then have a named human sign with `--confirm`. The gate is fail-closed, has no `--force`, and any edit to the research artifacts makes the approval `STALE`. Because the intent is one of the fingerprinted artifacts and must match `00_brief/brief.json`, an approval can never be carried over to a re-routed topic. Procedure: [docs/PRECOPY-RESEARCH.md](docs/PRECOPY-RESEARCH.md).
13. **Creator POV grill before copy (VIDEO & GRAPHIC_TEXT).** For projects entering the current router, graphic-brief or daily-manifest workflow, right after `precopy-research` (so questions challenge real researched findings, not generic fluff) and **before** authoring `canonical-copy.json`, `master-article.md`, `script/master.md` or any platform draft, run one focused creator-grill round (`contentops.creator-grill/v1`, **mandatory on both VIDEO and GRAPHIC_TEXT**). New graphic briefs carry `creator_grill_required: true`; new daily manifests carry `required_gates: [creator_grill]`. Keep previously signed packages without these markers on their historical gate set unless they are re-routed into a current workflow:
    - Ask **3–6 sharp, research-grounded questions** spanning `stance` (反直觉立场), `experience` (真实经历/踩坑细节，未亲测如实标注), `tradeoff` (取舍与劝退边界), `emotion_or_hook` (一句大白话记忆点) and `boundary` (明确不吹/不碰的边界). Keep it to 1 focused round so it deepens thinking without interrogation fatigue.
    - Record the creator's **verbatim** answers in `00_preresearch/creator-grill.md` via `python scripts/creator_grill.py init --project <dir>`, validate with `check`, and have the creator explicitly sign with `confirm --reviewer "<name>" --confirm`. **Never** fabricate or substitute AI-authored opinions, feelings or lived experiences.
    - This companion gate keeps `precopy-research/v1`'s historical SHA-256 fingerprint untouched (no existing approved package turns `STALE`). Editing `creator-grill.md` or changing the bound `research_sha256` turns the confirmation `STALE` and requires re-confirmation before drafting or revising copy.

**Motion authoring, only when needed:** For editing a timed motion composition, selecting motion cues, or tuning subtitles against picture, read one matching local creative reference through `skill_route.py --authoring`: [HyperFrames timeline](docs/MOTION-AUTHORING-HYPERFRAMES.md) or [Remotion React clips](docs/MOTION-AUTHORING-REMOTION.md). For statics, unrelated coding, or just running an already authored render, do not pull authoring references. This is a file fallback and does not probe host discovery or change any renderer, approval, rights or provider gates.

## Strategy & Sustainable Principle (`strategy/`)

`X-SuperPlay-Strategy` is consolidated directly under `strategy/` (single repo, no external strategy checkout needed). For positioning, account pillars, platform portfolio (20 canonical IDs: 10 adopted + 10 candidate), or X operating rules:

- **Principle (remind briefly before strategy/ops advice):** [strategy/01-Strategy/Sustainable-Creation-and-Platform-Compliance-20261113.md](strategy/01-Strategy/Sustainable-Creation-and-Platform-Compliance-20261113.md) — 守规则、做原创、稳节奏、重反馈、持续迭代；宁可少而精，不拿账号安全和健康换短期数字。
- **Entry & governance:** [strategy/README.md](strategy/README.md) · [legacy-archive/](strategy/00-Governance/legacy-archive/README.md) (preserved Issues `#19`/`#27` and unmerged PR diffs).
- **Accounts:** [X-SuperPlay-1024.md](strategy/02-Accounts/X-SuperPlay-1024.md) (Explore, `zh`, `XanderShi_`, legacy alias `x-superplay-english`) · [X-SuperPlay-Future-Intelligence.md](strategy/02-Accounts/X-SuperPlay-Future-Intelligence.md) (Build, `en`, `Xandersenai`).
- **Platform & X SOP:** [Platform-Operating-Matrix.md](strategy/03-Execution/Platform-Operating-Matrix.md) · [Platform-Repository-Registry.yaml](strategy/03-Execution/Platform-Repository-Registry.yaml) · [X SOP V2.0-R1](strategy/01-Strategy/X-Original-Content-Rewards-Growth-V1.md).
- **Automated sync gate:** `tests/test_strategy_sync.py` (wired into `scripts/dev_check.py` and `config/ci/test-suites.json`) runs `strategy/scripts/check_platform_coverage.py`, `strategy/scripts/check_docs.py`, `scripts/check_platform_status_sync.py --strict`, parsed-YAML X account parity, and all 51 unit tests under `strategy/tests/`.

## X interaction entry (2026-12-10)

For an X reply request or manual interaction planning, read [the existing Growth Operator](skills/x-organic-growth-operator/SKILL.md), [Copywriter](skills/x-high-engagement-copywriter/SKILL.md) and [Interaction V1 reference](skills/x-organic-growth-operator/references/interaction-v1.md). A safe pasted-text reply can be an advisory draft, not a published or verified item; triage REPLY_DRAFT / OBSERVE / SKIP, default one natural same-language draft, preserve owner review and all production-package/pre-copy gates. No automated X actions; no actual Skill invocation or runtime acceptance is implied by this entry. Creator-case learning is supplemental, not a competing routing policy. Follow the existing private project and metric records; no new schemas.

**Natural-language routing (2026-12-12):** When the user supplies an X post, screenshot, link context, search-result excerpt, candidate batch, or replies/notifications they received, and asks to judge, screen, rank, reply, review, learn from or continue, treat it as an interaction request and load the Growth Operator Skill (`x-organic-growth-operator`) plus Interaction V1 automatically; use its intent routing (single post, screenshot/batch screening, received-reply triage, explicit copywriting, topic/learning extraction, periodic review, relationship judgment) and `REPLY_DRAFT` / `OBSERVE` / `SKIP` output. Own-post comments, author/third-party replies, later turns and follow/like/mention notifications use Interaction V1 §C; a follow or like notice is not a comment. Natural-language requests also route without the user naming a rule: “从这些交流中帮我提取原创选题” and “这些讨论有哪些值得学习的观点、表达或真实用户需求” use Interaction V1 §C6/§C7 plus the existing Editorial Ops/USER_TOPIC route and return candidate topics or questions, not a complete rewards main post; “帮我复盘最近七天的互动效果” uses the existing private records and the descriptive 7-day review in docs/X-LOCAL-LEARNING-LOOP.md §6 plus §C7 (§D only for the controlled single-variable experiment), with missing data marked `unknown` or `INSUFFICIENT_DATA` and a controlled §D review reporting `INCONCLUSIVE`; “这段对话还有必要继续吗” uses §C4; “帮我判断哪些用户值得长期交流” uses §C6 and creates no CRM, user-profile database or relationship ledger. An ordinary comment request stays concise and is not forced to emit learning or relationship analysis. The same applies in Claude Code, Codex and OpenCode by exact Skill name, or by reading the Skill file when the host does not auto-discover repository Skills. Unrelated requests must not load this route. The adapter Skill Registry (`runtime/skill-registry.json`) is not the invocation mechanism for these host Skills; do not register or duplicate them there. A supplied URL is a reference only — do not open X, fetch, scrape or act on it. A draft is never a publication, and no automated posting, liking, following or DM is authorized.

**Private-record and host-memory boundary (2026-12-18):** On X interaction, daily-operations, review or asset requests, private operating-record paths, other host-local absolute paths (such as plan-file locations), and private directory contents must not appear in responses; use `<PRIVATE_ROOT>` or a logical description. Do not create or modify host/project memory unless the user explicitly requests a memory update. A repository audit, test session or remembered plan is not evidence of actual X publication, interaction or metrics. These rules are guidance, not host-enforced isolation; if authorized inputs are unavailable, state what is missing instead of inferring it.

**X experience and metrics routing:** Follow [the local learning manual §7](docs/X-LOCAL-LEARNING-LOOP.md#7-自然语言互动入口2026-12-13). Explicit save/reuse requests use the Copywriter and [the private experience contract](skills/x-high-engagement-copywriter/references/learning-dimensions.md); reviewing recent post data uses `scripts/x_learning_loop.py` on authorized private CSVs. “Why did this post do well?” stays Growth Operator/Interaction V1 analysis; only a request to keep the lesson starts persistence. Interaction and learning decisions are independent. Ordinary reply requests still stay short and do not load the ledger. Use one next experimental variable; no route authorizes X access, publication, sending a reply or writing unapproved private data.

## 1a. Track boundaries (all tracks are first-class; gates do not trade off)

The repository serves three production tracks. A change on one track must never lower another track's safety or quality gate.

| Track | Owns | Non-negotiable gates |
|---|---|---|
| VIDEO | Evidence chain, narration, storyboard, HyperFrames 0.10.84 master composition (ADR-031), QC, delivery packs | Real media and per-shot provenance; signed pre-copy research; QC; human review before any `production_ready` claim |
| GRAPHIC_TEXT | Draft-first copy, cards/article rendering, offline packs and platform drafts | Source/rights review; image rights and AIGC labelling; human review; drafts never become `PUBLISHED` |
| X (manual editorial) | Editorial gate, manual post/thread package, URL recording, offline metric analysis | Own original content; `MANUAL_ONLY`; a real URL supplied by a person; no API posting or automatic metric collection |

Automatic publication is out of scope on every track. A green gate is not an approval; only a human-review receipt can move `production_ready`.

## 2. Extension Policy

Priority when extending the retained Easel v0.3.0 loopback workbench reference (ADR-028; the episode compositor is HyperFrames 0.10.84 via ADR-031):

```
ADAPTER     → wrap external API without modifying upstream
EXTENSION   → add new module in X-SuperPlay-owned space
CUSTOM SKILL → add Easel skill in extensions/ or skills/
UPSTREAM PATCH → modify Easel source (requires patch file + tests + upgrade note)
FORK        → last resort only
```

Current state: no fork. Episode composition runs on the unified HyperFrames v2 producer (`src/contentops/workflow/video_production.py`); the legacy M5/Easel episode chain and its adapter were physically deleted in #587 (ADR-031); do not recreate or re-add callers to them.

## 3. Content Truth Boundary

### Allowed

- "Official implements X" (cite README / source)
- "v0.2.1 release shows Y"
- "Doctor output shows A" (with receipt)

### Forbidden

- "I tested X" (unless actually tested this session)
- "Y is stable" (without data)
- Fabricated cases / data / metrics

### Reader-facing copy vs internal receipts

- **Internal receipts (`receipts/*.json`, `brief.json`, audit outputs)** carry machine-readable governance state (`production_ready`, `publish_authorized`, gate enums, fallback reasons). Keep these strict.
- **Reader-facing copy (articles, digests, social posts, captions)** is technical learning content for humans — **never** append internal fields (`production_ready: false`, `publish_authorized: false`, `contentops.*/v*`, `DRAFT_ONLY`, `MANUAL_ONLY`) or corporate/legal disclaimer tails (`源码静态核验编写`, `未宣称真实生产环境`, `线上 SLA`). Express real scope limits in plain human language inside the body when relevant.
- Enforced automatically by `platform_audit.find_internal_metadata_leaks()` in `src/contentops/platforms/platform_audit.py`.

## 4. Fallback Honesty

| Engine | Role | May report production_ready? |
|---|---|---|
| `hyperframes` (0.10.84) | Unified master-chain episode renderer (ADR-031) | Only with human approval + QC PASS |
| `easel` (v0.3.0) | Loopback native workbench reference only (ADR-028); never an episode composer | **Never** |
| `fallback` | Retired with the deleted V1 `run_v1.py` chain (#587, ADR-031); no fallback renderer remains | **Never** |
| future MiniMax | Production (when verified) | Only with receipt + quota tracking |

Any degradation must appear in the receipt:

```yaml
requested_provider: ...
actual_provider: ...
fallback_reason: ...
quality_impact: ...
requires_human_review: true
```

## 5. Receipt Culture

Every project run produces receipts (the official VIDEO renderer is the unified HyperFrames v2 chain, ADR-031; the Easel pin is only the loopback workbench reference, ADR-028/031):

```
projects/<slug>/receipts/
  produce-video.json (schema contentops.produce-video/v2)
  compose-v2.json
  qc-report-<slug>.json
  visual-gate.json
  human-review.json (when completed)
```

No receipt = task not done.

## 6. File Discipline

- Don't modify the pinned Easel workbench source (`.runtime/easel/`).
- Don't commit `.runtime/`, `Easel/`, `.env`, `.verify-tmp/`, `docs/ai-provider-selection.md`.
- Use helper scripts, not bare `cd .runtime/easel && python ...`.
- Don't copy Easel source code into the repo.

## 7. Canonical Docs Map

| Need | Read |
|---|---|
| What runs today | [docs/CURRENT-STATE.md](docs/CURRENT-STATE.md) |
| Approved video editorial plan and development baseline | [docs/VIDEO-EDITORIAL-PRODUCTION-PLAN.md](docs/VIDEO-EDITORIAL-PRODUCTION-PLAN.md) |
| System boundaries | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| How to run | [docs/RUNBOOK.md](docs/RUNBOOK.md) |
| What we're building | [docs/PRD.md](docs/PRD.md) |
| Quality gates | [docs/QUALITY-STANDARD.md](docs/QUALITY-STANDARD.md) |
| Local verification policy (L0–L3) | [docs/TEST-PLAN.md](docs/TEST-PLAN.md) |
| Documentation freshness procedure | [docs/DOC-SYNC.md](docs/DOC-SYNC.md) |
| Per-platform status | [docs/PLATFORM-INTEGRATION-STATUS.md](docs/PLATFORM-INTEGRATION-STATUS.md) |
| Narration ASR gate | [docs/ASR-BACKCHECK.md](docs/ASR-BACKCHECK.md) |
| Current convergence plan (historical, 2026-11-01) | [docs/CONVERGENCE-REQUIREMENTS-2026-11-01.md](docs/CONVERGENCE-REQUIREMENTS-2026-11-01.md) |
| Easel pin policy | [docs/UPSTREAM-EASEL.md](docs/UPSTREAM-EASEL.md) |
| Decisions | [docs/adr/](docs/adr/) |
| Research | [research/README.md](research/README.md) |
| Audit | [docs/AUDIT-REPORT.md](docs/AUDIT-REPORT.md) |

## 8. MiniMax Boundary

- `billing_mode: subscription`
- `allow_payg: false`
- Capability spike (Issue #4) must complete before any implementation.
- No fake adapters. `MANUAL_ONLY` is a valid status.
- Provider endpoint URLs, pricing, and business strategy stay local-only.

## 9. Commit Discipline

- Message prefix: `feat:` / `fix:` / `docs:` / `chore:` / `test:` / `refactor:`
- Reference Issue numbers: `Refs #N`
- No mega-commits. One logical change per commit.
- Run the checks required by the change's risk level in `docs/TEST-PLAN.md`; do not turn this into a repeated full suite after each small edit.
- New `tests/test_*.py` suites must be added to `config/ci/test-suites.json` (run via `scripts/run_ci_tests.py --verify-coverage`).

## 10. Session Hygiene

A session ends with zero invisible work. Anything that exists only on this
machine — uncommitted modifications, unpushed branches or tags, worktree-only
files — is invisible to GitHub, has no receipt, and dies with the disk. The
2026-11-10 drift (784 uncommitted lines, two unpushed island branches) and the
surviving pr2 worktree are the standing examples.

- Before ending a session, run `git status --porcelain` and `git stash list`.
  Every uncommitted change must be either committed to a registered branch,
  deliberately discarded, or recorded in an issue / receipt as deliberately
  parked. Untracked non-gitignored files count as uncommitted work.
- A local branch or tag holding unique work must be pushed in the same session
  (archive tags included). "Archived locally" is not a backup. An archive
  action is complete only when the push has succeeded.
- A worktree is temporary. Before removing one, diff it; unique content is
  salvaged into a branch/tag or explicitly retired in writing first.
- Registering a branch in `config/governance/branch-registry.json`? Run
  `python scripts/check_branch_registry.py --today <date>` locally BEFORE
  committing: non-persistent entries require a non-null `expires` (the
  #148 first-attempt CI failure came exactly from skipping this). `expires`
  is a **review date, not a deletion deadline**. `status=merged` past that
  date is reported as `RETIRE DUE` (report-only, never a CI failure) and
  `status=archived` is a deliberate permanent snapshot exempt from
  `max_age_days`; active statuses past their review date still fail as
  `EXPIRED`. Once a month, remove merged entries whose remote branch no
  longer exists in a governance PR — Git history keeps the audit trail.
  Also validate a future `--today` date, not just today's, so a calendar
  time-bomb cannot reach CI unnoticed.
- New test suites: besides the `config/ci/test-suites.json` wiring rule above, verify the suite
  actually runs (`python tests/<suite>.py` exits 0 locally) — CI green on a
  suite that was never executed locally is not evidence of anything.

### Closeout checklist (reuse existing mechanisms; no second ledger)

Before calling a task done, check and record in the PR or receipt:

1. The linked issue is updated with a disposition (delivered / superseded / descoped).
2. The PR's real state is registered; a non-persistent branch has its `pr` and review date in `config/governance/branch-registry.json` when the PR itself does not land the entry.
3. The branch is still needed, or its unique work is pushed/archived with a reason.
4. The worktree is still needed; diff it and salvage or retire unique work before removal.
5. Canonical docs and agent entry files are synced with the change.
6. Temporary artifacts are classified (keep / archive / approval-pending cleanup) using the read-only AgentGovernance audit; nothing is deleted without item approval.
7. The next business task is named.

Run `python scripts/check_branch_registry.py --today <date>` and
`python scripts/check_governance_ledger.py` before push when a change touches
governance or dated state.

### Open-tasks consolidation trigger (no second ledger)

To keep unfinished work visible in one place without creating a competing Git ledger (`TODO.md` at repo root is forbidden by policy):

- **Natural-language triggers:** When the user asks (in Chinese or English) things like "还有哪些任务没完成", "整理未完成任务", "把未完成任务汇总出来", "下次打开怎么看进度", or "sync open tasks", run a read-only refresh and update the external snapshot `<OUTPUT_ROOT>/OPEN-TASKS.md` (outside the Git repository; never commit host paths or private receipts).
- **Authoritative sources to aggregate (in order):**
  1. Live GitHub state: open Issues (`gh issue list --state open --limit 100`) and open PRs (`gh pr list --state open --limit 100`), separating P0/pilot/rights, graphic/X, cross-track/governance, and video tracks.
  2. Active Spec & acceptance boundaries: [docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md](docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md) (§3 M1–E `NOT_RUN`, §4 M2–M6) and any open founder decisions recorded in the latest audit/Spec docs.
  3. Local hygiene (read-only metadata only; never recurse into `.runtime/` or Windows junctions): `git status --short --branch`, `git worktree list`, `git stash list`, `git branch -r`, `python scripts/check_branch_registry.py --today <date>` (plus a +7 day lookahead), `python scripts/check_governance_ledger.py --compare-head`, `python scripts/check_skill_references.py`, and `python scripts/platform_delivery.py self-test` (separating missing optional env deps from code failures).
- **Snapshot structure & honesty rules:**
  - Group into: (1) P0 / next actions (founder decisions, authorized live pilot, rights blockers), (2) milestone/track status (`PLANNED` / `NOT_RUN` kept explicit — offline tests passing is never live acceptance), (3) local environment/hygiene items (explicitly mark items that must NOT be deleted, such as unarchived stashes or junction-bearing orphan worktrees), (4) full open Issue & PR counts with exact numbers, (5) retained worktrees/branches and source-doc links.
  - Refresh `<OUTPUT_ROOT>/OPEN-TASKS.md` after finishing any milestone/PR wave or when closing out a session, and double-check every subtotal adds up to the live total.
  - GitHub Issues/PRs, `config/governance/branch-registry.json`, and the Spec remain the only authoritative records; `<OUTPUT_ROOT>/OPEN-TASKS.md` is a regenerated human view, not a second source of truth.

## Outcome-driven topic intake
When the operator brings a learning/building result, follow [Editorial Ops: public learning/building outcome intake](docs/EDITORIAL-OPS.md). Use the existing USER_TOPIC route, evidence/Bundle and signed pre-copy research gates; never infer consent from a source task completion, expose private material, create another router or publish automatically. A suggested candidate is not an execution receipt.
A copied sharing instruction is not approval: distinguish candidate selection, public-scope confirmation, named pre-copy research signature, production grants, and human publication. When selection/scope is missing, give a clear choose/skip action; after selection, follow the existing topic/research gates, not an unreviewed final draft.

### Explicit account selection rule (no silent guessing)
- **Account + topic both named** → proceed directly into the existing route; do not ask the operator to confirm the account again.
- **Topic named without an account** → **pause and ask the operator to choose** before creating a project, brief, or draft (never infer silently; aligns with `ACCOUNT_REQUIRED` in `src/contentops/routing/router.py`):
  - `x-superplay-future-intelligence`（未来智能）：怎么跑起来、为什么这么设计（源码/架构/工程取舍）
  - `x-superplay-1024`（1024）：值不值得用、划不划算（实测/翻车/成本/商业机会）
  - 双号同源派生（One Source, Two Native Cuts）
- Once chosen, lock `account_id` in `content-intent.json` and `daily-manifest.json`.
- For both graphic and video copywriting, load the shared narrative cards in `config/accounts/copy-skills/` and positive Few-Shot samples in `config/accounts/style-samples/`.
- **Mandatory pre-draft brief & reader-link contract (graphic)**:
  1. Before drafting or rewriting any graphic article, run `python scripts/collect_style_sample.py prompt-block --account <account> --track graphic --platform <platform> --project <target-project>` (never skip the style samples and write a dry spec sheet). The command injects all four `config/accounts/copy-skills/` cards and records a digest-bound `receipts/writing-context.json`; current workflows fail closed when it is absent or stale.
  2. **Content balance**: lead with the domain concept, evolution, contrasts, and transferable engineering lessons (≥60%); use a single repo only as grounded evidence, never as a bare filename walkthrough.
  3. **Public URLs over local paths**: if a repo is public on GitHub, cite its public URL — never write `我本地的…` / `本地源码` / host paths (`D:\Projects\...`).
  4. **Reference-link parity**: keep every authoritative URL from `shared/master-article.md` inside every Chinese platform adaptation (checked automatically by `platform_audit.audit_reference_link_parity()` inside `scripts/copy_review.py --batch --check`).

## Agent skills

The Matt Pocock engineering skills (`mattpocock/skills`, pinned at `255351f0` in `skills-lock.json`) read three repo-local configuration docs. [docs/agents/issue-tracker.md](docs/agents/issue-tracker.md), [docs/agents/triage-labels.md](docs/agents/triage-labels.md), [docs/agents/domain.md](docs/agents/domain.md) and `skills-lock.json` landed on `main` in PR #452 (`999253d9`). AGENTS.md stays consistent with these docs without duplicating their tables; the paths below are the contract.

### Issue tracker

Issues and specs live as GitHub issues in `Xander-Xai/X-SuperPlay-ContentOps` via `gh`; this is the single task authority (`#251` epic + child issues). See [docs/agents/issue-tracker.md](docs/agents/issue-tracker.md). No second task tracker: no local-markdown tracker under `.scratch/` and no separate spec/task directory.

### Triage labels

The five canonical triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`) sit alongside the existing `priority:*`, `track:*`, `area:*` labels. See [docs/agents/triage-labels.md](docs/agents/triage-labels.md).

### Domain docs

Single-context: `docs/GLOSSARY.md` + `docs/adr/`, with `docs/CURRENT-STATE.md`, `docs/DEVELOPMENT-STANDARD.md` and `AGENTS.md` as canonical. See [docs/agents/domain.md](docs/agents/domain.md); `docs/DOC-SYNC.md` maps which docs must change together with which code.

## Matt Pocock Workflow Hard Gates

Process hard gates and exception handling (流程硬门禁与异常处理规则) for engineering work run with the Matt Pocock skills. They stack on top of the Core Rules, §9 Commit Discipline, §10 Session Hygiene and the L0–L3 policy in `docs/TEST-PLAN.md`: where they overlap, the stricter existing rule wins, and nothing here waives a safety, approval, human-review or publication gate.

- **Change backflow (变更回流).** When implementation reveals that the spec, an ADR, the data model or the issue is wrong, STOP coding. Post the change delta and the affected tickets to the GitHub issue; update the issue or ADR after confirmation, then edit code. Surface ADR conflicts explicitly instead of silently overriding them. This never authorizes Easel upstream edits — rules 5/6 and `docs/UPSTREAM-EASEL.md` still govern the pinned runtime.
- **TDD integrity (TDD 防作弊).** Write the failing test first: add the regression to a relevant existing suite when possible (`docs/TEST-PLAN.md`); only a new standalone `tests/test_<name>.py` suite must be added to `config/ci/test-suites.json` (run via `scripts/run_ci_tests.py --verify-coverage`; see §9). Most suites run as `python tests/test_<name>.py`; a few are executed through `python -m pytest` in CI, so follow the nearest existing suite. Record the red output before implementing, `git add tests/` before writing the fix (staged red), and after green `git diff tests/` must be empty unless a test change was explicitly approved. Never weaken assertions to make a test pass: a test edited to make it pass is a failed gate, not a pass.
- **3-strike circuit breaker (3 次熔断).** The same failure unresolved after 3 consecutive fix rounds → STOP. Report what was tried, the root-cause hypothesis and the decision options (including escalate or descope). No fourth blind attempt; this extends the "diagnose first, no blind retries" rule in `docs/TEST-PLAN.md`.
- **Spike isolation (Spike 隔离).** Exploratory probes live under `.scratch/spikes/<H-id>/`, are never merged into `src/`, `scripts/` or a tracked project, and only measured conclusions — or an explicit `NOT_RUN` — go back to the GitHub issue. Current status: `.gitignore` ignores `.scratch/` at the directory level, so the nested probe is covered — `git check-ignore -v --no-index .scratch/spikes/H-1/probe.md` reports the `.scratch/` rule and exits 0. Never `git add` anything under `.scratch/`, and clean or archive the spike before the session ends (§10: untracked non-gitignored files count as uncommitted work). A spike directory is not a task tracker; GitHub Issues remain the single task authority.
- **Independent dual-axis review (独立评审).** Run `code-review` in a fresh context that sees only the `git diff` plus the spec / issue / standards. Report the Standards axis and the Spec axis separately; a silent gap — something the spec requires that nobody checked — is a finding, not a pass.
- **Escape hatch (逃生舱).** Small bugfixes — fewer than 3 files, with no schema, public-API, compliance, credential or gate change — may skip the full TDD ritual: reproduce with a focused test, apply the minimal fix, then run the targeted tests plus the checks the change's risk level requires (L0–L3 in `docs/TEST-PLAN.md`). The escape hatch never waives an L3 safety check, CI, branch protection or a human gate.
- **Dev-time safety (开发期安全).** Use desensitized fixtures and restricted test keys only; never print environment variables, tokens or cookies, and never touch production data or real accounts in a test or probe. Paid/network calls keep their existing authorization gates.
- **Single-ticket budget (单票封顶).** Pause and re-slice any single ticket that exceeds roughly 45 minutes of work or 2 context compactions. This is an advisory threshold; it never overrides the "budget does not waive a required safety check" rule in `docs/TEST-PLAN.md`.
- **Coach discipline (教练规矩).** Read repository state before acting — config, the GitHub issue, the relevant ADR, `config/governance/branch-registry.json`, `git status` — and work one ticket at a time. No claim without a receipt or command output; anything not run is reported as `NOT_RUN`.
