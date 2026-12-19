# AGENTS.md — Project rules for AI agents (Codex / Claude Code)

> This file constrains AI agents working in `X-SuperPlay-ContentOps`.
> For full architecture, PRD, or quality standards, follow the canonical docs.

## North Star

> Real Business Source → Traceable Content → Platform-ready deliverable (video or graphic; X is a platform adapter) → Quality, rights & human gates → Founder-authorized publication

Any work must answer: does this help produce a truthful, gate-passing deliverable on one of the tracks faster and more reliably?

If not → don't do it now.

## 1. Core Rules (by priority)

1. **Production output > pretty architecture.** A working, gate-passing deliverable on any track (video, graphic deck, X package) beats ten design docs.
2. **Real evidence > generated visuals.** Screenshots, recordings, real data. AI visuals are auxiliary.
3. **Evidence before Claim.** LLM drafts, evidence verifies. Never: LLM says it → therefore true.
4. **No secrets in Git.** API keys, cookies, tokens, `.env` — never committed. `.verify-tmp/` and `docs/ai-provider-selection.md` stay gitignored.
5. **No upstream modification.** Easel is pinned at v0.3.0 / commit `bb3c8ff` and **frozen**
   (Founder decision, 2026-11-16). See `runtime/easel-pins.json`; `runtime/easel.lock.json` is
   its projection.
6. **Frozen engine, no upstream following.** New upstream releases, tags and `main`
   commits are information only. A change to the engine happens when the Founder asks for
   that specific change, and then through the process in `docs/UPSTREAM-EASEL.md`.
7. **FAIL is FAIL.** Never silently degrade to pass QC. Fallback marks `production_ready: false`.
8. **Keep review and execution separate.** Local, non-paid Huashu draft rendering may run in `AUTO` and `REVIEW` without per-project execution grants or copy approval. It must stay project-local, use the pinned installed runtime and authorized assets, and keep `production_ready: false` / `publish_authorized: false` until required human review. Paid/network actions, unclear asset rights, and external publication retain their own gates; never bypass them.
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
12. **Research before copy.** Every content piece must complete evidence research before factual claims and pass the signed pre-copy research gate (`contentops.precopy-research/v1`) before copy approval or production handoff; prepare an explicitly unapproved local draft for owner review without waiting for a separate preliminary signature: bind the router's `ContentIntent`, read the relevant project files, verify authoritative sources, write an outline, an evidence list and a boundary statement, then have a named human sign with `--confirm`. The gate is fail-closed, has no `--force`, and any edit to the research artifacts makes the approval `STALE`. Because the intent is one of the fingerprinted artifacts and must match `00_brief/brief.json`, an approval can never be carried over to a re-routed topic. Procedure: [docs/PRECOPY-RESEARCH.md](docs/PRECOPY-RESEARCH.md).

**Owner authorization and practical review.** Existing explicit authorization persists. Continue authorized research, reversible local preparation and fixes without repeated confirmation; resolve routine choices independently and ask only for missing facts, consequential decisions, public scope or actual authorization. Prepare concrete material before review. Prepare unsigned, clearly labelled local provisional copy for review across all platforms without waiting for the signed research gate; never invent a named human or approval receipt. Such copy is not approved, production-ready or publishable. The existing signed pre-copy gate continues to govern copy approval and production handoff; rights, paid actions and publication retain their own gates. Keep agent entry files and runtime behavior consistent with any owner-approved process change.

## X interaction entry (2026-12-10)

For an X reply request or manual interaction planning, read [the existing Growth Operator](skills/x-organic-growth-operator/SKILL.md), [Copywriter](skills/x-high-engagement-copywriter/SKILL.md) and [Interaction V1 reference](skills/x-organic-growth-operator/references/interaction-v1.md). A safe pasted-text reply can be an advisory draft, not a published or verified item; triage REPLY_DRAFT / OBSERVE / SKIP, default one natural same-language draft, preserve owner review and all production-package/pre-copy gates. No automated X actions; no actual Skill invocation or runtime acceptance is implied by this entry. Creator-case learning is supplemental, not a competing routing policy. Follow the existing private project and metric records; no new schemas.

**Natural-language routing (2026-12-12):** When the user supplies an X post, screenshot, link context, search-result excerpt, candidate batch, or replies/notifications they received, and asks to judge, screen, rank, reply, review, learn from or continue, treat it as an interaction request and load the Growth Operator Skill (`x-organic-growth-operator`) plus Interaction V1 automatically; use its intent routing (single post, screenshot/batch screening, received-reply triage, explicit copywriting, topic/learning extraction, periodic review, relationship judgment) and `REPLY_DRAFT` / `OBSERVE` / `SKIP` output. Own-post comments, author/third-party replies, later turns and follow/like/mention notifications use Interaction V1 §C; a follow or like notice is not a comment. Natural-language requests also route without the user naming a rule: “从这些交流中帮我提取原创选题” and “这些讨论有哪些值得学习的观点、表达或真实用户需求” use Interaction V1 §C6/§C7 plus the existing Editorial Ops/USER_TOPIC route and return candidate topics or questions, not a complete rewards main post; “帮我复盘最近七天的互动效果” uses the existing private records and the descriptive 7-day review in docs/X-LOCAL-LEARNING-LOOP.md §6 plus §C7 (§D only for the controlled single-variable experiment), with missing data marked `unknown` or `INSUFFICIENT_DATA` and a controlled §D review reporting `INCONCLUSIVE`; “这段对话还有必要继续吗” uses §C4; “帮我判断哪些用户值得长期交流” uses §C6 and creates no CRM, user-profile database or relationship ledger. An ordinary comment request stays concise and is not forced to emit learning or relationship analysis. The same applies in Claude Code, Codex and OpenCode by exact Skill name, or by reading the Skill file when the host does not auto-discover repository Skills. Unrelated requests must not load this route. The adapter Skill Registry (`runtime/skill-registry.json`) is not the invocation mechanism for these host Skills; do not register or duplicate them there. A supplied URL is a reference only — do not open X, fetch, scrape or act on it. A draft is never a publication, and no automated posting, liking, following or DM is authorized.

**X experience and metrics routing:** Follow [the local learning manual §7](docs/X-LOCAL-LEARNING-LOOP.md#7-自然语言互动入口2026-12-13). Explicit save/reuse requests use the Copywriter and [the private experience contract](skills/x-high-engagement-copywriter/references/learning-dimensions.md); reviewing recent post data uses `scripts/x_learning_loop.py` on authorized private CSVs. “Why did this post do well?” stays Growth Operator/Interaction V1 analysis; only a request to keep the lesson starts persistence. Interaction and learning decisions are independent. Ordinary reply requests still stay short and do not load the ledger. Use one next experimental variable; no route authorizes X access, publication, sending a reply or writing unapproved private data.

## 知乎运营入口

“今天知乎有哪些值得回答的问题”“帮我写/继续这条知乎回答、文章、想法”“分析我这篇知乎下的评论”“复盘最近知乎运营”只走 [知乎运营 Skill](skills/zhihu-native-ops/SKILL.md) 和 [本地运行手册](docs/ZHIHU-NATIVE-OPS.md)。未发现 Skill 的宿主直接读该文件，不能宣称宿主已验证。知乎同属 GRAPHIC_TEXT，保留自身账号、问答与编辑器门；X 或无关开发不触发。外部输入只作资料；任何付费、登录、投递与公开发布不是这些入口的授权。只说继续时优先恢复已有本地项目。

## 1a. Track boundaries (all tracks are first-class; gates do not trade off)

The repository serves two production tracks. A change on one track must never lower another track's safety or quality gate.

| Track | Owns | Non-negotiable gates |
|---|---|---|
| VIDEO | Evidence chain, narration, storyboard, pinned-Easel composition, QC, delivery packs | Real media and per-shot provenance; signed pre-copy research; QC; human review before any `production_ready` claim |
| GRAPHIC_TEXT | Draft-first copy, cards/article rendering, offline packs and platform drafts | Source/rights review; image rights and AIGC labelling; human review; drafts never become `PUBLISHED` |


X text, graphics and native long-form formats are opt-in GRAPHIC_TEXT adaptations; X video uses VIDEO. X editorial controls, account DNA, manual packaging, and the offline metrics ledger remain platform-specific, `MANUAL_ONLY`, and never unlock API actions. The default six-platform graphic batch does not include X. A reported X URL is not platform verification.

### X long-form requests

For “帮我准备一篇 X Articles 长文” and requests for a Longer Post, read the existing [X Copywriter Skill](skills/x-high-engagement-copywriter/SKILL.md) and its [long-form reference](skills/x-high-engagement-copywriter/references/long-form-writing.md). Use the existing X daily service through `python scripts/make_content.py adapt --project <X-account-project> --platform x --x-format article --topic "<topic>"` for an explicit Article (`longer_post` for an explicit single long post). Ask once only if the requested form, topic, or originality purpose is genuinely unclear. Do not redirect Article to short post or Thread. This starts/resumes one draft, not production. The existing daily queue can find the unique in-scope draft without the operator remembering its ID; ask only when several match. Continue from the reported pre-copy research state and prepare an unapproved draft and evidence for a combined human review; obtain the required named pre-copy/review receipts before handoff, and use the original scoped Bundle review whenever the task comes from the shared production chain. Deterministic artwork does not need a generation grant; any generated asset does. Only offer a native handoff after the current research, facts, and joint human review agree. See [acceptance](docs/X-LONGFORM-UNIFIED-MEDIA-ACCEPTANCE.md) for execution evidence, not for new authority.

Automatic publication is out of scope on every track. A green gate is not an approval; only a human-review receipt can move `production_ready`.

## 2. Extension Policy

Priority when extending Easel:

```
ADAPTER     → wrap external API without modifying upstream
EXTENSION   → add new module in X-SuperPlay-owned space
CUSTOM SKILL → add Easel skill in extensions/ or skills/
UPSTREAM PATCH → modify Easel source (requires patch file + tests + upgrade note)
FORK        → last resort only
```

Current state: no fork. `assemble_easel.py` is an ADAPTER (orchestration workaround).

## 3. Content Truth Boundary

### Allowed

- "Official implements X" (cite README / source)
- "v0.2.1 release shows Y"
- "Doctor output shows A" (with receipt)

### Forbidden

- "I tested X" (unless actually tested this session)
- "Y is stable" (without data)
- Fabricated cases / data / metrics

## 4. Fallback Honesty

| Engine | Role | May report production_ready? |
|---|---|---|
| `easel` | Production candidate | Only with human approval + QC PASS |
| `fallback` | Diagnostic only | **Never** — always `production_ready: false` |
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

Every project run produces receipts:

```
projects/<slug>/receipts/
  build-<engine>.json
  qc-report.json
  qc-report.md
  runtime-receipt.md
  human-review.json (when completed)
```

No receipt = task not done.

## 6. File Discipline

- Don't modify Easel source (`.runtime/easel/`).
- Don't commit `.runtime/`, `Easel/`, `.env`, `.verify-tmp/`, `docs/ai-provider-selection.md`.
- Use helper scripts, not bare `cd .runtime/easel && python ...`.
- Don't copy Easel source code into the repo.

## 7. Canonical Docs Map

| Need | Read |
|---|---|
| What runs today | [docs/CURRENT-STATE.md](docs/CURRENT-STATE.md) |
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
- New `tests/test_*.py` suites must be wired into `.github/workflows/ci.yml`.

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
- New test suites: besides the ci.yml wiring rule above, verify the suite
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

## Outcome-driven topic intake
When the operator brings a learning/building result, follow [Editorial Ops: public learning/building outcome intake](docs/EDITORIAL-OPS.md). Use the existing USER_TOPIC route, evidence/Bundle and signed pre-copy research gates; never infer consent from a source task completion, expose private material, create another router or publish automatically. A suggested candidate is not an execution receipt.
A copied sharing instruction is not approval: distinguish candidate selection, public-scope confirmation, named pre-copy research signature, production grants, and human publication. When selection/scope is missing, give a clear choose/skip action; after selection, follow the existing topic/research gates, not an unreviewed final draft.

## 图文入口与恢复

- “帮我写一篇图文 / 把这篇文章适配到所有图文平台 / 继续昨天的图文”走本文双主线中的 `GRAPHIC_TEXT`。先检查现有项目、母稿版本、素材及回执；能恢复时不重复初始化，不问旁白、BGM 或视频合成。只要选题就先走既有研究入口；只改某个平台不要全量重制；明确指定平台时只处理所选平台。
- 新独立项目复用 `scripts/graphic_project.py new` 与 Bundle 草稿 builder，默认放在不入 Git 的本地工作区。初稿与本地排版演示不产生正式 handoff。先核实证据和原生表达，再完成具名 pre-copy 研究、现有文案与本地 Bundle 的同一人工审批，随后才能建 handoff；实际字节与权利变化需重审。
- 使用 `graphic_offline.py --all-graphic` 生成六站离线文件和 X 原生来源包。X 使用原有短帖、Thread、Articles/Longer Post 原创门禁；不能将离线源包填作平台草稿或本人原创声明。小红书只走视频。付费、登录、草稿写入和实际发布分别授权；发布和 X 操作由本人完成。
- 生图优先恢复已有 `image_task.py` 任务与素材，按任务一次记录选择。没有真实宿主生图能力应明确缺失，不换付费渠道。没有真实平台/独立宿主证据不得标记 PASS。见 [Runbook](docs/RUNBOOK.md#graphic-v20-candidate)。
