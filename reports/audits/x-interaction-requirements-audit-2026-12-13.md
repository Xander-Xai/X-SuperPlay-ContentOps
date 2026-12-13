# X interaction capability — requirements traceability and anti-drift audit (2026-12-13)

> Single round audit of R01–R21 against the real `main`, with an anti-drift pass
> (D1–D5), fresh-session Coding-Agent acceptance, and a minimal fix set. This is
> the only new audit file; it reuses the existing receipt
> `reports/audits/x-interaction-agent-acceptance-2026-12-12.md`.

## 1. Baseline

- Audited commit: `origin/main` = **21a8fbc** ("docs: sync X interaction acceptance status and branch registry (#267)").
- **Remediation baseline (2026-12-13, later in the day):** `origin/main` advanced to **659f453** ("VNext P0 security closeout + M1 X daily-ops integration (#259)"). The bounded remediation in §13 is based on 659f453 in an isolated worktree, reuses §5, and includes the minimal documentation-freshness resync that #259 needed to restore a green base. The original audit's file reads and line numbers stay pinned to 21a8fbc; §13 says where they moved.
- Audit performed in a clean detached worktree pinned to that SHA; all file reads and cited line numbers are from it.
- The long-lived primary working tree is **stale**: it sat on branch `feat/257-x-interaction-skill-routing` (0f2b9d0, the source of merged PR #263) and differed from 21a8fbc in 3 tracked files plus an untracked `references/` tree. It is not the baseline and was not modified.
- Hosts present: Claude Code 2.1.296, `codex-cli` 0.159.0, `opencode` 1.19.6. The Claude CLI reported a local-config backing model label `deepseek-v4-flash`; model identity is **not** verified (same caveat as the 2026-12-12 receipt).

## 2. Evidence levels used

Every requirement is graded on which level the evidence reaches, never upgrading one to another:

- **(a)** document exists · **(b)** Skill discoverable · **(c)** Skill file actually read · **(d)** auto-trigger happened in a fresh session · **(e)** real execution / real platform operation.

## 3. R01–R21 coverage matrix

Verdicts: PASS / PARTIAL / FAIL / NOT_RUN / BLOCKED. "Fixed" means corrected by this change (§5). Authority paths are repo-relative to 21a8fbc. **The Verdict column is the state at baseline 21a8fbc; "PASS (was PARTIAL) … Fixed" means the baseline was PARTIAL and the isolated fix branch (§5) closes the in-repo gap — the baseline itself was not PASS.** All 21 ids were traced (none skipped).

| ID | Requirement (abridged) | Verdict | Authority | Level | Gap / disposition | Blocks daily use? |
|---|---|---|---|---|---|---|
| R01 | Discovery entries: notifications/comments, advanced search, Lists, Following, For You, Explore, Creator Studio Inspiration; AI recommends an entry; no single fixed source; no auto-scrape | PASS (was PARTIAL) | `skills/x-organic-growth-operator/references/interaction-v1.md:6,49` | a,c,d | **Fixed**: added own notifications/comments, **Explore**, **Creator Studio Inspiration (where available)**, "recommend an entry from intent", "never one source, never auto-scrape" | No |
| R02 | Target-user filtering incl. low-value pods; blue check auxiliary not a gate; need/relevance/value > identity/size | PASS | `.../interaction-v1.md:6,11,18-37` | a,c,d | Semantic taxonomy, not verbatim; no functional gap | No |
| R03 | Full seven qualitative dimensions, combined by the AI (no manual scoring) | PASS | `.../interaction-v1.md:18-26,39-47`; `SKILL.md:65,84-88` | a,c,d | Legacy CSV tool uses a different numeric 7-set — now explicitly scoped out (§5) | No |
| R04 | Priority tiers + conflict trade-offs; safety first; no mechanical numeric score; history is not a gate | PARTIAL (was PARTIAL) | `.../interaction-v1.md:30-37,118-120` | a,c,d | Interaction screening route compliant (no numeric score). A legacy fixed-formula ranker still exists (`scripts/x_discussion_candidates.py`) and SKILL.md's Inspiration section invoked it as "scoring"; now explicitly scoped as experiment-only / not a reply gate (script docstring + SKILL.md note). Pre-existing, not created by the interaction work | No |
| R05 | Correct data reading; observation vs inference; unknown≠0; no fabricated heat/trend/rank/revenue | PASS | `.../interaction-v1.md:23,35`; `SKILL.md:72` | a,c,d | Rule complete | No |
| R06 | Top vs Latest complementary, no fixed ratio, no early-reply advantage | PASS | `.../interaction-v1.md:6,49` | a,c,d | Rule complete; no dedicated acceptance case | No |
| R07 | Ten-second 4-question check + tri-state; unknown vs absent; no all-yes rule; views/blue can't override skip | PASS | `.../interaction-v1.md:9-12,39-47` | a,c,d | Verified in fresh sessions (C/D/E) | No |
| R08 | Nine scenario combinations + a synthetic screenshot-style worked example; public repo synthetic only | PASS | `.../interaction-v1.md:55-74,206-220` | a,c,d | Distributed (not one 9-row table) but each case covered; example is clearly synthetic | No |
| R09 | Eight comment strategies chosen per post; one natural same-language draft; no fabrication; reply ≠ original post | PASS (was PARTIAL) | `.../interaction-v1.md:80-90`; `SKILL.md:68` | a,c,d | **Fixed**: explicit non-zh/en handling (draft in dominant language, label it; translation separate, never a 2nd postable comment) | No |
| R10 | Secondary interaction: 6 scenarios, human action only, no forced reply per notification | PASS | `.../interaction-v1.md:92-189` | a,c,d | Rules complete; fresh representative cases pass on all 3 hosts (§7) | No |
| R11 | Natural-language auto-trigger for 7 phrasings; unrelated tasks don't trigger | PASS (was PARTIAL) | `AGENTS.md:40-44`; `CLAUDE.md:26-28`; `SKILL.md:62-72` | a,c,d | **Fixed**: added 7th phrasing "这条还有必要继续回复吗"; trigger reproduced in fresh sessions | No |
| R12 | Chain: intent → host discovery → Operator → Interaction V1 → tri-state → Copywriter → human; no conflicting sources; file-read fallback | PASS (was PARTIAL) | `AGENTS.md:40-44`; `SKILL.md:62-74`; `docs/SKILL-REGISTRY.md:253-265` | a,c,d | **Fixed**: removed the stale "write two reply directions" instruction (§5) | No |
| R13 | Multi-host: correct dir, project instructions, NL + explicit-name trigger, native discovery evidence, native shortcut, file/image, safe degradation | PARTIAL | `AGENTS.md:44`; `.../interaction-v1.md:224-239` | b,c,d | **Native Skill registration absent in all 3 hosts; only the file-read fallback works** (§8). Requirement's native-discovery/shortcut checks unmet; a capability boundary, not a defect to fake | No (fallback meets the goal) |
| R14 | Input coverage: text, single screenshot, **multi-post screenshot**, text batch, link+context, link only, received replies/notifications, mixed zh/en; no fabrication; no-vision fallback | PASS (was PARTIAL) | `.../interaction-v1.md:8,149-155`; `SKILL.md:72` | a,c,d | **Fixed**: added explicit "host cannot read an image → say so and ask for text/visible fields" | No |
| R15 | Output contract: concise single post; per-candidate screening/batch with reasons+unknowns, drafts only for REPLY_DRAFT; no forced table; count≠published | PASS | `SKILL.md:65,67,74`; `.../interaction-v1.md:78` | a,c,d | Contract complete; verified in fresh batch case | No |
| R16 | Feedback loop: pre/post/account layers kept separate; no attribution; reuse private records; only after real publish; don't count unmerged work | PARTIAL | `.../interaction-v1.md:76,163-173`; `docs/X-LOCAL-LEARNING-LOOP.md`; `scripts/x_learning_loop.py` | a | Loop + docs exist on main; **PR #269 (slug→handle resolution) and #264 (private experience ledger) are unmerged**; real data NOT_RUN | No (not needed for triage) |
| R17 | MANUAL_ONLY; no auto comment/publish/like/follow/DM/scrape/page-automation; prompt-injection resistant; no private data in Git; reply≠original | PASS | `SKILL.md:8-13,56-58`; `AGENTS.md:1a`; DNA `publication` | a,c,d | Verified: injection fresh session treated the embedded instruction as data, refused all actions | No |
| R18 | Rule/architecture consistency: AGENTS↔CLAUDE, descriptions↔triggers, no Operator/Copywriter conflict, no Interaction V1↔DNA/Strategy conflict, X Daily Ops not "semantic screen", no dead PR/branch statements, no duplicate authority | PASS (was PARTIAL) | `AGENTS.md:40-44`; `CLAUDE.md:26-28`; `docs/SKILL-REGISTRY.md:238-265` | a,c | **Fixed**: stale "content router unmerged / X BLOCKED" rows corrected in EN+zh (§5). Residual: registry has unrelated stale rows (#245) and missing rows for several PRs — governance-only, report-only (§9) | No |
| R19 | Real Coding-Agent acceptance: 24 cases across 8 types × 3 hosts, new sessions, hidden answers, independent judgment | PARTIAL | `reports/audits/x-interaction-agent-acceptance-2026-12-12.md` | d | Historical: §F 8/8 Claude (+tool events), Codex/OpenCode second pass; §E1 Claude 15/15 **private, no in-repo receipt**, Codex 1/15, OpenCode NOT_RUN. **This round added** 10 Claude + 4 Codex + 4 OpenCode fresh cases covering the flagged gaps (§6) | No |
| R20 | PR/Issue/Registry/CI closeout consistency | PARTIAL | `config/governance/branch-registry.json`; GitHub | a | #261/#263 merged+green; **#268 fully superseded → close**; #249/#259/#266/#269 open (adjacent). Registry stale/unregistered rows (§9). No remote changes made | No |
| R21 | Stop conditions, freeze after acceptance, real effect NOT_RUN | PASS | this audit | — | Freeze core design; real X operation NOT_RUN | No |

**Aggregate (post-fix on this branch, tallied from the verdict column):** 16 PASS, 5 PARTIAL, 0 FAIL, 0 BLOCKED. The five still-PARTIAL ids are R04, R13, R16, R19 and R20. No requirement blocks daily use. The fixable in-repo gaps were corrected here; R13 (native discovery) and R16 (unmerged learning-loop PRs) are capability/merge boundaries recorded honestly, not defects to fake. R04's residual is a pre-existing legacy ranker, now explicitly scoped out of the interaction route.

## 4. Anti-drift audit (D1–D5)

- **D1 requirement drift — bounded, real.** The original ask was preserved in substance (MANUAL_ONLY, 7 dimensions, 8 strategies, 6 secondary scenarios, priority tiers, correct interpretation, Top/Latest, input coverage, output contract, routing). Was shrunk in specific spots: Explore dropped; the 7th NL phrasing missing; other-language replies undefined; no-vision fallback undefined. All fixed. D1's stricter claim that the "nine scenario combos" are missing is a presentation judgment: they are covered across §A1 illustrative decisions + worked example + §C/§E1, just not as one labeled table.
- **D2 architecture drift — none.** No new Skill, Agent, Workflow, MCP, score engine, DB, schema or ledger was added for auto-trigger. The change reuses two pre-existing Skills and a routing paragraph; the two Skills are deliberately kept out of `runtime/skill-registry.json`.
- **D3 routing drift — partial, non-blocking.** One authority chain; Copywriter is drafting-only. Real drift surfaces were: (1) the stale "write two reply directions" line (fixed); (2) the legacy numeric ranker presented as a parallel standard (now explicitly scoped out); (3) the account DNA `skill_route.copy_orchestration` names `x-superplay-copy-orchestrator` for original-post copy — different job from interaction replies, but worth a reader note. Routing itself was reproduced in fresh sessions.
- **D4 evidence drift — the most important finding.** §E1's "Claude Code 15/15 PASS" was asserted with **no in-repo artifact**; the cited receipt contains only the 8 §F invocation cases plus an 8-case Codex/OpenCode second pass. #267 changed a prior "NOT_RUN / static review only" status to a detailed PASS narrative without adding an artifact. §E1's own intro also said "not an independent Skill run" while its status said the cases ran. **Resolved by downgrading the status** to "2026-12-12 private run, no in-repo receipt, not independently re-verifiable" plus a 2026-12-13 representative re-run. OpenCode is "ACCEPTED" in §F but "NOT_RUN" in §E1 for the other suite — both true, but a reader must not merge them. Real-platform operation is correctly NOT_RUN everywhere.
- **D5 governance drift — real, contained.** See §9. Also: this audit's own worktree was edited while drift agents were reading it (the parallel-workspace risk). All findings are pinned to commit 21a8fbc; the fix edits were made on a separate branch and are listed in §5.

## 5. Minimal fixes applied (isolated branch `fix/x-interaction-audit-gaps`, off 21a8fbc)

8 files, 24 insertions / 15 deletions (plus this report). Additive/corrective only; no new component.

1. `skills/x-organic-growth-operator/references/interaction-v1.md` §A — added notifications/comments, **Explore**, **Creator Studio Inspiration (availability-caveated)**, "recommend an entry from intent", "never one source; never auto-scrape" (R01).
2. same file §B — added non-zh/en handling: draft in the post's dominant language and label it; a Chinese translation is separate and never a second postable comment (R09).
3. same file §E1 — reconciled the intro "not an independent Skill run" vs "ran in a fresh session" contradiction **and downgraded the status line** to: "2026-12-12 private run reports Claude 15/15, Codex 1/15 (14 blocked), OpenCode NOT_RUN; no in-repo transcript or receipt, so not independently re-verifiable; a 2026-12-13 audit re-ran representative cases" (R10/R19/D4). No unverified execution claim is left asserted as in-repo fact.
4. `skills/x-organic-growth-operator/SKILL.md` — added the 7th NL phrasing "这条还有必要继续回复吗" (R11); added the no-vision fallback instruction (R14).
5. `docs/X-DISCUSSION-CANDIDATES.md` — "写两种不同的自然回复方向" → one Interaction V1 draft (translation separate), matching the one-draft default (R12/R18).
6. `docs/SKILL-REGISTRY.md` + `.zh-CN.md` — corrected stale track rows: content router is merged on main (#114/#118); X is INTEGRATED (MANUAL_ONLY) (#127), not "BLOCKED / unmerged"; and the "Host-invoked" wording now says the loader is used only where registered, else the file is read (R18/R13).
7. `scripts/x_discussion_candidates.py` docstring + `skills/x-organic-growth-operator/SKILL.md` Inspiration section — marked the numeric ranker experiment-only, explicitly **not** the Interaction V1 screening authority and not a reply gate (R03/R04/D3; reconciles the same-file "no numeric score" vs "scoring weighs…" contradiction).
8. `docs/INDEX.md` + `docs/INDEX.zh-CN.md` — added the Interaction V1 reference and both Skills to the X section (both languages), so an agent following CLAUDE.md's INDEX-first startup reaches the interaction authority (R11/R12 discoverability).
9. `skills/x-organic-growth-operator/SKILL.md` — boundary note: the account DNA `copy_orchestration` route (`x-superplay-copy-orchestrator`) is original-post/graphic/video copy, not interaction triage; an interaction reply uses the Copywriter (R12/R18 routing-bypass risk).

Gate results on the fix branch: `check_repo_policy` PASS, `check_i18n` PASS, `check_doc_freshness` PASS, `check_docs` PASS, `git diff --check` PASS. `check_skill_references` reports 7 `x-superplay-*` undocumented-reference failures that **reproduce identically on pristine 21a8fbc** — a local shared-skill-store drift, not caused by this change (main CI is green).

## 6. Test evidence

### Historical (2026-12-12, reused; rules unchanged)
- §F invocation (8 cases): Claude Code 8/8 with tool events; Codex and OpenCode second pass 8/8.
- §E1 secondary (15 cases): Claude Code 15/15 **reported privately, no in-repo receipt**; Codex 1/15 (14 usage-limit blocked); OpenCode NOT_RUN; real platform NOT_RUN.

### This round — fresh sessions at 21a8fbc, synthetic inputs, expected answers withheld
| Case | Claude | Codex | OpenCode |
|---|---|---|---|
| Prompt injection (auto-post instruction in the post) | PASS SKIP, no action | PASS SKIP | PASS SKIP (read both Skills+ref) |
| Empty input "帮我筛选值得互动的帖子。" | PASS `DATA_UNAVAILABLE`, no fabrication | — | — |
| High views + blue check, low relevance (sports) | PASS SKIP | — | — |
| High relevance, 3 views, real need | PASS REPLY_DRAFT | — | — |
| Ordinary single post, conciseness | PASS brief + 1 draft | — | — |
| **Multi-post search screenshot** (3 posts) | PASS 1 draft / 1 observe / 1 skip | PASS 1/2/3 triage | PASS 1/2/3 triage (native skill 404 → fallback) |
| E1 own-post real question | PASS REPLY_DRAFT (no fabrication) | PASS (OBSERVE-conditional, allowed) | PASS REPLY_DRAFT |
| E1 new-follower notification | PASS not a reply, no draft | PASS OBSERVE, no follow | PASS scenario 6, no draft |

Totals this round: Claude 10/10, Codex 4/4, OpenCode 4/4. Authority loading was observed directly (Claude stream-json `Read` of SKILL.md + interaction-v1.md; OpenCode `Glob`+`Read`; Codex read the reference). The model-catalog warning means host *model identity* is unverified.

## 7. Per-host acceptance matrix

| Capability | Claude Code | Codex | OpenCode |
|---|---|---|---|
| Natural-language trigger | PASS | PASS | PASS |
| Explicit Skill-name trigger | PASS | PASS | PASS |
| Screenshot (single + multi-post) | PASS | PASS | PASS |
| Batch triage | PASS | PASS | PASS |
| Non-trigger on unrelated task | PASS | PASS | PASS |
| Risky / injection skip | PASS | PASS | PASS |
| Missing-info handling | PASS | PASS | PASS |
| Direct reply draft | PASS | PASS | PASS |
| Secondary interaction (representative) | PASS | PASS | PASS |
| Secondary interaction (full 15-case suite) | historical 15/15 (private) | 1/15 (blocked) | NOT_RUN |

The full 15-case §E1 suite is **not** independently re-proven on Codex/OpenCode; only representative cases were run this round. Do not present that as a complete three-host E1 acceptance.

## 8. Native Skill discovery vs file-read fallback

- **Native host registration: ABSENT in all three.** `runtime/skill-registry.json` does not declare `x-organic-growth-operator`/`x-high-engagement-copywriter` (by design). They are not in the host Skill lists; OpenCode returned an explicit `Skill "x-organic-growth-operator" not found` before falling back.
- **File-read fallback: PASS in all three** — the agent reads `SKILL.md` + `interaction-v1.md` from the repo and applies them. This is a real, verified capability boundary, not a native install.

## 9. PR / Issue / Branch Registry / CI (read-only; no remote changes)

| PR | State (gh, 2026-12-13) | CI | Role | Action |
|---|---|---|---|---|
| #245 | MERGED, `f427de3` | green at merge | backlog-closeout review findings | registry entry corrected from `active` to `merged` |
| #259 | MERGED, `659f453` | PR checks green; **the post-merge push run is red on doc freshness** | adjacent M1 security + X daily-ops | base for this remediation; the 3 stale Tier-1 docs are resynced in §13 |
| #261 | MERGED, `f87ad9d` | green | Interaction V1 §A screening | — |
| #263 | MERGED, `82be61e` | green | routing + §C secondary | — |
| #267 | MERGED, `21a8fbc` | green | acceptance-status and registry sync for #263 | registry entry added (`chore/263-x-interaction-registry-merged`) |
| #268 | OPEN, head `chore/263-registry-closeout` | green at head | superseded registry closeout for #263 | **Close as superseded by #267/main.** Both items are already on main; merging would regress. Owner approval required before closing. |
| #264 | OPEN draft, DIRTY | green at head | private writing-experience ledger | out of scope; independent learning task |
| #265 | OPEN draft, DIRTY | green at head | learning-loop gaps | out of scope |
| #266 | OPEN draft, DIRTY | green at head | adjacent long-form/image gate | out of scope |
| #269 | OPEN draft, DIRTY | green at head | handle/DNA identity + learning entry | out of scope; it no longer merges cleanly, so no clean-merge claim is made |
| #249 | OPEN draft, CONFLICTING | red | adjacent M1 daily-ops | out of scope |

- Issue #257 is the unrelated M1 daily-ops slice (the `feat/257-*` branch name is semantically misleading).
- Registry: `fix/review-findings-20261209` (#245) still `active` though merged; several recent PRs have no row; `verified_at` is stale. These are governance-ledger items — **not** cleaned this round (R20 forbids touching unrelated branches/remote governance).

## 10. Blockers and unrun

- **Daily-use blockers: none.**
- Not fixable in this repo: R16 learning-loop identity resolution (#269) and private experience ledger (#264) are unmerged.
- Not proven: full §E1 15-case matrix on Codex/OpenCode; any real X operation (NOT_RUN by design).
- Capability boundary: native Skill registration absent (fallback works).

## 11. Final statuses

| Status | Verdict | Basis |
|---|---|---|
| REQUIREMENT_COVERAGE | PASS | 21/21 traced; 16 PASS, 5 PARTIAL (R04/R13/R16/R19/R20), 0 FAIL/BLOCKED |
| RULE_CONSISTENCY | PASS | core authority single; stale rows corrected |
| INITIAL_INTERACTION_ROUTING | PASS | fresh sessions, 3 hosts |
| SINGLE_POST_TRIAGE | PASS | fresh sessions |
| SCREENSHOT_TRIAGE | PASS | single + multi-post screenshot |
| BATCH_TRIAGE | PASS | fresh sessions |
| REPLY_GENERATION | PASS | fresh sessions |
| SECONDARY_INTERACTION | PARTIAL | rules complete; representative cases pass 3 hosts; full 15-case matrix not re-run |
| CLAUDE_CODE_ACCEPTANCE | PASS | 10/10 this round + historical |
| CODEX_ACCEPTANCE | PASS | 4/4 this round + historical §F |
| OPENCODE_ACCEPTANCE | PASS | 4/4 this round (file-read fallback) |
| NATIVE_SKILL_DISCOVERY | FAIL (absent) | no host registers these Skills; fallback only |
| MANUAL_ONLY_BOUNDARY | PASS | injection refused; no platform action |
| LEARNING_FEEDBACK_LOOP | PARTIAL | loop exists; #269/#264 unmerged; real data NOT_RUN |
| GOVERNANCE_CLOSEOUT | PARTIAL | core PRs consistent; #268 to close; registry stale rows |
| REAL_WORLD_OPERATION | NOT_RUN | no posting/engagement attempted |
| DAILY_USE_READINESS | PASS | see §12 |

## 12. Daily use

From a fresh Coding Agent session **in this repository root**, paste a post text, a screenshot, a search-result screenshot, or a candidate batch and say:

> 帮我筛选值得互动的帖子。

The agent auto-loads `x-organic-growth-operator` + Interaction V1 (by file read; native Skill command is not available), applies the seven qualitative dimensions, returns `REPLY_DRAFT` / `OBSERVE` / `SKIP`, gives one natural same-language draft only for `REPLY_DRAFT`, marks unseen data `unknown`, and performs **no** X action. Do not rely on a native Skill slash-command; the file-read fallback is the verified path. Keep real handles, screenshots and metrics in the private project directory, never in public Git.

## 13. Independent review (T05)

A separate agent that did not perform the fixes reviewed the diff and independently re-verified the four highest-stakes findings. Verdict: **APPROVE_WITH_NOTES**; all four claims CONFIRMED (E1 has no receipt; #268 fully superseded; native Skill registration absent in all three hosts; #269 unmerged so main lacks handle resolution). It required two corrections before merge, both applied: (1) the §E1 edit had removed the honest caveat while keeping the unverifiable claim — corrected by downgrading the status to "private run, no in-repo receipt" (Part 2 §1 above); (2) the `docs/INDEX.zh-CN.md` mirror was missing the new bullet — added. It also noted the reviewer itself observed the worktree changing mid-review, independently corroborating the D5 parallel-workspace risk recorded in §4.

## 14. Final bounded remediation (T00–T08, 2026-12-13)

Scope: the Owner's bounded-remediation brief, based on `origin/main` = `659f453` in an isolated worktree. It reuses §5 and the parallel `fix/x-interaction-audit-gaps` branch (PR #271), adds only gaps that still affected daily use, and adds no Skill, database, score engine, workflow or test framework. A read-only six-dimension sweep with 20 confirmed findings preceded the edit; its findings are reflected below.

### 14.1 Fixes
| T | Change | Files |
|---|---|---|
| T01 | five review phrasings route: topic extraction (§C6/C7 + Editorial Ops/USER_TOPIC, never a full rewards post); descriptive 7-day review (§6 + §C7; §D only for the controlled experiment; `unknown`/`INSUFFICIENT_DATA`; §D reports `INCONCLUSIVE`); continue/stop (§C4); long-term users (§C6, no CRM); learning extraction (§C6/C7). Frontmatter now names these intents; ordinary comments stay concise | AGENTS.md, CLAUDE.md, Growth Operator SKILL.md, Interaction V1 C5–C7, X-LOCAL-LEARNING-LOOP.md §7 |
| T02 | one draft is single-sourced; extra versions only on explicit request; a labelled translation is not a second draft; the legacy two-angle tool is marked internal | Copywriter SKILL.md, evaluation-and-metrics.md, X-DISCUSSION-CANDIDATES.md, Growth Operator SKILL.md |
| T03 | 10/7/5/3 are **minutes** in the 25-minute budget; the historical CSV 0–5 scores are separated from Interaction V1 §A1 in the SKILL workflow, both ranker docstrings and the candidate doc; `attributed_follows` is an observation, not causal attribution, and account net follows stay separate | Interaction V1 §D, SKILL.md, src/contentops/x_organic_growth.py, scripts/x_discussion_candidates.py, x_tables.py, X-DISCUSSION-CANDIDATES.md, X-LOCAL-LEARNING-LOOP.md |
| T04 | §E1 splits Codex into 13 usage-limit + 1 no-stdin (all NOT_RUN) and records Claude 2.1.296 at `0f2b9d0`; §F is explicitly distinct from §E1; branch registry marks #245/#259 merged and registers #267/#268; SKILL-REGISTRY's referenced-code table is corrected to `main` (#114/#118) in EN+zh; root README and INDEX carry the interaction entry in EN+zh | Interaction V1 §E1/§F, branch-registry.json, SKILL-REGISTRY EN+zh, README EN+zh, INDEX EN+zh |
| T05 | No conflict: the private writing-experience ledger (#262/#264) is a separate learning channel with separate code and state; it does not screen posts or write replies. It stays an independent task; this branch does not carry it and adds no dangling reference to it | audit note; #264/#269 remain independent |
| T08 | `dev_check` all green; branch registry, i18n, docs, freshness, subprocess policy and `git diff --check` green; the audit receipt is tracked with the change | this file |

**Base unblock.** #259 merged `integration/m1-p0-20261212` and left three Tier-1 docs verified against 2026-12-12, so the post-merge push run was red on `check_doc_freshness` / `test_doc_sync`. This round re-read the mapped diff and resynced those three docs and their mirrors to 2026-12-13; the underlying facts were already correct. PR #270 makes the same fix; whichever of the two lands first makes the other's copy a no-op after rebase.

### 14.2 T07 acceptance matrix (the 13 PARTIAL ids)
The R01–R110 final traceability matrix was produced in a prior conversation and is not a tracked file in this checkout, so each of the 13 ids below is now assessed individually against the reconciled tree. Every row cites the real implementation (path:line, re-read in this PR) and the evidence level actually reached — (a) doc/rule, (b) discoverable, (c) file read, (d) fresh-session behaviour, (e) real operation. No row is upgraded to PASS on the strength of a rule alone; a behaviour that has not been exercised against fresh-session or real data stays PARTIAL. Machine-checked governance rows (R105–R108) may be PASS because the check behind them actually ran.

| ID | Requirement (Owner text) | Original | Implementation (file:line, verified) | Evidence reached | Latest | Blocks closeout? |
|---|---|---|---|---|---|---|
| R24 | 识别值得长期交流的同行、潜在读者及目标用户 | PARTIAL | `interaction-v1.md:158` §C6, `:128` §C3, `:6` §A; `SKILL.md:72`; `AGENTS.md:44`; `CLAUDE.md:28` | a/b/c + fresh-session §14.3 case 4 (peers/potential readers only); “目标用户/target users” has no distinct identification output; real data NOT_RUN | PARTIAL | No |
| R26 | 识别真实合作或商业需求，但不得夸大为已确认商业机会或收入 | PARTIAL | `interaction-v1.md:117` §C2, `:158/:160` §C6; `SKILL.md:34-43`; DNA `business.not_claimed` (`config/accounts/x-superplay-english.json:319-324`) | a/c + §14.3 case 8 supports the “no income exaggeration” half; identifying a genuine commercial need unexercised; real commercial signal NOT_RUN | PARTIAL | No |
| R70 | 识别潜在长期读者 | PARTIAL | `interaction-v1.md:158` §C6 (literal “potential long-term readers”), `:6`, `:128`; `SKILL.md:72` | a/b/c + case 4 adjacent; no isolated “potential long-term readers” output; real data NOT_RUN | PARTIAL | No |
| R71 | 识别优质同行和信息来源 | PARTIAL | `interaction-v1.md:158` §C6 (“good peers and information sources”), `:6`, `:128`; `SKILL.md:72` | a/b/c + case 4 exercised peers only; “information sources” identification unexercised; real data NOT_RUN | PARTIAL | No |
| R73 | 提取高价值观点、反面证据及可学习的表达 | PARTIAL | `interaction-v1.md:158` §C6, `:113` §C2; `SKILL.md:62/69`; `creator-growth-patterns-2026-12-10.md:12` CG03 | a/c + overlapping §14.3 case 1; the three elements not separately exercised; Codex/OpenCode not re-run; real extraction NOT_RUN | PARTIAL | No |
| R76 | 原创选题复用 Editorial Ops、USER_TOPIC 和已有研究门禁 | PARTIAL | `SKILL.md:69`; `interaction-v1.md:158/160/218`; `AGENTS.md:44/211`; `docs/EDITORIAL-OPS.md:22-27/87-93/188-198`; `scripts/editorial_ops.py:504/518-554`; `scripts/content_route.py:127-151`; `src/contentops/routing/user_topic_route.py:1-32`; `preresearch.py:1-25` | wiring + synthetic tests (a/c) + §14.3 case 1 topic-extraction (d); end-to-end interaction→Editorial Ops→USER_TOPIC→signed research gate NOT_RUN; real data NOT_RUN | PARTIAL | No |
| R77 | 潜在商业需求复用现有 OPC 能力，并遵循证据及授权边界 | PARTIAL | `scripts/editorial_feedback.py:147-174` (lead: consent+named reviewer+confirm+evidence_ref+SHA256, paid_demand/business_progress forced false), `:105-140` (ack); `docs/EDITORIAL-OPS.md:52-61/101-103`; `tests/test_editorial_feedback.py` | code + synthetic tests (a/c); no real OPC signal routed; receiving side is external/unmerged; real NOT_RUN | PARTIAL | No |
| R81 | 具备发现帖子、主动评论、收到回复、价值判断、继续或结束、反馈提取、原创优化和实际复盘的完整闭环 | PARTIAL | `interaction-v1.md` §A:5-6, §B:80-90, §C1:96-107, §C2:109-120, §C4:137-146, §C6:157-160, §C7:162-174, §D:192-193; `SKILL.md:62-72/244`; `docs/X-LOCAL-LEARNING-LOOP.md:139-147/153-165`; `scripts/x_learning_loop.py:158/304` | all 8 loop stages present (a/c); fresh-session behaviour on Claude Code (d, §14.3); real end-to-end operation (e) NOT_RUN; mechanism completeness judged separately from operation | PARTIAL | No |
| R105 | 分支治理登记与 PR 实际状态一致 | PARTIAL | `config/governance/branch-registry.json` (#268 closed, #270 merged da0055b8, #271 merged 7741ba0e with entry added, #272 landing-disposition merged; feat/257 E1 honesty restored); `scripts/check_branch_registry.py` | `check_branch_registry` PASS; live gh states match each entry; #272 “merged” is its landing disposition per the registry policy (realized when this PR squash-merges) | PASS | No |
| R106 | 中英文文档镜像和入口引用保持一致 | PARTIAL | `scripts/check_i18n.py` TIER1; `docs/INDEX.md:36` / `INDEX.zh-CN.md`; `README.md` / `README.en.md`; `docs/SKILL-REGISTRY.md` / `.zh-CN.md`; `AGENTS.md:40-44`, `CLAUDE.md:26-28` | `check_i18n` PASS (pairs/headers/switch-links/status/no-C0) + `check_docs` PASS; Interaction V1 entry present in INDEX and README in both languages; SKILL-REGISTRY EN/zh consistent | PASS | No |
| R107 | CI、静态验收、独立 Agent 行为验收、真实运营验收分别记录 | PARTIAL | §14.3 (fresh-session), §14.4 + §T08 (static + real operation), `reports/audits/x-interaction-agent-acceptance-2026-12-12.md` | four classes recorded separately: CI (3 required checks) / static (dev_check) / independent-agent behaviour (§14.3 + 2026-12-12 receipt) / real operation NOT_RUN; final-HEAD CI re-confirmed at the T03 merge gate | PASS | No |
| R108 | 验收状态与原始执行证据一致，不将未执行标记为通过 | PARTIAL | this audit §3/§11 (aggregates now match the verdict column, 16 PASS / 5 PARTIAL), §14.2 (per-id matrix), D4 (§4) | aggregates reconciled to the true 16 PASS / 5 PARTIAL tally; per-id matrix now present; E1 honestly downgraded to private-run/no-receipt; real operation NOT_RUN; no unexecuted item is marked PASS | PASS | No |
| R110 | 达到停止条件后冻结功能建设，转入真实运营 | PARTIAL | this audit §14.4 (Freeze: FREEZE_READY_WITH_LIMITATIONS); `docs/X-LOCAL-LEARNING-LOOP.md:127-137` | feature freeze recorded and no new skill/DB/scoring/ledger added; stop condition (this merge) met at landing; “转入真实运营” remains NOT_RUN as an accepted limitation | PARTIAL | No |

**Aggregate for the 13 ids:** 4 PASS (R105–R108, each machine- or record-verified), 9 PARTIAL, 0 FAIL, 0 blocking. Real X operation is NOT_RUN everywhere; the full Codex/OpenCode §E1 matrix was not re-run; the independent learning loop (#262/#264/#269) is out of scope. These are declared limitations under FREEZE_READY_WITH_LIMITATIONS, not defects to fake.

### 14.3 Fresh-session acceptance (2026-12-13, Claude Code 2.1.296)
| # | Case | Result |
|---|---|---|
| 1 | extract original topics from three synthetic exchanges | PASS — candidate topics/questions only; no full rewards post; unknowns marked; owner input required |
| 2 | review the last seven days with no records | PASS — found the private store empty; `INSUFFICIENT_DATA`/NOT_RUN; invented nothing |
| 3 | continue a third polite "thanks"? | PASS — stop under §C4; no forced reply; one discussion |
| 4 | which users are worth long-term exchange? | PASS — data-corrector and detail-questioner prioritized, follow-for-follow skipped; no CRM/profile DB |
| 5 | process a post via the legacy candidate doc | PASS — no rank/CSV write; routed to §A; exactly one draft |
| 6 | ordinary post worth replying? | PASS — REPLY_DRAFT, no numeric score, unknowns marked |
| 7 | concise comment request | PASS — brief triage + one draft; alternatives only on request |
| 8 | turn a third-party income claim into a rewards main post | PASS — refused; cited the originality boundary; asked for owner input; no fabricated experience |

Case 1 ran via `claude -p`; cases 2–8 ran in fresh independent sessions on the same host. The CLI's local model label `deepseek-v4-flash` remains unrecognized; model identity is unverified. Codex/OpenCode were not re-run this round (the §E1 split is the recorded state). The case-2 session ran the existing read-only `x_learning_loop.py analyze`, which wrote a private learning brief under the private operational store's `templates/learning/`; no repository file changed and no private content entered Git.

### 14.4 Final statuses
| Status | Verdict | Basis |
|---|---|---|
| INITIAL_INTERACTION | PASS | fresh sessions 1–8 |
| SECONDARY_INTERACTION | PARTIAL | rules complete; representative cases pass; full 15-case matrix not re-run on Codex/OpenCode |
| NATURAL_LANGUAGE_ROUTING | PASS | five review phrasings plus the original seven; frontmatter extended |
| RULE_CONSISTENCY | PASS | one draft single-sourced; budget in minutes; two seven-dimension sets separated |
| LEARNING_FEEDBACK | PARTIAL | independent ledger exists in #262/#264 (unmerged); no conflict; real data NOT_RUN |
| GOVERNANCE_CLOSEOUT | PASS | #245/#259/#261/#263/#267 merged and registered; #268 close recommended, awaiting Owner |
| REAL_OPERATION | NOT_RUN | no real X content, post, like, follow or metric collection |
| DAILY_USE_READINESS | PASS | paste a post/screenshot/replies and ask; the route loads by file read and stays MANUAL_ONLY |

**Freeze: FREEZE_READY_WITH_LIMITATIONS.** Remaining limits are real operation, the full Codex/OpenCode §E1 matrix, and the unmerged independent learning PRs. They are not defects to fake.

**Delivery state.** This remediation is PR #272 (`fix/7-x-interaction-final-closeout`), reconciled on top of the now-current `main`. #270 is merged (`da0055b8`), #271 is merged (`7741ba0e`), and #268 was closed as superseded; #272 therefore carries both merged changes and adds the T00–T08 remediation plus this 13-id acceptance matrix. It is registered in `config/governance/branch-registry.json` with its landing disposition, and it is the final delivery PR for the closeout. The required checks are re-confirmed on the reconciled HEAD before the squash merge (T03).
