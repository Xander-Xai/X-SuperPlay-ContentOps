# X interaction capability — requirements traceability and anti-drift audit (2026-12-13)

> Single round audit of R01–R21 against the real `main`, with an anti-drift pass
> (D1–D5), fresh-session Coding-Agent acceptance, and a minimal fix set. This is
> the only new audit file; it reuses the existing receipt
> `reports/audits/x-interaction-agent-acceptance-2026-12-12.md`.

## 1. Baseline

- Audited commit: `origin/main` = **21a8fbc** ("docs: sync X interaction acceptance status and branch registry (#267)").
- Audit performed in a clean detached worktree pinned to that SHA; all file reads and cited line numbers are from it.
- **Rebase/closeout note (2026-12-13, final bounded closeout):** the fix branch was rebased onto the then-current `origin/main` **659f453** (#259 merge). In this branch's edited-file set, #259 changes only `config/governance/branch-registry.json`, which is edited separately below for evidence consistency; the rebase is otherwise conflict-free and changes no requirement verdict. The long-lived primary checkout had also moved from `feat/257-*` to `fix/251-doc-freshness-post-merge` (2 commits ahead of main) and still carries an untracked, multi-gigabyte `references/` tree; it was left untouched.
- The long-lived primary checkout (outside this audit worktree) was **stale** at audit time: it sat on branch `feat/257-x-interaction-skill-routing` (0f2b9d0, the source of merged PR #263) and differed from 21a8fbc in 3 tracked files plus an untracked `references/` tree. It is not the baseline and was not modified.
- Hosts present: Claude Code 2.1.296, `codex-cli` 0.159.0, `opencode` 1.19.6. The Claude CLI reported a local-config backing model label `deepseek-v4-flash`; model identity is **not** verified (same caveat as the 2026-12-12 receipt).

## 2. Evidence levels used

Every requirement is graded on which level the evidence reaches, never upgrading one to another:

- **(a)** document exists · **(b)** Skill discoverable · **(c)** Skill file actually read · **(d)** auto-trigger happened in a fresh session · **(e)** real execution / real platform operation.

## 3. R01–R21 coverage matrix

Verdicts: PASS / PARTIAL / FAIL / NOT_RUN / BLOCKED. "Fixed" means corrected by this change (§5). Authority paths are repo-relative to 21a8fbc. **Each Verdict cell shows the post-fix state on this branch; `PASS (was PARTIAL)` means the baseline 21a8fbc was PARTIAL and the fix in §5 closes the in-repo gap (the baseline itself was not PASS); a bare `PARTIAL` is unchanged from baseline.** All 21 ids were traced (none skipped). The counts are split into baseline and post-fix in the aggregate below.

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

**Aggregate (verdict-level counts over all 21 ids).** Baseline at 21a8fbc: **10 PASS, 11 PARTIAL, 0 FAIL, 0 NOT_RUN, 0 BLOCKED**. After this branch's fixes: **16 PASS, 5 PARTIAL, 0 FAIL, 0 NOT_RUN, 0 BLOCKED**. The six ids that moved PARTIAL → PASS are R01, R09, R11, R12, R14, R18. The five ids still PARTIAL are R04 (pre-existing legacy numeric ranker, now scoped out of the interaction route), R13 (native host Skill registration absent), R16 (learning-loop PRs #269/#264 unmerged; real data NOT_RUN), R19 (full §E1 15-case matrix not re-run on Codex/OpenCode) and R20 (governance-ledger residue; #268 to close). Requirement-verdict NOT_RUN is 0; the unrun sub-items (real-world X operation inside R16/R19/R21, and the full E1 matrix inside R19) stay recorded in those rows rather than hidden. No requirement blocks daily use; R13 and R16 are capability/merge boundaries recorded honestly, not defects to fake, and R04's residual is a pre-existing legacy ranker now explicitly scoped out of the interaction route.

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

| PR | State | CI | Role | Action |
|---|---|---|---|---|
| #261 | MERGED | green | Interaction V1 §A screening | — |
| #263 | MERGED | green | routing + §C secondary | — |
| #268 | OPEN, CONFLICTING | green at head | registry closeout for #263 | **Close as superseded by #267/main (21a8fbc).** 2/2 items already on main; merging would regress to a less accurate line. Do not force-merge. |
| #249 | OPEN draft, CONFLICTING | RED | adjacent M1 daily-ops | out of scope |
| #259 | OPEN draft, MERGEABLE | green | adjacent M1 security | out of scope |
| #266 | OPEN draft, CONFLICTING | green | adjacent long-form/image gate | out of scope |
| #269 | OPEN draft, MERGEABLE | green | unmerged learning-loop identity fix | out of scope; keeps R16 PARTIAL |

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
| REQUIREMENT_COVERAGE | PASS | 21/21 traced; after fixes **16 PASS, 5 PARTIAL** (baseline 21a8fbc: 10 PASS, 11 PARTIAL); 0 FAIL/BLOCKED; the 5 PARTIAL are R04/R13/R16/R19/R20 |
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

**Final bounded closeout (2026-12-13).** Two further reconciliations were applied without changing any requirement verdict: (1) the aggregate statistics in §3 and §11 were corrected to a baseline-vs-post-fix split, because the earlier single-line totals (13/8 and 14/7) did not match the 21 traced rows; (2) the `config/governance/branch-registry.json` entry for `feat/257-*` still called the E1 run "independently run … Claude Code 15/15 PASS", so it was reworded to the same "private run, no in-repo receipt, not independently re-verifiable" basis used in §E1 of Interaction V1. No file now presents E1 as an independently re-verifiable fact while another downgrades it. Native Skill discovery is likewise stated the same way across `SKILL-REGISTRY` (EN/zh), `INDEX` (EN/zh), the acceptance receipt and §8: only the file-read fallback is proven, never a native registration or slash-command shortcut.

## 14. Merge closeout receipt (2026-12-13)

> Appended, not rewritten. The audit baseline (§1, `origin/main` = **21a8fbc**) and every historical verdict in §3–§13 keep their original date and evidence level. This section records only how the fix branch was reconciled with the remote at the closeout instant.

### 14.1 Remote state at closeout

| Item | Verified state |
|---|---|
| `origin/main` | **`da0055b87ff614e254ed4a17af1e8a34b040ffea`** — PR #270 squash-merged 2026-12-13T04:54:20Z |
| PR #259 | **MERGED** at `659f453b8fabcdeea95e84c047a8febb365ec0f2` (2026-12-12T19:39:15Z) |
| PR #270 | **MERGED** at `da0055b87ff614e254ed4a17af1e8a34b040ffea` (2026-12-13T04:54:20Z) |
| PR #268 | **CLOSED** (not merged), as recommended by §9 |
| PR #271 | Fix branch head before closeout `edb2e323e08e8daa9739db6c3fe80848ea14166e`; latest `main` merged into it as **`f0b7147bd4aff4c695a2ca3e5cb244d5ccc33ab6`** with no conflict |

### 14.2 Verification on the reconciled candidate

Run in an isolated detached worktree at `f0b7147b` (the primary checkout and other agents' worktrees were not modified):

| Gate | Result |
|---|---|
| `python scripts/dev_check.py` | **ALL CHECKS PASSED** |
| `check_doc_freshness` | PASS — 15 tracked docs, 7 exempt, verified at 2026-12-13 |
| `check_i18n`, `check_docs`, `check_repo_policy`, `check_subprocess_policy` | PASS |
| `check_branch_registry --today 2026-12-13` | PASS — 66 branches, 1 persistent, 12 retire-due (report-only) |
| `check_governance_ledger` | PASS — offline internal consistency only; live GitHub not verified |
| `check_skill_references` | **exit 0** — 5 skills checked; two `REFERENCE_REMOVED` warnings for `x-superplay-copy-orchestrator` (`scripts/copy_strategy.py`, `src/contentops/quality/script_rhythm.py`). The 7 `x-superplay-*` failures recorded in §8 did **not** reproduce against the current host shared skill store. |
| `scripts/test_basic.py` | PASS |
| `tests/test_x_discussion_candidates.py` | PASS — 11/11 |

The requirement verdict is unchanged: **16 PASS / 5 PARTIAL / 0 FAIL / 0 BLOCKED**, with the same five PARTIAL ids (R04, R13, R16, R19, R20).

### 14.3 Parallel-branch observation (not merged here)

`origin/fix/7-x-interaction-final-closeout` (PR #272) exists and declares itself a strict superset of #270 and #271, with a broader T00–T08 scope and a different **13-PARTIAL** accounting. It was inspected read-only and **not modified or merged**. This closeout merged #271 on the Owner's explicit instruction and accepted the five PARTIALs recorded in §3; it did not adopt #272's expanded scope. A future Owner decision is still required for #272 (merge, rebase or close as contained).

### 14.4 Boundary

MANUAL_ONLY. No real X operation, posting, liking, following, scraping or metric collection was performed. `production_ready=false` everywhere. The historical audit baseline remains `21a8fbc`; only this receipt is new.
